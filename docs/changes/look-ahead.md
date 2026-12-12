# Look-ahead: full auto reads tomorrow's games early

**Section:** Full auto / Panel (daily leagues)

Full auto rebuilds the panel every collection round and adds extras, but `week_games` only saw today's games (or tomorrow's
with `next_day` on). Games Kalshi lists a day ahead stayed invisible until the window reached them. From 4 PM Pacific until
the 4 AM change (`look_ahead_window`), a daily league now also reads the next panel day's games and full auto may add a few
single bets on them as extras.

**Kill switch:** `look_ahead_off` (default False = on). Registered like the other `_off` switches: `CFG`, `SHARED_KEYS`, the
engine's `WATCHER_SYNCED`, the watcher's `SYNCED` and `SET_KEYS`, the phone settings screen and `settings.js` (plain-English
toggle). `look_ahead_on()` is `kill_allows("look_ahead_off") is True`: a junk or unreadable settings file is off.

**What it does**
- `week_games(markets, ahead=True)` labels tomorrow's calendar day `AHEAD_LABEL`. The plain call is unchanged. It reads the
  markets `fetch_markets` already returned: no extra Kalshi page and no extra request (`fetch_series_raw` takes every open
  market of a series with no date filter). The 429 handling is untouched and still fails closed.
- Covered: daily leagues (`by_day()`), and Mix with `mix_window` 0, with `next_day` off. Not covered: football and any league
  on a weekly slate, Mix with a window, and `next_day` on (it already reads tomorrow).
- `panel_collect` splits tomorrow's games off before today's flow, so today's candidates, the recorders, the shadows and live
  games are exactly as before. They are calibrated like today's, then `ahead_singles` builds SINGLE bets only, tagged
  `ahead` and `ahead_day` (the panel day of the game). The soonest `LOOK_AHEAD["max_games"]` games per league are read, which
  bounds the work.
- Extra checks for these games only (`ahead_game_why`): a two-sided Kalshi book (a bid and an ask on both sides, bid above the
  floor, buy/sell gap within `max_spread`), a sportsbook line and chance on both sides, and that line no older than
  `line_age` (3 hours; `line_stale` only covers the last 4 hours before a start). A game missing a bid or a read time is
  left out. The funnel counts what was left out and why (`fun["ahead"]`).
- `build_panel(..., want_ahead=True)` (only the approved panel's extras ask) returns the picks under `ahead`, never in `items`:
  chosen the usual way inside `look_ahead_budget` (a share of the budget, `LOOK_AHEAD["share"]`) and `max_items` bets, none on
  a game today's panel or an open bet already has, through the same low-credit and Smart Buy filters. Drafts, the sport views
  and the paper copy never get them, so the paper copy starts exactly as before.
- `panel_pass` adds them to the extras only while the switch is on AND full auto is on. They are left out of the "new good bet"
  notice.

**Every limit still applies.** The full-auto pass takes them through the same sizing, the fal_filter evidence filters, the
share guard (`FaShareGuard`), timing and closing-price vetoes, Smart Buy, the fresh price check, bankroll, the daily cap, the
loss limit, the streak, the open-bet limit, Pause and the master switch. On top: look-ahead bets together stay inside
`look_ahead_budget` of the budget AND of the daily cap. `panel_add` enforces the same share for a tap in Build, and skips them
when the switch is off. `_fa_candidates` drops them when the switch is off and `panel_exec` skips a waiting one with a plain
note. A look-ahead bet whose price moved is skipped, never swapped (`_replacement`). `odds_interest` ignores them, so they
spend no odds credits.

**Own-day accounting (only ever more conservative).** A look-ahead bet stays in today's real row and counts toward tonight's
spend, open stake, open count and loss as any bet does. `_fa_in_day(d, c, day)` also counts it toward its own `ahead_day` in
`fa_check` and `FaShareGuard`, so after the 4 AM change it is counted in the new day's cap, open bets and loss limit too. It
can count in more places, never fewer. A scheduled look-ahead bet not bought before the change is simply not bought (`panel_exec`
reads only the current day's row), and the new day's `build_panel` skips the game through `account_held`.

**Known behaviour (waiting bet at the 4 AM change).** A look-ahead bet still waiting (scheduled, not bought) when the day changes is no longer bought (`panel_exec` reads only the current day's row), but while it stays in the old row it is counted in its own day by `_fa_in_day`, so it can hold a slice of the new day's cap and open-bet room until its row is closed out. This is only ever more conservative, so it is documented rather than changed.

**Known gap.** Look-ahead bets are extras of an approved panel. On a day with no games today there is no draft, so no approved
panel and no extras: they only appear after today's panel is approved.

Tests: `t_look_ahead_fa.py` runs it through the real full-auto loop. `t_look_ahead.py` (registration, window, labelling, the checks, the pool, own-day counting, the switch, source scans and
mutants).

ROADMAP: none
