# Report on loss cuts that decided to sell but have no recorded sale (issue #175)

**Section:** Paper recorders / reports. Measure only.

- Some loss-cut shadow rows say the cut decided to sell (`acted=1`) yet no later sale was ever recorded, so existing reports skip
  them or score them wrong.
- New read-only tool `tools/loss_cut_acted_final_report.py` counts those rows and joins each to the combo's final settled result,
  which the shadow table already stores (`out`: won, lost, or void/never settled; empty until settled).
- It prints counts only: total with no later sale, how many settled won, settled lost, and unsettled/unknown (void counts as
  unknown), plus a `RESULT` line. No dollar amounts, account amounts, tickers or keys.
- A "later sale" is a `sold` row in `sell_log` for the same combo at or after the shadow row's time.
- It opens the history file read-only and makes no network request. A missing table or column counts as zero (with a note) rather
  than crashing. No gate, bar, sale, size or veto reads it; the existing `tools/loss_cut_state_report.py` is untouched.
- Test: `t_loss_cut_acted_final.py` (exact counts, later vs earlier sale, file untouched, missing table/columns, no tickers printed).
