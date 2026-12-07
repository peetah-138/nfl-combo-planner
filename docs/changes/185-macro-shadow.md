# Macro-release longshot scan, offline measure-only tool (issue #185)

**Section:** Research tools (profit sweep round 2, idea 4 follow-up: profit outside sports, measured first)

`tools/macro_report.py` tests ONE pre-registered claim from public history of Kalshi economics markets (CPI, core CPI, payrolls,
unemployment, Fed, GDP, core PCE). It is a standalone command Pete runs by hand, a sibling of `tools/wxtail_report.py` and
`tools/flscan_report.py`. It changes nothing in the app: no order, no account call, no import of trading code (the fee rate is
read from `FEE_RATE` in the engine file as text), no `~/combowatch`, never inside an app loop, so it can never sleep under
`odds.lock`. No version bump.

**Hypothesis (written before any data).** H1: the cheap economic-release brackets (YES ask 2 to 6 cents) settle YES more often
than their ask plus fee, so buying that YES at the ask has positive net return. H2 (counter): they are fairly priced and buying NO
returns under 1 cent net. Only H1 gets a verdict; 1c/2c/3-6c asks, each series, the 7d and 1h entries and the NO side print as
counts and averages only.

**What this is NOT.** The research round's actual idea 4 is Kalshi versus a public nowcast or consensus. That comparison is not
built. No key-free, point-in-time history of the Cleveland Fed nowcast or of a consensus was found, and using today's revised
numbers against old Kalshi prices would be look-ahead. Faking it would be worse than leaving it out. If a clean point-in-time source
appears, it becomes a second pre-registered hypothesis, not a change to this one.

**Data.** Only public GETs, enforced by an allowlist in code: series metadata (fee multiplier), settled markets, hourly bid/ask
candles (one request per settled bracket, all strikes, so there is no selection on the outcome). Series list is `WHITELIST`
(override `--series`; names that do not exist are simply empty), default 400 days. Polite and bounded: 0.4s gap, Retry-After
honoured, 4 tries with doubling back-off, hard `--max-requests` cap (2500), stop after 3 give-ups in a row. Cached under
`~/dev/research/macro` so reruns resume. Anything cut short prints INCOMPLETE, exits 2, and gives no verdict.

**Math.** Last two-sided, uncrossed quote at 168h (7d), 24h, 4h and 1h before close (at most 2h old). Net cents per contract: YES
taker `result - ask - fee(ask)`; NO taker `(1 - result) - (1 - yes_bid) - fee`. Fee = ceil to the cent of 0.07 x series
multiplier x p x (1-p), with the unrounded version kept for comparison.

**Gate (cents per contract; the unit is the whole Eastern-time day of the release, since every strike and series released that day
moves together).** H1 sample: YES taker buys with ask 2 to 6c (1c asks reported apart, never counted), tested at the 24h and 4h
entry. Per entry: COLLECTING under 60 days; PROVE = picked from the OLDEST 70% of days (mean above 0, at least 100 contracts
there) AND seeded whole-day bootstrap 5th percentile above 0 AND at least 60 days AND at least 200 contracts AND the newest 30% of
days positive. Overall: PROVE only if both entries PROVE; KILL if the bootstrap high end is below 0 at both; otherwise
INCONCLUSIVE. Quarter Kelly on the lower-bound win rate is an INFO line only.

**Honest expectation.** Macro has roughly 30 release days a year (CPI, jobs, FOMC, GDP), and brackets within a release are highly
correlated. Reaching 60 days therefore takes about two years of history. If Kalshi's public history is thinner than that, the
verdict is COLLECTING and stays COLLECTING; the tool does not stretch days, split a release into fake days, or lower a gate to
produce an answer. See the measured result below.

**Limits.** Hourly candles carry no book depth; a PROVE only justifies a forward shadow that logs depth at the touch, never a
trade. Candle quotes are hourly closes, a coarse stand-in for the moment a taker would have acted. Cheap brackets on very liquid
big-release days may not be fillable at the displayed ask.

**Run it.** `python3 tools/macro_report.py --estimate` (sends nothing), then `python3 tools/macro_report.py`. Paste back the
`RESULT macro_counts`, `RESULT macro_h1`, `RESULT macro_verdict` lines. Exit 0 complete, 2 incomplete. Cents, fractions and counts
only: no dollars, balances or tickers.

**Tests.** `t_macro_report.py` (canned data): fee, bucket and mark math by hand; one market into YES and NO rows; a real edge
PROVEs at both entries; a clear loser KILLs; break-even is INCONCLUSIVE; a fake edge stopped only by the newest-30% check; PROVE at
one entry only is not PROVE; edge only in the newest 30% is not picked; 12 release days is COLLECTING; 1c asks never count;
quarter Kelly; H2 math; allowlist, 429 retry and Retry-After, hard budget, 429-forever and network-down ending INCOMPLETE (exit 2);
disk cache. No network.

**Measured so far (smoke run, 2026-12-06, 700-request cap, 5 of 10 series reached, INCOMPLETE so no verdict).** 748 cheap-bracket
rows over 15 release days; at the 24h entry 75 contracts won 0 times (mean -4.4c), at the 4h entry 98 contracts, win rate 0.01
(mean -3.3c). That is far under the 60-day, 200-contract bar and the run was cut short, so it is a pipeline check, not evidence.
The real run needs a higher `--max-requests` (cache makes reruns resume). Verdict today: INCOMPLETE, trending COLLECTING.
