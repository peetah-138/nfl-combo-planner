#### Motion package 4: Results and Games polish (display only)

**Section:** Results / Games screens. All in `watcher/spa/motion_results.js` and `motion_results.css`. No money path is touched; nothing is fetched.

- **KPI count-up.** Only the non-money Results tiles (return %, won, cashed) count up; dollar tiles never count and show their exact value at once. These count up (500 ms at most, `Motion.count`) on the first paint of a visit, i.e. when the page was
  empty or a skeleton was showing. The tile's text is the true value from the first frame; only the drawn digits count. Zero, dashes
  and text stay still. A refresh, a filter tap or a stale redraw never counts.
- **Layout-shaped skeleton.** The Results loading state now ends in a heading plus three history-row shapes (legs line, title line,
  three number columns), so nothing jumps when the data lands.
- **Line draw-in.** The win-chance line on Games cards (first paint only) and the value chart in a combo sheet or game page (not if one was
  drawn in the last 8 s, since refreshes repaint it) draw left to right with a clip reveal.
- **List crossfade.** A history filter or sort tap and the Games bet-type chip fade the list (120 ms, no slide, no re-stagger).
- Gated by `Motion.ok()`: off under reduced motion, `data-motion=off` and a hidden tab. Only transform, opacity and clip-path animate.
  No new keyframes or infinite loops. The existing bar growth, P/L pop and list stagger are not duplicated.
- Tests: `t_motion_pkg4.py` (exact values and static checks), `test_motion_results.py` (count-up with true text, no recount on repaint,
  reduced and off do nothing; dark and light).
