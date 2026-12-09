# Chooser Settings text says why it is not acting yet (#243)

**Section:** Selling (the per-combo action chooser, next to `chooser_live_view` and `chooser_cuthedge_view`)

Display only. The prod console showed `nba SELL COLLECTING 1/20`, `nhl SELL COLLECTING 1/20` and CUT COLLECTING. This PR checked whether the
gate undercounts and found it does not; it adds the plain-English reason to the Settings text.

- **Counting audit (no change).** `chooser_gate_rows` counts, per league and action, only scored in-play rows where the chooser said THAT
  action and the rules did something else, the FIRST such row per bet. Rows where the two agree have a gain of 0 by construction (nothing to
  compare) and would only pad n and shrink the spread, inflating t. Rows where the chooser said HOLD while the rules sold are evidence about
  HOLD, which is its own gate (`hold_veto_gate_rows`, #241), not about SELL. Later rows of one bet are near copies and would inflate t. So
  none of those is valid extra evidence for the SELL, CUT or HEDGE gate, and no bar was loosened: 20 settled, 3 days, train/holdout, fixed
  holdout by bet and by game day, t >= 2, bootstrap low end > 0, HEDGE 30 / t >= 3, 6h freshness are all untouched. The 1/20 is thin data:
  the chooser rarely says SELL or CUT in play against a rule that held.
- **New (`chooser_why_lines`, pure).** One sentence per league and action that has not passed, built from the gate's own counts:
  "Sell check for NBA: still collecting evidence (1 of 20 comparisons)." Enough comparisons but not through yet says it is waiting on the
  extra checks (separate days and a held-back test); a failed verdict says it was tested and stays off. A passed league gets no line. Counts
  only, no dollars, no balances.
- **Where.** Appended to `chooser_live_view` (SELL) and `chooser_cuthedge_view` (CUT, HEDGE). Existing wording is unchanged.
- **Test.** `t_chooser_why_not_yet.py`: the helper per state, three mutants, the view text, and that agreeing / other-action / repeat rows still
  do not count. No gate code changed, so the frozen #236 oracle comparison is not needed.
