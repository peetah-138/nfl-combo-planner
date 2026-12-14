# Crypto minute recorder and out-of-sample report (issue #1267)

**Section:** Fair prices and data

Measure only, record only, no money movement. A watcher thread (`crypto_rec_loop`, started with the other recorders) calls the engine's `cryp_run` about every 10 s; each Kalshi crypto series is due once a minute (`CRYP["every"]`), or every 20 s when its nearest market closes within 10 minutes. Series: `KXBTCD`, `KXETHD` (hourly ladders) plus `KXBTC15M`, `KXETH15M`. The 15-minute series are also covered by the older `c15_tob` recorder; they are repeated here only so the report sees one table with a spot price beside every quote.

What is stored (the history sqlite, three tables, public data only, nothing about the account):
- `cryp_tob`: ts, series, ticker, event, product, close_ts, strike, yes bid/ask, their sizes, last price, volume, the recorded spot, seconds left. Only threshold ("greater" / "greater or equal") markets, closing within 4 hours, strike within 3% of spot, uncrossed books, and only when a spot price was read in the same pass (no spot, no row).
- `cryp_spot`: the reference price (Coinbase Exchange public ticker `products/<BTC|ETH>-USD/ticker`, the host cryptofair already uses; no key, cached 8 s, 30 s rest after a refused read).
- `cryp_result`: settled result per ticker from Kalshi's own `/markets?tickers=` (1 yes, 0 no, -1 unsettled after 3 days), filled by `cryp_resolve` every 10 minutes.
Retention: 14 days and row caps (1.5M market rows, 150k spot rows), pruned every 10 minutes.

Politeness: the Kalshi read is `_get_429_paused(..., False)` (public, fails fast on a 429, no pause held). The pass is skipped while `shadow_cooling()` is true (account reads cooling or the recorders asked to yield), takes one `shadow_jitter()` wait with no lock held, and after a refused read rests 60 s, doubling to 5 minutes. Nothing here calls an order, key, balance or POST path.

Kill switch `crypto_rec_off` (default False = recording on; anything other than a clean False, including an unreadable settings file, means off). Registered in `CFG`, `SHARED_KEYS`, `WATCHER_SYNCED`, the watcher `SYNCED` and `SET_KEYS`, the settings.js `tgl()` row and the engine settings-page `switch()` row.

`tools/crypto_rec_report.py` (read-only sqlite, no network, never imports the engine): takes cryptofair's predicted probability (zero-drift N(d2), vol from the recorded spot's 1-minute returns) against the quote at 60/30/10/5 minutes before the close, buys the cheaper side at the ask, charges the taker fee `0.07*p*(1-p)`, and settles on Kalshi's result. Cell (vol scale x edge threshold, 12 cells) is chosen on the earlier 70% of Eastern days only, then scored on the later 30% with a day-clustered bootstrap and a Bonferroni-corrected interval. Verdicts: COLLECTING (under 5 test days or 100 test entries), NO EDGE, INCONCLUSIVE, CANDIDATE (interval above zero after fees and the train mean positive). `--quiet-unless-positive` prints nothing unless the verdict is CANDIDATE. It is a measurement, not a trading signal; nothing reads it.

Tests: `t_crypto_rec.py` (exact rows, band/horizon/crossed-book filters, kill switch values, cadence, yielding, rest after a refused read, retention, resolver, column allowlist and source scan for account-free storage, isolation, registration in every list, report on planted / efficient / informed synthetic data, read-only and no network, and mutants of each guard).

ROADMAP: crypto fair-value recorder shipped (measure only); decide on any strategy only after the report shows CANDIDATE on weeks of data.
