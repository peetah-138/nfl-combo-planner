# `_one_per_combo`: nothing to deduplicate in code, and the roadmap item is a behavior change

Finding (no product change in this PR):

- `_one_per_combo` (nfl_combo_planner.py) is defined once and called once: the "bar" branch of `_edge_decay_check`.
  `_leg_set` builds the `leg` key once, in the "bar" loader. There is no copied gate logic to merge into a shared helper.
- The ROADMAP / CLAUDE.md item "Dedupe `_one_per_combo` in `ap_gate` / `ap_chal_rows` counts" means something else: make those two
  count one quote per combo. They count every quote today. `tests/suite/t_one_per_combo_pin.py` shows a combo quoted `min_n` times
  passes `ap_gate` now and would not once deduped. So that change moves when autopilot steps may fire; it is a money-path
  behavior change that needs its own measurement and Pete's go, and was NOT made.

This PR only adds the characterization test that pins both facts, so a later change is deliberate.
