# Sell-decline log (record-only)

**Section:** Selling (Smart Sell learning). **This is record-only: nothing reads it to decide any sell, hedge, buy or
full-auto step.** It exists so later, separately approved work (the sale bar) has the missing half of the record.

- `sell_log` (history file) gets two nullable columns, `mins_left` (minutes of game left, from the sport's period
  length and the cached score's share left) and `lead` (the pick side's score minus the opponent's), written beside
  every sale after the normal insert. Older files are migrated with `alter table`; old rows stay NULL. A failure writing
  them never touches the sale row. Combos use the live leg with least time left.
- Offers Smart Sell declined go in a separate file, `combo_sell_declined.json` (git-ignored by `combo_*.json`):
  `smart_sell_singles` records a hold where a bid existed and no rule fired, and `log_decision` records every
  "skipped" decision that carried an offer. Row: time, ticker, kind, offer, cost, chance, why, `mins_left`, `lead`.
  Combo holds with no reason are not recorded (combos only reach the log once a reason fires).
- Bounded: one row per bet per 5 minutes (`SELLDEC["gap"]`), at most 300 rows, rows older than 30 days dropped.
- Safe: scores already in memory only (no network); the write is wrapped in try/except; its own short lock is never
  held while an order is placed. A saved file that cannot be read (or is not a record) is left exactly as it is and
  nothing is written over it (`_sell_declined_raw`, the #665 pattern).
- Consumers: `sell_declined_view()` in `analytics()["sell_declined"]` only (count and last 5 rows).
- Test: `t_selldecline.py` (columns filled, failed context or write never affects the sale, dedupe, cap, pruning,
  damaged file untouched, only logging and analytics mention the record).

ROADMAP: the sale bar (skip-only) can use this record once 20+ finished sales per league exist; needs Pete's opt-in.
