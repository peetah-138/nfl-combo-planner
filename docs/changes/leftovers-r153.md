# Release 153 leftovers (#708, #709 part, #710 part, #717 part, #712 minor)

Display, wording and test-only. No order body, amount, sale timing or full-auto limit changed.

- **#712 minor:** the knob-reset refusal in `_ap_reset_why` says "Smart sell's saved numbers file is damaged and needs repair" when the
  knob file can't be read (`_ap_raw_knobs()` false), instead of "own brake is on". Same fail-closed refusal; only the words differ.
- **#708:** the Sold sheet (`moments.js`) has a break-even sentence and shows "Amount unknown" when both amounts are missing.
- **#709:** `liveState` no longer undoes the offscreen pause (`dataset.off`); a game-total pick is sober (no TD cheer for an Under);
  the switch press animates `scaleX` not `width`; `.seg button` no longer transitions `box-shadow`.
- **#710:** Hedge button uses `data-t` and `this.dataset.t`; stray space in the `ssChip` class removed.
- **#717:** `fetch_scores` keeps the previous board and its timestamp when ESPN answers 429/5xx with nothing (so explicit-age reads
  don't see a fresh empty board); `SCORES_TLS.ok` is set True at the top; `t_polish_r2` compares motion5 to motion6 properly.

Not done (skipped on purpose): #707 (the lock before-snapshot and server lock change when Cash out/Hedge taps are allowed), dimming
locked buttons (#710), the #645 pre-filter test and the motion6 items (#717). Also left for the field builder: the truncated folded
note in CLAUDE.md about `field.js` stale/hidden items (not edited here; PRs don't edit CLAUDE.md).
Tests: `t_leftovers_r153.py`, `t_polish_r2.py`, `t_server_cadence.py` (unchanged: a 429 with no earlier board still saves an empty one).
