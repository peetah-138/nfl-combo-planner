# 189: autopilot steps on evidence, not on the calendar

No version bump. Autopilot (full auto's self-adjusting settings) used to wait out a calendar between steps: one step a week per setting (a day for a tightening of a skip-only setting), 14 days before loosening bet size, cap share, open bets or a budget share, and at most two loosenings a week. Pete: "that is another hard limit for no reason." Those waits are gone. A setting now takes its next step when the evidence says so.

## In plain English (for Pete)

A setting can move again once two things are true:

1. **Enough brand-new results have come in since its last move.** Only bets that settled after the last step count. The bets that justified a step are never counted again, so one lucky stretch cannot push a setting twice.
2. **The same proof test as before passes on those new bets only.** The older 70% of them has to pick the step, the newest 30% has to agree, it has to make money after Kalshi's fees, a bootstrap check has to say the gain is real (lower bound above zero), and there has to be a minimum number of bets.

So a busy league can move a few days apart, and a quiet one waits as long as it takes to collect the bets, with no date. The card and the log now say "waiting for 12 more settled bets" instead of "waiting until Tuesday".

How many new bets a setting needs depends on what a wrong step would cost. A setting that can only make autopilot skip more bets needs 20. A setting that can make it spend more (per-game limit, open bets, a budget share, bet size, cap use) needs more, because a wrong step there costs real money.

## What did not change

- Tightening is never held back (the only pause is the same one after a step is made: let it show a few results first).
- Loosening still needs the brake to be not cautious.
- Bet size and cap share still need the quiet and profitable period (`_ap_quiet`, `_ap_risk`).
- Bounds and one step size are the same. Undo, Freeze and the master switch work as before (Undo holds the setting 14 days).
- Unreadable saved state fails closed: nothing loosens.
- Pete's outer limits (bankroll, daily cap, loss limit, streak count, max open bets, Pause) are never written.
- The #265 exit-knob policy lock (`_lg265_loosen_ok`) is untouched, and so is the weekly exit-knob stepper (`knob_tune`).
- The Drift view and the autopilot log wording are the same, apart from the waiting line.

## New safety valve

`AP_DAY_MAX = 6` (a constant in `nfl_combo_planner.py`): at most 6 steps in any rolling 24 hours across all settings. It replaces the old "two loosenings a week". It holds back only a loosening (and the plan is re-checked at the write, so two quick runs cannot slip past). A tightening or a put-back is never held back by it, but it still counts toward the 6. The steps are stamped in `lessons["stepslog"]` (two days kept, at most 200). If the stamps or the per-setting times cannot be read, nothing loosens.

## The new-bet thresholds (`ap_pace_n`)

These are the new settled bets a setting needs before a LOOSENING (and before judging a tightening it made). A tightening needs only the gate's own 20.

| Setting | Old rule | New rule: new settled bets needed after its last step |
|---|---|---|
| bar (per league), Smart Buy level (sbev), skip filter, sbwin | 1 week (1 day for a tightening); loosening 1 week | 20 |
| timing (buy windows) | 1 week (1 day for a tightening) | 20 |
| Let it ride (ride) | 1 week | 20 |
| game limit (per-game share) | 1 week; loosening 14 days | 20 |
| open bets limit | 1 week; loosening 14 days, 2x sample | 25 |
| budget share (league / bet type) | 1 week; loosening 14 days, 2x sample | 40 |
| bet size (stake), cap use (capuse) | 1 week; loosening 14 days, 2x sample | 40 |

Why these numbers (nothing new was invented, they come from constants already in the code):

- **20 is the floor.** The shared gate (`KNOB_EVIDENCE["new"]`) cannot pass with fewer than 20 bets after the last step: it needs about 10 on the older 70% to pick the step and a few on the newest 30% to agree. A lower number would only make autopilot look and say "not enough".
- **Spending settings use their own minimum sample** (`EXPO["dollar_n"]` 20, `FAL_OPEN["min_n"]` 25, `FAL_SHARE["min_n"]` 40, `FAL_RISK["min_n"]` 40) when that is more than 20. `ap_pace_n(rec)` is `max(20, that minimum)` for them, so the thresholds follow those constants if they are ever tuned.
- Settings that cannot raise spending (skip-only ones and Let it ride) sit at the floor: a wrong step only skips more or sells a little sooner.

## Behaviour changes for the money-gate reviewer

- **Pace applies to loosening only.** A tightening is never paced: it still needs the gate's own 20 new bets (or the CLV early path, or the edge-decay rule with its own 14-day cooldown), but not the larger 25/40 of a spending setting. So a bet-size / cap-share / open / budget-share tightening can come on 20 fresh bets while its loosening needs 25 or 40.
- **Judging a step (the watch).** A step used to be watched for a week (a day for a skip-only tightening) before it could be judged. Now a LOOSENING step is judged after 3 new settled bets (`KNOB_HOLD_MIN`, the same minimum the judge always needed), because putting it back only tightens. A TIGHTENING step is judged only after `ap_pace_n(rec)` new bets, because putting it back is a loosening, and that now needs the same evidence as any loosening. Tightenings of bet size, cap use and buy timing are marked judged and never put back (unchanged). The 14-day `judge_max` "too thin to show it helped" put-back stays on the calendar. A put-back still obeys the brake (a put-back that loosens is blocked while cautious, at the look and at the write); it is not stopped by the 24h valve and counts toward it.
- **Loosening still needs twice the sample** (`loose_mult` 2 on the setting's own minimum, `_fal_slow`) for open bets, budget share, bet size and cap use, on top of the new-bet pace. Only the 14-day wait (`loose_wait`) was replaced. So the "new rule" column above is the pace, in addition to that.
- Partner settings that must not move together (bar, share, stake, cap use) wait until the other has collected its own new bets, instead of a week.

## Other behaviour
- Drift-since-start still works: it reads the saved start numbers, not the calendar.

## Left on a calendar on purpose (not a pacing rule)

The 28-day ease-back of a stale borrowed bar (`FAL["stale"]`), the 14-day thin-league revert (`FAL["judge_max"]`), the edge-decay cooldown (`EDGE_DECAY["cool"]`), the Undo hold (`AP_HOLD`, 14 days), the weekly exit-knob stepper (`knob_tune`), and the weekly sale-bar, loss-cut and line-edge steppers. The Settings text in `watcher/spa/knobs.js` ("Waits its turn: one step a week per league") describes the exit-knob stepper and is unchanged.

Tests: `t_autopilot_evidence_pacing.py` (new), and the autopilot tests that encoded the old calendar were updated (`t_autopilot_fast`, `t_auto_ride`, `t_autopilot_explore_floor*`, `t_autopilot_loosen_pin`, `t_autopilot_sbwin`, `t_autopilot_stake`, `t_autopilot_share`, `t_autopilot_sim`, `t_followups_792_793`, `t_one_per_combo_pin`; `t_autopilot_daily_skip` removed, its idea is now the pacing test).


## Money-review fixes (second pass)

- Pace gates LOOSENING only; a tightening is never paced.
- A loosening is never marked "kept" early. The early put-back (3 or more changed bets, net negative) stays, because it tightens. "Kept" needs `ap_pace_n` fresh bets after the step (the judge_max age limit still applies). If the soft brake fired after a risky-setting loosening, it is put back at once (why "brake"), because a watched setting otherwise blocks even the brake's tightening.
- Only one loosening at a time: a loosening waits while another setting's last step is an unjudged loosening. At most one loosening per plan, and at most `AP_LOOSE_DAY_MAX` (2) in a rolling 24 hours, counted separately from `AP_DAY_MAX`. Tightenings are exempt. Put-backs that loosen go through the 24-hour valve too.
- Fail closed: a moved setting with no readable last-step time (`_ap_since_ok`) never loosens, a damaged `since` is not replaced with an empty one for a loosening, and a plan action with no `pace` snapshot is refused at the write unless it tightens.
- After a loosening was put back for losing, that setting waits twice the pace before it loosens again (`_ap_pace_need`).
- Status wording no longer says "one step a week"; it says a step needs enough new settled bets.
