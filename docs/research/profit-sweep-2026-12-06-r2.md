# Profit sweep, round 2 (2026-12-06): new non-sports and other-venue ideas

Research only. Docs only: no product code, no switch, no key, no order. Nothing here moves money. Every idea below is
measure-only (shadow or offline) first, judged by the project's existing evidence gate, and money use needs a separate
decision. No account amounts appear anywhere in this file.

Web evidence was gathered with standard-mode searches on 2026-12-06. Much of it is blogs, vendor posts and Kalshi's own
marketing, so each claim carries a confidence tag. Nothing was re-derived from raw data; treat every number as a prior to
test, never as a result. One arXiv ID found (2609.23969) could not be opened and is not relied on for any number.

## 1. Already explored or ruled out (not repeated here)

From `CLAUDE.md` and `ROADMAP.md` at version 2026.12.06.169:

| Area | Status |
|---|---|
| NFL kickoff weather vs NFL total/yards prices (`tools/research/nfl_weather.py`) | No pass; sportsbook already prices wind; too few bad-weather games |
| Daily high-temperature markets vs NWS NBS forecast archive (`weather_backtest.py`, #494) | FAIL, net negative after fee and spread |
| Bitcoin hourly ladder (`KXBTCD`) and weekly gas (`KXAAAGASW`) paper shadow, `ns_shadow`, `nonsports_shadow_report.py` (#945) | Running, H1 pre-registered (NO on upside strikes, YES ask 2c-35c); gas count-only |
| Polymarket price shadow for sports winners (`pm_shadow`, `polymarket_gap_report.py`, #896) | Running, record-only, sports leagues only |
| Liquidity-incentive scan (`incentive_scan.py`, #944) | Tool exists; any live resting needs Pete's decision and tax paperwork |
| Within-game strike ladder locks (`ladder_arb_report.py`, #947) | Report exists; a count is a ceiling only |
| Resting bid a cent under the ask (`resting_bid_replay.py`), maker drift report | Exist |
| Historical priors (nflverse, hoopR, Kalshi history) | Documented in `historical-priors.md` |
| Novig, Polymarket as a place to buy | On the roadmap, waiting on Pete (accounts or keys) |

Not yet covered anywhere in the repo: macro releases (CPI, jobs, Fed), a cross-series favorite/longshot scan outside
Bitcoin and gas, weather tail bands, non-sports Polymarket gaps, other venues' terms.

## 2. What the web says (with confidence)

**Fees.** Kalshi taker fee is `round_up(0.07 * C * P * (1-P))`; maker fee `0.0175 * C * P * (1-P)` applies only to series
that carry one (reports of 129 to 157 series with non-standard fees; the fee-schedule PDF on kalshi.com is the authority and
should be re-read per series before any verdict). Confidence: medium (many consistent secondary sources). The project's
smooth-fee shortcut understates small orders because of round-up; the shadow should log the series' real multiplier.

**Weather.** Mixed. One write-up (40,032 settled contracts, April 2026, authorship unclear) says markets absorb NWS
updates within 10 to 30 minutes, moves of 1 to 3c are smaller than 3 to 3.5c round-trip cost, tail-selling won 96.6% but
returned about 0.6% at taker fees. A second (OddsShopper) claims cheap tail bands settle MORE often than priced and blames
tick size. A preprint says the market beats raw public forecasts for tomorrow's high. Kalshi's own calibration chart is
close to the diagonal. Reading: roughly efficient, with one open and testable question (tail bands and tick size).
Confidence: low to medium.

**Macro releases.** A Federal Reserve working paper reports Kalshi CPI and fed-funds-rate forecasts beat consensus or
futures slightly on some horizons; Bloomberg (May 2026) reports Kalshi did no better than economists on jobs; Kalshi's own
previews claim it beats consensus; a third-party blog found a roughly 20c gap versus Polymarket and CME FedWatch that
converged to about 1c by decision day on a "no change" Fed meeting. No independent test of Kalshi versus the free
Cleveland Fed inflation nowcast was found. Confidence: low. Sample problem: about 12 CPI, 12 jobs and 8 FOMC events a year.

**Favorite-longshot bias.** The best academic source ("Makers and Takers", CEPR/CESifo, over 300,000 Kalshi contracts):
average return about minus 20% after fees; takers lose about 32% on average, makers about 10%; low-priced contracts win
less than their price, high-priced contracts return slightly positive; the bias is shrinking over time. Confidence:
medium to high for the direction, low for any size we could capture today. Takeaway: if there is an edge it is on the
patient side (resting orders, high-probability sides), not in taking.

**Cross-venue.** Polymarket US (CFTC-regulated, QCX LLC, iOS app, 18+, public order-book API with no key reported) has
taker fees around 0.05 to 0.07 x P x (1-P) (sources disagree; one reports maker rebates). Two venues' taker fees at 50c sum
to about 3.5c to 4c per pair, which eats most observed gaps; resolution-wording risk is real (a Kalshi and Polymarket
disagreement on one entertainment market in February 2026). Confidence: medium. Gaps look more useful as a fair-price
signal than as a lock.

**Other venues.** PredictIt: 10% fee on profit plus a 5% withdrawal fee, per-contract caps (sources conflict between about
$850 and $3,500), no economics or sports categories, bots banned and API read-only, legal status sources conflict.
Rejected. ForecastEx (Interactive Brokers): fee about 1c per contract in the spread, runs inside a brokerage account;
API terms not confirmed by this sweep (IBKR has an API in general), so unverified. Crypto.com and Novig: no usable fee or
API information found. Kalshi API: token-bucket rate limits by tier (published Basic figures conflict between sources;
use `GET /account/limits`), a demo environment exists but its prices may not match real markets.

**Incentives.** Kalshi's general liquidity incentive program pays per market per day by share of resting depth (reported
range $1 to $1,000 per market per day, $1 minimum payout, amended effective 2026-10-28); a separate Designated Liquidity
Provider program pays fixed amounts per market and excludes accounts that have those agreements. Reported end dates
conflict (Sept 2026, Jan 2027, Dec 2027), so check live terms. No data found on small-maker net profit after adverse
selection. Confidence: low.

## 3. Ranked candidates (max 5)

Ranking is by evidence of edge, ease of measuring with the existing gate (many independent day-clusters, no account needed,
backfillable), and risk. Realistic expectation for all five: the most likely outcome of each shadow is "no edge after
fees". The one published big-sample result says the average Kalshi trade loses; any edge is a few cents per contract at
best, and a small bankroll means dollars per week, not a salary.

| Rank | Idea | Evidence | Measurability | Risk | Needs Pete |
|---|---|---|---|---|---|
| 1 | Cross-series favorite/longshot scan on Kalshi non-sports (backfill, then forward shadow) | Medium (large academic sample, shrinking) | Excellent: public history, hundreds of series, many days | Low (record-only) | Nothing |
| 2 | Weather tail-band / tick-size shadow (one pre-registered hypothesis) | Low to medium, disputed | Good: about 20 cities daily, but cities correlate; cluster by day | Low; prior backtest FAILED on a different test | Nothing |
| 3 | Kalshi vs Polymarket US gap on non-sports (Fed, CPI, crypto) as a fair-price signal | Low to medium | Good: extend existing `pm_shadow`; read-only public data | Low; trading it later needs an account | Nothing to measure; account only to trade |
| 4 | Macro release (CPI, jobs, FOMC) vs free public nowcast, passive log | Low (mixed) | Poor: about 30 events a year, brackets correlated; years to a verdict | Low | Nothing |
| 5 | Resting-order (maker) incentive capture on quiet non-sports markets | Low (no net-profit data) | Medium: `incentive_scan` exists; real fills needed for drift | Medium (adverse selection, inventory, tax) | Decision and tax paperwork before any live order |

Considered and rejected: PredictIt (fees, caps, no API, no relevant markets); ForecastEx (unverified terms, revisit if Pete
already has a brokerage account); pure Kalshi-Polymarket arbitrage locks (fees plus resolution risk eat the gap); more
NFL-weather work (already no pass).

## 4. Build spec A (rank 1): favorite/longshot scan, `fls_shadow`

Purpose: find whether any Kalshi non-sports series, price band and side beats price plus fee after resampling by day.
Measure-only. Writes only its own table; never imports a money path; follows the `ns_shadow` pattern (kill switch default
ON, swallow errors, skip while the account-read cooldown is active, jitter, 120-day prune, 200,000-row cap).

**Step 0, offline backfill (one script, no live code).** From Kalshi's public history endpoints (settled markets,
candlesticks), for every settled market in a whitelist of non-sports series, take the last quote at 24h, 4h and 1h before
close. Compute the same net-return numbers as below. This gives hundreds of day-clusters immediately, so the live shadow
only has to confirm. Select candidate bands from the first 70% of dates only; the last 30% is held out for the verdict.

**Forward shadow data to log, per series (whitelist about 20 recurring series: Fed decision, CPI, jobs, gas, S&P and
Nasdaq daily ranges, major-city temperature, Bitcoin and Ether daily, other daily or weekly repeaters; exclude sports,
exclude combos), per market, per pass:**
`ts`, `series`, `event`, `ticker`, `close_ts`, `mins_to_close`, `yes_bid`, `yes_ask`, `no_bid`, `no_ask`, `last_price`,
`volume_24h`, `open_interest`, `fee_mult` (series' fee multiplier read from the fee schedule, default 1), `maker_fee_flag`,
`result` (filled by a resolver, -1 if unsettled after 3 days, ignored).
Passes at fixed snapshots 24h, 4h and 1h before close (no later look; entry = last snapshot at or before the mark).
Only keep a side if its ask is 2 to 98 cents and the book is not crossed.

**Edge per contract (cents, net of fees).**
- Taker YES at ask `a`: `result - a - fee(a)`; taker NO at `b`: `(1-result) - b - fee(b)`; `fee(p) = ceil_to_cent(0.07*fee_mult*p*(1-p))` per 1 contract, and also report the smooth version.
- Resting (maker) variant, paper: assume a buy rests at bid + 1c and counts as filled only if a later logged snapshot shows the ask at or below that price within 30 minutes (conservative); maker fee only where `maker_fee_flag`. Report fill rate next to the return, because unfilled orders are free and the filled ones are adversely selected.
- Bands: ask 2-10, 10-35, 35-65, 65-90, 90-98 cents; sides YES/NO; by series family.

**Gate (reuse the project's evidence gate, in net cents per contract, never dollars).**
- Resampling unit: whole Eastern-time calendar days (all series of one day together, because macro and crypto and weather
  clusters co-move). Seeded bootstrap, 5th percentile of mean net cents per contract.
- COLLECTING under 60 settled days per cell. PROVE needs: bootstrap low end above 0 AND at least 60 day-clusters AND the
  oldest 70% of days picks the cell and the newest 30% agrees in sign AND at least 200 contracts. KILL when the high end is
  below 0. Everything else INCONCLUSIVE.
- Multiple-testing guard: only cells chosen in the backfill's first 70% may receive a verdict; all other cells print counts
  only (as `nonsports_shadow_report` does for exploratory lines). Require the Bonferroni-style bar that a cell's low end is
  above 0 at the 1st percentile when more than 10 cells were scanned.

**Sizing if a cell ever PROVEs (decision for Pete, not part of this build).** Binary contract bought at ask `a` with
all-in cost `c = a + fee`; take the bootstrap lower-bound win rate `q_lb` for the cell; full Kelly `f = (q_lb - c) / (1 - c)`
of bankroll; use a quarter of it, capped by the project's existing per-bet cap and the series' real depth at the touch.
If `q_lb <= c` the stake is zero.

**Report.** `tools/fls_shadow_report.py --db <copy>` read-only, prints `RESULT fls_counts` and per-cell
`RESULT fls_cell series=.. band=.. side=.. n=.. days=.. mean_c=.. lo5=.. hi95=.. fill_rate=..`, plus one verdict line.

## 5. Build spec B (rank 2): weather tail-band shadow, `wx_shadow`

Purpose: settle the one open claim in the weather literature (tail bands mispriced because of tick size) with a single
pre-registered hypothesis. This is different from the failed #494 test, which looked at forecast-vs-price at central bands.

**Pre-registered H1.** On Kalshi daily high-temperature markets for the major US cities, the cheapest tail bands (YES ask 1
to 6 cents, the "far above" and "far below" brackets) settle YES more often than their ask plus fee, i.e. buying the tail
YES at the ask has positive net return. Counter-hypothesis H2 (written down too): the tail is correctly priced and selling
(buying NO) returns under 1 cent net, so nothing to harvest. Only H1 gets a verdict; all other slices are count-only.

**Data to log, per city per day, per pass (passes at 24h, 12h, 4h, 1h before the market's close; one extra read right after
the official high is published to confirm resolution):** `ts`, `city`, `event`, `ticker`, `strike_lo`, `strike_hi`, `kind`
(tail low, tail high, middle), `yes_bid`, `yes_ask`, `no_bid`, `no_ask`, `last_price`, `volume`, `open_interest`, `fee_mult`,
`mins_to_close`, plus the public forecast high (NWS point forecast) at the same time if reachable without a key, else null,
and `result`. Ladder context: also store the full set of strikes for the event so the implied distribution (sum of YES
asks, i.e. the overround) can be computed.

**Edge.** For each tail band: YES net `= result - ask - fee(ask)`; NO net `= (1-result) - no_ask - fee(no_ask)`. Also report
the implied-distribution overround per event (sum of YES asks minus 1) so a fee or tick effect is visible apart from
bias. Also record whether the ask sits on the 1-cent tick floor (the claimed mechanism): split results by ask equal to 1c, 2c,
3 to 6c.

**Gate.** Resample whole days (a day's cities share weather fronts, so they are one cluster). Same gate as spec A:
COLLECTING under 60 settled days (about two months at one city set per day), PROVE needs bootstrap low end above 0 at
24h and 4h entries both, oldest 70% and newest 30% agree, at least 200 contracts with ask at or above 2 cents (1-cent
asks are often not fillable at size, so report them separately and never count them toward PROVE). KILL when the high end
is below 0. Fill realism: log depth at the touch and only count contracts up to that depth, since tail books are thin.

**Cost control.** Reuse the `ns_shadow` loop skeleton: kill switch default ON, skip when account-read cooldown is active,
jitter, at most one pass per hour per city, no account call, 120-day prune.

## 6. Ideas 3 to 5, short builder notes

- **3 (Kalshi vs Polymarket non-sports).** Extend the existing `pm_shadow` matcher to a hand-built list of matched
  non-sports pairs (Fed decision outcomes, a few CPI and crypto thresholds). Log both venues' bid and ask, the wording
  fields of both resolution rules (store the text so mismatches can be audited by hand), and result on each. Report: gap
  net of both fees, Brier score of each venue's price at 24h, 4h, 1h before close, and whether Polymarket's price predicts
  Kalshi's final price (use the Polymarket price as a fair-price signal, not as an arbitrage lock). Same day-clustered gate.
- **4 (Macro vs nowcast).** Log Kalshi's full CPI/jobs/FOMC bracket ladders at 7 days, 1 day and 1 hour before release,
  next to the Cleveland Fed nowcast (free CSV) and the consensus where free; compare implied mean error after release.
  Expect years to a verdict; do it only as a passive add-on to spec A's whitelist.
- **5 (Incentives).** Run `tools/incentive_scan.py` against current programs after re-checking live program terms (end
  dates conflict across sources). A live resting order needs Pete's decision and tax paperwork first.

## 7. Things that need Pete

- Nothing for specs A, B and idea 3's read-only measurement.
- Account or key decisions only if a verdict ever says PROVE: Polymarket US account (iOS app, 18+, state limits), Novig
  read-only key (already on the roadmap), or a brokerage account for ForecastEx (unverified).
- Legal and tax: any live market making, incentive capture, or a second venue needs Pete's explicit opt-in and the tax
  position checked (income from prediction markets and incentive payments is reportable); state eligibility differs by venue.
- Verification chores before any live use: re-read Kalshi's fee schedule per series and the Basic-tier rate limit
  (`GET /account/limits`), and re-check incentive program end dates.

## 8. Sources

Kalshi fee schedule (kalshi.com/docs/kalshi-fee-schedule.pdf) and secondary explainers (OddsShopper, QuantVPS); Kalshi API
docs (docs.kalshi.com, rate limits and environments); "Makers and Takers: The Economics of the Kalshi Prediction Market"
(CESifo WP 12122; GWU working paper 2026-001); Federal Reserve FEDS 2026-010 on Kalshi macro forecasts; Bloomberg 2026-05-07
on Kalshi and jobs forecasts; Kalshi Research CPI and FOMC previews (self-published); Dune "Pricing the Fed" (third-party blog);
oddsreference weather-efficiency write-up and OddsShopper weather tick-size article; Kalshi incentive help pages and CFTC
filings for the Designated Liquidity Provider program; Polymarket US reviews (CryptoSlate, Action Network, Yahoo Finance);
PredictIt reviews (CryptoSlate, tech-insider); botforkalshi and sailgp arbitrage write-ups.
