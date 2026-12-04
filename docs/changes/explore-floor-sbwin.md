# Exploration floor extended to the hold-route win-chance bar (follow-up to #885)

**Section:** Autopilot (Lessons) / Smart Buy

The Release 162 exploration floor (`EXPLORE`, `ap_starved`, applied in `_fal_plan`, wording in `_explore_words`) now also covers
`sbwin`, the hold-route win-chance bar. Before, `sbwin` could tighten a level a day up to Pete's top level (4, a 60% win chance)
with nothing stopping it from skipping nearly every hold-route buy, which would leave too few hold-route buys to learn from. The floor works as a cap: it never lets the bar cut more than 85% of a league's hold buys.

Same rules as the bar and Smart Buy's level, unchanged code path (the generic per-league loop in `_fal_plan`):
- Over the evidence window, if the league's `sbwin` level already skips more than `EXPLORE["max_skip"]` (85%) of that league's settled
  hold-route buys (20+ of them, `EXPLORE["min_n"]`), it may not tighten further. Its tighten candidates (the gated one and the
  edge-decay one) are still computed; if either would have qualified there is NO step either way (a loosen on the same setting is
  vetoed, as with "both ways at once"); otherwise the tighten is dropped and a gated loosen proceeds through the existing path (shared
  `ap_gate`, paper confirm, brake priority, hold, one step a week, freeze, Undo). The floor never proposes a loosen itself.
- Per league, fail closed: an unreadable row (now including a non-finite `win`) is dropped by the loader, so it never reaches the floor and is still safe; if the floor itself ever cannot read a league's rows, that league takes no step and other leagues carry on.
- The card/status line reads, for example, "The NBA hold-route win-chance bar already skips about 90% of its own buys, so autopilot
  won't raise it further" (no dollar amounts), logged at most once a day per setting.

**skipfilter is deliberately not floored.** Its evidence rows are the slots Smart Buy's gate already skipped (`sb_paper` role
'skip'), so "share skipped" over them is near 100% at any level and says nothing about whether real buys are being starved; a floor
there would only freeze it. Its range is the same 0 to 4 and it still shares the same-week partner rule with sbev and sbwin.

Skip-only: nothing here buys, sizes, raises a stake or touches sells, guards, hedges, `SB_WIN_MIN`, Pause, caps or rule 8; no setting
moves outside Pete's limits (the bounds 0 to 4 and the shared evidence gate are unchanged). It can only make `sbwin` stay where it is
or step back toward the start.

Tests: `t_autopilot_explore_floor_sbwin.py` (pure check, control tightens under the limit, starved = no tighten + words, gated loosen
proceeds, brake week and inside-the-week waits, both-ways and fading-edge vetoes, per-league fail closed, frozen); the existing
`t_autopilot_explore_floor.py` list assertion now includes `sbwin`.

ROADMAP: none
