# Pooled evidence gate: one shared rule instead of per-league n=30 minimums

**Section:** Full auto (per-game chooser), Self-tuning, Combo cut-off, Board words

Pete's direction: no hard limits, small mistakes early are fine. A league used to have to collect 30 (or 20, or 40) results of its own before the money actions it tunes could act at all. `POOLG` and the helpers `pooled_on`, `pooled_weight`, `pooled_shrink`, `pooled_share_calc` and `pooled_need` replace that with one shared hierarchical gate (issue 1179).

How it works. A league's chance that an action beats the old rule is shrunk toward the all-leagues chance by w = n / (n + k) (k = 30, the old minimum). The evidence count is the league's own plus a borrowed part of the pool's. `chooser_grad_calc` (the existing graduated rule) turns that into a share: 10% from day one, up to 50% as the pooled chance and count grow, halved on clearly bad real fills. A chance under a half drags the share down toward a 5% floor as it falls (never zero, never a binary on/off), and the share is capped at 50%.

Where it applies:
- Per-game sell, cut and hedge slices (`chooser_grad_refresh` now also keeps the pooled shares in `CH_GRAD["frp"]`, read by `chooser_live_fraction`).
- Per-game double down: gets a graduated share for the first time (`dd_gate_src`; it had only the strict gate), and only in a league with at least 5 double-down episodes of its own (no day-one share from nothing, never the all-leagues fallback). A share-based double down is a trial: it is tagged `explore`, its stake is checked against and counted in the weekly exploration budget, and its row feeds the bad-fill halving. Still once per combo and at most 2 a day, and every buying check still runs.
- Limits on borrowing: a league whose own record is against the action (own chance under a half) is never lifted above what its own record alone would give; the 5% floor holds only while the evidence is not against the action (for double down: at least a half) and no halving applies, so refuted evidence and bad fills can go under it, and under 2% reads as 0. A thin league's cut-off level is never lower (looser) than its sport's.
- The combo cut-off (`_cut_level`): a thin league or everyone-record leans on its own level by n / (n + 30), never under the 95% start.
- Self-tuning minimum own results (`pooled_need`) for the replay and sale-bar judges: the old minimum lowered by the pool's size, never under 10 of the league's own (the evidence bar needs 10 changed bets anyway, and the bar itself is unchanged).
- Board words: a combo with few bets is read at a smaller z (ramped to full at 30 bets) instead of being skipped.

Deliberately NOT pooled: the strict gate (`chooser_gate_rows`) stays the only 100% rung; the hedge still waits for 10 real fills; loosening a loss guard (the stop-loss, feed and break knobs, the hedge knobs) still needs the league's own results (a borrowed value may only move stricter); the hedge-cap $150 ceiling and honest-hedge check. Every safety floor holds: fresh score, in play, two-sided book, cost floor, Pause, daily cap, Full auto's limits, the weekly exploration budget, and fail-closed on unreadable data.

Kill switch: `pooled_gate_off` (Settings, default False = on; True, junk or an unreadable settings file = the old fixed minimums run exactly as before, read at use time so turning it off is immediate). Registered in the CFG defaults, `SHARED_KEYS`, `WATCHER_SYNCED` (engine and `combo_watcher.py`), the phone screen and `settings.js`.

Tests: `t_pooled_gate.py` (kill switch and registration, shrinkage maths, share day-one, smooth growth, floor and cap, the wiring with the switch read at use time, the double-down share, the refresh, cut-off, tuner minimum, board words, and mutants: floor dropped, pooling dropped, kill switch ignored, cap, drag, own-results floor).

This changes money gating and needs an Opus review.

ROADMAP: none
