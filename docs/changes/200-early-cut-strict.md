# Early-cut floor: a loosening cannot ride a stale lenient verdict (issue #200)

**Section:** State-aware loss cut (#171/#193). Only more careful; nothing new is bought or loosened.

**The gap.** The live early-cut verdict (`ecg_gate`, read by `more_prog_floor` on the sell path) uses the lenient bar (20 results, t of 2, 5% bootstrap) over the
whole record. The strict bar (30 results, t of 3, 2.5% bootstrap, only results since the league's last step) runs only in the weekly stepper. So a floor below 50%
could keep standing on an older lenient pass after the results since the league's last self-tuning step had turned against it. (A floor below 50% still needs the
stepper-written `lv` value: `more_prog_floor` only ever raises the clock, never below `lv`.)

**The fix.** `ecg_gate` now reads each league's last step from `combo_knobs.json`: the loss-cut clock's own (`lat["sl_prog"]`), else the league's last step of any kind
(`lstep_at`), else none (the whole record). A window that qualifies on the lenient bar only counts while the results since that step do not turn against it. The window
goes STALE (and the floor stops above it) when those newer results FAIL the lenient bar, or when there are too few for a verdict (under 20) but at least `hold_min` (3)
of them and they average a loss or nothing. A small window that is winning, or has only 1-2 results, does not block: the record the stepper already judged stands until
fresh results contradict it. No clock or calendar: only results decide. A stale window only stops the floor at the window above it (a stale 40% window leaves 45%).
When every window is stale the overall verdict is a verdict against it (FAILS), not COLLECTING.

**Fail closed.** A damaged `combo_knobs.json` (not valid JSON, or not a JSON object, or empty) makes the whole verdict UNREADABLE, so every floor is 50%; before, it read as
"no step yet" and the lenient verdict stood. A missing file still means no step yet. An unreadable table is UNREADABLE as before.

**Post-sale recorder.** `pse_pass` used to clear its whole `done` set past 2000 entries, so combos it had finished could start recording again. `done` is now an ordered
dict and the oldest entries are evicted one by one.

**Tests.** `t_early_cut_strict200.py` (stale pass drops the floor, agreeing fresh results keep it, small losing / winning / tiny windows, stale 40% stops at 45%, anchor on sl_prog's own step, damaged and missing knob file, no recorded step unchanged) and a
case in `t_post_sale_evidence.py`. Each was mutant-checked (check disabled, since-window ignored, small-window rule removed or loosened, FAILS label, anchor order, damaged-file check, eviction turned back into a reset).
