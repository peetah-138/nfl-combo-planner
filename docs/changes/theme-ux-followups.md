# Theme / phone game page follow-ups (display only)

Low-severity leftovers from #1228. polish5.css's two card-shadow theme arms now use the `:where()` twin convention (no more bare `:root[data-theme]` at (0,3,0)); `login.html` honours the saved `cw_theme` (head script in try/catch, plus data-theme twins for its light rules); dead `.gpl` CSS removed from `phone_game.css`; the game strip reads "could pay $X" instead of "$X riding". No count-up, no trading code.

Tests: `st_theme_ux.py` extended (the specificity check now also catches `:is(`/`:` after the selector); `test_theme_ux.py` expects the new wording.
