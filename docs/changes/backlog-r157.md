# Backlog sweep r157, display only (issues #652, #717)

**Section:** Build page, Settings motion

Almost every item on the Nov 26 no-money list was already closed or shipped, so this sweep took the open display leftovers.

- **#652 fair-chance bars:** the thin bar under each Build pick (`.mrow .pickbtn::after`, width = fair chance) was green for every
  pick, so a 20% chance looked as healthy as an 80% one. A pick under 50% now gets the `lo` class (`build.js`) and a quiet grey bar
  (`build.css`); 50% and up stays green, a picked leg stays the accent colour. Colour only, no number or order changes.
- **#717 motion6 minors:** the Saved line builds its text as a text node (no `innerHTML` from a message); ticker, stake key and
  setting key selectors go through `cssEsc` (`CSS.escape` with a fallback); the shimmer pause (`m6hide`) is also set at install so a
  page opened in a background tab does not run it; a number lift inside an accent button keeps the button's colour.
- Left alone: the #717 items that touch the score board or the autopilot (money gate), and the #695 items in `press.js`.

Tests: `t_polish_r157.py` (source checks, motion6 loads under node); `t_motion_m6.py` and `t_polish_r2.py` still pass. Display only.
