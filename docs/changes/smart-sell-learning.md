# Smart Sell sale bar: learns from finished sales, record only (Smart Sell learning)

**Section:** Selling (Smart Sell self-tuning) and Results page

**RECORD-ONLY / PROPOSE-ONLY. No sale, price, timing or cap changes.** Nothing a sale reads uses anything added here.

Smart Sell's weekly stepper (`knob_tune`) judges by replay and has no memory of how each real sale did against holding,
no minutes-left, lead-size or how-early axis, and `sell_log` records none of those. This adds the missing real-sales
learning as a proposal only.

**What it does.** `sell_bar_tick(now)` (called from `knob_pass` after `knob_tune`, own try/except, a no-op on the Pi,
about daily with a per-league one-week rule) takes the last 120 days of automatic sales whose bets have settled
(`_sbar_rows`: sold net of the sell fee via `knob_sale_expect`, expected hold at the time, and what holding really paid).
Per league it proposes a "minimum sale margin": skip a sale whose net offer is under BAR x what holding was expected to
pay. Start 0 (every sale passes), clamp 0 to 1, step 0.1.

**Behaviours copied from the autopilot (AP_REG) but kept OUT of AP_REG** (so a bad value can never stop a buy-side
autopilot step, and the autopilot never loads or applies it): the shared evidence gate in net dollars after fees (oldest
70% picks the step, newest 30% must agree, bootstrap low end above zero, minimum 20 sales; `_sbar_gate` mirrors `ap_gate`
using `_fal_ds`, `knob_evidence`, `_guard_bootstrap`); one small step a week per league, tighter or looser; loosening
never while `ap_brake_cautious(fa_state())` (unreadable = cautious); a tighter step that the next week's data shows lost
money is put back; Undo (`sell_bar_undo`, back one step and held 14 days, `AP_HOLD`); freeze (`sell_bar_freeze`); a change
log (last 30) on the Results card; unreadable data or any error means no step and no write.

**Where.** State file `combo_sellbar.json` (git-ignored by `combo_*.json`; `file_lock` + `save_json(strict=True)`), the only
thing written. Results payload `analytics()["sell_bar"]`; the Results scoreboard shows "Smart Sell would change (record
only, nothing sells differently)" (`pbBar` in `watcher/spa/scoreboard.js`). The scoreboard subtitle now says the all-time
number is "after Kalshi's selling fee".

**Honest limits.** A skipped sale is scored as held to the end, but smart sell might have sold later; `sell_log` holds only
sold bets (not the offers it declined); about 60 sales in total means most leagues will say "not enough evidence" for a
while; combos without a ledger row use fee 0 (Kalshi's RFQ fee is unverified) and held has no settlement fee. Going live
(making a sale read the bar) is a separate step that needs Pete's opt-in and a minutes-left and lead-size record in
`sell_log` first.

**Never touches:** Pause, `can_trade`, the Pi, rule 8, the caps ($300 bankroll, $30 daily, 15 open, $20 daily loss),
`exit_policy`, `autosell_pass`, `single_sell_reason`, `knob_live_value`, `smart_params`, `AP_REG`.

Tests: `t_sellbar.py` (gate and step, one step a week, undo and hold, freeze, clamp, unreadable data, the Pi no-op, no
loosening while cautious, a source scan that no sale or autopilot function mentions the bar, AP_REG unchanged).

ROADMAP: adds "Smart Sell sale bar goes live: needs Pete's opt-in, enough settled sales per league, and minutes-left and lead-size logged in sell_log"
