# Early-cut and loss-cut records reach the database from the engine copy that queued them (issue #198)

**Section:** Selling (early-cut shadow #188 / #193) and State-aware loss cut (#171). MONEY-GATE: the learned early-cut verdict now reaches the live sell path.

**The bug.** The watcher loads two engine copies: `E` (the live loop; runs the loss checks, sells, `record_view`) and `H` (the odds engine;
runs `sale_outcomes`). Each copy has its own in-memory buffers. `_ecs_note` queued early-cut shadow rows and `_lcs_note` queued loss-cut state
rows in `E`'s `ECS_BUF` / `LCS_BUF`, but the only writers (`ecs_tick`, `lcs_flush` via `lcs_resolve`) run only inside `sale_outcomes`, which the
watcher only runs on `H`. So `early_cut_shadow` and `loss_cut_state` stayed empty. `ecg_gate()` was likewise only called inside `ecs_tick`, so it
filled `H`'s `ECG_CACHE` while the sell path (`more_prog_floor`, `ecg_cached`, smart-sell-more B) reads `E`'s, which stayed empty: the loss
check's progress floor was stuck at 50% no matter what the record said. The existing tests used one engine copy, which is why they passed.

**The fix.** New `shadow_flush(now)` in the engine, run for `E` by a new watcher thread `shadow_flush_loop` (every 30 s, its own thread: never
the live loop's, never under `odds.lock`, no network, never sleeps under any lock). It writes the rows THIS copy queued (`ecs_flush`, split out of
`ecs_tick`, which now calls it; `lcs_flush`) and refreshes THIS copy's early-cut verdict (`ecg_gate`) when it is older than 30 minutes (the
verdict stays good for `ECG["ttl"]`, 6 hours). It does not fill results (`leg_out`, `out`): `H`'s follow-up pass does that from the shared
database. Errors are swallowed; an unreadable table is the UNREADABLE verdict (every floor back to 50%).

**No double inserts.** Each row is queued in exactly one copy and leaves that copy's queue the moment a flush takes it, so `E`'s flush and
`H`'s follow-up cannot write the same row; both copies prune by age and row cap, which is idempotent. `lcs_flush`'s fallback insert only runs when the
first insert failed (nothing written). The other queue-and-flush pairs were checked: `SELLDEC` (flushes itself in the copy that queued), the
momentum shadow (own writer thread), `price_flush` and `_bp_flush` (self-called) have no cross-copy gap. The third copy `A` (the web app's copy; its display paths can run a loss check) now gets the same flush thread, so
nothing it queues is stranded either.

**What becomes live.** (1) The early-cut loosening #193 designed. The live floor is governed by the LENIENT bar of `ecg_gate_rows` (at least 20
settled would-cut rows in the league's played window, t 2.0, bootstrap low end above 5%, replay beats holding after fees), NOT the strict bar
(30 rows, t 3.0, 2.5%, results since the last step), which only the weekly stepper (`ecg_unlock_gate`) uses to approve a step. Making the live verdict
strict was judged too invasive for this fix (it would change what #193 shipped and its tests); instead a clamp (below) keeps the lenient verdict from
unlocking anything the strict gate never approved. For a league whose own record QUALIFIES on the lenient bar, the loss cut's and smart-sell-more B's
progress floor may step down 45 -> 40 -> 35% (never under 35%), only for a modelled win pick with a fresh two-sided narrow book where the live rule
says cut (`early_cut_live`), and only down to a value the stepper itself wrote (`lv`). Everything else (COLLECTING, FAILS, UNREADABLE, stale, another
league, no model, no book) stays at the 50% start.

**Clamp (review fix).** A saved smart-table (legacy) `sl_prog` is now never below `SL_DEFAULT["prog"]` (50%) in `stoploss_params` (every key in its loop: the bet's own key, the sport, then "all"),
`_knob_own_live` (smart-table fallback) and `_knob_sl` (display). Before, a legacy 40% could go live as soon as E's lenient verdict said QUALIFIES.
Only a stepper-written step may go under 50%.

**`loss_cut_state` now fills from E, so two more things go live per league.** The evidence-gated loss-cut veto (#171: `lcs_tick` / `_lcs_rows`) and
the Let-it-ride replay input (`lcs_replay_rows`) read that table; both were starved before. Their guards are unchanged: the shared evidence gate,
one row per pool and game, the kill switch, freeze, the brake, never on the Pi. Pause, the caps and the master switch still bind; nothing is bought and no
size or price changes. Until enough settled rows exist (the tables start empty) nothing changes at all.

**Tests.** `t_two_copy_flush171.py` (two engine copies on one database: before, the other copy's follow-up writes 0 rows and the verdict never
reaches the queuing copy; after, the queuing copy's own flush writes each row once, fills its own verdict and floor, throttles, and fails closed).
Also: the wiring is asserted by parsing the watcher (the flush thread starts on E inside `main()` and on A inside `webapp_main()`; mutant-checked), the
`leg_fracs` insert branch and the same pick queued in both copies are covered, and a legacy sl_prog of 40% stays 50% with a lenient verdict in both knob-switch states.
