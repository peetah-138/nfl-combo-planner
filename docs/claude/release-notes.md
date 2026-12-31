# Release notes (folded from docs/changes)

_Moved verbatim from `CLAUDE.md` (the product section). Per-release "Added in release" sections folded from docs/changes, newest folds at the top of this file. Includes the shared pool (pool-sharing) client and analysis, recorders and kill switches. Index: `CLAUDE.md`._

### Added in release 2026.12.31.215 (folded from docs/changes)

In plain English: every buy and sell button now needs a press and hold; a few money-safety fixes; new read-only reports; small screen additions. No new kill switch and no new automatic money movement.

**An order Kalshi says is still in progress counts as unknown (#1365)**

Kalshi can answer `409 order_in_progress` when the same order is still being worked on. The app now marks that "check" and never
sends it again, like a timeout. Before, it read it as "nothing was placed" and a fresh tap could try again.

**Post-release-214 hardening: one account read per pass, standing-order status fixes (issue #1413)**

**Section:** Standing orders (maker) and the panel's overlap guard

All changes are stricter or equal: no new buys, no sizing change, no new switch.

- **One read per pass.** `killer_overlap` takes the pass's `memo` dict and now keeps the pass's one read of Kalshi's positions and combo record in it (`_pass_read`, `POS_MEMO_SECS` = 45), not only a failed read. `maker_pass` and `panel_exec` therefore read each once while the reads succeed, instead of once per resting order or per bet, so a single 429 or the 60 s `POS_COOL` cooldown no longer cancels every resting real order that then reposts. The memo is created inside each pass (never shared across passes) and `pass_reads_forget` drops it after the pass places an order (a standing order posted, or a panel bet claimed before `_buy_panel_bet`), so the next check reads again. An unreadable read still fails closed exactly as before (orders cancelled / bets wait).
- **`maker_pass` status branch** (`_maker_sync`): an `executed` order with a zero or missing count is recorded as filled in full (its size) with the fill alert, not as cancelled.
- **`maker_cancel`**: a DELETE that answers 404 with an unreadable status read stays `posted` and is retried; only the status read's own structured not-found (`KalshiRefused`, status 404, code `not_found` / `order_not_found`) counts as gone. Bare 404s and loose text never do.
- **Sweep**: a `posted` real order whose kick has passed is status-read (and cancelled if still resting) even when its ticker is no longer on screen, so a row whose cancel failed is not counted forever.
- **`panel_add`**: the saved Add anyway (`over_ok`) widening only covers games of the items added in that call.
- **Wording**: `BALANCE_UNREAD_MSG` no longer claims it retries on its own (nothing retries an Approve); it says to pull to refresh and tap Approve again. Text only.

Tests: `t_maker_resting_overlap.py` (scenarios and mutants for each standing-order change; the `or True` assert is gone) and `t_panel_overlap.py` (reads per pass, re-read after a buy, widening; mutants).

**A long shot with an unclear buy still says "Check Kalshi" after a reload (#353)**

The Mac now sends the unknown-outcome state with the long-shot cards, so a reload no longer offers "Get price" again on a buy
that may have gone through. The buy was already refused by the Mac; only the screen was wrong.

**Spread and total bets show the sportsbook line (#482)**

Each spread or total under Best bets now says what the sportsbook has ("Sportsbook total: 172.5"), so you can check the
Kalshi strike against it at a glance. Display only.

**Panel cards open their game page (#64)**

On a single-game daily panel card, tapping the game line ("Aces at Bees ›") opens that game's page.

**CLV scorecard: league by bet type by timing**

`tools/clv_scorecard.py` (read only) now also lists, pregame only, every league x bet type and league x bet type x hours-before-start
group with 30+ closing prices, worst closing-line value first, and counts the thinner ones. Nothing the app buys changes.

**CLV scorecard by date** (`tools/clv_scorecard.py`, read only): `--since` and `--until` (both inclusive, `YYYY-MM-DD`) limit the report to the bets of those days, to compare before and after a rule change (release 211 went out 2026-12-18, so `--since 2026-12-19`). Nothing in the app changes.

**Combo price audit** (`tools/combo_price_audit.py`, read only): for finished combos, the all-in price over what Kalshi's own prices gave the picks (the parlay's markup and fees; not a sportsbook comparison), the return that implies and the return made (from the ledger), by leg count, with `--since` / `--until`. Counts, cents and percentages only. Nothing in the app reads it. The 2026-12 combo-edge audit's "book-fair chance" (`p_first`) was Kalshi's price too, not the sharp books'.

**Fee report: which sports series charge something other than the standard fee**

`python3 tools/fee_mult_report.py` (read only, no key). Research note: `docs/research/pro-bettors-round-2.md`.

**Hold to buy and sell**

Every button that places an order now needs a press and hold (about 0.7 s) while it fills: buy a combo, buy a straight bet, an idea
or a long shot, approve or add to the daily panel, cash out, hedge, sell a single bet, and move money between pots (Pete's choice,
2026-12-29). A plain tap says "Press and hold". Letting go, sliding away, a new price, or the button being redrawn or disabled
drops the hold and sends nothing. The old "Tap again" second step is replaced by the hold. A keyboard or VoiceOver press asks to be
pressed twice. Settings > Appearance > "Hold to buy and sell" puts tapping back (this phone only). No request, guard, cap or Pause
check changed: the finished hold runs the same button.

**Live, single bets:** "Sell any time: the price comes straight from Kalshi." is now one line under the "Single bets & spreads" heading instead of repeating on every card. A card shows its own line once it has a price. The game page is unchanged.

**Report: how often the $2 minimum bets more than the sizing rule (#329)**

`tools/min_stake_report.py` (read only) groups bought panel bets by how far the $2 minimum rounded them above a quarter of
Kelly, with the return of each group per dollar staked. Nothing the app buys changes.

**Three small transitions** (display only, `motion11.js`/`.css`): pop-up sheets grow from the spot you tapped, the settings search makes room for a Cancel button while you type, and the share card tilts with the speed of your finger. All stop with reduced motion.

**Release review fixes: a held Enter no longer confirms a buy; part-filled standing orders stay "filled"**

Holding Enter on a Buy, Sell or Approve button auto-repeated into the second "confirm" press. Repeats now do nothing.
A part-filled standing order cancelled at game time is recorded as filled, not cancelled.

**Fix: waiting take-profit sells recorded no contract count**, so in the sale log a bet that went on to win read as "holding would have paid $0". New fills record the count; old rows are repaired from the ask price, or marked unknown. The loss-cut hold-back ignores these rows as before, so no automatic sale changes. The sale scorecard usually used Kalshi's own ledger record for these bets already.

**Sold versus held report** (`tools/sold_vs_held_report.py`, read only): from the sale log, what selling early and holding would each have returned, average per bet in cents per contract, by the reason for the sale, combos and singles apart, with a range that resamples whole days; a verdict needs 30 bets with at least 5 winners and 5 losers. Counts and cents only. Nothing in the app reads it.

**Every tap answers at once**

"Keep" on a cash-out card and "Show again" under hidden ideas now spin while the Mac answers, ignore a second tap, and say so
when the Mac can't be reached. Before, nothing showed. Nothing about what gets bought or sold changes.

### Added in release 2026.12.23.214 (folded from docs/changes)

In plain English: this release tightens the money guards around the overlap line (the limit on how much you will have riding on one game) and improves what the Live page shows.

- Money path, stricter only (all Opus-approved): the daily panel's auto-buy now respects the overlap line (#1396, issue #374). A standing buy order that is already resting is cancelled if its game reaches the overlap line, a failed cancel keeps the order counted until it is confirmed gone, and the panel's Add anyway no longer widens an earlier allowance (#1409, issue #1404).
- Display only: the Live Today strip and Yesterday card show Combos, Singles and Combined net (#1403, issue #1397).
- Measure and operations: an off-machine alert when the Air stops answering, a runbook, a review of account reads (proposal only), push logs that never carry the private topic, a rate-limited "Mac was away" push, and report tool fixes (#1408, #1410, #1165).

No new kill switch and no new automatic money movement.

#### The daily panel's auto-buy respects the overlap line (issue #374)

**Section:** Build page / daily panel (docs/claude/daily-panel-and-pots.md)

In real mode `panel_exec` asks `killer_overlap` (same switch and numbers as killer deals and standing orders) before it
claims a bet. It can only skip or wait.

- A game at the line: the bet is skipped, marked `overlap`, and stays out until the panel is stopped and rebuilt (not offered as an extra,
  not added again, a fresh price says it still wouldn't buy), even if the other bets close later.
- Pete's **Add anyway** on a panel extra is honoured: `panel_add` saves `over_ok` with that bet (what was open on the
  game when the bet is added, plus the panel bets then waiting on it), and the buy goes through unless more has landed
  since. The page's Add anyway list is per game and lasts until reload, so a tap on the Build board covers that game's
  extra too. Full auto never gets it.
- Other panel bets still only `scheduled` don't count, so of two on one game the first in line is bought first.
- Open bets or balance unreadable: the bet waits (`hold: bets`). After 10 minutes one message a day says so
  (`PANEL_UNREAD_AFTER`); if the game starts first, the skip gives that reason.

Tests: `t_panel_overlap.py`.

#### Release 213 review follow-ups (issue #1404)

**Section:** Standing orders and the overlap guard (docs/claude/daily-panel-and-pots.md); report tools.

Money path (needs Opus review): the first three bullets.

- **A resting standing order is re-checked.** `maker_pass` asks `killer_overlap` (same Settings switch and numbers as before, no new
  kill switch) for every real order still resting. A game at the overlap line, counting the game WITHOUT that order
  (`killer_exposure(exclude_maker=ticker)`), cancels it; open bets or balance unreadable cancels it too (fails closed). Only ever
  cancels: no buys, no sizing change. Switch off, watch (paper) orders and a clear game behave as before. Tests: `t_maker_resting_overlap.py`.
- **A failed cancel keeps the order counted (security review).** `maker_cancel` marks a real order cancelled only when the DELETE worked, or
  a status read confirms it is gone (canceled, executed, expired, or a STRUCTURED 404: `.status == 404`, or a relayed error ending "(404)"; text that merely contains "404" does not count). A confirmed-gone order keeps any fill it got first (status `filled`; `executed` counts as filled even with no count). Otherwise it stays `posted` (still counted by `maker_open`,
  `killer_exposure` and the committed total) and the cancel is retried next pass, so nothing replaces it. Applies to every cancel reason.
  Test: `failed_delete_stays_posted`, `gone_confirmed_clears` + mutant.
- **`maker_pass` stops for the pass on an unreadable overlap read** (`break`, no per-candidate asking); the resting-order check and the
  posting check share one `ov_memo`. The log lines name the game.
- **Panel Add anyway (review of #1396).** (A) the loop that adds waiting panel bets to an `over_ok` list only touches games covered by
  THIS call's tap, so a later add without a tap never widens an earlier allowance. (B) the saved baseline is clamped to the page's
  tap-time figures (`KEY~n~risk`) when it sent them. Tests: `t_panel_overlap_widen.py`.
- `tools/combo_suspect_report.py`: the standard error counts each distinct combo once (repeated quotes are not independent).
- `tools/clv_scorecard.py`, `tools/exit_cap_report.py`: read-only DB URI via `pathlib.Path.as_uri()` + `?mode=ro`.
- Wording: fresh-sale spring skip says "under what was paid"; the #1396 panel skip line names the game.

Already done by #1396 (not repeated): the per-pass `memo` in `killer_overlap`, distinct-combo counts in the report.

#### Live: yesterday and today net show combos, singles and combined

**Section:** Live page (Today strip, Yesterday card). Issue #1397. Display only.

- Today strip: its net used `day_money`, which counts combos only, so finished single-game bets (won, lost, sold early)
  were left out. A new display function `single_day_money` reads them from the ledger (the same source Results uses) and the
  Live answer gains `today_split` (Combos, Singles, Combined net). `day_money` and the `today` field are unchanged.
- Yesterday card: it already added singles into one total but did not say so. `recap()` now also returns `split`, the same
  bets as the old total, grouped by kind, so the lines add up to the headline.
- Both print three lines: Combos, Singles, Combined net. Only settled money counts; open bets stay in the "open" count and
  "still settling" wording. A panel single that is also in the ledger counts once. No order, size or gate reads any of this.
- Tests: `tests/suite/t_net_split_combos_singles.py`, and the Today strip checks in `test_today_results.py`.

#### Air reliability: off-machine alert, runbook, account-read review (issue #1165, #757, #1190, #1191)

**Section:** Operations (the Air).

- `tools/check_air_reachable.py` gains `--state FILE`, `--fails N` (default 3), `--notify-macos`, `--ntfy-env NAME`. For a scheduled run on another machine it alerts once when the Air stops answering (after N misses in a row) and once when it is back. `step()` is the pure decision. The ntfy topic is read from an environment variable only (never an argument, the state file or the repo); no new account, key or endpoint, and `/api/logs` and hub auth are untouched.
- `heartbeat_loop(tell_phone)`: on a sleep-gap line the watcher also sends one low-priority push ("Mac was away") through the existing `push()` (no web push). After the fact only; the live warning is the checker. A failing push cannot stop the loop.
- `docs/AIR_RUNBOOK.md`: disable sleep, Tailscale checks, restart steps, how to schedule the checker.
- Tests: `t_air_alert.py`.

**Account-read review (#757, #1190, #1191): proposal only, no change to account reads (needs Opus review before any).** Already in place: in-line retry with backoff and Retry-After (`read_with_retry`, #760), a shared cooldown after a surviving 429 (5 s doubling to 60 s, with jitter), single-flight and 30 s reuse for display reads (#1190), failure and read-count logging. Sizing and buying fail closed when the balance cannot be read, which is why #757 showed "balance couldn't be read". Possible follow-ups, none implemented: (1) share one account cache across the watcher's two engine copies (the #1190 follow-up; biggest cut in 429s); (2) page fills incrementally instead of re-reading all pages; (3) a longer last-good balance reuse for display only, never for sizing. Each touches the money-path read or its cache, so none is tiny and safe enough to do without review.

#### Push errors no longer log the topic; "Mac was away" push is rate-limited

**Section:** Watcher notifications and tools. No trading path.

- `push()` (and the web-push and report skips) now log only the error type. A requests error text includes the ntfy URL, which holds the private topic. The "last push" record shown in Settings keeps only the error type too.
- The heartbeat "Mac was away" phone push is sent at most once per 30 minutes (in memory; any failure is ignored). The log line is unchanged.
- `tools/check_air_reachable.py`: `notify()` now catches any exception, matching its never-raises promise. Giving both `--state` and `--watch` prints a notice on stderr that `--watch` is ignored.
- Tests: `tests/suite/t_air_alert.py` (heartbeat loop on a fake clock, 30-minute gap, raising notifier, no URL or topic in the log).

### Added in release 2026.12.22.213 (folded from docs/changes)

In plain English: one small cleanup to the money code from release 212 (#1383: tidier bookkeeping for the live entry stop, a second look at the daily cap on a fresh-priced "smart sell more" sale, and the fresh sale's "under what was paid" line now uses Kalshi's per-order rounded fee, so each of these can only skip a sale, never add one), one new money guard (#1391: a standing buy order is no longer posted for a game that is already at the overlap line, or whose open bets cannot be read; stricter only), and a set of read-only reports and test fixes that move no money (CLV scorecard, capped profit line paper report, Smart Buy simulator calibration, combo sanity cap report, hedge scan review notes, flaky test fixes). No new kill switch, and no new automatic money movement beyond the existing gates.

#### Standing buy orders skip a game at the overlap line (#1391, issue #374, MONEY PATH, stricter only)

**Section:** Standing (maker) orders and the overlap line (`killer_overlap`). `maker_pass` now calls `killer_overlap` for each standing order's game before it posts a real order (`mode == "on"`). If the game is already at the overlap line, or the open bets cannot be read (`KILLER_OVERLAP_UNREAD`), no order is posted that pass; a plain line is logged at most once every 10 minutes (`_CAP_LOGGED["maker_overlap"]`). It can only withhold an order, never add, enlarge or reprice one. Tests: `tests/suite/t_maker_overlap.py` (new), plus small updates to `t_killer_overlap.py` and `t_needsharp.py`. Test-only edits to `test_results_stale.py`, `test_team_logos_ui.py` and `test_trade_ticker.py` are the flake fixes below.

#### Post-212 cleanup (#1383, MONEY PATH, stricter only)

Small follow-ups. Nothing here changes what is bought or sold except where marked "stricter".

- **Live entry trade total-time cap (#1378).** `ltt_prune` now also drops the `LTT_ST["under"]` account of any trade that is no longer `held`
  (closed by `ltt_reconcile`, a `check` resolution or a settlement, none of which pass through `ltt_manage_held` again). Memory only, no
  state-file write, no trade decision reads it after the trade is gone. `t_ltt_spring.py` section J: the last mutant ("account kept for a
  position no longer held") now actually runs both functions and must be caught, a new test and mutant cover the prune, and the "brief dip every
  30 s" test now asserts the exact billed total (10 dips x 5 s = 50 s, no sale) instead of `got is None or got > 60`.
  Known gap, by design: one gap between two looks is billed up to `stop_step_cap_s` (30 s) so a single quiet stretch can bill up to 30 s while
  nobody was watching the bid (the cap is 60 s in total, so it takes two such gaps).
- **Smart sell more, fresh re-price (#1380).** After `fresh_single_sale` re-prices the order, a smart-sell-more sale (path A/B) now (1) logs `net`
  from the fresh bid (log only) and (2) checks `more_cap_blocks` again on the fresh offer, because the daily cap adds up the logged (fresh)
  offer. The saved-offer cap check before the read stays, so this can only ADD a block (a dearer fresh price), never loosen the cap.
  The "fresh price check" skip row now logs the fresh bid, ask and offer it saw (`fresh_single_sale` returns the fresh book's bid/ask on a
  skip; the saved ones when the book had no bid). The duplicate `_saved_bid = bid` is gone and the stale comment is fixed: the fresh offer
  can be higher or lower than the saved one; the floor and sale-bar re-checks make the result stricter only.
- **Fresh sale spring cost line (#1380, N2).** `single_sell_reason`'s spring cost test (`q_spring`) uses Kalshi's per-order rounded fee
  (`single_fee(bid, whole contracts)`); its profit floor uses the plain fee. `fresh_single_sale` now matches the spring cost test: the
  "under what was paid" line uses the per-order rounded fee (up to about 1c more fee on a small order, so it can only skip a sale that
  the plain fee would have let through a cent short of cost). The floor line is unchanged (plain fee, like `single_sell_reason`'s floor).
  Tests: `t_fresh_sell.py` (B3, B4, D5, D6 and four mutants).

#### CLV scorecard (#1384, measure only)

**Section:** Full auto and autopilot > "Release 147: Buy-timing data" (same `timing_log` data; `tools/timing_report.py` is its sibling).

`tools/clv_scorecard.py` is a read-only report (`--db FILE` opens the history file with `mode=ro`; `--prod` goes through
`tools/read_prod_logs.py`; `--json` for the numbers). It makes closing-line value the main scorecard: the market's closing
price minus the price we actually paid, in cents per contract (positive = the market moved our way after we bought). CLV needs
no result, so it fills in far faster than profit.

Checked first, not duplicated: `tools/timing_report.py` already cuts net dollars, ROI and CLV (against the BUILD price) by
hours-before bucket and league, flagged under 20 bets. `tools/model_vs_closing_line.py`, `audit_trail_report.py` and the
calibration tools do not cover entry-price CLV. So the new tool reuses timing_report's league names and read-only plumbing and
adds what was missing: CLV against the price paid (`timing_log.p_buy` and `close`), the cut by bet type (single / 2-3 legs /
4+ legs, leg count from the saved panel bets), cheap longshots (paid under 30 cents), live entry vs pregame, entry-age
buckets, and a plain-English top-5 "what loses and what does not".

Rules: output is counts, rates and cents per contract only (never dollars, balances or identity). Under 30 bets with a
readable close a group is flagged TOO FEW BETS TO TELL and never ranked; the summary calls a group "loses" or "does not lose"
only when the 95% band around its average CLV clears zero, otherwise it is "unclear" (counted, not named). Live buys have no
closing price (it came before them), so they show a count and realised cents per contract only. Real and paper are reported
apart. Nothing is written, no new table, no engine change, nothing the app calls.

Tests: `tests/suite/t_clv_scorecard.py` (synthetic history file: exact cents, rates, buckets, longshot and net cents per
contract, too-few flag, verdicts, no dollar sign, bad numbers stay None, read-only).

ROADMAP: none

#### CLV scorecard wording (#1385, measure only)

**Section:** Full auto and autopilot > "Release 147: Buy-timing data" (follow-up to `docs/changes/clv-scorecard.md`).

Fixes to `tools/clv_scorecard.py` output found when it was run on production data. Still read-only, still counts, rates and
cents per contract only, no engine change, nothing the app calls.

- Wording: a small negative average is no longer "LOSES against the closing line". A group is "clearly behind/ahead of the
  close" only when the 95% band around its average CLV clears zero and the gap is at least 1 cent; a clear gap under 1 cent is
  called tiny; inside the band it reads "slightly behind/ahead of the close, can't tell from noise". The 95% band is shown.
- Too few is now flagged separately: CLV by closes (under 30 bets with a closing price) and net c/ct by settled bets (under 30
  settled). A group with many settled bets but few closes no longer looks too-few for net.
- Coverage: each row shows "close %" (pregame bets with a close; live buys never have one). Under 80% the row is flagged
  "close coverage uneven, CLV may be biased", and ranked lines repeat the warning.
- Column heads and a footer state that CLV is over bets with a close and net c/ct is over settled bets (different subsets).
- Unknown league, bet type and timing keep their own "unknown" bucket instead of being dropped or mixed into "other".

Tests: `tests/suite/t_clv_scorecard.py` gained synthetic cases for each point.

ROADMAP: none

#### Hedge scan review notes (#1386, test and doc only)

**Section:** Hedge budget (`docs/claude/in-game-trading.md`, the hedge spend read), follow-up to `hedge-followups-1217` (#1366), whose change file was folded into the release notes.

Non-blocking notes from the money review of #1366. No engine or watcher code changes.

- Known gap, added to the list from #1366: each fail-closed scan episode makes old, already-aged-out damaged rows count one extra day (it only ever over-counts, and only matters if fail-closed scans happen daily).
- Tests added to `t_hedge_followups_1217.py`: the forced save at the "no unstamped row left in the log" branch of `_fa_hedge_scan_body` (leftover `_FA_UNSAVED` marks plus a memory file: the file is rewritten and the marks clear; a failed write keeps them), and `share_account_cooldown` leaving the watcher's engine copies holding the same `_FA_UNSAVED` set object (repeated calls keep it shared, a mark made via one copy is seen by the other).

ROADMAP: none

#### Capped profit line paper report (#1387, measure only)

`tools/exit_cap_report.py` is a read-only report over the history file (run it on a copy). It joins the existing
`exit_cap_shadow` rows (recorder shipped earlier, default off) to the `ledger` table and, for each bet, finds the first time the
capped line would have sold while today's rule held. It compares that paper sale with what the bet really returned (settled or
really sold), as money back per unit of cost, by league and by how the bet ended. Counts and ratios only; no amounts.

- No engine function changed. No recorder added: it needs only the rows `exit_cap_shadow` already writes.
- Nothing in the engine reads the new report or the shadow table for a decision; the report opens the file read-only.
- Paper sales assume a fill at the recorded bid after fees (best case). Bets still open are not scored.
- `tests/suite/t_exit_cap_report.py` covers exact counts on a fixture, an untouched file, missing file/table, and that the engine
  never selects from the shadow table.

#### Smart Buy simulator calibration (#1389, measure only)

**Section:** Fair prices and data (Smart Buy preview)

New read-only report `tools/sb_sim_calibration_report.py` (run with `--db ~/combowatch/combo_history.db`). From the price recorder's `price_path` rows
and each candidate's first `exit_shadow` check it measures, per league, how far the simulator's guesses sit from what Kalshi actually did: the
pre-game drift (`SB_PRE_VOL`), the share of the gap to our fair that closes before the start (`SB_PRE_CLOSE`), the in-play bid-ask widening
(`SB_LIVE_WIDEN`) and the score-jump size (`SB_SCORE_UNIT`). A league with too little data says COLLECTING and shows a value borrowed from all
leagues pooled; the report also lists what data is missing (for example no in-play rows with a score, or too few finished games). Output is counts,
ratios and percent only, with no dollar figures.

Measure only: the tool opens the history file read-only, adds no recorder and no request, and nothing reads its output. `nfl_combo_planner.py` is
untouched, so no constant, buy, sale or size changes. Setting new constants (and replaying combos) is the next step, after enough rows show up here.
Tests: `tests/suite/t_sb_sim_calibration_report.py` (canned paths with known answers, borrowing, read-only open, copied constants equal the
engine's, mutants).

ROADMAP: none

#### Combo sanity cap report (#1390, measure only)

**Section:** Fair prices and data

New read-only report `tools/combo_suspect_report.py` (run with `--db ~/combowatch/combo_history.db --days 60`). From the `quotes` table it
puts every combo quote into a share-of-fair band (under 90%, 90-100, 100-110, 110-120, 120-130, 130% and over) and shows, per band: quotes,
distinct combos (the same combo is asked again and again, so read a band by its distinct count), how many settled, the hit rate against our model
chance and against the chance the quote implies, the return per unit staked as a ratio, and the shortfall in standard errors. For the 120%+ bands
it prints a verdict: CAP HELD (the over-fair quotes won less often than our model said by 2+ standard errors, so holding them back was right),
CAP NOT SUPPORTED (they won as often as the model said), or COLLECTING (under 30 settled quotes on 10 distinct combos). Quotes that allowed a leg
miss are left out. This is the data check the roadmap asked for before anyone tunes `COMBO_SUSPECT` (1.30).

Measure only: the tool opens the history file read-only, adds no recorder and no request, prints counts, ratios and percent (no dollar figures), and
nothing reads its output. `nfl_combo_planner.py` is untouched, so `COMBO_SUSPECT` and every buy, sale and size stay as they are; any change to the
cap stays a later, data-gated decision that needs its own money review.
Tests: `tests/suite/t_combo_suspect_report.py` (canned quotes with known answers, the verdicts, distinct counting, leg-miss and bad rows dropped,
read-only open, copied constant equals the engine's, mutants).

ROADMAP: none (the "Combo sanity cap" item in section 2 stays open until the verdict reads CAP HELD or CAP NOT SUPPORTED with real data).

#### Test flake fixes (#1388, test only)

Test-only fixes to `tests/suite/test_results_stale.py`, `test_team_logos_ui.py` and `test_trade_ticker.py`; no product code changed.

### Added in release 2026.12.19.212 (folded from docs/changes)

In plain English: small review fixes to the per-bet audit trail (it now records the brake that was really applied, matches each sale to the right bet, and pauses when the history size guard is on) (#1376). The live entry trade's stop now also sells once the price has spent 60 seconds in total under the stop line, even if it keeps bouncing back over it (#1378). The hourly health digest keeps up to three short error labels per hour so overnight errors can be diagnosed (#1379, issue #1377). An automatic single-market sale now re-reads the live order book once and prices from it, stepping down a little after a refused try, instead of using an old saved price (#1380). Two new kill switches, `ltt_maxhold_off` and `fresh_sell_off`. Each is false by default, which means the new behaviour is ON; set one to true to turn that behaviour off and go back to the old rules. No new automatic money movement beyond the existing gates; #1378 and #1380 each passed Opus money review.

#### Post-release-211 review nits (live entry brake record, audit trail)

**Section:** In-game trading S2 (`docs/claude/in-game-trading.md`) and the audit trail. Small follow-ups to #1369 and #1372; the stop logic, retry timing and combo edge are untouched.

1. `_audit_ltt` records the brake actually applied: `k=<ltt_brake_k, 2 decimals> n=<closed trades>` (a read-only call of the same pure function the sizing uses, pooled per strategy). It recorded the old halving (closed trades // 30) before. With `ltt_spring_off` set it still records the old halving, because that is what is then applied. Record only.
2. `audit_trail_pass` no longer keys sales by ticker alone. Only a real bet (`real`, `real#...`) gets a sale (paper and lab bets never sold on Kalshi), and only a sale made on the bet's own panel day or later, and before the next later day the same ticker was bought for real (`_audit_pick_sale`, pure).
3. `audit_trail_pass` returns 0 and writes nothing while the history size guard has paused the measure-only recorders (`dbg_record_ok()`, the #1307/#1321 pattern).
4. Release-notes 211 intro: the kill-switch sentence now says plainly that each switch is false by default (new behaviour on) and true turns the new behaviour off.

Tests: `tests/suite/t_audit_trail.py` section G and mutants (brake record, paper sale, sale day window, later re-buy window, size guard)..

The old-tally brake seed (`_ltt_seed`) is deliberately NOT changed: a first draft that spread wins through the seed loosened the brake on clearly losing old tallies, so it was dropped.

#### Live entry trade: total-time cap under the stop line (`ltt_maxhold_off`)

**Section:** In-game trading S2 (`docs/claude/in-game-trading.md`), the live entry trade stop from #1369. MONEY path.

The stop sold after the bid had stood under the stop line for `stop_wait_s` (20 s). Every bounce back over the line cleared the stop memory (including `first`), so a bid that flapped across the line restarted the 20 s clock each time and could sit under it for far longer in total.

Now each held position keeps a running total of the time its readable bid has spent under the stop line (`LTT_ST["under"]`, `ltt_under_add`, sample and hold: a look that finds the bid under bills the time to the next readable look, one gap capped at `stop_step_cap_s` = 30 s). The total survives bounces. When it reaches `stop_max_s` = 60 s (3 x `stop_wait_s`) and the bid is under the line on that look, the stop sells (reason `stop (under the line for 60 s in total)`) through the same IOC ladder, skipping only the confirmation gate. An unreadable book neither bills nor erases. The total is in memory: after a restart it starts again and the old 20 s rule still applies.

Unchanged: the deep stop (30c), the IOC ladder, retry timing (6 s stop retry), the 20 s rule, the blind sale. Choppy-stop extra book reads were not touched (the ladder's fresh read is part of its safety).

New kill switch `ltt_maxhold_off` (default False = cap on; True, junk or unreadable = the old rule; the backup Pi never runs it). Registered in `SHARED_KEYS`, the engine `WATCHER_SYNCED`, the watcher `SYNCED` and `SET_KEYS`, the settings page and the CFG defaults plus the engine `switch()` row. Also off when `ltt_spring_off` is set.

Tests: `tests/suite/t_ltt_spring.py` section J (switch, accounting, flapping end to end, unreadable, restart, switch off) and mutants.

#### Health digest keeps a tiny error sample per hour (issue #1377)

**Section:** Hourly health digest (`docs/claude/release-notes.md`, #1345 entry).

The hourly `health_digest` row kept only an error COUNT, and the console tail rolls over by morning, so overnight errors could not be diagnosed. The hour row now also carries `samples`: up to 3 DISTINCT labels of the form `ExceptionType@function`, only when that hour had errors. `HD["samp"]`, `hd_sample()` (labels cut to plain identifier characters, never message text, amounts, keys, balances or identity), `HD_SAMP_MAX = 3`.

Sources: a console line that names an exception (`hd_note_error`: the matched type name plus the name of the function that logged it) and the uncaught main/thread exception hooks (`_hd_sink`: exception class name plus the innermost traceback function). The sample resets after each hour row. `tools/read_prod_logs.py --digest` prints an `error sample:` line under an hour that has one; `--json` shows it in `data`.

Record and display only: no decision path reads it (guard test), best-effort (never raises), covered by the existing `health_digest_off` kill switch (no row is written when it is on; no new switch). Nothing touches buying, selling, sizing or any limit.

Tests: `tests/suite/t_health_digest.py` section I (labels, cap, distinct, hooks, sanitising, hour reset, kill switch, record-only guard) and section F (reader line).

#### Fresh-book automatic single sale (MONEY PATH)

**Section:** Smart Sell for singles (`smart_sell_singles`, `sell_single_now`). Kill switch `fresh_sell_off` (default False = on; True, junk or an unreadable settings file = exactly the old behaviour).

**Why:** On Dec 18 an automatic single-market sale failed 5 times with "0 sold" over 11 minutes. It priced the fill-now order off the saved single-market bid (`SINGLES["mk"]`, up to `SINGLES_SELL_AGE` = 180 s old) while the real book had moved below the limit. The manual `single_sell` path already re-reads the book first; the automatic path did not.

**What changes (only the automatic single sale, right before `sell_single_now`):**
1. After every existing gate (decision, thin-market check, backoff, caps, sale bar), ONE `book_depth(ticker, max_age=0)` read (the same helper the live entry exit ladder uses; its own 10 s timeout) prices the order from the fresh bid on the side held. One read per attempt, no loop.
2. `fresh_single_sale` returns nothing to send (the pass just looks again later) when the fresh book has no bid, is wider than `LIVE_SPREAD`, or the limit's value after fees is under the sale's own floor (the threshold `single_sell_reason` returned, so take profit / smart / lock-in / cut-loss lines are never undercut), or, for a bars-spring sale, under what was paid.
3. A refused or "0 sold" try steps the NEXT limit down 1c per earlier refusal of the same sale (`SELL_FAILS[...]["n"]`), so 0, 1 or 2c in practice (the 3-failure wait resets the count; `FRESH_SELL["max_c"]` = 4c is only the outer bound), and only while the floor above still holds.
4. If the book cannot be read (or an account 429 cooldown is running: no extra read), the saved price is used exactly as before.
5. Pause, a hands-off marker and a manual sale are re-read AFTER the book read; any one of them sends nothing.

**Kept as is:** reduce-only, IOC, the `check:` outcome is never resent, the existing 3-failure backoff (`sell_backoff_note`), the daily cap, Pause. Combo sales and the live entry ladder are untouched.

**429 pressure:** at most one extra book read per actual sale attempt (not per pass), none during a cooldown, none while a sale is backed off or no sale rule fires.

**Switch** in all six places: engine `SHARED_KEYS`, `WATCHER_SYNCED`, `CFG` default and the engine's `switch()` row; watcher `SYNCED` and `SET_KEYS`; `watcher/spa/settings.js` `tgl()` row.

**Tests:** `tests/suite/t_fresh_sell.py` (end to end with Kalshi faked, plus 16 source mutants).

### Added in release 2026.12.18.211 (folded from docs/changes)

In plain English: the live entry trade now cuts its size after a run of losing stops, waits longer before it sells on a stop, and rests a market after a loss (#1369). Full auto's combo buys skip cheap longshots and combos offered at too little of fair, and no longer buy in bursts (#1370, with review nits in #1373). Every bet now leaves one record-only audit row (#1372). Two small hedge follow-ups ride along (#1363, #1366). Three new kill switches, `ltt_spring_off`, `combo_edge_off` and `audit_trail_off`. Each is false by default, which means the new behaviour is ON; set one to true to turn that behaviour off and go back to the old rules. No new automatic money movement beyond the existing gates; #1369 and #1370 each passed Opus money review.

#### Live entry trade: per-trade brake, smarter stop, cooldown, stop regret (issue #1367)

**Section:** In-game trading S2 (`docs/claude/in-game-trading.md`, live entry trade)

MONEY-GATED: reviewed by Opus before merge. Audit of 12-11..12-18: the live entry trade (E3 cells) lost 8 of 8 live trades (NHL 4, NCAAMB 4). All exited by the 15c stop,
average -34c a contract on an average cost of 66c. Stops filled 16-32c under entry (one IOC at the bid on a thin book), 3 of the 8 picks then won, and the same
tickers were re-entered after unfilled takedowns. The old brake (halve per 30 closed trades while the net is negative) never acted.

New kill switch `ltt_spring_off` (default False = new behaviour on; True, junk or unreadable = exactly the old behaviour; the backup Pi never runs it). Registered in
SHARED_KEYS, WATCHER_SYNCED, watcher SYNCED, watcher SET_KEYS, settings.js `tgl` row and DEFAULTS + the engine `switch()`.

- **Brake** (`ltt_brake_k`): every closed live trade counts at once. Over the last `brake_n` (12) closes inside `brake_s` (3 days), while their net is below zero,
  k = (losses - wins) / 3 halvings, capped at `brake_max` (3), taking the larger of the league's own and the pool of every league on the same strategy
  (`ltt_pool_tally`). Eight straight stop-outs is about 2.7 halvings. It recovers with wins and with time. It never reaches zero: the sizing-off path floors the
  share at `explore_frac` (3%), and the sized path keeps its existing `hard_min` / `slice_lo` floors. A pre-spring tally is read once as its totals
  (`_ltt_seed`, losing records only). `ltt_tally_add` keeps the `recent` list.
- **Entry tightening**: a spread cap (`entry_spread_c`, 4c) in `ltt_signal_ok` and a fresher book (`book_age`, 3 s) for entries.
- **Stop** (`ltt_stop_gate`, `ltt_exit_ladder`): the plain stop rule (bid at or under entry - 15c) still decides WHEN to look. Then a drop of 30c or more sells at once;
  otherwise `stop_need` (2) reads at least `stop_gap` (3.5 s) apart inside a `stop_spread_c` (5c) two-sided quote must agree, a wide or one-sided quote resets the
  count, and a stop that has stood `stop_wait_s` (20 s) sells whatever the quote looks like (a guard that can wait forever loosens itself). An unreadable or one-sided book never clears the stop's memory (only a readable bid above the stop line does) and confirms nothing, but the stop's clock keeps
  running: once it has stood 20 s and the book still cannot be read, the stop sells blind: it goes through the same IOC ladder as any stop, priced from the last bid read, steps down up to 4c after refused ladders, and repeats every 6 s until it fills.
  Restart note: the stop memory lives in process memory only, so after a restart a stop in progress starts a fresh 20 s clock; the fast 6 s retry itself comes from the trade's recorded `exit_why`, so it survives a restart. The sale is a short IOC ladder: one try at the middle of the gap when it is 3c or wider, then a FRESH book; if the bid has climbed back over the
  stop line the rest stays held, else the rest sells at the fresh bid (stepping down at most 4c after earlier refused ladders). A refused stop looks again after
  `stop_retry_s` (6 s) instead of 30 s. Pause is re-read between steps and an unknown outcome (`check:`) stops the ladder and is never resent.
- **No resting stop**: V2 refuses resting reduce-only orders and a resting sell would be a plain ask that can open a NO position, so every step is IOC.
- **Cooldown** (`ltt_cooldown_left`): after a stop-out the market rests `cd_base` (5 min) + `cd_per_loss` (40 min) x the share of the stake lost, times the number of
  stop-outs there that day, capped (`cd_cap` 1 h per stop, `cd_day_cap` 2 h). After an unfilled takedown it rests `unf_base` (60 s), doubling per repeat inside 30 min,
  capped at 10 min (`ltt_finish_entry` now stamps `done_at`). It only delays entries (`ltt_scan`, `ltt_floors`), never an exit.
- **Stop regret** (`ltt_regret_pass`, record only): once a stopped market settles (public `_market_results`, every 5 min, within 12 days, before `ltt_prune`) the
  trade gets `held_result` and `stop_saved_c` (cents a contract the stop saved vs holding to settlement; negative = it cost), the tally gets `stops_n`,
  `stops_won`, `stops_saved_c`, and a "live stop regret" decision row is written with no amounts. `ltt_regret_summary` reads it for audits. Nothing trades on it.
  Closed stops also record `stop_bid_c`, `stop_level_c`, `stop_spread_c`, `exit_avg_c`, `stop_post` (live posterior if readable).

Review notes: the brake can let the live share rise above the old sizing when the lifetime tally is negative but the recent 12-close / 3-day window is clean (intended recovery), and the 3% exploration floor means a small live share continues where the old code would have stopped.

Known gap, not widened here: `ltt_evidence` scores E3 on hold-to-settlement (`settle_net_c`), but live trades apply the 15c stop the shadow record never priced in,
and `live_entry_shadow` has no stop-path column. The regret record is the first data to judge that; a posterior-gated stop is a separate decision.

Tests: `t_ltt_spring.py` (registration, brake, stop gate, ladder, cooldown, regret, an end-to-end `ltt_manage_held` section, a numeric sized-path section, and mutants that run the mutated functions); the existing `t_live_entry_trade.py` and `t_ltt_sizing.py` still pass.

ROADMAP: none

Note: the 6 s retry follows the trade's recorded `exit_why`, so while it still reads "stop" a non-stop exit (horizon, retrace, state event) may also go out at +6 s instead of +30 s; that is harmless (it is one more look, never a second order while one is working).

#### Combo edge: longshot floor, after-fee bar, de-burst (issue #1368)

**Section:** Full auto and autopilot (docs/claude/full-auto-and-autopilot.md), the combo buy path.

Why: in the audit of 12-11..12-18 Full auto bought 25 of 46 pregame combos in the 04:00 PT hour (6-24h before the start, in bursts 10-15s apart), and for all 45 settled combos the fee-inclusive price (cost / pays) was above the model chance `p_first` by 1.1-2.3c. `p_first` is the sharp books' devigged chance (Monte Carlo over `s["fair"]`), NOT Kalshi's price, and `cost` includes fees, so this is a real after-fee deficit. Root cause: `combo_cutoff` accepts 95% of fair, about -5% before fees, and nothing looked at buy time. Realized ROI was -4% (2 legs) and -18% (3+ legs). Average closing-line value by window: 6-24h NHL -3.3 pts (n=14), NCAAMB -4.3 (n=12), NBA -8.1 (n=5); 1-6h was better.

Skip-only parts behind ONE kill switch `combo_edge_off` (default False; True, junk or an unreadable settings file = off = the old rules). Registered in CFG/DEFAULTS, `SHARED_KEYS`, `WATCHER_SYNCED`, both watcher lists, settings.js and the engine `switch()`. The per-league buy-window wait of the first draft is dropped (the skip record only receives CLV, never wins or losses, so it cannot judge a wait on money).
- **Longshot floor** (`ce_longshot_floor`): a combo priced under the floor (dollars paid per dollar it pays) is held, a spring between 0.15 and 0.30 moved by the decayed return of cheap settled combos; a hashed 10% share still goes through.
- **Bar** (`ce_required_pct`, `ce_allowance`, `ce_cal_factor`): the share of fair a combo must be offered at is `(1 - allowance) * (1 + fee on the price) / calibration`, never more than 1.12 (`pct_cap`), well inside the 1.30 COMBO_SUSPECT ceiling, so thin or prior-only evidence is a spring and never a wall. A hashed 20% share of bar-held combos is still bought (`ce_through`, sha256 of the combo-edge-v1 salt, kind and `cell_bet_key`, like cell_through) so the evidence keeps growing.
- **Evidence**: real settled auto combos from the timing log plus settled rank_shadow combo candidates (held or not, so held kinds can recover). Calibration counts only candidates at or above the floor, one row per candidate per day, weighted by 1 / candidates of that game, clamped to 0.5-1.10, half-life 21 days. The read is `rs_cal_rows`, the one named exception to the rank_shadow read ban (t_rank_shadow F whitelists it, and checks only `ce_read` calls it).
- **De-burst** (`combo_deburst`, `combo_deburst_commit`): at most 3 pregame combos per pass and 90 seconds between approving passes. The rest stay on the panel, unwritten, and are seen again on fresh prices.

Never touches: Pete's limits, Pause, the daily cap, the manual panel, full-slate and double-down combos, in-game buys, any sale. Skip-only: never adds, resizes or loosens. Held combos are written as record-only `skip_note` rows under their own source `combo_edge` (not the autopilot filter's). The skip record only learns CLV, so nothing here claims it measures profit.

Also: `CLV_VETO["min_days"]` and `FAL_TIMING["min_days"]` go from 42 to 28 days so the existing bucket-wide timing skip and CLV veto can act on the data we have.

Known limits: the bar is checked at pass time only; it relies on the maker-ratio-estimated `pct` and the standard fee formula; the evidence is cached 5 minutes.

Tests: `t_combo_edge.py` (switch in all six places, allowance, filter with the cap and exploration shares, evidence reader, calibration, de-burst, wiring, mutants that must pass on real code and fail on the mutant).

ROADMAP: none

#### Combo edge review nits (follow-up to #1370 and the 210 pool panel reviews)

**Section:** Full auto and autopilot (docs/claude/full-auto-and-autopilot.md), the combo edge evidence reader.

- **One money-path tweak:** `rs_cal_rows` now counts a game's candidates AFTER the longshot-floor filter when it weights each row (1 / candidates of that game). Before, a game's cheap longshots under the floor still diluted the weight of its kept candidates. The bar still never asks for more than 1.12 of fair (`pct_cap`); the tests that prove it are unchanged and pass.
- Tests (`t_combo_edge.py`): `ce_read` calibration ignores sub-floor and repeated candidates and down-weights a game's crowd (mutants M34, M35, M37); with no evidence the allowance is `a_prior` (I18b).
- Docs: `docs/claude/hedge-and-measurement.md` and the `rank_shadow` setting comment now say `rs_cal_rows` feeds the combo edge, and that turning `rank_shadow` off lets calibration and the allowance decay to their priors.
- Tiny: `PP_REMOTE_REPO` is ASCII-only (`re.ASCII`); the pool panel uses `...` everywhere (one `…` removed); Settings says "this Mac".
- Known, not changed: the allowance's shadow rows pass `(ts, w, net * w)` but `ce_allowance` divides the weight back out, so the game weight has no effect on the allowance (only on calibration). Changing that is a money decision, left for a design pass.

ROADMAP: none

#### Per-bet audit trail (record only)

Issue: #1371.

##### What it is

Every bet the app makes now gets one row in a new history table, `audit_trail`, so a later look can answer "why did we make this bet, what did the books and Kalshi think at the time, which checks did it pass, and how did it end" by kind of bet and by exploration share. A small read-only report, `tools/audit_trail_report.py`, prints counts, win rates and cents per contract by kind and by exploration versus normal.

Nothing decides from it. No buy, sale, size, gate or learner reads the table, and `tests/suite/t_audit_trail.py` scans the engine to keep it that way.

##### What a row holds

- Kind: combo, single, full slate, double down, live entry (from the panel mode and the bet's own marks), the league, the number of legs, the origin and the engine's reason text.
- Price paid in cents per contract, and the order book at the buy (best bid, best ask, gap) from the cached book, kept only when it was read within five minutes of the buy; the column `book_lag` says how far. A combo keeps the widest leg gap and the product of the legs' mid prices.
- Three chances side by side: our model's, the books' devigged consensus (the legs' `fair_book`, now kept on each leg of a candidate) and Kalshi's (the legs' prices and mids). A leg the books do not list leaves the consensus empty.
- Which checks it passed: combo edge (`pass`, `through-bar`, `through-longshot`, `held-*` for a bet the check would have left out, `exempt`, `off`), the skipped-cell check, the closing-price veto (read from its cache, never recomputed) and, for live entries, the brake state (halvings and closed trades). `explore` is 1 when the bet is in the small share that a skipping check lets through so evidence keeps coming.
- The exit: `settle` (held to the end), `sold`, `stop` (a loss cut), `hedged` or `open`, with the exit price, what holding would have paid and, for sales, the regret (held minus sold, in cents per contract). Net is before fees.

The checks are re-judged with the same pure functions when a bet is first seen (a few minutes after the buy), not stored from the buy path, so the buy path is untouched. The chooser's own exploration source is about sales, not buys, and is not part of `explore`.

##### Safety

- Kill switch `audit_trail_off`, default False = on. True, junk or an unreadable settings file = off (nothing is written and no table is created). Registered in all six places: `SHARED_KEYS`, the engine's `WATCHER_SYNCED`, the watcher's `SYNCED` and `SET_KEYS`, the settings page toggle, and the settings defaults (`CFG` and the engine's `switch()` rows).
- Written by the watcher after the panel pass and outside the odds lock, wrapped in its own try. Every failure is swallowed; it makes no network request and never blocks.
- Bounded: at most 150 new rows a pass, rows older than 180 days or beyond 20,000 are trimmed hourly.
- No dollar balance, stake, key or identity is stored; prices are cents per contract.

##### Files

`nfl_combo_planner.py` (recorder block "audit trail", the `fair_book` leg key and the six switch places), `watcher/combo_watcher.py`, `watcher/spa/settings.js`, `tools/audit_trail_report.py`, `tests/suite/t_audit_trail.py`, `tests/suite/t_audit_trail_report.py`.

#### Post-189 hedge follow-ups: unreadable stamp ages out, unknown-fill hedge leaves an evidence row

**Section:** Hedge budget (`docs/claude/in-game-trading.md`, "The reserve" and the hedge spend read) and the per-game chooser's evidence rows (`docs/claude/hedge-and-measurement.md`).

Two small tightenings from the ROADMAP's "Post-189 hedge-budget follow-ups" and "Hedge follow-ups". Nothing new buys, sells or hedges; no limit, cap, switch or gate changes.

1. **A hedge row with an unreadable `at` stamp counts once, then stops.** `_fa_hedge_scan` counted such a row (missing, text, NaN, huge, bool) as today's on every day, so it never aged out. Now it counts on the FIRST panel day the scan sees it and never on a later day. The first-seen day is kept in `SELL_LOG + ".unstamped"` (a small JSON map, row text hash plus its order among identical rows, to the day; written atomically; entries older than 60 days that are no longer in the log are dropped), through `_fa_unstamped_load` and `_fa_unstamped_save`. Interpretation: the roadmap says "counted once and then stop"; the row cannot be dated, so "once" is the first day we see it (rows are appended when written, so the first scan is normally the same day). Fail closed is kept: it still counts today; a missing, unreadable or damaged memory file counts it as first seen today (and the file is rewritten); a memory file that cannot be written still counts it today and the answer is not cached, so it is retried. A line that is not JSON at all still follows the old rule (no room unless provably from an earlier day). A non-hedge row with a bad stamp is still just skipped. The only loosening is that a damaged-stamp row stops counting after its first day, as asked.
2. **A chooser hedge of unknown fill leaves one evidence row, marked unknown.** `chooser_did_note` ignored `hedge check`, so a hedge whose fill count was unknown left no row in `chooser_shadow`. Now a `hedge check` with `why` = "chooser hedge" (both the no-count and the error-after-send paths) writes one forced row through `_chooser_hedge_unknown_note`: `kind` "hedge_unknown", `would_do` HEDGE, `rules_did` HOLD, `acted` 0, no win chance, no price value. Interpretation: an acted row would be scored as if the hedge filled and could move the HEDGE gate on a guess, so the row is deliberately NOT a "combo" row: every gate and posterior (`chooser_live_gate`, `chooser_grad_posts`, `chooser_grad_refresh`) reads `kind='combo'` only, and the acted/trial-budget counts read `acted=1`, so it feeds none of them. `tools/chooser_report.py` reads every shadow row, so it now filters `hedge_unknown` out before it counts the chooser's HEDGE action and the disagreement counts (an older report would have counted it as a HEDGE the rules did not follow). The hedge's cost still counts toward the cap through its own `hedge check` log row, unchanged. The old auto-hedge's `hedge check` is not touched.

Review fixes (tighten only; each can only make a row count MORE): the first-seen memory value is now `DAY@WALLCLOCK#COUNT`; a row ages out only when the value parses, the day is no later than today and within 60 days back, and the wall clock agrees it was written before today; a missing, empty, "0", future, too-old or malformed value means first seen today. Identical damaged lines share one key (the text hash, no position): if more copies are in the log than were recorded, all of them count today; keys no longer in the log are forgotten at once. Residual: a trim and an identical append inside one scan gap can inherit the older day (the copy count then matches). When the memory file cannot be written the answer is cached for about 60 seconds only. A lowered copy count that could not be saved is remembered in memory (`_FA_UNSAVED`): those keys count as first seen today until a save succeeds, so a stale higher count in the file cannot hide a new identical line. This covers a key whose copies dropped to zero (it left the log), and a scan that ended early (fail closed) before it could record anything (mark `*`: every key counts today until a save succeeds). The set is shared by the watcher's two engine copies (`share_account_cooldown`), but it lives in memory only: a restart clears it (known gap; the answer then relies on the file, as before).

Known gaps (each only ever counts MORE, never less): (1) the residual above needs a manual log edit or restore, or another writer, to lower the copy count and re-add an identical line inside one scan gap (the app's own trimming never lowers hedge lines); restoring only the `.unstamped` backup has the same effect. (2) A wall clock that runs behind stamps the earlier day; that is no worse than a stamped row, which is also placed by the same clock.

Tests: `t_hedge_followups_1217.py`; `t_hedge_hardening.py` and the chooser tests still pass unchanged.

ROADMAP: removes "a hedge row with an unreadable stamp counts as today's every day (never ages out)" and "a hedge whose fill count is unknown still leaves no evidence row"

### Added in release 2026.12.16.210 (folded from docs/changes)

#### Hand-placed combos are exempt from Full auto's hedge room (follow-up to #1146)

**Section:** Selling / hedge budget (old auto-hedge `auto_hedge`, Full auto's daily room). Money path: it only STOPS a cap from blocking a hedge, never buys anything new.

PR #1146 made the old auto-hedge fit Full auto's whole daily `room` while Full auto is ON, and noted the side effect: hedges on Pete's own hand-placed combos were
limited too. Now `old_hedge_room_ok(cost, fresh=None, ticker=None)` skips the room check for a combo that is PROVABLY hand-placed (`_hedge_hand_placed`): it has a
real panel bet, Full auto's ledger (`bets`) is readable and not empty, and no Full auto bet or swapped-in bet (`_ap_fa_tickers`) shares its market. Both checks in
`auto_sell_now` (board price and fresh order-book price) pass the combo's ticker.

**Fails closed.** No ticker, an unknown ticker, a market bought both ways, a swap of a Full auto bet, an empty, missing or damaged ledger, or any unreadable read all
mean the room still applies, exactly as in #1146. Full auto OFF is unchanged.

**Not changed.** The hedge cap (`hedge_cap_now`, still checked first), the hedge guards, the hedge spend count (a hand-placed hedge still counts in Full auto's
spent-today and so still uses up room for Full auto's own bets), Pete's outer limits, Pause and the daily cap. No new automatic buying, so no kill switch.

**Tests.** `t_hedge_hand_placed.py` (engine group): 13 cases plus 7 mutants (each guard removed, the matching case must fail). `t_hedge_hardening.py` is unchanged and passes.

#### combo_post: settle before the table exists (release 209 startup log burst)

After the 209 restart the console showed 12 identical `history: OperationalError: no such table: combo_post` lines in one second.
Cause: `cps_settle` (the shadow's outcome labeler, called from `live_view` for each already-finished combo) queued
`update combo_post ...` on the background writer, but only `cps_write` ever queued the create-table statements, and only when
the first live combo row was written. On the first run after the release (and on a fresh install / friend first run) the settle
calls for 12 old finished combos ran before any row, so each update hit a missing table. `store_x` swallows errors by design.

Impact: log noise only. The recorder is measure-only; no trade, sell, or money path touches it, and no trading data was lost
(only the outcome label for combos that had no shadow rows yet, which have nothing to label). Self-healed once the first row wrote.

Fix: new `cps_ensure()` queues the create-if-missing statements once per open history file; `cps_write` and `cps_settle` both call it,
so the create always precedes any statement that names `combo_post` in the writer queue. Test: `t_combo_post_shadow.py` section H.

#### Log noise and review nits (cell skip line, 208 shadow read, known_hosts read path, pool-settings lock, combo shadow cache)

**Section:** Full auto console, shared pool (Settings card, Pool setup), measure-only shadows. No buy, sell, sizing or limit change.

- **`cell skip` console line.** `full auto cell skip: left out N bets from a losing cell` printed on every Full auto pass (about every 2 minutes) with the
  same count. `cell_log_due(n, now)` now prints it when the count changes, else at most once per `CELL_LOG["every"]` (30 minutes); a pass that leaves nothing
  out resets it so the next skip prints at once. Log text only: `cell_skip_filter` and what is left out are untouched.
- **208 extreme-price shadow read.** `recorder_extreme_rows` streams the cursor and keeps only the first row per (market, side, band) (the only rows
  `sp_xh_cells_from_rows` counts), through one shared pure `sp_xh_entries(bid, ask)`. Same cells, far fewer rows held. The 300000-row limit still bounds the
  rows scanned and still drops the cut-off market whole.
- **`sp_view` no longer writes `known_hosts`.** `sp_transport(conf, write=False)` gives the same verdict but never creates or rewrites the pinned file; the
  Settings card uses it. The sync and analysis paths still pin it.
- **`_pp_write_conf` takes the shared-pool save lock.** The thread-plus-file lock moved out of `sp_invite_apply` into `_sp_save_take` / `_sp_save_drop`
  (the invite save behaves exactly as before: a second save is refused as busy). The pool-settings writer waits up to 5 s for it, so it can no longer
  interleave with an invite save on `combo_sharedpool.json`; if it cannot get it, "Couldn't save the pool settings on your Mac." and nothing changes.
- **Combo shadow cache.** `live_posterior(..., store=False)` still reads the shared `LVP_CACHE` but never writes or clears it; `cps_legs` uses it.

Review note: touches known_hosts and save-lock code (security-adjacent), so an Opus review of those two hunks is worth it.

Tests: `tests/suite/t_log_noise_nits.py` (new), `t_xhold_shadow.py` (limit case now keeps one row per market), `t_pool_invite.py` (lock mutants aim at the new helper),
`t_combo_post_shadow.py` (stand-ins accept the new keyword).

#### Test harness: FAIL lines now fail CI, plus release 209 review nits

**Section:** Tests (`tests/run_checks.sh`, `tests/suite/test_hostauth.py`), Hub and web app request authentication, Pool setup panel. No buy, sell or sizing change.

**The gap.** `tests/suite/test_hostauth.py` printed `FAIL ...` lines but never exited non-zero, and `page_bad` in `tests/run_checks.sh` only looked for
Traceback, JS errors and PROBLEMS, so a failing check was invisible to CI. Now the test calls `sys.exit(1)` when any check failed, and `page_bad` /
`page_why` also treat a line that starts with `FAIL` as a failure (the whole pages group was run to find any other test this exposed). A test label that
must contain the word FAIL should not start a line with it.

**Test fixes found by that.** The login page is served at `/` when signed out (there is no `/login` GET), and the signed-in `/` is the proxied web app, so the
Referrer-Policy checks now look there; `_proxy_send` also sends `Referrer-Policy: same-origin`. The `/act` form test sends a valid `tok`, so a pass is the app's
200 and a refusal is the gate's own short message (not the app's "sign in again" 403 page). The "hub Host allowlist off" mutant now checks for "no longer 421".

**Plain-English refusals.** The hub's `_host_refused` answers 421 with "This address isn't one your Mac recognises. Open the app from your Combo Watcher
link." and 403 (cross-origin) with a matching sentence; still no cookie and no detail. `webapp_proxy` turns a web-app refusal on a non-tap request in the restart
gap into a 503: the self-reloading "starting" page for a page, `{"ok": false, "starting": true, "msg": ...}` for an API read (it used to forward a bare 403 `{}`, which the
page took as signed out). `apiRaw` in `spa/common.js` reads a non-JSON 503 as "starting", never as signed out.

**Pool setup panel.** Make invite and Approve are disabled while a request is in flight ("Making the invite... this can take a minute"). Checklist rows show a
visible Yes / Not yet word with the hint under it (not colour only). One name, "your Mac", replaces "this Mac" / "the Air" in the panel and the `pp_*` messages;
"their" replaces "his"; the id wording is "16-character id (numbers and the letters a to f)". `PP_NAME` (and `tools/pool_invite.py` NAME) rejects a leading `-`;
`PP_REPO`, `PP_REMOTE_REPO`, `SP_REMOTE` (and the invite tool's REPO) reject parts that start with `.` or `-` (so never `.` or `..`).

**Release notes.** Headings under the 209, 208 and 196 sections are one level below their "Added in release" heading.

Skipped (not safe or not needed): the hub's own non-proxied 403 `_send(403, b"")` bodies and the web app's direct gate refusals stay bare, because the
tests assert them and only the hub proxy path is user-visible.

##### Review follow-up (restart gap)

- `apiRaw` no longer turns a 503 "starting" read into a data object. A GET that gets a 503 with no JSON body, or with `starting: true`, throws a soft error, so every screen keeps its last good data with the stale note and the starting answer is never stored in `S.*` or the local cache. POSTs stay on the existing `postDown` path.
- The hub's refused-connection branch sends JSON with `error` set for `/app/api/` reads (HTML only for pages). The self-reloading starting page now stops after 6 reloads (backed off, counted per tab for 2 minutes) and then says to reload in a minute.
- The hub refusal reply adds `X-Content-Type-Options: nosniff`. GitHub name parts in `SP_REMOTE` are ASCII only (local file paths are left alone so a non-ASCII home folder still works).
- New test `test_restart_gap_ui` (503 JSON and 503 HTML both leave Live's data and cache intact); `test_hedge_dismiss_ui` clicks Clear inside the hedge row itself; `test_hostauth` covers the refused-connection API read, the page reload cap and nosniff.

### Added in release 2026.12.16.209 (folded from docs/changes)

#### Health digest: write it from the trading copy (issue #1345, release 208 review follow-ups)

**Section:** Release notes, "Hourly health digest" (`docs/claude/release-notes.md`); measure only, display only.

The watcher loads the engine twice (`E`, the trading copy, and the hub's private copy behind `odds.engine()`); each copy is its own module with its own counters. `db_guard_loop` used to tick the hub's copy, but the counters that matter (`BAL_REQ`, `ACCT_STATS`, `BAL_SHARE_STATS`, `sizing_blocked`, `hd_bank` at the hourly account line) live in `E`, so the rows were nearly empty. Now `main()` registers `E` in `HD_TRADER` and `db_guard_loop` ticks only `E` (`E.hd_tick(dbg=H.DBG)`: the size-guard level and free disk still come from the copy that runs `dbg_tick`). The hub's copy never ticks, so there is one writer, no double rows and one excepthook chain. The watcher replaces `console_note` on both copies with `lambda msg: (hd_count_error(msg), log(msg))`, so error lines from either copy are counted in the trading copy's row (before, the replacement bypassed `hd_note_error`).

Nits: `hd_fills` counts a "chooser cut" as a cut; `hd_install` marks its hooks (`_hd_hook`) and points a process-wide sink (`threading._hd_sink`) at the newest copy, so an engine reload never chains another excepthook; `hd_fills`' `[since, until)` range already rides `sell_log`'s primary key (leading `ts`), so no new index; `sp_xh_read_rows` default limit 600000 -> 300000 and `recorder_extreme_rows` now logs a line when the limit drops later markets; `tools/pool_analyze.py` only `git add`s `xhold_report.json` when it was written; team logos get `referrerpolicy="no-referrer"` (img tags and `fetchImg`) and the SPA files call logos through `LgS` (common.js), which falls back to "no logos" if `logos.js` did not load; wording in Settings and `install_mac.sh` ("tell Pete" -> "ask for help"); the install manifest and both friend zips were rebuilt.

Nothing here touches buying, selling, sizing, Pause or any limit. Tests: `t_health_digest.py` (new section H loads two engine copies like the watcher and proves the trading copy's counters and both copies' error lines land in the one written row, and that a second copy adds no hook; the `0` switch case now matches `kill_allows`).

ROADMAP: none

#### Hub and web app request authentication (issue #1351)

**Section:** Combo Hub web app and the hub's proxy (the "Combo Hub web app" bullet near the top of `CLAUDE.md`); `watcher/combo_watcher.py` only. No buy, sell or sizing code is touched.

A security review found two ways a web page open in a browser on the production Mac could act as Pete.

**A. DNS rebinding on the hub.** `is_local` used to trust any request from 127.0.0.1 with no forwarding headers and never read the Host header, while the hub listens on 0.0.0.0. A page that pointed its own name at 127.0.0.1 got a passcode-free session at `/`. Now:
- `host_of(handler)` reads the Host header (lower case, no port; malformed or missing is `''`).
- `is_local` also needs a loopback Host (`LOOPBACK_HOSTS`: `127.0.0.1`, `localhost`, `[::1]`).
- `hub_host_allowed(handler, conf)` runs first in the hub's `do_GET` and `do_POST` (`_host_refused`), for every route including the phone app's `/v1`. Allowed: loopback names, any literal IP address (a page cannot rebind a bare address, and the phone reaches the hub by its Tailscale or LAN IP), this machine's own names (`socket.gethostname()`, its short name, `<short>.local`), the Tailscale name from `conf["https"]["url"]` and its first label, names listed in the `hub_hosts` setting (a list; for a Pi or a custom name), and, only while `conf["https"]["url"]` is unknown (right after a restart, and for as long as Tailscale https stays off or failing), any `*.ts.net` name (Tailscale's DNS only resolves to tailnet addresses). Anything else gets **421 with an empty body**, no cookie, no detail.
- A browser POST, and any `/app/api/*` call, that says it is cross-site (`cross_origin`: an Origin whose host differs from Host or is `null`, or `Sec-Fetch-Site` cross-site / same-site) gets 403, empty. A tapped notification or link is a navigation (GET, not `/app/api/`), so it still opens the app. The phone app, the proxy and curl send neither header.

**B. The local web app on 127.0.0.1:8766.** It had no login, Host, Origin or Content-Type check, so a `text/plain` form POST (no CORS preflight) from any page reached `/app/api/act`. Now every request to it passes `_gate`:
- a loopback Host (else 421);
- the per-process secret in `X-CW-Secret`, compared with `hmac.compare_digest` (else 403). The hub makes the secret once per process (`webapp_secret()`, 32 random bytes), hands it to the web app process in `CW_WEBAPP_SECRET` (`start_webapp`) and `webapp_proxy` sends it on every proxied request. A web app that knows no secret refuses everything (fails closed);
- no cross-site Origin / Sec-Fetch-Site (403);
- for a POST, `Content-Type: application/json` (else 415). The page's own calls already send it.

**Phone and desktop access is unchanged**: the phone arrives by Tailscale IP, the Tailscale https name (`tailscale serve` keeps the Host and the browser's Origin matches it), or the Mac's LAN IP or name; all pass the allowlist. The page, passkeys (`rp_of` reads the same Host) and the proxy flow are otherwise as before.

**Startup and refusals.** The secret is made once, at import, under a lock (`webapp_secret`), so the hub's request threads and the web app spawner can never hold different values; a tap the web app refuses (403/421) is answered with the "planner is starting, nothing was done" 503. A refused Host name is logged (name only, cleaned, once per 10 minutes per name, 50 names at most) so a lockout is diagnosable; add the name to `hub_hosts`.

**Origin null follow-up (release blocker found in review).** The hub used to send `Referrer-Policy: no-referrer`, which makes browsers send `Origin: null` on the hub's own same-origin form POSTs (`/login`, the old `/act` buttons); `cross_origin` refuses `null`, so sign-in and those buttons broke. Allowing null when `Sec-Fetch-Site` is `same-origin` is not enough: browsers send no Sec-Fetch-* over plain http (the Tailscale IP fallback). The fix is the header: the hub now sends `Referrer-Policy: same-origin`, so browsers send the real Origin on same-origin POSTs on any scheme, and `cross_origin` keeps refusing `null` always. Covered in `tests/suite/test_hostauth.py` (header check, plain-http real-Origin POSTs pass, null and foreign Origins refused, mutants).

**Tests.** `run_checks.sh` and `dev.sh` set `CW_WEBAPP_TEST_OPEN=1`, which makes the web app skip only the secret check, and only in a throwaway home (an allowlist, `waiver_home_ok()`: a folder under the system temp folder, or a dev.sh home with its `.devhome` marker; real install folders, links to them and other spellings never qualify); about 150 page tests open the web app directly in a browser and cannot carry the secret. `tests/suite/test_hostauth.py` turns the waiver off and proves: wrong, missing and empty secret refused; text/plain, urlencoded and no-Content-Type POSTs refused; cross-origin Origin / Sec-Fetch-Site refused; rebinding-style and missing Host refused on the web app and on every hub route (and no local session); the normal flows (loopback Host, Tailscale name, IP, same-origin POST, proxied page, GET and POST through the hub) pass. It also switches each check off in turn (mutants) and requires the matching predicate to flip. The simulated Mac run exercises the real secret hand-off between the hub and the spawned web app.

#### Measure: combo live-posterior shadow (would a per-game chance beat the fixed exit bar?)

**Section:** Fair prices and data (shadow evidence), Selling

MEASURE ONLY. No order is placed, no sell path changes, and nothing in the app reads the new numbers. It is the evidence step for retiring the fixed combo
exit bar `EXIT_Q_MIN` in favor of a per-game, state-aware call.

##### Why

A single bet already has a live posterior (`live_posterior`: the pregame chance moved by the live score and clock). A combo has none: the release notes say
"Combos keep the fixed EXIT_Q_MIN (no combo-level posterior)". Its chance is built from each game's market price, and the smart-sell bar sells a profit
only while that chance is at least `EXIT_Q_MIN` (50%). Nothing measured whether a posterior-based chance would have called those holds and sells better.

##### What it does

- **Shadow chance.** `cps_combine(q_fix, legs)` (pure) takes the combo's current chance and, for each open leg that has a model posterior, swaps that leg's
  market price for its posterior: `q_post = q_fix x prod(posterior / market)`. Each ratio is held to 0.25x..4x, a leg priced outside 2%..98% is left
  alone, and the result stays inside 0.001..0.999. This is the same independence treatment the combo's own chance already uses (no new correlation model).
- **Which legs.** `cps_legs` adjusts only a win pick that is in play, on a fresh score feed, not at a break, with a posterior that has a model in it, and
  that is the only open pick in its game (two open picks in one game are correlated, so both keep their market price). Spread and total picks, a soccer NO
  pick, and a leg with no pregame chance are left at market price. Read from memory only, no fetch.
- **Counterfactual.** `cps_record`, called from `take_profit_reason` after the decision is made, re-runs the same pure `exit_policy` with the shadow chance
  and the exact same parameters and records both answers: hold or sell, and the reason.
- **Which combos.** Only combos with a game in play. A rough combo or one with no leg posterior is recorded as a skip (`rough`, `no_post`).
- **Table `combo_post`** (counts and cents only): time, ticker, day, legs left, legs adjusted, both chances in basis points, sale and cost in cents of a $1
  payout, both answers and reasons, skip, outcome, whether it was cashed, process. A row is written when the pair of answers changes, else at most every
  2 minutes per combo (a skip every 30 minutes). Settle labels (`cps_settle`, from `live_view`'s finished-combo branch) fill `outcome` once; a cashed
  combo is labeled only once its own picks have finished.
- **Bounded.** 90 days and 60,000 rows (pruned at most every 6 hours), plus an entry in the history size guard's spec list; the writer pauses when the
  guard pauses the recorders. Writes go through the momentum shadow's background queue.
- **Kill switch** `combo_post_rec_off`, default OFF = recording ON. True, a junk value or an unreadable settings file stops recording. Registered in all
  six places (CFG, SHARED_KEYS, WATCHER_SYNCED, the settings-page switch, the watcher's SYNCED and set-keys, settings.js).

##### Report

`python3 tools/combo_post_report.py --db <history db>` (read-only copy, no network, no balances, no tickers in the output):

- agreement rate over rows that have a posterior (skips counted apart);
- for disagreements, the first row per combo and direction: A (posterior would sell, bar held) edge = sale - hold-to-settlement value, B (posterior would
  hold, bar sold) edge = hold value - sale; settled combos only;
- mean edge per direction and overall, with a one-sided 95% lower bound from a day-resampling bootstrap (not computed under 3 days);
- a `RESULT combo_post ...` line and `READY` (at least 30 observations over 5 days and a lower bound above zero) or `KEEP MEASURING`.

READY would justify a forward trial behind its own gate, never a trade by itself.

##### Caveats

The outcome is the hold-to-settlement counterfactual and is gross of the sale fee. The bar's decision is recorded, not whether a sale executed. A combo
cashed out is labeled only after its own picks finish. Legs the shadow cannot judge keep market price, so the shadow understates the posterior's effect.

##### Tests

`tests/suite/t_combo_post_shadow.py` (combine, legs, rows and throttle, kill switch and size-guard pause, retention and settle, sell-path isolation and
six-place registration, report numbers) and an extended `tests/suite/t_db_guard.py`.

#### Pool setup panel (Settings)

**Section:** Shared pool / Settings (`docs/POOL_RUNBOOK.md`, "Pete, from the phone").

**What shipped.** A **Pool setup** panel in Settings so the shared-pool setup can be done from a phone while Pete is away from the Air. It runs a short FIXED list of actions, never a generic runner (no shell, our own interpreter with `-I`, minimal environment, tools found by the app itself in fixed checkout folders, only an id or a name taken from a request and both strictly pattern-checked with `fullmatch`):
- **Status** (read-only, yes/no and counts): GitHub signed in (exit code only), tools found and trusted (same checks as the nightly job), key present with mode 600, public key recorded, pool is a GitHub repo, host switch, number of pending installs.
- **Make the signing key** through `pool_analyze.py --init-key` (O_EXCL, 0600, never overwrites). Records only the PUBLIC key plus the tool and key paths in `combo_sharedpool.json`, keeping other fields. A key made earlier is read with the new read-only `--pubkey KEYFILE`.
- **Approve an install id** (`--approve`): two taps, server-enforced (single-use, id-bound nonce that expires in 2 minutes).
- **Make an invite** (`pool_invite.py`): needs GitHub signed in, refuses an existing file, returns only `~/combo-pool-invite-<name>.txt`, never the contents.

**Who may call it.** The Air's own Settings (`local_proven`) always. A phone only while the opt-in `phone` in `combo_poolpanel.json` is True: off by default, only the Air can turn it ON (a phone can turn it off), not a Settings key. Kill switch `pool_panel_off` (default False) in all six places refuses everyone. NOTE: `pool_panel_off` is a synced Settings key, so a phone with settings access can flip it; it is a brake, not the remote lock. The remote lock is the opt-in file `combo_poolpanel.json`, which no Settings call can write and only a proven-local request can turn on. Backup (Pi) role refuses. At most 5 actions an hour (kept in the state file). The log line is `pool action ran: <name> (phone|Mac)`: no values. Nothing returns or logs the analyst private key, a deploy key or invite text. `/api/logs` is untouched.

**Hardening.** The approve confirmation is read-and-cleared under a lock, tied to who asked (Mac or phone), and asks are limited to 10 an hour. A timed-out tool gets SIGTERM, a short grace period, then SIGKILL; an invite timeout tells the user to delete the `combo-pool-<name>` deploy key on GitHub. The panel's own files are created 0600 from the start.

**Needs a person at the Air** (the panel says so in plain words): putting the checkout in the home folder, `gh auth login`, the nightly host switch, and moving the invite file to the friend.

**Approve** takes the id typed from the friend's screen (the nightly state still keeps only a count of pending installs, never a pseudonym).

**Tests.** `tests/suite/t_pool_panel.py` (registration, opt-in gating, strict patterns, no overwrite, no secret anywhere, two-tap approve, rate limit, mutants).

**Needs an Opus security review before merge** (runs subprocesses on the production Mac from a phone path).

#### Measure: soccer forward log (evening kickoff, home underdog)

**Section:** Fair prices and data (shadow evidence), Settings (history recorders)

MEASURE ONLY. No order is placed, no setting or gate changes, no money-path code is touched, no balance or account amount is read, and nothing in
the app reads the new numbers. It is the forward replication that `docs/FACTOR_STUDY_RESULTS.md` ("Gated live-use proposal") asked for before anyone
discusses live use: the study found ONE soccer candidate in 10 seasons of closing odds, an evening kickoff with a home underdog, where the home team
won less often than the price implied. There was no Kalshi price for most of those matches, so this logs the real Kalshi price from now on.

- **Recorder (engine `sfw_*`, watcher `soccer_fwd_pass` / `soccer_fwd_loop`).** One row per soccer match in `soccer_fwd`, refreshed at most every
  10 minutes while the match is within a day of kickoff, then frozen at kickoff. It holds the kickoff time (UTC) and its bucket on the study's clock
  (UK clock: before 15:00 early, 15:00 to 18:59 afternoon, 19:00 or later evening, because the study's `t >= "19:00"` is football-data.co.uk's UK
  kickoff column), the home team's Kalshi ticker, Kalshi's home and away bid and ask in whole cents, the sportsbook 3-way de-vigged fair home chance
  in whole cents, and later the settled result of the HOME market (1 home won, 0 draw or away win, -1 never settled). Counts and cents only.
- **Home team is never guessed.** Kalshi has no home field and the ticker does not say. The sportsbook snapshot's game entries now carry a `home`
  flag (from ESPN's or the odds service's home team); a match whose home cannot be told, or whose two sides disagree, is not logged.
- **Why not `thin_edge`?** It already logs soccer prices, but it has no home flag and no kickoff bucket, so the candidate cannot be cut from it.
- **Free of cost.** Cached sportsbook lines only (no odds-service credits), the same public Kalshi series read the other recorders make, no lock held
  during the read. 540 days / 20,000 rows, and the table is in the history size guard (#1307): trimmed at the tight levels and paused at the
  last one, like the other recorders.
- **Kill switch `soccer_fwd_off`** (default off = recording ON), registered in all six places (CFG, `SHARED_KEYS`, the engine synced tuple, the
  Settings `switch()` row, the watcher `SYNCED` and `SET_KEYS`, `settings.js` `tgl`). True, junk or an unreadable settings file = no rows.
- **Report (`tools/soccer_fwd_report.py`, read-only).** `python3 tools/soccer_fwd_report.py --db ~/combowatch/combo_history.db`. For the one
  pre-registered cell (evening, fair home chance 35% or less, EPL / La Liga / Serie A / Bundesliga / Ligue 1) it prints n, days, mean net edge in
  cents of buying NO on the home team after Kalshi's fee (`0.07 * p * (1 - p)`, pinned to the engine's `single_fee`), and a one-sided 95% lower
  bound by resampling whole kickoff days. Other cells are printed as context only. The last line is the verdict: KEEP MEASURING until 1,500
  tradable matches; STOP if the 95% upper bound is at or below zero from 400 matches, or the lower bound is not above zero at 1,500. Even a
  met gate is only a reason to talk, never a setting change.
- **Tests.** `tests/suite/t_soccer_fwd.py` (values, buckets, home never guessed, frozen at kickoff, kill switch, budget, isolation, resolver,
  watcher, report and mutants); `t_db_guard.py` lists now include the table and `sfw_write`.
- Not done on purpose: MLS and Liga MX are logged when listed but kept out of the verdict cell (the study never tested them).

ROADMAP: none

### Added in release 2026.12.16.208 (folded from docs/changes)

#### Release 207 follow-up nits

**Section:** Selling (refused-offer tolerance text), Fair prices and data (account-read sharing), Shared pool (invite)

Small wording and robustness fixes after release 207. No money logic changed.

- **Refused-offer tolerance text.** The `refused_tol_off` switch (Settings row in `watcher/spa/settings.js` and the engine's switch text) now says
  "accept a slightly lower offer" instead of "small price give", "the app's minimum price" instead of "its bar", "up to about ten times a day per
  league" (the real allowance ceiling is 10), and that the league's own record is blended with the pooled all-leagues record.
- **`gf_take`.** The `deepcopy` of the leader's answer is now inside a `try`; if it ever fails the joiner sends its own read (the function's existing
  "send your own read" answer, fail closed) instead of raising. New `t_guard_merge.py` check B9 and a mutant cover the positions-memory recency guard
  (an older read never overwrites a newer positions memory).
- **Pool invite.** A folder sitting at `combo_sharedpool.key.old` now gets a plain message naming it, still "Nothing was changed". `sp_transport` for an
  ssh pool whose key file was in use (the pinned `known_hosts` file exists) and has since been hand-deleted now fails closed with `{"why": "pool key
  missing"}`, shown as the pool's problem line, instead of silently returning `(True, {})`. A pool that never had a key behaves exactly as before.
  Tests in `t_pool_invite.py`.
- Docs: `docs/POOL_RUNBOOK.md` has no line 107 (31 lines) and `docs/FRIEND_SETUP.md`'s Applications wording is not stale, so no change.

#### Hourly health digest and autosell double-entry finding (issue #1340)

**Section:** Operations / reading production logs (`docs/claude/` logs and history size guard topics).

**What shipped.** The console tail the dev Mac can read holds only about the last 500 lines, so an overnight trend (the hourly
"balance requests (sent/429)" lines, the size guard, errors) was gone by morning. The engine now keeps ONE small row an hour in the
history file, table `health_digest(id, ts, kind, boot, span, data)`: kind `start` (written on the first guard tick after a launch, so a
restart is visible even if the process lived under an hour) or `hour`. `data` is JSON, counts only, never a balance, amount, price,
ticker, name or key: balance requests sent/429 per caller (`bal_sizing_*`, `bal_full_*`, `bal_other_*`), shared-read counts
(`share_*`), account-read counts (`acct_*`), `sizing_blocked` (panel sizing could not be done because the balance was unreadable),
`errors` (console lines naming a Traceback or an exception type, plus uncaught exceptions in the main thread and other threads, via
chained `sys.excepthook` / `threading.excepthook` that still call the old hooks), `sells` (sale-log rows with result `sold`) and
`cuts` (the ones whose why starts with "cut"), `guard_level` (the history size guard) and `disk` (a coarse free-disk label such as
`5-20GB`, never an exact number). Each hour row holds the change since the last row. Rows older than 14 days are deleted
(`HD["keep_days"]`, 600 rows max) and the table is listed in `_dbg_specs`, so the history size guard also prunes it (half the days at
level 1, a quarter at level 2, never under 2 days). It keeps writing while recorders are paused, since it is tiny and is what shows the pause.

**Where it hooks in** (all read-only on the money side): `acct_stats_note` calls `hd_bank()` just before its hourly reset so the counts
are not lost; `sizing_base` calls `hd_count("sizing_blocked")` where it already returned None; `console_note` calls
`hd_note_error`; the watcher's `db_guard_loop` calls `H.hd_tick()` after `dbg_tick()`, inside the same try. Nothing that decides
reads the digest. No order, balance, key or account call is made by it (checked by `t_health_digest.py`).

**Kill switch** `health_digest_off` (default off = digest on; True, junk or unreadable settings = no row), registered in all six places
(CFG default, `SHARED_KEYS`, engine `WATCHER_SYNCED`, the Settings page `switch()`, watcher `SYNCED` and `SET_KEYS`,
`watcher/spa/settings.js`).

**Reading it.** `python3 tools/read_prod_logs.py --digest 24h` (up to 14 days: `3d`, `14d`; `--json` for raw rows) prints one line per
hour and totals (balance requests sent and answered 429, sizing blocks, errors, restarts, sales, cuts, highest size guard level, free
disk). It sends one fixed SELECT through the existing read-only `source=db` window, so it is token protected, capped and scrubbed
like the rest. Before the production Mac runs a version that writes digests it says so.

**Tests.** `tests/suite/t_health_digest.py` (switch, counters survive the hourly reset, rows and deltas, retention, size-guard
pruning, six places, no money-path code, the reader and the watcher's scrubber, and four mutants); `t_db_guard.py` updated for the
extra pruned table.

**Finding on the "two sold entries per take-profit sale" in the autosell log: not a bug, no change.** Checked against real production
rows (`tools/read_prod_logs.py`, autosell log and the `sell_log` table). The first entry is the resting take-profit ask on Kalshi
filling (`rts_finish`, "a waiting take-profit sell filled on Kalshi"). About 10 seconds later the autosell loop's own "lock in" entry
is the sale of the REMAINDER of that position (the resting ask only covered part of it). They are two real fills of different
contracts: the contract counts and per-contract costs on the two rows add up to the position, so fills and P&L are counted once.
It is not duplicate logging and not a display bug, so nothing was changed. (If a future case ever shows the same contracts sold twice,
that would be a money-path issue to report, not to patch here.)

ROADMAP: none

#### Installer SHA-256 manifest and shared-pool invite hardening (release 207 follow-ups)

**Section:** Installers (friend download), Shared pool (invite)

No trading, sizing or money logic changed. This touches the pool key and pool handling: it needs an Opus security review before it merges.

- **Installer manifest (fails closed).** `tools/build_friend_zip.py` now also writes `watcher/install_manifest.json`: the SHA-256 of the two files
  `install_mac.sh` downloads, `nfl_combo_planner.py` and `watcher/combo_watcher.py`, read from the checkout. The installer downloads the manifest from the
  SAME commit as those files (`$AT`), checks both downloads against it (a small inline Python, no add-on package), and only then compiles and installs. A
  missing, cut-short, unreadable or non-matching manifest, an entry that is not 64 lowercase hex, or a mismatched file stops the install before anything is
  replaced: exit 4, the temp folder removed, and the plain message "The downloaded files did not pass the safety check, so nothing was installed ... Wait a
  few minutes and run setup again. If it keeps happening, tell Pete." The web app's own files (the spa folder) are still checked by the watcher against
  GitHub's blob hashes, unchanged. This protects against a cut-short or mixed-up download (a stale raw-file cache, a half-published release); it is not a
  defence against someone who controls the repo, because the manifest lives in it.
  **Release rule (release owner):** run `python3 tools/build_friend_zip.py` in EVERY release PR, after the version bump (the engine and the watcher change
  every release, so the manifest goes stale otherwise and every new install fails closed). `python3 tools/build_friend_zip.py --check` exits 1 when the
  manifest is stale: run it as the last step before opening the release PR. Feature PRs do not touch the manifest (it only has to be right on `main`).
  **Enforced:** CI runs `--check` as a step in the static job on pull requests whose base is `main` (and `t_install_manifest` runs it when `GITHUB_BASE_REF` is
  `main`); PRs into `develop` skip it. The rule is also step 2 of the Releasing list in CLAUDE.md.
  The bundled `install_mac.sh` changed, so `watcher/Combo-Watcher.zip` was rebuilt and `watcher/Combo-Watcher-Friend.zip` regenerated with
  `tools/build_friend_zip.py` in this PR.
- **File lock around the invite save.** `sp_invite_apply` already had a thread lock. It now also takes an exclusive, non-blocking `flock` on
  `combo_sharedpool.lock` (opened 0600, `O_NOFOLLOW`, regular files only) so two processes cannot overlap either (for example the old and the new web app
  during a restart). A busy lock refuses the second save with the existing plain "another invite save is in progress" message; a lock file that cannot be
  opened safely (a link, a folder) refuses the save with "Nothing was changed". Where `fcntl` does not exist the thread lock alone stays. The only caller
  is the web app's `friend_pool_invite` action (local-only, never from a phone); the watcher loop, `sp_sync` and the nightly analysis never call it, so the
  lock is belt and braces rather than a fix for a reachable race.
- **A different pool's invite leaves no stale copy.** `sp_sync` used to repoint `origin` only when the invite's ssh key was in use, and kept the old
  pool's clone either way: pulling unrelated history then failed for good, and a push could carry the old pool's commits into the new pool. Now it reads
  the STORED `origin` address (`git config --get remote.origin.url`; not `git remote get-url`, which applies the user's own `url.*.insteadOf` rewrites and would never match, so every sync would re-clone) and, when it differs from the configured address, sets the old copy aside, clones the new pool fresh, removes the old copy and clears the
  `delivered` list so this install's own files go to the new pool again. If the new pool cannot be cloned the old copy is put back and the next sync tries
  again. An address git cannot read keeps the old set-url behaviour. The same pool with a new key keeps its copy. `t_shared_pool` now simulates "the pool
  went away" by moving the pool aside, not by editing `origin` (a hand-edited `origin` is now repaired by a fresh clone).
- **`sp_view` "invite" flag.** It is worked out from the key file as it is now, never from the saved `problem` text (which lingered after a good save and kept
  the box up until the next sync), and only for an ssh pool (a loose key file means nothing to an https or folder pool). The box is still offered when no
  pool is set up (even with sharing off, so the invite can be pasted first) and for an ssh pool whose key is unusable or was hand-deleted. The failure
  fallback now carries `"invite": False`.
- Tests: new `t_install_manifest.py` (maker tool, shipped manifest shape, the verifier inside `install_mac.sh`, the real download step against a fake GitHub
  through a curl shim, mutants); `t_pool_invite.py` section J (file lock held by another process, link at the lock path, twelve overlapping saves, the one
  caller, stale remote cases, the view flag, mutants) and the lock mutants in H rewritten for the two-layer lock.

#### Measure: extreme-price hold shadow and maker-vs-taker per attempt

**Section:** Fair prices and data (shadow evidence), Shared pool

MEASURE ONLY. No order is placed, no setting changes, no money-path code is touched, and nothing in the app reads the new numbers. It makes the top
two untested ideas of the design note on PR #1338 (`docs/design/profit_opportunities_2026-12.md`) measurable automatically.

##### 1. Extreme-price hold-to-settlement shadow

Question: for markets priced 90-98 cents or 2-10 cents, would buying the extreme contract and holding it to settlement have paid after the fee?

- **Source.** The broad recorder's existing tables (`bp_mkt`, `bp_path`). No new recorder write, so no new kill switch (the six-place rule is for new
  recorder writes); the export runs under the existing `shared_pool_off` switch.
- **A bet** is the first recorded row where the contract that would be bought costs 90-98c (band `fav`) or 2-10c (band `long`). YES is bought at the
  ask, NO at 1 - the YES bid. One bet per market, side and band. Buying NO at 90-98c is the same payoff as selling the 2-10c YES longshot.
- **Net cents** = 100 x (it won) - price - the one-leg taker fee on a 10-contract order rounded up (`sp_xh_fee_c`, the same formula as `single_fee`).
  Settlement is free.
- **Labels.** Only resolver labels (`rs` 1-4). The price-implied label (`rs` 9) is circular in exactly these bands and is left out. Combos (KXMVE) too.
- **Held games are never shared.** A game this account ever held or bought (ledger tickers and combo legs, normalized with `game_event` to the
  recorder's game form) is dropped whole. `bp_mkt` has no held flag, so the ledger is the guard; an unreadable ledger raises and shares nothing.
- **Pool format.** New file kind `xhold`, outbox `xhold_<day>.json`, pool folder `xhold/<id>/<day>.json`. Fields: `league, cat, band, side, n, wins,
  days, sum_c, sum_c2` (counts and cents only; allow-listed in `sp_clean_batch` and `sp_assert_allowed`). Cells under the pool's `min_n`/`min_days`
  are not written. It is its own folder and kind so older analyzers, the signed pack, `sp_skip_cells` and `cell_table` never see it.
- **Cost.** Written once per UTC day, from a private read-only connection, at most 600000 rows, inside the recorder's 21-day window. A failure is one
  console line and never stops the ordinary cells; the next hourly pass retries.
- **Nightly pool analysis.** `tools/pool_analyze.py` reads `xhold/` for approved installs only (strict per-file checks, newest file per install, a
  per-install weight cap) and prints `RESULT xhold_pack ...` and `RESULT xhold_cell <league> <cat> <band> <side> n= days= installs= wins= mean= lcb95=`.
  `lcb95` is the one-sided 95% lower bound (normal approximation on the summed counts, standard error widened 1.5x like the engine's pooled cells,
  since day clusters are not visible in counts). It also writes an unsigned `pack/xhold_report.json` when there are cells. The signed pack and the exact
  `RESULT pool_pack ...` line are unchanged (a test shows the signed pack is byte-identical with and without xhold files).
- **Local report.** `python3 tools/xhold_report.py --db <history copy>` (read-only copy, offline). Cells per league, bet kind, band and side plus
  roll-ups, each with n, wins, win rate, mean net cents and the one-sided 95% lower bound from a day-resampling bootstrap. Verdict is descriptive:
  CANDIDATE needs n >= 100, 10 days and a lower bound above 0, and justifies only a forward shadow, never a trade. `--cells-out` writes the pool format.

Caveats: the entry is the first in-band row (a selection effect), markets of one game are correlated (hence the day-clustered bootstrap locally and the
1.5x widening on pooled counts), and the pooled cells carry sums, not per-day detail. The project's evidence gate (70/30 split, newest 30% sign, 60+
days) still decides anything that could trade.

##### 2. Maker-vs-taker edge per attempt

`tools/maker_drift_report.py` already replays a resting bid and computes the fee-adjusted edge versus taking the ask with 5/15/60-minute drift from the
recorded top of book (`price_path`). It now also reports `maker_vs_taker`: **fill rate x mean 15-minute edge** per attempted buy (an unfilled bid is a
trade not made), overall and per league, each with a lower bound (fill rate x the bootstrap's 2.5% end, a cautious stand-in for the 5th percentile),
and prints the design note's falsifier line: `STOP` when the per-attempt mean is under 1 cent and the lower bound is under zero, else `KEEP MEASURING`
(or `INCONCLUSIVE` with too few fills). `real_resting_fills_drift_check` adds the real resting fills' saving against the ask just before the fill.
Account-free: cents and counts only.

##### Tests

`tests/suite/t_xhold_shadow.py` (cells, read guards, export, analyst checks and pack identity, both reports); `t_shared_pool.py` mutant updated for the
new sync folder.

#### Team logos on cards, Live and the share card

**Section:** Display (Games cards, Live legs, game page, share card). No money logic changed; nothing on the sell/buy path touches logos.

Where the app drew a coloured first-word mark for a team, it now shows the team's logo when ESPN's own address came with the data. The mark stays
underneath, so any failure looks exactly like before.

- **Where the address comes from.** The ESPN scoreboard and game responses the app already fetches carry `logo` / `logos[]` on each team. The server
  keeps only an https `a.espncdn.com` image address (`_logo_url`), adds `logo` and `opp_logo` to the score rows, and passes them through the existing
  payloads. No new request to ESPN and none on the sell/buy path. The page re-checks the address (`Logo.url`) before using it.
- **Display.** `watcher/spa/logos.js` + `logos.css`: a fixed-size box (width/height set, `loading="lazy"`, the large variant for retina) holding the
  mark; the image fades in on a white plate when it loads, and is removed if it fails. Zero layout shift, light and dark safe.
- **Small cache.** `cw_logos_v1` in localStorage remembers good and bad addresses, bounded (`LG_MAX`). A known-bad address is not requested again.
- **Share card.** Painted at once with marks, then repainted with logos loaded CORS-anonymous (2.5 s limit). If a logo taints the canvas, errors or
  times out, the card is repainted with marks only and still exports. Cards for closed bets (names only, no scores) keep marks.
- **Kill switch.** Plain constant `LOGOS_ON` in `logos.js`, plus a per-phone override: `localStorage cw_logos=off` or `?logos=off`.
- **Trademarks.** Logos are the teams' trademarks, shown through ESPN's own URLs; nothing is bundled or copied.
- **Tests.** `t_team_logos.py` (address validation, score rows) and `test_team_logos_ui.py` (cards, Live, fallbacks, cache bound, offline, kill
  switch, share card with a logo / tainting logo / none, both themes).

#### UX wording pass: friend wizard and pool invite

**Section:** Friend setup, Shared pool, Web app. No money logic changed.

- **Engine reason text.** "risk scale" in the smart sell hold reason now reads "smart sell is off, or it cannot tell yet how risky this bet is".
- **Installer "All done" screen** (`watcher/setup_wizard.py`): a friend copy shows one next step ("Last step: click Open Combo Hub"); "You can close this tab" shows only on Pete's own copy.
- **Invite wording** is neutral ("the pool invite you were sent"), no "Pete sent".
- **Pool invite box** shows only when the copy is local (`LOCAL`), not gated on `fw_invited()`. Its textarea now uses a `.spinvt` style that matches the app's fields.
- **`FRIEND_SETUP.md`** gains a line on the "Something went wrong" message.
- **`tbSet`** (`watcher/spa/common.js`) runs at most about every 80 ms for scroll/resize calls (one trailing run is queued); a reading handed in still counts at once.
- Installer files changed, so `watcher/Combo-Watcher.zip` and the friend zip were rebuilt.

### Added in release 2026.12.12.196 (folded from docs/changes)

#### Live entries and resting sells sized from evidence, not fixed shares

**Area:** Live trading (live entry trade and resting take-profit sells)

The problem. Live entry trade (LTT) and resting take-profit sells (RTS) used fixed sizes: a 1% stake, a flat 10% spend share, 20% open share, 25 entries a week, and for RTS 3 waiting sells, a 5% share and 1 contract. Those numbers never moved whatever the record said.

What changed. One number, the scale (between 0.05 and 1), is worked out from the pooled posterior win chance and its sample size (`sz_scale`). The observed win rate is shrunk toward 0.5 by 10 pseudo-trades, so a short lucky run does not look like a record. From 0.5 up the scale rises smoothly from the day-one size (0.25) to 1 as the chance and the count (full weight at 40) grow; under 0.5 it falls smoothly from 0.25 toward the 0.05 floor. It is never zero and never a switch: bad evidence shrinks every size, good evidence lifts them again, with no hard stop and no calendar pacing.

LTT (`ltt_scale`, `ltt_slice`, `ltt_limits`, `ltt_stake`, `ltt_floors`): the shadow record's wins and the live tally's wins (each live trade counts 3 times, real fills outrank the shadow) feed the scale. A mean net under the margin shrinks it, and a negative live average halves it once per 30 closed trades (at most 3 times). The scale sets the stake (2x the old 1% at full scale, never under the smallest $2 bet), the entries per market and game, the daily spend share (2% to 20%, never over the old 25% hard cap), the open-bet share (5% to 30%), the share of nominations taken (5% to 50%, 100% only on the old strict gate), and the number of unsettled tries allowed on the strategy (1 to 6). That last one is the evidence pacing: it replaces the week_max count and the weekly budget, so entries are paced by what has settled, not by the calendar.

RTS (`rts_evidence`, `rts_limits`): the scale comes from the resting-sell log (a fill is a win; an order that ended unfilled is a loss; an unclear, orphaned, opposite-bet or tripped event counts as 3 losses). Waiting sells run 3 to 8, the share 5% to 50%, the size 1 to 5 contracts, never zero. Cached 60 seconds.

Day one: small but nonzero (about a quarter scale). Thin evidence (under 20 signals or 3 games) and refuted evidence (30 or more signals with a negative mean) stay a hard no for LTT: that is no evidence, not a small amount.

True safety floors, untouched: Pete's outer limits (bankroll, daily cap, loss limit, streak limit, max open bets, Pause, master switch), the in-game-loss tally counting toward the daily loss limit, fresh score, in play, a two-sided book, the cost floor, duplicate-order guards, fail closed, undo and freeze, and never taking the last open slot.

Locking nits fixed. `file_lock` waited forever; it now polls and raises `FileLockTimeout` after 60 seconds (placement then counts as "not now" and sends nothing). `rts_mut` and `ltt_mut` now take a cross-process lock on their own state-lock file (`.state.lock`, distinct from the placement lock so a state write never waits on a placement's network call), and `_rts_place` re-checks the floors under the place lock.

Kill switch: `ltt_sizing_off` (Settings, default False = sizing follows the evidence; True, junk or an unreadable settings file = the old fixed shares, exactly as before). Registered in the CFG defaults, `SHARED_KEYS`, `WATCHER_SYNCED` (engine and `combo_watcher.py`) and the settings page (`settings.js`).

Tests: `t_ltt_sizing.py` (kill switch and registration, the scale maths, limits and stakes, the resting-sell limits, lock timeout, mutants); `t_live_entry_trade.py` section 6b (sized entries inside every true floor); existing LTT and RTS tests run with sizing off to keep pinning the old shares.


Review fixes (round 2). The cost floor is back: with sizing on, a mean net under the margin (3c) is a hard no at every sample size (a 20 to 29 signal record is not "refuted" yet, so this floor is the only cost check). RTS day one is now no bigger than the old fixed values (3 waiting, 5% share, 1 contract; growing to 8, 14%, 5 on good evidence), and `rts_limits` reads the kill switch before its 60 second cache so switching sizing off applies at once. `rts_evidence` counts distinct orders (partial-fill rows of one order are one win). `mark_unsure_key` now still writes the ledger entry (without the lock) when the lock stays busy past its wait, so a second process always sees the block. Tests: sizing-ON behavioural mutants (pending gate, pending count, 99x spend share, cost margin, thin evidence, every true floor) each run on the unchanged engine first (must place nothing) and then weakened (must place); the resting-sell floors re-check under the placement lock has its own sizing-on scenario and mutant.

#### Per-second replay labeller (issue #1177; measure only)

**Area:** In-game trading (after "In-game trading S0: live entry report")

New offline `tools/live_replay_labels.py` (North Star PR 6) turns the live recorder's ticks plus settled outcomes into one labelled table, so in-game ideas get evidence from every second of every recorded game instead of one label per settled bet. Read-only (`?mode=ro`), no network, nothing written except the CSV the user names with `--out` / `--events-out` (`.csv` or `.csv.gz`). No engine, setting, order, size, cap, brake or Pause change; no money path. It reuses the loader, fee model (`FEE_RATE` from the engine's own line), entry/exit rules, day split and game-resampled bootstrap of `tools/live_entry_report.py` (not edited), so there is one number for each.

- **Table.** One row per game per `--step` seconds (default 1) on the game's main market, all leagues pooled. Features use only rows at or before the row's time (walk-forward safe): league, game number, day number, fold (earlier ~60% of days train, rest holdout), seconds since the first quote, share of game left, score margin, bid, ask, mid, spread, time since and side and size of the last score change, 60 s mid change, the outcome once settled. Three neutral decision rules (0 / +1 buy yes / -1 buy no): `follow_side` and `fade_side` (0 to 30 s after a score change, buy the scorer / the other way), `dip_side` (mid moved 5c or more in 60 s with no score change in that time, buy the reverse). Labels look forward: `fwd_mid_{15,60,300}`; `buy_net_{yes,no}_{15,60,300,settle}` (entry at the first ask at or after t + latency, 10 s default; exit at the bid at the horizon or settlement; a fee each side, 1c slippage, the real spread inside); `sell_gain_{yes,no}_{...}` (selling now versus holding, after fees and 1c). `label_end` is a conservative bound on the last second a label reads, for purging. Blank means missing, never guessed. No ticker, date or dollar amount in any output; games and days are numbered.
- **Events table.** One row per score change: the mid move toward the scorer before (30 s) and after (5/10/30/60 s), and `lag_s`, when the book first moved 2c toward the scorer relative to our score row (negative = the book led our feed).
- **Summary (`RESULT live_replay_*`).** Rows, games, days, folds; event reaction and lead/lag pooled and per league; per rule and fold the 60 s executable net with a game-resampled range and a flat-cost view (mid-to-mid minus `--cost-c`, default 4.5); and `live_replay_speed`: independent decisions per day from replay (one per rule hit per game per 60 s) against one label per settled game, the wait for a label (about a minute versus the median time to game end), and the speed-up. Descriptive only: no PASS or FAIL here; gates stay in `live_entry_report.py`.
- **Not done.** `live_entry_report.py` was not extended (its loader is imported instead). No parquet (stdlib only); CSV or gzip CSV.

Test: `tests/suite/t_live_replay_labels.py` (columns, no ticker/date/dollar, files byte-identical, folds do not mix, features unchanged when later quotes are removed, labels equal hand-computed prices, lead/lag sign, summary speed-up).

#### Result share card and combo chart scrub (GitHub #1178; display only, no money-path or order code)

- **Share card (`moments.js`).** A profitable Sold sheet shows a small "Share this" button under Nice, and a closed winning or cashed bet's page shows "Share this result". It opens a sheet with a preview of a PNG drawn on a canvas at 3x (1080x1440): the word SOLD or WON, the percent return, up to five legs (each with a mark: its first word on a solid colour picked from the name; the app carries no team logos) and a small wordmark. It never shows a balance or any account amount. A line "Staked $X" can be turned on with a switch that is off by default, offered only because both screens that open it already show what was paid. A loss, a flat close or an unknown stake offers no card (`shcModel`). Share uses the phone's share sheet with the image when it can (`navigator.canShare({files})`), else it downloads the PNG. Nothing animates in a loop; the preview's pop-in is skipped under reduced motion.
- **Combo chart scrub (`charts.js`).** The value-over-time chart on the combo page and the closed bet page can be dragged with a finger: a line and dot follow it, a readout above the chart shows the time, the worth-holding value and the offer, and each new point ticks a haptic (the shared `wireScrubs`). Refreshes wait while a finger is down. Lifting the finger puts the "Drag along the chart" line back.
- Test: `tests/suite/test_share_scrub_ui.py` (page group). No new infinite animation, so the `t_motion_rules.py` loop allowlist is unchanged.

#### Fewer Kalshi account reads (429 slow-downs)

**Area:** Engine / Kalshi reads

The web app's "money moved" reads now queue on the shared read lock and reuse an answer a read finished after the money stamp, instead of each sending four requests. Display polls reuse the cached read for 30 s (was 15 s) while nothing has moved. Guard reads (max_age 0), urgent sell reads, and any read after a buy or sale (cache zeroed) are unchanged and always go to Kalshi. An hourly counts line (sent, cache, waited, guard) is logged so the cause of the next burst can be measured. Not done: sharing one cache across the two engine copies (separate follow-up).

ROADMAP: none

Follow-up: only the sell decision (autosell_pass) asks for an uncached read (max_age=0). The Live rebuild's urgent read still uses the 60s cache and the hub cache, so rebuilds every 5s do not multiply Kalshi requests. A test counts requests over twelve rebuilds and fails on the blanket "urgent skips the cache" mutant.

#### Evidence pacing: new settled results pace the learning, not the clock

**Area:** Full auto, exit tuner, Smart Buy, panel edge bars, smart sell more

Pete: "even the one per week rule is dumb". Calendar and clock pacing is replaced by evidence pacing (issue #1173). A recurring look now waits for new settled results, and each fixed edge bar is its base plus a premium that shrinks as pooled settled evidence grows. Never binary.

The bar. `epc_bar(base, league, origin)` is `base + 0.5 * (base - origin) / sqrt(n + 1)`, never below the base and never over 1.5 times it (measured from `origin`, 0 for a chance or edge, 1.0 for a profit multiple). n is the settled Smart Buy results in the learning window: the league's own plus a quarter of every other league's. Today's constant is the base, so a thin record is never given a looser bar than before. Applies to `SB_WIN_MIN`, `SB_ROUTE_EXIT`, `SB_EV_MIN` (`sb_bars`, `smart_buy_ok`, the stage-2 gate), `SINGLE_MIN_EDGE` (`single_min_edge`, the panel, ideas and the watcher), `LINE_MIN_EDGE`'s start (`line_start_bar`; a bar learned from 30+ settled games is untouched), `MORE_FLOOR` (`more_floor`, from 1.0) and `MORE_CHECKS_MIN` (`more_checks_min`, never under 3).

The pacing. `epc_gate` lets a look run once `EPC_*_NEW` new settled results have come in, behind a short CPU throttle. Smart Buy's learner (was hourly) looks after any new result, at most every 10 minutes. The exit tuner (was weekly, daily retry) runs after 20 new results, never more often than every 30 minutes, and a cut-short or failed run retries after an hour. Autopilot's 24-hour step valve (`AP_DAY_MAX`, `AP_LOOSE_DAY_MAX`) counts steps among the last 20 settled full-auto bets instead of the last 24 hours. The paper book's two bets a game becomes two plus one per 100 settled paper results, at most four (paper only).

Left alone on purpose: `MORE_CAP_DEFAULT` (a daily cap, one of the safety floors). Never touched: Pete's outer limits, every daily cap, Pause, the loss and streak limits, the brake, fail-closed reads, a fresh score, in play, a two-sided book, the cost floor and every 429 / rate-limit backoff. An unreadable evidence count means the old number or the old clock.

Kill switch: `evidence_pacing_off` (Settings, default False = on; True, junk or an unreadable settings file = every number and clock above is exactly as before). Registered in the CFG defaults, `SHARED_KEYS`, `WATCHER_SYNCED` (engine and `combo_watcher.py`), the phone `switch()` and `settings.js`.

Tests: `t_evidence_pacing.py` (the switch and its registration, the bar's shape, the gate, every site, the safety-floor scans, mutants). Six older tests that assert the fixed numbers (`t_autopilot_evidence_pacing`, `t_autopilot_stake`, `t_bestbets` and the ones listed in the PR) now run with the switch off.

Review fixes. (1) Pacing counts with a monotone counter (`sb_epc_cum`: a result counts once, when it first shows as settled), never the change in the 60-day window's count, which sits flat or falls as old results leave and could freeze the exit tuner and Smart Buy's learner for good. The window's count is still the evidence in the bar. (2) Backstops: the tuner hands back to the old weekly clock when its last finished run is a week old, and the learner gate to the old hourly clock when its last look is an hour old, so a stuck counter can never hold a look longer than the old rule. (3) `more_checks_min` rises at most one check (3 to 4) on a thin record, so B's loss cut is delayed by at most one check. (4) The paper-bets-per-game cap is back to the fixed `SB_PAPER_PER_GAME` (bets on one game move together, so extra ones would inflate paper evidence). (5) Turning the switch off clears a short saved evidence-pacing wait, so the tuner's old clock applies at once.

#### Heartbeat and calmer wording when the Mac is unreachable (#1165)

**Area:** Watcher / web app

The watcher logs a heartbeat: one "watcher running" line per 10 minutes, and a line naming the gap when the Mac slept or was paused. When the phone is online but cannot reach the Mac, the banner now says "Last heard from your Mac Xs ago" (an offline phone keeps "Updated ..."). `tools/check_air_reachable.py <address> [--watch]` checks from another machine whether the Mac answers.

#### Live spring: one live win chance, a live-state loss cut, a quick sale retry

**Area:** Selling (loss cuts, failed-sale retries) and the live model

Pete's direction (2026-12-11): the engine should be nimble, "a little spring", reacting each second per game, with no fixed clocks. Three pieces, all
ON by default, each behind its own kill switch (Settings key ending `_off`, default False; killed, junk or an unreadable settings file all mean the OLD
behaviour). Switches: `live_posterior_off`, `live_cut_off`, `sell_retry_spring_off` (Settings page and the web app, shared keys).

**(a) One live win chance per pick (`live_posterior`).** The live model's chance (`_ecs_model`, calibrated like the live sellers) is blended with the
Kalshi mid of the pick's side: `p = w * model + (1 - w) * mid`. `w` starts at `LVP["w0"]` (0.50) and grows to `LVP["wmax"]` (0.85, never 1) with the
league's pooled CUT evidence (`lv_evidence`, from `chooser_live_fraction(league, "CUT")`: 0 at the day-one share, 1 on the strict gate). So the mid, the
better judge today, dominates until the model's own record earns trust. It reads memory only (a held `BOOK_DEPTH` copy no older than 15 s (`LVP["book_age"]`), two-sided,
no wider than `LIVE_SPREAD`), is cached one second (so it moves with every 5 s manage tick) and returns None for a game not in play, no book, the
kill switch, the backup copy (Pi) or any error; with no model for the bet it returns the mid with model weight 0.

**(b) Live-state loss cut (`live_cut_leg`) replaces the half-game clock for a graduated share.** `stop_loss_leg` used to refuse every cut before
`SL_DEFAULT["prog"]` (50%) of the game. Now, for a position in the chooser's CUT share (`chooser_grad_member`: a stable hash bucket; 10% from day one, up
to 50% as pooled evidence grows, everything on a league's strict gate), a cut may go early when the posterior hold value of one contract is clearly
under what a sale nets after Kalshi's fee: `p <= bid - FEE_RATE*bid*(1-bid) - edge`, with `edge = 0.02 + 0.03 * (1 - evidence)` (`live_cut_cond`).
Everything else stays: a fresh score, in play, not at a break, under 50% and far enough below the pregame chance, Pause off, the daily cap
(`chooser_grad_act_ok` with the weekly budget off: it is not a buy; includes Full auto on and not braked, i.e. the loss limit), and a model for the bet
(the mid alone never opens the clock). A cut that got there through the live rule confirms on a short run (`LVP["confirm"]`: 2 checks over 10 s, never
longer than the usual 3 over 3 minutes: `live_confirm`) because the posterior moves every tick; any other path keeps the usual confirmation. The old
clock (and the #193 early-cut rule) remain for everyone not in the share and for every unreadable input. Past the half-game mark nothing changes.
Known: on day one the shrink toward the mid makes the live cut rare (the model must sit well under the book); it loosens as evidence accumulates.

**(c) Quick sale retry.** A failed combo loss cut was retried on a fixed 5-minute clock (`LOSSCUT_CLOCK_SECS`, max 6) and a failed single sale waited
10 minutes then an hour. With the spring on: the retry waits `retry_backoff_secs(spread, n)` = 15 + 600 x spread seconds (15 to 90), doubling per
further try up to 600 s; combos allow 12 such tries (`RETRY["combo_tries"]`), and the move triggers (score, price, line) are unchanged. For singles,
`SELL_FAIL_MAX` (3 refusals in a row) still starts the wait, but it is the short one, doubling per round; after `RETRY["move_tries"]` rounds the old hour
returns; a wait ends early (at most `move_tries` times) when the bid has moved by the larger of 2c and the spread since the refusal
(`sell_backoff_left(..., bid=)`). A 429 cooldown (`acct_cooldown_left`) always holds. Kill switch off: the old constants, text and waits (still in source).

Tests: new `t_live_spring.py` (blend, rule edge, member / non-member, every switch and unreadable settings, stale / one-sided / missing book, the act-time
limits, `stop_loss_leg` wiring, short confirmation, retry backoff, move trigger, 429, caps); `t_losscutclock.py` and `t_ledgersales.py` now pin the
old waits with the retry switch off.

#### Pooled evidence gate: one shared rule instead of per-league n=30 minimums

**Area:** Full auto (per-game chooser), Self-tuning, Combo cut-off, Board words

Pete's direction: no hard limits, small mistakes early are fine. A league used to have to collect 30 (or 20, or 40) results of its own before the money actions it tunes could act at all. `POOLG` and the helpers `pooled_on`, `pooled_weight`, `pooled_shrink`, `pooled_share_calc` and `pooled_need` replace that with one shared hierarchical gate (issue 1179).

How it works. A league's chance that an action beats the old rule is shrunk toward the all-leagues chance by w = n / (n + k) (k = 30, the old minimum). The evidence count is the league's own plus a borrowed part of the pool's. `chooser_grad_calc` (the existing graduated rule) turns that into a share: 10% from day one, up to 50% as the pooled chance and count grow, halved on clearly bad real fills. A chance under a half drags the share down toward a 5% floor as it falls (never zero, never a binary on/off), and the share is capped at 50%.

Where it applies:
- Per-game sell, cut and hedge slices (`chooser_grad_refresh` now also keeps the pooled shares in `CH_GRAD["frp"]`, read by `chooser_live_fraction`).
- Per-game double down: gets a graduated share for the first time (`dd_gate_src`; it had only the strict gate), and only in a league with at least 5 double-down episodes of its own (no day-one share from nothing, never the all-leagues fallback). A share-based double down is a trial: it is tagged `explore`, its stake is checked against and counted in the weekly exploration budget, and its row feeds the bad-fill halving. Still once per combo and at most 2 a day, and every buying check still runs.
- Limits on borrowing: a league whose own record is against the action (own chance under a half) is never lifted above what its own record alone would give; the 5% floor holds only while the evidence is not against the action (for double down: at least a half) and no halving applies, so refuted evidence and bad fills can go under it, and under 2% reads as 0. A thin league's cut-off level is never lower (looser) than its sport's.
- The combo cut-off (`_cut_level`): a thin league or everyone-record leans on its own level by n / (n + 30), never under the 95% start.
- Self-tuning minimum own results (`pooled_need`) for the replay and sale-bar judges: the old minimum lowered by the pool's size, never under 10 of the league's own (the evidence bar needs 10 changed bets anyway, and the bar itself is unchanged).
- Board words: a combo with few bets is read at a smaller z (ramped to full at 30 bets) instead of being skipped.

Deliberately NOT pooled: the strict gate (`chooser_gate_rows`) stays the only 100% rung; the hedge still waits for 10 real fills; loosening a loss guard (the stop-loss, feed and break knobs, the hedge knobs) still needs the league's own results (a borrowed value may only move stricter); the hedge-cap $150 ceiling and honest-hedge check. Every safety floor holds: fresh score, in play, two-sided book, cost floor, Pause, daily cap, Full auto's limits, the weekly exploration budget, and fail-closed on unreadable data.

Kill switch: `pooled_gate_off` (Settings, default False = on; True, junk or an unreadable settings file = the old fixed minimums run exactly as before, read at use time so turning it off is immediate). Registered in the CFG defaults, `SHARED_KEYS`, `WATCHER_SYNCED` (engine and `combo_watcher.py`), the phone screen and `settings.js`.

Tests: `t_pooled_gate.py` (kill switch and registration, shrinkage maths, share day-one, smooth growth, floor and cap, the wiring with the switch read at use time, the double-down share, the refresh, cut-off, tuner minimum, board words, and mutants: floor dropped, pooling dropped, kill switch ignored, cap, drag, own-results floor).

This changes money gating and needs an Opus review.

#### Proof board, knob census and ECE sheet: three measure-only tools (issues #1180, #1181, #1182)

**Area:** Research tools (nothing in the app changes)

Three read-only tools for the "how do we know it works" question. None of them touches an order, a size, a setting or the engine.

`tools/proof_board.py` runs each existing gate report (live entry, live win-chance stack, slate management, hold veto, chooser, early cut, refused offers, plus the no-gate reports for double-down, resting sells and singles vs combos) and prints one line per feature: PROVE, COLLECTING or KILL, with net cents per contract after the report's own costs and the range it prints. QUALIFIES and PASS read as PROVE. FAILS, FAIL and REFUTED read as KILL only when every gated cell says no. Everything else, including a report that has no gate or could not run, stays COLLECTING: the board never invents a PROVE. `--from-dir` reads saved report text instead of running the reports.

`tools/knob_census.py` reads the engine source (it never runs it) and lists the sell sinks, the functions that reach them, and the fixed bars inside, split into literal, fixed, default and plumbing. It also prints a recommended retirement order. `docs/design/fixed_bars.md` holds the snapshot and the reasoning.

`tools/ece_all.py` prints one expected-calibration-error line per probability model (line fairs, in-play fair, market fair, live win-chance sources, the chooser's win chance) on a frozen 30% holdout chosen by a hash of the id. A missing table says SKIPPED and a thin one says COLLECTING.

Counts, cents and percents only: no balance or account value is read or printed. Tests: `t_proof_board`, `t_knob_census`, `t_ece_all`.

#### Single games vs combos: a return tracker and a graduated single-game nudge

**Area:** Panel (building the day's bets)

The tracker. Over the first 512 settled bets singles returned about -15% and combos about -25% after fees. That gap is noise-level (about an 80% chance singles are really better), and when a bet is sold early matters more than whether it is a single or a combo. So the planner now measures both from its own ledger and lets the evidence decide how much to lean on singles. `svc_post` reads the settled `ledger` rows (kinds win/spread/total = single, combo = combo; status won, lost or sold) and keeps, per bet type and per path (held to the end, or sold early), the count, the stake-weighted return after all fees (the selling fee is already in `cost`) and a shrunk spread (same-day bets are partly one outcome, so they count as less than independent). Leagues are pooled with a normal-normal shrink, so a league with a few bets leans on the pool. No time window and no dollar fields: counts, percents and chances only. A combo that spans leagues ("nfl+nba") is its own pooled unit. The evidence number is the pooled chance that singles return more than 0 after the 4-5c round trip, which is a stricter bar than beating the Kalshi mid.

The nudge. `choose_panel_nudged` (the only caller of `choose_panel`, in the panel builder) builds the old panel first. Then a share of eligible singles (spreads and totals included; never combos, never bets in play or already started) gets `prio` +0.05 and the panel is chosen again with a budget capped at the old panel's own stake. The new panel is used only if it is a pure reorder: no more bets than the panel size, no more total stake than the old panel, every bet one that already passed `_qualifies`, every stake exactly its own `_size`. Anything else, any error, an unreadable ledger or no eligible single in the share returns the old panel unchanged. The panel is built twice when the nudge is live (extra compute only). `choose_panel`, `_qualifies` and `_size` are untouched.

The share (`svc_frac_calc`, `chooser_grad_calc`): 10% of eligible singles from day one (a small exploration allowance), growing to at most 50% as the pooled chance rises and the settled count grows to 40, halved at 15, 30 and 60 bets when the chance is under 0.2. It never falls under a 5% floor (exploration stays alive and recovers on its own) and never exceeds 50%. A stable sha256 bucket (own salt `single-nudge-v1`, nested as the share grows) picks which singles are in the share. A failed ledger read (`store_rows_strict`) is no nudge at all; a readable empty ledger is the day-one share. Hourly cache.

Never touches: total stake, the bankroll, the daily cap, the loss limit, streak, max open, Pause, the master switch, fresh score, the two-sided book, the cost floor or any sell logic. It does not buy, sell, size or edit a limit.

Kill switch: `single_nudge_off` (Settings, default False = follows its evidence; True, junk or unreadable = off). Registered in the CFG defaults, `SHARED_KEYS`, `WATCHER_SYNCED` (engine and `combo_watcher.py`) and the phone and settings pages (`settings.js`). Every nudged change is recorded in `single_nudge_log` (record only) and noted on the console every 6 hours.

Report: `python tools/single_vs_combo_report.py [--db FILE]` (read-only) prints counts, type-by-path cells, the singles-minus-combos gap, per-league cells, the sold-early mix and the current share.

Tests: `t_single_nudge.py` (kill switch and its registration, the tracker maths, the share's day-one, floor and cap, fail-closed reads, the never-more-stake and pure-reorder guards, source scans, the report tool, and mutants for each guard).

#### Yesterday card and Results totals count single-game bets (#1189)

**Area:** Results / Yesterday recap

The Yesterday card and the Results totals were built from combos and the panel only, so a finished single-game bet (a live entry, a standing order, a manual tap, a full-auto sale) never showed. The recap now adds finished singles from the ledger for the same Pacific day, labelled single, once each (a panel single already on the card is not added again). Results adds singles to settled, won, cashed, staked, returned, best, and the day and week bars. The streak stays panel-only. The tier, proof and edge panels stay combo-only.

ROADMAP: none

Follow-up: the recap drops a ledger single only when the matching panel single was really bought, so an idea that was never bought cannot hide real P&L.

### Added in release 2026.12.12.197 (folded from docs/changes)

#### Post-196 cleanup from the release reviews

**Section:** Settings, Game page, Results, Autopilot, setup guide

Small fixes found in the reviews of release 196 and the two PRs before it. No new settings and no change to what the Mac buys or sells.

- The "Other live games" strip on a game page refetches the Games list when it is more than a minute old, and fills in without redrawing the page.
- The new Settings toggles are worded in plain English (no "pooled evidence gate", "evidence-scaled sizing" or "win-chance blend").
- The card shadows follow the app's own light/dark choice when one is set, not only the phone's.
- The value chart can be read with the keyboard: Tab to it, then Left and Right (Home and End jump to the ends).
- Done on the share sheet goes back to the closed-bet page instead of closing everything.
- A busy file lock (a timeout) no longer crashes the Undo and dismiss actions that did not handle it: they change nothing and log one count-only line.
- The Results day bar cannot fail on an unknown bet status.
- The evidence-pacing backstop restarts its clock after it hands a look to the old timer (it used to stay stale and never pace again).
- A double down's exploration spend is kept under its own key, so a sale's release on the same combo cannot drop it.
- FRIEND_SETUP.md now says the sharing switch controls the shared pool.

ROADMAP: none

#### Cell skip: Full auto stops buying from clearly losing league and bet-type cells (#1203)

**Section:** Full auto, Settings

Full auto now leaves out a new bet when its cell (bet type, league: for example NBA combos) has a clearly losing settled record. It can only leave bets out. It never adds a bet, resizes one, loosens anything, or touches your limits, the manual panel, or any sale.

- **Evidence:** the ledger (Kalshi's own fills and settlements), newest 150 settled bets from the last 90 days per cell. Net = `back - cost`. **Fee finding:** the ledger's `cost` already holds every fee (buy, sell and settlement) and `back` is the gross sale plus payout, so `fees` and `sell_fees` are NOT subtracted again; doing so double-counts them (it turned, for example, the NFL combo cell from about -32% into the -52% a quick query showed). The real returns on the Air at build time were about NFL combos -32%, NBA combos -44%, NHL combos -22%, college basketball combos -11%, mixed combos -17%, college basketball singles -28%, NFL singles -47%.
- **Rule:** a cell is skipped when it has 20 or more settled bets on 5 or more different days, a negative return, and the upper end of a day-clustered one-sided 95% range is still under -2%. Today that is only NBA combos (return -44%, upper end -20%); the other losing cells have too much spread (a 15% win rate swings a lot) to be "clear" yet, and they join automatically when the record firms up.
- **Recovery:** a stable 10% share of a skipped cell's bets (a hash of the bet id, not random per pass) still goes through so the cell keeps producing results, and rows age out of the 90-day window. The table is re-read every 10 minutes, so a cell leaves the list as soon as its range no longer clears.
- **Scope:** combos and singles/lines in the Full auto buy pass only. Early (resting) entries, killer deals, the manual panel, ideas and all sells are untouched.
- **Fail closed:** a bet whose own check fails is left out. An unreadable ledger keeps the last good table for up to 6 hours, then skips nothing (the old rule); it never skips on a guess.
- **Kill switch:** `cell_skip_off` (Settings, default False = on; True, junk or an unreadable settings file = off = exactly the old behaviour). Registered in the CFG defaults, `SHARED_KEYS`, `WATCHER_SYNCED` (engine and `combo_watcher.py`), the phone `switch()` and `settings.js`.
- **Logging:** one console line with a count; no dollars or balances.
- **Tests:** `t_cell_skip.py` (switch and registration, the maths on the fee-semantics case, skip-only subset scan, recovery share, fail closed, mutants).

ROADMAP: none

#### Look-ahead: full auto reads tomorrow's games early (#1204)

**Section:** Full auto / Panel (daily leagues)

Full auto rebuilds the panel every collection round and adds extras, but `week_games` only saw today's games (or tomorrow's
with `next_day` on). Games Kalshi lists a day ahead stayed invisible until the window reached them. From 4 PM Pacific until
the 4 AM change (`look_ahead_window`), a daily league now also reads the next panel day's games and full auto may add a few
single bets on them as extras.

**Kill switch:** `look_ahead_off` (default False = on). Registered like the other `_off` switches: `CFG`, `SHARED_KEYS`, the
engine's `WATCHER_SYNCED`, the watcher's `SYNCED` and `SET_KEYS`, the phone settings screen and `settings.js` (plain-English
toggle). `look_ahead_on()` is `kill_allows("look_ahead_off") is True`: a junk or unreadable settings file is off.

**What it does**
- `week_games(markets, ahead=True)` labels tomorrow's calendar day `AHEAD_LABEL`. The plain call is unchanged. It reads the
  markets `fetch_markets` already returned: no extra Kalshi page and no extra request (`fetch_series_raw` takes every open
  market of a series with no date filter). The 429 handling is untouched and still fails closed.
- Covered: daily leagues (`by_day()`), and Mix with `mix_window` 0, with `next_day` off. Not covered: football and any league
  on a weekly slate, Mix with a window, and `next_day` on (it already reads tomorrow).
- `panel_collect` splits tomorrow's games off before today's flow, so today's candidates, the recorders, the shadows and live
  games are exactly as before. They are calibrated like today's, then `ahead_singles` builds SINGLE bets only, tagged
  `ahead` and `ahead_day` (the panel day of the game). The soonest `LOOK_AHEAD["max_games"]` games per league are read, which
  bounds the work.
- Extra checks for these games only (`ahead_game_why`): a two-sided Kalshi book (a bid and an ask on both sides, bid above the
  floor, buy/sell gap within `max_spread`), a sportsbook line and chance on both sides, and that line no older than
  `line_age` (3 hours; `line_stale` only covers the last 4 hours before a start). A game missing a bid or a read time is
  left out. The funnel counts what was left out and why (`fun["ahead"]`).
- `build_panel(..., want_ahead=True)` (only the approved panel's extras ask) returns the picks under `ahead`, never in `items`:
  chosen the usual way inside `look_ahead_budget` (a share of the budget, `LOOK_AHEAD["share"]`) and `max_items` bets, none on
  a game today's panel or an open bet already has, through the same low-credit and Smart Buy filters. Drafts, the sport views
  and the paper copy never get them, so the paper copy starts exactly as before.
- `panel_pass` adds them to the extras only while the switch is on AND full auto is on. They are left out of the "new good bet"
  notice.

**Every limit still applies.** The full-auto pass takes them through the same sizing, the fal_filter evidence filters, the
share guard (`FaShareGuard`), timing and closing-price vetoes, Smart Buy, the fresh price check, bankroll, the daily cap, the
loss limit, the streak, the open-bet limit, Pause and the master switch. On top: look-ahead bets together stay inside
`look_ahead_budget` of the budget AND of the daily cap. `panel_add` enforces the same share for a tap in Build, and skips them
when the switch is off. `_fa_candidates` drops them when the switch is off and `panel_exec` skips a waiting one with a plain
note. A look-ahead bet whose price moved is skipped, never swapped (`_replacement`). `odds_interest` ignores them, so they
spend no odds credits.

**Own-day accounting (only ever more conservative).** A look-ahead bet stays in today's real row and counts toward tonight's
spend, open stake, open count and loss as any bet does. `_fa_in_day(d, c, day)` also counts it toward its own `ahead_day` in
`fa_check` and `FaShareGuard`, so after the 4 AM change it is counted in the new day's cap, open bets and loss limit too. It
can count in more places, never fewer. A scheduled look-ahead bet not bought before the change is simply not bought (`panel_exec`
reads only the current day's row), and the new day's `build_panel` skips the game through `account_held`.

**Waiting bet at the 4 AM change.** Closed out by `panel_close_stale_ahead` (release 2026.12.13.199, see "Added in release 2026.12.13.199" below): a look-ahead bet left in the previous day's real row no longer holds a slice of the new day's cap and open-bet room.

**Known gap.** Look-ahead bets are extras of an approved panel. On a day with no games today there is no draft, so no approved
panel and no extras: they only appear after today's panel is approved.

Tests: `t_look_ahead_fa.py` runs it through the real full-auto loop. `t_look_ahead.py` (registration, window, labelling, the checks, the pool, own-day counting, the switch, source scans and
mutants).

ROADMAP: none

### Added in release 2026.12.12.198 (folded from docs/changes)

#### Post-197 cleanup

**Section:** Full auto (cell skip), Live page, Settings

Small follow-ups to release 197. Nothing here adds a buy, resizes a stake or loosens a limit.

- **Cell skip, undated rows (`cell_verdict`).** Dropping undated rows can make the skip fire MORE than before (25 dated losers hidden by 20 undated winners now skip); it only leaves out more bets. The t-value part can only skip less.
- **Cell skip detail (`cell_verdict`).** A ledger row with no closing time no longer counts toward the 20-bet or 5-day minimum and is no longer kept outside the 90-day window (it was used as a day of its own); undated rows are dropped. With 5, 6 or 7 closing days the day-clustered range uses the one-sided 95% t-value for that many days (`CELL["t95"]`: 2.132, 2.015, 1.943) instead of z = 1.645. A t-value is never below z, so the upper end can only move up and a cell can only be skipped less often, never more. Eight or more days keep z. The `cell_skip_off` comment in the CFG defaults now says what the rule is (one-sided 95% upper bound under -2%).
- **Settings words.** "Turn off the losing-cell skip" is now "Turn off skipping losing bet types"; "a cautious range that is still under zero" is now "a record that is still clearly losing even allowing for luck".
- **Share sheet Done (`moments.js`).** Done restored the saved HTML of the closed-bet page but not its event wiring or its page id, so the value chart could no longer be dragged or arrow-scrubbed. It now saves and restores `S.comboOpen` and the push layout and calls `wireScrubs` on the restored sheet.
- **Keyboard readout (`charts.js`).** The value chart's reading box stays `aria-live="off"` for a finger and turns `polite` while the chart has keyboard focus (`vcLive`, on `:focus-visible`), so screen readers hear each arrow-key point.
- **Logging.** The panel's look-ahead error line (`build_panel`) logs only the error type, not the message. No balances or amounts are logged.
- **Tests:** `t_cell_skip.py` (B10 to B17, mutants E9 and E10), `test_share_scrub_ui.py` (Done then drag and arrow keys; reading box silent for a finger, polite for the keyboard).

ROADMAP: none

#### Retire the fixed 95% hedge bar from the per-game chooser (north-star PR 11)

**Section:** Selling and hedging (per-game chooser), Settings

**Money-gate change.** It can make the per-game chooser hedge (a buy of the other side) in a case it never saw before. It adds no new order path, no new
sale and no new buy: the live chooser hedge (`chooser_hedge_pick` and `chooser_hedge_act`) is unchanged and still acts only inside the HEDGE action's own
evidence gate or graduated slice (a league's strict record, or the 10% day-one share that needs 10 real SELL/CUT fills first, backed down on bad fills).

**The bar that goes.** `HEDGE_LOCK_SHARE` (0.95, self-tuned per league by the knob stepper) lived in `hedge_beats`. Besides the old rules path, `_chooser_inputs`
used it as a prefilter: the chooser was shown a hedge (`hedge_c`) only when the hedge already locked in 95% of the real cash-out offer. So a fixed
number decided what the chooser was allowed to weigh, although `combo_decide` already compares HEDGE, SELL and HOLD in cents per contract after fees for
that one bet (its chance, risk scale, price paid, real offer, slip and the hedge haircut) and picks a non-HOLD action only when it beats HOLD by more
than 5 cents. The live hedge act already passes `whole=0.0` to `hedge_fresh`, so the bar only bit in these inputs.

**What changes (`hedge_share_retired`, used in `_chooser_inputs`).** With the switch on and every number the comparison needs known for THIS bet (a fresh
score, its chance, its risk scale, what was paid, a real sell offer, the slip), a hedge that fails the 95% bar is still handed to the chooser, and
`combo_decide` decides per bet whether hedging beats selling and holding. Any number missing, a stale or missing score, an unreadable value or settings
file: the old `hedge_beats` bar stays in charge (fail closed). With no real offer nothing changes (the bar never applied there).

**Single-sourced, cannot starve a sale.** Only `chooser_hedge_pick` asks for the retired hedge (`_chooser_inputs(..., retired_hedge=True)`). Every other caller (the live sell
pick, cut, double down, the review and every record) gets exactly the inputs it always did, so SELL, CUT and the live pick decide as before whether or not a hedge could
be placed (guards, confirmations, Full auto room, trial budget, loss rules, shrunk numbers). The hedge pick runs only after the sale and cut picks found nothing, so the
retired hedge acts only where the old code held. Tests: a grid showing default callers equal the original inputs with the switch on, a one-call-site check, and mutants.

**Untouched floors.** The hedge must still lock in at least what was paid (`hedge_lock_cost`), fit the hedge cap, cover the whole position, and the
auto-hedge setting must be on. A hedge still needs a fresh score, a game in play, a two-sided book, the existing 3-check confirmation, Pause, the daily
cap, Full auto's outer limits, the strict HEDGE gate or graduated slice with its 10 real fills, the weekly exploration budget, and a re-read of the
fresh price before the order (`chooser_recheck`, `hedge_fresh`). The rules' own auto-hedge (`auto_sell_now`, the 95% share) is unchanged and is the fallback.

**Kill switch `hedge_share_off`** (Settings, default False = on). True, junk or an unreadable settings file = the old bar gates the chooser's hedge
exactly as before (strict tri-state read through `kill_allows`, at use time). Registered in `DEFAULTS`/`CFG`, `SHARED_KEYS`, `WATCHER_SYNCED`, the watcher's
`SYNCED` and settings payload lists, the engine Settings page and `settings.js` ("Turn off the per-game hedge choice").

**Honest status.** This is graduated, not proven. The proof board has no PROVE verdict for the chooser's HEDGE action; read `tools/proof_board.py` on the Air
before the share grows past the day-one slice. The record the gate reads now mixes episodes from both definitions of "a hedge was on offer". Log lines
carry no balances or amounts.

**Tests:** `t_hedge_share.py` (A switch and registrations, B evidence needed, C inputs on and off with each floor, D a 360-point grid showing switch-off equals the
original expression, E the decision, F mutants: switch ignored, unreadable read as on, slip or score not required, switch ignored by the helper, bar
dropped for everyone, retirement removed, hedge cap dropped).

ROADMAP: none

### Added in release 2026.12.13.199 (folded from docs/changes)

**Section:** Full auto (look-ahead, cell skip, slate feed)

#### Look-ahead and cell-skip tightening (#1203, #1204), money path, every change only tighter or an accounting correction

- **Slate feed trim (#1204).** `slate_feed_off_pass` (the feed-off comparison that can REPLACE the real buy list when the feed is dropped) now takes the same 30% look-ahead share trim as `_full_auto_pass`, through ONE helper `look_ahead_fit(c, s, guard, a_left, a_taken, why_g)` that both loops call (trim to what is left of the look-ahead room, zero under `PANEL_OWN_MIN`, ask the share guard again, count it on take). `a_left` is passed in. Look-ahead items are also skipped by the feed's own resize/reorder, so the feed can neither enlarge nor revert one. Only ever smaller.
- **4 AM close-out (#1204).** `panel_close_stale_ahead(now)` (called at the top of `panel_exec`) closes a look-ahead bet left in the PREVIOUS panel day's real row: `scheduled` becomes `skipped` with a note; `buying` for over 300 s becomes `check` (never skipped, never retried), the same rule today's row already follows. STATE ONLY: it places no order, adds and resizes nothing, and touches only look-ahead items of a day that is over. This replaces the old "Known behaviour (waiting bet at the 4 AM change)" paragraph in CLAUDE.md: such a bet no longer holds a slice of the new day's cap and open-bet room. The `look_ahead_off` kill switch is untouched (`look_ahead_on` and every call site are as before).
- **One roll per bet in the cell skip (#1203).** `cell_through` is now keyed on the bet's sorted leg tickers (`cell_bet_key`), not the candidate id, so `single:T`, `line:T` and an early/look-ahead entry for one market share ONE ~10% roll instead of one each. No readable ticker = not through (skipped), as before. This can only let the same or fewer bets of a skipped cell through.
- **Full auto's own evidence (#1203).** `cell_table` still builds the all-ledger verdict, and now ALSO judges the cell on Full auto's own settled bets (`cell_own_legs`: its `bets` record plus swapped-in bets, mapped to ledger rows by leg tickers). A cell skipped by EITHER is skipped. Manual winners can therefore no longer hide a losing Full auto record. Ownership unreadable = the all-ledger rule alone, exactly as before. Read-only. Plain statement: this only adds skips; it never removes one.
- **Not changed:** bankroll, daily cap, loss limit, streak limit, max open bets, Pause, `look_ahead_off`, `cell_skip_off`, the window. No new automatic money movement.
- **Tests:** `t_look_ahead_fa.py` (feed-off trim, helper, close-out, mutants), `t_cell_skip.py` (C8 one roll per market, D6 to D10 own evidence, E11, E12).

ROADMAP: none

#### Game clock no longer jumps back up (issue #1216; display only)

**Problem.** On a basketball (and hockey, AHL, EuroLeague, college) game sheet the clock counted down on its own between
polls, then suddenly jumped back up. `clkNote` in `watcher/spa/game.js` kept the local countdown running for up to 25 s
after the server showed the SAME time twice (timeout, free throws, dead ball), then reset to the polled value.

**Fix (`watcher/spa/game.js`, `scenes.js` `curClock`).** One helper, `clkVal`, gives the shown time for both the clock and
the power-play timer. Inside a period the shown value never goes up. It ticks only after two polls showed the clock moving,
at most `CLK_TICK_MAX` (10 s) past the last poll; a poll that is behind our tick holds the shown value; a new period label or
a source that rewound by more than `CLK_REWIND` (5 s) resets it.

**Money paths.** None changed. The ticking clock lives only in the page (`S.clk`); no engine or watcher code reads it (a
test checks this). Time-left inputs for decisions still come from the polled score text on the server.

**Tests.** `tests/suite/t_game_clock_monotone.py` (node): running, stopped, free throws, late poll, behind-tick, new period,
rewind, wobble, hockey, with mutants.

ROADMAP: none

#### Live soccer pitch and baseball diamond scenes (#1224)

Display only, in `watcher/spa/scenes.js` / `scenes.css` beside the hockey rink and basketball court. They read ONLY the scoreboard row `fetch_scores` already fetches (no extra call): `_soccer_scene` / `_baseball_scene` put a side-neutral `scene` on the live row, and `api_game` returns it via `leg_score`.

- Soccer: the ESPN clock on a 90-minute rail and card pips, with a goal or red-card moment when the row's own `details` list gains one. No list = clock only; counts are never guessed from the score; an own goal names no side.
- Baseball (sport `mlb`): inning, bases, outs and count only for the keys ESPN sent, and a run ripple when the two scores' sum rises. The app has no MLB league yet, so the diamond appears only once a baseball row exists.
- Moments never play for the first look, a drop, or under reduced motion / the motion kill switch. Never fake a field the feed lacks.

Tests: `t_fieldscene.py`, `t_fieldscene_logic.py`, `test_fieldscene.py`.

ROADMAP: none

#### Mechanical cleanup after #1213, #1194, #1197, #1196, #1168 (issue #1225)

**Problem.** A batch of small follow-ups: the trade ticker made extra history reads outside the history lock and dropped read
errors silently; the lock-free fallback write of the unsure-order ledger could lose its own entry to another process; resting
sell evidence skipped canceled rows with an empty or NULL order id (`NULL NOT IN (...)` is never true), so quiet expiries were
undercounted; the evidence-pacing `seen`/`cum` counters were updated with no lock; some pooled-gate tests only scanned source text.

**Fix.** `trade_ticker`: all history reads under one `_SLOCK` hold, failures go to `klive_log_once`. `mark_unsure_key`: the
lock-free fallback writes, reads back, retries up to 3 times, and raises (entry kept in memory, as for any failed write) if it
keeps being overwritten. `rts_evidence`: a canceled row with no order id is its own quiet expiry. `EPC_LOCK` (re-entrant) around
`sb_epc_counts`, `sb_epc_cum` and `epc_gate`. `live_confirm`: docstring only.

**Money paths.** No gate loosened. The `rts_evidence` change can only ADD losses, so resting-sell sizing gets tighter, never
looser. The ledger change is fail-closed (an entry that cannot be confirmed stays blocking in memory). The EPC lock only
serialises existing reads and writes; lock order is `EPC_LOCK` then `_SLOCK`. Not shipped: stake in the sell log line (ambiguous).

**Tests.** `t_ticker_escape.py` (node, real `esc`/`tkrRow`), `t_trade_ticker.py` (lock held, failures logged),
`t_ltt_sizing.py` (ledger read-back and retry, NULL/empty coid evidence), `t_evidence_pacing.py` (threads), `t_pooled_gate.py`
(section H: floor_from=0.5, dd_min edge, explore row). G8 (`chooser_dd_act`) stays a source scan.

ROADMAP: none

#### Record final verdicts for non-sports measure-only tools (issue #1235; docs only)

**Problem.** `docs/design/new_profit_surfaces.md` (#1223) found no recorded final verdicts for wxtail, tempdead, flscan,
parity, cryptofair and the Polymarket gap recorder.

**Change.** New `docs/design/non_sports_verdicts.md`: per tool, the sample size, an after-fee edge with an honest range, a
verdict (kill / keep measuring / promote) and the rule that would change it. wxtail, tempdead and the Polymarket gap are
killed; flscan, parity, cryptofair and the BTC/gas shadow keep measuring; nothing is promoted.

**Money paths.** None changed. No trading code, config or tool was edited; reports were run on copies of the data.

**Tests.** None needed (docs only).

ROADMAP: none

#### Test hardening and wording follow-ups to #1231 (no behaviour change)

- `tests/suite/t_evidence_pacing.py` (group RL): the lock test for `sb_epc_counts` / `epc_gate` now opens the real race window. `EPC` is a dict whose read of `seen` sleeps AFTER reading (so all threads hold the same old `prev` before any updates `cum`), and the gate's `mark.get` sleeps (so all threads read the same last mark before any takes it). Copies of both functions with `with EPC_LOCK:` removed must fail these checks (unlocked: `cum` = 130 not 60, 8 of 8 gate looks taken).
- `tests/suite/t_ltt_sizing.py` (E): the NULL-coid cancel check's message no longer claims the old code read 0 trials (with no fill rows the old subquery was empty and the count was already 2). A new check adds a fill row on another order, which is the case the old code undercounted (expects 1 win, 3 trials).
- `klive_log_once` prints `live data not read (<what> <key>): ...` instead of `live score skipped (...)`: it is also used for game detail, scenes, plays and the action feed, not only scores. `t_robust.py` follows the new text.

ROADMAP: none

#### 15-minute commodity round-trip scalp study (issue #1249)

**Section:** Fair prices and data (measure-only studies, next to the 15-minute commodity shadow)

MEASURE-ONLY. No order code, no account or key access, nothing decides from it. The question: in Kalshi's 15-minute commodity markets
(gold first) can we BUY and rest a limit SELL k cents higher and consistently net a few cents after fees and failed fills? This is not the earlier
hold-to-settle test (about -6c, `docs/design/non_sports_verdicts.md`).

**Recorder (engine, `nfl_combo_planner.py`).** The existing 15-minute commodity shadow (`c15_run`) now also writes `c15_tob`: public yes bid and ask,
their sizes, last, strike, time into the window, from the same single public read per series it already makes. Cadence: gold every 5 s, the other
series every 10 s (`C15["scalp_fast"]`, `["scalp_every"]`); `c15_snap` keeps its own 15 s clock. The watcher loop interval went from 15 s to 5 s
(`c15_shadow_loop(odds, every=5)`); the per-series interval gate keeps request volume at one read per series per 5-10 s, public data only, behind the
existing cooling/429 pause and jitter.
- KILL SWITCH `scalp15_record_off` (default False = recording on). True, junk, or an unreadable settings file stops the extra rows and restores the
  exact old 15 s behaviour (`_scalp_on()` via `kill_allows`). `commodity15_shadow` still gates the whole shadow.
- DISK BOUND: `c15_tob` live rows older than 7 days (`scalp_keep_days`) and anything beyond 600,000 rows (`scalp_max_rows`) are pruned on write.
  A gold row is about 150 bytes, so the cap is roughly 90 MB worst case and normally far less.
- DATA TERMS RISK: Kalshi's public market-data endpoints are read without credentials at a polite rate, and we only store derived quotes for our own
  research. The terms may restrict redistribution or heavy automated polling; nothing here is republished, and the kill switch stops it at once.
  A Kalshi terms review is still advisable before this runs for a long period or the data leaves the machine.

**Backfill (`tools/scalp15_backfill.py`).** Public candlestick history (1-minute: close bid/ask plus the minute's bid high and ask low, no sizes) for
settled windows into a separate sqlite file, same table layout as `c15_tob` (`src='candle'`). Public GET only (allowlist helper from
`commodity15_backfill`), rate-limited, resumable, cached.

**Report (`tools/scalp15_report.py`, read-only, `mode=ro`, no network).** Named `scalp15_report.py` (the request said `scalp_15m_report.py`).
`python3 tools/scalp15_report.py --db <history.db> [--db scalp.db] [--series KXGOLD15M|all]`.
- Entries are chosen by STATE, never by clock: the first touch of each 1c price level per window and side (taker at the ask level, maker resting at
  the bid level; NO is the mirror of YES), at least 2 minutes left. The first 4 minutes appear only as a labelled CONTROL, excluded from the search.
  Distance from the strike is represented by the contract price level (no free spot-price feed; Pyth/benchmarks were not usable without credentials and
  were not worked around).
- Exits: resting sell at +k (k = 1..20), plus hold-to-the-last-minute, a stop at -3/-5/-10c, a 3-minute time exit, or stop5 + time. A stop sells at the
  bid with a taker fee.
- Fill model: a sell fills only on a LATER tick. Optimistic = the tick's bid high touches the target. Conservative (used for every verdict) = through by
  1c. A stop and a fill on the same tick count as the stop (worst case). A maker buy fills only if the ask trades down to (conservative: through) our bid.
- Fees: taker `ceil(0.07 * N * P * (1-P) * 100)` cents per order of N=10 contracts (1.8c per contract at 50c). Maker assumed 0 on the quadratic fee
  type, stated in the output; `--maker-coef 0.0175` is the sensitivity.
- Search: 10 states x taker/maker x k 1..20 x 6 exits x 99 levels = 237,600 nominal cells (heavily overlapping; levels pooled +/-2). Train on the first
  70% of days, pick cells with n>=40, positive mean, >=60% of days positive; judge ONCE on the held-out last 30%. 99% day-cluster bootstrap interval,
  Bonferroni over independent bands (state, mode, exit, k, level/5). The report prints cells searched, bands, expected false candidates, days of data.
- Verdict COLLECTING / NO EDGE / CANDIDATE. CANDIDATE needs test n>=100, >=3 test days, the guard-adjusted lower bound above 0, >=70% of days positive
  and a positive centre level. Also printed: ranked table, best-looking-in-sample list marked NOT PROVEN, the max-favourable-excursion distribution
  (median/p90/reach by level), a volatility profile by level with maker room, the whole-grid net by k and exit, and the early-window control.
- Honest limits: candle history is 1-minute (no sizes, intra-minute bid low unknown, so stops use the minute's close bid); the live recorder (5-10 s REST,
  not 1 s) is the real test; no underlying price; a 13-15 day sample.

**First result (candles, 13 days, 894 gold windows, 38,515 entry events).** Gold: NO EDGE. Whole-grid taker hold nets about -3.0c per contract at every k
(sell fill 82% at +1 falling to 35% at +20); every stop variant is worse (-3 to -5.7). Median spread 1c, but the 1.8c taker fee at 50c plus unfilled
positions drifting to settlement outweigh a few-cent target. Of 2,065 train-selected cells 503 were positive on test and none survived the guard.
Brent and Copper: NO EDGE; natgas: COLLECTING (5 days). Best-looking cells are listed as NOT PROVEN; with 237,600 cells searched a positive-looking best is expected by chance.

Tests: `t_scalp15.py` (engine group, no network): recorder rows, cadence, kill switch values, retention and cap; fee maths; taker and maker fill model
(touch vs through, no same-tick fill, stop beats fill); event construction; a planted edge is found and pure noise is not; verdict rules; report end to
end and byte-identical read-only; backfill rows match the engine table; isolation (no order/account words); break-and-run mutants (fee rounding,
dropped N, coefficient, THROUGH=0, same-tick fill, stop ignored, NO not mirrored, early leak, guard skipped, train/test overlap).
`t_commodity15_shadow.py` pins the legacy recorder (`scalp15_record_off` True) and its loop-interval check is now 5 s.

ROADMAP: adds "15-minute commodity scalp study: live 5-10 s recorder accumulates `c15_tob`; rerun `tools/scalp15_report.py` after 7-14 days for a CANDIDATE/NO EDGE verdict on the real tick data"

#### Theme / phone game page follow-ups (display only)

Low-severity leftovers from #1228. polish5.css's two card-shadow theme arms now use the `:where()` twin convention (no more bare `:root[data-theme]` at (0,3,0)); `login.html` honours the saved `cw_theme` (head script in try/catch, plus data-theme twins for its light rules); dead `.gpl` CSS removed from `phone_game.css`; the game strip reads "could pay $X" instead of "$X riding". No count-up, no trading code.

Tests: `st_theme_ux.py` extended (the specificity check now also catches `:is(`/`:` after the selector); `test_theme_ux.py` expects the new wording.

ROADMAP: none

### Added in release 2026.12.13.200 (folded from docs/changes)

#### Money-path priority on Kalshi's rate limit (#1253, #1257)

**Problem.** On the Air (2026-12-13 evening) the log showed 21 `account read retry (balance ...): HTTP 429`, 2 `account read failed (panel sizing)`
and 4 `panel sizing: your Kalshi balance couldn't be read`, with no buys for two hours. Panel sizing read the balance through the full account
read: fills over 200 days (paged), settlements, positions, and the balance LAST. The balance was the 4th or later request of a burst, so it was
the one Kalshi refused. Recorders (commodity 15-minute at up to about 60 public reads a minute after #1251, the nonsports ladder, live ticks)
share Kalshi's limit but only stood down for the account cooldown, never for a sizing read in progress.

**What changed (kill switch `balance_prio_off`, default False = on; True, junk or an unreadable settings file = exactly the old behaviour).**
- `balance_for_sizing()`: ONE request for the balance (not the four of the account read), at most 3 tries inside one call with at most 5 s of
  waiting in all (0.5 s doubling, jittered up to 25%, never under Retry-After, each wait capped at 2 s). A Retry-After over 2 s is not slept
  through. Each request keeps the existing 20 s timeout, so the worst case is about one slow request past the 5 s budget (about 25 s, only when
  Kalshi hangs; a plain 429 is a few seconds). When it gives up it starts the shared account cooldown ONCE (not once per try) and sets a
  balance-only hold to the FULL Retry-After (at most 600 s).
- A sustained 429 no longer hammers Kalshi: while the shared account cooldown or that Retry-After hold is running, `balance_for_sizing` sends NO
  request and answers from the cached balance (at most 600 s old) or none. A failed read is also remembered for 15 s, so the N+1 `sizing_base`
  calls of one panel pass share one round of requests instead of each retrying. Measured with always-429: 6 sizing calls make at most 3
  requests in all (before this fix round: 13 to 30).
- A read begun before a buy or sale and answered after it is never stored (a drop-generation counter is checked before the store); it is asked again.
- The balance is reused with NO request for 60 s at most (`BAL_TTL`), and is dropped the moment money moves (the account cache zeroed by a buy or
  a sale). If the fresh read fails, only a balance no older than `BAL_STALE_MAX` (600 s, the old `fetch_account(max_age=600)` limit) is used; older
  = no balance = nothing sized or bought (fail closed, as before). A missing, NaN or negative balance is never taken for $0.
- Priority: a sizing balance read, an order write (`kalshi_send` non-GET) and a guard/sell read call `money_prio_note`; `shadow_cooling()` (which the
  commodity 15-minute, nonsports and `c15_resolve` recorders already check) is also True for the hold time (10 s, 8 s, 3 s), so recorders skip that
  tick. A 429 on a recorder's own public read (`_get_429_paused`) backs all recorders off together (5 s doubling to 60 s, Retry-After honoured,
  jitter) and never touches the account cooldown, so the money path is not slowed by a recorder.
- Which recorders yield (honestly): `nss_run`, `c15_run`, `c15_resolve` and the watcher's Polymarket and thin-edge shadows check
  `shadow_cooling()` and skip a tick. The pause_429 shadows (`fetch_series_raw` via `_get_429_paused`) do not retry their 429 while a money-path
  call is going out, but once only their own backoff (`REC_COOL`) is over they retry as before. The roughly 1 s live recorder (`_lr_poll_rest`)
  does NOT yield: it is not gated by any of this and still shares Kalshi's limit with the money path.
- The watcher's quick rounds look again at the panel about 20 s after a failed sizing read (at most 4 times) instead of waiting out the 2.5-minute
  round (`balance_retry_round`): the same `panel_pass`, same gates, same fail-closed read.

**Limits of the 60 s balance reuse (honest).** Invalidation happens only inside the engine process that made the buy or sale. It does not cross
engine copies (the watcher's and the web app's), other machines, the phone, or kalshi.com, and deposits and settlements are not triggers. Only
the 60 s TTL bounds those cases. This reuse is for non-binding reads only; sizing never uses a balance older than a fresh read except as the
600 s fail-closed fallback that `fetch_account(max_age=600)` already allowed.

**#1251 (commodity loop 15 s to 5 s).** The per-series gate (gold 5 s, others 10 s) is unchanged, so request volume only rises to the intended
rate, and every tick now yields to the money path and to any 429. Nothing here removes recorder rows except ticks skipped while money is moving.

**Unchanged.** No cap, size formula, daily limit, gate or loss limit changed. Nothing is logged about a balance (only the read's name and status).
Tests: `tests/suite/t_balance_priority.py` (with mutants); `t_kalshi_ratelimit*.py` still pin the shared cooldown.

ROADMAP: none

#### Resting sells on every in-play single (#1239)

Extends the `rts_*` module from a 5% slice to every held single whose game is in play. Kill switch `resting_all_off` (strict, tri-state via `kill_allows`;
default off = the feature is ON; unreadable = OFF = the old behaviour byte for byte). Registered in `DEFAULTS`, `SHARED_KEYS`, `WATCHER_SYNCED`, the watcher's
`SYNCED`/`SET_KEYS`, `switch()` and settings.js. Turning it off also takes down the orders it placed (`src` = "posterior").

- **Price** (`rts_target`): the cent that nets at least the live win chance + the loss-cut edge after fees (`rts_reserve`), never below the best ask, never below
  cost + buy fee + `RTS["floor_c"]` (1c). No live chance and outside the old share = no order. Only the YES side is asked about.
- **Re-price** (`rts_reprice`): only when the new price moves at least the minimum (`rts_hyst`, evaluated at scale 0 on purpose), the order has waited the minimum
  time, the position is under its cap, and fewer than `rp_per_pass` re-prices were done this pass. Count written BEFORE the cancel. The new ask goes out ONLY when
  Kalshi reports the old order `canceled` with no new fill; `executed`, a partial fill or an unknown fill count = nothing new goes out (the position may be gone and
  the positions read can lag, which would sell YES we no longer hold and open a NO bet). Logged as `repriced`, never `canceled`.
- **Stale positions after a fill:** any fill of ours starts `fill_grace` (120s) with no new ask on that market (all-on only), on the re-price and the scan alike.
  The ask cannot be `reduce_only` (Kalshi allows that only on fill-at-once orders), so this grace is the guard.
- **Confirm-read failures:** a 429 or network error on the confirm read after a good DELETE no longer trips the module (all-on). The order stays as it is, nothing
  new goes out, the reconcile settles it from Kalshi's list; the same order failing `cancel_fail_max` (3) passes in a row trips. Switch OFF keeps the old trip at once.
- **Request budget and the account cooldown:** while Kalshi is rate-limiting the shared account (or the sizing balance read waits on its own Retry-After or is in flight)
  the module goes quiet: no state polls, no re-prices, no reconcile list, no new asks (`rts_quiet`). TAKE-DOWNS (Pause, switch off, tripped, position gone,
  daily cap, game over) and the opposite-bet check never wait, because a post-only ask left up after its position is gone can open a NO bet. At most
  `down_per_pass` (10) take-downs go out per pass (a Pause with 30 orders is 2 requests each), the rest the next pass. A cancel that fails during the cooldown
  does not count toward the 3-in-a-row trip, and this module's own 429 on a cancel starts the shared cooldown. Its writes do not make the recorders yield
  (`_RTS_QUIET`, #1257). Honest rate: a steady 30 waiting orders is about 1.5 to 2.5 requests/s (a state read per order every 30s, 5 per pass at most, one list
  and one positions read per pass, the scan's book and score reads), plus a take-down burst of up to 20 requests per pass.
- **Executed without a count:** an `executed` order is a full fill even when Kalshi gives no (or a short) fill count: the sold row is written and the 120s fill
  grace starts (also when a re-price's confirm shows an unknown count).
- **Size:** always 1 contract when on. `rts_evidence` counts every fill as a win, but a resting ask fills most when the market runs through it (adverse selection:
  the fills it counts are partly the worst ones), so that evidence is NOT used to scale size or to loosen the churn limits when this is on (the old path keeps its
  scaling unchanged).
- **Still true:** one order per position, `rts_yield` hands off to the active seller, Pause / game over / position gone cancel, the daily cash-out limit counts
  waiting orders, combos stay on RFQ, `all_live_cap` 30 replaces `max_live`, no balances logged. Known gap: no guard yet against our ask being the best ask on a
  market a buy path wants to take.
- **Tests:** `t_resting_all.py` (scenarios and mutants); `t_resting_sells.py` pinned to switch OFF.

ROADMAP: none

#### Bars spring: retire more fixed in-game bars (#1254, #1255)

Pete: in-game decisions are per-game and state-aware, not global fixed bars. Kill switch `bars_spring_off` (default False = ON; True, unreadable or junk = old bars; the backup copy never runs it).

##### Retired to fail-closed fallback
- **EXIT_Q_MIN (live singles only; it sidesteps the self-tuned q_min too, up to 0.65, not just the fixed 50%).** `harvest_spring` lets the LIVE SELLER (`single_sell_reason` with `track=True`; never the display, the manual-Sell warning or a paper pass) mark `q_spring`; `exit_policy` then allows the smart sell below the bar. Requires: game-winner single, live, not a "sell more" or paper-cap call, fresh in-play score not at a break, pregame chance, a model (mid alone never sells), a fresh two-sided narrow book, live posterior on, net after the order's rounded fee at or above cost, the live-cut margin rule mirrored to the profit side (`harvest_cond`), and membership in the chooser's graduated SELL share for the league (a stable per-ticker slice that grows only on evidence, same helper as the live cut). The profit line (floor2) still applies. Soccer (goals3 model) NO-side bets are excluded: that model ignores the draw on a NO bet. A sale the spring allowed is tagged `spring: true` in the live seller's decision record (`log_decision`) so harvest vs hold can be measured.
- **Soccer NO live cut (#1168 sibling).** `live_cut_leg` refuses goals3 NO-side bets (the 3-way model ignores the draw, so it could cut them early at a loss); the old clock decides. This protection is NOT behind `bars_spring_off`: it stays on with the switch off too, so with the switch off the soccer NO live cut is NOT literally the old behaviour: the refusal is unconditional. It only removes an early cut; the spring's own switch-off behaviour is exactly the old one.
- **History tag.** A spring sale is recorded with `spring` = 1 in the SELL_LOG and in the never-trimmed history table (`sell_log.spring`, added by the `_ledger_table` migration; a failed add only loses the tag, never the sale), so it can be told from an ordinary `why='smart'` sale and measured against holding.
- **Act-time checks, and no self-brake of its own.** `harvest_spring` asks `chooser_grad_act_ok` (Pause, the daily cap, Full auto on and not braked) like the live cut, on top of the graduated share. It has NO evidence-driven back-down of its own: its only limits are net >= cost (rounded fee), the profit line, the posterior margin, the graduated SELL share and the kill switch, the same design as `live_cut_leg`. It writes no chooser acted/explore row, so the share's back-down does not count spring outcomes: the sale is a plain rules SELL row via `chooser_did_note`, and only when the chooser is on and this is not the backup (the combo-only chooser rows do not cover singles). The `sell_log.spring` tag exists so spring outcomes can be measured and a self-brake added later.
- **No spring by omission.** The spring runs only when `single_sell_reason` is called with `track=True`; `smart_sell_singles` now says so explicitly, and a static test (J1) requires every caller to spell `track=` out. The rounded per-order fee decides the cost floor (checked in both `harvest_cond` and the seller).
- **REAL_ASK_BACKOFF_MAX (live combos only).** Cap 600 s becomes 240 s (`BARS`). Per-hour caps and the plain gap are unchanged; exempt asks unchanged.

##### Deliberately kept
- LOSSCUT_CLOCK_SECS / CLOCK_MAX: already retired by `sell_retry_spring_off`; fallback stays.
- COMBO_RETRY_MOVE: noise filter; retry spring already gives clock retries.
- TP_MIN_GAIN: Pete's own take-profit outer rule (default off).
- TRAIL_FLOOR: cost-floor family; lock-in is already peak-drop based and self-tuned.
- LOSS_CUT_DEFAULT: `live_cut_leg` already supersedes it for the graduated share; loss side is more risk.
- CUT_START, PUSH_MIN_LEAD: pregame, not in the in-game path.
- SELL_FAIL_MAX: fail-closed failure / 429 breaker.
- Watcher cash_every: user-set cadence, not a bar.
- PANEL_AHEAD_FLOOR: left alone as instructed.
- Combos keep the fixed EXIT_Q_MIN (no combo-level posterior).

##### Tests
`tests/suite/t_bars_spring.py`: switch semantics, pure rule, state guards, old-vs-new `exit_policy` identical on 4000 states with no spring, end-to-end, back-off, mutants, and a replay of synthetic ticks (`fixtures/bars_spring_ticks.json`, no balances).

ROADMAP: none

#### Post-#1220 review follow-ups (#1258, #1259)

Tightening and wording only. No money gate is loosened.

- `pr_body.txt` (stray root file from the wizard PR) removed.
- `friend_share_set` (watcher `friend_act`): needs the Mac itself (same server-side local proof as the other wizard taps) AND a finished
  friend setup (`done`). The engine's `fw_share_set` also changes nothing and returns off before `done`. `fw_share_on` already required
  `friend and done and share`; t_friend_wizard now pins that (friend=true, share=true, done=false keeps the pool shut) with mutants.
- `fw_key_save` check: a test runs the REAL `_signed(..., key_file=side, key_id=kid)` and verifies the signature is the new key's and the
  header ID is the new ID (mutants: `_signed` ignoring `key_file` or `key_id`).
- Key swap: after the new ID is read back OK the old key's `.bak` is overwritten with zeros and unlinked (`_fw_shred`). Rollback only
  restores a `.bak` that equals the old bytes and parses as a key; otherwise the old key is restored from memory and the `.bak` is shredded.
- `pa_run` (nightly pool analysis): an exception after the tool ran now goes through `_pa_note`, so the try counter and retry spacing apply
  and `pa_due` cannot re-run every tick all day. Test with a mutant in t_pool_nightly.
- `c15_shadow_loop` docstring: real cadence (gold about 8-12 s, others about 10-20 s, incl. jitter). No behavior change.

Kill switches untouched: `friend_auto_off`, `shared_pool_off`, `pool_analysis_off`, `scalp15_record_off`, `commodity15_shadow`.

#### Release 200 review fixes (UX + money lenses on #1262)

- **Resting sells keep headroom under the daily auto cash-out cap (money H1).** Resting fills write `result:"sold"` rows that `sold_today()` counts, so they could
  use up the cap that protective sells need. `rts_floors` now refuses a new order when `sold_today() + live + 1 + rts_cap_reserve(lim) > lim` (`rts_cap_reserve` =
  `max(1, ceil(lim/3))`, so cap 5 keeps 2 free, cap 6 keeps 2). `rts_manage` takes orders down when `sold_today() + live > lim - reserve`. Unlimited (`auto_cap_limit` None) is
  unchanged. Fills still count toward the cap. Tests and mutants in `t_resting_sells.py` and `t_resting_all.py`.
- **Resting sells need Auto cash-out on (money H2).** `rts_floors` returns "Auto cash-out is off" unless `CFG["auto_sell"]` is truthy; `rts_manage` takes every order down when it goes off.
- **A friend's first Full auto start is the same whenever it happens.** `fa_set` now requires `risk_ack is True` on the first turn-on of an invited copy or friend profile that
  has not started Full auto (`_fw_first_on()`: `(fw_invited() or friend) and not auto_started`, whether or not setup was finished, so Not now/Escape then Settings cannot skip it; Pete's own copy is untouched). An unfinished setup that starts this way also gets the small default limits and the setup is closed (done), returns `needs_risk_tick` + `FW_RISK_TEXT`, applies the 2-week smallest-size hold and `friend_profile` in the same write, and
  uses the D2 paper-gate exception only when invited, fresh and `friend_auto_off` is clearly off (fail closed). Covers "set up without Full auto, turn on later" and the
  `friend_auto_off` killed path. Outer limits untouched. Settings' Turn on shows the same one tick (`faTickAsk`); the watcher passes `risk_ack`. Tests: t_friend_wizard section L, with mutants.
- **Wizard UX:** step 0 message area; skip remembered in sessionStorage; limit errors use the screen's words and go back to step 2 (`fix_limits`); a failed key check keeps typed
  fields; step 4 wording; key copy says the key itself is never sent; share-tap failure message; share row loads when info arrives late; Escape and Tab trap.
- **Settings:** `shared_pool_off` row hidden on a friend copy, `friend_auto_off` row shown only on one; honest resting take-profit text (up to 30 orders, re-priced, a waiting sell
  can rarely be left behind and is taken down fast); plain-English `balance_prio_off` and `bars_spring_off` text.
- **Security (Low):** `fw_key_save` shreds the candidate-key side file and a new live key with no previous key (`_fw_shred`, not `os.unlink`). FRIEND_SETUP.md says friend installs must ship with the invite marker.
- **Settings Finish setup row:** when the wizard is showing (`FW.info.show`) a Finish setup row clears the skip flag and reopens it; `fwBoot` always fetches `/app/api/friend`, only drawing is skipped. The resting take-profit text states the real sizing (1 contract up to 5, 3 waiting up to 8 in the old mode, 30 in the default mode).
- **Known limits (documented, not changed):** resting orphan cleanup waits during the shared cooldown; the bars-spring partial fill can miss net >= cost by under 1c (the fee check runs on the planned count).

ROADMAP: none

### Added in release 2026.12.16.207 (folded from docs/changes)

Live loop's urgent account read shared with the other copy (#1334; kill switch `guard_share_off`) and release 206 wording cleanup (#1333).

#### Share the live loop's account read with the other engine copy (issue #1334)

**Section:** Fair prices and data (account reads, #1253 sizing balance, #1287 share between copies, #1303 merge)

Why Kalshi was slowing us down (Air logs, release 205, about an hour): 438 full balance reads went out and 78 came back "slow down"
(about 18%). The #1303 "merged into an in-flight read" counter was 0 in every block, and that is by design, not a bug: the live loop's
urgent reads are serial (about one every 10 s), the join window is `GF_SLACK` 0.5 s, so two reads never overlap; a sell-confirm read
(`max_age` 0, "fresh") never joins an urgent one. The biggest source is the live loop's own urgent read (about 357 an hour, several
requests each). Those never published an offer (#1287 offers background reads only), so the other copy (panel sizing, cap checks,
standing orders) paid for its own reads. A 429 starts the shared cooldown and silences panel sizing ("your Kalshi balance couldn't be
read, so no panel bet is sized or bought"), and a just-restarted copy has no balance at all.

What changed: the live loop's urgent read (`fetch_account(urgent=True, max_age>0)`, no `since`) now publishes its good full read through
the existing `acct_share_publish`, and panel sizing (`balance_for_sizing` via `bal_borrow_for_sizing`) tries `acct_share_borrow(BAL_TTL)`
before it sends a request, so it takes the other copy's fresh read instead of asking Kalshi. Cap checks (`cap_bets`, `max_age` 60) already
borrowed once an offer existed, so they now find one. Nothing else about the reads changed.

Safety (unchanged rules, reused): an offer is adopted only if the money generation and the cross-process money stamp are unchanged since it
began, it is younger than the borrower's own bound (sizing uses its 60 s `BAL_TTL`, never the 600 s fallback), it came from the other copy and
carries its positions memory; it keeps its original stamp (never re-stamped) and is taken back if money moves while writing. A sell-confirm
read (`max_age` 0) never publishes, nor does a failed or held-back read, nor a read that began before a money move. Pause, the daily cap,
limits and the sell side are untouched; every sell still takes its own fresh read.

Kill switch `guard_share_off` (default False = on; True, junk or unreadable settings = off, `guard_share_on()`): off means no live-loop offer
and no sizing borrow, exactly the old behaviour. Registered in all six places (CFG default, `SHARED_KEYS`, `WATCHER_SYNCED`, the engine
settings-page switch, the watcher `SYNCED` and `SET_KEYS`, `watcher/spa/settings.js`). `bal_share_off` also stops it.

Not changed (a design decision, reported): the live loop's own ~357 urgent reads an hour. Cutting them changes sell-decision freshness.

Tests: `t_guard_share.py` (switch, offer and borrow by a cap read and by sizing with one request in total, age/generation/money/sell-confirm
refusals, switch-off parity, no amounts printed, 12 mutants).

ROADMAP: none

#### Release 206 wording cleanup (no behaviour change)

**Section:** Selling, Settings page, Shared pool (docs, tests and one missing settings switch)

Nothing here changes what is bought or sold.

- `tools/pool_invite.py` usage line shows `--repo OWNER/NAME` as required (it already was in code).
- `t_harvest_evidence.py`: the mutant count in `CLAUDE.md` is 6, not 12; E15 now asserts the real answer (a crashing evidence read never raises and never sells);
  A2 now checks the watcher `SYNCED` tuple and the watcher `SET_KEYS` tuple separately instead of counting the key twice anywhere in the file.
- `CLAUDE.md`: the folded #1326 text no longer says the ramp-evidence change is deferred; it shipped in 206 (#1328). The `sell_evidence` docstring and docs say the
  league's SELL record is its own table, or the pooled table when pooled evidence is on.
- Settings page: the `harvest_evidence_off` help text ends "go back to judging from the loss-cutting record".
- Settings page and engine settings switches: `refused_tol_off` had the key in its code places but no toggle; it now has a `tgl` row in `settings.js` and a `switch` in the
  engine page (no change to the key, its default False, or `rtl_on()`).

ROADMAP: none

### Added in release 2026.12.15.206 (folded from docs/changes)

Post-205 follow-ups (#1327: cross-venue recorder under the size guard, Live "can't judge" headline, one `harvest_post` call per pass, invite nits) and the harvest and profit-line ramp reading the SELL evidence record (#1328; kill switch `harvest_evidence_off`). Release 206 also rebuilt `watcher/Combo-Watcher.zip` (bundled `setup_wizard.py` changed in #1327) and regenerated `watcher/Combo-Watcher-Friend.zip` with `tools/build_friend_zip.py`.

#### Post-205 follow-ups from release reviews (issue #1326)

**Section:** History size guard, Live page, Shared pool, Selling (docs and cleanup only)

Small measure, hygiene, display and doc items from the release reviews. None changes what is bought or sold.

- **Cross-venue recorder under the history size guard (#1321).** `xv_write` now stops writing at guard level 2 (`not dbg_record_ok()`), and so does the
  Polymarket read (`xv_poly_read` makes no request while paused). `xv_resolve` is left running on purpose: the guard's rule is that a resolver only writes
  small answer rows and is never paused. `_dbg_specs` now prunes `xvenue` by `XVE["keep_days"]` and `XVE["max_rows"]`; the sizing note above DBG names it.
  Tests: `t_db_guard.py` (gated set, specs, pause, prune, mutants), `t_xvenue.py` (paused write and read, isolation count, mutants).
- **Settings page.** `dbgLine()` moved so the shared-pool card's comment sits above `spLine` again.
- **Live card headline.** When the per-game chooser holds because it cannot judge (unknown league, spread or total pick, no fresh score, no chance known,
  smart sell off or its risk scale unknown, cost unknown) the card says "The smart check can't judge this one yet - the backup rules decide when to sell".
  Traced: `chooser_live_pick`, `_grad_decide` and `hvl_review` all need real SELL and HOLD numbers, so in these cases the chooser never sells and only
  the fixed rules (`take_profit_reason`, loss cuts) can. `cantJudge()` in `live.js` is display only; `st_live_why_row.py` checks every engine reason is covered.
- **#1319 doc note and one `harvest_post` call per pass.** One shared spring brake (`spring_brake_extra`, read in `harvest_cond`) judges both the profit-line
  sale and the harvest sale (note on `harvest_spring`). `single_sell_reason` now asks `harvest_post` once and the bars-spring check reuses the answer
  (same inputs, memory only, so the same answer). `t_bars_spring.py` mutants follow the new call site.
- **Nits.** `tools/pool_invite.py --repo` is required (tests and runbook updated); invite file input is cleared after a save, settings refresh after a
  successful save, and a file-read error is shown; `sp_tick` reports "nothing to share" through `sp_note_problem`; runbook says "Choose File"; friend setup
  says "Open" then "Open Combo Hub"; the setup wizard only mentions the iPhone when not a friend copy; the friend wizard words the key message differently
  when the Key ID is already filled in.

The ramp-evidence change (use the SELL/harvest evidence record instead of the loss-cut record `lv_evidence`) was first deferred for an Opus review; it then shipped in release 206 (#1328, see "Harvest and profit-line ramp read the SELL record" below).

#### Harvest and profit-line ramp read the SELL record (#1266 remainder, #1319 follow-up)

The self-brake of #1266 already exists (`spring_brake_*`: it tightens the harvest margin and shrinks the profit-line move when spring sales gave up money; #1270/#1272).
What was left: both the harvest margin (`harvest_cond`) and the profit-line ramp (`profit_line_floor`) scaled their trust by the LOSS-CUT record (`lv_evidence`).

Now `harvest_post` replaces the posterior's `evid` with `sell_evidence(league)`: the league's SELL share (`chooser_live_fraction(league, "SELL")`, the rows scoring SELL against HOLD)
mapped like `lv_evidence` (0 at the day-one share, 1 on a strict gate, bounded 0..1). Used only when the league's SELL record (its own table, or the pooled table when pooled evidence is on, `pooled_on()`) has `HV["min_n"]` (20) episodes, the
read is fresh (`GRAD["ttl"]`) and the share is above 0; otherwise (thin, stale, missing, error, switch off) `lv_evidence` stands, exactly as before.
`live_posterior`, the live cut and everything else still read `lv_evidence`. The returned post is a copy; the cached posterior is not changed.

Kill switch `harvest_evidence_off` (Settings, default False = on; True, junk, unreadable settings, the backup copy or the bars spring off = the old evidence), in the six places
(defaults, `SHARED_KEYS`, `WATCHER_SYNCED`, watcher `SYNCED`, `SET_KEYS`, settings.js toggle and the engine's settings switch).

Unchanged: the cost floor (net after the order's rounded fee), fresh score, in play, two-sided narrow book, Pause, daily cap, outer limits, the graduated SELL share, the spring
brake, `exit_policy`. No buy-side change. The evidence can move either way (SELL evidence below the loss-cut evidence makes the ramp slower; above, faster).

Tests: `tests/suite/t_harvest_evidence.py` (switch semantics, mapping, thin/stale/junk fallbacks, end to end through `single_sell_reason`, 400 random states, 6 mutants).

### Added in release 2026.12.15.205 (folded from docs/changes)

Live card redesign (#1317), plain-English Games/Build/Results polish (#1322), motion pass 5 (#1320), pool invite hardening (#1300) and measure-only studies (#1314 scalp round trip, #1318 factor study, #1323 dip study with no edge, #1315 cross-venue recorder). Two money-path changes, both on by default with kill switches: the per-game profit line (#1319, `profit_line_off`) and the merge of simultaneous guard account reads (#1312, `guard_merge_off`); plus the history size guard (#1321, `dbguard_off`), hygiene only.

#### Live card reason area: one plain headline, details behind a Why row (issue #1302)

**Section:** Web app (phone), Live tab. Display only.

A held combo's card showed up to four lines under the Smart sell pill: the Smart check line plus two "Old rule" lines that often said the
same thing ("selling now would give up more than it locks in", twice). Too much text, jargon, repeated.

Now (`watcher/spa/live.js` `cardHeadline`, `whyRows`, `whyTog`, `ssLines`; `app.css` `.sslines`):
- **One headline** in everyday words for the current decision, e.g. "Holding - selling now would not pay more than waiting", "Holding - no one
  has offered to buy it yet", "Selling now looks better than holding", or the honest "looks better, but ... isn't cleared / turned off"
  wording when the league gate or a per-game switch stops it. With no chooser verdict: "Smart sell is watching this one".
- **A small "Why" row** (button, `aria-expanded`/`aria-controls`, 44px tap target) opens the detail: the full Smart check line, then each
  backup-rule line (take profit, loss cut) once; identical lines are merged under both names. "Old rule" is now "Backup rule". The open/close
  is toggled in place so it animates (rows 0fr to 1fr, chevron turns); a redraw keeps it open (`S.why`, this page only); collapsed text is
  `visibility:hidden`. Reduced motion: no transition. Colours are theme tokens only, so dark and light both follow the theme. Nothing counts up.
- Unchanged: every decision, gate, data field (`ch_verdict`, `ch_reason`, `ch_gate`, `smart_profit`, `loss_chip`...), `smartCheckLine`, the Auto /
  Smart sell pill, the HOLD badge and the live score line. Double down has no card wording yet (the chooser's verdict is not sent for it).

Tests: `test_card_verdict_line.py` (page: headlines for every case, detail behind Why, dedupe, open/close animates and is remembered,
card not toggled, 390px, light theme, reduced motion) and `st_live_why_row.py` (static guard, 13 mutants).

#### Simultaneous guard/sell account reads share one in-flight read (issue #1303)

**Section:** Account reads, Selling (money path)

Release 203 shared background full account reads between the watcher's two engine copies but deliberately left guard reads alone (max_age 0 take-profit and
sell reads, urgent reads): they never wait and never use a cache. They still account for about 350 full reads an hour, and Kalshi still answers some
balance requests with 429. This change merges guard reads that start at the same moment, without making any sell wait longer than its own read would
take and without ever using an answer older than the caller needs.

- **Single flight (`gf_enter` / `gf_finish` / `gf_take`, registry in the shared `ACCT_SHARE["gf"]`, lock `ACCT_SHARE["gf_lock"]`).** The first guard read
  of a kind ("fresh" = max_age 0, "urgent") becomes the leader and sends the request as before. A second guard read of the SAME kind, from either copy,
  that asks while the leader is still in flight joins it: it waits and uses the leader's answer instead of sending its own four requests.
- **Freshness.** It joins only if the leader BEGAN no more than `GF_SLACK` (0.5 s, monotonic clock) before the second caller asked, so the answer reflects
  the account as of the second caller's ask within half a second (a read that is older than that is never joined; the caller leads its own). A
  read that already finished is never reused. A "since" read and a background read never join (only guard/urgent callers do); fresh and urgent never
  share with each other. The leader's own cache stamp is the time its read began, unchanged, so nothing is ever re-stamped newer.
- **Money moves.** The record carries the in-process generation (`ACCT_SHARE["gen"]`, bumped wherever a cache is zeroed because money moved, in either
  copy) and the cross-process money stamp as they were when the read began. A caller joins only if both are unchanged; a joiner that wakes re-checks both
  and, if either moved, sends its own read instead. When the other copy's answer is adopted into this copy's cache and positions memory, a move during
  those writes takes every adopted piece back (the same rule `acct_share_borrow` uses).
- **Failure.** A leader whose read failed (no bets) gives the joiner the same failed answer (fail closed, no extra request). A leader that raises raises the
  same error for the joiner. A read the hub held back, or one whose copy could not be made, is never handed over: the joiner sends its own. The joiner's wait
  is bounded by `GF_WAIT` (3 s, counted from when the leader began, polled in 50 ms slices); it also gives up EARLY and sends its own read the moment the generation or money stamp moves. So a sell check never waits longer than about the time its own read would take. The leader always wakes its joiners (in a `finally`), so there is no hang.
- **Kill switch `guard_merge_off`** (default False = merging ON; True, junk or an unreadable settings file = every guard read goes out by itself, exactly as before).
  Registered in the defaults, `SHARED_KEYS`, `WATCHER_SYNCED`, the watcher's `SYNCED` and `SET_KEYS`, `settings.js` and the engine's settings page.
- **Measure.** The hourly "full account reads this hour" line now ends with "guard reads merged into an in-flight read N" (counts only, no amounts).

**Honest expected reduction.** Only guard reads asked within half a second of a leader that is still reading merge. Of the roughly 350 guard reads an hour, that
is the share that collide in time (the live loop's tick and a sell or a second tick landing together, or the two copies); measure it on the Air from the new
counter. It is probably a modest fraction (a tenth to a quarter of guard reads is the plausible range), not a halving. `GF_SLACK` is the one knob: raising it merges more
and serves slightly older reads, so it was left conservative. Nothing about bet sizes, caps, prices, retries, the cooldown or the background read paths changed.

Tests: `tests/suite/t_guard_merge.py` (real `fetch_account` on two engine copies with a held-open fake read: sharing within and across copies, the slack, money
moves before the ask, while waiting and during adoption, since/background never join, finished reads never reused, failed/raising/hung/held-back leaders,
switch off, the hourly line, and 20 mutants including stale-serving, cross-money-move, deadlock and swallowed leader errors).

#### Gold 15-minute round-trip replay and resting-sell quiet-pass report (issue #1304)

**Section:** 15-minute commodity scalp study (measure only) and Resting sells for all positions

Measure-only offline tools. No trading, order, sizing or engine change; no keys; counts and cents only (never a balance).

- `tools/scalp15_roundtrip.py`: the plain per-k view of the existing scalp simulator (`tools/scalp15_report.py` fill model and fees, imported, not copied). For every settled 15-minute window it replays a resting buy plus a resting sell +k (k = 1..`--kmax`, default 10, up to 20; no k is privileged), from minute 4 until 2 minutes are left (not just the window start; first 4 minutes shown as a control), for MAKER entries (rest at the bid) and TAKER entries (pay the ask), YES and the mirrored NO side. Per k it prints attempts, buy fill rate, sell fill rate of the buys, net cents per attempt and per filled round trip, a day-cluster bootstrap interval widened for the 2 x kmax cells tried (Bonferroni), and the optimistic (touch) ceiling beside it. Assumptions are in the docstring and in the output: unknown queue position (conservative model = traded through by 1c, used for every verdict), sells fill only on a later tick, resting orders pay no fee on this fee type (`--maker-coef 0.0175` sensitivity), taker fee `ceil(0.07 x N x P x (1-P) x 100)` per order, the 4-5c taker-in/taker-out price to beat (computed from the fee and the median spread), 5-10 s live samples miss spikes. Verdict per cell and overall: NO EDGE / CANDIDATE / COLLECTING. CANDIDATE is in-sample only, a lead to confirm with the held-out split in `scalp15_report.py`. Small data (under 30 windows or 3 days) prints how many windows and days were seen and gives no verdict; an empty, missing or wrong-shape file degrades to one COLLECTING line.
- `tools/scalp15_pull.py`: copies `c15_tob` and `c15_result` rows (public quotes and settlements only) for one series from the production Mac into a local sqlite file through `read_prod_logs.py`'s read-only `--source db` access (SELECT pages of 1000, resumable by row id, series name validated against `[A-Z0-9]{2,24}`). No access set up or the Mac asleep: one `RESULT scalp15_pull error ...` line, exit 2.
- `tools/rts_quiet_report.py`: reads the `resting sells: N quiet passes so far (cause n, ...)` console lines that `rts_quiet_count` prints (plain text or `read_prod_logs.py --json` lines, or `--from-prod`), splits watcher runs where the running total drops, and gives the cause breakdown (`cooldown`, `balance_wait`, `balance_read`, `money_prio`), quiet passes per hour and the share of about 720 passes per hour (`RTS["every"]` 5 s), plus `resting_sell_log` placed / filled / cancelled from a history copy (`--db`, read-only). Verdicts: NO DATA, RARE (share 5% or less, or no quiet line in a log that had other lines), WATCH (5-25%), TUNE PRIORITY (over 25% and money_prio over half of the quiet passes), RATE LIMIT (over 25% but mostly cooldown / balance waits, so priority tuning would not help). Limits stated in the docstring: a line prints only every 20th quiet pass (last total can lag by up to 19), counts alone cannot say TUNE PRIORITY, lost placements are not observable.

Usage against the Air's data: `python3 tools/scalp15_pull.py --out scalp.db --since 7d` then `python3 tools/scalp15_roundtrip.py --db scalp.db`; `python3 tools/read_prod_logs.py --source console --since 1d --limit 500 --json > console.jsonl` then `python3 tools/rts_quiet_report.py --log console.jsonl`.

Tests: `t_scalp15_roundtrip.py` (engine group, synthetic data, no network): planted maker edge (fill rates and +3.0 net per round trip), falling market is NO EDGE, small and empty and missing files, history file byte-identical, pull paging / resume / injection-safe series / no access, quiet-pass parsing, restart split, share and verdict rules, isolation (no order or account path), and break-and-run mutants (interval ignored, small-data guard, any-vs-all NO EDGE, THROUGH removed, restart split, thresholds, series check, resume).

#### Per-game profit line: the profit multiple moves with the game (issue #1306)

**Section:** Selling (bars spring, `harvest_spring` / `harvest_post`, the spring self-brake)

Smart sell's profit multiple (`floor` x cost: 1.5x to start, a league's own 1.2-2.0 once tuned) was the one global number still standing on top of the
live harvest. A live single the posterior already said to sell could still be refused for not being 1.5x what was paid, and above about 66 cents a
single could never sell at a profit at all. Now, for a LIVE single that `harvest_post` approves (graduated SELL share, fresh score in play, two-sided
narrow book, net after the order's rounded fee at least cost, posterior margin), the multiple moves from the league's own number toward the cost floor
(1.0x cost, `PL["lo"]`) by a share `w = PL["w0"] + (1 - PL["w0"]) * evid` (`w0` 0.5 on day one, 1.0 on full pooled evidence; `evid` is `lv_evidence`, the
same pooled evidence the live cut and harvest use). `profit_line_floor` is pure and bounded: the result is always in [1.0, the league's own multiple].

The spring self-brake (#1266) shrinks the move: `spring_brake_extra` > 0 scales `w` down to a floor of `PL["brake_keep"]` (25%) of itself at the brake's full
tightening. The brake adjusts the line; it never switches it off. The sale is tagged in `SPRING_HIT` (so `sell_log.spring` and the brake see it) only when
the old multiple would NOT have sold it (a pure re-run of `exit_policy` with the old floor).

Never touched: `exit_policy` itself (pure, shared with Smart Buy's simulator and paper passes), the cost floor, Pause, the daily cap, the outer limits, fresh
score, in play, two-sided book, fail-closed reads. Display (`track=False`), the manual-Sell warning, paper cap passes and "sell more" never see it; only
the live seller asks. Any error or doubt = the league's own multiple. `harvest_spring` is now a one-line wrapper over the new `harvest_post` (returns the
posterior dict or None) so the existing q-path is unchanged.

**Kill switch `profit_line_off`** (Settings, default False = on; True, junk, unreadable settings, the backup copy, or the bars spring switched off = the
league's own multiple), wired in all six places (CFG default, `SHARED_KEYS`, the engine's `WATCHER_SYNCED`, the Settings switch, the watcher's two lists,
`settings.js`). The proof board's spring card (`spring_brake_view`) carries one plain line about it (`profit_line_words`).

Honest expected effect: the multiple is lowered only where the harvest already approves, and it binds on a large share of the price range, but real profit
is unmeasured until spring-tagged sales settle. Singles have returned about -15% so far, so nothing on the buy side was loosened.

Tests: `t_profit_line.py` (switch semantics incl. the real settings reader, pure multiple bounds and monotonicity, end-to-end through
`single_sell_reason`, 600 random states, 13 mutants). `t_bars_spring.py` fakes now keep the profit line off so it still pins the older harvest alone.

#### History size guard: watch the history file and the free disk, prune harder or pause the price recorders (issue #1307)

**Section:** Fair prices and data (hygiene)

The history file can grow to about 1.3 GB at the price recorders' own retention caps and needs about 1.5 GB of headroom. There was no
watch on its size or on the free disk, and no way to hand freed space back.

What it does (`nfl_combo_planner.py` "History size guard", `watcher/combo_watcher.py` `db_guard_loop`):
- Every 10 minutes it reads the live size of the history (pages in use, not the file size, so a file that cannot shrink does not stay
  tripped forever), the file and its write-ahead file, and the free disk. Hourly it logs one plain line: sizes in MB and approximate row
  counts only, never a balance or an amount.
- Levels (a level clears only at 90 percent of its line): level 1 "tight" at 1500 MB of history or 2500 MB free or less; level 2 "paused" at
  2000 MB of history or 1200 MB free or less.
- Level 1 prunes the recorders' tables to half their own age and row limits, level 2 to a quarter (never below 2 days or 10,000 rows),
  oldest rows first, in batches of 5000 rows with the history lock released and a short sleep between batches, at most 240 s a pass.
  Level 2 also pauses new recording in the crypto, alt-crypto, scalp 15-minute and thin-edge recorders (no request and no row).
  Pruning continues while paused (the guard owns it).
- Reclaim: a NEW history file is created with incremental space return, and the guard hands freed pages back with sliced
  `incremental_vacuum` (1000 pages a slice, each its own short write, a sleep between, 120 s budget, skipped when under 500 MB free), then a
  passive checkpoint. An existing file is not converted (that needs a full VACUUM, which would hold the history lock for minutes, the
  kind of stall fixed in #1286): it stops growing and reuses freed pages but does not shrink.
- Settings shows a plain line when the recorders are throttled ("Buying, selling, your limits and your account are not affected"), and a
  switch "Turn off the disk-space guard for price recorders" (`dbguard_off`, default off = guard on; the six places: CFG, SHARED_KEYS, the
  engine's synced tuple, the engine switch, the watcher's SYNCED and SET_KEYS, and the Settings toggle).

Trading paths: none touched. The guard deletes only from the ten measure-only recorder tables, pauses only the recorders' own run / write
functions (the resolvers and the `*_on()` kill-switch functions are unchanged), makes no network call and reads no account. The only
shared line is in `store_open`: on a brand-new empty history file it sets `pragma auto_vacuum=incremental`; an existing file is unaffected.

Tests: `t_db_guard.py` (levels and hysteresis at exact boundaries, measure, trim scaling / floors / batch size / table whitelist, pause at
level 2 on every gated recorder, kill switch, tick, reclaim on new and old files, view wording, six-place registration, watcher loop
survives errors, isolation scans, and 25 mutants).

#### Cross-venue price recorder and report (issue #1308)

**Section:** Cross-venue price recorder (measure only)

Question: does another venue's price lead or beat Kalshi's mid, after fees? This PR only measures. Nothing places an order,
changes a price, a size, a gate, Pause or a page.

**Recorder (engine `xv_*`, watcher `xvenue_pass` / `xvenue_loop`).** For each NFL, NBA, NHL, college football and college
basketball game from 6 hours before kickoff to 4 hours after the start (in play), every ~3 minutes per ticker, one row per team
per venue in the new `xvenue` table: Kalshi's real bid, ask and mid (rows with no two-sided Kalshi price are skipped, unlike
`pm_shadow`, whose Kalshi column is a no-vig price) beside one other venue's implied chance:
`polymarket` (a fresh public Gamma read per pass: bid, ask, mid; mid is the bid/ask middle when the spread is 6c or less, else the
listed price; books under $2,000 liquidity are dropped; before and during the game), `sportsbook` (ESPN/DraftKings, de-vigged) and
`sharp` (Pinnacle or the odds service), both read from the watcher's CACHED snapshot (pre-game only, no credit, no refresh, age
unknown). Columns: ts, league, event, ticker, team, market (`winner`; room for spreads and totals later), venue, k_bid, k_ask, k_mid,
o_bid, o_ask, o_mid, live, mins (negative after the start), result (1 / 0 from Kalshi's own result, -1 never settled after 3 days).

**Safety.** Account-free public GETs only (one Polymarket Gamma GET per league per pass, 10 s apart, client name
`combo-planner-shadow/1.0 (read-only price research)`, no key, no login, no POST). Kill switch `xvenue_rec_off` (default False =
recording ON; True, junk or an unreadable settings file = off) registered in all the usual places (CFG, `SHARED_KEYS`,
`WATCHER_SYNCED`, the settings-page `switch()`, the watcher's two lists, `settings.js`). Retention: at most 120 plans and 360 rows per
pass, 60 days, 150,000 rows, one short transaction. Yields to `shadow_cooling()`, uses `shadow_jitter()` and `pm_backoff_secs`; the
Kalshi series read and the Polymarket read both happen with the odds lock released; every failure is swallowed.

**Report (`tools/xvenue_report.py --db ~/combowatch/combo_history.db`).** Read-only (`mode=ro`), no network, no engine import. Per
venue and for before-game vs in-play: lead/lag (does the gap now predict Kalshi's next move, and the reverse; both read positive on
noisy mean-reverting prices, so only a clear difference is a lead), Brier score and a 5-bucket calibration table of Kalshi's mid vs
the other venue's mid against the result with a game-resampled 95% range, and an after-fee out-of-sample trade test (buy YES at the
ask or NO at 1 - bid when the gap beats fee + 1c slippage + a threshold picked on the oldest 70% of games, applied unchanged to the
newest 30%, game-resampled range). Final line is one of `COLLECTING`, `NO_EDGE`, `CANDIDATE`; the text says plainly that Kalshi's own
mid currently beats our models and that `NO_EDGE` is the expected answer (the earlier Polymarket gap study found no gap beyond
fees). A `CANDIDATE` is a reason to look harder, never a setting change.

**Not done (follow-ups).** The Polymarket US gateway (`gateway.polymarket.us`) answers without a key but its game markets cannot be
found reliably (most filters are ignored; games sit deep among thousands of futures), so it is not used. Novig and ProphetX need an
account. Spread and total markets, and a finer than 3 minute cadence for second-level lead/lag, are not recorded.

Tests: `t_xvenue.py` (exact row values, kill switch, budget and prune, isolation and six-place registration, resolver, reader and
watcher checks, report numbers, and mutants of the engine and the report).

#### Favorite-dip study: does a heavy favorite that falls behind early get priced too low? (issue #1309)

**Section:** Research tools (measure only)

New offline tool `tools/dip_study.py` tests one hypothesis: a heavy pregame favorite (60/65/70/80%+) that falls behind early (the
opponent scores first, or the favorite trails by N) is priced too low at the dip, so buying there and selling the recovery with a
resting sell (no wait for resolution) nets a profit after fees. Findings and the honest per-sport verdict are in
`docs/design/favorite_dip_study.md`.

How it works: `fetch` copies the recorder's settled win markets and their ~1-minute bid/ask/lead paths through the existing
read-only, credential-scrubbed log window (`tools/read_prod_logs.py` style; only `bp_mkt` and `bp_path`, one SELECT at a time,
paced under the rate limit, resumable). `espn` pulls public ESPN score timelines (1 request a second, two allowed URL shapes) to put
a score lead on Kalshi's public 1-minute candles (the cache `tools/kalshi_history_replay.py` fills), which gives years of NBA and
NFL games instead of three weeks. `report` runs the sweep: favorite threshold x trigger x dip size x entry mode (ask now, next
ask, resting bid) x sell target x horizon x unfilled policy, with the standard taker fee on entry and on the sell, controls
(favorites that never trailed, a random in-play moment, a price dip while not behind), game-clustered bootstrap ranges, a
time-based 70/30 split (best cell chosen on the first 70%, scored on the last 30%), a pre-registered headline cell, and a verdict
that needs 30 test games, a range above zero and a win over both controls.

Nothing here trades: no keys, no orders, no balances, no engine or watcher change. Local copies live outside the repo
(`~/dev/research/dip-study`). Tests: `t_dip_study.py` (hand-worked fee, trigger, entry, sell-fill, hold, cut and control cases; the SQL
allowlist; a fetch with a path longer than one answer, a 429 retry and a rerun; the ESPN team-code split, timeline and URL
allowlist; an end-to-end world with a built-in edge that must be found and one with none that must not; 16 mutants).

#### 1311: Games / Build / Results design pass (display only)

Audited the three tabs at 390px in dark and light. Tap targets, safe areas, skeleton/empty/error states and themes were already in good shape; the
gaps were wording and order. No decision logic, gate, setting or data changed.

- **Results:** the user's own bet history now sits right under the profit chart. The learning lab (What's working, Ready to promote, Your edge) follows
  under a plain "Behind the scenes" heading (`h2.labhd`) with the line "Nothing here moves your money by itself." (`renderResults`, `results.css`).
- **Build:** plain labels. "Combo cut-off" is "Lowest payout we'll take"; offer numbers read "Our estimate / Your advantage / Pays vs its worth";
  the route line says "better than fair" instead of "edge"; the Best bets blurb and "Expected" (now "Likely") are plain. The "Look now" button is 44px
  (`#pblock .btn.acc`).
- **Games:** the total-points chip uses an up-down arrow instead of a sigma.
- No count-up animation was added to any dollar amount.
- Tests: `st_tabs_plain.py` (static guard with mutants), `test_tabs_plain.py` (page test, light and dark); `test_games_polish.py` updated for the arrow.

#### Multi-factor pattern study, measure-only (#1313)

**Section:** Research tooling (nothing here is read by the app, the engine, Full Auto or any money path)

- New `tools/factor_study.py`: for NFL, NBA, soccer and MLB, tests whether pre-game factors (weather, dome, surface, altitude, travel and time zone, rest and back-to-backs, kickoff window, referee tendency, starting pitcher, the toss proxy) move the win chance beyond the market price. Method: Platt recalibration of the market on the earlier 60% of games, time-ordered split (never one date across it), train picks the direction, test is scored once with a one-sided z on the cell minus the other games in the same window, Benjamini-Hochberg q=0.10 over every single and pair cell, a shuffled-flag null (flags moved within season) reported next to the result, an L1 joint model with out-of-sample log-loss gain and bootstrap CI, and a fee check (ask = price + 1c, fee 0.07*p*(1-p), hold to settlement) for survivors only. Referee tendency uses strictly earlier games (`group_excess`).
- Sample sizes: NFL 5,443 games (sportsbook close) plus 375 with a Kalshi pre-game mid, NBA 8,868 (closing spread), soccer 23,529 (six leagues, 10 seasons, closing odds), MLB 9,712 (Elo baseline, not a market).
- New `tools/factor_backfill.py`: cached, allowlisted, 1 request/s (`time.sleep`), no keys, no personal data. Open-Meteo archive weather (NFL outdoor games with blank weather, MLB per venue-year), MLB Stats API monthly schedules, football-data.co.uk CSVs. Writes only under `~/dev/research/factor-study/` (about 48 MB), never into the repo.
- Fixed during review: the first version compared a cell with zero, so a window-wide drift made 8 false survivors in 3 pure-noise worlds. It now compares the cell with the other games in the same window; the same noise worlds give 0.
- Docs: `docs/FACTOR_CATALOG.md` (every factor, source, coverage, terms, join keys, effort, paid list), `docs/FACTOR_STUDY_RESULTS.md` (aggregates only). Tests: `tests/suite/t_factor_study.py`, `tests/suite/t_factor_backfill.py` (synthetic, no network).
- Not built: any live use. The one lead (soccer evening kickoffs with a home underdog) is a proposal in the results doc, gated on forward replication.

#### Motion pass 5 (#1316)

Display only. No decision logic, gate, or data changed. Everything new uses transform and opacity only, and is off under reduced motion, `data-motion=off`, and a hidden tab.

| Moment | Before | After |
|---|---|---|
| Settled win | a toast and a card stamp | a quiet seal (glow, disc, ring) behind the toast; the card stamp now slams in with a spring. No dollar count-up. |
| Smart sell executed | sold-at-profit glow animated `box-shadow` / `text-shadow` (paints every frame) | the same glow as an opacity fade of a pseudo-element (compositor only) |
| New buy arriving | the row simply appeared | a short edge bar and wash on the new row (at most three rows, only for a real new key after a real earlier picture) |
| Number changes | digits could shift width as they ticked | tabular figures on counting numbers |
| Loading | skeleton bars | a sweep over the pending bars reusing the existing whitelisted sweep keyframe |
| Pull to refresh | content snapped back | content eases back in on finish |
| Empty states | emoji | line icons with the accent gradient, same tile size |

Audited and left alone: tab transitions, `.bar i` width fills, rowpop/rowburst, the check draw and the pull ring (already compositor-friendly), and the skeleton-to-content crossfade (already in polish4/motion7).

Tests: `t_motion_pass5.py` (exact values, static guard, 11 mutants), `test_motion_pass5.py` (390px, dark and light, reduced motion, kill switch).

#### Pool invite hardening (follow-up to #1294)

- `sp_invite_apply`: both new files (key, config) are written before either goes live; the KEY goes live first and the config second, so a crash between them leaves the new key with the old config (harmless), never a new config with a missing key (which would let git fall back to the user's own ssh agent). A config failure puts back exactly what was at the key's name (a hard link `combo_sharedpool.key.old` is made first, so mode, owner or link survive); a bad old key (0644, a link, foreign) therefore stays bad and sync stays fail-closed instead of falling back to the user's ssh agent; if there was no key the new one is removed; if even that fails the message says so instead of "Nothing was changed". The old config is read with O_NOFOLLOW. `.gitignore` covers `*.key.new` and `combo_*.json.new`. Leftover `.new` files are removed on any failure.
- `import_key_file()` skips `combo_sharedpool.key`, so the pool deploy key is never taken for a Kalshi key.
- Invite decoding: the base64 part must be strictly URL-safe characters (stray characters were silently skipped); the version must be the integer 1 (`type(d["v"]) is int`); the maker tool's repo pattern is ASCII-only and ends with `\Z` (no trailing newline).
- Behaviour pinned: a key file open to others (0644) means the nightly analysis returns "no pool", never calls its runner, and its environment carries neither `SSH_AUTH_SOCK` nor `GIT_SSH_COMMAND`.
- Tests: `tests/suite/t_pool_invite.py` section I plus a mutant for each.
- The existing config is read without blocking (a FIFO is refused) and an oversized or non-regular config is refused whole rather than treated as empty. `.gitignore` also covers `*.key.old`.
- `sp_invite_apply` is a thin front door with a non-blocking lock around `_sp_invite_apply`: the page server is threaded and two overlapping saves could end with an ssh config and no key (so git would use the user's own ssh login). A second save while one runs is refused ("Another invite save is in progress").
- A config that is malformed JSON, not UTF-8 or not an object is refused whole (like an oversized one); only a missing file or a link counts as empty. A stale `combo_sharedpool.key.old` from a crash is removed before the new snapshot; a link at the key's name is snapshotted as a link.

ROADMAP: none

### Added in release 2026.12.14.204 (folded from docs/changes)

Friend onboarding (installer, first-run wizard, pasted pool invite), a thin-edge recorder fix for soccer and an iPhone tab bar fix. No change to any order, price, Pause, cap or money path.

#### Thin-edge recorder: soccer games with a missing team (issue #1291)

**Section:** Thin-league edge recorder (measure only)

The recorder's soccer pass logged `thin edge soccer skipped: IndexError` every 5 to 10 minutes. Cause: `te_pass` handed every game
from `week_games` to `attach_fair`. `week_games` keeps any game with two markets, so a soccer game can arrive as one team plus a
draw (the other team's price fell outside 2c-98c and was dropped) or as two draws; `attach_fair` then reads the other team by
index (`names[1 - i]`, `names[0]`) on a list that is too short. Tennis, UFC and EuroLeague have no draw market, so only soccer hit it.

Fix: new engine helper `te_clean_games(games)` (inside the thin-edge block) keeps only games with exactly two teams and at most one
draw; `te_pass` calls it between `week_games` and `attach_fair` (an older engine without it falls back to the unchanged games).
Those games cannot be compared with a sharp line anyway, so the recorder skips them. Measure only: the shared `week_games` /
`attach_fair` and every order, price, Pause and cap path are untouched, and the cleaner only builds a new dict for this pass.

Tests: `t_thin_edge.py` section H reproduces the raw IndexError, covers the cleaner, runs `te_pass` end to end on a feed with a
lone-draw game, and has mutants (cleaner keeps everything, accepts one team, two draws, zero teams).

#### Friend install path: the first-run wizard now opens on a friend's Mac (issue #1293)

**Section:** Friend first-run wizard / installer (Combo Watcher)

Problem: `fw_invited()` needs `~/combowatch/combo_friend_invite` (or `CW_FRIEND_SETUP=1`, which never reaches the launchd watcher),
and nothing created the file, so a friend never saw the wizard. Fix, without making the owner's own copy a friend copy:

- New download `watcher/Combo-Watcher-Friend.zip`: the normal `Combo-Watcher.zip` byte for byte plus one empty file,
  `Combo Watcher.app/Contents/Resources/combo_friend_invite`. Built by `tools/build_friend_zip.py` (rerun it whenever
  `Combo-Watcher.zip` is rebuilt, in the release PR; `t_friend_install.py` fails if they drift). The launcher is identical in both,
  so the in-place app refresh in `install_mac.sh` never sees a difference; it now fetches the friend zip for an app that carries the file.
- `setup_wizard.py`: `bundle_is_friend()` looks for that file next to the `--icon` the launcher passes (Resources folder; a file next to
  the app would be invisible under macOS app translocation). `ensure_friend_marker()` writes `~/combowatch/combo_friend_invite`
  (empty, 0600) at start and again before an install, only for a friend bundle; a normal bundle, or no `--icon`, writes nothing.
  `friend_mode()` = friend bundle or marker already present (so a later app swap keeps it).
- Friend mode in the setup window: no Tailscale step, no "Your phone" step, no iPhone or ntfy cards, no pairing code sent
  (`CW_PAIR` empty; the installer still makes its own private pairing), no Tailscale card or pairing button on the dashboard; plain
  welcome and done copy. The owner's page is unchanged.
- Hub wizard (`friend_wizard.js`) key step: a file picker beside the paste box (the file is read in the browser into the box, checked for
  BEGIN and PRIVATE KEY, never uploaded; `friend_key_save` and the Mac-only rule are untouched).
- `docs/FRIEND_SETUP.md` rewritten to match: friend zip, Gatekeeper steps (System Settings, Privacy & Security, Open Anyway), the
  three installer screens, about 3 minutes in the wizard, the lowest total limit and its allowed range, key picker or paste, no project-page
  link, and "updates are automatic" (default `auto_update` on a Mac, checked about every 10 minutes).

Not changed: sharing pool, update policy, money paths, limits, kill switches (`friend_auto_off`, the sharing switch), fail-closed behaviour.
Note: `setup_wizard.py` and `install_mac.sh` are fetched from `main` by the app at run time, so the friend flow works for downloads only
once this reaches `main`; the bundled copies inside the zips refresh at the next release rebuild.

Tests: `t_friend_install.py` (normal bundle never writes the marker, friend bundle does, zips differ by exactly the marker, page and installer
checks, picker, mutants for always-write, any-icon-is-friend, friend-always-on).

#### Friend access to the shared pool without a Terminal (#1294)

- New: an invite (`COMBOPOOL1.` line) made by `tools/pool_invite.py` on Pete's Air: a fresh repo-only GitHub deploy key plus the pool address and analyst public key. The friend pastes it in Settings (new box and file picker); no Terminal, no GitHub account, no collaborator.
- The key is stored owner-only and used only via a pinned ssh command (GitHub's published host key, that key only, no agent, no ssh config, no prompts). Every failure (bad key file, no developer tools on a Mac) sends nothing and shows a plain-words reason.
- Kill switch `shared_pool_off` and the friend-profile block (`fw_pool_blocked`) still decide first; the invite action is local-only and logs only ok or refused. https and folder pools behave as before.
- Honest limit: GitHub cannot scope a key to a folder; the pool's existing protections are unchanged.
- Docs: `docs/POOL_RUNBOOK.md` (new), `docs/SHARED_POOL.md`, `docs/FRIEND_SETUP.md`. Tests: `tests/suite/t_pool_invite.py` (with mutants).

#### Bottom tab bar floated up the screen on iPhone (issue #1296)

**Section:** Web app (phone)

On an iPhone (Safari and the Home Screen app) the bottom tab bar could end up in the middle of the screen with the page showing below it.
Cause: iOS sometimes leaves the layout that `position:fixed` is placed in out of date (after the keyboard closes, after resuming the Home
Screen app, while the address bar collapses). The page already had a nudge (`--tbo`) for that, but it only looked at `innerHeight` and
`visualViewport`; in this state `innerHeight` still reports the full height, so it saw no gap and did nothing, and it refused any gap of
400px or more.

Fix (`watcher/spa/common.js`, `app.css`): `tbSet()` now measures where the bar's bottom edge really is and compares it with the bottom of
the visible area, moving the bar down by the gap (up to 70% of the screen; two readings in a row unless handed in by a test). A shorter
visible area (the keyboard) still leaves the bar alone. It also runs on scroll and after a touch ends, not only once a second. The base
`.tabbar` rule now states `left:0;right:0;bottom:0;top:auto` itself.

Tests: `st_tabbar_pinned.py` (static guards, 8 mutants) and `test_tabbar_pinned.py` (phone page test: lift the bar 300px, it comes back;
keyboard and absurd gaps are ignored). Not verifiable without a real iPhone: the exact iOS trigger.

Release 204 also rebuilt `watcher/Combo-Watcher.zip` (the bundled `install_mac.sh` and `setup_wizard.py` were stale) and regenerated `watcher/Combo-Watcher-Friend.zip` with `tools/build_friend_zip.py`.

ROADMAP: none

### Added in release 2026.12.14.203 (folded from docs/changes)

Resolver lock fix (recorder and measure only) plus one money-path change: shared background account reads and a sizing-balance fallback for the overlap base, on by default, kill switch `bal_share_off` (default off = sharing ON).

#### Recorder resolvers no longer hold the history lock for a whole-table scan (issue #1285)

**Section:** Fair prices and data (crypto and Solana/XRP recorders), Account reads

Found in the release 202 review. `cryp_resolve` and `calt_resolve` asked "which closed markets have no answer yet" with one query over the
whole recorder table (`close_ts < now`, anti-join on the answers, `group by ticker`) through `store_rows`, which holds the shared history lock
(`_SLOCK`) for the whole read. On a full 4M-row `cryp_tob` that was about 2 s every 10 minutes (and about 1 s on `alt_tob`), and every
money-path history write (`store_x_strict`) waited behind it. Recorder and measure only; no money-path behaviour changed.

- **`rec_unresolved(tob, res, wm, now, limit, horizon)`**: the one reader both resolvers use. The recorders only write rows for markets closing
  within `horizon` seconds, so a market closing at or after the resolver's own mark `wm` has a row at or after `wm - horizon - 1 h`. The read walks
  that window on the existing `ts` index in `REC_SLICE` (6 h) pieces, one short query and one short lock hold each, and never looks back more than
  `REC_LOOKBACK` (7 days; the resolver marks anything over 3 days old either way). No new index, so nothing to build on an existing 4M-row file
  at startup (an index build would itself hold the lock for seconds). Same markets, same oldest-first order, same limit as the old query (tested
  against the old query on a random world).
- **`rec_advance(...)`** and `CRYP["wm"]` / `CALT["wm"]`: the in-process resolved-up-to mark. After a pass it sits at the oldest market still
  unanswered (so an unsettled market is asked again until it settles or is marked void at 3 days), at the last close of a full pass, or an hour
  under now when everything is answered (margin for a late row). Never moves backwards; reset when the tables are opened; a restart starts
  from the 7-day lookback.
- **Balance request count (#1275 follow-up):** `_signed` now notes `GET /portfolio/balance` in `bal_req_note` too, so the pots read, the transfer
  check and the friend key check show in the hourly "balance requests this hour (sent/429)" line under `other`. Counts only; the answer is
  returned untouched.
- **Report tools:** `tools/crypto_rec_report.py` and `tools/altcrypto_rec_report.py` no longer load every recorded row into memory. `mark_rows_sql`
  keeps, in SQL, only the rows `pick` can ever choose (settled markets, within 90 s of the 60/30/10/5 minute marks), streamed through the cursor.
  The entries and verdict are identical (tested against loading every row).
- Settings wording: "the app's own price estimate" instead of "the fair-price model" on the Solana/XRP recorder switch.

Tests: `tests/suite/t_recorder_window.py` (oracle against the old query, slice bounds and ts-index plan, mark behaviour, both resolvers end to end,
`_signed` counting, report equivalence, wording, and mutants for each guarded rule).

#### One full account read shared between the two engine copies; the overlap base falls back to the sizing balance (issue #1287)

**Section:** Account reads, Full auto (money path)

Release 202 on the Air showed the FULL account read (`fetch_account`, the one that asks Kalshi for the balance) being the throttled caller:
hundreds of balance requests an hour with dozens answered 429, in both app copies. Each of the watcher's two engine copies (E, the live loop, and H,
the shadow/panel/standing-orders copy) has its own account cache, and they share only the read lock and the 429 cooldown. So when both wanted a
background read, one waited for the lock and then sent its own read anyway. A 429 on that read left the partial answer (bets in hand, balance
missing), which is what produced "full auto overlap check couldn't read open bets (no balance for the sizing base)" and "extras skipped".

- **Shared read (`acct_share_publish` / `acct_share_borrow`):** after a good full read a copy offers a private snapshot to the other copy
  (`ACCT_SHARE`, handed to both by `share_account_cooldown`). A BACKGROUND read (max_age above 0, not urgent, no `since`) in the other copy adopts
  it instead of sending its own, with the ORIGINAL read stamp (never re-stamped with now) and the positions memory it was read with. It is only
  borrowed when: the switch is on; it came from the other copy; it is younger than the caller's own max_age; it is newer than the borrower's own
  cache; no money moved (the in-process generation `ACCT_SHARE["gen"]`, bumped wherever a cache is zeroed, and the cross-process money stamp both
  unchanged since the read began); and it carries the positions snapshot. The offer and the borrowed copy are deep copies.
- **Never touched:** guard, sell and take-down reads (urgent, or max_age 0 without `since`) never borrow, never wait longer and never get staler.
  A `since` read never borrows. The retry/Retry-After, shared cooldown, single-flight, 60 s cache and balance_prio mitigations are unchanged. No
  limit was raised; the one place a fail-closed bound moved is the overlap base below, which is allowed only beside a fresh combo list.
- **Overlap base (`strict_balance`):** the strict overlap/killer-overlap base still uses the account cache's balance (read within `CAP_READ_AGE`).
  When that read is partial (combo list fresh, balance missing), the sizing read's balance (`BAL_CACHE`) is also used if it is within the same
  `CAP_READ_AGE`, not dropped by a money move and not begun before the last money stamp. It is NEVER used when the account cache's combo list is
  itself older than `CAP_READ_AGE` or zeroed by a money move (the overlap count is taken from that list, so a fresh balance beside an old list
  would let a stack past the limit through; found in the release 203 review) and that case fails closed as before. With several figures the SMALLEST is used (a smaller base only makes the overlap rule
  stricter). Nothing qualifying is still None and the caller fails closed exactly as before. A stale figure is never used past that bound.
- **Kill switch `bal_share_off`** (default off = sharing ON; True, junk or unreadable settings = old behaviour). Registered in SHARED_KEYS,
  WATCHER_SYNCED, the watcher's SYNCED and SET_KEYS, the Settings page toggle and the settings defaults. It governs both the shared read and the
  overlap-base fallback.
- **Measure:** the hourly account line now has a second line, "full account reads this hour (counts)": reads sent by kind (guard, since,
  background), reads shared from the other copy, overlap bases taken from the sizing read, and none in bounds, plus the busiest background callers.
  Counts only, no amounts.

- **Review fixes:** the borrow makes both deep copies FIRST, re-checks the generation and money stamp, then writes the cache and the positions memory;
  if a sale zeroed the caches during the writes, the borrowed cache, the positions memory and the singles memory are all zeroed so pre-sale
  positions can never be trusted afterwards. A guard/urgent/max_age 0 read never publishes an offer (it pays no copy cost); only background reads do
  (about 1.6 ms per 300-bet copy, measured on a synthetic list). With the switch off the offer never pings the hub (the switch is checked before it).

**What this does not fix:** guard reads (about one per live-loop tick when urgent) cannot be reduced without slowing sell checks, which is not
allowed. The borrower does not receive the other copy's pots/ledger notes. The new hourly line shows what is left after sharing.

Tests: `tests/suite/t_bal_share.py` (real `fetch_account` on two engine copies, the registration, the strict base, the hourly line, 16 mutants
including a fail-closed-when-stale one).

### Added in release 2026.12.14.202 (folded from docs/changes)

All recorder, measure-only or wording. No new automatic money movement. New kill switch `altcrypto_rec_off` (default off = recording on).

#### Balance 429 counts and the crypto recorder's status line (issue #1275)

**Section:** Money-path priority (#1253) and the crypto minute recorder (#1267)

Measure-only. No retry, cooldown, cache, cap, size or order changes. Reviewed as money-path because it adds one line to `account_get`, the signed read every account read uses.

Why: on release 201 the Air logged 13 HTTP 429s in an hour, all on `GET /portfolio/balance` (11 inside the four-request account read, each recovered on its first retry; 2 on the sizing read, one of which skipped a panel pass, which fails closed and recovered). The mechanisms (retry with Retry-After, shared 429 cooldown, single-flight, 60 s `ACCT_CACHE`, `BAL_TTL`, recorders yielding) already exist, and only the balance step ever 429ed, about every 5 minutes, beside the commodity15 recorder's bursts. The log cannot say which caller sent a throttled request, so no change is justified yet.

- `account_get` calls `bal_req_note(status)` for `/portfolio/balance` only. It counts requests and 429s by caller in `BAL_REQ` (`sizing` = `balance_for_sizing`, `full` = `_fetch_account_read`, `other`), found from the call stack's function names. Wrapped in try/except, counts only, no key, URL, header or amount.
- The existing hourly "account reads in the last N min" line (`acct_stats_note`) is followed by `balance requests this hour (sent/429): sizing a/b, full c/d, other e/f`, then the counts reset. Requests answered through the Mac hub are not counted by the copy that asked (the Mac counts them).
- Next step once an hour of data shows a pattern: slow the caller that gets throttled (for example fetch the balance first in the full read, or serve it from `BAL_CACHE`), keeping guard and sell reads unthrottled.

Crypto recorder (#1267) visibility: it logged a line only when a pass wrote rows, and `crypto_rec_loop` sleeps 260 s first, so a restart looked silent for about 5 minutes. Now `crypto_rec_loop` logs `crypto recorder: starting; first read in about 4 minutes...` at once, and `cryp_status()` (engine, called each loop pass, at most once per `CRYP["status_every"]` = 300 s while the switch is on) logs `crypto recorder: on; rows_last_5m=N problems=P backoff=none|resting Ns after a read problem|yielding to the money path`. Reads only its own counters (`rows_total`, `err_total`); no Kalshi call, no lock. Off (kill switch `crypto_rec_off`) = no line.

Tests: `t_balance_429_count.py`.

#### Release 201 review nits (issue #1277)

**Section:** crypto minute recorder (#1267) and the profit harvest scoreboard line (#1266). Recorder-only and display-only; no money-path change.

- Crypto recorder disk: `CRYP["max_rows"]` for `cryp_tob` 1,500,000 -> 400,000, in line with the other recorders' caps. Tests and the retention check follow.
- `cryp_resolve` now reads through `_get_429_paused` (fail-fast, no pause held, so a 429 is noted for the shared recorder back-off) instead of a bare `requests.get`. It also honours `CRYP["pause_until"]` and sets it after a refused read, like the main pass. Still runs on its own 600 s cadence behind the `shadow_cooling` gate.
- `tools/crypto_rec_report.py` opens the history file with `Path.as_uri()` (paths with spaces or `?`/`#` no longer break the read-only URI), like `spring_brake_report`.
- Scoreboard line "Profit harvest": one name everywhere ("Profit harvest (selling a live bet early for a profit)", also the Settings switch label). The "(it adjusts itself)" subtitle is dropped when the harvest is switched off. The line stays hidden until one harvest has finished (`n>0`), unless the switch is off (the view now carries `off`). "; no change." is now "; nothing is being adjusted."
- Wording: Settings crypto recorder text says "the app's own price estimate" instead of "fair-price model"; the friend sharing note reads "Sharing is ON: only anonymous counts are sent."

#### Solana and XRP hourly ladder recorder, measure only (issue #1279)

**Section:** Fair prices and data (beside the crypto recorder, #1271)

A measure-only recorder and report for Kalshi's hourly "above strike" ladders on Solana (KXSOLD) and XRP (KXXRPD). It asks one question: after about 4-5c round-trip cost, is there a repeatable positive edge against a zero-drift fair price built from the real-time Coinbase spot? It never buys, sells or changes a limit, uses no account and no key, and makes public GETs only.

- Engine (`nfl_combo_planner.py`, block `CALT`): `calt_run` reads each series every 90 s (30 s when a close is within 10 minutes, 10 minutes when nothing is listed), keeps strikes within 3% of spot and closes within 80 minutes, and writes `alt_tob`. `calt_spot_tick` stores the Coinbase price every 30 s into `alt_spot` (through the shared `cryp_spot` cache) so the report's one-minute volatility has a price in most minutes. `calt_resolve` stores settled outcomes in `alt_result` through `_get_429_paused(..., False)`. Retention is 45 days (caps 2M and 300k rows; a live check found about 14 SOL and 2 XRP strikes inside the 3% band per read, roughly 21k rows a day, about 1M over 45 days) so the report's 30% test slice reaches at least 5 days; the crypto recorder had 14 days (about 4.2 test days) until #1281 raised it to 45.
- Yields to the money path: the pass is skipped while `shadow_cooling()` is true (checked again after the random wait) and rests 60 s, doubling to 5 minutes, after a failed read.
- Kill switch `altcrypto_rec_off` (default off = recording on), registered in SHARED_KEYS, WATCHER_SYNCED, the watcher SYNCED and SET_KEYS, the settings page toggle and the CFG default. Unreadable settings or junk read as off.
- Watcher: `altcrypto_rec_loop` thread, logs `calt_status()` (rows, passes and problems) at most every 5 minutes.
- Report: `python3 tools/altcrypto_rec_report.py [--db PATH] [--vol-window N] [--quiet-unless-positive]`. Read-only. Reuses `crypto_rec_report` (zero-drift fair price, marks at 60/30/10/5 minutes, Eastern-day 70/30 train/test split, 12-cell grid, day-clustered bootstrap with Bonferroni). Verdicts COLLECTING / NO EDGE / INCONCLUSIVE / CANDIDATE need at least 5 test days and 100 entries, so about 17 recording days. Last line: `RESULT: altcryptorec verdict=...`.
- Honest odds: low, about 5%. Hourly crypto ladders are priced by market makers who hedge on the same spot feed, so a CANDIDATE is more likely a modelling artifact than money. A CANDIDATE only justifies a larger measurement, not trading.
- Rejected: KXINXU (no free real-time S&P reference; ladders hedged against SPX options), macro series (covered by flscan), KXDOGED (thin).
- Tests: `tests/suite/t_altcrypto_rec.py` (plan, run, resolve, account-free and registration, report on planted, efficient and informed data, mutants).

#### Crypto recorder keeps 45 days (issue #1281)

**Section:** Crypto minute recorder (#1267). Recorder-only; no money-path change.

- `CRYP["keep_days"]` 14 -> 45. With 14 days the report's 30% test slice was about 4.2 days, under `MIN_TEST_DAYS` (5), so `tools/crypto_rec_report.py` could only ever say COLLECTING. At 45 days the slice is about 13 days. This matches the SOL/XRP recorder (#1279).
- Row caps sized for 45 days: `max_rows` (`cryp_tob`) 400,000 -> 4,000,000 and `spot_max_rows` 150,000 -> 500,000. A live count inside the 3% band found about 28 BTC and 17 ETH strikes a read (1 each for the 15-minute series), at about 1,920 hourly-ladder reads a day (60 s, 20 s near a close) and about 2,600 15-minute reads, so about 90k `cryp_tob` rows a day (about 4M over 45 days) and about 9k spot rows a day. The old 400k cap held only about 4.4 days, so the cap, not the 14 days, was the real limit; it would have capped the 45 days too. Disk cost is the trade: roughly 0.7 GB at the cap (about 170 bytes a row with its two indexes), against 70 MB before. #1277 had lowered the cap from 1.5M for disk; the history file is the only thing that grows, and nothing reads it but the report.
- The "Retention: 14 days and row caps (1.5M market rows, 150k spot rows)" line in the #1267 section of `CLAUDE.md` is superseded by this file; the release owner folds it in.
- Tests (`t_crypto_rec.py`): retention constants, pruning past 45 days, the cap holds 45 days at the measured rate, and the 30% slice at 45 days reaches `MIN_TEST_DAYS`.

### Added in release 2026.12.14.201 (folded from docs/changes)

#### Profit harvest gets its own evidence brake (issue #1266)

**Money path: the in-game profit harvest (`harvest_spring`) now adjusts itself from its own results.**

The profit harvest (release 200) lets a live single be sold at a profit below the fixed exit bar when the live chance is clearly under what the sale nets. It had no back-down of its own. Now each finished harvest sale is scored against what holding to settlement would have returned, and the harvest's margin moves smoothly with that evidence. It never switches the harvest off and never waits on a clock.

**Measure.** From `sell_log` rows with `spring = 1`, `result = 'sold'`, a settled outcome (won or lost; void and open are skipped), a recorded `done`, and a whole-position sale (`frac` = 1). Per sale, in log growth at a nominal 5 percent stake: `ln(1 + f*(sold-1)) - ln(1 + f*(held-1))`, where sold is the offer net of the rounded order fee over cost, and held is pays/cost if it won, 0 if it lost. Above zero means the harvest beat waiting.

**Shrinkage.** Pooled mean is `sum/(n+10)`, needing at least 5 scored sales. A league's mean is `(sum + 15*pooled)/(n_league + 15)`. League key is the same as the posterior's league.

**Move.** Negative shrunk mean: the margin (the "live chance must be this far under the net" edge) widens by up to 0.06, reaching the cap at a shrunk mean of -0.02. Loosening is harder: only a league with at least 30 scored sales whose lower confidence bound (1.64 standard errors, spread floored at 0.01) is above zero, and by at most 0.01 (floor: half the base edge). The harvest therefore never turns off, and is never looser than today's rule unless the evidence supports it.

**Fail closed.** Any read error, missing `sell_spring` column, unknown league or too little evidence gives a move of 0, which is exactly today's rule (the call to the margin rule is unchanged when the move is 0). Cached 10 minutes (2 minutes after an error), newest 400 rows.

**Unchanged safety floors:** fresh score, in play, two-sided book, cost floor, Pause, daily cap, outer limits, kill switch `bars_spring_off` (still turns the whole harvest, brake included, off). No new setting. The live loss cut (`live_cut_leg`) is untouched.

**What changes money behavior:** `harvest_cond` takes an optional margin move; `harvest_spring` passes the brake's move for the position's league. With no evidence it is identical to before.

**Visibility.** `analytics()` adds `spring_brake`; the scoreboard shows one plain-English line, no dollar counts-up. New read-only `tools/spring_brake_report.py` (`--db`, `--f`, `--json`) prints counts and a verdict (COLLECTING, BEATS_HOLDING, LEAKING, EVEN) from the same math.

**Tests:** `t_spring_brake.py`, `t_spring_brake_report.py`, with mutants; `t_bars_spring.py` mutant anchors updated.

#### Profit harvest brake: review follow-ups (issue #1266)

**Money-adjacent: the brake's per-sale score changes scale and shape; the harvest's margin rule and every safety floor are unchanged.**

- **Score per dollar of cost, not log growth (M1).** A finished harvest sale is now scored `(what the sale kept after the rounded fee - what holding paid) / cost`. The old nominal-5% log form was concave and leaned toward selling. Constants rescaled so sensitivity is the same at small gaps: `scale` 0.02 to 0.4, `sd_floor` 0.01 to 0.2; the `f` setting is gone. Caps, shrinkage, minimum evidence, the loosening bar and fail-closed behavior are unchanged.
- **Part fills (L2).** When a harvest sale fills only part of the position, its history row now uses the house part-sale layout (offer = the part sold, `pays` and `cost` = the full position, `frac` = the share sold; readers multiply by `frac`), and the score skips it. Other rows are written as before.
- **Done filter (L3).** A mutant now proves a sale not yet marked `done` is never scored.
- **Report tool (L4).** `tools/spring_brake_report.py` now loads the engine's own maths (`spring_sale_delta`, `spring_brake_calc`, `bet_key`, `SB`) from a throwaway copy and picks rows by the same rule (done, newest 400, league from the ticker). `--f` is removed, `--engine` added. The test compares the tool's table with the engine's real brake table on the same file.
- **App line (L7).** Says "better/worse than waiting" from the shrunk value the brake uses, and says plainly that the harvest is switched off when `bars_spring_off` is on. The header no longer claims it never switches off.

#### Crypto minute recorder and out-of-sample report (issue #1267)

**Section:** Fair prices and data

Measure only, record only, no money movement. A watcher thread (`crypto_rec_loop`, started with the other recorders) calls the engine's `cryp_run` about every 10 s; each Kalshi crypto series is due once a minute (`CRYP["every"]`), or every 20 s when its nearest market closes within 10 minutes. Series: `KXBTCD`, `KXETHD` (hourly ladders) plus `KXBTC15M`, `KXETH15M`. The 15-minute series are also covered by the older `c15_tob` recorder; they are repeated here only so the report sees one table with a spot price beside every quote.

What is stored (the history sqlite, three tables, public data only, nothing about the account):
- `cryp_tob`: ts, series, ticker, event, product, close_ts, strike, yes bid/ask, their sizes, last price, volume, the recorded spot, seconds left. Only threshold ("greater" / "greater or equal") markets, closing within 4 hours, strike within 3% of spot, uncrossed books, and only when a spot price was read in the same pass (no spot, no row).
- `cryp_spot`: the reference price (Coinbase Exchange public ticker `products/<BTC|ETH>-USD/ticker`, the host cryptofair already uses; no key, cached 8 s, 30 s rest after a refused read).
- `cryp_result`: settled result per ticker from Kalshi's own `/markets?tickers=` (1 yes, 0 no, -1 unsettled after 3 days), filled by `cryp_resolve` every 10 minutes.
Retention: 45 days and row caps (4M market rows, 500k spot rows; raised from 14 days / 1.5M / 150k in release 202, see #1281 below), pruned every 10 minutes.

Politeness: the Kalshi read is `_get_429_paused(..., False)` (public, fails fast on a 429, no pause held). The pass is skipped while `shadow_cooling()` is true (account reads cooling or the recorders asked to yield), takes one `shadow_jitter()` wait with no lock held, and after a refused read rests 60 s, doubling to 5 minutes. Nothing here calls an order, key, balance or POST path.

Kill switch `crypto_rec_off` (default False = recording on; anything other than a clean False, including an unreadable settings file, means off). Registered in `CFG`, `SHARED_KEYS`, `WATCHER_SYNCED`, the watcher `SYNCED` and `SET_KEYS`, the settings.js `tgl()` row and the engine settings-page `switch()` row.

`tools/crypto_rec_report.py` (read-only sqlite, no network, never imports the engine): takes cryptofair's predicted probability (zero-drift N(d2), vol from the recorded spot's 1-minute returns) against the quote at 60/30/10/5 minutes before the close, buys the cheaper side at the ask, charges the taker fee `0.07*p*(1-p)`, and settles on Kalshi's result. Cell (vol scale x edge threshold, 12 cells) is chosen on the earlier 70% of Eastern days only, then scored on the later 30% with a day-clustered bootstrap and a Bonferroni-corrected interval. Verdicts: COLLECTING (under 5 test days or 100 test entries), NO EDGE, INCONCLUSIVE, CANDIDATE (interval above zero after fees and the train mean positive). `--quiet-unless-positive` prints nothing unless the verdict is CANDIDATE. It is a measurement, not a trading signal; nothing reads it.

Tests: `t_crypto_rec.py` (exact rows, band/horizon/crossed-book filters, kill switch values, cadence, yielding, rest after a refused read, retention, resolver, column allowlist and source scan for account-free storage, isolation, registration in every list, report on planted / efficient / informed synthetic data, read-only and no network, and mutants of each guard).

#### Release 200 review follow-ups

**Section:** "Money-path priority on Kalshi's rate limit (#1253, #1257)" and "Friend setup / sharing" (caching, UX and tests only; no buy, sell, size or cap rule changes)

- **Friend rows after a Settings start.** Starting Full auto from Settings closes an unfinished friend setup on the Mac. The Settings page now asks
  `/app/api/friend` again right after a successful `full_auto_set` (`fwRefresh()` in `friend_wizard.js`, called from `faSet` in `fullauto.js`) and
  redraws the "Finish setup" and sharing rows with `fwShareSync()`, so they no longer stay stale until a reload. The sharing row now says in plain
  words "Sharing is OFF right now: nothing is sent until you switch this on." (or "Sharing is ON."), and updates when the switch is tapped. A friend
  whose setup was closed from Settings has never chosen sharing, so it is OFF until they switch it on.
- **Short cache on two hot gates.** `balance_prio_on()` and `sp_on()` / `fw_pool_blocked()` (the rule itself is now `_fw_pool_blocked_raw`) go through
  `_gate_cached`: an answer is reused for at most `GATE_TTL` = 5 s AND only while a signature of the files and in-memory settings it reads is
  unchanged (stat of the settings file, the friend file, the invite file, `CW_FRIEND_SETUP`, the key's `CFG` value). Flipping a kill switch or a
  friend's sharing choice is therefore honoured on the very next call, not after the TTL. Any error building the signature or the answer caches
  nothing and returns the shut answer (`balance_prio_on` False = off, `fw_pool_blocked` True = blocked, `sp_on` False). No money rule moves.
- **#1257 survivors.** A follow-up pass taken by `bal_retry_take` is now due no sooner than the shared cooldown ends (`max(BAL_RETRY_GAP,
  _bal_cool_left())`, as `_bal_failed` already did); this only delays a retry look during a Kalshi cooldown, it never sizes or buys anything itself.
  New tests pin `BAL_FAIL_TTL` = 15 s and its behaviour, the stale limit (`BAL_STALE_MAX`) on the recent-failure answer, the retry wait, and the
  watcher's `w > 0.5` rule in `balance_retry_round` (reviewed: the loop sleeps at least 1 s, so a wait of 0.5 s or less goes now and a longer one
  waits, with no spinning; unchanged).
- **Tests:** `t_balance_priority.py` (section I and its mutants), `t_friend_wizard.py` (L35, L36, P6b, P6c; mutants now target `_fw_pool_blocked_raw`
  and clear the gate cache).

#### Resting sells for all positions: follow-ups

Small hardening on top of the resting sells for every in-play single (release 200, including the cash-out limit reserve and the take-down rules). With the "Rest sells on every in-play single" switch OFF nothing here applies: it behaves as it did before that change.

- **Money-path priority.** While an order or sizing read is going out (the money-path priority hold), the module now stays quiet like it does for a cooldown: no new asks, polls, re-prices or scans. Take-downs and the opposite-bet check still run, because a leftover ask can open a bet. The check is made at the start of each pass, so the module's own reads never silence it.
- **A 429 on a take-down.** The cancel's 429 now carries Kalshi's Retry-After into the shared account cooldown (before, the branch did run on a real 429, because the status arrives on the refusal as `KalshiRefused.status`, but it carried no Retry-After and it also ran with the switch OFF; the fix is the Retry-After, taken from the 429 response in `_order_fail`, plus gating it on the switch). After the first 429 no more take-downs are sent that pass, and the next pass starts where the last one stopped so the same ten orders are not always tried first.
- **Switch OFF is untouched.** The module's own order calls still hold the recorders as before, there is no per-pass take-down cap, no cooldown from its own 429, and a failed take-down trips at once.

## Follow-ups from the review of this change (release 200 follow-ups PR)

- **Which orders come down first (money-adjacent).** When a 429 or the per-pass cap lets only a few take-downs through, `rts_pass` now sorts the waiting orders so
  those with a hazard reason (position gone or smaller, tripped, Pause, cash-out limit used up, a switch off: `rts_down_rank` 0) go before those whose only reason is
  that their own time is up (rank 1; they also expire on Kalshi by themselves). The sort is stable, so the fair start (`rot`) still applies within each group. Switch OFF: untouched.
- **Quiet passes counted by cause.** `rts_quiet_count` keeps `RTS_ST["quiet_by"]` (`cooldown`, `balance_wait`, `balance_read`, `money_prio`) and logs the counts every 20th quiet pass, so the
  placement lost to the money path can be measured. Counts only; `rts_quiet` itself is unchanged.
- **Tests:** the per-pass `pass_429` reset, the Retry-After capture in `_order_fail` from a real 429 response, the hazard-first order and the cause counter, each with a mutant.

#### Release 200 review nits: stronger gate-cache fingerprint, more mutant tests

**Section:** "Money-path priority on Kalshi's rate limit (#1253, #1257)" (caching and tests only; no buy, sell, size or cap rule changes)

- **`_stat_sig` also reads the inode and change time.** The short gate cache (`_gate_cached`, `GATE_TTL` 5 s) keys on a fingerprint of each file its
  answer reads. That fingerprint was (modified time, size), so a settings change of the same size inside one clock tick, or with the modified time set
  back, could be served from the cache until the TTL ended. It is now (modified time, size, inode, change time), all in nanoseconds: a same-size
  rewrite, a file replaced by a same-size one (new inode) and a set-back mtime (the change time still moves) each end the reuse on the next call.
  A missing or unreadable file is still `None`; any error still caches nothing and returns the shut answer (fail closed, unchanged).
  This corrects the earlier note that said the key was "the stat of the settings file": it is this four-part fingerprint.
- **Tests (`t_balance_priority.py`, `t_resting_all.py`):** the same-size probe (`false` rewritten as `"yes"` with the mtime forced back) is honoured on
  the next ask; each of the four fingerprint parts changes it alone; `_kill_sig`'s in-memory `CFG` value is a backstop (CFG changed with the file
  untouched); `sp_on`'s key includes the invite file. `rts_down_rank`'s time-is-up branches are pinned (position gone, smaller, exactly enough, per-pass
  cap hit, tripped, and the plain 1). Mutants: each fingerprint part dropped, `_kill_sig` without `CFG`, `sp_on` without the invite file, and the
  `rts_down_rank` position and `cap_hit` guards removed.

ROADMAP: crypto fair-value recorder shipped (measure only); decide on any strategy only after the report shows CANDIDATE on weeks of data.
