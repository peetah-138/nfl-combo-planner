# Results keeps the last good copy when the Kalshi read fails (issue #791)

**Section:** Results page

When the Kalshi account read failed, `api_results_work` used to build an empty Results answer (no bets, no balance) and
`res_build` cached it as a good copy, so Results showed an empty screen. Now:

- `api_results_work` raises `ResultsReadFailed` when `fetch_account` returns no bets and a note (a failed read, not "no key set
  up"). `res_build` keeps the last good copy untouched and records `RES["err"]` as the fixed word `"account"` (or `"build"`);
  the detail goes to the log only, never to the screen (also #794).
- `api_results` serves that copy flagged `stale`, `moved` and `failed` (age in `age`). After a failed rebuild the money stamp
  cannot be trusted to say nothing moved (the watcher reads the same account), so `moved` is always true then; if
  `money_check()` itself raises, `moved` is true too ("possibly moved"). While the account is unreadable the copy is kept up to
  `RES_STALE_FAIL_MAX` (6 h) instead of the usual 15 min `RES_STALE_MAX`. Past that window (or with no earlier copy) the answer
  is a fixed plain sentence ("no recent copy to show"), never exception text and never the old copy shown as if current. The next
  good read clears the failure.
- After a failed rebuild, none starts for `RES_FAIL_PAUSE_S` (30 s), neither from a Results look nor from the warm loop (each
  rebuild is four Kalshi reads; this cuts the reads during a 429 episode). The failure time is `RES["failat"]`.
- When the quiet retries run out, the "tap to try again" note also says the balance and profit may have changed.
- `staleNote()` (`watcher/spa/common.js`) shows, for `failed`, at once whatever the copy's age: "Couldn't reach Kalshi just now.
  Showing results from N ago; your balance and profit may have changed since. It will try again." (seconds, minutes or hours).

No polling change, no new money movement, nothing touches Pause, caps or rule 8. Note on balance reads (not changed): each full
account read (`_fetch_account`) does fills, settlements, positions and balance, with a 2.5 s retry budget; reads are cached 30 s
(Results) to 60 s (default) and shared with the hub, and the Results warm loop rebuilds every ~12 s while someone is looking, so
Results plus Live plus the watcher's own reads are the callers behind the 429s.

Tests: `test_results_read_fail_791.py`, `test_results_fail_pause_791.py` (over-window error, 30 s pause); `test_results_stale.py` unchanged.

ROADMAP: none.
