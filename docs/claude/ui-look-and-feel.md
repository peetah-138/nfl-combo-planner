# Product notes: look and feel (the makeover)

_Moved verbatim from `CLAUDE.md` (the product section). Look and feel, settings polish, UI polish batches, housekeeping. Index: `CLAUDE.md`._

### Look and feel (the makeover)
- CSS class names are global: `<main>` is marked `arrived` for 1.6 s after a screen change (never `fresh`, which is the small
  "Updated Ns ago" stamp: nowrap, small grey text). Reusing it made every new screen draw too wide for a moment (GitHub #52);
  `test_loadwidth.py` samples every frame after each tab switch.
- One motion system: rolling numbers with green/red flashes, staggered entrances, page fades (View Transitions),
  swipe left/right between tabs, sliding tab and segmented indicators, spring bottom sheets with drag-to-close,
  press feedback, a drawn-check "Bought" moment, haptics everywhere (`hap()`: in-app via `combo://haptic`, iOS 18
  Safari via the `<input switch>` trick), and `prefers-reduced-motion` respected.
- **Press feedback + haptic on every control, from one place** (makeover phase 1): anything matching `TAP` (buttons,
  links, `[onclick]`, chips, rows, labels, selects, switches, sliders) shrinks while pressed (`.prs`; rows and settings
  lines highlight instead) and ticks on tap via a global capture listener, so new controls get it for free. Tabs,
  chips, segments and switches tick as `selection`, the rest `light`; sliders tick per step. Distinct patterns:
  success = 2 ticks, warning = 2 slower, error = 3. A control's own `hap()` right after the tap folds into the same
  tick (no double buzz). Sheets tick on open/close and when a drag crosses the close threshold; pull-to-refresh ticks
  at its threshold. `test_motion.py` audits every screen: no visible clickable element may miss press + haptic.
  **Exception (#151, scrolling first):** on iPhones the tick is a see-through switch over each control (`.hsw`,
  method N), and a switch under the finger can stop iOS scrolling. So big scroll surfaces (`hswBig`: taller than
  64px, or wider than 70% of the screen unless a real button/chip/tab) get **no switch and no iOS tick** (the tap still
  works); their compact buttons/chips inside keep theirs. Switches and their controls have `touch-action:manipulation`,
  and while the finger scrolls (momentum included) `html.hswscr` makes switches `pointer-events:none` until 150 ms
  after the last scroll. The audit counts big cards/rows as exempt; `test_hsw.py` checks drags from them scroll.
  **Haptics on iOS (issue #60):** Pete's test on iOS 27.2.1 (Home Screen app): only G, H and I tick, i.e. only when the
  finger itself lands on a real `<input type=checkbox switch>`; every scripted click (A-F, J, K) does nothing. So the
  default (`HAPDEF = 'N'`) is **method N**: every tappable control (`HSWQ`: buttons, `[onclick]`, chips, rows)
  gets a see-through switch (`.hsw`, opacity .01, appearance none, tabindex -1, aria-hidden) as its **first child**,
  covering it; the control becomes `position:relative` through a zero-specificity rule while `html.hswon` is set. The
  tap flips that switch (the tick) and the same real click bubbles on to the control's own handler; nested controls
  paint above their row's switch; icons/chance lines inside a control let taps through (`.hsw~svg`, `.mline`); disabled
  controls hide theirs; a field appearing inside a control removes its switch (`hswFix`); the switches' change/input
  events never reach the app. Skipped (`HSWNO`/`HSWIN`): links (no tick: a switch would take their navigation and
  long-press menu), labels (their checkboxes carry `switch` themselves, method I), selects, sliders,
  text fields, scrub charts, sideways strips, the test card's other buttons. **Controls inside a sideways-scrolling strip get no switch either** (`HSWX`: the game page's tab row `.gtabs`, the scoreboard's `.pbt`, wide tables `.gtw`, the Settings index `.sidx`; GitHub #218): WebKit's switch grabs a drag that starts on it as a slide of its knob, so a row of tabs that each carried one couldn't be scrolled sideways on Pete's iPhone. They keep press feedback and their tap (no iOS tick); a new sideways strip must be added to `HSWX` (`test_gtabscroll` fails on any overflowing strip with switches inside). A MutationObserver adds them to new content
  (never two per control). Only on iPhones/iPads, not in the Pythonista app, and off with the Haptics switch or reduced
  motion (`hswSync`). `hap()` still tries the scripted switch for a pattern's extra ticks and for gestures with no tap
  (chart scrub, pull-to-refresh, sheet drag, tab swipe, slider steps): iOS 27 ignores those, so they stay silent there.
  Settings › Test haptics (`hapCard`, `HAPM`/`HT`) lists N first, marks G/H/I "Pete confirmed" and the scripted ones
  "did nothing on iOS 27", and asks whether every tap ticks now. Tests: `test_hsw.py` (Chromium and, where installed,
  WebKit; CI installs it), `test_haptics.py`, the iPhone audit in `test_motion.py`. The card's on/off switch is per phone (`cw_hapoff`); helper switches carry class `hapx`,
  test buttons `data-hapt` (N's also `data-hsw`).
- **Settings scrolls on an iPhone again (issue #281).**
  Pete (iOS 27.2.1, Home Screen app): swiping up or down on Settings was really bad. Cause: the Settings folds (#212,
  shipped in 2026.11.21.131) made every section header a full-width 56pt button (`.sfold`, about 360x56 at 390 wide),
  and the Mac line (`.smac`, 362x44) is one too. Real buttons count as compact in `hswBig` unless taller than 64px, so
  each got a see-through iOS switch (method N). With most sections folded (only Money and The Mac start open) those
  headers stack up: measured at 390x844 in WebKit and Chromium, 55-65% of a screen of Settings was see-through switch
  (Live and Build: at most ~24%, Results ~15%), and a switch under the finger can stop iOS scrolling (#151). Ruled out
  by measurement: no re-render while scrolling (Settings isn't in the refresh loop; 2 DOM mutations over a full scroll),
  no long tasks (p95 frame ~18 ms in both engines), the tab swipe and pull-to-refresh skip inputs and only act on a
  mostly sideways / at-the-top drag, native switches (`.tg`) and sliders cover 1-6% of a screen, no `touch-action`,
  `will-change` or blur layer specific to Settings.
  Fix: `.sfold` and `.smac` carry `data-hsw="0"` (already in `HSWNO`), so they get no switch: scrolling first, as in
  #151. They keep press feedback and their tap (fold/unfold, jump to The Mac); they no longer tick on iOS 27. Every small
  Settings control (chips, choice and stepper buttons, the Mac's buttons) keeps its switch. Settings at 390x844 is now at
  most ~11% switch (the league chips). UI only: no setting, save, money, buy/sell, Pause or cap code touched.
  Tests: `test_settings_scroll.py` (new; fails on the old code): folded and unfolded, a drag from every kind of Settings
  line (section header, Mac line, switch row, slider row, Let it ride, choice row, moved-to-Build row, combo-mix row, the
  Mac's facts and buttons) starts on the line itself, never on a switch or slider (WebKit and Chromium), and in Chromium
  (real touch events through CDP) scrolls ~the dragged 216px and changes no setting or fold; no screen of Settings is
  over 25% switch; header and Mac line still work on a tap; small controls keep their switches. `test_motion.py`'s
  iPhone audit counts `[data-hsw="0"]` controls as exempt scroll surfaces.
- **Makeover phase 2** (UI only; no buy/sell/panel logic touched):
  - **Games** shows one live card per game you have money on, combos **and** single bets, spreads and totals
    (`api_games` puts a single on its game's card by the game code, or gives it a card of its own). Card: league and
    clock (red live dot), your side ("YOURS") and theirs with the score, the chance (rolling, with a bar) and a chance
    line with a glowing end dot (the Mac's `ticks`, plus what the page saw itself in `S.gh`), and chips for the bets
    riding on it. When someone scores the card pulses green (your side) or red (theirs), the number bumps and the
    phone ticks (`scoreWatch`). Tap pushes the game page. Skeleton cards while loading. `renderGames` calls `scoreWatch(allG)` (every game, not the chip-filtered list), so score memory (`S.gsc`) keeps updating for cards a bet-type chip hides and switching chips never fires a stale scored pulse (display only).
    **Both teams and both scores on every card (issue #95, display only):** their row shows the full opponent name, else the
    short code on the score (`sc.opp_abbr`), else "Opponent" when only their score is known; a card with no opponent score
    (tennis/UFC on Kalshi's live data) shows no number, never a fake 0 (a real 0 shows). The server fills the leg/single
    `opp` from the score when no odds-book match names the other side (college hoops). `test_gamecard_opp.py` covers it.
  - **Charts you can scrub** (`wireScrubs` + a spec in `S.scr[name]`): the game page's chance chart (readout of time
    and chance) and the Results profit bars; a haptic tick per point, refreshes wait while a finger is down
    (`S.scrub`), a short tap can open the point.
  - **The Sold moment** (`soldSheet`): a successful cash-out tap (the reply starts with ✅) gets the drawn-check sheet
    with what came back, the profit and %, a "You paid / Got back" stub. A loss gets a calm grey version (dash
    instead of a check, light haptic). While the page is open, sales smart sell / auto cash-out made by themselves
    show the same card stamped "SOLD BY SMART SELL" (`api_live` now returns `sales`, read-only from the sell log;
    only sales made after the page opened; each once). If a sheet is already open it's a toast instead.
  - **Wins** (`liveMoments`, diffing two Live loads): a small win = confetti + toast; a **big hit** (profit ≥ $50, or
    ≥ $15 at 5×+) = a full-screen moment (`bigWin`): the payout rolls up, rings pulse, two confetti waves, a double
    success haptic; tap to close. Each win once (`S.momSeen`).
  - **Results**: "Profit by day / week" bars (Day = last 14 days with results, Week = last 12 weeks; remembered),
    drag across for a readout, tap a bar for that day's or week's bets in a sheet. Skeletons for Results and the
    Build panel; empty states point to Build. `test_makeover2.py` covers all of this.
    **Dated by when the money moved (issue #91, display only):** both bars group each settled bet by when the
    transaction actually happened — the cash-out sell for a bet cashed early, else Kalshi's settlement time, else the
    Mac's detection time (`settled`), and only as a last resort the game/slate date — not the NFL game date. The engine
    captures the last sell fill as `cashed_at` and the settlement time as `settled_at` in `_fetch_account`;
    `realized_buckets(a, st)` derives the day and the week from that one realized date in the Mac's local tz (the week
    is `sunday_of` that day, the same rounding `week_of` uses), so day and week can't land in different buckets.
    `api_results` buckets both the per-day `day` and the per-week grouping with it; the detail sheet shows the buy date
    and the cash-out/settlement date so the grouping explains itself. No bet, P/L or buy/sell/panel logic changed.
    `t_realdate.py` and `test_realdate.py` cover it.
    **Live > Settled cards carry the date too (issue #207, display only):** `mine_page` adds `done_at` to each settled combo
    view (`done_stamp` = `realized_ts`: cash-out sell, else Kalshi's settlement time, else the Mac's own `bets.settled`; None
    = no date shown, never a guess; pending = None). The card shows a small grey line under the picks ("Today",
    "Yesterday", "Sat Nov 21", year only when it isn't this one) in the phone's own time zone (`doneWord`, `.sdt`), and
    "Newest" sorts by it. Results' History rows already carry the day; settled singles on Live are open positions with no
    realized time, so they have none. Tests: `t_realdate.py`, `test_settled.py`.
- **Makeover phase 3** (UI only; no buy/sell/panel logic or thresholds touched): every remaining screen in the same
  motion system.
  - **Offline / reconnecting**: `api()` reports each answer to `netUp()`; a failed request or a dropped live link
    (`S.live_ok===false`, or the phone offline) for more than ~1.2 s brings up a calm pill under the header,
    "Reconnecting to your Mac · Updated 40s ago" (the stamp counts from the last good answer, `S.okAt`), which says
    "Back online" briefly when it returns. A screen with nothing to show yet gets an error card with **Try again**
    (`errCard`/`retry`) instead of an endless skeleton. Settings and What's working have their own skeletons.
  - **Header** tucks in once you scroll on a phone (`body.hc`, with hysteresis). **Pull to refresh** works on every
    tab: rubber band, a ring that fills, a tick at the threshold, a spin, then a check (`load(view, true)`).
  - **Safe areas** for the Home Screen app (side insets, bottom sheets clear the home indicator), **keyboard-aware
    sheets** (`visualViewport` → `--kb`, `kbSet()`; the sheet rides above the keyboard and the field stays in view),
    sheet content staggers in, a light backdrop blur.
  - **Settings**: Let it ride is a slider with five detents (a haptic tick per step, the name pops, dots follow;
    same `ride` value 0–4). Every slider's value pops as it moves; switches have a springier knob; "Saved" pops.
    Buttons that do something on the Mac report back on the button itself (`btnBusy`/`btnState`: spinner, then
    "✓ Done"/"✓ Sent" or "✕ Didn't work"), and **Update now asks first** (it restarts the watcher).
  - **Build**: board prices, panel stakes and combo chances roll with green/red flashes (`data-num`, `cent` format);
    picking a team pops; the slip bar slides in once; a fresh quote rises in with a bar draining over its 20 s (also
    on Live's idea Buy buttons and the slip's Buy); Buy anyway stays the yellow button; fold chevrons turn and
    sections rise in; leaving a panel bet out animates; the first Approve/Add tap arms the button (orange, "Tap again",
    a 4 s draining bar). Panel cards show a **tiny price line** (Kalshi price, or a combo's share of fair) from what
    this phone has seen in the last 36 h (`cw_pxh` in localStorage); it appears only with 2+ readings.
  - **Results**: KPIs roll, the edge bars grow in on arrival, What's working tabs crossfade (rows stagger) and it
    says "updated just now" (not "now ago").
  - **Morning recap streak** (`streakNote`): 2+ days up = a flame, "N days up in a row" and a dot per day (up to 7);
    one day up = a gentle "another good day starts a streak"; a down day shows nothing.
  - **Login page**: soft entrance (logo pops), press feedback, a haptic on every tap and on a Face ID failure.
  - **Light mode** fixes (`color-scheme`, a theme colour per scheme, warmer "You, on Kalshi" tag, softer shadows,
    visible switch track), and a fix for Settings › Accounts showing "Not connected" as a label.
  - `test_makeover3.py` covers all of this at phone (dark and light) and desktop sizes, plus the login page and a
    reduced-motion run.
- **Settings folds, jump chips, search and the Mac line (GitHub #212, UI only; no setting, switch, save or Mac action changed).**
  Every Settings section (`scard`, `watcher/spa/settings.js`) folds with a chevron: the header is one real button
  (`.sfold`, 56 pt, under `hswBig`'s 64 pt so it keeps its iOS tick) and the body is the same `.fold` grid as Live's
  sections, remembered per phone as `cw_fold_set_<id>` (`sOpen`/`sShow`/`sTog`; Money and The Mac start open, the rest
  folded). A folded card's badge (`sBadges`: "N of M on" switches, Watching/Off for Killer and Standing orders, the version
  on The Mac, Kalshi connected) updates on every change. The body stays in the page (hidden), so nothing re-renders to open
  it; a test that needs a folded control calls `sShow('<id>', true)` first. The chips (`.sidx` buttons, never links, so they
  get the haptic tick) jump to a section and open it: a sticky row under the header on a phone (`--toph`, kept by
  `sAfter`), the side index on a desktop. The search box (`sFind`, `S.sq`, the input keeps focus across redraws) filters
  rows (`.srow`, `.kv>div`, `.mixr`, `.sact`) by name and description across every section **in the DOM, without
  touching the saved folds** (`.set.sq` forces sections open; clearing restores them; "No settings match" when empty). The
  "The Mac · version X · up to date / update available" line (`macLine`) sits under the title and opens The Mac. Test:
  `test_settingsfold`.
- **Small no-money UI wins (#404 #405 #406 #408 #353 #368 #402 #403 #275; presentation only, nothing in buying, selling, sizing
  or the order paths changed).** Touches Results, Build, Live, Long shots, Overlap and the Closed-bet page.
  - **#404 Comebacks header** is a real `<button class="cbh">` with a keyboard focus ring, `aria-expanded` and a one-shot open
    animation (`cbin`, `cbchev`); `cbTog()` puts focus back on the header after the redraw.
  - **#405 Tappable rows:** Results history rows (`.hrow2`) are `role=button` with a tab stop; Enter and Space work (a global
    handler in `smallwins.js` for any `[role=button][tabindex]` that is not a real button). The Build "Skipped" card is no
    longer a button wrapped around a button: the card opens the detail and "Tap for a fresh price" is its own 44px button
    (`.prbtn`).
  - **#406 Closed bet:** a network error or malformed answer shows "Couldn't load that bet" with Try again; "We can't find
    that bet" shows only when the server says `found:false`. The retry area keeps its height so the page does not jump.
  - **#408 Inline handlers:** game, combo and pick ids are passed through `data-t` / `data-ev` and read with `this.dataset`, not
    interpolated into `onclick` strings (`pToggle` and `pStakeSheet` ids were left alone). `onclick` stays because the press and
    haptic layers key off `[onclick]`.
  - **#402 #403 Reprice feedback:** `pReprice` no longer fires a haptic or toast after the await. A failed or unreachable
    reprice shows inline on the card (`pRepFail`: "Check Kalshi", "Paused", "Just priced", or "Couldn't get a fresh price",
    each ending "Nothing was bought."), and a later success replaces it. Only `panel_reprice` is called.
  - **#353 (client half only):** a long-shot price failure shows an inline `.lsfail` reason instead of a toast, and an unknown
    outcome (`res.check`) keeps saying "Check Kalshi" across Build refreshes in this page (`S.lsChecked`); display state
    only. Skipped: carrying the unknown-outcome state from the server, because it touches the buy path and rule 8.
  - **#368 Overlap:** "Add anyway" keeps its width (`min-width`) and the list re-renders with a FLIP slide
    (`flipSnap`/`flipPlay`) instead of jumping; the error haptic after the await is gone.
  - **#275:** a "bad" idea answer shakes once (`shk`, one-shot); reduced-motion turns every new animation off.
  - Files: `watcher/spa/smallwins.js`, `smallwins.css` (new, in `MANIFEST.json`), `results.js`, `build.js`, `combo.js`, `games.js`,
    `game.js`, `ideas.js`, `live.js`, `longshots.js`, `overlap.js`. Tests: `test_smallwins_ui.py` (dark and light at 390x844:
    roles, keyboard, focus ring, one-shot animations, failure feedback, retry, no JS errors, no sideways scroll);
    `test_reprice_ui`, `test_comeback_ui`, `test_closed_ui`, `test_overlap_ui`, `test_longshots_ui` still pass.
- Next makeover work (Kalshi-style game page drill-down, shareable result card, more charts): `ROADMAP.md` and issue #12.
- **Tickers and ids travel as data, not as code, in tap handlers (#247, part of #408).** Buttons in the web app used to paste
  a ticker or id straight into the JavaScript of their `onclick` (`ssPrice('${x.t}',this)`). Even with `esc()` that is not
  safe: the browser decodes `&#39;` back to `'` before it runs the handler, so a ticker holding a quote could end the string
  and run code. Now each such button carries the value in a `data-*` attribute (escaped with `esc()`) and the handler reads
  `this.dataset.<name>` when tapped. The handler stays inline on purpose (not a document-level listener):
  `event.stopPropagation()` and bubbling work exactly as before. Same actions, endpoints and guards; nothing about buying,
  selling, Pause or rule 8 changed. Converted: `sell_single.js` (Sell sheet buttons), `build.js` (panel Skip/amount, Buy
  straight in rows, slip bar and slip card, Flip a team), `build_cards.js` (singles card), `combo.js` (Hedge/Ask/Sell),
  `game.js` (Buy a team), `ideas.js` (price/buy/pass/not now/dismiss/open), `longshots.js` (quote/buy), `live.js` (cash-out,
  smart-sell chip, row open, Hedge sheet, Cash out sheet; NOT the Decision cards at `live.js` lines 97-103, whose Keep, Cash
  out, Hedge and Ask buttons still paste the ticker into an inline `onclick`), `access.js` (copy link). Still inline (not converted, no change in this release): `overlap.js` line 15 (Add anyway), `pick(...)`
  in `build.js`, `openCombo`/`openGame`/results/overlap handlers, and `game.js` line 35. Test: `test_onclick_data_ui.py`
  renders each of these with a ticker holding a quote, angle brackets and an ampersand, taps every button and checks the
  handler got the exact string, nothing ran as code and the onclick text never contains the ticker; plus a source check that
  converted handlers stay converted.

#### UI polish batch 2 (issues #436, #454, #455, #437, #440, #281)

- **44px tap targets (#436, #454):** one rule in `app.css` gives `.dbtns .btn` (Pass / Buying / Cash out / Hedge), `.sheet .btn`
  (Done, Copy code, Copy address, closed-bet Try again), `.srow .btn` (Settings rows such as Secure address › Try again),
  `.empty .btn` (the "Couldn't load this screen" Try again) and `.sbgo .btn` a `min-height:44px`.
- **Screen readers (#455, #437):** every `<span class="spin">` is `aria-hidden`; the disabled "Buying…" buttons carry `aria-busy`.
  The shared sheet (`#sheet`) is now `role="dialog" aria-modal="true"` and `modal()` names it from its first `<h3>`.
  The one-time log-access code sheet keeps its short wording; its button row just gets a little breathing room.
- **Best bets wording (#440):** `exitWhen` reads "about 41 min from now" (minutes from now, not minutes into the game).
- **Settings scroll (#281, partial, not confirmed on a device):** range sliders get `touch-action:pan-y` so a vertical swipe that
  starts on a slider scrolls the page. The other suspects were checked and are already fine: the swipe-between-tabs, pull-to-refresh
  and scroll listeners are all passive, and Settings has no backdrop blur. #281 stays open until Pete says it feels right.
- **Tests:** new page test `test_polish2_ui.py` (phone size, dark and light: heights, aria, dialog role, wording, slider
  touch-action); `test_bestbets.py` expects the new wording.
- **Dev Mac log access hardening (#528, #380, #378).** `log_db_connect` sets `SQLITE_LIMIT_COLUMN` to `LOG_DB_COLUMNS_MAX` (100), so a result
  with more columns is refused ("too many columns", a plain 400) before a huge row is built (`t_logs_db.py`). In `log_answer` a line over
  `LOG_LINE_HUGE` (20,000 chars) becomes `[line too long]` before scrubbing (`t_logs_caps.py`); lowering `LOG_RATE` to 10 a minute waits on
  measuring the real Mac. Turning log reading off and "New code" ask in the app's bottom sheet (`modal()`), not `confirm()` (`test_logaccess_ui.py`).

**Release 142: Polish C: real-offer switch wording, calm error box, error buzz on iPhone (issues #542 #545).**

Display and wording only: no buy, sell, sizing or setting behaviour changes.

- **#542 Real-offer switch wording** (`watcher/spa/settings.js`, CLAUDE.md "Switch off" bullet). The "Off" text now says the switch
  covers every sale it lists: take profit, lock-in, smart sell, plan sales and the guarded stop-loss. Each sells only on a real
  offer already in hand. The code is unchanged (the stricter behaviour stays, as CLAUDE.md says is deliberate); only the words
  were wrong. If Pete would rather lock-in and stop-loss keep asking when the switch is off, that is a scope change for him to
  decide.
- **#545 Error box fades in once** (`paintErr` in `common.js`, `.berr.still` in `app.css`). A repaint rebuilds the box, so it used
  to fade in again each time. It now remembers it was shown and is rebuilt already settled; a new failure still fades in.
- **#545 Error buzz on iPhone** (`hap`/`hapOwed` in `haptics.js`, tap listener in `common.js`). iPhone ignores a buzz that comes
  after an await. On an iPhone, `hap('error')` outside a tap now leaves an 8 second note, and the next real tap plays the error
  pattern inside itself (once). The inline box and toast still show the reason at once. Not verifiable on a real phone here.
- **Already done, nothing added:** #213 and #196 (batch E, PR #535), #195 and #518 items 1 to 3 (PR #547). #518 item 4 (a single's
  break episode never closed) is #316 item 1 and belongs with the money-path work.

Tests: `test_polish_c_ui.py` (phone, dark and light).


#### Polish E: no double refresh after an incomplete account read (issue #457)

**Section:** every screen that refreshes when money moves

Display refresh only: nothing about buying, selling, sizing or balances changes.

- **#457 (double-stamp half):** when an account read left a combo out (its legs couldn't be read) and a position or the
  balance really changed, screens were told to refresh. The very next complete read then saw the same change against its older
  copy and told them to refresh again. Now that second read stays quiet when only the already-announced money change differs and
  no combo changed (`money_note`, `nfl_combo_planner.py`). The no-id failed-sale key half was already fixed in #523.
- **Already done on develop, no change here:** #435 (`pReprice` restores focus and announces via `#repLive`), #438 (Comebacks
  panel slides closed), #439 (Add anyway spinner and "Showing..."), #456 (Buy button keeps its width, polish-b / #557),
  #414 (Best bets, Single games and Buy-lines already drop any market Pete holds, just bought or has an unclear order on, via
  `held_markets()`, #419). Only a combo card that happens to include a held single stays listed; that is a different bet.
- No screenshots: this PR has no visible change.

#### Log access batch E: one-paste setup for the dev Mac (display and tooling only)

**Section:** Settings › This Mac › "Let the dev Mac read logs"; `tools/read_prod_logs.py`

Nothing about buying, selling, sizing or any number the app tunes changed. Log access stays read-only.

- **#379:** the one-time code sheet has a **Copy setup command** button. It copies one Terminal line that saves the address and
  the code in the dev Mac's keychain (under the names `read_prod_logs.py` already reads), then prints a hint. The line is built in the page
  from what is on screen and goes only to the clipboard (never sent, logged or stored); its leading space keeps it out of shell history where that is on.
  `tools/read_prod_logs.py --problems` is a one-word grep for `refused|check|failed|held|Traceback`.
  Tests: `test_logaccess_ui.py` (button, command shape, quote escaping, 44px, light and dark), `t_logs_problems.py`.
- **Already done on develop, no change here:** #528 (result column limit, `LOG_DB_COLUMNS_MAX`), #378 (app sheet instead of `confirm()`
  in `logaccess.js`), #380 (long-line cut to "[line too long]" and the under-1-second worst-case assertion in `t_logs_caps.py`).
  PR #532. `LOG_RATE` stays at 30/min until a real-Mac measurement says otherwise.

#### Housekeeping pass (#544, #542, #433, #478, #559)

No product behaviour changed.
  - Already on develop, nothing built: #544 (CLAUDE.md hard rule 9 already points at `docs/LOG_ACCESS.md` and the tool; one description of the rules), #542 (Settings wording names every sale the switch covers; CLAUDE.md folded it in release 142), #433 (signal_shadow DDL once per open database, PR #534), #478 (PR #546).
  - Test added (`t_push_gate`): a held Buy-idea push goes out at the end of a real `panel_collect` pass, once, and only after Smart Buy's verdict is written.
  - `t_orderbook` "caps at the whole contracts on sale" passes on develop. It reads the watcher's source from `wtest/combo_watcher.py`, which only `tests/run_checks.sh` sets up; run on its own outside that folder it reads an empty string and fails. Not a code bug.

**Fast feed spring: late, close and held games are read faster (issue #1215, MONEY timing only).**
- Pete: "when we get down to the last few minutes of a game, checking the score every 10 seconds is not enough." Kill switch `fast_score_off` (default False = ON; True, junk or an unreadable settings file = the old cadence everywhere; it covers scores AND prices). Wired like the other switches: CFG, `SHARED_KEYS`, engine `WATCHER_SYNCED`, watcher `SYNCED` and its settings list, desktop `switch()`, phone settings `tgl`. Read through `fast_feed_on()` (= `lv_flag`).
- Where live scores were polled (all kept): the engine's `fetch_scores` (default age 45 s, the watcher lowers it to 8 s), the web app's `paced_fetch_scores` (age 5 s, floor 4 s, 36 reads a minute, back-off 8 s doubling to 60 s), the watcher loop (5 s while a held game is on, else `refresh_secs`, never under 3 s), the live snapshot (5 s) and the game page (polls every 2 s, redraw gate 3-3.5 s).
- What changed (engine section "the fast feed spring", right after `fetch_scores`): pure `ff_level` (0-3: late = last 5 min of regulation or last 2 min of a half, last minute and overtime = top; "close" is a per-sport swing; a held game counts; never lower when later, closer or held), `ff_interval` (5 / 3.5 / 2.5 s; never under `FF_FLOOR_S` = 2.5 s, never slower than the old pace), `ff_backoff` (the old pace, doubling to 60 s after a failed read), `ff_jitter` (+/-15%), a per-minute budget (`FF_CAPS`: 40 score reads, 30 book reads). One thread (`ff_loop`, main machine only, never the backup) reads ONE scoreboard per hot league and ONE shared `books_batch` for every hot or held ticker; a 429 keeps the last good board. A held, late, close game that moved wakes the main loop early (`ff_wait`), never sooner than 3 s after the pass ENDED, however long the pass took. `fetch_scores` with no explicit age uses `ff_scores_age`; every explicit trading-guard age (`max_age=...`) is untouched. The game page gets `fast` from `/app/api/game` and polls and redraws every 1.5 s for a hot game (`GAME_HOT_GATE_MS`); the pinned 2 s / 3 s / 3.5 s constants are unchanged.
- No gate was loosened: the fresh-score floor, every confirmation span, the two-sided-book and price-age checks are the same. Sale, hedge, cut and buy paths still re-read a book with `book_depth(max_age=0)` at decision time, so faster pricing changes WHEN a decision is looked at, not the price it is made on. Kalshi's display-only live data never reaches this lane (checked by `t_kalshi_live`).
- What the sources really do (measured with `tools/feed_latency_probe.py`, public endpoints, counts and seconds only): ESPN's scoreboard is `Cache-Control: max-age=2` while a game is on (7 s idle), has no ETag or Last-Modified (no conditional requests), and its summary is max-age 9; Kalshi's market and series LISTS are CDN-cached 15 s (so never polled faster), a single market 5 s, and order books are uncached (live). Proposal only, not built: the recorder's websocket (needs a signed key handshake, intentionally off) would push book changes instead of polling.
- Tests: `tests/suite/t_fast_feed.py` (switch, monotonic cadence, floor, never slower than old, back-off, jitter, budget, lanes, mutants).
