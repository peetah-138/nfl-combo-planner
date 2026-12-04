#### Autopilot exploration floor for the buy bar and Smart Buy level (skip only)

**Section:** Autopilot (the lessons stepper)

The combo bar and Smart Buy's level can only skip buys. A setting that already skips almost everything starves the data
that would show whether it is right. Now it may not tighten any further.

- **The limit.** `EXPLORE = {"recs": ("bar", "sbev"), "max_skip": 0.85, "min_n": 20}`. Per league and bet type, over the
  evidence window, `ap_starved` counts the share of settled candidates the setting skips. Over 85% (and at least 20
  candidates), that setting is "starved".
- **What a starved setting does.** `_fal_plan` still works out its tightening candidates and its edge-decay candidate
  (the closing-line quick path included). If any of them would have qualified, the setting takes NO step in either
  direction that look: the tighten is dropped and, as before ("both ways at once" and "a fading edge outranks a looser
  lesson"), a loosen is not allowed either. Only when nothing tightening qualifies can a one-step loosen toward the start
  value be proposed, through the same shared gate (`ap_gate`, the paper veto, hold, the weekly watch and one step a
  week) as any other loosening. The floor never makes a loosen possible that was blocked before. Brake priority is
  kept: no loosening in a brake week. Every loosen is logged and undoable (Back to start).
- **Fail closed, per league.** If one league's numbers cannot be read (a non-finite value, a mismatched count),
  `ap_starved` raises for that league only: that league takes no step this look and the other leagues carry on.
  (The share counts every quote of a bar, while edge-decay counts one per combo.)
- **On the card.** Once a day per setting the log says, for example, "The NBA combo bar already skips about 88% of its
  own buys, so autopilot won't raise it further." The same
  words ride on the setting's status note. They are shares, never money.
- **Skip only.** Nothing adds a buy, raises a stake, or touches sells, guards or hedges. Pause, caps and rule 8 untouched.

Tests: `t_autopilot_explore_floor.py` (the limit; the pure check; a setting under the limit still tightens; over it, no
tighten, the plain-English line, no dollar sign and the status note; a starved setting loosens one step and is undoable;
starved with a fading edge, with both directions passing, or with only a tighten passing: no step either way; no
loosening in a brake week, inside the week, frozen, or on unreadable data; one league unreadable does not stop another
league's tighten; nothing bought or sent).

ROADMAP: remove the item "bar and sbev have no exploration floor".
