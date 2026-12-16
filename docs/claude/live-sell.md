# Selling: smart sell everywhere (live sell)

_Moved verbatim from `CLAUDE.md` (the product section). Smart sell on every bet, take-profit, loss cuts, hedges, the exit policy, self-tuning exit numbers. Index: `CLAUDE.md`._

### Selling: smart sell everywhere
- Smart sell runs on **every bet**: combos, singles, spreads, totals — the app's and ones Pete places on Kalshi
  himself — each with a per-bet switch on Live: "🤖 Smart sell" / "✋ I'll sell it" (`combo_selfsell.json`).
  It only acts while Auto cash-out is on; the daily cap applies (Settings › Selling "Auto cash-outs a day, at most", `auto_cap`, default 5, 1-10 or **Unlimited** (Pete's opt-in, #217): the slider's top stop, stored as `AUTO_CAP_UNLIMITED` = 1000 so an older process reads it as a cap it never reaches; `auto_cap_limit()` = None for anything over `AUTO_CAP_MAX` (10), an unreadable value = 5; `auto_cap_reached()` is the one check, "check" sales still count); singles sell into the order book (IOC at the bid,
  reduce-only) and skip thin markets (bid/ask gap > 6¢), bets with a resting sell, and games already over.
- **Leftovers and repeated failures (#334):** smart sell for singles offers only whole contracts, never under
  `SELL_MIN_CONTRACTS` (1, Kalshi's minimum): a 0.92 leftover is skipped and logged once ("under one contract"), never
  sent. After `SELL_FAIL_MAX` (3) failed identical sales in a row (same market, side and size; a definite "failed", not
  "check") it waits 10 min, then an hour after each further failure (`SELL_FAIL_WAITS`, `SELL_FAILS`,
  `sell_backoff_left`/`sell_backoff_note`; per process, a restart starts over), logged once per wait. A sale that goes
  through, a "check" or a different size resets it. It only ever tries less: Pause, the cap, guards, rule 8 unchanged.
  Test: `t_ledgersales.py` (C).
- Rule: sell when the offer beats the risk-adjusted value of holding,
  `max(q·P − λ·P·√(q(1−q)), floor × cost)`, q ≥ 0.5 (`EXIT_Q_MIN`; never lowered by self-tuning since #306); λ from the sport's swing and time left (×1.3 at a slate
  checkpoint); lock-in after a big run-up drops 20%; take-profit % optional (default off — the old 75% default was
  migrated off). There is **no 80% floor** (removed at Pete's request).
- **Cautious default loss cut (Pete, option A).** The learned "cut loss" in
  `exit_policy` is ON from day one at a **12.5% win chance for every league's COMBOS** (`LOSS_CUT_DEFAULT`; `smart_params`
  adds `loss` + `loss_src: "default"` when the league has no own value; singles never get it). EVERY existing guard is
  unchanged (`stop_loss_leg`: fresh score, not halftime, at least half the game, pick under 50% and 20+ points under
  pregame, 3+ checks over 3+ minutes; a real offer; at least 2% of cost; 97% of the first offer; Pause; Auto cash-out and
  Smart profit-taking on). A league's own tuned value (30+ results, 10-30% range) replaces it; an explicit "stop cutting"
  (`loss_off`, or self-tuning's smart_loss set off) keeps it off. Switch `loss_cut_default` (Settings, default on; off =
  the old "never until a league's own record turns it on"). Every firing is logged in the sell log as `loss_cut`
  `{src, cutoff, chance, offer, cost, legs}` for later measurement. **The evidence is thin:** the replay of 131 settled combos
  found 4 cuts out-of-sample, about +$10 versus what prod did (+$59 versus holding), and the range includes flat; no winner was
  cut at 12.5% or lower, but 15% cut one. This is a cautious start to be re-measured at about 30 settled combos per league.
- **Self-tuning, per league** (weekly, `smart_tune`): replays settled bets on their recorded game prices with
  nearby settings and moves one small step toward what clearly did better (≥ 2% of stake, 30+ bets): profit floor
  (starts 1.5×, 0.1 steps, 1.2–2.0), risk weight, and a learned loss cut (starts at the cautious default 12.5% for combos,
  see **Cautious default loss cut** below; a league's own record replaces it). On a tie, the smallest change wins. Results › Selling shows each league's
  settings and why they last changed. With `knobs_live` on (#228 PR3, below), `smart_tune` no longer moves the floor,
  risk weight or loss cut (`knob_tune` does, on the stricter evidence bar), and borrowed values are only stricter (#259).
- Settings: `sell_own` (old "include bets I place myself") is removed; the per-bet switch replaced it. The old
  `stop_loss` on/off override is now **Settings › Cash out & hedging › Selling at a loss**, now two choices:
  **Let it tune itself** (default) and **Allow (guarded)** (`stop_loss_mode`; details in "Self-tuning PR5-PR7" below).
  The third choice, **Never sell at a loss**, was removed (Pete, #479): a saved 'never' reads as 'Let it tune itself'
  on upgrade. Older passages below that mention it are superseded.
- **Stop-loss guards (issue #27):** with Selling at a loss on Allow (or tuned on for the league), auto cash-out may sell a combo below cost only when
  `stop_loss_check` passes: a pick on a **fresh** score feed (`leg_score`, never Kalshi's display-only data; scores
  older than the league's learned tolerance (start 150 s, band 90-300 s, `learned_guards`) or missing = never, and any other pick whose game has started must have a fresh score too), game
  in play and **not at halftime/a break/end of a period** (`at_break`; `break_ok` lifts this for a loss sale only, on a league's own learned record, with `learned_guards` on; off = always blocked), **game played ≥ the league's `prog`** (start
  50%, bounds 35–90%), pick under 50% and **≥ `drop` points below its pregame chance** (start 20 points, bounds
  10–45; `pre_of` on each held combo), all held on **3+ checks in a row spanning ≥ 3 min** (none > 5 min apart).
  `prog`/`drop` are learned weekly in `smart_tune` (`_sl_tune`/`_sl_replay` on recorded ticks + score lines, 50+
  combos, ≥ 2% gain, 0.05 steps, smallest change on ties), stored as `sl_*` in `combo_smart.json`, shown in
  Results › Selling. `stoploss_params` borrows league → sport → all, but borrowed values can only be **stricter**
  than the start; only a league's own record can loosen it. A stop-loss sale is logged with `stop_loss: true` and
  notifies "Stop-loss (your switch)".
- **Auto-hedge guards (issue #27, Pete approved):** auto-hedge (with Auto cash-out on, replaces an already-chosen
  sale when the combo has one pick left and the hedge locks in ≥ 95% of the cash-out, ≤ `hedge_cap`, default $100;
  Pete's #228 opt-in lets the system raise it to at most $150 on evidence once the stepper ships, Hard rule 2)
  now buys only when `hedge_guard` passes: the last game **in play on a fresh score** (`fresh_live_score`, shared with
  the loss guards; missing/stale = no hedge), **not at a break** (`at_break`), the hedge **locks in at least the
  combo's cost** (`locked = contracts − hedge cost ≥ h["cost"]`), all held on **3+ checks over ≥ 3 min** (`_sl_confirm`
  under `hedge:<ticker>`, with the hedge's own counts `hedge_confirm_params` since #228 PR6). Then `hedge_fresh` re-reads the hedge side's order book (`book_depth(max_age=0)`; no ask or
  a gap > 6¢ = no hedge) and redoes the sums on the fresh ask (still beats the cash-out, within the cap, ≥ cost); the
  IOC order goes at that ask. While confirming, the sale waits; any other failed guard = it cashes out as if
  auto-hedge were off. A hedge order with an unknown outcome (timeout, lost Mac, 5xx) is marked `check` in
  `combo_hedges.json` (`hedge_unsure`): never retried, no sale on top, and auto cash-out leaves that combo alone. Holds
  are logged (`result: "held"`, `hedge: true`) and Results › Selling shows the count by reason (`hedge_held`). The
  manual Hedge tap has no guards (Pete's own tap, board price), but an unknown outcome there is also marked `check`.
- **Loss-cut guards (issue #27, Pete's decision):** the learned per-league "cut loss" (combos in `take_profit_reason`,
  singles/spreads/totals in `single_sell_reason`) now needs the **same guards**, reusing the helpers: combos run
  `stop_loss_check(t, h, also=<under the cut-off>, key="cut:<ticker>")` once per `auto_sell_now` pass and pass
  `cut_ok`; singles run `cut_loss_single_check` (`stop_loss_leg` on the game's score + `_sl_confirm`), with the
  pregame chance from `single_pre` (last chance seen before the game in `MINE["pre_single"]`, else the saved
  `PREGAME` for game-winners; unknown = never). Same league `prog`/`drop` as the switch (`stoploss_params`).
  Without `cut_ok` both functions never cut (Live display included). The cut is **never borrowed**: `smart_params`
  drops `loss` unless it is the league's own (the one exception is the cautious default below: it is a fixed starting value, not
  borrowed from another league). The weekly replay only cuts where the live guards would have held
  (`_sl_held` → `_cut_guard_ts`, `_replay(..., cut_at=)`), so the tuner learns what live can actually do. A cut the
  guards hold back is logged once per bet and reason (`note_cut_held`, `result: "held"`); `analytics()["cut_held"]`
  counts them for Results › Selling, which also shows the guard settings per league. Pause / Auto cash-out off /
  Ride it out still stop it (it runs only inside `auto_sell_now`).
- **Smart Buy, stage 1: the foundation (issue #137; watches only, changes no buy, sale or pick).**
  - `exit_policy(state, params)` is smart sell's decision in one pure function (risk-adjusted hold value, profit
    floor, take profit, lock-in, the learned loss cut with `cut_ok`); `take_profit_reason` and `single_sell_reason`
    now only gather their inputs and call it (`EXIT_POLICY_VERSION`). `t_exitpolicy` runs the old functions verbatim
    (`fixtures/exit_policy_old.py.txt`) beside the new ones on 8,000 states: identical answers and peak tracking.
    **The weekly tuner's replay now uses exit_policy too (#228 PR0):** `_replay` (used by `smart_tune`, `sim_exit`,
    the combo lab's and the cover test's replays, and What's working's smart-sell replay) no longer has its own copy of
    the rule. Each recorded price becomes exit_policy's state (`kind`, `value` = the replay's estimate, `real` 0, `peak`,
    `pays`, `cost`, `q`, `live` True) and settings (`smart` on, `lam` = the replay's risk weight, `floor`, `loss`,
    `cut_ok` = a guard time from `_cut_guard_ts`, `trail`, take profit off, no checkpoint); the bet is sold at the
    estimate when exit_policy says sell **and** the estimate reaches its `threshold`. Live selling is untouched. Every
    difference from the old copy (now following live): **D1** lock in arms at a fixed 1.5x cost (old: max(60% of payout,
    floor x stake)); **D2** a single's loss cut accepts any positive value, a combo's at ≥ 2% of cost (old: > 2% of stake);
    **D3** a combo whose estimate is within 5% under the floor answers "smart" and rides (lock in not looked at on that
    price). `t_replaypolicy.py` proves the list complete: the old replay verbatim (`fixtures/replay_old.py.txt`) with
    exactly D1-D3 applied matches the new one on 12,000 fuzzed paths (63 differ: D1 48, D2 1, D3 17). The tuner's output
    was unchanged on the test fixtures and on a read-only copy of Pete's history (26 settled bets). Still different
    from live (later #228 PRs, ROADMAP): take profit isn't replayed, no checkpoint x1.3, the estimate stands in for
    Kalshi's real offer (live accepts down to `CASH_SLIP` 97% of it), and the replay keeps `0.35 x swing` (no
    `swing_lambda` or Let it ride).
  - `simulate_exit(spec)` (spec from `exit_spec(candidate)`; `predict_exit_chance(c)`): Monte Carlo (120 paths,
    seeded from the candidate id) of each pick's hidden lead (pre-game drift `SB_PRE_VOL`, in play scoring jumps per
    sport `SB_SCORE_UNIT`, fair = Φ(lead/√time left) as the live model), Kalshi's mid closing the gap to fair
    (`SB_PRE_CLOSE`), the sellable bid (half the gap, wider in play, cents, the exit fee; a gap over 6¢ or too little
    depth = can't sell), `exit_policy` at every step with the league's settings (`exit_settings`). Returns at a $5
    stake: `p_exit` (cash out ≥ +10%), `p_sell`, `exit_profit`, `hold_profit`, blended `ev` (optional stopping:
    hold value from the sale on = fair × payout), `exit_mins`, `route` (sell / hold / none). ~5 ms a single, ~12 ms a
    2-pick combo. `smart_buy_ok` is the stage-2 gate as it would stand (logged only).
  - **Price recorder** (`price_path` table: ts, ticker, bid, ask, mid, depth, score): `price_seen_markets` (from
    `fetch_series` and the held-singles refresh in `open_singles`) and `price_seen_book` (`book_depth`) note prices the
    engine already read: **no new Kalshi request**. `price_watch` marks markets to record (panel candidates, Buy ideas,
    held singles); `price_flush` writes every 60 s near a game (3 h before to 6 h after), 5 min otherwise, only on a
    change unless 15 min passed, all of a flush's rows in one transaction (`_price_insert`: one sync, the history lock held
    once; inside a `panel_tx` they join it); `price_prune` keeps 30 days and ≤ 250k rows (exit_shadow: 60 days, 200k; both
    indexed on ts). A failed held-markets refresh's fallback copy is never recorded as fresh; held singles are watched
    with their kickoff (`price_watch_held`); `depth` is the size at the best ask (book_info's `ask_size`), not the bid.
    Buy-idea combos share the combo's chance out in proportion to each pick's ask; asks over 15 min old = skipped.
  - **exit_shadow** (`smart_buy_shadow`, called at the end of `panel_collect`; `smart_buy_shadow_ideas` from the
    suggestions table every 10 min): one row per candidate per 30 min with edge, win chance, cash-out chance, dollars,
    route, `old` (today's rules took it) and `new` (`smart_buy_ok`), ≤ 0.15 s of simulation a pass (it can run under `odds.lock`; ideas ≤ 0.1 s), never raises,
    never changes a candidate. `exit_replay`/`exit_calibration` replay `exit_policy` on recorded paths: predicted vs
    actual cash-out rate per league and type (singles/spreads/totals; combos in stage 2), one bet counted once (its
    first check), with the same simplified loss-cut guard as the simulator. Counts in the preview are distinct bets.
  - **Early-exit value test, phase 1 (exit-replay; measurement only, no buy, sell, sizing or gate changes, nothing new is
    automatic).** `tools/exit_replay.py` (read-only, `mode=ro`, no network; how to run it: `docs/EXIT_REPLAY.md`) replays
    fixed exit rules (+3c/+5c/+10c, fair target, T-1h, T-15m, hold) on the paper book's singles and real ledger buys using
    `price_path`, with the engine's fee rate on entry and exit and the bid-ask gap, a game-level bootstrap and a 70/30 time
    split, and prints only aggregates (cells under 20 hidden, no tickers or dates). It also reports measured replacements for
    SB_PRE_CLOSE, SB_PRE_VOL, SB_SPREAD and SB_LIVE_WIDEN, the real combo buyback discount from `offers`, and (`--combo-fee`)
    the ratio of recorded combo entry fees to the standard taker formula. `signal_shadow` (called once in the panel pass after
    `mkt_fair_shadow`) records `sig_sharp`, `sig_related` and `sig_state` from data already in memory: write-only, errors
    swallowed, flag `sig_shadow` (a real `CFG` key, ON by default for recording, so a saved false is kept), 21-day / 300k row
    bound. Combo RFQ sampling: nothing new (held combos are already in `offers`, candidate quotes in `quotes`; more would need
    extra quote calls). Tests: `t_exit_replay.py`, `t_signal_shadow.py`.
  - **Momentum shadow (record only).** `mom_record` writes `mom_shadow` / `mom_after` / `mom_peak` from the exit evaluation (hooked at the end of `take_profit_reason` and the live `single_sell_reason`, each in its own try/except); setting `mom_shadow` (default ON, false = off). It sells and buys nothing, reads nothing back into a decision, and Pause, rule 8 and no-live-data are untouched. DB writes go through a background queue (`mom_flush()` in tests), never on the sell path. Combo cards show smart sell's real bar and whether it can really sell right now (`smart_trigger`, `auto_sell_blockers`); the old let-it-ride number is the "Let-it-ride line". Details: the 'Momentum shadow recorder' notes under Selling; test `t_mom_shadow.py`.
  - Settings › Money › **Smart Buy (preview)** (`smart_buy`, shared, off; `smart_buy_on()` reads the shared file):
    on = Results › What's working shows a folded "🧠 Smart Buy (preview)" card (`sbCard`, `analytics()["smart_buy"]` =
    `smart_buy_summary()`, built only while the switch is on; the route re-reads the switch and builds it when it was
    switched on since the 10-minute cache). Off or on, panel candidates, picks and sells are identical
    (`t_smartbuy`). Next stages: `ROADMAP.md`.
- **Smart Buy, stage 2: the gate (issue #137; skip-only, learning, on by default).**
  - Settings › Money › **Smart Buy** (`smart_buy_gate`, shared, **on** by default; text: "Skips bets that are unlikely
    to be profitable. Each league starts working once it has enough results, and keeps learning from every result.").
    A new key on purpose: the preview's `smart_buy` (off by default) was never a choice about the gate, and an older
    process still running after the update can't write the new one. Off = the gate is fully off (nothing simulated,
    nothing skipped); recording and learning keep running either way. The Results card shows while it's on.
  - **Skip-only, by construction.** `smart_buy_filter(items)` returns the same dicts, same order, same stakes, minus
    the skipped ones. It runs in `build_panel` **after** `choose_panel` (and on the longer plays after their cut), so
    nothing is picked in a skipped bet's place; the card's stats are recomputed on what's left. `_replacement` returns
    no swap (a skip) when the swap it found fails the gate, never the next one down. Live Buy ideas are gated after the
    `IDEA_KEEP` cut (`smart_buy_ideas_gate`, from the shadow's last `ev` for that market; an idea not yet simulated
    stays). The extras pass keeps a skipped bet's stake and games out of its budget (`sb_skipped` on the draft), so a
    skip never makes room for something else. A draft Smart Buy emptied is still saved, so an older draft can't be
    approved. Longer plays are judged against the panel's games as chosen (a skip makes no room there either); sims are
    memoised 5 min per bet and price (`_sb_sim`; `panel_pass` builds several panels under `odds.lock`). Never touches selling, sizing, caps, cut-offs, Pause, claim-before-buy or rule 8. Gate errors pass the bet
    through today's rules. Property test: 400 random panels, output always a subset with identical stakes (`t_sbgate`).
  - **The dial** (`sb_dial`, `combo_smartbuy.json`, gitignored): strictness k skips a bet whose `simulate_exit` `ev`
    (dollars on $5 under smart sell's exit policy) is under `SB_DIAL_BARS[k]` (0 = no bar; then −$0.20, −$0.10, $0,
    +$0.10 … +$0.60). A league with fewer than `SB_LEARN_N` (30) checked bets with known results is "Learning (12 of
    30)" at 0 (exactly as before; nothing simulated) or borrows its sport's, then everyone's dial (borrowed levels never
    under the start, 0). At 30 of its own it starts from what it borrowed; from then on only its own record moves it.
    Since #297 a league still learning may be stricter early, judged on blocks of 10 (`_sb_early`, stricter only; see
    "Smart Buy, faster evidence").
  - **Learning** (`smart_buy_learn`, from the watcher's history loop; dial re-looked at most hourly): `sb_resolve`
    fills each checked bet's result from Kalshi's settled markets (`res`, `outcome` = dollars on $5 held to the end,
    from the `pays` logged with the check); `_sb_results` takes one row per bet (its last check before the game);
    `_sb_step` moves a group (everyone, each sport, each league) one step, judged on the band (the bets the step
    changes): up when they lost money, down when the bets the current level skips made money, each only when the band
    has ≥ `SB_DIAL_BAND` (10) bets averaging ≥ `SB_DIAL_MEAN` ($0.25 on $5) the right way and ≥ `SB_DIAL_T` (2)
    standard errors from zero, and ≥ `SB_DIAL_NEW` (20) results from games after the last step; both ways or neither =
    stay. Under `SB_DIAL_SOFT_N` (100) results a dial stops at 3 (bar $0: only bets expected to lose are skipped).
  - **Counterfactuals:** `smart_buy_shadow` keeps logging every candidate unconditionally, now with `pays`, the
    gate's verdict then (`skip`, the plain reason) and the level (`strict`), so skipped bets are scored too.
  - **Visible:** Results › What's working › 🧠 Smart Buy shows a line per league (`smart_buy_gate_summary`):
    "Learning (12 of 30)" or "Active · strictness N · skipped X · shadow saved $Y" (from the verdicts really logged),
    the last change and why, and a **"Bigger stakes: not yet"** progress line toward the graduation bar (50+ settled,
    ahead, ≥ 55% of days up, CLV on singles/spreads ≥ 0, skips beating plain). Display only: nothing acts on it yet.
    The panel (every view) and the Buy ideas show a calm "Smart Buy skipped N · Why?" (`sbSkipLine`/`sbSkipOpen`): a sheet of
    short plain reasons.
- **Smart Buy, faster evidence: every market on paper, a paper book, a backfill, borrowing sooner (issue #137).**
  Pete (2026-11-21, "How do we accelerate Smart Buy" → "do 1, 3, 2, 4"): reach the graduation evidence sooner by
  scoring more bets on paper. The calendar can't be rushed (games must finish; ≥ 55% of days up), so only what is scored
  widens. **All paper:** no buy, sale, panel pick, stake, cap or Pause path reads anything new here. The one real effect
  is on purpose and only ever skips more: the dial's stricter-only **early level** (4, below).
  - **1. Every priced market, scored (`source='universe'`).** `panel_collect` hands its own games (not started, or live
    priced) to `sb_universe_stash` (new small dicts; the candidates are never touched), and `line_candidates` stashes
    every spread/total strike it priced with an edge (`SB_UNI["lines"]`; its answer is unchanged, and with
    `everything=True` it still doesn't read the CLV block). Kept: every game-winner side (the panel's guards: fair ≥ 20%,
    price < 97¢, a sportsbook or live chance, never a started game's pre-game chance) and every pre-game strike whose
    fair beats Kalshi's ask plus the fee. `grade` = `cand` when it also passes the panel's own rule (single_candidates'
    2.5¢ and 4%; the spread/total bar, its 6% and the CLV block), else `wide`. `smart_buy_universe` scores them with the
    same `simulate_exit` and verdict columns (`skip`, `strict`, `pays`; `old` = 1 for `cand`), never-scored first then
    nearest games, once per market every 30 min within 3 h of its game or in play (`SB_UNI_NEAR`), else every 3 h
    (`SB_UNI_FAR`); a market the panel or a Buy idea scored within that time is skipped (`SB_CACHE["tk"]`, capped);
    a pool older than 15 min (live: `LIVE_POOL_AGE`) or a game that started since is not scored. ≤ `SB_BUDGET` (0.15 s)
    of simulation a pass. The watcher's `smart_buy_universe(odds)` runs it in the shadow engine (H), **outside
    `odds.lock`**, after each full round and each quick round; rows go in short transactions (`_sb_insert`, 500 at a
    time, guarded like `_price_insert`). Scoring makes no request (prices in hand); universe markets are **not** added
    to the price recorder, so `price_path` growth is unchanged. Their results are filled by `sb_resolve`'s public
    Kalshi results read like every checked bet, **after** the gate's own bets (panel/idea sets first, universe in a
    second batch). New column `exit_shadow.grade`.
    **Growth:** ~400 markets a day × ~10 checks before compaction; `_sb_compact` (in `price_prune`) keeps only each
    universe market's first check and last check before its game per grade once a day has passed since the game (or,
    with no start time, since the check); universe rows ≤ `SB_UNI_MAX_ROWS` (80,000, oldest first), and when the table's
    own 200,000-row cap bites, universe rows go first: the gate's own rows always keep 120,000. ~1,000 universe rows a
    day after compaction × 60 days = 60k. CPU ~20 s a day.
  - **What learns from what (`_sb_results`).** One row per bet (keyed by its tickers), its last check before the game.
    `wide=False`, the **dial's evidence** (two-way steps, the 30-result count, `own`, the knob stepper) is exactly the
    gate's own checks, panel candidates and Buy ideas, as before this change (filtered in SQL). `uni=True` adds universe
    `cand` markets, at most one per game and none on a game a panel bet or Buy idea covers (a game's strikes move
    together), and feeds **only** the stricter-only early looks (4). Never in the dial: universe `wide` rows (a different
    population: the biggest edges are the ones most often a pricing mistake, so mixing small-edge bets into a band would
    make it look better than the candidates the gate judges, i.e. looser) and the backfill (smart sell's settings today
    were tuned on those same bets: a look-ahead). `wide=True` (every scored bet) feeds the paper book and the card; each
    bet carries `gate_skip` (what the gate itself said, from its own last check) and `first_price`. The card's
    "skipped/saved", "What it checked this week" and "Predicted vs what happened" still count panel candidates and Buy
    ideas only; `smart_buy_ideas_gate` reads `source='idea'` only.
  - **2. The paper book (`sb_paper` table, `sb_paper_build`, every 6 h, H, outside the lock).** For every scored bet: its
    role (`stake` = panel-grade and kept by the gate; `skip` = the gate turned it down, scored at $5, never staked;
    `extra` = below the panel's rule but Smart Buy's own pick, `smart_buy_ok`; else `watch`), the stake graduated sizing
    would give it (`_size`: quarter Kelly on the 30%-shrunk edge, $2 minimum, ≤ 5% of the base; none when there is no
    Kelly edge at the fair chance; each day best expected dollars first, at most 2 a game, until the day's panel budget is
    used, stakes and extras each with their own budget; less than $2 of room = not bought) and what that stake made if
    held. CLV for singles/spreads/totals from the first panel-grade check's price (when a graduated buy would have
    bought). The base is the panel's saved one (`combo_sizing.json`), else the bankroll setting: never a Kalshi read.
    Its own table: never `panel` (the $300 gate), `ledger` or `analytics()`'s gate numbers. Follows the real panel's overlap and share rules (#291: one straight bet per game and family, spreads/totals at
    most max(2, 30% of 10) a day, at most 10 bets a day per budget) but not its ahead floor, fill cap (depth is not recorded) or
    approval-time buy, so it is a progress line, not a gate.
    `sb_paper_leagues` (cached 2 min) feeds the Results card's **"Bigger stakes, on paper: not yet"** line per league:
    the bar counts ONLY live-scored (never backfill), panel-grade, staked, settled bets, one per game a day (settled,
    dollars ahead, share of days up, CLV, whether the skips helped); extras and history are kept apart (`extra_n`,
    `hist_n`) and never count. Display only: nothing acts on it; Hard rule 2's graduation is still not built.
    The card says "Scored on paper: N bets, M settled" with the split ("133 panel picks · 63 other markets the Mac priced
    · 191 past bets"), a learning league notes "only bets good enough for the panel count", and an empty card with paper
    bets says so instead of "Nothing checked yet".
  - **3. Backfill (`smart_buy_backfill`, `source='backfill'`, daily, ≤ 3 s of simulation a run, resumes at the next
    pass; H, outside the lock).** Two honest sources: the panel items in history (real and paper panels; the fair chance
    and price they were chosen at, the price really paid, a known result from the item or, for a YES single, the
    ledger; checked before the game) and `line_fairs` (every spread/total strike the engine priced, the fair it used,
    Kalshi's ask and the settled result: its last check before the game, with a positive edge, graded by today's
    spread/total bar; the CLV block isn't replayed). Rows are dated at that check, carry the result and no gate verdict
    (`skip` null, `strict` 0). A bet with any exit_shadow row already is skipped: re-running adds nothing, a bet scored
    live is never counted again; one odd item is skipped, never the run. Kept out of the dial and the graduation bar.
    Not done, no honest inputs: bets placed on Kalshi directly and game-winner checks outside the panel (no fair chance
    or start time with a result), and combos' in-play paths.
    On a read-only copy of Pete's history (2026-11-21): 191 bets (6 panel bets, 185 strikes): NCAAF 132, NCAAMB 49,
    NHL 8, NBA 2.
  - **4. Borrowing sooner, stricter only (`SB_BORROW_N` = 10, registry `sb_borrow_n`).** A group (everyone, a sport, a
    league) under 30 results of its own gets one look per new block of 10 results (its own plus universe `cand`, one per
    game; `early_blk`): `_sb_step` with the same evidence bars, and only a step **up** is kept (`early`, ≤ the soft top 3;
    never down). A league short of 30 uses the strictest of today's borrowed level and the early levels of itself, its
    sport and everyone (`_sb_dial_of`, `_sb_early`; `early: true` on the dial; the card says "already a bit stricter,
    from all leagues' first results"). A lender with 30+ lends only its own level; a group's early level is cleared at
    30 or under 10. At its own 30 a league starts from the larger of the level it borrowed and its own early level; its
    own record then moves it both ways, as before. Universe markets never count toward the 30 or a step down.
  - Tests: `t_sbaccel.py` (the stash and grades, line_candidates unchanged, budget and stagger, cadence, skips, never
    raises, `build_panel`/`smart_buy_filter` byte-identical with the universe on vs off over 60 random panels, relearning
    with universe rows changes no count, level or `own` and only adds an early level, ideas gate untouched, only Smart
    Buy code reads exit_shadow, outside odds.lock, the dial's evidence, compaction (mixed grades and sources) and caps,
    backfill idempotence and no double count, the paper book's roles/sizing/budgets/own table and the bar's evidence,
    borrow-sooner stricter only, the registry); `test_analytics.py` (the card's wording, the empty state, the early note).
- **The knob registry, read-only (issue #228 PR1; no behaviour change).** First step of the self-tuning limits Pete
  opted in to (Hard rule 2). **`KNOBS`** (engine, after `smart_summary`) lists every number smart sell, the loss guards,
  auto-hedge and Smart Buy decide with: `name`, `group` (profit / loss / hedge / sell / buy / evidence / invariant), `cls`
  (`tunable` = a guess that may move on evidence later; `setting` = Pete's setting he let the system raise: `auto_cap`
  (no ceiling), `hedge_cap` (25-150); `evidence` = the bar a change must clear, never moved by data; `invariant` =
  safety/data integrity, with `why`), `label`/`what`, `owner` (live function), `src` (the constant or setting the live
  code reads, `"NAME"`/`"NAME.key"`), `start`, `min`/`max` (a hedge may never lock in under 1x cost), `step`,
  `step_kind` (`add`/`mult`: risk weight x0.85/x1.15), `on_value` (loss cut's first value 0.15), `shared_with` (other
  decisions it drives: confirmation counts also confirm hedges, `SB_EV_MIN` also sets Build's spreads/totals list,
  `LIVE_SPREAD` also live buys, so it must be split before it can move; the old `CASH_SLIP` is split since #228 PR4:
  `cash_slip` is an invariant for your own Cash out retries, `auto_slip` the tunable smart-sell slip),
  `unit`, `stricter` (the direction in which the app does less on its own), `borrow` (`own`/`chain`/`chain-stricter`/
  `none`), `learned` (the function that already moves it) and `metric`/`judge`. `KNOB_BY`, `KNOB_GROUPS`,
  `KNOB_EVIDENCE` (PR2's bar above) and `KNOB_BRAKE` are written down; **no live code reads any of them** (only
  `analytics` calls `knob_view`). Numbers that were inline are now module constants with the same values so the
  registry can name them: `EXIT_Q_MIN`, `EXIT_EST_SMART`, `EXIT_EST_TP`, `CUT_ACCEPT`, `TRAIL_ARM_COST`, `TRAIL_FLOOR`
  (exit_policy), `SB_ROUTE_EXIT` (simulate_exit), `SWING_BASE`, `CHECKPOINT_LAM`, `SL_UNDER`, `HEDGE_LOCK_COST`/
  `HEDGE_LOCK_SHARE`/`HEDGE_LOCK_EXTRA`, `SINGLES_SELL_AGE`, `DISC_PRE`/`DISC_LIVE`, `CUSHION_PER_PICK`/`CUSHION_MAX`;
  `t_exitpolicy`, `t_replaypolicy`, `t_hedge`, `t_stoploss`, `t_cutloss` pass unchanged. **Invariants listed:** Pause,
  the Pi never trades, Pete's switches (Auto cash-out, Smart sell, Let it ride, auto-hedge, the stop-loss override,
  "I'll sell it"), rule 8, `ACCEPT_WAIT` 15 s, `CASH_RETRIES` 3 (`AUTO_CASH_RETRIES` 9 for auto cash-out, Pete 2026-11-23), `OFFER_LIFE` 150 s, caps fail closed (120 s), fresh
  score (150 s start; the loss-sale tolerance is learned, 90-300 s, `learned_guards`), in play, live price age (180 s), live-buy score age (120 s), singles' price age (180 s), a real fresh
  offer before any sale or hedge, secrets. **`knob_view()`** (`analytics()["knobs"]`, cached with it) gives every knob's
  start/bounds in plain words (`knob_say`) and, for the six already learned per league (floor, risk weight, loss cut,
  the loss guards' timing and fall, Smart Buy's dial), the value per league and whose record set it, by the same walk
  as `smart_params`/`stoploss_params`/`sb_dial` (a damaged league entry hides only that league; Mix listed like a
  league; never raises, an error = `{}`). **Results › What's working › Selling:** a folded card "🎛️ The numbers selling
  runs on" (`knobCard`, `watcher/spa/knobs.js`): groups, value/start/range/source, league chips, the bar a change must
  clear, "Never moves by itself" with reasons; only the fold and chips are controls. Tests: `t_knobs.py` (completeness,
  bounds, every `src` equals its start, no inline numbers left, nothing but analytics reads it, per-league values equal
  the live resolvers, never raises), `test_knobs_ui.py`.
- **Self-tuning: the stepper, holdout and brake, in shadow (issue #228, PR2).**
  Pete (2026-11-21): the guessed sell, hedge and loss-cut limits self-adjust per league on evidence; invariants never.
  PR2 builds the machinery and runs it **in shadow only**: it writes down what it would change; **no live decision reads
  it**. `smart_params`, `stoploss_params`, `sb_dial`, `exit_policy`, `hedge_guard`, `auto_cap` and the live tuners
  (`smart_tune`, `_sl_tune`, `smart_buy_learn`) read their own constants and files exactly as before (`KNOB_MODE =
  "shadow"`).
  - **Resolver** `knob(name, league)`: the league's own recorded value, else its sport's, else everyone's; a borrowed
    value only **stricter** than the start (`knob_stricter`: towards the registry's `stricter`; `borrow: own` knobs such
    as the loss cut are never borrowed; this is #259's rule, enforced here and not yet in the live `smart_params`); the
    start while the league is braked or nothing is recorded. Invariants and evidence knobs give their live value.
    `knob_cap(name)` (#260) keeps Pete's own `hedge_cap`/`auto_cap` apart from any system raise: the larger of Pete's and
    the raise (the raise never over the registry ceiling: $150 hedge, none for auto_cap), Pete's own while any league is
    braked; Pete's own value is never lowered or clamped, even above the ceiling; an unreadable hedge cap is the default
    $100, never "no limit". Nothing raises a cap in PR2.
  - **State** `combo_knobs.json` (git-ignored by `combo_*.json`; read-modify-written under `file_lock`, read back
    after the write so a failed save raises, without the money-state alarm): per group (`all`, each sport, each league) the would-be values `v`, `step_at`, `why`, the last run's
    rows `last` and a short `hist`; `brake` per league; `settings` = Pete's own caps and any system raise (#260);
    `_at`/`_next`/`run`. Every proposal is also a row in the history file's **`knob_shadow`** table (knob, league,
    from, to, status, gain, share, band, t, new, holdout gain and count, words, the group's bet count and stake, the value
    the live code uses for that group today, and the bar's version), "thin" rows included, kept 180 days.
  - **Stepper** `knob_tune` (weekly, `KNOB_TUNE_EVERY`): for each group and each `cls == "tunable"` knob with a judge,
    one step either way (`knob_candidates`: `add` or `mult` steps, clamped to `min`/`max`; a knob that starts off
    switches on at `on_value`, and off from below its range), every other knob at the group's current value, judged by
    the registry's judge (`knob_judge`): **`_replay`** for the profit floor, risk weight and loss cut (the cut only where
    the live loss guards would have held, `_cut_guard_ts`), **`_sl_replay`** for the loss guards' timing and fall,
    **Smart Buy's band** for its dial (a bet the new level skips loses its result, one it keeps gains it, $5 each).
    Groups start from today's live value from their **own** record (`_knob_seed`), never a borrowed one. Pete's bar
    (`knob_evidence`, `KNOB_EVIDENCE`): **10+ bets the step changes, a gain of 2%+ of everything the group staked, 2+
    standard errors from luck (t of the band's per-bet gains, sample standard deviation), 20+ results from games after the group's last step, and
    the newest 30% of the group's bets (by start) must gain too** on at least 3 bets the step changes (`KNOB_HOLD_MIN`); the bars are on
    all the bets, the holdout must agree. A group needs `SMART_MIN_N` (30) / `SL_MIN_N` (50) / `SB_LEARN_N` (30) results
    of its own first ("thin" otherwise). **One step per group per run**: the biggest gain; ties go to the smallest change
    (in steps), then the registry's order; other steps that clear the bar are noted as "qualifies", a step failing only
    the holdout as "vetoed". Smart Buy's soft top (level 3 under 100 results) holds. Never stepped: invariants, evidence
    knobs, settings; **tied** knobs (`KNOB_TIED`: `swing_base` moves only through the risk weight, #258); **shared** knobs
    (`shared_with`: `sl_checks`/`sl_span`/`sl_gap` with hedging, `cash_slip`, `live_spread`, `sb_ev_min`), which must be
    split first; knobs whose judge can't take them as a parameter yet (exit_policy's constants: PR3; hedges: PR6; Smart
    Buy's simulator constants: PR7), listed as "waits". #258's bounds: in a **one-of** set (`KNOB_ONE_OF`: swing base /
    risk weight; the lock-in trio) only one knob may stand off its start per league, and the **risk product**
    (`KNOB_PRODUCT`: risk weight × swing base × checkpoint, each as a share of its start) stays inside 0.5×–2.0×.
    A braked league is skipped. Time-bounded (`KNOB_BUDGET` 60 s, the bet reading and each replay included); a run cut
    short continues a day later from the groups not yet judged in that weekly cycle (`run.cycle`), and a group cut in the
    middle takes no step; a run that hits an error waits a day too (in memory, `KNOB_RUN`, and in the file), and the card
    says why (`run.why`). One replay cache is shared across groups. Never raises, Pi never (`ROLE_BACKUP`).
  - **Brake** `knob_brake_pass` (every 30 min, `KNOB_BRAKE_EVERY`): per league, the history file's real automatic sales
    (`sell_log` `result='sold'`, not the Pi; profit = the offer after the single-bet fee minus that share's cost; **one bet
    counts once** however many parts it was sold in) made after its last brake **ended** (sales during a brake never count
    after it) and within 30 days. `knob_brake_check`: the **last 4 all lost money**, or (with 4+ sales) together they
    **lost more than 5% of what they staked** (`KNOB_BRAKE`). Shadow records "would brake": the league's would-be values
    back to their starts for 14 days, its next step needing 20 new results, a `knob_shadow` row, and **one push per league
    per 14 days**, only when it would change something (a value off its start), worded without the notifier's urgent
    words so it goes in the digest ("Self-tuning test, nothing changed: ..."). Information only.
  - **Watcher:** `shadow_loop` calls `H.knob_pass()` (brake, then stepper) **outside `odds.lock`**, after the smart-sell
    scorecard; logs its lines ("knobs: ...") and hands the push lines to the notifier. Never raises.
  - **Results › What's working › Selling:** a folded card "🧪 What self-tuning would change" (`knobShadow` in
    `watcher/spa/knobs.js`, data `analytics()["knob_shadow"]` = `knob_shadow_view()`, read from the file only): the header
    counts steps and brakes; opened, "A test run: nothing changes yet", the bar in plain words, last/next run, league
    chips, per league "Would change", "Also clears the bar", "Held back by the newest bets", "Where the test has it now",
    a brake (test) banner, the count of steps that didn't clear the bar, what needs more results; which knobs are tested
    so far and which wait or are shared. Only the fold and the chips are controls. The header keeps its focus ring.
  On Pete's real history (read-only copy, 2026-11-21): 30 settled bets with recorded prices in 60 days, so every league
  is thin; for everyone, switching the loss cut on at 15% would have gained $6.67 on 6 bets (4.8% of stake, 4.5 SE, the
  newest 30% agree) but is short of the 10-bet band. No brake.
  Nothing touches Pause, can_trade / the Pi, rule 8, caps, the tap lock or any buy/sell path. Tests: `t_knobstep.py`
  (the bar fires only when every part holds; the holdout veto; bounds, mult steps and on/off; borrowed only stricter;
  the resolver and the brake; #260's caps; #258's tied / one-of / product; one step a league, ties; invariants,
  evidence knobs and settings never judged; shared/tied/waiting knobs never stepped; thin histories do nothing; the live
  tuners' files untouched; weekly; 20 new results; errors and the time budget; the Pi; the brake's streak and month rules,
  the Pi's rows, one push, reset, no re-trigger from old sales; with the shadow on every live decision byte-identical:
  `smart_params`, `stoploss_params`, `sb_dial`, `exit_settings` and 400 `exit_policy` answers per league, `hedge_guard`,
  `auto_cap`, `kalshi_discount`, the files and settings), `t_knobs.py` (only analytics and the watcher's `knob_pass` touch
  the registry; no live code calls `knob()`), `test_knobshadow_ui.py`.
- **Self-tuning: smart sell's exit numbers go live (issue #228, PR3).**
  Pete (2026-11-21): the guessed selling limits self-adjust per league on evidence; invariants never. PR3 is the first
  step that changes live selling, behind a master switch, and only for smart sell's **exit numbers**.
  - **The switch.** Settings › Money › **Let smart sell tune its own numbers** (`knobs_live`, shared setting, in
    `SHARED_KEYS` and the web app's `SET_KEYS`). **On by default**, under Pete's standing #228 opt-in (guessed limits
    self-adjust per league on evidence; the brake as he set it). `knob_switch_on()` reads the shared settings file (like
    the other switches), at most every 10 s; unreadable = off. **Off = byte-identical to before this PR**: every exit
    decision reads the constants and smart_tune's file exactly as before (its old either-way borrowing included) and
    PR2's stepper only proposes.
  - **What is live** (`KNOB_LIVE`): the profit floor, risk weight and loss cut (`smart_floor`, `smart_lam`,
    `smart_loss`), the least chance to take a profit (`exit_q_min`), the two estimate allowances (`exit_est_smart`,
    `exit_est_tp`), take profit's minimum (`tp_min_gain`), the lock-in numbers (`trail_arm`, `trail_arm_cost`,
    `trail_drop`, `trail_floor`) and the loss cut's accept (`cut_accept`). Everything else stays shadow (as of PR3; PR5
    made the loss guards `sl_*` and the hedge confirmation counts live, below): the hedge lock-in knobs, Smart Buy's dial and constants, the shared and tied
    knobs. Never tuned: Pause, can_trade / the Pi, rule 8, cap fail-closed, fresh score/price age, in-play, a real fresh
    quote before a sale, the stop-loss/hedge/break guards, secrets.
  - **exit_policy takes its numbers as parameters** (`prm` keys `q_min`, `est_smart`, `est_tp`, `tp_min`, `trail_arm`,
    `trail_arm_cost`, `trail_drop`, `trail_floor`, `cut_accept`), each defaulting to its constant (the registry's start),
    so a caller that passes nothing decides exactly as before (`EXIT_POLICY_VERSION` 2). `_replay` passes them (`ex=`)
    and can replay Pete's own take-profit % (`tp=`); its defaults are unchanged.
  - **The live read path.** While the switch is on, `take_profit_reason`, `single_sell_reason` and `exit_settings`
    (Smart Buy's simulator and the exit replay play the same policy) add `knob_exit_prm(tickers)` (only the numbers that
    differ from their start; `{}` when off, braked, nothing learned or on any error), and `smart_params` answers through
    `knob_smart_params` (falls back to the old walk, logged, if it ever errs). Per number, `knob_live_value`: the league's
    own value, else its sport's, else everyone's; **a borrowed value only stricter** than the start (#259; the loss cut is
    never borrowed). While a league's **live** brake holds its own values are set aside: the start, or a borrowed
  value when that is stricter (a brake never makes selling looser; a test brake recorded while the switch was off never
  changes live selling, `_knob_braked_live`). A group's own value is self-tuning's record (`lv` in
    `combo_knobs.json`, with when, `lat`) unless smart_tune moved the same number later (while the switch was off), else
    smart_tune's own (n ≥ 30) for the floor/risk/loss. A recorded value outside the registry's bounds or not a number is
    ignored (`_knob_valid`). `combo_knobs.json` is cached 60 s for the sellers (`knob_state_cached`; this process's saves
    refresh it at once).
  - **One mover per value (#267).** With the switch on, `smart_tune` stops moving the floor, risk weight and loss cut (it
    still counts `n`/`ret` and still tunes the loss guards); `knob_tune` moves them, starting from smart_tune's own
    values, and **never writes smart_tune's file** (or any setting or CFG). Every run starts every knob from the value
    live uses for that group's own record (re-read each run; the shadow no longer drifts from live).
  - **The stepper, live.** Weekly, per group: at most **one live step** (exit knobs, status `stepped`, `lv`/`lat`,
    `lstep_at`, a `hist` entry with `live` and the words; every live knob is judged from the value live really uses, a
    borrowed stricter one included, `knob_live_value`; at everyone's or soccer's level a step is live only when a league
    would take it, i.e. stricter than the start and not the loss cut, else it stays a test) and, separately, at most one shadow "would step" (the loss
    guards, Smart Buy's dial; `v`, `step_at`). Judges: `_replay` for the floor, risk weight, loss cut (only where the
    live loss guards held), least chance, take profit's minimum, the lock-in numbers and the cut's accept, run with
    Pete's own take-profit % and lock-in switch; the estimate allowances wait (the replay has no real Kalshi offer to
    set against the estimate: PR4). #258's bounds still apply (one of the lock-in trio off its start; the risk product).
  - **The bar, with a real holdout (#264).** `knob_evidence` now uses only bets from games **after the group's last
    step** (live and shadow apart), split by start: the step is chosen on the **older 70%** (10+ bets it changes, a gain
    of 2%+ of what those bets staked, 2+ standard errors from luck), and the **newest 30%**, which played no part in
    choosing it, must gain too on 3+ bets it changes; 20+ results since the last step. **#268, decided:** tightening
    needs the same bar as loosening (one bar both ways; nothing is waved through because it is "safer").
  - **The brake, Pete's #266 ruling, refined by #284 (PR4 below).** A sale is a **loss only when holding was expected
    to pay more than the sale got** (never merely "sold for less than it cost": a loss cut that saved money did its job).
    `_knob_brake_sales`: one row per bet however many parts, sold = Kalshi's ledger proceeds after the fee when known
    (else the offer after the single fee), holding = what holding was expected to pay at the time of the sale
    (`knob_sale_expect`, PR4; PR3 used `sale_outcomes`' realized figure); a bet still waiting for its result, or void, counts neither way;
    only the app's own (not the Pi), after the league's last brake ended, within 30 days. Fires on 4 such losses in a
    row, or (4+ sales) the month's sales getting more than 5% of their stake less than holding. **Live:** the league is
    back on its starting numbers for 14 days (its own values are set aside while it holds, a stricter borrowed value
    still applies; its own self-tuned values are put back to the start, newer than anything smart_tune set, so they
    stay there until a new step clears the bar), logged `braked`, **one push** per league per 14 days when it changed
    something ("Self-tuning brake: in NBA, ... Nothing to do; it can start tuning again after <date>."). A brake that
    changed nothing doesn't restart the league's evidence window. Pete's #284 rulings (PR4): the loss is measured on
    the expectation at the time of sale, and a reset is never looser than what the league had learned.
    Shadow (switch off): "would brake", as in PR2.
  - **Every change is logged and shown.** `knob_shadow` rows (`stepped` with knob, league, from, to, why; `braked`), the
    watcher's log ("knobs: self-tuning changed NBA: ..."), and Results › What's working › Selling: the card becomes
    "🎛️ What self-tuning changed" while on (header counts changes and brakes; per league "Changed", newest first, with
    date and the evidence in plain words; a live brake banner; "Tested, not live yet" for the shadow knobs; "Where it
    stands now"), "🧪 What self-tuning would change" while off. The registry card says which numbers tune themselves and
    shows them per league while on. Only a brake pushes.
  On Pete's real history (read-only copy, 2026-11-21): smart_tune's file has every league at the start (n under 30), no
  `combo_knobs.json` yet; a live run steps nothing (everyone: 32 bets, no step clears the older-70% bar; every league
  thin) and the brake has one finished automatic sale. **So turning this on changes no decision today**; the first live
  step needs a league (or everyone) with 30+ settled bets and a step that clears the bar.
  Tests: `t_knoblive.py` (switch off: 5,000 random combo and single decisions plus smart_params / exit_settings
  byte-identical to the verbatim pre-PR code, `fixtures/exit_knobs_old.py.txt`, with self-tuning's record full of
  learned values; switch on with nothing learned and with only leagues' own values: identical; exit_policy with the
  starts passed in = none; each number moves the decision; a learned value changes only its league, borrowed only
  stricter; the brake on the new measure, 14 days, one push, the starts kept after; one live step a group, the bar, the
  holdout veto, judged only after the last step; smart_tune stops moving floor/risk/loss while on; never smart_tune's
  file, a setting or CFG; the Pi; damaged values), `t_knobstep.py` (PR2's checks with the switch off, the new split),
  `t_knobs.py` (who may read the registry; knob_view mirrors smart_params with the switch on), `t_exitpolicy.py`,
  `t_safety.py`, `t_tune.py`/`t_replaypolicy.py` (smart_tune with the switch off), `test_knobshadow_ui.py` (both cards),
  `test_knobs_ui.py`, `test_analytics.py` (the Settings switch, on by default, saves both ways).
- **Self-tuning: the brake on expectation, real offers in the judge, the slip split (issue #228, PR4).**
  Builds on PR3. Same switch (`knobs_live`, on by default; **off = byte-identical**:
  every exit decision and every automatic sale's slip are exactly as before this PR). Pause, can_trade / the Pi, rule 8,
  caps failing closed, fresh score/price age, in play and a real fresh offer before any sale are untouched.
  - **The brake, Pete's two rulings (2026-11-22, #284).**
    - **(a) A loss is measured on what holding was EXPECTED to pay at the time of the sale**, not on how the game ended
      (refines #266). `knob_sale_expect(row)` reads only what the sale log recorded at the sale, on the footing smart sell
      itself uses: a **combo**'s offer against Kalshi's usual offer at the logged chance (`kalshi_discount` in play or
      between games x chance x payout x the share sold); a **single**'s sale after its fee (`single_fee` at the bid)
      against a sale at the logged chance less half the bid/ask gap it sold into (a single only sells at the bid; the ask
      is logged from this PR, `sell_log.ask`; before that half the widest gap smart sell sells into, 3 cents; at least
      `KNOB_BRAKE_BID`, 1 cent), after the same fee, x the contracts sold. Each bet counts once (its parts summed); a part with no logged chance doesn't count; a sale counts as soon as
      it is made (no waiting for sale_outcomes). The sale log now records whether a game was under way and a single's ask
      (`sell_log.live`, `sell_log.ask`, added on start; if they can't be added the sale is still saved without them; older
      rows count as in play, Kalshi's lower discount, so they are judged gently).
      Without this footing every sale would count as a loss by construction (Kalshi's offer is ~82-88% of fair; a single
      sells at the bid after a fee), so this is the only threshold change the math needed; 4 in a row, more than 5% of
      the month's automatic-sale stake, 14 days and one push are unchanged (`KNOB_BRAKE`).
    - **(b) When it trips, a league goes back to its start numbers but never looser than what it had**: per knob the
      stricter of the start and its current value (`knob_stricter_of`, the registry's `stricter` direction; for the loss
      cut, off is strictest). `knob_brake_pass` puts back only the numbers looser than their start (`reset` lists them;
      nothing looser = recorded, no push, the evidence window not restarted); while the brake holds, `knob_live_value`
      gives the strictest of the start, the league's own value and what it would borrow. The shadow brake does the same to
      the test's values.
    - Words: the push ("...got less than holding was expected to pay when they sold ... back on its starting numbers for
      14 days (any number it had made stricter stays)"), the Results card's brake banner, its intro, the registry card and
      Settings › Money's switch text say the same.
  - **The judge replays against real Kalshi prices (#285).** `knob_tune`'s replay judge now runs `_replay_real` (the plain
    `_replay`, used by `smart_tune`, `sim_exit` and the lab, is unchanged): the same exit_policy decision, but
    - a **combo** sees the real Kalshi offer recorded within an offer's life before that moment (history `offers`,
      `real_offer=1`), as live does, so the estimate allowances matter; it sells at that offer, else at the next real one
      recorded within an offer's life (the same quote re-written every 2 minutes counts once; live asks Kalshi for one), else at the estimate; only when it reaches the slip x
      the line, and never under what was paid unless cutting a loss (live's own guard);
    - a **single** is valued and sold at its recorded bid on the pick's side (`price_path`, within `SINGLES_SELL_AGE`; a
      NO pick reads the YES book the other way), never into a gap wider than `LIVE_SPREAD` (a NO pick, whose recorded chance is the YES price, replays as before);
      with no recorded bid, as the
      plain replay (the chance after the fee, less 1 cent).
    - **Haircut for loosening steps** (`knob_loosens`: a step that has the app sell sooner or more often): both sides of
      the comparison are replayed with `KNOB_HAIRCUT` on any price that is not a real recorded one (a combo with no offer
      sells at 97% of its estimate, an offer right at the slip line; a single with no bid 3 cents under its chance, half
      the widest gap smart sell sells into). Tightening steps are judged without it. Real recorded offers and bids are
      never cut.
    - **Sold bets join the evidence** (`_knob_items`): real combos that smart sell cashed out (which `_tune_items` leaves
      out; never your own Cash out taps), only when their recorded prices run on to the end of the games (a cashed combo's
      own ticks stop at the sale), with riding to the end = what holding paid (sale_outcomes' result on the ledger or the sale log; unknown or void =
      left out), and a panel combo is counted once (the bets table's copy is dropped). `smart_tune`'s own evidence is
      unchanged.
    - Now judged: the two estimate allowances (`exit_est_smart`, `exit_est_tp`) and the slip (below). Same bar (PR3:
      older 70% / newest 30%, 10+ bets, 2%+, 2+ SE, 20 new results), one mover per value (#267: nothing else moves them).
  - **The slip, split (#285).** `CASH_SLIP` drove both smart sell's own acceptance of a combo's real offer and the
    retries after a buyer backs out. Now `auto_sell_now` reads **`AUTO_CASH_SLIP`** (97%, the registry's new tunable
    `auto_slip`, live through `knob_auto_slip(tickers)`: today's 97% while the switch is off, nothing is learned, the value
    is damaged or on any error; a borrowed value only stricter; kept while braked only when stricter), and
    `_accept_with_retries` keeps `CASH_SLIP` (registry `cash_slip`, now an invariant: self-tuning never changes how your own
    Cash out tap behaves). **Pete's decision, 2026-11-23:** auto cash-out's retries no longer use `CASH_SLIP` ("I don't
    think it needs to be within 97% of the first price, but it should definitely stay above the smart sell line"): up
    to 10 accepts a round (`AUTO_CASH_RETRIES` 9, "let it retry 7, 8, 9 or even 10 times"), each on a fresh offer that
    must clear the smart-sell line the sale was made on (threshold x the path's slip x share), and, for a sale taking a
    profit, cost ("It should only sell at a loss if that's a way to try to minimize losses. Not when there's still an
    opportunity for it to get profit."); a loss-cutting sale (learned cut, guarded stop-loss, first offer already below
    cost) may go below cost down to the line, but never under 97% of its first offer (a loss cut's line is near 0).
    Your own tap keeps `CASH_SLIP`.
    After a failed round there is no 10/60-minute wait for combos (Pete, 2026-11-23: "10 minutes and 60 minutes is
    crazy. It should retry based on changes in the game, not some arbitrary number of minutes"): the combo is tried
    again only when a score, a game's status (live, a break, final) or a pick changes, or its chance, a newer real
    offer or the smart-sell line moves 5% (`COMBO_RETRY_MOVE`; at least 2 points of chance / 25 cents), never twice
    within `COMBO_RETRY_GAP` 5 s. Singles keep their #334 back-off.
  - Card fix: a league braked before any stepper run is now shown on the Results card (it was hidden).
  On Pete's real history (read-only copy of `combo_history.db`, `combo_smart.json`, `combo_discount.json`,
  `combo_smartbuy.json`; 2026-11-22): the judge has 39 settled bets in 60 days (33 as before plus 6 combos smart sell
  cashed out with known results; 34 with enough recorded prices; 8 with real offers, 293 offers in all; 2 with recorded
  bids). Everyone (34) is the only group over 30; nothing clears the bar (best: the loss cut on at 15%, +$3.67 on 3
  changed bets, needs 10); every league is thin (mix 12, nhl 8, ncaaf 6, nba 4, ncaamb 3, tennis 1). The brake sees 1
  automatic sale in the last 30 days (college football, $0.42 above what holding was expected to pay): no brake. **So nothing changes today.**
  Tests: `t_knobreal.py` (singles with nothing recorded = the plain replay on 600 paths; a combo passes up a real offer
  under the slip line, sells at a real offer, takes the next real one, the slip, never under cost; the estimate allowance
  now changes the result; singles at the recorded bid, the gap, stale bids; loosening vs tightening, the haircut on both
  sides only for loosening, a real price never cut, a lower floor gains less on the haircut; cashed combos with what
  holding paid, unknown left out, a panel combo once, smart_tune's list unchanged; the market record; `auto_slip` off =
  97% on 2,000 random bets whatever is recorded, on with nothing learned = 97%, a league's own, never borrowed looser, the
  brake keeps a stricter one, damaged = 97%), `t_knoblive.py` (the brake on expectation: loss cuts that beat the
  expectation never brake even when the game came back, no logged chance doesn't count, 4 under the expectation brake
  even when holding really paid nothing, counted at once, singles and combos' footing, the month rule; the stricter-of
  reset live: a looser number back to its start, stricter ones kept, push only when something changed; PR3's checks with
  the switch off on 5,000 states and on with nothing learned, unchanged), `t_knobstep.py` (the shadow brake keeps a
  stricter test value; the allowances and the slip are judged, nothing waits), `t_knobs.py` (the split: auto_sell_now
  reads only `knob_auto_slip`, the retries keep `CASH_SLIP`), `test_knobshadow_ui.py` (card wording).
  Follow-ups filed: #298 (the check list counts a crashed engine test as passed), #299-#302 (profit: the brake's
  materiality band and what it can't see, the sale's own discount, the haircut's stickiness, remaining replay gaps).
- The **Let it ride** slider sets boldness: Cautious sells sooner, Bold later, "Ride it out" turns smart sell off.
  It also still drives the original combo cash-out plan (sell when the offer beats waiting another game).
- Bets Pete places on Kalshi himself are tagged "You, on Kalshi" (the app records every buy it makes; everything
  held when tracking began counts as the app's). The panel avoids games he already bet himself.

- **Self-tuning PR5-PR7: the stop-loss as a 3-way choice, the loss guards and hedge numbers live, break_ok and Smart
  Buy watch-only (issues #228, #306; shipped in 2026.11.21.134).**
  - **#306 (Pete: tighten).** A league's own record may no longer loosen four exit numbers below their start:
    `cut_accept` (min 0.02), `exit_q_min` (min 0.5), `exit_est_smart` (min 0.95), `exit_est_tp` (min 0.9) now have `min`
    = `start` in the registry, so `knob_candidates` only steps them stricter and `_knob_valid` ignores a value recorded
    below the start before this change (the start is used).
  - **Selling at a loss: three choices (PR5).** Settings › Cash out & hedging › **Selling at a loss** replaces the old
    on/off "Manual override" switch: **Never sell at a loss** (no automatic sale below what you paid: neither the stop-
    loss nor the learned loss cut, combos and singles), **Let it tune itself** (the default) and **Allow (guarded)**
    (the old switch on; every guard still holds). Setting `stop_loss_mode` (shared, synced to the watcher, `SL_MODES`);
    `sl_mode()` reads it, and an older saved file with only `stop_loss` reads as Allow when it was on, else Let it tune
    itself (nothing is rewritten; anything unreadable = Let it tune itself). The web app writes both, keeping
    `stop_loss` = (mode is Allow) for older copies (the Pythonista app, a watcher not yet updated). Let it tune itself
    starts OFF in every league: `sl_allowed(tickers)` is true only with self-tuning on and the league's **own** record
    having turned the new knob `sl_auto` on (borrow `own`: never borrowed; off while its live brake holds). `sl_auto` is
    judged by the loss guards' replay (`_sl_replay`: on = what selling at a loss would have got, on a sale price cut to
    97% for this loosening step (#285); off = held) on Pete's bar. Turning `sl_auto` on needs 3 standard errors
    (`KNOB_EVIDENCE_STRICT`), not 2. With Never, a single never sells below what it cost either. A tuned stop-loss sale
    says "Stop-loss (tuned for this league)" and logs `sl_mode`. Pete's MacBook Air today has `stop_loss` on, so it reads as
    Allow (guarded): unchanged.
  - **The loss guards and confirmation counts go live (PR5).** `sl_prog`, `sl_drop`, `sl_auto`, `sl_checks`, `sl_span`,
    `sl_gap` are in `KNOB_LIVE`: with "Let smart sell tune its own numbers" on, `stoploss_params` and the new
    `sl_confirm_params` read them through `knob_live_value` (league's own, else sport's, else everyone's, borrowed only
    stricter, the start while braked; smart_tune's own `sl_*` record counts as the league's own, as before), and
    smart_tune's `_sl_tune` only counts while the switch is on (one mover, #267). The confirmation counts are **split
    from the hedge's** (`hedge_checks`, `hedge_span`, `hedge_cgap`, constants `HEDGE_CHECKS/SPAN/CGAP`,
    `hedge_confirm_params`); `_sl_confirm`, `_sl_held`, `_sl_replay`, `_cut_guard_ts` take `cf = (checks, span, gap)`.
    #285 item 2: the stepper judges the loss guards (and the learned cut's guards) from the values `stoploss_params`
    really uses, stricter borrowed ones included (`_knob_sl`), not the group's own only.
  - **break_ok, watch-only (PR5).** The fixed "never at a break" rule becomes the conditional `break_ok(ticker, side,
    sc, now, what)` in `stop_loss_leg` and `hedge_guard`: act at a break only on a fresh two-sided book (gap within
    `LIVE_SPREAD`) whose pick's mid moved `brk_move` (start 8 points, 4-20) since the break began, held on `BRK_READS` 2
    reads `BRK_SPACE` 60 s apart (`brk_fires`), half the move with fresh injury news (`_brk_news`, from a cached report
    only), and a fresh order book read (max_age=0) still showing the move. It **never acts in this build**: `BRK_LIVE =
    False`, and `brk_on`/`brk_move` are not live knobs (start off per league, borrow `own`). Today it only records break
    episodes: `break_watch` (from `auto_sell_now` via `break_watch_held`, and from the guards) notes the pick's bid/mid
    every 20 s+ from prices the engine already read (`PRICE_SEEN`, no new Kalshi or ESPN request) while the game is at a
    break, the price once play resumes, and when the rule would have acted, into table `break_ep`; the leg is also
    price-watched so its path with score lines is recorded. The weekly judge (`_knob_res_brk`: selling at the break vs
    just after it, per contract) needs `BRK_MIN_N` 40 own episodes and the usual bar; its steps are "would step" only.
  - **Hedge knobs (PR6), watch-only for now.** The hedge's confirmation counts are split from the loss sale's and are
    live knobs (no judge yet, so they stay at their start; their minimums equal the start: 3 checks over 3 minutes,
    never looser). `hedge_lock_share` (the 95%) and `hedge_lock_cost` (never under 1x: a hedge never locks in a loss)
    now read through `hedge_beats(hg, whole, tickers)` / `hedge_lock_cost(tickers)`, but are **not live knobs**: their
    judge (new evidence, `hedge_seen_note`: each time auto cash-out weighs a hedge against a due sale, one row per combo
    per 10 min, table `hedge_seen` with the whole offer, what the hedge locks in and costs, the combo's cost, your cap,
    Prefer hedging, and whether the game was in play on a fresh score and not at a break; `_knob_res_hedge` counts a
    hedge at what it locked in on a 2% worse fill, never where the game wasn't in play/fresh) only sees a hedge's least,
    never how the game ended, so the code review found it would always push the share up. They step in shadow
    (`HEDGE_MIN_N` 30 decisions) until a judge on real outcomes exists. **The hedge cap raise** (Pete's opt-in, ceiling
    $150): `knob_cap_step` ($10 a run, 3 standard errors, never above $150, never lowering Pete's value) runs as a test
    only at first (`HEDGE_RAISE_LIVE` is True since release 157); `hedge_cap_now()` (used by `auto_sell_now` and `hedge_fresh`) already honours a
    raise, the ceiling and the brake (your value while any league's brake holds; a live brake clears a raise), so
    turning it on later is one switch.
  - **Smart Buy (PR7), watch-only.** `sb_ev_min` (smallest expected profit to recommend, shared with Build's spreads &
    totals list) is judged on Smart Buy's checked bets with results (`sbev`: a bet the bar drops loses its result); a
    shared knob may now be stepped in shadow when it has a judge, never live. Nothing Smart Buy buys changes. Its other
    constants still wait for a judge (re-simulating each bet).
  - **Also:** `tests/run_checks.sh` now fails an engine test that stops with an error after printing some PASS lines (it
    used to count as passed); that showed `t_idea_inplay.py` reading the watcher from the wrong folder (5 checks never
    ran), fixed. Results › What's working › Selling's footer counts the live numbers.
  - **Never touched (invariants):** Pause, `can_trade`/the Pi, rule 8 (`hedge_unsure`, `rfq_unsure`), caps failing
    closed, fresh score/price ages, in play, a real fresh quote or book before a sale or hedge, secrets. Switch off =
    the old code's numbers exactly. Tests: `t_knobpr567.py` (400 random states off and on-with-nothing-learned vs the
    old functions; #306; stricter-only; sl_auto never borrowed or braked; break_ok never live and its rule; episodes;
    hedge cap ceiling and brake; the new judges' signs), `t_stoploss.py` (the three choices end to end in
    `auto_sell_now`), `t_settings.py` (migration), `t_knobs.py`, `t_knobstep.py`, `t_knoblive.py` updated,
    `test_slmode_ui.py` (the Settings wording, taps saving, no sideways scroll, dark and light).
  - Settings sync: `sl_sync` applies Selling at a loss from the phone and the web app; a message without a valid
    `stop_loss_mode` may only make it stricter (an old "off" turns Allow into Let it tune itself, an old "on" is
    ignored). Hard rule 2's hedge ceiling of $150 went live in release 157 (`HEDGE_RAISE_LIVE = True`).
  - **Release 134 review fixes (Never sell at a loss made honest):** under Never, a combo cash-out whose buyer backs out
    never takes a fresh offer below what was paid (`accept_cash(t, floor=cost x share)` → `_accept_with_retries`;
    Pete's own taps keep the 3% retry rule; under the other choices auto cash-out's retries follow the smart-sell line
    and the sale's purpose, Pete 2026-11-23, above); a single with an unknown cost is skipped, and its
    proceeds are counted after the order's rounded fee (`single_fee(bid, n)`). `_brk_news` reads the injury cache only
    while it is under 25 minutes old, so it can never trigger an ESPN fetch inside auto cash-out. Test: `t_neverloss.py`.
- **No sell line above what a bet can pay (#371; Pete: Live said "Smart sell · sells at $14+" on a $13 bet).** `floor2`'s
  `floor x cost` (1.2-2.0x) is over the payout for a single bought above about 1/floor (about 67 cents at 1.5x), and a combo's
  `wait_threshold` adds `model_cushion` on top of `wait_value`, so lines could never be reached. **The ceiling**
  (`sell_top`): Kalshi's top price is 99 cents (`SELL_TOP`), so a combo sells for at most `pays x 0.99` and a single for at
  most `n x (0.99 - single_fee(0.99, n))`; `sell_line_shown(line, top)` gives `(line, False)` or `(None, True)`. When out of
  reach there is no number: the singles chip says "Smart sell · holding to collect $13" (`sell_over`), a combo "Sell after
  next game · No offer can beat it" (`thr_over`), `plan_words` "No offer can beat that: it pays $13 at most.", and the
  Pythonista card says it won't cash out just to beat the next game (only Let it ride's line; lock in, take profit and the
  guarded cut loss still run). Lines show cents (`cents()` in live.js, `$x.xx` in `plan_words`/`cash_block`) because `money()`
  rounds from $10 up. **Display only, no sell decision changes:** `exit_policy`, `single_sell_reason`, `take_profit_reason`,
  `wait_threshold`, `auto_sell_now`, `plan_cashout`, `tp_ladder` and `cash_nudge` still compare with the unclamped line
  (clamping would have let offers near the top clear a bar they can't clear today). Follow-ups: #375 (profit: should the
  floor be capped at what the bet can reach?), #376 (wording, shipped: one phrase, "no offer can beat waiting", is now used on the do-now card, the combo row,
  `plan_words` and both Smart sell chips; the combo chip (`ssChip`) shows the same hint singles had, "sells at $X+" or the
  phrase, reading the combo's `threshold`/`thr_over`). Tests: `t_sellmax.py`, `test_singlesell_ui.py` (the phrase on the chip
  and the do-now card).
- **Auto cash-out when buyers back out (#372/#385; Pete's decisions are in the self-tuning bullet above).** The success lead
  ("Took the profit...", stop-loss and cut-loss leads) goes out only when the sale really went through; a failed round sends
  one plain note instead (`combo_fail_note`: "Auto cash-out tried to sell <combo>: the buyer backed out N times [and no fresh
  offer came in | and the next offer ($X) was below the line], so nothing was sold." plus when it will try again), at most
  one an hour per combo (`COMBO_FAIL_TELL` 3600 s, `MINE["combo_fail_told"]`). **Retry on changes, not a clock:** after a
  failed round (`COMBO_BACKOFF_STOPS`: cancelled, failed, no fresh offer, offer too low, out of time) `combo_wait_start` saves
  a snapshot in `COMBO_WAIT` (each open pick's game from `leg_score`: state, both scores, at a break; the combo's chance; the
  last offer; the smart-sell line) and `combo_wait_why` lets a watcher pass try again only when a score, a game going live or
  final, a break, a decided pick, the chance (5%, `COMBO_RETRY_MOVE`, and at least 2 points `COMBO_RETRY_MIN_P`), a newer real
  offer (5%, at least 25 cents `COMBO_RETRY_MIN_USD`) or the line moved the same; the new state becomes the baseline; the only
  clock is the 5 s `COMBO_RETRY_GAP`; while waiting it asks Kalshi nothing and logs one line (the next round logs `retry_on`).
  A sale resets it; an unknown outcome is never retried (rule 8). **Up to 10 tries a round:** `AUTO_CASH_RETRIES` 9 (registry
  invariant `auto_cash_retries`), a random 0.3-1.0 s pause before each (`AUTO_CASH_GAP`, `cash_gap`), one extra ask when no
  fresh offer came in, no new try after `AUTO_CASH_BUDGET` 120 s (worst case about 177 s). **The bar** is the smart-sell line
  the sale was made on (`_CASH_CTX.line`; no line = the old `CASH_SLIP` rule); **the purpose** decides below cost: a
  profit-taking sale never takes a fresh offer below cost (`_CASH_CTX.cost_floor`), a loss-cutting one (`rec["stop_loss"]`,
  first offer already below cost) may, but never under 97% of its first offer (`_CASH_CTX.cutting`); 'Never sell at a
  loss' was removed (#479). Before each retry it re-checks Pause, Auto cash-out and `can_trade()` and re-reads the account fresh (`fetch_account(max_age=0)`); if the combo is gone, reduced or the account is unreadable the round stops without selling (`ACCOUNT_STOPS`, fail closed; the auto-sell order is not put back, the next pass re-places it), so a manual Cash out tap in the web app mid-round cannot be double-sold; `restart_when_quiet` also waits (`sell_busy()`, bounded 240 s) while a sale round runs; one
  `auto_sell_now` pass starts no new combo sale after the budget. Rich log in `combo_autosell_log.jsonl` (`round`, `rounds`,
  `tries`, `agreed`, `line`, `floor`, `purpose`, `stop`, `asked_again`, `ask_error`, `low_offer`). Singles keep their #334
  back-off (`SELL_FAILS`). **Words (#384):** the note now ends "Still holding, and we'll keep watching: it tries again when
  the game or the price changes"; the generic fallback no longer repeats the raw error text from `_accept_with_retries`, it
  says Kalshi didn't take the sale this time. When it sells, the retries and the rate limit are unchanged. **Logging
  (#395):** an automatic combo sale that goes through on a retry under the first agreed offer logs `below_agreed` (dollars
  under, in the decision log and the console) and `retry_below_agreed()` counts them (`sell_scorecard()["retry_below"]`); the
  retry bar (the smart-sell line, cost floor, 97% for loss cuts) is unchanged. **Not changed (#396):** a clock retry of a
  stuck loss-cut sale would be a new automatic sale path, against Pete's "retry on changes in the game, not minutes" call;
  a restart already clears the park, so the combo is tried again then. Follow-ups: #383 (loss-cut floor, back-off vs
  hedge, busy hold). Tests: `t_cashretry.py` (also `below_agreed` and the counter), `t_combobackout.py` (also the notes);
  `t_neverloss.py`, `t_hedge.py`, `t_cutloss.py`, `t_stoploss.py` unchanged.
- **"Never sell at a loss": the copy matches Pete's rule (#382, #383; words only).** Pete's rule (2026-11-23): auto-sell never
  sells below what you paid, except when selling now loses less than waiting (the learned loss cut, or the guarded
  stop-loss). A sale that was a profit never retries below cost (superseded under `flex_sell`: see Flexible sell price, `began_at_profit_ended_below_cost`, with the 95%-of-cost profit floor); a loss cut never retries under 97% of its first offer
  (`CASH_SLIP`, kept as is). Checked against the code, which already behaves this way (`auto_sell_now`,
  `_accept_with_retries`, `smart_sell_singles`), so only the wording changed: the auto cash-out explainer, the `below_cost`
  knob description and the stale comment above the stop-loss guard. No decision logic, setting label or number changed. The
  Never setting still also turns the loss cut and stop-loss off (its Settings text already says so). Open, not changed
  (money decisions): a combo's below-cost first offer on a profit reason sells as a stop-loss whenever the guards hold,
  without asking whether a profit is still possible; combo cost floors ignore Kalshi's fee; the 60-minute back-off also
  skips the auto-hedge for a live loss cut (#383 items 2 to 6). Test: `t_sellwording.py`.
- **Sale alerts say the profit or loss (#390).** `sale_result_note(got, cost, cutting=False)` builds the phrase for every success
  message from the cost the app tracks (a combo's `cost` = paid plus buy fees, a single's scaled to the share sold):
  `+$1.42 profit (paid $2.19)`, `-$0.80 loss (paid $4.40)` (plus `, cut to limit the damage` for an automatic loss cut or
  stop-loss, `_CASH_CTX.cutting`), `broke even (paid $4.40)` (compared after rounding to cents). Cost missing, zero, negative
  or not a number: `(cost unknown)` and the old wording; no number is invented. Used by the combo cash-out
  (`_accept_with_retries`, yours or automatic), automatic single sales (`smart_sell_singles`) and your single Sell
  (`single_sell`); hedges and standing orders are buys and unchanged. Wording only. Tests: `t_sellprofit_helper.py`,
  `t_sellprofit_paths.py`.
- **Paper test: capped profit line for favorites bought above ~67c (#375; record only, default OFF).** Smart sell's profit
  line for a single (`max(q*P - lam*P*sqrt(q(1-q)), floor*cost)`) is above what the bet can ever sell for once it was bought
  above about 1/floor, so smart sell never takes a profit on those favorites (`sell_line_shown`'s "over", #371). Pete's call
  (2026-11-24): paper first, default OFF, nothing new automatic; this only RECORDS. `exit_cap_shadow(x, bid)` (called from
  `open_singles` for a held single whose line is out of reach, only when the new setting `exit_cap_shadow` is on; default
  False) writes one row to the table `exit_cap_shadow` with the time, the sale price after fees, today's answer
  (`live_decision`, hold or the reason) and the answer a line capped at `sell_top - EXIT_CAP_MARGIN` (3c a contract) would
  give (`alt_decision`, `alt_line`). Rows are throttled (a changed answer at once, an unchanged one every 5 minutes), pruned
  at 60 days / 100k rows, every error swallowed. Nothing reads the table back. `single_sell_reason` got an optional
  `cap=None` argument that only the recorder passes (always with `track=False`, so no peak moves); with `cap=None` the code
  path is the one that was there. No sell, buy, Pause, cap or rule 8 path is touched. Turning the paper rule into a live one
  is a separate decision for Pete, judged on this record. Tests: `t_exitcapshadow.py` (default off; row contents; the live
  decision identical with the switch on or off over a grid, through `smart_sell_singles`, with peaks and settings untouched;
  throttle, prune, failures swallowed, no reader).
- **Combo cost floor counts Kalshi's selling fee (#382, #383).** **UNCONFIRMED ASSUMPTION, stated plainly:** that Kalshi's
  combo cash-out selling fee equals the single-market taker fee (`single_fee`) has NOT been confirmed against a real combo
  sale. Pete approved building on it, so it is on by default, behind the switch `combo_sell_fee` (config, default `True`);
  set `False` and the cost floor judges the gross offer exactly as before. An offer with no readable `contracts` falls back
  to the old gross comparison and the decision log says so (`fee_note`), so it can never block every auto cash-out; the log
  carries `net` next to the gross `offer`; and a sale whose gross offer is at or above cost but whose net after the fee is under it
  is, when a guarded stop-loss is ready, tagged a stop-loss (`fee_loss`) and worded honestly as a small loss after Kalshi's selling fee
  (release 507 review; before, it read "took the profit"). A real profit is still "take a profit". The cost floor on automatic combo cash-outs now counts the fee the way singles do
  (`single_fee`, rounded up to the cent per order): new `combo_sale_net(offer)` = offer minus `n * single_fee(offer / n, n)`.
  Before, an offer exactly at cost passed every cost floor and still lost the fee. Now:
  - the **below-cost test itself** (`below` in `auto_sell_now`) compares the offer's net of the fee with cost, as singles do.
    An offer between cost and cost + fee used to count as "not below", so a profit sale took it and lost the fee; now it
    follows the existing below-cost rules unchanged (a cut-loss reason or a ready stop-loss sells it as a loss cut; a profit
    reason without a ready stop-loss is skipped, "below what you paid", with `net` logged; Never sell at a loss skipped it,
    see the retirement note below). So a better offer can never be refused where a worse one sells. This changes the INPUT to
    the existing stop-loss-on-a-profit-reason rule (a few cents more offers count as below cost), not the rule;
  - a **retry's fresh offer** must clear the same floor (`_accept_with_retries`: every profit-taking sale, `stop` "offer too
    low"); an offer with no readable contracts falls back to the old gross comparison (`fee_note`), never a block.
- Close to a tightening: nothing sells that did not before, and it only stops sales worth less than cost after the fee. Loss
  cuts (offer already below cost) keep their own rules (97% of the first offer, the smart-sell line). Deliberately **not
  changed** (still open in #382/#383): your own Cash out tap's
  97% retry, the setting wording. Pause, caps, rule 8 untouched. Test: `t_combofee.py`.
- **Loss-cut clock retry for a stuck combo (#396; Selling, auto cash-out when buyers back out, #372).** Pete's decision: a
  stuck combo **loss cut** (never a profit sale) is also retried on a clock, every 5 minutes (`LOSSCUT_CLOCK_SECS` 300), as a
  safety valve for when nothing in the game or the price moves. Until now a failed round parked the combo until the game,
  chance, offer or line changed (`combo_wait_why`), and the park is memory-only. `combo_wait_start` now also records whether
  the failed round was a loss cut (`cutting`), the episode's **first** offer (`first`, kept across rounds) and the clock
  tries used (`clock_n`). `combo_wait_why(..., kind=why)` grants a clock try only when nothing else changed, the wait is a
  loss cut, the sale is not a plan (profit) cash-out, 5 minutes have passed since the last failed round or clock try, and
  fewer than **`LOSSCUT_CLOCK_MAX` 6** clock tries were used for that position (about 30 minutes; after that only a real
  change reopens it; a sale resets it; a restart clears it). Every existing bound still applies, and two are added:
  - **Pause:** `auto_sell_now` returns first when paused; accepts re-check Pause, Auto cash-out and `can_trade()`. **Rule
    8:** an unknown outcome is `check`, its wait is dropped and `rfq_unsure` blocks it; the clock never retries it.
  - **97% of the FIRST offer, across rounds, for EVERY loss-cut round** (review fix: also a round started by a game or price
    change, not only the timed retries): a try whose fresh offer is under 97% of the episode's first offer is skipped and
    logged; inside the round the retries' floor is 97% of that same first offer (`_CASH_CTX.first_offer`), so the price
    cannot ratchet down round after round. **Flexible sell price (below) can loosen this within a round:** a retry's floor
    becomes what Flexible sell allows, down to the 85% backstop of fair value, not a hard 97%. Across rounds the 97% of the
    first offer still holds. (Wording corrected in the release 507 review; no behaviour change.)
  - The smart-sell line, the cost floor for a profit-taking sale and the retired Never sell at a loss floor: unchanged.
    **Only the "cut loss" reason:** a profit reason (smart, take profit, lock in, checkpoint, plan) never uses the clock,
    even when its below-cost first offer sold as a guarded stop-loss (that case now records the wait as a cut, so its later rounds keep the 97%-of-first-offer guard, but still gets no clock try). **Purpose
    re-checked at the clock try:** if the offer is now at or above cost (a profit sale) the try is skipped (`stop` "clock
    retry is for loss cuts only").
  - **Fail closed:** an unreadable account, a combo gone or reduced, or a damaged wait record means no clock try, logged.
    **Logged:** each clock try's decision line carries `retry_on` ("loss-cut clock retry N of 6 ..."), `clock_retry`, and its
    normal `stop`; skips log why; the cap is logged once per wait.
- Cadence (follow-up, not built): 5 minutes is the starting value. Pete said "let it tune itself": a follow-up issue records
  learning the cadence inside a safe band; nothing self-tunes here. No new automatic path for profit sales; nothing loosened.
  Tests: `t_losscutclock.py` (paused, unknown outcome, cap reached, 97% guard, profit-reason and profit-reason-stop-loss
  excluded, unreadable data, line/97% inside the try); `t_combobackout.py`, `t_cashretry.py` unchanged.
- **Flexible sell price (Selling, cash-out retries; ON by default, Pete's explicit opt-in 2026-11-24; Settings > Cash out >
  "Flexible sell price").** When a buyer backs out and the app asks for a fresh cash-out offer, the fixed "at least 97% of
  the first offer" line (your own Cash out tap, and an automatic loss cut) was judged against a price that can be minutes old
  in a fast game. With `flex_sell` on, each retry is judged against the game right now (`flex_decide`, called from
  `_accept_with_retries`):
  - `flex_now` re-reads every open pick: picks in play get their live chance through `combo_live_fair` (a fresh score,
    Kalshi's fresh book, the panel's own live guards); picks not started keep their last chance. It needs at least one pick
    in play, one pick per game, and no spread or total in play. `flex_wait_line` is what waiting is worth now (`wait_value`,
    risk-adjusted with the Let it ride multiple, plus the per-pick cushion, same as `wait_threshold`).
  - An offer is taken when it passes the **safety backstop** (at least `flex_backstop`, default 85%, of the combo's current
    FAIR value now: live chance x pays, NOT discounted by Kalshi's usual offer share (Pete, 2026-11-25); a combo cash-out
    carries no separate fee) and the floors the sale already had, AND one of: the old bar would have taken it; selling beats
    waiting now (offer at or above the wait line); it is a profit (at or above cost) and the chance has dropped 8% or more
    under the holdings' last reading; or it is a loss cut whose learned cut-off still holds on the fresh chance.
  - Automatic profit sales follow the same flexible rule as your tap and loss cuts (Pete, 2026-11-24): when the game moves
    fast they may go below the smart-sell line the sale started on. **A sale that began at a profit may end below cost**
    (Pete, 2026-11-24): in a fast-falling price, refusing can cost more later, so it is judged like any other offer (selling
    beats waiting now, past the backstop). A small loss can result and waiting could have been worse. Every such sale is
    recorded in `flex_shadow.began_at_profit_ended_below_cost = 1` to measure whether it earned its keep. Since the
    release 507 review an automatic profit sale may not accept under **95% of cost** (net of the selling fee) on a retry unless it is a
    real loss cut (`cutting`, with the normal loss guards): the profit floor `FLEX_COST_SHARE`. Otherwise a below-cost retry is
    governed by this rule, the 85% backstop, the guards, the daily limit and Pause.
  - It only ever loosens the old bar and never refuses something the old bar takes (beyond the backstop and the floors).
    **Fails closed:** anything missing or stale (no fresh score or book, a jumpy spread, a spread/total, same-game picks, no
    pick in play, any error) uses exactly the old bar. Switch off = decisions identical to develop.
  - Kept as they were: the daily cap (`auto_cap`), the per-position attempt cap, the 1.5x smart-sell floor setting, Pause,
    rule 8 (an unknown outcome stops everything), known-order outcome checks, and the 85% backstop. With the switch off, or
    stale/missing live info, today's cost floor for a profit-taking sale still applies exactly as before. No new fixed daily
    dollar cap was added (Pete: not needed). When a sale is taken under the first offer, its message says why;
    `CASH_LAST[...]["flex"]` and each try's `flex` hold the verdict.
  - `flex_shadow` (SQLite) records every retry decision: offer, first offer, current fair, usual value, wait value, backstop,
    chance now, mode, reason, accept, and what the old rule would have said. Bounded (20,000 rows), errors swallowed. No sale
    decision reads it; only the fallback learner below does (and it only nudges one share).
  - **Learned fallback share** (`flex_learn`, ON by default, Pete 2026-11-24). When live info is stale or missing, a retry
    must still reach a share of the first offer: 97% (`CASH_SLIP`) to start. `flex_fallback` learns it from this app's own
    record: `flex_shadow` retries joined to `sell_log` (what the position later sold for after a refused retry, or what
    holding paid after an accepted one; a combo cash-out carries no separate fee so the offer is the net cash). Needs 20
    comparable retries (`FLEX_FB_MIN_N`) before a move, moves at most one half-point (`FLEX_FB_STEP`) per hourly evaluation,
    lowers only when waiting lost more than 1% of the offers' value, raises when it gained more, is hard-bounded to 85%-99%
    (`_fb_ok`, so NaN, text or out-of-band values read as 97%), per league (ledger league) once a league has 20 retries else
    global, shrinks back at twice the step when lowering proved too cheap and snaps to 97% after 3 such rounds in a row. A
    learned share under 97% is never below the 85% backstop of what the combo last read as worth (fair value, no Kalshi
    discount). State lives in the `flex_learn` table. Any error or switch off = plain 97% (exactly develop's bar). Applies to
    the tap and loss-cut bar; an automatic profit sale's own bar is its smart-sell line (already tuned by `auto_slip`). The
    Settings row shows the learned value read-only (`flex_fb_view`).
  - Settings: `flex_sell` and `flex_learn` (default True) and `flex_backstop` (default 85), plumbed through DEFAULTS,
    SHARED_KEYS, WATCHER_SYNCED, the watcher's SYNCED and settings keys, the web app and the legacy settings page. Tests:
    `t_flexsell.py` (default on; fast-moving accept; profit not refused; below-cost end flagged, no Never exception; backstop
    refuses a spike; stale input falls back to 97%; OFF identical to develop; loss cut; Pause; rule 8; tap/auto parity;
    shadow errors) and `t_flexlearn.py` (sample threshold, step size, bounds, per-league, corrupt/NaN history, errors,
    streak).
- **The "Never sell at a loss" choice is removed (Pete's explicit decision; supersedes the Never wording elsewhere in this
  section).** Settings > Cash out > Selling at a loss now has two choices: **Let it tune itself** and **Allow (guarded)**. A
  saved `stop_loss_mode: "never"` (any device, an old settings file, an old phone or page) is read as **Let it tune itself**
  (`sl_norm`): migrate on read, no crash, never silently Allow. `sl_mode`, `sl_sync` (phone/web/watcher merge and save),
  `sl_allowed`, the auto cash-out loop and the singles loop all go through it; the web page shows it as Let it tune itself
  too. Gone with it: the auto cash-out cost floor passed for Never, the "skip a single with unknown cost / under cost after
  fee" check, and the flexible rule's Never floor. Below-cost sales are governed by the flexible rule, the 85% backstop, the
  guards, the daily limit and Pause. Untouched: the loss-cut trigger conditions, never at halftime/break/early game/stale
  score, the stop-loss's own guards and per-day limits, rule 8, Pause. Tests: `t_neverloss.py` (rewritten for the migration
  on every path), `t_settings`, `t_stoploss`, `t_knobpr567`, `t_flexsell`, `test_slmode_ui.py`.
- **Sell guards: under-hold note, shared tap marker, closed-bet cache (#244, #400, #407).** **#244, the under-hold note:**
  `single_sell_quote` adds a `{"k": "under"}` warning when a manual single sale brings less than holding is worth: "That's $X
  under what holding is worth (about $Y). You can still sell." `_sell_under_hold` uses smart sell's own hold value
  (`single_sell_reason`, `track=False`, records nothing), or chance x contracts with smart sell off, and says nothing when
  smart sell would sell the bet anyway. Display only: `clears`, `ok`, the checks in `single_sell` and Pete's tap are
  untouched; a failure in the helper is swallowed. **#400, one seller at a time:** the web app and the watcher are separate
  processes, so Pete's Cash out tap (`go` and `singlesell`) writes a short marker (`combo_manual_sell.json`,
  `manual_sell_mark`) and the automatic sellers (`auto_sell_now`, `smart_sell_singles`, `autosell_pass`) skip that bet while
  a fresh marker (under `MANUAL_SELL_MAX` = 90 s) stands, and check it again next round (a skip is logged). One direction
  only: the tap never reads or waits on the marker, a marker that cannot be written never holds the tap up, and a crashed
  tap's old marker counts for nothing. No new sale is made; an automatic sale only waits. **#407, closed-bet detail:**
  `api_closed` answers from a small per-ticker cache (20 s, 4 s for "not found", at most 64 entries) in front of
  `api_closed_work`, the original lookup, so a refreshing page does not rescan the sell log and hold the account lock per
  request. The ticker is checked before the cache. Same answers, fewer scans. Tests: `t_guards2.py`.
- **Learned selling guards (Settings > Cash out > "Let the selling guards learn", `learned_guards`; shared, ON by default,
  effective only with `knobs_live`; either off = exactly develop: same live set, 150 s, a break always blocks, nothing
  recorded).** Pete: "we're just making up rules that we should allow to have some level of learning." `guards_on()` is
  cached 10 s and fails closed. Converted, on the existing knob machinery (registry, weekly stepper, bootstrap bar, brake,
  `knob_shadow` move log, which now keeps 20000 rows via `KNOB_SHADOW_ROWS`):
  - **Score age** (`sl_feed_age`, start 150 s, band 90-300 s, step 30 s, shorter = stricter, per league else global; a global
    value is only borrowed when stricter). `feed_age_limit`, `fresh_live_score(loose=)`. Only a LOSS sale (`stop_loss_leg`)
    uses the learned tolerance; hedge and sell-more callers can only be stricter. Evidence: the bounded `feed_ep` table
    (`feed_note`, `feed_resolve`): a stale-score refusal with every other guard holding and a two-sided book is recorded (age
    90-300 s) and closed 10 minutes later with that later bid (dropped after 30 min). Judge `feed` (`_knob_res_feed`): net
    dollars after the single-leg fee, selling now versus the bid 10 minutes later. Min sample `FEED_MIN_N` 20. Loosening
    needs a seeded bootstrap lower bound above 0 (`_guard_bootstrap`); tightening uses the lighter `GUARD_TIGHT` bar.
  - **Halftime / break** (`brk_on`, `brk_move`, already in the registry as watch-only): `break_ok` may now open for a LOSS
    sale only (never a hedge), only on a league's own learned record (not borrowed), on a fresh two-sided book and two reads.
    `BRK_LIVE` stays False. Min sample `BRK_MIN_N` 40 (stricter than 20); judge is net of fees with guards on. The `break_ep`
    shadow table is bounded to `BRK_KEEP_ROWS` 5000. **Early in a game** (`sl_prog`): already learned by smart_tune and the
    stepper; no second mover added.
  - **Not converted (kept fixed):** Pause, the one-tap Sell, rule 8, no score at all / not in play / one-sided or empty book
    = no sale, the daily limit (PR #480 self-adjusts it), the 85% flex-sell backstop (follow-up). Other fixed sell-timing
    constants left as they are, each tied to data validity or already judged elsewhere: `swing_base`, `checkpoint_lam`,
    `cushion_*`, `hedge_gap`, `live_spread`, `BRK_READS`, `BRK_SPACE`, `sl_under` (judged by `_sl_replay`, not live), #479's
    8% drop, #480's `MORE_PROG_MIN` and `MORE_*` (follow-ups).
  - **Review fixes:** a below-cost sale never goes ahead while a better hedge is blocked by a stale score or a break (the
    wider learned age and the break rule open the loss sale only); a score older than 150 s (learned wider age) also needs a
    fresh two-sided book, since a break may hide inside the window; the break rule needs a falling price for a loss sale
    (live check and judge); junk `break_ep` rows are skipped. Known follow-ups: break evidence still includes picks the live
    rule would not act on (winners, above 50%), and episode counts are per pick, not per game. Behaviour notes: the global
    group can only tighten (chain-stricter borrowing); the feed evidence is a 10-minute-later proxy; the knob views list
    `sl_feed_age` as tunable even with the switch off (display only).
  - **Merge with #479/#480 (Pete, 2026-11-25).** The synced-settings lists are a union: `learned_guards` is in `SHARED_KEYS`,
    the engine's `WATCHER_SYNCED` and the watcher's `SYNCED` and `SET_KEYS`, beside `flex_*` and `sell_more_*`
    (`t_newkeys.py` checks every one, and the Settings screen). The retired "Never sell at a loss" choice reads as 'tune', so
    the Settings line always shows the guards' wording. Tests: `t_learnedguards.py` (sample threshold, bounds, step,
    bootstrap, NaN/corrupt fallback, switch-OFF identity, brake, break loss-only, Pause wins, manual Sell unaffected, bounded
    tables), `test_learnedguards_ui.py` (Settings, dark/light); `t_knobs`, `t_knobpr567` updated.
- **Smart sell more (Pete's opt-in, 2026-11-24; default-ON on purpose).** Pete explicitly opted in to smart sell acting more
  with real money, so the two switches (`sell_more_cheap`, `sell_more_loss`) are **ON by default** and live in Settings >
  Cash out so he can turn either off. Everything is additive: it is only looked at where smart sell's own rule already said
  "hold", so with both switches off every decision is exactly develop's (`t_sellmore.py` proves it). Pete's opt-in is
  recorded here, not elsewhere.
  - **A, a lower profit floor for cheaper singles (`sell_more_cheap`).** A single bought under 60c a contract (entry price,
    `MORE_UNDER`) may sell at 1.35x what was paid (`MORE_FLOOR`) instead of its league's learned floor, never above that
    league floor and never under smart sell's 1.2x bound. Everything else in `exit_policy` still has to hold: the
    risk-adjusted hold-value comparison, chance of winning at least 0.5, spread within `LIVE_SPREAD` (6c), no resting sell, a
    known last order, whole contracts.
  - **B, an earlier loss cut on a clearly sliding single (`sell_more_loss`).** A league with no learned loss cut yet (smart
    sell needs 30 settled bets per league) gets a stand-in cut-off of 15% (`MORE_LOSS`, the self-tuner's first value). It
    keeps every loss guard: a fresh score, game at least half played, a big fall below the pregame chance, never at a
    halftime or break, 3+ confirming checks over 3+ minutes (counted under its own key `cutB:`, never the real loss cut's),
    never below 97% of the bid. Skipped where the league's self-tuning brake is holding, and wherever the league already has
    its own learned cut-off (that one wins). **No longer skipped in "Never sell at a loss" mode (Pete, 2026-11-25):** that
    choice was retired by Flexible sell (#479; a saved 'never' now reads as 'tune'), so anyone who had it saved becomes
    eligible for A's below-cost sales and B's loss cuts, still bounded by the daily dollar limit and every other guard.
  - **Freshness, fail closed.** Neither path ever compares against a stale reference (a sportsbook line, a pre-game number
    that hasn't moved). `more_fresh` requires: the market's own Kalshi fetch no older than 120 s (`MORE_AGE`, stamped per
    market in `SINGLES["mk_at"]`; an old fallback copy has no stamp), a two-sided bid and ask within the spread limit (no
    last-price-only or one-sided book), the game in play, and a score feed under 150 s old. The chance used is that book's
    middle, recomputed on the spot. Any missing means no sale. (B's existing pre-game drop guard still compares to a pre-game
    chance as an extra restriction; B's trigger itself is live-only.)
  - **Self-adjusting daily limit (replaces a fixed cap).** Both paths share one dollar limit on what they may sell in a day
    (`more_limit`, `more_cap_blocks`). It starts at the Settings number (`sell_more_cap`, $50) and moves by a written rule,
    from the record alone with no network: each smart-sell-more sale whose game is over (the history file's
    `sell_log.outcome`/`held`, filled by `sale_outcomes`) is compared with what holding would have paid, net of the sale's
    fee. Nothing moves until 20 such sales have finished games (`MORE_MIN_N`). Then after every 10 more, over the last 20:
    beat holding by more than $1 means +25%, at most weekly and never over 4x the start; worse than holding means halved,
    never under 20% of the start. Brake: 4 sales in a row worse than holding, or the last 30 days $25 under holding, pauses
    both for 7 days; after that it restarts at the smallest limit and must earn its way back (nothing carries over). Same
    record always gives the same limit. State is `combo_more.json`; an unreadable record uses it, else the smallest limit
    (never the start, never unlimited). Settings shows today's limit, what is used and why (`more_view`). The existing
    `auto_cap`, Pause (re-read right before the order), rule 8 (an unknown order outcome means "check", never retried) and
    the whole-contract guard all still apply.
  - **Recording.** Every pass writes the `more_shadow` table per held single (bounded: 60 days / 200k rows, 60 s per ticker,
    errors swallowed, off the trading path, never read by a decision); a sale is a `log_decision` line tagged `more` (A/B)
    with its after-fee net, so net dollars after fees versus hold can be measured. **Registry.** KNOBS entries
    `sell_more_start`, `sell_more_floor`, `sell_more_loss`, `sell_more_age` (invariant, with their source constants); the
    keys are in `SHARED_KEYS`, the engine's `WATCHER_SYNCED` and the watcher's `SET_KEYS` and `SYNCED` (Pete, 2026-11-25: a
    dropped key means the Settings switch never reaches the engine; `t_newkeys.py` checks every new sell key is in all of
    them and on the Settings screen).
  - **Ambiguities.** "Under about 60c" is read as the entry price per contract. A works only in play with a fresh score. B is
    roughly neutral by construction (selling at about 15c against about a 15% chance), so the shadow record is how it gets
    judged. Tests: `t_sellmore.py` (defaults, off = develop, A/B, stale blocks, Pause, rule 8, a saved 'never' no longer
    blocking, whole contracts, a real sale tagged `more` and counted by the daily dollar limit, limit grow/shrink/minimum
    sample/brake, shadow table unread), plus `t_knobs.py`'s allow-list.
