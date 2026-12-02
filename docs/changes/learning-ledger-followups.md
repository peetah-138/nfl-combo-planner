#### Learning data and ledger follow-ups (#838, #844; record only)

**Section:** Learning data / history file. No buy, sell, size or gate changes; nothing here moves money.

- **#838 skip_close_fill.** A skip whose legs include a spread or a total is finished (close left empty) as soon as the fill pass sees it: those markets never get a closing price, so they no longer sit at the front of the oldest-500 window for 10 days ahead of fillable rows.
- **#838 per-source cap.** `SKIPL["src_max"]` (50,000 rows) stops one source (for example the league shadow's quote skips) from filling the table; the shared 150,000 ceiling stays. Only the full source stops writing; the others carry on.
- **#838 sb_paper key.** The skip key is now `day|tickers`, so a combo skipped again on a later day is recorded again (older rows keep their old key).
- **#844 lock scope.** `_ledger_table` serialises migrators with its own lock and takes the history lock per statement, not across the whole setup, so other history writes are not held up behind a busy file's column adds.
- **#844 ready flag.** `ledger_ok` is set only when every column exists; after a failed add the setup is retried after `LEDGER_RETRY` (5 minutes), not on every call. The per-feature flags (`sell_live`, etc.) are unchanged.
- **#844 test.** `t_ledger_race` counts the ALTERs (each column exactly once) and covers the partial failure and retry. New `t_learning_followups.py`.
- **#838 sb_paper key migration.** On first open of the table, old `["T1",...]` sb_paper skips are renamed to `day|[...]` (a clash with an existing new-key row is ignored and the old row dropped), so the 60-day re-walk does not double the evidence. Idempotent; a failure is harmless.
- **#844 retry wait.** The ledger setup's retry wait doubles per failure (5 min up to an hour), so a permanent failure logs far fewer `history:` lines.
- **Timing log.** While the ledger is still being retried, the timing record still reads ledger fees (the table's fee columns exist from the create) instead of storing 0.
- **Per-source cap.** Commented: three sources at 50,000 can reach the shared 150,000 ceiling and silence a fourth (accepted).
