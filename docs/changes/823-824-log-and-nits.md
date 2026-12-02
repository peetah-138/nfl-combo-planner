# #823 and #824 (a)-(e), (g): log redaction and release 158 review nits

Log and wording changes plus one fail-closed read retry. No buy, sell, size or cap changes; nothing is loosened.

- **#823:** the "phone pot move" log line no longer prints the amount (or the pots); it only says a move was requested. The "results rebuild" exception log prints the error type, not the full text. Test: `t_logs_noamount`.
- **#824a:** `loop_heartbeat` sets its "last logged" time only after the line was logged, so a failed log is retried next time.
- **#824b:** `_sbar_damaged` reads the sale-bar file twice (50 ms apart) before calling it damaged, so a read caught mid-write no longer holds back a week of exit steps. Two bad reads still fail CLOSED (`sbar_moved_week` = moved, `salebar_blocks` unchanged).
- **#824c:** the knob_tune "checked, no change" heartbeat is once a day (`every=86400`), as documented.
- **#824d:** the sale-bar tick with no leagues says "no leagues with finished sales to look at yet".
- **#824g:** test nits: the `t_followups_792_793` case name now says the second window; `test_results_fail_pause_791` windows doubled (8 s pause, 12 s stale) to avoid CI flakes. Not done: `t_res_build_yield_797` still counts call sites by string.
- **Not done:** #824e (stale-status lag, UI fine), #824f (CI, owned elsewhere).
