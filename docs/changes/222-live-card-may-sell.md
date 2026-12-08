# Live card only says the app may sell when it can (issue #222)

**Section:** Live screen

Display only. The Live card said "sells once the offer reaches ..." for any bet with a sell line, even when Auto cash-out was off,
the bet was set to "I'll sell it", trading was paused, or it was a full-slate or frozen ticket (which the rules never sell early).

- **New flag.** `live_view` adds `auto_sells` per bet: Auto cash-out on, not hands-off, not paused, not a backup Mac. Full-slate and
  frozen tickets return before it is set, so they read as false.
- **Card wording.** "sells once the offer reaches X" and "the Mac may sell early if selling now beats holding" show only when
  `auto_sells` is true and the ticket is not full-slate/frozen. Otherwise the card says "your sell line is X, but the app is not
  selling this one for you right now". With no sell line and no auto sale, no sell words at all.
- No change to any order, price, gate or setting.

Test: `test_live_may_sell.py` (and `test_post176_ui.py` now sends `auto_sells`).
