# Measure: extreme-price hold shadow and maker-vs-taker per attempt

**Section:** Fair prices and data (shadow evidence), Shared pool

MEASURE ONLY. No order is placed, no setting changes, no money-path code is touched, and nothing in the app reads the new numbers. It makes the top
two untested ideas of the design note on PR #1338 (`docs/design/profit_opportunities_2026-12.md`) measurable automatically.

## 1. Extreme-price hold-to-settlement shadow

Question: for markets priced 90-98 cents or 2-10 cents, would buying the extreme contract and holding it to settlement have paid after the fee?

- **Source.** The broad recorder's existing tables (`bp_mkt`, `bp_path`). No new recorder write, so no new kill switch (the six-place rule is for new
  recorder writes); the export runs under the existing `shared_pool_off` switch.
- **A bet** is the first recorded row where the contract that would be bought costs 90-98c (band `fav`) or 2-10c (band `long`). YES is bought at the
  ask, NO at 1 - the YES bid. One bet per market, side and band. Buying NO at 90-98c is the same payoff as selling the 2-10c YES longshot.
- **Net cents** = 100 x (it won) - price - the one-leg taker fee on a 10-contract order rounded up (`sp_xh_fee_c`, the same formula as `single_fee`).
  Settlement is free.
- **Labels.** Only resolver labels (`rs` 1-4). The price-implied label (`rs` 9) is circular in exactly these bands and is left out. Combos (KXMVE) too.
- **Held games are never shared.** A game this account ever held or bought (ledger tickers and combo legs, normalized with `game_event` to the
  recorder's game form) is dropped whole. `bp_mkt` has no held flag, so the ledger is the guard; an unreadable ledger raises and shares nothing.
- **Pool format.** New file kind `xhold`, outbox `xhold_<day>.json`, pool folder `xhold/<id>/<day>.json`. Fields: `league, cat, band, side, n, wins,
  days, sum_c, sum_c2` (counts and cents only; allow-listed in `sp_clean_batch` and `sp_assert_allowed`). Cells under the pool's `min_n`/`min_days`
  are not written. It is its own folder and kind so older analyzers, the signed pack, `sp_skip_cells` and `cell_table` never see it.
- **Cost.** Written once per UTC day, from a private read-only connection, at most 600000 rows, inside the recorder's 21-day window. A failure is one
  console line and never stops the ordinary cells; the next hourly pass retries.
- **Nightly pool analysis.** `tools/pool_analyze.py` reads `xhold/` for approved installs only (strict per-file checks, newest file per install, a
  per-install weight cap) and prints `RESULT xhold_pack ...` and `RESULT xhold_cell <league> <cat> <band> <side> n= days= installs= wins= mean= lcb95=`.
  `lcb95` is the one-sided 95% lower bound (normal approximation on the summed counts, standard error widened 1.5x like the engine's pooled cells,
  since day clusters are not visible in counts). It also writes an unsigned `pack/xhold_report.json` when there are cells. The signed pack and the exact
  `RESULT pool_pack ...` line are unchanged (a test shows the signed pack is byte-identical with and without xhold files).
- **Local report.** `python3 tools/xhold_report.py --db <history copy>` (read-only copy, offline). Cells per league, bet kind, band and side plus
  roll-ups, each with n, wins, win rate, mean net cents and the one-sided 95% lower bound from a day-resampling bootstrap. Verdict is descriptive:
  CANDIDATE needs n >= 100, 10 days and a lower bound above 0, and justifies only a forward shadow, never a trade. `--cells-out` writes the pool format.

Caveats: the entry is the first in-band row (a selection effect), markets of one game are correlated (hence the day-clustered bootstrap locally and the
1.5x widening on pooled counts), and the pooled cells carry sums, not per-day detail. The project's evidence gate (70/30 split, newest 30% sign, 60+
days) still decides anything that could trade.

## 2. Maker-vs-taker edge per attempt

`tools/maker_drift_report.py` already replays a resting bid and computes the fee-adjusted edge versus taking the ask with 5/15/60-minute drift from the
recorded top of book (`price_path`). It now also reports `maker_vs_taker`: **fill rate x mean 15-minute edge** per attempted buy (an unfilled bid is a
trade not made), overall and per league, each with a lower bound (fill rate x the bootstrap's 2.5% end, a cautious stand-in for the 5th percentile),
and prints the design note's falsifier line: `STOP` when the per-attempt mean is under 1 cent and the lower bound is under zero, else `KEEP MEASURING`
(or `INCONCLUSIVE` with too few fills). `real_resting_fills_drift_check` adds the real resting fills' saving against the ask just before the fill.
Account-free: cents and counts only.

## Tests

`tests/suite/t_xhold_shadow.py` (cells, read guards, export, analyst checks and pack identity, both reports); `t_shared_pool.py` mutant updated for the
new sync folder.
