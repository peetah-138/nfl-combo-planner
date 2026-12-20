# Combo sanity cap report, measure only (ROADMAP "Combo sanity cap", #358/#361)

**Section:** Fair prices and data

New read-only report `tools/combo_suspect_report.py` (run with `--db ~/combowatch/combo_history.db --days 60`). From the `quotes` table it
puts every combo quote into a share-of-fair band (under 90%, 90-100, 100-110, 110-120, 120-130, 130% and over) and shows, per band: quotes,
distinct combos (the same combo is asked again and again, so read a band by its distinct count), how many settled, the hit rate against our model
chance and against the chance the quote implies, the return per unit staked as a ratio, and the shortfall in standard errors. For the 120%+ bands
it prints a verdict: CAP HELD (the over-fair quotes won less often than our model said by 2+ standard errors, so holding them back was right),
CAP NOT SUPPORTED (they won as often as the model said), or COLLECTING (under 30 settled quotes on 10 distinct combos). Quotes that allowed a leg
miss are left out. This is the data check the roadmap asked for before anyone tunes `COMBO_SUSPECT` (1.30).

Measure only: the tool opens the history file read-only, adds no recorder and no request, prints counts, ratios and percent (no dollar figures), and
nothing reads its output. `nfl_combo_planner.py` is untouched, so `COMBO_SUSPECT` and every buy, sale and size stay as they are; any change to the
cap stays a later, data-gated decision that needs its own money review.
Tests: `tests/suite/t_combo_suspect_report.py` (canned quotes with known answers, the verdicts, distinct counting, leg-miss and bad rows dropped,
read-only open, copied constant equals the engine's, mutants).

ROADMAP: none (the "Combo sanity cap" item in section 2 stays open until the verdict reads CAP HELD or CAP NOT SUPPORTED with real data).
