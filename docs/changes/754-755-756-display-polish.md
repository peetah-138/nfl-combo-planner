# Release 155 follow-ups: wording, stale note, test placement (issues #754, #755, #756; display only)

**Section:** Full auto card, Live/Build/Results screens

- **One word for the per-setting control (#754).** The Autopilot buttons said "Freeze this / Unfreeze this" while the rest of the card says "paused by you". They now say "Pause this / Resume this" (aria-labels "Pause <name>" / "Resume <name>"); the Back to start sheet says "Paused settings". Internal names (`faFreeze`, `autopilot_freeze`, `frozen`) are unchanged.
- **One label for an unknown outcome (#754).** Sheets and toasts in the web app said "Check Kalshi" in the title and "Check Live" in the body. Every client string (`checkLive` default title, build.js, ideas.js, longshots.js, press.js, sell_single.js, buy_straight.js) now says "Check Kalshi". Strings that come from the Mac (nfl_combo_planner.py) are untouched.
- **What-I-learned line (#754).** "since the 2 I can measure" now reads "I can measure 2 of them so far: net $X after fees."
- **Quiet stale note (#755).** When a refresh (`load`) fails but the screen keeps its last drawing, `staleNote()` shows "Showing the last update. It could not refresh just now, and it will try again." at the top of the screen (`#stalenote`, `role=status`). A good refresh removes it. The "Couldn't load this screen" card for a screen with nothing drawn is unchanged.
- **Weekly line bold from a flag (#756).** `fal_view` returns `week_quiet` (true for the no-changes week); `faLessons` uses it, and falls back to the old "made no changes" text match when the flag is absent.
- **Test placement (#756).** `test_fa_badge_ui.py` now injects the Full auto card data into the real Results and Settings screens and checks the card there, plus the new buttons and the stale note.

Tests: `test_fa_badge_ui.py`, `t_learned_note.py`, `t_nomoney_f.py`, `test_newversion.py`. Nothing in buying, selling or sizing changed.
