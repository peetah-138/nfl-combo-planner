# Autopilot: daily cadence for skip-only settings

**Section:** Full auto / Autopilot ("lessons")

Autopilot used to wait a full week after changing a setting before it could change that same setting again. Now a setting
that can only make full auto buy LESS may take its next step after one day, as long as its last step has been judged.

**Which settings.** `AP_DAILY` lists them: the bar (`bar`), Smart Buy's expected-value floor (`sbev`), the skip filters
(`skipfilter`), the closing-line win filter (`sbwin`) and buy timing (`timing`, only when it is live). Each of these can only
skip more bets when it tightens. `_ap_watch_secs(rec, last_step)` gives the watch window: one day (`FAL_FAST["tight_day"]`) for
a TIGHTENING of one of those settings, one week (`FAL["week"]`) for everything else.

**What stays weekly.** Every loosening, even of a skip-only setting. Every setting that can raise spending: stake, capuse,
open, share and game. The edge-decay and closing-line-only steps stay slow too, as before: a step that came from edge-decay evidence keeps the week-long watch even on a skip-only setting (`_ap_watch_secs` returns the week whenever the last step carries `decay`). Buy timing used to be left out of
the quick path completely; it now follows the same one-day rule when tightening, still under its cap on skipped buy windows.

**One consequence.** A skip-only step that turns out to lose is now judged, and put back, after a day instead of a week (a revert only restores the setting's previous value; `t_autopilot_sim` allows it).

**What did not change.** The shared evidence gate (`ap_gate`: enough bets, the 70/30 check, a low end above zero), small
steps, the outer bounds Pete set, tighten-only quick steps, Undo and holds, the freeze, brake priority, the combined cap on
skip filters, the partner-record rule, fail-closed behaviour and the log lines. A last step that is still unjudged still
blocks a new one until it has enough bets, or 14 days pass.

**Tests.** New `t_autopilot_daily_skip.py` (skip-only steps daily, spend-raising settings still weekly, loosening still
weekly, hold, freeze and Undo respected, gate still required). `t_followups_792_793.py` now expects a second timing step after
a day, not a week.

The revert log line now says "since the step" (true for a day or a week). `t_autopilot_sim` exempts only the quick revert of a tightening, never of a loosening. `t_autopilot_daily_skip.py` also checks that a decay step is still watched after a day and judged after a week.

ROADMAP: the "Daily cadence" item is removed (done) and a backlog item is added: bar and sbev have no exploration floor, so full auto could keep tightening them daily. (This PR edits ROADMAP.md at the coordinator's request.)
