# Clean sheet celebration (issue 176)

Audit of what already celebrates (all display only): the Sold sheet and win/loss sheets, Cheers (a combo or leg that won while away, profit milestones, first win and first green week, Full auto step), Delight (day in the green, new autopilot lesson, hero count-up), the 3/5/7/14/30 winning-day streak toast with confetti. What was missing: a moment for a day with several wins and no loss.

New (`watcher/spa/clean.js`): when today reaches three wins with no loss while the page is open, one toast "Clean sheet: N wins, no losses today" and one soft pulse of the Today strip (transform only). No dollar amount is shown or stored.

- Once per day: the memory (`cw_clean`) holds only calendar days, in try/catch; with storage blocked a per-page-load memory still keeps it to once a day.
- Silent on a phone's very first look, on reload, and on an upgrade onto a day that is already clean (the day is just remembered). It needs a watched step from under three wins on the same page load.
- A loss today means no clean sheet that day.
- Reduced motion: the words show, the pulse does not. Fits 320 px (it only adds a toast and a transform).
- No network, no money logic, no version bump.

Tests: `t_clean` (exact-value logic and static checks) and `test_clean_ui` (390/320/reduced/blocked storage phones).
