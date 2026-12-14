# Thin-edge recorder: soccer games with a missing team (issue #1291)

**Section:** Thin-league edge recorder (measure only)

The recorder's soccer pass logged `thin edge soccer skipped: IndexError` every 5 to 10 minutes. Cause: `te_pass` handed every game
from `week_games` to `attach_fair`. `week_games` keeps any game with two markets, so a soccer game can arrive as one team plus a
draw (the other team's price fell outside 2c-98c and was dropped) or as two draws; `attach_fair` then reads the other team by
index (`names[1 - i]`, `names[0]`) on a list that is too short. Tennis, UFC and EuroLeague have no draw market, so only soccer hit it.

Fix: new engine helper `te_clean_games(games)` (inside the thin-edge block) keeps only games with exactly two teams and at most one
draw; `te_pass` calls it between `week_games` and `attach_fair` (an older engine without it falls back to the unchanged games).
Those games cannot be compared with a sharp line anyway, so the recorder skips them. Measure only: the shared `week_games` /
`attach_fair` and every order, price, Pause and cap path are untouched, and the cleaner only builds a new dict for this pass.

Tests: `t_thin_edge.py` section H reproduces the raw IndexError, covers the cleaner, runs `te_pass` end to end on a feed with a
lone-draw game, and has mutants (cleaner keeps everything, accepts one team, two draws, zero teams).
