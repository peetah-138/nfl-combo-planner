# Backlog round 154 (#697, #681, #684, #695 leftovers)

Display, wording, log and test only. No order body, amount, sale timing or full-auto limit changed.

- **#697:** `ScorePacer` counts are now under a lock. The Build loop reads live scores longest-unread league first, so the 36/min
  ceiling does not always starve the same league (default-age reads only; every trading guard still passes an explicit max_age
  straight through). **Wording for CLAUDE.md "Release 150: Faster server cadence" (release owner to fold):** replace "Kalshi call
  volume is unchanged (the account cache is not touched)" with "Kalshi account reads are unchanged (the account cache is not
  touched); public market reads and live-kick reads rise about 1.6x with the faster cadence."
- **#681/#684:** the Full auto card says why it stopped buying under the $2 minimum of loss room ("Taking a breather ..."). The view
  carries `loss_room` and `loss_room_min` for display only; buying still calls `_fa_loss_room` itself. `timing_log_pass` skips one
  bad older panel row instead of ending the fee-share count. A test pins `FA_LOSS_MARGIN >= 0.10`.
- **#695:** field motion goes still at `GAME_STALE_S` (20 s) for the game feed (item 1). Items 2, 3 and 5 were already done
  (#703, #709); item 4 skipped as told.
- **#697 already done:** `legTag` escapes, `soldSheet`/`bigWin` guard `Motion4`, `hedge()` guards a missing combo.

Not done (needs money review or a decision): #697 tick publish under `alock` (watch tap latency; no change made); #676 hold dropped when
the full-auto file is unreadable (full-auto hold); #681 sim check strengthening and counting open bets from earlier days /
manual Kalshi bets in the loss room (full-auto limit: `nfl_combo_planner.py` `_fa_loss_room` ~25661 and the open_stake sum ~24638);
`press.js` fbEnd haptics after an await (haptics are off for Pete; no-op).

Tests: `t_backlog_r154.py`.
