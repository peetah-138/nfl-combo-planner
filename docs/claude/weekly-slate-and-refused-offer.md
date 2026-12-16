# Weekly slate and refused-offer tolerance

_Moved verbatim from `CLAUDE.md` (the product section). This week's slate screen, slate manage shadow and live hold-back, re-pricing drift, refused-offer tolerance, probes, release 176 follow-ups, slate feed switch. Index: `CLAUDE.md`._

### This week's slate, a plain-English screen (issue #179)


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


### Slate manage shadow (slate PR 4a, record only)


Measure first: before any slate-aware selling, the planner now records how the per-combo chooser (`combo_decide`) would manage each held slate piece, and scores that against simply holding. Nothing here buys, sells, hedges or changes any number.

- Recorder: `slate_manage_note`, called from `_chooser_put` after the chooser's own lock is released and inside its own try/except. For a normal (not forced) chooser row on a ticker that is a bought piece in the slate allocator's buffer (`SALLOC["buf"]`), it queues a copy with the slate's view (week, league, key, bet type, rank, share, games, covered, picks) in `SM_BUF`. The allocator lock is taken non-blocking (busy means skip). No database, network or sleep in that path, and no new Kalshi requests.
- Table `slate_manage_shadow` (created on demand, nullable columns, older tables get later columns through `_add_column`). Written by `slate_manage_flush` (called from `chooser_flush`, isolated), pruned by age and a row cap.
- Scoring: `slate_manage_resolve` (from `chooser_tick`, isolated) joins to the already-scored `chooser_shadow` row: gain = the chooser's action value minus holding; double down uses its own gain. No market results are fetched.
- Gate: `slate_manage_gate_rows` wraps the existing `chooser_gate_rows` with the same bars (one episode per ticker, 70/30 split, bootstrap; hedge and double down use the strict t bar and 30 episodes; 3+ days; full-slate/frozen skip set required, in-play rows only). No looser path; a missing skip set means COLLECTING.
- Console: an hourly counts-only `slate_manage_gate:` line (no dollars or balances).
- Report: `tools/slate_manage_report.py [--db FILE]` (read-only) prints by league and action, per game, and `RESULT slate_manage_counts / slate_manage_gain / slate_manage_verdict` lines.
- Switch: `slate_manage` (default on, shared key, needs `chooser_shadow`). Off writes nothing.
- Isolation: no money code reads the table (source-scan test); a failing recorder never changes `_chooser_put`, `chooser_flush` or a chooser row.
- Tests: `t_slate_manage_shadow.py` (with mutants for the recorder's exception isolation and for a money path reading the table); `t_knobs.py` allowlists `KNOB_EVIDENCE_STRICT` for the gate.


### Slate PR 4b: slate-aware managing, hold-back only (`slate_manage_live`, OFF by default)

The roadmap line said slate-aware managing waits on `slate_manage_gate` qualifying for a league and action. This PR is the most conservative live reading of that: the slate's own record becomes an extra condition the chooser must meet on a held slate piece. It can only HOLD BACK a chooser action. It never adds a sale, hedge, cut, double down, buy or size, and never changes a price.

- Switch `slate_manage_live` (strict shared flag, default OFF; CFG default, `SHARED_KEYS`, `WATCHER_SYNCED` and the watcher's two key lists; no settings-page toggle, same as `slate_manage`). Off = `sml_ok` answers True at once and every path is byte-identical to before.
- Switch on: for a bet that is a bought piece of this week's slate (the allocator's memory, same lookup as the recorder), `_chooser_allowed` (sell, cut, hedge, graduated exploration included) and both double-down paths (`chooser_dd_pick`, `chooser_dd_act`) require `slate_manage_gate_all[(league, action)] == QUALIFIES`, copied into memory by `sml_refresh` (from `chooser_tick`, at most every 10 minutes, only with the switch on; reads the history file only). A held-back piece is left to the old fixed rules.
- Fail closed: a refresh older than 6 hours, an unreadable switch, a busy allocator lock, a junk verdict or any error holds the piece back. A bet that is not a slate piece is never affected.
- Everything else still binds on top: the chooser's own league gate or exploration share, Full auto, Pause, the daily cap, the outer limits, one try and no Flexible price. The per-game decision (`combo_decide`) is unchanged and stays state-aware; no fixed bar or clock was added.
- Pacing: the slate record is the existing evidence gate (one episode per ticker, fixed by-bet and by-game-day holdouts, 3+ days, strict bar for hedge and double down). Nothing new was loosened.
- Hourly console line `slate_manage_live: chooser actions held back for slate pieces so far: ...` (counts only, no dollars).
- Money movement: none new. Because the only effect is to suppress chooser actions on slate pieces when the switch is on, it is a tightening. Still reviewed as a money-path change (it sits in `_chooser_allowed`).
- Not done (deliberately): no slate-specific sizing, no buying or re-pricing from the slate, no display change (the Live card line still reads the league gate).

Tests: `t_slate_manage_live.py` (off identical, slate vs non-slate, per league and action, stale, busy lock, junk verdicts, cannot add an action, refresh, wiring scans).

**Follow-up: one decision per pass (race fix, before the switch is ever turned on).**

When `chooser_grad_overrule` said "sell" it silenced the fixed rule, then `chooser_live_pick` (or the cut pick) called `_chooser_allowed` again; with the allocator lock busy that second call was held back, so nothing sold that pass. `sml_ok` now remembers each definite answer per (bet, action) for 30 seconds, so both calls agree. A "cannot tell" (busy lock) answer is still held back and is not remembered. Test: `t_slate_manage_live.py` section G (fails on the previous code).

### Slate re-pricing drift (slate PR 4c, record only)

The roadmap's next slate step is "PR 4, live re-pricing and double down". Double down on slate pieces is already recorded by PR 4a and already held back by 4b; letting the slate itself re-price, resize or add to a held piece would be new money movement with no evidence behind it yet. Measure first: this PR only RECORDS how far each held slate piece has drifted from what the slate planned, so a later gated PR can judge whether slate-driven re-pricing would have helped.

- Each `slate_manage_shadow` row for a held slate piece now also carries `plan_q` (the win chance the slate planned the piece at), `plan_cost_c` (its planned fee-included price, cents), `drift_q` (live chance minus planned) and `slip_c` (FILL SLIPPAGE: the chooser row's `cost_c` is the entry cost basis of the holding, not a live quote, so this is entry price minus planned price in cents, the same for every row of one holding; a true live price drift is not recorded yet). Missing, junk or out-of-range numbers stay NULL, never a guess. Added to an older table with `_add_column`.
- Computed by the pure `slate_reprice_drift` inside the existing recorder (same kill switch `slate_manage`, same isolation: no database, network, sleep or new lock). No new setting.
- `tools/slate_manage_report.py` gains a "chance drift and fill slippage" section (averages and counts per league, plus the chooser's gain split by whether we paid above or below plan; exploratory, no verdict) and a `RESULT slate_reprice_counts` line. No dollars.
- Nothing that buys, sells, hedges, sizes, ranks or re-prices reads these columns (source-scan test).

Not done (deliberately): any slate-driven re-pricing, resizing or adding. That would need its own default-OFF switch, a gate on this record, and an Opus money review.

Tests: `t_slate_reprice_shadow.py`; `t_slate_manage_shadow.py` and `t_slate_manage_live.py` unchanged.


### Slate manage shadow follow-ups (still record only)


Review notes on slate PR 4a (`slate_manage_shadow`). Nothing here buys, sells, hedges or changes any number; no money code reads the table.

- Gate baseline: a slate row is now scored with the chooser row's own `gain_c`, so the baseline is what the rules really got (including a later rules sale, `nxt` in `chooser_resolve`), a real chooser sale against holding, and a double down against not buying. The chooser row's `rules_did`, `acted` and `rules_c` are copied onto the slate row (new columns, added to an older table by `_add_column`) and handed to `chooser_gate_rows` as they are: nothing is forced to HOLD or unacted. The saved-rows gate query keeps `kind='combo'` like `chooser_live_refresh`. Rows scored before this change have no `rules_did` and never count.
- Re-join: `slate_manage_resolve` only joins rows newer than the chooser's follow-up window (`follow_days` + 3 days) and the chooser row no longer has to be `rules_did = 'HOLD'`. A row still unscored past that window (its chooser row was pruned or never made) is stamped `scored = 0`: never joined again, never counted.
- Report: the skip set now also takes the panel's full-slate items and the engine's `fs_frozen`, as the engine's `_chooser_gate_skip` does (offline there are no held tickets, so frozen adds nothing the claims did not already name).
- Recorder: the settings read (`slate_manage` switch) now happens only after a row is known to be a held slate piece, so most chooser rows cost no settings read.
- Tests: `t_slate_manage_shadow.py` gains D9-D14, E14b/c and mutants H6 (reworded), H11 (give-up stamp) and H12 (combo filter); earlier mutants kept.


### Chooser gate: a fixed holdout


The chooser's per-league evidence gate (`chooser_gate_rows`, read by `chooser_live_refresh` into `chooser_live_gate`, and by `slate_manage_gate_rows`) split its episodes into oldest 70% train and newest 30% holdout on a growing record that is re-read every 10 minutes. So today's holdout became tomorrow's train, and repeated looks could pass a league by chance. This change adds a FIXED holdout. It can only make the gate stricter.

- Assignment: `chooser_fixed_bucket(ticker)` = sha256 of a fixed salt plus the bet's id, mod 100. Buckets 0-29 are the holdout, 30-99 the train. It depends on the id alone, so it is the same on every run, process and machine and never moves when rows are added, pruned or re-ordered. A bet with no usable id (missing, empty, blank, not text) has no bucket: it is neither train nor holdout (counted as `fx_none`) and cannot pad either side.
- Verdict: the old rolling-window rule is kept exactly as it was and is still required (it can still return COLLECTING or FAILS exactly as before). Only when it would QUALIFY does the fixed rule run: 10+ fixed-train bets and 3+ fixed-holdout bets, fixed-train mean > 0, fixed-train t >= the action's bar (2; 3 for HEDGE and DOUBLE_DOWN), fixed-holdout mean > 0. Fixed holdout too small = COLLECTING (fail closed); fixed rule fails = FAILS. Everything else (20+ / 30+ episodes, 3+ days, bootstrap low end > 0, one episode per bet, action and skip filters) is unchanged. QUALIFIES under the new rule therefore implies QUALIFIES under the old.
- Live behaviour: unchanged in any league that does not qualify (it did not before and still does not). A league that qualified only because of how the rolling split fell, or whose bets in the fixed holdout lose or are too few, stops qualifying (SELL, CUT, HEDGE, DOUBLE_DOWN, and the slate shadow gate). No league can newly qualify.
- Visibility: `chooser_live_refresh` keeps `fx_train_n`, `fx_hold_n` and `fx_hold_mean` beside each verdict; `chooser_tick` writes an hourly `chooser_gate:` console line (per league and action: verdict, episodes, fixed train and holdout counts, holdout mean cents per contract; counts and cents only). `tools/chooser_report.py` has the twin gate and prints a "fixed holdout" line (counts and cents, no balances).
- Tests: `t_chooser_fixed_holdout.py` (stable assignment across reruns, order, new and pruned rows; no leakage; never looser over 300 random records and the report twin; fail closed; rows missing an id; refresh and console line; mutants).


### Refused-offer tolerance, Stage 1: shadow record (issue #179)


Stage 1 of three. RECORD ONLY: it changes no sale. Auto cash-out refuses a retry offer that is under the smart-sell bar ("offer too low");
in 4 of 4 prod cases the offer later got worse. Before the bar is ever loosened, each refusal now also records what a small tolerance
would have done.

- **Rule (`rfo_would`, pure)**: for t in `RFO["tols"]` = 2%, 4%, 8%, would a bar lowered by t (offer >= bar * (1 - t)) have taken the
  refused offer? Stored on the same `refused_offer` row as `would_2` / `would_4` / `would_8` (1 yes, 0 no, null unknown). 0 whenever a
  tolerance could never apply: a tap, a one-try chooser / full-slate sale (`_CASH_CTX.one`), Flexible's own verdict (mode "flex": its wait
  line, backstop and cost check stand), or the net-of-fee floor (the cost floor on a profit sale: net >= floor - 0.005, the real check) fails.
  null (not scored) while Kalshi's sale restriction is holding (`restriction_holding("sell")`): a restriction is not a price refusal.
  Columns are added to an existing history file by `_rfo_table` (once per open file). Ratios and 0/1 only; no dollars or balances.
- **Gate (`refused_tol_gate_rows`, pure)**: for each tolerance, "all" and per league, only rows that tolerance would have taken and that
  have a later real offer (`l30 >= 0`), gain = 1 - l30, through `knob_evidence` with the STRICT bar `KNOB_EVIDENCE_STRICT` (se 3.0: a
  sell-side money question). Also `cents` = mean cents per contract of payout those offers lost by 30 minutes (a share of payout, not an
  account amount). QUALIFIES only means the evidence would support looking; nothing reads it.
- **Report**: `tools/refused_offer_report.py` adds `RESULT refused_tol_counts` (per tolerance: would_take, scored, restricted),
  `RESULT refused_tol_gate_rows` (per tolerance and group: verdict, n, cents, share, t) and `RESULT refused_tol_verdict` (per tolerance,
  "all"). Counts, cents and verdicts only; it also reads a file from before the columns existed (COLLECTING).
- **Console**: `rfo_gate_note`, at most hourly from `rfo_tick`: one counts-only line, "low-offer tolerance (shadow, records only):
  rows=.. scored=..; 2% n=.. COLLECTING; ...", plus the leagues that qualify.
- **Never touches**: `_accept_with_retries` and its `low` line (byte-identical), any live sale, Pause, caps, rule 8, Flexible. The recorder
  stays exception-isolated (a failure in the shadow step leaves the row without the shadow answers and the round unchanged). A source scan
  proves only the recorder, gate, report and note functions read the new columns.
- **Next**: Stage 2 (live tolerance, per league, off by default, Opus money review) only after a league QUALIFIES on the strict gate.

Tests: `t_refused_tol.py` (rule battery with 9 mutants, a real faked round identical with the shadow on / broken / off, restriction, tap,
cost floor, column migration, strict vs plain gate, per-league isolation, report parity and RESULT lines, console line, source scan);
`t_refused_offer.py` unchanged and green.


### Chooser gate: the fixed holdout is split by game day


Change 236 gave the chooser's per-league evidence gate a fixed holdout, but it dealt each BET to train or holdout by a hash of its ticker. Combos on the same day's games are correlated (one bad Sunday hurts all of them), so a per-bet split put correlated bets on both sides and the holdout was not independent of the train. The holdout also needed only "mean above 0 on as few as 3 bets", re-read every 10 minutes. This change fixes both and can only make the gate stricter.

- Assignment by day: `chooser_day_bucket(league, ts)` = sha256 of a fixed salt plus the league plus the calendar date of the bet's FIRST disagreeing row in fixed US Eastern time with a 6 a.m. cutover (so late Sunday and Monday night games stay on one day), mod 100. Buckets 0-29 are holdout, 30-99 train. A whole league-day is entirely train or entirely holdout. The rows record no separate game date or event (only the row's time), so the row's Eastern date is the day. The zone is fixed, so the verdict never depends on the machine's time zone, and a later live sale of the bet never moves its day or league (only the first row decides). The gate's older `days` count still uses the machine's local date, unchanged. A bet whose league or time cannot be read is left out of both sides (`dy_none`).
- Holdout minimum in days: the by-day holdout needs 2 or more distinct holdout days as well as the bet minimum (3 bets; the train needs 10). Fewer is COLLECTING (fail closed), never a pass.
- Holdout bar: with the by-day train mean above 0 and t at or over the action's bar (2; 3 for HEDGE and DOUBLE_DOWN), the by-day holdout mean must be above 0 AND at least 1.0 standard error (standard deviation over the square root of its bets), so a holdout that is only positive inside its own noise no longer passes. A holdout with no spread and a positive mean passes.
- Never looser: every earlier check is kept exactly as it was, including the change 236 per-ticker fixed holdout. The by-day rule only runs once all of them would pass, and adds conditions. A QUALIFIES now is therefore always a QUALIFIES under the rule as it stood before this change.
- Live behaviour: unchanged in any league that did not qualify. A league that qualified only because its holdout was one or two game days, or was positive only within its noise, stops qualifying (SELL, CUT, HEDGE, DOUBLE_DOWN and the slate shadow gate). No league can newly qualify. Verdict still COLLECTING | QUALIFIES | FAILS; anything unreadable is COLLECTING.
- Visibility: the gate result and `chooser_live_refresh` carry `dy_hold_n` and `dy_hold_days` (and `dy_train_n`, `dy_hold_mean`, `dy_hold_se`, `dy_t`); the hourly `chooser_gate:` console line adds "by-day hold N over D days" per league and action. Counts and cents only. `tools/chooser_report.py` has the twin rule and prints a "by game day" line.
- Tests: `t_chooser_holdout_by_day.py` (the day assignment and its report twin; no league-day on both sides; never looser than a FROZEN copy of the rule before this change, `tests/suite/chooser_gate_frozen_236.py`, over random records; the 2-day minimum; the standard-error bar; `chooser_tick` really calls `chooser_gate_note`; mutants incl. a loosened rule caught by the frozen comparison). `t_chooser_fixed_holdout.py` C1 now also compares to the frozen rule.


### Refused-offer tolerance, Stage 1 follow-ups (issue #179, after #1063)


Record and report only; nothing reads it live and no sale changes. Fixes from the Opus review of #1063.

- **Loosening-grade gate (`refused_tol_gate_rows`)**: a tolerance is a loosening step, so it is held to ECG's and the knob loss guards'
  bar, not the plain one: at least `RFO["tol_min_n"]` = 30 scored rows (= `ECG["strict_min_n"]`) AND the seeded bootstrap lower bound
  (`_guard_bootstrap`) above 0, on top of the strict se 3.0 gate. Three tolerances are looked at per league, so the bootstrap is read at
  `GUARD_BOOT["pct"] / 3`. Each row carries `boot_low` (None when unreadable, never QUALIFIES). Fail closed.
- **`refused_tol_pick` (pure)**: per group, the SMALLEST tolerance whose own gate QUALIFIES, never a larger one because it scores better;
  None when none does. The report prints it as `RESULT refused_tol_pick group=.. tol=..`. The report's `tol_gate_rows` / `tol_pick` mirror
  the engine's (parity test).
- **Honest `restricted=`**: new `shadow_ok` column on `refused_offer` (added by `_rfo_table` migration): 1 only when the shadow step
  completed, 0 when it failed. The report counts a row as restricted only when `shadow_ok = 1` and the answer is null; rows from before
  the marker (null) are `unmarked=`, failed ones `shadow_failed=`.
- **Migration failure**: a failed column add is no longer re-tried and re-noted every pass. `_rfo_table` notes ONCE per open file
  (`_add_column(.., quiet=True)`), stays unusable (fail closed: nothing written), and retries after `RFO["mig_retry"]` (6 hours).
- `rfo_note` docstring: it does one small read of Kalshi's restriction file (not "no I/O").

Tests: `t_refused_tol.py` (30-row floor, bootstrap-includes-zero data that passes the shared gate yet fails, the 3-tolerance correction,
pick battery, shadow marker on ok / restricted / failed, report counts with older and failed rows, migration note-once and retry, parity;
mutants for each).


### Refused-offer tolerance, Stage 2: live tolerance (pooled evidence, kill switch `refused_tol_off`, MONEY)

**Post-193 redesign (Pete: the 193 tolerance was too timid; "it's okay to make little errors now as long as we learn from them").** Four changes, same safety floors. (1) **Pooled evidence** (`rtl_pick`): the pooled ("all" leagues) strict bootstrap lower bound is the PRIOR; a league with its own rows is judged on a SHRUNK estimate `(k * prior + n * own mean gain) / (k + n)` (k = `RTL["shrink_k"]` = 30, n = its scored would-take rows), so a thin league borrows the pool's strength and a league whose own rows are bad is pulled below 0 (it goes in `RTL["none"]` and never falls back to the pool); a league whose OWN strict gate qualifies also qualifies; a league with no rows at all borrows the pooled pick. (2) **A combo is judged on ALL its legs** (`_rtl_leagues` reads `MINE["hold"][ticker]["need"]`; `rtl_combo_tol` takes the MIN of the legs' leagues' tolerances; one leg with none = none; unreadable, empty or unknown-league legs = refuse, exploration included; never "min over nothing"). (3) **Exploration from day one** (`rtl_explore_hit`, `rtl_explore_gap`): with no graduated tolerance, a deterministic ~15% (`RTL["explore"]`, capped at `explore_max` 25%) of eligible refused profit sales may be taken within 1 cent per contract (never above 2% of the bar), still through `rfo_would` (cost floor, restriction), the kill switch, a fresh refresh, the withdrawn lists and the allowance. (4) **The flat 2/day brake is an allowance** (`rtl_allowance`, from AUDITED results only, never from sales taken): floor 2, +1 per 2 scored sales that did not hurt, ceiling 10; 1 when 2+ scored gains sum below -KNOB_EPS; 0 when withdrawn. A combo spends one from EACH leg league in one atomic write under `file_lock` (all or none; one 3-element sales entry per league). The back-down now charges a combo's sale (league label `nfl+nba`) to every leg, only counts the last 14 days (`audit_days`, so a withdrawn league can recover), and a pooled "*" withdrawal fires when all scored sales together sum below -KNOB_EPS over 5+. Exploration sales are tolerated rows, so they never feed graduation (that still comes from the ~85% of eligible offers that are refused and scored later); they feed only the audit of realized slippage, which drives the allowance and withdrawal. Exploration deliberately still runs for a league in `none` and for a combo with a `none` leg: that is the "little errors" reading, capped at 1 cent per contract and by the allowance. Cross-league ("mix"/"other") refusal evidence reaches a league only through the pool. The `info["tolerance"]` value can now be a non-standard fraction (e.g. 0.0111).

Stage 1 (record-only shadow) and its follow-ups wait for `refused_tol_pick` to name a tolerance in a league on the loosening-grade gate. Stage 2 is the roadmap's "live tolerance, per league, Opus money review". This is the most conservative reading of it. **Post-192 (auto-enable):** it shipped OFF behind `refused_tol_live`; per Pete's rule that evidence-gated learning ships enabled, there is no opt-in any more. The old `refused_tol_live` key is retired (every install that ever saved Settings carries an explicit `false` for it, so it could never mean "unset"); the global kill switch is the new `refused_tol_off` (default False). A league's tolerance is on exactly when that league's own strict record names one (the `refused_tol_pick` gate below) and its tolerated sales have not slipped (the back-down).

- **What it does.** An automatic PROFIT sale whose retry offer `_accept_with_retries` would refuse ("offer too low") is taken instead when the offer is within the league's tolerance of the smart-sell bar (`offer >= bar * (1 - t)`), t being the SMALLEST of 2 / 4 / 8% whose own strict, loosening-grade gate QUALIFIES for that league (`refused_tol_pick`: 30+ scored rows, strict se 3.0, seeded bootstrap above 0, 3-tolerance correction). The pooled "all" row is the PRIOR only (it never acts by itself): a league acts on its own strict pick, or on the shrunk estimate above, or (no rows at all) the pooled pick; a league in `none` never borrows it. Cross-league rows ("mix"/"other") feed the pool only.
- **Kill switch `refused_tol_off`**: strict shared flag, default False = evidence-driven (no opt-in; CFG default, `SHARED_KEYS`, the engine's and the watcher's synced lists; settings-page toggle in the engine page and settings.js, added in the 206 cleanup). `rtl_on()` reads the shared settings file: key missing or a clean False/'false'/0 = allowed; True or ANY other value = killed; a settings file that exists but cannot be read as an object = None = closed (never reads as 'not killed'). Killed or unreadable = `rtl_take` answers None at once and `rtl_refresh` reads nothing; every round is byte-identical to Stage 1.
- **Never** for a tap, a loss cut, a one-try chooser or full-slate sale, Flexible's own verdict, while Kalshi's sale restriction holds, or when the net-of-fee cost floor fails (the same pure rule `rfo_would` that Stage 1 scored; a profit sale must also carry a cost floor). The `low = ...` line is unchanged; the tolerance only runs after it, for `fx is None and auto`.
- **Back-down (`rtl_withdrawn`, in `rtl_refresh` via `rtl_audit`).** The `offers` table stops once a combo is sold, so a tolerated row never gets an `l30`; instead each tolerated profit sale is scored from the combo's own record after the sale (`combo_post_sale`, `rtl_slip_gain`): 1 - (its chance 30 minutes later / its chance right after the sale), the gate's own sign (below 0 = it got better after we took the lower price, value given away; a lost combo = chance 0). Per league, over sales whose 30-minute window has closed (45 minutes): 5+ scored sales whose gains sum below -KNOB_EPS (the put-back rule's shape in `lcs_tick`) = the league is WITHDRAWN (dropped from `RTL["pick"]`, listed in `RTL["out"]` and the hourly note, refused by `rtl_take`); ANY aged sale that cannot be scored (no record, too short, junk) = cannot be audited = withdrawn too (fail closed: no record, no tolerance), and so is a sale the budget file names that has no tolerated row (same ticker, 15 minutes); a tolerated offer whose combo is still pending (never sold) is not judged. To make the record exist, `_pse_cands`/`pse_pass` record EVERY bet the tolerance took (singles too, loss cut on or off; `PSE_TOL` in memory at once, the tolerated rows after a restart), and `rfo_note` writes a tolerated sale's row with no 120 s dedupe. The budget file also lists the sales taken ([league, time, ticker], 3 days). An unreadable sales record clears every pick until the next refresh. Withdrawal is sticky in practice: a withdrawn league makes no new tolerated sales, so it lifts only when those rows age out of the 14-day audit window (`RTL["audit_days"]`), after which it can graduate again. A combo's sale is charged to every leg league (label `nfl+nba`), and the pooled `*` withdrawal (all scored sales together summing below -KNOB_EPS over 5+) stops every tolerated sale and every exploration. The report prints `RESULT refused_tol_backdown league=.. tolerated_n=.. aged=.. scored=.. gain_sum=.. verdict=kept|withdrawn` (counts and ratios only).
- **Fail closed.** Kill switch set or settings unreadable, a withdrawn league or leg or `*`, a pick older than 6 hours, an unreadable switch, unreadable or empty or unknown-league (`mix`/`other`) legs, a leg with no tolerance AND no exploration slice hit, an allowance used up (any leg), an unreadable audit or allowance (picks cleared AND `RTL["audited"]` False, which stops exploration and the allowance floor too until a refresh reads the audit strictly), a tolerance outside 2 / 4 / 8% except an exploration gap of 1 cent per contract (at most 2% of the bar), any error = refuse exactly as before.
- **Profit rows only.** `rtl_refresh` reads only `refused_offer` rows with purpose `take a profit` (in the query and again in code), and `rfo_note` now scores loss-cut and tap rows 0 for every tolerance, so loss-cut offers can never earn a profit-sale tolerance.
- **Budget.** At most the league's allowance (`RTL["allow"]`, floor `allow_floor` = 2, ceiling 10, see the redesign above; was a flat `day_max` = 2) of tolerated sales per league per panel day (4 a.m. Pacific, `_panel_day`, like the other daily caps), kept in `refused_tol_budget.json` next to the engine (atomic write BEFORE the sale goes on, the whole read-and-write under `file_lock` (across the watcher, shadow and web app processes) plus a thread lock; only past days are dropped), so a restart never resets it. An unreadable file or a failed write means the brake is spent (refuse). One sale's retries count once (keyed by the sale's start time); any new sale, even of the same ticker, checks again. A count brake, not a decision bar: whether to sell is still the per-offer rule above, per game state (the bar is the existing state-aware smart-sell line).
- **Evidence stays live.** `rtl_refresh` (from `rfo_tick`, kill switch not set, at most every 10 minutes) re-reads the history file and replaces the picks, so a league whose later-offer record turns loses its tolerance at the next refresh. A tolerated sale is also recorded as a `refused_offer` row (a profit-sale row, would answers included, later offers still followed), so the gate keeps getting evidence.
- **Everything else still binds**: Pause, Auto cash-out, the daily cap, the outer limits, the account re-check before every retry, the 3-try limit, rule 8. The accept path after the decision is untouched.
- **Visibility.** `info["tolerance"]` on the round's record; hourly console line `sale tolerance: pooled ..; leagues with their own: ..; withdrawn: ..; allowance per day: ..; tolerated sales so far: .. (exploration N)` (counts and percentages only, no dollars).
- **Not done**: no loss-cut tolerance (Stage 1's evidence mixed both purposes, so live use is limited to the profit subset), no larger-than-8% step, no change to the first offer's check, no tolerance for Flexible.
- **Money movement: yes** (a sale that was refused can now go through at a price up to 8% under the bar where pooled or league evidence supports it, and up to 1 cent per contract under the bar (at most 2% of it) for the exploration slice with no evidence at all; always profit sales above the cost floor, within the allowance). Needs an Opus money review before release (it is now live by evidence, not by a switch).

Tests: `t_refused_tol_live.py` (kill switch and unreadable-settings cases, the retired key is not a kill switch, back-down section H and report parity H2, 12+ mutants; off identical; per-league and tolerance edges; stale, junk and unreadable cases; tap, cut, one-try, Flexible, restriction, cost floor, Pause; budget and once-per-sale; refresh per league, throttle and lapse; wiring scans; 7 mutants). `t_refused_tol.py`'s source scan now lists `rtl_refresh` / `rtl_take` / `rtl_pick` as the only live readers. Post-193 sections J1-J6: pooled prior and shrinkage (including the shrinkage-lowers and own-evidence-raises cases, a mutant with no shrinkage), the combo MIN (max / empty-legs mutants), unreadable legs, all-or-none budget across leg leagues (disk unchanged when one is full), exploration (share, 1 cent cap, every floor and Pause), allowance growth, shrink, withdraw, ceiling, floor, 14-day recovery, the pooled "*" withdrawal, and `tools/refused_offer_report.py` parity (`RESULT refused_tol_pooled`, `refused_tol_shrunk_pick`, `refused_tol_allowance`).

### Slate feed, slate hold-back and double-down veto follow evidence (kill switches `slate_feed_off`, `slate_manage_live_off`, `dd_split_gate_off`; MONEY-GATE, needs an Opus money review)

The old opt-in keys `slate_feed` and `slate_manage_live` (default OFF) never enabled themselves: the switch was checked first and QUALIFIES was only an inner gate. They are replaced by kill switches in the refused-tol pattern. **An old saved `slate_feed: false` or `slate_manage_live: false` is now ignored (those keys are RETIRED and nothing reads them); the new `_off` key is the user OFF.** `kill_allows(key)` reads the shared settings file first, then the saved setting: missing or clean False = allowed, True = killed, unreadable = None = fail closed.

- **Kill switches** (default False, in `CFG`, `SHARED_KEYS`, the engine's and the watcher's synced lists, the web Settings page and the Pythonista settings): `slate_feed_off`, `slate_manage_live_off`, `dd_split_gate_off`. An explicit OFF always wins.
- **Pooled evidence with per-league shrinkage.** Each league's record is a normal-normal posterior pulled toward the pooled record across leagues (same maths as `chooser_posterior`), so a league with no record of its own starts from the pool, and a multi-league combo never waits on every league separately.
- **Share, graduated.** A small share (10%, `chooser_grad_calc`: cap 50%, halves on a bad record, under 2% reads as 0) of bets is chosen by a stable bucket (`chooser_grad_bucket`, salted) so the same bet always gets the same answer. A league that already reads QUALIFIES gets 100% of the old behaviour. The share grows when the record favours the action and backs off when it does not.
- **Slate feed** (`salloc_post`, `salloc_share_frac`, `salloc_in_share`, `slate_feed_apply`): in the share, a picked bet may be moved or resized exactly as before. It can only reorder or resize bets `choose_panel` already approves. Because `salloc_on` defaults on, the feed is live by default at the 10% day-one share.
- **Slate hold-back** (`sml_ok`, `slate_hold_frac`, `SML["h"]`): hold-back only. A slate piece's chooser action (sell, cut, hedge, double down) is held back for a stable share of bets, bigger when holding beat acting, none once the league and action QUALIFIES. It never adds an action.
- **Double-down veto** (`dd_hold_ok`, `dd_hold_pairs`, `dd_hold_post`, `dd_hold_frac`, `dd_hold_refresh`): uses the double-down split record (original versus add-on return, `pl_split`) to hold back a double down for a share that grows when the add-ons lose. Hooks in `chooser_dd_pick` and `chooser_dd_act`. It never adds exposure and is **inert until `chooser_doubledown` is on**. `dd_split_gate_on` is retained but RETIRED (nothing reads `dd_split_gate`).
- **Review fixes (Opus review of #1156).** (1) The veto's record is filed under `bet_key` of the add-on's leg tickers (`mix` for a mixed bet, the soccer code for soccer), the same key `dd_hold_ok` is asked with; before, it was filed under the first leg's sport and mixed or soccer double downs never found their record. (2) The feed's history read is strict (`store_rows_strict`): a failed read gives nothing (share 0), never the 10% day-one share; a verdict other than QUALIFIES, COLLECTING or FAILS is 0. (3) The slate record read behind the hold-back is strict too: a failed read makes `sml_refresh` clear its memory, so every slate piece is held back (not the 10% floor) until a read works.
- **Old saved keys.** An old saved `slate_feed: false` (or `slate_manage_live: false`) is ignored and cannot be told apart from the old default, so it does not count as a user OFF; only the new `_off` keys do.
- **Side effect to know.** When a slate piece's chooser action is held back, the chooser's overrule of a fixed-rule sale is off too (the rule's own sale still happens), so a fixed rule can still sell that piece.
- **Fail closed.** Switch set, settings unreadable, a record older than 6 hours, no refresh yet, a junk value or any error holds the action back (hold-back) or feeds nothing (feed). Pause, Full auto, the daily cap, the outer limits, one try and no Flexible price all still bind on top.
- **Reports** (percent only, no dollars): `tools/slate_manage_report.py` (`RESULT slate_manage_hold_share`), `tools/slate_shadow_report.py` (`RESULT slate_alloc_share`), `tools/dd_split_report.py` (`RESULT dd_split_hold_share`).
- Console lines (counts and percentages only): the hourly `slate_manage_live:` line now also shows the hold-back share; the feed line shows its share.

Tests: `t_slate_evidence_auto.py` (sections A to H, real mutants), `t_slate_manage_live.py`, `t_slate_feed_live.py`, `t_slate_feed_gate.py`, `t_dd_split_loss_limit.py`, `t_dd_split_accounting.py`, `t_chooser_doubledown.py`.

### Chooser: count a priceless leg once per gap (diagnostics only)


- A leg with no board price never wrote an edge row, so it stayed "due" and `price_missing` was counted on EVERY auto cash-out pass (the
  hourly console line showed thousands instead of a handful). `_chooser_edge_rows` now stamps the leg as seen (`_chooser_skip_seen`, same
  4000-entry pruning as `_chooser_put`) when it counts a skip, so each skip is counted once per `CHOOSER["gap"]`. The single-bet path goes
  through the same function, so it is fixed too.
- The hourly line adds `(first leg with no board price: <ticker>)` when `price_missing` was counted (ticker only, never an amount).
- Observation only: no edge row is written for these legs, no decision, sale, hedge or cap reads any of it.

Tests: `t_chooser_price_missing_once.py` (count per gap equals the number of priceless legs over hundreds of passes; q_missing and
out-of-range too; no row written; hourly ticker line once an hour; pruning). Removing the seen-stamp makes the count explode.


### Post-177 follow-ups (#1049, #228; display, report and wording only)

- **Smart check respects the per-game cut/hedge switch.** `live_view` now carries `ch_cuthedge` next to `ch_sell`: true only when
  `chooser_cuthedge_on()` (the `chooser_cuthedge` switch, shared across processes) is on, this copy is not the backup and Full auto is on.
  `smartCheckLine` in `watcher/spa/live.js` says "Smart check says cutting the loss / hedging looks better, but per-game
  cutting/hedging is turned off" when it is `false` (an older payload without the field keeps the old wording). Display only: no order,
  gate, price or switch changes.
- **`tools/chooser_report.py` splits scored rows by `bid_src`**: "probe quote" rows (the bid came from the offer probe) versus real offers
  and older rows, as a text line and `RESULT chooser_bid_src scored= probe= real=`. Read-only, counts and percents only.
- **`FAL_NOT_WIRED` wording** for the slate allocation practice run no longer says nothing reads its pass mark: with `slate_feed` on, the
  feed reads it (only in a league whose slate gate says QUALIFIES).
- **Test:** `t_card_verdict.py` (the "ALL OK" line is now last; new `ch_cuthedge` check), `test_card_verdict_line.py` (cut and hedge with the
  switch off and on), `t_chooser_report.py` (the split).


### Per-game verdicts may ask Kalshi for one real price (#1048, #229, design 178; MONEY-GATE, Opus money-reviewed)

The per-game chooser (sell, cut, hedge) used to act only on a REAL Kalshi offer, and a real offer only existed after an old rule (take-profit, stop-loss, lock-in) had already asked for one. So a league whose own record had passed its gate still could not act until an old rule happened to ask. Now a held combo with no real offer may cost ONE real request when its saved practice price (the record-only probe, `MINE["ch_probe"]`) says SELL, CUT or HEDGE would beat holding by MORE than the chooser margin (`CHOOSER["edge_c"]`, a tie is HOLD).

- `chooser_ask_nominee(t, h, now)`: pure, memory only. Returns `{"action","league","gain_c"}` or None. Needs the new switch, the per-action switch (`chooser_live` for SELL, `chooser_cuthedge` for CUT/HEDGE), Full auto, not the backup role, not hedged, no doubled-down combo for HEDGE, and `chooser_live_gate(league, now, action)` QUALIFIES for that exact action. It is the only caller besides `chooser_cycle` allowed to read the practice price (`probe_ok=True`). It sells, accepts and records nothing; any error is None.
- `chooser_ask_run(queue, cands, asked, began)`: runs once per auto cash-out pass, after the old rules queued theirs and before the sale loop. At most `CH_ASK["per_pass"]`=1 request per pass, only with 60 s or more of the pass budget left, and never during Pause, the backup role, the 429 cooldown, a sell refusal, or a hub-routed device without a key. It skips combos the old rules own (already in `cands`, `asked[t]` within 90 s), hands-off, a tap in progress, an unknown cash-out or hedge outcome, and any combo already holding a real offer. It runs only when NO sale is already queued this pass (a request can block about 20 s, so it never goes ahead of a stop-loss, lock-in, cut, take-profit or full-slate sale). It goes through its own `chooser_ask_gate`, which only READS the shared history: a nominated ask counts in the account-wide hourly total and in its own per-combo list and back-off (`MINE["ch_asks"]`), never in the old rules' per-combo history or back-off, so it can never delay a take-profit, lock-in or stop-loss ask. Same 60 s gap, and a reserve for the old rules: nominated asks stop at 45 of 60 hourly and 15 of 20 per combo (`CH_ASK` reserve 15 / 5), counting the old rules' asks on that combo. The request is the normal `get_cash_offer(t, 1.0)` (probe off), so its answer is a REAL offer.
- The real price is judged from scratch by the same picker the old path uses. SELL and CUT that it confirms join `cands` as "chooser sell" / "chooser cut" and the UNCHANGED sale loop runs `chooser_recheck`, the sale bar, the daily cap, the net-price check and the fail-closed account read. HEDGE is left for the next pass's existing hedge branch (its own guards), nothing is placed in the ask pass. `asked[t]` is written only when a sale joins `cands`; the back-off grows through `real_ask_result` when the real price does not confirm.
- Leak guards: `fresh_offer` and `chooser_recheck` now explicitly refuse any offer carrying `probe`; a practice price is never written to `MINE["cash"]`. Tests pin that `probe_ok=True` appears only in `chooser_cycle` and the nominee.
- New switch `chooser_ask_nominate`, default ON, strict, shared Mac/web (SHARED_KEYS, WATCHER_SYNCED, watcher SYNCED and web key list, planner Settings, web Settings). It does nothing unless that league's own gate QUALIFIED for the action. Off gives exactly the old behaviour. Logs ("chooser ask") carry cents and ratios only.
- The probes keep their own reserve (20 / 5); the nominated asks share the same hourly caps, so probes plus nominations stop at 45 of 60 and the old rules always keep 15.

Tests: `t_chooser_ask_nominate.py` (nominee cases, run cases, caps, reserve, source pins, end to end through `auto_sell_now`, and mutants for every guard); `t_chooser_offer_probe.py` pin updated from one to two `probe_ok=True` sites.


### Probe refusal scope survives the hub hop (#1050, #230; safety fix)

- **Problem.** The chooser's evidence probe sets its refusal scope to `probe` only on the calling thread. When that device sends through
  the Mac hub, the hub ran the request on its own request thread, where the scope defaults to `buy`. A restriction-worded refusal on a
  probe's request could write a real buy hold (`combo_kalshi_block.json`), and a probe's successful request could clear a real buy/rfq
  restriction note early.
- **Fix.** `hub_kalshi` sends the caller's scope as an optional `scope` field. The hub handler (`hub_kalshi_send` in `combo_watcher.py`)
  runs the request under the `probe` scope when that is what arrived, and puts the scope back afterwards. `restriction_clear` does nothing for the
  `probe` scope (`note_refusal` already ignored it).
- **Unchanged.** Only `probe` is acted on by the hub, and only on `/communications/rfqs` paths (create, delete); real buy and sell requests, and a payload with no `scope` (an older phone), behave
  exactly as before. The `hub_up() and not has_kalshi_key()` guard in the probe stays. No order, price, size or gate changes.
- **Test:** new `t_probe_scope_hub.py` (payload, hub scope and restore, probe refusal on create and delete writes no hold, probe success
  keeps a buy note, buy refusals and clears as before, no-scope payload as before, six mutants).


### Probe scope through the hub: the quote poll and a tighter path check (#1051, #231)

- **Quote poll.** #1050's path check dropped the probe's `GET /communications/quotes` poll, so a refusal on it ran under the hub's default
  `buy` scope again. The hub now honors the `probe` scope there (GET only).
- **Tighter check.** The probe scope is honored only for the probe's own requests: POST or GET on exactly `/communications/rfqs`, GET or
  DELETE on `/communications/rfqs/<id>` (no further segments), and GET `/communications/quotes`. The `PUT .../accept` (the one request under
  rfqs that really trades), `/portfolio/orders` and everything else run in the default scope exactly as before.
- **No other change.** No order, price, size or gate logic; a payload with no scope behaves as before.
- **Test:** `t_probe_scope_hub.py` (quotes GET honored, accept / orders / sub-paths / other methods / `..` ids not honored, four new mutants).


**Release 177: double-down ordering and hedge block, chooser diagnostics, a measure-only slate evidence gate, a slate feed switch that is OFF by default, a display-only "Smart check" card line, and a record-only chooser offer probe that is ON by default (#1037 to #1045).** What turns on by itself: the chooser offer probe (`chooser_offer_probe`, default ON, needs `chooser_shadow`): up to 6 RFQ creations an hour, never accepted, own refusal scope, rows carry the new nullable `bid_src` column of `chooser_shadow`; the display changes (Live card wording, Smart check line); the diagnostics counters and report lines; the slate evidence gate (counts only); the double-down-after-sales order and the rule that a doubled combo is never hedged by the chooser (both only tighten). What stays OFF: the weekly slate feed (`slate_feed`, default OFF; it also needs the league's `salloc_gate` to read QUALIFIES, Full auto on, Mac only, not paused), and double down (`chooser_doubledown`, still OFF). No new automatic buying or selling by default.

### Review follow-ups after release 176 (#1037, #220)

Six small follow-ups from the release 176 reviews. None changes a gate, a cap or a switch.

- **Double down runs after the sales.** In `auto_sell_now` the per-game double-down is no longer tried inside the chooser loop. The combos are
  collected (`dd_later`) and `chooser_dd_pick` / `chooser_dd_act` run in a pass AFTER the sale loop and the chooser cycle, so a double down can
  never use up the pass time budget (`AUTO_CASH_BUDGET`) before a protective sale has had its turn. Over budget the pass just stops; nothing is
  marked as asked, so the next check tries again. The pick, all its gates and caps, the 90 second throttle and the one-try marker
  (`doubled_claim`, written inside the act before the order) are unchanged. Test: `t_chooser_doubledown.py` (a sale is processed even when the
  double down would have eaten the budget; it fails against the old order).
- **Settings save: real booleans only.** `api_settings` in `watcher/combo_watcher.py` ignores a value for an on/off setting unless it is a real
  JSON `true` / `false` (a string such as "false" or "0", a number, null, a list are ignored, never coerced). `stop_loss` follows the same rule.
  The settings page already sends real booleans. Test: `test_post176_ui.py`.
- **Commodity backfill tool.** `tools/commodity15_backfill.py` percent-encodes the series and market ticker whole (`quote(..., safe="")`) in
  request paths, and `--max-requests` now counts real network requests (cache hits are free, retries count), not windows; once reached no
  further request is made and the run says so (a rerun resumes from the cache). Test: `t_commodity15_shadow.py` section J.
- **Review tests turned into scenarios.** N2 (a stale cash-out price is dropped before a per-game hedge order is sent) now runs
  `chooser_hedge_act` with every guard open and checks the price is gone when the order goes out; the double-down fee at the Kalshi quote
  now runs `chooser_dd_quote_gate` and checks the all-in price it hands the decision. N6 and the fallback paid price were already behaviour
  tests. Still source-order only: N3 (hedge and double down do not start past the pass budget) and N4's order marker, which need the whole
  `auto_sell_now` pass with a fake clock and every sale path stubbed. Test: `t_review_followups_176.py`.
- **Pages.** `test_post176_ui.py` covers the Live card's "may still sell early" wording (only when the per-game sale is on) and the Settings
  double-down line (`chddline`).
- **Double down and a later hedge.** The chooser no longer hedges a combo that was doubled down (`chooser_hedge_pick` and `chooser_hedge_act`
  both check `doubled_seen`; unreadable counts as doubled, so it fails closed). Test: `t_review_followups_176.py`.

**Known limitation (documented, not fixed): shared-market accounting after a double down.** A double down buys more contracts of the SAME
market, so the original bet and the extra contracts share one position. The per-bet records (the original bet and its `real#dd` item) cannot
split that position, so they fall back to held-to-the-end profit and loss rather than a per-order figure. Only the chooser hedge after a double
down is blocked (above); the older rule-based hedge and the chooser cut are not, and neither is affected by this note. **Split record (record only,
added later):** `panel_settle` now also writes `pl_split`, `split_role` (original | addon) and `split_src` on each order of a doubled position, from
the ledger row's payout shared by contracts and its cost by stake (`_panel_split_pl`, fails closed to nothing). `pl`, `pl_real`, `pl_src` and every
reader of them (Full auto limits, brake, paper gate, evidence) are unchanged; `tools/dd_split_report.py` prints counts and return on stake only.
The split covers only positions whose two orders are both still `state == "bought"` on the panel (`_dd_groups` and `_panel_split_pl` both require it); an order that has moved to another state (for example sold or settled out of "bought") is not split and keeps its old numbers. Documented, deliberately not widened: record only, and a wrong split would mislead the later gated PR.
Details:

A double down buys more contracts of the SAME market, so Kalshi's ledger holds one row for the original order and the add-on. The per-bet records could not split it and fell back to held-to-the-end profit and loss. This PR RECORDS each order's own result so a later gated PR can judge the add-on on its own. It changes what gets reported, not what gets bought or sold.

- `_panel_split_pl` (called from `panel_settle`, real mode only, once per item) writes `pl_split`, `split_role` (`original` or `addon`) and `split_src` (`ledger_pro_rata`) on a doubled position's two panel items. The finished ledger row's payout is shared by each order's contracts (`pays`) and its cost by each order's stake, so the two figures add up to the row's real profit. A whole-position sale is split the same way (one average price assumed).
- Fails closed: not exactly one original and one add-on, an unfinished or non-matching ledger row (another buy shares it), junk or non-finite numbers, or any error all write nothing and the item keeps its old numbers.
- `pl`, `pl_real`, `pl_src`, `panel_pl`, `panel_record`, Full auto's limits and brake, the paper gate, the chooser's double-down gate and every evidence report are untouched (source-scan test). No new setting, order, size or price.
- `tools/dd_split_report.py` (read-only history, no network): orders, wins and return on stake in percent per role, plus a `RESULT dd_split_counts` line. No dollars.

Not done (deliberately): the chooser's double-down gate still does not read the split (see the switch below).

Tests: `t_dd_split_accounting.py`.

**Split in Full auto's loss limit (LIVE, tighten-only; NEEDS OPUS MONEY REVIEW).** `dd_split_overrides(rows)` returns `{id(item): pl_split}` for the settled orders of a doubled position whose split record is complete and consistent AND reads worse than the held-to-the-end figure; `panel_pl(c, ov)` returns that figure when given the map. `fa_check` uses it for `pl` (bankroll free), the losing run and `loss_today` only. Fail closed: a position counts only when its market holds exactly two settled real combo orders (one original, one add-on matching `doubledown`), both with a finite `pl_split`, the right `split_role`, `split_src == ledger_pro_rata`, a positive stake and no loss beyond the stake (plus a little for fees). A missing, unreadable, inconsistent or partial row, a third buy, or any error contributes nothing and the old value stands. A value is only ever replaced by a LOWER one, so the loss limit can never look better than the old way. Not changed: `panel_pl` without the map (reports, `panel_record`, the paper gate), `_fa_caution_eval`, `_fa_extra_loss`, the watcher.
**Reserved switch `dd_split_gate` (RETIRED, see "Slate feed, slate hold-back and double-down veto follow evidence").** Its only use is now the hold-back-only double-down veto behind the kill switch `dd_split_gate_off`; nothing reads `dd_split_gate`. Any future read of the split that could enable or enlarge a buy would still need its own review.

Tests: `t_dd_split_accounting.py`, `t_dd_split_loss_limit.py` (partial ledgers, mutants, never-looks-better sweep, switch).

### Chooser edge diagnostics (#1039, #221; measure only)

Measure only. On the Air, `chooser_shadow` had rows (all not live: no real offer or hedge to compare with, or no score for a pick still to
play) while `chooser_edge` had none, and nothing said why. `_chooser_edge_rows` and `chooser_cycle_singles` skipped silently.

- **Skip counters.** `CH_SKIP` (memory only, never stored, never read by a decision) counts each skipped edge note by reason: `q_missing`,
  `price_missing`, `price_out_of_range`, `singles_stale` (the whole singles pass, once per pass), `self_sell_list`, `single_not_live_or_pre`.
  A leg still inside its ten-minute gap is normal and not counted. For combos the board price helper returns None for both missing and
  out-of-range, so those land under `price_missing`. `chooser_skip_stats()` returns a copy.
- **One console line an hour at most:** `chooser: edge notes skipped in the last hour: ...`, only when something was skipped.
- **`tools/chooser_report.py`:** a "why no edge rows" line when `chooser_edge` is empty, and a "shadow rows by reason x live" table.
- No change to any order, price, gate or setting. No new network call, table, or money movement.

Test: `t_chooser_edge_diag.py`.

### Live card only says the app may sell when it can (#1040, #222; display only)

Display only. The Live card said "sells once the offer reaches ..." for any bet with a sell line, even when Auto cash-out was off,
the bet was set to "I'll sell it", trading was paused, or it was a full-slate or frozen ticket (which the rules never sell early).

- **New flag.** `live_view` adds `auto_sells` per bet: Auto cash-out on, not hands-off, not paused, not a backup Mac. Full-slate and
  frozen tickets return before it is set, so they read as false.
- **Card wording.** "sells once the offer reaches X" and "the Mac may sell early if selling now beats holding" show only when
  `auto_sells` is true and the ticket is not full-slate/frozen. Otherwise the card says "your sell line is X, but the app is not
  selling this one for you right now". With no sell line and no auto sale, no sell words at all.
- No change to any order, price, gate or setting.

Test: `test_live_may_sell.py` (and `test_post176_ui.py` now sends `auto_sells`).

### Test date-dependence audit (#1038, #1041, #223; test only)

Test-only. `t_slate_plan` started failing on 2026-12-08 because a fixed `NOW` was mixed with the real clock (fixed in #1038). This
audits the rest of `tests/suite` for the same class: a hard-coded date or timestamp compared, inside the engine, against
`time.time()` / `date.today()` or a real-clock window (void days, retention caps, lookbacks).

**How it was audited.** The engine tests were run with the Python clock moved forward by 0, 10, 40, 100, 250 and 400 days (a
start-up shim patching `time.time`, `datetime.now/today/utcnow`, `time.localtime/strftime` and file mtimes, so child processes move
too). A test that passes today and fails at +N days is date-fragile. Failures that only came from the shim (a test back-dating a file
with `os.utime`, or comparing a real file mtime with a shifted clock) were not counted. The page tests were run at 0, +40 and +250
days the same way; the browser clock is not shifted, so only server-side failures were read.

**Found date-fragile and fixed (test-only):**
- `t_leg_misses_guards.py`: the cashed combo's `week` was the fixed `2026-11-22`, but `edge_stats` only reads weeks inside its 150-day
  lookback of the real clock, so the check failed from about 2027-04-21. The week now comes from the real clock.
- `t_post_sale_evidence.py` (B): "held-combo rows after it do count" seeded rows at `LCS_COMBO_HELD_FROM + 3600` (a fixed
  2026-12-07), which falls out of the loss-cut lookback (`LCS["days"]`) once real time passes it (failed at +250 days). The rows are
  now placed just after the deploy date but never older than a day before the real clock.

**Looked at and fine:** `t_oddscredits.py` (a fixed `T0`, but every engine call is handed `now=` explicitly), `t_slate_alloc.py`
and `t_slate_plan.py` (fixed `NOW` and `2026-12-*` kickoffs, but resolved with the real clock only where #1038 fixed it), and the
`flscan` / `macro` / `polygap` / `tempdead` / `wxtail` report tests (fixed `now=` is passed in; the disk-cache ttl compares real file
times with the real clock).

No engine code, version number, setting or money path changed.

### Weekly slate PR 3: the evidence gate for the live feed (#1042, #224; measure only)

Measure only. No order, size, price, rank or filter changes, and no new automatic money movement.

The roadmap's slate PR 3 is "live feeding of `choose_panel` and the `FaShareGuard` money gate with the allocated slate, only after the
shadow slate beats the actual buys with at least 40 clusters". That feed itself would move money, so it is NOT in this PR. This PR ships
only its precondition: the gate that says, in the app and in the report, whether that evidence exists yet.

- **`salloc_gate_rows(rows, league)`** (pure, in the `slate_alloc` block): QUALIFIES only when the shadow slate has at least 40 settled
  game-clusters, its older 70% and newest 30% are both above zero, the bootstrap low end (5th percentile over whole clusters) is above
  zero, the actual buys also have at least 40 clusters, and the shadow slate's cents per contract beat the actual buys. Enough clusters
  and not passing is FAILS; anything fewer, missing or unreadable is COLLECTING (fails closed: junk input never qualifies).
  Same clusters, same deterministic bootstrap and same numbers as `tools/slate_shadow_report.py`.
- **`salloc_gate(league)`**: reads the saved settled `slate_alloc` rows (history file only, cached an hour, a missing table or any
  error is COLLECTING; writes nothing). **`salloc_gate_note`**: one plain console line per league every 6 hours from `salloc_flush`
  (watcher process only, counts only).
- **Report:** `tools/slate_shadow_report.py` prints `RESULT slate_alloc_feed league=... verdict=COLLECTING|QUALIFIES|FAILS
  shadow_clusters=... actual_clusters=... need=40` per league (same rule, counts only, no dollars).
- **No new setting.** Nothing reads the verdict to buy, size, rank or filter; `choose_panel`, `FaShareGuard`, `panel_collect` and the
  full-slate buy and exit code never mention it (source scans). The `Slate allocation practice run` entry in `FAL_NOT_WIRED` now says
  its pass mark is measured but nothing reads it.
- Live prices already reach the slate: `slate_build` runs every panel pass on the live candidates, and `salloc_pick` re-runs on every
  flush, so the shadow allocation is re-evaluated on current prices; a game under way is frozen as before.

**Follow-up (not in this PR, money-moving, needs its own Opus money review):** the live feed itself, behind a new default-off switch
(`slate_feed`), a QUALIFIES verdict for that league (strict read, fails closed), Pause, the master switch, the daily cap, the bankroll
and max-open-bet limits, undo/freeze, Mac only, full auto only; it may only reorder or resize bets `choose_panel` already approves, never
add a bet that the existing guards refuse. Then PR 4 (live re-pricing and double down) and the plain-English slate view.

Tests: `t_slate_feed_gate.py` (gate bars, app/report agreement, database read, live decisions byte-identical with the gate forced to
QUALIFIES / FAILS / broken, source scans, mutants). `t_slate_alloc.py`, `t_slate_plan.py`, `t_slate_report.py` pass unchanged.

### Weekly slate PR 3b: the live feed switch, OFF by default (#1043, #225)

A new switch, **`slate_feed`** ("Weekly slate feed (Full auto)" in Settings), **OFF by default** and read strictly (only `true`, `"true"`
or `1` is on). A key that is present in the shared settings file but junk reads as off; a missing key, or an unreadable shared file,
falls back to the saved setting, which is itself read strictly (so junk there is off too). With it off, Full auto behaves byte for byte as before.

## What it may do
Inside `_full_auto_pass`, after the candidates are fixed (`choose_panel` approved them, the learned filters kept them), the feed may:
1. **Reorder** them: bets the practice slate ranked first are tried first, so when the open-bet limit or the cap runs out, the slate's
   favourites get the slots.
2. **Resize** them, but only at full normal sizing: the feed does nothing at all while the caution brake is above level 0 or the autopilot
   stake multiple is not exactly 1. Each bet is tried at its normal size times (its slate share / the average share), clamped to 0.5x to
   1.25x, never below the $2 minimum (or the bet's own normal size if that is already lower), rounded down to the cent, never above the
   single-bet maximum. The total of the resized bets is never above the total of their normal sizes (otherwise no resize at all).

Reordering only swaps the places the slate's bets already held; bets the slate does not know stay exactly where they were.

It never adds a bet, never removes one, and never touches the chooser, the share guard, the cap, or any limit.

## When it acts (all must hold, otherwise nothing changes)
- the switch is on (strict); Mac only (not the backup copy, and `can_trade`); Full auto is on; not paused (watcher Pause or the app's
  Pause); no blocker or brake from `fa_check` (daily cap, bankroll, open bets, loss and streak limits, unreadable positions);
- the bet's league has `salloc_gate(league) == QUALIFIES` right now (per league; COLLECTING, FAILS, a junk verdict or a raising gate = left alone);
- the practice-slate numbers were last worked out within 15 minutes (`SALLOC["ran"]`, stamped by `_salloc_run`), the slate row is picked, has
  a finite positive share, and its game has not started;
- any error inside the feed returns the original list untouched.

## What still decides, unchanged
The resized bet goes through the same `_fa_sized`, `_fa_loss_fit`, `FaShareGuard.why`, daily cap, room, free bankroll, minimum stake,
panel budget, open-bet slots, timing skip, CLV veto, and `panel_approve`/`panel_add` as any bet. The bet is first judged at its feed-off size, so the
feed can never rescue a bet the share guard refuses at its normal size (a bet refused there stays refused). If the slate's size would be
refused or would not fit room, bankroll or the loss room, that bet is judged again at its **normal size**, exactly as with the feed off.
**Spend never above the feed-off pass:** whenever the feed is active, the pass also dry-runs the same loop with the feed off (original order,
normal sizes, a fresh share guard, the same room, free bankroll, loss room, panel budget and open-bet slot checks) and works out, without
writing anything, which bets the timing skip and CLV veto would drop. If the feed pass would spend more than that, the feed is dropped for
this pass (the normal bets and sizes are used) and the reason is logged (`size_dropped`, "this whole pass ran as normal"). If the comparison
cannot be made, nothing is approved that pass. So reordering or resizing can never raise the spend, including by freeing room or an open-bet
slot that the normal pass would not have had. After the real timing skip and CLV veto the comparison is made again with the windows that were really skipped (the veto fails open when its write or its numbers fail); if the feed's bets would then cost more, nothing is approved that pass. The skip notes in the skip log are written only after the decision, for the pass that really runs, so a bought bet is never noted as skipped. The feed-off dry run may refresh the CLV_RUN cache that the veto also reads. A last safety cap (grown bets back to their feed-off size) stays as a second check.
Bets whose size the feed chose are not written into autopilot's stake record (`sizes`), so the feed never pollutes what autopilot learns about stakes. The stake override
(`own`) is still compared against the panel's own stake.

## Audit trail
Every decision is a row in the new `slate_feed_log` table (and a plain console line): `approved` (with place moved from/to, normal and
slate size, slate rank and share), `left_to_checks`, `size_dropped` (the slate's size was put back to normal), and `not_used` with the reason (a league that has not qualified, a
stale slate, Pause, brake, caution above 0, autopilot multiple not 1...; refusals are written at most once per 30 minutes per reason). A failing log write never stops a pass.

## Interpretations to confirm in review
- "master switch" = Full auto on (`st["on"] is True`). "Undo/freeze": the feed is not an autopilot-tuned setting, so there is nothing to
  undo or freeze; the switch itself is the off button.
- 15-minute staleness, 0.5x to 1.25x size band are new constants (`SLATE_FEED`).

Registered like `chooser_doubledown`: CFG default off, `SHARED_KEYS`, `WATCHER_SYNCED`, phone Settings switch, watcher `SYNCED` and set
list, web app `settings.js` row. No version bump.

Tests: `t_slate_feed_live.py` (strict parsing, off = byte-identical, QUALIFIES only, refusals, caps and guards still bind, size fallback,
log rows, source scans, 11 mutants). `t_slate_feed_gate.py` source scans re-scoped to the gate block.
