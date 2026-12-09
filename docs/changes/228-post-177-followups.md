# Post-177 follow-ups (issue #228; display, report and wording only)

**Section:** Live page (Smart check line), Fair prices and data (chooser report), Full auto card wording.

- **Smart check respects the per-game cut/hedge switch.** `live_view` now carries `ch_cuthedge` next to `ch_sell`: true only when
  `chooser_cuthedge_on()` (the `chooser_cuthedge` switch, shared across processes) is on, this copy is not the backup and Full auto is on.
  `smartCheckLine` in `watcher/spa/live.js` says "Smart check says cutting the loss / hedging looks better, but per-game
  cutting/hedging is turned off" when it is `false` (an older payload without the field keeps the old wording). Display only: no order,
  gate, price or switch changes.
- **`tools/chooser_report.py` splits scored rows by `bid_src`**: "probe quote" rows (the bid came from the offer probe) versus real offers
  and older rows, as a text line and `RESULT chooser_bid_src scored= probe= real=`. Read-only, counts and percents only.
- **`FAL_NOT_WIRED` wording** for the slate allocation practice run no longer says nothing reads its pass mark: with `slate_feed` on, the
  feed reads it (only in a league whose slate gate says QUALIFIES).
- **Test:** `t_card_verdict.py` (the "ALL OK" line is now last; new `ch_cuthedge` check), `test_card_verdict_line.py` (cut and hedge with the
  switch off and on), `t_chooser_report.py` (the split).
