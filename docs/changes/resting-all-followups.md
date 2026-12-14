# Resting sells for all positions: follow-ups

Small hardening on top of the resting sells for every in-play single (release 200, including the cash-out limit reserve and the take-down rules). With the "Rest sells on every in-play single" switch OFF nothing here applies: it behaves as it did before that change.

- **Money-path priority.** While an order or sizing read is going out (the money-path priority hold), the module now stays quiet like it does for a cooldown: no new asks, polls, re-prices or scans. Take-downs and the opposite-bet check still run, because a leftover ask can open a bet. The check is made at the start of each pass, so the module's own reads never silence it.
- **A 429 on a take-down.** The cancel's 429 now carries Kalshi's Retry-After into the shared account cooldown (before, the branch never ran, because a real 429 arrives as a refusal, not a response). After the first 429 no more take-downs are sent that pass, and the next pass starts where the last one stopped so the same ten orders are not always tried first.
- **Switch OFF is untouched.** The module's own order calls still hold the recorders as before, there is no per-pass take-down cap, no cooldown from its own 429, and a failed take-down trips at once.
