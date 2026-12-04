#### Kalshi vs Polymarket price shadow (record only; idea #2 of the other-venues note)

**Section:** Fair prices and data (a recorder beside `signal_shadow`/`broad_shadow`). Nothing here trades, sizes, ranks or gates.

Pete's question was whether Polymarket's price for the same game ever differs from Kalshi's by more than the fee, so a
later, separately approved step could use it. This only **collects the evidence**.

- **What it does.** `pm_shadow_loop` (watcher, a daemon thread started next to `accuracy_loop`) wakes every 5 minutes. For
  each shadow league it reads, under the odds lock, the Kalshi winner games the app already holds
  (`pm_shadow_plan`: pre-game, two-way, with a kickoff; one row per game, side A), then **off the lock** reads Polymarket's
  public market data for the league and writes a row per matched game into the new history table `pm_shadow`: `ts`,
  `league`, `event`, `ticker`, `team`, `kalshi` (that side's share of the two Kalshi prices), `poly` (Polymarket's mid for the
  same side), `sharp` (the books' chance, Pinnacle else the odds service, when the app already has it, else empty), `mins`
  (minutes to kickoff) and `result` (1/0 once Kalshi settles it, filled by `pm_shadow_resolve` from Kalshi's own results).
  Prices are fractions of 1. There are no account amounts and no dollar figures anywhere in the feature.
- **Public, read-only, no key.** It reuses `poly_games` (the reader the free lines use; gamma-api.polymarket.com, liquid
  two-way markets only, mid price). `poly_games` only gained optional `timeout` and `headers` arguments; called with neither
  (every existing caller) it sends exactly what it did before. The shadow sends one generic client name
  (`combo-planner-shadow/1.0 (read-only price research)`), nothing personal, no key, no login, no POST.
- **Strict limits (`PMS`).** Timeout 6 s per request; at least 10 s between two Polymarket reads (the loop waits 11 s after
  each league); one pass per 5 minutes; one table with a 120-day / 200,000-row bound.
- **Fail silent.** Every step swallows its errors (type name only is logged). An outage, a timeout, junk JSON or a missing
  history file writes no rows and affects no decision, order or page. A row is written only when Polymarket data was really read.
- **Kill switch.** `CFG["polymarket_shadow"]` (default ON, since it is record-only and read-only; a saved `false` turns the
  reads, the writes and the resolver off). It is read per league through `shared_flag` (the shared settings file, like
  `live_panel_on`), before the odds lock is taken, so a saved `false` stops every call without a reload. No new Settings screen.
- **Nothing decides from it.** No decision function, page, push or the watcher outside the loop mentions the table or its
  functions (`t_polymarket_shadow.py` scans the engine, watcher and web app files). Only `tools/polymarket_gap_report.py` reads
  it, and the resolver's own lookup.
- **Report.** `python3 tools/polymarket_gap_report.py [--db <history file>] [--fee-at-50 0.0174] [--kalshi-fee-at-50 0]`
  opens the history read-only and prints, overall and per league: rows and games, the average gap (and Kalshi minus
  Polymarket), the largest gap, how often the gap was **beyond the fee-adjusted threshold**, and, once results exist, the Brier
  score of Kalshi, Polymarket and the sharp line on the settled games (lower is better). The threshold is the documented
  Polymarket API taker fee, about 1.74 cents at a 50 cent price, scaled by `4 * fee_at_50 * p * (1 - p)` (the parameter);
  the Dec 31 2026 rebate promotion is **not assumed**. Kalshi's own fee can be added with `--kalshi-fee-at-50` (default 0).
- **Limits, honestly.** It records only games Polymarket lists and the app matches by team name (a game it cannot match is
  skipped, not guessed); one row per game per pass, side A only; the gap is a mid-to-mid comparison, not a fill price, so it
  says how big the difference is, not that it could be traded. Lock and fetch gating: the loop skips a league with no Polymarket tag (e.g. the AHL) and one whose kill switch is
  off before taking the odds lock. Only a league with a game starting within 4 hours (`odds.soonest`; the accuracy loop's own
  gate is 25 minutes, this one is wider) reads Kalshi, about once per 5-minute pass per such league. The odds lock is held only for
  in-memory steps (the cached snapshot, then `week_games` / `attach_fair` / the plan); the Kalshi series are read between them with
  no lock held (`fetch_series_raw` per series: it pages Kalshi and touches no shared state; the price recorders `fetch_series` adds are not run here), and the Polymarket read is also off the lock, so a real approved buy never waits on a
  Kalshi or Polymarket read from this recorder (`odds.get` is the same call every loop makes and can refresh the cached free lines once per its TTL) (it can still wait the few milliseconds of the in-memory steps).
  The resolver asks only about games over 4 hours past kickoff (newest first); one never settled 3 days after kickoff is marked
  with its own value, -1, which the report never counts as a win or a loss. The prune has its own index on `ts`. A game must
  match both team names. An old engine without the recorder is skipped.

Never touches: Pause, caps, rule 8, any buy, sell, sizing, panel, Smart Buy, the Pi, `~/combowatch`, keys or any
`combo_*.json`.

Tests: `t_polymarket_shadow.py` (exact row values, the request's timeout and client name, failures swallowed and an outage
writing nothing, the kill switch, the rate limit, the source scan that nothing decides from the table, the resolver, and the
report's exact average gap, fee-adjusted count and Brier scores on a synthetic table, read-only).

ROADMAP: none
