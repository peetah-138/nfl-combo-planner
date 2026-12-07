# Crypto fair-value report (issue #172)

**Section:** Research tools (measure only; next to `tools/flscan_report.py` and `tools/nonsports_shadow_report.py`)

`tools/cryptofair_report.py` is an offline, hand-run command that asks one question: does a plain Black-Scholes fair price for
Kalshi's hourly/daily Bitcoin and Ether "above X" markets (KXBTCD, KXETHD) beat the ask by enough to pay the taker fee? It changes
no trading code, places no order, reads no account and never starts the app.

**How it measures.** For every settled market of the last 120 days it takes entry snapshots 60, 30, 10 and 5 minutes before close.
Spot is the Coinbase Exchange 1-minute close; vol is the stdev of 1-minute log returns over the prior 60 minutes (`--vol-window
1440` for the 24h variant); fair = N(d2), zero drift, d2 = (ln(spot/strike) - s^2/2) / s with s = vol x sqrt(minutes left).
Strikes within 0.05% of spot are dropped. The quote is Kalshi's bid/ask candle (YES ask; NO ask = 1 - YES bid), net return per
contract = payoff - ask - 0.07 x ask x (1 - ask) (the same smooth fee as `nonsports_shadow_report.py`).

**Pre-registered, before any data was looked at.** H1: buying the side where model fair beats the ask by >= 5 cents nets a
positive return per contract after the fee. H2 (counter): the market is efficient, net <= 0. Only H1 gets a verdict: PROVE =
>= 60 Eastern-time days AND >= 300 contracts AND the 5th percentile of the whole-day bootstrap (`day_bootstrap`, 2000 resamples,
seeded) of mean net cents > 0; KILL = same sample AND the 95th percentile < 0; everything else, and any cut-short download,
INCONCLUSIVE. Edge buckets (3/5/10 cents), minutes to expiry, BTC vs ETH, YES vs NO and the calibration table (model vs realized
by decile) print counts and averages only. The last line is a paste-able `RESULT: cryptofair verdict=... contracts=... days=...
mean_net_c=... p5_c=... p95_c=...`. Cents per contract only; no dollar amounts, balances or tickers.

**Gate for any later live use** (a decision for Pete, never acted on here): 60+ days, >= 300 contracts at the 5-cent edge, a
positive lower (5th percentile) bootstrap bound, and Pete's explicit go-ahead.

**Safety (copied from flscan).** Public GETs only; the allowlist is per host (`api.elections.kalshi.com` market and candle paths,
`api.exchange.coinbase.com` BTC-USD/ETH-USD candles) and is re-checked on every redirect. A gap between requests, Retry-After
honoured, doubling back-off, a hard `--max-requests` budget (default 15000), a stop after 3 give-ups (INCOMPLETE, no PROVE or
KILL). Answers cache to `~/dev/research/cryptofair` (outside the repo), so reruns resume. `--estimate` prints the request count and
sends nothing. Run it by hand, never from the app loops. To save requests, strikes more than 5% from spot (>10 sigma at 60 minutes,
asks near 1c or 99c) skip the Kalshi candle download.

**Caveats to read the output with.** (1) Kalshi settles on the CF Benchmarks BRTI, a 60-second multi-venue average; spot here is
Coinbase alone, so there is a basis that blurs strikes near spot. (2) Hourly candles are coarse: at the 30/10/5-minute snapshots
the last completed candle can be up to an hour old, and a stale ask could not have been hit; that flatters H1 when the model has
fresher information than the quote. The report prints the median quote age and a fresh-quote (<= 15 min) count. `--candle-minutes
1` uses minute candles for a fair test at many more requests. (3) Contracts are market x snapshot entries and are correlated
inside a day, which is why whole days are resampled. (4) Taker fee is the smooth formula; the real fee rounds up per order.

**Tests:** `tests/suite/t_cryptofair_report.py` (fee and N(d2) math, vol, entry rows, bootstrap by day, verdict logic, network
allowlist, retry/budget, full faked run), each rule paired with a mutant that must be caught. No network.
