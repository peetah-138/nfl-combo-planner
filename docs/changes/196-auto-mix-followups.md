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
- **Leaving a league out is a tightening and stays unpaced.** The 60-bet minimum in `_excl_out_ok` is counted as it was before this
  change (all rows), and the bootstrap itself still decides. (An earlier draft counted only bets after the key's last step; that held a
  tightening back, so it was reverted and the original "never paced" test restored.)
- **The two loosening locks see each other.** Autopilot allowed one unjudged loosening at a time (`_ap_loose_busy`) and the loss guards
  one trial per league (`lgu`), without knowing about each other. Now a loss-guard loosening waits while any autopilot loosening is
  unjudged (ignored while full auto is off), and an autopilot loosening waits while a loss-guard trial is still being watched. A trial
  holds autopilot for at most 14 days from its start (`LGU_BLOCK_MAX`, the autopilot's own judging age), so a trial the weekly run can't
  judge (guard frozen, league out of season, results unreadable) can't block autopilot forever; it still holds the loss guards' own
  loosening of that league until they judge it. A trial with no readable start time, or an unreadable `combo_knobs.json`, still blocks
  (fails closed). Each side reads the other's saved file directly (no lock, so no deadlock). LOOSENING only, at the look and again at the
  write; tightening, Undo, reverts and verdicts are never held. The status card says which kind of wait it is: another autopilot
  loosening, a loss-guard loosening still being checked, or "the loss guards' saved numbers can't be read". When the loss guards' weekly
  run skips a league only because of an autopilot loosening, its note says that instead of "you changed a setting".
- **Tests that catch the surviving #987 mutants:** the Bonferroni divisor tested across a sweep of bet counts and win rates (not only the
  60-bet bar), the old Kelly formula where a loss is not a whole dollar (0.6 vs 0.3), and the quiet-brake check at the look only and at the
  write only (`tests/suite/t_auto_mix_followups.py`).

**Known limits.** The Kelly re-measure uses the same real-bet window the gate uses (`FAL["days"]`). The cross-system lock reads each file
straight from disk, so it is as fresh as the last save of the other side.
