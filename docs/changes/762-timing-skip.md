#### Autopilot step 8: buy timing, skip only, on by default (#145, step 8)

**Section:** Autopilot (full auto's learned settings)

Pete opted in: autopilot may now stop full auto from buying in a bad hours-before-start window. It is **on by default**
(`TIMING_LIVE = True`), but it does nothing until the data proves a window loses money.

**What it does.** A new autopilot setting, `timing`, one value per window (`timing:lt1h`, `timing:1-6h`, `timing:6-24h`,
`timing:24h+`): 0 = buy as usual (the start), 1 = skip full auto's buys in that window. "live" (bought during the game) and any
unknown window can never be skipped or saved.

**The evidence rule (the shared gate, nothing new).** A window is skipped only when full auto's own real settled bets in
that window lost net dollars after fees and all of these hold: the timing data spans 42 days, at least 40 bets, the older 70%
of the bets lost and the newest 30% agrees, and the bootstrap range clears zero. One window per step, one step per setting a
week, like every other autopilot step. Pete's own bets and paper bets are never judged. Split names (`<1h`, `Under 1h`, `0-1h`)
merge into one window before counting. An unreadable timing row means no step that week.

**What a skip is.** `fa_timing_skip` runs in full auto's buy pass after the bets are chosen and sized, just before the day's
panel row is written. It can only REMOVE a chosen bet: the other bets keep exactly the stakes they had, nothing is added, no
cap, slot or bankroll is freed for a bigger or new buy, and no price check or freshness rule is touched or moved later. A bet
with an unknown start or already under way is never skipped. If the saved autopilot values can't be read, nothing is approved
that pass (fails closed, logged). Autopilot off or Pete's full-auto switch off: no change.

**Log, undo, freeze.** The step writes one plain-English line with dollars ("on 60 past full-auto bets made in that window,
buying there lost $120.00 net after fees (the newer bets agree). Full auto now skips that window; Undo or Reset puts it
back."), shows as a "buy timing" learned line on the card, and each skipped buy logs "full auto skipped a $X buy ... (its log
has the dollars)". `Undo`, `Freeze` (`timing:<window>` or `timing`) and `Reset` work like for every setting. The tightening is
not reverted by the weekly "thin" review: a skipped window stops producing bets, so there would be nothing to judge it on.

**A skip is not a delay (review fix).** Each skipped bet is written down for the panel day (table `timing_skips`, key
`<day>|<id>`). `_fa_candidates` leaves those ids out, so a skipped draft can never come back as an extra and be bought in a
later window, live included, that day. If the record can't be written or read, full auto approves nothing that pass (fails
closed). A new panel day starts clean. A bet in a skipped window is no longer fed to the open-slot skip evidence
(`fa_slot_skips`).

**A skipped window can earn its way back (review fix).** Each skipped bet is also tracked on paper: once Kalshi has settled
every leg (`timing_skip_settle`, run in the autopilot tick) it gets a result as if held to the end, after fees, and joins the
window's evidence in `_timing_load`. Nothing is bought for this. The shared gate then judges loosening 1 to 0 on the same
42 day / 40 bet / 70-30 / bootstrap rule, using the real rows from before the skip plus the paper rows since.

**Known limit.** The paper rows are held-to-end results, while real rows use `pl_real` (what the bet really made, sales
included), so the two are not measured the same way. A fair read for "should we reopen this window", not an exact one. Undo and
Reset still work at any time.

**Off switch for the code.** With `TIMING_LIVE = False` it is a true no-op: nothing is registered, `fa_timing_skip` returns its
input, and a leftover saved `timing:*` value is ignored (never blocks autopilot). The earlier "Buy timing suggestion" card line
stays; with the step on it no longer says "nothing was changed".

Pause, the caps and rule 8 are untouched. No new order code.

Tests: `t_autopilot_timing_skip.py` (default on, bounds, names merge, loader span and filters, one step for a losing window and
none for winning, holdout-disagree, thin or short data or "live", remove-only skip with unchanged stakes, fail closed, no-op with
`TIMING_LIVE` False, undo, freeze, call sites), `t_autopilot_timing.py` (updated for the live step).

The closing-line value path (`_fal_clv_for`, from the skipfilter and CLV work) gives a timing window no evidence: its rows carry no hours-before-start window, so they cannot speak for one. A window is skipped only on its own timing evidence.
