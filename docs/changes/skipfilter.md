# Autopilot learns from the bets it skipped: the skip-filter bar (`skipfilter`)

**Section:** Autopilot (Lessons) / Smart Buy

Stricter-only. It can only make full auto buy FEWER bets. It never adds a bet, never makes one bigger, never raises a cap
or the open-bet limit, and moves no money by itself. Pause, rule 8, `can_trade()` and the Pi are untouched.

## What changes, in plain English

Until now, Autopilot only judged the bets it BOUGHT. The slots the Smart Buy gate turned away were measured on paper
(the buy-skip log) but no setting learned from them. In the data behind this change, 114 skipped slots would have lost
$124.98 combined, and 5 bets blocked by the no-both-sides rule would have lost $19.03.

Now there is one more Autopilot setting, `skipfilter` ("extra buy bar from skipped slots"), per league, registered in
`AP_REG` like the others:

- It is a level from 0 to 4 (start 0 = no extra bar). Level n makes full auto leave out a bet whose expected dollars on a
  $5 reference (Smart Buy's own `_sb_sim` read, net of fees) is under the Smart Buy dial's bar for level n (-$0.20, -$0.10,
  $0.00, +$0.10).
- **Tighten (fast side):** one level up when the skipped slots of that league, scored on what they would have returned
  net of fees from settled results, show that the extra bar would have saved money, and the shared gate passes: at least
  20 rows (`FAL_SKIPF["min_n"]`), the older 70% picks the step and the newest 30% must agree, and the bootstrap low end is
  above zero.
- **Loosen (back):** one level down only when the skipped slots the lower bar would let through would have net MADE money,
  by the same full evidence rule. It can never go below the start (level 0): at level 0 no looser step is offered, and a
  saved value outside 0 to 4 or not a whole level is treated as unreadable (held, fail closed).
- One step per setting per week and the weekly step limits (`AP_WEEK_MAX`); never tightened the same week as the Smart
  Buy dial (`AP_EXCL` pairs `skipfilter` with `sbev`). Loosening is blocked while the brake is cautious and after an Undo
  (14-day hold). Freeze and Undo work as for every other setting.
- The Autopilot log gets a plain-English line with the dollars: for example "skipped slots would have lost $X over N
  settled; both-sides blocks would have lost $Y over M (context only)". It shows on the full-auto card with the other
  learned settings (`fal_view`).

## What is read, and a plain caveat

- **Assumption:** "the buy-skip log" is `sb_paper` rows with `role='skip'` (Smart Buy gate skips), excluding backfilled
  rows (`source='backfill'`). The counterfactual dollars are their `plain` column (the $5 hold-to-settle result, net of
  fees). Their `outcome` column is 0 by design for skips, so it is NOT used. If the brief meant a different table, the
  loader (`_fal_load`, record `skipfilter`) is the one place to change.
- **Proxy:** these slots were already not bought. Scoring them as if the extra bar had decided them is a proxy: the bar
  is applied to the same candidates' Smart Buy expected dollars (`ev`), and the result is the dollars the bar would have
  kept out.
- Both-sides blocks (`expo_pos.blocked='both_sides'`, `net`) are shown in the log line as context only; they do not
  drive the step.

## Live decisions that change

1. At skipfilter level >= 1 for a league, `fal_filter` leaves out a candidate under that bar. A candidate whose exit
   simulation can't be read at all is also left out (fail closed). `fal_filter` still only removes items from the list:
   same order, same stakes, same everything else. At level 0 (every league today) nothing changes and nothing is read.
2. A malformed saved value makes `fal_filter` raise, and the buy pass holds the lot (unchanged behaviour for every setting).

## Unlogged or unlabelled rows (the fix)

- `fa_slot_settle(now, limit=300)`: a full-auto slot row (`fa_slots`) with no result for more than 14 days
  (`FA_SLOT_VOID`) is now labelled `outcome='void'`, so it stops blocking the queue of unresolved rows. A recent
  unresolved row still waits.
- The open-bet limit's loader now counts only `won` or `lost` rows with a number, so a `void` row is never evidence.
  This can only make that setting's evidence thinner, never looser.

## Tests

`t_autopilot_skipfilter.py`: tighten on evidence; no step on thin, disagreeing, profitable, above-bar, unresolved or
backfilled rows; loosen only when skips would have made money, one level, never below the start, thin loosen stays; a
saved value out of range is unreadable; `fal_filter` is skip-only and fails closed on a missing or erroring read;
freeze, Undo, master switch and unreadable data; the card line; same-week exclusion with the Smart Buy dial; void
labelling and the open-bet loader ignoring void. `t_autopilot.py`'s registry list now has eight settings.

ROADMAP: none.
