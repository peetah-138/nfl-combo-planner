# queue-batch-r6

No-money cleanup from backlog queue 5. No trading code changed.

- `tools/timing_report.py --prod` now asks for up to 1000 rows (`--limit N`, was the 200-row default) and drops only real
  `{"error": ...}` lines instead of any line containing the word "error" (#651 part i).
- `t_timing_log` is tighter: it fails if the buy-path functions it guards are renamed, and checks that `timing_log_pass`
  is called from one place only (#650 part f).
- #650 part g (a stop-loss step UP test) already exists in `t_autopilot_633b`; noted on the issue.
- Skipped: #648, #647, #649 (money paths), #64 and #148 (large screen work in settings.js/build.js, areas under visual polish).
