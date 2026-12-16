# Full auto and the autopilot

_Moved verbatim from `CLAUDE.md` (the product section). The Full auto master switch, its hardening, paper lessons, the autopilot self-improvement registry, loss room and buy-timing. Index: `CLAUDE.md`._

#### Full auto: the real master switch, OFF by default (issue #7)

**Friend first-run wizard (`fw_*`, `combo_friend.json`).** Welcome, Kalshi key (only entered on the Mac itself; checked with one
read-only call; the candidate key signs that one request from a side file, no global is repointed; the old key file is backed up to `.bak` and put back, and success is reported only once the new ID is read back from disk), limits (small defaults filled in), one risk tick, sharing (ON by
default, one tap off; it gates the shared pool: `sp_on()` also requires `not fw_pool_blocked()`, which blocks an invited copy until a finished friend profile has `share` true, and fails closed on a missing/odd/unreadable friend file; Pete's own uninvited copy is unchanged), go. Limits are written through `fa_set(limits=...)`, so they clamp
exactly like Settings. Nothing about the key, key id, balance or bets is ever logged or returned. No tick = everything saved,
Full auto stays OFF (it is not conf-paused: the web page has no resume tap). Tests: `tests/suite/t_friend_wizard.py`.

**Section:** "The $300 full-auto experiment" (ROADMAP) / "The daily panel"

The one switch that is OFF by default (hard rule 6's exception to "new switches default ON"). Nothing buys on its own until
Pete turns it on in Settings › Money, after the paper gate shows passed or with an explicit "override the paper gate".

**How it works (no new order code).** Full auto is not a second buyer. `full_auto_pass` runs every minute in the watcher's
`panel_loop`, just before `panel_exec`, and only does what Pete's two taps do: `panel_approve` on a fresh draft panel, and
`panel_add(ids, "extra")` for the "New since you approved" extras. Every order is still placed by `panel_exec` through
`_buy_panel_bet` (`buy_single` / `accept_offer`): the held and opposite-side checks, the fresh price check, Pause, `can_trade()`
(never the Pi), the unread-balance hold, rule 8 (an unclear outcome is "check", never retried) and the order-block guards are all
unchanged. Exits are the existing smart sell and loss cut. A failure inside the pass is logged and never holds back bets Pete
already approved.

**Where the switch lives.** `combo_fullauto.json` in the Mac's home (git-ignored by `combo_*.json`), read by `fa_state()`. It is
not in `CFG`, `SHARED_KEYS`, `SET_KEYS` or any Pi/phone sync list, so a stray settings post or a synced copy can never turn it
on. A missing, unreadable or odd file means OFF (only a real `true` counts). Writes use `file_lock` + `save_json(strict=True)`.
Turning on goes through `fa_set` (web act `full_auto_set`, not an order act): it needs `can_trade()`, and
`panel_record()["paper"]["ready"]` (recorded as `gate: "passed"`) or `override: true` (recorded as `"overridden"`, with a snapshot
of the paper numbers and a history line). The page asks for the override as a second, separate confirmation. Turning off is
always allowed.

**Limits (all clamped, Settings › Money).** Bankroll $300; daily spend cap $30 (2 to 100); max open bets 15 (1 to 30); pause after
4 losses in a row (2 to 10); daily loss limit $20 (2 to 100). Spend today counts every real panel bet today (any origin), so it is
conservative. Open bets are panel bets bought, buying or unclear with no result, plus today's scheduled ones. Bankroll free =
bankroll + full-auto's settled P/L - its stakes still riding. Draft approval picks, in panel order, the bets that fit the cap,
open slots and free bankroll; extras are added the same way, each also checked against the overlap guard (no "add anyway";
an unreadable guard adds nothing). Ids it chose are written to the file's ledger before approving.

**Brakes.** `fa_check` trips the streak brake on N consecutive losses among full-auto bets settled after the last reset, and the
day brake when its settled P/L today is at or under minus the daily loss limit. A trip is saved with a plain-English reason. The
streak brake stays until Pete taps "Reset the pause" (old losses are not recounted); the day brake ends with the panel day. **Since 144/145 the streak brake is a confidence level, not a stop** (see "Autopilot ... confidence level" below): a losing streak steps full auto down to 50% then 25% size, and an old saved streak pause migrates to 25% with a plain card note. The daily loss limit still pauses until the next panel day.
Blockers also include Pause (watcher or app), a computer that can't trade, cap used up, open limit, no free bankroll, today's
panel cancelled or not built yet, and a failed positions read (`_held_all` raises: nothing is approved). The shared buy path
blocks again at buy time.

**Status card** (`faCard`, `watcher/spa/fullauto.js`): Settings › Money (with the switch and limits) and Results (read only). Shows
on/off/waiting, spent today of the cap, open bets, the streak brake, down today, bankroll free and what is blocking it.
`full_auto` rides on the `/app/api/settings` and results payloads (`full_auto_view`, never raises).

**Tests** (`t_fullauto.py`, Kalshi faked, every call recorded, none sent): off by default and unreadable/odd file means off, so
nothing is approved, bought or sent; refused without the gate, override needs an explicit `true` and is recorded, Pi refused;
cap respected, extras added through `panel_add` and bought once; open-bet limit; Pause (watcher flag and app callable) and
`can_trade` false block; a failed positions read blocks (stubbed and through the real `_held_all`); streak and daily-loss brakes
trip, say why, stay until reset; a stray `full_auto` setting does nothing.

#### fullauto-harden-144: harden the full-auto switch (follow-ups to #583)

Full auto stays OFF by default. Nothing here adds automatic money movement; buying stays in `panel_exec`.

- Bankroll free and the losing streak now use all real-panel history (`_fa_rows` no longer cuts at 10 days), so old losses
  can't drop out and free up bankroll or reset the streak. "Spent today" and "bets open" stay a recent (10 day) view.
- Stale tab: "Save limits" / "Reset the pause" send `on=true` without the "Turn on?" confirm. The server now ignores `on=true`
  unless the request is the explicit turn-on (`turn_on` is exactly `true`, sent only by the Turn on button). While it is
  already on, limits and reset still work. Fails closed.
- A bet swapped in for one of ours is followed through the whole swap chain (was 3 deep), with no way to loop on a cycle.

Tests: `tests/suite/t_fullauto.py` (deep chain and cycle, 30-day-old loss, stale-tab limits/reset, explicit turn-on).

#### Paper lessons for full auto (#144)

While full auto is ON, a paper or shadow record that has enough data and clearly passes its bar may move ONE small step of a
full-auto-only number, tighter or looser, at most once per record per week. Nothing here runs while full auto is off.

##### What can move (the only live numbers)

All three are skip-only filters on the bets full auto itself picks (`full_auto_pass`). They can only leave a bet out; they never
add, resize or buy anything. Buying stays in `panel_exec`.

| Number | Start (today) | Range | Step | Evidence |
|---|---|---|---|---|
| `bar:<league>`: extra points over that league's combo cut-off | 0 | 0 to +5 | 0.5 | league shadow (`league_shadow_q`), min 30 settled quotes |
| `sbev:<league>`: Smart Buy level (none .. +$0.10 expected on $5) | 0 | 0 to 4 | 1 | Smart Buy paper book (`sb_paper`), min 50 bets |
| `game_share`: most of the full-auto bankroll one game may carry | 30% | 30% down to 10% | 2.5 points | exposure paper log (`expo_pos`), min 20 dollars-settled bets |

"Looser" only walks a number back toward its start value; it never goes past today's behaviour.

##### What never moves

Daily cap, daily loss limit, bankroll, losing-streak brake, the manual panel, the live combo cut-off, Smart Buy's own dial,
sizing, every sell rule. The code does not edit `fa_check`, `fa_set` or the limit fields (overlaps #589 only by sitting beside
them in the same file).

##### How a step is judged (same style as the knob stepper)

Picked on the older 70% of past bets; the newest 30% must also gain; net dollars after fees; seeded bootstrap range above zero;
the stepper's minimum of changed and new bets. Unreadable data, a small sample, or any error means no step. A malformed saved
value approves nothing and shows as a blocker on the card.

A week later the step is re-scored on the bets since. If they lost money it is reverted automatically (and only newer bets
count afterwards); otherwise it is kept. Every step, keep and revert is logged with before/after and the evidence and shown on
the full-auto card, for example "Raised the NBA combo bar a little: on 82 past bets this would have made $6.10 more after fees." (the evidence numbers stay in the saved record).

Master switch `fa_lessons`: default ON, effective only while full auto is on. Its own tap on the card
(`full_auto_lessons`), not part of `full_auto_set`.

##### Honest caveats

- The league shadow log is hold-to-settle (no early exits) and never backfills, so expect "too few yet" for a while.
- The exposure evidence includes Pete's own manual bets, and its replay never releases finished bets.
- Smart Buy paper book backfilled rows are ignored.

##### Not wired yet (shown on the card with the reason)

Paper panel (it is the unlock gate itself), Smart Buy shadow and dial (already self-learning), knob stepper shadow (own stepper),
momentum, exit-cap, smart-sell-more, flex, combo shadow trader, signal, broad, slate, prop shadows (no bar defined or sell-side
only), books' weight.

##### Tests

`tests/suite/t_fa_lessons.py`: off when full auto is off, fail closed on bad data, bounds both ways, revert and keep, weekly
cap, master switch, identity at start values, manual panel unchanged. `t_leagueshadow.py` and `t_exposure.py` source guards are
narrowed to allow only `_fal_load` / `_fal_min_n`.

#### Autopilot: the self-improvement registry and the full-auto confidence level (#144, #145)

The paper lessons above are entry one of one registry. Steps 1 to 5 of the self-improvement plan (issue #145) follow; each file below was a PR note folded at release 145.

##### Autopilot registry (#144, step 1 of the self-improvement plan)

The paper lessons (#602) are now the first three entries of one **autopilot registry**. Later self-adjusting settings
register in the same place and get the same gate, log, Undo and freeze for free. Behaviour of the three existing settings
is unchanged: same ranges, step sizes (bar 0.5, Smart Buy level 1, game share 2.5 pts), evidence (older 70% picks, newest
30% must agree, net dollars after fees, bootstrap low end above zero, the record's minimum sample) and one step per record
per week. No new money movement; loosening still only walks back toward the start value.

**New**

- **One shared gate** `ap_gate`: the #602 evidence check, now the single function every registered setting uses.
- **Master switch**: the Lessons switch is now labelled **Autopilot**. The stored key is still `fa_lessons`, so Pete's current
  setting carries over untouched.
- **Card log**: plain-English lines (what, from -> to, why, dollars behind it). An unreadable record logs
  "no change, not enough evidence" (at most once a day per record).
- **Undo last change** (`autopilot_undo`): puts the last moved setting (a step or an automatic revert) back to its previous
  value and holds that setting for 2 weeks (the hold blocks only loosening); a loosening undo is refused while the brake is cautious, and undoing a revert never restores a looser value; only bets after the undo count toward its next step. Refuses if the value is no
  longer where autopilot left it. Works with Autopilot off.
- **Freeze** (`autopilot_freeze`): per setting (`bar:nba`) or per record (`bar`, `sbev`, `game`). A frozen setting takes no
  new automatic step; a pending step is still judged and reverted.
- **Brake hook** `ap_brake_cautious(st)`: while it is True nothing loosens anywhere (a losing step is also not walked back to a
  looser value until the brake clears); tightening is still allowed. It reads the tripped brake and the soft brake's `caution.level` (> 0), failing closed on unreadable state. The soft brake plugs into this one function; the brake logic itself is not touched.
- **Outer fence** `ap_clamp`: every value is forced inside its bounds (game share also never above the bankroll) right before
  it is saved; a plan outside the bounds is dropped. Bankroll, daily cap, open bets, streak and loss limit are never written.
- **Fail closed**: any error in the look, an unreadable table, NaN, or a malformed saved value means no step.

**Not in this step**

Stake size, open-bet count, buy timing, league mix, exit knobs in the same log, and the "at most two settings at once" rule
(only three settings exist, one step each per week as before) come in later steps.

##### Full auto: the losing-streak brake becomes a confidence level (issue #144; Pete: "It should just adjust.")

A losing streak no longer stops full auto. It stays ON and steps down a level; it steps back up on wins or calm. Only the real
master switch turns it off. It can only ever be more careful than the saved limits, never looser, and it adds no money movement.

**Levels** (`FA_LADDER`, one row per level; a later adjustable setting plugs in by adding a key to every row and one `_fa_knob` reader):
- Level 0, Normal: the saved settings exactly (the ceiling; nothing goes above it).
- Level 1, Cautious 50%: bet size 50%, daily cap 50%, combos must clear their league cut-off by 0.5 more points.
- Level 2, Cautious 25% (the floor): size 25%, cap 25%, +1.0 point. Never zero, never off.
Sizes round down to the cent, never under the $2 minimum and never above the normal stake (scaled stakes go through the
existing `stakes=` argument of `panel_approve` / `panel_add`). The bar is a filter after the lessons filter, combos only (singles
and spreads/totals are not touched by the bar, only by size and cap); an error in it approves nothing.

**Moves** (`_fa_caution_eval`, pure, saved by the pass in `combo_fullauto.json` as `caution`):
- Down: normal goes cautious after the streak limit in a row (default 4); while cautious, 2 more losses in a row step down one level.
- Up: 2 winning (non-loss) full-auto bets in a row step up one level (only the 2 needed are used up), or 3 days with no loss since
  the last change step up one level. Each step is logged in the history in plain words with its reason.
- Manual reset ("Back to normal now") returns to normal immediately and resets the loss count.
- An older saved streak pause is migrated to the lowest level (25%), with a plain card note ("Brake from before this update: tap Back to normal now, or it eases back by itself"). It never buys silently at 50%.
- Settled bets are replayed in the order the money moved (settle time, else buy time), each bet counted exactly once by its id (a bounded list is saved), so a first-bought bet that settles last still counts. Settled bets are replayed oldest first, one at a time, so a batch settling between passes gives the same level as one at a time. A push (exactly $0) is neutral: not a win, not a loss, no recovery progress.

**Unchanged:** the $20 daily loss limit still pauses until the next panel day, with its "Paused itself" card line. Pause, the Pi,
rule 8, the paper gate and every cap are untouched.

**The card** shows "Normal" or "Cautious (50%)" with the reason, the effect, and recovery progress (wins so far of 2, about N calm
days left); the Lessons blurb says the confidence level may step down and back up but never above your settings.

**My picks, easy to change in `FA_LADDER` / `FA_CAUTION`:** 50% and 25%, +0.5 point per level, 2 wins to step up, 3 calm days, 2
losses to step down. Tests: `t_fullauto.py` (trip is cautious not off, scaling, recovery, floor, never above normal, calm days,
manual reset, daily loss limit, legacy pause, master switch), `t_fa_lessons.py` unchanged and passing.

##### Exit knobs in the Autopilot log (#145, step 3 of the self-improvement plan)

The weekly knob stepper (#228) already moves smart sell's exit numbers (profit floor, risk weight, loss cut, lock-in and the
other live knobs) on its own evidence. Those live steps now show in the **same Autopilot log** on the full-auto card, with the
same Undo, Freeze and master switch. **When and how much a knob moves is untouched**: same candidates, same evidence bar
(older 70% picks, newest 30% must agree, dollars after fees), one live step per group per run. No new automatic money movement.

**What you see**

- Log line per live step: `NBA Profit floor: 1.7x what you paid -> 1.8x what you paid. Why: 15 of 60 past bets would have ended
  differently, +$13.50 in all after fees.` plus how it stands on full-auto bets (below). Brake resets show too. The log shows the
  newest 6 lines of both kinds.
- **Undo last change** now takes the newest of (a setting change, a knob step). A knob undo puts the group's value back exactly
  (its own earlier value, or "none" if it had none), makes the group's next step wait for bets after the undo, and holds that knob
  in that group for 2 weeks (a hold stops only loosening steps, as for the other settings). Refused when the knob has since moved,
  when the step was made before this change (no record of what was there), or when it would loosen while the brake is cautious.
- **Freeze**: a new "Smart sell's numbers" row (key `knobs`) freezes every live exit knob; `knob:<name>` (e.g. `knob:smart_floor`)
  freezes one. A frozen knob shows status "frozen" in the stepper's rows and takes no live step.
- **Master Autopilot switch**: off (explicit) pauses the live knob steps too (status "paused"). Full auto itself being off does not:
  the knobs also serve manual smart sell.
- **Fail closed**: an unreadable or malformed Autopilot control file pauses the live knob steps; a malformed hold counts as held.

**Judged on full-auto bets**

A week after a live step the stepper judges that same step again, with the same replay (fees included), on the full-auto bets
(the ones full auto placed and anything swapped in for them) settled after the step. Needs 5+ such bets; shown in the log line as
`On 40 full-auto bets since: +$9.00 after fees.` With no (or too few, or unreadable) full-auto bets the line says
`Judged on all bets` and the all-bets evidence stands unchanged. It is display only: nothing is reverted automatically.

**Not changed / worth a look**

- The brake hook `ap_brake_cautious` deliberately does **not** gate knob steps (that would change when knobs move); it only
  refuses an Undo that would loosen.
- Held and frozen only apply to live steps; shadow ("would step") rows are as before. The hedge cap's system raise is not live and out of scope.
- Files: `nfl_combo_planner.py` (knob_tune skips + history record, `ap_knob_*` helpers, `ap_undo`, `ap_freeze`, `fal_view`),
  `watcher/spa/fullauto.js` (one sentence), `tests/suite/t_autopilot_knobs.py`.

##### Autopilot exit knobs: follow-ups to #612 (issue #145)

- **Wording made true.** The card no longer says every step is undone the next week. Only the combo-setting steps are. Smart sell's
  exit-knob steps are judged again on full-auto bets for display only; nothing undoes them, so the card says to use Undo last
  change. It also says the knobs keep stepping while full auto is off (the "Waits for full auto" tag is about the combo settings).
- **Loosening waits for the brake.** While the full-auto brake is cautious (`ap_brake_cautious`: soft level above 0, the hard
  brake, or anything unreadable = cautious) a live exit-knob step that loosens (`knob_loosens`: profit floor, lock-in, and the
  rest; the loss guards also still need your OK) is not taken, and shows as "cautious" in the group's last look. Tightening
  steps still go. A hedge-cap raise waits too (it is a loosening one; it is a test only today). Unreadable full-auto file = cautious.
- **Undo during the weekly run.** The run reads each league at the start and used to write it back whole at the end, which could
  silently put an Undone step back. Now, if a league's own values, times or undone marks changed in between (your Undo), the run
  does not write that league, drops its log lines, says so in plain words, and judges that league again the next day.
- **Stale knob step.** A newest knob step that has since moved on no longer hides Undo for an older setting change: the card and
  Undo fall back to that change. With nothing else to undo, Undo still says the knob is no longer where autopilot left it.

No money movement added; only fewer steps ever happen (loosening while cautious, and a run that lost to an Undo).

##### Autopilot moves full auto's open-bet limit (#145, step 4 of the self-improvement plan)

Full auto's "max open bets" (Pete's number, default 15) now moves by itself through the Autopilot registry, as a fourth record
(`open`, key `open_slots`). Weekly look, one bet at a time, between 8 and 20. Only while full auto and the Autopilot master
switch are on. No new automatic money movement: the daily cap, bankroll and daily loss limit never move and still bind through
`room`/`free` in `fa_check`.

**Evidence (new table `fa_slots`)**

- Each full-auto buy is logged with how many bets were open when it was bought (settled later from the panel's profit).
- When open slots were the ONLY thing stopping a bet (it fit the cap, bankroll and brakes), a "skip" row is logged (throttled,
  one per bet), with its price. `fa_slot_settle` later settles skips from Kalshi's results, held to the end, after fees.
  Rows are kept 90 days. All of this swallows errors and never blocks a buy.
- A limit v "passes" a bet when it was bought or skipped with fewer than v bets open. Judged like the other records: older 70%
  picks, newest 30% must agree, net dollars after fees, bootstrap low end above zero, minimum sample (25 rows).

**Tighten fast, loosen slow**

- (#189) Evidence pacing, no calendar: a setting steps again after `ap_pace_n(rec)` NEW settled bets since its own last step (20; open 25; budget share, bet size, cap use 40) plus the shared gate on that fresh window; the card says "waiting for N more settled bets". `AP_DAY_MAX` (6) caps steps per rolling 24h across settings (loosening only; `stepslog`). See docs/changes/189-evidence-pacing.md. Money review: pace gates loosening only; a loosening is judged "kept" only after its own pace of fresh bets (early put-back for 3+ losing changed bets stays; a brake after a risky loosening reverts it at once); one loosening at a time, one per plan, at most `AP_LOOSE_DAY_MAX` (2) per rolling 24h; a missing `since` or `pace` snapshot fails closed for a loosening; a lost loosening waits 2x the pace (`_ap_pace_need`).
- No loosening while the soft brake is cautious, or the setting is held (Undo hold, 14 days) or frozen, or the 24h valve is full or unreadable.
- Fail closed: unreadable data, a malformed or out-of-range saved value means no step, and the limit falls back to Pete's number.

**What you see**

Log lines on the full-auto card with Undo, Freeze (`open_slots`) and the master switch, e.g. "Open-bet limit: 15 -> 14. Why: the
15th open one lost on 4 of 9 bets." The "Bets open" line reads "0 of 14 allowed (you set 15; Autopilot moved it)".

**Not changed / worth a look**

- Pete's saved number is the ceiling: learning goes below it (floor 8) and back up to it, never above. Saving a different "Open bets" number clears what was learned; saving only the cap keeps it.
- Skipped bets in one pass are replayed in order: each adds one to the open count and uses up room and bankroll, so only bets that would really have fit are counted.
- Replay biases: skipped bets are held to the end (no early sale), paper `pl` has no fee, and taking one more bet may have
  changed which later bets were available.
- The skip logging sits in `_full_auto_pass` (the money path) but only records after the decision, inside try/except.
- Data starts empty: no step until evidence accumulates.
- Files: `nfl_combo_planner.py`, `watcher/spa/fullauto.js`, `tests/suite/t_autopilot_open.py`, `tests/suite/t_autopilot.py`.

##### Autopilot bar borrow for thin leagues (#145, step 5 of the self-improvement plan)

A league with too little shadow data for its own buy-bar step can now **borrow the other leagues' record** to step its combo
bar. It rides the autopilot registry (#607) unchanged: the same shared gate (`ap_gate`), card log, Undo, freeze and brake hook.

**Rules**

- **Who borrows**: a league whose own record is below the bar record's minimum sample (`LGSH["k_roi"]`). Its evidence is the
  pooled rows of every other league, judged by the same gate: the older 70% picks the step, the newest 30% must agree, net
  dollars after fees, bootstrap low end above zero. Negative or thin group evidence means no step.
- **Capped, two-way, never stuck**: same 0.5 point steps. A borrowed bar tightens only up to +1.5 in all (tighten-fast), skipping
  more bets, never buying more. It eases back one step toward the start when the group's evidence supports looser (same gate), or
  after four weeks with too little own data to confirm it. Easing back is blocked by the brake, a hold or a freeze, like any
  loosening. A bad step is also reverted by the weekly re-score (a loss, or too few bets in two weeks). With its own data the
  league moves by its own record.
- **Scoped hold**: a borrowed step still being judged holds only its own league; other leagues' steps are not blocked.
- **Exploration floor**: shadow rows keep being logged against the live cut-off (not the borrowed bar), so a thin league keeps
  collecting the data it needs. The +5 ceiling and one step a record per week still apply.
- **Brake priority**: no loosening while cautious (a lost borrowed step is not reverted to looser until the brake clears);
  tightening is still allowed. Freeze (per league or the whole `bar` record), Undo (restores the value, holds it 2 weeks) and
  the master Autopilot switch all apply.
- **Fail closed**: unreadable data, NaN or any error means no step.
- Card log wording says the step used the other leagues' record. No new automatic money movement.

Tests: `tests/suite/t_autopilot_borrow.py`.

##### Full auto: three brake fixes from the release 145 review

- A daily-loss pause from an earlier day no longer counts as cautious. Before, one day at the loss limit left the saved pause
  in place, so Autopilot's settings, exit knobs, hedge raises and Undo-of-tightening never loosened again. Only a pause from
  today (or one whose day cannot be read, or a streak pause) still holds things. The daily loss limit still stops buying that
  day exactly as before, and a caution level above 0 still holds.
- "Back to normal now" tapped while a pass is running is no longer overwritten: the pass saves its caution step only if the
  saved caution and reset time are still what it read.
- The cautious bar now ADDS to the league's learned bar instead of replacing it, so a learned +1.0 plus cautious level 1 needs
  +1.5. It can only tighten.

##### Autopilot: league and bet-type budget shares (issue #145, step 6)

Full auto now learns, league by league (NBA, NHL, ...) and for combo vs single bets, the MAX share of the day's spending cap
each may use. New record `share` in the autopilot registry (`AP_REG`, `FAL["share"]` = 5%..100%, 5-pt step, start 100%, key
`share:<league>` / `share:@combo` / `share:@single`). It only ever SPLITS the existing daily cap: it skips bets, never adds
spending, and Pete's limits ($300 bankroll, $30 daily cap, $20 loss limit, Pause) never move.

- **Evidence** (`_share_load`): the paper practice panel (never filtered by shares, so no feedback loop), replayed per day
  under the old and the new share (`_share_passes`: a day's first bet always passes, the running stake total stays within the
  share of the LIVE daily cap; each practice day is first fitted into that same cap, so the replay judges the rule the buy pass enforces, not the panel's bigger day). Net dollars after fees plus closing-line value per league. The shared gate (`ap_gate`: 70/30
  out-of-sample, bootstrap low end above zero, `FAL_SHARE["min_n"]` = 40 practice bets for the key; the gate's own minimum of changed bets in each split comes on top) decides. Step sizes (`_share_step`): loosening is exactly one 5-pt step; tightening is the first 5-pt value (at most 3 steps, 15 pts, in a week) that changes which bets pass; never below the 5% floor.
- **Tighten fast, loosen slow:** loosening needs twice the sample (`loose_mult` 2; the 14-day `loose_wait` went in #189, replaced by
  `ap_pace_n` new settled bets since its last step), and non-negative readable closing-line value on the blocked bets (`_share_clv_ok`; unreadable = no loosen).
  No loosening or shift-up while `caution.level` > 0 (fail closed, also on an unreadable level). One step per setting per
  week; a `share` step and a `bar` step never happen in the same week (`AP_EXCL`, plain note on the card).
- **Floor:** every league keeps 5%, and its first bet of the day always passes, so it keeps producing evidence. Evidence comes
  from the paper panel, not the held real bets, so a league at the floor can still step back up.
- **Buy pass** (`FaShareGuard`, wired into `_full_auto_pass` before the open-slot skip logic): skip-only, reads today's
  full-auto spend; unreadable shares or bets approve nothing. Today's spend counts every bet bought today, open or already settled, including bets swapped in for ours (followed through `swap_of`, like `fa_check`), and is read strictly (unreadable = approve nothing). A share-held bet is filtered out before the open-slot skip logging so the #614 `fa_slots` evidence stays clean (tested with a no-share control).
- **Card:** logged on the Autopilot card in plain words with the dollars, with Undo, freeze (whole record or one league) and
  the master switch (`fa_lessons`), like every other autopilot setting. Data starts empty: nothing moves until there is sample.
- **Tests:** `tests/suite/t_autopilot_share.py` (gate, thin data, loosen/CLV/cautious rules, floor and feedback loop, cap-basis replay, step sizes, a real revert, #614 evidence, swap counting, cap never
  exceeded or added to, bar/share exclusion, fail-closed on unreadable data, freeze/undo, the buy pass).

##### Autopilot: bet size and share of cap used (issue #145, step 7)

Full auto now self-adjusts two more settings in small steps: how big each bet is, and how much of Pete's daily cap it uses.
Two new records in the autopilot registry (`AP_REG`, `FAL_RISKY` = `stake`, `capuse`):

- `stake` (key `stake_mult`): a multiple of today's bet size. 50% to 150%, start 100%, step 5% of the current size.
- `capuse` (key `cap_use`): the share of Pete's daily cap full auto may use. 50% to 100%, start 100%, step 5 points.

Pete's limits never move: the $300 bankroll, the $30 daily cap, the $20 daily loss limit and Pause stay his. The Pi never trades.
The cap-use dial can only go down from Pete's cap (never above 100%); a bigger bet is still clamped by what is left of the day's
cap, the free bankroll, what is left before the daily loss limit, the panel budget and the per-bet ceiling (`OWN_MAX`).

- **Tighten fast, loosen slow.** Loosening needs all of: the last 30 days net positive after fees, the soft brake quiet now
  (`caution.level == 0`) with no brake or cautious episode in the last 14 days (`_ap_quiet`, tracked in `lessons["cq"]`; unreadable
  data = not quiet, and no step of either kind is taken, with no made-up log line), and the shared gate (70/30 out of sample, bootstrap low end above zero, minimum sample). Tightening is one
  step after any brake week or net-negative evidence, and needs no bootstrap. A tighten step is never auto-reverted.
- **Scheduling (#189).** Stake and cap use never move together; neither moves while a league-share or bar step is still collecting its
  own new settled bets (`AP_EXCL`, `_ap_partner_busy`). At most `AP_DAY_MAX` (6) autopilot steps in any rolling 24 hours (`stepslog`;
  replaces the old two-a-week `AP_WEEK_MAX`), but a tightening of any setting is never held back by that cap (tighten fast), and it comes first in the plan. When loosenings compete for the free slot, the setting stepped
  longest ago wins (fair rotation, ties in registry order), so bet size and cap use cannot starve the bar or the shares.
- **Soft brake stays on top.** The live readers (`ap_stake_mult`, `ap_cap_use`) never go above 1 while the brake is cautious, and
  `_fa_sized` never lets a multiple undo the brake's own 50%/25% cut. Unreadable values fail toward 50%.
- **Evidence.** `_stake_load` / `_capuse_load` replay full-auto real settled bets (stake multiple recorded in `sizes`) and the paper
  panel; stake evidence is a linear approximation (profit scales with the multiple), divided by each bet's ACTUAL size ratio (what it really
  cost over its normal size, brake cut taken out; a clamp that shrank a bet is counted), not the multiple in force.
- **Per-game limit.** `fal_filter` checks the learned per-game limit on the stake that would really be bought (always the full
  multiple, never capped by the saved brake level, since the buy pass recomputes the level and may buy at the full size on the pass the brake recovers), and its running total adds the same figure.
- **Controls.** Undo, per-setting freeze, the master Autopilot switch and the 2-week hold work as for the other settings; changes
  appear on the Autopilot card in plain words with the dollars behind them. Data starts empty, so nothing loosens until there is evidence.
- **Loss room shrinks bet by bet (#628).** In the buy pass the room left before the daily loss limit is reduced by what this same pass has already bought (`max(0, loss_room - taken)`), so at a 150% stake a pass cannot buy several bets that together go past the loss limit. The Autopilot card copy and the loss-in-dollars wording (`money()`) were tidied in the same change; no other behaviour moved.
- **Tests:** `tests/suite/t_autopilot_stake.py` (bounds, step sizes, loosen gates, brake gating, tighten fast, same-week exclusion,
  a revert after a losing week, unreadable data = no change, switch/freeze/undo/hold, exact stakes in `_fa_sized`, cap/bankroll/loss
  limit never exceeded in the buy pass, the card). The older autopilot tests take the two new records out of their way.

##### Autopilot: Drift since start and Back to start (issue #145, plan section 5)

Many small autopilot steps can add up. The Autopilot card now has a "Drift since start" section: for every setting autopilot
has moved it shows one plain line, for example "Bet size: 100% → 90%, tighter", grouped as How much it bets (per-game limit,
open-bet limit, budget shares, bet size, share of the daily cap used), How picky it is (combo bars, Smart Buy bars and their
borrowed values) and How smart sell sells (a league's own exit-knob values). The open-bet limit is measured from Pete's own
number, which autopilot never writes. A setting at its start is not listed. Once a calendar month (Pacific) the weekly look
adds one summary line to the log (`L["drift_m"]` keys it), "Autopilot, month in review: N settings are away from where you started. ...".

**Back to start** is a button per setting and "Reset all", each behind an app sheet (never `confirm()`). `ap_reset(key)` removes
the saved value (nothing saved = the start; for the open-bet limit, Pete's own number), stamps `since`, holds the setting two
weeks (`AP_HOLD`, like Undo: a hold blocks only loosening), marks the matching last step judged and the last change undone (so
Undo and the weekly review cannot put it back), and logs it ("you put X back to its start: a → b. It stays there for 2 weeks").
Exit knobs: the group's own `lv` value is pinned to the start value on purpose (so smart_tune's looser number cannot show through), a `reset` history entry and a `knob:<group>:<name>`
hold are written, in the knob file first (like `_ap_undo_knob`).

Safety, all enforced in the engine, not the page:
- The start value is the LOOSE end for most settings, so a reset that would loosen is refused while `ap_brake_cautious` is true
  (hard brake or soft-brake level above 0), and for bet size and cap use also until `_ap_quiet` (the same rule as an automatic
  loosening). The setting stays exactly where it is, nothing is queued, and the message and card say why in words. A reset that
  tightens (a setting that had drifted looser than start, e.g. bet size 120%) is always allowed.
- Reset all skips frozen settings and names them; a tap on one frozen setting is Pete's own call and keeps the freeze. Works
  with the master switch off (same gates).
- Fail closed: `fa_state()` turns a damaged `caution` into level 0 and `_fa_update` would save defaults over an unreadable
  file, so `_ap_raw_fa()` reads the raw file first (unreadable file, or lessons/caution/brake not a record, or a malformed saved
  value = refuse, file untouched); the knob file is checked the same way (`_ap_raw_knobs`). The card then shows no buttons.
- Never writes the outer limits ($300 bankroll, daily cap, loss limit, streak, max open, Pause).
- `/app/api/act` `autopilot_reset` (`watcher/combo_watcher.py` -> `ap_reset_act`) needs `confirm: true` (exactly) and a key that
  is `all`, a known `bar:`/`sbev:`/`share:` key, `game_share`, `open_slots`, `stake_mult`, `cap_use` or `knob:<group>:<knob>`;
  anything else changes nothing. It is logged to the watcher log.

Card: `fal_view()["drift"]` = `ap_drift_view(st)`; page code `faDrift` / `faResetAsk` / `faResetDo` in `watcher/spa/fullauto.js`,
styles in `settings.css` (`.fadrift`, 44px taps).

Tests: `t_autopilot_drift.py` (exact lines, one reset, hold and log, cautious not loosening, quiet period, Reset all with frozen
settings, master off, Undo after reset, unreadable state byte-for-byte unchanged, act validation, open-bet limit, exit knobs,
monthly line). Phone screenshots: `~/dev/wt/screens/autopilot-drift/`.

##### Autopilot invariant simulator (tests only)

- New `tests/suite/t_autopilot_sim.py`: a seeded, offline simulator that runs full auto with every autopilot step active (registry,
  soft brake, knob log, buy-bar borrow, open-bet limit, league/bet-type shares, stake size/cap-use, loss-room fit) over 50-day
  runs (about 1,000 passes) of normal, winning, losing, bad-week, small-stake and empty-data worlds, with Pause days, a clock jump,
  an Undo, and frozen / master-off / full-auto-off runs. It also feeds unreadable, truncated, NaN, wrong-type and missing-key
  state files.
- After every pass it checks: daily stake under the $30 cap, no bet over 150% of normal or free bankroll, open exposure under $300,
  daily loss room, open bets under 15, learned values inside their bounds, Pete's limits untouched, no loosening while the soft
  brake is up, no more than 2 looser settings a week, Undo hold, nothing moves when frozen or master-off, no buys when off or paused,
  no crash and no buys on unreadable data.
- Registration is automatic through the `# CHECK: group=engine` first line; no `run_checks.sh` or CI shard edit is needed.
- Loosening runs (added): a boom world where every setting starts tightened, the brake has been quiet 40 days and every evidence
  table (league shadow, Smart Buy paper, per-game, open-slot, practice and real bets) holds winning results. Over 63 and 49 days the
  autopilot loosens all seven settings (bar, Smart Buy bar, per-game limit, open-bet limit, budget share, bet size, cap use); run B
  starts near the 150% / 100% ceilings, run C tightens only the two budget shares and run D only bet size and cap use, so the result never depends on who wins the weekly rotation (the exclusion pairs make those settings take turns). The shares are judged against the cap Autopilot actually allows (cap use applied), so run D starts cap use at 90%, not lower. Checked on every step: an exact notch (bet size 5% of the current size, cap use and share 5
  points, bar half a point, Smart Buy one level, per-game 2.5 points, open limit one bet), a card line with gate evidence (positive
  bootstrap low end and newest-30% gain), one step per setting per week, at most 2 loosened settings a week, the exclusion pairs, no
  loosening while the brake is cautious or within 14 days of it (bet size / cap use; the quiet-period rule, not a step pace), open limit never above Pete's number, and the live
  size multiple and cap use inside their bounds. Undo right after the first loosening must succeed, restore the previous value and
  hold it 2 weeks; 12-day frozen / master-off / full-auto-off controls that would otherwise loosen must move nothing.
- Known gap: the tightening rules for bet size and cap use are exercised only by the losing / bad-week runs; evidence tables for the
  loosening runs are synthetic (seeded directly), not produced by the production writers.
- No product code changed.

##### Autopilot card polish (#618-#621; wording and display only)

- Freeze/Unfreeze buttons name their setting for screen readers (aria-label), say "Freeze this", and are at least 44pt tall.
- Card intro shortened and put in plain words; "exit knobs" and "weekly stepper's own evidence" replaced; the "Not wired yet" list is no longer shown (data still sent).
- Log lines use one arrow (the arrow character) for undo lines.
- Autopilot save/undo/read errors show a plain message; the exception name goes to the server log only.
- No buying, selling or limit logic touched.

##### No-money follow-ups, batch 5 (display and safety only, release 148)

Changed (no pricing, buying, selling, sizing, limits or gates):

- **#651 (h):** the Autopilot "Freeze / Unfreeze this" button no longer builds a JavaScript string from `esc(x.rec)`.
  The record key sits in `data-rec` (HTML-escaped) and the handler reads `this.dataset.rec`. Same call, same 44px button.
- **#650 (e):** `_cut_guard_ts` reads `c.get("legs") or []`, so a bet with no legs returns the empty set instead of raising.
- **#652:** Games cards are real buttons for keyboards and screen readers (`role="button"`, `tabindex="0"`, Enter or Space opens the game, visible focus ring).
  A card with no win chance yet keeps its chance row's height (`visibility:hidden`, was `display:none`), so the card no longer jumps when the number arrives.
- **#652 (docs):** the polish-games-2 entry in CLAUDE.md wrongly said the bet-type chips tick on iOS. They are in `HSWX`, so they get no see-through haptic switch; corrected there.

Not done: #652 "fair-chance bars all green" (the cited `build.css:1244` no longer exists; Games bars already colour yes/no),
the #633 copy items (money sign already fixed; wording sits next to money code), #646 (needs Pete), #640/#645/#647-#649/#650 (f)(g)
(touch spending evidence or stop-loss values; money batch).

##### Wording only: cash-out help text and Smart Buy evidence bar (#431, #283)

- #431: the Settings cash-out help text (`HELP` sentence about automatic sales) and the `below_cost` knob line no longer say
  every below-cost sale "loses less than waiting". That is true for the learned loss cut only; the guarded stop-loss
  override is allowed by its game guards (`auto_sell_now`), so both sentences now say which is which. Code unchanged
  (the behaviour question stays in #383).
- #283: the Smart Buy evidence-bar knob (`sb_dial_t`) reads "how clearly more than luck" instead of "standard errors
  from zero". Display text only.
- Audit of the old no-money backlog: #246, #112 (cap message), #453, #353 (client half), #304, #283 (tint, fold, quiet test
  push) were already shipped in #535 #552 #560 #593 #598, so they were not touched again.

**Release 147: No-money wording nits from release 146 (#633 part a); display and wording only.**

Display and wording only; no buying, selling, sizing, limit, gate or data change.

- `_fal_val_text`: bet size and cap-use steps print whole percents (90%, not 90.3%); the underlying value is unchanged.
- `_fal_name`: the Mix league's budget share reads "mixed-sports budget share" (was "Mixed budget share").
- Full-auto card, cap used up: "Today's spending cap is used up: $X of $Y spent." then, when it applies, "Autopilot has cut it to N% of your usual $Z." or "Autopilot only lets it use N% of your usual $Z."
- Brake step reason: "this setting tightens one step now instead of waiting for its next step" (was "right away").
- `fullauto.js`: the Freeze button's `x.rec` is escaped in its onclick.
- `money()` already prints -$3.50 (shipped earlier); an exact test now pins it.
- #246 and #283 were already shipped (44px buttons, toast role=button, data-num on the panel numbers, split registry intro, Changed row folds "where it stands"); closed with a note.
- Tests: `tests/suite/t_fullauto.py` (exact strings).

**Release 147: #632 Loss room stops full auto at any stake size.**

- `_full_auto_pass`: after `_fa_sized`, every bet goes through new `_fa_loss_fit(stake, left)`, where `left` is the day's loss room
  (`day_loss + loss_today - spent`) minus what this pass already took. A bet that fits is unchanged, one that does not is trimmed
  to the room (to the cent), and a room under the $2 panel minimum (or empty, or not a number) leaves the bet out. So a normal-size
  $10 bet with $3 of room is bought at $3, with $0 it is not bought, and the room shrinks bet by bet inside one pass.
  Before, only grown stakes (150% size) were held to the room; `_fa_sized` never goes below the normal stake.
- Fail closed: a missing, non-numeric or non-finite `day_loss` / `loss_today` / `spent` logs and approves nothing this pass.
- `money()` (planner, ~line 578) now prints negatives as `-$3.50`, not `$-3.50` (#628 had switched a message to this helper).
- Copy: "eases off right away" now says it tightens that setting one step right away.
- Unchanged: $30 cap, $300 bankroll, Pause, the daily-loss brake.
- Tests: `t_autopilot_stake.py` section 13 (exact values for rooms $3, $0, $1.99, $11, $14, $15, $20, 150% size, unreadable data, money()).

**Release 149: #646 Loss room counts a settled loss once, with a 10% cushion (Pete's choice, 2026-11-28).**

- The daily loss room full auto sizes against was `day_loss + loss_today - spent`. `spent` is every stake bought today, settled or
  not, and a settled bet's loss is already in `loss_today`, so a settled loss was taken off twice and full auto stopped sooner than
  the $20 limit. Now `_fa_loss_room(v)` = `(day_loss x (1 - FA_LOSS_MARGIN)) + loss_today - open_stake`, where `open_stake` (new
  field from `fa_check`) is today's stakes still at risk (no result yet; includes Pete's manual open bets, the conservative reading).
- `FA_LOSS_MARGIN = 0.10`: full auto plans against $18 of a $20 limit. The room is the smaller of the cushioned and the exact
  value, so it is never larger than the exact-$20 answer, never below 0, and Pete's $20 setting itself is untouched.
- Example, limit $20, one settled $5 loss, nothing open: old room $10.00, exact $15.00, now $13.00.
- Fail closed: a missing, None, text, non-finite or negative number raises and the pass buys nothing. Trimming still rounds down
  (`_fa_loss_fit`), nothing under the $2 minimum, and the room still shrinks bet by bet within a pass.
- Unchanged: the brake itself (`loss_today <= -day_loss`), $300 bankroll, $30 cap, $20 loss limit, Pause; the Pi never trades.
- Tests: `t_autopilot_stake.py` section 13 (settled loss once, cushion, old-blocked/new-allows, right at the limit blocks, fail closed).

**Release 149: Loss room also counts Pete's settled manual losses (#646 follow-up, tighten-only).**

- Found in the release 149 review: `loss_today` carries only full auto's own bets, and #646 stopped subtracting settled stakes, so a settled
  MANUAL loss (or a settled bet with no P/L recorded) no longer reduced full auto's room. New `_fa_extra_loss(rows)`, read by `fa_check` as
  `extra_loss`: today's settled real bets that `loss_today` does not carry. A manual loss counts as the dollars lost (`panel_pl`); a manual win
  adds nothing; a settled bet with no readable P/L (either kind) counts as its whole stake. `_fa_loss_room` subtracts it from both the cushioned
  and the exact value, so the room only shrinks: never above the #646 value or exact-$20, never below 0. A present `extra_loss` that is NaN,
  infinite, text, None or negative raises (the pass buys nothing). The brake (`loss_today <= -day_loss`) is untouched. Manual Kalshi bets placed
  outside the panel are still not counted.
- Tests: `t_autopilot_stake.py` (extra loss lines).

**Release 147: Autopilot follow-ups (#633 money half, #592).**

Fixed (all fail-closed; nothing here adds spending or loosens anything):
- #592 `_sl_tune` (the legacy stop-loss mover that writes `sl_prog` / `sl_drop` into smart.json) is now tighten-only, like the
  stepper (#590): it only tries the same value or one step UP (a later "not before" point, a bigger fall), never down, and a value
  already outside its bounds is never pulled down. Before, it could step 0.50 -> 0.45 / 0.20 -> 0.15 on a good-looking replay.
- Open-slot evidence (`fa_slot_skips` and its caller) is sized by `_fa_sized` like the live buy pass: autopilot's bet-size multiple,
  the day's loss room (`_fa_loss_fit`) and the panel budget now count, each as if the bets before were bought. Unreadable numbers
  log and record nothing.
- Share evidence (`_share_load`) judges against the live cap (Pete's cap x the brake's cap cut x autopilot's cap use), not his plain
  cap. The brake level is read from the saved state; an unreadable level reads as the smallest cap (`_fa_level_saved`).
- A step that tightens because the soft brake stepped in no longer waits a week behind a bar/share/size/cap-use step
  (`_ap_brake_tighten`). A tightening from a losing month still waits, as before; loosening is unchanged.

Already fixed in #635, skipped: `money()` negatives (`-$3.50`), the "eases off right away" wording.
Left alone (not money, display only): other copy nits, `fullauto.js` onclick escape (fixed server value). The $30 per-bet bound
still comes from the daily cap room (`s <= room`), unchanged ($30 cap, $300 bankroll, $20 loss limit, Pause, Pi never trades).
Not done: an `_sl_tune` value already written below the default in an old smart.json is still served; only new moves are tighten-only.
Tests: `t_autopilot_633b.py` (exact values; fails without each fix).

**Release 147: Buy-timing data (issue #8, autopilot step 8): record only.**

What was already logged per bet (panel items in the `panel` table, real, paper and lab): kick time, `bought_at`, price at
build (`legs[].p`), price paid (`paid`/`price`, or `pays` for a combo), `clv` (game-time mid vs the build price, set when the
game starts, never for live buys), result, `pl` (held to the end, fee in) and `pl_real` (Kalshi's fills). The scoreboard
already shows ROI and CLV by four hours-before buckets, but only as a transient view. Not logged: a flat row to query,
full auto vs Pete's bet, fees, CLV against the price actually paid, a retention bound.

Added (no behavior change):
- `timing_log` table (one row per bought panel bet): hours before start, bucket (`live`, `lt1h`, `1-6h`, `6-24h`, `24h+`),
  full-auto flag, league, kind, price at build, price at buy, game-time close, CLV on build and on buy, stake, fees (ledger,
  real bets), result, pl, pl_real. Written by `timing_log_pass`, called at the very end of `panel_settle` (every 5 minutes),
  never from the buy path. It uses only data already on disk (no Kalshi or other network call). Every failure is swallowed and
  printed to the console only. Bounded: at most 200 rows written a pass, rows older than 120 days or beyond 20,000 trimmed hourly.
- `tools/timing_report.py` (read-only, `--db FILE` or `--prod`): net dollars after fees, ROI, CLV and sample size by bucket
  and by league, real and paper apart, groups under 20 settled bets flagged TOO FEW. Falls back to the saved panel bets when
  `timing_log` is empty, so it also covers history from before this change (full-auto flag and fees unknown there).
- Skipped ideas are not duplicated: the gate's skips are already scored with price, kick and result in `exit_shadow`.
- Tests: `tests/suite/t_timing_log.py` (bucket boundaries to the second, missing data, rows, idempotence, trimming, failures never raise).

**Release 149: Buy-timing log correctness (#640, part of #649); record only.**

- `timing_log_pass` refreshes a row when its pl, fees or stake changes (not only result, close, pl_real, clv); a ticker bought twice
  has its ledger fees split by stake instead of counted on both rows; a buy after the kickoff counts as live even without the live
  flag (so it gets no close and no CLV). Nothing here prices, buys, sells or sizes.
- Checked and not changed: #299, #300 (money-path wording or design for Pete), #301, #302, #309 (relabelling a knob's borrow mode
  could loosen it), #316 items 1-2 (already fixed), 3-5, #645 slot pre-filter (already sizes by room), #645/#648 (own learned
  records may legitimately sit below the defaults; needs Pete), #647 and the odds.lock part of #649.
- Tests: `t_timing_log.py`.

**Release 150: Release 148 review follow-ups: delight nits and autopilot reset hardening (issues #664, #665).**

Display only (#664): drift lines read "Name: from X to Y, tighter" instead of an arrow (VoiceOver says "from ... to ...");
the games card has `aria-label="<team> vs <opponent>, open game"`; a finished game's empty `.gl.none` line is `display:none`
(`.gc.done .gl.none`); `settings.css` `.fadw` uses `--mute` (`--muted` is not defined in the web app); the Back to start
sheet shows "It is frozen..." only when `one.frozen && one.reset_ok`, and its refusal text uses `--no` (`--red` is undefined).
Test: `t_delight_nits_664.py`; the drift lines are asserted exactly in `t_autopilot_drift.py`. Not changed: the card heading
stays "Drift since start" (the issue's wording note had no concrete replacement).

Tighten-only (#665): (1) `_ap_reset_knobs` `note()` re-reads the saved full-auto file with `_ap_raw_fa()` first and writes
nothing when it is unreadable (the pinned exit numbers stay; the message says the hold and log line were not saved).
(2) A reset that would LOOSEN an exit number is also refused while smart sell's own per-league knob brake is on in any league
(`_ap_knob_braked`, the same any-league test the live sellers use; an unreadable knob state counts as braked), on the card
(`ap_drift_view`), in `ap_reset`, and again inside the knob-file write in case the brake started after the look. A reset
that tightens is unaffected. (3) `ap_reset` and `ap_drift_view` judge the full-auto brake on both the repaired copy and the
saved file (`ap_brake_cautious(raw)`); today a damaged caution record is already refused by `_ap_raw_fa`, so this is
defence in depth. Skipped: `_event_day_ok` UTC-10h window (Asia/Australia games skipped) because widening it would loosen
a fail-closed guard; it stays as is, watch the skip counts.
Tests: `t_autopilot_drift.py` (#665 block).
