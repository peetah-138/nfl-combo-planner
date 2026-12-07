# Weather tail-band / tick-size scan, offline measure-only tool (issue #181)

**Section:** Research tools (profit sweep round 2, build spec B, step 0)

`tools/wxtail_report.py` tests one pre-registered claim from public history of Kalshi daily-high-temperature markets. It is a
standalone command Pete runs by hand. It changes nothing in the app: no order, no account call, no import of trading code (the
fee rate is read from `FEE_RATE` in the engine file as text), no `~/combowatch`, never inside an app loop, so it can never sleep
under `odds.lock`. Same safety pattern as `tools/flscan_report.py`.

**Hypotheses (written down before any data).** H1: the cheapest tail brackets ("far below" / "far above", YES ask 2 to 6 cents)
settle YES more often than their ask plus fee, so buying the tail YES at the ask has positive net return. H2: the tail is fairly
priced and buying NO returns under 1 cent net, so there is nothing to harvest. Only H1 gets a verdict. Everything else (1c, 2c,
3-6c asks, tail low vs tail high, the 12h and 1h entries, the NO side, the overround) is printed as counts and averages only.

**Data.** Only public GETs, enforced by an allowlist in code: series metadata (fee multiplier), settled markets, hourly bid/ask
candles (one request per bracket read). Default 8 daily-high city series (`WHITELIST`, override `--series`; unknown names are
skipped), 120 days. Only the two tail brackets per city per day are fetched; `--ladder` also reads the middle brackets (about 4x
the requests) so the overround (sum of YES asks minus 100c, complete ladders only) can be shown. Polite and bounded: 0.4s gap,
Retry-After honoured, 4 tries with doubling back-off, hard `--max-requests` cap (2500), stop after 3 give-ups in a row. Cached
under `~/dev/research/wxtail` so reruns resume. Anything cut short prints INCOMPLETE, exits 2, and no verdict is given.

**Math.** Last two-sided, uncrossed quote at 24h, 12h, 4h, 1h before close (at most 2h old). Net cents per contract: YES taker
`result - ask - fee(ask)`; NO taker `(1 - result) - (1 - yes_bid) - fee`. Fee = ceil to the cent of 0.07 x series multiplier x p x
(1-p); the unrounded version is kept in the rows for comparison. Tick split of the YES ask: 1c (the claimed floor), 2c, 3-6c.

**Gate (cents per contract, whole Eastern-time days are the unit since a day's cities share weather).** The H1 sample is YES
taker buys on tail brackets with ask 2 to 6c; 1c asks are reported apart and never count. Tested at the 24h and the 4h entry.
Per entry: COLLECTING under 60 days; PROVE = picked from the OLDEST 70% of days (mean above 0, at least 100 contracts there) AND
bootstrap 5th percentile above 0 AND at least 60 days AND at least 200 contracts AND the newest 30% of days positive. Overall:
PROVE only if both entries PROVE; KILL if the bootstrap high end is below 0 at both (KILL is not gated by the pick: one
pre-registered cell, nothing was selected); otherwise INCONCLUSIVE. The quarter-Kelly line (on the lower-bound win rate) is an
INFO line only. H2 prints as an INFO line (`under_1c=yes/no`), not a verdict.

**Limits.** Hourly candles carry no book depth, so the spec's "only count contracts up to the depth at the touch" cannot be
applied to history; a PROVE here is a reason to start the forward shadow that logs depth, never a reason to trade. The spec's NWS
forecast column is not fetched (no key-free, history-safe source). Candle quotes are hourly closes, a coarse stand-in for the
moment a taker would have acted.

**Run it.** `python3 tools/wxtail_report.py --estimate` (sends nothing), then `python3 tools/wxtail_report.py` (add `--ladder`
for the overround). Paste back the `RESULT wx_counts`, `RESULT wx_h1`, `RESULT wx_verdict` lines (and the `INFO wx_h2` lines).
Exit 0 complete, 2 incomplete. Cents, fractions and counts only: no dollars, balances or tickers.

**Tests.** `t_wxtail_report.py` (canned data): fee, bucket and kind math by hand; one market into YES and NO rows; a real edge
PROVEs at both entries; a clear loser KILLs; break-even is INCONCLUSIVE; a fake edge whose whole-sample low end is above 0 is
stopped only by the newest-30% check; PROVE at one entry only is not PROVE; edge only in the newest 30% is not picked; small
sample COLLECTING; 1c asks never count; quarter Kelly; H2 math; overround; allowlist, 429 retry and Retry-After, hard budget,
429-forever and network-down ending INCOMPLETE (bounded requests, exit 2); disk cache. No network. No version bump.
