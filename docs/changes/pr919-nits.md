# PR #919 review nits: 429 backoff, rate-limit note, unreadable quote price (stricter only)

**Section:** Fair prices and data / The daily panel (money paths)

Follow-up to `release-164-followups.md`. Nothing here adds a buy, an order or a quote accept; every change refuses the same or more.

- **A held combo flagged unknown is re-read after a 429 only after `UNKNOWN_RETRY_429` (25 s) plus up to `UNKNOWN_RETRY_429_JITTER`
  (5 s) of random extra wait** (was 10 s, which sped up when Kalshi said slow down). The jitter source is `_retry_rand` so tests can
  fix it. The re-read is still skipped while `acct_cooldown_left() > 0`, and the combo stays refused until a read works.
- **A long 429 run on the fallback `GET /markets/{t}` now says so**, separately from the unreadable-field banner (`rate_limited_refused`).
  After `RATE_STREAK_N` (20) 429 refusals in a row: one console line and one push (`RATELIMIT_HOOK`, the watcher's `ratelimit_alert`,
  same plumbing as `misses_alert`) at most once per `RATE_BANNER_GAP` (6 hours): Kalshi is rate-limiting market reads, combos are
  refused until it clears. Any read that is not a 429 resets the run. Plain wording, no money amounts.
- **`get_offer` and `carry_quote` match `check_combo`**: an unreadable quote price (`ValueError` / `TypeError` on `no_bid_dollars`)
  fails closed with a clean message (`get_offer`) or no quote (`carry_quote`), and the existing `finally` withdraws our request once.
- **`_ALL_MUST_HIT` comment**: if Kalshi rewords the all-must-hit phrase, collections fail closed (refused); compare the phrase with
  the collection's `functional_description` first.

Tests: `t_pr919_nits.py`. `t_release164_followups.py` fixes the jitter to zero for its own timing check.
