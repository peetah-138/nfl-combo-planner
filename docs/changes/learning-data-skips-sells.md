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

##### 2. Sell outcomes (RECORD ONLY: backfilled sales are NOT used by any live decision)

`sell_log` gets guarded columns `bf_at` (last look) and `bf_n` (how many looks) (the repo's migration pattern in `_ledger_table`,
`STORE["sell_bf"]`; an older file just skips the backfill). `sale_backfill` (from `resolve_closes`) fills `outcome` and `held` for
sold rows still empty, 100 a pass, with Kalshi's public settled result (`_market_results`), the same formula as `sale_outcomes`
(held = contracts x share sold when the side won, 0 when it lost, void has no held).
- **Only sales the live follower no longer follows.** It takes only sales older than `SALE_FOLLOW_DAYS` (60 days), the window
  `sale_outcomes` follows, so a sale inside it is always left to the live path and `done` is never left empty for a sale the live
  path would have completed.
- It never overwrites (`outcome is null` in the update) and never guesses: no result, or a win with no recorded contracts, is left.
- **Give-up:** a row that never resolves (delisted market, win with no contracts) is looked at at most `SALE_BF_LOOKS` (5) times,
  a day apart (`SKIPL["relook"]`), then left alone. A look that could not reach Kalshi (a 429, timeout) is not counted.
- **Off switch:** `SALE_BACKFILL = True`; False makes `sale_backfill` read and write nothing.
- `done` is deliberately left empty, and every live reader of `outcome`/`held` now requires `done is not null`.
`mins_left`/`lead` were already recorded going forward by `_sell_ctx`; old rows stay empty.

**Request volume (for Pete's approval).** One batched public read (`_market_results`, no key) per history pass, at most 100
sales, only while some old sale is still unanswered and under 5 looks; steady state is zero requests.

**Learner impact (checked): none.** Every reader of `sell_log.outcome` / `held` / `done`:
- `more_settled` (~7837): needs `done` already.
- `_knob_items` (knob stepper) and `_sbar_rows` (sale bar): now `done is not null`, so backfilled rows are excluded; their output is identical before and after a backfill (tested).
- `flex_fb_events` (flex fallback measurement join): `k.done is not null` added, same.
- `sell_scorecard` (a display, but also the metric of a replay judge): outcome/held read as empty when `done` is empty, so identical.
- `_knob_brake_sales`, the ticker sets (`auto`, `sold`) and the 30-day sale counts do not read outcome/held and are unchanged.
No display-only reader includes backfilled rows either. **Using backfilled sales as evidence is a separate PR behind an owner
opt-in** (intended flag `SALE_BF_EVIDENCE=False`, not wired in this PR).

##### Isolation and tests

`t_learning_data.py`: first reason stands, close/CLV from the legs, give-up after 10 days, rows survive an emptied
`sb_paper`, the real hooks write rows (`fa_slot_skips`, `smart_buy_filter`, `sb_paper_build`, `_lgsh_log_batch`; `fa_check`'s
three sites are only exercised by the full-auto tests and checked by reading), backfill (won/lost/void, missing result, no
contracts, existing values kept, idempotent, failing read, re-look cooldown, `done` left empty), migration of an old
`sell_log`, the flag-off path, and a source scan proving no decision function (named in the test, each must exist) or any
other function outside the recorder mentions `skip_learn` or `bf_at`.

ROADMAP: none.
