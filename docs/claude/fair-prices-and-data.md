# Fair prices and data

_Moved verbatim from `CLAUDE.md` (the product section). Fair prices, calibration, the history database, price sources, research tools and early shadow/paper studies. Index: `CLAUDE.md`._

### Fair prices and data
- "Fair" = sharp sportsbooks de-vigged (free sources; The Odds API free plan; no paid odds). Calibrated by Pete's own
  record per league and chance band (`calib_fair`, shrink n/(n+300)), borrowing everyone -> sport -> league (Pete,
  #37): the other sports' record (`calibration()["all"]` minus this sport's own games, so none count twice) nudges
  the books' chance by n/(n+300); the sport moves from that nudge toward its own record by its n/(n+300); a league
  inside a sport (each soccer league) moves from its sport's the same way. A level with no games gets exactly the one
  above; a sport alone in a band is exactly as before; a band nobody has played keeps the books' chance.
  Leagues marked `require_line` need a sportsbook line (Kalshi alone isn't trusted there).
- **Spreads and totals (issue #117 part A).** Today's ("old") price: ESPN's line + a normal curve (`MARGIN_SD`/
  `TOTAL_SD`) or Poisson (`line_fair`). The **margin-shape model** (`margin_pmf`/`margin_prob`) prices each strike from
  how each league's games really finish: whole-number margins/totals, a fitted width `sd = a + b·|line|`, learned
  weights (NFL 3/7/10/14, no ties in basketball/college football; hockey = Poisson + overtime goal, soccer = Poisson with
  the market's draw), anchored on the line and its de-vigged price (`espn_line_prices`: spread/total juice and
  moneylines from ESPN's scoreboard), shrunk league → sport (AHL/EuroLeague borrow hockey/basketball). Tables and the
  backtest evidence are a generated block in the engine (`LINE_TABLES`/`LINE_EVIDENCE`, ~tens of KB) built by
  `tools/build_line_tables.py` (scrape ESPN politely into a cache outside the repo, fit, leave-one-season-out backtest
  with the engine's own code, `--write`). Then `calib_line`: per league, kind and strike-distance band (`line_bucket`),
  n/(n+300) borrowing everyone → sport → league, n = games. Every spread/total market's old and new price is logged in
  `line_fairs` (one row per market per 30 min, pre-game; resolved in `resolve_closes`). **Gate** (`line_gate`, per
  league and kind): new model only where it beat the old by ≥ 0.002 log loss and ≥ 2 SE on 200+ backtest games, or on
  the Mac's own settled markets once they cover 200+ games (which also turn it off if worse). Settings › Money
  "Smarter spread/total pricing" (`line_model`, shared, on = auto) turns it off everywhere. **Only the chance changes**
  (`_line_pick_model` in `line_candidates`): selection rules, caps, sizing, start rules and approval are untouched, a
  market the old model doesn't price stays unpriced, any error falls back to the old price, and with the gate off every
  price is byte for byte the old one (`t_linemodel`). Results › What's working › Bet types shows old vs new per league.
  Shipped backtest (2023-26, held-out seasons): the gate is on for **NFL spreads, college football spreads, NHL totals
  and women's college basketball totals**; NBA, men's college basketball, NFL/college football totals and women's
  spreads improved too little to pass; soccer and NHL spreads have no old price to compare (not priced today); ESPN
  has no lines for Serie A, Bundesliga and Ligue 1 (they borrow soccer's shape). Rebuild the block after a season.
- **Spreads and totals (issue #117 part B): recommend-only selection.** Build › Spreads & totals no longer lists every
  strike: `line_recommend` (the watcher's Build runs it **off the app lock** in `lines_work`/`lines_kick`, a thread per
  sport, copy ≤ 60 s old, waits ≤ 1.5 s, last good copy otherwise; order books read side by side within
  `LINE_REC["budget"]` 3 s by `books_now`; `everything=True` is no longer used there) shows a strike only
  when (1) its edge after the fee clears the league's **learned bar** (`line_min_edge`: own once 30+ settled games,
  else its sport's (`LINE_SPORT`), else everyone's, else `LINE_MIN_EDGE`; never under `LINE_MIN_EDGE`, max 10¢; file
  `combo_line_edge.json`), (2) its kind of strike isn't **losing to the close** (`line_clv_block`: table `line_clv`,
  price at recommendation `rec` or panel buy `buy` vs Kalshi's last price before the start, read within 90 min of it
  (`line_clv_seen` in `line_candidates`); blocked at ≥ 30 games, mean ≤ −0.5¢ and ≤ −2 SE, per league/kind/band; the
  sport/everyone level may only block), (3) it **fills inside the edge** (`line_fill` walks every ask level of the book,
  `book_asks`/`_ask_ladder` filled by `book_depth`'s same call, fee rounded up per order; stake = the buy sheet's
  `_size` on the 30%-shrunk edge, capped by what fills; unreadable book = not shown), (4) Smart Buy's
  `simulate_exit` (smart sell's exit policy, `_sb_sim`) passes `smart_buy_ok` (route sell or hold, ≥ `SB_EV_MIN`), and
  (5) expected dollars at the fillable size (hold EV after fees + the policy's adjustment) ≥ `SB_EV_MIN`. Ranked by
  expected dollars; cards show route ("Likely to cash out early for a profit: 58%" / "Profit if it holds"), stake,
  contracts, expected profit, the bar. They are shown as the spread/total rows of **Best bets today** (no separate board
  since #63; `lines_priced`/`lines_nobook` still ride on the Build answer; Best bets' own empty state explains a quiet day). **Weekly** `line_edge_tune` (watcher, with `smart_tune`):
  one 0.5¢ step per league/sport/all and kind when the strikes it adds/drops cover 10+ games and move the result ≥ 2%
  of everything staked at the bar ($1 a strike, 30+ games at the bar; settled `line_fairs` rows); ties stay; never
  under the start. **Panel: only stricter** (`_line_ok` after the raw `line_edge`: learned bar, CLV block, and
  `fill_cap` < $2 = out; `_size` never over `fill_cap`; book unread = today's rule, the buy-time recheck still
  applies). The buy sheet's green Buy for a spread/total uses `max(LINE_MIN_EDGE, learned bar)`. Results › What's
  working › Bet types: "Spreads & totals: your bar and the close" (`analytics()["line_sel"]`). Nothing here buys or
  sells; Pause, caps and rule 8 untouched. Tests: `t_linesel`, `test_linesel_ui`.
- **Odds API credits (issue #175).** Every odds-service answer's `x-requests-remaining/-used/-last` headers are
  recorded (`odds_credits_note`, in `fetch_book_odds_one` and `tennis_keys`; no extra calls) in `combo_odds_credits.json`
  (newest numbers plus a small history, under `file_lock`). `odds_credits()` gives remaining, burn per day (needs 6 h of
  history since the last reset, looks back 7 days), projected run-out, and the reset date (a month after a reset we saw,
  i.e. credits jumping back up; else the 1st of next month UTC, marked an estimate). **Low** = run-out before the reset,
  or at/under the floor (max(40, 5% of the plan)), or none left. Settings › The Mac shows it ("Sportsbook odds credits":
  N of M left, pace, runs out / lasts past the reset, resets (about) <date>, a bar; `odds_info` in `mac_settings` and
  `/app/mac-info`, numbers only, never the key). **Low mode** (`odds_saving`, turns off only once comfortably back:
  1.5x the floor and lasting 2+ days past the reset): `HubOdds.worth_credits` (and the phone's `fetch_book_odds`) only
  asks for a league whose panel candidates, panel bets or held bets (`odds_interest`/`held_for_credits`, read-only) have
  a game starting within 4 h or under way; other leagues keep free lines (old sharp lines still expire at 45 min). One
  push per low state per reset cycle (`odds_low_alert`, "Odds credits"). It never buys, sells or touches Pause.
  **Low mode and buying (remove-only):** a far league then falls back to free lines (ESPN, Polymarket), so while low
  mode is on, a panel bet or Buy idea with a game-winner pick (not priced live) more than 4 h away (`CREDIT_NEAR`) or at an
  unknown time that has **no odds-service line** is left out (`low_credit_filter` in `build_panel` before Smart Buy, on
  the longer plays and in `_replacement`; `low_credit_ideas` in `live_ideas`). Which line priced a pick: `sharp_snapshot`
  tags its games `sharp`, `attach_fair` sets `sharp_line` on each side, `_cand` legs and the idea's `legs_info` carry it
  (an older idea with no record counts as free). Spreads/totals are always priced on ESPN's lines, so they're untouched.
  Same plumbing as Smart Buy's skips: the same dicts, order and stakes minus the dropped ones, listed in `sb_skipped`
  with `credits: true` (their stake stays out of the extras budget; their game may come back as an extra, on Pete's Add,
  once it is near or has a sharp line), shown as "Saving odds credits: left out N".
  Normal mode returns everything unchanged; an error keeps the bet. If `build_panel`'s stats recompute after any skip
  fails, it logs, keeps the skips (never puts a bet back) and keeps choose_panel's numbers marked `stale`. Test: `t_lowcredit`.
  Asking only for sharp bookmakers (`bookmakers=` instead of `regions=us,eu`, 1 credit instead of 2) was **not** done:
  the fair price falls back to the median of all books when neither Pinnacle nor a sharp book lists a game, and a
  bookmaker filter would change that. Tests: `t_oddscredits`, `test_oddscredits`. `test_oddscredits` works out the
  reset (1st of next month, 00:00 UTC, year rollover included) and the run-out times from the clock; `ODDS_TEST_NOW=<epoch>`
  replays another day.
- Live scores from ESPN's free scoreboard (none for EuroLeague, UFC, tennis). The AHL isn't on ESPN: its scores,
  periods and clocks come from the league's own public score feed (the JSON theahl.com's widgets read; HockeyTech,
  no login; `_fetch_feed_scores`, light polling), with the same cache and last-good-copy fallback as ESPN.
- **College football scores cover all of Division I (issue #224).** `SPORTS["ncaaf"]["score_q"]` = ESPN group 90 (FBS 80 +
  FCS 81), read only by `fetch_scores`; the free lines (`free_snapshot`) and game picking keep `q`/`espn_q` = group 80, so
  no new game is priced from ESPN because of it. Kalshi lists FCS games (Jackson St. at Alcorn St.) that group 80 never had.
  A college football game ESPN still has no record of gets Kalshi's public live data as a **display-only backup**
  (`KLIVE_BACKUP`, `_kfootball`; `klive_events` asks only when `leg_score` has nothing), same isolation rule as below.
  An open pick at 99.5%+ reads ">99%", never "100%" (`chance_pct`, SPA `pct`). Test: `t_fcs_score`.
- **Tennis, EuroLeague and UFC scores come from Kalshi's public live data (GitHub #25), display only.** No key, no
  account endpoints: `GET /milestones?related_event_ticker=<event>` maps a game to its milestone (cached 6 h, a miss
  15 min, at most 8 new lookups a refresh) and one `GET /live_data/batch?milestone_ids=...` per refresh covers every
  game under way (cached like ESPN, `SCORES_MAX_AGE`; last good copy kept; 429/5xx/unreachable pauses 15 s doubling
  to 10 min, Retry-After honoured; sent straight to Kalshi with only an Accept header, never through the hub).
  `kalshi_score` returns leg_score's shape from the pick's side (side from the event code: tennis/UFC list the first
  competitor first, team games are "Away at Home"; can't tell → nothing shown). Tennis: sets as the score, detail
  "Set 2 of 3 · 4–3 · 30–15 · serving", finals "6–2 7–6"; EuroLeague: points, "Q3 4:18" / "End Q1" / "Half" / "Final"
  (its clock ticks on the game sheet like the NBA's); UFC: no points, the note says "Round 2 of 3 · no clock" (in-fight
  fields unverified) or "Fight over · Decision · R5 · waiting on Kalshi to settle". **Isolation rule:** only
  `display_score` (the Live legs, the combo row, the game strip, the Build board, singles' display fields) reads it;
  `leg_score`, `fetch_scores`, `SCORES_BY`, `pick_state`, `started`, early results (`final_result`), singles' `state`
  and their order, smart sell and every buy/sell/panel path never do (`t_kalshi_live` checks the sources). Tick
  sampling ignores a Kalshi score so smart-sell tuning's replays are unchanged. Fixtures of the real shapes:
  `tests/suite/fixtures/kalshi_live.json`.
  **Robustness (review #37):** the display code can never stop or slow the trading loop. `kalshi_score`,
  `display_score` and `safe_run_status` never raise (a bad feed field = no score for that game, logged once per game);
  `mine_page`/`open_singles` refresh through `kalshi_live_kick` (a background thread, waiting at most `KLIVE_BUDGET`
  = 1.5 s, last good copy otherwise); `klive_prune` drops old cache entries. Web app taps (`api_act`) take the lock
  through `TapLock` (wait ≤ `ACT_WAIT` = 20 s, then "busy", nothing done; Live rebuilds stand aside while a tap
  waits); the hub's reads share one `RateLimit` (~6/s, bursts of 20). Tested by `t_robust`.
- **Kalshi's order book** (`book_depth` → `book_info`/`book_levels`, issue #70): since Nov 2026 the public
  `GET /markets/<t>/orderbook` answers `{"orderbook_fp": {"yes_dollars": [["0.52","3703.51"],...], "no_dollars": [...]}}`
  (dollar strings, lowest first); the old `{"orderbook": {"yes": [[52, 3703]...]}}` (cents) is still read. Both give
  the same dollars; an odd answer = no prices, never an error. Ask = 1 − best NO bid. Smart sell for singles reads
  the market's own `yes_bid_dollars`/`yes_ask_dollars` (`GET /markets`), not the book. Test: `t_orderbook`.
- **Kalshi V2 orders** (issue #81): Kalshi removed the legacy order writes (`POST/DELETE /portfolio/orders` = 410
  `deprecated_v1_order_endpoint`). Callers still pass the app's order fields to `kalshi_send`; the one adapter there
  (`order_intent` → `order_v2_body`, `_order_create`/`_order_cancel`, answers read by `order_answer_v2`) sends V2:
  `POST /portfolio/events/orders` with `side` on the YES book (bid = buy YES / sell NO, ask = sell YES / buy NO),
  `price` = the YES price as a 4-decimal dollar string (a NO price q goes as 1 − q; cents ÷ 100 exactly, Decimal;
  rounded so a buy never pays more and a sale never takes less), `count` = a 2-decimal contract string; cancels are
  `DELETE /portfolio/events/orders/{id}?market_ticker=…`. V2 first; legacy only on a 405 or a 404 with no error code
  (route missing), and a 410 there is final (never loops). A 4xx is a definite refusal (plain words via `kalshi_plain`, nothing placed, panel
  skips; `ORDER_WORDS` covers every code on Kalshi's Order Errors page, tested in `t_buyfunds`). **Cash pots (exchange
  shards, issue #126):** Kalshi's docs say cash is kept per shard (combos 1, crypto 2, tennis/baseball/basketball 3,
  everything else 0), `GET /portfolio/balance`'s `balance` is the total, and `insufficient_balance` means the
  market's shard is short. Kalshi's own app shows one total; Pete's real breakdown hadn't been seen when this shipped.
  `_fetch_account` keeps `balance_breakdown` (`note_pots` → `ACCT_POTS`, one copy per process) and logs
  "Kalshi balance by pot: index 0 $x, index 1 $y, total $z" when it changes; Settings › Money shows it read-only
  (`kalshi_pots`, hub op `pots`). On `insufficient_balance`, `balance_words` re-reads the balance and the market's
  `exchange_index` (public `GET /markets/{t}`), 3 s each (`POTS_WAIT`), and claims a cause only when the numbers show
  it: the total below the order's cost ("not enough money in your Kalshi account", never for a sale), or a listed
  multi-pot breakdown with this market's pot short. Otherwise: the code, the total, "Check Kalshi". The app never
  moves cash between pots. A timeout, lost connection, 408/5xx, `order_already_exists` or an unreadable answer is `OrderUnknown`:
  "check", logged in `combo_orders.json`, and that market+side gets no order for 2 h, which Pete can lift sooner with Settings › Money › "Clear order block" (confirm, logged; the unclear order itself is never resent) (killer "check"s alert and count
  toward the caps; a "check" sale counts toward `auto_cap`). The same order (market, side, size, price) within 10 s
  (a double tap) isn't sent. V2 takes reduce-only only with IOC, so standing sell orders (take-profit ladders,
  sell-early exits) are refused before sending, existing ladders are never moved (cancelled), and the panel doesn't
  draft sell-early bets (`RESTING_SELLS_OK = False`, Pete to decide). The separate singles-only resting take-profit module (`resting_take_profit`, below) does not use that constant. Reads (`GET /portfolio/orders`, fills, positions) are unchanged; combos use the live RFQ endpoints. Any
  Kalshi answer with a 410, a "deprecated" code or a Deprecation/Sunset header calls `DEPRECATION_HOOK` → the
  watcher's `deprecation_alert` (one push per code per day; raw code in the log). Test: `t_orders_v2`.
  **Order adapter hardening (issue #102; no automatic path loosened).** (A) `order_intent` forces `reduce_only` whenever a
  legacy body says `action: "sell"`, whatever the caller sent: sell YES becomes an ask and sell NO a bid, and without the
  flag either could open a position. A legacy sell that is not immediate-or-cancel is refused (Kalshi takes reduce-only
  only with IOC), so a forgotten flag fails closed; the in-repo sellers already set the flag. Test: `t_orders_v2.py`.
  (B) The hub's `kalshi` op used to forward any POST/PUT/DELETE under the read prefixes (`HUB_PATHS`). `hub_refusal` in
  `combo_watcher.py` now lets a write through only when it matches `HUB_WRITES`: order create and single-order cancel
  (old and new paths), RFQ create and cancel, quote accept, and combo-market creation. Anything else (batch or amend
  orders, other `/portfolio` writes) is refused and logged as `phone request refused: <reason>`. The
  transfer/allocation/subaccount block stays; reads are unchanged. Test: `t_hubwrites.py`. (C) `game_detail` checks the
  ESPN event id with `re.fullmatch(r"[0-9]+", ...)` (no trailing newline, no non-ASCII digits). Test: `t_gamedetail.py`.
- **Kalshi's refusals, shown honestly** (issue #134). A definite refusal is Kalshi's own words, in full (`body_words`,
  600 characters, tags stripped), never a guess: a 401/403 says "Kalshi refused this (403 code): <its message>" and adds
  "your API key may need write access" only when Kalshi itself says so (`perm_words`, `key_write_denied`). A refusal for
  the account or region (`is_restriction`: 400/401/403/451 with words like "residents ... not allowed", "jurisdiction",
  "region") is written to `combo_kalshi_block.json` (git-ignored; `note_refusal`, `restriction_info`) and the Mac **holds
  back** the same refused request: buys wait 30 min, then 1 h, 2 h, 4 h while it keeps refusing; automatic sales 10-30
  min (`hold_refusal`, `sell_held`). Held (automatic paths only): the shadow's buy-idea quotes, the panel (`hold: "region"`, back to
  "scheduled", never "failed" or "check"), killer deals, standing orders, the automatic hedge (`hold_refusal(..., strict=True)`),
  auto cash-out and smart sell. **Pete's own taps are never held** (`manual_tap`, set around `api_act` and the hub's build
  form: Get price, Buy, Buy straight, idea buys; his sell taps too): they go through the usual guards (Pause, caps, rule 8)
  and are the check after a hold; if Kalshi refuses one again the hold is renewed at the same level (`_restrict_note`), not
  escalated by taps. After a hold the next buy Pete already approved is the check for the panel. Kalshi taking an order clears the
  note (`restriction_clear`), a note a day old is ignored. No harmless read reveals a cleared restriction, so nothing is
  placed just to look. The page shows a calm banner under the header (`rsBan`, `#rsban`) and a sheet with the full message
  (`refusalSheet`, selectable, Copy); `restrict` rides on Live, Build, Settings and panel answers and `refusal` on a refused
  tap (`api_act`). **Rule 8 is untouched:** timeouts and 5xx are `OrderUnknown` ("check", never retried, never a region
  hold). This only reports and waits; it never changes a location, routes an order elsewhere or adds money movement.
  Tests: `t_refusals`, `test_refusals`.
- Leagues: NFL, NBA, NHL, AHL, college football, men's and women's college basketball, EuroLeague, UFC, soccer
  (EPL, La Liga, Serie A, Bundesliga, Ligue 1, MLS, Liga MX), ATP tennis, and "Mix" (cross-sport).
- AHL: Kalshi `KXAHLGAME` (event codes include a start time, e.g. `26NOV191900HERCHA`), odds `icehockey_ahl`,
  require_line, hockey shapes, live scores from the league feed (Kalshi's team codes can differ from the feed's,
  e.g. CHA/CLT, so `AHL_ALIAS` maps them; names are matched too).

- **ESPN free lines, one day per request (issue #341 A, #336).** ESPN's scoreboard now refuses a date range
  (`dates=A-B` = 400), so `free_snapshot` had silently returned no teams: no game-winner side had a `src`, `closes` stayed
  empty, singles/value/slate combos and the shadow's quotes found nothing and the panel held only spreads/totals.
  `espn_scoreboard(path, q, days, code=)` reads one day per request (4 at a time, de-duplicated by event id, never
  raises; `ESPN_DAYS` = 4 days for daily leagues, 8 for weekly; last read per league in `ESPN_FREE`; one total deadline,
  `ESPN_DEADLINE` = 15 s for all days of a path (was up to about 24 s, #351): a day not back by then counts as unread
  (`ESPN_FREE` bad), the answered days are kept and nothing raises, so fewer lines, never invented ones; test
  `t_espn_deadline.py`). `fetch_scores`
  still asks a range and falls back to today's board. With lines back, killer deals and standing orders (existing
  opt-ins, starved by the bug) could act again; #344 below makes them need an odds-service line.
- **Killer deals and standing orders need an odds-service line (issue #344, Pete 2026-11-23; stricter only).**
  `sources_agree` (unchanged) counts ESPN's moneyline and Polymarket as two sources, so free lines alone could buy.
  Now `sharp_backed(snap, pick, fair)` must also hold: the merged snapshot's `parts` for that team carry a `pinnacle` or
  `odds service` chance (`SHARP_PARTS`) within `KILLER["agree"]` (2 points) of the fair used, the team isn't in
  `sharp_stale` (`merge_books` lists teams whose sharp line gave way to a fresh free line) and its line isn't `line_stale`. Missing/junk = not backed. `killer_check` adds
  `NEED_SHARP_WHY` per leg (held back and logged as "near-killer"); `maker_pass` skips free-only candidates (no order, no
  row; logged at most every 10 min, `_CAP_LOGGED["maker_sharp"]`) and **cancels** a resting order that lost its backing
  (`maker_cancel`, the only Kalshi write added). In low-credit mode far leagues' standing orders wait. Tests:
  `t_needsharp.py`, `t_profit2.py` C.
- **Kalshi's price as fair, on paper (#341 B).** `mkt_fair_shadow` (end of `panel_collect`) logs every priced side,
  spread/total and combo candidate into `mkt_fair` (pre-game the latest row per market, ≤ every 30 min; in play one row
  per half hour; phases `pre`/`live` never pooled): Kalshi's mid, today's fair, the anchored fair `mid + w·(fair − mid)`,
  the claimed edges and `vanish`. `w` is 0 until earned: `mkt_learn` (hourly, per league/type/phase) picks the grid weight
  (0-1 in quarters) with the lowest log loss on settled markets (one side per game) and keeps it only with 200+ markets,
  ≥ 0.002 better than the mid and ≥ 2 SE (in-sample: a held-out check must come before any pick uses it). `mkt_resolve`
  fills results (5-day give-up), 60 days kept. Results › What's working: "Kalshi's price as fair" (`mktCard`,
  `mkt_fair_summary`). Picks never change; long shots read the earned `mkt_weight` (Build page).
- **In-play audit (#341; Pete: an in-play bet is judged on a real comeback route, not a pregame-style edge). Stricter
  only.** `live_exit_ok(ticker, event, fair, ask)` runs Smart Buy's exit simulator from the live state and must pass
  `smart_buy_ok` (fails closed): Buy straight and Live's single-idea quote show no green Buy for a game under way without
  it (warning `exit`). The panel's `smart_buy_gate` skips a live-priced bet without a likely profitable exit **whatever
  the switch or dial** (error = skip), re-run on the fresh price in `_buy_panel_bet` after `live_recheck` (a skip, never
  "check"). In-play Buy ideas (`_idea_in_play`) show only once the shadow found `smart_buy_ok` (`IN_PLAY_WHY`). Started
  spreads/totals are never recommended (`_line_rec_one` "started"); Build's random and value combos use only pre-game or
  live-checked picks; `get_offer` gives no green Buy for a non-panel combo with a pick under way
  (`idea_combo_live_gap`); Best bets drops them; `shadow_pass` sends no combo idea with a pick under way and
  `single_pass` skips any game under way before any idea, killer check or push (no alert quotes sharp books for a live
  game; regression in `t_inplay_exit.py`). The richer in-play comeback model (#348) is described right below.
- **Richer in-play comeback model (#348, follow-up to #341).** An in-play bet needs today's gate (`smart_buy_ok` on the
  live state) **and** the comeback model: is a comeback, or a partial one big enough to sell early at a profit, realistic?
  Stricter or equal only: it can hold a bet back, never let one through that today's gate refuses (loosening is a later,
  data-gated step).
  - **One entry point:** `inplay_exit_ok(c, sim, now, source)` = `comeback_judge` (old AND new). Used by `live_exit_ok`
    (Buy straight's and Live single ideas' green Buy), `smart_buy_gate`'s live branch (panel, whatever the switch or dial),
    `_buy_panel_bet`'s buy-time live recheck, Best bets' live candidates and the shadow pass (`smart_buy_shadow` logs the
    verdict for every in-play candidate). Live's in-play Buy ideas (`smart_buy_ideas_gate`) need the comeback verdict on the
    same quote (`cb_verdicts`, table `comeback_shadow`) besides the old one and are now gated **whatever the Smart Buy
    switch** (#352: before, the switch off let them through; a fix, stricter).
  - **Features** (`comeback_features`, `_cb_chance`), from score feeds already fetched (no new request): football: who has
    the ball, yards to go (`_cb_yards`, ESPN's ball spot), down and distance, as the drive's expected points added to the
    lead of the team with the ball; basketball: pace (points so far vs `CB_PACE`, time left scaled 0.75-1.35x) and an
    opponent's run of `CB_RUN` points in the last 8 minutes (stricter only); hockey: shots on goal; soccer: an expected-goals
    stand-in (0.30 per shot on target, 0.05 per other shot) and possession, as a shot-share nudge on the prior (at most +-0.4
    probit, full weight at `CB_SHOTS_FULL`); every sport: the closing line as the prior, then the live model and the league's
    live calibration (`calib_fair(..., table="live_fairs")`). The ESPN scoreboard parse keeps hockey/soccer team stats on the
    score dict (`stats`/`ostats`, `_cb_team_stats`). **Fail closed:** a stale or missing score, no closing line, football with
    no ball position, NHL/soccer with no shots, a spread/total, an excluded sport, a simulator that can't model it, or any
    error = not ok (no green Buy, no idea, no push). Not in the feeds, so not used: power plays, real xG, the AHL's shots
    (AHL needs only score and time).
  - **The league's own recoveries** (`comeback_table`, `_cb_entries`, `comeback_rate`): from `price_path` rows recorded **in
    play only**, per ticker: from each lead (in scoring units, `CB_UNIT`, clipped to +-3) and quarter of the game left, did
    the bid later reach a sale at +10% (`SB_GAIN`) after both fees before the end? One vote per game per bucket; a path that
    stops before the end is censored; one market per game; the newest 120k rows. Shrinkage n/(n+20) everyone -> sport ->
    league toward the model's cash-out chance; borrowed levels may only lower it, only the league's own rows raise it. Used
    once a bucket has 15+ rows (`CB["min_n"]`), else the model decides. Rebuilt hourly per process in a background thread
    (30 days); no gate waits for it. The recorder stores the share of the game left (`price_path.frac`; old rows are read
    from the score's clock text).
  - **Verdict:** `simulate_exit` on the feature-adjusted chance, the cash-out chance replaced by the empirical one when used
    (the sale's share of expected dollars scaled down with it, never up); sell route at 50%, hold route as today, expected
    dollars at least `SB_EV_MIN`.
  - **The other side (Pete, 2026-11-23), paper only:** whenever one side of a two-way game is judged in play, its opponent
    is scored with the same model and the full gate (old AND new, positive expected dollars after fees, fresh score, gap at
    most 6c) and logged as source `other`. Nothing is ever shown, pushed or bought from it. **Which side, game by game
    (Pete: "a judgement call")**: both sides are put on one scale (`_cb_side_score`: expected dollars on $5 after fees times
    the league's learned weight `cb_weight`, realised over predicted dollars shrunk n/(n+30) toward 1, bounds 0-1.5, less
    half the spread per contract); `cb_pick_side` picks the better side only if it clears the full gate and scores above zero
    (logged as `pick`, `pick_t`, `pick_why`, `score`). Scored only off the tap paths (never on a quote or a buy).
  - **Measured:** `comeback_shadow` (one row per bet and source per 10 min, kept 45 days). `comeback_resolve` (in
    `smart_buy_learn`) scores each single on the recorded prices (recovered or not; dollars on $5 selling at the first
    profitable chance else held). Results > What's working > **In-play comebacks** (`comeback_summary`,
    `analytics()["comeback"]`, `cbCard` in `results.js`): per league, checked, predicted (old -> new) vs actual, what the new
    model held back and how those did, the paper side picks and the other side's paper record. Live's skip line says "Games
    under way: left out" when only in-play ideas were left out. Never touches selling, sizing, caps, Pause or rule 8.
    Tests: `t_comeback.py` (leakage, borrowed-only-stricter shrinkage, fail closed, a 300-state property test that the
    verdict is never looser than today's, features, logging/throttling, paper side, resolve and summary, the ideas gate with
    the switch off, every path uses it, no request); `t_inplay_exit.py`, `t_live_panel.py`, `t_orderbook.py` stub the layer.
- **Killer combos respect the quote check's verdict (#398; stricter only).** `shadow_pass` used to take a killer combo on
  `pct >= KILLER["combo_pct"]` alone, so a quote `get_offer` held back as `why="suspect"` (over `COMBO_SUSPECT` = 1.30 of
  fair, a wrong chance far more often than a gift) or under its bar still reached `killer_check` and `killer_act`. Now
  `ok=False` from `get_offer` is final for the killer combo path, in watch and on mode: the deal is skipped and logged
  ("near-killer combo held back: the quote check said suspect (140% of fair)"). An ok quote behaves as before; killer mode
  off logs nothing new. **Wider than "suspect" (Pete chose to KEEP this):** the skip is on ANY `ok=False` verdict, so it also
  covers the **inplay** and **longshot** verdicts and combos **under the green bar**, even when the quote is above the 115%
  killer line; such a quote is held back and logged with the verdict's own words. Fewer killer buys, never more; no new
  switch; no valuation, early-exit, caps, Pause or rule 8 change. Test: `t_killer_suspect.py` (suspect and under-bar quotes
  skipped with a logged reason in watch and on mode; an ok quote still reaches the killer check and act).
- **`mkt_holdout_report` (#474, read-only):** counts, from the cached `mkt_learn` result, how many groups' oldest-70% weight gained on the newest 30% and how many earned groups that holdout refuses (log loss, not dollars); in `mkt_fair_summary` as `holdout`. Test: `t_shadow_e.py`.
- **`mkt_learn` recency-stability veto (#345; stricter only, not a true holdout).** `mkt_learn` keeps a grid weight on the
  books when it beats Kalshi's mid by `MKT["gain"]` (0.002) and 2 standard errors over 200+ settled markets. It now also
  needs the same weight to beat the mid on the newest 30% of that league/bet type/phase's settled markets **by game date**
  (`kick`, else the log time; ties by id; `MKT["hold_share"]`): the log-loss gain on that slice must be above zero, otherwise
  the weight is 0 (Kalshi's mid alone). The weight is still picked on all the markets, the newest 30% included, exactly as
  before, and it never adds or raises a weight, so every learned weight is 0 or what the old rule gave. A vetoed weight moves
  `longshot_leg_fair` from the blend to Kalshi's mid, so it can change which legs fall in the 65-80% band (the one place
  behaviour can move: the paper table and the long-shot `mkt_weight` reads only see a weight that is 0 more often).
  `MKT["hold_min"]` (30) is inert at `min_n` 200 (30% of 200 = 60); it only matters if `min_n` is lowered. Each `MKT_W` entry
  also carries `hold_n`, `hold_gain` and `vetoed` (true when the in-sample bar was cleared and the holdout disagreed);
  `mkt_fair_summary` groups show `hold_gain` and `vetoed`. Picks, stakes, buys and sales are unchanged. A truly out-of-sample
  test is a follow-up issue. Not done (the issue's second sentence): whether the 24 withdrawn carry RFQs a day affect maker
  quote quality needs real quote data and cannot be answered from the dev Mac; left open on #345. Tests: `t_mkthold.py`
  (books right throughout is earned; right in old games and wrong in the newest 30% clears the old bar and is vetoed; ordered
  by game date not id; `kick=None` falls back to the log time; tied kick breaks by id; mixed kick/log-time rows;
  stricter-only across datasets; a slice under `hold_min` earns nothing, distinct from a real veto; under 200 markets is not
  "vetoed"), `t_panelpipe.py`.
- **Live data gaps: UFC round and clock from ESPN (#14, #25, #21; display only).** Already there (checked, not rebuilt): AHL
  scores, periods and clocks come from the league's own feed (`_fetch_feed_scores`, #14); tennis, EuroLeague and UFC come
  from Kalshi's public live data (`kalshi_score`, `display_score`, `KLIVE`, #25); the page's polling and Live rebuilds were
  already sped up, and the remaining wait is the feeds' own cache times (`SCORES_MAX_AGE`), kept so Kalshi and ESPN are not
  hit harder (#21: no further safe display-only change found). **Added:** Kalshi's UFC data had no in-fight round or clock
  ("Round 2 of 3 · no clock"), so `espn_mma_refresh(events)` reads ESPN's free `mma/ufc/scoreboard` (same `ESPN_SITE` base
  and hub cache as the other ESPN reads): the current board plus at most `ESPN_MMA_DAYS` (2) dated boards for fights on days
  it does not cover. It runs from `kalshi_live_kick.run()` only when a UFC market is held or shown, polls at most every
  `ESPN_MMA_LIVE` (8 s) while a fight is on and `ESPN_MMA_IDLE` (120 s) otherwise, and a failure pauses it 60 s
  (`ESPN_MMA["cool"]`). `espn_mma_parse` turns events into fights keyed by both fighters' codes; `espn_mma_score(l)` returns
  `leg_score`'s shape from the pick's side. Wording: "Round 2 of 5 · 3:12 in" (ESPN's MMA clock counts UP, so a decision
  reads 5:00), "End of Round 2", "In progress" with no round, "Fight over · R3 5:00". `kalshi_score` uses ESPN's answer only
  when Kalshi has none, or ESPN says in play and Kalshi does not say post. The wording is built from ESPN's field names plus
  a real finished sample (no fight was on air); it is unverified live. **Isolation:** `src` stays `"kalshi"`, so the UI
  treats it as a display feed; nothing here is read by `leg_score`, `fetch_scores`, `SCORES_BY`, `pick_state`, `started`,
  smart sell or any buy, sell or panel path; no new Kalshi or Odds API call; any error is caught and logged once
  (`klive_log_once("espn_ufc", ...)`). **Not added:** tennis from ESPN (its scoreboard lists tournaments, not live set/game
  state keyed to Kalshi's tickers; Kalshi's own feed already gives sets, games and points), EuroLeague (no free official feed
  with a stable open API; Kalshi's already gives points and clock), AHL via Kalshi as a fallback (the league feed is live and
  complete; a second source adds disagreement risk). Tests: `t_espn_ufc.py` with `fixtures/espn_ufc.json` (a trimmed real
  ESPN board: parse, both sides, round/clock wording, finished fights, request counts and cooldown, fallback precedence, no
  money path reads it); `t_kalshi_live`, `t_robust` unchanged.
- **News and game-context recorder (record only; beside `signal_shadow`).** Pete chose to record, with zero trading effect,
  two signal families to test later against the market. `signal_events` (engine block "signal events", hooks in
  `panel_collect`, `fetch_scores` and `price_seen_markets`) writes three append-only tables in the history file, behind the
  existing `sig_shadow` flag (ON by default). It makes no Kalshi, Odds API or ESPN request of its own: it reads the injury
  cache (`INJ`), `PRICE_SEEN`, the panel's games and the scoreboard records `fetch_scores` already fetched. A tick runs at
  most every 20 s (`SEV["tick"]`), writes in one transaction under the history lock, swallows every error, and nothing in a
  decision path reads the tables (`t_signal_events.py` F scans for it).
  - `sig_news(id, ekey unique, ts, news_ts, league, team, player, pos, kind new|change|removed, old_status, new_status,
    material, game_event, ticker, bid, ask, fair_book, fair_src, px_age)`: one row per injury change. The first read after a
    start only sets the baseline; an empty read is never treated as news.
  - `sig_news_fu(news_id, horizon, ts, delay_s, bid, ask, fair_book, fair_age)`, unique on (news_id, horizon): the same
    market at +5/+15/+60 min from the latest price already read; a sample more than one horizon late is dropped. `fair_book`
    (here and in `sig_news`) is stored only when the sharp-book price is fresh (within the recorder's fair-age limit); a
    stale one is NULL while `fair_age` is still recorded. A failed write is retried at the next tick, not lost.
  - `sig_ctx(ts, phase pre2h|start, mins_to_start, league, game_event, start_ts, ..., neutral, indoor, venue, home/away rest,
    b2b, g7, travel_mi, tz, wx_temp, wx_wind, wx_precip, wx_text, bids/asks/fair)`, unique on (game_event, phase): written
    about 2 h before the start (window 20 to 125 min) and at the start (up to 20 min late). Unknown stays NULL. Travel and
    time zones come from a small static table inside the engine (`SEV_GEO_RAW`, NFL/NBA/NHL; the Air copies only the app
    files).
  - Retention 365 days (`_sev_prune`, hourly) plus a row ceiling per table (60,000 / 200,000 / 80,000) that stops writes and
    never deletes to make room. `create ... if not exists` only, so an existing history file is never altered.
  - `tools/signal_events.py`: read-only (`mode=ro`), aggregates-only report (groups under 20 hidden): the news event study
    and the 70/30 residual test of context factors against plain sharp fair, with game-level bootstrap ranges. Not reused:
    the watch-all recorder's helpers (its PR was not checked); this block keeps its own small helpers. Docs:
    `docs/EXIT_REPLAY.md`.
  - Tests: `t_signal_events.py` (detection without duplicates, follow-ups, NULLs, retention, ceiling, migration, errors
    swallowed, no decision reads, hook counts, no network), `t_signal_events_tool.py` (synthetic history: read-only,
    aggregates only, n<20 hidden, missing tables).
- **Paper shadows: player-prop prices and slate concentration (#323 step 2, #332, #341).** Two more write-only recorders,
  same pattern as `signal_shadow`: bounded, every error swallowed, off the trading path, append-only, and **no decision reads
  them** (`t_paper_shadows.py` fails if the engine mentions the tables outside the block). Neither adds a Kalshi or Odds API
  request, neither buys, sells, sizes, ranks or gates anything.
  - **`prop_shadow`** (#323 step 2). `fetch_series` hands every market list it reads to `prop_shadow(out, series)`. It only
    acts on a plain player-prop series (regex `PROP_RE`: NFL RECYDS/REC/RSHYDS/PASSYDS, NBA PTS/REB/AST/3PT, NHL GOAL/PTS;
    protected `…PROT`, ladders and soccer never). Per market: ticker, league, stat, strike, bid, ask, mid, size at the ask
    (when Kalshi sends it), volume, the game's kickoff (`KICKOFF` of the matching `KX<LG>GAME-<game>`; unknown or past
    kickoff = skipped, so pre-game only), and `result` when a settled market comes back. Kept only with a mid of 10-90% and a
    gap of 6c or less (smart sell's rule), one row per market per 30 minutes, at most 800 rows a call. The last row before
    kickoff is the close. **No fair is recorded:** the recon found no free de-viggable price, and reading the ESPN/DraftKings
    line would be a new request. **Today nothing reads a prop series, so the table stays empty** until a later, separately
    approved poller (public `GET /markets?series_ticker=KX…`, about 15 series every 30 minutes, no key) feeds it. Settings
    key `prop_shadow` (ON for recording; false = off). Bound: 14 days and 150,000 rows (checked every 6 hours).
  - **`slate_shadow`** (#332). Called once at the end of `panel_collect` for each league. Aggregates only (no tickers or
    ids), at most one row per scope per 30 minutes: `held` (all leagues; the open bets from the account and panel caches via
    `game_exposure`, weighted by dollars at risk) and `pool` (that league's panel candidates before the choice, counted
    equally). Columns: bets, games, total weight, share on the top game and top three, Herfindahl index (`hhi`) and effective
    number of games (1/hhi), most bets on one game, share in the top league, share in the top kickoff slot (3-hour blocks,
    Pacific; pool only), share of bets that are favourites (chance 50%+; pool only), share in the top bet class
    (single/line/combo; pool only), combos with two picks in one game. Join `day` to the stored panel's predicted chance of
    finishing ahead and its result to answer "did a samey slate cause the bad day". Settings key `slate_shadow` (ON; false =
    off). Bound: 90 days and 20,000 rows.
  - **#341 (a) and (b) were already built** (`mkt_fair_shadow` / `mkt_fair` and the cost-carry test / `carry`, merged with
    #347 and follow-ups), so nothing was added for them. Still open: the held-out check before the learned market weight is
    used by any pick (ROADMAP), and scoring the carry test needs more settled days. Tests: `t_paper_shadows.py`.
- **Watch all games: price paths and signals for every market the app already fetches.** Pete's goal is that the system keeps
  learning from many games, not only its own bets, to get better at prediction and sell timing (day trading: sell above cost
  before close, or settle at 100). `broad_shadow(code, every, lc_all)` (engine, one wrapped line in `panel_collect` after
  `signal_shadow`) writes a price path and the signals for every market already in `PRICE_SEEN`, with the sharp-book /
  live-model / line-model fair and the cached score, into three append-only tables: `bp_mkt` (market, game, sport, kind,
  kickoff, final result and its source), `bp_path` (bid, ask, depth, fair and its kind, lead, points, share left, state,
  possession, down, distance; prices in thousandths, `BP_SCALE`) and `bp_day` (counts per day). It never writes `price_path`
  (live decisions read that), makes no request, places no order, swallows every error and is read by no decision
  (`t_broad_shadow.py` scans the engine and watcher for any mention of the tables outside the recorder). Setting
  `broad_shadow` (default on) turns it off.
  - **Storage controls (`BP` dict):** change-only rows, at most one a minute from 3 h before kickoff to 6 h after (heartbeat
    10 min) and one every 5 minutes (heartbeat 3 h) otherwise; a flush at most every 45 s, capped at 3,000 rows and 0.15 s,
    resuming where it stopped; retention 21 days; oldest-first row cap at 80% of a 250 MB ceiling; recording stops at the
    ceiling or under 3 GB free disk and resumes after pruning. Pruning, label copying (from `closes`, `live_fairs`,
    `line_fairs`, `mkt_fair`, plus a separate price-implied label, `rs` 9) and the size check run from `resolve_closes` in
    the history loop (`bp_maintain`), never the panel pass. The watcher log gets one counts-only line an hour (markets,
    games, rows today, table size, labelled share).
  - `tools/exit_replay.py --broad` replays the fixed exit rules on the broad dataset per sport x price bucket, net of fees
    and spread, with a game-level bootstrap and a 70/30 time split, aggregates only (groups under 20 games hidden), read-only
    (docs/EXIT_REPLAY.md). Tests: `t_broad_shadow.py` (bounded, swallows errors, no request, flag off, prune, row cap, size
    ceiling, migration of an older file, 30,000-market flush time bound, no reader, bytes a row), `t_broad_replay.py` (the
    replay on a database the engine's recorder wrote).
  - Review follow-ups: a failed lookup while pruning by age no longer risks emptying the table (the age cut is skipped, the
    row cap still holds); a kickoff learned after a market row exists is written to it (the id cache is cleared only when
    market rows were actually deleted); a resolver label (closes, live_fairs, line_fairs, mkt_fair) replaces a price-implied
    one, and label work only touches still-unlabelled markets in short 1,000-update transactions so the history lock is held
    briefly; rows are stamped with the time the price was seen, not written; the recorder never writes inside another
    transaction (it skips that flush) and always rolls back one it began; errors log the type only; the replay's unlabelled
    share is correct when implied labels are excluded, its data-quality block counts markets without a kickoff, and its
    caveats say entry is not stratified by phase and exits assume a fill at the recorded bid whatever its size. Known and
    accepted: the 45 s flush throttle means the 20 s event cadence is effectively 45 s, and the byte ceiling is a row
    estimate (rows x 60 bytes), not the file size; the row cap (80% of the ceiling, about 17 days at the busy-week estimate)
    can shorten retention.
- **Per-league learning, in shadow (#13; nothing live changes, no decision reads it).** Pete's rule is that everything learns
  per league, not just per sport. Once a day (`league_shadow_run`, called from `knob_pass` after the weekly stepper, due at
  most every 24 hours, rows kept 180 days) the app works out what each league's own numbers would be if the league learned
  for itself and borrowed only what it lacks, and records them beside today's in the history table `league_shadow` (ts,
  league, sport, metric, key, current, shadow, n_own, n_sport, n_all, shares, says).
  - **Borrowing rule** (`lgsh_blend`, deterministic and explainable): start from a neutral value, then walk all leagues ->
    the league's sport -> the league; each level moves the value so far toward its own by `n/(n+k)` of the gap (n = that
    level's results, k = `LGSH["k_cut"]` 30 quotes, `k_calib` 300 games, `k_roi` 30 bets). A level with no data changes
    nothing, so a league with no results is exactly its sport and a sport with none is everyone. `shares` says how much of
    the final number each level accounts for ("league 31%, sport 40%, all 22%, start 7%").
  - **Metrics:** `cutoff` = each league's combo cut-off by size bucket, today's `_cut_level` (a hard switch at 30 quotes)
    against the blended level (never under 85 or over 110; a borrowed all-leagues level never under the 95% start). `calib` =
    each soccer league's fair-price nudge per chance band: `calib_fair` named by sport only (what a caller passing no ticker
    gets) against `calib_fair` with the league named (its own record, its sport's behind it; already weighted n/(n+300)
    today, so the row shows only what naming the league changes). `record` = each league's settled-bet return over the last
    60 days (real combos plus paper/real panel bets, `_tune_items`; mixed-league combos left out) shrunk toward 0 through all
    -> sport -> league: what evidence sizing and the panel's sport order would read. Neither reads any league's record today,
    so `current` is empty; no multiplier or priority is invented.
  - **Report:** `league_shadow_view` (read-only, never raises) is in the Results analytics payload as `league_shadow` (latest
    run, per league: cut-offs, calibration, record, how many rows differ from today; leagues that differ first). No page card
    yet; the data is there for one.
  - **Never touches:** any cut-off, fair price, stake, size, buy, sell, Pause, the caps, rule 8, the knobs or any
    settings/learning file (`combo_cutoffs.json`, `combo_knobs.json`, `combo_smart.json`...). The run writes only
    `league_shadow`. Later steps, each its own PR behind a switch: read the blended cut-off, then the league-named
    calibration at every caller, then sizing and the sport order. Tests: `t_leagueshadow.py` (blend maths and shares;
    cut-off, calibration and record rows against hand-worked numbers and today's real `combo_cutoff`/`calib_fair`; the daily
    gate and 180-day prune; identical decisions before and after a run for `combo_cutoff`, `calib_fair`, `_size` and
    `smart_params`, no settings/learning file written, no decision table touched; an AST check that no decision function
    mentions the shadow).
- **Logging and display only: calibrated profit, exit-route log, sale estimate (#361 part 1, #397, #300, #316).** No buy,
  sell or size decision changes.
  - **#361 part 1 (display).** A combo quote carries `ev_cal` (built in `combo_ev_cal` inside `combo_offer`,
    `watcher/combo_watcher.py`): the expected profit on the chance corrected by Pete's own record (`calib_fair` per leg, over
    the books' fair chance), `stake x (pct x calibrated / shown - 1)`. The Build card and slip show it ("on your record,
    before fees") through `evShow` in `stakeCtl`; with no `ev_cal` (live quotes, longshots, a leg that cannot be corrected)
    they show the books' profit as before. The books' `ev` still decides `rec`, `small` and the "recommended" label, so a
    card can say "recommended" with a negative calibrated profit. The 130% tuning half of #361 is left to #397. Tests:
    `test_evcal_ui.py` (390x844, dark and light), `test_ownstake_ui.py`.
  - **#397 (log only).** The live green-Buy exit-route check in `get_offer` always writes its comeback_shadow line
    (`force_log=True`) and prints "combo quote exit-route check (live green Buy): passed|held back (why)". The verdict is
    unchanged; no tuning. Test: `t_combo_live_fair.py`.
  - **#300 (log only).** A combo auto-sale's log line carries `disc` (today's `kalshi_discount`) and `est` (disc x chance x
    pays x share). `knob_sale_expect` and the brake still read what they did before; not done: feeding `est` or ledger
    proceeds on retries into the brake (that changes selling). Singles already log `ask` and `chance`. Test:
    `t_logdisplay.py`.
  - **#316 items 1-2 (watch-only guards).** A single's break episode is filed under the held market, not the game-winner
    stand-in (`break_ok`/`stop_loss_leg` take `watch=`); a full `BRK_EP` drops its oldest episode instead of clearing every
    open one. Both watch-only (`BRK_LIVE` is False). Test: `t_logdisplay.py`. Skipped: items 3 (smart_tune replay counts), 4
    (stale-device `stop_loss_mode` in `sl_sync`) and 5 (97% retry floor on combo cash-outs), because each changes selling
    behaviour or settings semantics. Known gap (item 1): a single's break episode is opened but not closed or written after
    play resumes (`break_watch_held` only walks combo legs); it ages out at 400 entries.
- **No-both-sides and exposure caps, on paper (#335; measuring only, changes no buy).** Pete's call (2026-11-22): no extra
  confirm tap, a warning at most, never block; and the big losers were the app's own suggestions, not his picks.
  `nfl_combo_planner.py` has one new block ("(#335) no-both-sides and exposure caps, on PAPER only", just above
  `SPORT_SCORE_WORD`) and one call in `record_view` (the Live refresh's recorder): `exposure_paper_pass(view, now)`. It runs
  at most every 2 minutes (`EXPO["every"]`), writes each pass in one transaction (stops at the first failed write), can be
  turned off with `CFG["expo_paper"] = False`, is wrapped so it never raises, and no buy, sell, size, panel, Smart Buy, Pause
  or cap path reads it (`t_exposure.py` greps the engine to prove only `record_view` calls it, and that `get_offer`,
  `accept_offer`, `_size`, `smart_buy_ok`, `exit_policy`, `single_sell_reason` and `build_panel` never mention it).
  - **Recorded** (history file, own small tables). `expo_pass`: each pass, one row per game, league and day with a held bet
    or one the panel would still buy. Per game: how many held bets and dollars, how many panel bets and dollars it would
    still add, whether both sides are held (`both_held`) or the panel would add the other side of a held or panel bet
    (`both_would`), how many bets are stacked, and the share of the bankroll (`CFG["bankroll"]`). Written only when something
    changed (or hourly); kept 14 days, at most 20000 rows. A combo's whole cost counts on each game it touches (as
    `game_exposure` does) and in the league and day totals (the league is `mix` for a cross-league combo, which skips the
    league cap).
  - `expo_pos`: one row per held bet, the first time the Live view shows it: its games and what it backs in each, its cost,
    day (the first game's date), league, and the first paper rule that would have stopped it (`blocked`: `both_sides`,
    `game_cap`, `league_cap` or `day_cap`, else empty). A bet is judged against the bets already taken that are still held (a
    finished bet carries no risk); a blocked bet never uses up room for the next one. Once the bet is no longer held and the
    ledger closed it after we first saw it (with a cost within 10% of ours, else it is left unsettled: another bet shared the
    ticker), `net` = what it really made (`back - cost`, fees counted). `batch` = how many new bets showed up in the same
    pass; `own` = the app's own bet (1) or not (0). Kept 60 days (pruned hourly).
  - "What it backs": kind, team (or against it) and strike. Two bets on one game are the two sides when they back different
    teams, a team and against the same team (same strike for spreads), or an over and an under whose strikes cross (over 50
    with under 40; over 40 with under 50 is a middle and is not). A spread's NO beside the same team to win is not both
    sides. A draw is its own side. Known gap: a hedge bought on purpose looks like both sides (the view does not say why a
    bet was bought). The paper numbers, all in `EXPO` and to be tuned from this record: a game 10% of the bankroll, a
    league's day 30%, a whole day 40%. They are guesses, not rules.
  - **Shown** (nowhere else, no screen, no push): one plain-English line in the log when it changes, at most every 10
    minutes, e.g. "exposure (paper only, nothing is blocked): holding both sides of DALNYG; 2 games with 2+ bets stacked;
    biggest game DALNYG $23 (18% of the bankroll); today $41 (33%). The rules would have stopped 7 of 52 bets, and those made
    -$31 net after settling." `exposure_paper_summary()` gives the same as numbers: bets seen, blocked, and per rule, with
    the net of the blocked bets once settled; also split by rule and by origin (app / not own). A group of fewer than
    `EXPO["min_n"]` (5) bets shows no count and no dollars; dollars wait for `EXPO["dollar_n"]` (20) settled bets, then the
    line gives the settled count, the money staked, the return on it and the same return for all bets as a baseline, and says
    "a small sample" under 50 settled.
  - **Limits:** the first look (an empty table) records the bets already open as `seed` rows: they count toward later bets'
    room but are never judged or counted, because their order is unknown. Bets first seen in the same pass cannot be put in
    order (judged by id), so they are marked as one batch and reported by count only, never in the dollars. The record sees
    only what the Live view shows (open combos and open single bets, including ones Pete bought by hand): it cannot say which
    came from the panel, a standing order or Build. A game's cost is the whole combo cost on each of its games, a
    conservative read. It is a measurement to decide from, not a back-test of a rule.
  - **Design for a later opt-in (not built):** if the numbers say the rules would have saved money, add a setting (off by
    default, Pete's explicit opt-in, as for every new automatic money step) read by ONE function, e.g.
    `expo_check(positions_after_this_buy)`, called from each buy path (panel buy, `get_offer`/`accept_offer`, standing
    orders, killer deals, hedges) before the order and failing toward a plain warning first (warn, never block, no extra
    tap), then, only if he asks, a refusal with a logged reason. It would reuse `_expo_judge` on the live account's open bets
    (not this table), respect Pause and rule 8, and log old versus new here so the effect is measured. Both-sides on purpose
    (the covering idea in #74) would need its own exception and is a separate design. Tests: `t_exposure.py` (stances and
    both-sides, each cap, a blocked bet not using up room, the first look not judged, the panel's would-add, settlement from
    the ledger, small groups hidden, bounded tables, errors swallowed, no decision path reads it).
- **Signal-shadow tables created once (#433).** `_sig_tables()` runs its six `create ... if not exists` statements once per open history
  database (`SIG["ddl"]`), not on every panel pass under the shared history lock; a failed statement is retried next pass. Test: `t_signal_shadow.py` F.
- **`mkt_hold` switch and veto log (#497).** Settings > Money "Check the books' weight on the newest games", ON by default (in DEFAULTS,
  `SHARED_KEYS`, `WATCHER_SYNCED`, the watcher's `SYNCED` and `SET_KEYS`, `settings.js`; `t_newkeys.py` checks all six). Off = the in-sample bar
  alone; it never adds a weight the old rule would not give. `mkt_learn` prints one line (once per group and result) when it holds a weight back
  (group, in-sample weight, why). Test: `t_mkthold.py` section 7.

**Release 142: #478 League shadow housekeeping (paper only; Refs #478, #433, #316, #519).**

Records and shows only. No buy, sale, size or setting changes; nothing a decision reads is touched.

- `lgsh_rows(now)` now passes `now` to `_tune_items`, so the 60-day window counts back from it (was the real clock).
  (`calibration()` keeps its own hourly cache; its clock is not the shadow's and it is not date-windowed.)
- `_lgsh_n(entry)`: a cut-off entry with no quotes (n=0) but a recorded move (`why`, the borrowed level) weighs as one
  quote in the shadow blend, matching `_cut_own`. The n shown on the row stays the raw count. `_cut_own` itself, and so
  every real cut-off, is unchanged.
- `_tune_items(days, now=None, dedupe=False)`: with `dedupe=True` (the league shadow only) a bets-table row that is the
  same market as a real panel buy already listed is skipped, so it is not counted twice. smart_tune and the others use
  the default (False) and keep their old list.

Checked, already done, nothing to build: #433 (signal_shadow DDL runs once per open database, #534) and #316 items 1
(break episodes filed under the held market) and 2 (BRK_EP drops the oldest). Left alone on purpose: #316 items 3-5
(smart_tune replay counts, `sl_sync` stale mode, cash-out retry floor) change sell behaviour; #519 (needs a bought-as-hedge
marker on the buy path, and a Settings card is Pete's call).

Tests: `t_leagueshadow_housekeeping.py`.

**Release 142: League shadow: settle to dollars, no double counting; mkt_learn true holdout (issues #476, #477, #474).**

All of this is record-keeping or stricter-only. Nothing here moves money, and no decision function reads the new table.

**#477 The league blend counted the same results at several levels**
`lgsh_rows` (the daily shadow) treated all / sport / league as nested groups, so one game or quote moved the number once
per level. Now each result counts once, at its narrowest level (`_lgsh_minus` takes a group's games without the narrower
group's):
- **cutoff:** the file's `n` are nested counts, so a level's weight is its `n` minus the narrower level's. A thin league's
  entry (not `_cut_own`: under 30 quotes and no step yet) carries its sport's LEVEL next to its own small `n`; it now counts
  for nothing, like a sport still on a borrowed level.
- **calib:** everyone-without-sport, then sport-without-league, then the league's own games, each moved by n/(n+300).
- **record:** the same, on stakes and profit.
Live `calib_fair(code, fair, ticker)` is NOT changed (it subtracts sport from all, but a league's games are still also in
its sport's band when a ticker is named). That is a live fair price, so it is left for review, not changed here.
Tests: `t_leagueshadow.py` (the `#477` lines; they fail on the old nested blend).

**#476 Data a promotion gate can settle to dollars**
New table `league_shadow_q`, one row per combo quote (from `quotes`), written by the daily `league_shadow_run` through
`lgsh_log_quotes`. Columns:
`qid` (the `quotes` rowid, unique so a quote is logged once), `ts`, `league` (soccer league, else the sport), `sport`,
`n` (legs), `pct` (price as a share of fair), `stake`, `pays`, `cut_now` and `cut_blend` (the combo cut-off in %, today's rule
and the blended one), `pass_now` and `pass_blend` (1 when `pct*100 >= cut`), `outcome` ('won' / 'lost' once the quote
settles, else NULL), `pnl` ((pays if won else 0) - stake, set with `outcome`).
Dollars for a rule = sum of `pass * pnl` over rows with an outcome; a skipped quote makes and loses 0. Both rules use the
same outcomes, so the gap is only the pass/skip choice.
`lgsh_gate(days=None)` does exactly that sum and returns `{"all": row, "leagues": [row, ...]}`, each row
`{league, settled, dollars_now, dollars_blend, diff, flips}` (`diff` = blend minus now; `flips` = quotes the two rules decide
differently); `{}` when nothing has settled. This is the function the "Ready to promote?" card should read.
Limits (honest ones): the cut-off recorded is the one in force when the daily run logged the quote (up to a day later; cut-offs
move weekly); `pnl` is hold-to-settle, with no early exit, and after Kalshi's fee; mixed-sport quotes and quotes with no price are not logged;
rows keep 180 days.
Tests: `t_leagueshadow.py` (the `quotes:` and `gate:` lines).

**#474 mkt_learn: a true out-of-sample test, stricter only**
`mkt_learn` already vetoed a learned books weight unless the same weight gained on the newest 30% (by game date), but that
weight was picked on all the rows, newest included. Now it ALSO picks a weight on the oldest 70% only and requires THAT
weight to gain on the newest 30% it never saw (`oos_w`, `oos_gain`, also in `mkt_fair_summary` groups). A weight is
still either 0 or exactly what the old rule gave, never a different or larger one, so this can only take a weight away
(a vetoed group falls back to Kalshi's mid, as the #345 veto does) and never adds one. The Settings switch `mkt_hold`
(off = the in-sample bar alone) bypasses both checks, as before. This changes when mkt_learn acts live: STRICTER ONLY.
Not done: the issue's measure-before-change pass on real settled data (the weight is still the in-sample one, not
re-picked on the old 70%) and the `hold_min` question. `hold_min` (30) stays inert at `min_n` 200 (30% of 200 = 60).
Tests: `t_mkthold.py` (the `oos:` lines; the main case fails on the old code).


#### Basketball discovery: offline research on NBA and men's college play-by-play (no product change)

**Section:** Fair prices and data (research tooling only; nothing here is read by the app, the watcher or any money path)

Offline research code in `tools/research/` (`discovery_common.py`, `basketball_fetch.py`, `basketball_data.py`,
`basketball_discovery.py`) plus `docs/BASKETBALL_DISCOVERY.md` (pre-registration, method, caveats) and
`docs/results/basketball-discovery-first-run.md` (aggregate numbers only). The data (hoopR/sportsdataverse files, ESPN
derived, labelled CC-BY-4.0) stays outside the repo in `~/dev/research/basketball/`, is never committed or
redistributed, and the venv is `~/dev/research/venv`. stats.nba.com and cdn.nba.com are not used.

What it does: an expanding-window (train on earlier seasons, test on the next, 2022-2026) live win-probability baseline
from game state plus the pre-game line, a richer model with permutation importance, a game-clustered residual scan with
Benjamini-Hochberg control (hypothesis counts printed per family), a totals pace/anchor study, 13 pre-registered
anecdotes and 5 totals anecdotes, and a decay tracker. A "survivor" needs BH q<0.05, at least 1 win-probability point
(1 total point), 100+ games, same sign in 4 of 5 held-out seasons, and same sign in the other league.

Result in one line: nothing here is a demonstrated edge. There are no live market prices in the data, so a residual
against our own model is a lead to price, never a mispricing. Nearly all survivors are the baseline's own late-game
calibration; the one other survivor is college `own_gain8_last5|ph2` (-1.2 pts). One pre-registered anecdote (rested team vs back-to-back team at half) is a weak
college-led lead worth a look once live prices exist.

Never touches: the engine, the watcher, Pause, caps, rule 8, sizing, any buy or sell path, `~/combowatch`, keys, the
history database or any `combo_*.json`.

Test: `tests/suite/t_discovery_synth.py` (synthetic data with a planted +3 point effect: the scan finds it, null segments
stay out, game-clustered SE is wider than the naive one, BH known example, decay slope, permutation importance, scoring).
It needs numpy and pandas, now in `tests/requirements-ci.txt`; locally it prints a SKIP if they are missing, in CI a
missing import is a FAIL.


Review follow-up: overtime explains most of the close-game-late-over total residual (about +0.5 pts in both leagues once overtime is removed and the shift is centred); T3 was dropped for too few games.

#### Kalshi history replay (research tool)

**Section:** Research tools (next to `tools/exit_replay.py`)

`tools/kalshi_history_replay.py` downloads Kalshi's public settled single-game markets with 1-minute bid/ask candles
(NFL first, then NBA and other sports with enough history), caches them OUTSIDE the repo in
`~/dev/research/kalshi-history/`, and replays simple exit rules against hold-to-settlement: sell at bid >= cost + 3/5/10c,
sell at T-1h or T-15m if bid > cost, and a buy-only-below-baseline filter. Fees `ceil(0.07*n*p*(1-p))` on entry and exit,
entry at ask, exit at bid. The report gives per sport and price bucket the net cents per $1 staked, game-level bootstrap
95% ranges, a 70/30 time-ordered pick-then-score, hides groups under 20 games, prints data-quality gates first, and
tests the pass bar (>= 1c over hold, range above 0, 2+ sports or 2+ weeks, survives a 60 s lag). It also measures
replacements for SB_PRE_CLOSE, SB_PRE_VOL, SB_SPREAD and SB_LIVE_WIDEN.

Offline only: no change to any trading code, no keys, public unauthenticated GET paths only (others refused in code), one
request per second with 429 back-off, responses cached. The Kalshi terms pages could not be read (429), so data stays
local and is not redistributed. Docs: `docs/KALSHI_HISTORY_REPLAY.md`; first results: `docs/results/kalshi-history-first-run.md`.
Tests: `tests/suite/t_kalshi_history_replay.py` (synthetic fixture with a known answer, no network).

#### NFL trend discovery (offline research tool)

Adds a research-only tool; nothing in the app, watcher or trading code changes.

- `tools/research/nfl_discovery.py`: walk-forward state-only baseline, richer gradient-boosted model with candidate
  facts, game-level situation scan with Benjamini-Hochberg control over every scanned cell (count printed), effect size
  in win-probability points, season-stability (>=70% same sign), greedy explain-away of overlapping cells, 15
  pre-registered claims (A01-A12 win probability, T01-T03 totals) as their own family, decay tracker, random-sign
  placebo, and a synthetic mode with planted effects. Data is downloaded into `~/dev/research/nfl/` (never the repo).
- `tools/research/nfl_state_vs_kalshi.py`: read-only Air-side check of the exported portable model
  (`tools/research/nfl_state_model.json`) against Kalshi's live price from `sig_state`, `price_path` and `closes`.
- `tools/research/requirements-research.txt`: pinned research venv (not installed by the app or CI).
- Tests: `tests/suite/t_nfl_discovery.py` (pure-Python statistics always; synthetic end-to-end only where numpy,
  pandas and scikit-learn exist) and `tests/suite/t_nfl_state_vs_kalshi.py` (synthetic history file: read-only,
  aggregates only, hidden small groups, missing-table degradation).
- Docs: `docs/NFL_DISCOVERY.md`; first real-data results in `docs/results/nfl-discovery-first-run.md`.
- Data: nflverse, CC-BY-4.0 (credit nflverse contributors).

#### NFL weather research (research only)

Adds `tools/research/nfl_weather.py`: offline study of whether observed kickoff weather (wind, cold, rain/snow; dome excluded) beats Kalshi NFL total/yards/points/field-goal prices after fees. Uses public key-free endpoints only (Kalshi market data, Iowa Environmental Mesonet), at most 1 request/s. Not imported by the planner and nothing in the trading path.

Result (local, ~/dev/research/nfl-weather/RESULT.md): no pass. Wind lowers totals about 2 points in 20 seasons of data, but the sportsbook line already prices much of it, and the Kalshi era has too few bad-weather games (3 to 17 per type in the test window) to show an edge net of fees. All market types INCONCLUSIVE. Shadow-recording list is in RESULT.md.


Weather backtest (issue #494): Adds `tools/research/weather_backtest.py`, an offline research script (no trading, no keys, public endpoints only) that backtests Kalshi daily high-temperature markets against the NWS NBS forecast archive from the Iowa Environmental Mesonet. Data is cached outside the repo and never committed. Result of the first run: FAIL (net negative after fee and spread); no app behaviour changes.

#### ESPN win-chance recorder and scorecard (issue #483, proposals 1 to 3; record-only)

**Correction to the brief.** `CLAUDE.md` says ESPN's win chance is football only. That is wrong: ESPN's scoreboard carries a
win chance (`situation.lastPlay.probability`) for **NBA and college basketball as well**, and the summary endpoint's
`winprobability` history exists for them too. The live model (`live_model_chance`) already averages ESPN's chance in for
whatever the feed gives (`sc["wp"]`), so this is only a wording fix; no pricing changes. Which leagues really have it, and
how fresh it is, is now measured (coverage below) instead of assumed. Fold this correction into the "ESPN's football win
chance" sentences when folding this file.

**Nothing here decides anything.** No buy, sell, sizing, price, Smart Buy, panel or guard reads anything this adds (a source
scan test proves it). Pause, rule 8, caps and the Pi are untouched. Everything is append-only, bounded, errors are swallowed
and it runs off the trading path (the panel pass's one wrapped call, and a background thread for requests).

**Tables (new, in the history file; they join on `ticker` + `ts`, no hot-path table is altered)**
- **`wp_shadow`**: for a game in play, every side of a game-winner market at most every 60 s (`WPR["every"]`), but the panel pass only runs every ~150 s in play, so in practice a row every ~150 s: ESPN's raw win
  chance `wp`, its play id (`play_id`), `play_age` (seconds since we FIRST saw that play: the scoreboard has no wall clock for
  the last play), `feed_age` (the score cache's age), our pure model chance (`model`, no wp), the 50/50 blend with wp
  (`blend`, both **before** the league's calibration), the engine's live `fair`, Kalshi `bid`/`ask`/`mid`, the lead and the clock
  share left. A row with `wp` empty means that league/game has none (coverage). Built only from scores and prices already in
  memory: **no request**. 30 days / 300,000 rows.
- **`wp_outcome`**: one row per ticker, `yes`/`no`/`void` (void after 3 days unsettled), appended by `wp_resolve` (the watcher's
  history loop, 100 a pass, Kalshi's own results read the same way `resolve_live_fairs` does). Separate so `wp_shadow` stays
  append-only.
- **`wp_hist`**: ESPN's summary `winprobability` history, new plays only (unique on game + play id; home win chance, tie chance, the
  play's wall clock when the summary has it). 45 days / 400,000 rows.
- **`wp_lines`**: ESPN's `pickcenter` line (details, spread, total, over/under prices, moneylines) when it changes. 45 days /
  50,000 rows.
Retention and the row ceiling prune oldest first only (`_wp_prune`, every 6 h). Flags `wp_shadow` and `wp_hist` are real `CFG`
keys, ON by default for recording (a saved false is kept).

**Requests (Proposal 2), exact volume**
- **Reused, free:** the football game page already fetches the ESPN summary; that same answer is ingested (`wp_hist_ingest`), no
  new request, and it counts as the game's recent look so the poller skips it.
- **New (key-free public GET of ESPN's summary, `wp_hist_fetch`),** NFL, college football, NBA and men's college basketball only,
  only for a game that has a Kalshi market in the panel's games:
  - in play: **1 per game per 300 s = 12 an hour per game** (the panel pass runs every ~150 s, so each pass serves up to 12 due games);
  - before the start: at most **1 per 2 h**, and only within **4 h** of the kickoff (so 2 at most);
  - **1 final fetch** after the game ends or leaves the panel for 10 min (only if we saw it in play).
  - Global ceilings: **240 requests an hour** across all games, at most 12 queued per panel pass, least recently fetched first, one background thread, 0.5 s
    between requests, 10 s timeout. No key, no login; any error just records nothing.
  - A typical NBA game (about 2.5 h) is about 2 + 30 + 1 = **~33 requests**; a football game about 3.3 h, ~43; the average is ~39. A
    heavy night with 12 followed games in play at once is 144 an hour, under the 240 cap. Pete approves this volume in the PR.
- **Screened-out games are recorded too** (Pete's follow-up): live games the panel leaves out (wide spread, stale or missing score, fair 95%+, fair 8+ points from Kalshi, no buyers, no pre-game line) are passed to the recorder with the panel's reason (`LIVE_WHY`). `wp_shadow.screened` is empty for a game the panel kept, else a short word (`spread`, `stale`, `decided`, `disagree`, `no_buyers`, `no_line`, `no_feed`, `not_in_play`, `over`, `other`); their `fair` is left empty (the engine never priced them). They are followed by the same poller, so they share the same 240/h ceiling, 12 per pass and per-game cadence: more games share the same budget (a very busy night is held at 240/h, least recently fetched first, so the exact per-game numbers above are the ceiling, not a promise for every game). Storage caps are unchanged. Nothing outside the recorder reads them.
- Switch: `wp_hist` (default ON). Off stops the background GETs and the ingest.

**Scorecard (Proposal 3): `tools/espn_wp_scorecard.py`**
Read-only (`mode=ro`), no network, aggregates only (no ticker, game id or date), groups under 20 games print "n<20, hidden".
`python3 tools/espn_wp_scorecard.py --out <file>`. Per league it compares ESPN wp, Kalshi mid, our model and today's 50/50 blend on
the same rows and settled games: Brier and log score (lower is better) with a game-level bootstrap 95% range; and net dollars per
$1 staked after the entry fee (the engine's `FEE_RATE`) and the spread (a buy fills at the ask) for one rule, "buy once when a
source is at least X above the ask, hold to settlement", X chosen on the first 70% of games by time and scored on the last 30%.
**Pass bar** (as in `docs/EXIT_REPLAY.md`): a source passes in a league when, held out, it beats the blend by at least 1 cent per
$1, its net is above 0 and its bootstrap range is above 0; it counts only if it passes in 2+ leagues. The scorecard also reports the kept and screened groups apart (each hidden under 20 games, with a count of screened games per reason); the scores headline uses both together, but the pass bar and verdict count only the games the panel kept (screened games are picked for a gap, which would bias an edge); a pooled verdict is shown beside it, informational. Only fully priced rows are scored, so some screened reasons (no buyers, no line) may not appear. A screened game with neither wp nor a model (e.g. soccer) is not recorded. Coverage per league shows
whether it carries wp at all and how old the last play was (median and 90th percentile of the observed play age) and whether the
summary history is recorded. Nothing consumes the result; deciding to use wp in pricing is a later, separate, Pete-approved PR.

**Tests**
`t_espn_wp_recorder.py` (rows and fields, throttle, no request, errors swallowed, flags and unchanged inputs, retention and ceiling,
**a source scan that nothing outside the recorder touches the tables and nothing reads them but the resolver/prune**, ingest dedupe
and line-change-only, request rate limits and state rules, the resolver); `t_espn_wp_scorecard.py` (synthetic data with a known
answer: Brier 0.01 vs 0.25, the pass bar needs 2 leagues, hidden groups, read-only byte-identical file, no ticker strings).

**Storage**
`wp_shadow` about 150 bytes a row: 2 sides x 1 row a minute x ~150 min = ~300 rows a game, ~45 KB; the 300k-row ceiling is ~45 MB.
`wp_hist` ~100 bytes x ~400 plays a game = ~40 KB a game; 400k rows ~40 MB. `wp_lines`/`wp_outcome` are small. Worst case under
~100 MB in total, normally far less.

#### Measure E: batch order-book read (#225), live-feel measurement and next step (#21), draw side tag (#182)

**Section:** Reads and display only. What is bought or sold is unchanged (no stake, price, rule or order touched).

##### #225: one Kalshi call for many order books
- `books_now` (the Build page's spreads/totals and the shadow's panel fill) used to start one thread and one
  `GET /markets/{ticker}/orderbook` per strike that was not read in the last minute (up to 8 per league for the Build
  page, 4 for the panel fill). It now first asks `GET /markets/orderbooks?tickers=A&tickers=B...` once (up to 100
  tickers per call, checked against Kalshi's live endpoint on 2026-11-26: same per-book shape, `orderbook_fp` plus
  `ticker`), then reads singly only whatever the batch did not give.
- Same numbers: each book goes through the same `_book_keep` (the one `book_depth` uses) into `BOOK_DEPTH`,
  `BOOK_LADDER` and the price recorder.
- Fails closed to the old path: a failed call, a non-200, an answer that is not a list, a book that is missing, garbled or not
  asked for is left out, and that strike is read the old single way. One book or an error never changes the answer.
- Not used on any buy, sale or hedge check: those keep `book_depth(..., max_age=0)`; `t_bookbatch.py` checks that.
- Not done: reading Kalshi's rate-limit headers. The live answer only carries `x-ratelimit-limit` (600) and
  `x-ratelimit-cost` (10 for a batch call), no "remaining", so there is nothing to back off on yet. Smart sell's own guard reads stay single (they must
  be fresh); batching those is a separate money-path decision.
- Before/after: 8 reads become 1 call for a Build line page with 8 unread strikes (4 become 1 for the panel fill).
  `BOOK_BATCH_STATS` (`batch_calls`, `batch_books`, `fallbacks`) counts them for a real before/after on the Mac;
  the age of the bid smart sell sees is not changed by this PR.
- Test: `tests/suite/t_bookbatch.py` (batch vs individual reads give identical asks and depth; 500, exception and junk answers fall back; a missing or garbled book is read singly; splits at 100).

##### #21: live feel, what is measured and the next step
Already on develop before this change: the web app's score cache is 8 s while a game is live (was 45 s), the Live snapshot is served for 8 s,
and the phone shows how old the numbers are. So the "45 s score cache" finding in the issue is done.

Measured here (dev Mac, read-only log access, nothing secret printed): `tools/read_prod_logs.py` works, but neither the watcher log nor the
database carries a per-page refresh time (page build, score age, tick-to-screen), so the stage-by-stage staleness table in the issue is still
an estimate. A page build can only be timed where the app runs, with Pete's session, so it was not timed from here.

Next step (smallest thing that gives real numbers, display/log only):
1. Stamp the age of each input into the Live payload (ESPN scores, Kalshi prices, snapshot build seconds) and log one line a minute while a game
   is live ("live ages: scores 6s, prices 9s, build 2.1s, tick gap 5s").
2. Read that log for one live evening with `read_prod_logs.py --grep "live ages"`, then cut the biggest stage.
3. Only after that: the slice from the issue's plan (a push of changed numbers over the existing SSE, a ticking clock on the game sheet).

##### #182: draw side is tagged
`attach_fair` now gives a 3-way game's draw side the same `sharp_line` (and `line_at`/`line_live`) as its two teams, so in low-credit mode a far
combo or idea with a draw leg is not left out when the game has an odds-service line. Panel builders still skip draws, so nothing changes today.
`t_lowcredit.py` section E runs the real path: `attach_fair` -> `_cand` -> `idea_legs_info`, and checks a game with no line is not tagged.

#### Shadow batch E: paper book chooses like the panel; mkt_learn holdout report (issues #291, #474; #476 and #477 already done)

**Section:** "Smart Buy" (paper book) and "Fair prices and data" (mkt_learn)

Paper and record only. No buy, sell or sizing change, no new automatic money movement.

##### Already done, skipped
- **#476** (store what the promotion gate needs): shipped in PR #549 (`league_shadow_q`, `lgsh_gate`, dollars after Kalshi's fee,
  hold to settle). See `league-shadow-gate.md`. Nothing more to do here.
- **#477** (blend double-counts evidence): shipped in PR #549 for the shadow measurement (disjoint all-minus-sport,
  sport-minus-league counts; a thin league's copied sport level counts for nothing). Live `calib_fair` is deliberately unchanged.
- **#474**: the stricter-only oldest-70% / newest-30% test shipped in #549; only the measurement report is new here.

##### #291 Smart Buy paper book picks like the real panel
`sb_paper_build` now applies `choose_panel`'s overlap and share rules when it decides which paper bets are "bought":
- one straight bet per game and family (a winner and a spread are one family, a total its own; `bet_family`),
- spreads/totals at most `max(2, int(PANEL["size"] * PANEL["line_share"]))` (3) a day per budget,
- at most `PANEL["size"]` (10) bets a day per budget (stakes and extras each),
- still best expected dollars first, at most 2 a game, inside the day's budget (stakes and extras each).
A bet the rules drop is still scored (its row stays, stake 0), so the CLV, skip and settled counts are unchanged; only the
staked dollars and the graduation line's "ahead" follow the panel's discipline.
Not modelled (the docstring and CLAUDE.md say so): the ahead floor (needs `_sim_panel`), the fill cap (book depth is not
recorded in `exit_shadow`, so "cap by depth where known" has nothing to read), buying at approval time (it still uses the last
check before the game). It stays a progress line, not a gate. Paper only: nothing here buys or sizes a real bet.
Tests: `t_shadow_e.py` (the `#291` lines).

##### #474 mkt_learn holdout: measurement report only
`mkt_holdout_report` reads the cached `mkt_learn` result (never re-runs it, changes no weight) and counts, over groups with
at least `min_n` markets: groups whose weight picked on the oldest 70% gained on the newest 30% (`oos_pass`), earned groups the
holdout refuses (`oos_refuses`), the mean out-of-sample gain, and slices under `hold_min` (`under_hold_min`; 0 at min_n 200,
so `hold_min` is inert as the issue noted). It rides along in `mkt_fair_summary` as `holdout`.
The score is log loss under Kalshi's mid, not dollars: a dollar figure for a probability model would need an invented stake rule.
Out of scope still: letting the oldest-70% weight replace the live weight (changes live fair prices; needs the measure-first
pass on real settled data, which this report supports).
Tests: `t_shadow_e.py` (the `#474` lines).

#### money-g-144: the pregame single Buy idea is priced like Buy straight (#286)

Only fail-closed changes. No new automatic money movement; no guard loosened. Switch `idea_pre_strict`
(Settings file, default ON; OFF = the old pricing).

##### What changed

The web app's quote for a pregame single-game Buy idea (act `idea`) now takes its fair chance from
`idea_pre_fair`, the same rules as `single_buy_quote`:

- (a) the board's price must have been read within `SINGLE_FAIR_AGE` (12 min); an unknown age counts as too old;
- (b) a moneyline chance goes through `calib_fair` but only ever the lower of calibrated and raw (`min`), so it can never move up;
- (c) a board side with no sportsbook `src` (Kalshi's own normalised price, circular) is never a fair price;
- (d) the idea's stored `pfair` (up to an hour old, uncalibrated) is never used;
- (e) the suggested stake is the smaller of the old `edge_stake` and Buy straight's `_size` (never larger).

With no fair price the card shows Kalshi's price only, no edge, never green, at the smallest usual stake (the
same as an idea under way with no live fair price). Pete's own typed stake is untouched. The buy guards
(`singlebuy`: price, size, cap, Pause, unknown outcome) are unchanged.

##### Live numbers that could move

Display and the suggested stake on the pregame single Buy idea card only:

1. the card's fair chance and edge (calibrated, or absent when the price is stale, circular or from the stored chance);
2. whether the card is green (`clears`): only ever green -> not green, never the reverse;
3. the card's suggested stake: only ever lower or equal.

Nothing else moves: not the panel, Smart Buy dial, smart sell, hedge, loss cut, caps, or any learned value.

##### Looked at and left alone (see the PR text)

#142 leaks 1-8 and 10 are already shipped; leak 7 is covered by #341 (no idea on a game under way). #285 item 2 is
done (`_replay_real` haircut). The rest needs Pete or a design pass.

Tests: `tests/suite/t_idea_inplay.py` (stale, unknown age, circular, stored chance, calibration, spread, switch).

#### money-h-144: two stricter-only money items (#482, #374)

Nothing here moves money by itself, loosens a guard, or adds an automatic action. Each change can only make a displayed
fair chance, a green mark or a recommendation the same or stricter. No new switches (nothing to turn on or off).

##### #482 Old total curve never gives a higher chance than at the fitted width
`line_fair` (totals, old model) now takes the lower of the old curve (`TOTAL_SD`) and the same curve at the league's
fitted width from `LINE_TABLES` (`_fitted_total_sd`), when that width is larger. Wider width only lowers a strike below
the book total, and the `min` keeps a strike above it unchanged. Leagues without a fitted width (euroleague) and
hockey/soccer (Poisson) are unchanged. Not done: the learned "too good to be true" check, the book-line display, team
naming, live-score matching, `_bet_kind` exactness and the ESPN date match (items 2-7: display/matching or a product call).

Live numbers that could move: ONLY the old-model fair chance for totals in ncaamb, nba, ncaaf, ncaawb and nfl, and only downward or
unchanged: strikes below the book total get a lower chance (for example ncaamb with a 9-point gap: about 74% becomes about 71%), strikes
above it are unchanged (the `min` makes a higher chance impossible). So totals can only get stricter: a smaller edge, fewer recommendations
on Build, Best bets and the panel. `line_fairs.fair_old` (the old-vs-new comparison feeding `line_gate`) moves the same way.

Indirect effect: `fair_old` feeds `line_gate`'s live old-vs-new comparison (`line_accuracy`/`line_live_stats`). After 200+ settled games the gate
could flip either way for a league/kind; worst case is a few cents of edge on a few strikes.

##### #374 Killer skipped deals are scored (measurement only)
`killer_skipped_summary()` adds `skipped` to `killer_summary()`: how many skipped deals, how many settled, and what they
would have won or lost in dollars, split into overlap skips (including "couldn't check your open bets") and the rest, so
the 2-bet / 8% defaults can be tuned from data. Records nothing, buys nothing, changes no skip. Items 1 (unreadable-read
alert) and the 429 cooldown part of 3 were already on develop; the read cache and combo dedupe are not done (a cache
could hide a fresh bet and loosen the guard; the dedupe needs a real Kalshi combo record).

Live numbers that could move: none (a new read-only field).

##### Skipped from the middle third of the money list
- #286: already covered by PR #595.
- #309: overlaps open PR #594 (learn-c). #312: overlaps open PR #467 (hedge-vs-skip).
- #287: needs a learned per-league bar from `live_fairs` (design call).
- #316 items 3-5, #383, #382: change sell behaviour or need Pete's call (retry floors, hedge vs back-off, back-off counts).
  #382's wording is already done (#424, #428).

##### Tests
`t_money_h144.py` (new; never-higher total curve, skipped-deal scoring).

##### Buy path follow-ups to the CBB totals report (#482 items 5-7, release 148)

Three stricter-only fixes; none adds spending, loosens a gate or size, or touches Pause, the caps or rule 8.
- **Date on the ESPN match (item 6).** `line_candidates` priced a Kalshi event from an ESPN game on the two team codes
  alone, so a later rematch of the same teams could be priced from today's book total. `_event_day_ok` now requires the
  event ticker's own day (`26NOV27`) to be the local day of the ESPN start (start minus 10 hours, one day only, so
  tonight's book total never prices tomorrow night's rematch). An unreadable ticker date or start skips the market.
- **Pace only for full-game totals (item 5/7).** `_full_game_total` is true only for a league's `<series>TOTAL` ticker.
  The Live card's "On track / Not on track" text (`_single_how`) is no longer claimed for first-half or team totals,
  whose line is not the whole game's points. Display only: `_bet_kind`, the score lookup and smart sell are unchanged.
- **Alert path runs the Build page's checks (item 7).** `line_pass` now calls `_line_rec_one` (learned bar at the real
  book, a route to profit under smart sell's exit policy, expected-dollars floor) and drops a strike it refuses or
  cannot read; the idea's contracts are capped at what fills inside the edge (`rec["n"]`; a NaN, None or 0 fill count means no idea).

Not done here: item 3 (learned "too good to be true" shrink; needs settled history and a design call), item 4 (the
"game not found" badge wording, display only), and the live-score last-three-letters lookup (changing it would change
the state smart sell reads for held totals, so it needs its own money review).

Tests: `t_buypath482.py` (date window, full-game-total names, `line_pass` refusal, fail-closed error, contract cap 7 not
47); `t_push_gate.py` and `t_orderbook.py` stub the new checks.
