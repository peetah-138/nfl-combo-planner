# Shadow readers stay out of the account reads' way (issue #168)

**Section:** Kalshi rate limits (measure-only shadows)

On the Air, Kalshi answered the account reads (balance, then spending cap) with 429 about 12 times an hour, which made standing orders, full-auto extras and panel sizing fail closed. The measure-only shadow readers also hit Kalshi's public `/markets` from the same machine, uncoordinated with the account-read cooldown (`ACCT_COOL`).

Now the nonsports shadow (`nss_run`, Bitcoin and gas) and the Polymarket shadow (`pm_shadow_pass`) skip their pass while `ACCT_COOL` is active and try again next cycle (no request, no row, no error log). Before each Kalshi read they also wait a bounded random 0 to 5 seconds (`SHADOW_JITTER_MAX`, `shadow_jitter()`), with no lock held (not the odds lock, not the history-store lock), and re-check the cooldown after the wait. Both helpers are in the engine (`shadow_cooling`, `shadow_jitter`); an older engine without them runs the watcher pass as before.

Shadow-only: no account read, order, sizing, spending-cap or buying code changed, the two kill switches (`nonsports_shadow`, `polymarket_shadow`) still win first, and nothing prints a balance. Test: `t_shadow_stagger.py`.
