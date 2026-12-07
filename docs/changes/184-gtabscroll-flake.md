# 184: test_gtabscroll flake (test only)

`tests/suite/test_gtabscroll.py` failed once in CI (page shard 5/5, passed on rerun) with "a redraw moved the scrolled tab row (348 -> 358)" and "no whole tab in view to tap".

- **Cause: the test, not the app.** It waited fixed 0.3 to 1.0 s after a touch drag and after a redraw. On a slow runner the drag's momentum glide was still running when the "after the drag" position was read, so the later position looked like the redraw had moved the row. For the same reason the tab-to-tap lookup could run while the row was still gliding.
- **App checked, no bug found.** `paintGame` saves the row's `scrollLeft` before the rebuild and `gameTabInd` restores it afterwards, and `gtabHeld()` defers a redraw for 500 ms after any touch or scroll on the row. No path resets `scrollLeft` mid-glide.
- **Fix.** New `settle()` polls the row's `scrollLeft` until it is unchanged for 5 samples (0.1 s apart), bounded at 6 s. It replaces the fixed sleeps around the drag, the redraw and the held redraw; the tap-target lookup polls (bounded 3 s) too. The assertions are unchanged: the redraw must leave the scrolled row where it was (within 2 px), no redraw while a finger is down, a held redraw after lift, and a tap opens a tab.

No app code changed. No version bump.
