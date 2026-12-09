# Clean-ups 2 after release 180

**Section:** the per-game chooser's trial budget, the H4 live_q_stack shadow columns and report

Small, behaviour-preserving fixes from review. No decision, gate or threshold changes, and no version bump.

- **Trial budget count under the lock.** `chooser_grad_budget_ok` read the saved act count and the unsaved approvals outside `GRAD_LOCK`, so a refresh landing
  between the two reads could pair an old count with already-flushed approvals. A new helper, `chooser_grad_count`, returns both together under the lock.
- **Failed read fails closed.** `chooser_grad_refresh` read the week's rows with `store_rows`, which returns an empty list on a failed read, so a database hiccup
  published zero spend and zero acts and opened the budget. It now uses `store_rows_strict`; on a read error the refresh keeps the previous spend, act count
  and limit (the slice is still switched off for that pass, as before) and the next good read recovers.
- **H4 spread by family.** EuroLeague is in the basketball family. The shadow hook returns nothing for the `other` family (soccer, tennis, UFC) instead of
  using a spread of 1.0 that was never fitted.
- **Failed shadow-column add is told once.** `_lqs_add_columns` adds quietly; it now prints one console note per pass when an add fails.
- **Report join.** `tools/live_q_stack_report.py` opens its files with `Path.as_uri()` plus `?mode=ro`, joins a market to its game by the event's two team codes
  read exactly (engine event reader and aliases) instead of a substring test, and `events_not_joined` now counts events with no market that found a game.
- **Guard.** `t_review_followups_176.py` also checks that `_lqs_add_columns` adds every column through `_add_column`.
- **Tests.** `t_post180_cleanups.py` (count helper, failed read keeps totals), `t_live_q_stack.py` (families, hook for the other family, one note, flush after a failed add lands
  the old insert, exact join, the vacuous flush check replaced), `t_review_followups_176.py`.
