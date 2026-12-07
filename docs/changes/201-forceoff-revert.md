# Force-off also puts an already-loosened loss guard back (issue #201)

**Section:** Selling (self-tuning / loss guards, `lg265_loosen_ok`)

Pete's force-off (`lg265_loosen_ok` false in `combo_knobs.json`) used to stop only NEW loosening. Since the loss guards can loosen live
(#193), it now also takes back a guard that already loosened.

What it reverts: the five loss guards (`sl_prog`, `sl_drop`, `sl_checks`, `sl_span`, `sl_gap`), per group (league, sport, "all"), when the
group's own live value (`lv`) is loosened. Loosened means looser than the registry's start (e.g. `sl_prog` under 50%, `sl_drop` under 20 pts),
or the end of a live, not-undone loosening step in the group's history (e.g. `sl_checks` 5 -> 4: still stricter than the start, but a loosening).
Each goes back to its value from before the loosening (the history is walked back through every kept step that led there; a value with no value
of its own before is written as the start), and never past the registry's start: a gap in the history, or a result that still reads looser than the
start, goes to the start itself (`sl_prog` back to 50%). Tighter-than-start values, the hedge / smart-sell knobs and everything else are untouched.

How: `lg_force_off_pass` (called first in `knob_pass`, the watcher's loop) writes through `_knob_save` (the same locked read-modify-write the
stepper, brake and Undo use) with the Undo path's bookkeeping: the group's value, its test value, last-step time (the next step waits for new
bets), the loosening steps marked undone (and `forced_off`), the watched `lgu` trial closed (`done: "forced_off"`), plus one history line
("<league> <setting>: back to X from Y. You turned loosening off, so the looser number was taken back."), which is what the Autopilot log and
status view show (`ap_knob_entries`). No dollars in it. No calendar, clock or evidence gate.

The revert leaves the group's `lat` stamp (when the value was set) exactly as it was. In `_knob_own_live` the stamp decides whether the group's own
value or the smart table's is in use, so keeping it means the revert can never swap a stricter smart-table number for the looser start: the
value in use only ever goes up (stricter), never down. Closing the watched trial (`done: "forced_off"`) also releases the cross-system hold
that an open loosening trial put on other loosenings.

Safety: fail closed. Only an explicit false does anything (no marker, true, a non-yes/no value or a damaged file do nothing in the write pass; a damaged file
is already treated as "no values" there). On the READ path a damaged file or a non-yes/no marker counts as off (fail closed), so the clamp applies. The marker is re-checked inside the lock, so a stale decision never reverts after Pete turned loosening back
on. Idempotent (a second run finds nothing loosened and writes nothing). The two engine copies (watcher and web app) each read the same file and
write only under its lock; racing runs produce exactly one revert. It can only tighten (`lg_revert_plan` always returns a stricter value). The
backup (Pi) role never writes. The stepper's own save is skipped for a group the revert changed (its group signature changes, as with Undo).

Immediate on the read path: while the force-off holds, `_knob_own_live` returns the pre-loosening value (`_lg_clamp`, force-off re-read at most
every 5 s; a knob-file save resets that cache only in the copy that wrote it, the other copy catches up within 5 s) for a loosened loss guard in BOTH engine copies, so the web app stops acting on the looser number at once,
before the watcher writes the revert. Undo can never loosen past the force-off (`_ap_undo_knob` refuses, checked again inside the file lock; the revert line is not offered for Undo),
and the status view no longer lists a loosened league while it is on.

Tests: `t_forceoff_revert201.py` (explicit-false only, chains, prev_own, start clamp, all five guards, tighter values untouched, locked re-check,
read-path clamp in both copies, Undo guard, `knob_pass` wiring, status view, racing copies and threads, backup role, a randomized never-loosens
property). Mutant-checked: removing the locked re-check, the read clamp, the Undo guard, the start clamp, the undone marks, the trial close or
the `knob_pass` call each fails a test.
