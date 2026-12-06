# UI nits: streak at the oldest loaded day, daily-limit money formatting (issue #169)

**Section:** Live page (Today strip streak chip), Settings (selling daily limit)

- Streak (`watcher/spa/streak.js`): a streak that runs unbroken down to the oldest day Results has loaded may really have begun
  on a day that is not loaded, so it was measured (and its start-day milestone key made) from the wrong day. `plan` now flags that
  case `edge` (a lower bound). An edge streak celebrates nothing (no milestone keys, same as the 60-day `capped` case), and the
  chip and spoken label read "N+ days up" / "at least N winning days in a row". A streak that ends on a real losing day is
  unchanged. Display only: nothing is bought, sold, sized or stored.
- Settings (`watcher/spa/settings.js`): the "Today's limit" row and its "Used today" line built their dollar text by hand
  (`'$'+toLocaleString()`, which dropped trailing zeros and showed odd cents); they now use the shared `fmtMoney` rule like every
  other row (under $100 shows cents, $100 and over whole dollars with commas). The slider value units and the long help sentences
  (which quote fixed example limits) were left alone: they are setting values and fixed wording, not live figures.
- Tests: `t_streak.py` (edge plan, milestones, chip and words, and a settings.js check).
