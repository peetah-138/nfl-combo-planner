# 192: the winning-day toast waits its turn

UI only. Nothing here buys, sells, sizes or changes a setting. No version bump.

The SPA has one toast slot. When a win took the day from flat to profit on the same fetch, the "Day in the green" toast went up straight after the win toast and replaced it before it could be read.

- **The winning-day toast now waits behind the win, streak and Clean sheet toasts** (`dayMoment` and `dayToast` in `delight.js`, using `celebHold` / `celebWait` from `common.js`). It holds the slot for its own showing, so a score toast that arrives later waits behind it, and it re-checks when its turn comes in case another celebration took the hold in the meantime. Never swallowed, never swallowing.
- Nothing else changed: the hero glow and the one-a-day rule are as before, the text is fixed (no dollar figure counts up), and reduced motion still skips the moment entirely.

Tests: `test_delight_toast_192.py`.
