# CLV scorecard: plainer wording and honest sample sizes (measure only)

**Section:** Full auto and autopilot > "Release 147: Buy-timing data" (follow-up to `docs/changes/clv-scorecard.md`).

Fixes to `tools/clv_scorecard.py` output found when it was run on production data. Still read-only, still counts, rates and
cents per contract only, no engine change, nothing the app calls.

- Wording: a small negative average is no longer "LOSES against the closing line". A group is "clearly behind/ahead of the
  close" only when the 95% band around its average CLV clears zero and the gap is at least 1 cent; a clear gap under 1 cent is
  called tiny; inside the band it reads "slightly behind/ahead of the close, can't tell from noise". The 95% band is shown.
- Too few is now flagged separately: CLV by closes (under 30 bets with a closing price) and net c/ct by settled bets (under 30
  settled). A group with many settled bets but few closes no longer looks too-few for net.
- Coverage: each row shows "close %" (pregame bets with a close; live buys never have one). Under 80% the row is flagged
  "close coverage uneven, CLV may be biased", and ranked lines repeat the warning.
- Column heads and a footer state that CLV is over bets with a close and net c/ct is over settled bets (different subsets).
- Unknown league, bet type and timing keep their own "unknown" bucket instead of being dropped or mixed into "other".

Tests: `tests/suite/t_clv_scorecard.py` gained synthetic cases for each point.

ROADMAP: none
