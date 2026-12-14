# Non-sports measure-only tools: recorded verdicts (issue #1235)

Status: research record, 2026-12-13. Docs only; no trading code changed. Follows `docs/design/new_profit_surfaces.md`
(#1223), which found no final verdicts for these tools.

All cents are per contract, net of Kalshi's taker fee `ceil(0.07 x P x (1 - P))`, aggregate only (no balances, no account
amounts). The report tools were run on COPIES of the recorded data. Uncertainty is a bootstrap over whole days (or whole
games where stated). The evidence gate used everywhere: the oldest 70% of days picks the cell, the newest 30% must agree in
sign, the bootstrap 5th percentile must be above 0, with 60+ day clusters and enough contracts.

## Bottom line

No tool shows an after-fee edge. Two are killed outright (wxtail, tempdead), one is killed as a trading signal (Polymarket
gap), and the rest are "keep measuring" because the sample is too small or the download was cut short, not because anything
looks good. Nothing is promoted to shadow.

| Tool | Sample | After-fee edge, honest range | Verdict |
|---|---|---|---|
| wxtail (24h tail YES) | 658 contracts, 120 days | -2.30c, 90% range -2.98 to -1.50 | KILL |
| tempdead (locked-day entries) | 965 locked markets, 424 city-days, 60 days; 0 qualifying contracts | none possible | KILL |
| Polymarket gap / `pm_shadow` | 4,210 rows, 105 games (97 settled), about 9 days | gap inside fees; buy-on-gap about +0.2c, range -9.5 to +9.5c | KILL as a signal |
| flscan | 4 series, 166 cells, 7 candidates, download COMPLETE (5th series too large to fetch) | best cell +2.52c, 99% range -0.03 to +3.99; none clears the gate | KEEP MEASURING (no promotion) |
| parity | 12 rounds, 8,032 snapshot rows, about 1 hour | 0 episodes, 0 sightings | KEEP MEASURING (not enough time) |
| cryptofair | download cannot be completed (about 200,000 candle requests for BTC alone); partial sample of 8 contracts, 1 day | noise, quotes stale | INCONCLUSIVE, KEEP MEASURING (needs a different data source) |
| ns_shadow (BTC, gas) | 1,315 contracts, 8 days | +0.07c, range -2.0 to +2.1c | KEEP MEASURING, likely no edge |
| commodity 15-minute | 5 settled days | negative in every cell | not reported (rule below) |

## wxtail: KILL

Run: complete, 2,347 of 2,500 requests, 1,920 markets, 120 days.
- 24h entry: n = 658 contracts over 120 days, win rate 0.02, mean -2.30c, 90% range -2.98 to -1.50, newest 30% of days
  -1.57c. The tool's verdict for this entry is KILL.
- 4h entry: n = 3, so the tool's overall line reads COLLECTING. That is a sample-size statement, not a lead.
- Buying the tail NO instead (the counter-hypothesis) also loses: -0.81c at 24h (upper end -0.05). One-cent asks lose exactly 2c
  once the fee is paid.

Why: the upper end of the range is below zero on the only entry that has data. The tail is priced about right and the fee
makes the long side a steady loser.
Would change the verdict: a different entry time or a new city set that reaches 60+ days, 300+ contracts, a positive 5th
percentile and agreement in the newest 30%. Nothing in the current data points that way.

## tempdead: KILL

Run: complete (965 locked markets, 424 city-days, 8 cities, 60 days). Hourly candles only.
- Pre-registered H1 contracts: 0. The rule needs a bid of at least 4c (NO side) or an ask of at most 96c (YES side) after the
  daily high is locked.
- Diagnostic: 7,622 NO-side locked observations and 56 YES-side ones. For NO, the YES bid was 0c in 7,614, 1c in 5 and 2c in 3.
  For YES, the ask was 100c in all 56. No observation meets the entry rule.

Why: by the time the day's high is locked the market already prices it fully, so there is nothing left to buy.
Caveat: hourly candles cannot see a mispricing that closes inside the hour. That is a data limit, and it would need
minute-level quotes to test, which this tool does not record.
Would change the verdict: minute-level quotes showing 100+ locked contracts per month with a positive net after fee.

## Polymarket gap (`polymarket_gap_report`, `pm_shadow`): KILL as a trading signal

Data (a copy of 4,210 rows): 105 games, 97 settled (3,984 settled rows), 2026-12-04 to 2026-12-13 (about 9 days); NBA, NHL,
NCAAF.
- Average absolute gap 0.40c; Kalshi minus Polymarket +0.01c, so neither venue leads.
- The gap exceeds the Polymarket fee (default 0.0174 at 50c) in 86 of 4,210 rows (2.0%): NBA 78 of 1,433 (5.4%), NHL 8 of
  2,670, NCAAF 0 of 107. Largest gap 5c.
- Brier score 0.2179 (Kalshi) vs 0.2180 (Polymarket): identical. The sharp-book column is empty, so no third reference exists.
- My own test (buy Kalshi when Polymarket is at least 0.5c higher, Kalshi fee paid), game-level bootstrap:
  gap >= 0.5c: 755 rows, 69 games, +0.2c, 90% range -9.5 to +9.5c;
  gap >= 1c: 180 rows, 26 games, -12.8c, range -28.7 to +2.9c;
  gap >= 2c: 3 rows, 2 games (too few to read).

Caveats: the `kalshi` column is a no-vig normalised price, not an executable ask, which flatters the test. The window is only
9 days.
Why KILL: gaps sit inside the combined fees, prices agree, and the tests that ought to show a lead do not.
The recorder can keep running for free. Would change the verdict: 60+ days where the gap beyond both fees persists, with a
positive 5th percentile on executable (ask) prices.

## flscan: KEEP MEASURING (download complete for four series, no cell clears the gate)

Re-run 2026-12-13 on a fresh cache copy (no key, public reads only, 0.6s between requests, 12,000-request cap, retries with
back-off; no 429 stops). Run: COMPLETE for KXFED, KXCPI, KXPAYROLLS and KXAAAGASD (`complete=yes`); 166 cells scanned, 7
candidates, all on KXAAAGASD. Rows: KXAAAGASD 3,420 taker rows over 179 days (3,203 settled markets); KXCPI 161 over 6 days;
KXPAYROLLS 524 over 6; KXFED 26 over 4. The counts equal the first (incomplete) run, so what the earlier cap actually cut off
was KXINXU, not these four.
KXINXU is not included: its list holds 80,451 settled markets over 180 days, one candle request each. At polite pacing that is
about 17 hours and far over any sane budget, so it was stopped after about 400 markets. That is a size limit of the data source, not a
rate-limit failure. Dropping it makes the verdict cover four series only.
Tool verdict: INCONCLUSIVE (no PROVE, no KILL). All seven candidate cells are gas (taker, net of fee):
- NO, 90-98c, 1h mark: n = 158, 123 days, mean +2.52c, 99% range -0.03 to +3.99, newest 30% +3.42c. Lower bound misses zero by
  0.03c. This is the closest cell; it fails the "positive 1st percentile" test, narrowly.
- YES, 90-98c, 1h: n = 140, +1.69c, range -1.45 to +4.03, newest 30% +3.47c. Fails.
- NO, 90-98c, 4h: n = 164, +1.90c, range -1.12 to +3.81, newest 30% +0.08c. Fails.
- YES, 90-98c, 4h: n = 156, +1.04c, range -2.37 to +3.32. Fails.
- NO, 65-90c at 1h (n = 126, +3.85c) and 4h (n = 139, +3.52c): ranges -3.90 to +10.49 and -4.28 to +10.30; newest 30% is -12.62c and
  -7.60c, so they fail sign agreement.
- NO, 10-35c, 4h: n = 139, -0.40c, newest 30% -11.58c. Fails.
Plain statement: no candidate clears the tool's own gate; nothing is a PROMOTE-to-shadow candidate. The one near-miss
(gas NO, 90-98c, 1h) is a thin selling-the-favourite cell, +2.5c at a 99% lower bound of about zero, picked out of 166 cells.
Resting-fill maker rows use hourly candles, which are optimistic. Within the one near-miss, win rate is high (about 97%) and
a single miss costs 90c or more, so tail risk is the reason the cell is small, not safe.
Would change the verdict: more days on gas (the series gains one day per day) pushing the 99% lower bound above 0 with the
newest 30% still positive and 200+ contracts; the macro series (CPI, payrolls, Fed) have 4 to 6 days each and cannot reach
60 days for years. Keep the recorder running; do not build anything on this yet.

## parity: KEEP MEASURING (too little time)

Run: 12 rounds at a 5-minute interval, 8,032 snapshot rows, 117 requests, complete. Episodes 0, persisted 0, executable and
paper break sightings 0. Tool verdict INCONCLUSIVE.
This is about an hour of data on one UTC day, so it cannot support any verdict either way. Gate to promote: 14+ days, 50+
episodes of which 30+ persisted, a positive 5th percentile. Gate to kill: 14+ days, 200+ rounds, fewer than 5 persisted.
Zero sightings in the first hour is mildly consistent with efficient pricing but is not evidence. The long recording is what
decides this.

## cryptofair: INCONCLUSIVE (cannot be completed with this data source)

Re-run 2026-12-13 on a fresh cache, same polite pacing (0.6s gap, public reads of Kalshi and Coinbase candles only, 15,000-request
cap). The market list alone is 516,716 settled KXBTCD strikes over 120 days, of which 201,053 are within 5% of spot and each
needs its own Kalshi candle request. That is about 200,000 requests for Bitcoin alone (more for Ethereum), roughly 60 or more
hours at polite pacing, so the download was stopped at 2,647 markets read. The earlier "INCOMPLETE at 5,000 requests" was never going
to finish at any practical cap. Tool verdict: INCONCLUSIVE, complete=no.
Sample actually read: H1 (model fair beats the ask by 5c or more) 8 contracts on 1 day, +13.77c, no usable range. Not an edge:
8 contracts on a single day is far below the 300-contract, 60-day gate. No contract used a quote under 15 minutes old, the median quote
age is 50 minutes, and calibration deciles hold 0 to 8 points each. The earlier +18.49c on 18 contracts had the same problem.
Why it stays open: this tool cannot be finished by downloading history; it needs a recorded feed, so it is better treated as
a shadow recorder (minute quotes captured live next to a model price) than as a backfill. That would be a separate, explicit
decision; nothing was built here.
Would change the verdict: 60+ days, 300+ contracts at the 5c edge, a positive 5th percentile, and fresh (minute-level) quotes.

## ns_shadow (Bitcoin and gas shadow): KEEP MEASURING, probably no edge

Copy of 16,470 rows. KXBTCD: 4,971 settled strikes over 8 days. Pre-registered H1 (NO on an upside strike with a 2-35c YES
ask): 1,315 contracts, 8 days, +0.07c, range -2.0 to +2.1c, COLLECTING. Across all bands: YES -3.1c (range -4.7 to -1.5), NO
-1.7c (range -3.6 to -0.1). Gas: 398 rows, none settled yet.
The H1 cell is flat, and the broad cells lose to the fee. Eight days cannot separate +0.07c from zero. Gate: 60+ days.

## Commodity 15-minute markets: not reported

Per the brief, these are reported only when the edge turns positive. It is negative in every cell on 5 settled days
(8 series, 84,027 snapshots, 2,307 results), so no figures are recorded here. If a later run turns positive, it enters this
doc only after the 60-day gate.

## Data notes

- Prod data was read with `tools/read_prod_logs.py` and rebuilt as local sqlite copies; the originals were never opened for
  write. The commodity-results pull had no id column, so rows were paged by timestamp and de-duplicated by ticker: 2,307 of
  2,316 rows kept (9 lost to ties), which is immaterial.
- Prod-log reads rate-limit (HTTP 429) after rapid calls; the pull was redone with pauses.
- The IEM weather source needed one resume (tempdead). The Kalshi candle budget ran out for flscan and cryptofair in the first pass;
  the 2026-12-13 re-run (issue #1245) used a 12,000- and 15,000-request cap, 0.6s pacing and copies of the cache outside the repo.
  flscan completed for four series; KXINXU (80,451 markets) and cryptofair (about 200,000 candle requests) are too large to fetch politely.

## What would change any verdict

Every tool needs the same four things before a promotion: 60+ clusters, the stated contract minimum, a positive bootstrap
5th (or 1st) percentile after fee, and the newest 30% agreeing in sign. A single good-looking cell on a small sample does not
count. Until a tool reaches that gate it stays shadow-only and moves no money.
