# In-game trading: buy and sell during a game on a likelihood of profit (design, measure first)

Status: design only. Nothing here is built. Line numbers are against `nfl_combo_planner.py` on develop at release 182 and will drift.
No dollar amounts anywhere: prices are 0..1 (or cents per contract), limits are shares of existing caps.

Pete's ask: Full auto should also BUY and SELL mid-game whenever it can find a likelihood of profit. A day-trading mindset: many small,
incremental trades, not maximizing every game. Graduated live share and small capped exploration from day one, no opt-in, evidence (not the
calendar) moves the share, all outer limits unchanged.

## 0. The one-paragraph honest version

The cost of a round trip is the whole story. Kalshi's fee is `FEE_RATE * p * (1 - p)` per contract per side (line 9914, 7%), about 1.75 cents
at a 50-cent price each way, plus the bid-ask gap (median 1 cent in the history replay, wider at big plays). A buy-then-sell therefore has to
find roughly 4 to 5 cents per contract of real edge before it is profitable; holding to the end pays only one fee. Our own history replay
(`docs/results/kalshi-history-first-run.md`) already found that "sell at +3 / +5 / +10 cents" rules LOSE 4 to 5 cents per dollar staked
against holding, and that holding itself costs 4 to 5 cents per dollar. The model gate says the Kalshi mid beats our win-chance models. So a
generic "find trades" engine will most likely find nothing. What can work is narrow: a specific mechanism, a small slice of signals, a state-aware
exit, tiny stakes, and a measured verdict per league and per strategy. The design is built so that "nothing qualifies" is a cheap, bounded,
visible outcome, and so that if something does qualify it grows by evidence.

## 1. What exists today (file:line, develop at 182)

### 1.1 Mid-game BUYS

| Path | Where | What it does | Evidence/gating |
|---|---|---|---|
| Panel and Full auto buy games already under way | `panel_live_games` 23928, `live_model_chance` 23870, `live_recheck` 23975, `combo_live_fair` 23992, `_start_ok` 24027, `_buy_panel_bet` 25524 (re-prices every live leg on a fresh score), `_reprice_inplay` ~25673, setting `panel_live` default ON (`live_panel_on` 23814) | Adds started games to the panel. A game in play never uses its pre-game fair: fresh sportsbook line (<=180 s) else the live model (calibrated per league by `live_fairs`). Needs fresh score (`LIVE_SCORE_AGE` 120 s), in play, Kalshi gap <= 6 cents (`LIVE_SPREAD` 642), not >= 95% decided, Kalshi mid within 8 points of our chance. Combos and singles; spreads, totals, sell-early favourites stay pre-game. | Same cut-offs, sizing (`_size` 22286, quarter Kelly) and per-league learning; CLV not counted for live buys. Results shows "Bought during the game, by league". Pete's own entry for in-play, but it is a HOLD-TO-SETTLE buy picked at panel cadence, not a trade with a planned exit. |
| Smart Buy in-play gate | `inplay_exit_ok` 48356, `comeback_judge` 48201, `smart_buy_ok` 47222, `live_exit_ok` 21126 | Judges an in-play candidate on its chance of a profitable EXIT (exit simulator on the live state plus a comeback model), fails closed. | Gate on the panel and on tap buys, not an independent entry source. |
| Live buy ideas (Pete's tap) | `live_ideas` 21497, `idea_single_buy` 21157, `live_single_bar` 21087 (paper: learned bar from `live_fairs` overstatement) | One-order single-game buys on Pete's tap, one order per idea per 120 s. | Manual only; no automatic buying. |
| Double down | `chooser_dd_decide` 42355 (pure), `chooser_dd_pick` 42432, `chooser_dd_shadow` 42410, `chooser_dd_act` 42510, `chooser_dd_quote_gate` 42474, `DD` 42268; hook in `auto_sell_now` 7494 after sales | Buy ONE more contract of a HELD COMBO when forward value (risk-adjusted chance x payout less all-in price) beats the 5-cent margin, chance >= 10%, chooser's own decision is HOLD. Own marker (one try), own daily limit (2), counts toward every Full auto limit. | `chooser_doubledown` default OFF, strict per-league gate (30 episodes, t>=3, 3 days, train and holdout, bootstrap low > 0). Combos only; no single-market entry. |
| Slate manage | `slate_manage_on` 50925, `slate_manage_note` 50952, `slate_manage_flush` 50993, `slate_manage_resolve` 51019, `slate_manage_gate_rows` 51045 | RECORD-ONLY shadow of managing pieces of a slate week. | No live action. It is the template for a shadow table (flush, resolve, gate) |
| Full-slate buy | `fullslate_*` (CLAUDE.md, release 174) | Pre-game weekly slate. | Not in play. |

There is NO automatic path that enters a single market in play as a planned short-horizon trade, and none that buys a contract because the price moved.

### 1.2 Mid-game SELLS

| Path | Where | Notes |
|---|---|---|
| Plan cash-out, take-profit, lock-in, smart sell for combos | `auto_sell_now` 7494, `take_profit_reason` 7178, `sold_today` 5975 (shared daily automatic-sale cap) | Pete's own rules; outer limits, never overruled by the chooser. |
| Singles, spreads, totals | `smart_sell_singles` 9180 (`SINGLES_SELL_AGE` freshness) | Fixed-bar rules plus the learned loss cut. |
| Loss cut and stop-loss | `stop_loss_check` 6538 (3 checks over 3 minutes, fresh feed `SL_FEED_AGE` 150 s), `fresh_live_score` 6377, `at_break` 6207, `break_ok` 6337 | Guard family every live money action reuses. |
| Hedge | `hedge_guard` ~6618, `place_hedge` 10007, `chooser_hedge_act` 41960 | Buys the OTHER side of a last game (an in-play buy with a purpose). |
| Per-combo chooser (hold / sell / cut / hedge / double down) | `combo_decide` 39631, `CHOOSER` 39604, `_chooser_row` 40018, `chooser_cycle` 40158, `chooser_cycle_singles` 40309, `chooser_cut_pick` 41742, `chooser_ask_nominee` 41817, `chooser_recheck` 42092 | Forward-looking EV in cents per contract; a non-HOLD must beat HOLD by MORE than 5 cents. |
| Graduated live share | `chooser_live_fraction` 41272, `chooser_grad_member` 41291 (sha256 bucket of position id, stable across Mac and Pi), `_chooser_allowed` 41303, `GRAD` 41184, `chooser_grad_calc` 41210, `chooser_grad_refresh` 41229 (hourly), `chooser_posterior` 40826, `_grad_shrunk` 41431, `chooser_grad_budget_ok` 41386 (hard weekly give-up budget + act count), `chooser_grad_act_ok` 41580 | 10% share to start, up to 50% on the pooled posterior, 100% only where the strict gate passes. This is the pattern to copy for entries. |

### 1.3 Data we already collect in play

* Live recorder (`lr_*`, 48961 `LR` .. 49625; table schema at `LR_SCHEMA` 49362; switch `live_recorder`, default ON): `lt_quote(ts, ticker, league, game, bid, ask, mid, src)`,
  `lt_game(ts, league, game, team_a, team_b, score_a, score_b, period, clock, poss, frac, poss_side)`, in its own `live_ticks.db`. Batch order-book
  read, one call per 2 s, 30 a minute, 100 markets a call (`lr_poll` 49165); rows only on change plus a 10 s heartbeat (`lr_quote_rows` 49199).
  **Caveats that shape the backtest:** (a) top of book only, NO size or depth, so fills at size cannot be tested; (b) targets are markets we
  hold or the engine already watches (`lr_targets` 49045), so the sample is not all games, and combos are recorded through their legs only;
  (c) a state row is written when WE saw the score change, not when it happened, so the recorder cannot by itself say whether the book moved
  before or after our feed.
* `bp_path` (history DB; `docs/EXIT_REPLAY.md`): bid, ask, depth, fair, lead, share of game left, per market at 1 minute cadence in play: coarse but has depth and a longer history.
* `live_fairs` (live model chance vs outcome, one reading per game), `chooser_shadow` (rows with `lqs_mid/state/stack/d/t/poss`; `lqs_hook` 39986, `lqs_gate` 39950, `tools/live_q_stack_report.py`).
* Kalshi public 1-minute candles for settled games (`tools/kalshi_history_replay.py`; NFL 505 and NBA 1,699 winner markets in the first run). No depth, kickoff estimated.

## 2. Candidate live-entry strategies

Rule for admission: a strategy must name (1) the mechanism that creates mispricing, (2) who is on the other side and why they lose, (3) what it
costs and (4) the data that would refute it. Anything that cannot answer all four is rejected as analyst cosplay (section 2.3).

### 2.1 Candidates, with evidence rating (what we can learn from data we already have or soon will)

Evidence scale: A = testable now on recorded ticks plus outcomes; B = testable after more games or small recorder change; C = needs data we do not have.

| # | Strategy | Mechanism | Costs it must beat | Evidence available | Prior (honest) |
|---|---|---|---|---|---|
| E1 | **Reaction after a state change, in either direction** (one event study; its SIGN decides which side to trade): around each score change / period end / possession-changing big play, how does the executable ask/bid path look at +5 s .. +300 s? If the mid keeps moving the same way after our feed shows the event, the book is slow and we can follow (buy the beneficiary). If it moves back, the first print overshoots and we can fade it. | Slow repricing of a thin book, or liquidity vacuum overshoot at big plays. | Entry at ask after latency L, exit at bid, two fees, spread widening at plays. | A for lead/lag and path, from `lt_game` x `lt_quote`. | Follow-the-score: LOW. Our feed (ESPN) is almost certainly later than the market's own data, so the book has moved before we see the event. Fade: LOW to MODERATE; this is the only version that does not need us to be faster. |
| E2 | **Mean reversion after an unexplained jump**: a mid move of at least J points within W seconds with NO state change in the preceding window (not an event; a single big order or a pulled quote) and a fresh score showing nothing happened. | Thin book, one order moving price, liquidity providers re-quoting. | Same, plus the risk that the jump is information we cannot see (injury, lineup, a score our feed has not shown yet). | A (a no-state-change filter is available in `lt_game`). | LOW to MODERATE. Adverse selection is the killer: the jump is often information. The freshness check (did the score feed also move within the window) is the filter. |
| E3 | **Stretch-state price vs calibration, held to settlement**: in a price bucket (for example 85 to 97 cents late in the game, or 5 to 15 cents), does the ask under- or over-state the realised win rate by more than one fee plus the gap? Entry is one buy, exit is settlement or an early bid if state-aware exit says so (only ONE fee if held). | Documented favourite/longshot style miscalibration; in play, blowout-protection premiums. | One fee and the gap, not two. | A on `lt_*` + final results; B for enough games per bucket; `tools/longshot_own_data.py` and the 1-minute candles give a second, larger source (no state). | MODERATE as the most plausible, because it pays one fee. Also the most likely to be killed by a few large blowups; needs game-clustered intervals. |
| E4 | **Model disagreement** (`lqs` stack vs mid): buy when our state-plus-mid model exceeds the ask by more than the cost. | Our model sees something the mid does not. | One or two fees. | A once the recorder has games; `lqs_gate` already defines PASS (Brier below the mid's, game-resampled 95% below 0, calibrated deciles). | LOW. The roadmap itself says expect FAIL. Included only as a consumer: it may feed E3/E1 filters ONLY after its gate PASSes. |
| E5 | **Ladder and cross-market consistency**: the same game's yes/no sides or its spread/total ladder implying an arithmetic gap (buy both sides when asks plus fees are under the payout; monotonic ladder violations). | Pure arithmetic, no model. | Both fees plus gaps; usually consumed by market makers. | A to count (needs both sides recorded; `tools/ladder_arb_report.py` exists). | LOW (probably extinct after fees) but free to count and riskless if found. Report it, do not build for it. |
| E6 | **Exit-side trading of what we already hold** (reduce exposure when the bid is above hold value; buy back / double down when a held pick dips below forward value with no state reason). | The chooser's forward-value rule on singles as well as combos. | Already measured by the chooser. | A: `chooser_shadow` rows, `tools/chooser_report.py`, `chooser_pooled_report.py`. | This is the one path with the most evidence already in hand and a working graduated frame. Extend it (singles; double down on singles) before inventing new entries. |

### 2.2 What is NOT proposed but must be checked

* Whether the book moves before our feed. If the lead/lag audit shows the book leads our feed by more than a few seconds at scoring events,
  E1 follow-the-score is dead and any resting or slow order is exposed to adverse selection. This is the first number the report computes.

### 2.3 Rejected (analyst cosplay, no mechanism we can test)

* Technical indicators on the mid (RSI, MACD, Bollinger bands, moving-average crosses, support and resistance, "breakouts", candlestick patterns).
* Volatility regime labels, "sentiment" or "momentum scores" without a named mechanism and a refuting test; any black-box model on raw ticks without game state.
* Following "whales" or order-size clusters we cannot see (we record no depth).
* Market making and resting-quote spread capture (adverse selection and Pete's own prior rulings in `docs/research/profit-sweep-2026-12-06-r2.md`: any live resting needs a separate decision and tax paperwork). Taker only.
* Buying late near-certainties "to collect pennies" as a separate idea: it is just E3 in the top price bucket and is judged there with its blow-up tail.
* Martingale / averaging down to recover a loss (sunk cost never enters; the double-down rule is forward-looking for the same reason).
* Any rule that says "trade more because the model is confident" when the model's own gate has not passed.

## 3. Entry and exit as one incremental trade

A live entry is not a bet; it is a position with a thesis and a state-aware exit plan written at entry. No global take-profit or stop bars.

1. **At entry the trade records its thesis**: strategy id and rule version, the state it saw (score, period, clock, possession, lead), entry ask, bid, spread, expected hold horizon (E1/E2: minutes; E3: settlement), the price at which the thesis is wrong (E2: the pre-jump mid is the reversion target and the thesis is dead if a state event moves against us), and the exit it would take now.
2. **Entry requires an executable exit now**: two-sided book, spread inside `LIVE_SPREAD`, a bid that after one fee leaves the trade no worse than its stated worst case, and a game not at a break (`at_break`) or in a closing window where a sale could not be filled.
3. **Exit each tick is the chooser's own forward-value question, per position**: sell when the real net-of-fee bid beats the shrunk hold value by more than the margin (reuse `combo_decide` / `chooser_decide` logic and `_grad_shrunk`), otherwise hold. "Take profit" and "cut" are not bars; they are just the cases where the bid has risen above, or the hold value has fallen below, what the thesis expected. Thesis-specific rules sit on top:
   * E2 (reversion): exit when the mid has retraced to the pre-jump level, or after the thesis horizon (default a few minutes, learned per league), or at once if a state event moves against us.
   * E1: exit at the horizon the event study found best, or at once on a counter-event.
   * E3: hold to settlement unless the bid exceeds the shrunk hold value by more than the margin.
   * Time stop: an unfinished trade never lingers past its horizon unless hold-to-settle beats selling on the same forward-value test (a thin or one-sided book means hold; unknown means hold and never retry a sale of unknown outcome, rule 8).
4. **Existing fixed rules and live trades.** Pete's take-profit %, lock-in and the learned loss cut are tuned for pre-game combos. Live trades carry their own tag (`real#lt`, like `real#dd`), are managed by their own exit rule, and Pete's hard stops (stop-loss `sl_ready`, Pause, the daily loss limit) still apply. This needs one explicit review item: the existing sell passes must not whipsaw a live trade with a bar built for a different position.
5. **One try, fill now or cancel, marker before the order** (same rules as `chooser_dd_act`): an unknown outcome is "check", never retried. Entries are reviewed as MONEY-GATE (Opus money review).

## 4. Sizing and caps

* **Per trade**: stake = `min(tiny base, quarter Kelly on a SHRUNK edge)`. The edge used is the LOWER end of the strategy's posterior for net cents per contract, after both fees, the entry gap and an assumed 1 cent of extra slippage (the same style as `_size` 22286 and `chooser_posterior` 40826). A strategy with no positive lower bound gets the minimum order the platform allows, and only inside the exploration budget; a positive lower bound earns up to quarter Kelly. Tiny base starts at the smallest order (a handful of contracts), never above a small share of the normal per-bet size, and never above what the book shows at the touch.
* **Per game**: at most 2 live entries per market and 3 per game, and cumulative live exposure in a game under a fixed small share of the per-bet cap. Many trades in one game are ONE correlated bet for risk purposes; the share applies to the sum.
* **Daily**: live trading has its OWN sub-budgets inside the Full auto limits, never beside them. Gross entry spend counts toward the shared daily spend cap (the cap counts what is spent in, not net exposure, so many small round trips can consume it fast; that is deliberate and conservative). Live trades take at most a fixed share of the effective daily cap (start 10%, never above 25%). Pre-game bets keep priority: a live entry never blocks a pre-game buy and never uses the last slot.
* **Max open bets**: live trades count toward `max_open` (FA 26447) like any other bet. A separate ceiling keeps them from crowding out pre-game positions: at most `max(1, 20% of max_open)` live positions open at once. Because they are short, expect the slots to recycle.
* **Loss limits and brakes**: realised live-trade losses count toward the daily loss limit (outer limit, unchanged) and the bankroll. They do NOT feed the pre-game loss-streak brake (they are many small trades, and their losses are expected); instead each (league, strategy) has its own brake: rolling realised log-growth below zero cuts its share, down to 0 only when under 2% and recovering by itself as evidence recovers (no stored off switch), exactly like the graduated chooser. This is a decision to confirm in review.
* **Exploration budget (the price of information)**: weekly cap on the EXPECTED give-up (expected round-trip cost minus shrunk expected edge, per `_grad_giveup`-style accounting) of 10% of the effective daily cap per week and at most 25 explore entries a week, whichever binds first, re-read right before each order with Pause, daily cap, loss limit and the brake (copy `chooser_grad_budget_ok` 41386 and `chooser_grad_act_ok` 41580; pending approvals persisted like `chooser_grad_pend.json`).
* **Learning isolation**: live trades are tagged and excluded from pre-game learning (autopilot size multiple, league exclusion, knobs, CLV, `analytics()`), because they are a different population. They are reported separately.

## 5. Offline backtest first: `tools/live_entry_report.py`

Read-only, no engine change, uses `Path.as_uri()` + `?mode=ro` like `tools/live_ticks_report.py` and the forward-chaining folds already in `tools/live_q_stack_report.py`. Output is counts, cents and verdicts only (no tickers, dates or dollars). Reuses the null-permutation and kick-jitter pattern from `tools/kalshi_history_replay.py`.

### 5.1 What it computes

1. **Data audit** (per league): games, in-play hours, quote rows, gap rate, share of time two-sided, spread distribution by price bucket and by period, fraction of games where we hold nothing (selection disclosure), `lt_game` change count.
2. **Lead/lag audit**: for each `lt_game` change (score change), the distribution of mid change in the 30 s BEFORE our row's timestamp versus the 30 s after. A large pre-move says the book leads our feed (E1-follow dead, latency L must be modelled large). Also the distribution of the time from our state row to the first mid move.
3. **Event study** (E1 and E2): triggers pre-registered in a small grid (E1: score change size 1 / 2+ points-equivalents by sport family; E2: jump J in {3, 5, 8} points over W in {10, 30} seconds with no state row in the previous 20 s). Latency L in {2, 5, 10, 20} seconds (the engine's check cadence plus order time; sensitivity matters more than the point). Entry = first ask at or after t + L; exits = the best executable bid at horizons {15, 30, 60, 120, 300} seconds after entry, the state-aware exit of section 3, and settlement. Net of `single_fee` both legs.
4. **Calibration by bucket** (E3): per league and price bucket, ask vs realised win rate on in-play states, settled outcomes joined as `live_q_stack_report.py` does (`--history-db`, or a game's last state only if final), net after one fee and the gap.
5. **Cost table**: mean round-trip cost in cents by price bucket and league (fee plus gap plus 1 cent), the break-even edge each strategy must clear.
6. **Counts only for E5** (ladder arbitrage opportunities after fees) and E4 (the `lqs_*` columns versus the mid, as already reported).

### 5.2 Statistics

* Unit of analysis is the GAME (whole games resampled in the bootstrap; trades inside a game are not independent), with day-clustered intervals as a second view.
* Forward-chaining folds by day of first state row (no game on both sides, future never trains the past). Parameters are pre-registered (small grid) BEFORE the last fold is looked at; the last fold is the untouched test. Count every cell tried and report the multiple-testing correction (Bonferroni across cells, and the permutation null below).
* **Null**: shift each trigger time by a random offset within the same game and price bucket (same states, no signal), 200 draws; the strategy must beat the null's distribution, not just zero.
* **Baselines**: (a) mid-to-mid, zero cost (shows how much is cost); (b) hold to settlement from the same entry; (c) the Kalshi mid itself as the forecast (the model gate's reference).
* **Log-growth**: per trade the net return per unit staked `r = net cents / cost basis`; growth `g = mean(log(1 + f*r))` at the sizing rule's fraction `f` (quarter Kelly on the lower bound, plus a fixed tiny `f`), game-clustered bootstrap interval, and a ruin check (worst game and worst day).

### 5.3 Success criteria (per league, per strategy, out-of-sample only)

All must hold on the held-out fold(s), at the 10 second latency and with 1 extra cent of slippage:

1. At least 40 games and 150 signals, from at least 5 distinct days (30 games and 3 days for a thin league: the league then stays at the exploration share, never the full gate).
2. Net cents per contract after both fees: game-bootstrap 95% lower end above zero, and above the null's 95th percentile.
3. Beats hold-to-settlement from the same entry and beats the mid-implied value (E3: above one fee plus gap).
4. Train and holdout both positive (same sign, holdout not below half).
5. Log-growth per trade at the sizing fraction: lower end above zero.
6. Stable under the kick-jitter style perturbation (here: trigger-time jitter and the latency grid), and not driven by one game or one day (drop the best game; still positive).
7. A strategy that fails (upper end of the interval at or below zero with 200+ signals) is recorded REFUTED and its live share goes to 0 until new data reverse it.

### 5.4 Data we need that we do not have

Depth at the touch (a small additive recorder change: the book call already returns size; add `bid_sz` / `ask_sz` columns to `lt_quote` with the `alter table` pattern used for `poss_side`), the time of the real event (a second score source or the sportsbook line-move timestamp for the lead/lag audit), and games where we hold nothing (the recorder only watches positions and watched markets; a wider target list costs Kalshi calls from the shared 30-per-minute budget, so it is a separate decision).

## 6. Staged build

### S0 (no engine change): the report
`tools/live_entry_report.py` plus `tests/suite/t_live_entry_report.py` (synthetic `live_ticks.db`; read-only; no tickers, dates or dollars printed; leakage test; null test). Plus this doc. Runs on whatever the recorder has gathered since 181 (days, not weeks, of games: the first runs will say "too few games" for most leagues, and that is the right answer). Optional S0b: depth columns on `lt_quote` (recorder only, measure only, same switch).

### S1: shadow recorder of "would-enter" signals with realised outcomes
* New table (own writer and flush, off the money path, same pattern as `slate_manage_*` 50925-51100 and `chooser_shadow`): `live_entry_shadow`: ts, ticker, league, strategy, `rule_v`, state features (lead, time left, possession, period), bid, ask, spread, depth when available, round-trip cost, our shrunk edge, fraction membership bucket (the same `sha256` bucket, so the later live share is a subset of what was recorded), the section-3 exit simulated forward from the next ticks, settlement outcome, net cents, flags for which live guards would have held (fresh score age, in play, not at break, two-sided).
* Switch `live_entry_shadow`, default ON, strict read, registered in `CFG`, `SHARED_KEYS`, `WATCHER_SYNCED`, watcher SET_KEYS and settings.
* Never takes a money lock, never calls Kalshi beyond what the recorder already does, exceptions swallowed and counted; decision parity test (on, off, raising) as for `lqs_hook`.
* A pure `lte_gate(league, strategy)` (same shape as `lqs_gate` and `chooser_live_gate`) computes the verdict from the shadow rows with the criteria of 5.3, read-only, cached with a TTL, fails closed.
* Resolution job (like `slate_manage_resolve`) fills outcomes; `tools/live_entry_report.py --shadow` prints the verdicts.
* S1 exit criterion: at least one league has 500+ shadow signals across 30+ games, or 4 weeks pass with a "REFUTED" or "NOT YET" verdict on every strategy (a published result either way).

**As built (shipped, shadow only).** The `lte_*` block in the engine, its own thread started by the watcher beside the recorder (never inside it, never on the Pi), writing `live_entry_shadow` in `combo_history.db` through its own connection. Rule version 1, where the text above left room:
* Triggers are S0's, on win markets only: E1 `follow`/`fade` by scoring size; E2 every jump and window of the S0 grid; E3 every S0 price band. Every variant is logged and the gate picks one on the earlier ~60% of days.
* Entry is the first ask 10 s after the signal (later if we saw it later) plus 1 cent. Exits: E1 after 120 s; E2 at the pre-jump price or after 300 s; both 10 s after the other side scores; no bid means hold until there is one, else settlement. E3 holds to settlement: there is no shrunk hold value for a single yet, so no early E3 exit and `edge_c` is empty. S2 item 4 needs that number first.
* It reads only the recorder's file and the score cache. The one extra request is the settled result: one public read of at most 50 markets, at most every 30 minutes, after saved results (`wp_outcome`) are used. The whole pass is skipped during an account cooldown.
* `lte_gate` covers the 5.3 criteria the rows can show. The shifted-time null, latency grid and lead/lag audit stay in the offline study, so S2 must require BOTH to pass. Nothing calls the gate to trade.

### S2: live graduated tiny slice (ships ON, kill switch, starts small)
Gates, exact:

1. Switch `live_entry` default ON, strict read (a malformed value is OFF), `SHARED_KEYS`, `WATCHER_SYNCED`, Settings row; needs `chooser_shadow`, `live_entry_shadow`, Auto cash-out and Full auto; Pause, `can_trade`, hands-off and rule 8 first. Off stops new entries immediately; open live positions keep their exit rule.
2. **Fraction per (league, strategy)**, stateless like `chooser_live_fraction` 41272: 0 if the strategy is REFUTED, the lead/lag audit says our feed trails the book (E1-follow only), or the shadow record has fewer than 100 signals from 10 games (nothing to measure the exploration against); otherwise 10% start, rising with the posterior P(net > 0) and n up to 50% (`chooser_grad_calc` shape), 100% only when the strict gate passes (5.3 criteria plus 3 distinct days, read under 6 hours old, train and holdout). Under 2% reads as 0 and recovers by itself.
3. **Membership** per signal (hash bucket of market and the signal time bucket, salt `lte-explore-v1`) so Mac and Pi agree and one in at 10% stays in at 20%.
4. **Entry pass**: exploration decision NEVER runs on the unshrunk model chance (`_grad_shrunk`: halfway to what the real price implies). Net expected gain after both fees, gap and 1 cent slippage must exceed a margin (start 3 cents per contract, then the strategy's own learned margin), expected exit must be executable now, fresh score (a much tighter age than `SL_FEED_AGE` 150 s, set from the lead/lag audit), in play, not at a break, two-sided book inside `LIVE_SPREAD`, and the signal must hold on 2 consecutive ticks (about 4 seconds) so one stale print cannot trigger.
5. **Limits** from section 4, all re-read right before the order (Pause, daily cap, loss limit, max open, brake, bankroll, exploration budget), one try, marker before the order, own result words (`live entered`, `live check`, `live failed`), phone message in plain words, no dollars.
6. **Back-down**: if the strategy's realised live log-growth (game-clustered) falls under its shadow expectation by two standard errors or goes below zero after 30 trades, the fraction halves, down to 0, recovering on evidence. A kill-switch drop in `live_entry` takes effect on the next tick.
7. **Reports**: counts, cents and percents only; `chooser_grad_line` style console line and a Settings explanation in Pete's plain words.

**Owner decision: in-game trade losses get their own tally.** Losses from in-game trades are counted in a separate in-game tally, with its own limits and back-down, and do not feed (and are not fed by) the pre-game loss-streak brake. S2 builds that tally before the first live order. This settles the "decision to confirm in review" in section 4.

8. **Review**: MONEY-GATE, Opus money review, isolation review for the sell path (`tests` assert the recorder block still names no lock; the entry code never runs inside `lr_*`). Mutation tests for every limit.

## 7. Risks and honest expected return

Risks:
* **Costs dominate** (4 to 5 cents per round trip at mid prices); the history replay found small-gain sells lose against hold.
* **Our information is late.** ESPN is probably slower than the book. If so, E1-follow is negative by construction and E2 is adverse selection.
* **Data thinness and selection.** The recorder started in 181, covers only games we hold or watch, has no depth, and each league needs dozens of games; many (strategy x league x parameter) cells mean lone wins are probably luck.
* **Correlation.** Several entries in one game are one bet; per-trade tests overstate confidence (hence game-level resampling and a per-game cap).
* **Plumbing.** One 30-call-a-minute Kalshi budget shared with the recorder and everything else; multiple consumers (analytics, learning, streak, CLV, results, full-slate and hedge logic) assume pre-game bets held to the end and would need the `real#lt` tag everywhere; sale refusals and unknown outcomes on thin books can leave a position to settle (bounded by tiny stakes).
* **Accounting and taxes.** Many small round trips create many fills; confirm the tax and record-keeping view with Pete before S2.
* **Alert fatigue.** Plain-English only; counts and percents; no per-trade phone alerts by default.

Honest expected return:
* Most likely (about two in three): the report finds no strategy that beats cost out of sample; S1 returns "refuted" or "not yet" everywhere; S2 never opens beyond its exploration trickle, and the cost is the small, capped exploration give-up (bounded by section 4, a fraction of one day's cap per week at most).
* Plausible (about one in four): one narrow strategy (most likely E3 held to settlement, or E2 in one basketball or hockey league) clears the bar with an edge of a cent or two per contract on a small share of signals. At tiny stakes that is immaterial in absolute terms but useful in log-growth and a real foundation to grow by evidence.
* Unlikely (under 10%): a large, repeatable edge. If one appears it will be suspect for exactly that reason (check the lead/lag audit first).
* The better near-term return is E6: more careful, per-position selling and holding of positions we already own, which the graduated chooser already measures.

## 8. Recommended first PR (shadow/measure only; can start now)

Title: "In-game trading S0: live entry report (measure only)".
Scope:
1. `tools/live_entry_report.py`: items 1 to 6 of 5.1 for E1, E2, E3 (+ counts for E4, E5), with the statistics of 5.2, read-only on `live_ticks.db` (+ optional `--history-db` for outcomes), JSON and plain-text output, counts and cents only.
2. `tests/suite/t_live_entry_report.py` on a synthetic `live_ticks.db`: read-only (file unchanged), no leakage across folds, null beats a planted signal and does not beat noise, costs computed with `single_fee`, multiple-testing and the "too few games" verdict, nothing printed that looks like a ticker, a date or a dollar amount.
3. This design doc, plus a ROADMAP.md line and a CLAUDE.md section (no behaviour change).
4. NOT in this PR: any engine edit, any setting, any order path, depth columns (S0b, its own tiny PR after review).
It changes no order, price, size, cap, switch, Pause or rule, so it needs the normal review only (no money review), and it makes every later decision cheaper because it says up front which strategies deserve a shadow.
