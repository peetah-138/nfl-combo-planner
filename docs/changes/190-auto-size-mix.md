# 190 - Full auto learns which leagues / bet types to leave out, and how much of the daily panel budget to use

Pete: "full auto should be able to adjust almost everything as long as there is evidence to support it."

## What is new (two learned settings, both skip-only)

| Setting | Record | Start (Pete's value) | Fence | Step |
|---|---|---|---|---|
| Leave a weak league or bet type out of full auto's buys | `excl:<league>`, `excl:@combo`, `excl:@single` | 0 (included) | 0 or 1; at most 2 leagues at once; never both bet types; never the mixed-sports key | 1 (on/off) |
| Share of the daily panel budget it uses | `pbudget_mult` | 1.0 (all of Pete's budget) | 50% to 100%, never above Pete's number | 5 points; at most 3 steps (15 pts) per tightening, one 5-pt step back when loosening |

`CFG["panel_budget"]` is never written. The learned share lives only in autopilot's own record and is applied by `FaShareGuard` in the buy pass, which can only skip a bet (never add one or change a stake).

## Same evidence gate as everything else
Oldest-70% pick, newest-30% agree, net of fees, bootstrap lower bound above zero, minimum sample (40). Leaving something out or using less budget is a tightening (allowed with evidence, judged by the paper record). Putting a league back or giving budget back is a loosening and needs ALL of:
- the brake quiet for 14 days and not cautious (`AP_NEEDS_QUIET`),
- twice the sample (80), 14 days since the last move,
- a readable, non-negative closing-line value (at least 10 rows),
- the paper double-check, with no thin-data relax,
- not frozen, not held after an Undo, master switch on.

## Pacing
By new settled results, not the calendar: a setting waits for 20 NEW settled results on its OWN key (other leagues' results never count) since its last move (`pace_k`), on top of the existing one-week floor.

## Outer limits never written or exceeded
Bankroll, daily cap, loss limit, streak limit, max open bets, Pause and the master switch are not touched. Unreadable saved state fails closed (the engine approves nothing). `_fal_apply` re-checks quiet/brake, freeze, the fence and the value range immediately before saving.

## Undo, Freeze, Back to start, Drift
All four cover both records. The autopilot log has plain wording ("Left NBA out of full auto's buys", "Put NBA bets back into full auto's buys"). The card's learned list shows them.

## Things to know
- Base stake is NOT new: the `stake` record already learns it (0.5x to 1.5x).
- Quarter-Kelly cap: an increase of the existing `stake` record above Pete's size (the record reaches 1.5x) is refused unless the typical bet at the new size, as a share of Pete's bankroll (read only), is at most a quarter of the Kelly fraction measured on full auto's own settled bets (win rate, average win and loss per dollar after fees). Unreadable bankroll or evidence, too few bets, or a Kelly fraction at or below zero means no increase. Coming back up to Pete's own size is never blocked. Checked when the step is planned; the write step does not re-read the bets.
- The budget share is structurally weak: it only moves when a replay bet flips, so it stays inert while Pete's budget is well above what the daily cap lets through, and it overlaps with `capuse`.
- No pacing re-check inside `_fal_apply` (the look checks it; apply re-checks week floor, quiet, fence, range).
- `watcher/combo_watcher.py` and `watcher/spa/fullauto.js` are generic over records: no change needed.

Tests: `tests/suite/t_auto_size_mix.py`. No version bump.
