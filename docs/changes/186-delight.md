# 186: two small delights (UI only)

Nothing here buys, sells, sizes or changes a setting. Both use numbers the Mac already sends, show no dollar figure of their own and respect reduced motion. No version bump.

- **"Best in 7 days" tag on the Today strip.** When today has settled bets, is in profit, and beats every one of the last 7 days that had settled bets (at least two of them, a tie does not count), a small green tag sits on the strip's second line (`record.js`, same day rows as the streak chip, so it shows once Results has loaded). If the page watches today climb into that spot it gives one soft toast a day, "Your best day in a week so far", queued behind the win, Clean sheet and streak toasts through the single toast slot (`celebHold`). First look, reload and an already-best day stay silent. The phone remembers only the calendar day (`cw_best`). The tag pops once on arrival (transform and opacity, never with reduced motion).
- **"first win today" in the win toast.** The first win of the Pacific day now says so: "Chiefs + Bills won · +(the win) · first win today". Words only, once per day per page load, from the Live picture taken just before the win (`Delight.firstWinPlan`, `moments.js`).
- **Not added, on purpose:** a count-up on settled profit. The owner rule is that a dollar amount never counts up, and `delight.js` already counts up only non-dollar figures.

Tests: `t_record.py` (exact values under node), `test_record_ui.py` (page, 390/320/reduced motion).
