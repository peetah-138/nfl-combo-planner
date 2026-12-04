# Weather edge backtest (research tool, no product change)

**Section:** Research tools (next to `tools/exit_replay.py` and `tools/kalshi_history_replay.py`)

`tools/weather_edge_backtest.py` asks one question: do free weather forecasts, turned into bracket chances, beat Kalshi's
prices on the daily high-temperature markets after Kalshi's real fees? It is offline research. Nothing in the app, the
watcher or any trading path reads it, it places no orders and it uses no key, login or account data. It is the
walk-forward successor to `tools/research/weather_backtest.py` (issue #494, which ended FAIL). That earlier script priced
a few brackets chosen near the forecast, used one spread for all days and took its observed highs from a different source
than the one Kalshi settles on. This one scores every bracket of every event, learns the error spread only from earlier
days, settles on Kalshi's own recorded settlement value, and writes its rules down before the real run (below).

## The exact command

```
python3 tools/weather_edge_backtest.py fetch --estimate   # counts the requests it would make, then stops
python3 tools/weather_edge_backtest.py fetch              # downloads and caches the public data (resumable)
python3 tools/weather_edge_backtest.py report             # the walk-forward test, offline, from the cache
```

Options: `--cache DIR` (default `~/dev/research/weather-edge/`), `--start YYYY-MM-DD` (default 2025-09-01),
`--end` (default yesterday UTC), `--gap SECONDS` (default 0.3), `--boot N`, `--out FILE` (summary JSON).

## Where the data comes from (all public, no key)

| City | Kalshi series | Settles on (from the series and market rules) | Forecast station |
|------|---------------|-----------------------------------------------|------------------|
| New York | KXHIGHNY | NWS climate site CLINYC (Central Park) | KNYC |
| Chicago | KXHIGHCHI | CLIMDW (Midway) | KMDW |
| Miami | KXHIGHMIA | CLIMIA (Miami Intl) | KMIA |
| Austin | KXHIGHAUS | CLIAUS (Bergstrom) | KAUS |

* Settlement source, read from Kalshi's public series metadata: **The Weather Company** (weather.com/kalshi), not the NWS
  Daily Climate Report. Each market's rules name the station code above. Days follow local standard time. Fee type is
  `quadratic`, multiplier 1, so taker-only.
* **Observed high** = the settled market's own `expiration_value` (what Kalshi paid out on). The tool cross-checks it
  against the NWS climate report from the Iowa Environmental Mesonet (IEM) at the same station and prints how often they
  are equal, so a station mismatch (Austin: Bergstrom vs Camp Mabry) would show up as a gap.
* **Forecast** = IEM's archive of NWS NBS guidance, as issued: the 12 UTC run of the day before, valid for the day's high
  (the 00 UTC "txn" value the next day). Decision time is 18:00 UTC the day before, so the run was published hours before.
  Open-Meteo's historical-forecast API is **not** used: it can blend in later analysis data, which leaks the answer.
* **Prices** = Kalshi's hourly yes bid/ask candles, the last candle ending at or before the decision time (and not older
  than 2 hours). An ask of 1.00 or a bid of 0.00 means that side has no quote and drops the row. The batch candle call
  returns nothing for markets settled before Kalshi's historical cutoff, so every market is read one at a time, from the
  historical endpoint first and the live one second.
* Every bracket of every event is scored (four two-degree brackets and two open tails per day). Nothing is chosen by the
  forecast, so log loss and calibration are not biased by a near-forecast subset.

## Rules fixed before the real run

* **Model:** a normal curve with the forecast plus a bias as the mean and an error spread learned from the last 60 days
  (at least 20) of (observed minus forecast), using only days up to two days before the target (the day before is not
  published at decision time). Spread floor 1.5 F. Bracket chance uses a continuity correction because highs are whole
  degrees: `F(k) = Phi((k + 0.5 - mu) / sd)`.
* **Scores:** log loss and Brier of the model against the market mid on the same rows, both clipped to [0.01, 0.99];
  calibration in ten probability buckets.
* **Trade rule:** buy YES at the ask, or NO at 1 minus the bid, when the model beats that price by at least X cents,
  X in {3, 5, 8}. One trade per bracket. X is chosen on the first 70% of days (best net per $1; at least 30 trades;
  ties go to the smaller X) and the last 30% is scored once with that X.
* **Fees:** the engine's taker rule, `ceil(0.07 * n * p * (1 - p) * 100) / 100` per order, with the rate read as text from
  `nfl_combo_planner.py` (`FEE_RATE`). Orders are 10 contracts (`ORDER_N`). Net per $1 = sum(payout - cost - fee) divided by
  sum(cost + fee). The verdict uses taker only.
* **Maker variant** (reported beside it, not in the verdict): rest at the bid for YES or at 1 minus the ask for NO, assume
  every order fills, fee 0 because the series metadata says quadratic (taker-only). This is an optimistic upper bound.
  **Confirm on the live fee page** before relying on it.
* **Uncertainty:** a bootstrap that resamples whole dates (cities on one day move together), 10,000 draws, seed 1, 90%
  interval. Minimum detectable edge = 2.49 x the bootstrap standard error (80% power, one-sided 5%), in cents per $1.
* **Regimes:** meteorological season of the test days (rows needed: 100 per regime); if fewer than two seasons have enough
  rows, by city instead.
* **Verdict:** PROVE if the out-of-sample 90% lower end is above 1 cent per $1 in at least two regimes (each with 30+
  trades) and the pooled lower end is above 0. KILL if the market's log loss is at or below the model's in every regime
  with enough rows. Otherwise INCONCLUSIVE.

## First real run (window 2025-09-01 to 2026-12-03)

```
settlement value vs NWS climate report: NYC 390 days, CHI 394, MIA 384, AUS 390; equal 100% at every station
city-days with a model and a two-sided quote: 1732 (brackets 9532); train days 303, test days 130 from 2026-07-24
test sample: 520 city-days, 2791 brackets
score test: log loss model 0.4246 vs market 0.3409; Brier model 0.1352 vs market 0.1095
train: X=3c -7.04c n=3887; X=5c -7.87c n=3052; X=8c -7.82c n=2016 (net cents per $1, taker); chosen X = 3c
OUT-OF-SAMPLE taker: 1851 trades, net -12.28c per $1, 90% interval [-16.02, -8.52]c; minimum detectable edge 5.69c per $1
maker variant (optimistic, confirm on live fee page): 2085 trades, net -4.05c per $1, 90% interval [-7.59, -0.52]c
summer: 156 city-days, log loss model 0.3919 vs market 0.3392; taker net -9.71c [-16.68, -2.37] on 500 trades
fall:   356 city-days, log loss model 0.4387 vs market 0.3424; taker net -13.04c [-17.42, -8.44] on 1318 trades
VERDICT: KILL - the market's log loss is at or below the model's in all 2 season regimes
```

Plain English: the market is better calibrated than a free-forecast model in every slice, and even the optimistic
maker variant loses. Caveats: the test window covers only summer and fall; the model's few high-probability calls
(above 50%, about 110 brackets) hit far less often than predicted. Checked for a bug and found none: the tool's own bracket
outcome matches Kalshi's settled result on all 9,348 brackets, and the mean of observed minus model mean is within 0.15 F in
every city. Every such call is a tail bracket ("above X" or "below Y"), mostly NYC and Chicago, so the cause is the normal
curve's thin tails and a spread learned from calm recent weeks, which fronts then break. A model with fatter tails and a
season-aware spread is the obvious next try; this one does not beat the price.

## Safety, politeness and caveats

* GET only, on an allowlist of exact public paths (Kalshi series, markets, historical markets and candlesticks; IEM
  `mos.py` and `cli.py`); anything else is refused in code. One identity string
  (`weather-edge-backtest/1.0 (offline research; public endpoints only)`), a pause between requests, Retry-After honoured,
  exponential back-off on 429/5xx, every answer cached so an interrupted run resumes.
* The cache is outside the repo (`~/dev/research/weather-edge/`). The repo has no `data/` or cache folder to ignore and is
  public, so this follows `tools/kalshi_history_replay.py`. Nothing from it is committed.
* Output is cents per $1, fractions and counts only: no dollar amounts, balances or tickers.
* Caveats: one decision time (18 UTC the day before) rather than the best time of day; hourly candles, so the quote can be
  up to an hour old; the fill is assumed at the quoted ask with no size limit; the window is about 15 months, so the
  out-of-sample slice is a few months in two seasons, and the minimum detectable edge says how small a result it could ever
  show. A PROVE would still need a live paper test before any money.
* Kalshi's terms pages could not be read, so the data stays local and is not redistributed.

Tests: `tests/suite/t_weather_edge_backtest.py` (exact bracket chances, fees, one trade by hand, walk-forward, split,
threshold choice, seeded bootstrap, quote cleaning, allowlist, 429 retry and cache; no network).

ROADMAP: none
