# Per-game chooser, part D: DOUBLE DOWN (buy more of a combo already held)

**Section:** Selling and hedging (Full auto). Adds one more per-combo chooser action. **It is OFF by default and nothing turns it on by
itself.** No dollar amounts anywhere in this note, in the app, in the phone message or in the logs.

**What it is.** For a combo you hold, with every pick still to play and a game in play, the chooser can now also say "buy more of the same
bet". The rule looks FORWARD only. What was already paid for the contracts held is sunk and never enters it, so a price that fell below
what was paid is no reason to buy (that would be averaging down on a sunk cost), and a price that rose is no reason not to. The only
question is whether ONE MORE contract is worth more than its all-in price from here: the risk-adjusted chance of the bet times its payout,
less the price after fees, must be MORE than the usual 5-cent margin (a tie holds) and the chance must be at least 10 percent
(`DD["min_q"]`). The combo's own chooser decision must also be HOLD (nothing else beats holding). It is judged in cents per contract.

**How it turns on (it does not turn on by itself).** Settings > Selling > "Per-game double down (Full auto)", the switch
`chooser_doubledown` (default off, read strictly: only true, "true" or 1 is on; any malformed value is off). It also needs Auto cash-out on,
Full auto on and the record-only rows (`chooser_shadow`) on, because those rows are its evidence. Even then, a league acts only after its OWN
double-down record passes the strict bar (below). Turning the switch off at any time stops it; the rows keep being recorded.

**The evidence gate (per league, this action's own rows only).** Read from `live=1` rows of `would_do = DOUBLE_DOWN` and nothing else. At
least 30 settled episodes (`DD_MIN_N`), t of 3 or more (`KNOB_EVIDENCE_STRICT`), train AND holdout both gaining, bootstrap low end over
zero, and episodes on at least 3 different days. The read must be under 6 hours old and fails closed (an unreadable table or a missing read
leaves nothing live). Real double downs write an acted row scored on the price actually paid against not buying, so a bad run pulls the
record back under the bar. Double-down rows are never seen by the SELL, CUT or HEDGE gates (`chooser_gate_rows` only counts them when its
own action is asked for), and theirs never read those.

**Rule version.** Rows carry `rule_v` (now 3, `DD["rule_v"]`). The gate (`chooser_gate_rows`, so also the live refresh) reads only
`DOUBLE_DOWN` rows of the current version; rows with no version or an older one (recorded under the first, averaging-down rule, or at an
unrealistic price, or before the in-play rule and the quote-fee fix) are never evidence. Only rows from a game IN PLAY count ("live" on a row means in play, not the live-money flag): the shadow records nothing pre-game, the act only runs in play, and the gate and the live refresh skip any double-down row that is not in play. The database column is added to older databases on start.

**Record-only rows.** `chooser_cycle` records a `DOUBLE_DOWN` row (behind `chooser_shadow`, not behind the new switch) for a held, unhedged
combo that has not already been doubled, whose estimated ALL-IN price would pass the rule above. Once per ten-minute gap per combo. The
estimate (`_chooser_dd_ask`) is the open picks' board prices multiplied (the same board prices the quote ratio is measured against), times a
multiple, plus Kalshi's own fee and a small pad. The multiple is learned from the existing quote record (`combo_buy_ratio.json`, written by
`get_offer` through `note_buy_ratio` for EVERY readable quote, before the cut-off is looked at, so expensive quotes that were refused count
too): the median of what real quotes cost over the board product, for the same number of picks, never under 1.0 (with an even count, the middle that gives the HIGHER price multiple), used once at least 8
quotes are known. With fewer it fails toward collecting: a conservative default markup of 12 percent. The fee is always added (the quotes
are priced before it), so a row is only recorded when the bet still looks good at a pessimistic price. Nothing learned by the first version of
this record (`combo_buyratio.json`) is read. Scored later as one more contract bought at that price against not buying it
(`100 x outcome - price`). **Scoring is settlement-only:** it assumes the extra contract is held to the end and ignores the fee and price of
any early sale, and a real double down is scored the same way on the price actually paid. That is the intended comparison (buy and hold vs
not buying), but early-sale fees are not in the record.

**Safety rules (all re-read right before the order).**
- Its OWN small daily limit (`DD["day_cap"]`, 2 tries a day, `dd_today()`): double downs are not counted in the shared automatic-sale cap
  (`sold_today`), so one can never use up a slot a stop-loss or cut needs.
- Counts toward Full auto's room, spend, open-bet count, loss limit, brake, Pause, hands-off and outer limits: the new bet is a
  `real#dd` panel bet recorded in Full auto's own book before the order, sized by the same sizing code, and never above the original stake.
- One try, never retried. A marker file (`combo_doubled.json`) is written BEFORE the order; a combo with a marker is never doubled again.
  An unreadable or malformed marker means "already doubled" (fails closed). An unknown outcome is marked "check", logged and never retried.
- Never on a hedged combo, a full-slate or frozen ticket, a combo with a sell order resting, or one already being sold, hedged or worked on
  (a pending or unknown buy or sell). The whole position must still be held and the combo must still be a plain Full auto bet whose picks are
  all still open.
- Needs a fresh score and a two-sided book on every open pick, live prices for every pick, and the fresh chance.
- Judged again on Kalshi's REAL quote inside the buy (`chooser_dd_quote_gate`): the quote must be for the market already held, and at the
  real all-in price (the quote is priced before Kalshi's fee, so the fee is added to it; the added fee is also what the evidence row records) its forward value must still be more than the margin. Otherwise nothing is bought and the quote is
  dropped. The try still counts as used.
- Checked again at the moment of the order: the marker, `can_trade`, the cap and the guards all sit before the account is read, and the
  panel claim refuses an item already on the book (checked, not assumed).
- The log lines are `doubled`, `double check` and `double failed`; only `doubled` and `double check` count toward the double down's own daily limit (a refused or failed try does not, though it still uses the combo's one try); none are sales. The phone
  message is plain words ("bought more of <combo>"), never an amount.

**Where it sits in the sell pass.** `auto_sell_now`: after the hedge pick, only when no cut and no hedge was picked. A double down never
goes on top of a sale or a hedge in the same pass.

**Files.** `nfl_combo_planner.py` (the DD block after the cut/hedge block, hooks in `auto_sell_now`, `_buy_panel_bet`, `chooser_cycle`,
`chooser_did_note`, `chooser_resolve`, `chooser_gate_rows`, `chooser_live_refresh`, `chooser_live_gate`, `sold_today`; new `ev_dd` column),
`watcher/combo_watcher.py` (the switch is synced and settable, a line shows its state), `watcher/spa/settings.js` (the row and its line),
`tools/chooser_report.py` (double-down rows are not counted as disagreements).

**Tests.** `t_chooser_doubledown.py` (new): registration, the strict switch, the pure decision (price up but still worth it buys; price below what was paid but not worth it holds; margin, tie, zero value, chance floor, sunk cost never changes the answer), the rule version, the learned buy ratio and the all-in ask, the own daily limit, the gate, scoring,
shadow rows, every guard through a fake Kalshi with zero orders, the one-try marker, the quote gate, the full order path, order of events,
Full auto limits, and the sell pass with the switch off (zero orders, identical to a failing gate). A mutation script (123 mutants) breaks
each rule in turn; every mutant is caught, none dropped (the act-time marker, `can_trade` and asked-stamp guards are pinned by their own tests).
