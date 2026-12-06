# Leg-miss quote logging (issue #168, measure only)

**Section:** Fair prices and data (history file, next to the leg-miss report)

`tools/leg_miss_report.py` (#953) printed `NO_DATA` because nothing recorded how many leg misses a quoted combo allows. The `quotes` table of the history file now has a nullable integer column `allowed_leg_misses`, which is the column name the report already reads (no change to the tool).

- **Migration:** `store_open` runs `alter table quotes add column allowed_leg_misses int` (failure or "duplicate column" is ignored), then checks `pragma table_info` and sets `STORE["miss_col"]`. Additive and safe on existing databases; old rows stay NULL; opening again is harmless. If the column cannot be added, `store_quote` falls back to the old insert so no quote is lost.
- **Value:** `store_quote(..., misses=)` writes the count only when Kalshi's answer explicitly carried it: the quote's own field, else the combo market's answer (`combo_market_refused` calls `note_seen_misses`, a bounded process-only dict `SEEN_MISSES`; `quote_misses` picks the value in `get_offer`). A missing, null, unreadable or junk value is NULL, never assumed 0. Collections carry no field until Kalshi's Dec 10 rollout, so rows are NULL until the market payload says it.
- **What gets recorded:** only quotes that reach `store_quote`, which are combos the #910 guard already allowed. Today that means an explicit 0 (or NULL); a 1MISS quote is refused before it is priced, so the report keeps saying `NO_DATA` until a separate, Pete-approved change lets a paper study see priced leg-miss quotes. This change only prepares the column.
- **Unchanged:** which combos are bought or refused (#910 refusal, unknown-field refusal, 429 handling), pricing, sizing and selling. Nothing reads `SEEN_MISSES` or the column in a decision. No new switch, no automatic money movement, no dollar balance printed.
- **Tests:** `t_leg_miss_logging.py` (old-db migration and idempotence, value written, NULL otherwise, report reads the column, refusal behavior unchanged, only bookkeeping reads the new names).
