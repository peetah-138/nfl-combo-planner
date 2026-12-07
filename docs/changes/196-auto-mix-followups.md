# Auto-size / league-exclusion follow-ups (issue #196)

**Section:** Full auto learning (autopilot), Selling (loss-guard stepper)

Round-3 review notes on the auto-size and league-exclusion work, plus two notes from the Release 170 profit review. Every change here only
makes a loosening MORE careful, or a put-back FASTER. Nothing new moves money by itself. Bankroll, daily cap, loss limit, streak limit,
max open bets, Pause and the master switch still bind, and anything unreadable fails closed.

**What changed.**
- **Saved Kelly numbers no longer go stale.** A bet-size multiple above Pete's size was held to the Kelly share saved when it was raised,
  forever. Now the saved numbers must still fit a quarter of Kelly on Pete's saved bankroll (as before), and once a pace of new settled
  bets (`ap_pace_n("stake")`) has come in since they were saved, or their saved time is missing or unreadable, the Kelly share is measured
  again on full auto's own settled bets and the multiple comes down to the largest one that fits it. If the bets can't be read, or show no
  edge, it is Pete's size. The result is always between Pete's size and the multiple the gate wrote: a better record never raises it.
- **A brake that fires after a loosening puts it back at once for every setting that needs the quiet record.** The check used to cover
  only `stake` and `capuse`; it now covers `excl` (a league put back in) and `pbudget` (budget share given back) too (`AP_NEEDS_QUIET`).
  It is a revert, so it is not held by the cautious-brake or day-count rules that hold a loosening.
- **Leaving a league out counts the same bets the bootstrap does.** `_excl_out_ok` compared the 60-bet minimum with ALL rows, while the
  bootstrap resamples only the bets after the key's last step that the move changes. Both now use that post-last-step window, so older
  results can't stand in for fresh ones. Skip-only; an unreadable row or time says no. (One existing test that stepped a league out 6 days
  after its last step now uses 17 days, since 6 days of bets is not 60.)
- **The two loosening locks see each other.** Autopilot allowed one unjudged loosening at a time (`_ap_loose_busy`) and the loss guards
  one trial per league (`lgu`), without knowing about each other. Now an autopilot loosening waits while any loss-guard trial is still being
  watched, and a loss-guard loosening waits while any autopilot loosening is unjudged. Both sides read the other's saved file directly (no
  lock taken, so no deadlock); a missing file is "nothing open", an unreadable or oddly shaped one is "busy". This holds LOOSENING only,
  at the look and again at the write (`_ap_loose_busy`, `lg_unlock`, `_knob_put_blocked`); tightening, Undo, reverts and trial verdicts are
  never held. `loosenlog` and `AP_LOOSE_DAY_MAX` are unchanged. Note the autopilot side applies to every autopilot loosening, so a pending
  loss-guard trial can delay one for up to the trial's 10 settled bets.
- **Tests that catch the surviving #987 mutants:** the Bonferroni divisor tested across a sweep of bet counts and win rates (not only the
  60-bet bar), the old Kelly formula where a loss is not a whole dollar (0.6 vs 0.3), and the quiet-brake check at the look only and at the
  write only (`tests/suite/t_auto_mix_followups.py`).

**Known limits.** The Kelly re-measure uses the same real-bet window the gate uses (`FAL["days"]`). The cross-system lock reads each file
straight from disk, so it is as fresh as the last save of the other side.
