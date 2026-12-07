# Toast coordination: celebrations say what is coming (issue #201)

**Section:** Live page (toasts and celebrations; UI only, no money path)

`Record.willToast` (record.js) used to guess whether the best-day toast would show by re-running its own step check. That
guess was wrong once the check had already run (the step is then no longer "not best -> best", so the winning-day words
showed next to the best-day toast), and wrong when the toast would be dropped at its turn (page left Live or hidden).

Now a small registry in `moments.js` (`intentReg(id, ms)`, `intentHas(id)`, `intentDone(id)`, kept in `S.intents`) lets a
celebration register that a toast is coming when it schedules it and clear it when it has shown or been dropped. Every
intent also expires by itself, so a toast that never fires cannot answer "yes" for ever. `Record.check` registers
`'best'` when it schedules the toast (safety-net expiry `TOAST_DELAY + 5000`) and clears it at the toast's turn.
`Record.willToast` returns true for a registered intent, false when the page is hidden or not on Live, else the old read-only
step check. `delight.js` is unchanged: it still asks `willToast` and skips the winning-day words when the best-day toast is coming.

Slot rules are unchanged: an urgent `alert` toast never waits; other non-score toasts re-check the slot up to 6 times, then
drop silently; a score toast waits at most `SCORE_WAIT_MS`; no dollar amount is ever counted up. No celebration was removed:
the best-day toast, the winning-day toast, confetti and glow all still happen; only the wrong "both at once" case is gone.

Test: `tests/suite/test_toast_coord_201.py` (registry, `willToast` with and without an intent and off Live, end to end shown
and dropped). Mutant-checked: ignoring the intent, dropping the view guard, never clearing, never registering and no expiry
each fail it.
