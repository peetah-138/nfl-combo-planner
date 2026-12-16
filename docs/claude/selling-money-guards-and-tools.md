# Selling follow-ups: offers, money guards and tools

_Moved verbatim from `CLAUDE.md` (the product section). Real-offer asks, momentum shadow, money-guard batches, combo trail tool, log access, fee focus, loss guard judging, money backlog. Index: `CLAUDE.md`._

#### Ask Kalshi for a real offer when an estimate reaches the bar (issue #227)

When an estimate-driven plan SELL or smart-sell trigger fires in `auto_sell_now`, auto cash-out may ask Kalshi for a
REAL combo offer (`get_cash_offer`). It sells **only** if that real offer meets the same bar as any real offer: the
`exit_policy` bar, 97% of the line (`AUTO_CASH_SLIP`) on a fresh quote, and the below-cost skip (stricter than the
`FLEX_COST_SHARE` 95% floor) unless it is a real loss cut. **Never on the estimate alone.** The manual Sell tap is untouched.

- **Throttle** (`real_ask_gate(t, exempt=)`, state `MINE["real_asks"]`, noted by `real_ask_note(t)` and
  `real_ask_result(t, cleared)`): at most one request per combo per `REAL_ASK_GAP` (60 s), `REAL_ASK_HOUR_COMBO` (20) a
  combo and `REAL_ASK_HOUR_ALL` (60) in all per hour (all per process, in memory). **Back-off:** a combo whose last real
  offer came in under the bar (or none came) waits 60, 120, 240, 480 then `REAL_ASK_BACKOFF_MAX` (600) s between asks
  (about 9 asks an hour); an offer that clears the bar resets it. Three stuck combos therefore cannot use up the overall
  budget. **Exempt:** lock-in and a guarded stop-loss (`sl_ready`) only ever wait the plain 60 s gap: no back-off, no
  per-combo hourly cap, no all-combos cap (a stop-loss never waits minutes); an exempt ask never lengthens the back-off.
  Unreadable state fails closed (no request). Ask history, back-off and told-notes of combos no longer held are pruned
  each pass (`real_ask_prune`). Learned loss cuts ("cut loss") bypass the
  gate on purpose, so the #396 clock-retry behaviour is unchanged.
- **Log:** every request and outcome is a `log_decision` line: "REAL OFFER asked (...)" with ratios only (`est_vs_bar` / `offer_vs_bar`, "(amounts not logged)") and, when the
  gate refuses, "REAL OFFER not asked: ...; the estimate (...) never sells on its own" (one per combo per 300 s).
- **Switch off (`real_offer_ask` false) is stricter than before the switch:** automatic selling never asks Kalshi for
  an offer, lock-in and the guarded stop-loss included (the Settings text names them, #542); it sells only on a real offer already in hand that clears the bar (so a plan part-sale waits too). Kept on purpose
  (the safe direction); a learned loss cut still asks. The Settings text says so in plain English.
- **Card wording (#513):** the card reads the throttle read-only (`real_ask_gate(..., readonly=True)`, no state change, same
  exemption via the `MINE["sl_ready"]` copy that `auto_sell_now` keeps); while throttled it says "holding off asking Kalshi". `smart_trigger` keeps "will ask Kalshi for a real offer once the estimate reaches $X"; with the
  switch off it says "won't ask Kalshi (switched off)".
- **Untouched:** Pause (read first; unreadable = nothing), rule 8 (`rfq_unsure`), no live data = no sale, the daily cap,
  accept path, hedges.
- Test: `t_realoffer_227.py` (includes the drain case: 3 stuck combos, a 4th still gets its ask).
- **Error-dict stored offer (#514):** when Kalshi answered a real-offer ask with "no offers", the stored offer was an error
  dict with no `offer` key, and the next `auto_sell_now` pass raised `KeyError: 'offer'` (the "REAL OFFER not asked" note
  and the estimate-vs-bar checks) and aborted the whole pass, stop-loss included. A stored offer without a numeric `offer`
  is now treated as the plain estimate (the same as no offer stored): it can never sell, the throttle and Pause / Rule 8
  checks still apply, and the pass carries on to the next combo. No new automatic sale paths. Test:
  `t_offer_keyerror.py` (an error-dict combo first, then a cut-loss combo and a normal estimate combo).

#### Momentum shadow recorder and the real smart-sell trigger on combo cards

First deliverable of `momentum-exit-design.md` section 5. **Nothing here sells or buys.** It records and explains.

- **Recorder (`mom_record`, tables `mom_shadow`, `mom_after`, `mom_peak`).** Called once at the end of `take_profit_reason`
  (combos) and `single_sell_reason` (singles, live pass only: `track=True`, no `more`, no `cap`), each time inside its own
  try/except, with numbers the exit rule had already worked out. It never changes a return value. One `mom_shadow` row per
  evaluation when any verdict changes, else every 120 s per bet: win chance q, its high over the last 10 min, the drop
  `dq`, a placeholder `sigma` (0.05, nothing learned yet) and `z = -dq / sigma`, the real offer net of fees, the steady
  estimate, quote age, cost, payout, the peak, today's decision / reason / line, a plain `why_not` (`q<50%`,
  `no real quote`, `below floor`, `peak<arm`, `no live data`, `smart sell off`), two HYPOTHETICAL verdicts and the Pause
  flag (recorded only). Hypothetical `m_protect`: real offer, `z >= 2.0`, offer >= cost - 5% of cost, holding worth
  <= offer x 1.10. `m_cut`: stricter (`z >= 2.5`), holding worth less than the offer, offer >= 30% of cost.
  `mom_after` is opened for rows where something fired and fills the offer at +30 s, +1, +5, +15, +60 min (from the first
  evaluation after each time) and the lowest seen; `mom_settle` (from `live_view`, once per bet per run) adds the
  outcome (`won`, `lost`, `cashed`) and payout. `mom_peak` keeps each bet's peak so a restart does not lose it; it is
  reloaded only into the recorder's own dict, never into `MINE["peak"]`.
- **Bounds.** Setting `mom_shadow` (default ON for recording; false = off; a plain DEFAULTS key like `sig_shadow`, not in
  `SHARED_KEYS` or the watcher list). Throttled, 100k-row cap, 60-day prune (every 6 h), every error swallowed through
  `console_note`. Pause, rule 8 and the no-live-data guards are untouched: nothing in the recorder places an order.
- **Log lines (console).** `MOMENTUM would sell <ticker> rule=protect z=2.4 q 61%->44% offer net $4.91 vs cost $4.99
  (today: hold, q<50%)` once per episode; `NO SELL <ticker>: blocked by <q below 50% | offer under floor $X | lock-in not
  armed (peak $Y < $Z) | no real quote | no live data>` every 10 min per live position.
- **Off the sell path.** `mom_record` does only in-memory work and appends the DB writes to a bounded queue; a daemon
  thread (`mom-shadow-writer`) writes them, and the prune runs there too. Errors are swallowed. Each row carries a process
  tag (`main` / `web`) and a `sid` dedupe key (`proc:ms:ticker`), so the web app and the watcher never double-write.
  `MOM["pend"]` entries expire (about 90 min), are capped (400), `mom_after` has a `ts` index and a row cap, and a bet's
  peak is reset when its cost changes or it has not been seen for 6 h (a re-bought single does not inherit the old peak);
  `mom_settle` removes its `mom_peak` row. `why_not` judges a combo on the better of estimate and gross offer, a single on
  the net offer, and uses the tuned `q_min`.
- **Combo cards.** `smart_trigger(t, h)` (display only) adds `smart_at`, `smart_over`, `smart_txt`, `smart_chip`,
  `smart_state`, `lock_at`. It says "should sell on the next check" only when Auto cash-out is on and nothing blocks it
  (`auto_sell_blockers`: Pause, daily limit, "I'll sell it", Kalshi refusing sales, unclear last sale, cannot trade here);
  otherwise it says why it won't sell right now, and shows nothing when Auto cash-out is off or the bet is "I'll sell it".
  The old let-it-ride number is relabelled **Sell at** (card) and "sells once the offer reaches $X" (row), plain words from polish-143 (#572). Lock in reads "Protects a profit once the offer has
  reached $X."
- **Tests.** `t_mom_shadow.py` (synthetic DB: rows written, a failing recorder changes nothing for selling, log lines,
  kill switch, throttle, pruning, nothing reads the tables back, card text).

#### Money-guard batch: fee-aware "profit" (#432) and Combo Buy legs re-check gaps (#498)

Three small safety tightenings. Each makes the app do less; nothing new buys or sells, and Pause, caps, quarter Kelly and
rule 8 are untouched.

- **#432, "a profit" is after the selling fee.** The auto cash-out cost floor was already net of the fee on the first
  offer (`auto_sell_now`, `combo_sale_net`) and on a retry (`FLEX_COST_SHARE`, 95% of cost net). Two places still said
  "at or above cost" on the gross offer. `flex_decide` now judges its `profit` flag on `min(offer, net)` (net passed by
  `_accept_with_retries`; with no net passed, a manual tap, it is the offer as before; a NaN or unreadable net is never "a profit": that yes is refused), so a retry that nets under cost
  can no longer be taken as "a profit, and the chance has dropped". `cash_nudge` (alert only, never sells) stays quiet
  when the offer nets under cost. `combo_sell_fee` still switches the fee model off (then net = gross). Singles already net
  the fee (`single_sell_reason`).
- **#498 (1), sent-but-empty legs list.** `accept_offer(..., legs_sent_empty=True)` / `buy_legs_refusal(sent_empty=True)`
  refuse with "the page sent an empty legs list" (nothing sent, offer kept). The web app's Buy sets it when the page's `legs`
  key is a list with nothing in it. A page that sends no `legs` key at all (an older page or a hand-made post; longshots.js always sends real tickers) is
  unchanged: still held to offer = card.
- **#498 (2), hub build-form Buy.** The hub's `/simple` Build form now carries the card's leg tickers in a hidden `legs`
  field; `builder.buy(i, legs)` refuses a Buy with no legs ("That page is out of date ... Nothing was bought") and passes
  them to `accept_offer(expect_legs=...)`, which checks them against the stored offer and the combo now on that card
  (hard rule 7). An old page open across the upgrade just has to be reloaded.
- **Skipped on purpose (commented on the issues):** #365 (a per-game overlap skip on killer, standing orders and the
  panel changes which automatic buys happen and needs Pete's thresholds), #328 (no real combo fee data: no ledger on this
  machine to read, and guessing a fee would change sizing).
- Test: `t_money_guards.py` (synthetic engine, faked Kalshi). Existing `t_buy_legs_203`, `t_flexcostfloor`, `t_combofee`,
  `t_cashnudge` still hold.

#### Do-now batch A: small safety and docs tidy-ups (no display change, no money logic)

- **#458 (hub write ids).** The phone-to-Mac hub no longer accepts an id made only of dots (for example
  `DELETE /portfolio/orders/.`). Real ids that contain dots still work. Refs #458.
- **#457 (money stamp).** Failed cash-outs with no bet id no longer share one key, so two different failures cannot hide
  each other's "money moved" stamp for a minute. The `money_note` double-stamp half is not changed. Refs #457.
- **#434 (Pause read).** If the Pause read fails, the app still treats it as paused (nothing sells or buys by itself), and
  now prints one plain console line, at most once a minute. Refs #434.
- **#441 (exit replay one-liner).** `docs/EXIT_REPLAY.md` now downloads a fixed commit of the script and checks its
  fingerprint before running it; a test keeps the doc in step with the script. Refs #441.

#### Combo trail: a read-only tool that traces what happened to a team's combos

`tools/combo_trail.py` answers "why did that combo ride to settlement?" without touching anything. Run from the app folder:

    python3 tools/combo_trail.py --team nuggets --date 2026-11-23

- Finds every combo or single whose legs name the team (case-insensitive; names are decoded from the leg tickers using the
  engine's own team tables) within 2 days of the date.
- Prints legs by name, cost, payout, when bought; a timeline of at most ~60 lines (combo chance, Kalshi offer real vs
  estimate, the smart-sell line when logged, every auto-sell decision with its reason and the Let-it-ride setting, the
  result); then peak offer vs cost vs sell line. Also saved to `~/combo_trail_summary.txt` (`--out` to change).
- Reads `combo_history.db` (sqlite `mode=ro`) and `combo_autosell_log.jsonl` (where skips and their reasons live; only
  sales are in the database). No network, no Kalshi keys, never starts the watcher, never writes. Only a fixed list of
  fields is printed: no tokens, keys, order ids or balances. Missing tables or files print a "skipped:" line.
- The decision log names combos only as "Combo N"; the tool prints that name next to the legs so the two can be matched.
- Test: `tests/suite/t_combo_trail.py`. No trading logic is touched.
- Importable: `build_report(db, log, team, day)` takes any open sqlite connection plus the decision-log records, so a remote read-only front end can reuse it; the local command stays as a fallback.

#### Wider log and data access for the dev Mac (follow-up to #377)

- **Console log 503 fixed.** The scrubber rebuilt URLs with a parser that raises on a malformed URL (and, on newer Pythons, on its
  own `https://[host]` placeholder), which failed the whole answer. URL handling is now regex-only, scrubbing is idempotent, and one
  bad line is withheld on its own.
- **Only credentials are scrubbed now.** API keys, tokens, private keys, auth headers and passwords are masked and the answer still
  fails closed on them. Team names, tickers, prices, balances, outcomes, emails and hostnames are kept.
- **Auto cash-out records name the legs** (`picks`) instead of only "Combo N".
- **Read-only data window** (`source=db`): SELECT-only questions about the collected data over the same endpoint, same code, same
  Tailscale-only reach, same "Let the dev Mac read logs" switch. Client: `tools/read_prod_logs.py --source db --table X --since ...`
  or `--sql`. The database file is never sent.
- Settings sheet wording: plain English, no Terminal steps.
- CLAUDE.md hard rule 9 reworded: query results over the endpoint are allowed; the database file, key and `~/combowatch` are not.
- **Money follow-ups from the independent review (#499, #500, #496; nothing loosens a guard).** `flex_fb_events` returns ONE entry per sale (its
  first comparable retry, stamped with the sale's last retry time), so the learned fallback share (`FLEX_FB_MIN_N` = 20) needs 20 different sales,
  not 20 retries; the per-league pre-check counts distinct positions too (`t_flexlearn.py`). `book_depth_shared` (a fetch at most 3 s old, else
  fresh) serves the two selling-guard reads (`break_ok`, the learned score-age check); `max_age=0` stays a truly fresh read for every buy, sale
  and hedge check (`t_bookshare.py`). `ledger_price_paid` with no saved `unit_cost` is `(cost - sell_fees) / n_bought` (display only;
  `t_storecounts.py` C3b). #498 was already done by #515. #501 (learn the loss-cut clock cadence) skipped: bounds not agreed, no evidence.
- **Money batch D (#421, #452, #450; no new switch).** `autosell_pass` (standing take-profit, dormant while `RESTING_SELLS_OK` is False) returns
  at once when `trading_paused()` (unreadable = paused); Pete's Cash out taps do not use it. `order_legacy_body` keeps the forced `reduce_only` for
  a sell intent (#443). `fetch_account(max_age=0)` sends `fresh` so the hub's `account` op skips its 3 s `HUB_FRESH_FLOOR` and reads
  Kalshi once; other `max_age` values are unchanged (#271), an older watcher ignores the key. Test: `t_money_d.py`.

**Release 142: Cautious default loss cut: 12.5% win chance, on from day one (Pete, option A).**

**What changed.** The learned "cut loss" in `exit_policy` used to be off until a league had its own 30+ results. It now starts
ON for every league's combos at a **12.5% win chance** (`LOSS_CUT_DEFAULT`), through `smart_params` (`loss`, `loss_src:
"default"`). Singles are not included (the evidence was combos only).

**Nothing else loosened.** Every guard is unchanged: `stop_loss_leg` (fresh live score, not halftime, at least half the game,
pick under 50% and 20+ points under its pregame chance, 3+ checks over 3+ minutes), a real Kalshi offer, at least 2% of cost
(`CUT_ACCEPT`), at least 97% of the first offer, Pause, and the Auto cash-out and Smart profit-taking switches. No new money
movement: it only changes the starting value from "never".

**Per-league tuning replaces it.** A league's own value (30+ results, `SMART_BOUNDS["loss"]` 10-30%) wins over the default.
`smart_tune` now tunes from 12.5% rather than from "never", and marks `loss_off` if it ever chooses to stop cutting; only that
explicit choice (or self-tuning's smart_loss set off) keeps a league off. A borrowed sport/everyone value is still never used.

**Switch.** `loss_cut_default` (Settings > Cash out, default ON, synced to the Pi). Off = exactly the old behaviour.

**Measurement.** Every firing is logged in the sell log as `loss_cut`: `{src: "default"|"league", cutoff, chance, offer, cost,
legs}` next to the usual `offer`, `cost`, `chance`, `picks`. Re-run the replay (fit first 70% by time, score last 30%,
game-day bootstrap) at about 30 settled combos per league; move the default or switch it off if a winner is cut or the extra
dollars turn negative.

**Evidence is thin (be honest about it).** 131 settled combos, about 13 game days. At 12.5%: 18 cuts, no winner cut, about +$59
versus holding but only about +$10 versus what prod already did. Out of sample: 4 cuts, about +$13 versus prod, bootstrap range
roughly $0 to +$39, so it may be flat. 15% cut a winner. This is a cautious start to be re-measured, not a proven gain.

**Stepper.** Self-tuning (knob) stepping now judges a league from 12.5% (what live really uses) unless the league was explicitly
turned off, and a brake resets a league's loss cut to 12.5%, not to "off". The default is never double-applied: a step or a
league's own value replaces it. The Bet card / loss chip (PR feat/loss-chip) reads the same `smart_params` fields, unchanged.

**Tests.** `tests/suite/t_cutloss_default.py` (default fires under guards; not above 12.5%; not when any guard fails; switch off
restores old behaviour; league value overrides; firing record). `t_cutloss.py`/`t_tune.py`/`t_knoblive.py` updated for the new default.

**Release 142: Money batch E: real-offer card, veto flapping, per-call fresh read (#525, #475, #536/#450).**

- **#525 (card wording only).** Smart sell's card said "holding off asking Kalshi" while a combo was backing off, even when Lock in
  (armed: the peak reached its arm line) or a guarded stop-loss could still ask Kalshi, because auto cash-out sends those two asks past the
  back-off. The card now treats an armed Lock in like a ready stop-loss. Display only: `real_ask_gate(readonly=True)` still changes nothing.
  The "over the bar but under cost" test in `t_realoffer_227.py` now also checks the decision log says "below what you paid", so it is the
  cost rule that stops the sale, not the bar (it fails when that rule is removed). Item 3 of the issue (no hourly cap on exempt asks) is left as
  it is: same 60 s cadence as before #514, a cap on a stop-loss would delay a loss cut; open for a decision.
- **#475.** `mkt_learn`'s recency check (the newest 30% of a group's markets) now has to clear zero by `MKT["hold_se"]` (1.0) standard errors of
  that slice, not just be above zero, and a group that was vetoed stays vetoed until the check has held on every run for `MKT["hold_wait"]`
  (2 hours). So a `hold_gain` hovering near zero no longer flips the weight, and `longshot_leg_fair` with it, from one run to the next. Only
  stricter than before: a weight the old rule vetoed is never given. The history (`MKT_VETO`) is in memory; after a restart a group that was never
  vetoed is judged by the margin alone with no wait. The Settings switch `mkt_hold` off still means the in-sample bar alone. Test: `t_mkthold.py` section 8.
- **#536 (follow-up to #450).** The must-be-fresh flag for the hub's `account` read is now an argument of that one call
  (`_fetch_account(fresh=True)`), not the module global `ACCT_FRESH`, so a read another thread starts or finishes in between can no longer clear a
  guard's flag. Behaviour is otherwise as in #533. Test: `t_money_d.py`. The sibling flag `ACCT_HUB_STALE` is still a module global (it only decides
  whether a held-back copy is cached; guard reads never use the cache): left alone, noted for review.

**Release 142: Wording batch C: self-tuning card and test push (display and notification wording only).**

Nothing about when or whether a sale, hedge or buy happens changed, and no number the app tunes changed.

- **#304:** the "The brake" sentence on the registry card is one short line: "if 4 automatic sales in a row, or 5% of a month's
  automatic-sale stake, got less than holding was worth at the time, a league goes back to its starting numbers for 14 days
  (any number it had made stricter stays)."
- **#283:** a change the app made since you last opened "What self-tuning changed" now carries a small "New" tag (opening the
  card counts as a visit; the very first open tags nothing). The "self-tuning test, nothing changed" brake message no longer
  sends a phone push when self-tuning is off; it stays on the Results card. The live brake push (self-tuning on) is unchanged.
- **Already done on develop, no change here:** #313 (Selling at a loss says where Let it tune itself is on; Prefer hedging has no fixed
  "5%"; dimmed rows say why), #307 items 3-4 (brake banner says "keeping any number it had made stricter"; haptics card lists the
  folded Settings headers), #304 first half (one phrase, "worth at the time"; header counts a brake), #283 intro split into
  what moves / the bar / the brake with "clearly more than luck", and "Where it stands now" not repeating a Changed value,
  #290 (one progress line per league; "skips helping" only when it holds a league back, PR #547).


#### Fee focus: what fees really cost, and would fewer, bigger bets help (measurement only)

**Section:** Selling > "Early-exit value test, phase 1" (next to `tools/exit_replay.py`)

`tools/fee_focus.py` is a read-only analysis script, one standalone file (it copies exit_replay's read-only helpers, so
it needs nothing else). The Air's updater copies only the app's own files, so `tools/` is not in `~/combowatch`; one line
fetches the script (public code, no key) and runs it (from a full clone: `python3 tools/fee_focus.py --out ~/fee_focus_summary.json`):

```
curl -fsSL https://raw.githubusercontent.com/peetah-138/nfl-combo-planner/develop/tools/fee_focus.py -o ~/combowatch/fee_focus.py && python3 ~/combowatch/fee_focus.py --out ~/fee_focus_summary.json
```
 It opens `combo_history.db` with the same read-only helper as
`exit_replay.py` (sqlite URI `mode=ro`), never writes to it, makes no network call and needs no key. It prints and writes
**group aggregates only**: no tickers, no dates of individual bets, no order ids, no balances; any cell with fewer than 20
bets prints "n<20, hidden". Missing tables or columns print "skipped: ..." for that part and the rest still runs. It is
descriptive: nothing in the app, no buy, sell, sizing, cap or gate reads it, and no live behaviour changes.

**Part A, fees (ledger).** (1) Recorded entry fee vs the standard `ceil(0.07 x n x p x (1-p))` per order, by single vs
combo, both against the unrounded and the cent-rounded formula (this answers the open "what do combos pay" question; the
combo ratio is exact on single-fill rows, `nf == 1`; zero-fee combos stay in the sample, so a true "combos pay no entry fee" shows as a ratio near 0 and Part B then uses that ratio). (2) Fee as % of stake by stake bucket ($0-1, 1-2, 2-5, 5-10, 10-25,
25+) and price bucket (<15c, 15-30, 30-60, 60-85, 85+), and the rounding excess (the cent round-up) as % of stake.
(3) Round-trip fees for bets sold early vs held, per bucket, and whether rebates or refunds show (negative or zero fee
rows; the ledger keeps only fee totals, so a refund netted inside a positive total is invisible).

**Part B, few strategic bets.** Net return per $ staked after fees, with game-level bootstrap 95% ranges, by grade, EV
quartile, stake bucket and bets that day (1-2 / 3-5 / 6+), on the real ledger and on the settled `sb_paper` book (every
paper bet re-scored at the app's flat $5 with whole contracts and the fee rounded up; combos use the Part A ratio).
The same grade and EV cuts are also run on the REAL ledger bets that the paper book scored too (matched on the sorted leg
tickers; `real_bets_by_paper_grade_and_ev`). Then the what-if: only the top N (1, 2, 3, 5) bets a day by EV, at 1x, 2x and 3x the paper stake, fees recomputed with
rounding. The rule is picked on the first 70% of days (best per-dollar among the 2x and 3x rules) and scored on the last
30%; `paper_book_as_staked` (the paper book at its own stakes, not real P/L) is printed beside it.

**Caveats the output states.** Lost singles have no recorded size unless a `sell_log` row exists, so price-bucket and ratio
cells lean toward won and sold rows. `ledger.fees` sums over fills (ratio exact only for one fill). `sb_paper` covers
about 60 days, is a different population from real buys, and its recorded `plain` uses the app's unrounded fee model.
Top-N cells shrink fast; hidden cells mean "too few to say". A past sample, not a decision.

Tests: `t_feefocus.py` (synthetic history: byte-identical file after, no tickers or dates in the output, cells under 20
hidden, the combo fee ratio read right at 1x and 2x, the 70/30 simulation grid, missing tables and files degrade).

#### Loss-cut default: review fixes (#556 follow-up)

- **Pre-marker "never cut" leagues stay off.** A league with 30+ results and no loss cut, with no `loss_off` key at all (tuned
  to "never" before the marker existed), is now treated as having chosen "never cut", so the 12.5% default does not override it.
  Read-time only, nothing is rewritten. An explicit `loss_off: false` or a league under 30 results still gets 12.5%.
- **Fails closed.** If `_loss_cut_chosen_off` cannot read the settings it now returns True (no default cut), not False.
- **Doc fix.** `loss-cut-default.md` said a brake resets a league to 12.5%; the code applies no default while braked.
- Tests: `tests/suite/t_cutloss_default_legacy.py`; `t_cutloss_default.py` untouched-league case now uses under 30 results.

#### The loss guards are judged on the decisions that really run (issue #265)

the full change (not the "worse of two" shortcut) after the Opus review of #576 held this out.

`sl_prog`, `sl_drop`, `sl_checks`, `sl_span` and `sl_gap` gate two decisions: the manual stop-loss switch and smart sell's
learned loss cut (`stoploss_params`, `sl_confirm_params`, `_cut_guard_ts`). The weekly stepper judged them on the switch's
replay alone (`_sl_replay`), so a step could be justified by a feature that is off and move a number a live feature uses.

##### What changed

- `knob_judge("sl", ...)` for those five knobs now calls `_knob_res_loss` per bet, on `knob_loss_drivers(vals)`:
  the **learned cut** runs when smart sell is on and the group has a cut-off (the cautious default 12.5% included); the
  **stop-loss** runs under Settings > Selling at a loss = Allow, or under Let it tune itself when the group's own
  `sl_auto` is on. Cut only: the cut's real-record replay (`_knob_replay_at`, i.e. `_replay_real`, the guards gating its
  loss cut). Stop-loss only: `_sl_replay`. Both: whichever would have sold **first** on that bet (on a tie the lower
  result), because both would sell the same bet once. Neither: the bet's settled result, so the step gains nothing.
- Net dollars after fees: the replays' sale prices are Kalshi's offers (or the estimate, with the 3% haircut on a loosening
  step, #285) against what the bet cost; singles are not in this judge (loss guards are combos).
- Out of sample: unchanged `knob_evidence` (only bets after the group's last step, step picked on the older 70%, the newest
  30% must also gain). Brake, one mover per value, borrowed values only stricter, the start while braked: unchanged.
- New for a **loosened** loss guard (also held tighten-only, see below) (`sl_prog` or `sl_drop` below the live value; the counts can't go below their start): the
  bootstrap range of its net gain must be above zero too (the same check `sl_feed_age` and `brk_*` already had).
  A tightening step keeps the ordinary bar.
- Fail closed: no price record or damaged evidence for a bet raises `KnobJudgeUnreadable`; the stepper marks that knob
  `unread` (logged, nothing moves) and carries on with the league's other knobs.
- Untouched: `sl_auto`'s own judge, `_sl_tune` and everything smart_tune does with "Let smart sell tune its own numbers" OFF
  (the old numbers exactly), the guards themselves, Pause, caps, rule 8. No new automatic money movement: it only changes
  which step the existing self-tuning may take. The registry text for the five knobs now names the new judge.

##### Loss guards unlock on evidence (#193; replaced the tighten-only first run)

Pete: full auto should adjust almost everything when the evidence backs it. The five loss guards no longer wait for a hand-set
marker to LOOSEN. A loosening step goes live (one small step, paced by new settled results since the group's last live step,
never the calendar) when ALL hold: the existing judge clears the whole shared bar (older 70% pick, newest 30% agree, net of
fees, bootstrap low end above 0, min sample); the brake is not cautious; the setting is not frozen, paused or held after an
Undo; the saved-numbers file and the control file read cleanly; Pete has not forced it off; the step is one registry step inside
the bounds. Otherwise it is logged `would have loosened` with the reason in words. Tightening is never gated.
- `lg_unlock(...)` is the decision; `lg_bounds_ok` the outer floors; `lg_marker()` reads `lg265_loosen_ok` from the file itself.
  The marker is now only a force-OFF: `false`, a damaged file, or any non-boolean value = never loosen (fail closed); missing or
  `true` = the evidence decides (`true` adds no power). `_knob_put_blocked` rechecks it at save time.
- Hard outer floors, never crossed: `sl_prog` never under 35% (`SL_PROG_FLOOR`), `sl_drop` not under 10 pts, `sl_checks` not
  under 3, `sl_span` inside 180-600 s, `sl_gap` not under 120 s. `sl_feed_age` and the fresh-score, in-play, two-sided-book and
  halftime-break floors are not loss guards here and are never loosened.
- A loosening is a trial: `e["lgu"]` = {knob, from, to, at}. `lg_trial_verdict` keeps it pending until `LGU_KEEP_N` (10) fresh settled
  bets, then keeps it, or reverts it (a live tightening step back to `from`) when going back would have gained. `lg_unlock` refuses any
  loosening in a league while one is still pending (one at a time across the five guards). Never mark kept before the fresh-bet count.
- `sl_checks`, `sl_span`, `sl_gap` start AT their bound (3, 180 s, 300 s): they cannot loosen past their start. Their only loosening is
  back toward the start from a tightened value. Do not read the bounds tests as proving a loosening range that is not there.
- `_knob_save` over a damaged file keeps a `.damaged` copy and writes `lg265_loosen_ok: false` (loosening stays off; the save is not refused
  because the brake and Undo use it too).
- `sl_prog` going BELOW its 50% start is decided PER LEAGUE. `ecg_gate(now)` returns `{verdict, n, need, leagues: {lg: {floor, by}}}`:
  for each league it replays that league's own `early_cut_shadow` rows (`ecg_gate_rows(rows, lo, group, since, strict)`) in the played
  window [lo, 50%), one result per real game and side (`ecg_real_game`: the date-and-teams part of the ticker), the cut compared with
  the later cut at 50% (else holding), and steps the floor 45, 40, 35 only while each wider window qualifies. A loosening step also needs
  the strict per-group gate `ecg_unlock_gate` (30 results since the group's last step, t of 3, bootstrap 2.5th percentile) because
  `knob_tune` asks it for sl_prog going under 50%. The shared rule is `early_cut_cond` (the same function the offline report's `would_cut`
  mirrors; a parity test pins both, plus `LIVE_SPREAD` and `FEE_RATE`). The verdict is kept in memory (`ECG_CACHE`, refreshed by
  `ecs_tick` and each weekly run, 6 hour ttl) so the sell path never reads the database.
- The sell path: `more_prog_floor(now, league)` is the league's floor only while the cache is fresh and its verdict is QUALIFIES (else 50%).
  `stoploss_params` uses `max(saved sl_prog, more_prog_floor)` so a saved value under 50% is never trusted without the verdict, and
  marks `early`. Below 50% `stop_loss_leg` and singles B (`more_eval`) both also need `early_cut_live` (a modelled win pick, a fresh
  two-sided book, `early_cut_cond` true). B keeps `max(learned, 0.50)` unless that league's gate and the live condition both hold, and
  clamps `sl_drop` to the 20-point start. `MORE_PROG_MIN` no longer exists.
- Log wording: "the loss cut can now act earlier: 45% of the game instead of 50%" (and the matching lines for the other four).
  Undo, Freeze, Back-to-start and Drift treat these steps like any other knob step. `ap_status_view` has a `lossguards` block
  (state, plain text, early-cut line from a FRESH verdict only, leagues where a guard has loosened) shown in the Full auto tab and `ap_status_lines`.
- Tests: `t_lossguard_unlock193.py`; `t_lossguard265.py` section 6b now covers the marker as a force-off.

##### Known gap, not fixed here

With the self-tuning switch OFF, smart_tune's older mover `_sl_tune` (writing `sl_prog`/`sl_drop` into smart.json, read
by `_knob_sl` near `nfl_combo_planner.py:26647`) can still loosen those two guards on its own stop-loss-only score. This
change and its tighten-only rule do not touch that path ("off = the old numbers exactly"). Filed as a separate issue.

##### Which live numbers can move, and by how much

Only these, only one step per league per weekly run, and only when the bar is cleared; bounds are the registry's:
`sl_prog` 35-90% of the game (step 5 points, start 50%), `sl_drop` 10-45 points (step 5, start 20), `sl_checks` 3-6 (step 1,
start 3), `sl_span` 180-600 s (step 30), `sl_gap` 120-300 s (step 30). The counts never loosen below their start. A league
borrows only the stricter value of its sport's or everyone's.

What moves versus the old judge (the old one's answer vs the new one's, dollars on one recorded game, stake $10 payout $20,
a pick falling from 60% to 10% late in Q3; reproduced in `t_lossguard265.py`):

| Settings | Step | Old judge | New judge |
|---|---|---|---|
| Let it tune itself, sl_auto off (a cut-off set) | `sl_prog` 50 to 55% | -0.98 | 0.00 (the cut is unmoved) |
| same | `sl_drop` 20 to 15 pts (a LOOSENING step) | +0.66 | 0.00 (no stop-loss runs) |
| same | `sl_span` 180 to 210 s | -0.98 | -1.64 (the cut would not have confirmed) |
| Allow (guarded) | `sl_prog` 50 to 55% | -0.98 | -0.98 |
| Allow (guarded) | `sl_drop` 20 to 15 pts | +0.66 | +0.64 |

So for the common setting (the cut on, the stop-loss off) the old judge could have loosened `sl_drop` on a feature that
was off; the new one cannot. Steps the old judge would have taken for stop-loss reasons stop; steps that matter to the cut
(and were invisible before) can now qualify. Under Allow the answers are close, because the stop-loss sells first.

Honest limit: Pete's real price history is not on this machine (it lives in the watcher's database), so there is no
replay over it here; the table is a recorded-game fixture plus the random-state tests. The first weekly run after release
logs every guard step it considers in `knob_shadow` (status `qualifies`, `vetoed`, `below`, `unread`), so the effect on the
real record is readable before a second step is taken.

##### Tests

`t_lossguard265.py` (drivers per setting; the old vs new numbers above; earliest sale, tie, one rides on, neither;
neither runs = no gain; `sl_auto` judge unchanged; unreadable record = no step and the other knobs still judged; the five
use the new judge; `_sl_tune` untouched). Existing `t_knobpr567.py`, `t_knobstep.py`, `t_knoblive.py`, `t_knobreal.py`,
`t_knobs.py` and `t_stoploss.py` pass unchanged.

#### money-i-144: money backlog, last third (#551, #300, #302)

Three guard-side fixes. Nothing here adds an automatic buy, sell or hedge, loosens a guard, or touches Pause, caps or rule 8.

- **#551a, books-weight veto (`mkt_learn`):** a run where a group is not earned at all used to delete its veto entry, so the next
  good run was earned at once and the 2 h wait (`MKT['hold_wait']`) was skipped. The entry now stays and its clock restarts
  (`since = None`). Stricter only. The Settings switch off (`mkt_hold`) behaves as before (in-sample bar alone).
- **#551b, Live card:** the "Lock in" line (`lock_at`, `lock_armed` in `_smart_trigger`) now uses the tuned `trail_arm` and
  `trail_arm_cost` that `exit_policy` really sells on (via `knob_exit_prm`), not the fixed 60% / 1.5x. Display only.
- **#300, brake footing:** the combo discount at the sale (`rec["disc"]`, already in the decision file) is now stored in
  `sell_log` (new `disc` column, added to old files) and `knob_sale_expect` uses `max(today's discount, the one logged at the
  sale)`, ignoring unusable values. Never lower than before, so the brake can only trip sooner, never later.
- **Fallback:** if only the `disc` column cannot be added, `sale_store` still stores `live` and `ask` (`STORE["sell_disc"]`).
- **#302, test only:** `t_money_i.py` adds the `auto_sell_now`-level test (learned 0.99 slip: an offer at 0.98 x the line is
  skipped, 0.995 x sells, 0.97 control sells at 0.98).

##### Live numbers that could move

1. The self-tuning brake (`knob_brake_check`) can trip a little sooner for a league whose combo sales were made when Kalshi's
   discount was higher than it is now. A brake puts that league's tuned exit numbers back to their starts (the strict direction).
   Single sales, thresholds, `KNOB_EPS`, the streak length and the 30-day share are unchanged.
2. A books-weight (`MKT_W` weights, so `longshot_leg_fair`'s blend vs Kalshi's mid in the 65-80% long-shot band) can stay 0 for up
   to 2 h longer for a group that flaps between not earned and earned. Weights are only ever removed, never added or raised.
   The veto record is in memory, so a restart still clears it, as before.
3. A braked league loses the default 12.5% loss cut (existing behaviour: no cut is the strictest while a brake holds), and the brake can now trip sooner, so the default cut is dropped sooner. Worst case about $1 of salvage on a $10 payout per combo that would have been cut. Pinned by `t_money_i.py`.
4. The Live card's "Lock in arms at $X" figure changes for a league whose arm numbers were tuned. Display only; the sale is unchanged.

Nothing else: no stake, price, floor, slip, cap or buy decision changes.

##### Not done (from the last third of the money list)

- #519 (needs Pete: whether a Settings card / enforcement is wanted, and the caps), #299 (needs Pete's view on the #284 wording and
  the band), #301 (needs a design decision: pricing both judge directions the same way moves tuned values), #353 (the server half
  adds a card state on the buy path; the client half already ships), #246 (PR #593 is open on it; the rest is the sell-path text).
- #302's replay differences (auto cap, retries at 0.97, ask throttle, offer timestamps) change the judge's results and wait for a
  decision; only its requested test is added here.

#### learn-c-144: learning follow-ups (#477 #476 #474 #309 #291)

**Already on develop, skipped on purpose (nothing changed for them):**
- #477 league blend double counting: fixed in #549 (`_lgsh_minus`, disjoint counts; `calib_fair` unchanged).
- #476 league shadow dollars gate: shipped in #549 (`league_shadow_q`, `lgsh_gate`).
- #474 mkt_learn holdout: #549 made the weight pick on the oldest 70% and require a gain on the newest 30% (stricter-only), #566 added `mkt_holdout_report`. What is left (a holdout that may pick a weight the old rule would not, and the inert `hold_min`) is a measure-before-change pass on real settled data and would loosen a live number, so it stays open.
- #291 paper book: #566 added the panel's one-per-game-and-family, spread/total share and daily-size rules. The rest (ahead floor, fill cap by depth, buying at approval time, a stage-3 extras budget) needs data that is not recorded or a stage-3 definition that does not exist yet; paper only, left open.
- #309 bullets 1 (labels, #564) and the `ideas.js` NaN check (`pct(null)` already returns a dash, `common.js`).

**Done (#309 nits, read/record side):**
- `_knob_items`: a cashed combo's `kick` is now its game start (`_knob_game_kick`: recorded kickoff, else the first in-play tick, else the buy time as before; never earlier than the buy, so a combo bought in play replays from its buy as before), so the stepper's "after the last step" filter and 70/30 holdout place it right.
- `sb_resolve`: the second (universe) look skips rows the first batch already holds, so a full batch no longer wastes its second look on repeats (more universe results resolve per pass; nothing else changes).
- `_sb_results` reads `exit_shadow` in pages of 20,000 by (ts, rowid) (`_sb_rows_chunked`) instead of one read of up to 200k rows under the store lock the panel buy thread shares. Same rows, same order; a read error in any page raises (`store_rows_strict`) instead of truncating.
- Test gap: `t_knobfloor_309.py` runs `auto_sell_now` with `auto_slip` at its lowest allowed value (0.90) and shows a profit sale under cost is not made and the daily cap still stops the next sale; it also pins that `cut_accept` 0 and values below a knob's minimum are refused.

**Live numbers that could move:** none directly (no buy, sell, size, price or cut-off is changed). Indirectly, the knob stepper's judgement of the cashed combos moves with the corrected start time (which bets count as before/after a step and which fall in the newest 30%), so a knob step could land one round earlier or later; the stepper's own bounds and stricter-only rules are unchanged. `sb_resolve` may settle more Smart Buy universe rows per pass, which feeds only the stricter-only early look.

Tests: `t_learnc_309.py` (kick, paging, resolve), `t_knobfloor_309.py` (lowest knob values through a real sell pass). Both fail on the old code.

#### Hedge weighed before a below-cost cash-out (#312): hedge weighed before skipping a below-cost cash-out (#312)

Split out of #599 because it adds a NEW automatic hedge BUY trigger (a below-cost sale offer can now lead to an automatic hedge). Pete opted in on 2026-11-27 ("Yes, build it in"); Opus-reviewed OK.

- Switch `hedge_before_loss_skip` (default ON): in `auto_sell_now`, when the offer is below cost (and not a guarded stop-loss), a hedge is weighed first. Requires `auto_hedge`, all existing hedge guards, the fresh-price check, and a hedge that locks in at least the cost. Otherwise the old skip stays. A below-cost sale never happens on this path.
- Hedge records on this path are not tagged `stop_loss`/`fee_loss` (they are not stop-loss sales).
- Live number that could move: auto cash-out may place a hedge buy it previously skipped.

Tests: `tests/suite/t_rank_e312.py`, `t_combofee.py` (source assertion).

Pete opted in on 2026-11-27.
