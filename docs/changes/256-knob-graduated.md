# Graduated knobs (PR 6 of the graduated plan)

**Section:** full-auto autopilot, the four per-bet bars

The autopilot's per-bet bars used to move only when the strict evidence gate cleared (older 70% picks the step, newest 30% must agree, bootstrap low end above zero). Until then every bet was judged at the saved value. They now also use the graduated scheme the chooser already uses: a live share of bets that starts small, rises on evidence, is capped, and falls back to the old rule when anything is missing.

## Which knobs, how far

Tightening only, one step, on a share of bets. Each is a skip-only filter that already existed; nothing is added, enlarged or loosened.

| Knob | Saved-value range (step) | Graduated test |
|---|---|---|
| Combo bar (`bar`) | 0 to 5 points (0.5) | the next 0.5 points tighter |
| Smart Buy bar (`sbev`) | levels 0 to 4 (1) | one level tighter |
| Skip filter (`skipfilter`) | levels 0 to 4 (1) | one level tighter |
| Hold win-chance bar (`sbwin`) | levels 0 to 4 (1), only when that bar is on | one level tighter |

- **Share:** nothing below 4 look days, 6 changed bets and 55% chance the step helps. Then 5% rising to a 25% cap with the evidence. Halved when the newest 30% of days lost. Under 2% reads as 0.
- **Evidence:** a normal-normal posterior on return per stake per day, pooled with the same bar in the other leagues (prior mean shrunk by 10 days), over the bets the step would change.
- **Budget:** at most 12 bets per setting and 40 in total per week decided differently (a count, no dollars). A bet is counted once. The week's count comes from the saved act rows, and a look always runs before the first buy pass after a restart, so a restart cannot reset the budget.
- **Membership:** a stable hash of the bet id, nested as the share rises, so a bet's answer does not flip from pass to pass.
- **Fail closed:** any doubt (stale entry over 12 hours, saved value moved, frozen, held for the 2 weeks after Pete's undo or the 28 days after an evidence revert, step still being watched, unreadable evidence or budget, an error) means the old rule decides. A look that fails clears the saved shares at once.

## What does not change

- The strict gate, the saved values and the weekly steps. A full step or revert drops that key's graduated entry.
- Pete's limits (bankroll, daily cap, loss limit, streak limit, max open bets, Pause, master switch), undo and freeze, the fresh-score, in-play and two-sided-book floors.
- The global records (game, open, share, stake, capuse, pbudget, ride, timing, excl) and `knob_tune` (the exit-knob stepper) are out of scope.
- No new automatic money movement. Previews do not use budget.

## Kill switch and records

- `knob_grad` in the full-auto file; only an explicit False turns it off (Learning switches card, "Graduated tightening"). Off: shadow rows keep being written with live 0.
- Tables `knob_grad` (one row per day, setting and key: counts, probabilities, share) and `knob_grad_act` (one row per bet decided differently). Pruned at 60 days and 20,000 rows.
- `tools/knob_graduated_report.py --db` reads them read-only; counts and percents only.
- Tests: `t_knob_graduated.py` (pure maths, look, real plan to apply to filter path, budget, switch, scope scans, three mutants); `t_learning_switches.py` updated for the fifth switch.
