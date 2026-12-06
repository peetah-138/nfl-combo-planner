# Two small safety nits on the partial account read (issue 178)

Both are tighten-only: they can only make the app drop a saved record sooner, never keep one longer. Nothing here buys, sells or sizes anything.

- **Clearing the account cache now clears the partial record.** The partial cap-read record (release 168) was already dropped whenever the account
  cache's time or value was written, but emptying the whole cache (`ACCT_CACHE.clear()`) skipped that. It now drops the record and counts as an
  account write and leaves the cache in its starting state (never read), so a stale partial read can never be reused after a clear. Nothing in the app calls it today; this closes the hole for later code.
- **Test for the gap race (release 960 hardening).** The code already checks the account-write counter a second time right after saving the record,
  in case a buy or sale stamps the cache in that tiny gap. No test forced that exact order (write first, then the record is saved). The new test does
  and proves the record is dropped, the read still fails, and the cap check fails closed. No code change for this item: the test only pins what the
  code already guarantees.

Test: `t_acct_partial_cap_read.py` (new checks 6o, 6p, 6q). No version bump; no money figures printed.
