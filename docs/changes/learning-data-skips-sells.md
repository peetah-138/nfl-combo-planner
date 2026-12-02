#### Learning data: skipped candidates keep their reason and close; past sales get their outcome (record only)

**Section:** Smart Buy / Selling (data for the learners). No buy, sell, hedge, size, gate or setting changes. Pause, caps, rule 8 and the Pi are untouched.

##### 1. Every skip says why, and later gets a close

New table `skip_learn(src, key, ts, day, role, why, setval, legs, p_ref, close, clv, done)`, primary key `(src, key)`.
It is a separate table on purpose: `sb_paper` and `fa_slots` rows are replaced (`insert or replace`) and pruned, and several
inserts are positional, so adding columns there would have been fragile. Written with `insert or ignore` (the first reason
stands) by `skip_note`, which never raises and never blocks a decision. Sources (`src`):
- `sb_paper`: the paper book's skip-role rows (`sb_paper_build`), with the dial's level and key then and the expected dollars.
- `fa_filter`: the autopilot's skips in `fa_check`: left out by the lessons filter (`fal_filter`: bar, smart buy level,
  skip-filter level, game limit, as in force), over a league's or bet type's share (`FaShareGuard` shares), or the stake or
  open-bet limit (`PANEL_OWN_MIN`, open slots), each with its own reason.
- `fa_slots`: slots turned away for the open-bet limit (`fa_slot_skips`), with the open count at the time.
- `league_shadow_q`: quotes the current cut-off skipped, with both cut-offs, the floor and the quote's percent of fair.
- `fa_filter` rows also come from the Smart Buy gate itself (`smart_buy_filter`), with the dial's level and key.
`setval` is the setting's value then, as JSON. No dollar balance, account amount or dollar cap is stored (the share guard's
dollar cap is deliberately left out).

**Closes.** `skip_close_fill` (called from `resolve_closes`, every history pass) reuses `close_prices(..., mid=True)`, the
same close the stake rows use. `close` = the legs' game-time prices multiplied (empty unless every leg has one: never a
guess); `clv` = `close / p_ref - 1`, where `p_ref` is what the skip would have paid per dollar of payout (a combo: stake/pays;
a single: its price). `record_closes` stores game-winner closes only, so a skipped spread or total keeps an empty close and is
marked `done` after 10 days. Rows are kept 120 days; writes stop at 150,000 rows (never deletes to make room).

**Old rows.** Rows are stamped when first seen after this ships, with the setting's value at that moment, not
retroactively. Skips from before the deploy are not recovered (their sb_paper/fa_slots rows are still there as before).

##### 2. Sell outcomes

`sell_log` gets a guarded column `bf_at` (the repo's migration pattern in `_ledger_table`, `STORE["sell_bf"]`; an older file
just skips the backfill). `sale_backfill` (from `resolve_closes`) fills `outcome`/`held`/`done` for sold rows still empty,
100 a pass, oldest-looked-at first, with Kalshi's public settled result (`_market_results`), the same formula as
`sale_outcomes` (held = contracts x share sold when the side won, 0 when it lost, void has no held). It has no 60-day window
(that is its point). It never overwrites (`outcome is null` in the update), leaves a row alone when the result is missing or a
win has no recorded contracts (no guess), is idempotent, and stamps each look in `bf_at` so stuck rows do not starve the rest.
`mins_left`/`lead` were already recorded going forward by `log_decision` (#735); old rows stay empty (the game state then is
not recoverable).

**Learner impact (checked).** Readers of `sell_log.outcome`/`held`: the per-sale lookup (~7837), and the "cashed combos
that settled" map (~32024) joined to `bets` rows inside their own window. A backfilled outcome can now appear there for a
sale the 60-day follower never reached; it is the same settled result the ledger carries, so it only fills gaps and never
changes a value. Recent sales (the ones windows look at) were already followed, so the effect is small. The decline learner
reads `sell_decline`, not these columns.

##### Isolation and tests

`t_learning_data.py`: first reason stands, close/CLV from the legs, give-up after 10 days, rows survive an emptied
`sb_paper`, the league shadow's skipped quotes (and its 14-column row unchanged), backfill (won/lost/void, missing result,
no contracts, existing values kept, idempotent, failing read), and a source scan proving no decision function (`_size`,
`smart_buy_gate`, `smart_buy_ok`, `exit_policy`, `build_panel`, `choose_panel`, `accept_offer`, `get_offer`, `fal_filter`,
`fal_tick`) or any other function outside the recorder mentions `skip_learn` or `bf_at`.

ROADMAP: none.
