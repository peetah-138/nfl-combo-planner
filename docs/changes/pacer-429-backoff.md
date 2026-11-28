# Score pacer 429 back-off (#694)

**Section:** Server score reads (display only)

The score pacer's back-off (8s, doubling to 60s) never started after ESPN 429s. A 429 was saved as an empty board
with a fresh timestamp, so the pacer saw bad, good, bad, good and never reached two bad reads in a row.

- **Fix.** The engine's `fetch_scores` now records whether ESPN hit a 429 or 5xx (404/400 are not back-off reasons) (per thread, `SCORES_TLS`). The
  server pacer counts a read as bad when that flag is false, using a small `score_read_good` helper. The saved board
  is unchanged, so every other reader sees exactly what it saw before.
- **Unchanged.** 4s floor, 36 reads a minute across leagues, engine loop age of 8s. Reads with an explicit `max_age`
  (`_game_over`, `live_side_fair` and every other trading guard) still bypass the pacer entirely and are never slowed.
- **Tests.** `t_server_cadence.py` covers two and more 429s in a row backing off, a real empty 200 staying good, and
  the explicit `max_age` bypass.
