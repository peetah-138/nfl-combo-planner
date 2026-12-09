# The chooser gets a real price to compare with (evidence probe)

**Section:** Behind the scenes (measurement)

Record only. Nothing is sold, accepted, sized or priced differently by this change.

**The problem.** The per-combo chooser only gets a bid when a real Kalshi offer is on hand, and a real offer is only asked for when the
combo's estimate clears the old smart-sell bar. A combo at about a 21% win chance never clears it, so every row said "holding: no real offer
or hedge to compare with", the chooser could never say SELL or CUT, no row could ever be scored, and no league could qualify.

**The fix.** `chooser_offer_probe` runs once per auto cash-out pass, just before `chooser_cycle`, and asks Kalshi for ONE price on ONE held
combo that is in play and due for a row. The answer fills `bid_c` and `slip` on that row (`_chooser_inputs(..., probe_ok=True)`, passed only by
the record-only `chooser_cycle`), so `chooser_resolve` can score it once the game settles. `rules_did` stays HOLD: the old rules never saw it.

**Is a request a pure read? No.** Verified in the code and in Kalshi's docs (create-RFQ and rate-limit pages):
- Creating a request is a write that market makers can see, and it is in the same write bucket as orders. Kalshi notes that creating a
  request "can cost more for accounts that create a large number of RFQs and rarely accept a quote", which is why the probe is throttled hard.
- It commits Pete to nothing: a price becomes a trade only when the requester calls accept, which the probe never does. The probe also
  deletes its own request as soon as it has read the quotes, so nothing stays open for a maker to fill.
- The normal `get_cash_offer` first deletes every open request of Pete's on that market and teaches the learned discount. Probe mode
  (`get_cash_offer(t, probe=True)`) does neither: it reads Pete's open requests and aborts without sending anything if any exist, never
  writes the offer to `MINE["cash"]` and never calls `note_discount`.

**Where the offer lives.** `MINE["ch_probe"]`, never `MINE["cash"]`, so Sell now, the plan, the nudge and every sale loop cannot see it.
Only the record-only cycle reads it. The live pickers (`chooser_live_pick`, `chooser_cut_pick`, `chooser_hedge_pick`) and `chooser_recheck`
are unchanged and still see real offers only. The per-league gates (`chooser_live_gate`, `chooser_cut_gate`, the hedge gate), the daily
cap, Pause, hands-off and Auto cash-out are untouched.

**Limits (`CH_PROBE`).** One probe per combo per 10 minutes, one per pass, 15 an hour in all; it also uses the existing `real_ask_gate`
(switch, one a minute per combo, hourly caps, back-off) and records itself with `real_ask_note`, and it waits whenever real sale asks have
used all but 20 of the hour's 60 (or all but 5 of a combo's 20), so real sale asks keep their room. It skips when the pass has under 40 s
of budget left, during a 429 cooldown or a restriction, on Pause, on the backup copy, for hands-off, tap-in-progress, in-sale, unsure,
frozen full-slate and not-in-play combos, and when a real offer is already held for the combo.
Worst case with N in-play combos: min(N / 10 min, 1 per pass, 15 an hour) probes, each about 6 to 8 requests (open-request read, create,
3 or 4 quote reads, delete).

**Switch.** `chooser_offer_probe` (Settings, default on, strict shared read, needs `chooser_shadow`). Off = rows without a bid, as before.

**Tests.** `tests/suite/t_chooser_offer_probe.py`, with mutants for each guard.

**Follow-up (not here):** once a league qualifies, the live SELL/CUT pickers still need a real offer on hand; letting a probe nominate a
combo for the existing re-ask-and-recheck path is a separate, Opus-reviewed change.
