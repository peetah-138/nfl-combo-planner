# Post-185 follow-ups to the live entry trade (S2)

Small fixes from the release 185 review. No new automatic money movement: nothing here sends, sells or adopts anything.

- A buy whose order could not be found after the wait is only marked skipped when nothing is held on that market. If a position is there, it stays in "check" (never adopted from the position alone, never resent).
- When a doubtful buy becomes "unclear" (the order is over and Kalshi gave no fill count), its panel item now leaves the open states too, so it no longer holds one of Full auto's open slots for days. Its stake still counts toward today's loss through the trade record, and it is still left out of the tally.
- The scan stops after an "error" result, since an order may have gone out; it no longer tries a second candidate in the same pass. Ordinary skips still let the next candidate look.
- Unclear trades are dropped from the small state file after 30 days (other finished trades keep going after the usual keep time).
- Plain wording when the marker could not be written: "could not be recorded, so nothing was bought".

Tests: `tests/suite/t_live_entry_trade.py`, section 15 (each money-path check fails on the old code).
