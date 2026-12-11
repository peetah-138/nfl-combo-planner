# Post-189 follow-ups: calm hedge-record message and hedge reserve wording

**Section:** Full auto (spending cap and hedge budget), Live page (Today strip)

When the sale log can't be read, `fa_hedge_spend` still fails closed: the whole cap counts as spent, so Full auto buys nothing. That money behaviour is unchanged. What changed is only what the screens say. `_fa_hedge_spend_read(day, fallback)` returns `(dollars, unreadable)`; `fa_hedge_spend` returns just the dollars as before. `fa_check` now also returns `hedge_unreadable`, `spent_shown` (the real spend without the stand-in; equal to `spent` when the log reads fine) and `hedge_reserve_pct`. `fa_today_view` sends `spent_shown` as `spent` plus `hedge_unreadable`, and its docstring now says spend includes the app's automatic hedges.

- The Full auto card's "Spent today" and the Live Today strip (`today.js`) show the real figure, never "$135 of $100". With an unreadable record the blocker and card read: "Full auto couldn't read today's hedge record, so it's holding off for now."
- The cap-used-up blocker now says "The last $X is kept for hedges." with X taken from the daily cap (never an account balance).
- The Full auto card has one line explaining the hedge reserve (10% of the daily cap is kept back from new bets so a hedge always has room).

Tests: `t_hedge_budget.py` (flag, real spend, plain reason, reserve amount, percent), `t_fa_today.py`, `t_fullauto.py` (new sentence shape).

## Open follow-ups (not built; also in `ROADMAP.md`)

- Reserve double-squeeze (MONEY GATE, Opus review first): entry room `cap - reserve - (entries + hedges)`; better `cap - max(reserve, hedge_spend) - spent_excl_hedge`.
- `fa_hedge_spend` fail-closed result isn't cached (every `fa_check` re-reads the log); cache key ignores `hedge_cap_now`.
- No `SELL_LOG_LOCK` on the read.
- Old auto-hedge (~7826) is counted but not checked against Full auto room, and may hedge manual bets that eat Full auto room.
- A non-numeric `at` row sends the whole read to the fallback.
- Watch: an extra live rebuild each second holds `alock`, so user taps may wait slightly longer.
