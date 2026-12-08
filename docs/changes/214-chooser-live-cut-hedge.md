# Per-game cut and hedge decisions go live in Full auto (chooser PR C)

**Section:** Selling and hedging (Full auto). This is a money-gate change: it can sell a held combo below what was paid, and it can buy a
hedge, on its own. No dollar amounts anywhere in this note.

**What it does.** PR B let the chooser's SELL verdict act. PR C does the same for its CUT (a sale under what was paid) and HEDGE verdicts,
each behind its own evidence record, so a league can be live for SELL and still learning for CUT or HEDGE. Settings switch "Per-game cut
and hedge decisions (Full auto)" (`chooser_cuthedge`, default on, meaning evidence-gated live; registered everywhere `chooser_live` is: the
shared keys, the watcher's synced and settable keys, the settings payload, both Settings pages). It also needs the record-only rows switch
(`chooser_shadow`): every live action must leave an evidence row, so with no recording nothing acts (fails closed, and the Settings line
says why).

**The evidence gate, per action.** `chooser_live_refresh` now reads each action's own scored in-play rows (`live=1`, the chooser said that
action) and runs the shared `chooser_gate_rows` per league: SELL as in PR B; CUT on the same bar; HEDGE on the strict bar (at least 30
settled comparisons and t >= 3, `KNOB_EVIDENCE_STRICT`), because a hedge adds exposure. Results sit in `CH_LIVE["by"]` (SELL) and
`CH_LIVE["act"]` (CUT, HEDGE). `chooser_live_gate(league, now, action)` reads memory only and fails closed on no read, a read older than 6
hours, an unknown league or action, or any verdict but QUALIFIES. The default arguments of the gate function are byte-identical to PR B.

**CUT.** `chooser_cut_pick` (memory only) wants: the switch, Full auto, not the backup copy, the league's CUT gate, a game in play, no hedge
on the combo, `combo_decide` saying CUT (the bid is under what was paid and cutting beats holding by more than 5 cents per contract, a
tie holds) and a gross line. It is asked only in the profit-rules loop of `auto_sell_now` and only where NO existing loss rule is
involved: a stop-loss or learned loss cut that is ready or has triggered (`sl_ready`, `cut_ready`, `cut_trig`; a loss rule that is only configured but not triggered does not block it) keeps the combo, so there
is never a double act. The 90-second ask throttle and the selling mark apply as for any sale. The candidate (why = "chooser cut") then goes
through the normal path after `chooser_recheck(..., "CUT")` re-reads everything on the real offer: switch, Full auto, the CUT gate, no
hedge, the whole position, a young real offer, a fresh score and a two-sided book on every open leg, CUT still beating HOLD by the margin on
the real net bid, and the net really under what was paid. Like PR B it gets ONE try and no Flexible price (`_CASH_CTX.one`), and it is not
turned into a guarded stop-loss tag. Its purpose is "chooser cut", so it never counts as the learned loss cut, and it is listed as a
protective exit for the sale bar.

**HEDGE.** `chooser_hedge_pick` is the same shape on the HEDGE gate. `chooser_hedge_act` then places ONE immediate-or-cancel order
through `place_hedge` (never retried, a partial fill is not topped up, an unknown result is marked for a look) only after re-reading every
guard: the switch, Full auto, the strict HEDGE gate, hands-off, Pause, the daily cap, no cash-out or hedge already running, Kalshi
accepting orders, buying not restricted, the auto-hedge setting, no hedge yet, the existing hedge guards (fresh score, 3 or more
confirmations), a fresh two-sided price on the hedge side, the hedge covering the whole position, never costing more than the original
bet nor the hedge cap, a game in play with a two-sided book, Full auto's own limits (not braked, money room today, free money, an open
slot), the whole position confirmed on the account, and HEDGE still beating HOLD by the margin on the fresh price. The daily cap counts a
hedge (`sold_today` already counted "hedged" results). A combo with any hedge on record (or an unknown hedge) is left to the rules: no second chooser hedge, no chooser cut and no chooser sale on top of a hedge (`_chooser_hedged`, in the picks and in `chooser_recheck`).

**What a live action writes (evidence integrity).** `chooser_did_note` writes, for each of "chooser sell", "chooser cut" and "chooser
hedge", a row saying the rules HELD, with the chooser's own action as would_do, `acted=1` and the real value per contract (the real net
for a sale, what the hedge locks in for a hedge). It replaces the bet's earlier model row in the gate, so real losses reach the gate of
THAT action: a league whose live cuts or hedges do worse than holding falls out of QUALIFIES for it alone. The next-rules-action lookups
and the sale bar's evidence queries leave chooser cuts out.

**Hedge outcomes.** `place_hedge` now exposes the count Kalshi says filled (`_HEDGE_FILLED`, set before the save, so a failed save still shows it). The chooser logs result "hedged" (with the acted row, valued on the filled share) only for a check-mark with a fill count. A check-mark with no count, or an unknown outcome (the order may or may not have filled), logs "hedge check": it counts toward the daily cap (`sold_today` now counts "hedge check") and hands the combo off, but writes NO acted row, because the fill is not known. A refusal or no fill is "hedge failed". The existing guarded auto-hedge already logged "hedge check"; it now also counts toward the cap, a small tightening (an unsure automatic hedge uses up one of the day's slots, as an unsure sale already did).

**Settings switch note.** An unreadable settings file falls back to the saved default (on); the evidence gate and `chooser_on` are what fail closed.

**Not done here.** Full-slate and frozen tickets are excluded as in PR B. No double down. The chooser's HOLD verdict still never vetoes a
rule. A hedge whose fill is unknown leaves no acted row (see Hedge outcomes); the combo is still handed off.

Tests: `tests/suite/t_chooser_cuthedge.py` (per-action gates, the strict HEDGE bar, the refresh, the picks, the CUT recheck, the live CUT
path with every trading call faked, the HEDGE order with each guard checked on its own, a cancelled first accept not retried, record-only
rows off, a gate not passed, a gate older than 6 hours, a frozen ticket, an armed loss rule, a league live for SELL only, acted rows, the
Settings line, the switch registered everywhere). Mutation script run: every mutant caught.
