### Live entry trade: total-time cap under the stop line (`ltt_maxhold_off`)

**Section:** In-game trading S2 (`docs/claude/in-game-trading.md`), the live entry trade stop from #1369. MONEY path.

The stop sold after the bid had stood under the stop line for `stop_wait_s` (20 s). Every bounce back over the line cleared the stop memory (including `first`), so a bid that flapped across the line restarted the 20 s clock each time and could sit under it for far longer in total.

Now each held position keeps a running total of the time its readable bid has spent under the stop line (`LTT_ST["under"]`, `ltt_under_add`, sample and hold: a look that finds the bid under bills the time to the next readable look, one gap capped at `stop_step_cap_s` = 30 s). The total survives bounces. When it reaches `stop_max_s` = 60 s (3 x `stop_wait_s`) and the bid is under the line on that look, the stop sells (reason `stop (under the line for 60 s in total)`) through the same IOC ladder, skipping only the confirmation gate. An unreadable book neither bills nor erases. The total is in memory: after a restart it starts again and the old 20 s rule still applies.

Unchanged: the deep stop (30c), the IOC ladder, retry timing (6 s stop retry), the 20 s rule, the blind sale. Choppy-stop extra book reads were not touched (the ladder's fresh read is part of its safety).

New kill switch `ltt_maxhold_off` (default False = cap on; True, junk or unreadable = the old rule; the backup Pi never runs it). Registered in `SHARED_KEYS`, the engine `WATCHER_SYNCED`, the watcher `SYNCED` and `SET_KEYS`, the settings page and the CFG defaults plus the engine `switch()` row. Also off when `ltt_spring_off` is set.

Tests: `tests/suite/t_ltt_spring.py` section J (switch, accounting, flapping end to end, unreadable, restart, switch off) and mutants.
