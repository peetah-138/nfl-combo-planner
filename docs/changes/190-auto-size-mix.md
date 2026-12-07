# 190 - Full auto learns which leagues / bet types to leave out, and how much of the daily panel budget to use

Pete: "full auto should be able to adjust almost everything as long as there is evidence to support it."

## What is new (two learned settings, both skip-only)

| Setting | Record | Start (Pete's value) | Fence | Step |
|---|---|---|---|---|
| Leave a weak league or bet type out of full auto's buys | `excl:<league>`, `excl:@combo`, `excl:@single` | 0 (included) | 0 or 1; at most 2 leagues at once; never both bet types; never the mixed-sports key | 1 (on/off) |
| Share of the daily panel budget it uses | `pbudget:all` | 1.0 (all of Pete's budget) | 50% to 100%, never above Pete's number | 5 points; at most 3 steps (15 pts) per tightening, one 5-pt step back when loosening |

`CFG["panel_budget"]` is never written. The learned share lives only in autopilot's own record and is applied by `FaShareGuard` in the buy pass, which can only skip a bet (never add one or change a stake).

## Same evidence gate as everything else
Oldest-70% pick, newest-30% agree, net of fees, bootstrap lower bound above zero, minimum sample (40). Leaving something out or using less budget is a tightening (allowed with evidence, judged by the paper record). Putting a league back or giving budget back is a loosening and needs ALL of:
- the brake quiet for 14 days and not cautious (`AP_NEEDS_QUIET`),
- twice the sample (80) and, from #189's evidence pacing, its own pace of NEW settled bets since its last step with the gate passing on that fresh window,
- a readable, non-negative closing-line value (at least 10 rows),
- the paper double-check, with no thin-data relax,
- not frozen, not held after an Undo, master switch on.

## Pacing (reuses #189's evidence pacing, merged into develop)
excl and pbudget are in `AP_PACE_SPEND`, so `ap_pace_n` is the larger of 20 and the record's own minimum sample (40). A loosening (put a league back, give budget back) is allowed only after that many NEW settled bets on its OWN key since its own last step, and only if the shared gate passes on that fresh window. A step counts as kept only after its own pace of fresh bets (so a put-back or give-back is not kept at 3 bets); only one unjudged loosening at a time; `AP_LOOSE_DAY_MAX` (via `loosenlog`) limits loosenings per day; a saved value with no readable last-step time fails closed for any loosening. A tightening is never paced. The old week floor and 14-day wait are gone.

## Safety additions (final round)
- Leaving a league out needs a higher bar than the shared gate: `FAL_EXCL["out_min_n"]` = 60 bets, and the bootstrap lower bound must still be above zero at a level corrected for the leagues retested every look (`FAL_EXCL["tests"]` = 10, Bonferroni).
- Tightening floor: a second league is not left out, and the budget share is not cut again, within 2 days of that record's last step (`_tight_floor_wait`, checked in the look and again at apply). A step back is never held by it.
- The budget key is the colon form `pbudget:all`, so an older version after a rollback skips it as an unknown key.
- The budget guard now judges the share against the smaller of Pete's panel budget and today's cap, and the replay rows use the smaller base, so it is effective when the budget is above the cap-scaled day (it is no longer inert).

## Outer limits never written or exceeded
Bankroll, daily cap, loss limit, streak limit, max open bets, Pause and the master switch are not touched. Unreadable saved state fails closed (the engine approves nothing). `_fal_apply` re-checks quiet/brake, freeze, the fence and the value range immediately before saving.

## Undo, Freeze, Back to start, Drift
All four cover both records. The autopilot log has plain wording ("Left NBA out of full auto's buys", "Put NBA bets back into full auto's buys"). The card's learned list shows them.

## Things to know
- Base stake is NOT new: the `stake` record already learns it (0.5x to 1.5x).
- Quarter-Kelly cap: an increase of the existing `stake` record above Pete's size (the record reaches 1.5x) is refused unless the typical bet at the new size, as a share of Pete's bankroll (read only), is at most a quarter of the Kelly fraction measured on full auto's own settled bets (win rate, average win and loss per dollar after fees). Unreadable bankroll or evidence, too few bets, or a Kelly fraction at or below zero means no increase. Coming back up to Pete's own size is never blocked. Checked when the step is planned; the write step does not re-read the bets.
- The budget share overlaps with `capuse`; it is judged against the smaller of Pete's budget and the day's cap.
- Apply re-checks #189's pace snapshot, the tightening floor, quiet, fence and range.
- `watcher/combo_watcher.py` and `watcher/spa/fullauto.js` are generic over records: no change needed.

Tests: `tests/suite/t_auto_size_mix.py`. No version bump.

## Review fixes (round 2)

- Cross-blocks: leaving a league out / putting it back and a bet-size or cap-use move now block each other in the same week, both directions.
- Quarter-Kelly is re-checked when a bigger bet size is written (not just when planned), and the live reader falls back to Pete's size if the saved bankroll later drops, is missing or unreadable. The Kelly share uses p/l - (1-p)/w. The bankroll is read raw from Pete's saved file (never the clamped 300 default); a missing or broken one refuses the increase. A pre-existing learned size above Pete's, with no stored Kelly numbers, reads as Pete's size until it is re-earned.
- A learned league-out or budget value with no recorded move time is never given back (waits), a first tightening is unaffected.
- Behavioural tests added for the Kelly refusal at plan and write time, the thin-paper relax (denied for put-back / give-back, allowed for a tightening), missing move time, and the excl + stake cross-block.
- Unused `FAL_EXCL["min_leagues"]` deleted.

Done in the final round (were deferred): the higher bar and correction for leaving a league out, the tightening floor, the colon key, the effective budget guard, and the reuse of #189's pacing. Still not done: a weekly review of a left-out league.
