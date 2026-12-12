# Post-197 cleanup

**Section:** Full auto (cell skip), Live page, Settings

Small follow-ups to release 197. Nothing here adds a buy, resizes a stake or loosens a limit.

- **Cell skip, undated rows (`cell_verdict`).** Dropping undated rows can make the skip fire MORE than before (25 dated losers hidden by 20 undated winners now skip); it only leaves out more bets. The t-value part can only skip less.
- **Cell skip detail (`cell_verdict`).** A ledger row with no closing time no longer counts toward the 20-bet or 5-day minimum and is no longer kept outside the 90-day window (it was used as a day of its own); undated rows are dropped. With 5, 6 or 7 closing days the day-clustered range uses the one-sided 95% t-value for that many days (`CELL["t95"]`: 2.132, 2.015, 1.943) instead of z = 1.645. A t-value is never below z, so the upper end can only move up and a cell can only be skipped less often, never more. Eight or more days keep z. The `cell_skip_off` comment in the CFG defaults now says what the rule is (one-sided 95% upper bound under -2%).
- **Settings words.** "Turn off the losing-cell skip" is now "Turn off skipping losing bet types"; "a cautious range that is still under zero" is now "a record that is still clearly losing even allowing for luck".
- **Share sheet Done (`moments.js`).** Done restored the saved HTML of the closed-bet page but not its event wiring or its page id, so the value chart could no longer be dragged or arrow-scrubbed. It now saves and restores `S.comboOpen` and the push layout and calls `wireScrubs` on the restored sheet.
- **Keyboard readout (`charts.js`).** The value chart's reading box stays `aria-live="off"` for a finger and turns `polite` while the chart has keyboard focus (`vcLive`, on `:focus-visible`), so screen readers hear each arrow-key point.
- **Logging.** The panel's look-ahead error line (`build_panel`) logs only the error type, not the message. No balances or amounts are logged.
- **Tests:** `t_cell_skip.py` (B10 to B17, mutants E9 and E10), `test_share_scrub_ui.py` (Done then drag and arrow keys; reading box silent for a finger, polite for the keyboard).

ROADMAP: none
