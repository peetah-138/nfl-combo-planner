# 191: post-sale prices for combos, and the loss-cut veto for combos (evidence-gated, hold-only)

Pete: "full auto should be able to adjust almost everything as long as there is evidence to support it." This ships parts (A) and (B). No version bump. Nothing here adds an order, accept or quote call. Pause, caps, rule 8 and the Pi are untouched. No dollar amounts anywhere (per-contract fractions only).

## (A) Record what a cut combo did after it was sold (record-only)

A cut combo's prices used to stop at its sale, so no combo cut could be scored against holding it (#942 therefore counted no combo cuts). New table `combo_post_sale(ts, combo, q, lost, legs)`: one bounded row per cashed combo that a loss-cut row names, written by `pse_pass` from `record_view` (the watcher's loop, with or without a screen open). Each row has the combo chance (product of the legs' chances; a settled-no leg is 0 and flagged lost; a leg with no chance makes it None, never zero), and each leg's ticker, chance, settled state and share of the game left from scores already in memory (`_pse_frac`).

Bounds: one row per 180 s per combo, 120 rows a combo, 40 combos at once, 3 days after the first row, stops once every leg settled, 40000 rows overall, pruned hourly by age (`PSE["keep"]` = evidence lookback + the 14-day Undo hold + 7 days) and by row cap. No network call, no sleep, never touches odds.lock, never raises, off on the Pi and with the `loss_cut_state` kill switch off. Nothing reads it except `_lcs_held_late_combo`.

## (B) The loss-cut veto may hold a combo's cut, in its own pool

- Combos have their own gate pool, state key `league|combo` (`LCS_COMBO`, `_lcs_key`). A single's evidence never turns combos on, and the reverse. `lcs_acts(lg, kind)` takes the kind; every old fail-closed rule applies (kill switch, Pi, damaged file, frozen league or Freeze-all, cautious brake read live, unreadable brake counts as cautious). Mixed-league combos are never on.
- Evidence: `_lcs_rows` scores a cut combo with `_lcs_held_late_combo`, the combo twin of a single's late-held rule: from the cut, the first moment any leg under `SL_UNDER` has its game 90% played gives the modelled sale value (kalshi_discount in play, never gentler than the discount logged at the real sale, x combo chance x `KNOB_HAIRCUT["combo"]`); recovered, or decided, or lost-leg-and-lost cases are scored as they ended; no rows, an unreadable clock or a missing chance = not counted (never zero). The shared `knob_evidence` gate, the weekly step, the put-back and the brake are unchanged.
- Live: `lcs_review` now blocks for kind combo too, only when `guard_ok` (the guards already cleared the cut) and `lcs_acts(lg, "combo")`. `auto_sell_now` only ever sets `cut_ready[t] = False` from it: hold-only, it can never create or speed a sale. Same 90% stand-down as singles. The Let it ride replay (`_RidePasses._hold`) follows the same rule for combos, always a subset of the cut moments.
- Controls: Settings line names "NBA combos"; the one Undo and the one Freeze cover both pools (`lcs_undo` per key, 14-day hold; `lcs_view` adds `combo_leagues`); the Autopilot log, held note and push say "NBA combos".

- Decision change for review: #950 made `_lcs_rows` skip held (`acted=1`) combo rows; they now count toward the combo pool only (singles unchanged), and `t_loss_cut_state.py`'s assertion on an old held-combo row changed to expect one row in `nba|combo`. Old held combos predate #942's late stand-down, so they can tilt the new pool until they age out of the 120-day window.

## Not included

- (C) automatic evidence unlock replacing the manual `lg265_loosen_ok` marker for sl_prog, sl_drop, sl_checks, sl_span, sl_gap (`_lg265_loosen_ok`, the weekly stepper's loosen gating, the registered bounds of those knobs, `MORE_PROG_MIN`): needs a loosening judge and a hard outer floor design across several live loss-guard paths, and combo evidence has to exist first.
- (D) learnable `BRK_LIVE` and `HEDGE_LOCK_*`: there is no adequate judge for break or halftime holds or hedge locks (watch-only registry entries, no recorded counterfactual), so they stay watch-only.

Tests: `t_post_sale_evidence.py` (recorder bounds and switches, the late-held value, the separate pool, the gate and each fail-closed case, Undo and Freeze, hold-only). Existing loss-cut tests were adjusted only where a held-combo row now counts in the combo pool.
