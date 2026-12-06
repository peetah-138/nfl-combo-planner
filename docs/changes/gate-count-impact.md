# Gate count impact report (shadow only, no live behavior)

**Section:** Research tools (offline, read-only)

PR #935 found that `ap_gate` and `ap_chal_rows` count EVERY quote of a combo toward the minimum sample, the evidence checks and the
bootstrap (see `docs/changes/one-per-combo-dedupe.md`). Kalshi quotes one combo many times, so the evidence gate may look more
certain than independent evidence supports. `tools/gate_count_impact_report.py` measures how much that matters, so the choice to
dedupe is made on numbers. It changes nothing: `ap_gate`, `ap_chal_rows` and every setting behave exactly as before.

- **How.** Opens a private read-only copy of `combo_history.db` (source via `Path.as_uri()` + `mode=ro`, paths with spaces are fine),
  makes no Kalshi call, places no order. It imports a throwaway copy of the engine file only to call the engine's OWN `_fal_load`,
  `_fal_moves` and `ap_gate` (nothing re-implemented, so the verdicts are the real ones), then drops it. Nothing is written back.
- **What it compares.** For every registered autopilot setting and key the gate judges (the tighter and looser neighbour of its start
  value): (a) the verdict as today, every quote counts, and (b) the verdict with one quote per combo (the engine's `_one_per_combo`,
  earliest quote of each leg set).
- **What it prints.** Per gate check: rows counted, changed bets, mean edge (cents per changed bet), bootstrap low end (cents), gain
  share (percent), PASS or HOLD, both ways, plus whether the verdict or the row count differs. A summary counts how many PASS today
  and HOLD when deduped (and the reverse). Cents, percent and counts only: no ticker, game or dollar balance.
- **Scope.** Only the combo bar (`bar`, from `league_shadow_q` joined to `quotes`) carries a leg set, so it is the only setting whose
  count can move. Other settings are listed as unchanged by construction. Settings are judged from their start values (today's
  behaviour); a saved autopilot position is not read.
- **Missing data.** A table or setting it cannot read is named under `settings_not_readable` and skipped; with nothing readable the
  result line is `NO DATA`. A missing history file or engine file exits 2 with one plain line.
- **Run.** `python3 tools/gate_count_impact_report.py --db <copy of combo_history.db> [--now EPOCH] [--out FILE]` (needs the engine's
  own Python modules, e.g. `requests`).
- **Decision, not made here.** If the report shows PASS-to-HOLD differences, deduping the gate is a money-path behavior change that needs
  Pete's go. This PR only measures.
- **Tests.** `tests/suite/t_gate_count_impact_report.py` (engine group): no difference, a PASS that flips to HOLD when deduped, same
  verdict with fewer rows, degraded / empty / missing file and engine, a path with spaces, byte-identical file, no ticker or dollars,
  and a check that `ap_gate` does not call `_one_per_combo`.
