# Edge-decay tighten: skip more when a setting's edge is fading (money-gate PR)

**Section:** Autopilot / full auto lessons (the learning ledger)

**In plain English.** Full auto already loosens a setting slowly, only on strong evidence. This adds the other direction, fast and
only the safe way: when a setting's recent bets are clearly worse than its older bets, net after fees, and the price check agrees,
the autopilot tightens that one setting ONE step. It can only make full auto skip more bets. It never buys more, never loosens
anything, and never touches Pete's outer limits (bankroll, daily cap, loss limit, Pause).

**The exact rule.** For a covered setting (the combo bar `bar`, Smart Buy's `sbev` and `sbwin`), looking only at the bets the
setting lets through today, split by 14 days:
- at least 20 older bets, at least 8 recent bets, and the next tighter step would have left out at least 3 of the recent bets;
- the recent bets lost money net after fees, and the ones the step would have left out lost money net after fees;
- a seeded bootstrap of (older average minus recent average) has its low end (`GUARD_BOOT` size and percentile) above zero;
- for `bar` and `sbev`: closing-line value is readable, has at least 5 recent rows, is not positive lately, and is worse than the older rows (when there are 5 or more);
- the setting has not moved for 14 days (cooldown);
- it is the tighter move (a looser one, or the same value, is refused outright).
Any error, a NaN, missing or thin data means no step. At most one step per setting per week: the decay step is left out of the
"fast" second step. Freeze, Undo (and its hold), the week cap, `AP_EXCL` and the outer bounds (bar 0 to 5 in 0.5;
sbev, sbwin and skipfilter 0 to 4 in 1) are the normal ones.

**Decisions Pete should know.**
1. ON by default. Kill switch: set `edge_decay` to an explicit `false` in the full-auto file (missing or anything else is on). Reader: `_edge_decay_on`.
2. Covered: `bar`, `sbev`, `sbwin` only (`EDGE_DECAY["recs"]`). `skipfilter`, `timing` and sizing are not covered.
3. Deviation from "use ap_gate": decay reuses the existing bar, sbev and sbwin entries in `AP_REG` and the shared arbitration (week cap, `AP_EXCL`, Freeze, Undo), but replaces `ap_gate`'s loosening-grade evidence bar with its own lighter test above (it needs less than a loosening does, by design). The numbers 8, 20, 3, 14 days and 5 CLV rows are guesses to tune from the record.
4. The #850 forward confirm (`_chal_check`, veto only) applies. With the confirm on and no agreeing paper record the step is vetoed and logged. In production the feature therefore waits for the paper record to agree. The 4-weeks-thin "relax" path in `_chal_check` is switched off for decay steps, so thin data can never let a decay step through.
5. `sbwin` has no closing-line check (only `bar` and `sbev` do), so its decay step acts on dollars alone.
6. If the ordinary gate has a looser lesson for the same setting on the same tick, a fading edge wins and the setting tightens instead. Brakes: decay never loosens, so a cautious brake cannot be undone by it; the brake's own tightening and arbitration are unchanged (no dedicated brake test).
7. It records itself as a step in the learning log (`ev.decay`), with a plain why: "its edge is fading ...".

**What it never touches.** Pete's outer limits, Pause, rule 8, the buy path, sizing, caps, the Pi. It only raises a skip bar.

**Tests.** `tests/suite/t_edge_decay.py` (real `fal_tick` path): one step only, no double step, cooldown, thin windows, no real
decay, bootstrap-only refusal (with a quiet twin that steps), CLV not faded, unreadable or NaN data, Freeze, kill switch,
confirm veto logged and agreeing record passes, Undo holds, cannot loosen (seeded bars), bar at its top stays, sbwin steps and thin does not.
It fails on the develop engine.

ROADMAP: removes "Edge-decay tighten: tighten bars as measured edge decays."
ROADMAP: adds "Edge-decay tighten for skipfilter and timing: waits on a dollar-denominated evidence stream for those settings; bar, sbev and sbwin are done"
