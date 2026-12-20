# Smart Buy simulator calibration, measure only (issue #137, stage 1 of roadmap section b item 1)

**Section:** Fair prices and data (Smart Buy preview)

New read-only report `tools/sb_sim_calibration_report.py` (run with `--db ~/combowatch/combo_history.db`). From the price recorder's `price_path` rows
and each candidate's first `exit_shadow` check it measures, per league, how far the simulator's guesses sit from what Kalshi actually did: the
pre-game drift (`SB_PRE_VOL`), the share of the gap to our fair that closes before the start (`SB_PRE_CLOSE`), the in-play bid-ask widening
(`SB_LIVE_WIDEN`) and the score-jump size (`SB_SCORE_UNIT`). A league with too little data says COLLECTING and shows a value borrowed from all
leagues pooled; the report also lists what data is missing (for example no in-play rows with a score, or too few finished games). Output is counts,
ratios and percent only, with no dollar figures.

Measure only: the tool opens the history file read-only, adds no recorder and no request, and nothing reads its output. `nfl_combo_planner.py` is
untouched, so no constant, buy, sale or size changes. Setting new constants (and replaying combos) is the next step, after enough rows show up here.
Tests: `tests/suite/t_sb_sim_calibration_report.py` (canned paths with known answers, borrowing, read-only open, copied constants equal the
engine's, mutants).

ROADMAP: none
