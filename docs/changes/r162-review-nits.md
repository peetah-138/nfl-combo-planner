# Release 162 review nits

**Section:** Autopilot (exploration floor), Fair prices and data (account read)

Display and safety follow-ups from the Release 162 review. None of them adds a buy, a stake or any automatic money movement.

- **Explore log line only when it blocked something.** `_fal_plan` marks a starved key `dropped` only when a qualifying tighten
  (the edge-decay one too) was actually removed; only those keys go in `plan["explore"]`, so the daily "skips about N%" line
  no longer fills the 30-entry `FAL["log"]` and pushes the weekly step lines off the card. The status-card note is unchanged.
- **Unreadable row says so.** When `ap_starved` raises (a NaN pct/cut/ev), the league is still held (fail closed, unchanged),
  but the card now reads "holding: ... had an unreadable row, so autopilot makes no change to that setting until it reads cleanly"
  (`_unreadable_words`) instead of "no clear lesson yet".
- **Borrowed wording.** A borrowed (thin) setting is judged on the pooled leagues, so `_explore_words` says "of the pooled
  leagues' buys it is judged on" for it, not "of its own buys".
- **Hub path warning.** `_fetch_account`'s hub early return never sets `ACCT_POS["seen"]`; the first time it is taken with
  nothing seen, one console line (`HUB_SEEN_WARNED`) says strict overlap extras read "not loaded" on that copy. Reads unchanged.

Tests: `t_autopilot_explore_floor.py`.

ROADMAP: none
