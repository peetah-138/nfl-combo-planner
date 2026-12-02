# Release 157 delight follow-ups: plain words and the stale note (issue #795)

**Section:** "Full auto" card and "Results page" (the stale note)

Text and screen changes only; no money logic, limits, caps or selling behaviour changed.

- **One word for "pause".** A setting Pete stops Autopilot from changing is "paused" everywhere he sees it (the "Pause this" / "Resume this" button, `ap_freeze`'s reply, "paused by you", "paused one by one", "Left alone because you paused them", the drift line). The stored key is still `frozen`.
- **Plain words on the full-auto card.** "Closing-line value" became "Price check" (`fal_clv_summary`, the autopilot log, the "why" lines); "the paper gate" became "its practice run (pretend bets, no real money)" (card line and the turn-on confirm); "Learning health" became "Is it keeping up?". The Autopilot paragraph is now one sentence with the rest behind "More about Autopilot", and the autopilot challenge, timing and price-check lines sit behind one closed "More detail" expander (`faLessons`).
- **"(and N more)" is back on screen.** `faHealth` always shows it when several learners are late, and a "See the other problems" expander lists them (`#fa_health_line`, `#fa_health_more`).
- **The stale note survives direct redraws on every tab.** Live, Games, Build and Settings are wrapped in `delight.js` so `staleNote()` runs after a direct redraw (as Results already did). `staleNote()` now leaves an unchanged note alone instead of removing and re-adding it, so the double call (redraw plus `render()`) does not replay its entrance or drop its `role="status"` once-only rule.
- **A copy where money moved says so:** "Money moved since this copy was made, so the balance and profit here may be out of date. A fresh answer is on its way."

Tests: `test_results_stale.py` (moved wording, direct redraws of all four other tabs, no duplicate note), `test_delight_ui.py` (card wording, health detail, expander, Resume button), and the wording asserts in `t_autopilot.py`, `t_autopilot_knobs.py`, `t_autopilot_drift.py`, `t_autopilot_clv.py`.
