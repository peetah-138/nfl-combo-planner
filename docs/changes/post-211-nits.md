### Post-release-211 review nits (live entry brake record, audit trail)

**Section:** In-game trading S2 (`docs/claude/in-game-trading.md`) and the audit trail. Small follow-ups to #1369 and #1372; the stop logic, retry timing and combo edge are untouched.

1. `_audit_ltt` records the brake actually applied: `k=<ltt_brake_k, 2 decimals> n=<closed trades>` (a read-only call of the same pure function the sizing uses, pooled per strategy). It recorded the old halving (closed trades // 30) before. With `ltt_spring_off` set it still records the old halving, because that is what is then applied. Record only.
2. `audit_trail_pass` no longer keys sales by ticker alone. Only a real bet (`real`, `real#...`) gets a sale (paper and lab bets never sold on Kalshi), and only a sale made on the bet's own panel day or later, and before the next later day the same ticker was bought for real (`_audit_pick_sale`, pure).
3. `audit_trail_pass` returns 0 and writes nothing while the history size guard has paused the measure-only recorders (`dbg_record_ok()`, the #1307/#1321 pattern).
4. Release-notes 211 intro: the kill-switch sentence now says plainly that each switch is false by default (new behaviour on) and true turns the new behaviour off.

Tests: `tests/suite/t_audit_trail.py` section G and mutants (brake record, paper sale, sale day window, later re-buy window, size guard)..

The old-tally brake seed (`_ltt_seed`) is deliberately NOT changed: a first draft that spread wins through the seed loosened the brake on clearly losing old tallies, so it was dropped.
