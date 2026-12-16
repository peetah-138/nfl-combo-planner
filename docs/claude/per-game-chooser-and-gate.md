# Per-game chooser, offer probe and gate

_Moved verbatim from `CLAUDE.md` (the product section). Smart check card, offer probe, chooser gate hardening, DOUBLE DOWN, commodity window log, per-game sell/cut/hedge in Full auto, shadow slate allocation. Index: `CLAUDE.md`._

### Live card shows what the per-combo chooser says: Smart check (#1044, #226; display only)

The Live card showed only the old fixed-line text ("Take profit: waiting, win chance 21% is below the 50% needed", "Loss cut: off (this league hasn't earned it yet)") and the HOLD badge, so it looked as if full auto still ran on fixed lines. The per-combo chooser (`combo_decide`) decides for every combo, but its answer was never shown.

- **New `card_verdict(t, h)`** (engine, next to `chooser_live_gate`): for a held combo that is in play, runs `combo_decide(_chooser_inputs(t, h))` and returns `ch_verdict` (`hold`/`sell`/`cut`/`hedge`, or empty when not in play or unreadable), `ch_reason` (its plain words) and `ch_gate` (the league has passed the evidence gate for that action). Memory only: no fetch, no write, no counter, no log; wrapped so it never raises. `live_view` adds the three fields to each card (full-slate and frozen tickets do not get them).
- **Card (`watcher/spa/live.js`, `smartCheckLine` and `ssLines`).** A "Smart check:" line leads the smart-sell block: "holding for now — selling would not beat holding by enough", "no buyer offer to compare yet", the chooser's own reason otherwise. If the chooser would sell/cut/hedge but the league has not qualified: "Smart check would sell, but this league has not earned live selling yet". Qualified but the app is not selling this one: says so. The old rule lines stay underneath, smaller, each labelled "Old rule:". With no verdict (pregame, unreadable) the card is unchanged.
- No change to any order, gate, price, setting or selling behaviour. No dollar amounts of the account; only cents per contract.

Tests: `t_card_verdict.py` (engine), `test_card_verdict_line.py` (page).

### The chooser gets a real price to compare with: offer probe (#1045, #227; record only, default ON)

Record only. Nothing is sold, accepted, sized or priced differently by this change.

**The problem.** The per-combo chooser only gets a bid when a real Kalshi offer is on hand, and a real offer is only asked for when the
combo's estimate clears the old smart-sell bar. A combo at about a 21% win chance never clears it, so every row said "holding: no real offer
or hedge to compare with", the chooser could never say SELL or CUT, no row could ever be scored, and no league could qualify.

**The fix.** `chooser_offer_probe` runs once per auto cash-out pass, just before `chooser_cycle`, and asks Kalshi for ONE price on ONE held
combo that is in play and due for a row. The answer fills `bid_c` and `slip` on that row (`_chooser_inputs(..., probe_ok=True)`, passed only by
the record-only `chooser_cycle`), so `chooser_resolve` can score it once the game settles. `rules_did` stays HOLD: the old rules never saw it.

**Is a request a pure read? No.** Verified in the code and in Kalshi's docs (create-RFQ and rate-limit pages):
- Creating a request is a write that market makers can see, and it is in the same write bucket as orders. Kalshi notes that creating a
  request "can cost more for accounts that create a large number of RFQs and rarely accept a quote", which is why the probe is throttled hard.
- It commits Pete to nothing: a price becomes a trade only when the requester calls accept, which the probe never does. The probe also
  withdraws its own request in a `finally` on every way out (a price, no price, a refusal, any error), so nothing is left open for a maker
  to fill. The withdraw itself is a request and can fail (a dropped connection): then the request simply lapses on Kalshi's side, and the
  probe's open-request read keeps later probes off that market until it does.
- **Tap race.** If Pete taps Cash out while a probe's request is open (a few seconds), his tap deletes every open request on that market
  (including the probe's) and sends its own; the probe's later withdraw is then a harmless 404. A probe never runs while a tap is mid-sale,
  and it aborts if ANY request of Pete's is already open. Kalshi allows one open request per market, so a second would be refused anyway.
- A probe's refusal (even a region-looking 403) has its own refusal scope: it never starts the account-wide sell hold that blocks automatic
  sales, never shows Pete a failed-tap message and never clears a real hold.
- The normal `get_cash_offer` first deletes every open request of Pete's on that market and teaches the learned discount. Probe mode
  (`get_cash_offer(t, probe=True)`) does neither: it reads Pete's open requests and aborts without sending anything if any exist, never
  writes the offer to `MINE["cash"]` and never calls `note_discount`.

**Where the offer lives.** `MINE["ch_probe"]`, never `MINE["cash"]`, so Sell now, the plan, the nudge and every sale loop cannot see it.
Only the record-only cycle reads it. The live pickers (`chooser_live_pick`, `chooser_cut_pick`, `chooser_hedge_pick`) and `chooser_recheck`
are unchanged and still see real offers only. The per-league gates (`chooser_live_gate`, `chooser_cut_gate`, the hedge gate), the daily
cap, Pause, hands-off and Auto cash-out are untouched.

**Limits (`CH_PROBE`).** One probe per combo per 10 minutes, one per pass, 6 an hour in all; it also checks the existing `real_ask_gate`
(switch, one a minute per combo, hourly caps, back-off) and counts itself in the account-wide hourly list (`real_asks["all"]`) but NEVER in
the combo's own ask history (`real_asks["by"][t]`), so a probe can never delay a real stop-loss or lock-in ask on that combo. It waits whenever real sale asks have
used all but 20 of the hour's 60 (or all but 5 of a combo's 20), so real sale asks keep their room. It skips when the pass has under 40 s
of budget left, during a 429 cooldown or a restriction, on Pause, on the backup copy, for hands-off, tap-in-progress, in-sale, unsure,
frozen full-slate and not-in-play combos, and when a real offer is already held for the combo.
Worst case with N in-play combos: min(N / 10 min, 1 per pass, 6 an hour) probes, each about 5 to 6 requests (open-request read, create,
2 to 4 quote reads over an 8 s poll that stops once it has a price and 3 s have passed, delete), so at most about 36 extra requests an hour.

**Switch.** `chooser_offer_probe` (Settings, default on, strict shared read, needs `chooser_shadow`). Off = rows without a bid, as before.

**Evidence tag.** Rows carry `bid_src` (nullable, additive column): "probe" when the bid came from the probe, NULL for a real offer, so gate
analysis can tell the two kinds of evidence apart. The console logs each probe with its count this hour and the price in cents (no balances).

**Tests.** `tests/suite/t_chooser_offer_probe.py`, with mutants for each guard.

**Follow-up (not here):** once a league qualifies, the live SELL/CUT pickers still need a real offer on hand; letting a probe nominate a
combo for the existing re-ask-and-recheck path is a separate, Opus-reviewed change.

**Release 176: chooser gate hardening, a double down that is OFF by default, a measure-only 15-minute commodity recorder, and review follow-ups (#1029, #1031, #1032, #1033).** The hardening takes effect at once and mostly tightens the live SELL, CUT and HEDGE gates (in some leagues, dropping rows that were never comparable may let a league qualify that failed before; it still has to pass the full gate): CUT evidence rows that the loss rules would have handled anyway are dropped, a CUT never takes an offer under its floor, full-slate and frozen tickets are left out of every gate, each action needs episodes on at least 3 different days, and the money switches (`chooser_shadow`, `chooser_live`, `chooser_cuthedge`, `fullslate`, `slate_alloc`) read a malformed value as OFF. The new per-game DOUBLE DOWN (`chooser_doubledown`) is OFF by default and nothing turns it on by itself; it needs the strict gate, Full auto and the record-only rows. The 15-minute commodity recorder (`commodity15_shadow`) defaults ON but only records public market prices (about 32 small public requests a minute from a new watcher thread) and places no order. Switches this release adds or changes, default state: `chooser_doubledown` OFF, `commodity15_shadow` ON (record only); `chooser_live`, `chooser_cuthedge`, `chooser_shadow`, `fullslate` and `slate_alloc` unchanged in default but now strict-read.

### Chooser gate hardening (follow-up to releases 174 and 175, #1029)

**Section:** Selling and hedging (Full auto). Hardening only: the chooser's live SELL, CUT and HEDGE become harder to qualify and harder to
fool. Nothing new is switched on. No dollar amounts anywhere in this note.

**What it fixes (six items from the release-175 money and security review).**

1. **The CUT record measures the group live acts on.** Live CUT is skipped wherever a loss rule is ready or triggered, but the record also
   counted those moments, so small steady "the chooser would cut now, the rules cut later" episodes inflated CUT's t. The refresh now drops
   a CUT row whose recorded chance was already at or under the league's own loss cut-off (the higher of the cautious default and the
   league's learned loss cut, so it can only drop more). A row with no recorded chance, or a league with no cut-off read, is dropped
   (fails closed). Rows the chooser really acted on are never dropped. It works on old rows too, so no schema change. Known limit: the
   plain stop-loss switch is not covered, only the learned and default loss cut.
2. **A CUT never takes a lowball offer.** HOLD's value can be negative, which made the CUT line about zero, so any offer cleared. The line
   is now never under a floor: the typical live discount times the chance times the payout times the combo haircut. Applied in the pick
   AND in the recheck on the real offer. No floor (unknown chance or payout) means no cut.
3. **Full-slate and frozen tickets are left out of every gate.** `chooser_live_refresh` skips the held frozen tickets and every market of
   every full-slate claim (any state, so settled old weeks too). If the identity cannot be read, nothing goes live (fails closed).
4. **At least 3 different days of evidence.** SELL, CUT and HEDGE each need episodes whose first row falls on 3 or more distinct local
   dates, per league per action, on top of the existing counts and t bar. This is a floor, in plain terms: one big Sunday can no longer
   qualify a league by itself. It lives in the live layer (`min_days`, `CHOOSER["live_days"]`), so the shared evidence bar and PR A
   behavior are unchanged (the default is 0 days).
5. **The money switches read a malformed value as OFF.** `shared_flag(key, strict=True)` for `chooser_shadow`, `chooser_live`,
   `chooser_cuthedge`, `fullslate` and `slate_alloc`: only true, "true" or 1 is ON; text "false", 0, empty, null or a list is OFF. A
   missing key still uses the saved default (and a malformed saved default is OFF). Other switches behave as before.
6. **The full-slate failure log keeps no raw exception text.** It writes the type name plus at most 80 characters of the message with
   digits removed (`_short_err`).

**Notes for readers.** Chooser actions share the daily automatic-sale cap with every other automatic sale. Only HEDGE checks Full auto's
brake, room and slots; SELL and CUT do not.

**Tests.** `t_chooser_hardening.py` (new), plus fixture updates in `t_chooser_cuthedge.py`, `t_chooser_live.py`, `t_chooser_shadow.py` and
`t_slate_alloc.py` for the 3-day floor and the strict reads. A mutation script (40 mutants) breaks each rule in turn; every mutant is caught.

### Per-game chooser, part D: DOUBLE DOWN, OFF by default (chooser PR D, #1031)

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

**Known limits (follow-ups, from the release 176 review).** The double-down pass runs BEFORE the sale loop in `auto_sell_now`, so it could use some of the pass time budget before sales are looked at (follow-up: move it after the sale loop). The original bet and its double down share one market, so early-sale profit and loss accounting for them falls back to held-to-the-end (follow-up).

### 15-minute commodity window log (measure only, #1032)

**Section:** Fair prices and data (record-only). Places no order, holds no stake, reads no account, needs no key, and nothing decides
from it. No dollar amounts anywhere in this note or in the report. It can become a live feature only later, through the shared evidence
gate (the same bar the chooser and the other learning features pass) and only after an Opus review of the money path.

**The idea being measured.** Kalshi lists a 15-minute up/down market for several commodities. Pete's observation: one side drifts to about
20 cents mid-window. If that is real, buying there and leaving a resting sell a few cents higher could collect small returns without
holding to the end. This change only records the markets and reports what a rule like that WOULD have returned, after Kalshi's fee and
the spread. It buys and sells nothing.

**What Kalshi has (read from the public API, 8 December 2026).** One window per series at a time, a new one every 15 minutes (cadence
`fifteen_min`, category Commodities). YES means "up" (`strike_type` greater_or_equal; `floor_strike` is the window-start price,
`expiration_value` the final one). Fee type `quadratic`, multiplier 1 on every series: taker fee 0.07 x p x (1 - p) per contract, and a
resting (maker) order pays no fee on this fee type. Tick: `tapered_deci_cent` on gold, silver and WTI; `linear_cent` on the rest.

| Series | Commodity | Tick | Open now |
|---|---|---|---|
| `KXGOLD15M` | Gold | tapered_deci_cent | yes |
| `KXSILVER15M` | Silver | tapered_deci_cent | yes |
| `KXWTI15M` | WTI oil | tapered_deci_cent | yes |
| `KXBRENT15M` | Brent oil | linear_cent | yes |
| `KXNATGAS15M` | Natural gas | linear_cent | yes |
| `KXCOPPER15M` | Copper | linear_cent | yes |
| `KXPLATINUM15M` | Platinum | linear_cent | yes |
| `KXPALLADIUM15M` | Palladium | linear_cent | yes |
| `KXCOFFEE15M` | Coffee | not listed | series exists, no market open (not recorded until one opens) |

Looked for and not found: corn and other grains, sugar, cocoa, a hogs or cattle 15-minute series. Discovery is generic, so any new
`fifteen_min` Commodities series is picked up within an hour with no code change.

**How it records.** `c15_discover` reads `/series?category=Commodities` at most hourly and keeps every `fifteen_min` series (falls back to
the seed list in `C15["seed"]` when the read fails). `c15_run` (called every 15 s by the watcher thread `c15shadow`, `c15_shadow_loop`)
reads each series' one open market through the shared `fetch_series_raw` (fails fast on a 429, no pause held), at most once per 15 s per
series, and `c15_write` stores one row per open window in table `c15_snap`: best yes bid and ask, no bid and ask, last price, volume,
strike, seconds into the window (`tin`) and seconds to close (`tleft`). A crossed book, a closed or not-yet-open window or a priceless
market writes nothing. `c15_resolve` (every 10 minutes, one batched read) copies Kalshi's result into `c15_result` (1 = up, 0 = down; a
window never settled after 3 days is marked -1 and ignored). Every failure is swallowed; no history file means no request at all; a
refused read rests the recorder 1, 2, 4 ... up to 5 minutes. It skips its pass while the account-read cooldown (`shadow_cooling`) is
active and waits the shared random 0 to 5 s (`shadow_jitter`) once per pass, with no lock held. Rows older than 21 days are pruned and
the table is capped at 800,000 rows (about 46,000 rows a day with 8 series, so the cap bites near 17 days). **Kill switch
`commodity15_shadow`, default ON**, also read from the shared settings file. Listed in `FAL_NOT_WIRED` ("15-minute commodity practice
run"), deliberately NOT in `AP_REG`.

**Rate budget.** 8 series x one small request per 15 s is about 32 requests a minute of public market reads, plus one discovery an hour
and one batched resolve read every 10 minutes. It backs off on the account-read cooldown like the other shadows.

**The report.** `python3 tools/commodity15_report.py --db <copy of combo_history.db>` (repeat `--db` to add the backfill file; read-only, no
network, cents per contract only, never a balance). RESULT lines per series and pooled: counts, price path by minute of the window, how
often each side touches 15, 20, 25 and 30 cents in minutes 4 to 11, and the strategy grid. Method, fixed in advance: enter at the ASK of the
first snapshot in minutes 4 to 11 where a side's ask is between 5 cents and the threshold (nothing from a later snapshot is used); a
resting sell at +3, +5, +8, +10 or +15 cents fills only if a LATER snapshot's bid reaches it; a sell that never fills is held to settlement
(counted, not dropped); the entry pays the taker fee and the resting sell pays none (a second column also charges a taker fee on the
exit, the worst case). "Always buy at 20 cents" is compared with the settlement base rate to say whether 20 cents is fairly priced
(`RESULT calib`). The interval is a bootstrap that resamples whole Eastern-time days (windows within a day are correlated), with a
70/30 train and holdout split by day. Only the one pre-registered cell (pooled, either side, 20 cents, sell +5) gets a verdict:
COLLECTING under 30 settled days, PROVE (low end above 0 and a positive holdout), KILL, INCONCLUSIVE. Everything else, including the
per-series ranking and the best-cell lines, is EXPLORATORY: with this many cells a best one picked after looking is not evidence.

**First backfill (labelled coarse).** `tools/commodity15_backfill.py` reads Kalshi's public settled history and one-minute candlesticks
(public GETs only, an allowlist of three paths, cached, spaced out) into the same two tables. The candles carry only each minute's
CLOSING bid, ask and last, so the path has 15 points a window instead of about 60 and a fill that happened inside a minute is missed. That
is conservative for the entry and the exit, so it understates how often the thing happens; it is a first look, never a verdict. The
15-second live recorder is the real test.

**Not changed.** No order, sizing, cap, buying or selling code, no account read, no web-app file. The engine outside the block never
mentions the tables; the watcher outside its loop never mentions them.

**Tests.** `t_commodity15_shadow.py`: discovery parsing, exact row shape and skipped markets, writes, cap and age prune, kill switch,
the per-series 15 s clock, the cooldown skip, failure rest, the settlement join (1, 0, void, never twice), isolation (no order, account
or dollar words), the real watcher loop on a fake clock, the report maths (fee exact, entry rule, no look-ahead, missed fill held, NO side,
day bootstrap, holdout, verdicts), report lines end to end and read-only, the backfill allowlist and candle rows, and the engine and
backfill tables matching column for column.

### Review follow-ups from the release 175 and 176 reviews (#1033)

**Section:** Selling and hedging (Full auto), Settings wording, Live card. Cleanup only. No new switch, no dollar amounts anywhere in this note.
Existing money-path behaviour is unchanged except where an item below says so.

**Code.**

1. **Safe column adds.** `_chooser_table` adds `acted`, `ev_dd` and `rule_v` through `_add_column` (under the store lock; a duplicate-column race is fine).
2. **The per-game hedge drops a stale cash-out price** (`drop_cash`) before its order, as the other hedge paths do.
3. **Over the pass budget, hedge and double down wait.** In `auto_sell_now` a per-game hedge or double down no longer starts once `AUTO_CASH_BUDGET` seconds
   have passed; nothing is marked as asked, so the next check tries again.
4. **An error after a sent hedge is never silent.** `chooser_hedge_act` tracks that the order may have gone out; any later error goes to
   `_chooser_hedge_unknown`: the bet is marked for a look (no more automatic action on it), a "hedge check" decision is logged (it counts toward the
   daily cap like any unknown outcome) and a phone message goes out, no dollars. Errors before the order stay a quiet "no hedge".
5. **Chooser memory is pruned.** `chooser_line_prune` forgets `MINE["ch_line"]` and `MINE["ch_pick"]` of combos no longer held, every pass.
6. **One writer for the shadow allocation.** `salloc_flush` returns at once in the web app process; only the watcher writes `slate_alloc` (the two built
   different plans and overwrote each other). Reads are untouched.
7. **`salloc_pick` compares by a stable key** (the row key, kept in a set) instead of comparing whole dicts.
8. **Double down fees.** The quote gate passes the order's contract count to `single_fee` (the per-order fee rounds up, so it is never lower than the plain
   fee and the 5 cent margin test is the same or stricter). The recorded price when the gate left no note (`_dd_paid_fallback`) now includes the fee, or is empty.
9. **A non-dict settings file** falls back safely: `load_json_dict` returns `{}` for a list or number, used at every read of the shared settings file.
10. **The "unreadable identity" message** (full-slate identity unknown) now says in plain words what is paused and that it resumes by itself.
11. **Acted rows in the skip set:** already true in `chooser_gate_rows` (the skip set is applied before the acted-row logic); locked by a test.

**Wording.** The chooser Settings lines say whether the Mac is still keeping score (the false "learning is still recorded" is gone when score-keeping is
off) and drop the jargon. The per-game notes are plainer. The full-slate Settings line replaces raw limit names and raw error text (`fs_why_plain`,
display only). The scoreboard and combo detail show Auto-sold early, Cut a loss, Hedged and Bought more instead of the raw chooser labels. The Live card
(`ch_sell`) no longer says "no offer can beat waiting" or a single sell line when the per-game sale is live for that league.

**Deferred (money paths, need their own design and review).** Counting hedge spending in Full auto's spend room; reserving a daily-cap slot for
protective sales (stop-loss, cut, hedge).

Tests: `tests/suite/t_review_followups_176.py` (each item above, with mutants).

**Release 175: per-league live SELL, CUT and HEDGE decisions (chooser PR B and PR C), the shadow slate allocation, and two small fixes (#1022, #1024, #1025, #1026, #1027).** The new automatic money movement is the per-combo action chooser acting in Full auto, per league, only where that league's own settled record for that action has passed an evidence gate. Three actions, each with its own gate and its own record: SELL (`chooser_live`, default on; the ordinary gate), CUT, a sale under what was paid, and HEDGE (both behind `chooser_cuthedge`, default on; CUT on the ordinary gate and HEDGE on the strict gate, at least 30 settled comparisons and t >= 3, because a hedge adds exposure). Both switches also need the record-only rows switch `chooser_shadow` on, and the Mac only (never the backup copy). A league with too little evidence, a stale read (older than 6 hours) or a failed read does nothing, so most leagues do nothing at first; a league whose live results fall behind holding drops back to learning by itself. No double down (that is PR D, off by default, strict gate, Opus review). The slate allocator (`slate_alloc`, default on) is measure only: it records which bets it would buy for the week and moves nothing. The two smaller changes: release 174's review nits and a fix so a full-slate buy no longer briefly pauses automatic sales. Switches this release adds or turns on, default state: `chooser_live` ON (evidence-gated), `chooser_cuthedge` ON (evidence-gated), `slate_alloc` ON (record only), with `chooser_shadow` already ON from release 173.

### Cleanup of small follow-ups (issue #173)

**Section:** Behind the scenes (record-keeping, efficiency, safety). No change to what is bought or sold, and no new automatic money
movement. No dollar amounts anywhere in this note.

**Done**
1. Hedge "seen" records are queued and written by the watcher's flush, not inline (`hedge_seen_note`, `hedge_seen_tag`, `hedge_flush`).
2. The slate plan write moved off `odds.lock`: `slate_build` only fills the buffer; `_slate_flush` writes it from `shadow_flush` and `sale_outcomes`.
3. `sale_outcomes` now runs after `knob_pass` in the watcher loop (reordered only; no time budget was added).
4. `rs_own_refresh` reads only the last `RS["own_days"]` (120) days.
5. The chooser reads the self-sell set once per cycle.
6. A failed `ALTER` in the hedge table is retried every five minutes instead of being given up on.
7. `slate_resolve` marks plan rows that never settled and are over `SLATE_PLAN["void_days"]` (7) days old as `won=-1`.
8. `_slate_flush` is an upsert that keeps `won` and a `bought` flag of 1 (kickoff no longer wipes it).
9. The rank-shadow "bought" match compares legs as a set and `bets(first_seen)` has an index.
10. `tools/parity_report.py` caps the body size and the unzipped size of every answer (same cap as `cryptofair_report`).
11. `tools/slate_report.py` opens the log with a read-only URI (paths with spaces, `#`, `?` work).
12. The chooser byte-identical test now compares the globals as well and covers the fresh-offer and hedge paths.
13. The tick-in animation plays for at most 6 combos a paint; the keyboard focus lift now works outside the hover media query.
14. `t_fullslate_exit` has a control: the same roughly 8% ticket is sold when it is an ordinary combo with known identity.
15. The `fs_quote_gate` docstring names `fs_edge_needed(n)`.
16. A market-less buying/check claim stops freezing once its own week is over: this is release 174's `fs_claim_week_over` rule (no second timer added). While the week is live it still fails closed.
17. `fs_identity` prints one line an hour (no amounts) when identity is unknown because the history file is missing or erroring.
18. Standing-sell paths (`autosell_pass`, `retarget_one`, `place_take_profit`) skip a frozen full-slate ticket. They are dead today (`RESTING_SELLS_OK` is False), so nothing changes.

**Skipped:** none.

**Added after release 174 (display and text only):** the Settings line says "No full slate this week" only when the tries are used up or fewer than 6 games remain ahead (otherwise "not bought yet (reason)"); the Live card shows the full-slate policy reason once; the Settings skip reason for a failure before any order is a fixed plain sentence (the raw error goes to the log only); the `fs_claim_week_over` docstring says it ends Wednesday 00:00 Pacific; the Live screen keeps tracking the run-up high of a frozen ticket (`peak_note`). Item 16 now relies on release 174's `fs_claim_week_over` alone (the extra timer was dropped as redundant). The optional restart-mid-purchase change was not made.

### Full-slate buy no longer pauses automatic sales for a moment

**Section:** Behind the scenes (safety). No change to what is bought, and no new automatic money movement. No dollar amounts anywhere in
this note.

**What was wrong.** Each full-slate buy attempt first marks its claim as "buying", then saves the combo's Kalshi market, then sends the
order. In the seconds between the first step and the second, the claim had no market, and `fs_identity` read that as "a held ticket's market
is unknown". Automatic sales of long-shot and many-leg combos paused briefly on every attempt (every 30 minutes while the price was under
the cut-off), and the log line told the person so.

**Fix.** A market-less claim in state "buying" that is under 120 seconds old (`FS["buy_grace"]`) no longer counts as unknown. This is safe
because the market is saved strictly before any order can be accepted (`fs_record_identity`; if it can't be saved nothing is bought), so a
claim with no market cannot have an order yet. `_fullslate_pass` still turns a "buying" claim older than 300 seconds into "check" (fail
closed, unchanged); between 120 and 300 seconds it counts as unknown. An age that is missing or in the future is also unknown.

**Not changed.** "check" and "bought" claims, claims that have a market, and the no-history-file and database-error paths freeze exactly as
before.

**The line printed twice.** The once-an-hour throttle lived in `MINE`, which is per process, and the watcher and the browser-app process
each have their own, so each printed once. The throttle (`_fs_told_hourly`) now takes a lock and also keeps a small stamp file next to the
engine, so both processes share the hour. It covers both the "market is unknown" line and the "can't tell which held tickets" line.

### Per-game sell decisions go live in Full auto (chooser PR B)

**Section:** Selling (Full auto). This is a money-gate change: it can sell a held combo on its own. No dollar amounts anywhere in this note.

**What it does.** In Full auto, for an ordinary held combo (not the full-slate ticket), the chooser's SELL verdict now sells, through the
existing automatic cash-out path, but only when ALL of these hold:
1. The Settings switch "Per-game sell decisions (Full auto)" is on (default on, meaning evidence-gated live) and this is not the backup Mac. Live selling also needs the record-only rows switch (`chooser_shadow`) on: with no evidence recording a sale could leave no row, so `chooser_live_on` fails closed and the Settings line says so.
2. Full auto is on. Manual mode is unchanged and still uses the Let it ride slider.
3. The combo's league has passed the evidence gate for the 'chooser_sell' action (see below), read from memory.
4. A game is in play, a fresh score is read, and a real, fresh, whole-position cash-out offer is already known.
5. Selling beats holding by more than the existing 5 cents per contract margin (a tie holds), on the net-of-fee bid and the learned slip.
6. At the moment of the sale `chooser_recheck` re-reads everything on the REAL offer: switch, Full auto, the league gate, the whole position,
   a young real offer, every open leg has a two-sided book, a fresh live score, SELL still wins by the margin, and the net is not under what
   was paid (a profit only; never routed as a loss cut).

Then the normal path takes over: hands-off, Pause, the daily cap, the sale bar, the real-ask gate and the account check. These sales get
ONE try on the offer `chooser_recheck` just approved, and no Flexible price: the normal retries would re-read only Pause, automatic selling
and the account, not the switch, Full auto, the gate, a fresh score or SELL-still-wins, so a backed-out first accept could otherwise sell on
a fresh, worse offer. A new offer is a new decision on the next round. The single-try marker is its own flag (`_CASH_CTX.one`), set for
the full slate and for "chooser sell"; the full slate's gross-line swap still keys on the full slate alone. Hedging is switched off for
these sales. No double down, cut or hedge comes from this change.

**The evidence gate.** `chooser_live_refresh` runs off the sell path (from `chooser_tick` and the watcher copy's `shadow_flush`, at most
every 10 minutes). It reads the scored `chooser_shadow` rows where the chooser said SELL AND a game was in play (`live=1`: live selling only fires in play, so a
pregame row is not evidence for it), and runs the shared `chooser_gate_rows` per league
(one row per bet, oldest 70% train / newest 30% holdout, 20+ settled comparisons, both slices gaining, t >= 2, bootstrap low end > 0). The
league must QUALIFY on its own record. A read older than `CHOOSER["live_ttl"]` (6 hours; a freshness rule, not a calendar limit), a
database that cannot be read, an unknown league or any other verdict means NOT live. A league that later FAILS drops back to learning by
itself.

**What a live sale writes (evidence integrity).** `log_decision` calls `chooser_did_note` for every sale. For the chooser's own sale
(why = "chooser sell") the row says the rules HELD (true by construction: the chooser only acts when `take_profit_reason` gave nothing) with
the REAL net per contract, would_do SELL, and `acted=1` (a new column, added to older databases by an ALTER). `chooser_resolve` scores an
acted row as the real net against the settled or late held value, and the "next rules action" lookup (which matches only SELL, CUT and
HEDGE rows) no longer picks the chooser's own sale up. `chooser_gate_rows` counts the acted row as the bet's row (it replaces the earlier
model-valued row of the same bet), so live losses reach the gate: a league whose live sales do worse than holding falls out of QUALIFIES.
The HOLD value in every row is the model's, which uses `ride_lam` (the Let it ride setting); each row records `lam` so reports can separate
them.

**Known limit.** The gate is read again every 10 minutes on a growing record, and its holdout is the newest 30% of that record, so it is
not a fixed, untouched holdout: repeated looks can pass a league by chance. The holdout minimum is unchanged (3) to keep PR A's recorded
behaviour byte-identical; the live sales' own results now feed the same gate and pull a league back out if they do worse. A fixed holdout
was added in change 236 (see the Release 179 section "Chooser gate: a fixed holdout"): a bet is holdout or train once, by a hash of its id, and a pass needs both the
rolling rule and the fixed rule. That split was per bet, so combos on the same game day (which win and lose together) landed on both sides. Change 238
(see "Chooser gate: the fixed holdout is split by game day" in the Release 179 sections) adds a second fixed holdout split by league and game day (fixed US Eastern time, 6 a.m. cutover), so a whole day is train or holdout; it needs
2 or more holdout days as well as 3 holdout bets, and a holdout mean at least one standard error above 0. Still tightening only, and a pass still
needs every earlier check. The game day is the Eastern date of the bet's first disagreeing row, never moved by a later sale and never dependent on the machine's time zone (the rows record no separate game date), and the gate is
still re-read every 10 minutes, so repeated looks are not eliminated, only made harder to pass by chance.

**Until the gate passes the run is exactly as before (PR A):** shadow rows only. The chooser's inputs are not even built unless the gate
has passed, and nothing is written to the sell state unless a pick is made.

**Settings.** One switch (`chooser_live`, default on) registered like the full-slate switch (`CFG`, `SHARED_KEYS`, `WATCHER_SYNCED`, the
watcher `SYNCED` and `SET_KEYS`, the web Settings page and the older Settings page) and a read-only line, for example "Per-game sell
decisions: learning (4 of the 20 settled comparisons needed in the furthest league; nothing is sold from it yet)" or "live in NBA". Counts
only.

**Deviations from the brief (for the reviewer).**
- The chooser's HOLD verdict does not veto the rules' own smart sell. The evidence only covers SELL against HOLD, so the slider's influence
  is replaced only by ADDING verdict-driven sales where the gate passed. The slider still shapes the risk scale inside the HOLD value.
- The pick needs an already-fresh real offer in memory and does not itself ask Kalshi for one. The normal sell path may request an offer if
  the cached one has aged out; `chooser_recheck` (including the backup-copy check) then judges that real offer before anything is sold.
- The gate is per league, not global.

Tests: `tests/suite/t_chooser_live.py` (gate and freshness, refresh from the database, the pick, the recheck, the live path with every
trading call faked: one sale through accept, gate not passed, kill switch off, manual mode, ties, one-sided and stale books, a price under
what was paid, a frozen full-slate ticket, Pause, the daily cap; the view; mutants; and the review fixes: a cancelled first accept is not
retried, no Flexible price, a hold value that rose before the sale, no hedge with auto-hedge on, Full auto and the backup copy re-read in
the recheck, a live sale scored against holding, a league falling out of QUALIFIES on losing live sales, pregame and HOLD rows ignored). `t_chooser_shadow.py` still proves the PR A runs are
byte-identical.

### Per-game cut and hedge decisions go live in Full auto (chooser PR C)

**Section:** Selling and hedging (Full auto). This is a money-gate change: it can sell a held combo below what was paid, and it can buy a
hedge, on its own. No dollar amounts anywhere in this note.

**What it does.** PR B let the chooser's SELL verdict act. PR C does the same for its CUT (a sale under what was paid) and HEDGE verdicts,
each behind its own evidence record, so a league can be live for SELL and still learning for CUT or HEDGE. Settings switch "Per-game cut
and hedge decisions (Full auto)" (`chooser_cuthedge`, default on, meaning evidence-gated live; registered everywhere `chooser_live` is: the
shared keys, the watcher's synced and settable keys, the settings payload, both Settings pages). It also needs the record-only rows switch
(`chooser_shadow`): every live action must leave an evidence row, so with no recording nothing acts (fails closed, and the Settings line
says why).

**The evidence gate, per action.** `chooser_live_refresh` now reads each action's own scored in-play rows (`live=1`, the chooser said that
action) and runs the shared `chooser_gate_rows` per league: SELL as in PR B; CUT on the same bar; HEDGE on the strict bar (at least 30
settled comparisons and t >= 3, `KNOB_EVIDENCE_STRICT`), because a hedge adds exposure. Results sit in `CH_LIVE["by"]` (SELL) and
`CH_LIVE["act"]` (CUT, HEDGE). `chooser_live_gate(league, now, action)` reads memory only and fails closed on no read, a read older than 6
hours, an unknown league or action, or any verdict but QUALIFIES. The default arguments of the gate function are byte-identical to PR B.

**CUT.** `chooser_cut_pick` (memory only) wants: the switch, Full auto, not the backup copy, the league's CUT gate, a game in play, no hedge
on the combo, `combo_decide` saying CUT (the bid is under what was paid and cutting beats holding by more than 5 cents per contract, a
tie holds) and a gross line. It is asked only in the profit-rules loop of `auto_sell_now` and only where NO existing loss rule is
involved: a stop-loss or learned loss cut that is ready or has triggered (`sl_ready`, `cut_ready`, `cut_trig`; a loss rule that is only configured but not triggered does not block it) keeps the combo, so there
is never a double act. The 90-second ask throttle and the selling mark apply as for any sale. The candidate (why = "chooser cut") then goes
through the normal path after `chooser_recheck(..., "CUT")` re-reads everything on the real offer: switch, Full auto, the CUT gate, no
hedge, the whole position, a young real offer, a fresh score and a two-sided book on every open leg, CUT still beating HOLD by the margin on
the real net bid, and the net really under what was paid. Like PR B it gets ONE try and no Flexible price (`_CASH_CTX.one`), and it is not
turned into a guarded stop-loss tag. Its purpose is "chooser cut", so it never counts as the learned loss cut, and it is listed as a
protective exit for the sale bar.

**HEDGE.** `chooser_hedge_pick` is the same shape on the HEDGE gate. `chooser_hedge_act` then places ONE immediate-or-cancel order
through `place_hedge` (never retried, a partial fill is not topped up, an unknown result is marked for a look) only after re-reading every
guard: the switch, Full auto, the strict HEDGE gate, hands-off, Pause, the daily cap, no cash-out or hedge already running, Kalshi
accepting orders, buying not restricted, the auto-hedge setting, no hedge yet, the existing hedge guards (fresh score, 3 or more
confirmations), a fresh two-sided price on the hedge side, the hedge covering the whole position, never costing more than the original
bet nor the hedge cap, a game in play with a two-sided book, Full auto's own limits (not braked, money room today, free money, an open
slot), the whole position confirmed on the account, and HEDGE still beating HOLD by the margin on the fresh price. The daily cap counts a
hedge (`sold_today` already counted "hedged" results). A combo with any hedge on record (or an unknown hedge) is left to the rules: no second chooser hedge, no chooser cut and no chooser sale on top of a hedge (`_chooser_hedged`, in the picks and in `chooser_recheck`).

**What a live action writes (evidence integrity).** `chooser_did_note` writes, for each of "chooser sell", "chooser cut" and "chooser
hedge", a row saying the rules HELD, with the chooser's own action as would_do, `acted=1` and the real value per contract (the real net
for a sale, what the hedge locks in for a hedge). It replaces the bet's earlier model row in the gate, so real losses reach the gate of
THAT action: a league whose live cuts or hedges do worse than holding falls out of QUALIFIES for it alone. The next-rules-action lookups
and the sale bar's evidence queries leave chooser cuts out.

**Hedge outcomes.** `place_hedge` now exposes the count Kalshi says filled (`_HEDGE_FILLED`, set before the save, so a failed save still shows it). The chooser logs result "hedged" (with the acted row, valued on the filled share) only for a check-mark with a fill count. A check-mark with no count, or an unknown outcome (the order may or may not have filled), logs "hedge check": it counts toward the daily cap (`sold_today` now counts "hedge check") and hands the combo off, but writes NO acted row, because the fill is not known. A refusal or no fill is "hedge failed". The existing guarded auto-hedge already logged "hedge check"; it now also counts toward the cap, a small tightening (an unsure automatic hedge uses up one of the day's slots, as an unsure sale already did).

**Settings switch note.** An unreadable settings file falls back to the saved default (on); the evidence gate and `chooser_on` are what fail closed.

**Not done here.** Full-slate and frozen tickets are excluded as in PR B. No double down. The chooser's HOLD verdict still never vetoes a
rule. A hedge whose fill is unknown leaves no acted row (see Hedge outcomes); the combo is still handed off.

**Review follow-ups (release 176; see the Release 176 section).** An error AFTER a per-game hedge order was sent is never
swallowed: the bet is marked for a look, a "hedge check" is logged (it counts toward the daily cap) and the phone is told, no dollars
(`_chooser_hedge_unknown`). The per-game hedge drops a stale cash-out price first, and neither it nor a double down starts past the pass
budget. Only the watcher (not the web app) writes `slate_alloc`. Not done, on purpose: Full auto's spend room does not yet count hedge
spending, and no daily-cap slot is reserved for protective sales (stop-loss, cut, hedge).

Tests: `tests/suite/t_chooser_cuthedge.py` (per-action gates, the strict HEDGE bar, the refresh, the picks, the CUT recheck, the live CUT
path with every trading call faked, the HEDGE order with each guard checked on its own, a cancelled first accept not retried, record-only
rows off, a gate not passed, a gate older than 6 hours, a frozen ticket, an armed loss rule, a league live for SELL only, acted rows, the
Settings line, the switch registered everywhere). Mutation script run: every mutant caught.

### Shadow weekly slate allocation (slate PR 2, measure only)

**Section:** Behind the scenes (measurement). Nothing is bought, sized, ranked or filtered from it, and no automatic money movement
changes. No dollar amounts anywhere in this note, the table or the report.

**What it does.** Each time the plan flush runs (`_slate_flush`, the follow-up pass, never under `odds.lock`, no network, no database
read on the buy path), `salloc_flush` takes the weekly slate plan rows that `slate_build` already holds in memory and works out which of
them it WOULD buy for the week, per league and week (`salloc_pick`, pure, never changes its input):

- Price every row on our own settled results (`own_hit_rate` and `rs_bucket`, the rank shadow's cache): EV in cents per contract after
  fees = (own hit rate - cost) x 100, where cost already has the fee in. Only bets with EV above zero can be picked. Nothing is padded:
  a game with no positive bet stays a stated skip (the week summary says "covered 5 of 6").
- Coverage first: games in kickoff order, each gets its best positive bet. Then the remaining open-bet slots are filled best EV first.
  The full-slate combo goes last, only into a spare slot.
- Diversification: no bet type past half the slots (never fewer than 2), no game in more than 2 picked bets.
- Limits: the number of picks is at most Pete's open-bet limit (`fa_state` max_open); each bet's size is a plain share (percent) of its
  kickoff day's spend cap, a Kelly-style weight inside the day, at most 25% for one bet (3% for the full slate), the day's total at most
  the confidence level's cap factor (`_fa_knob`). Shares are percents only, never dollars. The learned FaShareGuard shares are not
  applied (the real guard still decides real buys).

**What it records.** A new table `slate_alloc` (one row per week, league and plan key; picked or not with the reason, rank, games
covered, EV, own settled count, share, plus a `sum:<week>` summary row with games / covered / picks / types). It is created on demand
(`create table if not exists`), rows are upserts, and a row whose game has kicked off is frozen in memory and in the database
(`where kick > now`). `bought` goes 0 to 1 only (from the same held-ticket sets the plan flush uses) and `won` is copied once from the
plan, so the browser-app process and the watcher can both write without duplicates or overwrites. The summary row's kick is the first
kickoff of the week, so its coverage counts are as of the first game.

**Fail closed.** Switch `slate_alloc` (default on; registered in CFG / DEFAULTS, `SHARED_KEYS`, `WATCHER_SYNCED`, both watcher synced
lists and `FAL_NOT_WIRED` as "paper only, no pass mark yet"); it also needs `slate_plan` on. Off writes nothing and creates no table.
Every error is swallowed with a console note; a broken allocator never stops the plan flush's own rows. Row and age caps (8000 rows,
45 days) keep the table small; memory is capped too.

**The report.** `tools/slate_shadow_report.py` is read-only (sqlite `mode=ro`, no network). It compares the shadow slate with what was
actually bought, per league and clustered by game, in cents per contract after fees, with coverage and picks per bet type, and uses
`slate_report.py`'s gate (at least 40 clusters, oldest 70% above zero, newest 30% agree, bootstrap low end above zero; fewer is
COLLECTING). Output is RESULT lines (`RESULT slate_alloc league=... covered=A/B shadow_c=... actual_c=... diff_c=... verdict=...`).

**Proof it cannot move a real bet.** `choose_panel` and `FaShareGuard` outputs are byte-identical with the shadow on, off and broken, and
the candidates are untouched (`t_slate_alloc.py` D). Source scans show nothing outside the block, except the one call in the plan flush
and the settings lists, mentions the allocator, and the block has no network, sleep, order or sizing call (E). Mutants (no EV filter, no
type cap, no slot limit, no freeze, no share cap, no coverage pass, mutated input, switch ignored, own results ignored, bought flips
back, result overwritten) are caught (G).

**Tests.** `tests/suite/t_slate_alloc.py`, plus the existing `t_slate_plan.py` and `t_slate_report.py` still pass unchanged.
