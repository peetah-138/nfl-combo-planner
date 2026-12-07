# 187: "What full auto is doing" (a plain read-only status on the Autopilot card)

Pete could not tell what full auto was doing. The card had a log, a drift view and a scorecard but no single answer to "is it
moving, waiting, held or frozen?". This adds one. **Display and reporting only: no trading, sizing, selling or stepping code reads
it, there are no new settings and no settings writes.** No version bump.

**What it shows** (top of the Autopilot card in Settings, `faStatus` in `watcher/spa/fullauto.js`):

- A headline ("Autopilot is on. 2 moving, 5 waiting for data, ...") and one line for the brake (calm, careful, or why it paused).
- Every autopilot setting (each `AP_REG` record, league by league) in exactly one state:
  **Moving** (changed in the last 30 days: when, what, and tighter or looser than where you started), **Waiting for data** (X of Y bets,
  N more needed, the gate's own `min_n` numbers from `fal_progress`), **Held** (the brake is careful and the setting has its bets, or
  you undid it lately and the 2-week hold is running), **Frozen** (you paused it), **Steady** (it has the bets and sees no clear
  lesson), **Off** (Autopilot or full auto is off) or **Unknown**.
- **Let it ride** per league: the multiplier in force (`_ride_stored`, so a brake-parked value shows as parked), with "sells a bit
  sooner / rides a bit longer"; leagues not listed follow the slider.
- **Loss-cut hold-back** shadow status per league: the would-hold-back games it has scored (`combo_losscut_state.json`, the same `n`
  the daily `lcs_tick` gates on) against the `LCS["min_n"]` = 20 it needs, and whether it is acting, frozen, held or only taking notes.

**Where it lives.** `ap_status_view(st, now, prog)` (engine, next to `fal_progress`) returns the whole thing; `fal_view` carries it as
`status` and `fal_report` adds the same lines (`ap_status_lines`) to the read-only `source=autopilot` log. Row logic is `_aps_row`;
`_aps_ride` and `_aps_losscut` do the two extra blocks.

**Fail closed.** Anything unreadable (the saved numbers, a damaged loss-cut file, an error inside) shows "Unknown" with a plain
sentence and never a guess; the whole view never raises. A setting that has never been checked is Unknown, not "waiting".

**No balances.** Only counts, days, multipliers and the existing step text; no account balance or dollar total is read or shown, and
the test asserts no `$` or "balance" appears in the output.

**Accessibility.** No animation at all; a `prefers-reduced-motion` rule pins that. Tap targets (the "Waiting or steady" fold-out) are
44px; long lines wrap.

Tests: `tests/suite/t_autopilot_status.py` (every state, fail-closed paths, the 12-of-20 loss-cut case, Let it ride per league,
the saved file is byte-identical afterwards, no dollar or balance text, and a source scan that only the card, the log and the status code
call it).
