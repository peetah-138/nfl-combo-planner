# Error card no longer re-renders on every failed background poll

**Section:** Web app look and feel (display only; no money path, request or amount is touched)

When a screen could not load, the background poll (every ~5 s while the screen is open) failed again and `load()` re-rendered
the identical error card each time. That replaced the card's DOM, replayed its 200 ms settle-in and detached the Try again
button, so a tap landing at that moment hit a button that was disappearing, and Try again's own "Still no answer" note was
written to a button that had already been replaced. `load()` (in `common.js`) now re-renders on a failure only when the
message changed or the card is not on screen, and `warm()` (called at the start of every `load()`) now repaints only when it
just put a saved copy on screen. Successful loads still always render. `press.js` is untouched.

Tests: `test_makeover3` clicked that button with Playwright and failed about 1 run in 3 with "element is not stable" /
"element was detached from the DOM". It now passes reliably.

Also: adding a "New since you approved" extra now repaints the build screen itself right after the Added tick, so the card goes straight away. It used to ride on a repaint inside `load()` that the deflake removed (found by `test_addonce_ui`).
