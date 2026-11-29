# Fix date-dependent test_oddscredits (release 154 unblock)

`tests/suite/test_oddscredits.py` hard-coded the odds-credits reset as 2026-12-01 and set the "low" case's run-out to
`now + 1.3 days`. From Nov 29 midday UTC that run-out lands after Dec 1, so the page (correctly) said "lasts past the
reset" instead of "runs out" and the test failed. The page code (`watcher/spa/settings.js`) was right; it was a test
assumption. No production code, no money or odds-credit spending logic changed.

The test now derives the reset (1st of next month, 00:00 UTC, year rollover included), the run-out times and the
expected "resets ..." label from the clock. `ODDS_TEST_NOW=<epoch>` replays the test on another day.
