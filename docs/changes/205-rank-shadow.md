# 205: rank shadow (#172), record-only

The suspicion: combos are chosen on Kalshi's price against the books' prices (`value_combos` ranks by pct = prod(fair/p) x maker ratio,
`core_combos` cuts by `combo_cutoff`, `choose_panel` is greedy by expected dollars), not on how likely they are to PROFIT. The combo fee and the
book spread are not in the ranking, and there is no combo-level calibration by bet type, leg count or odds bucket. This PR measures it. It
changes nothing live.

## What it records
- `rank_shadow` table (history DB): one row per straight and combo candidate per ~10 minutes (`RS["gap"]`): day, game, candidate id, kind,
  leg count, league (mix), odds bucket (`rs_bucket`: <3x, 3-6x, 6-12x, 12-25x, 25x+), `price_edge_rank` (today's order, by pct) and
  `cal_ev_rank` (by calibrated EV) within that pass, `chance_books` (product of the legs' un-calibrated `fair_book`), `chance_cal`,
  `chance_model` (the panel's own calibrated chance), `own_n`, pct, pay multiple, `ev_per_dollar_cal` = chance_cal x M - 1 - fee,
  `fee_in` = FEE_RATE x (1 - 1/M) (the combo taker fee is UNVERIFIED: the single-order formula at the pay multiple), `spread_est` (1 - prod(bid/ask),
  empty when a bid is unknown, never invented), the leg tickers, and after settlement `bought`, `hit` (1/0, -1 void), `net_per_dollar`.
- `own_hit_rate(kind, n_legs, odds_bucket, league, prior=)`: our own settled hit rate shrunk toward the books' chance:
  (hits + 20 x prior) / (games + 20). Counts are one vote per GAME (a game's bets are averaged), from `bets`, `closes` and `sb_paper`. Fewer than
  5 games or an unknown cell = the books' chance, never zero (clipped to 0.1%..99.9%); no prior and no data = unknown (None).
- `rank_shadow(code, cands, games)` is called from `panel_collect` right after the `core_combos` loop, in its own try/except. Write-only into an
  in-memory buffer (`RS_BUF`): no database, no network, nothing sleeps under `odds.lock`; it builds new dicts and never touches a candidate or a
  leg. `own_hit_rate` reads only the cache (`RS_OWN`) that the follow-up pass refreshes. Slate and two-week NFL combos are appended later in
  `panel_collect` and are not recorded.
- Written and scored by the copy that queued the rows: `sale_outcomes` (odds copy H) calls `rs_tick` (flush, cache refresh, settlement from
  Kalshi's public results: any losing leg settles a combo as lost at once, all yes is a hit, void stays void, `bought` = a bet/position on the same
  legs opened within 36 hours); `shadow_flush` (E/A) calls `rs_flush`. Caps: buffer 400 rows, table 60000 rows / 90 days.
- Kill switch: `CFG["rank_shadow"]` (default on); registered in `FAL_NOT_WIRED` as measurement only.
- `rank_gate_rows(rows)`: pure, for a later go-live (known calibrated chance, at least 5 own games, EV minus spread above 2 cents). Nothing calls it.

## Scoring: `tools/rank_shadow_report.py`
Read-only (`mode=ro`), counts, cents per $1 and percent only, no dollar figures. Per price-edge decile, per calibrated-EV decile and per odds
bucket: rows, hit rate vs the books' chance and the calibrated chance, realized net after fee vs predicted. Then the head-to-head: the top 30% by
price edge vs the top 30% by calibrated EV (do the sets differ, which earned more) and a day-clustered bootstrap verdict on the oldest 70% and
newest 30%: PROVE needs at least 2 standard errors ahead in both parts, KILL needs 2 behind in the newest; everything else, or fewer than 10 days
in a part, is INCONCLUSIVE. Ends with `RESULT rank_shadow_verdict ...`.

## Tests
`tests/suite/t_rank_shadow.py` (live candidates and the chooser's picks and stakes byte-identical with the switch on, off and broken; failure
swallowed; caps; once per 10 minutes; fallbacks; settlement; nothing reads the table; the gate is not wired; mutants) and
`tests/suite/t_rank_shadow_report.py` (verdict logic, no dollars, read-only open, mutants).
