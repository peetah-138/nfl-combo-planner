# Build, Settings and self-tuning motion (package M6)

**Section:** Build page, Settings, self-tuning (knobs) cards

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

ROADMAP: none.

Tests: `t_motion_m6.py` (exact-value tests of the pure logic under node, css and manifest checks).
