# Maker drift shadow report (research tool, no live behavior)

**Section:** Research tools (offline, read-only)

`tools/maker_drift_report.py` answers the question `resting_bid_replay.py` left open: after a resting bid would have filled,
did the price move against us? It is shadow-only. It reads a private read-only copy of `combo_history.db` (source opened with
`Path.as_uri()` and `mode=ro`, so paths with spaces work), makes no Kalshi call, never imports the engine, places no order and
changes no setting. Nothing in the app reads it.

- **What it measures.** For each settled single, spread or total buy that the replay's fill rule would have filled (a bid one
  cent, or `--cents`, under the ask, filled when a later ask goes `MAKER_THROUGH` under it), the mid-price move 5, 15 and 60
  minutes after the fill (`price_path`), against the same horizons for a taker who paid the ask at the buy moment.
- **Net edge vs a taker.** Cents per contract: (resting drift minus maker fee) minus (taker drift minus taker fee). Positive
  means resting beat taking after adverse selection.
- **Splits.** League, bet type (win, spread, total) and bid-ask width at the fill. Splits are descriptive, not gated.
- **Cross-check.** The few real resting fills (`maker` rows, mode on) get their own mean drift from `price_path`.
- **Fee assumptions (labelled in the report).** Taker fee is `FEE_RATE x p x (1-p)`, order rounded up for 10 contracts. The
  maker fee is the observed ratio on real resting fills when there are at least 3, otherwise assumed equal to a taker's
  (cautious); a quarter-fee sensitivity is shown. Kalshi's maker fee schedule is unconfirmed.
- **Gate (15-minute horizon, bootstrap resampling whole games).** PROVE: mean edge at least 1 cent and the 95% low end above
  zero. KILL: the whole range below zero. Otherwise INCONCLUSIVE, always so under 20 filled bets; under 100 carries a
  small-sample caution. A PROVE only means Pete may decide about widening `maker_mode`; nothing changes automatically.
- **Output.** Cents and counts only. No tickers, game names or dollar balances.
- **Run.** `python3 tools/maker_drift_report.py --db <copy of combo_history.db> [--cents 1] [--boot 1000] [--seed 1] [--out FILE]`.
- **Tests.** `tests/suite/t_maker_drift_report.py` (engine group): seeded PROVE, KILL and INCONCLUSIVE (few fills, and a mixed
  set whose range straddles zero), the splits, a path with spaces, read-only byte-identical file, degraded file, real fills.
