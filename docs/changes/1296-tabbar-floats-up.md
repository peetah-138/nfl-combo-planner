# Bottom tab bar floated up the screen on iPhone (issue #1296)

**Section:** Web app (phone)

On an iPhone (Safari and the Home Screen app) the bottom tab bar could end up in the middle of the screen with the page showing below it.
Cause: iOS sometimes leaves the layout that `position:fixed` is placed in out of date (after the keyboard closes, after resuming the Home
Screen app, while the address bar collapses). The page already had a nudge (`--tbo`) for that, but it only looked at `innerHeight` and
`visualViewport`; in this state `innerHeight` still reports the full height, so it saw no gap and did nothing, and it refused any gap of
400px or more.

Fix (`watcher/spa/common.js`, `app.css`): `tbSet()` now measures where the bar's bottom edge really is and compares it with the bottom of
the visible area, moving the bar down by the gap (up to 70% of the screen; two readings in a row unless handed in by a test). A shorter
visible area (the keyboard) still leaves the bar alone. It also runs on scroll and after a touch ends, not only once a second. The base
`.tabbar` rule now states `left:0;right:0;bottom:0;top:auto` itself.

Tests: `st_tabbar_pinned.py` (static guards, 8 mutants) and `test_tabbar_pinned.py` (phone page test: lift the bar 300px, it comes back;
keyboard and absurd gaps are ignored). Not verifiable without a real iPhone: the exact iOS trigger.
