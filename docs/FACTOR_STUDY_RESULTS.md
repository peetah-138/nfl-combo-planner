# Factor study results (issue #1313)

Aggregates only: no tickers, per-game rows or single-game dates. Measure-only: nothing here changes the app. Method in `docs/changes/1313-factor-study.md`; run `tools/factor_study.py <sport>`. Market = de-vigged closing price, recalibrated on the earlier 60% of games, scored on the later 40%. Benjamini-Hochberg at q=0.10 over all single and pair cells; the "noise runs" line shows how many cells survive when the factor flags are shuffled within season, which is what luck alone looks like.

Caveats that apply everywhere:
- **Weather is a re-check** of `nfl-weather/RESULT.md` and `nfl-stats/RESULT.md` from the earlier research. Observed weather is hindsight (it is not the forecast the market had), so it is an **upper bound** on what weather could add.
- **Toss winner and choice are NOT in nflverse.** `home_opening_kickoff` gives only a proxy for "home receives the 2nd-half kickoff" (it matched the first-drive receiving team in 279 of 284 games checked). The real toss would need pro-football-reference game info or ESPN `gameInfo`.
- **The in-game price-move study** (score state, time left, line movement) needs the history DB and `live_ticks.db`, which are production-only (hard rule 9). Run the tool on the production Mac and point `--db` there; this machine does not have them and did not obtain them.
- **NBA Kalshi mid is not joined**; NBA uses the closing spread through a logistic.
- **MLB has no free market baseline**, so it is measured against an Elo only. That is not "beyond the market".
- **NHL is cataloged only.**
- The fee check uses the sportsbook price as if it were a tradable price. Kalshi does not list most of these markets, so a "survives fees" verdict is hypothetical.

## NFL: 5,443 games (3,253 train, 2,190 test), sportsbook close
- 287 tests (36 single, 251 pair): **0 survivors**. Noise runs: 0 in 18 of 20 runs, 1 in one, 2 in one (so luck alone sometimes produces one).
- Joint model of 36 factors: -0.0002 nats per game versus the market alone (95% CI -0.0006 to +0.0003). No gain.
- Pre-specified single tests (outside the family), cell minus other games, all games: home receives 2nd-half kickoff +0.7 pp (n=2,658, p=0.59); home favourite 55%+ and home receives 2nd half -0.04 pp (n=1,566, p=0.98); home favourite and away receives 2nd half -0.9 pp (n=1,578, p=0.53). **Toss/deferral proxy: nothing.**
- Weather: wind 15 mph+ +0.9 pp (n=468, p=0.70); 32F or colder +1.8 pp (n=280, p=0.51). Neither distinguishable from zero, consistent with the earlier research. Open-Meteo filled 282 of 306 outdoor games with blank weather (mostly 2022, 2023 and 2026).
- Against Kalshi's pre-game mid (375 games, low power): 18 tests, 1 survivor (dome games, n=48 in test, one season, -19.6 pp). Shuffled noise gives a survivor in 5 of 20 runs, and the joint model loses 0.015 nats per game. Treat as noise until a larger Kalshi sample exists.

## NBA: 8,868 games, closing spread
- 112 tests: **0 survivors**; noise runs gave 1 survivor in 3 of 20. Joint model gain is exactly zero (everything shrinks to nothing). Pre-specified back-to-backs: home -0.3 pp (p=0.83), away +0.2 pp (p=0.87). Nothing.

## Soccer: 23,529 games, six leagues, 10 seasons, Pinnacle/average closing odds
- 186 tests: **1 survivor**: evening kickoff with a home underdog (home chance 35% or less). Home teams win 4.9 pp less often than the price implies (test n=978, 95% CI -7.5 to -2.2 pp), the same direction in 4 of 4 seasons, +3.0 cents per contract after spread and fee (CI +0.4 to +5.5) if such a price could be traded.
- Cautions: shuffled noise yields a survivor in 4 of 20 runs; the joint model shows no gain (-0.00004 nats); this is the classic favourite-longshot pattern (longshots win less than their prices), the evening part may be a proxy; no Kalshi price exists for most of these matches.
- Verdict: a candidate to replicate forward, not a finding.

## MLB: 9,712 games (2022-2025), Elo baseline only
- 80 tests: 0 survivors, 0 in all 20 noise runs. The joint model shows +0.0017 nats per game over Elo (CI +0.0006 to +0.0030). Not "beyond the market": the market already knows pitchers, rest and weather, so this mostly measures what Elo misses.
- What to add: real MLB closing odds (paid list), then re-run.

## NHL: cataloged only.

## Verdict
No factor in NFL or NBA carries signal beyond the sportsbook price once multiple testing is controlled. Soccer has one candidate that is probably favourite-longshot bias in disguise. MLB cannot be judged without odds. Best next data: MLB and NHL odds (paid), real NFL toss data, and the production recorder for the in-game study.

## Gated live-use proposal (proposal only, nothing built)
Only the soccer candidate is worth a gate: record forward predictions of "evening kickoff, home chance at most 35%" for one season in a measure-only log, compare with the price, and only discuss any use if the lower fee-adjusted bound stays above zero over at least 1,500 new games with a Kalshi-tradable price. Until then, no live use.
