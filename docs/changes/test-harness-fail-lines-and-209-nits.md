# Test harness: FAIL lines now fail CI, plus release 209 review nits

**Section:** Tests (`tests/run_checks.sh`, `tests/suite/test_hostauth.py`), Hub and web app request authentication, Pool setup panel. No buy, sell or sizing change.

**The gap.** `tests/suite/test_hostauth.py` printed `FAIL ...` lines but never exited non-zero, and `page_bad` in `tests/run_checks.sh` only looked for
Traceback, JS errors and PROBLEMS, so a failing check was invisible to CI. Now the test calls `sys.exit(1)` when any check failed, and `page_bad` /
`page_why` also treat a line that starts with `FAIL` as a failure (the whole pages group was run to find any other test this exposed). A test label that
must contain the word FAIL should not start a line with it.

**Test fixes found by that.** The login page is served at `/` when signed out (there is no `/login` GET), and the signed-in `/` is the proxied web app, so the
Referrer-Policy checks now look there; `_proxy_send` also sends `Referrer-Policy: same-origin`. The `/act` form test sends a valid `tok`, so a pass is the app's
200 and a refusal is the gate's own short message (not the app's "sign in again" 403 page). The "hub Host allowlist off" mutant now checks for "no longer 421".

**Plain-English refusals.** The hub's `_host_refused` answers 421 with "This address isn't one your Mac recognises. Open the app from your Combo Watcher
link." and 403 (cross-origin) with a matching sentence; still no cookie and no detail. `webapp_proxy` turns a web-app refusal on a non-tap request in the restart
gap into a 503: the self-reloading "starting" page for a page, `{"ok": false, "starting": true, "msg": ...}` for an API read (it used to forward a bare 403 `{}`, which the
page took as signed out). `apiRaw` in `spa/common.js` reads a non-JSON 503 as "starting", never as signed out.

**Pool setup panel.** Make invite and Approve are disabled while a request is in flight ("Making the invite... this can take a minute"). Checklist rows show a
visible Yes / Not yet word with the hint under it (not colour only). One name, "your Mac", replaces "this Mac" / "the Air" in the panel and the `pp_*` messages;
"their" replaces "his"; the id wording is "16-character id (numbers and the letters a to f)". `PP_NAME` (and `tools/pool_invite.py` NAME) rejects a leading `-`;
`PP_REPO`, `PP_REMOTE_REPO`, `SP_REMOTE` (and the invite tool's REPO) reject parts that start with `.` or `-` (so never `.` or `..`).

**Release notes.** Headings under the 209, 208 and 196 sections are one level below their "Added in release" heading.

Skipped (not safe or not needed): the hub's own non-proxied 403 `_send(403, b"")` bodies and the web app's direct gate refusals stay bare, because the
tests assert them and only the hub proxy path is user-visible.

## Review follow-up (restart gap)

- `apiRaw` no longer turns a 503 "starting" read into a data object. A GET that gets a 503 with no JSON body, or with `starting: true`, throws a soft error, so every screen keeps its last good data with the stale note and the starting answer is never stored in `S.*` or the local cache. POSTs stay on the existing `postDown` path.
- The hub's refused-connection branch sends JSON with `error` set for `/app/api/` reads (HTML only for pages). The self-reloading starting page now stops after 6 reloads (backed off, counted per tab for 2 minutes) and then says to reload in a minute.
- The hub refusal reply adds `X-Content-Type-Options: nosniff`. GitHub name parts in `SP_REMOTE` are ASCII only (local file paths are left alone so a non-ASCII home folder still works).
- New test `test_restart_gap_ui` (503 JSON and 503 HTML both leave Live's data and cache intact); `test_hedge_dismiss_ui` clicks Clear inside the hedge row itself; `test_hostauth` covers the refused-connection API read, the page reload cap and nosniff.
