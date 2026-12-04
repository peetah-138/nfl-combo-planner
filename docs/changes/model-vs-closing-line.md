#### Model vs closing line (offline research tool, no product change)

**Section:** Research tools (next to `tools/sharp_line_edge.py`)

`tools/model_vs_closing_line.py` answers one question with data: does the planner's win-probability model beat the
de-vigged closing line (the market) out of sample? Read-only and offline: the only network call is a one-time download of
nflverse's public games file (CC-BY-4.0), cached outside the repo at `~/dev/research/model-vs-line/games.csv`. No keys,
no account data, no dollar figures (probabilities, counts and ratios only). Nothing in the app, watcher or any money path
reads or changes.

- Data: NFL 2018-2025 games with both moneylines, the closing spread and a final score. Ties are counted and left out.
- Market: closing moneylines de-vigged proportionally (the planner's `_devig`).
- Model: the planner's base NFL margin curve read off the closing spread, `Phi(spread / 13.5)` (`MARGIN_SD["nfl"]`, as
  `line_fair` prices "wins by more than 0").
- Scored on the same games: log loss and Brier, a seeded game-level bootstrap 90% interval on the log-loss difference
  (model minus market), reported for all games, the older 70% and the newest 30% (kickoff order), with calibration tables.
- Verdict: PROVE only if the model's log loss beats the market's with the 90% interval entirely below zero on BOTH the
  older 70% and the newest 30%; KILL if the model is worse on both; otherwise INCONCLUSIVE (also under 300 games or 80
  per part).

**Not faithful to the live model (said plainly).** The live planner cannot be run on a historical game offline (it needs
live ESPN/Kalshi feeds and its learned line tables, `LINE_TABLES`, plus spread-price anchoring). This uses the closest
equivalent, the base normal curve at the NFL width, with no learned reshaping and no anchoring. Model and market also read
the same closing line, so this tests the conversion of a spread into a win chance, not private information.

**First run (2026-12-03).** 2,219 games (8 ties left out), split 1,553 / 666. Log loss model 0.6103, market 0.6089;
difference +0.0014 (90% interval -0.0007 to +0.0035); older 70% +0.0007 (-0.0015 to +0.0030); newest 30% +0.0032
(-0.0015 to +0.0075). Verdict KILL under the rule (worse on both parts), though no interval excludes zero: the model is
not better than the market, and the gap is small.

**Tests:** `tests/suite/t_model_vs_closing_line.py` (de-vig, the curve and that its width equals the engine's, loader
filters, scoring, repeatable bootstrap, the 70/30 split, every verdict branch, no dollar figures, no network).

ROADMAP: none
