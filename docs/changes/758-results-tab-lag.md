# Fix the Results tab lag and the Results that never loads

**Section:** App (all tabs), Results

- Why it was slow: the Mac rebuilt the whole Results answer from scratch on every visit (about 13 s on a big history, mostly one-at-a-time Kalshi lookups) while holding the account lock, so Live, Build, Settings and taps queued behind it. Each Results visit also fired three or more requests and redrew up to 400 history rows.
- Why it sometimes never loaded: the page's reads had no timeout and were never cancelled, so a stalled connection (typical when the installed iPhone app wakes up) left a grey skeleton forever.
- Server: Results is now built in one background thread (single flight) and kept for 25 s. A visit gets the saved answer instantly; if the answer is older it is shown marked as stale while a fresh one is built. A tap or a settings change makes the next Results fresh. A background loop keeps it warm every 10 s while Results was opened in the last 15 minutes, and pre-warms 4 s after start. Settled Kalshi results (yes/no never changes once settled) are remembered, which removes about 11 s of lookups per build.
- Page: reads time out after 25 s and show "Your Mac took too long to answer" with a Try again button; switching tabs cancels the other tabs' reads (money taps are never cancelled or timed out); a Results visit within 20 s of the last answer, with no tap since, does not re-ask; History draws 40 rows first with a "Show more" button (totals and counts still use every row).
- Nothing about money changed: same numbers, same buy/sell/sizing/cap/brake decisions, no new automatic action. Pause, rule 8 and the caps are untouched.

Measured on a 2,500-bet history, phone-like (4x slower CPU, 150 ms delay, 200 kB/s):

| | Before | After |
|---|---|---|
| Results build on the Mac | 13.1 s every time | 0.0 s when saved (first build after a restart still about 17 s, hidden by the pre-warm) |
| 3 Results + Live at once | 16 to 65 s | Results 0.0 s each, Live 3.9 s |
| First Results open | 16.4 s | 1.1 s |
| Settings right after Results | 11.7 s | 0.7 s |
| Back to Results | 0.4 to 0.6 s | 0.1 s |
| 11 fast tab switches: requests / settle | 16 / 12.8 s | 14 / 0.75 s |
| Stalled Results request | skeleton forever (40 s+) | Try again button at 25 s |

Review fixes (Opus review of PR #782; no buy, sell, size, cap or number on Results changed):

- An older saved Results copy is never shown as fresh. While the answer is the older copy, the page says "Showing results from N seconds (or minutes) ago. A fresh answer is on its way." (`S.stale.results`, drawn by `staleNote`) and keeps saying it through redraws until a fresh answer lands.
- The page's tap stamp (`S.actAt`) is also set when a tap finishes, so the 20 s "skip re-asking Results" shortcut cannot hide a tap that was still running when a Results read landed.
- The Mac's background Results rebuild stands aside while a tap is waiting for the account lock (`res_warm_due(now, res, waiting)`, same rule Live uses), so taps are never starved.

Tests: `tests/suite/test_results_lag.py`, `tests/suite/t_edge_results_memo.py`, `tests/suite/test_results_stale.py`.
