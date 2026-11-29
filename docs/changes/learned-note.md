# Full auto card: "what I learned" notes (display only)

**Section:** Autopilot (Full auto) / the full-auto card's change log

Under each change in the card's log, one plain line says what the change has done in real dollars. A weekly line sits above the log: "This week I made N changes; since the M I can measure, net $X after fees. Early numbers, they can flip."

- **Settings steps and kept notes.** For a step, the dollars are the bets that step changed since it was made, from the same per-bet numbers the gate already computes (`_fal_ds`, `post` = bets after the step with a real change, same `KNOB_EPS`). Wording: "Since this change, the 5 bets it changed left you $20.00 better off after fees. Still early, so this can change." Under `KNOB_HOLD_MIN` (3) bets it says "Too early to tell: only 2 bets since this change (it takes 3)." and shows no dollars. A "kept" entry uses the numbers it saved. Put-backs, no-change and other lines get no note.
- **Smart Sell steps** reuse the full-auto result `ap_knob_entries` already shows. It is every full-auto bet since the step, not only the ones the step touched, and the note says so. Under `AP_KNOB_REVIEW_MIN` (5) bets: "Too early to tell".
- **Weekly line.** Counts the changes of the last 7 days; only settings steps with 3+ measured bets add dollars (Smart Sell's figure is all full-auto bets, so it is counted but not summed). Empty states: "This week I made no changes." and "...too early to tell what they have done."
- **Honest by construction.** A record that can't be read says "Couldn't check how this change has done just now." A damaged saved state (log not a list, junk entries, junk numbers, NaN, unknown key) never raises and never invents a number. Bets are named bets, never "Combo N".
- **Display only.** `fal_view` returns `log_notes` (parallel to `log`, which is unchanged) and `week`; `fullauto.js` draws them. Per-record loads are cached in memory for 5 minutes (`_FAL_NOTE_CACHE`). Nothing is written to any state file, and no buy, size, skip, cap or step decision reads any of it (the test counts the references). Pause, the Pi, rule 8 and Pete's limits are untouched.

Tests: `t_learned_note.py` (wording both ways, about even, too-early states, unreadable record, kept and revert entries, weekly line, a dozen damaged-state cases, Smart Sell notes, no "Combo N", the view writes nothing, only `fal_view` touches the notes).

ROADMAP: none.
