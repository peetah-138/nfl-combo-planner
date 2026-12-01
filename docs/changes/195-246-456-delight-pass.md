# Delight pass: calm moments, one-time count-up, faster tab switches (issues #195, #246, #456, #213)

**Section:** "Live page" / motion (display only)

Display only. No money number, price, decision, setting or request changes; nothing here fetches or wraps the page's request function, and it adds no haptic call. New files: `watcher/spa/delight.js` and `watcher/spa/delight.css` (last in their lists in `MANIFEST.json`, `delight.js` just before `boot.js`). It wraps four display functions (`liveMoments`, `faCard`, `rollNums`, `renderLive`), each returning what it always returned; an error inside is swallowed.

- **Winning day.** When Today's profit crosses from zero or less to above zero between two consecutive real Live fetches (90 s apart at most, never a cached copy, never while hidden or in reduced motion, at least one finished bet), the hero glows once (opacity only), a small burst fires (unless a win moment already did) and a toast says "Day in the green · +$X.XX today". Once per calendar day (`cw_dayup`).
- **New autopilot lesson.** "Full auto learned something: <lesson> <its own dollar note>" (+N more), tap goes to Settings. First sight on a phone is silent (it remembers the list, `cw_fa_seen`, 12 kept). It only shows when the lessons card is drawn, that is on Results and Settings; Live does not load it.
- **Hero count-up (#195).** The four Live hero figures count up from 0 in 420 ms once per page load, only on the first fresh paint: never on a refresh, a cached copy, a `data-still` figure, while hidden or in reduced motion. The final text is in the DOM and the aria-label from the first frame.
- **Tab switches under 150 ms.** View transition old 70 ms, new 120 ms, `main.enter`/slides 140 ms, staggered children 130-140 ms. Skeletons already exist and are unchanged.
- **Press and release.** Tappables spring back on release (`--spring`), only when the finger is up so the press stays instant. (Pull-to-refresh is left as it was: the page has no transition to spring, and an overshoot curve on it let the Results page slide sideways past the screen edge, which test_fa_badge_ui caught.)
- **#213.** A page that just reloaded for an update (`cw_vrl` under 8 s old) fades in over 350 ms.
- **#456.** The working button already locks its width (`fbPend`); the page test now checks it.
- **No-motion test mode.** `?nomo=1` (or `cw_nomo=1`) makes `matchMedia` report reduced motion and kills every animation and transition in css. Playwright `reduced_motion='reduce'` works too.

Already present, so not rebuilt: "Showing..." copy (#439), the profit cash-out celebration, empty-state float, `.prs` pressed state. Not done: #438 (results.js, in flight elsewhere), #206, #196 (need design calls).

Tests: `t_delight.py` (engine: exact values of the pure logic plus static checks), `test_delight_ui.py` (390x844 page test: nomo, tab skeleton, day moment once, lesson toast once, pressed states, no re-roll on refresh, reduced motion, button width).
