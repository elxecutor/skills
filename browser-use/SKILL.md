---
name: browser-use
description: Browse interactive websites using the browse tools, including authenticated pages, testing, screenshots, and user handoffs.
---

# Browser Use

Use the `browse` tools through `execute` for interactive browser tasks. Discover
their exact signatures with `search` inside `execute`. The legacy `bu` launcher
is retired and retained only for reference; do not run it or bootstrap its
browser-harness dependencies.

For public static information, prefer a direct HTTP fetch unless the user asks
to open a browser or the page requires interaction or rendering.

## Workflow

1. Open a new tab with `tools.browse.navigate` and retain its returned tab ID.
2. Inspect with `tools.browse.snapshot`, act using current refs, and take a
   fresh snapshot to verify the result. Use screenshots when visual details
   matter; use `eval` only when the other tools do not fit.
3. Use only agent-opened tabs or tabs explicitly lent by the user. Close the
   tabs you opened when finished.
4. For login, MFA, captchas, or payment confirmation, use
   `tools.browse.handoff` and wait for the user. Do not solve captchas.
5. If no browser is connected, check `tools.browse.status` and relay its
   `nextStep` to the user instead of retrying.

Do not assume the `browse` connection supports raw CDP or a particular browser
profile. For `.onion` requests, preserve the user's requested Tor context:
never substitute a normal browser, proxy, or mirror. If that context cannot be
verified and used with the available tools, explain the limitation and ask the
user to open the site themselves. The historical
`references/onion-tor.md` describes the retired `bu` workflow and is not an
active procedure.
