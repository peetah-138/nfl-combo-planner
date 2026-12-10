# In-game trading S0: live entry report (measure only)

**Section:** Live recorder and live_q_stack (new report beside `tools/live_q_stack_report.py`)

New read-only `tools/live_entry_report.py` answers one question before any code trades in play: does any live-entry idea clear its costs out of sample? It reads `live_ticks.db` and `combo_history.db` through `Path.as_uri()` plus `?mode=ro`, makes no network call and writes nothing. Output is `RESULT` lines in cents, percents and counts (no tickers, dates or dollars).

It prints the data audit and round-trip cost table (gap + both fees from the engine's `FEE_RATE` + 1 cent), the lead/lag audit (mid move toward the scorer in the 30 s before versus after our score row; `BOOK_LEADS` kills E1 "follow"), E1 and E2 event studies with latency 2/5/10/20 s and exit horizons 15 s to 5 min or settlement, E3 calibration by ask bucket and E3 buy-and-hold, E5 ladder counts, and a verdict per league and strategy: `COLLECTING`, `PASS`, `FAIL` or `REFUTED`. Games are the bootstrap unit; the earlier ~60% of days train (the cell is chosen there) and the rest are the holdout; the null moves each trigger to a random time in the same game. PASS needs 40+ holdout games on 5+ days and 150+ signals, bootstrap lower end above zero and above the null's 95th percentile, positive train and holdout, positive log-growth, positive across the latency grid, and not driven by one game or day.

No engine, setting, order, size, cap or Pause change. A PASS only earns a shadow recorder (S1, a separate PR). Test: `tests/suite/t_live_entry_report.py`. Design: `docs/design/in_game_trading.md`.
