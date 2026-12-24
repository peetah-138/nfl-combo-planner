# Factor study extended to NHL and NCAAMB (issue #1313 follow-up)

**Section:** Research tooling (measure-only), `docs/FACTOR_STUDY_RESULTS.md` and `docs/FACTOR_CATALOG.md`

The multi-factor study from #1318 now covers NHL and NCAAMB. **Nothing in the app or any money path reads it**; it is
`tools/factor_study.py nhl|ncaamb` and `tools/factor_backfill.py`, run by hand, with data cached under
`~/dev/research/factor-study/` (never in the repo).

- Backfill: `factor_backfill.py nhl --seasons 2015-2025` (NHL stats API weekly schedules, 1 request per week),
  `nhl-odds` and `ncaamb-odds --limit N` (ESPN game summaries reduced to the odds block before caching). Two new hosts on the
  existing allowlist, exactly like the others: `api-web.nhle.com` (`/v1/schedule/<date>` only) and `site.api.espn.com`
  (`/apis/site/v2/sports/{hockey/nhl,basketball/mens-college-basketball}/{scoreboard,summary}` only). Same fetcher: 1 request a
  second, never refetch, redirects checked against the allowlist, generic user agent, nothing fetched at import.
- Study: NHL cells are rest, back-to-back, 3rd game in 4 nights, travel miles and time zones, last result, road-trip game,
  start hour, weekend, month, favourite bucket. NCAAMB cells are back-to-back, rest edge, neutral, postseason, month, crew foul
  tendency, pace, and (market sample only) Eastern tip hour. Same multiple-testing control as NFL/NBA (every single and pair
  cell, Benjamini-Hochberg q=0.10, shuffled-flag noise runs, joint model with bootstrap CI, pre-specified named tests outside the family).
- Market handling: `devig_ml` now accepts only a two-way line whose implied chances sum to 1.00-1.12, and the ESPN reader skips
  the numberFire and TeamRankings projections. NHL: no usable market (0 of 88 probed games), so the NHL run is an Elo baseline,
  labelled "not beyond the market". NCAAMB: a seeded random sample of ESPN consensus moneylines is the market run.
- Weather and coin toss: not tested (both sports are indoors; neither sport has a toss). Stated in the catalog.

Tests: `t_factor_backfill.py` (allowlist, slim parsers, reduce-before-cache, limits) and `t_factor_study.py` (NHL loader, NCAAMB
loader when pandas is present, market overround rule, report).

ROADMAP: none
