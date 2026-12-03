# Release 160 learning nits (post-review cleanup)

Only stricter or clearer. No new automatic money movement; Pause, the caps, rule 8 and the Pi are untouched.

**Autopilot learners** (`nfl_combo_planner.py`)
- **Combined cap (1).** The CLV veto and the buy-timing skip each had their own cap, so together they could shut all four
  pre-game buy windows. `learner_window_cap` now keeps at least one pre-game window open: the timing skip's windows come first,
  and the CLV veto's windows (worst first) are dropped when they would close the last one. The veto logs when it backs off.
  `timing_skip_share` (and the daily "turned away too much" alert) now count CLV skips as well as timing skips; the alert reads
  "the timing filter and the closing-price check have turned away ...".
- **Fading-edge tighten and the paper check (2).** A thin or empty paper record no longer holds a fading-edge tighten back for
  ever. A decay tighten (it can only skip more bets) skips the challenger confirm when its own evidence passes, and the log says
  "The paper check was not asked". Loosening steps still need the paper check. When any step is held for thin paper data the log
  now says so ("held for thin data, not turned down").
- **Paper-confirm wording (3).** "The paper check agreed" is now "The paper check backed it ... a re-check of the same recent
  bets, so on a setting's first pass it is not independent proof."
- **Undo (4).** A saved Infinity or NaN hold no longer makes `ap_undo` raise (`round(inf)`); it is ignored, and a saved hold is
  capped at the longest one autopilot sets (28 days). The text says "2 weeks" normally and the real number of weeks when a longer
  (28-day) hold is kept.
- **Switch wording (6).** The off text for the paper double-check, win-chance bar, closing-price veto and fading-edge tightening
  (`AP_SWITCHES`, and the confirm in `fullauto.js`) says plainly that turning it off makes full auto less cautious, and that the
  bankroll, daily cap, loss limit and Pause do not change.

**Cheer memory (7).** `watcher/spa/cheer.js` no longer stores today's or this week's profit (`dpl`/`wpl`) in `cw_cheer`; only
which cheers have fired. A first look, or one after more than 36 hours away, marks the steps already reached as fired without
celebrating; each step still fires once, and a reload does not replay it. Old `dpl`/`wpl` keys are deleted on the next look.

**TODO, not done (5).** `_one_per_combo` dedupe in the `ap_gate` and `ap_chal_rows` counts: skipped. It changes the gate's
evidence counts and so when a step may fire, which is not a small safe change. Do it as its own measured change.

ROADMAP: none. (The California Delete Act line the task named is not in this repo's `ROADMAP.md`; it belongs to another project.)

Tests: `t_r160_learning_nits.py` (new); updated `t_edge_decay`, `t_clv_veto`, `t_ap_chal_confirm`, `t_autopilot_sbwin`,
`t_motion_polish4`, `test_cheer_ui`.
