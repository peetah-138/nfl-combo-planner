# One full account read shared between the two engine copies; the overlap base falls back to the sizing balance (issue #1287)

**Section:** Account reads, Full auto (money path)

Release 202 on the Air showed the FULL account read (`fetch_account`, the one that asks Kalshi for the balance) being the throttled caller:
hundreds of balance requests an hour with dozens answered 429, in both app copies. Each of the watcher's two engine copies (E, the live loop, and H,
the shadow/panel/standing-orders copy) has its own account cache, and they share only the read lock and the 429 cooldown. So when both wanted a
background read, one waited for the lock and then sent its own read anyway. A 429 on that read left the partial answer (bets in hand, balance
missing), which is what produced "full auto overlap check couldn't read open bets (no balance for the sizing base)" and "extras skipped".

- **Shared read (`acct_share_publish` / `acct_share_borrow`):** after a good full read a copy offers a private snapshot to the other copy
  (`ACCT_SHARE`, handed to both by `share_account_cooldown`). A BACKGROUND read (max_age above 0, not urgent, no `since`) in the other copy adopts
  it instead of sending its own, with the ORIGINAL read stamp (never re-stamped with now) and the positions memory it was read with. It is only
  borrowed when: the switch is on; it came from the other copy; it is younger than the caller's own max_age; it is newer than the borrower's own
  cache; no money moved (the in-process generation `ACCT_SHARE["gen"]`, bumped wherever a cache is zeroed, and the cross-process money stamp both
  unchanged since the read began); and it carries the positions snapshot. The offer and the borrowed copy are deep copies.
- **Never touched:** guard, sell and take-down reads (urgent, or max_age 0 without `since`) never borrow, never wait longer and never get staler.
  A `since` read never borrows. The retry/Retry-After, shared cooldown, single-flight, 60 s cache and balance_prio mitigations are unchanged. No
  limit was raised and no fail-closed rule loosened.
- **Overlap base (`strict_balance`):** the strict overlap/killer-overlap base still uses the account cache's balance (read within `CAP_READ_AGE`).
  When that read is partial, the sizing read's balance (`BAL_CACHE`) is also used if it is within the same `CAP_READ_AGE`, not dropped by a money
  move and not begun before the last money stamp. With several figures the SMALLEST is used (a smaller base only makes the overlap rule
  stricter). Nothing qualifying is still None and the caller fails closed exactly as before. A stale figure is never used past that bound.
- **Kill switch `bal_share_off`** (default off = sharing ON; True, junk or unreadable settings = old behaviour). Registered in SHARED_KEYS,
  WATCHER_SYNCED, the watcher's SYNCED and SET_KEYS, the Settings page toggle and the settings defaults. It governs both the shared read and the
  overlap-base fallback.
- **Measure:** the hourly account line now has a second line, "full account reads this hour (counts)": reads sent by kind (guard, since,
  background), reads shared from the other copy, overlap bases taken from the sizing read, and none in bounds, plus the busiest background callers.
  Counts only, no amounts.

- **Review fixes:** the borrow makes both deep copies FIRST, re-checks the generation and money stamp, then writes the cache and the positions memory;
  if a sale zeroed the caches during the writes, the borrowed cache, the positions memory and the singles memory are all zeroed so pre-sale
  positions can never be trusted afterwards. A guard/urgent/max_age 0 read never publishes an offer (it pays no copy cost); only background reads do
  (about 1.6 ms per 300-bet copy, measured on a synthetic list). With the switch off the offer never pings the hub (the switch is checked before it).

**What this does not fix:** guard reads (about one per live-loop tick when urgent) cannot be reduced without slowing sell checks, which is not
allowed. The borrower does not receive the other copy's pots/ledger notes. The new hourly line shows what is left after sharing.

Tests: `tests/suite/t_bal_share.py` (real `fetch_account` on two engine copies, the registration, the strict base, the hourly line, 16 mutants
including a fail-closed-when-stale one).
