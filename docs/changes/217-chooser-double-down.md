# Per-game chooser, part D: DOUBLE DOWN (buy more of a combo already held)

**Section:** Selling and hedging (Full auto). Adds one more per-combo chooser action. **It is OFF by default and nothing turns it on by
itself.** No dollar amounts anywhere in this note, in the app, in the phone message or in the logs.

**What it is.** For a combo you hold, with every pick still to play and a game in play, the chooser can now also say "buy more of the same
bet". It does so only when buying one more contract at the current price is worth something after fees AND beats simply holding by more than
the usual 5-cent margin (a tie holds). Like every chooser action it is judged in cents per contract on its own numbers.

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

**Record-only rows.** `chooser_cycle` records a `DOUBLE_DOWN` row (behind `chooser_shadow`, not behind the new switch) for a held, unhedged
combo whose estimated price (the open picks' board prices multiplied plus one cent) would have beaten holding. Once per ten-minute gap per
combo. Scored later as one more contract bought at that price against not buying it (`100 x outcome - price`).

**Safety rules (all re-read right before the order).**
- Counts toward Full auto's room, spend, open-bet count, daily cap, loss limit, brake, Pause, hands-off and outer limits: the new bet is a
  `real#dd` panel bet recorded in Full auto's own book before the order, sized by the same sizing code, and never above the original stake.
- One try, never retried. A marker file (`combo_doubled.json`) is written BEFORE the order; a combo with a marker is never doubled again.
  An unreadable or malformed marker means "already doubled" (fails closed). An unknown outcome is marked "check", logged and never retried.
- Never on a hedged combo, a full-slate or frozen ticket, a combo with a sell order resting, or one already being sold, hedged or worked on
  (a pending or unknown buy or sell). The whole position must still be held and the combo must still be a plain Full auto bet whose picks are
  all still open.
- Needs a fresh score and a two-sided book on every open pick, live prices for every pick, and the fresh chance.
- Judged again on Kalshi's REAL quote inside the buy (`chooser_dd_quote_gate`): the quote must be for the market already held, and at the
  real all-in price its value must still be positive and still beat holding by the margin. Otherwise nothing is bought and the quote is
  dropped. The try still counts as used.
- The log lines are `doubled`, `double check` and `double failed`; they count toward the daily automatic cap but are not sales. The phone
  message is plain words ("bought more of <combo>"), never an amount.

**Where it sits in the sell pass.** `auto_sell_now`: after the hedge pick, only when no cut and no hedge was picked. A double down never
goes on top of a sale or a hedge in the same pass.

**Files.** `nfl_combo_planner.py` (the DD block after the cut/hedge block, hooks in `auto_sell_now`, `_buy_panel_bet`, `chooser_cycle`,
`chooser_did_note`, `chooser_resolve`, `chooser_gate_rows`, `chooser_live_refresh`, `chooser_live_gate`, `sold_today`; new `ev_dd` column),
`watcher/combo_watcher.py` (the switch is synced and settable, a line shows its state), `watcher/spa/settings.js` (the row and its line),
`tools/chooser_report.py` (double-down rows are not counted as disagreements).

**Tests.** `t_chooser_doubledown.py` (new): registration, the strict switch, the pure decision (margin, tie, zero value), the gate, scoring,
shadow rows, every guard through a fake Kalshi with zero orders, the one-try marker, the quote gate, the full order path, order of events,
Full auto limits, and the sell pass with the switch off (zero orders, identical to a failing gate). A mutation script (89 mutants) breaks
each rule in turn; every mutant is caught (four were dropped as equivalent: a second layer makes them behave the same).
