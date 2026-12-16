# Kalshi pots and the daily panel

_Moved verbatim from `CLAUDE.md` (the product section). Kalshi cash pots and moving money between them; the Build page daily panel. Index: `CLAUDE.md`._

### Kalshi's pots (cash by exchange shard) and moving money between them (issue #144)
- Kalshi keeps API cash in a separate **pot per exchange shard** (GET /portfolio/balance's `balance_breakdown`; public
  `/exchange/status` names them: 0 Default, 1 Combos, 2 Crypto & Commodities, 3 Tennis, Baseball, Basketball), and an
  API order can only use its market's pot (`shard_of`). Kalshi's own app moves cash for its own orders; API orders don't.
  An `insufficient_balance` refusal says which pot is short (`balance_words`). Settings › Money › Kalshi balance by pot
  lists them.
- **Money moves between pots only on Pete's tap** (a confirm sheet with both pots before/after, then "Tap again"):
  the Buy straight sheet refused for its pot offers "Move $X from <pot> to <pot>" (`pot_shortfall`: shortfall + $0.50,
  rounded up to whole dollars, from the largest other pot), and Settings has "Move money between pots".
  `pot_transfer` (on the Mac via hub op `pot_move`; the web app runs it under the tap lock) refuses while paused,
  re-reads the balance fresh, caps a move at $200, sends `POST /portfolio/intra_exchange_instance_transfer` (amount in
  centicents, a UUID `client_transfer_id` per sheet so a double tap is one move), polls its status ~7 s, and logs every
  move in `combo_pot_moves.json`. Rule 8 applies: an unknown outcome is `check`, never resent, and blocks further moves
  (as does a pending one) until Pete clears it in Settings. The hub's generic Kalshi relay refuses transfer paths.
  **Automatic rebalancing (Kalshi's `target_balance_allocation`) is not used**: it would be new automatic money
  movement and needs Pete's explicit opt-in.

### The daily panel (Build page, top)
- Up to ~10 bets a day (size scales with games: 6–14), across combos, single games, spreads/totals and
  sell-early favorites, chosen together for the **most expected profit in dollars** (fees counted, from the same
  simulation) **while the chance the whole day finishes ahead stays over a floor**: 55%, and within 10 points of the
  best chance those bets could reach (when even the best is under 55%: within 5 points of it, as before). Profit
  audit #142 leak 2 (`choose_panel`, `_ahead_floor`, `PANEL_AHEAD_FLOOR`/`PANEL_AHEAD_GIVE`); Settings › Money ›
  **Pick the panel by expected dollars** (`panel_rank_dollars`, shared, on) switches back to the old rule (the chance
  first, profit breaking ties). The NFL/pay-index priorities are small dollar nudges. Sport-aware: NFL weekly slate (with time-slot combos and checkpoints, small NFL priority on NFL
  days), NBA/NHL daily, bigger panels on heavy nights. Overlap rules: both sides of one game only when both are
  fairly priced, ≤ 2 bets per game, one straight bet per game, spreads/totals ≤ 30% of the panel.
- Combos need a predicted price ≥ the cut-off: **starts at 95% of fair, self-adjusts weekly per league and size,
  floor 85%, no ceiling**, counting the whole trip (value at game time × exit factor), learning from skipped quotes,
  moving only on solid data. Pete considered 80% and agreed 95% start; the combo lab tests lower levels on paper.
  Borrowing (`_cut_level`, `combo_cutoff(code, n, legs)`, file `combo_cutoffs.json`): a league inside a sport
  (e.g. `epl:2`) uses its own level once it has 30+ quotes or has moved, starting from its sport's; until then it
  follows its sport's live (`soccer:2`, the old keys, read exactly as before). A sport with no level of its own
  borrows everyone's (`all:2`, once that has 30+ quotes) **only upward: max(everyone's, 95%)** (Pete, #37 M2;
  `CUT_START`). `adjust_cutoffs` saves such a sport marked `"borrowed": true` (ignored by `_cut_level`, hidden in
  Settings) until it has 30+ quotes of its own, so a borrowed level is never kept as its own; it becomes its own
  at 30+ quotes or when its own record moves it. Only a group's own record can take it below 95% (to the 85% floor).
- The panel's sport tie-break (`sport_pay_index`/`pay_index_of`) uses a league's own pay index once it has 10+
  quotes, else its sport's. Sizing reads league results through the calibrated chance.
- Pete approves once; **the Mac buys each bet right after he approves it** (Pete's decision, issue #51: waiting
  until ~45 min before the game gave up the price he approved; the old lead-time code, `PANEL["buy_before"]` and
  `best_combo_lead`, is gone and bets carry no `buy_at`). Approve and Add leave `panel_buy.flag` (`ask_buy`); the
  watcher's `panel_loop` (`panel_wait`) sees it within ~2 s and runs `panel_exec`, otherwise it runs every minute. Each
  bet still gets the fresh price recheck first (newest candidates via `_fresh`, then Kalshi's book/quote in
  `_buy_panel_bet`), swaps in a similar bet (bought on the pass right after) or skips; prices too old to judge wait
  (the item gets `hold: "price"` and its sport joins `sports_near` via `BUY_WAIT`, so it's re-collected within ~2.5
  min; Pause / no key set `hold: "paused"` / `"no key"`, shown on the card). Items approved before this change keep a
  stored `buy_at` and wait for it (no surprise buys on the update). `panel_settle` runs every 5 min by the clock.
  A bet whose game is hours or days away is bought now too. Unchanged: Pause, the start rules (`_start_ok`), sizing
  and budget, claim-before-buy under `panel_tx` (no double buy), unknown outcome = "check". The panel card says
  "buys when you approve" (or "when you add it") before, "Buying now" once approved (or why not yet), then
  "Bought"; after Approve/Add the page re-checks a few times (`pBuyWatch`). The paper panel
  buys at once the same way. Price at build, at buy (`bought_at`) and game time are still recorded, so CLV works. "Build a fresh panel" (after a Stop) and the empty card's
  "Look now" start at once: the tap leaves `panel_rebuild.flag`, the watcher's `rebuild_loop` thread sees it within
  ~2 s and runs `panel_rebuild` (collects every shadow sport fresh, then the usual `panel_pass`; drafts only, never
  buys or approves). Progress is noted in `combo_rebuild.json` (`rebuild_status`: asked / running "Looking at NBA…
  2 of 6 sports" / done with a count, or why none). The Build page polls it every 2 s, redraws the card in place,
  and swaps in the new panel by itself. No screen promises a 10-minute wait (the old "check back shortly" card
  waited for the shadow's next round, and a rebuild from a stale pool silently found nothing). After approval the Mac keeps looking
  (every ~2.5 min for sports with games within 2 h) and offers "🆕 New since you approved" extras (one
  notification each, Add button, inside the remaining budget). A skipped/swapped (or left-out) bet can come back as an
  extra; one that is scheduled, buying, bought, "check" or failed (Kalshi turned it down at buy time) never comes back
  or gets added again that day (`PANEL_TRIED`), and extras on a game a live panel bet covers are hidden
  (`panel_extras`/`_extras_filter`, used by the Build page and the rebuild status). **Add is safe to repeat (#62):**
  `panel_add` checks and adds inside one `panel_tx`, so two taps or two phones at once add a bet once; an added extra
  is dropped from the extras row at once; the page disables the button ("Adding…" then "✓ Added"), ignores taps while
  one is on its way (`S.pSend`/`pPost`, gives up waiting after 30 s), and hides just-added extras for 2 min unless
  today's panel doesn't have them. Approve works the same way (already idempotent in `panel_approve`).
- **Games already under way (Pete's decision, replaces the old "never buys or approves a game that has started"):**
  the panel picks on the chance of a profit, not on whether a game has started. Settings › Money › **Include games
  already under way** (`panel_live`, shared setting, **on** by default; `live_panel_on()` reads the shared settings
  file) lets `panel_collect` add started games via `panel_live_games`. A game under way **never uses its pre-game
  fair price**: it gets a fresh live sportsbook line (odds-service line read after the start, ≤ `LIVE_LINE_AGE` 180 s:
  `line_live`/`line_at` from `attach_fair`) or else the **live model** (`live_model_chance`: points sports = normal
  margin, hockey/soccer = Poisson goals, on the closing line from `closes` as the prior, ESPN's win chance (football, NBA and college basketball, where the feed has it)
  averaged in), calibrated per league by its own record of live chances (`live_fairs` table, `calib_fair(...,
  table="live_fairs")`, resolved in `resolve_closes`). Eligible only with a **fresh score** (`score_age` ≤
  `LIVE_SCORE_AGE` 120 s; missing/stale = out), the game **in play** (never finished), Kalshi bid/ask gap ≤ 6¢, not
  nearly decided (≥ 95%), and Kalshi's mid within 8 points of the live chance (a wider gap is treated as something the
  score doesn't show, not a bargain). **EuroLeague, UFC and tennis stay out once started** (only Kalshi's display-only
  live data, no clock); spreads/totals and sell-early favorites stay pre-game only. Live candidates carry `live`,
  `kick_pre` and per-leg `live`/`pre`; `_start_ok` replaces the old start-time checks in `build_panel`,
  `panel_approve`, `panel_add`, `panel_exec`, `prune_drafts` and `_replacement` (pre-game-priced bets still need
  20 min/5 min before the start). Live prices older than `LIVE_POOL_AGE` (6 min) are never offered or bought; sports
  with a live-priced game are re-checked every 2.5 min (`LIVE_NOW` in `sports_near`). Buying: bought straight away;
  `_buy_panel_bet` re-prices every live leg on a fresh score (`live_recheck`) and still rechecks Kalshi's price; any
  refusal before an order (stale score, finished game, price moved, Kalshi won't price the combo: `get_offer` errors
  are caught) is **skipped**, never "check"; rule 8 unchanged. Pause still wins; the switch turned off after approval
  skips live bets. Same cut-offs, sizing and per-league learning; CLV isn't counted for live buys (the closing price
  predates them); Results › What's working › Bet types shows **Bought during the game, by league** (`analytics()["live"]`).
- **Profit-audit quick wins (#142, `t_profit.py`; every check failed on the code before):**
  - **Stale sharp lines (leak 4):** every line carries when it was read (`at`, free lines too). A pre-game line read
    more than `PRE_LINE_AGE` (45 min: it missed the Mac's 40-minute near-game refresh) ago, or at an unknown time, for
    a game starting within `PRE_LINE_NEAR` (4 h) is
    stale (`line_stale`): `merge_books` then prefers a fresh free line for that team, and `panel_collect` drops what is
    still stale (`drop_stale_lines`: src None, Kalshi's own chance; no game-winner single, combo or closing price uses
    it; spreads/totals come from ESPN's own lines, not checked here). The near-game refresh also counts the sharp
    lines' own start times (`soonest`), so leagues without free lines (tennis, UFC, EuroLeague, AHL) get it. The
    Mac's `HubOdds.get` drops the old sharp snapshot when the odds service answers empty and retries after the near
    TTL (never on every call).
  - **Green Buy and buy ideas (leak 3):** `green_bar` = max(your cut-off setting, the league's `combo_cutoff`) decides
    the green Buy for every combo but the panel's own (`get_offer` returns `bar`; the quote line names it);
    `notify_bar` = max(that, 100% of `calib_fair`-corrected fair) gates the Mac's buy-idea and better-price alerts in
    `shadow_pass`. Settings › Money › **Stricter green Buy** (`idea_bar_strict`, shared, on). The panel's 95% start is
    unchanged (#137 stage 2 decides it).
  - **Close learning (leak 6):** `record_closes` also stores Kalshi's mid (`close_mids` table; ask kept in `closes.price`
    for history; no mid when the gap is over 10¢). `adjust_cutoffs` and CLV read `close_prices(..., mid=True)`;
    re-quotes of the same set of games count once (`_by_games`); the rule is symmetric: raise when combos just over
    the bar were worth under 97% of cost, lower when the ones just under were worth over 103% (`CUT_BAND`; bigger
    step at ±15%, `CUT_BIG`).
  - **News guard (leak 5):** `_qualifies` (pool, `_fresh`, swaps) and `_buy_panel_bet` skip a pick priced
    `NEWS_GAP` (6 points) or more under its chance while one of its teams has fresh injury news (`news_gap`, the
    `single_pass` rule; an unreadable report never blocks).
  - **Minor:** `single_fee(p, n)` rounds an order's fee up to the cent (the panel's buy recheck and its simulation use
    it); a swapped-in bet is sized for itself, never above the stake it replaces (`_swap_stake`).
  - **Second batch (`t_profit2.py`; every check failed on the code before):**
    - **Combos under fair (leak 1, Pete 2026-11-20 "Keep 95% but only when smart sell is likely to profit"):** with
      Smart Buy on, a combo whose `pct` (share of fair) is under 100% (`SB_UNDER_FAIR`) is skipped unless
      `smart_buy_ok` on its exit simulation (a likely profitable cash-out or a good hold, ≥ `SB_EV_MIN`), at **any**
      dial level, learning leagues included (`_sb_under_fair` in `smart_buy_gate`: panel, longer plays, swaps), and
      again on Kalshi's real quote in `_buy_panel_bet` before any accept (`_sb_quote_under_fair`; a skip drops the RFQ);
      no simulation or an error = skipped (fail closed). Buy ideas (`smart_buy_ideas_gate`): a combo idea under fair
      shows only once the shadow's check of that very quote (`cand` "idea:idea:<id>") says `new` (smart_buy_ok);
      unchecked = "still checking"; the gate erroring still leaves them out. The shadow log records it as a skip. Skip-only:
      stakes, cut-offs and every cap unchanged; Smart Buy off = off. The panel's 95% cut-off itself is unchanged.
      `_size`'s $2 for a non-positive edge is then only reached by such combos (singles/lines qualify with an edge after fees).
    - **Panel P/L from real fills (leak 8, measurement):** `panel_settle` counts a single's contracts really bought
      (`filled`, the order's fee rounded up; `_panel_contracts`), and for real bets takes the profit from Kalshi's own
      record (`_panel_fill_pl`: the `ledger` row, sales and fees included) when that row is this bet's alone (opening
      cost within max($0.10, 3%; combos 9%) of the bet's, `PANEL_FILL_TOL`) as `pl_real` (`pl_src: "fills"`); a row that
      arrives later is picked up on the next pass. `pl`/`result` keep meaning "held to the end" (the replays, tuners,
      knob stepper and calibration compare against that). `panel_pl(c)` (= `pl_real`, else `pl`) feeds `panel_record`
      and `month_profit`'s skim. Paper bets (the $300 gate) are unchanged.
    - **Standing orders (leak 10):** watch mode counts a fill only when the ask trades a cent through the price
      (`MAKER_THROUGH`); orders are priced from `maker_fair` = min(books' chance, `calib_fair`) (only ever lower);
      `maker_summary`'s profit subtracts the resting fee.
    - **`smart_tune` holdout:** each league's settled bets split in two by a hash of their games (`_tune_half`, the
      game part of the ticker, so a game's spreads land with it); the
      step is picked on one half only and must also gain ≥ `SMART_MIN_GAIN` on the other (and on all); each half
      needs ≥ `SMART_HOLD_N` (10) bets or nothing moves. (`_sl_tune`, the stop-loss switch's tuner, is not changed.)
  - Still open in #142: live-football single ideas (leak 7), Build's "more combo ideas" (leak 9; spreads/totals done
    in #117 B), combo fees in the simulation (Kalshi's RFQ fee not
    verified), `_size`'s $2 minimum rounding up a tiny positive edge (#328, #329).
- Sizing: quarter Kelly on a shrunk edge, $2 minimum, ≤ 5% of the base per bet; base grows ≤ 10%/week, drops
  immediately; half of each month's profit is set aside (reminder until Pete says he moved it). A Kalshi balance
  that can't be read is never guessed (#143): `sizing_base` returns None, the draft is marked `base_guess`, and it
  can't be approved or added; approved bets wait (`hold: "balance"`) until the balance reads again.
- Paper panel runs alongside (the $300 gate). The **combo lab** paper-buys up to 3 combos a day in each band
  (80–85, 85–90, 90–95, 95–100, 100+% of fair) from real quotes, $5 each, separate from the gate.

- **The panel's funnel (#341 A).** `panel_collect` keeps `PANEL_FUNNEL[code]` (games not started / under way, no
  outside line, stale lines, priced sides, singles, combos predicted and at the cut-off, spreads/totals priced and short
  of the bar, ESPN days unread, candidates by kind); `choose_panel` adds the bar's rejections by kind, the pool, why each
  qualifying bet wasn't picked (`left`: overlap, line share, budget, full, ranked out) and the floor trim; `build_panel`
  adds `kick`, `held`, old prices, Smart Buy and odds-credit skips. All in `stats["funnel"]`, with `funnel_words` in
  `["why"]`; logged "panel funnel: ..." on change (≤ every 10 min); `combo_funnel.json` keeps the last (`api_panel` →
  `funnel`, under an hour old). Build's pool line and the empty panel card have "Why so few?" (`funnelOpen`). Display
  and log only.
- **Core 2-5 leg combos (#341 D).** `value_combos(..., per_n=2)` returns the old search first, unchanged, then up to 6
  more of each length 2-5 (`extra: True`, each pick in ≤ 2 of a length's extras). `core_combos` keeps the old ones that
  clear their cut-off and adds, for each length short of `CORE["per_n"]` (2), the next ones clearing **the same**
  `combo_cutoff` (`core: True`). `choose_panel` gives a length the panel has under 2 of a tie-break nudge
  (`CORE["nudge"]`, 0.1% of the budget in expected dollars) only while over the day's floor and adding expected dollars.
  Budget, `_size`, every bar, Smart Buy, caps, Pause, rule 8 untouched. Tests: `t_panelpipe.py`, `test_panelpipe_ui.py`.
- **Fresh price for Skipped / Didn't buy cards (#358).** The whole card (at least 44px) is tappable on the approved panel and
  calls the read-only act `panel_reprice` (`A.panel_reprice`): refused while paused; prices only that card's stored bet
  (rule 7); never a market with an unknown order outcome (rule 8; the card says "Check Kalshi"). A combo gets a fresh RFQ
  via `_with_ctx`/`_panel_combo`/`get_offer`, DELETEd at once and never accepted; a single reads Kalshi's book. It uses the
  bar the panel buys by (combo: `combo_cutoff`, then the under-fair rule; single: ask + fee + 2%, or at fair or better for an
  early bet, then the news gap; a bet under way also needs the in-play exit test). The panel is never changed; one price per
  card per 8 s. The card shows "Would buy at this price" / "Still wouldn't buy" / "No fair price right now", the reason and
  "a look only, nothing was bought". Each card says why in plain words (`pNote` maps the Mac's notes). The quote names its
  real bar ("104% of fair on the live chance · at or above your 100% bar"; `green_bar`, sent as `cut`), and says why when the
  bar isn't the reason (`qWhy`). **Never "recommended" without an edge:** `combo_offer` sets `small` ($2) whenever the quote
  isn't green or its expected profit isn't positive ("smallest bet" / "no edge").
  - **Wording batch 2: before fees, a plainer "wouldn't buy" (#290, #304, #307; text and display only, no buy, sell, sizing or
    gate logic).** A combo's "+X% expected" now says "before fees" (the combo entry fee is not counted in it), as do the combo
    screen's "Likely about X% of fair" guess, its "Kalshi will likely pay" line and the stake card's "Expected profit". Once
    "Tap for a fresh price" has answered on a Didn't-buy card (`S.prep[id].pct`), the card's own numbers are dimmed (opacity .75, `.pitem .pn.stl`) and say
    "earlier guess: pays about N% of fair", so one card no longer shows 106% and 99% side by side; on a combo screen with a
    fresh Kalshi quote the older "Likely" / "will likely pay" guess is hidden (`pStale` in `build.js`). A fresh-price reply for a skipped in-play bet is capitalised and ends in one period (`_cap1` in `panel_reprice`). The Overlap "Add anyway" slide (`flipSnap`/`flipPlay`) compares positions plus scroll, so a scroll during the refresh does not move the cards (#446). The **"Still wouldn't
    buy"** reason (`_sb_under_words`, `SB_UNDER_FAIR_WHY`) reads "Kalshi's price is about 1% under what we think it's worth, so
    on average you'd lose about 2¢ per $2 if you held it to the end. Selling early could still make a profit, but not often
    enough to make up for that, so it is left out." The doubled "99% of fair, but Kalshi pays 99%" is gone: the gap is rounded
    once (`_gap_words`) and a share just under 100% reads "a little under"; Smart sell is no longer named as the decider and
    both exits (sell early, hold) stay in the sentence. Skipped: #313 (shows live money settings), #283 and #261 (card
    restructuring, not wording), the rest of #290 (card layout) and #307 items 3 and 4 (the banner already says it keeps
    stricter numbers; the haptics list is not a wording change). Tests: `t_profit2.py` (A8, A8b, A8c), `t_sbgate.py`.
  - **Live combos are priced on the live chance (the 131% screenshot).** `get_offer` used the board's pre-game fair while a
    pick's game was under way, which fed the %, `stake_for`, `store_quote` (the predictor) and the take-profit price. Now each
    started pick goes through `combo_live_fair` (`live_side_fair` on a fresh score and the panel's live guards: two-sided book
    within `LIVE_SPREAD`, not nearly decided, Kalshi's mid within `LIVE_DISAGREE`). No live chance = no fair price: no %,
    nothing stored, never green, $2 sizing. **Loosening (Pete: "I'm okay with accepting recommendations on live games as long
    as they are good recommendations"):** a Build or idea combo under way may be green when every live guard passes, it
    clears `green_bar` on the live chance and passes `inplay_exit_ok` (before #358 never green, #255/#341). The panel's own
    combos are re-priced by `live_recheck` before a buy, as before.
  - **Big-edge audit.** A quote over `COMBO_SUSPECT` (130% of fair, a guess: the dev Mac has no quote history) is held back
    everywhere `get_offer` prices (never green, never a panel buy, logged; stricter only). Known, not changed: `ev` uses the
    uncalibrated fair while `notify_bar` uses `calib_fair` (display only, #361); the Kalshi-mid fallback fair is circular
    (labelled "Kalshi's price"); stale pre-game lines are already dropped by `drop_stale_lines`.
  - Tests: `t_combo_live_fair.py`, `t_panel_reprice.py` (read only: pause, rules 7 and 8, RFQ dropped, panel and CTX
    unchanged), `test_reprice_ui.py` (390px). `t_inplay_exit.py`'s offer case stubs the book and expects "no fair price".
