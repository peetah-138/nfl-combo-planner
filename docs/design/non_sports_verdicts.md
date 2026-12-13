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
| flscan | 5 series, 214 cells, 7 candidates, download INCOMPLETE | no cell has a verdict | KEEP MEASURING (finish download) |
| parity | 12 rounds, 8,032 snapshot rows, about 1 hour | 0 episodes, 0 sightings | KEEP MEASURING (not enough time) |
| cryptofair | 18 contracts, 3 days, download INCOMPLETE | +18.49c on 18 contracts: noise, quotes stale | INCONCLUSIVE, KEEP MEASURING |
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

## flscan: KEEP MEASURING (download incomplete)

Run: INCOMPLETE twice (3,000 of 3,000 requests used). Data fetched: KXAAAGASD 3,420 taker rows over 179 days; KXINXU 1,338
rows over 2 days; KXCPI 161 rows over 6 days; KXPAYROLLS 524 over 6; KXFED 26 over 4. 214 cells scanned, 7 became candidates
(all on KXAAAGASD), and the tool gives NO verdict while incomplete.
Candidate cells, for the record only (not edges): gas NO at 90-98c, 1h mark: n = 158, mean +2.52c, 99% range -0.03 to +3.99
(newest 30% +3.42c); gas YES at 90-98c: n = 140, +1.69c, range -1.45 to +4.03. Gas NO at 65-90c has a mean of +3.85c but its
newest 30% is -12.62c, so it fails the sign-agreement rule.
Honest read: with 214 cells scanned, a few positive means are expected from chance alone; the tool uses the 1st percentile
for that reason and none clears it. These are selling-the-favourite cells at a thin margin, and the resting-fill maker rows
use hourly candles, which are optimistic.
Would change the verdict: a finished download (re-run; cached answers resume) that leaves a cell with 60+ days, 200+ contracts,
a positive 99% lower bound and newest-30% agreement.

## parity: KEEP MEASURING (too little time)

Run: 12 rounds at a 5-minute interval, 8,032 snapshot rows, 117 requests, complete. Episodes 0, persisted 0, executable and
paper break sightings 0. Tool verdict INCONCLUSIVE.
This is about an hour of data on one UTC day, so it cannot support any verdict either way. Gate to promote: 14+ days, 50+
episodes of which 30+ persisted, a positive 5th percentile. Gate to kill: 14+ days, 200+ rounds, fewer than 5 persisted.
Zero sightings in the first hour is mildly consistent with efficient pricing but is not evidence. The long recording is what
decides this.

## cryptofair: INCONCLUSIVE (download incomplete)

Run: INCOMPLETE (5,000 of 5,000 requests, 2,715 markets read, 30 days requested, 60-minute candles). H1 sample: 18 contracts
over 3 days, mean +18.49c, range 15.89 to 20.73c.
Do not read that as an edge. 18 contracts on 3 days is far below the 300-contract, 60-day gate, and the model quotes use
hourly candles with a median age of 50 minutes, so a "5c edge" is often a stale ask that could not be hit. The calibration
table has one or two points per decile. Only 2 of the 18 used a quote under 15 minutes old, and those lost (-11.12c).
Would change the verdict: a complete run with 60+ days, 300+ contracts at the 5c edge, a positive 5th percentile, and
fresh (minute-level) quotes. Until then the recorded gap is unverified.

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
- The IEM weather source needed one resume (tempdead) and the Kalshi candle budget ran out twice (flscan, cryptofair); caches
  live outside the repo, so re-runs resume.

## What would change any verdict

Every tool needs the same four things before a promotion: 60+ clusters, the stated contract minimum, a positive bootstrap
5th (or 1st) percentile after fee, and the newest 30% agreeing in sign. A single good-looking cell on a small sample does not
count. Until a tool reaches that gate it stays shadow-only and moves no money.
