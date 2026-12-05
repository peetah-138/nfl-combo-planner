# State-aware loss cut: a tighten-only veto beside the learned cut (stricter only)

**Section:** Smart Sell / Loss cuts (money paths)

The learned loss cut fires on Kalshi's chance alone. This adds a veto that also looks at the score margin, the time left and the
model's chance of a comeback. It can only HOLD a cut that the existing guards already cleared. It never sells, never adds an
order, a quote accept or a dollar path, and leaves the 97% retry rules and the clock retry untouched.

- **The veto** (`lcs_review`, `lcs_judge`, `lcs_collect`). Runs only when every existing guard passed. Each leg that is in trouble
  (under `SL_UNDER`) needs a game-winner leg, a fresh live score, a model for the sport and a pregame chance. The cut is held only if
  EVERY trouble leg is realistic: the model's chance is at least Kalshi's plus `LCS["edge"]` (0.08), or the comeback table's
  recovery rate (used only at n >= 15) is at least `LCS["cb_rate"]` (0.5). Missing or stale data, an unknown league, a spread or
  total leg, a "game not under way" leg or ANY exception means no veto (fail open to today's behaviour). Hooked in
  `auto_sell_now` (combos, so the clock retry reads the same `cut_ready`) and in `smart_sell_singles`.
- **Phase 1 shadow log** (`loss_cut_state` table, record-only). One row per cut candidate (fired or guard-held): league, Kalshi q,
  model q, ESPN wp, comeback rate, margin, minutes and fraction left, period, possession, guard result, would_veto, whether it
  acted, ticker. No dollar column. Rows are buffered in memory (`_lcs_note`, capped) so the sell path never touches the database,
  written by `lcs_flush` from `sale_outcomes`, once per bet and reason per 6 hours. Outcomes are backfilled by `lcs_resolve` from
  the same market results the sale log uses; pruned by age and a row cap.
- **Kill switch:** `shared_flag("loss_cut_state")` (default on). Off: no veto, no rows.
- **Acts per league only after evidence** (`lcs_acts`, `lcs_tick`, state file `combo_losscut_state.json`). Until a league earns it the
  veto only logs would_veto. A league is switched on when at least `LCS["min_n"]` (20) finished would-veto games exist, the dollar-free
  replay (how the bet ended minus the chance it had at the cut, holding vs cutting) clears `knob_evidence`, its seeded bootstrap low
  end is above 0, no freeze or undo hold applies, one step per week, and the shared brake is not cautious. It is put back off when
  the held cuts since the step net below zero (`KNOB_HOLD_MIN` of them). The brake makes it cautious (never switches the log off).
  `lcs_undo` and `lcs_freeze` exist. The Pi (`ROLE_BACKUP`) never acts. A damaged state file means no veto.
- **Plain-English line**, only on an actual veto: "Loss cut held back: model still gives X% comeback" (decision log note and
  the existing held-cut count under the reason "comeback still realistic").
- **Report:** `tools/loss_cut_state_report.py --db ~/combowatch/combo_history.db` (read-only; calibration of Kalshi vs model vs
  ESPN in the q <= 15% band with half the game gone; the would-veto set vs holding with counts, shares and a bootstrap low end; no
  dollars).

Deviations from the brief, on purpose:

- The evidence gate is the sale-bar style (own state file, `knob_evidence` + `_guard_bootstrap`, ticked from `knob_pass`), not an
  `AP_REG` entry.
- The experimental smart-sell-more path "B" (`more_eval`, key `cutB:`) is NOT hooked. It is its own capped, braked experiment for
  leagues without a cut-off of their own, so its loss cuts still fire without the veto. Hooking it would also be tighten-only; it is
  deferred.
- `t_learnedguards.py` (the "manual Sell never reads the learned guards" check) gets `lcs_collect` in its allowed list: it is
  reached only from `lcs_review`, which only `auto_sell_now` and `smart_sell_singles` call.

Tests: `t_loss_cut_state.py`. Mutation checks on my own tests: dropping `would` from the block, dropping `guard_ok`, dropping the
gate, flipping `m >= q + edge`, flipping the comeback comparison, treating missing model data as a veto, making a veto set
`cut_ready` True, and removing the `lcs_review` try/except were all caught at once. Removing the hook's try/except in
`auto_sell_now` was NOT caught at first; a test where `lcs_review` raises inside the sell loop was added and now catches it.
