# Post-182 follow-ups: graduated tightening statistics, wording, recorder hardening

**Section:** Graduated knobs (#1089, #256); Live recorder; "What full auto is doing"

Follow-ups from the Opus review of release 182. Nothing here touches the sell path (`fa_check`, `_fa_check_pass`, `chooser_grad_act_ok`, `FA_PASS`).

- **Graduated tightening statistics (buy-path gate area, needs an Opus review).** The per-day spread floor in `_kg_post` was a flat 0.20 of the stake, too low for longshot combos
  where a run of losing days is normal. `_kg_floor(wmax)` now scales it with the biggest win a skipped bet really showed (1 + win share is about 1 / price): `max(0.20, 0.10 * (1 + wmax))`,
  never above `KG["sd_floor_max"]` (0.60). `kg_compute` also needs at least one skipped bet that WON and one that LOST in the sample before the share rises above `KG["start"]` (5%);
  until then it stays at the 5% start (note on the shadow row: "start share only"). Skip-only, fail-closed, caps and budgets unchanged. Four straight losing longshot days no longer drive the share toward 25%.
- **Honest wording.** ROADMAP now says graduated tightening "stays at 0% until existing history qualifies", with an Honest expectation line (small effect at best, may be slightly negative early).
- **Plain-English copy.** The live recorder description and status lines all start "Live recorder: ..."; the graduated tightening switch text is plain ("... may skip a small share of bets (at most 1 in 4) that a slightly stricter bar would skip"), its off text leads with "This makes full auto less cautious:"; the spend line reads "(cut back after recent losses, and trimmed by autopilot)".
  The "What full auto is doing" card gets one count line ("Graduated tightening left out N bets this week."), `ap_status_view["gradskip"]`, hidden when 0 or the switch is off. No dollars.
- **Distinct skip reason (buy-path gate area).** `fal_filter(..., hits=set)` collects the ids that only the graduated share left out; `_fa_candidates` records them in `skip_learn` as "graduated tightening" instead of "autopilot filter". Record only; the skip itself is unchanged.
- **Recorder.** `lr_vacuum` needs twice the file size PLUS a fixed 1 GB (`LR["vacuum_margin"]`) free before a full VACUUM. The recorder file is created under `umask(0o077)` so there is no permission gap, and `lr_chmod()` sets 0600 on the file, `-wal` and `-shm` again after the first write. `_kg_tables` only marks the tables ready when both creates worked.
- Tests: `t_knob_graduated.py` (payoff-scaled floor, longshot losing days stay at the start share, win-and-loss requirement, graduated skip reason, tables flag), `t_live_recorder.py`, `t_post181_followups.py`, `t_autopilot_stake.py`, `t_post180_cleanups.py`.
