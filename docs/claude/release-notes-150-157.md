# Releases 150 to 157 (UI motion, polish, Kalshi account reads)

_Moved verbatim from `CLAUDE.md` (the product section). Per-release notes for releases 150 to 157: button feedback, faster refresh, motion packages, polish rounds, account read fixes. Index: `CLAUDE.md`._

**Release 150: Button feedback follow-ups (UI only).**

Three fixes to `watcher/spa/press.js` after the Opus review of the button-feedback change. No request body, endpoint,
amount or server code changed.

1. One Cash out / Place hedge at a time per combo, even if the sheet is closed and reopened from the Live card while the
   first is still pending. `S.fbFly[ticker]` is set when the request goes out and cleared when the answer arrives or the
   request fails. `sell()`, `hedge()`, `fbSell()` and `fbHedge()` check it and show "still going through" instead.
2. A refusal that arrives after the sheet was closed or replaced now shows as a red toast (the button is no longer on
   screen). Unclear outcomes still open the Check Kalshi sheet.
3. Only the Mac's known refusal messages show red. Any other `ok:false`, including "That didn't work: <error>" (which can
   mean the outcome is unknown), is treated as Check Kalshi.

Tests: `tests/suite/test_buttonfeedback_ui.py` covers each case for both Cash out and Place hedge.

**Release 150: Button feedback (visual only, haptics-independent).**

With haptics off, every button that moves money or state now shows the same sequence on screen:
pressed (instant darken/scale), then pending (spinner, "Buying…", disabled, aria-busy, width locked so nothing jumps),
then a result: green check, red "Didn't go through" with the reason in plain words, or amber "Check Kalshi" when the
answer is unknown. An unknown answer is never shown as Bought/Sold/Hedged and never offers a blind retry (rule 8).

New files: `watcher/spa/press.js` (helper: fbPend / fbEnd / fbIdle / fbKind / fbNote, hidden `#fbsr` live region) and
`watcher/spa/press.css`. No request body, order logic or server code changed.

Buttons covered: Buy (build), Buy idea, Long-shot buy, Buy straight, Sell straight, Cash out, Place hedge, Move money
between pots, Panel approve/add, Restart panel, Stop panel.

New guards (a second tap while pending does nothing): Cash out, Place hedge, Restart panel, Stop panel. Existing guards
(S.buying, S.ibuy, s.sending, S.pSend, S.lsBusy) are kept and tested.

Behaviour changes worth a look in review: Place hedge no longer closes the sheet before sending; a Panel request timeout
now reads as "may or may not have gone through" (check) instead of a plain failure; a bought idea now ends on the Bought sheet.

**Release 150: Faster browser refresh (issue 21, package 1).**

Browser-only pacing change in `watcher/spa/` (`common.js` constants, `boot.js`, `moments.js`). Nothing in the watcher,
`game.js`, `games.*`, buy/sell logic or any external API is touched; the browser still only calls our own server.

- `TICK_GATE_MS` 1500 (was 4000): a stream "tick" refetches Live/Games when the last load is over 1.5 s old.
- Fallback poll every `POLL_EVERY_MS` 5000 (was 12000). It skips when the last load is under `POLL_SSE_SKIP_MS` 30000
  while the stream is up (unchanged), or under `POLL_NOSSE_SKIP_MS` 4000 when the stream is down (was 30000 only when up,
  so a down stream polled every 12 s). A hidden tab never polls (floor unchanged).
- Returning to the tab reloads Live or Games (was Live only) if the last load is over `FG_RELOAD_MIN_MS` 5000 old.
- Game-page redraw gate (4 s, `game.js` package) and server cadence are not changed here.

Test: `tests/suite/t_spa_refresh.py` (exact values and where each is used).

**Release 150: Faster game page (package 3).**

Browser-only pacing change for the open game sheet (`watcher/spa/game.js`, constants in `common.js`, one gate in `moments.js`).
The browser still only calls our own server. Server pacing (the 36/min, 4 s score pacer), engine score ages, `game_detail`
`max_age` and all buy/sell code are untouched, so ESPN and Kalshi volume cannot rise from this change.

- Stream tick redraws an open game after `GAME_TICK_GATE_MS` 3000 (was 4000).
- Fallback timer runs every `GAME_POLL_EVERY_MS` 2000 and redraws if the last draw is over `GAME_POLL_SKIP_MS` 3500 (was 5500).
  A hidden tab never polls.
- Returning to the tab with a game open redraws at once if the last draw is over `FG_RELOAD_MIN_MS` 5000 (the same gate Live and Games use).
- The existing "Updated / Prices ... scores ..." line on the game sheet greys (class `old`) after `GAME_STALE_S` 20 s (was 60 s) so stale data is visible.

Test: `tests/suite/t_game_refresh.py`.

**Release 150: Faster server cadence (faster-updates plan, package 2).**

Display freshness only. The web app's Live snapshot is now rebuilt every 5 s while a game is on (was 8 s) and its ESPN
score cache is 5 s (was 8 s); idle stays 30 s. Constants at the top of `watcher/combo_watcher.py` (`LIVE_FAST_SECS`,
`SCORES_FAST_SECS`, `SCORES_FLOOR_SECS` 4, `SCORES_BACKOFF_SECS` 8, ...). When a Live rebuild finishes the web app
publishes an extra `tick` on the BUS (at most one per `LIVE_TICK_MIN_GAP_SECS` = 2 s) so open pages refetch when data is new.

Rate-limit safety: `ScorePacer` wraps the web app's `fetch_scores`. Never faster than 4 s by default; at most
`SCORES_CALLS_PER_MIN_CAP` (36) ESPN scoreboard reads a minute across leagues (over it the cached copy is served);
after 2 failed reads in a row (error, no new timestamp, or an empty board after a non-empty one, which is how a 429 looks)
the age falls back to 8 s and doubles per further failure up to 60 s; one good read resets it. Kalshi account reads are
unchanged (the account cache is not touched); public market reads and live-kick reads rise about 1.6x with the faster cadence.

Never touches: the watcher engine's `E.SCORES_MAX_AGE` (8 s), `SL_FEED_AGE`, `LIVE_SCORE_AGE`, `SINGLES_SELL_AGE`, any
`max_age=0` guard read, buy/sell/stop-loss logic, Pause, caps, rule 8.

Test: `t_server_cadence.py`.

Review follow-ups (tighten only): while backing off, the score age is the longer of the normal age and the back-off (an idle board stays at 30s); failures are counted per league so a good read in one league cannot reset another; a failed read is never retried outside the pacer, the cached copy is served instead.

**Release 150: Field motion (package M1).**

The in-game field strip now moves. Display only: nothing here reads or changes a price, bet, cap, Pause or rule 8.
New files `watcher/spa/field.js` and `field.css` (listed in `MANIFEST.json` after `game.css` and `game_tabs.js`);
`game.js` and `game_tabs.js` are untouched: `field.js` wraps `gameAfterPaint`, `pbpRefresh` and `pbpFx` at load and
swallows its own errors.

- Ball and arrow glide from the old spot (a long gain hops in an arc); the drive trail grows in the team colour; the
  first-down line slides and locks in; touchdown, field goal, safety, turnover, possession-change and red-zone moments
  (banner, colour wash, end-zone pulse, ghost ball, uprights, crowd twinkle); richer team-coloured end zones; new
  play-by-play rows slide in (30 ms stagger, at most 6) and scoring rows pulse their rail.
- Honest motion: events fire only between two real consecutive snapshots (not after a gap over 90 s, not after a stale
  one, not when live and replay switch). The live dot pulses only while the game is live AND the feed is fresh; stale is
  a grey still dot. Reduced motion, a hidden tab or a stale feed means the final state only; loops pause offscreen.
- Only transform/opacity (WAAPI `translate`/`scale`), no layout shift, taps never delayed, numbers always final.
  Tokens from polish E are not merged yet, so durations use local values.

Tests: `t_field_motion.py` with `fixtures/field_replay.json` (exact values for yard-to-position, first-down line,
event classification, drive trail, glide kind, the animate-or-snap decision).

**Release 150: Live motion (package M2).**

Display only: nothing here reads or changes a price, bet, cap, Pause or rule 8. All of it lives in `watcher/spa/live.js`
(one small block at the end, called once from `renderLive` inside a try/catch) and `watcher/spa/live.css`. Only transform and
opacity animate, on the `--dur-*` tokens, and every block has its own reduced-motion rule.

- **Honest live dot.** The Live dots (hero and on in-play leg chips) pulse with a spreading ring only while the feed is fresh and
  the tab is visible. A stale feed (older than 60 s, network down, live link dropped) turns them grey and still. A hidden tab
  pauses them.
- **Leg hit.** When a leg turns into a win between two real consecutive refreshes, its chip pops once and a green ring spreads
  from it. A leg that turns into a loss only dims once (sober, no shake, no red flash).
- **Combo win and loss.** A combo that just won gets a gold sheen across the row (twice) and its verdict pill pops. A combo that
  just lost fades in grey, nothing else. A combo that first appears already settled is not celebrated.
- **Hot combos.** A pending combo whose real Kalshi offer is 80% or more of what it pays (or one flagged as a moment) gets a slow
  soft sheen while the feed is fresh. At most two rows at once, closest to paying first; estimates never count.
- **First paint.** Leg chips settle in 30 ms apart after their row (first six), on the first paint of the tab only.
- Existing and untouched: number roll on worth-now and the offer (`rollNums`), row stagger, `.fl-up/.fl-down` flashes.

Honest motion: moments fire only between two real snapshots (not after a gap over 90 s, not when the earlier one was stale, not
while hidden, never with reduced motion). Numbers are always final in the DOM.

Tests: `t_live_motion.py` (exact values for the hit/miss/win/loss diff, the gate, and the hot-combo rule).

**Release 150: Motion M3: Games tab, game sheet, Results.**

Display only. Nothing here touches a price, bet, cap, Pause or rule, and nothing fetches. New `watcher/spa/motion3.js` and `motion3.css` (last in their lists) wrap `renderGames`, `renderResults` and `paintGame`; each hook is in try/catch so an error leaves the page as drawn. Only transform and opacity animate, on the `--dur-*` tokens.

- **Honest motion.** A moment fires only between two real consecutive pictures: never on the first paint, after a gap over 90 s, after a stale picture, on a stale feed (page `.old` threshold, 60 s), in a hidden tab, or with reduced motion. Stale or hidden also hides the "+N" chips and pauses running animations.
- **Games tab.** A live score that goes up flips its digits and a "+7" rises off it (green for your side, grey for the other). A win-chance move of 3+ points shows a "+8 pts" chip; 10+ also sweeps a highlight across the bar. The bar is now a transform (`scaleX`, `data-m3b`) that eases from its old value, not a width. A card that just finished gets a win pop or a slow loss dim and keeps a calm tint (win) or dim (loss); spread and total cards are left plain. First paint or skeleton-to-content: cards rise in six at a time, 30 ms apart, and content fades in over a skeleton (the skeleton is never copied, so nothing is on the page twice).
- **Game sheet.** The scoreboard digits flip with a "+N" chip (`data-still` keeps the number roll off them), the win-chance number gets its move chip and a pop on a 10+ point move; first open staggers the KPI tiles and fades the chart in.
- **Results.** Numbers keep the existing roll; a real profit also pops the P/L figure once it has landed. Profit bars grow from their baseline, history rows settle in 30 ms apart, a winning row gets a thin green underline, a loss just fades.
- Tests: `t_motion_m3.py` (pure logic under node: gate, score and chance moves, final tone, diff gating, bar slide, stagger, tone, count text).

**Release 150: Celebrations, pull-to-refresh, boot and page transitions (package M4).**

Display only: nothing here reads or changes a price, bet, cap, Pause or rule 8; it fetches nothing.
New files `watcher/spa/motion4.js` and `motion4.css` (last in the css order, `motion4.js` before `moments.js` in
`MANIFEST.json`); `moments.js` and `boot.js` call into it. `live.js`, `build_cards.js`, `games.*`, `game.*`,
`results.*`, `common.js` and every money or server file are untouched.

- **Wins celebrate.** A big hit gets two confetti bursts (40 then 24 pieces, seeded, three shapes, drift and spin),
  a gold shimmer sweeping the payout, sparks leaving the number, and the label and profit chip rising in turn. A
  combo that wins gets one 32-piece burst; a sale at a real profit gets a small 18-piece burst, sparks off the check,
  and a soft glow on the amount and profit chip.
- **Losses stay sober.** A flat or losing sale gets no confetti and no sparks: a slower, opacity-only fade and a grey
  check or dash, no spring and no colour alarm.
- **Pull to refresh.** A halo ripples while the refresh really runs, the check pops when it lands. If the Mac link is
  down when it ends, the check becomes a grey dash, so the gesture never claims fresh data it did not get.
- **Boot.** The app opens under a brand-mark cover (painted by `<body>` on the first frame, so no white flash). It
  lifts once the first load finishes (held at least 0.45 s, gone by 1.5 s at the latest, and by itself after 2.4 s
  even if the script never runs), and the header settles in. It never blocks a tap.
- **Page transitions.** On a tab change the first six blocks rise 30 ms apart (never on a refresh); the browser's
  cross-fade is a quick fade-out and a rise; the chosen tab pops.
- **Rules kept.** Only transform and opacity (plus glow shadows on small elements), tokens `--dur-*`, `--elev-*`,
  `--ease`, `--out`, `--spring`. Reduced motion gets the final state only (no splash, no confetti, no stagger). Loops
  pause when the page is hidden; confetti is capped at 40 per burst and 64 on screen and removed when done, and
  skipped on a hidden page. `common.js` poll timing (#674) is not touched.

Tests: `t_motion_m4.py` (seeded confetti plan and caps, win/flat/loss tone, burst sizes, the motion gate, the
pull-to-refresh ending and the splash timing).

**Release 150: Polish A: Live / Your Combos (display only).**

Pete: the app is nowhere near Kalshi-level mobile polish. This is the Live tab's share (`watcher/spa/live.js`, new `live.css`
in `MANIFEST.json`, `tests/suite/test_polish_a_ui.py`). No money logic changed: no seller, buyer, threshold, guard or
endpoint is touched; only what is drawn.

- **Auto cash-out off is said once.** `autoNote()` draws one quiet note above Your combos ("Auto cash-out is off. Nothing
  sells on its own; offers below still update." plus a 44px Settings button) when `live.auto_sell === false` and something is
  riding. While it is off, a card hides its "Smart sell - off in Settings" chip (`ssChip`) and the "Take profit / Loss cut" lines
  (`ssLines`). A bet set to "I'll sell it" keeps its chip. With the switch on nothing is hidden and there is no note.
  The engine still sends the same `smart_profit` / `loss_chip` text; the page just does not repeat it.
- **One money rule on Live.** `lm()` (amount) and `lsm()` (signed change) always show cents ("$2.00", "$54.00", "$1,234.50",
  true minus "−$0.37", never "-$0.00"). Every card, single row, the hero, Do now and the settled pill use them, so the numbers in a row
  share decimals. The number roller gets two formats (`'lusd'`, `'labs'`) added to `fmtNum` from `live.js`, so a rolling cell
  does not snap back to `$13` when it animates; `common.js` is untouched (swap to the foundation helper if it lands).
- **Card hierarchy (phone).** Worth now leads (big, with its change on one line, "Offer now" for a real Kalshi offer,
  "Worth now" for an estimate), the chance sits beside it, what it paid and what it pays are the quiet second row, the next
  event line stays under the name. CSS only (`live.css`, grid order); the markup keeps the table order for the desktop table.
- **44px taps** on the filter chips (now one horizontally scrolling row), settled-filter chips, section toggles, the % / $ switch,
  the Smart sell chip, the card's action buttons and the new note's button.
- **No jumps, skeletons not spinners.** First paint shows three card-height skeleton blocks (`liveCardSkel`); asking Kalshi for an
  offer shows a shimmer pill instead of a spinner and the Ask button keeps its width (`.askb`).
- **Not done here (other packages own them):** type/space/radius tokens, shared freshness pill and the shared money helper
  (foundation), section header redesign (`ideas.js`).
- **Tests:** `test_polish_a_ui.py` compares exact strings for `lm`/`lsm`/roller formats, the settled pill, the note (once, off
  only), hidden chip/lines, the labels and numbers of an estimate, real-offer and cashed card, the skeleton and Ask button, and
  at 390px light and dark: one note, no "off in Settings" anywhere, taps >= 44px, worth-now above paid, no sideways scroll.

**Release 150: Polish D: Build and Settings chips, calmer phone Settings (display only).**

Changed (looks only; no setting, value, switch, save or Mac action changes, every control is still reachable):

- The Build league chips, the Build lines-type chips and the Settings sport chips were 32px tall and wrapped to three rows (about 215px above the
  content on Build). They are now one sideways row (`.chips.chrow`, in `build.css`): 44px chips, 8px gap, a 28px fade at the right edge, and the
  chosen chip scrolled into view (`chrowFit()`, scrolls the row only; Build keeps the row's scroll across redraws). Build's chip row went from about 205px to 48px.
- Settings jump chips are 44px tall. On a phone the grid's 32px gap no longer stacks between the title, Mac line, search and chips (`.set{gap:0}`
  under 1100px) and card spacing is 12px (8px when folded).
- A folded Settings section now keeps its one-line summary under the title (ellipsis), next to the existing "N of M on" badge.
- The Mac line, when its status can't be read, is grey (not the red alarm dot) and says "status can't be read right now".
- Not changed here: `app.css` tokens, `common.js`, `motion.css`, `chrome.css`, `haptics.js` (package E). The Settings search, jump chips, folds and
  the Build and Settings skeletons already existed (#212), so nothing was added there. The Knobs card already used 44px chips.
- The chips carry `data-hsw="0"` (no iOS tick switch), like the game tabs and Settings jump chips, so a sideways drag that starts on a chip still scrolls the row.

Tests: `tests/suite/st_polish_d.py` pins the exact CSS and markup values above; `test_settings_scroll` no longer expects switches on the sport chips.

**Release 150: Games tab and game sheet polish (package B, display only).**

- Game cards: one "Your pick" tag in the card header (not on the team row), team names clamp to two lines, scores are tabular and right-aligned, the empty chance row still keeps its height (kept from #664), bet chips stay on one row (two chips, then "+N"), section headers are 44px tall with plain helper text, bet-type chips are 44px.
- States: a loading skeleton (`aria-busy`) while games load, a plain "Games didn't load" card with Try again, and empty states ("No games to watch yet", "No games for this bet type" with Show all games).
- Game sheet: a friendly "This game didn't load" (Try again) or "This game isn't on the board" instead of "Game not found"; tabs are 44px; small labels are at least 11px; numbers are tabular; the buy bar is opaque, pinned, has safe-area padding and a one-line note that the price can differ slightly from the chance above; buy buttons carry a spoken label.
- Not done: a skeleton on tab switch (the tab data is already loaded, the swap is instant). `scoreboard.*` is the Results profit scoreboard (another package) and was left alone.

Tests: `tests/suite/test_games_polish.py`; `test_gamecard_opp`, `test_makeover2` and `t_nomoney_batch5` updated for the new markup.

**Release 150: Results screen polish (display only).**

Changed (no computed number changes, only how they are shown):

- The top tiles are now the profit or loss number first and largest, with "3 settled combos" under it (it used to wrap to three
  lines), then four equal tiles: Return on stake, Best result, Won, Cashed out ("Won - cashed 1 . 1" was cryptic).
- One money format on Results: dollars and cents always (`$9.40`, `$54.00`, `$1,234.50`), a sign only on a profit or loss.
  Win is green and loss is red everywhere, including Return on stake and the history rows.
- History rows lead with the Result, then Paid and Got back in aligned columns. The filter chips, sort menu, Day/Week toggle and
  What's working tabs are 44px tall.
- Loading shows a matching skeleton (one tall tile, four small). With nothing settled the tiles are hidden instead of showing zeros.
- The profit tiles no longer roll their money number (the roll used the old rounding); percent and counts still roll.
- The cut-losses explanation (#570) was already shortened on develop; left as is.

Tests: `tests/suite/test_polish_results.py` (exact strings, 44px, skeleton, empty state).

**Release 151: Check Kalshi lock and Sold cents (#695 item 4; client only).**

Client only (`press.js`, one guard each in `live.js` and `common.js`). Request bodies, endpoints, amounts and cids are unchanged:
Cash out still sends `{a:'go',t}` and Place hedge `{a:'hedgego',t}`.

- When Cash out or Place hedge ends on "Check Kalshi" (lost reply, timeout, non-JSON, a "may or may not" message, or no check mark),
  that ticker is locked for 90 seconds. Reopening Cash out or Place hedge for it (sheet, Live card or combo page) shows the
  "Check Kalshi" card instead of a sheet, and sends nothing. The label has no countdown.
- It unlocks after 90 s (checked when used, no timer), or as soon as a fresh Live read (`load('live', true)`) shows the position
  changed (cost, payout or hedge-done differs from just before the request). A combo merely missing from a read keeps the lock (fail closed).
- Only that ticker locks. A confirmed success or a plain refusal never starts the lock. The old in-flight flag still clears in `finally`.
- The Sold label shows cents ("Sold · $12.50", "Sold · $40.00").

Tests: `test_checkkalshi_lock_ui.py` (new); `test_buttonfeedback_ui.py` clears the lock between cases.

The Live card's Cash out / Hedge buttons look normal while locked; a tap shows the Check Kalshi card (chosen to keep the change small and in one place).

**Release 151: Timing log outside odds.lock (#649; record only).**

- #649: the buy-timing log (record-only) no longer runs inside `panel_settle` or inside panel_loop's `with odds.lock`
  block. The only caller is shadow_loop, right after its `with odds.lock` block is released. Its ledger read is limited to
  the tickers the bets need (read in chunks of 400) instead of the whole ledger. The pl/fees/stake refresh was already
  fixed in #662. No order, size, limit, brake or sale changed. Closes #649.
- #648 and #647 skipped (need Pete's decision, see the comments on each issue).
- Test only: t_sbaccel's 5-hour game lead crossed UTC midnight after 19:00 UTC and failed every evening; the lead now stops at midnight.

**Release 151: In-game field, round 2 (package M5).**

Display only: nothing here reads or changes a price, bet, cap, Pause or rule 8; it fetches nothing. Only
`watcher/spa/field.js` and `field.css` changed (game.js, game_tabs.js, game.css and every money or server file are
untouched; the strip is still drawn by `fieldStrip()` and decorated by `Field.update`). NFL only: the app has no court,
rink or diamond view for basketball, baseball or hockey, so there is nothing to animate there.

- **Ball arc.** A play of 15 yards or more flies in an arc (8 to 20 px high, half a pixel per yard) with a spin, and a
  shadow stays on the grass and shrinks while the ball is high. Shorter plays still slide.
- **Gliding markers.** A thin line-of-scrimmage line sits under the ball; it and the gold first-down marker (now with a
  knob) glide to their new spot instead of jumping. On a change of possession they fade in at the new spot.
- **Possession arrow** swings around (old way for an instant, then the new way) on a turnover or a change of ball.
- **Red zone glow** on the attacked end zone's last 20 yards, and a soft glow in the offence's colour on the end zone
  being attacked. Both are static, and breathe only while the game is live and the feed is fresh.
- **Team end zones**: stripes in the team's alternate colour and a shade toward the outer edge.
- **Scoring burst.** A TD sends 24 seeded particles out of the end zone in the scorer's colour (a field goal 14), with
  the existing wash, banner, ball flight and uprights. **When the other team scores** (the opponent of the pick on this
  game; no pick side on a game total) it is sober: a quiet grey tag, no wash, no crowd, no burst, no end zone pulse (the
  ball still flies so the play is shown). A turnover or change of ball that favours the opponent is grey too.
- **Down-and-distance chip** rolls in: up for the next down, down with a small pop for a new first down, a fade for any
  other change; the ball-spot text slides in.
- **Crowd band** along the bottom of the grass swells twice (team colour) when the win chance moves 4 points or more
  toward the pick between two consecutive fresh snapshots, bigger for a bigger swing (full at 20 points); a swing against
  it is one slow grey dip.
- **Rules kept.** Transform and opacity only, `--elev-1` for the knob. One-shot motion only between two real
  consecutive snapshots (not after a 90 s gap, not while stale, not across live/replay); every loop is under
  `.fxlive`; loops pause when hidden or offscreen (`.fxpaused`); reduced motion gets the final state only.

Tests: `t_field_m5.py` (arc height, pick side and tone, swing, chip change, seeded capped burst, consecutive rule, loop
gating and the sober branch). Existing `t_field_motion.py` and `test_fieldstrip.py` still pass.

**Release 151: Polish round 2 (#695, #697 client side; display and motion only).**

Display and motion only. No buy, sell, size, poll timing or server code changed. `field.js`, `field.css`, `common.js` and `press.js` untouched.

**Audit (390x844 phone, Live, Build, Games, game sheet, Results, Settings) and what changed:**
1. (Dropped) Games cards with no win chance keep their empty chance row on purpose so card heights match (existing page tests require it).
2. Games bet-type chips were clipped sideways; they now scroll with the edge fade (`.chips.scroll`).
3. New `motion5.js`/`motion5.css`: a hairline and soft shadow under the top bar once the page has scrolled (IntersectionObserver on a 1px sentinel; no scroll listener, nothing runs while hidden).
4. Switches (`.tg`): spring on the knob and a stretch while pressed.
5. Number flash: a gain lifts a touch; a loss is a short dim, no glow.
6. Sheets leave faster than they arrive, the backdrop blurs slightly, accordions fade as they fold.
7. The success check pops; segmented buttons ease between states.
8. Full auto rows ("Confidence" and its value) no longer run together (`.mini` gap, right-aligned value).

**#695 fixes:** game motion stops going stale at 20 s like the game feed (`staleLimit` in `motion3.js`, was 60 s); a lost reply on a panel tap says it may or may not have gone through and asks to check; the Sold sheet treats a $0 sale as break-even (neutral, "Closed", no tick or confetti).
**#697 client side:** leg scores escaped in `legTag`; `Motion4` calls guarded; `hedge()` guards a missing combo; dead `off` flag removed from `ssChip`.

**Deferred:** #695 item 4 (keep Cash out / Place hedge locked 90 s after an unknown answer) and the Sold label showing cents: money-request behaviour in `press.js`, needs its own reviewed PR. Left for the field builder: `field.js` stale/hidden items. Not done: `rollNums` hidden-tab gate (in `common.js`), `fbEnd` iOS haptics after an await, #697 server items.

Tests: `t_polish_r2.py`, `t_motion_m3.py` (stale limits).

**Release 151: No-money cleanup, queue batch r6 (timing report and test tightening).**

No-money cleanup from backlog queue 5. No trading code changed.

- `tools/timing_report.py --prod` now asks for up to 1000 rows (`--limit N`, was the 200-row default) and drops only real
  `{"error": ...}` lines instead of any line containing the word "error" (#651 part i).
- `t_timing_log` is tighter: it fails if the buy-path functions it guards are renamed, and checks that `timing_log_pass`
  is called from one place only (#650 part f).
- #650 part g (a stop-loss step UP test) already exists in `t_autopilot_633b`; noted on the issue.
- Skipped: #648, #647, #649 (money paths), #64 and #148 (large screen work in settings.js/build.js, areas under visual polish).

**Release 152: Score pacer counts ESPN 429s as bad reads (#694; display only).**
The score pacer's back-off (8s, doubling to 60s) never started after ESPN 429s. A 429 was saved as an empty board
with a fresh timestamp, so the pacer saw bad, good, bad, good and never reached two bad reads in a row.

- **Fix.** The engine's `fetch_scores` now records whether ESPN hit a 429 or 5xx (404/400 are not back-off reasons) (per thread, `SCORES_TLS`). The
  server pacer counts a read as bad when that flag is false, using a small `score_read_good` helper. The saved board
  is unchanged, so every other reader sees exactly what it saw before.
- **Unchanged.** 4s floor, 36 reads a minute across leagues, engine loop age of 8s. Reads with an explicit `max_age`
  (`_game_over`, `live_side_fair` and every other trading guard) still bypass the pacer entirely and are never slowed.
- **Tests.** `t_server_cadence.py` covers two and more 429s in a row backing off, a real empty 200 staying good, and
  the explicit `max_age` bypass.

**Release 152: Autopilot follow-ups (#645 partly, #682, #683; tighten-only).**
- #645 (partly): the open-slot evidence pre-filter no longer spends room on a bet that would not fit (it records evidence only; buys nothing). Skipped: flooring an old smart.json's stop-loss numbers at the start. It would change live loss-guard values that t_knobs and t_knobpr567 deliberately keep (a league's own value counts) and must match stoploss_params; commented on the issue. Issue stays open.
- #682: the Back to start card fails closed when the exit-knob file is damaged (`_ap_knob_braked(None)` now checks the file on disk), so it no longer shows Reset as allowed. Display only; the write already refused.
- #683: the weak `and ... or` asserts in t_autopilot_drift.py are parenthesised so they check the real condition.
- #665: the note() re-read, the smart-sell league brake on exit-knob resets and the raw caution check were already shipped in #676. Left open: `_event_day_ok` UTC-10h (watch skip counts; changing it would widen what is bought) and the issue stays open.
- Skipped: nothing that loosens a live value or moves money was changed.

**Release 152: Build, Settings and self-tuning motion (package M6; display only).**
Display only: nothing here reads or changes a price, bet, stake, cap, Pause, setting or rule, and it fetches nothing. New files
`watcher/spa/motion6.js` and `motion6.css` (listed last in `MANIFEST.json`) wrap the page's own functions after they run
(`renderBuild`, `renderSettings`, `renderResults`, `pick`, `stkSet`, `setv`, `saved`, `sShow`, `segInd`) and swallow every error, so
the page stays as drawn. Small edits: `build.css` (the confidence meter is a transform now), `build.js` and `build_cards.js`
(`data-m6e` spans around the expected-return and edge numbers). `press.js`, `common.js`, `field.*` and every server or money file are untouched.

- **Build.** Cards spring in (first six, 30 ms apart). Expected-return and edge numbers roll to the new value only between two real
  values: a gain lifts a little in green, a drop only dims (no colour alarm). The confidence meter fills from the left on first paint
  and refills from its old level when it moves. Adding a pick sends a dot flying in an arc to the slip bar, which pops on landing. The
  stake amount ticks up or down with the step, and the stepper buttons press in. Skeletons shimmer by a moving sweep (transform)
  and content fades in after them; empty states ease in.
- **Settings.** Opening or closing a section slides the sections below by FLIP (timed by the measured height, 180 to 420 ms) while the
  opened body fades and rises; skipped while searching. The segmented control's thumb slides by transform. A switch flip sends out a
  ring (green on, grey off). A changed setting's row gets a short colour wash. The Saved label gets a ring and a popping tick; Not saved
  just settles, no shake.
- **Self-tuning cards.** Each change row gets a small arrow in a neutral colour (a step is not a win or a loss) that nudges once when
  first seen; a new change gets a wash. A knob with two or more real changes gets a sparkline of its values that draws in (never drawn
  from fewer than two steps). The Undo chip pops once for each new thing it can undo.
- **Rules kept.** Transform and opacity only, tokens only (`--dur-*`, `--spring`, `--elev-2`, `--s*`). Reduced motion gets the final
  state only. Nothing animates while the page is hidden, and the shimmer pauses (`html.m6hide`). Nothing implies live data when the
  link is down (rolls snap). Wins are celebrated, losses sober.


Tests: `t_motion_m6.py` (exact-value tests of the pure logic under node, css and manifest checks).

**Release 153: Polish round 3 (display only).**
Results, Your Combos, notifications, empty/loading/error states and sheets got the same care as Build and Settings.

- **Pressed and working buttons:** a press is held at least 130 ms so a quick tap still shows; a busy button stays solid with a slow light sweep instead of going grey; summaries, section heads, ghost buttons and the +/- steppers have 44 px hit areas.
- **Empty, error, loading:** empty icons pop in once; the error card is an alert that settles in calmly (no shake); skeleton cards cascade in 30 ms apart.
- **Calm numbers:** numbers no longer roll or flash when the feed is over 60 s old, the link is down or the page is hidden (`calmNow` in `common.js`), so nothing looks live when it is not.
- **Results:** with no scoreboard history but older totals, the scoreboard is one compact line instead of a full hero above the numbers.
- **Live:** the status line (for example tennis "serving") wraps inside its column rather than running under the HOLD pill; the legend and "Change vs paid" bar share one spacing rhythm.

Files: `watcher/spa/polish3.css` (new, in `MANIFEST.json`), `common.js`, `scoreboard.js`. Test: `t_polish_r3.py`. No buy, sell, size or Pause path is touched.

**Release 153: Leftovers (#708, #709 part, #710 part, #717 part, #712 minor; display, wording and test only).**
No order body, amount, sale timing or full-auto limit changed.

- **#712 minor:** the knob-reset refusal in `_ap_reset_why` says "Smart sell's saved numbers file is damaged and needs repair" when the
  knob file can't be read (`_ap_raw_knobs()` false), instead of "own brake is on". Same fail-closed refusal; only the words differ.
- **#708:** the Sold sheet (`moments.js`) has a break-even sentence and shows "Amount unknown" when both amounts are missing.
- **#709:** `liveState` no longer undoes the offscreen pause (`dataset.off`); a game-total pick is sober (no TD cheer for an Under);
  the switch press animates `scaleX` not `width`; `.seg button` no longer transitions `box-shadow`.
- **#710:** Hedge button uses `data-t` and `this.dataset.t`; stray space in the `ssChip` class removed.
- **#717:** `t_polish_r2` compares motion5 to motion6 properly. The idea of `fetch_scores` keeping the last board on a 429/5xx was
  dropped: it changes what the buy/sell gates see, so it needs a decision (filed as its own issue).
- Skipped on purpose: #707 (the lock before-snapshot and server lock change when Cash out/Hedge taps are allowed), dimming
  locked buttons (#710), the #645 pre-filter test and the motion6 items (#717). Left for the field builder: the truncated folded
  note in this file about `field.js` stale/hidden items.
- Tests: `t_leftovers_r153.py`, `t_polish_r2.py`, `t_server_cadence.py`.

**Release 153: Backlog round 154 (#697, #681, #684, #695 leftovers; display, wording, log and test only).**
No order body, amount, sale timing or full-auto limit changed.

- **#697:** `ScorePacer` counts are now under a lock. The Build loop reads live scores longest-unread league first, so the 36/min
  ceiling does not always starve the same league (default-age reads only; every trading guard still passes an explicit max_age
  straight through). The "Faster server cadence" paragraph above carries the matching wording change about Kalshi reads.
- **#681/#684:** the Full auto card says why it stopped buying under the $2 minimum of loss room ("Taking a breather ..."). The view
  carries `loss_room` and `loss_room_min` for display only; buying still calls `_fa_loss_room` itself. `timing_log_pass` skips one
  bad older panel row instead of ending the fee-share count. A test pins `FA_LOSS_MARGIN >= 0.10`.
- **#695:** field motion goes still at `GAME_STALE_S` (20 s) for the game feed (item 1). Items 2, 3 and 5 were already done
  (#703, #709); item 4 skipped as told.
- **#697 already done:** `legTag` escapes, `soldSheet`/`bigWin` guard `Motion4`, `hedge()` guards a missing combo.
- Not done (needs money review or a decision): #697 tick publish under `alock` (watch tap latency; no change made); #676 hold dropped when
  the full-auto file is unreadable (full-auto hold); #681 sim check strengthening and counting open bets from earlier days /
  manual Kalshi bets in the loss room (full-auto limit: `_fa_loss_room` and the open_stake sum); `press.js` fbEnd haptics after an await
  (haptics are off for Pete; no-op).
- Tests: `t_backlog_r154.py`.

**Release 153: Live tab and Your Combos list motion (package M7; display only).**
Adds `watcher/spa/motion7.js` and `motion7.css` (listed after `motion6` in `MANIFEST.json`).
No buy, sell, hedge, amount, cap or Pause logic is touched; `press.js` is untouched and `api` is never wrapped.

What Pete sees on the Live tab and the Riding list, between two real fetches only:
- **Rows move**: a combo that changed place slides to its new spot; a new combo fades in; the rest wait while a settled one finishes.
- **A won combo**: the row stays a moment, the payout pill settles with a soft pop, a few green dots rise, then it lifts away. Calm; the existing confetti in `moments.js` is unchanged.
- **A lost combo**: the row greys and sinks slowly. No colour, no dots, no confetti.
- **Cashed out**: a short settle, then away.
- **Legs**: a hit pops its check, a leg taking the lead settles green with a short pop, a miss or falling behind only dims (never an alarm).
- **Worth now**: a small chip (+$0.50 green, a drop in calm grey) rises by the number when it moves by 10 cents and 2%.
- **Games you need**: the score pops when it changes.
- **Updating bar**: a thin sweep under the top bar when a tab's fetch takes over 700 ms (never with the network down).
- **Lists** crossfade when the filter changes and settle in on first paint after a skeleton.

Honest motion: nothing plays after a gap over 90 s, when the earlier picture was stale, on a tap, filter or open, while the page is hidden
or in reduced motion; cues that imply live data also stop when the feed is stale. After a gap the Live number memory is dropped so numbers
show the new value without a roll. Only transform and opacity (plus a grey filter on a loss) animate, on the `--dur-*` tokens.

Settled-row ghosts live in `#m7gl`, outside `#main`, so the page's repaints cannot wipe them. Effects are kept in `S.m7` with an expiry
and put back after each repaint.

Tests: `t_motion_m7.py` (pure logic under node, css and manifest checks). `t_motion_m6.py` manifest assertion loosened to allow motion7.

**Release 153: Test only: t_sbaccel no longer fails in the 00:00-05:00 UTC window.**
`t_sbaccel` built its fake spread event's date from the UTC date of the game's start. The engine's rule (`_event_day_ok`, #482) is the start minus 10 hours. The two only agree when the start falls at 10:00 UTC or later. The test now builds the date with the engine's own rule and uses a plain 5 hour lead, so it passes at any time of day. No engine code changed.

**Release 154: Autopilot step 8, buy-timing suggestion (propose only; issues #8, #145).**
Steps 5 to 7 were already in `AP_REG` with tests (`t_autopilot_borrow`, `t_autopilot_share`, `t_autopilot_stake`); step 8 had only the record-only timing log (`timing_log`, `tools/timing_report.py`). This adds its first piece, as a suggestion only.

`ap_timing_proposal(st, now)` (beside `fal_view`) reads the real full-auto rows of `timing_log` (won/lost, net dollars after fees, `pl_real` else `pl`, last 120 days) and, per hours-before-start window (`lt1h`, `1-6h`, `6-24h`, `24h+`), applies the shared gate's pieces (not `ap_gate` itself, which is tied to an AP_REG record's bounds and `min_n`; this has no value to move): at least `FAL_TIMING["min_n"]` (40) bets, losing money, `knob_evidence` (older 70% picks, newest 30% must agree) and a bootstrap low end above zero (`_guard_bootstrap`). It also waits until the timing data spans `FAL_TIMING["min_days"]` (42 days). States: `collecting`, `none`, `proposal`, `unreadable` (any error or bad number: no suggestion).

`fal_tick` saves the result in the autopilot's lessons status (`lessons.timing`); `fal_view` returns it as `timing`; the full-auto card (`watcher/spa/fullauto.js`) shows one plain line ("Buy timing suggestion (nothing was changed): ..."). The save re-reads the raw full-auto file (`_ap_raw_fa`, #665) and writes nothing when it is unreadable or autopilot is off.

**It changes nothing.** It is not an `AP_REG` record, so nothing steps, clamps, undoes or freezes it; no buy, size, skip or cap path reads it (the test counts the callers); it can only ever say "skip a window", never loosen. Pause, the Pi, rule 8 and Pete's limits ($300 bankroll, $30 daily cap, 15 open, $20 daily loss) are untouched. A real skip-only step is a later PR for Pete's decision.

Tests: `t_autopilot_timing.py`.

**Release 154: Smart Sell sale bar, learns from finished sales (RECORD-ONLY / PROPOSE-ONLY; no sale, price, timing or cap changes). SUPERSEDED: the sale bar went LIVE in release 157 (`SALEBAR_LIVE = True`, issue #720); read the Release 157 blocks for the current behaviour. The text below is the history of how it started.**
Smart Sell's weekly stepper (`knob_tune`) judges by replay and had no memory of how each real sale did against holding. `sell_bar_tick(now)` (called from `knob_pass` after `knob_tune`, own try/except, a no-op on the Pi, about daily with a per-league one-week rule) takes the last 120 days of automatic sales whose bets have settled (`_sbar_rows`: sold net of the sell fee via `knob_sale_expect`, expected hold at the time, and what holding really paid). Per league it proposes a "minimum sale margin": skip a sale whose net offer is under BAR x what holding was expected to pay. Start 0 (every sale passes), clamp 0 to 1, step 0.1.

Behaviours copied from the autopilot but kept OUT of `AP_REG` (a bad value can never stop a buy-side step, and the autopilot never loads or applies it): the shared evidence gate in net dollars after fees (oldest 70% picks the step, newest 30% must agree, bootstrap low end above zero, minimum 20 sales; `_sbar_gate` mirrors `ap_gate`); one small step a week per league; loosening never while `ap_brake_cautious(fa_state())` (unreadable = cautious); a tighter step that the next week's data shows lost money is put back; Undo (`sell_bar_undo`, back one step and held 14 days, `AP_HOLD`); freeze (`sell_bar_freeze`); a change log (last 30) on the Results card; unreadable data or any error means no step and no write.

Where: state file `combo_sellbar.json` (git-ignored by `combo_*.json`; `file_lock` + `save_json(strict=True)`), the only thing written. Results payload `analytics()["sell_bar"]`; the Results scoreboard shows "Smart Sell would change (record only, nothing sells differently)" (`pbBar` in `watcher/spa/scoreboard.js`). The scoreboard subtitle now says the all-time number is "after Kalshi's selling fee".

Honest limits: a skipped sale is scored as held to the end, but smart sell might have sold later; `sell_log` holds only sold bets (not declined offers); about 60 sales in total means most leagues will say "not enough evidence" for a while; combos without a ledger row use fee 0 (the RFQ fee is unverified) and held has no settlement fee. Going live (a sale reading the bar) needs Pete's opt-in and a minutes-left and lead-size record in `sell_log` first.

Never touches: Pause, `can_trade`, the Pi, rule 8, the caps, `exit_policy`, `autosell_pass`, `single_sell_reason`, `knob_live_value`, `smart_params`, `AP_REG`. Tests: `t_sellbar.py`.

**Release 154: Polish round 4 (tab bar, Results, toasts, empty states, skeletons; display only).**
New `watcher/spa/polish4.css` (listed after `motion7.css` in `MANIFEST.json`), plus two small edits in `common.js`. Transform and opacity only, tokens only (`--t-*`, `--s*`, `--r-*`, `--dur-*`, `--elev-*`), one `prefers-reduced-motion` block that switches every new transition and animation off. `press.js` is untouched.

- **Bottom tab bar.** The active-tab bar never slid: `chrome()` rebuilt `#tabbar.innerHTML` on every screen change, and `segInd()` moved it with `left`/`width`. `chrome()` now keeps the buttons (only toggles `.on`; rebuilds only if the tab count changes) and `segInd()` sets `transform: translateX(...)`, so the bar springs from tab to tab (first placement instant). A press shows a soft pill behind the icon on the first frame (`:active` and `.prs`).
- **Results.** The profit tile gets a soft green or red wash and `--elev-1`; a pressed history row shows a 3px accent edge; filter chips, Day/Week, sort buttons sink when pressed; verdict pills pop in with a stagger after the screen arrives (`main.arrived` only).
- **Notifications.** The in-app notification is the toast (settings rows are Settings > Notifications). Toasts lift on `--elev-2`, leave faster than they arrive, a good one gets a green hairline, a tappable one sinks under a thumb.
- **Empty states and skeletons.** An empty block eases up once on arrival; the Results answer skeleton and Settings skeleton get the shared `m6sweep` highlight (paused when hidden) and skeleton blocks cascade in with `p3rise`.

Tests: `t_polish_r4.py`.

**Release 154: Delight nits (#726) and backlog sweep r155 (#726 items 3-4, #664; display only).**
No buy, sell, hedge, amount or money logic changed; `press.js` untouched.

- **Status line vs HOLD.** A live row whose score just changed (`.trow.burst`) popped its digits on an inline-block that ran under the HOLD pill; it is now a block that wraps inside its column (`polish3.css`).
- **Win ghost not clipped.** The settled-row ghost (`motion7.js` `makeGhost`) now uses `min-height`, so the new pill cannot cut off the PAID/PAYS row.
- **Error card announced once.** `errCard` (`common.js`) puts `role="alert"` on only the first draw of a given message per screen (`S.errSaid`); Try again or a new message announces again.
- **Loss ghost** on Live says "Lost" (was "Out") with no old greyed worth-now; a leg hit no longer buzzes by itself (a haptic belongs to a tap); `settings.css` `.fa .fal label` uses `--mute` (it named an undefined `--muted`). #664 is fully done; #726 items 1, 2 and 5 stay open.
- Found already fixed on develop: #708, #683, #710, #651.

Tests: `t_nits_726.py`, `t_backlog_r155.py`.

**Release 155: Full-auto badge on bets (display only).**
A small "Auto" chip (robot glyph, tooltip and screen-reader label "Bought by full auto") marks bets full auto bought: Live rows (singles and combos), the combo page, and Results history rows (and the by-bar list's rows). It reuses the bet-wording files (`betlabel.js` `faChip`, `betlabel.css` `.fa`), has a fixed pill size like the "You, on Kalshi" chip, and follows the design tokens in dark and light.

Nothing new is recorded and no purchase code is touched. Full auto already writes the ids it chose into `combo_fullauto.json`'s ledger (`bets`, keyed `day|id`) before approving. `fa_bought_tickers()` (engine, just above `_fa_stamp`) walks the real panel rows, follows `swap_of` chains (a bet swapped in for a full-auto bet is full auto's), and returns the market tickers of bets that were actually bought (`state == "bought"`). A market that also has a bought bet that is not full auto's is left unmarked, so a hand-bought bet is never labelled. Bets bought before the ledger existed, or with an unreadable ledger, get no chip (never guessed). Kept 30 s; never raises; writes nothing. The watcher puts the list in the Live payload and in `/app/api/results` as `fa` (`fa_tickers()` in `combo_watcher.py`); the page marks a row when its ticker is in it. Not done: push notifications and the closed-bet detail page header chip. Never touches buying, sizing, timing, selling, Pause, caps, rule 8 or any order.

Tests: `t_fa_badge.py`, `test_fa_badge_ui.py`.

**Release 155: Full auto card, "what I learned" notes (display only).**
Under each change in the card's log, one plain line says what the change has done in real dollars. A weekly line sits above the log: "This week I made N changes; since the M I can measure, net $X after fees. Early numbers, they can flip."

- **Settings steps and kept notes.** The dollars are the bets that step changed since it was made, from the same per-bet numbers the gate already computes (`_fal_ds`, `post` = bets after the step with a real change, same `KNOB_EPS`). Under `KNOB_HOLD_MIN` (3) bets it says "Too early to tell" and shows no dollars. A "kept" entry uses the numbers it saved. Put-backs, no-change and other lines get no note.
- **Smart Sell steps** reuse the full-auto result `ap_knob_entries` already shows. It is every full-auto bet since the step, not only the ones the step touched, and the note says so. Under `AP_KNOB_REVIEW_MIN` (5) bets: "Too early to tell".
- **Weekly line.** Counts the changes of the last 7 days; only settings steps with 3+ measured bets add dollars (Smart Sell's figure is counted but not summed).
- **Honest by construction.** A record that can't be read says "Couldn't check how this change has done just now." A damaged saved state never raises and never invents a number. Bets are named bets, never "Combo N".
- **Display only.** `fal_view` returns `log_notes` (parallel to `log`, which is unchanged) and `week`; `fullauto.js` draws them. Per-record loads are cached in memory for 5 minutes (`_FAL_NOTE_CACHE`). Nothing is written to any state file, and no buy, size, skip, cap or step decision reads any of it (the test counts the references). Pause, the Pi, rule 8 and Pete's limits are untouched.

Tests: `t_learned_note.py`.

**Release 155: Smart Sell decline log (RECORD-ONLY; nothing reads it to decide any sell, hedge, buy or full-auto step). Note: the log itself stays record-only, but the sale bar and hedge raise that sit beside it are LIVE since release 157 (#720); any "HEDGE_RAISE_LIVE stays False" wording below is superseded.**
It gives later, separately approved work (the sale bar going live) the missing half of the record.

- `sell_log` (history file) gets two nullable columns, `mins_left` (minutes of game left, from the sport's period length and the cached score's share left) and `lead` (the pick side's score minus the opponent's), written beside every sale after the normal insert. Older files are migrated with `alter table`; old rows stay NULL. A failure writing them never touches the sale row. Combos use the live leg with least time left.
- Offers Smart Sell declined go in a separate file, `combo_sell_declined.json` (git-ignored by `combo_*.json`): `smart_sell_singles` records a hold where a bid existed and no rule fired, and `log_decision` records every "skipped" decision that carried an offer. Row: time, ticker, kind, offer, cost, chance, why, `mins_left`, `lead`. Combo holds with no reason are not recorded.
- Bounded: one row per bet per 5 minutes (`SELLDEC["gap"]`), at most 300 rows, rows older than 30 days dropped.
- Safe: scores already in memory only (no network); the write is wrapped in try/except; its own short lock is never held while an order is placed. A saved file that cannot be read is left exactly as it is and nothing is written over it (`_sell_declined_raw`, the #665 pattern).
- Consumer: `sell_declined_view()` in `analytics()["sell_declined"]` only (count and last 5 rows).

Test: `t_selldecline.py`.

**Release 155: Results wording and stale roadmap lines (display and docs only).**
On the Results page (`watcher/spa/results.js`): the paper card is titled "Practice auto-trading" (was "Shadow auto-trading") and still carries the "paper" tag; the Smart Buy preview line says "skipping saved $X" (was "shadow saved $X"; `test_analytics.py` pins the new words); the Bet types / Sports tables head their last column "Vs close" (was "CLV"), and the sentence above the table says "Vs close" too. No number, rule or money path changed.

**Release 155: Build page and Settings motion leftovers (display only; #652, #717).**
- **#652 fair-chance bars:** the thin bar under each Build pick (`.mrow .pickbtn::after`, width = fair chance) was green for every pick. A pick under 50% now gets the `lo` class (`build.js`) and a quiet grey bar (`build.css`); 50% and up stays green, a picked leg stays the accent colour. Colour only.
- **#717 motion6 minors:** the Saved line builds its text as a text node (no `innerHTML` from a message); ticker, stake key and setting key selectors go through `cssEsc` (`CSS.escape` with a fallback); the shimmer pause (`m6hide`) is also set at install; a number lift inside an accent button keeps the button's colour. Left alone: the #717 items that touch the score board or the autopilot (money gate), and the #695 items in `press.js`.

Tests: `t_polish_r157.py`; `t_motion_m6.py` and `t_polish_r2.py` still pass.

**Release 155: Delight nits from the release 154 review, backlog sweep r156 (display only).**
- The Smart Sell change log on the profit scoreboard shows its steps as percents ("0% to 2%", a half-point step shows "0.5%") instead of raw decimals.
- A league you paused reads "paused by you" instead of "frozen" (scoreboard card, full-auto card, Back to start sheet). Internal field names are unchanged. The green success toast's outline uses the app's `--ink` colour so it shows in dark and light mode. Test: `t_delight_nits_664.py` (its reset-sheet check expects "You paused it").
- The panel Approve and Add sheets said "Checking with Kalshi" for an unknown outcome; they now say "Check Kalshi" like every other buy flow (#695 note). Test: `t_backlog_r156.py`.
- Found already done and closed with evidence: #726, #664, #709, #438, #439, #435, #456, #196, #195, #213, #283, #290, #304, #307, #313. Still open on purpose: #695 (win-chance bar glide not gated on stale, focus-ring clip), #112, #281 (needs a device).

**Release 155: Error card no longer re-renders on every failed background poll (display only).**
When a screen could not load, the background poll (every ~5 s) failed again and `load()` re-rendered the identical error card each time, replacing its DOM, replaying its 200 ms settle-in and detaching the Try again button. `load()` (in `common.js`) now re-renders on a failure only when the message changed or the card is not on screen, and `warm()` (called at the start of every `load()`) repaints only when it just put a saved copy on screen. Successful loads still always render. `press.js` is untouched. `test_makeover3` (failed about 1 run in 3 with "element was detached from the DOM") now passes reliably. Also: adding a "New since you approved" extra now repaints the build screen itself right after the Added tick (it used to ride on a repaint inside `load()` that the deflake removed; found by `test_addonce_ui`).

**Release 156: Wording, quiet stale note, bold-flag and real-screen test (display only; #754, #755, #756).**
- **One word for the per-setting control (#754).** The Autopilot buttons said "Freeze this / Unfreeze this" while the rest of the card says "paused by you". They now say "Pause this / Resume this" (aria-labels "Pause <name>" / "Resume <name>"); the Back to start sheet says "Paused settings". Internal names (`faFreeze`, `autopilot_freeze`, `frozen`) are unchanged.
- **One label for an unknown outcome (#754).** Sheets and toasts in the web app said "Check Kalshi" in the title and "Check Live" in the body. Every client string (`checkLive` default title, build.js, ideas.js, longshots.js, press.js, sell_single.js, buy_straight.js) now says "Check Kalshi". Strings that come from the Mac (nfl_combo_planner.py) are untouched.
- **What-I-learned line (#754).** "since the 2 I can measure" now reads "I can measure 2 of them so far: net $X after fees."
- **Quiet stale note (#755).** When a refresh (`load`) fails but the screen keeps its last drawing, `staleNote()` shows "Showing the last update. It could not refresh just now, and it will try again." at the top of the screen (`#stalenote`, `role=status`). A good refresh removes it. The "Couldn't load this screen" card for a screen with nothing drawn is unchanged.
- **Weekly line bold from a flag (#756).** `fal_view` returns `week_quiet` (true for the no-changes week); `faLessons` uses it, and falls back to the old "made no changes" text match when the flag is absent.
- **Test placement (#756).** `test_fa_badge_ui.py` now injects the Full auto card data into the real Results and Settings screens and checks the card there, plus the new buttons and the stale note.

Tests: `test_fa_badge_ui.py`, `t_learned_note.py`, `t_nomoney_f.py`, `test_newversion.py`. Nothing in buying, selling or sizing changed.

**Release 156: Log why the Kalshi account read failed (#757, #759; diagnostic only).**
- When the Kalshi account read fails, the real reason is now written to the watcher log: "slow down" (429), "Kalshi said 5xx", or the error type, plus which of the four reads failed (fills, settlements, positions, balance). Before, only the generic fail-closed lines appeared.
- Written once per 10 minutes per place (spending-cap check, which also covers standing orders and killer deals; panel sizing) and reason. Only the reason and the read's name are logged, never a key or header.
- Nothing else changed: no retries, same caches and cap read age, same messages, and a failed read still stops buying and sizing exactly as before. The logging can never raise.

Tests: `tests/suite/t_read_fail_log.py`.

**Release 157: Sale bar and hedge cap raise go LIVE (Pete's opt-in; issue #720, with #750, #751, #752, #735, #769).**
`SALEBAR_LIVE = True` and `HEDGE_RAISE_LIVE = True`. Both sit under the #228 self-tuning opt-in and the shared evidence rule (small steps, outer bounds, undo and freeze, fail closed). Pete's one-time limits, Pause, the Pi, rule 8, the daily cap, the loss limit and bankroll are untouched; the bar only stops sales and the hedge change only blocks cap raises. Nothing new moves money.

- **Sale bar** (`salebar_blocks`, called in `auto_sell_now` for combos and in the singles pass before the daily-cap check; `sell_bar_tick`, called from `knob_pass`, writes only `combo_sellbar.json`). Per league, the least share of the expected hold value a Smart Sell exit must get. 20+ finished sales in a league showing that cheap sales then turned out wrong (holding paid more, after fees) steps the bar up one small step (one step a week per league, never above 100%); evidence that it stops sales that were right steps it down (never below 0%, the start = no bar). A sale under its league's bar is skipped and logged ("sale bar: this sale gets X% of what holding was expected to pay, under <league>'s Y% bar"). Stricter only: it can stop a Smart Sell exit, never cause or enlarge one. Never blocked: protective or chosen exits (`SBAR_PROTECTIVE`: cut loss, take profit, lock in, plan; only Smart Sell's own "smart" and "smart sell more" can be skipped), a frozen league, the Pi, and any doubt (damaged or unreadable bar file, a sale record with no chance, any error), because stopping an exit on a bad file could trap money.
- **The bar can come back down.** Each skipped sale lands in the `sell_decline` table under its own tag `sale_bar`; the bar reads those back (`_sbar_declined_rows`: only its tag, won or lost, scored; a bet skipped again counts once, a bet later sold anyway counts as the real sale; an unreadable table means no step). Loosening (one step, once a week per league, never while the full-auto brake is cautious) uses `_sbar_gate` (the 70/30 split, bootstrap above 0, 20 real sales; a copy of `ap_gate`'s body because `ap_gate` needs an `AP_REG` entry and the registry stays as it was). A step up is re-scored a week later: if at least 3 sales it skipped in the added band did net worse than selling, it goes back to the earlier number (not held up by the same-week rule).
- **One setting moves per league per week:** the sale bar and the live exit numbers never step in the same league in the same week (`sell_bar_tick` waits if the league's, its sport's or the "all" exit group stepped live in the last 7 days; `knob_tune` drops its live step for a group if the bar stepped in a league that group covers, `sbar_moved_week`). Pete's undo and the brake are not held up. Controls (Settings, sale-bar card): undo (back to the start, held 14 days) and freeze per league. `sell_bar_view` says `live: true`.
- **Honest hedge scoring and the cap raise.** `knob_cap_step` may raise the auto-hedge cap ($100 default) $10 at a time up to the $150 ceiling (never lowering Pete's own value; the brake still gives back a raise). A raise now ALSO needs the real record: `hedge_honest_rows` joins every placed hedge (`combo_hedges.json`, not marked "check") to Kalshi's ledger (fees and the hedge's cost counted) and compares what combo plus hedge really netted with selling the combo at the whole cash-out offer (`hedge_seen`). It needs at least 8 finished hedges (`HEDGE_HONEST_MIN`) and a total above zero; an honest loss, too few, or anything unreadable means no raise (fail closed). Unsettled or unmatched hedges are counted as skipped, never guessed. `combo_hedges.json` keeps no placement time, so each hedge is compared with the best offer ever recorded for its combo, which can only make the sale look better, so the join never makes a raise easier. Shown in Results analytics as `hedge_honest` (`hedge_honest_view`).
- **Off switches:** `SALEBAR_LIVE = False` (the bar only records what it would change) and `HEDGE_RAISE_LIVE = False` (the raise is only noted as "would step" and the honest record is not consulted); each needs an update install and a Mac watcher restart.
- Known limit: the bar check runs before the daily-cap and below-cost checks on the combo path, so a skipped sale might also have been skipped for those reasons; its score then says "selling would have won/lost" for a sale that would not have happened anyway. Tightening and loosening read it the same way, so this slows rather than breaks the loop.
- Tests: `t_salebar_hedge_live.py`, `t_sellbar.py`, `t_sellbar_loosen.py`, `t_selldecline.py`, `t_knobpr567.py` (new defaults).

**Release 157: Declined sales: reasons, batching, and what holding really paid (record only; #750, #751, #752, #735).**
Smart Sell keeps an honest record of the offers it turned down and, after the game, writes down what holding paid against the offer. Only the sale bar (above) reads it; no other sell, hedge or buy decision does.
- **Reason tags** (`sell_decline_tag`, `DECL_TAGS`): three are a real "no" (`below_cost`, `below_line`, `no_rule`); pauses are tagged but never counted as a no (`daily_cap`, `too_small`, `retry_guard`, `estimate_only`, `manual_tap`, `unreadable`, `gone`, `waiting`); unlisted words are `other`; the sale bar's own skips carry `sale_bar`.
- **#751 fix:** in the single-bet hold branch of `smart_sell_singles` the offer maths for the log sits in a try/except, so a bad number in a log can never skip a bet's sale check; the note carries `pays` (contracts).
- **#752 batching:** `sell_declined_note` no longer rewrites the file per decline: the once-per-gap check and the mark are made under one lock (`SELLDEC["lock"]`), declines wait in a bounded list (`SELLDEC["buf"]`, 500) and `sell_declined_flush` writes them in one pass at most every 30 s. A file that can't be read is never rewritten (#665 pattern).
- **What holding paid:** history table `sell_decline` (kept 90 days, 20,000 rows). `sell_decline_settle` runs at the end of `sale_outcomes` (existing 10-minute pass, no new loop): each unsettled row older than 10 minutes and under 60 days is read from Kalshi's public `/markets` results (up to 200 markets, 50 a call, no key) and gets `outcome`, `held_payout` and `delta` (held payout minus the declined offer; above 0 = declining was right). A failed read waits; void markets get no dollars.
- **Shown:** `analytics()["sell_declined"]["summary"]` (`sell_declined_summary`) feeds the Smart Sell card on the profit scoreboard (`pbDecl` in `watcher/spa/scoreboard.js`), only real finished declines scored. From the dev Mac: `tools/read_prod_logs.py --source db --table sell_decline --since <unix>` or a read-only `--sql`.
- Tests: `t_selldecline.py`.

**Release 157: Autopilot step 8: buy timing, skip only, ON by default (#145, #8; Pete's opt-in).**
`TIMING_LIVE = True`: autopilot may stop full auto from buying in a bad hours-before-start window, but does nothing until the data proves a window loses money. Skip-only and fail-open for the buyer (it can only remove a chosen bet); on unreadable data nothing is approved that pass.
- **Setting:** `timing`, one value per window (`timing:lt1h`, `timing:1-6h`, `timing:6-24h`, `timing:24h+`): 0 = buy as usual (start), 1 = skip full auto's buys in that window. "live" and unknown windows can never be skipped or saved. Split names (`<1h`, `Under 1h`, `0-1h`) merge before counting (`_TIMING_ALIAS`).
- **Evidence (shared gate, nothing new, `FAL_TIMING`):** full auto's own real settled bets in that window lost net after fees; the data spans 42 days (`min_days`), at least 40 bets (`min_n`), the older 70% lost, the newest 30% agree, and the bootstrap range clears zero. One window per step, one step per setting a week. Pete's own bets and paper bets are never judged; an unreadable timing row means no step that week. The closing-line value path (`_fal_clv_for`) gives a window no evidence (its rows carry no hours-before-start window).
- **The skip:** `fa_timing_skip` runs in full auto's buy pass (step 8) after bets are chosen and sized, just before the day's panel row is written. It only REMOVES a chosen bet: other bets keep their stakes, nothing is added, no cap, slot or bankroll is freed, no price or freshness rule moves. A bet with an unknown start or already under way is never skipped. Saved autopilot values unreadable: nothing approved that pass (logged). Autopilot off or Pete's full-auto switch off: no change.
- **A skip is not a delay:** each skipped bet is recorded for the panel day (`timing_skips`, key `<day>|<id>`); `_fa_candidates` leaves those ids out, so a skipped draft can't return as an extra in a later window that day. If the record can't be written or read, nothing is approved that pass. A new panel day starts clean. A bet in a skipped window is no longer fed to the open-slot skip evidence (`fa_slot_skips`).
- **A skipped window can earn its way back:** each skipped bet is tracked on paper; once every leg is settled (`timing_skip_settle`, run in the autopilot tick) it gets a held-to-the-end result after fees and joins the window's evidence in `_timing_load`; the shared gate judges loosening 1 to 0 on the same 42 day / 40 bet / 70-30 / bootstrap rule. Known limit: paper rows are held-to-end results while real rows use `pl_real`, so it is a fair read, not an exact one.
- **Log, undo, freeze:** the step writes a plain-English line with dollars, shows as a "buy timing" learned line on the card, and each skipped buy logs "full auto skipped a $X buy ...". `Undo`, `Freeze` (`timing:<window>` or `timing`) and `Reset` work as for every setting. The weekly "thin" review does not revert it (a skipped window produces no bets to judge).
- **Off:** `TIMING_LIVE = False` is a true no-op (nothing registered, `fa_timing_skip` returns its input, a leftover `timing:*` value is ignored). Pause, the caps and rule 8 untouched; no new order code. Tests: `t_autopilot_timing_skip.py`, `t_autopilot_timing.py`.

**Release 157: Autopilot learns from the bets it skipped: the skip filter (`skipfilter`; stricter only).**
It can only make full auto buy FEWER bets; Pause, rule 8, `can_trade()` and the Pi are untouched. Until now autopilot only judged bets it bought; the Smart Buy gate's skipped slots were measured on paper but nothing learned from them (in the data behind this, 114 skipped slots would have lost $124.98 and 5 both-sides blocks $19.03).
- New per-league `AP_REG` setting `skipfilter`, a level 0 to 4 (start 0 = no extra bar). Level n makes `fal_filter` leave out a bet whose expected dollars on a $5 reference (`_sb_sim`, net of fees) are under the Smart Buy dial's bar for level n (-$0.20, -$0.10, $0.00, +$0.10). A candidate whose simulation can't be read is also left out (fail closed). `fal_filter` still only removes items. At level 0 (every league at start) nothing changes.
- **Tighten** one level when that league's skipped slots, scored on what they would have returned net of fees, show the extra bar would have saved money and the shared gate passes: at least 20 rows (`FAL_SKIPF["min_n"]`), older 70% picks, newest 30% agree, bootstrap low end above zero. **Loosen** one level only when the slots the lower bar would let through would have net MADE money by the same rule; never below 0; a saved value outside 0 to 4 or not whole is unreadable (held). One step per setting per week and `AP_WEEK_MAX`; never tightened the same week as the Smart Buy dial (`AP_EXCL` pairs `skipfilter` with `sbev`); loosening blocked while the brake is cautious and after an Undo (14-day hold). Freeze and Undo as usual. The log line carries dollars; both-sides blocks (`expo_pos.blocked='both_sides'`) are context only.
- **Read:** `sb_paper` rows with `role='skip'`, excluding `source='backfill'`; dollars are their `plain` column (the $5 hold-to-settle result net of fees); `outcome` is 0 by design for skips and is not used. It is a proxy (the same candidates' expected dollars, i.e. the dollars the bar would have kept out). The loader is `_fal_load`, record `skipfilter`.
- **Void labelling:** `fa_slot_settle(now, limit=300)` labels a full-auto slot row with no result after 14 days (`FA_SLOT_VOID`) `outcome='void'`; the open-bet limit's loader counts only `won`/`lost` rows with a number, so a void row is never evidence (it can only thin that evidence). Tests: `t_autopilot_skipfilter.py`; `t_autopilot.py` registry list now has eight settings.

**Release 157: Full auto learns faster: closing-line value, thin-league borrowing, tighten fast (stricter only; CLV counts as evidence for tightening and ships enabled).**
None of these makes full auto spend more, bet bigger, hold more open bets or bar less, and none moves loosening. Unchanged: outer bounds, one step per setting at a time, undo, freeze, "no loosening while cautious", max 2 loosening moves a week, the 14-day slow loosening of risky settings, fail closed, Pause, the Pi, rule 8, every cap.
1. **Closing-line value (CLV) can pass a tightening early:** `ap_gate(..., clv=...)`. When Kalshi's price clearly moves against a league's real full-auto buys (`FAL_CLV`: 30+ fresh buys, mean at or under -2%, 2+ standard errors below zero, newest 30% also negative; `fal_clv_negative`), a step that SKIPS more bets passes without the full 2%-of-stake gain bar, but only if the bootstrap low end is still above zero, the older bets are enough and the newest 30% don't contradict. The log line says so. Loosening and non-tightening steps are judged as before; CLV is never used on borrowed evidence; unreadable timing data means no CLV evidence. A weekly CLV log entry and a CLV line on the card.
2. **Thin leagues borrow for tightening (combo bar and Smart Buy bar):** a league under its own sample minimum judges a tightening on its own bets at weight n/(n+30) plus the other leagues at the rest (`_fal_shrunk`; with no bets of its own it is the group exactly, as before). A borrowed tightening never goes past +1.5 for a combo bar or 2 levels for a Smart Buy bar, through the same gate (bootstrap and holdout). Loosening never borrows (the only borrowed loosening is the old timed ease-back of a borrowed combo bar). Unreadable group data means no step.
3. **(Superseded by #189: no calendar pacing, `FAL_FAST` is gone.)** A tightening may step again after a day (`FAL_FAST["tight_day"]` = 86400): for a setting whose last step was already judged, a candidate that tightens and passes the full gate (bootstrap above zero, newest 30% agreeing, the stepper's 20+ new results) may apply once the last step is a day old; loosening still waits the week (14 days for slow settings). A step still being judged is never stacked on; a step that passed only on the CLV early path waits the usual week. A share tightening is now at most 15 points per step with steps a day apart, so a league's share can fall faster (never rise).
- New and changed live code: `ap_gate`, `_fal_plan`, `_fal_apply`, `_fal_shrunk`, the CLV helpers. Tests: `t_autopilot_clv`, `t_autopilot_thin`, `t_autopilot_fast`, `t_autopilot_loosen_pin`, `t_autopilot_share`.

**Release 157: Learner health, learner evidence cleanup, knob budget, scorecard, challenger and "What it learned this week" (read-only or record-only).**
- **Learning health** (`learner_health_scan`, `learner_health_pass`, `LH`): a read-only monitor, because the exit tuner silently stopped writing on 11-27 and the Kalshi account read was failing about every 10 minutes unnoticed. It watches the exit tuner (weekly), autopilot's lessons (every few hours, only while full auto and Lessons are on), the Smart Buy paper book, the buy-timing log, the per-league shadow numbers and the exit recorder (each daily); a learner is flagged when it hasn't written for more than its usual period times a grace factor; a recorder quiet 21+ days (off-season) is not nagged; a tuner whose last run reports failure for 36 h (`bad_after`) is stuck; repeated account-read failures (`log_read_failure`, in 4 of the last 6 ten-minute windows) and a stall (bets older than 4 days but nothing settled for 4 days) are flagged; an unreadable learner is never flagged. Card row "Learning health" (`faHealth`, `full_auto_view()["learning"]`): green, amber "Needs a look", or a grey "Not checked" with "Learning health could not be read just now." when the check itself fails (never a green OK; the extra issues behind "(and N more)" are not repeated on screen, they still arrive as pushes). Push: the pass runs at most every 10 minutes (`LH["every"]`) through the existing notifier as an ordinary update (30-minute digest and 10 PM to 7 AM quiet hours apply); each issue is pushed at most once a day (`combo_learnhealth.json`, git-ignored, pruned; saved and read back before sending, so a failed save sends nothing; a push held by quiet hours goes out after 7 AM). No buy, sell, size, cap or brake reads it. Test: `t_learner_health.py`.
- **Learner evidence cleanup:** `canon_league(x)` is the one league key for learning evidence (lowercase code: `nba`, `ncaamb`, `epl`; accepts a code, display tag, long name or ticker; blank is None; unknown is lowercased, never invented). `timing_log.league` used to hold the display tag (`NBA`, `CBB`) so one league showed as two thin groups; `timing_row` now stores the code and `tools/timing_report.py` carries a copy of the map and groups old rows through it. `timing_log_pass` fills a settled real bet's blank `pl_real` from Kalshi's ledger (`_panel_fill_pl`) in the timing row only (panel body not edited, paper not filled, no ledger row stays blank; the proposal falls back to held-to-the-end `pl`, never 0). The live gate, shadow, knob replay and lessons already used codes and were not changed. Tests: `t_learner_evidence.py`, `t_timing_log.py`.
- **Knob budget (#760):** the weekly knob check logged "knobs: self-tuning ran out of time" and the knob table was not written since 11-27. A run cut short by the clock now earns its retry a doubled clock: 60, 120, 240, then 480 s (`KNOB_BUDGET_DOUBLINGS = 3`, `run.lvl`, `knob_level`, `knob_budget_for`); a finished run keeps its level; an explicit `budget=` is never escalated; groups done in a cycle are still skipped on a retry. The stepper now runs on its own daemon thread (`knob_tune_kick` in `watcher/combo_watcher.py`, `knob_tune_run` in the engine), one at a time and never waited for, so an 8-minute run can't outlast `LIVE_POOL_AGE` on the shadow loop; `knob_pass(tune=False)` still runs the brake there. Only the clock changed: every evidence bar and the brake are as before; with enough time more groups finish, so more knob steps can happen, each through the same gate. Not verified from the dev Mac: how long the largest group really takes in production (`tools/read_prod_logs.py --grep "self-tuning"`).
- **Learner scorecard:** `ap_scorecard(st)` (`lessons.scorecard`, "Did its steps make money?" fold under Drift, `faScore`) sums full auto's own settled bets after fees (`panel_pl`) in the 14 days before and after each autopilot step (never past a neighbouring step); per step "Before: ... After: ... Per bet that is $X better ... a clue, not proof"; under `KNOB_HOLD_MIN` (3) bets either side it says "Too early to tell". Read only: no file or table, a 5-minute memory cache, never raises, no other function reads it. Test: `t_knob_budget_scorecard.py`.
- **Challenger on paper (record only):** `ap_chal_pass(st, now)` (from `fal_tick`, every 6 hours, `APC["every"]`) asks for each autopilot setting what one step tighter and one looser (`_fal_moves`, inside bounds) would have earned on the same settled bets (`_fal_ds`, per panel day) and saves it in table `ap_chal` (`day, rec, key, variant, val, base, n, diff_n, net, staked, at`). Days within 3 (`settle_days`) are rewritten as results arrive; rows older than 60 days are pruned; hard cap 20,000 rows; errors swallowed. `ap_chal_view()` gives the card one line ("On paper, the last 30 days ... For reading only"), a number only with 5+ differing bets (`show_n`); `fal_view` carries it as `chal`, `faLessons` draws it. Raw rows: `tools/read_prod_logs.py --source db --table ap_chal`. It never touches `ap_gate`, `_fal_plan`, `_fal_apply`, `fal_filter`, the stepper, any buy or sell; `t_ap_chal.py` fails if any other function mentions the data. Feeding it to `ap_gate` later (rows written after this PR only, same `min_n` and 70/30 and bootstrap rule, stricter-only veto first, behind a switch that defaults off) needs Pete's explicit opt-in (ROADMAP).
- **"What it learned this week" (#758, display and read-only):** a folded section on the full-auto card (Settings and Results) lists each setting with its value now and either the last change with dollars ("Raised the NBA combo bar a little: on 20 past bets this would have made $9.00 more after fees"), "No change yet: 18 of 30 bets needed", or "No change yet: it has the 30 bets it needs and sees no clear lesson", plus the soft brake in words and the hard brake reason. The counts are the gate's own, so the card never disagrees with the autopilot. `fal_progress` builds it inside `fal_view` (`lessons.progress`); the code is `faLearnedWeek` in `watcher/spa/fullauto.js`. `GET /api/logs?source=autopilot` (optional `limit` 1 to 50) returns `fal_report` as plain text, and `python3 tools/read_prod_logs.py --source autopilot [--limit N] [--json]` prints it; same gates as every log source (off by default, tailnet only, rate limit, access code), same secret filter, empty 503 on an engine error, text and numbers only (no state file opened or sent, hard rule 9), `LOG_SOURCES` unchanged, extra or repeated query parameters are a 400 (`docs/LOG_ACCESS.md`). Tests: `t_autopilot_visible.py`, `t_logs_autopilot.py`, `test_fa_learned_ui.py`.

**Release 157: Safer, steadier Kalshi account reads (#760).**
Account reads (fills, settlements, positions, balance) retry up to 2 extra times on a temporary failure (429, 5xx, timeout, dropped connection), waiting 0.4 s then 0.8 s (`READ_RETRY_BACKOFF`; a Retry-After is honoured up to 2 s, `READ_RETRY_CAP`), with all waiting in one account read capped at 2.5 s. 401, 403 and other 4xx are never retried. A Mac hub error on a read is treated as a failed read (a note, no result) instead of a crash. Each retry is logged once per 10 minutes per read and reason (read name and status or error type only, never a key, header or URL). A read that still fails behaves as before: no balance, no bets, the spending-cap check stops buying and standing orders, nothing is treated as $0, no last-good balance reused. Caches, the 120 s cap read age, sizing and every decision untouched. Test: `t_read_retry.py`.

**Release 157: Results tab lag, the Results that never loads, and the stale-copy note (#758; display and speed only).**
- Why it was slow: the Mac rebuilt all of Results from scratch on every visit (about 13 s on a big history, mostly one-at-a-time Kalshi lookups) while holding the account lock, so Live, Build, Settings and taps queued behind it; each visit fired three or more requests and redrew up to 400 history rows. It sometimes never loaded because page reads had no timeout and were never cancelled.
- **Results cache (server):** Results is built in one background thread (single flight) and kept for 25 s (`RES_TTL_S` in the watcher, the webapp's `RES_TTL`). A visit gets the saved answer instantly; an older one is shown marked as stale while a fresh one is built. A tap or settings change makes the next Results fresh. A background loop (checks every 5 s, rebuilds once the copy is over `RES_WARM_S` = 12 s old, so a visit rarely meets one past 25 s) keeps it warm while Results was opened in the last 15 minutes and pre-warms 4 s after start (`res_warm_due`: stands aside while a tap waits for the account lock, like Live). Settled Kalshi results (yes/no never changes once settled) are remembered, removing about 11 s of lookups per build.
- **Page:** reads time out after 25 s (`GET_TIMEOUT_MS`) with "Your Mac took too long to answer" and a Try again button; switching tabs cancels other tabs' reads (money taps are never cancelled or timed out); a Results visit within 20 s of the last answer with no tap since does not re-ask; History draws 40 rows first (`HROWS`) with a "Show more" button (totals still use every row).
- **Stale note:** an older saved copy is never shown as fresh. While it is the older copy the page says "Showing results from N seconds (or minutes) ago. A fresh answer is on its way." (`S.stale.results`, drawn by `staleNote`) and keeps saying it through redraws until a fresh answer lands. The Results note shows only when the copy is 60 s or older, or the phone made its own tap after the copy was made (`S.actAt`; background `/app/push*` and `/app/mac*` posts do not count), or the quiet retries ran out (then it says "Couldn't refresh just now — tap to try again." and a tap retries), or the server marks the answer `moved` (money moved since the copy: balance and profit are out of date); a 27 s copy with no tap shows nothing. Minutes use floor (90 s reads "1 minute"), "1 second" is singular. The note grows in and shrinks away (nothing under reduced motion, no page jump); `S.staleShown` holds the screen it was shown on, so a fade-out never lands on another screen and each screen's first note is announced (`role=status` only on first insert, not on redraws); the Results redraw after analytics/promote reads landed calls `staleNote()` (#784). The tap stamp `S.actAt` is also set when a tap finishes, so the 20 s shortcut can't hide a tap still running when a Results read landed.
- Measured on a 2,500-bet history (phone-like): Results build 13.1 s every time to 0.0 s when saved (first build after a restart about 17 s, hidden by the pre-warm); first Results open 16.4 s to 1.1 s; Settings right after Results 11.7 s to 0.7 s; stalled request: skeleton forever to a Try again button at 25 s. Nothing about money changed. Tests: `test_results_lag.py`, `t_edge_results_memo.py`, `test_results_stale.py`.

**Release 157: Delight pass: calm moments, one-time count-up, faster tab switches (#195, #246, #456, #213; display only).**
No money number, price, decision, setting or request changes; nothing fetches or wraps the page's request function and it adds no haptic call (the winning-day burst is confetti only, `Motion4.confetti`, no buzz, since it can come from a background refresh). New `watcher/spa/delight.js` and `delight.css` (last in their lists in `MANIFEST.json`, `delight.js` just before `boot.js`). It wraps four display functions (`liveMoments`, `faCard`, `rollNums`, `renderLive`), each returning what it always returned; an error inside is swallowed.
- **Winning day:** when Today's profit crosses from zero or less to above zero between two consecutive real Live fetches (90 s apart at most, never a cached copy, hidden or reduced motion, at least one finished bet), the hero glows once (opacity only), a small burst fires (unless a win moment already did) and a toast says "Day in the green". Once per calendar day (`cw_dayup`).
- **New autopilot lesson:** "Full auto learned something: <lesson> — <dollar note>" (+N more; cut at 260 characters on code points with an ellipsis, so an emoji is never split), tap goes to Settings; first sight on a phone is silent (`cw_fa_seen`, 12 kept); shows only when the lessons card is drawn (Results and Settings).
- **Hero count-up (#195):** the four Live hero figures count up from 0 in 420 ms once per page load, only on the first fresh paint (never a refresh, cached copy, `data-still` figure, hidden or reduced motion); the real figure is in the aria-label from the first frame while the numbers on screen roll up for 420 ms; the last frame reads the figure as it is then, so a live push inside that window is not overwritten by the old number.
- **Tab switches under 150 ms:** view transition old 70 ms, new 120 ms, `main.enter`/slides 140 ms, staggered children 130-140 ms. **Press and release:** tappables spring back on release (`--spring`) only once the finger is up (pull-to-refresh left as it was: an overshoot curve let Results slide sideways, caught by test_fa_badge_ui). **#213:** a page that just reloaded for an update (`cw_vrl` under 8 s old) fades in over 350 ms. **#456:** the working button already locks its width (`fbPend`); the page test now checks it.
- **No-motion test mode:** `?nomo=1` (or `cw_nomo=1`) makes `matchMedia` report reduced motion and kills every animation and transition; Playwright `reduced_motion='reduce'` works too. Not done: #438 (results.js, in flight elsewhere), #206, #196 (need design calls). Tests: `t_delight.py`, `test_delight_ui.py`.
