# New profit surfaces beyond NFL/NBA/NHL combos (research, 2026-12-12)

Research and design only. No product code, no key, no account, no order. Every idea is measure-first (shadow, paper or
offline) and judged by the project's existing evidence gate. No dollar balances appear anywhere in this file.

## 0. Honest starting point

- The Kalshi mid currently beats our models, and settled-bet evidence is negative after fees in every well-sampled cell.
  The most likely outcome of every shadow below is "no edge after fees". That is a result worth having; it stops us
  spending effort on dead ends.
- The best independent evidence ("Makers and Takers", Burgi/Deng/Whelan, 300,000+ Kalshi contracts; CESifo WP 12122, GWU
  2026-001) finds the average Kalshi contract returns about minus 20% after fees; takers lose about 32% on average, makers
  about 10%. There is a favorite-longshot bias (cheap contracts lose more), strongest on the taker side, and it is
  shrinking. So the realistic hunting grounds are (a) the patient (maker) side and (b) places where the price is set
  by thinner or less-sharp flow than NFL/NBA/NHL.
- Round 2 of this research (`docs/research/profit-sweep-2026-12-06-r2.md`) already covered: weather (daily-high backtest
  FAIL; tail-band tool), macro releases, favorite/longshot scan, Polymarket gaps on crypto, Bitcoin/gas shadow, incentives.
  That doc and `CLAUDE.md` (Research tools, profit sweep round 2; `tempdead`, `parity`, `cryptofair`, commodity 15-minute log)
  are not repeated here. **Gap found:** I could not find a recorded final verdict in the repo for `flscan_report`,
  `wxtail_report`, `tempdead_report`, `parity_report` or `cryptofair_report` (only smoke runs and the pre-registered
  design). Step zero of this whole document is therefore: run those already-built tools to completion and file the RESULT
  lines. It costs nothing but API reads and may close out half of the non-sports list immediately.

## 1. What changed in the outside world (web, standard-mode searches, 2026-12-12)

Confidence tags: H = official/primary, M = several consistent secondary sources, L = single or conflicting secondary.

| Venue | Status as of late 2026 | API for a US retail user | Fees | Conf. |
|---|---|---|---|---|
| Kalshi | CFTC DCM, our home venue | Yes (REST, WebSocket, FIX at higher tiers). Tiers by volume: Basic through Prestige; own-keypair creation and FIX need Premier or market-maker level. Basic budgets of 200 reads/s and 100 writes/s are from a third party; use `GET /account/limits`. | Taker `ceil(0.07*C*P*(1-P))`; maker `0.0175*...` only on series that carry it (129 to 157 series reported, including most sports, CPI, Fed, jobs, GDP). Fee schedule PDF effective 2026-02-05; Kalshi says its schedule page is the authority. Maker fees on NFL combo markets were reported paused (Sept 2026). | H/M |
| Polymarket US (QCX LLC) | CFTC-regulated US exchange, separate from the international one (international is not for US residents; credentials do not cross over) | Yes. Keys at polymarket.us/developer after identity verification; Ed25519-signed REST and WebSocket; official Python and TypeScript SDKs; personal accounts only (firms use a gateway). | International docs: sports taker rate 0.05, makers pay nothing, makers get a 25%-to-15% rebate of taker fees, geopolitics fee-free, tiered rebates announced for Nov 2026. US fee formula is **unconfirmed** (secondary sources conflict, one says a flat 0.01% of premium). Must read docs.polymarket.us fee page. | M/L |
| Novig (Ludlow Exchange LLC) | CFTC DCM designation 2026-06-16; relaunched nationwide as sports-only exchange 2026-08-04, 21+. Legal fight with several state AGs is live (Wisconsin civil actions April 2026, Missouri cease-and-desist Sept 2026; Novig sued to defend federal authority). State availability figures conflict (39 vs "most states"). | A self-serve API is reported (REST and WebSocket, Ed25519 or P-256 signed, subaccounts, a paper exchange with play money). Matches the roadmap's "Profile, Settings, Novig API". Official docs not verified by me. Third-party feeds also exist (paid, unofficial). | No usable fee figure found. | M/L |
| ProphetX | CFTC DCM and DCO approval reported June 2026, nationwide launch reported 2026-06-18, ex-sweepstakes. Sources conflict on states (49 vs 40+). | "Programmatic trading" claimed by reviews; no official API docs found. | Reviews say 2% on net winnings for straight trades, 0% on parlays; a rebate program was in a CFTC filing. Affiliate-style sources. | L |
| Sporttrade | Could not establish its 2026 status or any API. Not usable as a candidate until Pete or a primary source confirms. | Unknown | Unknown | L |
| ForecastEx (Interactive Brokers) | Runs inside a brokerage account, qualifying clients 21+ | IBKR has a general API; event-contract access unverified | `$0.00` commission plus `$0.01` per contract exchange fee (IBKR pricing page) | M. Sports availability disputed; likely economics/politics only. |
| PredictIt | Rejected in round 2 (10% of profit plus 5% withdrawal, caps, no sports, read-only API) | No | No | M |

Cross-venue arbitrage context: practitioner write-ups put the two-venue taker fee floor near 2.75 to 4 cents per pair at 50c,
and warn that resolution wording differs between venues. Treat gaps as a fair-price signal, not a lock. No independent
academic study of cross-venue arbitrage net of fees was found.

## 2. Candidate list, ranked

Scoring: expected edge (prior, honest), how fast we can measure it without risk, cost, blockers. "Gate" always means the
existing shared evidence gate (oldest 70% of days picks the cell, newest 30% agrees in sign, whole-Eastern-day bootstrap
5th percentile above 0, 60+ day clusters, enough contracts, quarter Kelly on the lower bound). Edges in cents per contract
net of fees.

### Rank 1. "Thin-league" sports on Kalshi vs a sharp price: tennis, soccer, UFC, EuroLeague, MLB (season restart), esports

- **Why:** NFL/NBA/NHL are Kalshi's deepest, sharpest markets, and the project already knows the mid beats our models
  there. Tennis, soccer, UFC and EuroLeague are in the product as display-only or build-board-only (ROADMAP items c and d):
  never priced for the daily panel. Prior: the favorite-longshot bias and wider spreads are larger in thinner markets, and a
  sharp book's de-vigged line (Pinnacle-class, already fetched for the panel) is a stronger reference than our own model.
  Honest counter: wider spreads and the 7c-style fee curve can eat any gap; sports calibration papers say sports markets
  are well calibrated at short horizons.
- **Data needed:** Kalshi ask/bid for winner markets of each league (public, already readable), the sharp consensus per
  game (existing odds feed; check its credit budget since `ROADMAP`/`CLAUDE.md` already ration credits), result from
  Kalshi settlement. Soccer needs the three-way (draw) handled as its own outcome.
- **Measure first, no money:** generalise `pm_shadow` / `league_shadow` style recorder: one row per game per snapshot (24h, 4h,
  1h before start): Kalshi YES ask, NO ask, bid, de-vigged sharp probability, `fee_mult`, result. Edge cell: buy the side whose
  sharp probability exceeds ask + fee by a margin; report by league and by margin band. Also the maker variant (rest at
  bid + 1c, count a fill only if a later snapshot trades through it, report fill rate beside return).
- **Breakeven:** with `fee(p) = 0.07*p*(1-p)` rounded up, at p = 0.50 the all-in cost is about 1.75c above the ask, at 0.80
  about 1.1c, at 0.20 about 1.1c. The sharp probability must beat ask by the fee plus half the sharp book's own error
  (assume 1c) before a bet has positive expectancy; cells need a margin of roughly 3c at mid prices.
- **Effort:** low to medium (one recorder table, one report; reuse the panel's de-vig and the history pruning pattern).
- **Needs Pete:** nothing to measure. Possibly more odds-API credits (a plan decision, not a legal one).

### Rank 2. Cross-venue sports prices as a fair-price signal: Polymarket US and Novig (read-only first)

- **Why:** another exchange's mid is a real, tradable price from a different crowd, which is exactly the one thing a model
  cannot supply. `pm_shadow` already records Polymarket vs Kalshi for sports winners with a gap report; what is missing is
  (a) spreads and totals (where our fair-price work is weakest), (b) Novig, and (c) the lead-lag question: does the other
  venue's price move first, and does the Kalshi price converge to it? Honest counter: convergence may be fast (minutes), the
  two-venue fee floor is 2.75 to 4c, and the existing `pm_shadow` data may already say "gaps are within fees".
- **Data needed:** existing `pm_shadow` rows (read them first: the report `tools/polymarket_gap_report.py` exists, no verdict
  is recorded in the repo that I could find); Polymarket US public market data (no key reported for reads, verify at
  docs.polymarket.us); Novig order book via its read-only key.
- **Measure first, no money:** (1) run `polymarket_gap_report` on the current database and file the result. (2) Extend the
  recorder with a timestamped mid and touch on the other venue at each Kalshi snapshot so lead-lag at 5, 15 and 60 minutes
  can be computed. (3) Primary test: "buy on Kalshi when the other venue's de-fee mid exceeds Kalshi's ask plus fee by more
  than X; compare with settlement". Pure paper; no account on the other venue is needed for the signal.
- **Breakeven:** buying only on Kalshi, so one fee leg: the gap must exceed Kalshi's taker fee (about 1.1 to 1.75c) plus 1c
  slippage. Buying on both venues (a lock) needs more than both fees, typically 3 to 4c, and still carries resolution-wording
  risk (a Kalshi vs Polymarket disagreement on one market is on record).
- **Effort:** low for lead-lag extension; medium for Novig (new client, signing, docs unverified).
- **BLOCKERS (flagged):** Novig read key needs **Pete's Novig account and key** (already on ROADMAP section 1). Polymarket US
  public reads need nothing; any trading there needs **Pete's account, KYC, state eligibility, explicit opt-in, and legal and
  tax sign-off**. Novig's state-level legal dispute (Missouri, Wisconsin) means eligibility for Pete's state must be checked
  before he opens an account. Never use a VPN or someone else's account.

### Rank 3. Late-game decided-market capture (settlement-time and stale-quote edge on sports)

- **Why:** when a game is mathematically decided (final whistle, or a lead that cannot be overturned) the winning side can
  still trade at 95 to 99c until settlement, and the fee at 97c is only about 0.2c rounded up to 1c. A 2c gap on a near-sure
  win is a real return per day of capital, if the "decided" call is right and the book has depth. This is the sports
  analogue of the built `tempdead_report` (weather "locked" brackets). It also overlaps the existing in-game trading design
  (`docs/design/in_game_trading.md`, S0 to S2), so the first job is to check that doc and the exit replay for what is already
  measured, and add only the missing piece: price path after the game is decided.
- **Honest counter:** the other side of those trades is usually a patient maker with the same score feed; our feed is ESPN
  (cache 2 s live, per `feed_latency_probe`), and a wrong "decided" call costs the full stake against a 1 to 3c gain, so the
  true-positive rate has to be near-perfect. Kalshi may also delay settlement, which locks capital.
- **Data needed:** score-feed final status and time, Kalshi order book snapshots from the final seconds until settlement
  (the recorder already tracks price paths for live positions; the missing piece is a time-since-decided column for ALL open
  winner markets, not just ours).
- **Measure first, no money:** for each finished game record: time the outcome became certain by a conservative rule, ask on
  the winning side at 30 s, 2 min, 10 min after, depth at the touch, time to settlement, and whether any settled the other
  way (count them). Report net cents after the fee and the capital-days. Hypothesis pre-registered: ask at or below 98c is
  available at 10 or more contracts at least N times a week.
- **Breakeven:** with a 1c fee, the ask must be at most 98c and the false-decided rate under about 1 in 100 at 98c, 1 in 50
  at 96c. Capital turns once per game, so return per dollar-day is the real metric, not cents.
- **Effort:** medium (recorder plus a certainty rule per sport; start with the simplest: final status only, no early calls).
- **Needs Pete:** nothing to measure. Any live version is a money path needing an Opus review and Pete's decision.

### Rank 4. Maker side with real rebate and fee structure (patient flow on markets that carry no maker fee or a rebate)

- **Why:** the academic result that makers lose about 10% against takers' 32% means being the patient side is least bad,
  but it is still negative on average. Edge could exist only where (a) the series carries no maker fee, (b) there is a
  liquidity incentive, or (c) Polymarket US pays a rebate (international sports: 25% going to 15% of taker fees; US terms
  unverified). `incentive_scan.py`, `resting_bid_replay.py` and `maker_drift_report.py` already exist.
- **Measure first, no money:** use the recorder's existing resting-order paper replay; add: per series, the maker fee flag
  and multiplier from the fee schedule, fill rate, and mark-to-market drift 5 and 30 minutes after a paper fill (adverse
  selection). Run `incentive_scan.py` against the current live program terms (reported end dates conflict, 2026-09, 2027-01,
  2027-12).
- **Breakeven:** maker fee at 50c is about 0.44c per contract if the series carries one (0.0175 * 0.25), so average
  adverse drift must be below spread-capture minus 0.44c. Adverse selection, not the fee, is the usual killer.
- **Effort:** low (tools exist; gaps are the fee flags and a re-run on current data).
- **Needs Pete:** live resting orders need his decision and tax paperwork (incentive payments are reportable income). Nothing
  to measure.

### Rank 5. Non-sports Kalshi families (run the existing tools; add a few new ones)

- Already built, unrun or unrecorded: favorite/longshot scan (`flscan_report`), weather tail band (`wxtail_report`),
  weather lock (`tempdead_report`), BTC/ETH fair value (`cryptofair_report`), ladder/bracket parity (`parity_report`),
  macro brackets (`macro_report`, needs a larger `--max-requests`), commodity 15-minute log. Weather daily-high forecast
  edge FAILED already; macro has about 30 release days a year so a verdict may take two years.
- New and cheap: (a) series that **resolve on an official release with a known publish time** (jobs, CPI, GDP, weekly
  gas, weekly jobless claims) and have a public machine-readable release: log price at 1 minute before and 5 minutes after
  the number. If Kalshi reprices within seconds, no edge; if slowly, there is a settlement-time edge but it needs low latency we do
  not have. (b) Esports and other long-tail Kalshi series: no sharp reference exists, so the only test is calibration vs
  price (flscan style). Prior: low.
- **Effort:** low for the unrun tools, medium for release-time logging.
- **Needs Pete:** nothing.

### Rank 6 (not recommended now): true two-venue arbitrage, ProphetX, Sporttrade, ForecastEx, PredictIt

- Locks cost two taker fees plus resolution-wording risk plus leg risk; the observed gaps (3 to 25c on some thin markets,
  converging to about 1c near resolution in one write-up) are mostly inside that. ProphetX has no confirmed API, a
  sweepstakes history and conflicting state data. Sporttrade could not be verified at all. ForecastEx probably has no
  sports and runs in a brokerage account. PredictIt is rejected on fees and terms. Revisit only if rank 2's lead-lag test
  shows gaps that persist for more than a few minutes after fees.

## 3. Recommended top 3 to shadow-measure next

1. **Thin-league sports vs sharp consensus (rank 1).** Highest chance of a real gap because it targets less-sharp Kalshi
   books with a strong external reference already in the app, and it directly answers "does our edge survive outside
   NFL/NBA/NHL?" Build one recorder table and one report; no blockers.
2. **Cross-venue lead-lag with Polymarket US reads now and Novig as soon as Pete supplies a read-only key (rank 2).**
   Start by reading the verdict from the existing `pm_shadow` data this week (free). The lead-lag extension tells us if
   another exchange is a better fair price than our model for spreads and totals.
3. **Late-game decided-market capture (rank 3), recorder only.** The only candidate with a mechanism that is not
   "the crowd is wrong": it is a settlement-time structure. Low ceiling but also low model risk, and the recorder
   re-uses the feed latency tooling. Do the doc overlap check with `in_game_trading.md` first.

Alongside all three: run the already-built non-sports tools to completion (step zero in section 0), because they cost nothing
and each result removes a candidate. Maker-side work (rank 4) rides on the same recorder as ranks 1 and 3 (a paper resting
fill variant) and needs no separate build.

## 4. Blockers and sign-offs (for Pete)

| Item | Needed from Pete | When |
|---|---|---|
| Novig read-only API key | Novig account (21+, state eligibility; Missouri and Wisconsin disputes), key from Profile, Settings, Novig API | Only to measure rank 2 on Novig; Polymarket reads need nothing |
| Polymarket US account or any order there | KYC, state eligibility, explicit opt-in, tax and legal sign-off | Only after a PROVE verdict and only for trading |
| Any live maker or incentive orders | Decision, tax paperwork (incentive payments are income) | Only after a PROVE |
| Extra odds-API credits | Plan decision | If rank 1 needs more sharp-book calls |
| Legal status of prediction markets in his state | He must confirm; litigation is active (CFTC proposed event-contract rule 2026-06-10 not final; several state AG actions) | Before opening any new venue account |
| Fee schedule re-read | None (a dev chore): re-read Kalshi's per-series fee list and Polymarket US's own fee page before any verdict | Before any report is believed |

## 5. Measurement rules for all of the above

- Cents per contract, net of the series' real fee with round-up. Never dollars.
- Resample whole Eastern-time days; cells chosen on the oldest 70%; newest 30% must agree; Bonferroni-style bar when many
  cells are scanned.
- Record-only code: kill switch default on, errors swallowed, no import of money paths, skip while the account-read
  cooldown is active, 120-day prune, row cap, `FAL_NOT_WIRED` listing and not in `AP_REG`, matching the `ns_shadow` and
  `pm_shadow` pattern.
- A PROVE only justifies a forward shadow with depth at the touch, never a trade; money use needs the shared evidence
  gate, an Opus money review and Pete's go-ahead.

## 6. Sources (all web, so each number is a prior to test)

Kalshi fee schedule PDF (kalshi.com/docs/kalshi-fee-schedule.pdf) and secondary explainers (OddsShopper, QuantVPS,
Deadspin); Kalshi API docs (docs.kalshi.com rate limits, changelog, FIX); "Makers and Takers" (CESifo WP 12122; GWU
2026-001; UCD WP2025_19); Polymarket docs (docs.polymarket.com fees and maker rebates; docs.polymarket.us; third-party
`polymarket-us` SDK READMEs); Novig CFTC designation and litigation coverage (Deadspin, Finance Magnates, SBC Americas,
Wisconsin and Missouri filings), OddsPapi and sportsapis.dev for the Novig API claims; ProphetX coverage (Action Network,
Gambling Insider, OddsShopper, CFTC filing); Interactive Brokers ForecastEx pricing page; Pew and Artemis figures on sports
share of Kalshi volume (about 68 to 80%); practitioner arbitrage write-ups (sailgp, OddsShopper, tech-insider).
