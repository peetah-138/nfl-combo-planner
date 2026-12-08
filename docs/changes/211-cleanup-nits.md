# Cleanup of small follow-ups (issue #173)

**Section:** Behind the scenes (record-keeping, efficiency, safety). No change to what is bought or sold, and no new automatic money
movement. No dollar amounts anywhere in this note.

**Done**
1. Hedge "seen" records are queued and written by the watcher's flush, not inline (`hedge_seen_note`, `hedge_seen_tag`, `hedge_flush`).
2. The slate plan write moved off `odds.lock`: `slate_build` only fills the buffer; `_slate_flush` writes it from `shadow_flush` and `sale_outcomes`.
3. `sale_outcomes` now runs after `knob_pass` in the watcher loop (reordered only; no time budget was added).
4. `rs_own_refresh` reads only the last `RS["own_days"]` (120) days.
5. The chooser reads the self-sell set once per cycle.
6. A failed `ALTER` in the hedge table is retried every five minutes instead of being given up on.
7. `slate_resolve` marks plan rows that never settled and are over `SLATE_PLAN["void_days"]` (7) days old as `won=-1`.
8. `_slate_flush` is an upsert that keeps `won` and a `bought` flag of 1 (kickoff no longer wipes it).
9. The rank-shadow "bought" match compares legs as a set and `bets(first_seen)` has an index.
10. `tools/parity_report.py` caps the body size and the unzipped size of every answer (same cap as `cryptofair_report`).
11. `tools/slate_report.py` opens the log with a read-only URI (paths with spaces, `#`, `?` work).
12. The chooser byte-identical test now compares the globals as well and covers the fresh-offer and hedge paths.
13. The tick-in animation plays for at most 6 combos a paint; the keyboard focus lift now works outside the hover media query.
14. `t_fullslate_exit` has a control: the same roughly 8% ticket is sold when it is an ordinary combo with known identity.
15. The `fs_quote_gate` docstring names `fs_edge_needed(n)`.
16. A market-less buying/check claim stops freezing once its own week is over: this is release 174's `fs_claim_week_over` rule (no second timer added). While the week is live it still fails closed.
17. `fs_identity` prints one line an hour (no amounts) when identity is unknown because the history file is missing or erroring.
18. Standing-sell paths (`autosell_pass`, `retarget_one`, `place_take_profit`) skip a frozen full-slate ticket. They are dead today (`RESTING_SELLS_OK` is False), so nothing changes.

**Skipped:** none.

**Added after release 174 (display and text only):** the Settings line says "No full slate this week" only when the tries are used up or fewer than 6 games remain ahead (otherwise "not bought yet (reason)"); the Live card shows the full-slate policy reason once; the Settings skip reason for a failure before any order is a fixed plain sentence (the raw error goes to the log only); the `fs_claim_week_over` docstring says it ends Wednesday 00:00 Pacific; the Live screen keeps tracking the run-up high of a frozen ticket (`peak_note`). Item 16 now relies on release 174's `fs_claim_week_over` alone (the extra timer was dropped as redundant). The optional restart-mid-purchase change was not made.
