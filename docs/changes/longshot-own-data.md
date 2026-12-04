#### Longshot and resting-entry check on our own data (research tool, no product change)

**Section:** Research tools (next to `tools/resting_bid_replay.py` and `tools/declined_sales_report.py`)

Adds `tools/longshot_own_data.py`: an offline, read-only report on our own recorded bets. Nothing in the app, the watcher or any money path reads it or changes.

- Two questions, asked of settled single, spread and total entries only (never combos): do cheap contracts (under about 10c) lose more than their price implies after Kalshi's taker fee, and do resting (maker-style) entries beat taker entries?
- Entries come from three places and a ticker counts once (resting beats real beats paper): `maker` rows in mode on that filled and settled; `ledger` rows held to settlement (the ledger has no per-contract price, so it is recovered from `unit_cost` by taking the taker fee back out); `sb_paper` single and line rows.
- Per price bucket (<5c, 5-10c, 10-20c, 20-40c, 40c+, plus "cheap" and "all"): count, realized hit rate against the average price, the gap in cents per contract, the break-even hit rate, and net return in cents per $1 staked after the fee, with a 90% bootstrap interval that resamples whole games.
- Verdicts use the shared evidence-gate style: entries sorted by time, split 70% older / 30% newer; PROVE needs the older interval entirely above zero and the newer 30% above zero, KILL the mirror image, anything else (and any small sample: under 40 in all, 25 older or 12 newer) is INCONCLUSIVE. Sizes are printed with every verdict.
- Output is counts, ratios and cents per $1 only: no ticker, game name, dollar balance or account amount.
- Opens a private copy of the history file with `mode=ro` (the file given is never written). Run it on a copy: `python3 tools/longshot_own_data.py --db ~/combowatch/combo_history.db [--boot 2000] [--seed 1] [--out FILE]`.
- Caveat stated in the report: resting entries are our few real standing orders while taker entries are real plus paper buys, so the resting comparison is a lean, not a controlled test (a quarter-fee reading is shown beside it).

Tests: `tests/suite/t_longshot_own_data.py` (synthetic history files with hand-worked numbers: price inversion, buckets, hit rate vs price, net per $1, the PROVE / KILL / INCONCLUSIVE branches including a holdout that disagrees and a small sample, resting vs taker, dedupe, sold-early rows left out, byte-identical file, no tickers or dollar amounts, missing tables, missing file).
