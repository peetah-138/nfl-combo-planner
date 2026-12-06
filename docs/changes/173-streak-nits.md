# Streak nits (issue 173): celebration for brand-new accounts, chip on narrow phones

Two small fixes to the "N days up" streak work (watcher/spa/streak.js, today.css). Display only: nothing here buys, sells or sizes anything.

- **Brand-new accounts now get their celebration.** An account whose loaded history is only winning days has no losing day to mark where the streak
  began, so the streak was treated as "at least N" and its 3/5/7 day cheers were held back for good. Now a step at or under the number of winning days
  we can see is celebrated once, because it is true whatever older days hold. It is remembered on the phone under a start-free key (`edge:3`, `edge:5`,
  `edge:7`; same `cw_streak` storage, wrapped in try/catch), so a reload or a later refresh never repeats it. A phone's very first look is still silent,
  a streak past the 60 day look-back is still silent, and the toast is the same plain "N winning days in a row" with no dollar amount. The chip still
  says "N+ days up" for these streaks.
- **The chip no longer gets cut off on 320 to 380 px phones.** There it shrinks to the flame and the count (the spoken label still says the whole
  phrase), keeps its room, and the page does not scroll sideways. Wider phones are unchanged.

Tests: `t_streak` (exact-value checks of the new once-only edge celebration and the narrow-phone rule) and `test_streak_ui` (all-winning history
toasts once and not on reload, chip fits and the page does not scroll sideways at 390, 360 and 320 px).
