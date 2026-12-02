# Full auto card: "What I learned this week" note (display only)

**Section:** Full auto (Settings > Money), next to the per-setting "What it learned this week" fold and the log notes.

A calm, plain-English note on the Full auto card. One line for every autopilot settings step and every Smart Sell step in the last
7 days (newest first, at most 8): what changed, from and to, why in plain words, and how the bets that change touched have done
since (the gate's own per-bet numbers, `_fal_ds`, or "Too early to tell" under the minimum sample). A "Testing next" list names a
setting that has a clear lesson but no step this week and so waits for its turn (one small step a week, inside Pete's limits).
With no changes it reads "No changes this week: there is not enough evidence yet." (or just "No changes this week." when a
lesson is waiting). Combos are named by their legs, never "Combo N"; no account balances, only the profit of the bets a change touched.

- Engine: `fal_learned_week(L, kst, now)` (beside `fal_learned_notes`), built only from the saved change log, the Smart Sell step
  history and the last-look status, reusing `_fal_entry_note` and `_sell_since_note`. `fal_view` returns it as `learned_week`
  (also empty-safe in its fallback). It writes nothing, never raises, and no decision reads it: no gate, step, limit, cap, Pause
  or rule 8 path changed.
- Page: `faLearnedNote` in `watcher/spa/fullauto.js`, existing classes and tokens only, no animation (so reduced motion is the
  same), wraps at 390px.
- Tests: `t_learned_week.py` (the line builder, damaged state, capped, idle, testing next, no "Combo N"),
  `test_fa_learned_week_ui.py` (390px, dark and light, reduced motion, busy/idle/absent).

ROADMAP: none.
