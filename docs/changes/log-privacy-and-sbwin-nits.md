# Log privacy leftovers and #891 review nits

**Section:** Logs / Autopilot (docs and tests)

Display, log and test only. No decision, price, bar or money-movement change.

- The decision log's "REAL OFFER not asked" and "REAL OFFER asked" lines no longer carry numeric dollar fields: `est`/`bar`
  became `est_vs_bar` (a ratio of the estimate to the sell bar) and `offer`/`bar` became `offer_vs_bar`. The sale record's `est`
  (the estimate the sale was held against) became `est_vs_offer`, a ratio. In the flex cash-out text the "under the first
  offer" amount is gone ("under the first offer: why"), since that text is also logged as the note.
- `t_log_no_dollars` now also scans `log_decision` calls and the flex text for these fields; `t_logdisplay` and `t_realoffer_227`
  follow the renamed fields.
- #891 nits: `explore-floor-sbwin.md` no longer says a non-finite `win` makes a league take no step (the loader drops those rows) or
  that the floor "starves" results (it is a cap: never cut more than 85% of hold buys); the per-league fail-closed test now picks the
  league by its key instead of `len(rs) > 250`.

Open question: other logged dollar fields remain (not changed here): the "real offer for ..." exit-price lines in
`watcher/combo_watcher.py` (allowlisted in the test), the sale record's `offer`, `cut_off`, `loss_cut.offer/cost`, `first_offer`
and `tries[].offer`, the loss-cut clock-retry skip records' `offer` (they feed the sell-decline research rows), and the sold
note "cashed out for about ...".

ROADMAP: none
