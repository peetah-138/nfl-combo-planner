# Profit opportunities not yet tested (research, 2026-12-16)

Research and design only. No product code, key, account, order or balance. Cents are per contract. Honest framing first:
the Kalshi mid beats our models, and every settled-bet cell we have measured is negative after fees. The expected answer
for most ideas below is "no edge". Ranking is by chance of a real, fee-surviving edge per hour of effort.

## 0. What I could and could not look at

- Read: `CLAUDE.md`, `ROADMAP.md`, `docs/design/*` (non_sports_verdicts, new_profit_surfaces, favorite_dip_study),
  `docs/FACTOR_STUDY_RESULTS.md`, `docs/research/profit-sweep-2026-12-06-r2.md`.
- **Not available:** the production history database, `xvenue`, `thin_edge`, `c15_tob` and pooled-analysis outputs. They are
  production-only (hard rule 9) and reachable only through the tailnet log endpoint with a code I do not have. So I ran no
  new statistics. Section 3 lists the exact commands to run on the production Mac or through `read_prod_logs.py`.
- Web evidence (standard searches, 2026-12-16) is secondary or academic and is a prior, never a result.

## 1. What the recorded evidence already says

| Question | Record | Net after cost |
|---|---|---|
| Favorite dip then resting sell (#1323) | no edge any sport/threshold; sell +5c barely covers about 3c round-trip fee | NBA -5 to -7c, NHL -6 to -10c, NFL near 0 but n too small |
| 15-minute scalps | NO EDGE on gold candles; round-trip about -5.5 to -7c reported | negative |
| Factor study (#1313) | NFL/NBA 0 survivors; soccer 1 candidate (evening, home chance 35% or less) | +3.0c hypothetical, no Kalshi price |
| Polymarket gap | gaps inside fees; buy-on-gap +0.2c, range -9.5 to +9.5c | KILL |
| Weather: daily-high forecast, tail, locked-day | FAIL / KILL / KILL | negative |
| flscan (favorite/longshot, 4 non-sports series) | best cell gas NO 90-98c at 1h: +2.52c, 99% range -0.03 to +3.99, n=158 | near miss, no PROMOTE |
| Pooled out-of-sample positive cell | none documented anywhere in the repo | none found |
| `xvenue` recorder (#1315) | built 2026-12-15; no verdict filed | unknown, about 1 day old |

Two structural facts: the cost to beat is 4 to 5c per round trip, and settlement is free. Any idea that avoids the exit
trade, or uses the maker side, attacks the cost directly; any idea that needs "a better model than the mid" has already failed.

## 2. Ranked ideas

### 1. Hold-to-settlement of high-priced contracts (sell the longshot / buy the extreme favorite), one fee leg only

- **Why:** the largest independent study (Burgi/Deng/Whelan, 300k+ contracts, CESifo WP 12122) finds low-priced contracts win
  less than their price and high-priced contracts earn small positive returns, strongest against takers, and shrinking over
  time. The fee at 90-98c is 1c or less and there is no exit fee. Our own nearest-to-edge cell is exactly this (gas NO
  90-98c, +2.5c). The dip study also shows hold-to-resolution beats the scalp in most cells (e.g. NFL 70%+ hold +8.3c vs
  sell +0.9c, n=51).
- **Expected edge after cost:** +0.5 to +2c at best; prior that it is truly positive about 20%. Tail risk is the cost: about 97%
  win rate, one loss is 90c or more, so size must be tiny.
- **Data:** already recorded: Kalshi candles (flscan cache), `bp_mkt`/`bp_path`, settled results. flscan gained about 1 gas day per day since 12-13.
- **Effort:** low (re-run `flscan_report`; add a sports variant on `bp_path` for ask 90-97c late in games).
- **Risk:** left-tail losses; selection from 166 cells.
- **Cheap falsifier:** re-run flscan on gas in 3 to 4 weeks plus a pre-registered single cell (NO, 90-98c, 1h). Dead if the 99% lower bound is still at or below 0 or the newest 30% turns negative. For sports, the single pre-registered cell "buy side priced 90-96c with under 30 minutes left, hold" on recorder paths; dead if mean after fee is under +0.5c or any 5th percentile is under 0.

### 2. Paid resting liquidity: Kalshi incentive and designated-liquidity programs

- **Why:** Kalshi files with the CFTC a Liquidity Incentive Program (amended, effective 2026-10-28), a Designated Liquidity
  Provider program (fixed per-market reward for meeting resting-order requirements) and a tiered taker rebate for qualifying
  maker volume (from 2026-10-27). The reward does not depend on predicting the game, so it can be positive even with zero
  forecasting edge. The academic result also says makers lose far less than takers (about 10% vs 32% average).
- **Expected edge:** unknown sign. Reward per resting dollar-day minus adverse-selection drift minus maker fee. Prior of positive about 15% for a retail-sized account (rewards are pro-rata to size and often tiered to large accounts).
- **Data:** `tools/incentive_scan.py` (current programs), `maker_drift_report.py` (5/15/60 minute drift after a paper fill), `resting_bid_replay.py`, `scalp15_roundtrip.py` maker rows. All exist.
- **Effort:** low to measure; medium to run live (inventory, cancel logic). Needs Pete's decision and tax paperwork (incentive payments are income).
- **Risk:** adverse selection (informed flow picks off stale quotes, worst in live sports); inventory stuck at settlement. Restrict measurement to non-live, thin, incentivised series.
- **Cheap falsifier:** per incentivised series, compute `reward per contract-day / half-spread + drift`. Dead if 15-minute adverse drift minus maker fee is below the reward by less than 0.5c or the gate's `maker_drift_report` returns KILL.

### 3. Own-cost lever: convert existing scalps to maker-in / hold-out where settlement is free

- **Why:** a -5.5 to -7c scalp is roughly the 4 to 5c round-trip cost plus a small adverse drift. Entering as a maker and exiting at settlement removes about half of that without needing any prediction edge. This does not create profit alone; it stops a measured leak.
- **Expected edge:** reduces loss by 1 to 3c per trade; turns positive only if combined with idea 1 or 2.
- **Data:** `maker_drift_report`, `scalp15_roundtrip` (maker vs taker entry already split), `resting_bid_replay`.
- **Effort:** low. **Falsifier:** if maker-entry fill rate times mean edge versus taker is under 1c with a 95% low end under 0, stop.

### 4. Cross-venue prices (`xvenue` recorder), as a fair-price signal on Kalshi only

- **Evidence:** Polymarket gap study KILL (gaps 0.40c average, 2% of rows beyond fee). Practitioner two-venue fee floor is about 2.75 to 4c at 50c; no published net-of-fee persistence study found (only unverified claims, e.g. a 2024-election dataset by Ng et al.). `xvenue` adds real Kalshi bid/ask, lead-lag and in-play rows but is about 1 day old.
- **Expected edge:** about 0. **Prior positive 5%.**
- **Effort:** none to measure. **Falsifier:** `tools/xvenue_report.py` after 30+ game days: dead (NO_EDGE) unless the out-of-sample after-fee test shows a positive 5th percentile. Do not build Novig or Polymarket trading for this.

### 5. Macro and economics series (CPI, Fed, payrolls, gas)

- **Evidence against:** Federal Reserve staff research (Diercks, Katz, Wright, 2026) finds Kalshi beat fed funds futures on FOMC decisions (day-before mode perfect since 2022) and beat Bloomberg consensus on headline CPI, tied on core CPI. The market is at least as sharp as free public forecasts. A Dune analysis shows Kalshi/Polymarket price "no change" higher than CME FedWatch for months out, converging within 1c by the day before; that gap is a long-dated, capital-lockup question, not a free edge. Only about 30 release days a year, so our own verdict needs years.
- **Possible gap:** long-dated Fed "no change" richness (a favorite-longshot flavored sell of the tail) and release-time repricing speed (needs second-level latency, not our setup).
- **Expected edge:** 0 to small; **Falsifier:** log Kalshi Fed meeting-bracket price at T-90, T-60, T-30 days against FedWatch implied probability for the next 4 meetings; dead if the mean gap after fee is under 1c or sign flips between meetings.

### 6. Weather and other non-sports Kalshi categories

- Daily-high forecast backtest FAIL, tail band KILL (-2.3c), locked-day KILL. Kalshi's own and vendor material says liquid temperature markets price the same NWS forecast everyone reads; no independent evidence of bot profitability found. Thin city/series might hold gaps but fills and exits get worse. **Prior 5%. Do not spend more on weather** unless minute-level quote data is recorded first (the one stated limit of the tempdead test).

### 7. Late-game decided-market capture (carried from `new_profit_surfaces.md` rank 3)

- Still the only idea whose mechanism is structure, not crowd error. Fee at 97c is about 1c, no exit trade. Needs a near-perfect "decided" rule and ask at 98c or below with depth. Recorder-only first. **Prior 10%.** Falsifier: over 60 game days, count asks at or below 98c with 10+ contracts after the final status; dead if fewer than a few per week or any reversal.

### 8. Pooled-evidence cells

- I found no pooled cell with a positive out-of-sample bound after cost in any document. The only positives are hypotheticals (soccer evening home underdog +3.0c with no Kalshi price; gas NO 90-98c near miss). Action: run the nightly `pool_analyze` output through the same 70/30 and 5th percentile gate and file the top 5 cells honestly (see section 3). Nothing to claim until that runs.

## 3. Commands to run on the production Mac (aggregate output only; copy the DB, never print balances)

1. `python3 tools/xvenue_report.py --db <copy of combo_history.db>` (idea 4).
2. `python3 tools/maker_drift_report.py --db <copy>` and `tools/scalp15_roundtrip.py --db <scalp.db>` (ideas 2, 3).
3. `python3 tools/incentive_scan.py` (idea 2, compare to kalshi.com/incentives/coverage).
4. `python3 tools/flscan_report.py` re-run on the four complete series (idea 1).
5. `python3 tools/pool_analyze.py` and list the top cells with out-of-sample sign and 5th percentile (idea 8).

## 4. Bottom line

No idea here is a likely money printer. The three best bets for expected value per effort: (1) settlement-held extreme-price cells, tiny size; (2) paid resting liquidity on incentivised series; (3) stop paying the exit fee (maker-in, hold-out). Cross-venue, macro and weather are low prior. All are cents per contract and subject to the shared evidence gate (70/30, newest 30% sign, day-clustered 5th percentile above 0, 60+ days). A PROVE only justifies a forward shadow, never a trade, and any live version needs an Opus money review and Pete's go-ahead.

## 5. Sources

Makers and Takers (CESifo WP 12122; GWU 2026-001; UCD WP2025_19); Kalshi CFTC rule filings (liquidity incentive, designated liquidity provider and taker rebate programs, 2026); kalshi.com/incentives/coverage; Federal Reserve FEDS 2026-010 (Diercks, Katz, Wright, "Kalshi and the Rise of Macro Markets") and press coverage (Fortune, Axios); Dune "Pricing the Fed" analysis; Kalshi help center weather markets; sailgp/dev.to cross-venue fee-floor posts (unverified).
