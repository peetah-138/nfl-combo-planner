# Strict read freshness

**Section:** Fair prices and data (account read)

Two fail-closed gaps from the Release 162 reviews. Both only make strict overlap reads (full auto's extras, killer deals) stricter; the display lists are unchanged. Nothing here buys, sells or moves money.

- **A stale singles snapshot is no longer a clean read.** `_overlap_singles(strict=True)` used to accept any memory that had been filled once (`seen`). It now also needs the memory to have been filled from the account within `CAP_READ_AGE` (120 s, the same bound every cap check uses). `SINGLES`/`ACCT_POS` carry a new `read_at` stamp, set only where the account was really read (`_fetch_account`, `open_singles`). A separate stamp is needed because a buy or sell zeroes `at` on purpose (so a game stays counted right after a buy) and that must not read as "stale". No stamp, or older than 120 s = the read raises ("open singles read is too old"), so `game_exposure(strict=True)`, `overlap_games(strict=True)` and `_fa_overlap_read` treat it as unreadable and every extra is skipped. Lenient callers still get the last items.
- **`_overlap_base` has an age check for strict callers.** `_overlap_base(strict=True)` returns None (unknown) when the cached balance read is older than `CAP_READ_AGE` or was cleared (`ACCT_CACHE["at"]` 0, also a hub held-back copy). `overlap_games(strict=True)` then raises "no balance for the sizing base", and `killer_overlap` fails closed. Full auto calls `cap_bets()` first each pass, which refreshes the read, so a healthy pass is unaffected. `_overlap_base()` without `strict` is unchanged.
- **Hub-path warning tests.** The one-time console line when `_fetch_account` takes the hub path with nothing seen is now tested for the urgent and fresh reads (flag passed to the hub, exactly one warning, answer unchanged) and for silence once the singles were read.

Before and after, exact values (`t_strict_freshness.py`): singles read 121 s ago, strict raises (before: returned both singles); 119-or-60 s ago, unchanged. Balance read 121 s ago or cleared, strict base None (before: 50.0 on the test fake); 60 s ago, 50.0 as before.

Review fixes: `open_singles` reusing a saved positions copy (up to 300 s old) keeps that copy's real read stamp instead of stamping now, and a strict singles read judges the stamp of the source it returns: SINGLES' own stamp when SINGLES has items (stale items are refused even if positions were read more recently), the newer of the two only when SINGLES is empty. Both only stricter or equal.

Tests: `t_strict_freshness.py` (new); `t_fullauto.py` and `t_acct_failclosed.py` fixtures now stamp a fresh read.

ROADMAP: none
