# Live entry trade: per-trade brake, smarter stop, cooldown, stop regret (issue #1367)

**Section:** In-game trading S2 (`docs/claude/in-game-trading.md`, live entry trade)

MONEY-GATED: reviewed by Opus before merge. Audit of 12-11..12-18: the live entry trade (E3 cells) lost 8 of 8 live trades (NHL 4, NCAAMB 4). All exited by the 15c stop,
average -34c a contract on an average cost of 66c. Stops filled 16-32c under entry (one IOC at the bid on a thin book), 3 of the 8 picks then won, and the same
tickers were re-entered after unfilled takedowns. The old brake (halve per 30 closed trades while the net is negative) never acted.

New kill switch `ltt_spring_off` (default False = new behaviour on; True, junk or unreadable = exactly the old behaviour; the backup Pi never runs it). Registered in
SHARED_KEYS, WATCHER_SYNCED, watcher SYNCED, watcher SET_KEYS, settings.js `tgl` row and DEFAULTS + the engine `switch()`.

- **Brake** (`ltt_brake_k`): every closed live trade counts at once. Over the last `brake_n` (12) closes inside `brake_s` (3 days), while their net is below zero,
  k = (losses - wins) / 3 halvings, capped at `brake_max` (3), taking the larger of the league's own and the pool of every league on the same strategy
  (`ltt_pool_tally`). Eight straight stop-outs is about 2.7 halvings. It recovers with wins and with time. It never reaches zero: the sizing-off path floors the
  share at `explore_frac` (3%), and the sized path keeps its existing `hard_min` / `slice_lo` floors. A pre-spring tally is read once as its totals
  (`_ltt_seed`, losing records only). `ltt_tally_add` keeps the `recent` list.
- **Entry tightening**: a spread cap (`entry_spread_c`, 4c) in `ltt_signal_ok` and a fresher book (`book_age`, 3 s) for entries.
- **Stop** (`ltt_stop_gate`, `ltt_exit_ladder`): the plain stop rule (bid at or under entry - 15c) still decides WHEN to look. Then a drop of 30c or more sells at once;
  otherwise `stop_need` (2) reads at least `stop_gap` (3.5 s) apart inside a `stop_spread_c` (5c) two-sided quote must agree, a wide or one-sided quote resets the
  count, and a stop that has stood `stop_wait_s` (20 s) sells whatever the quote looks like (a guard that can wait forever loosens itself). An unreadable or one-sided book never clears the stop's memory (only a readable bid above the stop line does) and confirms nothing, but the stop's clock keeps
  running: once it has stood 20 s and the book still cannot be read, the stop sells blind: it goes through the same IOC ladder as any stop, priced from the last bid read, steps down up to 4c after refused ladders, and repeats every 6 s until it fills.
  Restart note: the stop memory lives in process memory only, so after a restart a stop in progress starts a fresh 20 s clock; the fast 6 s retry itself comes from the trade's recorded `exit_why`, so it survives a restart. The sale is a short IOC ladder: one try at the middle of the gap when it is 3c or wider, then a FRESH book; if the bid has climbed back over the
  stop line the rest stays held, else the rest sells at the fresh bid (stepping down at most 4c after earlier refused ladders). A refused stop looks again after
  `stop_retry_s` (6 s) instead of 30 s. Pause is re-read between steps and an unknown outcome (`check:`) stops the ladder and is never resent.
- **No resting stop**: V2 refuses resting reduce-only orders and a resting sell would be a plain ask that can open a NO position, so every step is IOC.
- **Cooldown** (`ltt_cooldown_left`): after a stop-out the market rests `cd_base` (5 min) + `cd_per_loss` (40 min) x the share of the stake lost, times the number of
  stop-outs there that day, capped (`cd_cap` 1 h per stop, `cd_day_cap` 2 h). After an unfilled takedown it rests `unf_base` (60 s), doubling per repeat inside 30 min,
  capped at 10 min (`ltt_finish_entry` now stamps `done_at`). It only delays entries (`ltt_scan`, `ltt_floors`), never an exit.
- **Stop regret** (`ltt_regret_pass`, record only): once a stopped market settles (public `_market_results`, every 5 min, within 12 days, before `ltt_prune`) the
  trade gets `held_result` and `stop_saved_c` (cents a contract the stop saved vs holding to settlement; negative = it cost), the tally gets `stops_n`,
  `stops_won`, `stops_saved_c`, and a "live stop regret" decision row is written with no amounts. `ltt_regret_summary` reads it for audits. Nothing trades on it.
  Closed stops also record `stop_bid_c`, `stop_level_c`, `stop_spread_c`, `exit_avg_c`, `stop_post` (live posterior if readable).

Review notes: the brake can let the live share rise above the old sizing when the lifetime tally is negative but the recent 12-close / 3-day window is clean (intended recovery), and the 3% exploration floor means a small live share continues where the old code would have stopped.

Known gap, not widened here: `ltt_evidence` scores E3 on hold-to-settlement (`settle_net_c`), but live trades apply the 15c stop the shadow record never priced in,
and `live_entry_shadow` has no stop-path column. The regret record is the first data to judge that; a posterior-gated stop is a separate decision.

Tests: `t_ltt_spring.py` (registration, brake, stop gate, ladder, cooldown, regret, an end-to-end `ltt_manage_held` section, a numeric sized-path section, and mutants that run the mutated functions); the existing `t_live_entry_trade.py` and `t_ltt_sizing.py` still pass.

ROADMAP: none

Note: the 6 s retry follows the trade's recorded `exit_why`, so while it still reads "stop" a non-stop exit (horizon, retrace, state event) may also go out at +6 s instead of +30 s; that is harmless (it is one more look, never a second order while one is working).
