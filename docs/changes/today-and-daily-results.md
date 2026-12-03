# Today at the top of Live, and Results day by day

Display only. Nothing here buys, sells, sizes or changes a setting; no new automatic money movement; Pause, caps and rule 8 untouched.

## What Pete sees

- **Live, near the top:** a compact "Today" card right under the headline. It shows today's profit or loss (or "Nothing settled yet", never an invented zero), how many bets settled today and how they ended, how many are still open, how much of the daily full-auto spending cap is used, and what full auto is doing (running, waiting, off) with how many bets it bought today. Tapping it opens Results on the Day view. The old Today card lower on the page stays.
- **Results, a Week / Day switch:** Week is still the default and looks exactly as before. Day shows one day at a time: previous / next arrows, a strip of the last 14 days (swipe or tap, each with its net), that day's net result and settled bets (tap one for its detail), and a plain-English line when nothing settled. It never goes into the future. A line under the day shows its week's total.

## How it works

- Days are Pacific days. `realized_buckets` now uses the Pacific date of the moment the money moved (it used the Mac's own clock before; the same on a Pacific Mac). Weeks are unchanged: the Sunday-labelled week of that day (`sunday_of`: Tuesday to Monday).
- `api_results_work` builds `days` (day, week, profit, count, won, cashed, lost) in the same loop as `weeks`, so the days of a week add up to the week by construction (test asserts it, including a Pacific midnight and a week edge). It also sends `day_today` (the Pacific date). Bets with no date are in the weeks but on no day.
- Live's payload gains `fa_today` from `fa_today_view()` (read-only: state, spent, cap, bought today; `None` on any error and the card then omits the full-auto line). The Today numbers reuse the existing `today` block.
- The History list sent to the page holds the newest 400 bets; if a day has more settled bets than listed, the page says "Showing N of M".
- Known edge: the Live Today card and a Day on Results can differ by a bet near midnight, because Live's day uses the Mac's settle time and Results' day uses when Kalshi moved the money.

## Polish

New files `watcher/spa/today.js` and `today.css` (listed in `MANIFEST.json`). Entrances use `Motion.claim` and only move transform and opacity; the spend bar is a scale; dollar text never counts up and is drawn immediately; reduced motion turns the press shrink off and skips the entrances.

Tests: `test_today_results.py` (served answer from fake bets around a Pacific midnight and week edge; days sum to weeks; phone-width page: Week default, Day, arrows, strip, empty days, future refused, Today strip content and no sideways scroll), `t_fa_today.py`.

ROADMAP: none.
