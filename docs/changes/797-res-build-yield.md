#### Results rebuilds step aside for taps (#797)

Section: Speed. Timing only; no change to what Results shows, to the stale-copy rules (#802, `RES_TTL_S`, `RES_FAIL_PAUSE_S`, `RES_STALE_FAIL_S`) or to any money logic.

A Results rebuild holds the account lock through the account read and its closing step, and a tap that arrived during a rebuild pass queued behind it, so the app could feel slow while Results rebuilt. The background rebuild (`res_build`, `api_results_work`) now calls `res_yield` before each pass, before the account read and before the closing step: while a tap is waiting for the lock (`ACT.waiting`) it pauses in 50 ms steps, for at most `RES_YIELD_S` = 2 s per step, so the tap takes the lock first and the rebuild is never starved. The warm loop already skipped starting a rebuild while a tap waited; this covers a rebuild already running. Test: `t_res_build_yield_797.py`.
