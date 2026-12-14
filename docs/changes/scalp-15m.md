# 15-minute commodity round-trip scalp study (issue #1249)

**Section:** Fair prices and data (measure-only studies, next to the 15-minute commodity shadow)

MEASURE-ONLY. No order code, no account or key access, nothing decides from it. The question: in Kalshi's 15-minute commodity markets
(gold first) can we BUY and rest a limit SELL k cents higher and consistently net a few cents after fees and failed fills? This is not the earlier
hold-to-settle test (about -6c, `docs/design/non_sports_verdicts.md`).

**Recorder (engine, `nfl_combo_planner.py`).** The existing 15-minute commodity shadow (`c15_run`) now also writes `c15_tob`: public yes bid and ask,
their sizes, last, strike, time into the window, from the same single public read per series it already makes. Cadence: gold every 5 s, the other
series every 10 s (`C15["scalp_fast"]`, `["scalp_every"]`); `c15_snap` keeps its own 15 s clock. The watcher loop interval went from 15 s to 5 s
(`c15_shadow_loop(odds, every=5)`); the per-series interval gate keeps request volume at one read per series per 5-10 s, public data only, behind the
existing cooling/429 pause and jitter.
- KILL SWITCH `scalp15_record_off` (default False = recording on). True, junk, or an unreadable settings file stops the extra rows and restores the
  exact old 15 s behaviour (`_scalp_on()` via `kill_allows`). `commodity15_shadow` still gates the whole shadow.
- DISK BOUND: `c15_tob` live rows older than 7 days (`scalp_keep_days`) and anything beyond 600,000 rows (`scalp_max_rows`) are pruned on write.
  A gold row is about 150 bytes, so the cap is roughly 90 MB worst case and normally far less.
- DATA TERMS RISK: Kalshi's public market-data endpoints are read without credentials at a polite rate, and we only store derived quotes for our own
  research. The terms may restrict redistribution or heavy automated polling; nothing here is republished, and the kill switch stops it at once.
  A Kalshi terms review is still advisable before this runs for a long period or the data leaves the machine.

**Backfill (`tools/scalp15_backfill.py`).** Public candlestick history (1-minute: close bid/ask plus the minute's bid high and ask low, no sizes) for
settled windows into a separate sqlite file, same table layout as `c15_tob` (`src='candle'`). Public GET only (allowlist helper from
`commodity15_backfill`), rate-limited, resumable, cached.

**Report (`tools/scalp15_report.py`, read-only, `mode=ro`, no network).** Named `scalp15_report.py` (the request said `scalp_15m_report.py`).
`python3 tools/scalp15_report.py --db <history.db> [--db scalp.db] [--series KXGOLD15M|all]`.
- Entries are chosen by STATE, never by clock: the first touch of each 1c price level per window and side (taker at the ask level, maker resting at
  the bid level; NO is the mirror of YES), at least 2 minutes left. The first 4 minutes appear only as a labelled CONTROL, excluded from the search.
  Distance from the strike is represented by the contract price level (no free spot-price feed; Pyth/benchmarks were not usable without credentials and
  were not worked around).
- Exits: resting sell at +k (k = 1..20), plus hold-to-the-last-minute, a stop at -3/-5/-10c, a 3-minute time exit, or stop5 + time. A stop sells at the
  bid with a taker fee.
- Fill model: a sell fills only on a LATER tick. Optimistic = the tick's bid high touches the target. Conservative (used for every verdict) = through by
  1c. A stop and a fill on the same tick count as the stop (worst case). A maker buy fills only if the ask trades down to (conservative: through) our bid.
- Fees: taker `ceil(0.07 * N * P * (1-P) * 100)` cents per order of N=10 contracts (1.8c per contract at 50c). Maker assumed 0 on the quadratic fee
  type, stated in the output; `--maker-coef 0.0175` is the sensitivity.
- Search: 10 states x taker/maker x k 1..20 x 6 exits x 99 levels = 237,600 nominal cells (heavily overlapping; levels pooled +/-2). Train on the first
  70% of days, pick cells with n>=40, positive mean, >=60% of days positive; judge ONCE on the held-out last 30%. 99% day-cluster bootstrap interval,
  Bonferroni over independent bands (state, mode, exit, k, level/5). The report prints cells searched, bands, expected false candidates, days of data.
- Verdict COLLECTING / NO EDGE / CANDIDATE. CANDIDATE needs test n>=100, >=3 test days, the guard-adjusted lower bound above 0, >=70% of days positive
  and a positive centre level. Also printed: ranked table, best-looking-in-sample list marked NOT PROVEN, the max-favourable-excursion distribution
  (median/p90/reach by level), a volatility profile by level with maker room, the whole-grid net by k and exit, and the early-window control.
- Honest limits: candle history is 1-minute (no sizes, intra-minute bid low unknown, so stops use the minute's close bid); the live recorder (5-10 s REST,
  not 1 s) is the real test; no underlying price; a 13-15 day sample.

**First result (candles, 13 days, 894 gold windows, 38,515 entry events).** Gold: NO EDGE. Whole-grid taker hold nets about -3.0c per contract at every k
(sell fill 82% at +1 falling to 35% at +20); every stop variant is worse (-3 to -5.7). Median spread 1c, but the 1.8c taker fee at 50c plus unfilled
positions drifting to settlement outweigh a few-cent target. Of 2,065 train-selected cells 503 were positive on test and none survived the guard.
Brent and Copper: NO EDGE; natgas: COLLECTING (5 days). Best-looking cells are listed as NOT PROVEN; with 237,600 cells searched a positive-looking best is expected by chance.

Tests: `t_scalp15.py` (engine group, no network): recorder rows, cadence, kill switch values, retention and cap; fee maths; taker and maker fill model
(touch vs through, no same-tick fill, stop beats fill); event construction; a planted edge is found and pure noise is not; verdict rules; report end to
end and byte-identical read-only; backfill rows match the engine table; isolation (no order/account words); break-and-run mutants (fee rounding,
dropped N, coefficient, THROUGH=0, same-tick fill, stop ignored, NO not mirrored, early leak, guard skipped, train/test overlap).
`t_commodity15_shadow.py` pins the legacy recorder (`scalp15_record_off` True) and its loop-interval check is now 5 s.

ROADMAP: adds "15-minute commodity scalp study: live 5-10 s recorder accumulates `c15_tob`; rerun `tools/scalp15_report.py` after 7-14 days for a CANDIDATE/NO EDGE verdict on the real tick data"
