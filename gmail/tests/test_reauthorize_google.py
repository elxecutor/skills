import base64
import contextlib
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import stat
import tempfile
import threading
import unittest
from unittest import mock
from urllib import error, request
from urllib.parse import parse_qs, urlsplit


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "reauthorize_google.py"
SPEC = importlib.util.spec_from_file_location("reauthorize_google", SCRIPT)
auth = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(auth)
SERVICE_SCOPES = {
    "gmail": "https://www.googleapis.com/auth/gmail.readonly",
    "calendar": "https://www.googleapis.com/auth/calendar",
    "tasks": "https://www.googleapis.com/auth/tasks",
}
OWN_SCOPE = SERVICE_SCOPES[auth.SERVICE]
FOREIGN_SCOPE = next(value for key, value in SERVICE_SCOPES.items() if key != auth.SERVICE)
OWN_SCOPES = [OWN_SCOPE] if auth.SERVICE == "gmail" else [OWN_SCOPE, auth.EMAIL_SCOPE, "openid"]


class ReauthorizationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(dir="/tmp/opencode")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.directory = self.root / "own" / "credentials"
        self.directory.mkdir(parents=True)
        self.directory.chmod(0o700)
        self.client = self.directory / "client.json"
        self.client.write_text(json.dumps({
            "installed": {"client_id": "local-client", "client_secret": "local-secret"}
        }))
        credential_patch = mock.patch.object(auth, "CREDENTIAL_DIR", self.directory)
        credential_patch.start()
        self.addCleanup(credential_patch.stop)

    def make_token(self, email="alice@example.com", scopes=None, client_file=None):
        scopes = OWN_SCOPES if scopes is None else scopes
        path = self.directory / f"token.{email.replace('@', '_').replace('.', '_')}.json"
        scope_key = "scope" if auth.SERVICE == "gmail" else "scopes"
        data = {
            "email": email,
            "refresh_token": "old-refresh",
            scope_key: " ".join(scopes) if scope_key == "scope" else list(scopes),
            "other_metadata": "keep",
        }
        if client_file is not None:
            data["client_file"] = str(client_file)
        path.write_text(json.dumps(data))
        path.chmod(0o600)
        return path

    def profile(self, email="alice@example.com", verified=True):
        if auth.SERVICE == "gmail":
            return {"emailAddress": email}
        return {"email": email, "email_verified": verified}

    def test_list_is_local_and_does_not_print_credentials(self):
        path = self.make_token()
        before = path.read_bytes()
        other = self.root / "other" / "token.foreign.json"
        other.parent.mkdir()
        other.write_text(json.dumps({"email": "foreign@example.com", "refresh_token": "foreign-secret"}))
        output = io.StringIO()
        with (
            contextlib.redirect_stdout(output),
            mock.patch.object(auth.webbrowser, "open") as browser,
            mock.patch.object(auth, "google_json") as google,
        ):
            self.assertEqual(auth.main(["--list"]), 0)
        self.assertIn(f"{auth.SERVICE}: alice@example.com", output.getvalue())
        self.assertIn(OWN_SCOPE, output.getvalue())
        self.assertNotIn("foreign@example.com", output.getvalue())
        self.assertNotIn("old-refresh", output.getvalue())
        self.assertNotIn("local-secret", output.getvalue())
        self.assertEqual(path.read_bytes(), before)
        browser.assert_not_called()
        google.assert_not_called()

    def test_no_cross_service_cli_option(self):
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as result:
            auth.main(["--service", "all", "--all-accounts"])
        self.assertEqual(result.exception.code, 2)

    def test_all_accounts_does_not_read_or_modify_another_skill(self):
        own = self.make_token()
        sibling = self.root / "other-skill" / "token.alice.json"
        sibling.parent.mkdir()
        sibling.write_text("other skill's token")
        original = sibling.read_bytes()
        responses = [
            {"access_token": "fake-access", "refresh_token": "new-refresh", "scope": " ".join(OWN_SCOPES)},
            self.profile(),
        ]
        with (
            contextlib.redirect_stdout(io.StringIO()),
            mock.patch.object(auth, "get_authorization_code", return_value=("code", "verifier", "redirect")),
            mock.patch.object(auth, "google_json", side_effect=responses),
            mock.patch.object(auth, "read_json", wraps=auth.read_json) as read_json,
        ):
            self.assertEqual(auth.main(["--all-accounts"]), 0)
        self.assertEqual(sibling.read_bytes(), original)
        self.assertNotIn(sibling, [call.args[0] for call in read_json.call_args_list])
        self.assertEqual(json.loads(own.read_text())["refresh_token"], "new-refresh")

    def test_account_filter_stays_local(self):
        self.make_token()
        self.make_token("other@example.com")
        self.assertEqual(len(auth.discover()), 2)
        self.assertEqual(auth.discover("ALICE@example.com")[0]["email"], "alice@example.com")
        self.assertEqual(auth.discover("missing@example.com"), [])

    def test_reauthorization_uses_only_own_client_and_token(self):
        foreign = self.root / "foreign-client.json"
        foreign.write_text(json.dumps({
            "installed": {"client_id": "foreign-client", "client_secret": "foreign-secret"}
        }))
        foreign_before = foreign.read_bytes()
        path = self.make_token(client_file=foreign)
        record = auth.discover()[0]
        responses = [
            {"access_token": "fake-access", "refresh_token": "new-refresh", "scope": " ".join(OWN_SCOPES)},
            self.profile(),
        ]
        with (
            mock.patch.object(auth, "get_authorization_code", return_value=("code", "verifier", "redirect")),
            mock.patch.object(auth, "google_json", side_effect=responses) as google,
            mock.patch.object(auth, "read_json", wraps=auth.read_json) as read_json,
        ):
            client = auth.validate_record(record)
            auth.reauthorize(record, client)
        self.assertEqual(client["client_id"], "local-client")
        self.assertEqual([call.args[0] for call in read_json.call_args_list], [self.client])
        self.assertEqual(foreign.read_bytes(), foreign_before)
        expected_profile = auth.GMAIL_PROFILE_URL if auth.SERVICE == "gmail" else auth.USERINFO_URL
        self.assertEqual(google.call_args_list[1].args[0], expected_profile)
        stored = json.loads(path.read_text())
        self.assertEqual(stored["refresh_token"], "new-refresh")
        self.assertEqual(stored["client_file"], str(self.client))
        self.assertEqual(auth.scope_list(stored), OWN_SCOPES)
        self.assertEqual(stored["other_metadata"], "keep")
        self.assertNotIn("access_token", stored)
        self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)

    def test_wrong_account_leaves_token_unchanged(self):
        path = self.make_token()
        original = path.read_bytes()
        record = auth.discover()[0]
        responses = [
            {"access_token": "fake-access", "refresh_token": "new-refresh", "scope": " ".join(OWN_SCOPES)},
            self.profile(email="wrong@example.com"),
        ]
        with (
            mock.patch.object(auth, "get_authorization_code", return_value=("code", "verifier", "redirect")),
            mock.patch.object(auth, "google_json", side_effect=responses),
            self.assertRaises(auth.AuthError),
        ):
            auth.reauthorize(record, auth.validate_record(record))
        self.assertEqual(path.read_bytes(), original)

    def test_unverified_email_is_rejected(self):
        if auth.SERVICE == "gmail":
            self.skipTest("Gmail read-only identity is verified through its profile API")
        path = self.make_token()
        original = path.read_bytes()
        record = auth.discover()[0]
        with mock.patch.object(auth, "google_json", return_value=self.profile(verified=False)):
            with self.assertRaises(auth.AuthError):
                auth.verify_identity(record, "fake-access", OWN_SCOPES)
        self.assertEqual(path.read_bytes(), original)

    def test_missing_refresh_or_changed_scopes_leaves_token_unchanged(self):
        responses = [
            {"access_token": "fake-access", "scope": " ".join(OWN_SCOPES)},
            {"access_token": "fake-access", "refresh_token": "new-refresh", "scope": " ".join(OWN_SCOPES + [FOREIGN_SCOPE])},
            {"access_token": "fake-access", "refresh_token": "new-refresh", "scope": "openid"},
        ]
        for response in responses:
            with self.subTest(response=response):
                path = self.make_token()
                original = path.read_bytes()
                record = auth.discover()[0]
                with (
                    mock.patch.object(auth, "get_authorization_code", return_value=("code", "verifier", "redirect")),
                    mock.patch.object(auth, "google_json", return_value=response),
                    self.assertRaises(auth.AuthError),
                ):
                    auth.reauthorize(record, auth.validate_record(record))
                self.assertEqual(path.read_bytes(), original)

    def test_foreign_scope_is_rejected_before_authorization(self):
        path = self.make_token(scopes=OWN_SCOPES + [FOREIGN_SCOPE])
        original = path.read_bytes()
        with (
            mock.patch.object(auth.webbrowser, "open") as browser,
            contextlib.redirect_stdout(io.StringIO()),
            contextlib.redirect_stderr(io.StringIO()),
        ):
            self.assertEqual(auth.main(["--all-accounts"]), 1)
        browser.assert_not_called()
        self.assertEqual(path.read_bytes(), original)

    def test_foreign_record_cannot_be_saved(self):
        self.make_token()
        record = dict(auth.discover()[0])
        other = self.root / "other"
        other.mkdir()
        path = other / "token.foreign.json"
        path.write_text("foreign-token")
        record["directory"] = other
        record["path"] = path
        record["original"] = path.read_bytes()
        with self.assertRaises(auth.AuthError):
            auth.save_token(record, "new-refresh", OWN_SCOPES)
        self.assertEqual(path.read_text(), "foreign-token")

    def test_changed_file_is_not_overwritten(self):
        path = self.make_token()
        record = auth.discover()[0]
        path.write_text("changed elsewhere")
        with self.assertRaises(auth.AuthError):
            auth.save_token(record, "new-refresh", OWN_SCOPES)
        self.assertEqual(path.read_text(), "changed elsewhere")

    def test_missing_identity_scope_is_not_silently_added(self):
        scopes = ["https://www.googleapis.com/auth/gmail.settings.basic"] if auth.SERVICE == "gmail" else [OWN_SCOPE]
        self.make_token(scopes=scopes)
        with self.assertRaises(auth.AuthError):
            auth.validate_record(auth.discover()[0])

    def test_browser_flow_uses_pkce_loopback_and_existing_scopes(self):
        self.make_token()
        record = auth.discover()[0]
        opened = {}
        callbacks = []

        def browser(url, new):
            opened.update({key: values[0] for key, values in parse_qs(urlsplit(url).query).items()})
            callback = opened["redirect_uri"] + "?state=" + opened["state"] + "&code=fake-code"
            thread = threading.Thread(target=lambda: request.urlopen(callback).close())
            callbacks.append(thread)
            thread.start()
            return True

        output = io.StringIO()
        with mock.patch.object(auth.webbrowser, "open", side_effect=browser), contextlib.redirect_stdout(output):
            code, verifier, redirect = auth.get_authorization_code(record, auth.validate_record(record))
        callbacks[0].join(timeout=3)
        challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
        self.assertEqual(opened["code_challenge"], challenge)
        self.assertEqual(opened["code_challenge_method"], "S256")
        self.assertEqual(opened["scope"], " ".join(OWN_SCOPES))
        self.assertEqual(opened["login_hint"], "alice@example.com")
        self.assertTrue(redirect.startswith("http://127.0.0.1:"))
        self.assertEqual(code, "fake-code")
        self.assertNotIn("fake-code", output.getvalue())
        self.assertNotIn(verifier, output.getvalue())

    def test_callback_rejects_bad_state_without_leaking_code(self):
        with auth.CallbackServer("expected-state") as server:
            thread = threading.Thread(target=server.handle_request)
            thread.start()
            url = f"http://127.0.0.1:{server.server_port}/callback?state=wrong&code=fake-code"
            with self.assertRaises(error.HTTPError) as failure:
                request.urlopen(url)
            thread.join(timeout=3)
            self.assertEqual(failure.exception.code, 400)
            self.assertIsNone(server.result)
            thread = threading.Thread(target=server.handle_request)
            thread.start()
            url = f"http://127.0.0.1:{server.server_port}/callback?state=expected-state&code=fake-code"
            with request.urlopen(url) as response:
                body = response.read()
            thread.join(timeout=3)
            self.assertNotIn(b"fake-code", body)
            self.assertEqual(server.result, {"code": "fake-code"})


if __name__ == "__main__":
    unittest.main()
