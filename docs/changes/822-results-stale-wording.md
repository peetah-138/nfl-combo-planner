# 822: Results stale-copy wording during a Kalshi outage (display only)

From the release 158 delight review. Wording only: nothing a buy, sell or hedge path reads changed.

- **Server's own words when there is no copy.** `load('results')` in `watcher/spa/common.js` now carries the server's text on
  the soft error when the answer has `building: true`, so the error card shows "Couldn't reach your Kalshi account just
  now..." instead of "Your Mac is still working this out". An error without `building` keeps the old line.
- **Neutral words for a non-Kalshi rebuild failure.** `api_results()` in `watcher/combo_watcher.py` used to mark every copy
  served after any failed rebuild `moved`. Now only an unreadable Kalshi (`err == "account"`) or a changed money stamp does.
  A copy after another failure says "Showing results from N minutes ago. A fresh answer is on its way."
- **Cause and age survive the give-up.** After the quiet retries run out the note reads "Couldn't reach Kalshi - tap to try
  again. Showing results from N ago." (plus "Your balance and profit may have changed since." for a Kalshi outage), or
  "Couldn't refresh just now - tap to try again. Showing results from N ago." for other failures. One `ago` phrase now
  serves every note in `staleNote()`.
- **Full-auto nits (`watcher/spa/fullauto.js`).** The switch is called "turn full auto off" (not "pause"; "Pause this"
  stays for single settings). `faHealth` counts the listed problems (`h.issues`, else `h.n`), so "(and N more)" and "See the
  other N problems" always agree.
- The note is already skipped when it is unchanged (`data-said`), so a redraw does not rebuild it.

Tests: new `tests/suite/test_results_wording_822.py` (scripted `/results` answers, dark and light, plus the server's
non-Kalshi failure); `test_results_stale.py` and `test_results_read_fail_791.py` still pass against the new wording.
