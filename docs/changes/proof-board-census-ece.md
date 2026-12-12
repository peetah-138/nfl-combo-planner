# Proof board, knob census and ECE sheet: three measure-only tools (issues #1180, #1181, #1182)

**Section:** Research tools (nothing in the app changes)

Three read-only tools for the "how do we know it works" question. None of them touches an order, a size, a setting or the engine.

`tools/proof_board.py` runs each existing gate report (live entry, live win-chance stack, slate management, hold veto, chooser, early cut, refused offers, plus the no-gate reports for double-down, resting sells and singles vs combos) and prints one line per feature: PROVE, COLLECTING or KILL, with net cents per contract after the report's own costs and the range it prints. QUALIFIES and PASS read as PROVE. FAILS, FAIL and REFUTED read as KILL only when every gated cell says no. Everything else, including a report that has no gate or could not run, stays COLLECTING: the board never invents a PROVE. `--from-dir` reads saved report text instead of running the reports.

`tools/knob_census.py` reads the engine source (it never runs it) and lists the sell sinks, the functions that reach them, and the fixed bars inside, split into literal, fixed, default and plumbing. It also prints a recommended retirement order. `docs/design/fixed_bars.md` holds the snapshot and the reasoning.

`tools/ece_all.py` prints one expected-calibration-error line per probability model (line fairs, in-play fair, market fair, live win-chance sources, the chooser's win chance) on a frozen 30% holdout chosen by a hash of the id. A missing table says SKIPPED and a thin one says COLLECTING.

Counts, cents and percents only: no balance or account value is read or printed. Tests: `t_proof_board`, `t_knob_census`, `t_ece_all`.
