# Learner evidence cleanup: one league key, realized profit on settled timing rows

**Section:** Autopilot / buy-timing evidence (record and report only)

- **One league key.** New `canon_league(x)` (engine, next to `league_key`) is the single league name for learning evidence: the
  lowercase code (`nba`, `ncaamb`, `epl`). It accepts a code in any case, a display tag (`NBA`, `CBB`, `Premier League`, `Euro`), a
  long name or a Kalshi ticker; blank is `None`; an unknown name comes back lowercased, never invented. Pure, no I/O.
- **Why.** `timing_log.league` was the panel item's display tag (`NBA`, `CBB`) while everything else (league shadow, knobs, lessons,
  ledger) already uses codes (`nba`, `ncaamb`), so one league showed up as two groups with thin evidence each.
- **Written at the source.** `timing_row` stores `canon_league(...)`. `tools/timing_report.py` carries a copy of the same map
  (it cannot import the engine) and groups old rows through it, so old `NBA`/`CBB` rows and new `nba`/`ncaamb` rows are one group in
  the report, including the panel-JSON fallback. `t_learner_evidence` keeps the two copies equal for every code, short and long name.
- **Realized profit.** `timing_log_pass` fills a settled (won/lost) real bet's blank `pl_real` from Kalshi's ledger
  (`_panel_fill_pl`) in the timing row only. The panel body is not edited, paper bets are never filled, and a row with no matching
  ledger row stays blank (the report and `ap_timing_proposal` still fall back to held-to-the-end `pl`, never 0). Rows inside the
  write window refresh on the next pass because `pl_real` is one of the watched columns; older rows stay as they were (no migration).
- **Audit result.** The live gate (`ap_gate`, `AP_REG`, `_fal_load`), the league shadow, knob replay and lessons already key on codes
  from `league_key`, so they were not changed. `ap_timing_proposal` groups by hours bucket, not league.
- **No live change.** No buy, sell, size, cap, brake or threshold moved and nothing new moves money. The one numbers effect: the
  propose-only buy-timing sentence on the full-auto card may now read ledger profit instead of held-to-the-end profit for bets whose
  ledger row arrived late. It is a suggestion only; nothing reads it to decide.

Tests: `tests/suite/t_learner_evidence.py` (split names merge, blank profit fills, panel untouched, paper not filled, report parity,
league_key/combo_cutoff/proposal unchanged); `t_timing_log.py` updated for the code (`nba`).
