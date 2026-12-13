# Live soccer pitch and baseball diamond scenes (#1224)

Display only, in `watcher/spa/scenes.js` / `scenes.css` beside the hockey rink and basketball court. They read ONLY the scoreboard row `fetch_scores` already fetches (no extra call): `_soccer_scene` / `_baseball_scene` put a side-neutral `scene` on the live row, and `api_game` returns it via `leg_score`.

- Soccer: the ESPN clock on a 90-minute rail and card pips, with a goal or red-card moment when the row's own `details` list gains one. No list = clock only; counts are never guessed from the score; an own goal names no side.
- Baseball (sport `mlb`): inning, bases, outs and count only for the keys ESPN sent, and a run ripple when the two scores' sum rises. The app has no MLB league yet, so the diamond appears only once a baseball row exists.
- Moments never play for the first look, a drop, or under reduced motion / the motion kill switch. Never fake a field the feed lacks.

Tests: `t_fieldscene.py`, `t_fieldscene_logic.py`, `test_fieldscene.py`.
