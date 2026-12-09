# This week's slate, a plain-English screen (issue #179)

**Section:** Live page (and the weekly football slate plan)

A display-only screen that shows the football week at a glance. On the Live tab, under the Today strip, a card reads "This week's slate" with one
sentence such as "14 of 16 games covered, 9 held, 3 waiting, 1 sold." Tapping it opens a pushed page with one row per game in kickoff order. Each
row has a plain status word: Holding, Waiting to buy, Skipped (and the reason in plain words, e.g. "no good price"), Sold, Won, Lost or Under
way. A row opens the existing combo card (a single opens the game card). Pieces that are held show the Smart check wording from `card_verdict`
("holding for now", "selling looks better than holding", ...). The full-slate combo sits at the bottom and is described in words as a long shot.
There are no dollar amounts or balances anywhere; chances are whole percents. If the prices are more than 20 minutes old, a plain banner says so.

Where it lives:
- Engine: `slate_view(code="nfl", now=None)` in `nfl_combo_planner.py`, with `slate_status_word`, `slate_skip_words` and `_slate_held`. It reads
  only memory: the slate plan rows (`SLATE_PLAN`), the allocator flags (`SALLOC`) and the held positions (`MINE["hold"]`, `SINGLES`). It never
  fetches, writes, buys or sells, and never raises (bad input gives an honest empty view). The week is `fs_week_key(now)`, so Monday night still
  belongs to this week and the next week's rows never show.
- Endpoint: `GET /app/api/slate?lg=nfl` in `watcher/combo_watcher.py` (`api_slate`, cached for 10 seconds).
- Phone app: `watcher/spa/slate.js` and `slate.css` (both in `MANIFEST.json`), and `slateEntry()` called from `_renderLive`. Entrance
  animations use transform and opacity only and are off for reduced motion.

Nothing in any buy, sell, sizing or Pause path calls `slate_view`; `t_slate_view.py` scans the source to keep it that way.

Tests: `t_slate_view.py` (every state, words, week boundaries, no `$`, bad input, display-only scan) and `test_slate_view_page.py` (entry card,
rows, order, empty and stale cases, combo card opens, phone width in both themes, reduced motion).
