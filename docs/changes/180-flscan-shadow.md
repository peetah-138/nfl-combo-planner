# Favorite/longshot scan, offline measure-only tool (issue #180)

**Section:** Research tools (profit sweep round 2, build spec A, step 0)

`tools/flscan_report.py` answers one question from public history: in any Kalshi non-sports series, does some price band and
side win more often than its price plus Kalshi's fee implies? It is a standalone command Pete runs by hand. It changes nothing
in the app: no order, no account call, no import of trading code (the fee rate is read from `FEE_RATE` in the engine file as
text), no `~/combowatch`, never inside an app loop, so it can never sleep under `odds.lock`.

**How it gets data.** Only public GETs, enforced by an allowlist in code (`Client.allowed`): series metadata (for the fee
multiplier), settled markets (`/historical/markets` and `/markets?status=settled`), and hourly bid/ask candles (historical or
live route). One candle request per settled market. A whitelist of about 14 recurring series (`WHITELIST`; override with
`--series`; names that do not exist are skipped). Bounded and polite: `--gap` seconds between requests (0.4), Retry-After
honoured, 4 tries with doubling back-off on 408/425/429/5xx/network errors, a hard `--max-requests` budget (2500), and a stop
after 3 give-ups in a row. Answers are cached outside the repo (`~/dev/research/flscan`, `--cache`), so an interrupted run
resumes and a rerun costs nothing. Anything cut short prints `INCOMPLETE`, `complete=no`, and no cell gets a verdict.

**What it computes.** For each settled market, the last quote at 24h, 4h and 1h before close (at most 2h old, two-sided, not
crossed). Per side, net cents per contract (result minus price minus fee):
- Taker: buy at the ask when it is 2 to 98 cents. Fee = ceil to the cent of 0.07 x series multiplier x p x (1-p); the smooth
  (unrounded) version is printed beside it.
- Resting maker (paper): buy at bid + 1c if that is below the ask; counted as filled only if the next hourly candle trades
  through it (ask low at or under it, for NO the YES bid high at or over 1 minus it). Pays a quarter of the taker fee
  (`MAKER_FEE_MULT`, a conservative stand-in). Fill rate prints next to the return. Hourly candles are a coarse stand-in for the
  spec's 30 minutes, so treat maker fills and cents as optimistic.
- Bands by entry price: 2-10, 10-35, 35-65, 65-90, 90-98 cents; cell = series x mode x mark x side x band.

**Gate (the project's evidence gate, cents per contract).** Whole Eastern-time days are resampled (seeded bootstrap, 2000
resamples). Candidate cells are picked from the oldest 70% of days only (mean above zero, at least 100 contracts there);
every other cell is left out of the output. A candidate gets: COLLECTING under 60 days; PROVE = bootstrap low end above 0
(5th percentile, or 1st when more than 10 cells were scanned) AND at least 60 days AND at least 200 contracts AND the newest
30% of days has a positive mean; KILL = high end below 0; else INCONCLUSIVE. Quarter Kelly on the bootstrap lower-bound win rate
(`(q_lb - c) / (1 - c)`, zero if `q_lb <= c`) is an `INFO` line only, not a decision. One reading choice: the bootstrap uses all
days of the cell (as the spec words it); the newest-30% sign check is what guards the selection. A PROVE here is a reason to
start the forward shadow (spec A's live part), not to trade.

**Run it.** `python3 tools/flscan_report.py --estimate` (sends nothing), then `python3 tools/flscan_report.py`. Paste back the
`RESULT fls_counts`, `RESULT fls_cell` and `RESULT fls_verdict` lines. Exit code 0 complete, 2 incomplete. Output has cents,
fractions and counts only: no dollars, no balances, no tickers.

**Tests.** `t_flscan_report.py` (canned data): fee and band math by hand, one market's candles into taker and maker rows, a real
edge PROVEs, no edge never becomes a candidate, a fake edge that fails the oldest-70% / newest-30% split is not proven (its
whole-sample low end is above 0, so only the split stops it), small sample COLLECTING, the 1st-percentile guard, quarter Kelly,
the allowlist, 429 retry and Retry-After, hard budget, 429-forever and network-down both ending INCOMPLETE with bounded requests,
and the disk cache. No network. No version bump.
