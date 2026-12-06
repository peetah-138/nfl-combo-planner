# Account read resilience: keep the combo record when only the balance request is throttled (issue #168, MONEY-GATE)

**Section:** Reliability and rate limits (Kalshi account reads), Spending caps

**Why.** An account read is four requests (fills, settlements, positions, balance). The balance request is last, so a 429
on it threw away three good reads, and for the next seconds every cap check, standing-orders pass and panel sizing failed
closed straight from the shared cooldown ("none posted until it can be"), about 12 times an hour on the live Air.

**What changed (spending-cap check only).**
- `_fetch_account`: when only the balance request fails with a transient error (429, 5xx, timeout, dropped connection) after
  the in-line retries, the read still FAILS for every caller exactly as before (no bets, no balance, the same note, the
  same shared cooldown on a 429, `ACCT_FAIL["step"] == "balance"`). The only difference: the fresh combo record is kept
  aside in `ACCT_PARTIAL` (never in `ACCT_CACHE["value"]`, so no balance consumer ever sees it).
- `cap_bets` (the one rule for every cap: combos, ideas, Buy straight, killer deals, standing orders) may use that record
  when its own read failed, and only when ALL of these hold (`acct_partial_bets`): the switch is on; the record is at most
  `ACCT_PARTIAL_AGE` = 20 s old on BOTH the monotonic and the wall clock (measured from when the read began; the monotonic clock stops while the Mac sleeps, the wall clock does not; a negative or NaN age is refused); the key ID
  is the one the read actually used; every combo's legs were read (else nothing is kept, a left-out combo would under-count
  spend); and nothing has written `ACCT_CACHE["at"]` since. A buy, sale, hedge or any newer read writes it (`_AcctCache`
  drops the record on any write to "at" or "value", and a write while the read was running keeps nothing), so a record can never hide money that moved after it was read.
- It only wins when it is fresher than the old fallback (the last good read, still accepted up to `CAP_READ_AGE` = 120 s,
  unchanged). So it never accepts anything older than the rules already did; it replaces an older view of spending with a
  newer one. Past 20 s, or on any doubt, `CapUnknown` as before.
- Switch: `acct_partial_cap_read` (shared_flag; Settings file or CFG; on unless turned off). Off = the old behaviour
  exactly. Ships on because it can only substitute a fresher spend record for an older one; it opens no new data path and
  changes no size, price or bar.

The shared cooldown starts at once on a balance 429, before the record is assembled; an error while assembling it still
comes back as the usual failed read (`_fetch_account` wraps `_fetch_account_read`).

**Deliberately not done.**
- No balance cache or haircut for sizing: `sizing_base` already accepts a cached balance up to 600 s old
  (`fetch_account(max_age=600)`), so a 20 s balance copy adds nothing, and a haircut balance would lower the saved sizing
  base (`sizing_base` keeps it) so it is not tighten-only in effect. Panel sizing still fails closed on an unreadable balance.
- No change to dedupe: background reads already share one read (`_ACCT_FLIGHT` lock plus the 60 s cache), so six callers
  send four requests, not 24 (`t_kalshi_ratelimit_paths.py`).
- Selling paths, the cooldown length, retries and the live loop's bypass are untouched. Each engine copy (E, H, A) has its
  own record, like its own `ACCT_CACHE`.

**Tests.** `t_acct_partial_cap_read.py` (51 checks): read unchanged on a balance 429, reuse inside the age (also in the
cooldown with 0 requests), expiry at 20 s and negative age, invalidation (buy/sale zeroing, newer read, changed key ID,
no key ID), unread combo, fresher-only rule and the 120 s fallback unchanged, sizing not helped, kill switch (CFG, the
shared file, flipped after keeping, default on), auth and non-transient errors not partial, a good read keeps nothing,
no `$` printed. Also run: `t_kalshi_ratelimit.py`, `t_kalshi_ratelimit_paths.py`, `t_pr919_nits.py`,
`t_release164_followups.py`, `t_leg_misses_followups.py`.
