# Loss-cut cleanup (release 165 review nits)

**Section:** Selling / Smart Sell / loss cuts

Three small fixes, no money behavior change.

- **Help text.** The phone Settings help for `loss_cut_default` ("Cut losses early at a 12.5% win chance") no longer quotes a
  dollar gain; it says the past-data gain was small and possibly flat. A test now fails if that help text, or any `tgl(...)`
  help for the loss-cut switches, contains a dollar sign.
- **State report.** `tools/loss_cut_state_report.py` builds its read-only `file:` URI with `pathlib.Path.as_uri()`, so a
  database path with spaces, `?` or `#` opens the right file instead of a truncated one. Tested with such a path.
- **ROADMAP.** Added the shipped #926 controls (switch, Undo, Freeze, log line, push; develop via #930).
