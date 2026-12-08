# 204: Spectacular pass (issue 172), display only

Nothing here reads or changes a price, bet, cap, Pause, setting or rule. No dollar amount ever counts up.

- **Leg-progress strip** (`watcher/spa/spectacular.js` + `.css`). A thin strip along the bottom edge of every waiting combo with 3 or more
  legs: one segment per leg (bucketed to 24 for a huge slate), green won, red lost, amber under way, grey waiting. Absolutely positioned,
  so no row moves. Ticks in once on first sight; a segment springs and glows when a leg lands.
- **Live-score pulse.** One soft ring on a leg chip whose score really changed between two pictures (6 per paint at most).
- **Sold / Bought lock-in.** A profitable sale sends two rings from the check and a soft green halo; a loss or flat close stays sober.
- **Depth and hover lift.** A 1 px top-edge light on cards (dark and light), and a 2 px spring lift on tappable cards for a mouse only.
- **Vector app icon.** `/icon.svg` (same mark as the PNG), listed in the web manifest next to the PNG, linked in `index.html`, and drawn
  in the boot splash mark so it is crisp on any screen.
- **Safety.** All effects are gated on `Motion.ok({live:true,stale})` (reduced motion, `data-motion=off`, a hidden tab and a stale feed give
  the final state with no animation) and claimed with `Motion.claim`. Keyframes animate transform and opacity only; nothing loops.
- **Tests.** `tests/suite/t_spectacular.py` (pure logic under node, static checks) and `tests/suite/test_spectacular_ui.py` (page test:
  strip, no layout shift, landed-leg spring, score pulse, Sold rings, reduced-motion path, hover, no count-up).
