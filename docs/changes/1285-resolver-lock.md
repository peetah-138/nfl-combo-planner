# Recorder resolvers no longer hold the history lock for a whole-table scan (issue #1285)

**Section:** Fair prices and data (crypto and Solana/XRP recorders), Account reads

Found in the release 202 review. `cryp_resolve` and `calt_resolve` asked "which closed markets have no answer yet" with one query over the
whole recorder table (`close_ts < now`, anti-join on the answers, `group by ticker`) through `store_rows`, which holds the shared history lock
(`_SLOCK`) for the whole read. On a full 4M-row `cryp_tob` that was about 2 s every 10 minutes (and about 1 s on `alt_tob`), and every
money-path history write (`store_x_strict`) waited behind it. Recorder and measure only; no money-path behaviour changed.

- **`rec_unresolved(tob, res, wm, now, limit, horizon)`**: the one reader both resolvers use. The recorders only write rows for markets closing
  within `horizon` seconds, so a market closing at or after the resolver's own mark `wm` has a row at or after `wm - horizon - 1 h`. The read walks
  that window on the existing `ts` index in `REC_SLICE` (6 h) pieces, one short query and one short lock hold each, and never looks back more than
  `REC_LOOKBACK` (7 days; the resolver marks anything over 3 days old either way). No new index, so nothing to build on an existing 4M-row file
  at startup (an index build would itself hold the lock for seconds). Same markets, same oldest-first order, same limit as the old query (tested
  against the old query on a random world).
- **`rec_advance(...)`** and `CRYP["wm"]` / `CALT["wm"]`: the in-process resolved-up-to mark. After a pass it sits at the oldest market still
  unanswered (so an unsettled market is asked again until it settles or is marked void at 3 days), at the last close of a full pass, or an hour
  under now when everything is answered (margin for a late row). Never moves backwards; reset when the tables are opened; a restart starts
  from the 7-day lookback.
- **Balance request count (#1275 follow-up):** `_signed` now notes `GET /portfolio/balance` in `bal_req_note` too, so the pots read, the transfer
  check and the friend key check show in the hourly "balance requests this hour (sent/429)" line under `other`. Counts only; the answer is
  returned untouched.
- **Report tools:** `tools/crypto_rec_report.py` and `tools/altcrypto_rec_report.py` no longer load every recorded row into memory. `mark_rows_sql`
  keeps, in SQL, only the rows `pick` can ever choose (settled markets, within 90 s of the 60/30/10/5 minute marks), streamed through the cursor.
  The entries and verdict are identical (tested against loading every row).
- Settings wording: "the app's own price estimate" instead of "the fair-price model" on the Solana/XRP recorder switch.

Tests: `tests/suite/t_recorder_window.py` (oracle against the old query, slice bounds and ts-index plan, mark behaviour, both resolvers end to end,
`_signed` counting, report equivalence, wording, and mutants for each guarded rule).
