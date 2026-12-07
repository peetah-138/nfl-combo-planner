# Kalshi vs Polymarket non-sports price gap, offline measure-only tool (issue #182)

**Section:** Research tools (profit sweep round 2, idea 3)

`tools/polygap_report.py` asks one question from public history: when Polymarket's price for the same non-sports question differs
from Kalshi's by more than Kalshi's fee plus a slippage allowance, does buying the cheaper Kalshi side make money? It is a standalone
command Pete runs by hand. It changes nothing in the app: no order, no account call on either venue, no import of trading code (the fee
rate is read from `FEE_RATE` in the engine file as text), no `~/combowatch`, never inside an app loop, so it can never sleep under
`odds.lock`. It never trades on Kalshi or Polymarket. Same safety pattern as `tools/flscan_report.py` and `tools/wxtail_report.py`.

**What is matched (and what is not).** One family, built by hand and checked by code: the daily "Bitcoin above X on <date>, 7PM ET" and
"Ethereum above X ..." ladders on Polymarket against Kalshi's 19:00 ET hourly ladders (`KXBTCD`, `KXETHD`, "above" strikes). A pair is
one Polymarket threshold and the Kalshi strike within one dollar of it (Kalshi writes 95299.99, Polymarket 95,300) that closes at the
same minute. Only the central 5 thresholds of each day's Polymarket ladder are read (`--per-event`), picked from the ladder alone before
any price or result is seen. Fed decision, CPI and jobs markets are NOT matched: Polymarket's 2026 titles for those could not be paired
by code reliably (the 2026 Fed events found were derivatives and dissent counts, not the decision ladder), and a hand-pairing of about 30
events a year would still be years from the gate. The earlier `pm_shadow` (sports winners) is untouched.

**Hypothesis (written down before any data).** H1: when Polymarket's last price is above Kalshi's YES ask by more than Kalshi's fee plus
the slippage allowance (1 cent, `--slip-c`), buying Kalshi YES at the ask has positive realized net return; the mirror for NO when
Polymarket is below Kalshi's YES bid. Polymarket is a fair-price signal, never a lock and never a place to buy. Only H1 gets a verdict;
gaps, Brier scores of each venue, outcome disagreement and the resolution-source pairing print as counts only.

**Data.** Public GETs only, enforced by an allowlist in code, per host: Kalshi (series metadata, the history cutoff, settled markets by
event, minute candles) and Polymarket (Gamma `/events` by slug, CLOB `/prices-history`). Anything else is refused before a request is
made. Polite and bounded: 0.4s gap, Retry-After honoured, 4 tries with doubling back-off, hard `--max-requests` cap (2500), stop after 3
give-ups in a row. Cached under `~/dev/research/polygap` so reruns resume. Anything cut short prints INCOMPLETE, exits 2, and no verdict
is given. Output is cents, fractions and counts and series names only.

**Math.** Marks: 50 and 20 minutes before the 7 PM ET close (Kalshi's hourly ladder only opens an hour before). A Kalshi quote must be
two-sided, uncrossed and under 15 minutes old; a Polymarket price must be at most 30 minutes old. YES trade: edge = Polymarket price -
Kalshi ask - fee(ask); NO trade: Kalshi bid - Polymarket price - fee(1 - bid); trade only if edge after fee exceeds the slippage
allowance and the side's price is 2 to 98 cents. Net cents per contract = `result - price - fee - slip`, scored on the KALSHI result.
Fee = ceil to the cent of 0.07 x series multiplier x p x (1-p).

**Gate (cents per contract, whole Eastern-time days are the unit).** Per entry: COLLECTING under 60 days; PROVE = picked from the OLDEST
70% of days (mean above 0, at least 100 contracts there) AND bootstrap 5th percentile above 0 AND at least 60 days AND at least 200
contracts AND the newest 30% of days positive. Overall: PROVE only if both entries PROVE; KILL if the bootstrap high end is below 0 at
both; otherwise INCONCLUSIVE. Quarter Kelly on the lower-bound win rate is an INFO line only.

**What public history actually holds (first real run, honest result).** Polymarket's daily crypto-threshold books are almost empty: of
390 matched pairs in a 40-day probe, 367 had under 100 in Polymarket's own lifetime volume figure, and their price history is a
minute-by-minute mid of a wide, bot-quoted spread (many sit at 0.5 or 0.61 whatever the strike), which is not a market price. The
default `--min-poly-volume 100` skips those and counts them (`skipped_thin_polymarket_volume`). What is left is about 25 scored pairs in
40 days, nowhere near 60 triggered days and 200 contracts. The report says this in an `INFO polygap_thin yes ...` line and the verdict
stays COLLECTING; nothing is invented. Treat it as a standing measurement to rerun as Polymarket's crypto books deepen, not as evidence
for or against an edge. Other limits: Kalshi's ladder and Polymarket settle on different sources (CF Benchmarks index vs Binance 1h
close), so a pair can disagree (rate printed); history has no Kalshi book depth; hourly-scale prices are coarse stand-ins for the moment
a taker would act. A PROVE here would justify a forward shadow that logs both books, never a trade.

**Legal and licensing blockers for trading Polymarket (none are a reason to build it; this tool never trades).** Polymarket's
international exchange has restricted US persons and is not available to US residents. The US route is a separate CFTC-regulated
Polymarket US product (QCX LLC; reports say iOS app, 18+, state limits), which needs an account with identity checks, state
eligibility, and Pete's explicit opt-in; terms, fees (reports disagree, roughly 0.05 to 0.07 x p x (1-p) taker) and API access for
automated orders were not verified here and must be re-read from the primary source. Using a VPN or another person's account to reach
the international site would breach its terms and must not be done. Prediction-market income and any maker or incentive payments are
reportable, so the tax position needs checking first. None of this is needed to run the measurement.

**Run it.** `python3 tools/polygap_report.py --estimate` (sends nothing), then `python3 tools/polygap_report.py`
(`--days 120 --per-event 6 --slip-c 1.5 --min-poly-volume 100` to change the knobs). Paste back the `RESULT polygap_counts`,
`RESULT polygap_h1`, `RESULT polygap_verdict` lines and the `INFO polygap_thin` line. Exit 0 complete, 2 incomplete.

**Tests.** `t_polygap_report.py` (canned data): fee, naming and daylight saving; Polymarket event parsing; pair matching and the
central-thresholds rule; the YES and NO signal and net cents by hand, slippage and staleness and no-look-ahead rules; a real edge
PROVEs at both entries; a clear loser KILLs; a fake edge is stopped only by the newest-30% check; PROVE at one entry only is not
PROVE; small sample COLLECTING; thin history is stated and never scored; allowlist on both venues (account, order, trading and
foreign paths refused), 429 retry with Retry-After and doubling back-off, hard budget, 429-forever and network-down ending INCOMPLETE
with exit 2; thin-volume pairs get no price request; disk cache; source has no trading client, no POST, no wiring into the engine. No
network. No version bump.
