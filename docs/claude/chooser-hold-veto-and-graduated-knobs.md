# Full-slate combo, hold-veto and graduated knobs

_Moved verbatim from `CLAUDE.md` (the product section). Full-slate combo and its exit policy, hold-veto stages, graduated chooser and knobs, post-180 to 182 follow-ups. Index: `CLAUDE.md`._

### Full-slate combo and its exit policy (issue #210)

Pete asked for "a single bet on a full slate of the week's games on NFL" that goes live now, with careful thought about selling early to
lock in profit. This ships as its own bet type, "Full-slate combo", behind the kill switch `CFG["fullslate"]` (default ON, Mac only; the Pi
never trades). Settings shows one read-only line: "Full-slate combo: covers N of M games, still alive / sold or settled / lost" (no money).

**The bet (`fullslate_make`, `fullslate_pass`, `fs_fit`, `fs_quote_gate`).** One combo per NFL week, one leg per game, the likelier side
by calibrated chance (`calib_fair`), ranked best first. A game is skipped (and why is kept) when it has started, a side is unpriced or has no
sportsbook line (stale), a side has no bid or an ask of 100c (one-sided), or its kickoff time is unknown. Fewer than `FS["min_legs"]` (6)
usable games means no bet. Leg cap: Kalshi declares no cap on the NFL combo collections, so the engine ceiling `FS["max_legs"]` = 16
applies, trimmed further by any cap `combo_rules` reports (`fs_fit`). When games are dropped it is labelled "covers N of M games". It reuses
the real RFQ quote and the existing claim-before-buy path (`_buy_panel_bet`; an unknown outcome becomes "check", never retried, rule 8). It
never buys unless model chance x payout after fees is positive, and the real quote must be at least 1% over fair at 6 legs, plus 0.25% per extra leg (3% at 14 legs, at most 5%) (`fs_quote_gate`, `fs_edge_needed`).
Full auto must be on.
- **Week key from the games.** The one-per-week claim key is the Monday ending the week of the EARLIEST open game's kickoff, never the
  clock's week; any game kicking off after that week ends is dropped. A Monday-night slate can never be claimed under the wrong week.
- **Kickoffs checked twice.** `fs_kick_why` runs right before the claim and again right before the order is accepted: every game must be
  ahead by `FS["kick_margin"]` and its kickoff time must be known, or nothing is bought. The plan is only trusted for `FS["pool_age"]`
  (2 minutes); the watcher refreshes it (`fs_refresh_due`) from fresh prices.
- **Stake.** `min(PANEL_OWN_MIN, normal size)`: the panel's own smallest bet, the smallest share of all. It books as panel mode `real#fs`,
  so the daily cap, max open bets, bankroll, loss limit, streak brake, Pause and FaShareGuard count it. Full auto's share book is updated
  only after the claim held.
- **Identity first.** Before the order is accepted, the Kalshi market is written to the claim row (`fs_record_identity`); no market, no
  order. `fs_tickers` / `fs_identity` read the claims whether or not the switch is on; a held ticket whose identity cannot be read is
  frozen out of automatic sales when it is a long shot (fail closed), so a database error never sells it as a normal combo.
- **Order path.** The sale and any accept for this ticket use zero retries and no Flexible price (`_CASH_CTX.fs`), and the line is the net
  line grossed up by the fee (`fs_gross_line`), so a retry can never accept a price the policy did not clear. No hedging: no new buys
  other than the one stake.

**The exit policy (`fs_exit_decision`, pure; `fs_cand`, `fs_probe`, `fs_recheck` in `auto_sell_now`).** One rule, evaluated per ticket (no
global let-it-ride): sell the whole position only when the net-of-fee REAL bid beats holding by an error margin, otherwise hold.
- Value of holding `v` = chance of winning the rest (live leg chances) x payout. Margin = `err_leg` (1% per leg, bounded 0.5%-5%) x legs
  left x (1 + 0.25 x games in play), clamped to 3%-15%; never under the buy gate's own edge.
- Sell iff the bid is fresh, two-sided, above zero, the state is not ALIVE_EARLY (under half won and more than 3 legs left), and
  bid >= max(v x (1 + margin), cost x 1.02). Below the line: hold, with a plain reason. No tranches, no bank-the-stake, no
  certainty-equivalent haircut: a sale only happens when it is worth more than riding on the numbers.
- Only a REAL offer sells (the estimate only decides whether to ask, `fs_probe`, throttled at `FSX["ask_gap"]`), rechecked on that real
  offer (`fs_recheck`); subject to Pause, can_trade, the salebar and auto cash-out. Every reason has no dollars. A sale gap is stored in
  the database (`fullslate_exit`), so a restart cannot repeat it.
- Evidence: every decision is logged in `fullslate_exit` (ratios only) and `fs_exit_settle` later fills what holding would have done.

**Simulation (`tools/fullslate_exit_sim.py`, 20,000 weeks of 14 games at 55-78% each, buying edge 1%).** The whole ticket wins in 0.33% of
weeks, so it is a lottery ticket: holding loses the whole stake in 99.7% of weeks. Per 100 cents staked, bids at 88% of fair before kickoff
and 82% live:
- Before (old tranche/bank/CE rules): -18.4 c (policy) against hold +2.7 c: the old rules gave up about 21 c per 100 c of staked value.
- After (this net-of-fee margined rule): +2.7 c, equal to hold, because it almost never sells at realistic bids. Same at 95/92 and 82/76.
- At 100%/100% bids (a market paying full fair): -0.2 c, sells in 0.1% of weeks, and the sales it makes beat holding that part.
- At 104%/104% (a premium bid): -0.3 c versus hold +2.7 c; the policy sold in 0.6% of weeks, risk-adjusted -57 c versus -69 c for hold.
- "Sell at the first profit" costs -18.4 c / -12.0 c / -23.9 c at the three discounts: any early sale at a real-world discount loses.
Expect the real bet to lose most weeks; the policy's job is to sell only when the market overpays.

**Caveats.** The ticket is a long shot (about 0.33% to win all 14 legs; ceiling 16 legs). The EV gate often skips (Kalshi usually quotes
under fair); real bids run at roughly 82-88% of fair, so the exit policy will usually hold to the end; full auto must be on; the stake
counts against the panel budget; the salebar can block a sale.

**Tests.** `t_fullslate_buy.py` (leg cap, skips, one-sided books, Monday cross-week, kickoff refusal, identity before order, stake,
caps, Pause, Pi, one per week, fail-closed, kill switch) and `t_fullslate_exit.py` (scenario tables, random-state invariants, mutants,
the real `auto_sell_now` path, retries 0 and the grossed-up line, identity failures, no hedging, no dollars in any text).

**Release 178: the chooser may ask Kalshi for one real price, the probe refusal scope kept through the hub, Smart check cut/hedge wording, and a `bid_src` split in the chooser report (#1048 to #1051).** What turns on by itself: the ask-nominate switch (`chooser_ask_nominate`, default ON) but it is inert until a league's own gate QUALIFIES for that exact action (sell, cut or hedge) and Full auto is on; it asks for a REAL Kalshi price only (one request per pass at most, inside the existing hourly caps with a reserve for the old rules) and never sells on a practice price (the real offer goes through the unchanged sale loop and its rechecks). Also on: the probe refusal scope now survives the hub hop (a probe refusal can no longer write a real buy hold or clear a real restriction note), the Smart check card wording respects the per-game cut/hedge switch, and `tools/chooser_report.py` splits scored rows by `bid_src`. What stays OFF: the weekly slate feed (`slate_feed`), double down (`chooser_doubledown`), and live per-game sell/cut/hedge in every league until its own gate qualifies. No new automatic buying or selling by default.

**Release 179: the "This week's slate" screen, record-only slate and refused-offer shadows, a stricter chooser gate, and cleanups (changes 232 to 240).** What turns on by itself: the display-only slate screen on the Live tab (reads memory only; buys, sells and sizes nothing); two record-only measurements, `slate_manage_shadow` (default on, writes a table, no money code reads it) and the refused-offer tolerance shadow (extra columns on `refused_offer`, nothing reads them live); and stricter chooser go-live gates (a fixed holdout by bet id, then a holdout split by game day with a 2-day minimum and a standard-error bar), which can only stop a league from qualifying for per-game sell, cut, hedge, double down or the slate shadow gate, never newly qualify one. Also on: the once-per-gap `price_missing` counter and the plainer cut/hedge and slate-practice wording. What stays OFF: the weekly slate feed (`slate_feed`), double down (`chooser_doubledown`), and any live refused-offer tolerance (Stage 2 does not exist yet). No new automatic buying or selling, and no sale changes.

### Hold-veto, Stage 1: record only (#1069, #241)

Record and report only; nothing reads it live and no sale changes. Today the rules' smart sell and loss cut go out even when the chooser's own
numbers say holding is worth more ("HOLD never vetoes the rules' own smart sell"; the loss-cut veto #924 is a narrower, separate rule). This
PR only counts what a hold-veto WOULD have done, so a later PR (Stage 2) can decide on evidence. Stage 2 (actually vetoing) is a separate PR.

- **What is recorded (`hold_veto_shadow`)**: when a rule sale (smart sell, checkpoint, or loss cut) has gone out and the chooser's ev for HOLD
  beats the sale's ev (sell, or cut when the bid was under cost) by MORE than `CHOOSER["edge_c"]` (5c), one row: league, kind, the rule that
  fired, the chooser's ev per action in cents, the margin, `would_veto = 1`. Take profit, lock in, plan, full-slate and the chooser's own
  sales, any sale whose `why` is not smart / checkpoint / cut loss (a `purpose` of "cut a loss" alone never counts), hedges, acted rows and unknown values are never recorded.
- **Where it hooks**: `chooser_did_note` (already called AFTER the sale, memory only apart from `hold_veto_on()`, which re-reads the shared settings JSON once on that post-sale thread) hands its row to `hold_veto_note`, which appends to a
  memory buffer under its own lock. `chooser_flush` writes it (`hold_veto_flush`, own try/except, `_add_column` migration), `chooser_tick`
  settles it and prints the hourly line. The sell path is untouched.
- **Settling (`hold_veto_resolve`)**: joins the `chooser_shadow` row it copied (same ticker, ts and rules_did) once that row is scored; no
  market request. `gain_c = held_c - sold_c` in cents per contract of payout, net of fees (held = the settled result, sold = what the sale
  really netted). An unknown value leaves gain empty, never 0; a row that never matches is given up (scored 0) after the chooser's follow-up window.
- **Gate (`hold_veto_gate_rows`)**: the shared `chooser_gate_rows` unchanged, per league, at the strict bar: 30+ episodes, t >= 3
  (`KNOB_EVIDENCE_STRICT["se"]`), 3+ days, bootstrap low end above 0, the fixed by-bet and by-game-day holdouts, in-play sales only, full-slate
  and frozen tickets skipped (no skip set = COLLECTING). Hourly console line `hold_veto_gate: ...` (counts and cents only).
- **Pooling**: smart sell and loss cut are pooled per league in the verdict (the report also prints per-rule lines, exploratory only). Stage 2 will want a per-rule verdict before any veto.
- **Switch**: Settings key `hold_veto` (strict shared flag, default on, also needs `chooser_shadow`). It only affects recording. Registered in
  the CFG defaults, `SHARED_KEYS`, `WATCHER_SYNCED` and the watcher's two key lists. No settings-page toggle (same as `slate_manage`).
- **Report**: `tools/hold_veto_report.py` (read-only) prints counts, by-rule lines, and `RESULT hold_veto_counts`, `RESULT hold_veto_gain`,
  `RESULT hold_veto_verdict`.
- **Isolation**: the recorder swallows every error, makes no database or network call, no sleep, and no lock of the sale path. A source scan
  checks no sell, cut, hedge, buy or sizing function names the table or the recorder, and that the block has no network, sleep or sale lock.

**Tests:** `tests/suite/t_hold_veto_shadow.py` (recorder, isolation, table, scoring, gate, console line, report, source scans, mutants).

### Hold-veto, Stage 2: the chooser's HOLD can veto a rule sale (graduated, evidence-gated)

Stage 1 (hold_veto_shadow) measured, per rule, what holding would have earned against what the rule's sale banked. Stage 2 uses that evidence live. It only SUPPRESSES a sale; it adds no order path.

**What it does.** When a rule (`smart`, `checkpoint`, `cut loss`) wants to sell a position, `hvl_review` asks the state-aware chooser. If the chooser itself says HOLD, HOLD beats the sale by more than a hurdle, the position is in the share, and every floor passes, the sale is skipped (a "veto"). Anything else leaves the rule's sale exactly as before. Pete's stop-loss, take profit, lock in, plan and full-slate sales are never reviewed.

**Lock-in is weighed, not binary.** Hurdle = the chooser's edge + 0.5 x (profit the sale banks) x (chance holding loses it). A cut banks no profit, so it needs only the margin. A sure bet adds almost nothing; a toss-up on a big banked profit needs a bigger margin.

**Graduated share (percent only, no dollars).** Per rule, pooled across leagues: 0% with fewer than 20 saved episodes, P(holding wins) under 0.6, or a non-positive mean. Otherwise the chooser's own ramp (10% start, 50% cap), with back-down halving from real vetoes that lost. A league whose own strict Stage 1 gate verdict is QUALIFIES gets 100% (halved per back-down). Stable nested hash buckets (own salt) so a position stays in or out. Refreshed every 10 minutes from the tick (`HVL["gap"]` = 600; only the console note is hourly); stale (6h), unreadable or switch off is 0%.

**Protected rules are never hidden.** `exit_policy` returns only the lowest-bar label, so take profit or lock in can sit behind a smart/checkpoint/cut-loss label. Before ANY veto (Stage 1 `chooser_grad_overrule` and Stage 2), `protected_rule_fires` re-runs `exit_policy` with smart sell off; if take profit or lock in would fire on its own (or anything is unreadable), the rule's sale stands.

**Fail closed.** The review is memory only. It needs: Full auto on, not the backup role, not hedged, the position in the share, at least one leg live on a fresh score, no leg decided-but-unsettled, a fresh (under 60s, from the cache, never fetched) two-sided book on every leg, the chooser's shrunk (not raw) chance, a real fresh offer, Full auto's act-time limits (Pause, daily cap, brake) and room in the shared weekly trial budget. Any error means the rule sells.

**Switch.** `hold_veto_live` (default on, strict read, in SHARED_KEYS and the watcher's synced lists). It also needs `hold_veto`, `chooser_shadow` and `chooser_graduated`. Evidence-gated, so on means 0% until the saved rows earn a share.

**Shared budget.** A veto goes through `chooser_grad_veto_note`: it is recorded as an acted HOLD row (source explore), charged to the weekly trial budget (15% of the daily cap, max 10 acts) and counted at once. Those rows also drive back-down.

**Assumptions to review.**
- Pooled across leagues; floors of 20 episodes and P >= 0.6 with a positive mean; cap 50% below the gate; 100% only where a league's strict gate qualifies.
- `lock_w` = 0.5.
- Stage 2 shares the exploration trial budget and act cap.
- Acted explore veto rows (exploration and Stage 2 are not distinguishable in the table) feed back-down.
- Selection effect: a vetoed position stops producing shadow rows for that sale, so ongoing evidence comes from the acted veto rows.
- The `chooser_recheck` checks are duplicated in `hvl_review`, not refactored.
- Naming `hvl_*` keeps the Stage 1 source scans (SELL_FUNCS stay free of hold_veto names). `t_hold_veto_shadow` allows `hvl_on`, `hvl_refresh` and `hvl_note` only.

Separate tally rules unchanged.

Tests: `t_hold_veto_live.py` (new: hurdle, share, fail-closed table, isolation scans, shared budget, switch, mutants); `t_hold_veto_shadow.py` (scan allowed set widened by the two hvl functions); `t_fullauto` unchanged and green; the scan allowlists in `t_chooser_graduated` (adds `hvl_refresh`) and `t_learnedguards` (adds `_hvl_state_ok`) were narrowly widened.

### Slate screen: college football view (#1071, #242; display only)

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

### Chooser Settings text says why it is not acting yet (#1072, #243; display only)

Display only. The prod console showed `nba SELL COLLECTING 1/20`, `nhl SELL COLLECTING 1/20` and CUT COLLECTING. This PR checked whether the
gate undercounts and found it does not; it adds the plain-English reason to the Settings text.

- **Counting audit (no change).** `chooser_gate_rows` counts, per league and action, only scored in-play rows where the chooser said THAT
  action and the rules did something else, the FIRST such row per bet. Rows where the two agree have a gain of 0 by construction (nothing to
  compare) and would only pad n and shrink the spread, inflating t. Rows where the chooser said HOLD while the rules sold are evidence about
  HOLD, which is its own gate (`hold_veto_gate_rows`, #241), not about SELL. Later rows of one bet are near copies and would inflate t. So
  none of those is valid extra evidence for the SELL, CUT or HEDGE gate, and no bar was loosened: 20 settled, 3 days, train/holdout, fixed
  holdout by bet and by game day, t >= 2, bootstrap low end > 0, HEDGE 30 / t >= 3, 6h freshness are all untouched. The 1/20 is thin data:
  the chooser rarely says SELL or CUT in play against a rule that held.
- **New (`chooser_why_lines`, pure).** One sentence per league and action that has not passed, built from the gate's own counts:
  "Sell check for NBA: still collecting evidence (1 of 20 comparisons)." Enough comparisons but not through yet says it is waiting on the
  extra checks (separate days and a held-back test); a failed verdict says it was tested and stays off. A passed league gets no line. Counts
  only, no dollars, no balances.
- **Where.** Appended to `chooser_live_view` (SELL) and `chooser_cuthedge_view` (CUT, HEDGE). Existing wording is unchanged.
- **Test.** `t_chooser_why_not_yet.py`: the helper per state, three mutants, the view text, and that agreeing / other-action / repeat rows still
  do not count. No gate code changed, so the frozen #236 oracle comparison is not needed.

### Graduated chooser: late-value scoring and pooled posterior (#1075, #244; record and measure only)

Nothing live changes. No sell, cut, hedge, buy or size decision reads anything added here, and `chooser_live_gate` is untouched.

#### What was added

1. Lower-variance scoring, recorded only. `chooser_resolve` now also saves `late_c` (the combo's late-game value, from `_lcs_held_late_combo`) and `gain_late_c` (the chooser-minus-rules gain with HOLD valued at that late value) beside the old 0/1 settlement gain. `gain_late_c` also removes the acted-row bias: for a bet the chooser really sold, the rules side is a later rule sale of the same bet when there was one, not "held". `gain_c` is deliberately unchanged because the live gates read it. Two new columns, added with the idempotent `_add_column` guard.
2. `chooser_posterior(rows, action)`: a pure function next to the gate. Normal-normal model in cents per contract after fees, prior 0 +/- 10c (the old rule as baseline, never centred on the edge), pooled mean plus league offsets shrunk with tau 5c, a league's own data used only when its offset is more than 2 sd from the pool, same-day bets of a league clustered (`chooser_day_key`) with a variance inflation, unacted rows lowered by the fill gap measured on acted rows. Returns P(action beats HOLD), mean, sd and n.
3. An hourly console line (`chooser_post: ...`) from `chooser_tick`: counts, cents and probabilities only.
4. `tools/chooser_pooled_report.py` (read-only): pooled vs per-league counts and shrunk estimates, and a per-action outcome breakdown for acted and counterfactual rows: locked a profit, shrank a loss, sold into a win (upside given up), cut a position that then won, held into a loss a sale would have reduced; each with counts and cents, plus log growth (mean of log(1 + return on the stake)) and the worst loss beside the mean. Counts and cents only.

#### Proof

`t_chooser_graduated.py` and additions to `t_chooser_shadow.py`: posterior maths, source scan that the live gate and every sale path never mention the posterior, console line, report, and mutants (late value omitted, no clustering, prior centred on the edge, fill gap ignored, acted-row bias, classifier mutants).

### Plain wording on the bet card (#1074, #245; display only)

The Live card no longer shows the fixed-rule percent bars ("Take profit: waiting, win chance 21% is below the 50% needed",
"Loss cut: armed at 15% win chance", "waiting, offer $1.00 is below the $6.50 it sells at"). `chooser_card_line(t, h)` builds one
plain sentence from `card_verdict`: "Holding: selling now would give up more than it locks in", "Selling: locking in a profit beats
waiting", "Cutting: what is left is worth less than the offer", "Hedging: a small side bet protects more than it costs". When the
smarter check has not earned that live action in the league, the fixed backup rule is the one deciding and the line says so:
"The backup rule is in charge while the smarter check is still learning". `card_reason` trims the label so the line sits after
"Take profit: " / "Loss cut: ". `_smart_trigger` and `stop_loss_chip` use it for the waiting / armed chips.

Display text only: no decision, threshold, gate or sell / cut / hedge / buy / size code changed; the fixed rules decide exactly as
before. The longer `smart_txt` sentence is unchanged. Tests: `t_mom_shadow.py` (card line cases, chips), `test_lossline_ui.py`,
`test_card_verdict_line.py`.

### Live win-chance report and history bootstrap tools (#1076, #246; offline tools only)

Two read-only, offline tools. No engine, watcher, settings or live behavior changes; nothing in the app reads their output. Purpose: judge the
in-game win-chance model on GAME data (thousands of game states) instead of 5-10 bets a day.

- **`tools/live_q_report.py`** scores the Kalshi mid, the model, ESPN, the engine's blend and a stacked blend (logistic on the logits of mid,
  model and ESPN, fitted leave-one-game-day-out with a ridge pull toward equal weights) from `wp_shadow` + `wp_outcome`, ESPN alone from
  `wp_hist` (~237k plays), and the mid from the local Kalshi candle cache (`~/dev/research/kalshi-history`, if present). Per sport and
  time-left bucket: Brier, log loss, a 10-bin calibration table, and the Brier difference vs the mid with a bootstrap 95% range that resamples
  whole games (`diff = source - mid`, negative = the source beat the mid). Also the in-game exit cost (half-spread + fee) in cents. Groups under
  20 games are hidden. Output is `RESULT` lines of cents, probabilities and counts only: no tickers, dates, balances or dollar amounts.
  Sources: `--db FILE` (opened read-only), `--source db` (the Air DB reader pattern of `tools/read_prod_logs.py`: SELECT-only, rowid paging,
  1000 rows a request, 2.1 s pause = 30 requests a minute, loaded into an in-memory sqlite so the code path equals `--db`), `--candles [DIR]`.
  Candle time-left is measured to market close (hindsight), so it is a report bucket only.
- **`tools/hist_bootstrap.py`** downloads public play-by-play once (`fetch`), then fits a per-sport logistic win chance on margin x time left
  (a hinge spline) plus the sport's extras (football possession and field position, NHL power play and shots, basketball scoring pace) with a
  leave-one-season-out test (`fit`), and writes `live_q_coef.json` plus a calibration table. Pure python, no numpy. Sources: nflverse CSV
  releases (NFL), api-web.nhle.com (NHL), ESPN's public site API (NBA, men's college basketball), CollegeFootballData (NCAAF; key from the
  `CFBD_API_KEY` environment variable only, skipped with a message if absent). A host and path allowlist, one request a second, a generic
  user agent, a disk cache in `~/dev/research/game-history/` (outside the repo, never redistributed; credit nflverse, CC-BY 4.0). A source
  that is unreachable or refused prints a `SKIPPED` line and the rest still runs. Nothing is fetched at import or by `fit`.
- Foul counts are not in the free feeds, so the basketball extra is scoring pace only.

**Tests:** `tests/suite/t_live_q_report.py` and `tests/suite/t_hist_bootstrap.py` (tiny fixtures, injected fake network and clock, no real
requests). Mutants checked by hand, all killed: the stack trains on the held-out day, the stack drops the mid (weight fixed at 0), the Brier
difference sign flipped, the fit trains on the held-out season, the throttle removed, the allowlist bypassed.

### Full auto's soft brake tightens once per episode (#1073, #247)

Pete's complaint: full auto "pumps the brakes really quickly" (the spend dial fell from 95% to 65% in days, three steps in 6.5 hours).

- **Cause.** While the soft brake sat at any level, the quiet record stamped "the brake was up just now" on every pass, and a bet-size or
  cap-use look read any stamp newer than the setting's last step as "the brake stepped in this week". So every look after a step saw a newer
  stamp and stepped 5 points again, with no new settled bets, and a tightening is exempt from the pace and the daily step cap.
- **Fix (tightening only; spends more than before, never less than the brake's own cuts).** A separate episode stamp (`lessons.cq.ep`) is written
  only when a cautious episode begins or the level gets deeper (the hard brake counts as the deepest), never on every pass. The brake tightens a
  setting at most once per episode stamp, and a setting that stepped less than 24 hours ago, or (inside the brake week) has fewer than a pace
  of new settled bets since (`ap_pace_n`), waits, unless the level went deeper (new evidence). New losses still tighten through the existing
  losing-month rule. An older save with no stamp yet behaves as before until the next pass writes one; an episode already running is adopted at
  its own start, not as fresh evidence.
- **Unchanged.** Loosening rules, the soft brake's own trigger and recovery, the `quiet` record (still uses the every-pass stamp), the floors
  (50% cap use, 25% brake), Pete's outer limits, Pause, the daily cap, fail-closed reads. Full auto is never switched off.
- **Card.** The Full auto card shows one line when spending is cut, split as fa_check applies it: for example
  "Daily cap at 30% of yours (brake 50% x autopilot 60%); bets at 81% size." The cap percent is exactly cap / usual cap; bet size is the brake's
  size cut x autopilot's bet size. Percentages only.
- **Tests.** `t_autopilot_stake.py` section 12 and 13: the repro (8 looks under a held brake: one step each, was a staircase to the floors),
  stamp rules, the 24 hour and new-bets gates with mutants, deeper level and new losses still tighten, the spend line.

### Plain smart-sell sentence, no fixed bars (#1077, #249; display only)

Follow-up to #245. The longer `smart_txt` sentence on the Live card ("Smart sell won't sell while the win chance is 38%, under 50%. It also needs an offer of $7.50+.") now reads "Smart sell is not selling right now: <plain reason>", using `chooser_card_line` / `card_reason`. When the fixed backup rule is the one deciding, it says "the backup rule is in charge while the smarter check is still learning", with no percent. `smart_at`, `smart_over`, the chips and every decision are unchanged.

Display text only; no decision, threshold, gate or sell/cut/hedge/buy/size code changed. Left alone on purpose: the internal log/table text from `mom_why_not` (never on a card) and Settings' description of the 12.5% starting loss cut (it describes the real setting). Tests: `t_mom_shadow.py`.

### Clean-ups after release 180 (#1081, #250)

**Section:** the per-game chooser's trial budget, the history bootstrap tool, card and Settings wording

Small, behaviour-preserving fixes found in review of release 180. No decision, gate or threshold changes, and no version bump.

- **Future-dated stamps.** The saved trial-budget file (`chooser_grad_pend.json`) accepted a veto stamp (and a pending approval) dated in the future, which
  would never age out. A veto stamp is now accepted only when it is at or before now. A future-dated pending approval is kept as of now (it fails closed).
- **History bootstrap tool.** `tools/hist_bootstrap.py` drops the `Authorization` header when a redirect moves to a different host, so a key meant for one
  host is never handed to another. A same-host redirect keeps it; the allowlist check is unchanged.
- **Wording.** After the "Take profit:" / "Loss cut:" labels the backup sentence reads lower-case ("the backup rule is in charge ..."). The spend line says
  "cautious" to match the card ("cautious 50% x autopilot 80%"). "N of 10 trial acts" is "N of 10 trial actions" (the count includes holds that overruled a sale and hedges). The double space in the per-game
  selling Settings sentence is gone. The College / NFL switch buttons no longer say "showing" twice (the pressed state already says which is on).
- **Trial budget list.** The in-memory list of approved-but-unsaved trial acts is now guarded by a lock (the sell pass, the tick and web threads all touch
  it). The refresh reads the week's rows once and swaps the new total in and drops the saved acts' pending entries together (a trade is never counted zero times). A saved row clears only a pending entry of the same kind (hold / sale), so one trade is not counted twice for up to 30 minutes.
- **One Full auto read per candidate loop.** The sell pass's per-combo scan read all saved bets once per explore candidate (through `fa_check`). It now
  reads once per loop (same thread, at most 30 seconds, and fresh again after a hedge order). The answers are the same.
- **Test gap from #1073.** `t_autopilot_stake.py` now covers the self-heal after the brake ends: the episode closes, a damaged stamp number is zeroed, and
  the next brake is a new episode that can tighten once.
- **Tests.** `t_post180_cleanups.py` (new), `t_hist_bootstrap.py` (redirect), `t_autopilot_stake.py`, `t_chooser_graduated_live.py` (wording).
