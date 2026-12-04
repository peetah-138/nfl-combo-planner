#### Autopilot exploration floor for the buy bar and Smart Buy level (skip only)

**Section:** Autopilot (the lessons stepper)

The combo bar and Smart Buy's level can only skip buys. A setting that already skips almost everything starves the data
that would show whether it is right. Now it may not tighten any further.

- **The limit.** `EXPLORE = {"recs": ("bar", "sbev"), "max_skip": 0.85, "min_n": 20}`. Per league and bet type, over the
  evidence window, `ap_starved` counts the share of settled candidates the setting skips. Over 85% (and at least 20
  candidates), that setting is "starved".
- **What a starved setting does.** `_fal_plan` drops its tightening candidates, the edge-decay and closing-line quick
  paths included. A one-step loosen toward the start value can still be proposed, but only through the same shared gate
  (`ap_gate`, the paper veto, hold, the weekly watch and one step a week) as any other loosening. Brake priority is kept:
  no loosening in a brake week. Every loosen is logged and undoable (Back to start).
- **Fail closed.** If the numbers cannot be read (a non-finite value, a mismatched count) `ap_starved` raises and that
  record takes no step this look.
- **On the card.** Once a day per setting the log says, for example, "The NBA combo bar already skips about 88% of its
  own buys, so autopilot won't raise it further and may ease it back toward the start. Nothing was changed." The same
  words ride on the setting's status note. They are shares, never money.
- **Skip only.** Nothing adds a buy, raises a stake, or touches sells, guards or hedges. Pause, caps and rule 8 untouched.

Tests: `t_autopilot_explore_floor.py` (the limit; the pure check; a setting under the limit still tightens; over it, no
tighten, the plain-English line, no dollar sign and the status note; a starved setting loosens one step and is undoable;
no loosening in a brake week, inside the week, frozen, or on unreadable data; nothing bought or sent).

ROADMAP: remove the item "bar and sbev have no exploration floor".
