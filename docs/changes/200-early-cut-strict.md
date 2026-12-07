# Early-cut floor: a loosening cannot ride a stale lenient verdict (issue #200)

**Section:** State-aware loss cut (#171/#193). Only more careful; nothing new is bought or loosened.

**The gap.** The live early-cut verdict (`ecg_gate`, read by `more_prog_floor` on the sell path) uses the lenient bar (20 results, t of 2, 5% bootstrap) over the
whole record. The strict bar (30 results, t of 3, 2.5% bootstrap, only results since the league's last step) runs only in the weekly stepper. So a floor below 50%
could keep standing on an older lenient pass after the results since the league's last self-tuning step had turned against it. (A floor below 50% still needs the
stepper-written `lv` value: `more_prog_floor` only ever raises the clock, never below `lv`.)

**The fix.** `ecg_gate` now reads each league's last step (`lstep_at` in `combo_knobs.json`). A window that qualifies on the lenient bar only counts while the same
rule, run on the results since that step, is not FAILS. If it is, the window is marked STALE and the league's floor goes back to 50%. Too few new results (COLLECTING)
does not block: the record the stepper already judged still stands until fresh results contradict it. No clock or calendar: only results decide. An unreadable
knob file makes the whole verdict UNREADABLE (every floor 50%), as an unreadable table already did.

**Post-sale recorder.** `pse_pass` used to clear its whole `done` set past 2000 entries, so combos it had finished could start recording again. `done` is now an ordered
dict and the oldest entries are evicted one by one.

**Tests.** `t_early_cut_strict200.py` (stale pass drops the floor, agreeing fresh results keep it, no recorded step unchanged, unreadable file fails closed) and a
case in `t_post_sale_evidence.py`. Each was mutant-checked (check disabled, since-window ignored, eviction turned back into a reset).
