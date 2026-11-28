# Check Kalshi lock and Sold cents (#695 item 4, deferred from #700)

Client only (`press.js`, one guard each in `live.js` and `common.js`). Request bodies, endpoints, amounts and cids are unchanged:
Cash out still sends `{a:'go',t}` and Place hedge `{a:'hedgego',t}`.

- When Cash out or Place hedge ends on "Check Kalshi" (lost reply, timeout, non-JSON, a "may or may not" message, or no check mark),
  that ticker is locked for 90 seconds. Reopening Cash out or Place hedge for it (sheet, Live card or combo page) shows the
  "Check Kalshi" card instead of a sheet, and sends nothing. The label has no countdown.
- It unlocks after 90 s (checked when used, no timer), or as soon as a fresh Live read (`load('live', true)`) shows the position
  changed (cost, payout or hedge-done differs from just before the request). A combo merely missing from a read keeps the lock (fail closed).
- Only that ticker locks. A confirmed success or a plain refusal never starts the lock. The old in-flight flag still clears in `finally`.
- The Sold label shows cents ("Sold · $12.50", "Sold · $40.00").

Tests: `test_checkkalshi_lock_ui.py` (new); `test_buttonfeedback_ui.py` clears the lock between cases.

The Live card's Cash out / Hedge buttons look normal while locked; a tap shows the Check Kalshi card (chosen to keep the change small and in one place).
