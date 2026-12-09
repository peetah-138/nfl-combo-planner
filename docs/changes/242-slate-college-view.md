# Slate screen: college football view (S6)

**Section:** Live page ("This week's slate", release 179)

Display only. The "This week's slate" page now has a simple NFL / College switch (two 44px buttons in a labelled group, the picked one
`aria-pressed`). College shows the same plain page for the college football week: "We have bets on X of Y games", a status word per
game, the same stale banner ("Prices are old, last checked ..."), the same empty state and a Try again button when it fails to load.
No full-slate combo for college (the engine has none), no dollars, no balances. The entry card on Live shows the last picked league and
falls back to the other one when that one has no slate; when it is College the card says so.

- Engine: `slate_view("ncaaf")` already existed; the week it shows now comes from `_slate_week_now`. College plays Thursday to Saturday, so
  the old rule (the current Thursday only) showed "nothing planned" from Sunday to Wednesday. Now Thursday to Monday shows that
  Thursday's week, and from Tuesday it rolls to the coming Thursday's week (same Tuesday roll as the NFL); if the preferred week has no
  rows the other one is used. NFL keeps `fs_week_key` unchanged.
- Phone app: `slate.js` loads both leagues (`/app/api/slate?lg=nfl|ncaaf`, already cached 10 s per league); `slatePick` swaps the page
  body in place; entrance animation is transform and opacity only and off for reduced motion (`slate.css`).
- Doc nit (#1065): the `chooser_day_bucket` docstring now says fixed US Eastern game day with the 6 a.m. cutover, not "local game date".
- Nothing here touches buying, selling, hedging, sizing or any gate; `t_slate_view.py` still scans that only the endpoint reads `slate_view`.

**Tests:** `t_slate_view.py` (new section G: college week, Tuesday roll, no NFL leakage, no full-slate, no dollars) and
`test_slate_view_page.py` (switch, tap sizes, College page, empty, stale, failure and retry, card fallback, reduced motion).
