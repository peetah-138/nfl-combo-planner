### Fix: the boot splash's app-icon square no longer lingers over the app

**Section:** Motion (boot splash, `watcher/spa/motion4.css`). Display only; no money path.

After the splash cover lifted, the 64 px blue-to-purple app-icon square stayed fully visible, floating over the Live screen (over "Your
combos" and a metric card) for up to about a second, until the 2.4 s fallback. Cause: its entrance animation `m4mark` used
`animation-fill-mode: both`, whose held end state (opacity 1, no transform) overrides the `html.m4go` fade and scale-up. It now uses
`backwards`, so the entrance still plays and the lift fade (opacity and transform only) takes over. Seen first in the motion polish 4
screenshots; present on develop before that PR.

Test: `tests/suite/test_splash_mark.py` (cold load at phone size, reads the mark's opacity 400 ms after the lift; fails on the old CSS).
