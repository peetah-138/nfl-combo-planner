# Slate PR 4b: slate-aware managing, hold-back only (`slate_manage_live`, OFF by default)

**Section:** Weekly football slate

The roadmap line said slate-aware managing waits on `slate_manage_gate` qualifying for a league and action. This PR is the most conservative live reading of that: the slate's own record becomes an extra condition the chooser must meet on a held slate piece. It can only HOLD BACK a chooser action. It never adds a sale, hedge, cut, double down, buy or size, and never changes a price.

- Switch `slate_manage_live` (strict shared flag, default OFF; CFG default, `SHARED_KEYS`, `WATCHER_SYNCED` and the watcher's two key lists; no settings-page toggle, same as `slate_manage`). Off = `sml_ok` answers True at once and every path is byte-identical to before.
- Switch on: for a bet that is a bought piece of this week's slate (the allocator's memory, same lookup as the recorder), `_chooser_allowed` (sell, cut, hedge, graduated exploration included) and both double-down paths (`chooser_dd_pick`, `chooser_dd_act`) require `slate_manage_gate_all[(league, action)] == QUALIFIES`, copied into memory by `sml_refresh` (from `chooser_tick`, at most every 10 minutes, only with the switch on; reads the history file only). A held-back piece is left to the old fixed rules.
- Fail closed: a refresh older than 6 hours, an unreadable switch, a busy allocator lock, a junk verdict or any error holds the piece back. A bet that is not a slate piece is never affected.
- Everything else still binds on top: the chooser's own league gate or exploration share, Full auto, Pause, the daily cap, the outer limits, one try and no Flexible price. The per-game decision (`combo_decide`) is unchanged and stays state-aware; no fixed bar or clock was added.
- Pacing: the slate record is the existing evidence gate (one episode per ticker, fixed by-bet and by-game-day holdouts, 3+ days, strict bar for hedge and double down). Nothing new was loosened.
- Hourly console line `slate_manage_live: chooser actions held back for slate pieces so far: ...` (counts only, no dollars).
- Money movement: none new. Because the only effect is to suppress chooser actions on slate pieces when the switch is on, it is a tightening. Still reviewed as a money-path change (it sits in `_chooser_allowed`).
- Not done (deliberately): no slate-specific sizing, no buying or re-pricing from the slate, no display change (the Live card line still reads the league gate).

Tests: `t_slate_manage_live.py` (off identical, slate vs non-slate, per league and action, stale, busy lock, junk verdicts, cannot add an action, refresh, wiring scans).

## Follow-up: one decision per pass (race fix, before the switch is ever turned on)

When `chooser_grad_overrule` said "sell" it silenced the fixed rule, then `chooser_live_pick` (or the cut pick) called `_chooser_allowed` again; with the allocator lock busy that second call was held back, so nothing sold that pass. `sml_ok` now remembers each definite answer per (bet, action) for 30 seconds, so both calls agree. A "cannot tell" (busy lock) answer is still held back and is not remembered. Test: `t_slate_manage_live.py` section G (fails on the previous code).
