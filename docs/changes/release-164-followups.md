# Release 164 follow-ups: collection rule text, quote-read failures, 429 handling (#917 follow-up; stricter only)

**Section:** Fair prices and data / The daily panel (money paths)

Small review nits on the missed-pick guard (#912, #917). Nothing here adds a buy, an order or a quote accept; it only refuses
slightly more, withdraws more reliably and stops a transient 429 from looking like a broken field.

- **Collections: Kalshi's own rule text is a signal too** (`collection_describes_misses`, used by `collection_unsafe`). Normal
  collections say their `functional_description` "only resolve to YES if every associated market resolves to YES"; the miss ones say
  it "specifies how many selected legs may miss". A collection whose description is present, lacks the all-must-hit wording and
  mentions legs missing (or is not text) is unsafe. An absent description changes nothing (the field and the name checks decide, and
  a collection with no signal is still read as 0 until Kalshi's Dec 10 rollout). `collection_unsafe`'s docstring no longer claims
  more than it can know: it is a best-effort screen on top of the field.
- **`check_combo`: an unreadable quote price refuses.** A `ValueError` / `TypeError` from the quote's `no_bid_dollars` returns a plain
  error (nothing priced or bought) and our request is withdrawn by the existing `finally`.
- **`withdraw_rfq` waits `WITHDRAW_RETRY_WAIT` (1.5 s) before its one retry**, so a 429 on the first DELETE does not also fail the
  retry and trigger the 2-hour `mark_rfq_unsure` block.
- **A 429 on the fallback `GET /markets/{t}` still refuses (fail closed) but is not counted toward the unreadable-field banner**
  (`combo_market_refused`), and a held combo flagged unknown is re-read after `UNKNOWN_RETRY_429` (10 s) instead of
  `UNKNOWN_RECHECK` (60 s) when the last read was a 429 (`combo_legs`). A 429 is transient; only a real missing field counts.
- **The unreadable-combo push** (`misses_alert`) now says "Check the combo in the Kalshi app; the app refused to buy it." instead of
  "Claude is looking at it."
- Docs: the "(#914)" PR number in `leg-miss-followups.md` is now #917; the ROADMAP Release 164 line no longer blurs the rule that
  collections carry no `allowed_leg_misses` yet (absent reads as 0; revisit after Kalshi's Dec 10 rollout).

Tests: `t_release164_followups.py`. `t_leg_misses_views.py` had an `A and B or C` check bracketed wrong; fixed.
