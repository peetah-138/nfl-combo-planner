# Sale-bar autopilot and honest hedge scoring, ON by default (issue #720)

**Section:** Selling (Smart Sell's sale bar and the auto-hedge cap raise, both under the #228 self-tuning opt-in)

**Ships ON by default.** Pete opted in (relayed by the coordinator), so `SALEBAR_LIVE = True` and `HEDGE_RAISE_LIVE = True`.
Everything below is gated by the shared evidence rule, small steps, outer bounds, undo and freeze, and fails closed. Pete's
one-time limits are unchanged: bankroll, daily cap, loss limit and Pause.

## 1. Sale-bar autopilot (`SALEBAR_LIVE`)

What it does in plain English: Smart Sell sometimes accepts an exit that pays less than holding was expected to pay. Per
league, the app keeps a "sale bar", the least share of the expected hold value a Smart Sell exit must get. When 20 or more
finished sales in that league show that cheap sales then turned out wrong (holding paid more, after fees), the bar goes up
one small step (at most one step a week per league, never above 100%). When the evidence shows the bar is stopping sales
that were right, the bar goes down one small step (never below 0%, the start, which means no bar).

- A sale under its league's bar is **skipped and logged** ("sale bar: this sale gets X% of what holding was expected to pay,
  under <league>'s Y% bar"). It is stricter only: the bar can stop a Smart Sell exit, never cause or enlarge one. Smart Sell
  decides exactly as before when the bar is at 0%.
- Never blocked: protective or chosen exits (`SBAR_PROTECTIVE`: a loss cut, take profit, lock-in, and a planned cash-out;
  the safe choice: only Smart Sell's own judgement calls, "smart" and "smart sell more", can be skipped), a league you froze,
  the Pi (it never trades), and any doubt (damaged or
  unreadable bar file, a sale record with no chance, any error). Those fall back to Smart Sell's own decision, because
  stopping an exit on a bad file could trap money.
- **The bar can come back down.** Every sale the bar skips is logged as a skipped sale with its margin ("sale bar
  m=0.4512: ...") and lands in #769's `sell_decline` table under its own tag `sale_bar` (so its evidence is never mixed with
  Smart Sell's other declines). When that bet ends, #769's settle step records what holding paid. The bar reads those back
  (`_sbar_declined_rows`): only its own tag, finished (won or lost) and scored (rows with no `delta` are unscored and left out;
  void rows too); a bet skipped again counts once, and a bet later sold anyway counts as the real sale. An unreadable table
  means no step at all that run.
- **Loosening** (one step down, at most one move a week per league, never while the full-auto brake is cautious) uses the same
  evidence rule as the stepping: `_sbar_gate` (the 70/30 split, bootstrap above 0, 20 real sales per league; a copy of
  `ap_gate`'s body, because `ap_gate` needs an `AP_REG` entry and the autopilot registry stays unchanged). The pool is the real
  sales plus the bar's own scored skips; the band it must show gains in is the sales the bar now blocks.
- **Put back a week later:** a step up is re-scored once a week has passed since it. If at least 3 sales it actually skipped
  since then, in the band the step added, did net worse than selling, after fees, it goes back to the number before. A put-back
  is not held up by the same-week rule below.
- **One setting moves per league per week:** the sale bar and the live exit numbers (smart floor, lam, loss cut, the exit
  estimates, take-profit minimum) never step in the same league in the same week. `sell_bar_tick` holds ("waits") if the
  league's own, its sport's or the "all" exit group stepped live in the last 7 days; `knob_tune` drops its live step for a
  group if the sale bar stepped in a league that group covers (`sbar_moved_week`). Pete's undo and the brake are not held up.
- Sales the bar never blocks (the protective exits above) are left out of the evidence.
- Controls (Settings, sale-bar card): undo (back to the start, held 14 days) and freeze per league. `sell_bar_view` says
  `live: true`.
- Code: `salebar_blocks` (called in `auto_sell_now` for combos and in the singles pass, before the daily-cap check),
  `sell_bar_tick` (from `knob_pass`, writes only `combo_sellbar.json`).

**To turn it off:** set `SALEBAR_LIVE = False` in `nfl_combo_planner.py`, then let the update install and the Mac watcher
restart (an edit needs a restart to take effect). Off = the bar only records what it would change ("record only") and
never blocks a sale: identical to before this change.

## 2. Honest hedge scoring (`HEDGE_RAISE_LIVE`)

What it does: the auto-hedge cap ($100 by default) can be raised by the system, $10 at a time up to the $150 ceiling, on
the existing evidence rule. The old judge scored each hedge on an estimate (what it would lock in, minus an estimate of cost).
Now a raise ALSO needs the real record: `hedge_honest_rows` takes every hedge actually placed (`combo_hedges.json`, not marked
"check"), joins Kalshi's own record (the `ledger`: fees and the hedge's cost counted) for both bets, and compares what the
combo plus the hedge really netted with what selling the combo at the whole cash-out offer would have netted (`hedge_seen`).
- A raise needs at least 8 finished hedges (`HEDGE_HONEST_MIN`) and a total above zero. An honest loss, too few finished
  hedges, or anything unreadable means **no raise** (fail closed).
- A hedge whose combo or hedge bet has not settled, has no ledger row or `hedge_seen` row, or whose numbers are odd is not
  scored and is counted as skipped, never guessed.
- `combo_hedges.json` keeps no placement time, so each hedge is compared with the BEST cash-out offer ever recorded for its
  combo (never a later, lower one). That can only make the sale look better, so a raise is never made easier by the join.
- It only stops raises. It never lowers your own cap, and the brake still gives back any raise. The $150 ceiling, $10 step,
  30 decisions and the strict evidence bar are unchanged.
- Shown in Results analytics as `hedge_honest` (`hedge_honest_view`: finished hedges, skipped, hedge net, sale net,
  difference, whether it blocks a raise).

**To turn it off:** set `HEDGE_RAISE_LIVE = False` in `nfl_combo_planner.py` and restart through an update. Off = the raise is
only noted as "would step" (watch only) and the honest record is not consulted: identical to before.

## What it never touches

Pause, the Pi, rule 8, the daily cap, the loss limit, bankroll, killer deals and the panel. No new money movement: the sale bar
only stops sales, and the hedge change only blocks cap raises.

Tests: `t_salebar_hedge_live.py` (defaults on; blocking, clamping, cut loss, frozen, damaged file; no step under 20 sales; step
only in the direction of the evidence; flag off identical; honest rows, skipped counts, an honest loss stopping a raise the
estimate would make, the $150 ceiling), `t_sellbar.py`, `t_selldecline.py`, `t_knobpr567.py` (updated for the new defaults).

Also: `t_sellbar_loosen.py` (loosening steps the bar down on seeded skips; unscored, cautious, wrong-tag cases; put-back after a
week and not before; same-week exclusion both ways; protective exits never blocked; the skip lands in `sell_decline`).

Needs #769 (`sell_decline` table and settle): this branch merges `feat/sell-declined-settle`, so #769 lands first.

Known limit: the sale bar check runs before the daily-cap and below-cost checks on the combo path, so a skipped sale might
also have been skipped for those reasons; its score then says "selling would have won/lost" for a sale that would not have
happened anyway. Tightening and loosening both read the same way, so this slows rather than breaks the loop.

ROADMAP: remove "sale bar live" and "hedge cap raise judged on real results".

At fold: CLAUDE.md hard rule 2 currently says the hedge-cap raise is watch-only (`HEDGE_RAISE_LIVE = False`) and the sale bar
is record-only. Both flip to live, with Pete's opt-in relayed by the coordinator; fold that text the same way.
