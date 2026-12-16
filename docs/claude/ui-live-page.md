# Product notes: Live page

_Moved verbatim from `CLAUDE.md` (the product section). Product notes moved out of the product section: the Live page. Index: `CLAUDE.md`._

## Product notes (moved here from CLAUDE.md)

Log access for the dev Mac (#377; hard rule 9). The watcher hub answers `GET /api/logs?source=console|autosell&since=&limit=`
with a redacted tail of `watcher.log` or `combo_autosell_log.jsonl` plus a status line (versions, uptime, Pause, role, auto
cash-out on/off). Off by default; Settings › This Mac › "Let the dev Mac read logs" (only on the Mac itself, `mac_settings` action
`logaccess` → `log_access_set`) makes a `secrets.token_urlsafe(32)` code shown once and stores only its SHA-256 in `watcher.json`
(`log_access`). Gates in order: on + tailnet only (`log_client_ok`: 100.64/10, fd7a:115c:a1e0::/48, the Mac itself, Tailscale serve
with a user; LAN and Funnel refused) → 404; `LogGate` 30/min per client, 5 wrong codes per client / 30 overall per 10 min → 429;
Bearer only, `hmac.compare_digest` on the hash → 401; bad params → 400; any read or redaction error, or a live secret surviving
(`LogLeak` tripwire) → 503 with an empty body. POST → 405 with `Allow: GET` while on, 404 while off. Caps: 200 lines default, 500
max, 200 KB, last 1.5 MB of a file, 2000 chars a line. Scrubbing is for credentials only (`log_redact`, `log_fields`; control and zero-width characters
stripped first, patterns bounded against huge lines): live secret values (and their URL/JSON forms), PEM blocks (any case), auth
headers, JWTs, the `cw` cookie, credential-named `key=value`/JSON pairs, `user:pass@` and secret query values, long random strings.
Ordinary content (team names, tickers, prices, balances, emails, IPs, hostnames) is kept. It is idempotent and regex-only, and one line that
cannot be scrubbed is withheld on its own (`log_safe`) instead of failing the answer (the old 503 came from `urlsplit` raising on a
malformed URL); `log_tripwire` is the last check. Autosell records keep every field except credential-named ones and carry `picks` (leg names).
`source=db` (`log_db_answer`): `tables=1`, `table=X[&since=]` or `sql=<one SELECT>`; fresh `mode=ro` connection, `query_only`, authorizer
(SELECT/READ only, function allowlist, no `pragma_*`), 5 s deadline, 1000 rows, 1.5 MB, one query at a time (429); credential-named columns
masked, blobs not sent; a bad question is a 400 with a short JSON reason. It never takes a lock and never touches a money path; Pause, the Pi and rule 8 are unaffected. Tests: `t_logs_redact.py`,
`t_logs_failclosed.py`, `t_logs_auth.py`, `t_logs_readonly.py`, `t_logs_caps.py`, `t_logs_allowlist.py`, `t_logs_default_off.py`.


Data window hardening: credential-named columns read as NULL (authorizer), rows read one at a time with a byte budget, 64 KB value limit, sql= refused when SQLite limits are unavailable, no printf/format/replace/char/hex/quote; web-push endpoint URLs, topic and endpoint values are masked. The column mask is best-effort (shape-based).

**Release 147: #316 sell follow-up (item 3); items 4-5 and #382 wording checked.**

- **Item 3 (fixed):** `_cut_guard_ts` (the replay that learns the loss cut, used by `smart_tune` and `sim_exit`) now confirms with
  `sl_confirm_params(tickers)` (the league's live checks / span / gap) when no counts are passed, and its "too few ticks" test
  uses those checks. Before, it used the starting constants. Learned counts can only be as strict as or stricter than the start
  (their minimum is the start), so the replay now cuts the same or less often, never more. A caller that passes `cf`
  (the knob judge) is unchanged.
- **Item 4 (not done):** a tighten-only relay guard would stop Pete's own Allow from reaching the seller (it only gets settings via the relay). It needs a deliberate 'loosened now' signal from his own save; tracked in a new issue.
- **Item 5 (skipped, already fixed):** an automatic sale that is not a loss cut passes `_CASH_CTX.cost_floor` to
  `_accept_with_retries` (profit-taking sales never retry below cost, net of fee); a loss cut keeps 97% of its first offer.
  Pete's own Cash out tap still retries to 97% of the price he confirmed (his decision, left alone).
- **#382 wording (skipped, moot):** the "Never sell at a loss" choice was removed (#479); no label or explainer still offers it,
  and the retry wording (`below_cost`, auto cash-out explainer) already describes the profit/loss-cut rules.
- Unchanged: $300 bankroll, $30 cap, $20 loss limit, Pause, Pi never trades. Nothing here adds spending or sells more.
- Tests: `t_sell_followups316.py` (exact guard times under live counts of 3, 4, 5, a 300 s span, 99).

### Live page
- **Buy idea cards say which game they are for (GitHub #129, display only).** `live_suggestions` adds, per idea, `league_name`,
  `icon`, `legs_info` (per leg: matchup "Away at Home" / "A vs B" when home and away aren't known, plain pick "wins by 8 or
  more" / "Over 7.5 total goals", start time or the cached live score, `live`) and `chance`/`price_c`/`fair_c`/`edge`/`profit`
  (all from the idea's own stake, pays and pct: chance = stake·pct/pays, profit = stake·(pct−1)). `store_suggestion` saves the
  per-leg facts in `suggestions.info`; older ideas are worked out from their tickers (`idea_describe`, `idea_legs_info`,
  `_idea_matchup`, `_idea_plain`); nothing is fetched, and an unknown field is left out. A single's card body opens its game
  page (`ideaOpen`); a combo's leg rows open their games. A game you hold nothing on gets its page from the idea
  (`idea_game_leg`, only games named by a current idea). Tests: `t_ideacards.py`, `test_ideacards.py`.
- Hero card: worth now if sold (rolling number), change vs what's in, a profit/loss chart,
  riding / staked / chance one pays / most it can pay — covering combos **and** singles/spreads.
- Hero chart (`heroChart`/`wireChart`, issue #221): plots **profit and loss**, not worth. Day (16 h, `pnl` in
  `/app/api/live`) or Week (`/app/api/pulse?h=168` → `pnl`; read-only, pulse keeps 30 days) via a plain-text switcher
  (remembered, `cw_rng`). The engine's `pnl_series` (display only, cached 20 s, never raises, writes nothing) builds it:
  P/L(t) = (worth − cost of open bets) + (back − cost of bets that finished in the window: `ledger`, then `bets` for a
  combo the ledger lacks) − the open-bet sum at the window's start, so the window starts at $0, a bet bought in it counts
  from what was paid, a bet **already open at the start counts from its worth then** (the legend says so), and a bet
  leaving moves the line only by what it brought back beyond its last worth. A finished bet's cash is placed at the
  first pulse row (≤ 15 min after Kalshi's time) where its stake left the open list. `record_view` also writes
  `pulse_more(ts, xworth, xcost)` (a separate table so older 3-value inserts keep working): singles whose game is
  over but Kalshi hasn't paid (`_limbo_worth`: payout if decided, else bid, else cost), and one 0/0 row once nothing
  is open (the line then runs flat to now). Rows from before `pulse_more` make the chart say "Rough before <time>"
  (a finished single may dip until its payout lands). Partial cash-outs show only when the bet finishes. Drawn as a
  flat zero line, green above / red below (one gradient split at zero), the glowing end dot, and what was staked as a
  faint stepped band on its own scale. Press and drag to scrub: line and dot follow the finger, the readout shows
  "+$3.20 · $18 staked · 2:40 PM", each point ticks a haptic; the big "worth now if sold" number and its pill never
  change. Live refreshes wait while a finger is on it (`S.scrub`). Tests: `t_heropnl`, `test_heropnl`, `test_motion`.
- Combos table, "Single bets & spreads" section (tap opens the game page: score, chance it covers, your bets on
  that game), Settled view with profit/loss pills, outcome/sport/sort filters and a net total. Offer and chance
  numbers roll frame by frame to new values and the chance bars slide (`rollNums`, `data-num`/`data-bar`).
- **Sell a single by hand (GitHub #238; Pete's tap only, no new automatic selling).** Single bets/spreads/totals never
  had a manual Sell (only smart sell sold them). Each open card on Live › Single bets & spreads (and the game page's
  "Your bets") now has **Get new price** (`sellquote`: `single_sell_quote` reads the book with `book_depth(max_age=0)`,
  updates Worth now and shows what selling gets after the fee) and **Sell** (`watcher/spa/sell_single.js`: a sheet with
  the bid, what comes back, profit, holding's chance, warnings; two taps; `soldSheet` on success). `single_sell` (act
  `singlesell`, in `ORDER_ACTS`) uses the quote once (20 s, `_SQ`, a sell quote can never buy), works while paused (#245, below), refuses with no trading access, the unknown-outcome block or a lower bid on a fresh re-read, needs Sell anyway when the gap is over
  6¢, then one IOC reduce-only sale at the quoted bid (`sell_single_now`, `cw-ss-<quote>`); unclear = "check", blocked,
  never resent. Not logged in the sell log (that counts automatic cash-outs toward the daily cap). Totals' "On track"
  now follows the pace (`_single_how`: total so far over the share played), not the running total. Tests:
  `t_singlesell`, `test_singlesell_ui`.
- **Pete's own single-bet Sell works while paused (issue #245).**
  Pete's decision (2026-11-21, answering #245): Pause stops everything automatic and every buy, but it must not block his
  own tap that closes a position he already holds. So the manual single-bet Sell (Live's single cards and the game page:
  "Get new price" and "Sell", web app acts `sellquote` / `singlesell`, engine `single_sell_quote` / `single_sell`) no
  longer refuses while paused: the Pause refusal before the quote, the one after the quote and the re-read before the
  order are gone (`SELL_PAUSE_MSG` removed). `paused` is still passed in, only to add the sheet's calm grey line
  (`paused`/`paused_note` on the quote, `SELL_PAUSED_NOTE`: "Pause is on. This is your own sale, so it still works.",
  `.sbw.sbcalm` in `sell_single.css`, not a warning) and to note "while Pause is on (your own tap, #245)" in the log.
  Every other guard is unchanged: trading access (`can_trade()`; the Pi never trades, and both web app acts now also
  refuse first on `backup_now()`, the device's role read fresh, an unreadable settings file counting as the backup, since
  `paused_now()` used to cover that), the unknown-outcome block, one order per fresh 20 s quote, one IOC reduce-only order
  at the quoted bid, a lower bid on the fresh re-read refused, a gap over 6¢ needs Sell anyway, an unclear answer is
  "check", blocked and never resent (rule 8).
  Combo cash-out taps were checked and left alone: the web app's `go` / `ask` / `askhalf` / `keep` (`cash_action` ->
  `accept_cash`) never read Pause, so Pete's own combo cash-out already worked while paused; this change makes singles
  consistent with it, and `t_combosell_paused.py` locks the combo side in (including the unknown-outcome block, rule 8). One
  tightening: `auto_sell_now` (auto cash-out, smart sell, the singles pass) now also returns at once when Pause reads as on,
  instead of relying only on the settings flag the watcher flips; no automatic path was loosened and buys are unchanged. The
  manual **Hedge** tap (`hedgego` -> `place_hedge`) also doesn't read Pause, although a hedge is a
  buy: left as it was (out of scope here), flagged on the PR for Pete. Still stopped by Pause (tested): auto cash-out,
  smart sell (combos and singles), the learned loss cut and auto-hedge (`pause()` turns `auto_sell` off and
  `auto_sell_now` does nothing without it), killer deals and standing orders, the panel's buys, the combo quote/idea/Buy,
  Buy straight (`single_buy_quote` / `single_buy`), Live idea single buys (`idea_single_buy`), `accept_offer`, pot moves.
  Tests: `t_singlesell.py` (section 3 now asserts the sale works under Pause, including Pause turning on mid-sale and an
  unreadable Pause, with every other guard still holding; 3b asserts the buys and automatic sales still refuse under
  Pause; section 7 the Pi check in both acts), `test_singlesell_ui.py` (the calm note, a green Sell, one send while
  paused), `t_safety.py` unchanged.
- Game and combo detail pages **push** in Kalshi-style (`pushOpen`/`pushFill`): the page slides in from the right in
  270 ms (ease-out) while the page behind slides a third left and dims; flat skeleton blocks show until the content
  swaps in (never before the slide ends), then the content fades/staggers in. A sticky Back bar, or swipe right,
  goes back. Confirmations stay as bottom sheets (`modal()`); switching modes never animates a half-moved sheet.
- Loading shows a hero-shaped skeleton; an empty Live says "Nothing riding right now" with a button to today's bets.
- Pull to refresh, score-change row flashes, celebrations when a bet wins.
- **Score/swing alert wording (issue #324, text only):** `record_view`'s score, lead-change and swing events name the
  pick through `alert_pick(lg)` (kind, me, opp): the team from the score's own side (`sc.abbr`), else the ticker's team
  code, else the words before "wins by"/"to win" (never the last word of a bet description; the old `short_name` is
  gone); a spread adds its line ("Jets score against your Chargers (-2.5)"), a total says "Score! 13 total so far, your
  Over 47.5" (good for an Over, bad for an Under; no lead-change alert), swings say "to cover"/"to hit"/"to win".
  Ticks, plays and every buy/sell/pick_state path are untouched. Test: `t_alertwords`.
- **When a game starts (issue #223).** `game_start(event, ticker, exp)` → (time, source), in order of trust: the
  sportsbooks' kickoff (`KICKOFF`, a spread/total uses its game's), the score feed's scheduled start for that exact game
  (`feed_game`: ESPN / the AHL feed, cached scores only, memoised per score refresh in `FEED_MEMO`; ESPN's
  `timeValid: false` "TBD" dates ignored), then the old estimate (Kalshi's `expected_expiration_time` minus the sport's
  hours). Kalshi's expected settle time is a placeholder for many college football games (23:00 UTC for most of a
  Saturday's slate, noon and night kickoffs alike), so the estimate alone put Kentucky at Missouri five hours early.
  `start_dt`, `leg_start` and `started` all use it; `started` is also True whenever the feed shows the game in play or
  over. `EVENT_TICK` (filled in `week_games`/`fetch_results`) finds a game's market from its event code. Pre-game panel
  buys still need the sportsbooks' kickoff (`_kick_ts`) and live-priced ones a fresh in-play score (`live_side_fair`),
  so a wrong estimate never bought anything. Test: `t_gamestart` (fixture `game_start_223.json`, real shapes).
- **Honest status for sports with no live score source** (tennis, UFC, EuroLeague, AHL): the engine's `run_status`
  says "Started 42 min ago · no live score" while inside a sport-typical length (`DONE_HOURS`), then "Probably
  finished · started 5h ago, waiting on Kalshi" (legs stop looking like they are winning/losing; the Games tab files
  them under "Probably finished"). Display only: `pick_state` and all money logic are unchanged, the pick stays open
  until Kalshi settles it. Tennis, EuroLeague and UFC now usually have Kalshi's live data instead (above), so these
  words are the fallback when it has nothing. With a score source, `run_status` also says "Not started yet · was due
  20 min ago" (phase `waiting`: a match running late is never shown as live; the combo row says "Not started yet")
  and "Match/Fight/Game over · <score> · waiting on Kalshi to settle" (phase `over`; the Games tab files these under
  "Finished", not "Playing now").
- **Fast live numbers (display only, GitHub #21).** The web app keeps a league's scores for 8 s while any game is
  live (30 s when none; `A.SCORES_MAX_AGE` in `webapp_main`, the old default was 45 s) and rebuilds the Live snapshot
  when it is older than 8 s (30 s idle) and serves the **fresh** one, not the one-refresh-behind copy; if a build
  fails or is stuck behind another job it serves the last good copy and retries in ~5 s. The warmer keeps it ready
  (~6 s while a page has asked in the last 90 s). The hub's read cache (`HubCache`) keeps ESPN scores 6 s, prices
  12 s, series 120 s, warms only what was asked for recently (quick) and drops entries nobody has asked for in 30
  min; a host answering 429/5xx or timing out is backed off per host (Retry-After honoured, doubling to 60 s) while
  the last good copy is served. **None of this touches trading:** the watcher's `E`/`H` loops, smart sell, auto
  cash-out, the panel and every buy/sell decision read their own data on their own timing.
  `/app/api/live`, `/game` and `/games` carry `fresh` (`now`, `built`, `scores` = age of the live leagues' scores
  (or, with none live, the newest score cache), `live` = a game is under way, `fast`); the page shows a small freshness stamp (Live hero, Games tab, game sheet) that counts on its own.
  **It names what it measures (issue #80):** while the server says a game is under way (`fresh.live`, not merely a scores cache) it reads "Prices Ns ago · scores Ns ago" — the
  snapshot/build age (how old the dollar numbers on screen actually are) and the live scores' age, kept separate so a
  stale snapshot and stale scores are never conflated into one misleading "Updated N ago". With no game live it falls
  back to the single "Updated N ago" (build age). It goes red after a minute **on the snapshot/prices age** (the
  number's own age), not on the scores age (`frBuilt`/`frScores`/`frTxt`, `frTick` toggles `.old`). (The "worth now if
  sold" dollar number is a model estimate that in the web app only moves when a leg resolves, not on every price tick —
  driving it off live leg prices was investigated under #80 and is a separate, larger change, not done here.)
  The open **game sheet redraws itself**: on every Mac tick, and on a 2 s timer when the
  link is down; it repaints only when something changed and keeps its scroll place. Between updates the clock counts
  down by itself, only for NBA/college basketball/NHL/AHL, and only once two polls showed it running (a clock that
  hasn't moved for 25 s is treated as stopped); football and soccer show the last value. Tests: `t_hubcache.py`,
  `test_livefresh.py`.
- **Live and Results catch up right after a sale (issue #242, display and caches only).** A sale is made by the Mac
  watcher, but the pages are drawn by the web app with its own caches (account 60 s/30 s, open singles 30 s, the Live
  snapshot, `profit_board` 2 min, the hero's profit line `PNL` 20 s), so a sold bet could stay on Live for over a minute
  and Results never refreshed by itself. Now the engine's `money_mark()` writes a small stamp, `combo_money.json` next
  to the engine (git-ignored by `combo_*.json`; only its time matters, `money_seen()`), for every sale-type sell-log line
  (`log_decision`: sold, hedged, check, failed, hedge check/failed) and, after every direct account read, when anything a
  screen shows changed (`money_note`: a combo's status/cost/back/pays, any position, the balance; a process's first read
  only remembers). It never raises and never waits (one small file write), so the trading loop is never held up. The
  hub's `account` op reads Kalshi fresh (`max_age=0`) when the stamp is newer than its cached copy; the web app's
  `money_check()` (one file stat) drops its account, singles, scoreboard and profit-line caches when the stamp moves;
  `api_live` rebuilds when the stamp is newer than the moment the snapshot on hand began (`LIVE["from"]`), the warmer
  does it ahead of an open page, and `api_results` checks it first. Each Mac tick carries the stamp (`{"kind": "tick",
  "money": ...}`); `moneyTick` re-reads Live/Games and Results when it moves (a finger on a chart or an open sheet waits
  for the next tick); a Sold moment for a Mac sale re-reads Live 3 s later (`soldReload`). Nothing here buys, sells or
  decides; `analytics()` (10 min) is unchanged. Tests: `t_moneyflag.py`, `test_moneyrefresh.py`.
  **No stamp from incomplete reads, and a floor on forced fresh reads (issue #271; display only, nothing that buys, sells
  or sizes reads the stamp).** `money_note(bets, positions, balance, incomplete=0)`: `_fetch_account` counts combos left
  out because their legs couldn't be read (`unread`). An incomplete read no longer compares or updates the combo
  fingerprint (a combo dropping out then coming back used to stamp twice), but it still compares positions + balance
  (`MONEY_FP["pb"]`), so a real sale or balance change still stamps. The skip is logged once per change ("money stamp
  skipped: N combo(s) couldn't be read"). `log_decision`: a plain `failed` / `hedge failed` cash-out on the same bet stamps
  at most once per `MONEY_FAIL_GAP` (60 s), so a loop logging a failure each pass stops forcing a fresh account read each
  pass; `sold`, `hedged`, `check` and `hedge check` (money may have moved) always stamp, and retry logic is untouched. The
  hub `account` op's forced fresh read (`max_age=0`) now needs the cached copy to be older than `HUB_FRESH_FLOOR` (3 s);
  when held back, the reply carries `held_back: true` and the hub logs why. The web app uses that copy but does not keep it
  as fresh (`ACCT_CACHE["at"]=0`), so the very next call asks again and gets the fresh read: a displayed balance is never
  cached stale because of the floor. The watcher's own `fetch_account(max_age=0)` calls (pre-trade checks) are unchanged.
  Test: `t_moneyflag.py`.
- **Live football game page (GitHub #72, display only).** On a live NFL/college-football game sheet the engine's
  `game_detail` (one ESPN summary fetch, cached 6 s; `_parse_game_detail`, `_situation_info`) feeds `api_game`'s `detail`
  block: the field strip (`fieldStrip`: ball, first-down line, red zone, possession arrow; everything inside `.grass` is
  positioned in % of the grass box = yards from the left goal line), the situation line, the last play and the scoreboard's
  timeout dots and possession ball. Slice 2 adds `detail.pbp` (`_parse_pbp`/`_pbp_play`: ESPN `drives.previous[]` + `current`,
  at most `PBP_MAX_PLAYS` newest plays, short keys) and a generic **game-page tab framework** in the SPA (`GAME_TABS`: a per-sport
  list of `{k, l, has(r), html(r, ov)}`; football = Overview + Play-by-play; a sport with no spec, or a tab whose data is missing,
  shows no tab row and the page is as before; the chosen tab, stepped play and collapsed sections live in `S.gtab`/`S.pbpStep`/
  `S.pbpOpen` and survive the 2 s redraws; a redraw puts the tab row back where the finger left it and only scrolls to the chosen tab when the tab changes, and no redraw happens while a finger is on the row or for 0.5 s after it glides, `gtabHeld`, #218). The Play-by-play tab has a latest-play card with prev/next stepping (the strip shows
  the ball as it stood after that play, from the play's `yardsToEndzone` and the team whose end zone it is), Back to live,
  collapsible quarters and drives, and tinted scoring/turnover plays, newest first. Stepping (and a new live play) plays a small
  illustration (pass arc, run trail, sack, kick, flag, touchdown, turnover) driven only by play type and yardage: **illustrations
  only, there is no player tracking** (the tab says so); `prefers-reduced-motion` turns the motion off, the text and ball spot still
  update. **Isolation:** none of this is read by any buy/sell/panel path or takes the tap lock; a bad or missing feed hides the
  tab and is logged once per game (`klive_log_once("gamedetail", ...)`). Tests: `t_gamedetail`, `test_fieldstrip`,
  `test_gamedetail_api`, `test_pbptabs` (fixture `espn_game_detail.json`). Slice 3 adds five football tabs (Box score, Team
  stats, Injury report, Last 5 games, Season leaders). Box score (`detail.box`, `_parse_box`: passing/rushing/receiving, then
  defence/kicking, per side with a team switch), team stats (`detail.tstats`, `_parse_team_stats`/`_ts_num`: 13 head-to-head rows,
  share bars; made-att rows compare success rates, possession compares seconds) and injuries (`detail.inj`, `_parse_injuries`,
  worst first) come off the same summary. Last 5 games and season leaders (`detail.last5`/`detail.leaders`) come from each
  team's ESPN schedule (regular season, plus the postseason in the playoffs; last season in the preseason) and ESPN's
  core-feed season leaders (`game_extras`: a background thread, `GX` cache 30/60 min, a player's name 24 h in `ATH`, any
  failure backs off 30 s doubling to 30 min, Retry-After honoured; these GETs carry an Accept header so they go straight to
  ESPN, never through the hub's warm cache; **nothing waits for them**: the first open returns at once with `detail.gxp`
  (still fetching) and the page shows skeletons on Last 5 / Season leaders, re-polls in ~2.5 s and fills them in quietly;
  `gxp` ends after `GX_PENDING_MAX` 45 s so a fetch that never lands cannot leave a skeleton forever; a caller may still pass
  `budget` to wait). **Warm-up (`game_prefetch`, route `/app/api/game_warm`):** the Games tab asks the Mac to warm a LIVE
  football game when its card is shown or hovered/pressed (`warmGame`: once a minute per game, 2 at a time, 6 per 5 minutes in
  the page; the Mac again dedupes 30 s, backs off a failed game 60 s doubling to 10 min, 2 at once, 8 a minute); it only runs
  `game_detail`, nothing that prices, buys or sells. Last-5 dates
  are UTC kickoffs shown in the phone's own time zone. Same isolation rule. **Injuries:** a side shows a real report (or "No
  injuries reported") only when ESPN sent that team's own list; a side it sent nothing for says "Injury report isn't available
  right now" (the tab shows when ESPN sent injuries, or the box score / team stats loaded without them). **Team stats:** rows where fewer is better (turnovers, sacked,
  penalties; `TS_LOWER`) carry `lo`/`ld` from `_ts_leader`: the side with the lower number leads, its number is emphasised, its
  bar is the longer one, a tie is neutral (even bar). An absent block hides its tab, an empty one says so
  ("Recent results aren't available right now", "Not available"). Bars and numbers slide/roll when the game changes them.
  The `GAME_DETAIL` sweep walks a copy (another web thread may insert). Tests: `t_gametabs`, `test_gametabs` (fixture
  `espn_game_tabs.json`: trimmed real ESPN responses). Other sports' tabs are still to come (#72).
- **Buy ideas: ration, dismiss, fold, detail (GitHub #141, display and filtering only; buying still goes through
  `priceIdea`/`buyIdea`/`buySingle` and the guarded Mac paths).** `live_ideas()` (engine) ranks the ideas by expected
  profit in dollars at the suggested stake (`ep` = stake x (share of fair - 1), fields the idea already holds; ideas
  under the green Buy's bar, `green_bar`, or a single with no edge left sort last and say "below your bar"), gives each a
  stable `idea_id`/`key` (the sorted leg tickers, same on every re-offer), and marks a price older than 2 minutes
  `stale` ("refreshing"; the card stays, Get today's price is the refresh). Dismissed ideas (X, swipe left, Not now,
  Clear all) live in `combo_idea_dismiss.json` (today only; back when the edge improves 3+ points or the price drops
  2+ cents; Undo toast), bought ones never come back (kept 3 days); `idea_dismiss`/`idea_undo`/`idea_depth` are
  acts on the web app that take no app lock and move no money. Settings > Money > "Buy ideas shown" (`ideas_shown`,
  default 3, 1-10, shared) sets how many show; the rest fold under "N more ideas". A pre-game idea whose game has
  started is dropped. Live's three sections (Buy ideas, Your combos, Single bets & spreads) fold with a chevron
  button (`cw_fold_*` per phone, count badge stays). Tapping a card body pushes a detail page (`openIdea`: price vs
  fair, edge, chance, stake and expected profit, why it was picked, price line, bid/ask depth for a single, game link).
  The X and fold buttons are compact controls (they get the haptic overlay switch); the whole card does not. The code
  is `watcher/spa/ideas.js`. Tests: `t_ideas_ration.py`, `test_ideas2.py`.
  **The Mac marks a Buy idea bought itself (#270).** Before, only the phone's follow-up `idea_dismiss why=bought` marked
  an idea bought, so a lost reply (or a dismiss that never landed) left it live and a second Get price + Buy could buy it
  twice. Now `idea_mark_bought(legs)` writes `st["bought"][idea_key(legs)]` in `combo_idea_dismiss.json`. It is called
  inside `idea_single_buy` on an ok buy and on an unclear ("check") answer, only when an idea key came with the tap, and in
  the web app's combo `buy` handler on an ok buy or a "check", after `accept_offer`, for that combo's tickers. A definite
  refusal (Pause, cap, block, nobody selling) marks nothing, so the idea stays live. The mark never raises and never
  changes the order's answer; hiding an idea only ever takes it off the list. Nothing here sends, retries or sizes an order
  (rule 8: an unclear outcome stays "check" and is never resent). Phone (`ideas.js`): a lost reply (`r.lost`, "may have
  gone through, check Live") now hides the idea like a check, and `ideaButtons` draws the disabled Pass + "Buying..." row
  whenever a buy is on its way, not only while the 20-second quote is fresh. Tests: `t_singlebuy.py` (marks on ok and
  check, not on a refusal, unwritable file harmless, combo handler order), `test_ideas2.py` (Buying row with no fresh quote).
  **Pass after Get price dismisses the idea (#211):** on a card (and its detail page), Pass closes the idea like the X:
  `ideaPass` drops the quote and its countdown (`S.ideaTid`), then goes through the same dismiss path (`ideaX` /
  `ideaNotNowSheet`: slides out, remembered in `combo_idea_dismiss.json`, Undo toast). Pass is disabled while a buy is
  on its way (`S.ibuy[id]`, set around `buyIdea` / `buySingle`). Display only. Test: `test_ideas2.py`.
  **The Buy button is never green and dead (#252, display only; the Mac's buy paths and guards unchanged).** `ideaVerdict(x, q)`
  reads the fresh price: a single with no edge left after the fee says so in full ("No longer a good bet. Kalshi wants 60¢
  and the fair chance is now 40% (it was 54% when this idea was found), so there's no edge left after the fee."), shows no
  Buy and offers **Get a new price**; a single whose fair chance fell 5+ points since it was found or is under the bar, and
  a combo under the green bar (`clears` false), get a yellow **Buy anyway** with the reason; otherwise the green Buy. The Buy
  is `disabled` only while that buy is on its way ("Buying…"). `ideaBuyGo` (behind `buyIdea`/`buySingle`) ends every tap with
  a plain answer in `S.ideaAns[id]`, drawn on the card and the detail page (`.ians`): bought, Kalshi's or the guard's own
  refusal words, "check", "That price ran out before your tap, so nothing was sent", or "Couldn't reach your Mac, so this
  may or may not have gone through"; a second tap while one is on its way sends nothing. On the detail page a refusal shows
  on the page; a buy or "check" closes it with a toast; toasts now sit above sheets and pages (`z-index:70`). Once a fresh
  price is on screen the numbers from when the idea was found are dimmed under "When this idea was found · 3m old"
  (`ideaOld`); the fresh single block reads Price now, Fair chance, Edge after fee, "Buy now: 4 contracts · $2.47", "Pays if
  it wins: $4"; "Contracts at the ask: 94k" (`ideaCount`). Untouched: Pause, caps (fail closed), rule 8, one order per
  idea/market per 2 min, the fresh book re-read, the Mac's `IDEA_Q` size/price check. Open doubt for Pete: a single idea's
  fresh quote takes its fair chance from the Build board's side for that game (`api_act` "idea"). Test:
  `test_idea_detail_buy.py`.
  **Pass clears the idea and keeps it cleared (#256, hides only).** Pass (the card's X / Not now, and the detail page's
  Pass) removes the idea at once, shows Undo and stays gone. With the Mac unreachable the idea stays hidden
  (`S.idHide[key]` until the Mac confirms, then the usual 9 s mask) and the dismiss is retried in the background
  (`ideaSave`, `IDEA_SAVE_WAIT`: now, 2.5 s, 7 s, 15 s, 30 s, 1 min, 1 min, 2 min); after four failures "Hidden on this
  phone. Your Mac hasn't got that yet, still trying."; if all fail it says the idea may come back after a refresh. Undo
  waits for a save on its way, so Undo is always the last word; a second tap sends nothing. The detail page's Pass no
  longer clears the quote first (the card slides out as it is). The phone sends the fresh price and edge it showed
  (`seen`) and the Mac measures the way back from the better of that and the listed price (`idea_dismiss(..., seen=)`,
  `_idea_seen`; only ids it dismisses, at most 40, numbers checked), which only ever raises the bar to come back; a clearly
  better price (3 points of edge or 2 cents under what he saw) still brings it back. The Undo bar is as wide as its words.
  Test: `test_pass_detail.py`.
- **Buy idea fresh price: a game under way is priced only on a live fair chance (issue #255).**
  Pete's ruling (2026-11-21, option 2). A single-game Buy idea's fresh price ("Get today's price", web app act `idea`)
  used to take its fair chance from the Build board's side for that game. For a game under way that number can be the
  pre-game price (the board was built before the start, or `screen_live` left the game out) or Kalshi's own mid from when
  Build was built, never a real live fair. Now the quote goes through the engine's `idea_single_fair(tk, side, pfair,
  book, kick, row_live)`:
  - **Before the game: unchanged.** The board side's fair (else the idea's own `pfair`, the model chance for a
    spread/total), the same number, edge, sizing and green-Buy rule (`edge >= SINGLE_MIN_EDGE * 0.6`) as before. The
    answer now also names the source (`fair_src`: "sportsbooks", "line model", "Kalshi's price", "when found").
    Note: this path still does not apply Buy straight's 12-minute `SINGLE_FAIR_AGE` rule, `calib_fair` or `_size` (it
    never did); filed as #286 rather than changed here.
  - **Under way** (`started()` on the board side, the idea's start time passed, or the idea saved as live): the fair
    chance comes only from `live_side_fair`, exactly as Buy straight prices it: a live sportsbook line read in the last
    `LIVE_LINE_AGE` (180 s), else the live model on a fresh score (`LIVE_SCORE_AGE`). Spreads/totals under way have none.
    A finished game = "That game is over" (gone, no quote). Buy straight's cautions come along (`warn`): under way (with
    the source), nearly decided (`LIVE_DECIDED`), Kalshi's mid far from the live chance (`LIVE_DISAGREE`), thin (gap over
    `LIVE_SPREAD` or nobody bidding). Under way, thin, nearly decided or far-from-Kalshi is never green (yellow Buy anyway;
    the panel leaves such games out). Build's live side (`screen_live`) holds Kalshi's own mid with the odds' `line_live`/
    `line_at` still on it, so a side marked `live` is never taken as a live sportsbook line (`line_live` off: the live
    model instead).
  - **No live fair:** the quote still gives Kalshi's price, contracts and payout, with `fair`/`edge`/`pct`/`ev` null,
    `fair_src: "none"` and `nofair` (why). The card and the detail page show "—" for the fair chance and the edge with "no
    fair price" under it, "No fair price to check this against: <why>. You'd be going on Kalshi's price alone." and a
    yellow **Buy anyway** (never green, no "no longer a good bet"/"under your bar" math). Suggested stake = Buy straight's
    $2 (`max(OWN_MIN, 2.0)`), labelled "smallest bet" / "Smallest $2", never "recommended" (`stakeCtl`'s `small`).
  - **Combos with a game under way:** found today: they price at Kalshi's RFQ against the board's leg chances
    (`add_own_combo`), and a leg under way there holds either the pre-game price (Build built before the start, or its live
    checks left the game out) or Kalshi's own mid from when Build was built (circular, minutes old). Same hole, so any leg
    under way (`idea_combo_live_gap`) = no fair price: the quote is asked at $2 (when Pete set no amount, never sized on
    that edge) and comes back `clears: false`, `pct`/`ev` null, `fair_src: "none"`, `rec` $2 and `nofair` ("the X game has
    started, and a combo with a game under way has no live fair price"): yellow Buy anyway.
  - Card and detail page: "Kalshi's price now · game under way" when live, a small source line under Fair chance /
    Share of fair (`ideaSrc`: "live line" / "live model" / "none" / the pre-game source) and the cautions (`ideaWarn`,
    Buy straight's `.sbw` style); a thin market under way says so (not "under your bar"); the "chance has dropped" line is
    skipped for a live chance (it moves all game); "Why it was picked" starts "Before the game:" for a game under way;
    "Could you sell it?" says "selling now" during a game. `watcher/spa/ideas.js`, `ideas.css` (`.ifsrc`), `stake.js`.
  - **Buy straight** (`single_buy_quote`) gets the same two tightenings: a `live` side is never a live line, and a
    nearly decided or far-from-Kalshi game under way is never green.
  Unchanged: every buy guard (Pause, the market's own league cap failing closed, the unknown-outcome block, one order per
  idea and per market per `IDEA_TAP_SECS`, the Mac's own quoted size and price only (`IDEA_Q`), IOC at the ask, rule 8:
  "check" never resent). This changes only which fair chance a quote shows and when it is green. `api_act` `idea` also logs
  the reason (`fi["nofair"]`) whenever a game under way falls back to no fair price (log only). Tests: `t_idea_inplay.py`
  (live line, stale live line rejected, live model = Buy straight's number, neither, stale score, spread under way,
  finished game, cautions, pregame unchanged, hiccups, combo legs, Kalshi's mid never a live line, Buy straight's
  "nearly decided" never green, the watcher wiring), `test_idea_inplay_ui.py` (card
  and detail states, buttons, no green without a live fair, the combo case).
- **"Time to cash out" only when smart sell would sell (GitHub #210, alerts and navigation only).** The Live toast
  "Combo N: time to cash out" used to fire on every hold→sell flip of the older Let it ride plan (`plan_cashout`), which
  takes the watcher's *estimated* offer as a fresh one (`fresh_offer` accepts `rfq="estimate"`) and, for a long shot
  with a big payout, prefers a sure few dollars to a ~1% shot (log utility on the bankroll); the Monte Carlo chance's
  noise (8,000 runs) pushes the estimate over its line now and then, so the verdict flickered and the toast repeated.
  Now `cash_nudge(t, h)` decides every cash-out nudge: smart sell's rule (`take_profit_reason`/`exit_policy`) says
  sell, a **real** fresh Kalshi offer (never an estimate), at or above cost and ≥ 97% of the rule's line, and a game
  still to play is under way. `live_view` sets `v["nudge"]`; `nudge_event` (in `record_view`) raises the toast once
  when it turns on (≤ 1 per `NUDGE_GAP` 10 min), worded "smart sell is cashing out at $X" with Auto cash-out on;
  the phone's `cash_alerts` push needs it too. On the page, a combo smart sell looks after (not "I'll sell it") shows
  SELL, the moment bar, the Do now cash-out/"check Kalshi's price" cards and the plan's sentence only with `nudge`
  (`planOn`/`verdictShown`/`whyShown`); "I'll sell it" combos keep the plan's advice. Nothing that sells reads it:
  `auto_sell_now`, smart sell, hedges are unchanged (they already refused a sale below cost and re-quote an estimate).
  **Tapping opens the combo:** the toast is a button (`toast(m, ms, tone, onTap)`, `.toast.tap`) → `openCombo`; an
  urgent push about exactly one combo carries `/#c=<ticker>` (watcher `combo_link`: the text names one "Combo N" on
  this refresh's list; ticker `[A-Za-z0-9._-]` only), and `comboFromHash` (boot.js) opens Live, waits for its data and
  pushes the combo only when it is on Live (unknown, old or malformed = just Live). Tests: `t_cashnudge`,
  `t_push_target`, `test_cashnudge_ui`.
- The Winning now / Losing now / Tied / Won / Lost legend sits right above the combos table and lists only the
  states currently on screen. **A known score decides a live leg's colour (GitHub #320, display only):** `legCls` (chips,
  leg rings, legend, Games card, game page board) says ahead = green, behind = red, level = Tied (a 0-0 kickoff is never
  red because the chance is under 50%); only a leg with no numeric score (a fight, a feed with no points) falls back to the
  chance (≥ 60% green, ≤ 40% red). `pick_state` and every money path never read it. Test: `test_tiedleg.py`.
- Toasts always fade: each has a deadline swept every second (and on touch/scroll/focus), is hidden after the fade and
  dismisses on tap. A Buy idea whose game Kalshi no longer lists shows a calm "not available" card and drops off.
- **Every bet says what it is on, which game and which league (#381/#389).** Spreads and totals showed only Kalshi's bare label
  ("Over 144.5 points"). `bet_describe` / `label_bets` / `label_game_page` (engine) and `betlabel.js` (app) now give every
  single bet and combo leg a plain line: "Over 144.5 total points", "Duke -6.5 (wins by 7+)", "UNC +6.5 (loses by 6 or fewer,
  or wins)", "Duke to win", plus "LEAGUE · Duke vs UNC"; the game page header reads "Game: Duke vs UNC" with "Your bet: ..."
  under it; a game whose teams can't be found shows the ticker's best guess and "game not found". Display only. Tests:
  `t_betlabels.py`, `test_betlabels_ui.py` (390px, dark and light).
- **Tapping a trade alert opens that combo or bet (#391).** `trade_link(E, msg)` = `combo_link` (`/#c=<ticker>`) or the new
  `single_link` (`/#b=<ticker>`, the bet whose label the text names; two different bets = no link), used by `Notifier.add`,
  `E.notify`, the panel and killer-deal pushes and passed to `push`, which adds the ntfy `Click` header (and the Web Push url)
  only when an address is configured (`hub_base(conf)`, never hard-coded). The link holds only the market ticker; opening it
  signs nobody in. `betFromHash` (`boot.js`, beside `comboFromHash`) opens the same bet page as tapping its row; a bet that is
  gone or malformed leaves you on Live. `Notifier.URGENT` gains the robot emoji so the automatic single-sale line goes out at
  once instead of in the 30-minute digest. Tests: `t_tradelink.py`, `test_betlink_ui.py`.
- **Closed bets have a detail page (#392/#393).** The read-only `/app/api/closed?t=<ticker>` (`api_closed`) validates the
  ticker with the combo-link pattern and reads only what the app stores (the account's won/lost/cashed bets, `sell_log`, the
  combo's `combo_autosell_log.jsonl` rows, price history; no account-level data; unknown ids answer `found: false`). The app
  (`openClosed` / `closedFill` in `combo.js`) shows a summary card (league, matchup, bet label, chance, Cost, Paid out or Sold
  for, Profit in dollars and percent, when it closed, a WON / LOST / SOLD EARLY / EXPIRED stamp), why it closed, the chart, the
  picks and what the auto-sell did including retries and back-out notes. Opens from notification links, Results history rows
  and skipped / failed / cancelled / swapped / left-out panel rows (`panelClosed`); an unknown id shows "We can't find that
  bet". Test: `test_closed_ui.py`.
- **Overlap guard: games you already have enough on are held back (#359).** Every pick list holds back a game with **2 or more
  open bets** (`overlap_n`) **or 8% or more of the panel's sizing base at risk** (`overlap_pct`): greyed, sorted last, "You
  already have N open bets on this game ($X at risk)." with an **Add anyway** button that works only on Pete's own tap.
  **Engine** (block before `panel_add`): `overlap_key` maps a game-winner, spread or total market (or event) and any combo leg
  to one game key; `game_exposure()` counts open bets per game from what's already read (account combos, `SINGLES`, today's
  panel items not yet on the account; a combo counts its full cost once on each game it touches; a `check` bet counts, settled/
  failed/skipped never); `overlap_games(allow, base, exposure)` applies the thresholds (base = `_overlap_base`; no balance
  read = count rule only); `overlap_allow` cleans the page's allow list (at most `OVERLAP_ALLOW_MAX` 20); `overlap_note(legs)`
  is the quote line. On display lists any failure = no guard. **Settings › Money:** "Hold back games I already have bets on"
  (`overlap_guard`, on), "Held back from" (1-5 bets, default 2), "Or once this much is riding on it" (2-25%, default 8); all in
  `SHARED_KEYS` and the watcher's `SET_KEYS`. **Where it shows:** Build board, Surprise me, Best bets (inputs on held games
  aren't fed to `best_bets_feed`; a "Left out" card lists them), single games, long shots, Buy ideas and the panel's extras
  (not counted in "Add N"). `/app/api/build`, `/live` and `/panel` take `?allow=`; `panel_add` for `view=extra` drops extras on
  a held game unless the request's `allow` names it (`overlap_extra_ids`) and **fails closed** (refuses if open bets can't be
  read); "Another" and Flip send the allow list too. Quotes carry `overlap` / a `warn` `{"k":"overlap"}` line (display only:
  price, `clears` and Buy unchanged). Rule 7 holds (nothing removed from `CTX`; only a per-request `over` flag); the allow list
  lives only in the page (`S.ovAllow`), never saved. Tests: `t_overlap.py`, `test_overlap_ui.py` (390x844).
  - **Killer deals skip them too (#365/#386).** Both automatic killer paths (killer combo in `shadow_pass`, killer single in
    `single_pass`) skip, never buy, a deal touching a game already at the line, with the same switch and numbers. One check in
    `killer_act`'s `on` branch after the day caps and spending cap and before the `buying` record (`killer_overlap(legs)`
    returns None or the reason; logged "killer deal skipped: ... you already have 2 open bets ($7 at risk) on this game").
    `killer_exposure` counts Kalshi's combos (`cap_bets`, fresh or last good read within `CAP_READ_AGE`), every single/spread/
    total position, today's panel bets, standing orders (`maker`, mode on, `posted`) and killer deals bought, `check` or still
    `buying` in the last day with no outcome yet, each bet once. **Fails closed:** if anything can't be read the deal is skipped
    ("couldn't check your open bets on this game"; retried after 2 minutes, `KILLER_UNREAD_RETRY`); a deal skipped for the
    line isn't looked at again for 6 hours. Switch off = exactly as before. Positions are read through the Mac hub when one
    answers. Known limit: one position per market, so a second killer buy on the same market counts once. Not touched: the
    hedge, standing orders, the panel's auto-buy (#374), watch mode. The killer deals list in Settings shows a skipped deal's
    reason. Test: `t_killer_overlap.py` (`t_safety` section 5 and `t_orders_v2` stub the guard).
  - **Read guards and one alert (#401, #399, #374 part; guards and logging only, nothing is bought that was not before).**
    `killer_act`'s retry exemption matches the reason by prefix (`substr(why, 1, len) = KILLER_OVERLAP_UNREAD`), so the
    "(the setting couldn't be read)" variant is looked at again after `KILLER_UNREAD_RETRY` (2 min) like the other unreadable
    skip, not held 6 hours; the retry re-runs the full overlap check, which still fails closed. `_positions_strict` keeps one
    shared cooldown (`POS_COOL`, `POS_COOL_SECS` = 60) after a 429 (also recognised through the Mac hub's words); while it runs
    the read raises, so every killer candidate skips as unreadable (no buy) instead of hitting Kalshi again (the read itself
    moved to `_positions_read`; closes the "shared cooldown" ask of #399 and the read-load point (3) of #374).
    `killer_unread_watch`: three different killer deals in a row skipped as unreadable send one alert a day
    (`KILLER_UNREAD_RUN`, `KILLER_UNREAD_TOLD`), alert only. Left for #374: scoring the skipped deals in dollars (2), the
    combo dedupe check (4), the stake-in-risk note (5). Tests: `t_killer_overlap.py` (setting retry, cooldown, alert).
- **Surprise me: All | ★ Only, and no star on live combos (#362/#363).** Build › Surprise me has an **All | ★ Only N** switch
  (`surToggle`/`surList`/`setSur` in `build.js`, remembered in `cw_sur`) showing just the "★ Value pick" combos
  (`kind == 'value'`); display only. A combo with a pick under way never carries the star or the "Likely about X% of fair" guess
  (learned from pre-game prices): `value_label(legs)` (used by `value_combos`) labels it `mix` / "Live pick", and `combo_star(c)`
  (used by `combo_view`) re-checks at view time; a live combo also gets no `pred`, `est` or auto-size. Uses
  `idea_combo_live_gap` (a leg it can't judge counts as live; fail closed). Tests: `t_surprise_star.py`, `test_surprise_star.py`.
- **Change vs paid on Live rows, hero and combo detail (#100; display only).** Combo rows (next to the offer, `offNow`),
  single/spread/total rows (Worth now) and the combo detail's Offer carry the change against what was paid: "−7%" over
  "−$0.22" (`chgHtml` in `live.js`; formats `chg`/`chgd`/`absm` in `fmtNum`; dollars always with cents; rounding symmetric on
  magnitude, `rndm`; a zero prints no sign). Both parts are rolling `data-num` numbers, tabular, always two lines so a sign
  flip never moves the row. An estimate (no real Kalshi offer) is prefixed with "≈". The colour follows what is SHOWN in the
  chosen mode (`data-b` both / `data-p` % / `data-u` $: paid $10, offer $9.97 in % mode is a grey "0%"). The hero pill rolls
  its percent and signed dollar change the same way (`heroChg`). A "Change vs paid" switch (`% + $` / `%` / `$`, 44pt hit
  targets, `aria-pressed`, `:focus-visible`) shows above every table with a change line; it only sets `<html data-chg>`
  (`setChg`, remembered as `cw_chg`), so CSS shows the parts and nothing redraws. Same number the row already shows; no
  engine, sell or valuation change. CSS lives in `ideas.css`. Test: `test_pctchange.py`.
- **A newer version reaches an open page (#150, display only).** The web app fills the running version into the page
  (`PAGE_VER`, `__CWVER__` in `SPA`, from `A.VERSION`; the page is `no-store`). Every live/games/game answer carries it
  (`fresh.ver`), and any view also asks the small read-only `GET /app/api/ver` (same sign-in, no app lock, no money) on the
  Mac's tick, every 12 s and when the app comes back (`verPoll`), so a phone parked on Build/Results/Settings notices too.
  `watcher/spa/update.js` (`verSeen`) compares it with `PAGE_VER`. Different + idle = reload by itself with a quiet fade,
  then an "Updated to <version>" toast; busy = a "New version ready: tap to refresh" pill (44 px, labelled, hidden = not
  focusable; `verTap` fires the light haptic inside the real tap, then reloads). **Busy (`verBusy`)** = a finger down, a
  scrub, a sheet or pushed page (game/combo/idea) open, `S.buying`/`S.pSend`/a pot move sending, **any POST still in flight**
  (`api()` counts them in `S.inflight`), a 15 s hold after a buy/go/hedge/single buy/pot move/panel
  approve/add/cancel/restart result (`S.verHold`, so its message can be read), `S.busy`, quote/buy entries
  (`S.qpend`/`S.bpend`) younger than 60 s, a flip, a combo quote or custom offer under 25 s old, a Live Buy-idea quote
  (`S.ideaq`) under 25 s old, a visible bad or "check" toast, a field being typed in, an armed Approve/Add. Idle also needs
  1.5 s since the last touch, scroll or key. The "already reloaded for this version" note (5 min) is kept in sessionStorage
  and localStorage; if neither can be written, or it is there, only the pill shows (no loop). An unreadable version does
  nothing. The service worker has no fetch handler (caches nothing) and carries `WATCHER_VERSION`, so every release changes
  it. Settings > The Mac shows "Up to date" with the app version, or "A newer version is ready" with a Reload button. Tests:
  `t_newversion`, `test_newversion`. Follow-ups: #213, #214.
- **Taps never leave a button dead across an update (transport only, no money logic, no lock touched).** A tap's POST that can't
  reach the Mac (restart, dropped Wi-Fi, half-dead connection, the 503 "starting" page) used to REJECT, and every busy-flag button
  (`ask`, `act`, ...) cleared its flag only after the await, so it stayed greyed out for good. `apiRaw` now turns any POST failure
  into `{ok:false,msg,check,offline:true}` (plus a red toast; an order tap says "may or may not have gone through: check Kalshi";
  it asks `verPoll` again so a new version is found). A POST still never gets a timer or signal (test_results_lag; an order may still go through), and the page never retries. The live stream re-opens itself when the Mac closed it with a 503 (`connect()` in
  `moments.js`; browsers only auto-reconnect after a 200). Test: `t_update_while_open`.
- **Game page: the "Chance to win" chart starts at kickoff (#486; display only).** Pete: the chart began hours before the
  game (12:41 PM for a later kickoff), a long flat line with the real game squeezed into the last sliver, because the Mac
  records each game's price from long before kickoff and the chart ran from the first sample. No buy, sell, pricing or size
  decision changes, and nothing in the trading loop reads any of this. `api_game` (`watcher/combo_watcher.py`) now also
  returns `start`: the game's kickoff as epoch seconds, from `A.game_start`, but only when it comes from the sportsbooks or
  the score feed (the settle-time estimate, which can be hours off, #223, is never offered; then `start` is null). A failure
  is logged once (`gamestart`) and the page works without it. The page (`winRange` in `watcher/spa/game_tabs.js`, used by
  `paintGame`) takes `t0` = `start`, else the first sample marked in play, else the first score change. Samples before `t0`
  (and any still marked pre-game) are not drawn and cannot be scrubbed. The x-axis starts at `t0` (left label = kickoff
  time); score-change markers use the same scale, so they stay aligned. With nothing to anchor on, every in-game sample is
  drawn as before. A game that has not started (start in the future, or state pre with no start) shows "Kicks off at 7:30 PM.
  The win-chance line starts at kickoff..." (or "Starts <label>") instead of a flat line. "Drag to look back" works across
  the played game from kickoff on; it cannot reach pre-game history any more (that would need a separate pre-game axis, left
  out on purpose). Tests: `test_chartstart_ui.py` (synthetic series with 4 hours of pre-game samples; axis, point count,
  scrub range, marker x, both fallbacks, not-started notes, 390x844 dark and light), `test_gamedetail_api.py` (`start` from a
  book kickoff; an estimate is never offered).

#### Live hero estimate: a leg price with no timestamp is stale (issue #112)

`live_offer_est` (display only, the Live hero's "worth now if sold") used to treat a leg price with no timestamp in
`MARKET_INFO` as fresh. It now counts as stale and returns None, so the frozen estimate stays. No buy, sell, size or
Pause path reads it. Test: `t_offer_live.py`.

Refs #112. Also filed as follow-ups: #517 (inline onclick + no CSP), #518 (#473 delight nits), #519 (#481 findings).
Verified already done on develop: #331, #298, #26 (closed with evidence), #247 (closed; #423 shipped the data-* move).
- **Names by picks (#520).** `combo_names()` / `short_leg()` (engine, next to `team_short`) name a combo `Nuggets + Chiefs +2`: up to 3 picks
  joined with " + ", then "+N more"; pro teams by nickname, a spread stays on its team, player markets and college teams keep their name, cut at
  24 characters; duplicates get the first kickoff ("Nuggets (Nov 23)"), then "(2)". Display only (the ticker is the id). `mine_page` builds the
  names once for `label` (cards, `views[].label`), `MINE["snap"]`, `MINE["hold"]`, so notifications, sheets, toasts and `record_view` use them; the
  old number stays as `num`. Autosell `log_decision`: `combo` is the picks, `combo_id` the old "Combo N", `picks` unchanged; `sell_log.combo` follows.
  `combo_link` (watcher) finds a combo by its picks or number, whole text only. Tests: `t_combonames.py`, `t_push_target.py`.
- **Live hero shows Kalshi's value (#413, #140; display only).** The hero chart is gone (`heroChart`, `wireChart`, `setRng`, `pulseWeek`, `plMoney`,
  `plCol`, `test_heropnl.py`). The big number is "Worth now on Kalshi" with our "If sold now" small beside it; `kalshiNow()` in `live.js` = each open
  combo's `cost` (Kalshi marks a combo at its last trade; includes fees, so it can read a little high) plus each open single's `worth`. `cash_now` and
  valuation unchanged. Result moments (Bought, Sold, Big hit, Approved) have no auto-close: a good result ends on a real `<button class="nice">`
  Nice (44-64px), losses and "Check Kalshi" on OK or Done; bets named by legs (`momName`). A changed score glows its Live row (`.trow.burst`, `S.burst`
  with expiry, off under reduced motion). `btnFail(host,msg,btn)` shakes the button and shows the reason under it (`.berr`, `role="status"`, 15 s,
  `S.berr`/`paintErr()`) for Buy, Buy anyway, Approve, Add; an unknown buy outcome still says "Check Kalshi" and is never retried (rule 8). Tests:
  `test_fun1_ui.py`; `test_motion.py` lost its hero checks.
- **Display polish (#196, #213, #214, #246).** "Change vs paid" keeps its 44px tap area but draws the highlight at text height (24px `::before`).
  The "New version ready" pill sits above sheets (z-index 65, under toasts), has a 44px x (hides it for that version), shrinks to a dot after ~20 s,
  enters softer; a page reloaded for an update fades in (`body.verin`, skipped for reduced motion). `.btn.sm` is 44px tall; "Price it" in Best bets
  opens a folded "More combo ideas"; a tappable toast is `role=button`. Pages open before the first auto-reload release need one manual reload.
  Test: `test_batch_e_ui.py`. Not done: #246 number-roll, settled `#c=` toast, #112 cap message.
- **Leg flip loading (#206).** A row awaiting a flip keeps its size and shimmers (`.lrow.wait`, `lshim` in `build.css`; flat tint under reduced
  motion), text slightly dimmed; `lfold` is gone, `lturn` unchanged. No flip-logic change. `test_flipleg.py`.
- **Small a11y and wording fixes (#455, #437, #435, #438, #313, #304, #283, #307).** "Buying..." rows are `role="status" aria-busy="true"`
  (`test_comeback_ui.py`); the toast is a polite live region (set in `smallwins.js`). After a reprice, focus returns to the card's button and the
  result is read via the never-redrawn `#repLive` (`test_smallwins_ui.py`); `cbTog` fades the Comebacks body over 220 ms (skipped for reduced
  motion). The brake reads "less than holding was worth at the time"; the registry intro is split into What moves / The bar / The brake; a value
  under Changed is not repeated under "Where it stands now". The Selling-at-a-loss row says where "Let it tune itself" is on (`sl_auto` from
  display-only `sl_auto_view()`), "Prefer hedging" no longer prints a fixed "up to 5%". Test: `t_batchf_text.py`.

**Release 142: Inline handlers to data attributes, report-only CSP, delight follow-ups (issues #517, #246).**

**#517.** The Live "Do now" cards (`doNow` in `live.js`: Keep, Cash out, Hedge, Get offer) and the overlap bar's Add anyway
(`ovBar` in `overlap.js`) no longer paste an id or game name inside an `onclick` string. Each button carries it as
`data-t` / `data-game` (escaped with `esc()`) and the handler reads `this.dataset`; same functions, same endpoints, same
guards. `test_onclick_data_ui.py` now taps every one of these with a hostile id and also guards the source.
The hub, web app and login page now send `Content-Security-Policy-Report-Only` (`CSP_REPORT_ONLY` in `combo_watcher.py`).
It is report-only on purpose: the SPA still has hundreds of inline `onclick` handlers (and inline `<script>`), so a policy
that forbids inline script would break the page. The header only makes the browser log what a policy would block, so it
cannot break anything. It already forbids plugins, `<base>` tricks, framing and outside connections; the next step is to
convert the remaining inline handlers screen by screen, then enforce. No enforcing CSP header is sent.

**#246 (items not done in #535).** The panel header's chance-up %, Expected and range carry `data-num` (new `fmtNum` format
`sm` = signed money) so they roll like the amount when `panel_whatif` returns; a tappable toast now gets the press feedback
and tick (`#toast.tap` in the `TAP` selector in `common.js`); a `#c=` link to a bet that is no longer live opens its page
with a calm toast; the sell sheet drops "no sellers" and says "contracts wanted". Left open from #246: the stake-control
rounding, "Rough before 9 AM" (text not found in the code), "expected +$" formatting, the `.sacts` hint taps, and the raw
`get_offer` exception string (server side, touches the sell path). #213 and #214 were fully done in #535 (their issues can be closed).

Tests: `test_queue_hygiene_ui.py`, `test_onclick_data_ui.py`.

**Release 142: Dismiss a hedge card, and clear Moments rows (display only).**

Pete: "There's also no way to clear this hedge notification." The Do-now hedge card ("X: lock in $N with a hedge") had
Details and Hedge only. It now has a third thumb-sized (44px) **Dismiss** button.

**What Dismiss does.** `act hedge_dismiss` (web app, same shape as `selfsell`) calls `hedge_dismiss(ticker)` in the engine,
which writes today's `combo_hedge_dismiss.json` (`{day, items: {combo ticker: {locked, cost}}}`; gitignored by
`combo_*.json`). The combo payload carries `hedge_dismissed`, and `live.js` leaves a dismissed hedge out of Do now. The
phone hides the card at once and puts it back with a message if the Mac could not save.

**When it comes back (one simple rule).** `hedge_dismissed(ticker, hg)` stays true only while it is still the same day AND
neither what the hedge locks in nor what it costs has moved by BOTH 20% (`HEDGE_RE_MOVE`) and $0.50 (`HEDGE_RE_MIN`) since
the dismiss. A new day starts over. Any error or unreadable file shows the card (the safe side).

**Moments rows.** The Moments card (the in-app list of live alerts, including hedge advice) had no way to clear a row.
Each row now has a 44px X; the row's text is remembered for the day in this phone's `localStorage` (`cw_mom_x`, capped at
100), so it stays gone after a reload. The lock-screen push itself is the phone's to swipe away.

**Display only.** Nothing places, cancels or blocks an order: the action is not in `ORDER_ACTS`, takes no app lock and has no
Pause check; `hedge_for` (what the Hedge button, the combo page's hedge button and auto-hedge use) is untouched, and sells and
hedges are never blocked. Hedge pushes and auto-hedge behave exactly as before.

**Spinner over the card title (screenshot).** That ring was the pull-to-refresh indicator (`#ptr`, a fixed overlay centred
70px below the top) caught mid-spin while the page reloaded; it is meant to float above content and clears itself. Not a bug,
no change.

**Tests.** `tests/suite/t_hedge_dismiss.py` (engine: dismiss, persists, small wobble stays hidden, 20%+$0.50 move and a new
day bring it back, hedge numbers unchanged, wiring) and `tests/suite/test_hedge_dismiss_ui.py` (page, 390px light and dark:
button size, card hides, exactly one non-order action, reload, Moments clear).

**Release 142: Buy-idea pushes follow the Smart Buy gate; an unclear order hides an idea only while it may be live (issues #177, #451; #352 already done).**

- **#177 push gate.** `idea_push_ok(sid)` reads the idea's own stored row and asks `smart_buy_ideas_gate`, the same gate the
  Live page uses, whether it would be shown. The combo push ("Buy idea" and "Better price") and the single-game push
  (`single_pass`) go out only if it says yes. Skip-only: it can only hold a push back; the idea card is stored and shown by
  the page's own rule as before. It fails closed (no stored row, any error: no push). Effects to know: a push is only tried when the idea is first seen or improves 5 points, at which moment the shadow has
  no verdict on that exact quote yet, so an under-fair combo idea (under 100% of fair, possible when the league's cut-off is
  below 100%) gets no push at all (it is not deferred; the card still shows once the shadow clears it). A gated idea also
  skips the Notifier's live "idea" event. With Smart Buy off, pregame ideas are pushed as before (in-play ones never reach
  a push, #341).
- **#451 unclear order.** A buy whose answer was lost or unclear (single `check`, combo `check`, the phone's lost reply,
  sent by the page as `why: 'unsure'`) is written with `idea_mark_bought(..., unsure=True)` / `idea_dismiss(bought='unsure')`.
  Such an idea is hidden only for `IDEA_UNSURE_SECS` (2 hours, the span of the order-unsure block; the buy is fill-now-or-
  cancel), and comes back only if the Mac has a read of what you hold built after the unclear order and no older than
  `IDEA_VIEW_FRESH_SECS` (10 min; `MINE['view']` with `MINE['view_at']`, singles and combos, no error) and you don't hold it; a fill shows as held and keeps it off. A definite buy (`ok`) still hides it `IDEA_BOUGHT_DAYS` (3 days)
  and always overrides an unclear mark; an unclear mark never softens a definite one. The order-unsure block on the market
  (`order_unsure`, `rfq_unsure`) and the one-order-per-tap guard are untouched, so no order is ever resent.
- **#352** was already fixed in #357 (#348): `smart_buy_ideas_gate` judges in-play ideas whatever the switch
  (`t_comeback.py`: "even with Smart Buy switched off"). Nothing to do.
- Tests: `t_money_g.py` (push gate for combos and singles, the single path end to end, every unclear-order case).

**Release 142: Buy-idea pushes use the same gate as the Live page.**

**Problem.** Buy-idea pushes arrived but the idea was not on Live. Pushes and the page used different gates: the
single-line push (`line_pass`) had no gate at all (only "starts 5+ minutes away"), and the combo/single pushes used
only the Smart Buy part of the page's filter, failing open when the shadow had not yet written its row.

**Now.** One gate, `idea_push_ok(sid)`, covers all three push paths (`line_pass`, `shadow_pass`, `single_pass`):

- The idea must be on the page's own list right now (`live_ideas`: dismissed, bought, held, started, Smart Buy,
  low-credit and the top-15 cut all apply), and it must be the very quote the push links to.
- The game must start at least 15 minutes away (was 5, and absent for line ideas). No kick time on file: no push.
- Where Smart Buy's dial is active, the shadow's verdict must already be written; before, a missing row let it through.
  That verdict is written every 10 minutes after the idea is stored, so a push held only for it is not lost: it waits
  in a small in-memory queue (`push_idea` / `flush_idea_pushes`) and goes out right after the shadow pass writes the
  verdict, once, and only if the page still lists the idea and the game is still 15+ minutes away. It is dropped if the
  page hides the idea, the game gets within 15 minutes, it waited over an hour, or anything errors. A restart drops the
  queue (a held push is lost, never doubled).
- Anything unreadable or missing: no push (fails closed).
- `line_pass` pushes a given idea once; it re-stores after 2 hours as before, but only pushes again if the price got
  3+ points better.

**Findability.** The push already links to `/#s=<id>`; opening it runs `ideaReveal`, which unfolds the Buy ideas
section and the "N more ideas" list and scrolls to the card. An overlap-greyed idea is still listed (display only),
so it is found the same way.

**Unchanged.** Skip-only: this only holds pushes back. The idea cards, Smart Buy itself, and every buy, sell and
order path are untouched. Tests: `tests/suite/t_push_gate.py`.

**Release 142: Bet-card chip "AT THE BAR" renamed "Ready to sell" (wording only).**

The grey chip on a Live bet card that shows the estimate has reached smart sell's line, but something is stopping the
sale right now (`smart_state` "reached"), now reads **Ready to sell** instead of "AT THE BAR". The green **SET TO SELL**
chip (`smart_state` "go") is unchanged. Changed in `watcher/spa/live.js` and the page check in
`tests/suite/t_mom_shadow.py`. No logic, setting, push text or money path is touched; the push text never used the old
words (the chip text the engine sends, `smart_chip`, is unchanged).

**Release 142: Smart sell reads as one feature: Take profit and Loss cut lines on the card (wording only).**

A pending combo card now shows one **Smart sell** block with two plain lines, both display only (no selling behaviour
changes, nothing is written):

- **Take profit:** the old chip text, reworded with the live numbers: "waiting, win chance 11% is below the 50% needed",
  or, when the offer is what is short, "waiting, offer $1.00 is below the $6.50 it sells at". Field `smart_profit`
  (from `smart_chip`) in `smart_trigger`.
- **Loss cut:** new field `loss_chip` from `stop_loss_chip(t, h)`: "off (this league hasn't earned it yet)" (`smart_params`
  loss is None), "armed at 20% win chance", "waiting for half the game" (the loss guard's `stoploss_params` prog, read
  off each live pick's fresh score), "off (Auto cash-out is off in Settings)", "off (you sell this one)", "off (Smart
  sell is off)", plus "(Pause is on, nothing sells)" when paused.

`smart_chip` text changed ("waiting (needs 50%+ win chance)" gone); the card button is now just "Smart sell" when the
two lines exist (`ssLines` in `watcher/spa/live.js`, `.sslines` in `app.css`). Tests: section K and the updated F
checks in `tests/suite/t_mom_shadow.py`.


#### Games page: sorted by next game (display order only)

**Section:** Screens > Games

Pete: "The games page should be sorted by next game." Order now (all leagues mixed, no money logic touched):

1. **Playing now** (live) first, earliest start first.
2. **Coming up**, soonest start first. A game with no known start time goes after the timed ones.
3. **Finished** at the bottom, most recent first (then "Probably finished", same rule).

Ties break on the ticker, so cards never shuffle between refreshes. The section headings are unchanged.
The Games page has no league filter or tabs, so there was none to keep working.

How: `api_games` (watcher) adds `start_ts` (epoch seconds from the engine's `start_dt`, the same start the game page uses;
null when unknown) and sorts by the same rule; `renderGames` (`spa/games.js`) sorts again with `gameOrder`, so the page does
not depend on the server's order. Test: `tests/suite/test_games_sort.py`.

**Release 147: Games and Build phone polish (display only).**

Gaps found at 390px (before/after shots in `~/dev/wt/screens/polish-games-ui/`):

- Games cards were busy: a big dash where the chance isn't known yet, a loud blue YOURS badge, "$ riding" jammed against the bet chips.
- The board put two teams side by side, so names were cut ("Bosto...", "Den...") and price and fair chance were tiny.
- The combo tray was a bright blue bar with a cut-off sentence.

Changed (markup, CSS and labels only; no pricing, buying, selling, sizing or data code):

- Games card: rounder, quieter header, chance shown as one pill (or hidden when unknown), footer "$X riding" on the left and "Open game ›" on the right.
- Board: one calm card per game, teams stacked with full names, a thin bar under each sized by its fair chance (the number already shown).
- Combo tray: dark card with "YOUR COMBO" (or "YOUR BET"), a plain headline that wraps instead of cutting, 44px buttons.

Not done: a sideways-scrolling chip row (tried; the haptic-switch rules forbid sideways-scrolling strips of switches, tests test_hsw and test_chips_stay), a Moneyline/Total/Spread chip row (we have no bet-type filter; that is a feature), team marks/records, volume in the footer.

**Release 147: Games and Build phone polish, round two (display only).**

Before/after phone shots (390px, light and dark): `~/dev/wt/screens/polish-games-2/`.

Changed (markup, CSS and one client-side filter; no pricing, buying, selling, sizing, limits, gates or data code):

- **Bet-type chips on Games** (`All`, `Moneyline`, `Total`, `Spread`, each with a count). A sideways row that scrolls inside itself, the selected chip outlined, 44px tall.
  It only hides cards you already have, by the kind of bet on them. A chip shows only when a card of that kind exists, and the whole row only when there is a choice.
  The row is added to `HSWX` (sideways strips get no see-through haptic switches, scrolling first, as the game page's tabs do), so `test_hsw` and `test_gtabscroll` keep their meaning; the chips therefore get no see-through haptic switch, so on iOS a chip tap gives no tick (corrected in nomoney-batch-5). No test needed changing.
- Games loading state: a heading placeholder and shimmering card placeholders. One 12px gap between cards (was 14px, the Build board used 12px).
- Build board: each game card's league and start time share one line (was two).

Not done, and what is missing:

- **Team Total chip, and Total/Spread chips on the Build board:** the Build board only carries moneyline sides (`board[].sides`); spread/total prices are not in that payload (`lines` is sent but unused by the page). A real chip row there needs the board to carry those markets: server work, a feature.
- **Team records (e.g. 3-8):** not in the Games or Build payloads. Records exist only in the game page's ESPN summary (`game_detail`, per game, fetched when a game is opened). Needs the scoreboard feed's `record` carried into `sc` / the board.
- **Game volume in the card footer:** Kalshi volume is stored per quote row in the engine's database, but not sent to Games or Build. Needs a field added to `api_games` / the board.

#### Polish 143: hedge card words and a shorter Settings page (issues #572, #574)

**Section:** Live (Do now hedge card), Settings

Display and wording only: nothing about buying, selling, sizing, hedging or any setting's value changes.

- **#572 hedge card.** The card used to show Offer now, Holding is worth, "Let-it-ride line" and You paid, which read as
  look-alike dollar figures. The hedge card now shows four named numbers: Hedge costs, Locks in, the cash-out offer (or
  "Likely cash-out" when it is an estimate) and You paid. It also says plainly: "Dismiss hides this for today. It comes back
  if the hedge price or the amount it locks in changes by 20% and at least 50¢" (the real rule, `HEDGE_RE_MOVE` and
  `HEDGE_RE_MIN`, unchanged). The jargon "Let-it-ride line" is gone everywhere on Live: the number is "Sell at" on the Do now
  cards and "sells once the offer reaches $X" on a combo row.
- **#574 Settings length.** Every long explanation under a setting (toggles, sliders, Selling at a loss) now shows two lines
  with a **More** button. The rest of the text is still in the page, so Search finds it, and tapping More never flips the
  setting. On a phone the default page goes from about 3,900px to about 3,400px, and with every section opened from about
  12,800px to about 11,000px (Cash out & hedging 4,050px to 2,730px). The sections already fold (#212), and the Haptics test
  card was left alone.
- **Already done on develop, no change here:** #195 (the hero pill is `data-still` when only an estimate backs it), #196 (the
  switch's highlight is drawn 24px tall inside the 44px hit area, #535), #438 (Comebacks panel slides closed), and #518 items
  1 to 3 (no "recommended" beside a red profit, exit-route log names legs by team, "based on how your past bets did, before
  fees"). Item 4 of #518 (a single's break episode never closed) is the separate #316 item 1 and is not touched.
- **Tests.** `test_hedge_dismiss_ui` (numbers named, comes-back sentence, no let-it-ride), `test_settingsfold` (More opens the
  text and never flips a switch), `t_mom_shadow` and `test_singlesell_ui` (new wording).
- Screenshots: `~/dev/wt/screens/polish-143/`.
