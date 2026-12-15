# Motion pass 5 (#1316)

Display only. No decision logic, gate, or data changed. Everything new uses transform and opacity only, and is off under reduced motion, `data-motion=off`, and a hidden tab.

| Moment | Before | After |
|---|---|---|
| Settled win | a toast and a card stamp | a quiet seal (glow, disc, ring) behind the toast; the card stamp now slams in with a spring. No dollar count-up. |
| Smart sell executed | sold-at-profit glow animated `box-shadow` / `text-shadow` (paints every frame) | the same glow as an opacity fade of a pseudo-element (compositor only) |
| New buy arriving | the row simply appeared | a short edge bar and wash on the new row (at most three rows, only for a real new key after a real earlier picture) |
| Number changes | digits could shift width as they ticked | tabular figures on counting numbers |
| Loading | skeleton bars | a sweep over the pending bars reusing the existing whitelisted sweep keyframe |
| Pull to refresh | content snapped back | content eases back in on finish |
| Empty states | emoji | line icons with the accent gradient, same tile size |

Audited and left alone: tab transitions, `.bar i` width fills, rowpop/rowburst, the check draw and the pull ring (already compositor-friendly), and the skeleton-to-content crossfade (already in polish4/motion7).

Tests: `t_motion_pass5.py` (exact values, static guard, 11 mutants), `test_motion_pass5.py` (390px, dark and light, reduced motion, kill switch).
