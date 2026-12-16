# Measure: soccer forward log (evening kickoff, home underdog)

**Section:** Fair prices and data (shadow evidence), Settings (history recorders)

MEASURE ONLY. No order is placed, no setting or gate changes, no money-path code is touched, no balance or account amount is read, and nothing in
the app reads the new numbers. It is the forward replication that `docs/FACTOR_STUDY_RESULTS.md` ("Gated live-use proposal") asked for before anyone
discusses live use: the study found ONE soccer candidate in 10 seasons of closing odds, an evening kickoff with a home underdog, where the home team
won less often than the price implied. There was no Kalshi price for most of those matches, so this logs the real Kalshi price from now on.

- **Recorder (engine `sfw_*`, watcher `soccer_fwd_pass` / `soccer_fwd_loop`).** One row per soccer match in `soccer_fwd`, refreshed at most every
  10 minutes while the match is within a day of kickoff, then frozen at kickoff. It holds the kickoff time (UTC) and its bucket on the study's clock
  (UK clock: before 15:00 early, 15:00 to 18:59 afternoon, 19:00 or later evening, because the study's `t >= "19:00"` is football-data.co.uk's UK
  kickoff column), the home team's Kalshi ticker, Kalshi's home and away bid and ask in whole cents, the sportsbook 3-way de-vigged fair home chance
  in whole cents, and later the settled result of the HOME market (1 home won, 0 draw or away win, -1 never settled). Counts and cents only.
- **Home team is never guessed.** Kalshi has no home field and the ticker does not say. The sportsbook snapshot's game entries now carry a `home`
  flag (from ESPN's or the odds service's home team); a match whose home cannot be told, or whose two sides disagree, is not logged.
- **Why not `thin_edge`?** It already logs soccer prices, but it has no home flag and no kickoff bucket, so the candidate cannot be cut from it.
- **Free of cost.** Cached sportsbook lines only (no odds-service credits), the same public Kalshi series read the other recorders make, no lock held
  during the read. 540 days / 20,000 rows, and the table is in the history size guard (#1307): trimmed at the tight levels and paused at the
  last one, like the other recorders.
- **Kill switch `soccer_fwd_off`** (default off = recording ON), registered in all six places (CFG, `SHARED_KEYS`, the engine synced tuple, the
  Settings `switch()` row, the watcher `SYNCED` and `SET_KEYS`, `settings.js` `tgl`). True, junk or an unreadable settings file = no rows.
- **Report (`tools/soccer_fwd_report.py`, read-only).** `python3 tools/soccer_fwd_report.py --db ~/combowatch/combo_history.db`. For the one
  pre-registered cell (evening, fair home chance 35% or less, EPL / La Liga / Serie A / Bundesliga / Ligue 1) it prints n, days, mean net edge in
  cents of buying NO on the home team after Kalshi's fee (`0.07 * p * (1 - p)`, pinned to the engine's `single_fee`), and a one-sided 95% lower
  bound by resampling whole kickoff days. Other cells are printed as context only. The last line is the verdict: KEEP MEASURING until 1,500
  tradable matches; STOP if the 95% upper bound is at or below zero from 400 matches, or the lower bound is not above zero at 1,500. Even a
  met gate is only a reason to talk, never a setting change.
- **Tests.** `tests/suite/t_soccer_fwd.py` (values, buckets, home never guessed, frozen at kickoff, kill switch, budget, isolation, resolver,
  watcher, report and mutants); `t_db_guard.py` lists now include the table and `sfw_write`.
- Not done on purpose: MLS and Liga MX are logged when listed but kept out of the verdict cell (the study never tested them).

ROADMAP: none
