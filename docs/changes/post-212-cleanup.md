# Post-212 cleanup (review nits from #1376, #1378, #1380)

Small follow-ups. Nothing here changes what is bought or sold except where marked "stricter".

- **Live entry trade total-time cap (#1378).** `ltt_prune` now also drops the `LTT_ST["under"]` account of any trade that is no longer `held`
  (closed by `ltt_reconcile`, a `check` resolution or a settlement, none of which pass through `ltt_manage_held` again). Memory only, no
  state-file write, no trade decision reads it after the trade is gone. `t_ltt_spring.py` section J: the last mutant ("account kept for a
  position no longer held") now actually runs both functions and must be caught, a new test and mutant cover the prune, and the "brief dip every
  30 s" test now asserts the exact billed total (10 dips x 5 s = 50 s, no sale) instead of `got is None or got > 60`.
  Known gap, by design: one gap between two looks is billed up to `stop_step_cap_s` (30 s) so a single quiet stretch can bill up to 30 s while
  nobody was watching the bid (the cap is 60 s in total, so it takes two such gaps).
- **Smart sell more, fresh re-price (#1380).** After `fresh_single_sale` re-prices the order, a smart-sell-more sale (path A/B) now (1) logs `net`
  from the fresh bid (log only) and (2) checks `more_cap_blocks` again on the fresh offer, because the daily cap adds up the logged (fresh)
  offer. The saved-offer cap check before the read stays, so this can only ADD a block (a dearer fresh price), never loosen the cap.
  The "fresh price check" skip row now logs the fresh bid, ask and offer it saw (`fresh_single_sale` returns the fresh book's bid/ask on a
  skip; the saved ones when the book had no bid). The duplicate `_saved_bid = bid` is gone and the stale comment is fixed: the fresh offer
  can be higher or lower than the saved one; the floor and sale-bar re-checks make the result stricter only.
- **Fresh sale spring cost line (#1380, N2).** `single_sell_reason`'s spring cost test (`q_spring`) uses Kalshi's per-order rounded fee
  (`single_fee(bid, whole contracts)`); its profit floor uses the plain fee. `fresh_single_sale` now matches the spring cost test: the
  "under what was paid" line uses the per-order rounded fee (up to about 1c more fee on a small order, so it can only skip a sale that
  the plain fee would have let through a cent short of cost). The floor line is unchanged (plain fee, like `single_sell_reason`'s floor).
  Tests: `t_fresh_sell.py` (B3, B4, D5, D6 and four mutants).
