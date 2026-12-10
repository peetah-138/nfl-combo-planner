# Post-181 follow-ups (issue #258)

**Section:** Chooser (graduated) and live recorder

Small non-blocking follow-ups from the release-181 reviews. No decision, gate or threshold changes; no dollar amounts shown or stored.

## Sell and approval path (one line)

- `chooser_grad_act_ok` now sets `FA_PASS["fc"] = None` right before it calls `_fa_check_pass`, so Full auto's on / brake state is read fresh for every act-time check (the hold-veto's check and the trial approval both go through it) and never comes from the candidate loop's remembered copy, which could be up to 30 seconds old. The line is inside the function's existing try, so a failure still returns "refuse" (fail closed). `_fa_check_pass`, `_fa_pass_begin` and `_fa_pass_end` are unchanged; in effect the act-time check no longer uses the loop's cache (the cost is one Full auto read per candidate, as outside a loop).

## Display counts

- The console line (`chooser_grad_line`) and the "trial actions" words in the chooser's explanation now read `chooser_grad_count()`, the same locked count the budget uses, instead of adding `acts` and `pend` by hand.

## Live recorder (measure only; same rules: no money lock, never starts the shared cooldown, never writes PRICE_SEEN / BOOK_DEPTH, drop-oldest bounded queue, at most 30 calls a minute)

- **Doubleheader names.** `_LR_EVENT` accepts an optional game number after the two teams (`...NYYBOSG2`, `...NYYBOS2`); the teams are still the letters before it.
- **Aliases per league.** New `lr_alias(code, abbr)`: NFL aliases (WSH/WAS, JAX/JAC, LAR/LA) apply only to the NFL, AHL's only to the AHL, in `lr_game_of`. (`tools/live_q_stack_report.py` still applies both everywhere; it is an offline report and was left alone.)
- **Rotating coverage.** `lr_poll` keeps a cursor into the sorted ticker list (`LR_ST["cur"]`), reads up to 100 from it, wraps at the end, and moves it only after a good read. With a steady list every market is reached within ceil(n / 100) good polls; when the list grows or shrinks, a ticker inserted ahead of the cursor is picked up on the next wrap; a failed chunk is tried again. Call rate unchanged.
- **One connection.** The batch and single reads use a recorder-only `requests.Session` (`_lr_http`, public reads, no keys), so a read every 2 seconds reuses one TLS connection. Any failure closes the session and the next read builds a new one.
- **Starts on its own.** In `combo_watcher.py`, `E.lr_start()` is now outside the "history off" try, in its own try (logs "live recorder off" if it fails), still only when not the Pi backup.
- **File size.** `lr_vacuum` runs at the end of the hourly prune (writer thread only; the collector and the sell path never see it), at most once per 6 hours (`vacuum_every`), only when the free pages are at least 64 MB (`vacuum_min_mb`) and a quarter of the file. New files are made with incremental auto-vacuum (`lr_db` sets it before turning on WAL; afterwards the pragma does nothing) and are trimmed in about 20 MB slices; an older file is converted once with a full VACUUM (skipped unless the free disk is at least twice the file). The recorder file also gets `journal_size_limit` (64 MB) so a failed checkpoint cannot leave a live-size WAL, and `lr_stop` closes the recorder's session. The queue keeps dropping oldest while the writer is busy.

## Tests

`tests/suite/t_post181_followups.py` (new): the fresh read inside a loop (brake seen at once, unreadable refuses), display counts, doubleheader names, aliases per league, cursor coverage over 250 markets (also with a changing list, after a failure, wrapping), session reuse and reset against a stub server, watcher start placement, vacuum on old and new files, interval and size guards, and a source scan that the new code touches no money lock or price cache. `t_post180_cleanups` (the loop no longer caches the act-time read) and `t_live_recorder` (session seam, watcher text) updated.
