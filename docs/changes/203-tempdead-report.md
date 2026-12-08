# Observed-high lock report (issue #172)

**Section:** Research tools (measure only; next to `tools/wxtail_report.py`, `tools/weather_edge_backtest.py` and `tools/cryptofair_report.py`)

`tools/tempdead_report.py` is an offline, hand-run command that asks one question about Kalshi's daily high-temperature markets
(KXHIGH*): by mid/late afternoon the day's high is largely fixed, so does the market still sell the sure side cheaply? It changes no
trading code, places no order, reads no account and never starts the app. It does not duplicate the weather tools already in the repo:
`wxtail_report` tests the cheap tail brackets from the settled history alone, and `weather_edge_backtest` tests a forecast model against
the day-before price. This one uses what has already happened that day (the running maximum), not a forecast.

**How it measures.** For about 8 cities (NYC, CHI, MIA, AUS, LAX, DEN, PHL, HOU) over the last 150 days, and for each local hour from
15:00 to 22:00: the observed max is the highest airport reading (Iowa Environmental Mesonet ASOS archive, keyless; routine and special
reports) over the climate day, rounded half up to whole degrees F. A bracket is **ruled out** once that max is above the bracket's top,
and an "or above" bracket is **hit** once the max is at or above its bottom. The tool takes the last hourly Kalshi bid/ask candle at or
before the entry and buys the sure side at its ask: NO on a ruled-out bracket (NO ask = 1 - YES bid) only if its YES bid is at least 4
cents (above 3), YES on a hit bracket only if its YES ask is at most 96 cents (below 97). It settles each entry on the real market
result, net of the taker fee 0.07 x P x (1 - P) (the same smooth fee as the other reports). Brackets within 1 F of the observed max (the
rounding risk zone, gap under 2 whole degrees from the bracket edge) are left out of H1 and printed as their own count.

**The settlement window.** Settlement is the NWS Daily Climate Report in whole degrees F over the local standard-time day, which is
midnight to midnight standard time, i.e. 1am to 1am during daylight saving. `lst_start()` builds that window (the January offset of the
city's zone), entries use wall-clock hours (`entry_ts`). METARs are tenths of a degree converted from Celsius, so the whole-degree report
and the METAR-derived max can differ by 1 F; hourly METARs also miss between-report peaks, which can only understate the max (a lock built
on it stays true). The risk the other way, a preliminary high that the final report lowers (Kalshi may delay settlement until the final
report), is why the 1 F zone is excluded and why every bracket that settled against its lock is counted (`settled_against_lock`).

**Pre-registered, before any data was looked at.** H1: buying the locked side nets a positive return per contract after the fee. H2
(counter): the market already prices the lock, net <= 0. Only H1 gets a verdict: PROVE = >= 60 local days AND >= 300 contracts AND the 5th
percentile of the whole-day bootstrap (`day_bootstrap`, 2000 resamples, seeded) of mean net cents > 0; KILL = same sample AND the 95th
percentile < 0; everything else, and any cut-short download, INCONCLUSIVE. Contracts are bracket x hour entries and are heavily
correlated inside a day, which is why whole local days are resampled. Everything else (side, local hour, city, the 1 F risk zone, first
hour per bracket) prints counts and averages only. The last line is a paste-able `RESULT: tempdead verdict=... contracts=... days=...
mean_net_c=... p5_c=... p95_c=... against_lock=... median_quote_age_min=... fresh_contracts=... complete=...`. Cents per contract, counts
and fractions only; no dollar amounts, balances or tickers.

**Stale quotes flatter H1.** Hourly candles can be old: the last completed candle at or before the entry is used (up to 2 hours old,
`--max-quote-age-min`), and a stale quote could not have been hit. The sure side was usually dearer later in the day, so a stale-quote
win overstates what anybody could have bought. The report prints the median quote age and the count of fresh (<= 15 minute) contracts;
read the fresh line before believing a PROVE.

**Gate for any later live use** (a decision for Pete, never acted on here): 60+ days, >= 300 contracts, a positive lower (5th percentile)
bound, a fresh-quote subset that still points the same way, and Pete's explicit go-ahead. A PROVE here would be a reason to start a
forward shadow that logs depth at the touch, not a reason to trade.

**Safety (copied from `cryptofair_report`).** Public GETs only: Kalshi market and candle paths and `mesonet.agron.iastate.edu`
`/cgi-bin/request/asos.py`; per-host exact-path allowlist, re-checked on every redirect. A gap between requests (0.4 s), Retry-After
honoured, doubling back-off, a hard `--max-requests` budget (default 6000), a stop after 3 give-ups (INCOMPLETE, no PROVE or KILL).
Answers cache to `~/dev/research/tempdead` (outside the repo), so reruns resume. `--estimate` prints the request count and sends nothing.
To save requests the Kalshi candle download is skipped for brackets that the observed max never locks (decided from observations only,
never from the result), and the historical market list, which is newest first and ignores a date filter, stops paging once it passes the
window. Run it by hand, never from the app loops.

**Tests:** `tests/suite/t_tempdead_report.py` (fee, bracket and lock rules, the standard-time day in winter and summer, the IEM parser,
entry rows with the risk zone, price limits, quote age and wrong locks, bootstrap by day, verdict logic, network allowlist and redirects,
retry/budget, paging stop, a full faked run with a rerun from cache), each rule paired with a mutant that must be caught. No network.
