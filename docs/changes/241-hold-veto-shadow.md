# Hold-veto, Stage 1: record only (measure first)

**Section:** Selling (next to `chooser_shadow` and `slate_manage_shadow`)

Record and report only; nothing reads it live and no sale changes. Today the rules' smart sell and loss cut go out even when the chooser's own
numbers say holding is worth more ("HOLD never vetoes the rules' own smart sell"; the loss-cut veto #924 is a narrower, separate rule). This
PR only counts what a hold-veto WOULD have done, so a later PR (Stage 2) can decide on evidence. Stage 2 (actually vetoing) is a separate PR.

- **What is recorded (`hold_veto_shadow`)**: when a rule sale (smart sell, checkpoint, or loss cut) has gone out and the chooser's ev for HOLD
  beats the sale's ev (sell, or cut when the bid was under cost) by MORE than `CHOOSER["edge_c"]` (5c), one row: league, kind, the rule that
  fired, the chooser's ev per action in cents, the margin, `would_veto = 1`. Take profit, lock in, plan, full-slate and the chooser's own
  sales, any sale whose `why` is not smart / checkpoint / cut loss (a `purpose` of "cut a loss" alone never counts), hedges, acted rows and unknown values are never recorded.
- **Where it hooks**: `chooser_did_note` (already called AFTER the sale, memory only apart from `hold_veto_on()`, which re-reads the shared settings JSON once on that post-sale thread) hands its row to `hold_veto_note`, which appends to a
  memory buffer under its own lock. `chooser_flush` writes it (`hold_veto_flush`, own try/except, `_add_column` migration), `chooser_tick`
  settles it and prints the hourly line. The sell path is untouched.
- **Settling (`hold_veto_resolve`)**: joins the `chooser_shadow` row it copied (same ticker, ts and rules_did) once that row is scored; no
  market request. `gain_c = held_c - sold_c` in cents per contract of payout, net of fees (held = the settled result, sold = what the sale
  really netted). An unknown value leaves gain empty, never 0; a row that never matches is given up (scored 0) after the chooser's follow-up window.
- **Gate (`hold_veto_gate_rows`)**: the shared `chooser_gate_rows` unchanged, per league, at the strict bar: 30+ episodes, t >= 3
  (`KNOB_EVIDENCE_STRICT["se"]`), 3+ days, bootstrap low end above 0, the fixed by-bet and by-game-day holdouts, in-play sales only, full-slate
  and frozen tickets skipped (no skip set = COLLECTING). Hourly console line `hold_veto_gate: ...` (counts and cents only).
- **Pooling**: smart sell and loss cut are pooled per league in the verdict (the report also prints per-rule lines, exploratory only). Stage 2 will want a per-rule verdict before any veto.
- **Switch**: Settings key `hold_veto` (strict shared flag, default on, also needs `chooser_shadow`). It only affects recording. Registered in
  the CFG defaults, `SHARED_KEYS`, `WATCHER_SYNCED` and the watcher's two key lists. No settings-page toggle (same as `slate_manage`).
- **Report**: `tools/hold_veto_report.py` (read-only) prints counts, by-rule lines, and `RESULT hold_veto_counts`, `RESULT hold_veto_gain`,
  `RESULT hold_veto_verdict`.
- **Isolation**: the recorder swallows every error, makes no database or network call, no sleep, and no lock of the sale path. A source scan
  checks no sell, cut, hedge, buy or sizing function names the table or the recorder, and that the block has no network, sleep or sale lock.

**Tests:** `tests/suite/t_hold_veto_shadow.py` (recorder, isolation, table, scoring, gate, console line, report, source scans, mutants).
