# 183: small follow-ups (UI, logging, cache bookkeeping)

Three small non-money nits. Nothing here buys, sells, sizes or changes a setting. No version bump.

- **A score toast no longer wipes a celebration toast.** The SPA has one toast slot. The win, Clean sheet and streak toasts now hold it (`celebHold` in `common.js`) for their wait plus their showing; a 6 s score toast that arrives inside that window waits until it ends (`celebWait`) and is then shown, unless the page is hidden. Other toast kinds are unchanged.
- **"No notifier" is logged once per loop per process**, not every ~10-minute round (`note_no_notifier`). The Settings flag still turns on at the first call.
- **`ACCT_CACHE` bookkeeping.** `clear()` now sets `at`/`value` first and then deletes the other keys, so a reader never sees an empty cache. `pop`, `popitem`, `setdefault` and `del` also count as a write and drop the partial combo record, like `clear` and writes to `at`/`value`. Cache housekeeping only: no read, cap, price or order decision changed.

Tests: `t_nits_183.py`.
