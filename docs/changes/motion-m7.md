# Motion M7: Live tab and Your Combos list (display only)

**Section:** Delight and motion (SPA). Adds `watcher/spa/motion7.js` and `motion7.css` (listed after `motion6` in `MANIFEST.json`).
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

ROADMAP: none.
