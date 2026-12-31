# Brief for Claude: the Kalshi combo planner

You are picking up a long-running project with Pete. This file holds the decisions, rules and context from the
earlier sessions (up to version 2026.11.26.142). Read this whole file before changing anything, then the topic doc(s) under `docs/claude/` for the area you touch (index at the bottom; the product sections moved there verbatim). When something here
conflicts with what Pete tells you now, Pete wins: update this file in the same change so it stays true.

**Two machines (Pete, 2026-11-23).** The dev Mac (`~/dev/nfl-combo-planner`) is the development machine: it owns ALL
building, testing, subagents, merging and releasing, and keeps this file and `ROADMAP.md` current (setup:
`docs/DEV_MACHINE.md`; how Pete likes to work: `docs/WORKING_WITH_PETE.md`). Pete's MacBook Air is **production
only**: it trades real money, runs the watcher and the web app, and auto-updates from `main`; nothing is built,
tested or merged there. The dev Mac never gets Pete's Kalshi key, `~/combowatch`, a copy of the history database or any
`combo_*.json` file, never runs the watcher and never places orders.

## Goals and strategy

Two goals, in order: **profit is #1, fun is #2.** Smart Buy and Smart Sell are **one strategy** (issue #137): every
buy needs an edge at a fair price *and* a likely route to profit (a good chance to cash out through the shared exit
policy, or a hold with an acceptable win chance). Rank and size in expected dollars, and fail closed when data
can't be read. Pete's rule (2026-11-20): whenever you build anything, it gets a review for profit and delight.

## What this is

A betting planner for Kalshi (prediction markets): it finds sports bets priced better than their real chance,
builds combos (Kalshi "multivariate" parlays), buys on Pete's approval, and sells smartly during games.
Real money is involved. Pete uses it daily.

- `nfl_combo_planner.py` — the engine (one big file). It runs in three places:
  - **Pythonista on Pete's iPhone** (the original app; still works as a backup, talks to the Mac when it can).
  - **The Mac watcher** loads it as `E` (main loop: live combos, auto cash-out, smart sell) and as `H`
    (`odds.engine()`, the "shadow": quotes combos to learn, builds the daily panel, buys panel bets, the lab).
  - **The Combo Hub web app** (`--webapp`, 127.0.0.1:8766) loads it as `A`. The hub on :8765 proxies to it with a
    session cookie plus the `X-CW` token. Pete opens Combo Hub on his phone over Tailscale (and the
    `https://<mac>.<tailnet>.ts.net` secure address for Face ID passkeys and push notifications).
    The SPA is the only UI there: the old "Classic screens" (the phone UI drawn in the browser through a bridge) and the
    header "⋯" menu are gone. Settings is a tab, "Reload the page" is a button in Settings › The Mac, and pull-to-refresh
    reloads data. The web-app copy of the engine keeps no-op stand-ins for Pythonista's modules so it still imports as
    "on the phone"; the real Pythonista app is untouched.
- `watcher/combo_watcher.py` — the Mac watcher, the hub and the web app's server.
- `watcher/spa/` — the whole web UI as plain files, one per screen (GitHub #124), so parallel PRs on different
  screens don't conflict: `index.html` (the shell), the css files (`app.css` is the base; `game.css`, `settings.css`, `responsive.css`, `motion.css`, `games.css`, `chrome.css`, `build.css`, `results.css`, `ideas.css`, `stake.css`, `bestbets.css`, `refusals.css`, `scoreboard.css` follow it in this order, each one a contiguous slice of the old single file; put a new rule in the file of the screen it styles, or add a new css file to the end of the `css` list in `MANIFEST.json`), the scripts in load order (`common.js` core/net/
  toasts/sheets/press feedback/tabs/number rolls/freshness/load, `live.js`, `build.js` (panel, slip, quotes, Buy),
  `haptics.js` (incl. the see-through switch, method N), `results.js`, `access.js` (Face ID, web push, secure
  address rows), `build_cards.js` (killer deals, singles), `buy_straight.js`, `build_sections.js` (standing orders,
  days, folds, lines), `charts.js`, `combo.js` (combo detail), `games.js`, `game.js` (game page, clock, field strip,
  scoreboard), `game_tabs.js` (tabs, play-by-play, box score, stats, injuries, last 5, leaders, win chart, scrubs),
  `moments.js` (Sold sheet, wins, big hit, recap, live link), `settings.js`, `boot.js` (start-up and refresh
  loop)), `login.html`, and `MANIFEST.json` (the list and order). `spa_assemble` joins them at import into the same
  `SPA` and `LOGIN_HTML` strings as before (`@@SPA_CSS@@`/`@@SPA_JS@@` lines in the shell). **Edit the screen's own
  file; a new file must be added to `MANIFEST.json`** (keep its shape: the running updater reads the next one's).
  Files keep exact bytes (`login.html` has no final newline). The split was a pure move: `tools/verify_spa_split.py`.
- **Theme (light / dark / auto, Settings > Appearance).** A script in `index.html`'s head (before the first stylesheet, so no flash) resolves the saved choice (`localStorage cw_theme`, per phone, never sent to the Mac) or the phone's setting into `<html data-theme="light|dark">` (always present). Dark is the default token set in `app.css`. Every light-only rule needs two arms: `@media (prefers-color-scheme:light){:where(:root:not([data-theme=dark])) SEL{...}}` and a twin `:where(:root[data-theme=light]) SEL{...}` (tokens: `:root:where(...)`). Keep the `:where()` so specificity does not change (a bare `:root[data-theme=light] .x` out-ranks `.x:checked` and breaks light mode). `st_theme_ux.py` fails when a media block has no twin.
- `watcher/install_mac.sh`, `setup_wizard.py`, `wizard_window.js`, `install_pi.sh` — installers. Both shell installers
  read the files at GitHub's newest commit and then run `combo_watcher.py --install-spa` (non-fatal).
- **Updates and the web app's files:** `update_if_newer` reads everything at one exact commit (`repo_sha`; none = wait),
  downloads every file in the new `MANIFEST.json`, checks each against GitHub's own blob hash (contents API at that
  commit), assembles it and `node --check`s it when node exists, in a temp folder, and only then swaps in spa, engine,
  watcher (spa put back if the rest fails). Anything missing/changed = nothing replaced, the old version keeps running.
  Phone-approved updates (automatic updates off, e.g. the Pi) also need the phone's `spa` digest in its approval
  (engine `spa_approval_digest` = watcher `spa_digest`: sha256 of the assembled SPA, a zero byte, the login page);
  without it they wait, and the self-repair below needs it too (the phone reads the files at the newest commit). With
  automatic updates on, the digest is never required. Fetch + swap run under `spa_locked()` (thread lock + a
  `.spa.lock` file, so the installer's `--install-spa` and the watcher never collide); temp folders are only cleared
  after an hour. An installed spa folder is stamped (`spa/.version`); a folder for another version is still served but
  marks `SPA_STALE`, so `main()` fetches this version's. node only blocks when it is 18+ and says a script doesn't parse.
  Both Python files are written to `.new` before anything is swapped; the running engine is kept as `engine.py.prev`
  until both are in place, so a failed watcher swap puts the engine (and the spa folder) back. `repo_sha` asks the
  commits API, then git's own ref list (`.git/info/refs`, not rate-limited), so an API limit can't hold an update
  back. The phone's `spa_approval_digest` reads only at an exact commit (none = no digest, never stale `main`), all
  files at once with a 40 s deadline; `refresh_pi_approval` skips it when the saved approval is already complete.
  `spa_repair` refuses to run from a git checkout; the updater's working files are git-ignored.
  A watcher whose spa folder is missing or broken still imports (holding page `SPA_FALLBACK`, loud log `WEB APP FILES
  MISSING OR BROKEN`), keeps trading, and `main()` starts `spa_repair_loop`: it fetches the files only when GitHub's
  newest watcher is byte-identical to itself, then restarts. This is also how the first update from 2026.11.21.126
  (whose updater only knows the two Python files) gets its spa folder. Until it has, the watcher serves the real
  app from **`SPA_LEGACY_Z`** (end of `combo_watcher.py`: zlib+base64 of the SPA and login page as they were when
  they moved out, develop 395a7f4; the holding page only if that copy can't be read), so the first start is never
  blank, even with GitHub down. **Remove `SPA_LEGACY_Z` and `spa_legacy` only once every device (Mac and Pi) reports 2026.11.21.127 or later**
  (a device that skips 127 still arrives from 126 with the old updater), with
  `t_spa_transition` (it runs the verbatim 126 updater, `tests/suite/fixtures/updater_126.py.txt`, against a fake
  GitHub through first start, GitHub down, repair, restart; and the Pi's approved path). Rollback: revert the split
  merge; the reverted watcher has the strings inline again and ignores any spa folder.
  The Raspberry Pi is an **alerts-only backup; it never trades**.
- `version.txt` — what the MacBook Air (production) updates to.
- History lives in SQLite `~/combowatch/combo_history.db` (WAL; many processes; use `store_x`/`store_rows`,
  and `panel_tx` for read-modify-write of panel rows). Settings and state are JSON files next to the engine
  (`combo_*.json`, `held_events.json`). **None of these are ever committed.**

## Hard rules (never break these)

1. **The repo is public.** Never commit keys, key IDs, ntfy topics, emails, settings, history or session files.
   `.gitignore` covers `*.db*`, `*.pem`, `*.key`, `combo_*.json`, `combowatch*.json`, `hub_sessions.json`,
   `watcher_conf.json`, `held_events.json`. Before every commit, grep the staged diff for secrets. The cloud
   session used a local `.git/hooks/pre-commit` that refuses known secret strings; set one up on this machine too.
   Ask Pete for the strings it should block, and **never write them into any tracked file** (including this one).
2. **No new automatic money movement** without Pete explicitly opting in. Existing opt-ins: auto cash-out (with
   smart sell, take profit, lock-in, learned loss-cutting), auto-hedge (≤ `hedge_cap` a hedge, default $100), killer
   deals, standing orders, approving the daily panel, and "Add to today's panel". Everything else buys or sells only on
   his tap. The Pause switch must always be respected. The Pi never trades.
   **Pete-approved exceptions to "loss guards never tune" (release 507 review):** two loss guards may loosen on a league's
   own record, each behind a data gate and `learned_guards`: `sl_feed_age` (how old a score may be: 150 s to at most 300 s,
   needs 20+ episodes) and learned `break_ok` (a loss sale at a break, needs 40+ episodes). Nothing else about the guards
   loosens by itself. A saved 'Never sell at a loss' becomes 'Let it tune itself' on upgrade (Pete, #479). Smart sell
   more's daily limit can reach about $800 a day at the top setting (cap slider max 200 x the 4x multiplier).
   **Self-tuning limits (Pete's standing opt-in, issue #228, 2026-11-21; live in steps, see below):** the guessed numbers smart
   sell, the loss guards and auto-hedge decide with may tune themselves **per league, on evidence**. This supersedes the
   fixed $100 hedge cap: the system may raise `hedge_cap` up to a ceiling of **$150**, and may adjust auto cash-out's
   daily cap (`auto_cap`) **with no ceiling**. A change needs 10+ bets in the band it changes, a gain of ≥ 2% of stake
   and ≥ 2 standard errors, 20 new results since the last step, and must hold on the newest 30% kept back (holdout);
   borrowed values (sport, everyone) may only move the stricter way. **Brake:** 4 automatic-sale losses in a row, or
   losses over 5% of the month's automatic-sale stake, send that league back to the start numbers for 14 days. The
   manual stop-loss switch became **Let it tune itself (default) / Allow (guarded)** (the old 'Never' choice was removed, #479). **Never tuned
   (invariants):** Pause, `can_trade`/the Pi never trades, rule 8, caps failing closed, fresh score and price ages,
   in play, a real fresh quote before any sale or hedge, secrets. **Live since 2026.11.21.133 for smart sell's exit
   numbers only** (#228 PR2-PR4, Selling): self-tuning of smart sell's exit numbers (`knobs_live`, Settings › Money
   "Let smart sell tune its own numbers", on by default under this opt-in; per league, the evidence bar and the brake;
   Pause, the Pi, rule 8 and every cap unchanged) is an existing opt-in. **Brake (Pete's #284 rulings, 2026-11-22):** a
   "loss" is a sale that got less than holding was **expected** to pay at the time of the sale (not how the game
   ended), and when the brake trips a league goes back to its start numbers but **never looser than what it had
   learned** (per number, the stricter of the two). Nothing raises `hedge_cap` or `auto_cap` yet (a later #228 PR wires
   their judge); a value Pete sets himself is never lowered or clamped. **Since 2026.11.21.134** (#228 PR5-PR7) the
   loss guards and their confirmation counts tune live too, and the stop-loss switch is the 2-way choice; `break_ok` (a loss sale only, behind `learned_guards`, see Selling),
   the hedge lock-in numbers and Smart Buy's `sb_ev_min` are still watch-only (Selling).
   **LIVE since release 157 under this standing #228 opt-in (issue #720):** the Smart Sell **sale bar** (`SALEBAR_LIVE = True`:
   per league it may skip a Smart Sell exit that gets too little of what holding was expected to pay; stricter only, never
   blocks a protective exit, 20+ finished sales a league, undo and freeze) and the **`hedge_cap` raise** (`HEDGE_RAISE_LIVE = True`:
   $10 a step up to the $150 ceiling, never lowering Pete's own value, and only when `hedge_honest_rows` also shows 8+ finished
   hedges (`HEDGE_HONEST_MIN`) with a real net gain above zero against selling). Both fail closed and keep the brake.
   **Buy timing** (autopilot step 8, `TIMING_LIVE = True`, Pete's opt-in): autopilot may skip full auto's buys in a bad
   hours-before-start window once 42 days / 40 bets of its own settled bets prove it loses; skip only, can never add or
   enlarge a bet. If the timing read fails it approves nothing that pass (fails closed in practice, logged). A timing
   tightening is marked judged and is not reverted by the weekly review (a disclosed deviation: a skipped window stops
   producing bets to judge); it can earn its way back through paper results, Undo or Reset. See Release 157 under Selling.
   **Smart Buy graduation (Pete's standing opt-in, 2026-11-21; not built yet):** per league, once Smart Buy clears
   the bar (50+ settled bets, ahead in dollars, ≥ 55% of days up, CLV ≥ 0, the shadow beating plain), it may
   graduate by itself: stage 2 = its own suggestions (recommend-only); stage 3 = bigger stakes and extra auto-buys,
   always inside every existing cap, Pause, quarter Kelly and rule 8, with an automatic brake on a losing streak.
   Dropping panel approval entirely stays behind the full-auto gate (rule 6). Today's Smart Buy gate only skips.
   **Smart Buy acceleration (Pete, 2026-11-21, #137/#297, "do 1, 3, 2, 4"):** to reach that bar sooner, every priced
   market is scored on paper, a paper book (`sb_paper`, live panel-grade stakes only) feeds the "Bigger stakes" line
   (still display only), settled games are backfilled, and leagues borrow sooner; the only real effect is the dial's
   stricter-only early level (it can only skip more). See Selling › "Smart Buy, faster evidence".
3. **Each device has its own revocable Kalshi key.** The Pi never accepts keys over sync.
4. Don't touch the Vercel project "cynserus" (unrelated business). Repo write access stays with Pete.
5. Latency arbitrage is not pursued.
6. **Full auto with $300** (it picks, times, buys, sells alone) only after the paper panel clears the gate:
   50+ settled bets, ahead overall, most days up (≥ 55%), CLV ≥ 0. Pete chose 50.
   **One Pete-approved exception (D2): the friend profile.** A brand-new install that finishes the first-run friend wizard
   (`fw_finish`, web page `friend_wizard.js`) may start Full auto without the paper gate, recorded as `gate: "overridden"` and
   `friend_profile: true`. Only after the one risk tick (a strict `is True`), only on a FRESH install (Full auto never on, no real
   panel bet ever; Pete's own copy is never fresh), inside the limits the friend chose (or the small defaults: $50 bankroll, $5
   a day, $5 daily loss, slow down after 3 losses, 3 open), at the smallest size (25%) for the first 14 days, behind the kill
   switch `friend_auto_off`, and failing closed on any unreadable read. It never applies to any other profile.
7. Never price or buy a combo other than the one on Pete's screen (the quote API checks the leg tickers the page sends).
8. A buy whose outcome is unknown is marked "check" and **never retried** (no double buys).
9. **The dev Mac never gets the Kalshi key, `~/combowatch`, a copy of the history database file or any `combo_*.json` file.** It **may**
   read the production Mac's logs, and the answers to read-only SELECT questions about the collected data (`source=db`,
   rows only, never the file; query results are never dumped in bulk to disk), through the read-only, credential-scrubbed
   log-access endpoint (Pete decision, 2026-11-23, issue #377; rule wording changed 2026-11-25 in PR #524). It is off by
   default, turned on only on the production Mac itself, and can never buy, sell, pause or change anything; nothing about it
   is a money path. The details (switch, code, allowlists, limits) live in one place: `docs/LOG_ACCESS.md`; how to use it
   is under "Reading production logs from the dev Mac" below (`tools/read_prod_logs.py`).

**How these are enforced in code (money-safety hardening, issue #143; tested by `t_safety.py`):**
- *The Pi:* the watcher's `backup_safe(conf, E)` forces `auto_sell`/`auto_hedge` off and killer/maker `off` at
  start, after every settings copy (`fetch_settings`, the listener thread) and before `live_check`/`autosell_pass`;
  `COMBO_ROLE=backup` / `E.ROLE_BACKUP` make the engine's `can_trade()` False and `kalshi_send`/`_signed` refuse every
  non-GET before anything is sent (`has_kalshi_key()` is the plain "has a key" check for reads).
- *Combo accepts (buy and cash-out):* only a definite refusal **before** Kalshi took the accept (a 4xx other than 408,
  the key, Pause) is "refused". Once the accept PUT was sent (or its send timed out / 5xx'd / the Mac was lost), any
  unclear answer, a failed status poll or no confirmation within `ACCEPT_WAIT` (15 s) is **unknown**: marked in the
  order ledger (`mark_rfq_unsure`, keys `<market>|rfq-buy|o` / `<market>|rfq-sell|r`, with the leg tickers), the
  panel/killer get `None` = "check", the web app answers `check` with `COMBO_UNSURE_MSG`, `get_offer` won't re-quote
  the same legs, a cash-out stops (no second accept; `CASH_RETRIES`, or `AUTO_CASH_RETRIES` for auto cash-out, only
  after a definite refusal) and auto cash-out
  leaves that combo alone (`rfq_unsure(t, "sell")`, like `hedge_unsure`). Settings › Money lists them as order blocks.
- *Ledger and hedges across processes:* `combo_orders.json` and `combo_hedges.json` are read-modify-written under an
  `fcntl` lock (`file_lock`), with `save_json(..., strict=True)` (raises and logs "MONEY STATE NOT SAVED"); a mark
  that couldn't be written stays in that process's memory and still blocks.
- *Killer deals:* the dedupe and caps are read with `store_rows_strict` (unreadable = skip), the row goes in as
  "buying" **before** `buy()` and counts toward the caps until updated.
- *Pause:* `E.TRADING_PAUSED` (watcher: `watcher_paused`, the live `conf["paused"]`; web app: `paused_now`) is read
  by `accept_offer`, `killer_act` and `maker_pass`; the web app's combo quote/idea/Buy refuse while paused; turning
  killer/standing orders/Auto cash-out on while paused is undone if `send_synced` failed. **Exceptions by Pete's
  decision:** his own single-bet Sell tap (#245: `sellquote`/`singlesell`) and his own manual Hedge tap (#280) stay
  allowed while Pause is on, because they close risk; they keep every other guard (Pi / trading access, the
  unknown-outcome block, one order per fresh quote, IOC reduce-only at the bid, a lower bid refused, rule 8). Combo
  cash-out taps already worked while paused. Every automatic path and every buy stays stopped while paused.
- *Taps and updates:* the hub's proxy gives `/app/api/act` `PROXY_ACT_TIMEOUT` (300 s) and answers a timeout with
  JSON 504 "may or may not have gone through" (`check` only for `ORDER_ACTS`, the taps that can move money: buy, go,
  hedgego, singlebuy, pot_move); order taps write `combo_tap_busy.json` (`tap_mark`) and `update_loop` waits while it's
  fresh; once an update (or web app repair) is installed, `restart_when_quiet` writes `combo_restarting.json` (the web
  app refuses new taps while it's fresh; the restarted watcher deletes it) and waits (≤ 240 s) for two quiet checks
  before the watcher exits; the web app's `orphan_check` waits (≤ 120 s) for the tap lock before exiting. A manual
  Hedge tap refuses while `hedge_unsure` (an earlier hedge unclear, or bought but not saved).

## Kill switches: register in all six places

Every new kill switch (a `*_off` setting; default False = feature on; True, junk or unreadable settings, the Pi backup copy
or the bars spring = off or the old behaviour) is wired in **all six places**, or it silently does nothing on one copy:
1. the engine `CFG` default; 2. `SHARED_KEYS`; 3. the engine's `WATCHER_SYNCED`; 4. the engine's settings-page switch;
5. the watcher's `SYNCED` and `SET_KEYS` lists; 6. `watcher/spa/settings.js`. Add a test that checks all six (see
`t_knobs.py`, `t_xvenue.py`). Examples and wording: `docs/claude/release-notes.md` (`guard_share_off`, `profit_line_off`, `dbguard_off`).

## How Pete wants work done

- **Check thoroughly before pushing.** He was fed up with bugs reaching him. Every release goes through the full
  check list (see Testing). If a check fails, fix it and rerun everything; never push on a partial pass.
- **Code and security reviews:** run both before every PR and every release, and fix every finding and warning.
- **No rigid never/always rules.** Start from sensible defaults and let the data tune them over time,
  **per league, not just per sport** (college basketball ≠ NBA, college football ≠ NFL, each soccer league apart,
  AHL ≠ NHL). Leagues short on data borrow from their sport, then from everything.
- **A little spring, not fixed clocks (2026-12-11).** Live decisions react each second to the game in front of them, not to a fixed clock or a
  fixed wait. New live rules are graduated by pooled evidence across leagues, start with a small exploration share from day one, and ship
  ENABLED with a kill switch (`*_off`). The TRUE FLOORS never move: Pete's outer limits (loss limit, daily cap, streak, max open, Pause, the
  master switch), a fresh score, in play, a two-sided book, the net-of-fee cost floor, fail closed, undo / freeze. Small early mistakes inside
  those floors are acceptable. First users: the live posterior, the live-state loss cut and the quick sale retry (`docs/changes/live-spring-posterior-cut.md`).
- **Delight matters.** He wants the app to feel as good as Kalshi's own (haptics, animation, transitions) so friends
  would want to use it. For visual changes, send screenshots/a short clip before shipping when practical.
- Plain English in the app and in replies. Keep screens simple: filter out noise, surface statistically good bets.
- He uses the app on his phone and is often away from the Mac. Remote-friendly controls matter
  (e.g. Settings › The Mac › "Check for an update now").

## Git workflow (Git Flow)

- **`main` is what Pete's MacBook Air (production) and phone run.** A commit on `main` auto-updates them within ~10 minutes (they
  read the newest commit by SHA via the GitHub API, so GitHub's raw-file cache can't hold them back), and the
  app can place real Kalshi orders. Never push to `main` directly.
- **`develop` is the integration branch.** Work on a short-lived branch from `develop`: `feat/…`, `fix/…`,
  `chore/…`. Commit at logical points with clear messages, and open a PR into `develop` at logical points without
  being asked. Squash-merge once the CI check `checks` is green.
- **Every PR must pass lint (`ruff check .`) and the full `bash tests/run_checks.sh`.** CI runs both
  (`.github/workflows/ci.yml`, job `checks`); run them locally first. Fix lint findings in the code; don't
  silence them. Run code review and security review before opening the PR and fix everything they raise.
- **Four reviews on every PR: code, security, profit, delight** (`docs/REVIEW_LENSES.md`). Builder agents run all
  four on their own diff; the release agent runs all four on the whole release diff. Fix every finding or file an
  issue labelled `profit` or `fun`. The PR template (`.github/pull_request_template.md`) carries the checklist.
- **Releases:** a PR from `develop` into `main`, merged as a **merge commit** (not squashed). It must carry the
  version bump (below), and main is back-merged into develop right after. Releases are owned by the session that
  holds the "release owner" role in issue #83 (it also merges the PRs). **As of 2026-11-23 (Pete) the dev Mac
  (`~/dev/nfl-combo-planner`) holds that role.** It merges PRs; cuts releases `develop` → `main` as a merge commit
  with the version bump in the 3 places; folds `docs/changes/` into `docs/claude/release-notes.md` / `ROADMAP.md`; back-merges `main`
  into `develop`; comments on #83; and keeps `CLAUDE.md` / `ROADMAP.md` current. The MacBook Air only receives
  releases (it updates itself from `main`). **Standing go-ahead (Pete, 2026-11-19,
  repeated 2026-11-20: "Release on your own"):** that session may release whenever there is enough green in develop,
  without asking each time. **Repeated 2026-12-31 to the cloud session while the dev Mac was disconnected ("You should release on your own"):** it holds the release role until the dev Mac is back. All other gates still apply: code review and security review on the release diff, green
  checks, matching versions, screenshots to Pete for visual changes, no new automatic money movement without his opt-in.
- **Version numbers** are unchanged: `YYYY.MM.DD.N`, currently `2026.12.31.215`. Each release bumps N (N keeps
  counting up, it isn't reset) in all three places, which must match: `VERSION` in
  `nfl_combo_planner.py`, `WATCHER_VERSION` in `watcher/combo_watcher.py`, and `version.txt`. Only the release PR
  bumps it; feature PRs don't.
- **Housekeeping:** `git pull` `develop` and `main` at the start of every session and after every merge, on the dev
  Mac (the MacBook Air never builds, tests or merges, so nothing is pulled there by hand). The
  orchestrating session on the dev Mac manages branches and worktrees (Claude worktrees live in `.claude/`, git-ignored) and
  deletes stale worktrees and merged branches without asking. Keep this file current so every session knows what
  changed.
- **Reading production logs from the dev Mac** (Pete decision, 2026-11-23, #377): use
  `python3 tools/read_prod_logs.py` (address and code from the dev Mac's keychain, never a tracked file). `--source db --table X --since ...` / `--sql` reads
  collected data as query results over the same endpoint. That is the only production data the dev Mac gets: never the
  Kalshi key, `~/combowatch`, a copy of the history DB file or `combo_*.json` files (hard rule 9).
- **Fewer merge conflicts: a PR does not edit `CLAUDE.md` or `ROADMAP.md`** (they were edited by most PRs, so
  parallel PRs conflicted every time). Instead it adds **one new file `docs/changes/<issue-or-slug>.md`**: what
  shipped or changed in the product, written in the style of the product sections below, plus a `ROADMAP:` line when
  it adds or removes a roadmap item (template: `docs/changes/README.md`). **The release owner folds those files into
  `docs/claude/release-notes.md` (a new "Added in release <version>" section at the top) and `ROADMAP.md` at release and deletes them** (in the release PR). Until folded, `CLAUDE.md`, `docs/claude/` plus
  `docs/changes/` is the whole brief: read all three. Only a **rule or decision** change (hard rules, workflow, Pete's
  standing decisions) edits `CLAUDE.md` directly, and the PR description says so. The same goes for shared lists:
  a new test is one new file (`tests/suite/` header, see Testing), a new screen's styles go in its own css file
  (`watcher/spa/`, listed in `MANIFEST.json`). Run `git config rerere.enabled true` once per clone so a repeated
  conflict is only resolved once.
- **Decisions Pete made on 2026-11-18:**
  - At most **3 subagents** at once was for the MacBook Air (weaker). On the dev Mac (Pete, 2026-11-23) there is no
    fixed cap: manage by CPU, RAM and ports, and give each parallel check run its own `CHECK_PORT_BASE`.
  - **Rebuild `Combo-Watcher.zip` in the release PR** whenever `install_mac.sh`, `setup_wizard.py`,
    `wizard_window.js` or `install_pi.sh` changed.
  - **Dev and test default: no live buying.** Killer and maker modes stay on `watch`.
  - **Visual PRs** may merge into `develop`, but Pete sees screenshots or a short clip **before** the release PR
    (`develop` → `main`) is merged.
  - **Release PRs** are opened and merged by the release owner (issue #83, the dev Mac since 2026-11-23) under Pete's standing go-ahead (see Releases above), with every other release gate intact.
  - **When Pete gives feedback, open a GitHub issue** to track it.
  - **Questions for Pete go through the AskUserQuestion tool**, interview style. Keep replies short.

## Releasing

1. Feature PRs squash-merge into `develop` once CI (`checks`) is green; nobody pushes to `develop` or `main`
   directly. `develop` must be fully merged and green.
2. Bump the version in all three places (see above) on a short `chore/release-…` branch, PR into `develop`,
   squash-merge once `checks` is green. If any installer file changed (see the decisions above), rebuild
   `Combo-Watcher.zip` in the same PR. Then run `python3 tools/build_friend_zip.py` (after the version bump; it rewrites
   `watcher/install_manifest.json` and `Combo-Watcher-Friend.zip`); `--check` is the gate: CI runs it on PRs into `main`,
   and a stale manifest makes every install, repair and hub update stop with exit 4.
3. **Fold `docs/changes/*.md` (every file but `README.md`) into `docs/claude/release-notes.md` and `ROADMAP.md`**: each as
   (or inside) an "Added in release <version> (folded from docs/changes)" section at the top of release-notes.md, in the same style, following its `ROADMAP:` lines (add/remove items), then delete those files in
   the same release PR.
4. Run code review and security review on the release diff; fix every finding.
5. Run `bash tests/run_checks.sh` and `ruff check .`. All must pass. Add a test for every change (see
   `tests/README.md`).
6. Open the `develop` → `main` PR, to be merged as a **merge commit** (not squashed). For visual changes, show Pete
   screenshots or a clip first. Merge it when the gates above are met (Pete's standing go-ahead; visual changes need his screenshots first), then back-merge main into develop. The MacBook Air then updates within ~10 minutes; Pete can
   also tap "Check for an update now". An update restarts the watcher (launchd brings it back).

## Testing (the check list)

Run `ruff check .` (config in `ruff.toml`: correctness rules only, no style rules) and `bash tests/run_checks.sh`
before every push; the latter must end with `ALL CHECKS PASSED`. CI runs both on every PR. See `tests/README.md`
for the one-time Mac setup. The checks and `dev.sh` run on a **Python 3.10+** picked by `tests/python_env.sh` (`$CHECK_PYTHON`, else
the watcher's venv if it has the modules, else a git-ignored `.venv-tests/` it builds itself); never Apple's Command Line Tools 3.9,
whose system SQLite crashes on macOS 26.4 (#68). `CHECK_PORT_BASE` moves the test ports when two runs overlap. It runs in a temp folder with fake services and a fake
key, and its web apps use ports 18766+ (4 lanes in parallel, ~4 minutes), so it can't touch the real app or money.
CI runs it as parallel jobs (`CHECK_GROUPS` static/engine/sim/pages, page tests in `CHECK_SHARD=i/5` shards; the split
and each test registers itself with a `# CHECK: group=... [secs=N] [retry]` header, found by `tests/suite/checklist.py`; adding a test is adding one file, see `tests/README.md`) plus an aggregate job named `checks` (the required one). What it covers:
- **Writing tests** (`tests/README.md`): hermetic (engine tests run under `suite/netguard/`, which fails any real
  connection; `st_hermetic` checks it), wait for state not sleeps (`upwait.go_and_hold` before drawing data in), own
  port/temp files/unique ids.
- **Test hygiene (#240).** `test_gamecard_opp.py` used to bump the opponent's score, sleep 0.15 s and then look for the
  `.gc.scored` pulse, but the page clears that pulse after 1.7 s (`scoreWatch` in `watcher/spa/games.js`) and a background poll
  can repaint the card, so on a loaded Mac the read lost the race. It now renders and reads in one `evaluate`, which cannot be
  interleaved (no product code changed). Already fixed on develop: #189 (#234: hermetic engine tests, netguard), #331 (#330:
  `_clear_of_starts` pins the test clock), #298 (`run_checks.sh` counts a non-zero exit status as FAIL), #159 (`_SID` counter
  in `store_suggestion`, #220).
- **Engine tests no longer depend on the time of day (no product change).** `t_panelpipe` and `t_review` failed on CI runs
  between 1 a.m. and 4 a.m. Pacific (for example 11:54 UTC, 03:54 Pacific) and passed the rest of the day; it was not the
  calendar date rolling over. Their fixtures put kickoffs at `now + 3h` and `now + 4h` by the wall clock, and the panel's
  "today" deliberately ends at 4 a.m. Pacific (`_local_day_end`; the panel day itself starts at 4 a.m., `_panel_day`). In
  that window the fixture games fell after the cut, were treated as tomorrow's, the panel came out empty and the tests
  failed. Verdict: **test bug, not a product bug**; the 4 a.m. Pacific boundary is intended and unchanged, and no trading
  behavior, sizing or money path was touched. `t_panelpipe` and `t_review` now pin the clock (`time.time` and
  `E.dt.datetime.now`) to noon Pacific on 2026-11-24 (time still moves forward, only the start point is fixed). New
  `t_clockday` pins the clock at the boundary: `_local_day_end` and `_panel_day` at 03:59 and 04:00 Pacific, and
  `build_panel` at 02:00 and noon (a 03:30 game is today's, a 04:30 game is not, games 3h and 4h ahead at noon both are).
  When writing a test with kickoffs relative to `now`, pin the clock first (see the top of `t_review`).
- Both files compile (Python 3.10), `node --check` on every `watcher/spa/*.js` and on the assembled SPA's and
  `LOGIN_HTML`'s scripts, the spa files/manifest (`t_spa_files`) and the update path (`t_spa_update`),
  pyflakes for undefined names, secret grep.
- Engine tests (each prints PASS/FAIL lines): review fixes, lines (spread game matching), restart, extras,
  own-bets, started-games, games under way priced live (`t_live_panel`), smart sell for singles, combo lab, self-tuning, AHL, AHL live scores, Kalshi live data
  (`t_kalshi_live`; page test `test_klive`), robustness of the display code and tap lock (`t_robust`), per-league learning, the secure address and web
  push (`t_https_push`: fake Tailscale CLI, push dedupe), notification tap targets (`t_push_target`: GitHub #79, a tap opens
  `/`, never `/app`; the service worker maps old `/app` payloads to `/`; the hub redirects a browser navigation to `/app` and
  `/app/` to `/` and answers any other navigation that finds nothing or has no session with a small HTML page, never an empty
  file; API routes unchanged) and the login page's Face ID tap fallback (`test_login_faceid`).
- **Tests never touch the real Tailscale or ntfy (issue #54).** `run_checks.sh`, macsmoke, `dev.sh` and `dev_webapp.py` set
  `COMBO_NO_TAILSCALE=1`; `tailscale_run` refuses every Tailscale command (serve, funnel, cert, status) unless the config
  folder is a real install home (`~/combowatch`, the Pi's `/var/lib/combowatch`), and `tailscale_https`/`https_loop` do
  nothing (state `off-in-tests`). Only `t_https_push` runs a fake script from a temp folder (`TS_FAKE_OK`). `t_tailscale_safe`
  uses a shim `tailscale` that records calls. `COMBOWATCH_NTFY` points at `ntfy.invalid` in the checks. New harnesses that boot
  the watcher must set the flag too.
- A simulated Mac run (fake Kalshi; the log must be clean) and a simulated update install (copies the watcher and its
  spa folder to a temp home, fake GitHub file list; the new web app files must be swapped in; never touches the repo).
- **CI hardening and flake fixes (release 158; no product change).** The step "Install the browsers' system libraries" (`.github/workflows/ci.yml`, job `pages`) caps each attempt at 3 minutes, kills a hung apt and tries up to 3 times (apt has its own download timeout and retries); the step has an 11-minute cap under the job's 15 (#790). `test_pbptabs` no longer sleeps past the game page's own 2-second poll: the helper `repaint_until` re-triggers the repaint and waits until the page shows what the new answer makes true (#798).
- **CI browser install split from apt (release 159; no product change, #820, #824f).** In `.github/workflows/ci.yml` (job `pages`) the browser download no longer uses `--with-deps`: on a cache miss `playwright install chromium webkit` runs 3 tries of 150 s each. The system-libraries step first launches chromium and webkit and makes no apt call at all if both start. Retries no longer `pkill` apt or delete dpkg lock files: after a failed attempt the step waits up to 60 s for apt/dpkg to finish, runs `dpkg --configure -a` only when none is running (own 120 s cap), and apt waits for a held lock itself (`Dpkg::Lock::Timeout`). If all 3 attempts fail it warns and lets the page tests run, so a missing library shows as a clear launch failure. Caps unchanged: attempt 3 min, step 11 min, job 15 min.
- Playwright page tests at phone (390×844) and desktop sizes for every screen: no JS errors, no sideways scroll on a
  phone, and the specific behaviour (taps, filters, toggles, numbers). Beware timing: numbers animate (~0.65 s),
  view transitions render on the next frame, and the page auto-refreshes; wait for state rather than fixed sleeps.

## Topic docs (the product, by area; moved verbatim out of this file)

The decisions and current behaviour of every product area live under `docs/claude/`. Search them (`grep -rn <term> docs/claude/`) rather than reading whole files; each is a self-contained slice of the old product section.

- [`docs/claude/fair-prices-and-data.md`](docs/claude/fair-prices-and-data.md): Fair prices, calibration, the history database, price sources, research tools and early shadow/paper studies.
- [`docs/claude/daily-panel-and-pots.md`](docs/claude/daily-panel-and-pots.md): Kalshi cash pots and moving money between them; the Build page daily panel.
- [`docs/claude/full-auto-and-autopilot.md`](docs/claude/full-auto-and-autopilot.md): The Full auto master switch, its hardening, paper lessons, the autopilot self-improvement registry, loss room and buy-timing.
- [`docs/claude/release-notes-150-157.md`](docs/claude/release-notes-150-157.md): Per-release notes for releases 150 to 157: button feedback, faster refresh, motion packages, polish rounds, account read fixes.
- [`docs/claude/hedge-and-measurement.md`](docs/claude/hedge-and-measurement.md): Historical priors research, hedge outcome measurement, parity-lock report, rank shadow, refused-offer measurement.
- [`docs/claude/chooser-hold-veto-and-graduated-knobs.md`](docs/claude/chooser-hold-veto-and-graduated-knobs.md): Full-slate combo and its exit policy, hold-veto stages, graduated chooser and knobs, post-180 to 182 follow-ups.
- [`docs/claude/recorders.md`](docs/claude/recorders.md): Live state recorder, websocket source, data quality, live_q_stack, calibration backtest.
- [`docs/claude/in-game-trading.md`](docs/claude/in-game-trading.md): Calibration follow-ups, graduated knobs, in-game entry reports, shadow logs, live entry trading, resting take-profit sells, hedge budget, recap polish.
- [`docs/claude/weekly-slate-and-refused-offer.md`](docs/claude/weekly-slate-and-refused-offer.md): This week's slate screen, slate manage shadow and live hold-back, re-pricing drift, refused-offer tolerance, probes, release 176 follow-ups, slate feed switch.
- [`docs/claude/per-game-chooser-and-gate.md`](docs/claude/per-game-chooser-and-gate.md): Smart check card, offer probe, chooser gate hardening, DOUBLE DOWN, commodity window log, per-game sell/cut/hedge in Full auto, shadow slate allocation.
- [`docs/claude/live-sell.md`](docs/claude/live-sell.md): Smart sell on every bet, take-profit, loss cuts, hedges, the exit policy, self-tuning exit numbers.
- [`docs/claude/selling-money-guards-and-tools.md`](docs/claude/selling-money-guards-and-tools.md): Real-offer asks, momentum shadow, money-guard batches, combo trail tool, log access, fee focus, loss guard judging, money backlog.
- [`docs/claude/release-notes.md`](docs/claude/release-notes.md): Per-release "Added in release" sections folded from docs/changes, newest folds at the top of this file. Includes the shared pool (pool-sharing) client and analysis, recorders and kill switches.
- [`docs/claude/ui-live-page.md`](docs/claude/ui-live-page.md): Product notes moved out of the product section: the Live page.
- [`docs/claude/ui-build-page.md`](docs/claude/ui-build-page.md): The Build page.
- [`docs/claude/ui-results-page.md`](docs/claude/ui-results-page.md): The Results page.
- [`docs/claude/ui-look-and-feel.md`](docs/claude/ui-look-and-feel.md): Look and feel, settings polish, UI polish batches, housekeeping.
- [`docs/claude/code-map.md`](docs/claude/code-map.md): Where to look in the code.

**Where new product notes go:** a feature PR still adds one `docs/changes/<slug>.md` (see `docs/changes/README.md`); the release owner folds it into `docs/claude/release-notes.md` and `ROADMAP.md`. Only a rule or decision change edits this file.
**Code map** (where to look in the code): `docs/claude/code-map.md`.
