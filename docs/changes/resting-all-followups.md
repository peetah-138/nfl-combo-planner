# Resting sells for all positions: follow-ups

Small hardening on top of the resting sells for every in-play single (release 200, including the cash-out limit reserve and the take-down rules). With the "Rest sells on every in-play single" switch OFF nothing here applies: it behaves as it did before that change.

- **Money-path priority.** While an order or sizing read is going out (the money-path priority hold), the module now stays quiet like it does for a cooldown: no new asks, polls, re-prices or scans. Take-downs and the opposite-bet check still run, because a leftover ask can open a bet. The check is made at the start of each pass, so the module's own reads never silence it.
- **A 429 on a take-down.** The cancel's 429 now carries Kalshi's Retry-After into the shared account cooldown (before, the branch did run on a real 429, because the status arrives on the refusal as `KalshiRefused.status`, but it carried no Retry-After and it also ran with the switch OFF; the fix is the Retry-After, taken from the 429 response in `_order_fail`, plus gating it on the switch). After the first 429 no more take-downs are sent that pass, and the next pass starts where the last one stopped so the same ten orders are not always tried first.
- **Switch OFF is untouched.** The module's own order calls still hold the recorders as before, there is no per-pass take-down cap, no cooldown from its own 429, and a failed take-down trips at once.

## Follow-ups from the review of this change (release 200 follow-ups PR)

- **Which orders come down first (money-adjacent).** When a 429 or the per-pass cap lets only a few take-downs through, `rts_pass` now sorts the waiting orders so
  those with a hazard reason (position gone or smaller, tripped, Pause, cash-out limit used up, a switch off: `rts_down_rank` 0) go before those whose only reason is
  that their own time is up (rank 1; they also expire on Kalshi by themselves). The sort is stable, so the fair start (`rot`) still applies within each group. Switch OFF: untouched.
- **Quiet passes counted by cause.** `rts_quiet_count` keeps `RTS_ST["quiet_by"]` (`cooldown`, `balance_wait`, `balance_read`, `money_prio`) and logs the counts every 20th quiet pass, so the
  placement lost to the money path can be measured. Counts only; `rts_quiet` itself is unchanged.
- **Tests:** the per-pass `pass_429` reset, the Retry-After capture in `_order_fail` from a real 429 response, the hazard-first order and the cause counter, each with a mutant.
