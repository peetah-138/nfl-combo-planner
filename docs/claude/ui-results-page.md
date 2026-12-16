# Product notes: Results page

_Moved verbatim from `CLAUDE.md` (the product section). The Results page. Index: `CLAUDE.md`._

### Results page
- P/L by week, history with sport/date/outcome filters, the paper gate, and "📊 What's working": combo price
  levels (every quote by band: hit vs expected, riding return, worth at game time, lab ride vs smart sell),
  bet types and sports (real vs paper, return, smart-sell replay, CLV), selling (ridden vs cashed, automatic sales,
  per-league smart-sell tuning), and the read-only knob registry card (#228 PR1, see Selling). Results re-reads
  itself after a sale or any money change (#242, see Live page).
- **Profit scoreboard (issue #138, read-only).** Top of Results (`pbBlock` in `watcher/spa/scoreboard.js`; it replaces
  the old combo-only KPI row once it has data). Source of truth is the **`ledger` table**: one row per finished market
  (combos from `_fetch_account`'s bets; single bets/spreads/totals via `_single_ledger` from the same fills and
  settlements, read as a signed YES position so NO bets and closing by buying the other side are right), written by
  `ledger_note` at the end of every direct Kalshi account read (only changed rows; never raises into the read).
  cost = money paid to open + every fee (incl. a settlement `fee_cost`), back = sale proceeds + settlement payout;
  `sold_back`/`sell_fees`/`n_sold` for sales; `closed` = Kalshi's sell/settle time, else the Mac's `bets.settled`, else
  when first seen. `profit_board()` (cached 2 min; `api_results` → `board`): week (from Monday) / month / all time with
  profit, ROI, fees, days up/down, best/worst day, a running total (scrubbable), open bets as a separate **estimate**
  (last `pulse` row ≤ 30 min), Smart Sell vs holding (scorecard), Smart Buy skips (from `analytics()["smart_buy"]`'s
  gate, paper at $5), and breakdowns: bet type (paper beside it), league, how it ended (smart sell / you / held won /
  lost, with "vs holding"), source (panel, panel extras via the item's new `origin`, Buy straight, Build and other app buys, Live buy ideas
  together, held before tracking, you on Kalshi), price quality (panel items: expected edge band vs actual ROI,
  predicted chance of profit vs actual per league, CLV, time before start; real and paper), stake. Groups under
  `BOARD_FEW` (20) say "too few to trust"; `_board_say` writes one sentence per breakdown using a ratio-estimator ROI
  standard error (|z| ≥ 2 = "more/worse than luck explains"). Tests: `t_scoreboard.py`, `test_scoreboard.py`.
  **Sales in V2 fills (#333):** Kalshi reports a sale at the YES price with the side flipped (selling YES shows as
  "sell no"); `fill_yes_delta(f, pos, n)` treats every `action: sell` as closing what is held (towards zero; any excess
  opens the other side), and with nothing held or no `action` uses the YES-book direction (`book_side`,
  `outcome_side`), else the legacy side; buys keep their side. `ledger_note` writes only rows that differ from the saved
  one (`_ledger_same`, money to the cent), so rows written wrong before are put right on the next account read; the
  old guards stay (fewer fills, settlement-only rows, rows closed 180+ days ago). Read-only. Test: `t_ledgersales.py` (A, B).
  Not built yet (in #138): weekly summary push, automatic tightening from losing groups, links into settings.
- **Wording on the self-tuning and Smart Buy cards (#304, #290, #307; text only).** The self-tuning brake reason says "less than
  holding was worth at the time"; its sections are named "Changed (live now)", "Waiting its turn", "Held back: the newest bets
  disagree" and "Still a test, nothing changes". On the Smart Buy card "beats plain" is now "skips helping", and the
  scored-on-paper note reads "Only bets that would have made today's panel teach Smart Buy. The rest are for the paper book".
  Tests: `t_knoblive.py`, `test_knobshadow_ui.py`, `test_analytics.py`.
- **Smart sell's decision log and scorecard (issue #115, read-only).** `log_decision` writes a "skipped" once per bet
  and reason (again when the offer's 10%-of-cost band changes; `SELL_TOLD`), trims to the newest `SELL_KEEP` (3,000)
  other lines but **never trims sales, hedges or "check"s** (`_trim_sell_log`, at 1.5 MB), labels `by` as
  mac/phone/pi (`device_label`), and copies every sale-type line into the **`sell_log` table** (`sale_store`;
  `sale_import` copies the file's older ones once). Sale records now carry `frac`, `kind`, `side`.
  `sale_outcomes()` (the watcher's shadow loop, outside `odds.lock`, at most every 10 min; public `GET /markets`, ≤ 200
  markets) records what holding would have paid for each sale (`sell_log.outcome/held`) and each sold ledger row, for
  60 days. `sell_scorecard()` (in the board; What's working › Selling, `scoreCard`): per league and reason, sold for
  (the ledger's proceeds after the sale fee, else the logged offer net of the single fee) vs holding paid, too early vs
  right and dollars left on the table; your own sales; ridden combos' best real offer vs payout. Not yet fed to
  `smart_tune` (that would change selling).
- **"Cover the early games" paper test (issue #74):** paper only, no money. Its own `cover` **table** holds the test's
  rows (status, slots, result JSON); it never writes the `panel` table or calls `panel_record`, so it can't touch the
  $300 gate or `analytics()`. It is **not** the sole storage, though: `cover_ticks` records `state='sim'` rows into the
  **shared `ticks` table** exactly as `lab_ticks` does. Isolation from real bets does **not** come from a separate table
  — `_paths`/`_sl_paths` (the only consumers of these ticks) read `ticks` with no state filter and bucket by
  `round(ts)` (last-writer-wins); it comes from those being **replay/analytics-only** readers that never drive a real
  buy or sell. (Sim ticks sharing the `ticks` table is pre-existing `lab_ticks` behaviour, out of scope here.)
  `cover_pass`/`cover_ticks` run in `shadow_loop` **outside `odds.lock`** (both do batched Kalshi `requests.get` via
  `fetch_results` and `cover_ticks`' own calls, and the lock is the one `panel_loop` holds to place a real approved
  buy) across the whole NFL week (gated by `_nfl_week_end`, not Sunday-only): the week's slate is bucketed into ~90-min
  kickoff checkpoints (`_cover_week_slots`), the earliest checkpoint (Thu night / Sat / Sun-early) is "covered both
  sides" before kickoff, and the one surviving **full-week-slate** combo (the early winners carried together with every
  later game's higher-`p` side; no `fair` in this path) is measured at each later checkpoint and replayed through smart
  sell (`sim_exit`, which already applies the cash-out discount; `cover_ticks` feeds it `state='sim'` ticks, which the
  replay needs because `lab_ticks` only scans the `panel` table). `beat_cost` = the best smart-sell exit beat the
  doubled cost of covering both sides; the baseline is a single $5 **favourite-side** combo (the highest-Kalshi-price
  side of each early game) — a rough proxy only: the cover path has no `fair`, so it can't pick by edge, whereas the
  real panel picks by edge (`fair - p`) and often takes the underdog. Everything is JSON in the existing `result`
  column (no schema migration). Covering both sides adds no EV (the vig is paid twice) — it shifts variance and timing;
  the test measures whether smart sell's exit beats the doubled cost. Results > What's working shows it in `edgeBlock`
  (next to the gate), not in `anBlock`. Both bodies are fully defensive (never crash the loop). Tests: `t_cover.py`
  (engine), `test_cover.py` (page). The cover pass picks its Sunday with `_cover_sunday(now)` (Pacific date of the pass's own clock); `t_cover.py` pins its week (Sunday 2026-11-22) so it no longer depends on the real date or time zone (#370).

- **Cover test, v2 (#340).** Every later checkpoint is rebuilt from Kalshi's results each pass in slate order: worth =
  what a cash-out would get given the picks settled so far (full payout once nothing is left); the first lost/tied pick
  marks the survivor dead (`lost`, `alive: false`) and it is worth $0 from then on. The replay is one sale and stops where
  the lost pick was last alive (`sim_exit(c, until=)`, default unchanged); won early legs start at 1.0. Costs include the
  taking fee on every combo (`_cover_fees`, `fees_both`, `one_sided_cost`). **Lean variant** (`cover_lean_split`): only
  close early games (favourite under `COVER["lean_fav"]` 75%) are covered both ways, lopsided favourites carried; the
  result gets `variants: {full, lean}`, `value`, `lost`, `v: 2`; `cover_math` previews lean (`p_alive`); `cover_summary`
  adds `fees` and a `lean` aggregate; older finished weeks (< 45 days) are redone once, quietly. Card: "Cover all | Lean"
  table, carried favourites and upsets, "out" checkpoints, green/red profit.
- **"Combos as the cheap way in", paper (#341 C).** Own `carry` table, apart from the panel, the $300 gate, the quotes
  table and every learned number. `carry_pick` (shadow loop, under `odds.lock`, quick) picks 2-3 near-even picks (mid
  35-65%, gap ≤ 6¢) from separate games within 8 h (one set a day); `carry_pass` asks the price **outside** `odds.lock`
  via `carry_quote` (clears a leftover request, never accepts, always withdraws); ≤ 1 attempt a round, 24 a day; never
  paused, on the Pi or without trading access. `carry_note` (also after every `get_offer` combo quote) logs separate-game
  near-even 2-3 leg quotes and paper-buys $5 at or under the legs' mid product (same-game only logged; none with a game
  under way). `carry_resolve` settles after the taking fee. Results: `carryCard`/`carry_summary` ("too few to trust"
  under 20).
- **Held to the end: how it has done, on Results (#461; "How it ended" tab; display only, nothing moves money).** Pete saw
  the "How it ended" breakdown, concluded that holding to the end has a poor record, and wants smart sell to become aware of
  it; he chose to show it on Results first while the paper test (`tools/exit_replay.py`) measures it. No buy, sell, sizing or
  gate decision changes. `profit_board()` adds `periods[*].held` (from `_held_facts` + `_held_summary`, both read-only; the
  existing groups and the "vs holding" column are untouched). The tab shows, above the table: `Won 5 of 17; at these prices
  you needed about 3 in 4 to break even`, the break-even being the average cost per $1 of payout (`_in_n` turns it into "N in
  M" or a percent), tagged `small sample` under `BOARD_FEW` (20) bets; and below it (under "Held to the end: lost"): **Could
  have been sold higher**, `N of M traded above what you paid before closing (best bid beat cost by $a to $b)`, plus how many
  had no price history, also tagged `small sample`. Data: only what the app already stores. A combo's payout comes from
  `bets.pays` and its best price from its real `offers` (the same source as the "rode to the end" line); a single bet's
  contract count was not kept in the ledger, so its price paid was unknown: it counted as "no price history" and was left out
  of the break-even (counting only the winners would bias it; see the next bullet for the stored count). No division by zero:
  no payout known gives "no break-even", no bets gives no line. Tests: `t_heldlosers.py` (the rate wording, every empty and
  zero case, board end to end), `test_scoreboard.py` (the lines on the page, phone dark and light).
- **Each bet's contract count is stored in the ledger (follow-up to #461; bookkeeping only).** Single bets did not keep how
  many contracts were bought, so Results could not price them (the "could have been sold higher" line only covered combos,
  whose payout is in `bets.pays`). The `ledger` table now keeps per bet `n_bought` (real: contracts opened; a fill that
  closes a position is not counted; a fill that flips the side counts only the part that opens) and `unit_cost` (real: all-in
  cost per contract: money paid to open plus the buy fees, not the sale fees; `(ledger.cost - sell_fees) / n_bought`, rounded
  to 4 places). No buy, sell, sizing or gate decision reads these fields; nothing moves money; rule 8 untouched; the buy path
  itself is not touched. No new Kalshi call: both come from the fills `_single_ledger` / `ledger_note` already read
  (`bought_n` for combos). Schema is additive and backward compatible: `_ledger_table` adds the columns to an older file with
  `alter table` (checked against `pragma table_info`, so safe to run twice), alongside the existing `nf` column. Old rows
  stay NULL = unknown. The first account read after a restart fills a row whose fills are still inside Kalshi's window
  (`LEDGER_SIG` starts empty; `_ledger_same` sees the difference); a row whose fills have aged out stays NULL, and a saved
  count is never overwritten by an unknown one (`coalesce(excluded.n_bought, ledger.n_bought)`). A settlement-only row (no
  fills) stays unknown rather than guessed. Reading: `ledger_price_paid(row)` returns `(contracts, cost per contract)` or
  `(None, None)`; it never raises on NULL, zero, negative, text or a missing key. `_ledger_rows()` puts the cleaned
  `n_bought` / `unit_cost` on every row, so `profit_board` rows carry them. **Follow-up (small, not done because #462 was not
  in develop):** once #462 (held losers) lands, `_held_facts` can price a single from `ledger_price_paid(r)` (payout =
  `n_bought`, a contract pays $1; best sell price from the single's own price history; "no price history" when `(None,
  None)`), and the "a single bet's contract count is not kept" wording in `_held_facts` / `_held_summary` and its doc should
  be replaced. Tests: `t_storecounts.py` (counts from fills, settlement-only unknown, migration of an old-schema file, NULL
  handling, `ledger_price_paid` edge cases, and that the new names appear only in ledger bookkeeping, never in a
  buy/sell/sizing function); `t_ledgersales.py` unchanged.

**Release 142: Ready to promote? scoreboard for the paper tests (issue #541).**

A read-only card on Results, under "What's working", that says for each paper test whether it has earned a "go" yet,
in dollars after fees. **Report only: it never turns anything on, and nothing that buys, sells, sizes or sets a limit
reads or imports it.** Turning a test on stays Pete's decision; this is the record he decides with.

**What is judged (settled to dollars today):** the momentum shadow (`mom_shadow` joined to `mom_after`: sell when the
price slips, "protect" and "cut", against holding to the end; bets really sold are left out and counted), the signal
shadow (`sig_sharp`: a paper $10 single bought pre-game when the sharp books' fair price beats Kalshi's ask by 2c, 4c
or 6c after fees; settled from `closes` else `bp_mkt`, whose implied `rs=9` labels are ignored; the lag replay buys at
the ask 30-60 s later), the exposure paper log (`expo_pos`: money a no-both-sides or a game / league / day cap would
have saved, bets that appeared one at a time only), and the exit-cap shadow (`exit_cap_shadow`: capped sell line vs
holding; the recorder defaults OFF, so the row says "switched off" until it is on. This never switches it on).
**Cannot be measured in dollars yet** (grey rows): the league shadow (#476, it compares settings, not bets), prop
prices (no fair price recorded), slate concentration (aggregates, no rule to replay) and the news moves.

**The judge** (`promote_judge`, generalizing `tools/exit_replay.py` `group_result`; its helpers are copied, not
imported: that file is pinned by docs/EXIT_REPLAY.md). Per signal: **one decision per position** (the first time the
rule fires; the recorders write a row every 1-5 minutes, so counting rows would inflate n), the game as the cluster
(second ticker part for a single, the whole ticker for a combo, the first game key for exposure), a game-resampled
range for the total (99%, **99.5% when more than one setting was tried**, because the best of several was picked), the
setting picked on the first 70% of games by time and **scored on the last 30%** (the range is built on those latest
games only), both halves of the time, and the 30-60 s lag replay where the recorder has it (momentum o30/o60, signal ask
30-60 s later). **Passing** needs: **40+ games in all and 15+ games in the latest 30%** (below that: "Not enough data",
no test is run), 20+ decisions, the range's low end above $0, the last-30% net above $0, both halves above $0, and the
lag replay above $0 (a signal with no lag replay cannot pass). **Failing**: enough data but net, the latest games, a half
or the lag is $0 or less. **Not enough data**: too few decisions or games, or positive but the range straddles $0 ("too
close to call"). The reason on screen is the first check that failed, in plain words. **The result is recomputed only
when the settled count changes** (decisions, games, settings tried, total), so refreshing again on the same data cannot
re-roll it.

**Why so strict (season-long false alarms):** the card is re-judged every 15 minutes all season and the push fires
once, ever, so the risk that matters is "a no-edge signal EVER passes". One check at 99% is wrong about 1% of the time
(2-3% with only ~20-25 games and ~6 in the latest slice), but over an 80-game season repeated looks compound it to 7-24%.
Defences: the minimum sample above; the stricter **push band (99.9%, 99.95% with several settings)**, separate from the
card's 99% "Passing" label; and the push needs the pass to hold on **3 successive looks, each on newly settled games**
(not three refreshes of the same data). Simulated with the real judge and streak rule on zero-edge seasons (80 games, 2
bets a game, a look after every game): **1.0% ever pushed with one setting (3,200 seasons) and 1.3% with three settings tried (1,200 seasons)**, against 6-8% of the same seasons in which the card's own 99% label reads Passing at some point. `t_promote.py` repeats the simulation and fails if the rate
passes 3%.

**Real games, not combos (correlated bets):** a real game often spawns several combos (and singles) that win and lose
together. Counting each combo as its own "game" let three combos from ONE game look like three new games, so one lucky
game could beat the "3 batches of newly settled games" rule (19.7% of zero-edge seasons ever pushed, 1,000 simulated).
Now every decision is clustered by the REAL game: a single by its game, a combo by the games of its legs (read from the
`bets` table's leg tickers; a combo whose legs are unknown counts as its own unit, since nothing better is known), and
two bets that share any game are merged into one cluster. Zero-edge seasons with 3 correlated combos per real game: **1.2% ever pushed (1,000 seasons)**; the old per-combo code fails the same test (14% over 250 seasons in `t_promote.py`). The minimum sample (40+ clusters, 15+ in the latest 30%), the
"newly settled" streak, the range and the 70/30 split all count clusters, not combos.

**Fail closed on missing games:** a combo with no entry in the `bets` table cannot be tied to its real games, so it still counts as its own unit, but that is the case where the simulated false-push rate rises (2.1% / 6.2% / 10.4% when 10% / 30% / 50% of combos are missing). The judge now counts those combos (`missing`, `promote_unknown`); while there are any in the evidence, the push band is refused (`push_ok` false, the streak stays at 0, and `promote_push_check` also skips any signal with `missing`). The card still shows "Looking good, not proven yet" with the reason "Some combos are missing their games; waiting", and the push can fire only once every combo's games are known. The `bets` read (`promote_legs`) now has an `ORDER BY` so the 50000-row limit always keeps the same rows.

**What the chip says (no false "go"):** the judge can read "passes" in about 5-7% of zero-edge seasons at some point, so
that is no longer shown as a green "Passing". It reads **"Looking good, not proven yet"** in calm amber, with the streak
("Streak 1 of 3: it has to keep holding on new games before you are told it is ready"). Only a signal that already cleared
the strict bar on 3 batches of new games and was pushed shows the green **"Ready: say go"**.

**Where it lives and why:** one fenced block in `watcher/combo_watcher.py` ("READY TO PROMOTE (report only)"), pure
(`q(sql, args)` rows, config, time), so the Air's updater ships it with no change to the updater, and the engine has
zero diff. Reads are read-only SQL with a `LIMIT 50000`. `GET /app/api/promote` returns a cache (15 minutes) rebuilt on
a background thread, never in the request; the first call returns a "computing" stub and the card asks again after 7 s.
The card (`promoBlock` in `results.js`, styles in `results.css`, the fetch in `common.js` `load('results')`) is one
row per signal: name, status chip, reason, then the dollars and range.

**Push:** the first time a signal clears the push band on 3 successive looks that each have more games settled than the
last (and it is Passing on each), one message "<signal> passed the bar, say go" through `Notifier.add(kind="promote")`:
a normal update, so quiet hours and the 30-minute digest apply, and it avoids every urgent word. A look on unchanged data
adds nothing; a look that is not Passing resets the count. The count (`promote_streak.json`) and the once-per-signal
record (`promote_pushed.json`) live in the home folder and survive a restart (the record is written after the message
is queued, so a restart does not repeat it). Sent only from the watcher's main process (`promote_loop`, every 15
minutes), not the web app or a backup Pi. Watcher-only switches in `watcher.json`: `promote_report` and `promote_push`,
both default true. No engine setting and no phone toggle.

Existing tests that assert "the watcher never mentions the shadow tables" (`t_broad_shadow.py`, `t_signal_shadow.py`,
`t_paper_shadows.py`) now strip the fenced block first; `t_promote.py` proves the block itself only reads.

Tests: `t_promote.py` (one decision per position, the minimum sample, the judge cache, the 99/99.5% rule, the season-long false-push simulation, the 70/30 pick without peeking, every status and
reason, each recorder settled on a throwaway sqlite file, missing tables, the push (3 looks on new data, once, after a restart), the cache
never computing in a request, and the isolation checks).

through the card.

**Release 142: Display and wording batch: Smart Buy card, hero change pill, expected-profit words (issues #290 #195 #518).**

Display and wording only: no buy, sell, sizing or setting is touched, and no new switch was needed.

- **#290 Smart Buy card, fewer numbers per league** (`sbLine` in `watcher/spa/results.js`). Each league now shows its status line
  and ONE progress line, `Bigger stakes, on paper: 34 of 50 settled · +$8.20 · 60% of days up` (a league with nothing settled shows
  just `0 of 50 settled`; a met bar adds `bar met, not switched on`). The old fold with CLV and "skips helping" behind it is gone:
  those two now appear only as a `Held back: ...` line when they are what holds the league back (CLV below zero: "losing to the
  closing price"; skips not helping: "its skips are not helping yet"), and never once the bar is met. "beats plain" was already
  "skips helping" and is no longer printed. The grey text on these lines uses `--sub` (`results.css`) for better contrast.
- **#195 Hero change pill stops rolling when it cannot move** (`heroLive` in `watcher/spa/live.js`, `rollNums` in `common.js`). The
  big number and its pill follow Kalshi's own value (combos at cost, singles at the bid), so they can only move with a single's
  price: with no single open the pill is plain text, not a rolling, flashing number. The "If sold now" estimate keeps its rolling
  only when some estimated combo was priced live (`offer_live`); otherwise it carries `data-still="1"` and `rollNums` skips the roll
  and flash for such numbers. The freshness stamp beside the label is unchanged.
- **#518 Delight nits on the calibrated-profit card.** Item 1 (a "recommended" chip beside a negative calibrated profit) was already
  fixed in release 507's review: `stakeCtl` says "no edge" when the shown profit is not positive; a test covers it. New here: the
  wording "on your record, before fees" is now "based on how your past bets did, before fees" (`build.js`, both places), and the
  exit-route and "held back as suspect" log lines name the combo by its legs (`legs_log_name`, built on `combo_names`) instead of
  joined tickers. Not done: item 4 (a single's break episode never closed) is #316 item 1 and belongs with the money-path work.
- **#439 (Overlap "Add anyway" loading state): already there.** `ovAdd` has shown a spinner and "Showing..." in the button, at a
  fixed width, since #369/#368; nothing added.

Tests: `t_queue_ui3.py` (log names, source checks), `test_queue_ui3.py` (phone, dark and light: pill, still estimate, Smart Buy
lines, wording), and the updated `t_tap_polish.py`, `test_analytics.py`, `test_evcal_ui.py`.



#### Registry E: the numbers card folds up (display only)

**Section:** Results › Selling › "The numbers smart sell and Smart Buy run on" and "What self-tuning changed"

Nothing about when or whether a sale, hedge or buy happens changed, and no number the app tunes changed. Only how the card looks.

- **#261 (done here):** opened, the card was about 60 rows. Each group (Taking a profit, Selling at a loss, Hedging, Selling: limits
  and checks, Smart Buy) is now its own fold, shut by default, with a one-line summary like "12 numbers · 2 learned". Both self-tuning
  cards now share one header that shows a keyboard focus ring, and the little arrow turns when you open or shut them. When the Mac
  can't read the numbers the card says "Couldn't read the numbers right now." instead of vanishing. A number that learns league by
  league carries a small "by league" tag when you pick a league chip. The three numbers that also sit in the table above
  (profit floor, risk weight, cut losses) say so inside their group.
- **#261, not done:** values do not roll when you switch league (they are written as words like "1.4x what you paid", not a plain
  number), and the three duplicate rows are noted rather than deleted, because the card is the only place that shows their starting
  point and range.
- **Already done on develop, no change here:** #214 (closed; the stale-page reload was finished in #535, checked again by #552) and
  the #246 items that landed in #535 and #552 (panel header numbers roll, toast ticks like a button, settled #c= link toast, sell sheet
  wording). Left in #246 and untouched here because they live on the server's sell path: stake rounding, "expected +$" format, the
  raw get_offer exception, and the .sacts hint taps.

#### Plain words on the Promote and cut-losses cards, calmer toast (issues #569 #570 #571 #573)

**Section:** Results page, Live page (notification links)

Display and wording only; no money logic changed.

- **Promote card (#569, #573):** "Ready: say go" is now "Ready to turn on", and the card says how: tell Claude "go" (there is
  deliberately no button; nothing turns on by itself). "Cleared the strict bar" and "Streak 1 of 3" became "passed 3 checks in a
  row, each on games it had not seen before" and "passed 1 of 3 checks on new games so far". The push reads
  "<name> passed its paper test 3 times in a row. Tell Claude "go" to turn it on." (still no urgent words, so it goes in the
  quiet digest). The status chip now always sits under its title, left-aligned, on every row (`results.css` `.prtop`).
- **Cut-losses card (#570):** the long explanation that was repeated per league is said once above the table (`results.js`,
  "Smart sell, tuned by league"), including why NBA / NFL / MLB differ: a league starts on the cautious 12.5% cut, then its own
  number replaces it, and it can learn "never". Each row's Cut losses cell now carries one short reason ("starting value, too few
  results yet", "its own result", "cutting did not help here"); a league's own late-game guards are shown only when it learned them.
- **Toast (#571):** `openClosed`/`closedFill` now return whether the closed bet's page loaded, and `comboFromHash` shows "That bet
  is no longer live" only then, never over "We can't find that bet" or "Couldn't load that bet".

Tests: `t_promote.py` (ready wording and the push text), `test_queue_hygiene_ui.py` (toast only after the page loads, none over
"can't find that bet"), `test_analytics.py` (the once-only cut-losses explanation).

#### Follow-ups D

- Results > Smart sell, tuned by league: the "Cut losses" column used to say "never" for a league with no loss cut of its own, even though combos there are on the 12.5% starting cut (#556). It now says "Default 12.5%" (late, confirmed; combos only). Still "never" when the switch is off or the league's own tuning chose no cut. Display only; no bet, sell or setting changes. It does not know about self-tuning's brake (which can hold the default off for a league).
- t_orderbook "caps at the whole contracts on sale": passes on current develop (and in two full runs here). It only reads the source for the whole-contract cap and the "under one contract" message, both present in the Buy-idea code. The earlier failure was not reproducible, so neither test nor code changed (no money-path change).

#### Money batch J: follow-ups checked (#525, #451, #309, #316)

**Section:** Results › What's working (self-tuning registry label only)

Each issue was read against develop first.

- **#525** closed already (PR #548 merged). Nothing to do.
- **#451** already fixed on develop (PR #550: an unclear order hides a Buy idea only while it may be live, and the check
  fails closed when the singles read fails). Nothing to do.
- **#316 items 1-2** already in develop (see the issue comment and PR #546). Items 3-5 change sell behaviour, left for a
  money-path pass.
- **#309, first bullet** fixed here: the registry marked the live exit knobs `borrow: "none"` while `knob_live_value`
  does borrow them from the sport / everyone, never looser than the start. They are now `chain-stricter`, which is what
  the code does. A label only: no number, gate or order changes. Test: `t_knobborrow_309.py` (fails on base).
- **#309, other bullets** left open on purpose: `_knob_items` kick time, `sb_resolve` duplicates and `sb_paper_build`
  chunking change what the stepper judges or how reads are done, not caution. The `ideas.js` null check is already fine
  (`pct(null)` shows a dash). The lowest-value `auto_sell_now` test is a test-only addition, not done here.

#### Scoreboard follow-ups: Live idea buys tagged apart, stricter "more than luck" bar (issue #187)

Labels and words only. Nothing here changes what is bought or sold, sizing, Pause, or any setting.

- **Live idea buys tagged apart:** buying a Live buy idea's single game now tags it, so "Where it came from" lists
  "Live buy ideas" on its own line and the old "Build & Live ideas" line is now "Build and other app buys". Bets bought
  before this change stay under the old line (no history is rewritten). One tag write before the order; the order,
  its caps and checks are untouched.
- **Fairer "more than luck" sentence:** each breakdown's sentence tests several groups at once (about 10 leagues), so
  one will look special by luck now and then. The bar for "keep it" / "worse than luck explains" now rises with the
  number of groups (2.5 standard errors for a couple of groups, about 2.8 for ten). Combos have heavy tails (a few
  big wins), so a combos row also needs 30 settled bets before it gets a verdict (other groups still 20).

Checked and already done or taken: #431 (open PR #465), #494 (open PR #502), #483 (open PR #487), #453 #112 #140
(merged #598), #112 hero-estimate stale price (already counted as not fresh). Left out as large or needing Pete's
call on design: #63 #64 #69 #72 #78 #148, #512 (new recorder), and the rest of #187 (weekly push, settings links,
timing for non-panel bets, feeding `smart_tune` is a selling change).

Tests: `t_nomoney_g.py`.

#### nits-144: display and wording nits from the 143 reviews

Wording and layout only; nothing here touches buying, selling or sizing.

- Settings "More" button (`.smore`) is at least 44px tall.
- Full-auto "can't read positions" blocker no longer shows a Python exception name.
- Hedge card "Sell at" with no beatable offer reads "Not until it pays more".
- Full-auto losing-streak line reads "N lost (pauses after M in a row)".
- Results cut-losses cell uses "Up to X%" for both its own and the starting value.
- `knobCard`: the "Couldn't read the numbers" line shows for `null` as well as `{}`, is a live region, and has a Try again button (reloads Results).
- Flip verdict note leads with the expected-dollars sentence (order only).
- Buy straight / Live idea cap message says to raise the cap to the next $10 step (the slider's step), like the combo Buy message (#112, release 145).
- Rolling numbers (prices, chances) animate at most 24 at a time; on a long list the rest just show the new value (#140, release 145).

Tests: `test_singlesell_ui.py` (new wording), `test_knobs_ui.py` (null, Try again, aria-live).
