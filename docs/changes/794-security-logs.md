# Console logs carry the fact, not the amount (issue #794)

**Section:** Logging (no behaviour change; no buy, sell, size, gate or cap touched)

Follow-ups from the release 157 security review. The Results error path was already fixed in #802.

- `hedge_honest_rows` logs `hedge honest rows: read failed: <ErrorType>`; the exception message is no longer printed.
- The pot balance line (`note_pots`) logs which pots Kalshi listed ("Kalshi balance by pot: index 0, index 1 read (amounts not
  logged)"), once while that set is unchanged. Settings › Money › Kalshi balance by pot still shows the numbers (`kalshi_pots`).
- The `insufficient_balance` line logs the pot and whether the shortfall was in total or in that pot, with no amounts. The
  plain-words answer to Pete's screen still carries them (unchanged).
- Pot-move log lines (sending, result, cleared by you) no longer print the amount; `combo_pot_moves.json` still records it.
- The watcher's start-up line is "Kalshi OK: N live combos, balance read" (the setup wizard and installer still match "Kalshi OK").

Left alone: log lines with no amount; prices and per-bet figures on sales, which are not account balances.

Tests: `t_logs_noamount.py` (new); `t_buyfunds.py` and `t_pottransfer.py` updated to expect the redacted lines.
