# Remove the dead Full auto per-pass cache (cleanup after release 181; no behaviour change)

**Section:** Selling

Since release 181 (docs/changes/258) `chooser_grad_act_ok` cleared the sell pass's remembered Full auto answer before every act-time check, so the per-pass cache was never used. Removed: `FA_PASS`, `_fa_pass_begin`, `_fa_pass_end`, `_fa_check_pass`, the `try` / `finally` that opened and closed it around `auto_sell_now`'s candidate loop, and the line that cleared it after a hedge. `chooser_grad_act_ok` now calls `fa_check(paused=trading_paused())` directly and uses the answer from that call (no shared state to re-read).

Behaviour is identical: every act-time check (the hold-veto's and the trial approval's) does a fresh full `fa_check`; Pause and the daily cap are still checked first; any error (including an unreadable Full auto state) still refuses ("the trial limits could not be read"). No dollar amounts, thresholds or settings change.

Tests: `t_post180_cleanups.py` (section 5 now asserts a fresh read per candidate and that the cache is gone), `t_post181_followups.py` (two consecutive checks each call `fa_check`; an exception refuses). The release owner can drop the stale `FA_PASS` paragraph in CLAUDE.md (release 181 notes) when folding.
