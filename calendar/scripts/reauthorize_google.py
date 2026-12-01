#!/usr/bin/env python3
"""Reauthorize existing Calendar tokens without widening scopes."""

import argparse
import base64
import hashlib
import hmac
import json
import os
from pathlib import Path
import re
import secrets
import stat
import sys
import tempfile
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib import error, parse, request
import webbrowser


SERVICE = "calendar"
CREDENTIAL_DIR = Path(__file__).resolve().parents[1] / ".calendar"
AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
USERINFO_URL = "https://openidconnect.googleapis.com/v1/userinfo"
GMAIL_PROFILE_URL = "https://gmail.googleapis.com/gmail/v1/users/me/profile"
EMAIL_SCOPE = "https://www.googleapis.com/auth/userinfo.email"
IDENTITY_SCOPES = {
    "openid",
    "email",
    "profile",
    EMAIL_SCOPE,
    "https://www.googleapis.com/auth/userinfo.profile",
}
SERVICE_SCOPE_BASE = {
    "gmail": "https://www.googleapis.com/auth/gmail",
    "calendar": "https://www.googleapis.com/auth/calendar",
    "tasks": "https://www.googleapis.com/auth/tasks",
}
GMAIL_PROFILE_SCOPES = {
    "https://mail.google.com/",
    "https://www.googleapis.com/auth/gmail.modify",
    "https://www.googleapis.com/auth/gmail.compose",
    "https://www.googleapis.com/auth/gmail.readonly",
    "https://www.googleapis.com/auth/gmail.metadata",
}


class AuthError(Exception):
    pass


def read_json(path):
    try:
        content = path.read_bytes()
        data = json.loads(content)
    except (OSError, ValueError):
        raise AuthError(f"Cannot read valid JSON from {path}.") from None
    if not isinstance(data, dict):
        raise AuthError(f"Expected a JSON object in {path}.")
    return content, data


def scope_list(data):
    value = data.get("scope", data.get("scopes"))
    if isinstance(value, str):
        scopes = value.split()
    elif isinstance(value, list) and all(isinstance(item, str) for item in value):
        scopes = value
    else:
        raise AuthError("Stored scope metadata is missing or invalid.")
    if not scopes or any(not item or any(c.isspace() for c in item) for item in scopes):
        raise AuthError("Stored scope metadata is missing or invalid.")
    return list(dict.fromkeys(scopes))


def normalized_scopes(scopes):
    # Google may return the canonical URL instead of the OpenID email alias.
    return {EMAIL_SCOPE if scope == "email" else scope for scope in scopes}


def is_service_scope(scope):
    base = SERVICE_SCOPE_BASE[SERVICE]
    return scope == base or scope.startswith(base + ".") or (
        SERVICE == "gmail" and scope == "https://mail.google.com/"
    )


def assert_local_record(record):
    if record["directory"] != CREDENTIAL_DIR or record["path"].parent != CREDENTIAL_DIR:
        raise AuthError("Refusing to access another skill's credentials.")


def discover(account=None):
    records = []
    if CREDENTIAL_DIR.is_symlink():
        raise AuthError("Refusing a symlinked credential directory.")
    for path in sorted(CREDENTIAL_DIR.glob("token.*.json")):
        if path.is_symlink() or not path.is_file():
            raise AuthError(f"Refusing a non-regular token file: {path}.")
        content, data = read_json(path)
        email = data.get("email")
        if not isinstance(email, str) or not email or "@" not in email:
            raise AuthError(f"Missing account email in {path}.")
        if account and email.casefold() != account.casefold():
            continue
        try:
            scopes = scope_list(data)
        except AuthError as exc:
            raise AuthError(f"{path}: {exc}") from None
        records.append({
            "directory": CREDENTIAL_DIR,
            "path": path,
            "original": content,
            "data": data,
            "email": email,
            "scopes": scopes,
        })
    return records


def validate_record(record):
    assert_local_record(record)
    directory = record["directory"]
    try:
        if stat.S_IMODE(directory.stat().st_mode) & 0o077:
            raise AuthError(f"Credential directory must be private (mode 700): {directory}.")
    except OSError:
        raise AuthError(f"Cannot access credential directory {directory}.") from None
    scopes = normalized_scopes(record["scopes"])
    if not any(is_service_scope(scope) for scope in scopes) or any(
        not is_service_scope(scope) and scope not in IDENTITY_SCOPES for scope in scopes
    ):
        raise AuthError(f"Stored scopes are not limited to {SERVICE} and identity scopes.")
    if EMAIL_SCOPE not in scopes and not (
        SERVICE == "gmail" and scopes & GMAIL_PROFILE_SCOPES
    ):
        raise AuthError(
            f"Cannot verify the account for {SERVICE} {record['email']} "
            "using its existing scopes; explicit consent for an identity scope is needed."
        )
    # Ignore legacy cross-skill client_file paths: each skill uses its own client.
    client_path = directory / "client.json"
    if client_path.is_symlink():
        raise AuthError("Refusing a symlinked OAuth client file.")
    _, client_data = read_json(client_path)
    client = client_data.get("installed")
    if not isinstance(client, dict) or not all(
        isinstance(client.get(key), str) and client[key]
        for key in ("client_id", "client_secret")
    ):
        raise AuthError(f"No valid installed OAuth client in {client_path}.")
    return client


def google_json(url, *, data=None, access_token=None):
    headers = {}
    if access_token is not None:
        headers["Authorization"] = "Bearer " + access_token
    if data is not None:
        headers["Content-Type"] = "application/x-www-form-urlencoded"
        data = parse.urlencode(data).encode()
    req = request.Request(url, data=data, headers=headers)
    try:
        with request.urlopen(req, timeout=30) as response:
            result = json.load(response)
    except error.HTTPError as exc:
        # Only report a bounded error code, never the response body or request.
        code = ""
        try:
            value = json.loads(exc.read(8192)).get("error", "")
            if isinstance(value, str) and re.fullmatch(r"[a-zA-Z0-9_]{1,80}", value):
                code = ": " + value
        except (OSError, ValueError, AttributeError):
            pass
        raise AuthError(f"Google rejected the request{code}.") from None
    except (OSError, ValueError):
        raise AuthError("Could not complete the request to Google.") from None
    if not isinstance(result, dict):
        raise AuthError("Google returned an unexpected response.")
    return result


class CallbackServer(HTTPServer):
    def __init__(self, state):
        super().__init__(("127.0.0.1", 0), CallbackHandler)
        self.expected_state = state
        self.result = None
        self.timeout = 1

    def handle_error(self, request_socket, client_address):
        # The default handler can log a callback URL containing an auth code.
        pass


class CallbackHandler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        # Callback URLs contain authorization codes; never log them.
        pass

    def do_GET(self):
        parsed = parse.urlsplit(self.path)
        query = parse.parse_qs(parsed.query)
        state = query.get("state", [""])
        if (
            parsed.path != "/callback"
            or len(state) != 1
            or not hmac.compare_digest(state[0], self.server.expected_state)
        ):
            self.send_error(400, "Invalid callback")
            return
        codes = query.get("code", [])
        errors = query.get("error", [])
        if len(codes) == 1 and codes[0] and not errors:
            self.server.result = {"code": codes[0]}
            message = b"Authorization received. You may return to the terminal."
        else:
            self.server.result = {"error": "Authorization was declined or failed."}
            message = b"Authorization was not completed. You may return to the terminal."
        self.send_response(200)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(message)


def get_authorization_code(record, client):
    verifier = secrets.token_urlsafe(48)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest())
    challenge = challenge.rstrip(b"=").decode()
    state = secrets.token_urlsafe(32)
    with CallbackServer(state) as server:
        redirect = f"http://127.0.0.1:{server.server_port}/callback"
        url = AUTH_URL + "?" + parse.urlencode({
            "client_id": client["client_id"],
            "redirect_uri": redirect,
            "response_type": "code",
            "scope": " ".join(record["scopes"]),
            "access_type": "offline",
            "prompt": "consent",
            "login_hint": record["email"],
            "state": state,
            "code_challenge": challenge,
            "code_challenge_method": "S256",
        })
        try:
            opened = webbrowser.open(url, new=2)
        except Exception:
            opened = False
        if not opened:
            raise AuthError("Could not open a browser; start a browser and retry.")
        print("Approve the request in the browser; do not paste any codes.", flush=True)
        deadline = time.monotonic() + 300
        while server.result is None and time.monotonic() < deadline:
            server.handle_request()
        if server.result is None:
            raise AuthError("Timed out waiting for Google consent.")
        if "error" in server.result:
            raise AuthError(server.result["error"])
        return server.result["code"], verifier, redirect


def verify_identity(record, access_token, granted_scopes):
    if EMAIL_SCOPE in normalized_scopes(granted_scopes):
        profile = google_json(USERINFO_URL, access_token=access_token)
        email = profile.get("email")
        if profile.get("email_verified") is not True:
            raise AuthError("Google did not confirm a verified account email.")
    elif SERVICE == "gmail" and normalized_scopes(granted_scopes) & GMAIL_PROFILE_SCOPES:
        profile = google_json(GMAIL_PROFILE_URL, access_token=access_token)
        email = profile.get("emailAddress")
    else:
        raise AuthError("Cannot verify the account with the granted scopes.")
    if not isinstance(email, str) or email.casefold() != record["email"].casefold():
        raise AuthError("The signed-in account does not match the requested account.")


def save_token(record, refresh_token, granted_scopes):
    assert_local_record(record)
    path = record["path"]
    try:
        if path.is_symlink() or path.read_bytes() != record["original"]:
            raise AuthError("The token file changed during authorization; it was not replaced.")
    except OSError:
        raise AuthError("Cannot recheck the existing token file.") from None
    data = dict(record["data"])
    data["refresh_token"] = refresh_token
    data["client_file"] = str(record["directory"] / "client.json")
    if "scope" in data:
        data["scope"] = " ".join(granted_scopes)
    if "scopes" in data or "scope" not in data:
        data["scopes"] = granted_scopes
    temp_name = None
    try:
        fd, temp_name = tempfile.mkstemp(prefix=".token-", dir=record["directory"])
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            os.fchmod(handle.fileno(), 0o600)
            json.dump(data, handle, indent=2)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp_name, path)
        temp_name = None
    except OSError:
        raise AuthError("Could not safely save the new token.") from None
    finally:
        if temp_name is not None:
            try:
                os.unlink(temp_name)
            except OSError:
                pass


def reauthorize(record, client):
    code, verifier, redirect = get_authorization_code(record, client)
    result = google_json(TOKEN_URL, data={
        "client_id": client["client_id"],
        "client_secret": client["client_secret"],
        "code": code,
        "code_verifier": verifier,
        "grant_type": "authorization_code",
        "redirect_uri": redirect,
    })
    refresh_token = result.get("refresh_token")
    access_token = result.get("access_token")
    if not isinstance(refresh_token, str) or not refresh_token:
        raise AuthError("Google did not issue a new refresh token; the old file was preserved.")
    if not isinstance(access_token, str) or not access_token:
        raise AuthError("Google did not issue an access token; the old file was preserved.")
    granted = scope_list(result)
    if normalized_scopes(granted) != normalized_scopes(record["scopes"]):
        raise AuthError("Granted scopes differ from the existing scopes; the old file was preserved.")
    verify_identity(record, access_token, granted)
    save_token(record, refresh_token, granted)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    target = parser.add_mutually_exclusive_group()
    target.add_argument("--account", help="Exact email address of an existing account")
    target.add_argument("--all-accounts", action="store_true", help="Use all configured accounts")
    parser.add_argument("--list", action="store_true", help="List targets and scopes without authorizing")
    args = parser.parse_args(argv)
    if not args.list and not (args.account or args.all_accounts):
        parser.error("Choose --account EMAIL or --all-accounts, or use --list.")
    try:
        records = discover(args.account)
        if not records:
            raise AuthError("No matching configured token files found.")
        print(f"Found {len(records)} configured {SERVICE} account(s):")
        for record in records:
            print(f"  {SERVICE}: {record['email']}")
            print(f"    scopes: {' '.join(record['scopes'])}")
        if args.list:
            return 0
        # Validate every selected record before opening any consent screens.
        clients = [validate_record(record) for record in records]
        failures = 0
        for record, client in zip(records, clients):
            print(f"\nAuthorizing {SERVICE}: {record['email']}", flush=True)
            try:
                reauthorize(record, client)
                print("Saved the verified authorization.", flush=True)
            except AuthError as exc:
                failures += 1
                print(f"Not saved: {exc}", file=sys.stderr, flush=True)
        print(f"\nCompleted: {len(records) - failures}; failed: {failures}.")
        return 1 if failures else 0
    except AuthError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("\nCancelled. Previously completed authorizations remain saved.", file=sys.stderr)
        return 130


if __name__ == "__main__":
    sys.exit(main())
