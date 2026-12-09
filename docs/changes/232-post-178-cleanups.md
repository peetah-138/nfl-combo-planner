# Post-178 cleanups (issue #232)

**Section:** "Live page", "Full auto"

Small cleanup after release 178. Wording and one housekeeping change only; no order, price, cap or switch is touched.

- `smartCheckLine` (`watcher/spa/live.js`): the cut/hedge line now ends "but per-game cut and hedge decisions are turned off", matching the
  Settings switch name (`chooser_cuthedge`, "Per-game cut and hedge decisions"). Display only. `test_card_verdict_line.py` updated.
- `FAL_NOT_WIRED` (`nfl_combo_planner.py`): the slate allocation practice run reason is plain English (no `slate_feed` key, no "slate gate
  says QUALIFIES"). Text only.
- `chooser_ask_gate`: now saves the account-wide ask list with entries older than an hour dropped, exactly as the old gate does. It never
  touches the combo's old-rule list (`by[t]`, `low[t]`). No decision changes; the list just stops carrying expired entries until the next ask.
- Known, unchanged: nominated asks are counted in the account-wide hourly total and in their own per-combo list (`ch_asks`), not in the old
  rules' per-combo list, so one combo can see up to 15 nominated plus 20 old-rule asks an hour. Left as designed.
