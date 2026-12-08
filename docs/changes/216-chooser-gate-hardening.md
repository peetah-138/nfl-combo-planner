# Chooser gate hardening (follow-up to releases 174 and 175)

**Section:** Selling and hedging (Full auto). Hardening only: the chooser's live SELL, CUT and HEDGE become harder to qualify and harder to
fool. Nothing new is switched on. No dollar amounts anywhere in this note.

**What it fixes (six items from the release-175 money and security review).**

1. **The CUT record measures the group live acts on.** Live CUT is skipped wherever a loss rule is ready or triggered, but the record also
   counted those moments, so small steady "the chooser would cut now, the rules cut later" episodes inflated CUT's t. The refresh now drops
   a CUT row whose recorded chance was already at or under the league's own loss cut-off (the higher of the cautious default and the
   league's learned loss cut, so it can only drop more). A row with no recorded chance, or a league with no cut-off read, is dropped
   (fails closed). Rows the chooser really acted on are never dropped. It works on old rows too, so no schema change. Known limit: the
   plain stop-loss switch is not covered, only the learned and default loss cut.
2. **A CUT never takes a lowball offer.** HOLD's value can be negative, which made the CUT line about zero, so any offer cleared. The line
   is now never under a floor: the typical live discount times the chance times the payout times the combo haircut. Applied in the pick
   AND in the recheck on the real offer. No floor (unknown chance or payout) means no cut.
3. **Full-slate and frozen tickets are left out of every gate.** `chooser_live_refresh` skips the held frozen tickets and every market of
   every full-slate claim (any state, so settled old weeks too). If the identity cannot be read, nothing goes live (fails closed).
4. **At least 3 different days of evidence.** SELL, CUT and HEDGE each need episodes whose first row falls on 3 or more distinct local
   dates, per league per action, on top of the existing counts and t bar. This is a floor, in plain terms: one big Sunday can no longer
   qualify a league by itself. It lives in the live layer (`min_days`, `CHOOSER["live_days"]`), so the shared evidence bar and PR A
   behavior are unchanged (the default is 0 days).
5. **The money switches read a malformed value as OFF.** `shared_flag(key, strict=True)` for `chooser_shadow`, `chooser_live`,
   `chooser_cuthedge`, `fullslate` and `slate_alloc`: only true, "true" or 1 is ON; text "false", 0, empty, null or a list is OFF. A
   missing key still uses the saved default (and a malformed saved default is OFF). Other switches behave as before.
6. **The full-slate failure log keeps no raw exception text.** It writes the type name plus at most 80 characters of the message with
   digits removed (`_short_err`).

**Notes for readers.** Chooser actions share the daily automatic-sale cap with every other automatic sale. Only HEDGE checks Full auto's
brake, room and slots; SELL and CUT do not.

**Tests.** `t_chooser_hardening.py` (new), plus fixture updates in `t_chooser_cuthedge.py`, `t_chooser_live.py`, `t_chooser_shadow.py` and
`t_slate_alloc.py` for the 3-day floor and the strict reads. A mutation script (40 mutants) breaks each rule in turn; every mutant is caught.
