# How professional bettors would do this differently (round 1, 2026-12-26)

Research only. No product code, key, order or setting changed. Web evidence is a prior to test, never a result. Much of
what is public about professional bettors is blogs and affiliate pages; confidence is tagged. No new statistics were run
(production data is not reachable from this session); the in-house numbers are quoted from the release notes.

## The short answer

A professional's consistency comes less from better picks than from refusing bad prices: they judge themselves by closing
line value (CLV), stay out of products with a built-in markup, keep costs down, and bet only where they have shown an edge.
It is also possible that no edge survives fees at this size; a professional would then not bet.

## Differences, most important first

| # | A professional | This app today | Proposal | Needs Pete? |
|---|---|---|---|---|
| 1 | Rarely buys a parlay someone else prices | Combos are a core product, bought by accepting a maker's quote | Full auto buys a combo only at or above fair after fees; below that, paper only | Yes (changes what is bought) |
| 2 | Explores on paper | `combo_edge_off` rules still buy a hashed 20% of bar-held combos and 10% of longshots to gather evidence (release 211) | Gather that evidence from `rank_shadow` / paper instead of money | Yes |
| 3 | Stops betting a market type with negative CLV | CLV gates exist (line CLV block, Smart Buy, full auto's paper gate) | One scoreboard of CLV by league x bet type x hours before start, then check which money paths ignore it | Scoreboard no, gating yes |
| 4 | Takes the patient side when it can | Mostly takes the ask | Measure fill rate and after-fee result of maker entry (existing reports) | No to measure |
| 5 | Avoids paying to get out unless the price is wrong | Smart sell exits in play; round trip costs about 4 to 5c | Report sold-versus-held in cents per contract by exit reason | No to measure |
| 6 | Small fractional Kelly, limits correlated bets | Quarter Kelly on a shrunk edge, 5% cap, overlap guard | Already in line; no change | No |

## Evidence

- **In house (small; corrected 2026-12-28):** audit of 2026-12-11..18: all 45 settled Full auto combos cost more after fees
  than the chance recorded when first seen, by 1.1 to 2.3c. That chance (`p_first`) is from Kalshi's own prices, not the
  sportsbooks' (as first written here), so it shows the parlay's markup and fees, not that Kalshi's prices were wrong. Realized return -4% (2 legs), -18% (3+ legs). Average CLV for buys 6 to 24 h out: NHL
  -3.3 (n=14), NCAAMB -4.3 (n=12), NBA -8.1 (n=5). Release 211 added skip rules; whether they fixed it is not yet checked.
- **Makers and takers** (Burgi, Deng, Whelan; working paper; medium confidence): on Kalshi 2021 to April 2025, takers
  averaged about -31% and makers about -10%, with cheap contracts winning less than their price. All categories, not
  sports only. An informal replication got about -4% for makers. https://www2.gwu.edu/~forcpgm/2026-001.pdf
- **Parlay and late-game bias** (arXiv 2607.14430; abstract via search only, not read): Kalshi NBA/MLB/NHL prices drift
  from true chance in the final ten minutes, and parlays show a bias that grows with leg count.
  https://arxiv.org/abs/2607.14430
- **Combo markup** (newsletter, low confidence): most retail parlay losses on Kalshi went to market makers.
  https://newsletter.predicted.co/p/do-parlays-pay-the-bills-part-3
- **CLV as the skill measure** (betting press, low to medium confidence): https://vsin.com/how-to-bet/the-importance-of-closing-line-value/

## Next round

1. Re-run the combo audit on bets since release 211 (`tools/clv_scorecard.py`, `tools/combo_suspect_report.py`).
2. Build the CLV scoreboard view (read only).
3. Sold-versus-held report.
4. Read the parlay paper in full (arxiv.org is blocked from the cloud session).

## Follow-up (2026-12-30): which buys check closing-line value (code reading, nothing run or changed)

A professional stops betting a league and bet type that keeps buying worse than the closing price. In the app:

- **No buy path blocks a league, or singles against combos, for negative CLV.**
- Three checks exist: `line_clv_block` (model spread and total strikes only, per league; no block if it can't be read), Full auto's
  hours-before veto (`fa_clv_veto`, pooled across leagues, needs 40+ bets over 28+ days) and autopilot's (tightens early, profit
  must agree).
- Daily panel moneylines and combos, the full-slate combo, double down, live entry, killer deals, standing orders, hedges and
  Pete's own taps check none (hedges and taps arguably should not).
- The paper gate for switching Full auto on asks for CLV of zero or better but passes when CLV is missing.

**Next:** run `python3 tools/clv_scorecard.py --prod` on the dev Mac and read the new league x bet type x timing lists. If a group is
clearly behind on 30+ bets, and still behind on later bets, propose to Pete that automatic buys skip it (skip only). Needs Pete.

