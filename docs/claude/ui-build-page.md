# Product notes: Build page

_Moved verbatim from `CLAUDE.md` (the product section). The Build page. Index: `CLAUDE.md`._

### Build page
- Panel on top, sport chips (All = mix board), then **⭐ Best bets today**, "Build your own": the games board (live score,
  period, clock for games under way), more combo ideas — each section folds separately (remembered). The old all-strikes
  "Spreads & totals" board is gone (Pete, #63: only recommendations).
- **Best bets today (issue #63, recommend-only, display only).** `best_bets_feed` (engine; called by the web app's
  `api_build`, answer key `best`) ranks single games (`single_candidates`), spreads/totals (the **already vetted** `line_recommend` rows, issue
  #117: learned bar, CLV block, fillable stake, exit route; listed with their own fillable stake and expected dollars, never
  re-priced or loosened; the feed adds only the injury-news guard and the held-combo exposure trim, which can only shrink or
  drop a row; they show even when the balance can't be read for sizing singles/combos, since their stake comes from what fills)
  and value combos (predicted share of fair ≥ 100% and the cut-off) in **one list by expected dollars**:
  each must have an edge at a fair price after fees **and** a likely route to profit, i.e. `smart_buy_ok(simulate_exit)`
  (same exit policy as Smart Sell: a good chance to cash out at +10%, or a hold with `SB_WIN_MIN` win chance and
  `SB_EV_MIN` dollars). Expected dollars = the simulator's `ev` on $5 scaled to the suggested stake (`_size`, quarter
  Kelly, never above it after the exposure cut `exposure_factor`). Rows show type, league, game, pick, Kalshi vs fair,
  edge, stake, expected dollars, the route in plain words, and a real exposure warning ("Kites is already in 7 of your 9
  open combos"). **Fails closed:** an unreadable balance (no stake), a bet the simulator can't model, a pre-game sportsbook
  line too old for how soon the game starts (`line_stale`), or any error = not listed; empty = "Nothing clears your bar right
  now" plus how many were checked. Games already under way and sell-early favorites are not in it. At most `BEST_MAX` (6)
  rows, `BEST_LOOK` (30) simulated per build (memoised 5 min). Nothing is bought from the feed: a single/line's button is
  "Buy straight" (the guarded sheet: fresh quote, cap, Pause, rule 8); a combo's is "Price it" (scrolls to its own card and
  asks for the price there). It is not behind a switch (it only recommends; the Smart Buy switch does not hide it). Type
  chips filter it (`cw_bftype`). Code: `watcher/spa/build.js` (`bestFeed`, `bfRow`). Tests: `t_bestbets.py`,
  `test_bestbets.py`. Still to do (ROADMAP): confidence per league and type, realized return per type, a detail page.
- **Best bets: cash-out time in plain words and just-bought markets (#415, #414).** `exitWhen(mins)` (`build_sections.js`) words
  the likely cash-out time from now: "about 41 min in" up to 90 min, then "in about 5 h" up to 2 days, then "in about 3 days".
  The 73% itself is not changed (the simulator's `p_exit`, which includes pre-game drift, ranks the card). `held_markets()`
  (single markets held on the account, bought in the last 10 minutes via `RECENT_BUYS`, or carrying an unclear-order block) is
  read by `build_page` to drop, from the page only, a held market (either side) from Best bets, the Single games card and the
  spreads/totals list. `buy_single` only records the ticker in `RECENT_BUYS` (a dict write); nothing about whether or how it
  buys changed, and the panel and auto paths do not read the list. Tests: `t_bestbets.py` (`held_markets`), `test_bestbets.py`
  (`exitWhen`).
- **The date range lives on Build (#248) and the combo slip sits with the games board (#249), placement only.** The
  per-league dates combos and the board are built over (`next_day` today/tomorrow for daily leagues and the Mix's "same
  day"; `thursday`/`saturday`/`monday` for slate-week leagues, Sunday always in; `mix_window`, `MIX_WINDOWS`) moved from
  Settings › Games & picks (now one pointer row with Open Build) to a compact card at the top of Build under the league
  chips (`dayRange(d)` in `watcher/spa/build_sections.js`). Same keys and per-league values (not in `SHARED_KEYS`), saved
  through `/app/api/settings` with the league (`api_settings`, `send_synced`), read by the Mac's `by_day`/`day_on` as
  before. `setDays(vals)` ticks, shows the choice at once, saves, reloads Build, drops picks and any quote from the old
  board (a combo is only priced from what is on screen), and on a refused save puts the old choice back ("Nothing was
  changed"). Up to 1360px (`narrowBuild()`) the "Your combo" slip renders right under the games board, before "More combo
  ideas" (`.slip.inl`); wider it stays in the sticky side column. Exactly one slip is ever in the page; crossing the line
  re-renders and keeps the picks (`S.slip`). The floating slip bar, quote/Buy phases, the Buy straight sheet and the flip-leg
  animation are untouched. Tests: `test_buildlayout.py` (plus `test_days.py`, `test_singlebuy_ui.py`, `test_motion.py`).
- Get price → green "Buy" when it clears the cut-off, yellow "Buy anyway" when it doesn't.
- **Over the cap (issue #71):** the Buy/Get price answer (`cap_msg`) says what the spending would reach, how much room
  is left, and the setting to change ("Settings > Money > Weekly cap/Daily cap/Mix cap for <league>"; Pete renamed
  "Weekend cap" to **Weekly cap** on #71). Its window word (`cap_window`) matches what `week_spend` counts:
  "today"/"tomorrow" for daily leagues, "this week (Tue to Mon)" for the slate-week leagues (football, soccer, UFC;
  never "this weekend"), "on games still to play" for the Mix. The rule, the windows and the cap amount are unchanged.
- **Caps fail closed (issue #136).** Every cap check reads spend through `cap_bets` (a fresh Kalshi account read, or
  after a failed one the last good read only while ≤ `CAP_READ_AGE` = 120 s old; else `CapUnknown`). `week_spend` raises
  instead of counting $0; Get price / Buy / Live ideas / the phone's batch refuse with "Couldn't check your weekly cap
  right now, try again in a minute"; killer deals skip; standing orders post nothing new that pass (logged once per
  10 min). `week_spend_shown` is the display-only copy (Build's "spent"). The daily panel's buys are limited by its own
  daily panel budget (`panel_budget`, from the history database) and never read Kalshi spend, so they are unchanged.
  **Single bets use their own league's cap** (`single_cap_block` → `manual_cap`: the market's league from its ticker,
  that league's budget and slate, its combos + manual singles), never the loaded league's or the Mix's: Buy straight
  and Live's single-game buy ideas (`api_act` "idea" quote and "singlebuy" by idea → `idea_single_buy`, which also
  checks Pause, trading access and the unknown-outcome block, allows one order per idea and per market per 2 min
  (`IDEA_TAP_SECS`, marked before the order, freed again when Kalshi clearly bought nothing), sends a sub-cent price rounded down, notes the buy in `manual_buys`, and marks an unclear
  answer "check"). Mix combos keep the Mix cap. `manual_spend` fails closed too (no history database = its own words,
  `NO_HISTORY_MSG`; a failed read = `CapUnknown`, never $0; manual-buy reads and writes use `store_x_strict`/`store_rows_strict`, which raise
  where `store_x` swallows; with no ticker it counts the loaded league's own window, today for daily leagues).
  `_manual_note` never loses a filled buy: tried twice, then kept in memory (`MANUAL_MEM`, still counted by the cap until
  the app restarts), logged "MANUAL BUY NOT SAVED" and pushed to Pete once (`MANUAL_ALERT`, set by the web app). A
  market's kind (win/spread/total) comes from its ticker; a side's `kind` only fills in when the ticker can't tell. The window words say "Tue to Mon" because `sunday_of` puts a Tuesday
  game in the coming Sunday's week (Pete's #71 note said Wed to Mon; the counting itself was not changed).
- **Buy straight (manual single buys, issue #113; Pete's tap only, no automatic buying).** With one team picked the slip
  has a **Single bet / Combo** switch (`slipMode`; Single bet keeps one pick and its button is "Buy straight"); the slip
  card offers "Buy <team> straight" too; spreads & totals rows, Best bets and the Single games card open the same sheet;
  the game page pins one big button per team ("Colts · 24% · 3.96x" = Kalshi's ask and $1's return after the fee;
  `api_game` → `buy` from `event_sides`, display only). The **buy sheet** (`sbOpen`/`sbQuote`/`sbBuy`, a `modal()`)
  shows Kalshi's ask now, our fair chance and the edge, presets $3/$5/$10/custom (`SINGLE_PRESETS`) plus the suggested
  stake, contracts, payout, room under the cap, warnings and a 20 s draining bar; green Buy or yellow Buy anyway; stakes
  over `SINGLE_ARM` ($25) need a second tap; at most `SINGLE_MAX` ($100). Engine: `single_buy_quote(x, stake, paused)`
  reads the book fresh (`book_depth(max_age=0)`), checks the market is open (`market_open`), prices fair as the panel does
  (sportsbooks via `calib_fair`; a game under way **only** via `live_side_fair`, else "no live fair price"; spreads/totals
  under way have none), sizes with `_size` (quarter Kelly, shrunk edge, $2 minimum), warns (thin > 6¢ gap, little for
  sale, live, nearly decided, live price far from the live chance, above fair, no fair price) and blocks (Pause, the
  unknown-outcome block, under one contract, account unreadable, over the cap: `week_spend` (Kalshi's combo record, which
  never sees singles) **plus** `manual_spend` (that league's manual singles in the same window; an unclear one included;
  table `manual_buys`), against the cap of **the market's own league** (from its ticker, never the one Build has loaded
  or the Mix), via `single_cap_block` → `manual_cap`/`manual_cap_msg` (issues #133, #136); the cap check, the order and
  its note run under one lock, `_SQ["buy"]`). The board's fair price
  is used only while under 12 min old (`SINGLE_FAIR_AGE`, `fair_at`; no read time = stale); spreads/totals need the board's 4¢ `LINE_MIN_EDGE` for a green Buy and size
  on a 30%-shrunk model edge; a finished game (`_game_over`) gets no quote; a start time it can't tell = a warning, yellow. It keeps a
  quote id (16 hex) for 20 s (`_SQ`). `single_buy(qid, ticker, anyway, paused)` checks the quote is the one on screen,
  unused, fresh, not blocked and (unless Buy anyway) clear; marks it used **before** sending (one order per quote, ever);
  re-reads the book and refuses a higher ask; rechecks a live game isn't over (market status and the score feed), the block and the cap; then
  `buy_single(..., coid="cw-sb-<qid>", exact=True)`: one IOC limit at the quoted ask (sub-cent asks sent as dollars,
  rounded down). An unclear answer = "check", the market blocked 2 h (`_mark_unsure`), never resent; a refusal is plain
  words and a fresh price may be asked. Bought markets are marked the app's (`app_bets.how = 'manual'`), so they show on
  Live under Single bets & spreads with smart sell on by default. Web app actions: `singlequote`, `singlebuy` with `q`
  (Pause read fresh from `watcher.json` each time: `paused_now`); `single_side` finds the side on the board on screen
  or a saved board (`SNAP`), read only, never rebuilding or switching it. The sheet's answer always shows (a sheet, else a
  toast), and Cancel from a game page goes back to it. Tests: `t_singlebuy.py`, `test_singlebuy_ui.py`.
- **Your own bet amount (issue #145; Pete's tap only, no new automatic buying).** Combo cards, the slip, Live Buy ideas
  (singles and combos) and panel bets before Approve/Add get an amount row (`watcher/spa/stake.js`, `stakeCtl`): the
  recommended size first ("Recommended $X"), presets $2/$5/$10/$20, a "Last $X" chip (the last amount chosen, kept on
  this phone only, `cw_stk_last`; the default stays the recommended size), -/+ by $1 and a typed amount, the expected
  profit in dollars, "N× the recommended size: more risk for the same edge" at 1.5×+, and the cap room. A changed amount
  drops the old price: singles re-price at once, combos show "Get price · $X". **The Mac checks every amount**
  (`own_stake`: a real finite number, $1-$100 (`OWN_MIN`/`OWN_MAX`), rounded down to the cent; bad = refused with
  words, never clamped): the combo quote and Live idea quote (`combo_offer` in the web app: `get_offer` at that amount,
  plus `rec`, `ev`, `room`, `max`), Buy straight (`single_buy_quote` now refuses a bad amount instead of clamping), and
  the panel (`own_panel_stakes`: $2 to the panel budget; `panel_approve(..., stakes)` refuses when the bets riding would
  pass the budget; `panel_add(..., stakes)` counts them in the same room; the item keeps `rec_stake` and `own`; the card's
  stats are re-simulated; `panel_whatif` (read-only, no app lock) updates the ring while he edits). A Live single
  idea's Buy (`singlebuy` by id) must match the size and price the Mac quoted in the last 25 s (`IDEA_Q`), else nothing is
  sent. Combo buys still accept exactly the cached offer (rule 7/8 unchanged); caps, Pause and the unknown-outcome
  block are unchanged. Tests: `t_ownstake.py`, `test_ownstake_ui.py`.
- **Combo idea card buttons (issue #65):** the button row (`.brow`, primary `.pri` + secondary `.sec`) wraps, and long
  labels wrap instead of widening the button, so "Not this one" never leaves the card (360–430 pt). A card with a price
  asked for (`S.qpend`), a live quote or a buy under way (`S.bpend`) has a phase (`data-ph`, `ccPhase`): `renderBuild`
  puts the same DOM node back across any redraw (refresh, rebuild, load), so the button is never replaced, flickers or
  loses a tap; the countdown ("Ns left", `qTick`) only edits its number in place, and the card is redrawn once when the
  quote runs out. "Not this one" is off while a price or buy is in flight. `test_buildbuttons.py` covers it.
- **Flipping a leg on a combo idea (issue #104, display only; `flip`/`swap` acts, quotes and buys unchanged).** Tapping a
  leg row (`flipLeg`) drops any fetched Kalshi quote on that card **at once** (Buy can't be tapped on a price for other
  legs; `buy()` and `quote()` also return early in the phase) and puts the card in phase `flip` (`S.fpend[i]` is the
  flip's own token object, kept across redraws like `ask`/`buy`): the row folds, the numbers that depend on the flip
  (`.dep`: fair payout, chance, estimate line and the previous "Good flip" note) shimmer, Get price is a disabled
  "Updating…" (`data-stale`), Not this one is off, a second tap does nothing. The quote line's space is kept (`.qgap`,
  covering the quote line **and** the amount row `stakeCtl`, which hides while a flip is on its way: the distance from
  the first of `.qline`/`.stk` to the buttons minus the card's 10 px row gap) and the note box and button widths are
  fixed, so nothing jumps. After at least `FLIP_MIN` (220 ms) the answer is applied **only if** this flip still owns
  the card (token), the league (`S.lg`) is the same and the card still has the tapped legs (`ccSig`); otherwise it is
  dropped and the card just redraws. Applied: the new row turns in, numbers roll, the note slides in. Failed: a short
  shake on the row, an inline "Couldn't flip" note and a toast. One page-level polite announcer (`#flipsay`,
  `flipSay`) says "Updating…" then the verdict. Reduced motion = a crossfade. No `hap()` in the flip (the global tap
  tick only; iOS ignores later ones). Leg rows are keyboard buttons (44 px, focus ring). Test: `test_flipleg.py`.
- **Every panel card names its game** (GitHub #61): a league tag in the header, and a line "Flyers at Bruins" (spreads/totals) or "Flyers vs Bruins" (singles, sell-early, each leg of a combo; pick first), from `stamp_games`/`_cand` (`game`, `vs`, `league`; no lookups); notifications and the recap use `bet_text`. The buy chip says "buys when you approve" until approved, then the buy state.
  Combo-idea legs, the slip, the board and the Bought sheet use `legRow` (sport icon, pick, "vs opponent · league · time", chance; tap a combo idea row to flip it).

- **Long shots (#341).** Replace "More combo ideas" at the top of Build's combo area (the random `build_combos` ideas
  stay under a "🎲 Surprise me" fold). `longshot_build` runs **off the app lock** (`longshots_kick`/`longshots_work`, a
  thread per sport, ≤ every 15 min `LS_EVERY`) and returns ≤ 3 (`LONGSHOT["per_day"]`) by expected dollars. Legs
  (`longshot_pool`/`longshot_leg_fair`): one team per game, **pregame only** (20+ min before a known start), 65-80%;
  the chance is Kalshi's mid (`_mkt_side_mid`; no bid or gap > 10¢ = out) moved toward `calib_fair` only by the earned
  `mkt_weight` (0 until earned), never by disagreeing free lines (> 3 points) or stale lines. Combos
  (`longshot_combos`): 6-8 legs from the 12 best picks, joint chance ≥ 7%, any two sharing ≤ half their picks. Fail
  closed: Pause (`paused_now`), no trading/the Pi, `hold_refusal` strict, `rfq_unsure`, a combo with a live quote on
  Pete's screen (never re-quoted under him); asks multiplying to over chance/0.9 aren't quoted (`pre_ratio`). Kalshi's
  makers quote it via `carry_quote` (withdrawn at once, never accepted). **Pete's hold-to-win test** (`longshot_hold`,
  not `smart_buy_ok`): whole contracts in the stake, fee rounded up, ≥ 7% to hit, payout ≥ fair after the fee
  (`min_pct` 1.0), expected dollars > 0 held to the end; stake quarter Kelly on `_manual_base`, ≤ $5, under $1 = not
  shown; `get_offer`'s green Buy for a long shot runs the same test. The fee is unverified for RFQ trades:
  `longshot_fee` charges the standard taker fee (`FEE_RATE` 0.07, per order, rounded up, never zero;
  `LONGSHOT["fee_rate"]` once confirmed). Logged in `longshot_log`. Card (`watcher/spa/longshots.js`): hit %, expected
  dollars after the fee, stake, payout, picks. **Get price** = act `longshot` (server matches id and shown picks,
  refuses while paused, re-prices each pick fresh, kind `longshot`, `get_offer` at its stake); **Buy** = the usual act
  `buy` → `accept_offer` (caps, Pause, rule 8), which now refuses an offer for other picks than shown (rule 7, every
  combo Buy). An unknown outcome leaves "Check Kalshi" on the card. Nothing buys by itself. Tests: `t_longshots.py`,
  `test_longshots_ui.py`.
- **Scope of the legs check (release 507 review):** the check below (#203, extended in #445) covers only the web app's Buy
  (`combo_watcher.py` ~4076, `expect_legs=shown`). Older callers of `accept_offer(i)` without `expect_legs` skip it: the planner's
  own terminal flows (~14000, ~18673), the panel's own buy (~22204) and `combo_watcher.py` ~2433. They buy only on Pete's tap or an
  approved panel, so this is a documented gap, not a change.
- **Combo Buy re-checks the page's legs (#203, rule 7; guard only: nothing new is bought and no price, size or cap
  changes).** The web app's Buy sends the legs it shows (it already did, since #347). The Mac now checks them in
  `accept_offer(i, expect_legs=...)` (`buy_legs_refusal`): they must equal BOTH the stored offer's legs and the combo now on
  that card (`CTX["combos"][i-1]`), compared as sets of tickers, exactly as `quote` checks the card. Any mismatch sends
  nothing, keeps the offer, prints `buy combo N: refused before the accept (reason); page=... offer=... card=...`, and
  answers "That price was for a different combo, or this page is out of date. Reload the page..." (`legs_mismatch`), so a
  combo-changing path that forgets to pop its offer can no longer buy legs other than the ones on screen. **Pages that send
  no legs:** the idea Buy used to send none, and a stale tab may too. They are NOT refused for missing legs (that would have
  blocked every multi-game idea Buy) but are held to offer = card, so a combo that changed under its offer is still refused.
  The idea price (`a: "idea"`) now returns the combo's `legs`; `ideas.js` keeps them (`S.ideaq[id].legs`) and sends them with
  Buy, so idea Buys are checked against the page's own legs too. The panel, killer and other callers of `accept_offer` pass
  no `expect_legs` and are unchanged. Tests: `t_buy_legs_203.py` (engine) and `test_buy_legs_203.py` (real `/app/api/act`:
  idea Buy with and without legs, other legs, flip without popping the offer, Build card, long shot).
- **Overlap re-grey after Add anyway, overlap log, own request kept (#366, #367, #350).** **#366, never looser:** "Add
  anyway" now carries the game's exposure at the tap (`KEY~n~risk`; `overlap.js` `S.ovAllow` is a Map). `overlap_allow`
  returns a set subclass with the exposure; `overlap_games` greys the game again when more bets (`n`) or more dollars at risk
  than at the tap are riding. Exposure that fell never greys by itself. An older page that sends a plain key is let through
  as before. Malformed or negative values are dropped; duplicates keep the stricter one. **#367, measurement:**
  `overlap_log(kind, game, n, risk, why)` writes greyed games ("grey", once per 30 minutes per game and exposure) and Add
  anyway taps ("add") to the `overlap_log` table; it never raises and never changes the answer. **#350:** `carry_quote` no
  longer withdraws Pete's own open "Get price" request on the same combo: if any request is open (or the list cannot be read)
  it makes no quote instead of calling `clear_my_rfqs`. Tests: `t_guards2.py`.
- **iPhone tap, scroll and layout polish (#274, #273, #272, #178, #186; Build, Results, Live toasts and sheets).** Build date
  card: the "Sunday is always in" note is plain text (no tappable-looking span), the day and week chips are 44px high
  targets, and a refused date change shows an inline `.derr` alert inside the card (from `S.dayErr`) instead of a toast that
  vanished. While the board reloads after a change, the card is kept on screen (`S.dayHold`, rendered by the skeleton branch
  of `build.js`) so it no longer jumps. When a date change clears picks, `setDays` toasts "Picks cleared for the new dates."
  (#274, #273). Toasts: `toast()` drops its tap action while a sheet (`#modal.on`) is open, and `app.css` blocks pointer
  events and the chevron behind the sheet, so a toast can no longer be tapped through a sheet (#272). Idea dismiss/undo: the
  delayed save sleep is cancellable (`job.wake`), so Undo brings the idea back immediately with a "Bringing it back..." toast
  and no server round trip when nothing was saved yet (#178). Results: the Smart Buy "Bigger stakes" line is a collapsible
  `<details class="sbmore">`; the Stopped column uses plain-English `BUCKET_WORDS`, and the engine mirrors that with
  `LINE_BUCKET_WORDS` / `line_bucket_words` in the `line_clv_block` message. Best Bets line cards show "avg N¢" when the
  average fill differs from the quoted price; `line_fill` now returns `avg` and `best_bets_feed` passes it through (display
  only, no pricing or stake change) (#186). Already done on develop and not rebuilt: #281, #151, #218. #205 already works at
  normal row height (rows taller than 64px skip the see-through switch). #196's switch no longer exists. #206 needs a
  real-phone look and a design decision. Tests: `t_tap_polish.py` (engine), `test_tap_polish.py` (page),
  `test_buildlayout.py` (extended).
- **Release 507 review follow-ups (display and wording only; #508, #509).** The sale rules from the review (95%-of-cost profit
  floor, fee-only loss as a stop-loss, 97% guard kept on guarded stop-loss back-outs) are described under Selling. Screens: the
  Settings text is plain English (the guards line names the league, 95% of cost, the ~$800/day smart-sell-more limit, paused
  until a date); stake and slip notes say "before fees"; the Results "more" row (`.sbmore summary`) is a block with a 44px
  minimum so the arrow sits right after the label; the Learned guards switch shows off and disabled with "Off for now: turn on
  ... first." when Auto cash-out or self-tuning is off (`tgl` takes an optional `why`); the Ideas card's "Expected profit" sits on
  its own line at the left (`.stkev` full width); the chart's pre-game note is only "The win-chance line fills in once play
  begins." (the banner above already says the kickoff time; kickoff wording stays out because the app is multi-sport).
  `combo_sell_fee` is a Mac-file-only key (`t_newkeys.py` documents it); `t_neverloss.py` marks its stub. Tests:
  `t_flexcostfloor.py`, `t_flexsell.py`, `t_combofee.py`, `t_losscutclock.py`, `test_chartstart_ui.py`, `test_learnedguards_ui.py`.

**Release 142: Winner vs total independence, and never both sides of one market (money-h).**

Pete's rule: a bet on a game's WINNER must not hide or block a TOTAL-points buy on the same game, and a spread and a
total never block each other. A winner and a spread are nearly the same bet, so they keep hiding each other. The same
market is never bought twice by the panel, and the other side of the same market is never bought.

**Families** (`bet_family`): a winner and a spread are one family ("side"), a total is its own. A straight bet is held
by (game, family) (`_fams_of`, `_busy_of`, `_busy_hit`); a combo still holds its whole game (open question).

**What changed (each only ever frees a total/spread, never a same-market repeat):**
- `choose_panel`: "one straight bet per game" is now one per game and family (a winner and a total can both be picked).
  `per_game` (2 bets a game) and `line_share` are untouched.
- `_extras_filter`, `panel_add`, `panel_pass` (extras), `_replacement`, `build_panel`: a live panel straight bet hides
  only its own family on the game. A held combo, or a candidate combo, behaves as before.
- Pete's own account: `note_held` now also saves `fams` (his single bets by game and family) and `combo_events`;
  `account_held()` gives `build_panel` what to leave out. An older file without them, or a stale one, behaves as before.

**New guard (stricter only): `opposite_side_refusal`**, called first in `buy_single`, so every single buy goes through it
(panel auto-buy, Buy ideas, killer single, Pete's own Buy tap). It refuses when the account holds, has a waiting buy
order on, has an order with no clear answer on (`order_blocks`), or just bought (`RECENT_BUYS`) the opposite side of the
same market on the same game: the other team to win or cover, NO on the same ticker, under against over. It reads
positions and waiting orders fresh (`_positions_strict`, `GET /portfolio/orders`) and fails closed ("Couldn't check your
open bets on this game, so nothing was bought"). It reuses `overlap_key`, `_expo_stance` and `_expo_opposed`. A winner
never blocks a total. The same side again is not touched. Hedges and combos never come through it.

**Not changed (questions for Pete):** the overlap guard and its Add anyway, `killer_overlap`/`killer_exposure` and the
per-game exposure caps count every bet on a game together (a winner counts toward the 2-bet line); combos that contain
a winner leg; combos whose legs contradict a held single; buying the same side twice (nothing stops it but the 120 s
repeat on idea buys).

Tests: `t_money_h.py` (fails on the old code).

**Round 2 (Pete):**
- A combo with a leg that goes against a single he holds (holds Chicago to win, combo has Detroit to win) is hidden from
  idea lists, the panel pool/extras/replacements and Best bets (`hide_contradicting`, one read per list, fails closed,
  reused 10 s), and refused on every buy path (`accept_offer`, the panel's combo buy before any quote:
  `combo_contradiction`, fresh read, fails closed, names the teams). Same-side legs and totals beside a winner stay.
- Standing orders (`maker_mode` on): `_maker_post` now runs `opposite_side_refusal` (fails closed).
- A panel bet refused with "couldn't check your open bets" goes back to scheduled (hold `bets`), not failed.
- The waiting-orders read pages through (`ORDER_PAGES_MAX`) and fails closed if pages never end.

**Release 142: Polish batch B: stable Buy button width, one log-access description in CLAUDE.md (display and docs only).**

- **#456:** on a Buy idea, the Buy button keeps the same minimum width when "Buy · 12s" turns into "Buying…", so the buttons
  beside it no longer shift (CSS only, `smallwins.css`). Nothing about when or whether a buy happens changed.
- **#544:** `CLAUDE.md` hard rule 9 no longer repeats the log-access details. It keeps the rule (the dev Mac never gets the
  Kalshi key, `~/combowatch`, a copy of the history DB file or any `combo_*.json` file; read-only, credential-scrubbed log and
  SELECT access only; not a money path) and points at `docs/LOG_ACCESS.md` and the "Reading production logs from the dev Mac"
  bullet. The meaning of the rule is unchanged (reviewer: please check). This PR edits `CLAUDE.md` on purpose, because the issue is about that file.
- **Already done on develop, no change here:** #528 (`SQLITE_LIMIT_COLUMN` is set in `combo_watcher.py`), #378 (log-access sheet
  uses `modal()`), #435 (`pReprice` restores focus and announces via `#repLive`), #438 (comebacks panel slides closed, `cbTog`),
  #439 (Add anyway shows a spinner and "Showing…", `ovAdd`).


#### Rank on your own record: Best bets and the flip verdict (issues #243, #204; #265 held)

**Section:** Build page (Best bets), Fair prices and data, Selling (self-tuning). Display and ranking only: nothing here buys or sells, and no live cut or guard changes.

- **#243 Best bets rank on the calibrated chance.** `best_bets_feed` used to pick the top `BEST_LOOK` (30) candidates by the books' raw
  edge, then size and simulate them on the raw chance. `_best_calibrate(c)` now puts every single and combo on the chance
  corrected by your own record (`calib_fair` per leg, as the panel and the sheet's "on your record" profit do) before that
  cut: the legs' `fair`, `chance`, the ranking return (`ret`), the stake (`_size`) and the exit simulation all read it. A
  combo's return is `pct x corrected chance / books' chance - 1`. A candidate with no edge left on your record, or under the single bar
  (`SINGLE_MIN_EDGE` 2.5c after fee and 4%, as in `single_candidates`), is dropped (never simulated, still counted in `looked`). The books' chance stays on each row as `chance_book`. An empty record or a
  leg `calib_fair` cannot correct changes nothing. Spreads and totals are untouched (already on `calib_line`). It can only
  reorder or drop a row.
- **#204 The flip verdict is in dollars.** `flip_pick` adds `flip_ev` (stake / combo price x (corrected chance - price - fee),
  fee = the standard taker fee on the combo's price, as Kalshi's combo fee is not verified) before and after, shown as
  "Expected profit at $S, after fees and on your own record: $a -> $b". "Good flip" now also needs expected dollars not to
  fall (more than a cent); a likelier flip whose dollars fall is a Trade-off, or Worse bet when it is not also clearly
  likelier. Without prices the note is as before.
- **#265 shipped in release 144** (see "The loss guards are judged on the decisions that really run" under Selling). Loosening the five loss guards was tighten-only until Pete set `lg265_loosen_ok`; #193 replaced that with an automatic evidence unlock (the marker is now a force-off).
- **Not done / checked:** none of the three was already built. No screenshots: the only visible change is the order of the
  Best bets rows and one added sentence in the flip note (no layout or style change).
- **Tests:** `t_ranke.py` (record flips the ranking and the simulated chance, an edge that exists only on the raw chance is
  dropped, combo return, empty record unchanged, flip dollars and verdict); `t_bestbets.py`,
  the knob tests are unchanged and passing.

#### rank-e-144: Best bets and paper live bar (#243, #287)

Rules kept: fail closed, no new automatic money movement, nothing loosened, switch `live_bar_learn` defaults ON.

##### Done
- **#243 Best bets.** Singles are dropped when the board is older than 12 min (`fair_at`); up to 10 extra candidates by expected dollars are simulated beyond the cut. (Calibrated ranking and #204 were already fixed in #576.)
- **#287 learned in-play green bar:** PAPER ONLY. `live_single_bar` is reported as `live_bar` on the live quote and noted when it would have changed green; it gates nothing.
- "Game not found" badge has a hover explanation (text unchanged).

##### Live numbers that could move
- Best bets: singles vanish when the board is stale; extra candidates are simulated.
- Paper `live_bar` field only; no buy decision changes.

##### Skipped / needs Pete
- #482 totals curve and #286 pregame idea fair: landed on develop meanwhile (dropped from this PR).
- #312: its own PR (#603), needs Pete.
- #204, #243 part 1: already fixed (#576).
- #287 enforcing the learned bar and two-side normalisation: needs Pete.
- #482 items 3 to 7 and changing the badge text.

Tests: `tests/suite/t_rank_e144.py` (new).

#### Leftover small items from the 144 backlog sweep (#246)

Display wording only. The Best bets heading total now uses the app's one signed-money formatter (`smoney`, same as the
rest of the page) instead of a hand-built `+$` string, so big totals read `+$1,200` like every other figure.

Checked and already done on develop, so not touched: #517 (inline handlers moved to `data-*`, report-only CSP, #552),
#214 (#535), #379 (Copy setup command and `--problems`, #575), #414 (`held_markets()`, #419), #569 #570 #571 #573 (#580).

Left out on purpose: #519 (needs Pete's decisions on a hedge marker, caps and a Settings card before any code), and from
#246 the `get_offer` raw exception text (server side, sits on the sell path), the stake-control rounding, the `.sacts`
hint taps and "Rough before 9 AM" (text not found in the code).

Tests: `test_bestbets.py` (heading total).

#### Leftover small items: lost-reply note, cap wording, quick accessibility wins (issues #453, #112, #140)

Display and wording only. Nothing here touches buy, sell or sizing logic, the caps themselves, Pause or smart sell.

- **#453 Lost-reply buy:** when a buy's reply is lost (the phone could not reach the Mac) or comes back unclear, Build
  cards, Long shots and Live buy ideas now leave a sheet that stays until tapped ("Check Live" for a lost reply,
  "Check Kalshi" for an unclear one) instead of a 6 to 9 second toast. If another sheet is already open it falls back
  to a long toast. New `checkLive(msg, title)` in `moments.js`; the three buy paths flag a lost reply with `lost:true`.
  The straight-bet sheet already behaved this way.
- **#112 cap message:** the "over your cap" message now says to raise the cap to the next $10 step (what the Settings
  slider can actually be set to, up to $200), e.g. "at least $60" for a $54 total. `cap_msg` only; the check
  `spent + stake > budget` is unchanged.
- **#140 quick wins:** the toast is a polite live region (`role=status`), buttons, links and fields get a keyboard focus
  ring (`chrome.css`), and the grey "mute" text is a little darker in light mode (`#6f7890`) and lighter in dark mode
  (`#8790a3`) for contrast.

Checked and left to the other branch: nomoney-d-144 only touches the Best bets heading and housekeeping, no overlap.
Left out: #431 (open PR #465, money wording decision), #494 (research outside the repo), #512 (adds new quote pulls
and a recorder; not a small add-on), #63 #64 #69 #72 #78 #148 #187 (large, or need Pete's call on design), the rest of
#140 (hold-to-buy and celebration changes alter the buy tap), and the other #112 items (paper test and hero estimate
sit near the sell path).

Tests: `t_nomoney_f.py` (source checks), `t_capmsg.py` (new $10-step wording).
