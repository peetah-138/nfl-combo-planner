# Sharp-line edge test (offline research tool)

**Section:** Research tools (next to `tools/kalshi_history_replay.py` and `tools/exit_replay.py`)

`tools/sharp_line_edge.py` asks one question offline: when a sportsbook moneyline, de-vigged to a fair win chance, says
a Kalshi NFL winner price is cheap, does buying it make money after Kalshi's fee? Nothing in the app, watcher or any
money path reads or changes; no orders, no keys, no account data.

**Command:** `python3 tools/sharp_line_edge.py` (options: `--entry-min 60|15|0` for the entry time of the trade test,
default 15; `--cache`, `--games`, `--boot`, `--seed`).

**Data.**
- Kalshi: the NFL winner markets and 1-minute candles already cached by `tools/kalshi_history_replay.py` in
  `~/dev/research/kalshi-history/` (outside the repo, never committed). Run that tool first to fill the cache.
- Sportsbook lines: the nflverse games file, `https://raw.githubusercontent.com/nflverse/nfldata/master/data/games.csv`
  (CC-BY-4.0, credit nflverse contributors), cached at `~/dev/research/kalshi-history/nflverse/games.csv`. It is
  downloaded once, the only network call the tool makes. If offline it stops with a clean message; download the file by
  hand to that path and rerun.

**Method.**
1. De-vig the home and away moneylines proportionally to a fair home win chance. These are the closing-ish consensus
   lines nflverse stores, so they are a strong benchmark, closer to the final price than an early line would be.
2. Match each nflverse game to Kalshi's winner tickers by date (within one day) and team (JAC/JAX, LA/LAR aliases).
   Kickoff is the real kickoff from the nflverse date and time (Eastern converted to UTC).
3. Compare the sharp fair chance with Kalshi's mid at T-60, T-15 and T-0 minutes before kickoff (quotes older than 10
   minutes are not used). Score both with Brier, log loss and calibration by 10-point bucket.
4. Trade test: buy YES at the ask when sharp fair minus ask is at least X cents, X in 3, 5, 8, hold to settlement, fee
   `ceil(0.07*n*p*(1-p))` per order of 100 contracts (the app's `fee_cents`). X is chosen on the first 70% of games by
   kickoff (needs 10+ training trades); the last 30% is scored once. Result is net cents per $1 staked with a seeded
   game-level bootstrap 95% range (seed 7, 2000 resamples), the sample size and the minimum detectable edge.
5. Verdict: PROVE when the held-out low end is above zero, KILL when the held-out point estimate is below zero,
   otherwise INCONCLUSIVE.

**Power caveat (printed in every run).** A few hundred games can only detect a big edge: at about 460 games the
minimum detectable edge is roughly 5 cents per $1 staked or more. So "no edge found" means "no BIG edge", not "no edge".
Kalshi's NFL history starts in August 2025, so the overlap with nflverse is about 413 games, a little less power.

**First run (2026-12-03).** 413 matched games, split 289 / 124. Brier at T-15: Kalshi 0.2112, sharp 0.2114, so they
are the same within noise. The "cheap by X cents" rule almost never fires (Kalshi and the books agree closely and the
fee is 1 to 2 cents), so only 1 or 2 training trades exist and no rule is eligible: no held-out trades, verdict
INCONCLUSIVE. Blind minimum detectable edge about 11 cents per $1. Reading: no sign that the books beat Kalshi's NFL
winner price by enough to pay the fee; the sample cannot rule out a small one.

**Tests:** `tests/suite/t_sharp_line_edge.py` (synthetic fixture: exact de-vig values, kickoff time, ticker matching with
JAC/JAX, a hand-worked fee-adjusted trade, the 70/30 split and one look at the held-out part, seeded bootstrap that
repeats exactly, the verdict branches, no dollar figures printed, a single network call).

ROADMAP: none
