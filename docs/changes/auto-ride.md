# Full auto adjusts Let it ride (`ride_auto`)

**Section:** Cash out / Full auto (money path)

Pete's request: full auto should adjust the Let it ride slider itself, in smaller steps. Settings > Cash out and the watcher web app
keep the five-detent slider; full auto now layers a small per-league multiplier on top of it.

## What it does

- **`ride_mult` per league** (stored at `L["vals"]["ride:<league>"]`, default 1.0 meaning "just the slider"). Range 0.75 to 1.4 of the
  `RIDE_LAM` scale, steps of 0.05. A higher value sells sooner (tighter), a lower one lets it ride longer (looser), same direction as
  the slider.
- **Pete's slider stays the starting point and the fence.** The auto value may never be more aggressive or more cautious than the
  min/max `RIDE_LAM` among the detents within one step either side of his slider. That is `ride_bounds(idx)` (Cautious 0.90-1.00,
  Steady 0.85-1.15, Balanced 0.75-1.20, Bold 1.00-1.30 as a multiplier on his own detent). The fence is enforced three times: when
  moves are offered (`_fal_moves`), when a value is read (`ride_mult`, so a hand-edited or stale file cannot widen it), and the
  migration/reset below. Choice documented: one step either side, because it matches how Pete reads the slider (a notch each way)
  without letting the engine drift to an unrelated setting.
- **Hard switches stay Pete's.** Ride it out (the fifth detent), Smart sell and Auto cash-out are never changed by full auto, and it
  never turns selling on. When Smart sell is off or the slider is Ride it out, `ride_mult` reads 1.0 and the UI line is hidden.
- **`ride_level()` (wait_value's bankroll multiple) is untouched**: still derived from the slider detent only.
- **Migration.** An old integer `ride` setting is the detent (0-4) and is read as before. Saved multipliers record the detent they
  were learned for (`L["ride_idx"]`); when Pete moves the slider, the saved multipliers start over at 1.0 (they were learned for the
  old slider). A missing, malformed or out-of-range stored value reads as 1.0.

## One place for the two knobs (no double counting)

`ride_lam(tickers)` is the only place the slider scale and the multiplier meet. `smart_lam` is a separate autopilot knob that scales
the same sell threshold, so the two could drift together. The guard: `_ride_group_mults(key)` supplies the stored multiplier(s) for
the league/sport/group, and `_knob_blocked` multiplies it into the KNOB_PRODUCT clamp, so a `smart_lam` step that is fine alone is
refused once the league's ride multiplier is folded in. A sport or group takes the worst case of every stored league (fail closed).
The replay accepts a ride multiplier (`rm`) and applies it through the same `ride_lam`.

## Autopilot wiring

- Registered in `AP_REG` as `ride` on the shared gate. Evidence is the replay/scorecard (what one notch would have done to each past
  bet, with the weekly bootstrap gate). There is no separate "too early" classification to reuse, so replay gain is the evidence.
- **At most one 0.05 step per week per record** (the weekly limit in the planner), plus the same-week partner rule and the two-a-week cap.
- Veto-only paper check applies as for other knobs; after a step it needs paper rows at the new value before the next step.
- **Brake, freeze, undo come for free.** While braked it never loosens (checked at three layers: the plan, the brake facts, and
  apply), tightening still passes. Freeze: the card's Freeze freezes the whole record (key `ride`), a league can be frozen as `ride:nba`.
  Undo is scoped to Let it ride (`ap_undo(rec_only="ride")`) so it does not roll back other settings.
- **Ships enabled** with a kill switch: the "Let full auto adjust Let it ride" toggle (`ride_auto` setting, shared flag). Off means every
  multiplier reads 1.0 immediately. With no evidence nothing changes: every league starts at 1.0.

## Review hardening

- **Braked leagues park bolder values.** While the brake is cautious, a stored multiplier below 1.0 reads as 1.0 (the slider) until the
  brake clears; more cautious values stay. (A fourth layer on top of the three that stop new loosening.)
- **The fence is re-checked when a step is saved** (`_ride_in_fence`), against the slider as it is at that moment, so a step planned
  before Pete moved the slider is not written. The same check includes the league's whole risk weight
  (smart_lam x swing_base x checkpoint_lam x this), as does the read-time clamp.
- **Unreadable = refuse.** If the ride record cannot be read, the drift guard refuses the smart_lam step; if knob values cannot be read, the
  save is skipped and the read side uses the slider.
- Known and left alone: the 30 s read cache is per process (the Pi watcher and the Mac can differ by up to 30 s), the settings handler's
  pre-existing bool coercion, a replay haircut that applies only to the bolder side, a smart_lam step being refused while the product is
  already outside its band.

## Display, logs, and no dollars

- A line under the slider: "Full auto is managing this: now NBA Balanced+ ..." with Undo, Freeze and Resume, in Settings > Cash out
  and in `watcher/spa/settings.js`. Hidden when Smart sell is off or the slider is Ride it out. Slider hint text updated.
- Each step is logged in the existing autopilot step log with no dollar amounts (band, from, to only). `ap_chal_view` skips the
  Let it ride record so the paper-dollars card line never shows dollars for it (the paper recorder still backs steps).
- `_fa_update` clears the 30 s `_RIDE_LIVE` read cache after every save so a step, Undo, freeze or switch is live at once.
- The `your_switches` invariant text ("nothing tunes Let it ride") is rewritten on purpose: Pete's 2026-12-05 exception, with the
  slider as the fence, never Ride it out, never turning selling on, kill switch and Undo/Freeze. Its test is updated to match.

## Likely merge conflict

One line in the exit path: `ride_lam(tks)` at the call site near line 6659 (in the take-profit/exit policy code). The builder on
`feat/state-aware-loss-cut` is editing that region (smart_loss, LOSS_CUT_DEFAULT, stop_loss_*). Resolve by keeping their change and the
`ride_lam(tks)` call (passing the tickers is what applies the league multiplier).

## Tests

`tests/suite/t_auto_ride.py` (engine group). Mutations checked: flipped step direction, dropped slider fence (moves and read-time
clamp), dropped weekly limit, dropped ride factor in the knob product, dropped brake check (all three layers).
