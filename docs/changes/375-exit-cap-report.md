# #375 capped profit line: paper report (measure only)

`tools/exit_cap_report.py` is a read-only report over the history file (run it on a copy). It joins the existing
`exit_cap_shadow` rows (recorder shipped earlier, default off) to the `ledger` table and, for each bet, finds the first time the
capped line would have sold while today's rule held. It compares that paper sale with what the bet really returned (settled or
really sold), as money back per unit of cost, by league and by how the bet ended. Counts and ratios only; no amounts.

- No engine function changed. No recorder added: it needs only the rows `exit_cap_shadow` already writes.
- Nothing in the engine reads the new report or the shadow table for a decision; the report opens the file read-only.
- Paper sales assume a fill at the recorded bid after fees (best case). Bets still open are not scored.
- `tests/suite/t_exit_cap_report.py` covers exact counts on a fixture, an untouched file, missing file/table, and that the engine
  never selects from the shadow table.
