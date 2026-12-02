# Release 157 review follow-ups (issues #792, #793)

**Section:** Autopilot ("lessons"), buy timing, Learner health, Selling (sale bar)

Every change here fails closed and moves no money. Nothing new buys or sells, no guard loosens, and the shared `ap_gate`, Pause, caps and rule 8 are untouched.

- **Unknown saved keys are ignored (#792a).** `_fal_vals` skips a `prefix:x` key whose prefix this version does not know (`_fal_unknown_key`, `_FAL_KNOWN_RECS`) with a one-time console note. It is never applied and never blocks, so full auto no longer breaks after a rollback to 156. A key of a KNOWN kind with a malformed value (including `timing:badwindow`) still raises as before.
- **`_timing_load` skips a bad row (#792b).** An unreadable row is skipped and counted (`TIMING_BAD`), never used as evidence. It still raises (no step) when more than `FAL_TIMING["bad_rows"]` (3) rows AND over `bad_share` (5%) of the rows are bad: a damaged table is not evidence.
- **Learner health `told` compare (#792c).** Notes are compared as real dates (`date.fromisoformat`); a note that is not a date is dropped.
- **`ap_chal_pass` lock (#792d).** It now runs under its own non-blocking `_APC_LOCK`: a second caller returns 0, it never waits. It deliberately does NOT take `_FA_LOCK`, because the heavy replay would block buys (#144).
- **Plan and apply agree (#792e).** One helper for the weekly limit (`_ap_week_full`) and one for the timing cap (`_timing_cap_hit`) are called by both `_fal_plan` (the look) and `_fal_apply` (the write).
- **Timing cap and alert (#793).** Autopilot never skips more than `FAL_TIMING["max_skipped"]` = 2 of the 4 buy windows by itself; a third waits ("waits: ..."). Backing off a skip is never held. Timing has no fast second step: at most one timing move a week. `timing_skip_share(now)` counts the last 7 days: ALERT when 8+ bets were seen and over 25% were skipped. The alert is logged by `fa_timing_skip` and shows as a learner health line (`timing_skip_share`). It is a message only, logged at most once a day.
- **`sbar_moved_week` fails closed (#793g).** A damaged or unreadable bar file, or any error, reads as "moved", so `knob_tune` holds the exit-number steps that week (it can only make a step wait). When that is why it waits, the message says "waiting: sale-bar file unreadable", not "the sale bar stepped". This replaces the old wording "A damaged bar file never stops them".

- **Review follow-ups (Opus money review).** `_FAL_KNOWN_RECS` is the single list (`_fal_split` uses it; a test ties it to `AP_REG`). `ap_reset("all")` also drops unknown-prefix keys from `lessons.vals`. Tests now include an end-to-end `_fal_plan`/`_fal_apply` run for the timing cap and no fast second step.

**Rollback runbook (to 156 or earlier).** 156 does not know the `skipfilter:*` / `timing:*` keys and raises on them. Before rolling back: stop the watcher, then remove every `skipfilter:*` and `timing:*` key from `lessons.vals` in the full-auto state file (`combo_fullauto.json`), then roll back and start. Rolling forward again is safe.

Tests: `t_followups_792_793.py` (new); `t_sellbar_loosen.py` 5e now expects True for a damaged file.

ROADMAP: none
