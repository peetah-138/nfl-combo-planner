# Brief for Claude: the Kalshi combo planner

You are picking up a long-running project with Pete. This file holds the decisions, rules and context from the
earlier sessions (up to version 2026.11.26.142). Read it all before changing anything. When something here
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

## How Pete wants work done

- **Check thoroughly before pushing.** He was fed up with bugs reaching him. Every release goes through the full
  check list (see Testing). If a check fails, fix it and rerun everything; never push on a partial pass.
- **Code and security reviews:** run both before every PR and every release, and fix every finding and warning.
- **No rigid never/always rules.** Start from sensible defaults and let the data tune them over time,
  **per league, not just per sport** (college basketball ≠ NBA, college football ≠ NFL, each soccer league apart,
  AHL ≠ NHL). Leagues short on data borrow from their sport, then from everything.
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
  with the version bump in the 3 places; folds `docs/changes/` into `CLAUDE.md` / `ROADMAP.md`; back-merges `main`
  into `develop`; comments on #83; and keeps `CLAUDE.md` / `ROADMAP.md` current. The MacBook Air only receives
  releases (it updates itself from `main`). **Standing go-ahead (Pete, 2026-11-19,
  repeated 2026-11-20: "Release on your own"):** that session may release whenever there is enough green in develop,
  without asking each time. All other gates still apply: code review and security review on the release diff, green
  checks, matching versions, screenshots to Pete for visual changes, no new automatic money movement without his opt-in.
- **Version numbers** are unchanged: `YYYY.MM.DD.N`, currently `2026.12.09.183`. Each release bumps N (N keeps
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
  `CLAUDE.md` / `ROADMAP.md` at release and deletes them** (in the release PR). Until folded, `CLAUDE.md` plus
  `docs/changes/` is the whole brief: read both. Only a **rule or decision** change (hard rules, workflow, Pete's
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
   `Combo-Watcher.zip` in the same PR.
3. **Fold `docs/changes/*.md` (every file but `README.md`) into this file and `ROADMAP.md`**: each into its
   product section in the same style, following its `ROADMAP:` lines (add/remove items), then delete those files in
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

## The product, by area (decisions and current behaviour)

### Fair prices and data
- "Fair" = sharp sportsbooks de-vigged (free sources; The Odds API free plan; no paid odds). Calibrated by Pete's own
  record per league and chance band (`calib_fair`, shrink n/(n+300)), borrowing everyone -> sport -> league (Pete,
  #37): the other sports' record (`calibration()["all"]` minus this sport's own games, so none count twice) nudges
  the books' chance by n/(n+300); the sport moves from that nudge toward its own record by its n/(n+300); a league
  inside a sport (each soccer league) moves from its sport's the same way. A level with no games gets exactly the one
  above; a sport alone in a band is exactly as before; a band nobody has played keeps the books' chance.
  Leagues marked `require_line` need a sportsbook line (Kalshi alone isn't trusted there).
- **Spreads and totals (issue #117 part A).** Today's ("old") price: ESPN's line + a normal curve (`MARGIN_SD`/
  `TOTAL_SD`) or Poisson (`line_fair`). The **margin-shape model** (`margin_pmf`/`margin_prob`) prices each strike from
  how each league's games really finish: whole-number margins/totals, a fitted width `sd = a + b·|line|`, learned
  weights (NFL 3/7/10/14, no ties in basketball/college football; hockey = Poisson + overtime goal, soccer = Poisson with
  the market's draw), anchored on the line and its de-vigged price (`espn_line_prices`: spread/total juice and
  moneylines from ESPN's scoreboard), shrunk league → sport (AHL/EuroLeague borrow hockey/basketball). Tables and the
  backtest evidence are a generated block in the engine (`LINE_TABLES`/`LINE_EVIDENCE`, ~tens of KB) built by
  `tools/build_line_tables.py` (scrape ESPN politely into a cache outside the repo, fit, leave-one-season-out backtest
  with the engine's own code, `--write`). Then `calib_line`: per league, kind and strike-distance band (`line_bucket`),
  n/(n+300) borrowing everyone → sport → league, n = games. Every spread/total market's old and new price is logged in
  `line_fairs` (one row per market per 30 min, pre-game; resolved in `resolve_closes`). **Gate** (`line_gate`, per
  league and kind): new model only where it beat the old by ≥ 0.002 log loss and ≥ 2 SE on 200+ backtest games, or on
  the Mac's own settled markets once they cover 200+ games (which also turn it off if worse). Settings › Money
  "Smarter spread/total pricing" (`line_model`, shared, on = auto) turns it off everywhere. **Only the chance changes**
  (`_line_pick_model` in `line_candidates`): selection rules, caps, sizing, start rules and approval are untouched, a
  market the old model doesn't price stays unpriced, any error falls back to the old price, and with the gate off every
  price is byte for byte the old one (`t_linemodel`). Results › What's working › Bet types shows old vs new per league.
  Shipped backtest (2023-26, held-out seasons): the gate is on for **NFL spreads, college football spreads, NHL totals
  and women's college basketball totals**; NBA, men's college basketball, NFL/college football totals and women's
  spreads improved too little to pass; soccer and NHL spreads have no old price to compare (not priced today); ESPN
  has no lines for Serie A, Bundesliga and Ligue 1 (they borrow soccer's shape). Rebuild the block after a season.
- **Spreads and totals (issue #117 part B): recommend-only selection.** Build › Spreads & totals no longer lists every
  strike: `line_recommend` (the watcher's Build runs it **off the app lock** in `lines_work`/`lines_kick`, a thread per
  sport, copy ≤ 60 s old, waits ≤ 1.5 s, last good copy otherwise; order books read side by side within
  `LINE_REC["budget"]` 3 s by `books_now`; `everything=True` is no longer used there) shows a strike only
  when (1) its edge after the fee clears the league's **learned bar** (`line_min_edge`: own once 30+ settled games,
  else its sport's (`LINE_SPORT`), else everyone's, else `LINE_MIN_EDGE`; never under `LINE_MIN_EDGE`, max 10¢; file
  `combo_line_edge.json`), (2) its kind of strike isn't **losing to the close** (`line_clv_block`: table `line_clv`,
  price at recommendation `rec` or panel buy `buy` vs Kalshi's last price before the start, read within 90 min of it
  (`line_clv_seen` in `line_candidates`); blocked at ≥ 30 games, mean ≤ −0.5¢ and ≤ −2 SE, per league/kind/band; the
  sport/everyone level may only block), (3) it **fills inside the edge** (`line_fill` walks every ask level of the book,
  `book_asks`/`_ask_ladder` filled by `book_depth`'s same call, fee rounded up per order; stake = the buy sheet's
  `_size` on the 30%-shrunk edge, capped by what fills; unreadable book = not shown), (4) Smart Buy's
  `simulate_exit` (smart sell's exit policy, `_sb_sim`) passes `smart_buy_ok` (route sell or hold, ≥ `SB_EV_MIN`), and
  (5) expected dollars at the fillable size (hold EV after fees + the policy's adjustment) ≥ `SB_EV_MIN`. Ranked by
  expected dollars; cards show route ("Likely to cash out early for a profit: 58%" / "Profit if it holds"), stake,
  contracts, expected profit, the bar. They are shown as the spread/total rows of **Best bets today** (no separate board
  since #63; `lines_priced`/`lines_nobook` still ride on the Build answer; Best bets' own empty state explains a quiet day). **Weekly** `line_edge_tune` (watcher, with `smart_tune`):
  one 0.5¢ step per league/sport/all and kind when the strikes it adds/drops cover 10+ games and move the result ≥ 2%
  of everything staked at the bar ($1 a strike, 30+ games at the bar; settled `line_fairs` rows); ties stay; never
  under the start. **Panel: only stricter** (`_line_ok` after the raw `line_edge`: learned bar, CLV block, and
  `fill_cap` < $2 = out; `_size` never over `fill_cap`; book unread = today's rule, the buy-time recheck still
  applies). The buy sheet's green Buy for a spread/total uses `max(LINE_MIN_EDGE, learned bar)`. Results › What's
  working › Bet types: "Spreads & totals: your bar and the close" (`analytics()["line_sel"]`). Nothing here buys or
  sells; Pause, caps and rule 8 untouched. Tests: `t_linesel`, `test_linesel_ui`.
- **Odds API credits (issue #175).** Every odds-service answer's `x-requests-remaining/-used/-last` headers are
  recorded (`odds_credits_note`, in `fetch_book_odds_one` and `tennis_keys`; no extra calls) in `combo_odds_credits.json`
  (newest numbers plus a small history, under `file_lock`). `odds_credits()` gives remaining, burn per day (needs 6 h of
  history since the last reset, looks back 7 days), projected run-out, and the reset date (a month after a reset we saw,
  i.e. credits jumping back up; else the 1st of next month UTC, marked an estimate). **Low** = run-out before the reset,
  or at/under the floor (max(40, 5% of the plan)), or none left. Settings › The Mac shows it ("Sportsbook odds credits":
  N of M left, pace, runs out / lasts past the reset, resets (about) <date>, a bar; `odds_info` in `mac_settings` and
  `/app/mac-info`, numbers only, never the key). **Low mode** (`odds_saving`, turns off only once comfortably back:
  1.5x the floor and lasting 2+ days past the reset): `HubOdds.worth_credits` (and the phone's `fetch_book_odds`) only
  asks for a league whose panel candidates, panel bets or held bets (`odds_interest`/`held_for_credits`, read-only) have
  a game starting within 4 h or under way; other leagues keep free lines (old sharp lines still expire at 45 min). One
  push per low state per reset cycle (`odds_low_alert`, "Odds credits"). It never buys, sells or touches Pause.
  **Low mode and buying (remove-only):** a far league then falls back to free lines (ESPN, Polymarket), so while low
  mode is on, a panel bet or Buy idea with a game-winner pick (not priced live) more than 4 h away (`CREDIT_NEAR`) or at an
  unknown time that has **no odds-service line** is left out (`low_credit_filter` in `build_panel` before Smart Buy, on
  the longer plays and in `_replacement`; `low_credit_ideas` in `live_ideas`). Which line priced a pick: `sharp_snapshot`
  tags its games `sharp`, `attach_fair` sets `sharp_line` on each side, `_cand` legs and the idea's `legs_info` carry it
  (an older idea with no record counts as free). Spreads/totals are always priced on ESPN's lines, so they're untouched.
  Same plumbing as Smart Buy's skips: the same dicts, order and stakes minus the dropped ones, listed in `sb_skipped`
  with `credits: true` (their stake stays out of the extras budget; their game may come back as an extra, on Pete's Add,
  once it is near or has a sharp line), shown as "Saving odds credits: left out N".
  Normal mode returns everything unchanged; an error keeps the bet. If `build_panel`'s stats recompute after any skip
  fails, it logs, keeps the skips (never puts a bet back) and keeps choose_panel's numbers marked `stale`. Test: `t_lowcredit`.
  Asking only for sharp bookmakers (`bookmakers=` instead of `regions=us,eu`, 1 credit instead of 2) was **not** done:
  the fair price falls back to the median of all books when neither Pinnacle nor a sharp book lists a game, and a
  bookmaker filter would change that. Tests: `t_oddscredits`, `test_oddscredits`. `test_oddscredits` works out the
  reset (1st of next month, 00:00 UTC, year rollover included) and the run-out times from the clock; `ODDS_TEST_NOW=<epoch>`
  replays another day.
- Live scores from ESPN's free scoreboard (none for EuroLeague, UFC, tennis). The AHL isn't on ESPN: its scores,
  periods and clocks come from the league's own public score feed (the JSON theahl.com's widgets read; HockeyTech,
  no login; `_fetch_feed_scores`, light polling), with the same cache and last-good-copy fallback as ESPN.
- **College football scores cover all of Division I (issue #224).** `SPORTS["ncaaf"]["score_q"]` = ESPN group 90 (FBS 80 +
  FCS 81), read only by `fetch_scores`; the free lines (`free_snapshot`) and game picking keep `q`/`espn_q` = group 80, so
  no new game is priced from ESPN because of it. Kalshi lists FCS games (Jackson St. at Alcorn St.) that group 80 never had.
  A college football game ESPN still has no record of gets Kalshi's public live data as a **display-only backup**
  (`KLIVE_BACKUP`, `_kfootball`; `klive_events` asks only when `leg_score` has nothing), same isolation rule as below.
  An open pick at 99.5%+ reads ">99%", never "100%" (`chance_pct`, SPA `pct`). Test: `t_fcs_score`.
- **Tennis, EuroLeague and UFC scores come from Kalshi's public live data (GitHub #25), display only.** No key, no
  account endpoints: `GET /milestones?related_event_ticker=<event>` maps a game to its milestone (cached 6 h, a miss
  15 min, at most 8 new lookups a refresh) and one `GET /live_data/batch?milestone_ids=...` per refresh covers every
  game under way (cached like ESPN, `SCORES_MAX_AGE`; last good copy kept; 429/5xx/unreachable pauses 15 s doubling
  to 10 min, Retry-After honoured; sent straight to Kalshi with only an Accept header, never through the hub).
  `kalshi_score` returns leg_score's shape from the pick's side (side from the event code: tennis/UFC list the first
  competitor first, team games are "Away at Home"; can't tell → nothing shown). Tennis: sets as the score, detail
  "Set 2 of 3 · 4–3 · 30–15 · serving", finals "6–2 7–6"; EuroLeague: points, "Q3 4:18" / "End Q1" / "Half" / "Final"
  (its clock ticks on the game sheet like the NBA's); UFC: no points, the note says "Round 2 of 3 · no clock" (in-fight
  fields unverified) or "Fight over · Decision · R5 · waiting on Kalshi to settle". **Isolation rule:** only
  `display_score` (the Live legs, the combo row, the game strip, the Build board, singles' display fields) reads it;
  `leg_score`, `fetch_scores`, `SCORES_BY`, `pick_state`, `started`, early results (`final_result`), singles' `state`
  and their order, smart sell and every buy/sell/panel path never do (`t_kalshi_live` checks the sources). Tick
  sampling ignores a Kalshi score so smart-sell tuning's replays are unchanged. Fixtures of the real shapes:
  `tests/suite/fixtures/kalshi_live.json`.
  **Robustness (review #37):** the display code can never stop or slow the trading loop. `kalshi_score`,
  `display_score` and `safe_run_status` never raise (a bad feed field = no score for that game, logged once per game);
  `mine_page`/`open_singles` refresh through `kalshi_live_kick` (a background thread, waiting at most `KLIVE_BUDGET`
  = 1.5 s, last good copy otherwise); `klive_prune` drops old cache entries. Web app taps (`api_act`) take the lock
  through `TapLock` (wait ≤ `ACT_WAIT` = 20 s, then "busy", nothing done; Live rebuilds stand aside while a tap
  waits); the hub's reads share one `RateLimit` (~6/s, bursts of 20). Tested by `t_robust`.
- **Kalshi's order book** (`book_depth` → `book_info`/`book_levels`, issue #70): since Nov 2026 the public
  `GET /markets/<t>/orderbook` answers `{"orderbook_fp": {"yes_dollars": [["0.52","3703.51"],...], "no_dollars": [...]}}`
  (dollar strings, lowest first); the old `{"orderbook": {"yes": [[52, 3703]...]}}` (cents) is still read. Both give
  the same dollars; an odd answer = no prices, never an error. Ask = 1 − best NO bid. Smart sell for singles reads
  the market's own `yes_bid_dollars`/`yes_ask_dollars` (`GET /markets`), not the book. Test: `t_orderbook`.
- **Kalshi V2 orders** (issue #81): Kalshi removed the legacy order writes (`POST/DELETE /portfolio/orders` = 410
  `deprecated_v1_order_endpoint`). Callers still pass the app's order fields to `kalshi_send`; the one adapter there
  (`order_intent` → `order_v2_body`, `_order_create`/`_order_cancel`, answers read by `order_answer_v2`) sends V2:
  `POST /portfolio/events/orders` with `side` on the YES book (bid = buy YES / sell NO, ask = sell YES / buy NO),
  `price` = the YES price as a 4-decimal dollar string (a NO price q goes as 1 − q; cents ÷ 100 exactly, Decimal;
  rounded so a buy never pays more and a sale never takes less), `count` = a 2-decimal contract string; cancels are
  `DELETE /portfolio/events/orders/{id}?market_ticker=…`. V2 first; legacy only on a 405 or a 404 with no error code
  (route missing), and a 410 there is final (never loops). A 4xx is a definite refusal (plain words via `kalshi_plain`, nothing placed, panel
  skips; `ORDER_WORDS` covers every code on Kalshi's Order Errors page, tested in `t_buyfunds`). **Cash pots (exchange
  shards, issue #126):** Kalshi's docs say cash is kept per shard (combos 1, crypto 2, tennis/baseball/basketball 3,
  everything else 0), `GET /portfolio/balance`'s `balance` is the total, and `insufficient_balance` means the
  market's shard is short. Kalshi's own app shows one total; Pete's real breakdown hadn't been seen when this shipped.
  `_fetch_account` keeps `balance_breakdown` (`note_pots` → `ACCT_POTS`, one copy per process) and logs
  "Kalshi balance by pot: index 0 $x, index 1 $y, total $z" when it changes; Settings › Money shows it read-only
  (`kalshi_pots`, hub op `pots`). On `insufficient_balance`, `balance_words` re-reads the balance and the market's
  `exchange_index` (public `GET /markets/{t}`), 3 s each (`POTS_WAIT`), and claims a cause only when the numbers show
  it: the total below the order's cost ("not enough money in your Kalshi account", never for a sale), or a listed
  multi-pot breakdown with this market's pot short. Otherwise: the code, the total, "Check Kalshi". The app never
  moves cash between pots. A timeout, lost connection, 408/5xx, `order_already_exists` or an unreadable answer is `OrderUnknown`:
  "check", logged in `combo_orders.json`, and that market+side gets no order for 2 h, which Pete can lift sooner with Settings › Money › "Clear order block" (confirm, logged; the unclear order itself is never resent) (killer "check"s alert and count
  toward the caps; a "check" sale counts toward `auto_cap`). The same order (market, side, size, price) within 10 s
  (a double tap) isn't sent. V2 takes reduce-only only with IOC, so standing sell orders (take-profit ladders,
  sell-early exits) are refused before sending, existing ladders are never moved (cancelled), and the panel doesn't
  draft sell-early bets (`RESTING_SELLS_OK = False`, Pete to decide). Reads (`GET /portfolio/orders`, fills, positions) are unchanged; combos use the live RFQ endpoints. Any
  Kalshi answer with a 410, a "deprecated" code or a Deprecation/Sunset header calls `DEPRECATION_HOOK` → the
  watcher's `deprecation_alert` (one push per code per day; raw code in the log). Test: `t_orders_v2`.
  **Order adapter hardening (issue #102; no automatic path loosened).** (A) `order_intent` forces `reduce_only` whenever a
  legacy body says `action: "sell"`, whatever the caller sent: sell YES becomes an ask and sell NO a bid, and without the
  flag either could open a position. A legacy sell that is not immediate-or-cancel is refused (Kalshi takes reduce-only
  only with IOC), so a forgotten flag fails closed; the in-repo sellers already set the flag. Test: `t_orders_v2.py`.
  (B) The hub's `kalshi` op used to forward any POST/PUT/DELETE under the read prefixes (`HUB_PATHS`). `hub_refusal` in
  `combo_watcher.py` now lets a write through only when it matches `HUB_WRITES`: order create and single-order cancel
  (old and new paths), RFQ create and cancel, quote accept, and combo-market creation. Anything else (batch or amend
  orders, other `/portfolio` writes) is refused and logged as `phone request refused: <reason>`. The
  transfer/allocation/subaccount block stays; reads are unchanged. Test: `t_hubwrites.py`. (C) `game_detail` checks the
  ESPN event id with `re.fullmatch(r"[0-9]+", ...)` (no trailing newline, no non-ASCII digits). Test: `t_gamedetail.py`.
- **Kalshi's refusals, shown honestly** (issue #134). A definite refusal is Kalshi's own words, in full (`body_words`,
  600 characters, tags stripped), never a guess: a 401/403 says "Kalshi refused this (403 code): <its message>" and adds
  "your API key may need write access" only when Kalshi itself says so (`perm_words`, `key_write_denied`). A refusal for
  the account or region (`is_restriction`: 400/401/403/451 with words like "residents ... not allowed", "jurisdiction",
  "region") is written to `combo_kalshi_block.json` (git-ignored; `note_refusal`, `restriction_info`) and the Mac **holds
  back** the same refused request: buys wait 30 min, then 1 h, 2 h, 4 h while it keeps refusing; automatic sales 10-30
  min (`hold_refusal`, `sell_held`). Held (automatic paths only): the shadow's buy-idea quotes, the panel (`hold: "region"`, back to
  "scheduled", never "failed" or "check"), killer deals, standing orders, the automatic hedge (`hold_refusal(..., strict=True)`),
  auto cash-out and smart sell. **Pete's own taps are never held** (`manual_tap`, set around `api_act` and the hub's build
  form: Get price, Buy, Buy straight, idea buys; his sell taps too): they go through the usual guards (Pause, caps, rule 8)
  and are the check after a hold; if Kalshi refuses one again the hold is renewed at the same level (`_restrict_note`), not
  escalated by taps. After a hold the next buy Pete already approved is the check for the panel. Kalshi taking an order clears the
  note (`restriction_clear`), a note a day old is ignored. No harmless read reveals a cleared restriction, so nothing is
  placed just to look. The page shows a calm banner under the header (`rsBan`, `#rsban`) and a sheet with the full message
  (`refusalSheet`, selectable, Copy); `restrict` rides on Live, Build, Settings and panel answers and `refusal` on a refused
  tap (`api_act`). **Rule 8 is untouched:** timeouts and 5xx are `OrderUnknown` ("check", never retried, never a region
  hold). This only reports and waits; it never changes a location, routes an order elsewhere or adds money movement.
  Tests: `t_refusals`, `test_refusals`.
- Leagues: NFL, NBA, NHL, AHL, college football, men's and women's college basketball, EuroLeague, UFC, soccer
  (EPL, La Liga, Serie A, Bundesliga, Ligue 1, MLS, Liga MX), ATP tennis, and "Mix" (cross-sport).
- AHL: Kalshi `KXAHLGAME` (event codes include a start time, e.g. `26NOV191900HERCHA`), odds `icehockey_ahl`,
  require_line, hockey shapes, live scores from the league feed (Kalshi's team codes can differ from the feed's,
  e.g. CHA/CLT, so `AHL_ALIAS` maps them; names are matched too).

- **ESPN free lines, one day per request (issue #341 A, #336).** ESPN's scoreboard now refuses a date range
  (`dates=A-B` = 400), so `free_snapshot` had silently returned no teams: no game-winner side had a `src`, `closes` stayed
  empty, singles/value/slate combos and the shadow's quotes found nothing and the panel held only spreads/totals.
  `espn_scoreboard(path, q, days, code=)` reads one day per request (4 at a time, de-duplicated by event id, never
  raises; `ESPN_DAYS` = 4 days for daily leagues, 8 for weekly; last read per league in `ESPN_FREE`; one total deadline,
  `ESPN_DEADLINE` = 15 s for all days of a path (was up to about 24 s, #351): a day not back by then counts as unread
  (`ESPN_FREE` bad), the answered days are kept and nothing raises, so fewer lines, never invented ones; test
  `t_espn_deadline.py`). `fetch_scores`
  still asks a range and falls back to today's board. With lines back, killer deals and standing orders (existing
  opt-ins, starved by the bug) could act again; #344 below makes them need an odds-service line.
- **Killer deals and standing orders need an odds-service line (issue #344, Pete 2026-11-23; stricter only).**
  `sources_agree` (unchanged) counts ESPN's moneyline and Polymarket as two sources, so free lines alone could buy.
  Now `sharp_backed(snap, pick, fair)` must also hold: the merged snapshot's `parts` for that team carry a `pinnacle` or
  `odds service` chance (`SHARP_PARTS`) within `KILLER["agree"]` (2 points) of the fair used, the team isn't in
  `sharp_stale` (`merge_books` lists teams whose sharp line gave way to a fresh free line) and its line isn't `line_stale`. Missing/junk = not backed. `killer_check` adds
  `NEED_SHARP_WHY` per leg (held back and logged as "near-killer"); `maker_pass` skips free-only candidates (no order, no
  row; logged at most every 10 min, `_CAP_LOGGED["maker_sharp"]`) and **cancels** a resting order that lost its backing
  (`maker_cancel`, the only Kalshi write added). In low-credit mode far leagues' standing orders wait. Tests:
  `t_needsharp.py`, `t_profit2.py` C.
- **Kalshi's price as fair, on paper (#341 B).** `mkt_fair_shadow` (end of `panel_collect`) logs every priced side,
  spread/total and combo candidate into `mkt_fair` (pre-game the latest row per market, ≤ every 30 min; in play one row
  per half hour; phases `pre`/`live` never pooled): Kalshi's mid, today's fair, the anchored fair `mid + w·(fair − mid)`,
  the claimed edges and `vanish`. `w` is 0 until earned: `mkt_learn` (hourly, per league/type/phase) picks the grid weight
  (0-1 in quarters) with the lowest log loss on settled markets (one side per game) and keeps it only with 200+ markets,
  ≥ 0.002 better than the mid and ≥ 2 SE (in-sample: a held-out check must come before any pick uses it). `mkt_resolve`
  fills results (5-day give-up), 60 days kept. Results › What's working: "Kalshi's price as fair" (`mktCard`,
  `mkt_fair_summary`). Picks never change; long shots read the earned `mkt_weight` (Build page).
- **In-play audit (#341; Pete: an in-play bet is judged on a real comeback route, not a pregame-style edge). Stricter
  only.** `live_exit_ok(ticker, event, fair, ask)` runs Smart Buy's exit simulator from the live state and must pass
  `smart_buy_ok` (fails closed): Buy straight and Live's single-idea quote show no green Buy for a game under way without
  it (warning `exit`). The panel's `smart_buy_gate` skips a live-priced bet without a likely profitable exit **whatever
  the switch or dial** (error = skip), re-run on the fresh price in `_buy_panel_bet` after `live_recheck` (a skip, never
  "check"). In-play Buy ideas (`_idea_in_play`) show only once the shadow found `smart_buy_ok` (`IN_PLAY_WHY`). Started
  spreads/totals are never recommended (`_line_rec_one` "started"); Build's random and value combos use only pre-game or
  live-checked picks; `get_offer` gives no green Buy for a non-panel combo with a pick under way
  (`idea_combo_live_gap`); Best bets drops them; `shadow_pass` sends no combo idea with a pick under way and
  `single_pass` skips any game under way before any idea, killer check or push (no alert quotes sharp books for a live
  game; regression in `t_inplay_exit.py`). The richer in-play comeback model (#348) is described right below.
- **Richer in-play comeback model (#348, follow-up to #341).** An in-play bet needs today's gate (`smart_buy_ok` on the
  live state) **and** the comeback model: is a comeback, or a partial one big enough to sell early at a profit, realistic?
  Stricter or equal only: it can hold a bet back, never let one through that today's gate refuses (loosening is a later,
  data-gated step).
  - **One entry point:** `inplay_exit_ok(c, sim, now, source)` = `comeback_judge` (old AND new). Used by `live_exit_ok`
    (Buy straight's and Live single ideas' green Buy), `smart_buy_gate`'s live branch (panel, whatever the switch or dial),
    `_buy_panel_bet`'s buy-time live recheck, Best bets' live candidates and the shadow pass (`smart_buy_shadow` logs the
    verdict for every in-play candidate). Live's in-play Buy ideas (`smart_buy_ideas_gate`) need the comeback verdict on the
    same quote (`cb_verdicts`, table `comeback_shadow`) besides the old one and are now gated **whatever the Smart Buy
    switch** (#352: before, the switch off let them through; a fix, stricter).
  - **Features** (`comeback_features`, `_cb_chance`), from score feeds already fetched (no new request): football: who has
    the ball, yards to go (`_cb_yards`, ESPN's ball spot), down and distance, as the drive's expected points added to the
    lead of the team with the ball; basketball: pace (points so far vs `CB_PACE`, time left scaled 0.75-1.35x) and an
    opponent's run of `CB_RUN` points in the last 8 minutes (stricter only); hockey: shots on goal; soccer: an expected-goals
    stand-in (0.30 per shot on target, 0.05 per other shot) and possession, as a shot-share nudge on the prior (at most +-0.4
    probit, full weight at `CB_SHOTS_FULL`); every sport: the closing line as the prior, then the live model and the league's
    live calibration (`calib_fair(..., table="live_fairs")`). The ESPN scoreboard parse keeps hockey/soccer team stats on the
    score dict (`stats`/`ostats`, `_cb_team_stats`). **Fail closed:** a stale or missing score, no closing line, football with
    no ball position, NHL/soccer with no shots, a spread/total, an excluded sport, a simulator that can't model it, or any
    error = not ok (no green Buy, no idea, no push). Not in the feeds, so not used: power plays, real xG, the AHL's shots
    (AHL needs only score and time).
  - **The league's own recoveries** (`comeback_table`, `_cb_entries`, `comeback_rate`): from `price_path` rows recorded **in
    play only**, per ticker: from each lead (in scoring units, `CB_UNIT`, clipped to +-3) and quarter of the game left, did
    the bid later reach a sale at +10% (`SB_GAIN`) after both fees before the end? One vote per game per bucket; a path that
    stops before the end is censored; one market per game; the newest 120k rows. Shrinkage n/(n+20) everyone -> sport ->
    league toward the model's cash-out chance; borrowed levels may only lower it, only the league's own rows raise it. Used
    once a bucket has 15+ rows (`CB["min_n"]`), else the model decides. Rebuilt hourly per process in a background thread
    (30 days); no gate waits for it. The recorder stores the share of the game left (`price_path.frac`; old rows are read
    from the score's clock text).
  - **Verdict:** `simulate_exit` on the feature-adjusted chance, the cash-out chance replaced by the empirical one when used
    (the sale's share of expected dollars scaled down with it, never up); sell route at 50%, hold route as today, expected
    dollars at least `SB_EV_MIN`.
  - **The other side (Pete, 2026-11-23), paper only:** whenever one side of a two-way game is judged in play, its opponent
    is scored with the same model and the full gate (old AND new, positive expected dollars after fees, fresh score, gap at
    most 6c) and logged as source `other`. Nothing is ever shown, pushed or bought from it. **Which side, game by game
    (Pete: "a judgement call")**: both sides are put on one scale (`_cb_side_score`: expected dollars on $5 after fees times
    the league's learned weight `cb_weight`, realised over predicted dollars shrunk n/(n+30) toward 1, bounds 0-1.5, less
    half the spread per contract); `cb_pick_side` picks the better side only if it clears the full gate and scores above zero
    (logged as `pick`, `pick_t`, `pick_why`, `score`). Scored only off the tap paths (never on a quote or a buy).
  - **Measured:** `comeback_shadow` (one row per bet and source per 10 min, kept 45 days). `comeback_resolve` (in
    `smart_buy_learn`) scores each single on the recorded prices (recovered or not; dollars on $5 selling at the first
    profitable chance else held). Results > What's working > **In-play comebacks** (`comeback_summary`,
    `analytics()["comeback"]`, `cbCard` in `results.js`): per league, checked, predicted (old -> new) vs actual, what the new
    model held back and how those did, the paper side picks and the other side's paper record. Live's skip line says "Games
    under way: left out" when only in-play ideas were left out. Never touches selling, sizing, caps, Pause or rule 8.
    Tests: `t_comeback.py` (leakage, borrowed-only-stricter shrinkage, fail closed, a 300-state property test that the
    verdict is never looser than today's, features, logging/throttling, paper side, resolve and summary, the ideas gate with
    the switch off, every path uses it, no request); `t_inplay_exit.py`, `t_live_panel.py`, `t_orderbook.py` stub the layer.
- **Killer combos respect the quote check's verdict (#398; stricter only).** `shadow_pass` used to take a killer combo on
  `pct >= KILLER["combo_pct"]` alone, so a quote `get_offer` held back as `why="suspect"` (over `COMBO_SUSPECT` = 1.30 of
  fair, a wrong chance far more often than a gift) or under its bar still reached `killer_check` and `killer_act`. Now
  `ok=False` from `get_offer` is final for the killer combo path, in watch and on mode: the deal is skipped and logged
  ("near-killer combo held back: the quote check said suspect (140% of fair)"). An ok quote behaves as before; killer mode
  off logs nothing new. **Wider than "suspect" (Pete chose to KEEP this):** the skip is on ANY `ok=False` verdict, so it also
  covers the **inplay** and **longshot** verdicts and combos **under the green bar**, even when the quote is above the 115%
  killer line; such a quote is held back and logged with the verdict's own words. Fewer killer buys, never more; no new
  switch; no valuation, early-exit, caps, Pause or rule 8 change. Test: `t_killer_suspect.py` (suspect and under-bar quotes
  skipped with a logged reason in watch and on mode; an ok quote still reaches the killer check and act).
- **`mkt_holdout_report` (#474, read-only):** counts, from the cached `mkt_learn` result, how many groups' oldest-70% weight gained on the newest 30% and how many earned groups that holdout refuses (log loss, not dollars); in `mkt_fair_summary` as `holdout`. Test: `t_shadow_e.py`.
- **`mkt_learn` recency-stability veto (#345; stricter only, not a true holdout).** `mkt_learn` keeps a grid weight on the
  books when it beats Kalshi's mid by `MKT["gain"]` (0.002) and 2 standard errors over 200+ settled markets. It now also
  needs the same weight to beat the mid on the newest 30% of that league/bet type/phase's settled markets **by game date**
  (`kick`, else the log time; ties by id; `MKT["hold_share"]`): the log-loss gain on that slice must be above zero, otherwise
  the weight is 0 (Kalshi's mid alone). The weight is still picked on all the markets, the newest 30% included, exactly as
  before, and it never adds or raises a weight, so every learned weight is 0 or what the old rule gave. A vetoed weight moves
  `longshot_leg_fair` from the blend to Kalshi's mid, so it can change which legs fall in the 65-80% band (the one place
  behaviour can move: the paper table and the long-shot `mkt_weight` reads only see a weight that is 0 more often).
  `MKT["hold_min"]` (30) is inert at `min_n` 200 (30% of 200 = 60); it only matters if `min_n` is lowered. Each `MKT_W` entry
  also carries `hold_n`, `hold_gain` and `vetoed` (true when the in-sample bar was cleared and the holdout disagreed);
  `mkt_fair_summary` groups show `hold_gain` and `vetoed`. Picks, stakes, buys and sales are unchanged. A truly out-of-sample
  test is a follow-up issue. Not done (the issue's second sentence): whether the 24 withdrawn carry RFQs a day affect maker
  quote quality needs real quote data and cannot be answered from the dev Mac; left open on #345. Tests: `t_mkthold.py`
  (books right throughout is earned; right in old games and wrong in the newest 30% clears the old bar and is vetoed; ordered
  by game date not id; `kick=None` falls back to the log time; tied kick breaks by id; mixed kick/log-time rows;
  stricter-only across datasets; a slice under `hold_min` earns nothing, distinct from a real veto; under 200 markets is not
  "vetoed"), `t_panelpipe.py`.
- **Live data gaps: UFC round and clock from ESPN (#14, #25, #21; display only).** Already there (checked, not rebuilt): AHL
  scores, periods and clocks come from the league's own feed (`_fetch_feed_scores`, #14); tennis, EuroLeague and UFC come
  from Kalshi's public live data (`kalshi_score`, `display_score`, `KLIVE`, #25); the page's polling and Live rebuilds were
  already sped up, and the remaining wait is the feeds' own cache times (`SCORES_MAX_AGE`), kept so Kalshi and ESPN are not
  hit harder (#21: no further safe display-only change found). **Added:** Kalshi's UFC data had no in-fight round or clock
  ("Round 2 of 3 · no clock"), so `espn_mma_refresh(events)` reads ESPN's free `mma/ufc/scoreboard` (same `ESPN_SITE` base
  and hub cache as the other ESPN reads): the current board plus at most `ESPN_MMA_DAYS` (2) dated boards for fights on days
  it does not cover. It runs from `kalshi_live_kick.run()` only when a UFC market is held or shown, polls at most every
  `ESPN_MMA_LIVE` (8 s) while a fight is on and `ESPN_MMA_IDLE` (120 s) otherwise, and a failure pauses it 60 s
  (`ESPN_MMA["cool"]`). `espn_mma_parse` turns events into fights keyed by both fighters' codes; `espn_mma_score(l)` returns
  `leg_score`'s shape from the pick's side. Wording: "Round 2 of 5 · 3:12 in" (ESPN's MMA clock counts UP, so a decision
  reads 5:00), "End of Round 2", "In progress" with no round, "Fight over · R3 5:00". `kalshi_score` uses ESPN's answer only
  when Kalshi has none, or ESPN says in play and Kalshi does not say post. The wording is built from ESPN's field names plus
  a real finished sample (no fight was on air); it is unverified live. **Isolation:** `src` stays `"kalshi"`, so the UI
  treats it as a display feed; nothing here is read by `leg_score`, `fetch_scores`, `SCORES_BY`, `pick_state`, `started`,
  smart sell or any buy, sell or panel path; no new Kalshi or Odds API call; any error is caught and logged once
  (`klive_log_once("espn_ufc", ...)`). **Not added:** tennis from ESPN (its scoreboard lists tournaments, not live set/game
  state keyed to Kalshi's tickers; Kalshi's own feed already gives sets, games and points), EuroLeague (no free official feed
  with a stable open API; Kalshi's already gives points and clock), AHL via Kalshi as a fallback (the league feed is live and
  complete; a second source adds disagreement risk). Tests: `t_espn_ufc.py` with `fixtures/espn_ufc.json` (a trimmed real
  ESPN board: parse, both sides, round/clock wording, finished fights, request counts and cooldown, fallback precedence, no
  money path reads it); `t_kalshi_live`, `t_robust` unchanged.
- **News and game-context recorder (record only; beside `signal_shadow`).** Pete chose to record, with zero trading effect,
  two signal families to test later against the market. `signal_events` (engine block "signal events", hooks in
  `panel_collect`, `fetch_scores` and `price_seen_markets`) writes three append-only tables in the history file, behind the
  existing `sig_shadow` flag (ON by default). It makes no Kalshi, Odds API or ESPN request of its own: it reads the injury
  cache (`INJ`), `PRICE_SEEN`, the panel's games and the scoreboard records `fetch_scores` already fetched. A tick runs at
  most every 20 s (`SEV["tick"]`), writes in one transaction under the history lock, swallows every error, and nothing in a
  decision path reads the tables (`t_signal_events.py` F scans for it).
  - `sig_news(id, ekey unique, ts, news_ts, league, team, player, pos, kind new|change|removed, old_status, new_status,
    material, game_event, ticker, bid, ask, fair_book, fair_src, px_age)`: one row per injury change. The first read after a
    start only sets the baseline; an empty read is never treated as news.
  - `sig_news_fu(news_id, horizon, ts, delay_s, bid, ask, fair_book, fair_age)`, unique on (news_id, horizon): the same
    market at +5/+15/+60 min from the latest price already read; a sample more than one horizon late is dropped. `fair_book`
    (here and in `sig_news`) is stored only when the sharp-book price is fresh (within the recorder's fair-age limit); a
    stale one is NULL while `fair_age` is still recorded. A failed write is retried at the next tick, not lost.
  - `sig_ctx(ts, phase pre2h|start, mins_to_start, league, game_event, start_ts, ..., neutral, indoor, venue, home/away rest,
    b2b, g7, travel_mi, tz, wx_temp, wx_wind, wx_precip, wx_text, bids/asks/fair)`, unique on (game_event, phase): written
    about 2 h before the start (window 20 to 125 min) and at the start (up to 20 min late). Unknown stays NULL. Travel and
    time zones come from a small static table inside the engine (`SEV_GEO_RAW`, NFL/NBA/NHL; the Air copies only the app
    files).
  - Retention 365 days (`_sev_prune`, hourly) plus a row ceiling per table (60,000 / 200,000 / 80,000) that stops writes and
    never deletes to make room. `create ... if not exists` only, so an existing history file is never altered.
  - `tools/signal_events.py`: read-only (`mode=ro`), aggregates-only report (groups under 20 hidden): the news event study
    and the 70/30 residual test of context factors against plain sharp fair, with game-level bootstrap ranges. Not reused:
    the watch-all recorder's helpers (its PR was not checked); this block keeps its own small helpers. Docs:
    `docs/EXIT_REPLAY.md`.
  - Tests: `t_signal_events.py` (detection without duplicates, follow-ups, NULLs, retention, ceiling, migration, errors
    swallowed, no decision reads, hook counts, no network), `t_signal_events_tool.py` (synthetic history: read-only,
    aggregates only, n<20 hidden, missing tables).
- **Paper shadows: player-prop prices and slate concentration (#323 step 2, #332, #341).** Two more write-only recorders,
  same pattern as `signal_shadow`: bounded, every error swallowed, off the trading path, append-only, and **no decision reads
  them** (`t_paper_shadows.py` fails if the engine mentions the tables outside the block). Neither adds a Kalshi or Odds API
  request, neither buys, sells, sizes, ranks or gates anything.
  - **`prop_shadow`** (#323 step 2). `fetch_series` hands every market list it reads to `prop_shadow(out, series)`. It only
    acts on a plain player-prop series (regex `PROP_RE`: NFL RECYDS/REC/RSHYDS/PASSYDS, NBA PTS/REB/AST/3PT, NHL GOAL/PTS;
    protected `…PROT`, ladders and soccer never). Per market: ticker, league, stat, strike, bid, ask, mid, size at the ask
    (when Kalshi sends it), volume, the game's kickoff (`KICKOFF` of the matching `KX<LG>GAME-<game>`; unknown or past
    kickoff = skipped, so pre-game only), and `result` when a settled market comes back. Kept only with a mid of 10-90% and a
    gap of 6c or less (smart sell's rule), one row per market per 30 minutes, at most 800 rows a call. The last row before
    kickoff is the close. **No fair is recorded:** the recon found no free de-viggable price, and reading the ESPN/DraftKings
    line would be a new request. **Today nothing reads a prop series, so the table stays empty** until a later, separately
    approved poller (public `GET /markets?series_ticker=KX…`, about 15 series every 30 minutes, no key) feeds it. Settings
    key `prop_shadow` (ON for recording; false = off). Bound: 14 days and 150,000 rows (checked every 6 hours).
  - **`slate_shadow`** (#332). Called once at the end of `panel_collect` for each league. Aggregates only (no tickers or
    ids), at most one row per scope per 30 minutes: `held` (all leagues; the open bets from the account and panel caches via
    `game_exposure`, weighted by dollars at risk) and `pool` (that league's panel candidates before the choice, counted
    equally). Columns: bets, games, total weight, share on the top game and top three, Herfindahl index (`hhi`) and effective
    number of games (1/hhi), most bets on one game, share in the top league, share in the top kickoff slot (3-hour blocks,
    Pacific; pool only), share of bets that are favourites (chance 50%+; pool only), share in the top bet class
    (single/line/combo; pool only), combos with two picks in one game. Join `day` to the stored panel's predicted chance of
    finishing ahead and its result to answer "did a samey slate cause the bad day". Settings key `slate_shadow` (ON; false =
    off). Bound: 90 days and 20,000 rows.
  - **#341 (a) and (b) were already built** (`mkt_fair_shadow` / `mkt_fair` and the cost-carry test / `carry`, merged with
    #347 and follow-ups), so nothing was added for them. Still open: the held-out check before the learned market weight is
    used by any pick (ROADMAP), and scoring the carry test needs more settled days. Tests: `t_paper_shadows.py`.
- **Watch all games: price paths and signals for every market the app already fetches.** Pete's goal is that the system keeps
  learning from many games, not only its own bets, to get better at prediction and sell timing (day trading: sell above cost
  before close, or settle at 100). `broad_shadow(code, every, lc_all)` (engine, one wrapped line in `panel_collect` after
  `signal_shadow`) writes a price path and the signals for every market already in `PRICE_SEEN`, with the sharp-book /
  live-model / line-model fair and the cached score, into three append-only tables: `bp_mkt` (market, game, sport, kind,
  kickoff, final result and its source), `bp_path` (bid, ask, depth, fair and its kind, lead, points, share left, state,
  possession, down, distance; prices in thousandths, `BP_SCALE`) and `bp_day` (counts per day). It never writes `price_path`
  (live decisions read that), makes no request, places no order, swallows every error and is read by no decision
  (`t_broad_shadow.py` scans the engine and watcher for any mention of the tables outside the recorder). Setting
  `broad_shadow` (default on) turns it off.
  - **Storage controls (`BP` dict):** change-only rows, at most one a minute from 3 h before kickoff to 6 h after (heartbeat
    10 min) and one every 5 minutes (heartbeat 3 h) otherwise; a flush at most every 45 s, capped at 3,000 rows and 0.15 s,
    resuming where it stopped; retention 21 days; oldest-first row cap at 80% of a 250 MB ceiling; recording stops at the
    ceiling or under 3 GB free disk and resumes after pruning. Pruning, label copying (from `closes`, `live_fairs`,
    `line_fairs`, `mkt_fair`, plus a separate price-implied label, `rs` 9) and the size check run from `resolve_closes` in
    the history loop (`bp_maintain`), never the panel pass. The watcher log gets one counts-only line an hour (markets,
    games, rows today, table size, labelled share).
  - `tools/exit_replay.py --broad` replays the fixed exit rules on the broad dataset per sport x price bucket, net of fees
    and spread, with a game-level bootstrap and a 70/30 time split, aggregates only (groups under 20 games hidden), read-only
    (docs/EXIT_REPLAY.md). Tests: `t_broad_shadow.py` (bounded, swallows errors, no request, flag off, prune, row cap, size
    ceiling, migration of an older file, 30,000-market flush time bound, no reader, bytes a row), `t_broad_replay.py` (the
    replay on a database the engine's recorder wrote).
  - Review follow-ups: a failed lookup while pruning by age no longer risks emptying the table (the age cut is skipped, the
    row cap still holds); a kickoff learned after a market row exists is written to it (the id cache is cleared only when
    market rows were actually deleted); a resolver label (closes, live_fairs, line_fairs, mkt_fair) replaces a price-implied
    one, and label work only touches still-unlabelled markets in short 1,000-update transactions so the history lock is held
    briefly; rows are stamped with the time the price was seen, not written; the recorder never writes inside another
    transaction (it skips that flush) and always rolls back one it began; errors log the type only; the replay's unlabelled
    share is correct when implied labels are excluded, its data-quality block counts markets without a kickoff, and its
    caveats say entry is not stratified by phase and exits assume a fill at the recorded bid whatever its size. Known and
    accepted: the 45 s flush throttle means the 20 s event cadence is effectively 45 s, and the byte ceiling is a row
    estimate (rows x 60 bytes), not the file size; the row cap (80% of the ceiling, about 17 days at the busy-week estimate)
    can shorten retention.
- **Per-league learning, in shadow (#13; nothing live changes, no decision reads it).** Pete's rule is that everything learns
  per league, not just per sport. Once a day (`league_shadow_run`, called from `knob_pass` after the weekly stepper, due at
  most every 24 hours, rows kept 180 days) the app works out what each league's own numbers would be if the league learned
  for itself and borrowed only what it lacks, and records them beside today's in the history table `league_shadow` (ts,
  league, sport, metric, key, current, shadow, n_own, n_sport, n_all, shares, says).
  - **Borrowing rule** (`lgsh_blend`, deterministic and explainable): start from a neutral value, then walk all leagues ->
    the league's sport -> the league; each level moves the value so far toward its own by `n/(n+k)` of the gap (n = that
    level's results, k = `LGSH["k_cut"]` 30 quotes, `k_calib` 300 games, `k_roi` 30 bets). A level with no data changes
    nothing, so a league with no results is exactly its sport and a sport with none is everyone. `shares` says how much of
    the final number each level accounts for ("league 31%, sport 40%, all 22%, start 7%").
  - **Metrics:** `cutoff` = each league's combo cut-off by size bucket, today's `_cut_level` (a hard switch at 30 quotes)
    against the blended level (never under 85 or over 110; a borrowed all-leagues level never under the 95% start). `calib` =
    each soccer league's fair-price nudge per chance band: `calib_fair` named by sport only (what a caller passing no ticker
    gets) against `calib_fair` with the league named (its own record, its sport's behind it; already weighted n/(n+300)
    today, so the row shows only what naming the league changes). `record` = each league's settled-bet return over the last
    60 days (real combos plus paper/real panel bets, `_tune_items`; mixed-league combos left out) shrunk toward 0 through all
    -> sport -> league: what evidence sizing and the panel's sport order would read. Neither reads any league's record today,
    so `current` is empty; no multiplier or priority is invented.
  - **Report:** `league_shadow_view` (read-only, never raises) is in the Results analytics payload as `league_shadow` (latest
    run, per league: cut-offs, calibration, record, how many rows differ from today; leagues that differ first). No page card
    yet; the data is there for one.
  - **Never touches:** any cut-off, fair price, stake, size, buy, sell, Pause, the caps, rule 8, the knobs or any
    settings/learning file (`combo_cutoffs.json`, `combo_knobs.json`, `combo_smart.json`...). The run writes only
    `league_shadow`. Later steps, each its own PR behind a switch: read the blended cut-off, then the league-named
    calibration at every caller, then sizing and the sport order. Tests: `t_leagueshadow.py` (blend maths and shares;
    cut-off, calibration and record rows against hand-worked numbers and today's real `combo_cutoff`/`calib_fair`; the daily
    gate and 180-day prune; identical decisions before and after a run for `combo_cutoff`, `calib_fair`, `_size` and
    `smart_params`, no settings/learning file written, no decision table touched; an AST check that no decision function
    mentions the shadow).
- **Logging and display only: calibrated profit, exit-route log, sale estimate (#361 part 1, #397, #300, #316).** No buy,
  sell or size decision changes.
  - **#361 part 1 (display).** A combo quote carries `ev_cal` (built in `combo_ev_cal` inside `combo_offer`,
    `watcher/combo_watcher.py`): the expected profit on the chance corrected by Pete's own record (`calib_fair` per leg, over
    the books' fair chance), `stake x (pct x calibrated / shown - 1)`. The Build card and slip show it ("on your record,
    before fees") through `evShow` in `stakeCtl`; with no `ev_cal` (live quotes, longshots, a leg that cannot be corrected)
    they show the books' profit as before. The books' `ev` still decides `rec`, `small` and the "recommended" label, so a
    card can say "recommended" with a negative calibrated profit. The 130% tuning half of #361 is left to #397. Tests:
    `test_evcal_ui.py` (390x844, dark and light), `test_ownstake_ui.py`.
  - **#397 (log only).** The live green-Buy exit-route check in `get_offer` always writes its comeback_shadow line
    (`force_log=True`) and prints "combo quote exit-route check (live green Buy): passed|held back (why)". The verdict is
    unchanged; no tuning. Test: `t_combo_live_fair.py`.
  - **#300 (log only).** A combo auto-sale's log line carries `disc` (today's `kalshi_discount`) and `est` (disc x chance x
    pays x share). `knob_sale_expect` and the brake still read what they did before; not done: feeding `est` or ledger
    proceeds on retries into the brake (that changes selling). Singles already log `ask` and `chance`. Test:
    `t_logdisplay.py`.
  - **#316 items 1-2 (watch-only guards).** A single's break episode is filed under the held market, not the game-winner
    stand-in (`break_ok`/`stop_loss_leg` take `watch=`); a full `BRK_EP` drops its oldest episode instead of clearing every
    open one. Both watch-only (`BRK_LIVE` is False). Test: `t_logdisplay.py`. Skipped: items 3 (smart_tune replay counts), 4
    (stale-device `stop_loss_mode` in `sl_sync`) and 5 (97% retry floor on combo cash-outs), because each changes selling
    behaviour or settings semantics. Known gap (item 1): a single's break episode is opened but not closed or written after
    play resumes (`break_watch_held` only walks combo legs); it ages out at 400 entries.
- **No-both-sides and exposure caps, on paper (#335; measuring only, changes no buy).** Pete's call (2026-11-22): no extra
  confirm tap, a warning at most, never block; and the big losers were the app's own suggestions, not his picks.
  `nfl_combo_planner.py` has one new block ("(#335) no-both-sides and exposure caps, on PAPER only", just above
  `SPORT_SCORE_WORD`) and one call in `record_view` (the Live refresh's recorder): `exposure_paper_pass(view, now)`. It runs
  at most every 2 minutes (`EXPO["every"]`), writes each pass in one transaction (stops at the first failed write), can be
  turned off with `CFG["expo_paper"] = False`, is wrapped so it never raises, and no buy, sell, size, panel, Smart Buy, Pause
  or cap path reads it (`t_exposure.py` greps the engine to prove only `record_view` calls it, and that `get_offer`,
  `accept_offer`, `_size`, `smart_buy_ok`, `exit_policy`, `single_sell_reason` and `build_panel` never mention it).
  - **Recorded** (history file, own small tables). `expo_pass`: each pass, one row per game, league and day with a held bet
    or one the panel would still buy. Per game: how many held bets and dollars, how many panel bets and dollars it would
    still add, whether both sides are held (`both_held`) or the panel would add the other side of a held or panel bet
    (`both_would`), how many bets are stacked, and the share of the bankroll (`CFG["bankroll"]`). Written only when something
    changed (or hourly); kept 14 days, at most 20000 rows. A combo's whole cost counts on each game it touches (as
    `game_exposure` does) and in the league and day totals (the league is `mix` for a cross-league combo, which skips the
    league cap).
  - `expo_pos`: one row per held bet, the first time the Live view shows it: its games and what it backs in each, its cost,
    day (the first game's date), league, and the first paper rule that would have stopped it (`blocked`: `both_sides`,
    `game_cap`, `league_cap` or `day_cap`, else empty). A bet is judged against the bets already taken that are still held (a
    finished bet carries no risk); a blocked bet never uses up room for the next one. Once the bet is no longer held and the
    ledger closed it after we first saw it (with a cost within 10% of ours, else it is left unsettled: another bet shared the
    ticker), `net` = what it really made (`back - cost`, fees counted). `batch` = how many new bets showed up in the same
    pass; `own` = the app's own bet (1) or not (0). Kept 60 days (pruned hourly).
  - "What it backs": kind, team (or against it) and strike. Two bets on one game are the two sides when they back different
    teams, a team and against the same team (same strike for spreads), or an over and an under whose strikes cross (over 50
    with under 40; over 40 with under 50 is a middle and is not). A spread's NO beside the same team to win is not both
    sides. A draw is its own side. Known gap: a hedge bought on purpose looks like both sides (the view does not say why a
    bet was bought). The paper numbers, all in `EXPO` and to be tuned from this record: a game 10% of the bankroll, a
    league's day 30%, a whole day 40%. They are guesses, not rules.
  - **Shown** (nowhere else, no screen, no push): one plain-English line in the log when it changes, at most every 10
    minutes, e.g. "exposure (paper only, nothing is blocked): holding both sides of DALNYG; 2 games with 2+ bets stacked;
    biggest game DALNYG $23 (18% of the bankroll); today $41 (33%). The rules would have stopped 7 of 52 bets, and those made
    -$31 net after settling." `exposure_paper_summary()` gives the same as numbers: bets seen, blocked, and per rule, with
    the net of the blocked bets once settled; also split by rule and by origin (app / not own). A group of fewer than
    `EXPO["min_n"]` (5) bets shows no count and no dollars; dollars wait for `EXPO["dollar_n"]` (20) settled bets, then the
    line gives the settled count, the money staked, the return on it and the same return for all bets as a baseline, and says
    "a small sample" under 50 settled.
  - **Limits:** the first look (an empty table) records the bets already open as `seed` rows: they count toward later bets'
    room but are never judged or counted, because their order is unknown. Bets first seen in the same pass cannot be put in
    order (judged by id), so they are marked as one batch and reported by count only, never in the dollars. The record sees
    only what the Live view shows (open combos and open single bets, including ones Pete bought by hand): it cannot say which
    came from the panel, a standing order or Build. A game's cost is the whole combo cost on each of its games, a
    conservative read. It is a measurement to decide from, not a back-test of a rule.
  - **Design for a later opt-in (not built):** if the numbers say the rules would have saved money, add a setting (off by
    default, Pete's explicit opt-in, as for every new automatic money step) read by ONE function, e.g.
    `expo_check(positions_after_this_buy)`, called from each buy path (panel buy, `get_offer`/`accept_offer`, standing
    orders, killer deals, hedges) before the order and failing toward a plain warning first (warn, never block, no extra
    tap), then, only if he asks, a refusal with a logged reason. It would reuse `_expo_judge` on the live account's open bets
    (not this table), respect Pause and rule 8, and log old versus new here so the effect is measured. Both-sides on purpose
    (the covering idea in #74) would need its own exception and is a separate design. Tests: `t_exposure.py` (stances and
    both-sides, each cap, a blocked bet not using up room, the first look not judged, the panel's would-add, settlement from
    the ledger, small groups hidden, bounded tables, errors swallowed, no decision path reads it).
- **Signal-shadow tables created once (#433).** `_sig_tables()` runs its six `create ... if not exists` statements once per open history
  database (`SIG["ddl"]`), not on every panel pass under the shared history lock; a failed statement is retried next pass. Test: `t_signal_shadow.py` F.
- **`mkt_hold` switch and veto log (#497).** Settings > Money "Check the books' weight on the newest games", ON by default (in DEFAULTS,
  `SHARED_KEYS`, `WATCHER_SYNCED`, the watcher's `SYNCED` and `SET_KEYS`, `settings.js`; `t_newkeys.py` checks all six). Off = the in-sample bar
  alone; it never adds a weight the old rule would not give. `mkt_learn` prints one line (once per group and result) when it holds a weight back
  (group, in-sample weight, why). Test: `t_mkthold.py` section 7.

**Release 142: #478 League shadow housekeeping (paper only; Refs #478, #433, #316, #519).**

Records and shows only. No buy, sale, size or setting changes; nothing a decision reads is touched.

- `lgsh_rows(now)` now passes `now` to `_tune_items`, so the 60-day window counts back from it (was the real clock).
  (`calibration()` keeps its own hourly cache; its clock is not the shadow's and it is not date-windowed.)
- `_lgsh_n(entry)`: a cut-off entry with no quotes (n=0) but a recorded move (`why`, the borrowed level) weighs as one
  quote in the shadow blend, matching `_cut_own`. The n shown on the row stays the raw count. `_cut_own` itself, and so
  every real cut-off, is unchanged.
- `_tune_items(days, now=None, dedupe=False)`: with `dedupe=True` (the league shadow only) a bets-table row that is the
  same market as a real panel buy already listed is skipped, so it is not counted twice. smart_tune and the others use
  the default (False) and keep their old list.

Checked, already done, nothing to build: #433 (signal_shadow DDL runs once per open database, #534) and #316 items 1
(break episodes filed under the held market) and 2 (BRK_EP drops the oldest). Left alone on purpose: #316 items 3-5
(smart_tune replay counts, `sl_sync` stale mode, cash-out retry floor) change sell behaviour; #519 (needs a bought-as-hedge
marker on the buy path, and a Settings card is Pete's call).

Tests: `t_leagueshadow_housekeeping.py`.

**Release 142: League shadow: settle to dollars, no double counting; mkt_learn true holdout (issues #476, #477, #474).**

All of this is record-keeping or stricter-only. Nothing here moves money, and no decision function reads the new table.

**#477 The league blend counted the same results at several levels**
`lgsh_rows` (the daily shadow) treated all / sport / league as nested groups, so one game or quote moved the number once
per level. Now each result counts once, at its narrowest level (`_lgsh_minus` takes a group's games without the narrower
group's):
- **cutoff:** the file's `n` are nested counts, so a level's weight is its `n` minus the narrower level's. A thin league's
  entry (not `_cut_own`: under 30 quotes and no step yet) carries its sport's LEVEL next to its own small `n`; it now counts
  for nothing, like a sport still on a borrowed level.
- **calib:** everyone-without-sport, then sport-without-league, then the league's own games, each moved by n/(n+300).
- **record:** the same, on stakes and profit.
Live `calib_fair(code, fair, ticker)` is NOT changed (it subtracts sport from all, but a league's games are still also in
its sport's band when a ticker is named). That is a live fair price, so it is left for review, not changed here.
Tests: `t_leagueshadow.py` (the `#477` lines; they fail on the old nested blend).

**#476 Data a promotion gate can settle to dollars**
New table `league_shadow_q`, one row per combo quote (from `quotes`), written by the daily `league_shadow_run` through
`lgsh_log_quotes`. Columns:
`qid` (the `quotes` rowid, unique so a quote is logged once), `ts`, `league` (soccer league, else the sport), `sport`,
`n` (legs), `pct` (price as a share of fair), `stake`, `pays`, `cut_now` and `cut_blend` (the combo cut-off in %, today's rule
and the blended one), `pass_now` and `pass_blend` (1 when `pct*100 >= cut`), `outcome` ('won' / 'lost' once the quote
settles, else NULL), `pnl` ((pays if won else 0) - stake, set with `outcome`).
Dollars for a rule = sum of `pass * pnl` over rows with an outcome; a skipped quote makes and loses 0. Both rules use the
same outcomes, so the gap is only the pass/skip choice.
`lgsh_gate(days=None)` does exactly that sum and returns `{"all": row, "leagues": [row, ...]}`, each row
`{league, settled, dollars_now, dollars_blend, diff, flips}` (`diff` = blend minus now; `flips` = quotes the two rules decide
differently); `{}` when nothing has settled. This is the function the "Ready to promote?" card should read.
Limits (honest ones): the cut-off recorded is the one in force when the daily run logged the quote (up to a day later; cut-offs
move weekly); `pnl` is hold-to-settle, with no early exit, and after Kalshi's fee; mixed-sport quotes and quotes with no price are not logged;
rows keep 180 days.
Tests: `t_leagueshadow.py` (the `quotes:` and `gate:` lines).

**#474 mkt_learn: a true out-of-sample test, stricter only**
`mkt_learn` already vetoed a learned books weight unless the same weight gained on the newest 30% (by game date), but that
weight was picked on all the rows, newest included. Now it ALSO picks a weight on the oldest 70% only and requires THAT
weight to gain on the newest 30% it never saw (`oos_w`, `oos_gain`, also in `mkt_fair_summary` groups). A weight is
still either 0 or exactly what the old rule gave, never a different or larger one, so this can only take a weight away
(a vetoed group falls back to Kalshi's mid, as the #345 veto does) and never adds one. The Settings switch `mkt_hold`
(off = the in-sample bar alone) bypasses both checks, as before. This changes when mkt_learn acts live: STRICTER ONLY.
Not done: the issue's measure-before-change pass on real settled data (the weight is still the in-sample one, not
re-picked on the old 70%) and the `hold_min` question. `hold_min` (30) stays inert at `min_n` 200 (30% of 200 = 60).
Tests: `t_mkthold.py` (the `oos:` lines; the main case fails on the old code).


#### Basketball discovery: offline research on NBA and men's college play-by-play (no product change)

**Section:** Fair prices and data (research tooling only; nothing here is read by the app, the watcher or any money path)

Offline research code in `tools/research/` (`discovery_common.py`, `basketball_fetch.py`, `basketball_data.py`,
`basketball_discovery.py`) plus `docs/BASKETBALL_DISCOVERY.md` (pre-registration, method, caveats) and
`docs/results/basketball-discovery-first-run.md` (aggregate numbers only). The data (hoopR/sportsdataverse files, ESPN
derived, labelled CC-BY-4.0) stays outside the repo in `~/dev/research/basketball/`, is never committed or
redistributed, and the venv is `~/dev/research/venv`. stats.nba.com and cdn.nba.com are not used.

What it does: an expanding-window (train on earlier seasons, test on the next, 2022-2026) live win-probability baseline
from game state plus the pre-game line, a richer model with permutation importance, a game-clustered residual scan with
Benjamini-Hochberg control (hypothesis counts printed per family), a totals pace/anchor study, 13 pre-registered
anecdotes and 5 totals anecdotes, and a decay tracker. A "survivor" needs BH q<0.05, at least 1 win-probability point
(1 total point), 100+ games, same sign in 4 of 5 held-out seasons, and same sign in the other league.

Result in one line: nothing here is a demonstrated edge. There are no live market prices in the data, so a residual
against our own model is a lead to price, never a mispricing. Nearly all survivors are the baseline's own late-game
calibration; the one other survivor is college `own_gain8_last5|ph2` (-1.2 pts). One pre-registered anecdote (rested team vs back-to-back team at half) is a weak
college-led lead worth a look once live prices exist.

Never touches: the engine, the watcher, Pause, caps, rule 8, sizing, any buy or sell path, `~/combowatch`, keys, the
history database or any `combo_*.json`.

Test: `tests/suite/t_discovery_synth.py` (synthetic data with a planted +3 point effect: the scan finds it, null segments
stay out, game-clustered SE is wider than the naive one, BH known example, decay slope, permutation importance, scoring).
It needs numpy and pandas, now in `tests/requirements-ci.txt`; locally it prints a SKIP if they are missing, in CI a
missing import is a FAIL.


Review follow-up: overtime explains most of the close-game-late-over total residual (about +0.5 pts in both leagues once overtime is removed and the shift is centred); T3 was dropped for too few games.

#### Kalshi history replay (research tool)

**Section:** Research tools (next to `tools/exit_replay.py`)

`tools/kalshi_history_replay.py` downloads Kalshi's public settled single-game markets with 1-minute bid/ask candles
(NFL first, then NBA and other sports with enough history), caches them OUTSIDE the repo in
`~/dev/research/kalshi-history/`, and replays simple exit rules against hold-to-settlement: sell at bid >= cost + 3/5/10c,
sell at T-1h or T-15m if bid > cost, and a buy-only-below-baseline filter. Fees `ceil(0.07*n*p*(1-p))` on entry and exit,
entry at ask, exit at bid. The report gives per sport and price bucket the net cents per $1 staked, game-level bootstrap
95% ranges, a 70/30 time-ordered pick-then-score, hides groups under 20 games, prints data-quality gates first, and
tests the pass bar (>= 1c over hold, range above 0, 2+ sports or 2+ weeks, survives a 60 s lag). It also measures
replacements for SB_PRE_CLOSE, SB_PRE_VOL, SB_SPREAD and SB_LIVE_WIDEN.

Offline only: no change to any trading code, no keys, public unauthenticated GET paths only (others refused in code), one
request per second with 429 back-off, responses cached. The Kalshi terms pages could not be read (429), so data stays
local and is not redistributed. Docs: `docs/KALSHI_HISTORY_REPLAY.md`; first results: `docs/results/kalshi-history-first-run.md`.
Tests: `tests/suite/t_kalshi_history_replay.py` (synthetic fixture with a known answer, no network).

#### NFL trend discovery (offline research tool)

Adds a research-only tool; nothing in the app, watcher or trading code changes.

- `tools/research/nfl_discovery.py`: walk-forward state-only baseline, richer gradient-boosted model with candidate
  facts, game-level situation scan with Benjamini-Hochberg control over every scanned cell (count printed), effect size
  in win-probability points, season-stability (>=70% same sign), greedy explain-away of overlapping cells, 15
  pre-registered claims (A01-A12 win probability, T01-T03 totals) as their own family, decay tracker, random-sign
  placebo, and a synthetic mode with planted effects. Data is downloaded into `~/dev/research/nfl/` (never the repo).
- `tools/research/nfl_state_vs_kalshi.py`: read-only Air-side check of the exported portable model
  (`tools/research/nfl_state_model.json`) against Kalshi's live price from `sig_state`, `price_path` and `closes`.
- `tools/research/requirements-research.txt`: pinned research venv (not installed by the app or CI).
- Tests: `tests/suite/t_nfl_discovery.py` (pure-Python statistics always; synthetic end-to-end only where numpy,
  pandas and scikit-learn exist) and `tests/suite/t_nfl_state_vs_kalshi.py` (synthetic history file: read-only,
  aggregates only, hidden small groups, missing-table degradation).
- Docs: `docs/NFL_DISCOVERY.md`; first real-data results in `docs/results/nfl-discovery-first-run.md`.
- Data: nflverse, CC-BY-4.0 (credit nflverse contributors).

#### NFL weather research (research only)

Adds `tools/research/nfl_weather.py`: offline study of whether observed kickoff weather (wind, cold, rain/snow; dome excluded) beats Kalshi NFL total/yards/points/field-goal prices after fees. Uses public key-free endpoints only (Kalshi market data, Iowa Environmental Mesonet), at most 1 request/s. Not imported by the planner and nothing in the trading path.

Result (local, ~/dev/research/nfl-weather/RESULT.md): no pass. Wind lowers totals about 2 points in 20 seasons of data, but the sportsbook line already prices much of it, and the Kalshi era has too few bad-weather games (3 to 17 per type in the test window) to show an edge net of fees. All market types INCONCLUSIVE. Shadow-recording list is in RESULT.md.


Weather backtest (issue #494): Adds `tools/research/weather_backtest.py`, an offline research script (no trading, no keys, public endpoints only) that backtests Kalshi daily high-temperature markets against the NWS NBS forecast archive from the Iowa Environmental Mesonet. Data is cached outside the repo and never committed. Result of the first run: FAIL (net negative after fee and spread); no app behaviour changes.

#### ESPN win-chance recorder and scorecard (issue #483, proposals 1 to 3; record-only)

**Correction to the brief.** `CLAUDE.md` says ESPN's win chance is football only. That is wrong: ESPN's scoreboard carries a
win chance (`situation.lastPlay.probability`) for **NBA and college basketball as well**, and the summary endpoint's
`winprobability` history exists for them too. The live model (`live_model_chance`) already averages ESPN's chance in for
whatever the feed gives (`sc["wp"]`), so this is only a wording fix; no pricing changes. Which leagues really have it, and
how fresh it is, is now measured (coverage below) instead of assumed. Fold this correction into the "ESPN's football win
chance" sentences when folding this file.

**Nothing here decides anything.** No buy, sell, sizing, price, Smart Buy, panel or guard reads anything this adds (a source
scan test proves it). Pause, rule 8, caps and the Pi are untouched. Everything is append-only, bounded, errors are swallowed
and it runs off the trading path (the panel pass's one wrapped call, and a background thread for requests).

**Tables (new, in the history file; they join on `ticker` + `ts`, no hot-path table is altered)**
- **`wp_shadow`**: for a game in play, every side of a game-winner market at most every 60 s (`WPR["every"]`), but the panel pass only runs every ~150 s in play, so in practice a row every ~150 s: ESPN's raw win
  chance `wp`, its play id (`play_id`), `play_age` (seconds since we FIRST saw that play: the scoreboard has no wall clock for
  the last play), `feed_age` (the score cache's age), our pure model chance (`model`, no wp), the 50/50 blend with wp
  (`blend`, both **before** the league's calibration), the engine's live `fair`, Kalshi `bid`/`ask`/`mid`, the lead and the clock
  share left. A row with `wp` empty means that league/game has none (coverage). Built only from scores and prices already in
  memory: **no request**. 30 days / 300,000 rows.
- **`wp_outcome`**: one row per ticker, `yes`/`no`/`void` (void after 3 days unsettled), appended by `wp_resolve` (the watcher's
  history loop, 100 a pass, Kalshi's own results read the same way `resolve_live_fairs` does). Separate so `wp_shadow` stays
  append-only.
- **`wp_hist`**: ESPN's summary `winprobability` history, new plays only (unique on game + play id; home win chance, tie chance, the
  play's wall clock when the summary has it). 45 days / 400,000 rows.
- **`wp_lines`**: ESPN's `pickcenter` line (details, spread, total, over/under prices, moneylines) when it changes. 45 days /
  50,000 rows.
Retention and the row ceiling prune oldest first only (`_wp_prune`, every 6 h). Flags `wp_shadow` and `wp_hist` are real `CFG`
keys, ON by default for recording (a saved false is kept).

**Requests (Proposal 2), exact volume**
- **Reused, free:** the football game page already fetches the ESPN summary; that same answer is ingested (`wp_hist_ingest`), no
  new request, and it counts as the game's recent look so the poller skips it.
- **New (key-free public GET of ESPN's summary, `wp_hist_fetch`),** NFL, college football, NBA and men's college basketball only,
  only for a game that has a Kalshi market in the panel's games:
  - in play: **1 per game per 300 s = 12 an hour per game** (the panel pass runs every ~150 s, so each pass serves up to 12 due games);
  - before the start: at most **1 per 2 h**, and only within **4 h** of the kickoff (so 2 at most);
  - **1 final fetch** after the game ends or leaves the panel for 10 min (only if we saw it in play).
  - Global ceilings: **240 requests an hour** across all games, at most 12 queued per panel pass, least recently fetched first, one background thread, 0.5 s
    between requests, 10 s timeout. No key, no login; any error just records nothing.
  - A typical NBA game (about 2.5 h) is about 2 + 30 + 1 = **~33 requests**; a football game about 3.3 h, ~43; the average is ~39. A
    heavy night with 12 followed games in play at once is 144 an hour, under the 240 cap. Pete approves this volume in the PR.
- **Screened-out games are recorded too** (Pete's follow-up): live games the panel leaves out (wide spread, stale or missing score, fair 95%+, fair 8+ points from Kalshi, no buyers, no pre-game line) are passed to the recorder with the panel's reason (`LIVE_WHY`). `wp_shadow.screened` is empty for a game the panel kept, else a short word (`spread`, `stale`, `decided`, `disagree`, `no_buyers`, `no_line`, `no_feed`, `not_in_play`, `over`, `other`); their `fair` is left empty (the engine never priced them). They are followed by the same poller, so they share the same 240/h ceiling, 12 per pass and per-game cadence: more games share the same budget (a very busy night is held at 240/h, least recently fetched first, so the exact per-game numbers above are the ceiling, not a promise for every game). Storage caps are unchanged. Nothing outside the recorder reads them.
- Switch: `wp_hist` (default ON). Off stops the background GETs and the ingest.

**Scorecard (Proposal 3): `tools/espn_wp_scorecard.py`**
Read-only (`mode=ro`), no network, aggregates only (no ticker, game id or date), groups under 20 games print "n<20, hidden".
`python3 tools/espn_wp_scorecard.py --out <file>`. Per league it compares ESPN wp, Kalshi mid, our model and today's 50/50 blend on
the same rows and settled games: Brier and log score (lower is better) with a game-level bootstrap 95% range; and net dollars per
$1 staked after the entry fee (the engine's `FEE_RATE`) and the spread (a buy fills at the ask) for one rule, "buy once when a
source is at least X above the ask, hold to settlement", X chosen on the first 70% of games by time and scored on the last 30%.
**Pass bar** (as in `docs/EXIT_REPLAY.md`): a source passes in a league when, held out, it beats the blend by at least 1 cent per
$1, its net is above 0 and its bootstrap range is above 0; it counts only if it passes in 2+ leagues. The scorecard also reports the kept and screened groups apart (each hidden under 20 games, with a count of screened games per reason); the scores headline uses both together, but the pass bar and verdict count only the games the panel kept (screened games are picked for a gap, which would bias an edge); a pooled verdict is shown beside it, informational. Only fully priced rows are scored, so some screened reasons (no buyers, no line) may not appear. A screened game with neither wp nor a model (e.g. soccer) is not recorded. Coverage per league shows
whether it carries wp at all and how old the last play was (median and 90th percentile of the observed play age) and whether the
summary history is recorded. Nothing consumes the result; deciding to use wp in pricing is a later, separate, Pete-approved PR.

**Tests**
`t_espn_wp_recorder.py` (rows and fields, throttle, no request, errors swallowed, flags and unchanged inputs, retention and ceiling,
**a source scan that nothing outside the recorder touches the tables and nothing reads them but the resolver/prune**, ingest dedupe
and line-change-only, request rate limits and state rules, the resolver); `t_espn_wp_scorecard.py` (synthetic data with a known
answer: Brier 0.01 vs 0.25, the pass bar needs 2 leagues, hidden groups, read-only byte-identical file, no ticker strings).

**Storage**
`wp_shadow` about 150 bytes a row: 2 sides x 1 row a minute x ~150 min = ~300 rows a game, ~45 KB; the 300k-row ceiling is ~45 MB.
`wp_hist` ~100 bytes x ~400 plays a game = ~40 KB a game; 400k rows ~40 MB. `wp_lines`/`wp_outcome` are small. Worst case under
~100 MB in total, normally far less.

#### Measure E: batch order-book read (#225), live-feel measurement and next step (#21), draw side tag (#182)

**Section:** Reads and display only. What is bought or sold is unchanged (no stake, price, rule or order touched).

##### #225: one Kalshi call for many order books
- `books_now` (the Build page's spreads/totals and the shadow's panel fill) used to start one thread and one
  `GET /markets/{ticker}/orderbook` per strike that was not read in the last minute (up to 8 per league for the Build
  page, 4 for the panel fill). It now first asks `GET /markets/orderbooks?tickers=A&tickers=B...` once (up to 100
  tickers per call, checked against Kalshi's live endpoint on 2026-11-26: same per-book shape, `orderbook_fp` plus
  `ticker`), then reads singly only whatever the batch did not give.
- Same numbers: each book goes through the same `_book_keep` (the one `book_depth` uses) into `BOOK_DEPTH`,
  `BOOK_LADDER` and the price recorder.
- Fails closed to the old path: a failed call, a non-200, an answer that is not a list, a book that is missing, garbled or not
  asked for is left out, and that strike is read the old single way. One book or an error never changes the answer.
- Not used on any buy, sale or hedge check: those keep `book_depth(..., max_age=0)`; `t_bookbatch.py` checks that.
- Not done: reading Kalshi's rate-limit headers. The live answer only carries `x-ratelimit-limit` (600) and
  `x-ratelimit-cost` (10 for a batch call), no "remaining", so there is nothing to back off on yet. Smart sell's own guard reads stay single (they must
  be fresh); batching those is a separate money-path decision.
- Before/after: 8 reads become 1 call for a Build line page with 8 unread strikes (4 become 1 for the panel fill).
  `BOOK_BATCH_STATS` (`batch_calls`, `batch_books`, `fallbacks`) counts them for a real before/after on the Mac;
  the age of the bid smart sell sees is not changed by this PR.
- Test: `tests/suite/t_bookbatch.py` (batch vs individual reads give identical asks and depth; 500, exception and junk answers fall back; a missing or garbled book is read singly; splits at 100).

##### #21: live feel, what is measured and the next step
Already on develop before this change: the web app's score cache is 8 s while a game is live (was 45 s), the Live snapshot is served for 8 s,
and the phone shows how old the numbers are. So the "45 s score cache" finding in the issue is done.

Measured here (dev Mac, read-only log access, nothing secret printed): `tools/read_prod_logs.py` works, but neither the watcher log nor the
database carries a per-page refresh time (page build, score age, tick-to-screen), so the stage-by-stage staleness table in the issue is still
an estimate. A page build can only be timed where the app runs, with Pete's session, so it was not timed from here.

Next step (smallest thing that gives real numbers, display/log only):
1. Stamp the age of each input into the Live payload (ESPN scores, Kalshi prices, snapshot build seconds) and log one line a minute while a game
   is live ("live ages: scores 6s, prices 9s, build 2.1s, tick gap 5s").
2. Read that log for one live evening with `read_prod_logs.py --grep "live ages"`, then cut the biggest stage.
3. Only after that: the slice from the issue's plan (a push of changed numbers over the existing SSE, a ticking clock on the game sheet).

##### #182: draw side is tagged
`attach_fair` now gives a 3-way game's draw side the same `sharp_line` (and `line_at`/`line_live`) as its two teams, so in low-credit mode a far
combo or idea with a draw leg is not left out when the game has an odds-service line. Panel builders still skip draws, so nothing changes today.
`t_lowcredit.py` section E runs the real path: `attach_fair` -> `_cand` -> `idea_legs_info`, and checks a game with no line is not tagged.

#### Shadow batch E: paper book chooses like the panel; mkt_learn holdout report (issues #291, #474; #476 and #477 already done)

**Section:** "Smart Buy" (paper book) and "Fair prices and data" (mkt_learn)

Paper and record only. No buy, sell or sizing change, no new automatic money movement.

##### Already done, skipped
- **#476** (store what the promotion gate needs): shipped in PR #549 (`league_shadow_q`, `lgsh_gate`, dollars after Kalshi's fee,
  hold to settle). See `league-shadow-gate.md`. Nothing more to do here.
- **#477** (blend double-counts evidence): shipped in PR #549 for the shadow measurement (disjoint all-minus-sport,
  sport-minus-league counts; a thin league's copied sport level counts for nothing). Live `calib_fair` is deliberately unchanged.
- **#474**: the stricter-only oldest-70% / newest-30% test shipped in #549; only the measurement report is new here.

##### #291 Smart Buy paper book picks like the real panel
`sb_paper_build` now applies `choose_panel`'s overlap and share rules when it decides which paper bets are "bought":
- one straight bet per game and family (a winner and a spread are one family, a total its own; `bet_family`),
- spreads/totals at most `max(2, int(PANEL["size"] * PANEL["line_share"]))` (3) a day per budget,
- at most `PANEL["size"]` (10) bets a day per budget (stakes and extras each),
- still best expected dollars first, at most 2 a game, inside the day's budget (stakes and extras each).
A bet the rules drop is still scored (its row stays, stake 0), so the CLV, skip and settled counts are unchanged; only the
staked dollars and the graduation line's "ahead" follow the panel's discipline.
Not modelled (the docstring and CLAUDE.md say so): the ahead floor (needs `_sim_panel`), the fill cap (book depth is not
recorded in `exit_shadow`, so "cap by depth where known" has nothing to read), buying at approval time (it still uses the last
check before the game). It stays a progress line, not a gate. Paper only: nothing here buys or sizes a real bet.
Tests: `t_shadow_e.py` (the `#291` lines).

##### #474 mkt_learn holdout: measurement report only
`mkt_holdout_report` reads the cached `mkt_learn` result (never re-runs it, changes no weight) and counts, over groups with
at least `min_n` markets: groups whose weight picked on the oldest 70% gained on the newest 30% (`oos_pass`), earned groups the
holdout refuses (`oos_refuses`), the mean out-of-sample gain, and slices under `hold_min` (`under_hold_min`; 0 at min_n 200,
so `hold_min` is inert as the issue noted). It rides along in `mkt_fair_summary` as `holdout`.
The score is log loss under Kalshi's mid, not dollars: a dollar figure for a probability model would need an invented stake rule.
Out of scope still: letting the oldest-70% weight replace the live weight (changes live fair prices; needs the measure-first
pass on real settled data, which this report supports).
Tests: `t_shadow_e.py` (the `#474` lines).

#### money-g-144: the pregame single Buy idea is priced like Buy straight (#286)

Only fail-closed changes. No new automatic money movement; no guard loosened. Switch `idea_pre_strict`
(Settings file, default ON; OFF = the old pricing).

##### What changed

The web app's quote for a pregame single-game Buy idea (act `idea`) now takes its fair chance from
`idea_pre_fair`, the same rules as `single_buy_quote`:

- (a) the board's price must have been read within `SINGLE_FAIR_AGE` (12 min); an unknown age counts as too old;
- (b) a moneyline chance goes through `calib_fair` but only ever the lower of calibrated and raw (`min`), so it can never move up;
- (c) a board side with no sportsbook `src` (Kalshi's own normalised price, circular) is never a fair price;
- (d) the idea's stored `pfair` (up to an hour old, uncalibrated) is never used;
- (e) the suggested stake is the smaller of the old `edge_stake` and Buy straight's `_size` (never larger).

With no fair price the card shows Kalshi's price only, no edge, never green, at the smallest usual stake (the
same as an idea under way with no live fair price). Pete's own typed stake is untouched. The buy guards
(`singlebuy`: price, size, cap, Pause, unknown outcome) are unchanged.

##### Live numbers that could move

Display and the suggested stake on the pregame single Buy idea card only:

1. the card's fair chance and edge (calibrated, or absent when the price is stale, circular or from the stored chance);
2. whether the card is green (`clears`): only ever green -> not green, never the reverse;
3. the card's suggested stake: only ever lower or equal.

Nothing else moves: not the panel, Smart Buy dial, smart sell, hedge, loss cut, caps, or any learned value.

##### Looked at and left alone (see the PR text)

#142 leaks 1-8 and 10 are already shipped; leak 7 is covered by #341 (no idea on a game under way). #285 item 2 is
done (`_replay_real` haircut). The rest needs Pete or a design pass.

Tests: `tests/suite/t_idea_inplay.py` (stale, unknown age, circular, stored chance, calibration, spread, switch).

#### money-h-144: two stricter-only money items (#482, #374)

Nothing here moves money by itself, loosens a guard, or adds an automatic action. Each change can only make a displayed
fair chance, a green mark or a recommendation the same or stricter. No new switches (nothing to turn on or off).

##### #482 Old total curve never gives a higher chance than at the fitted width
`line_fair` (totals, old model) now takes the lower of the old curve (`TOTAL_SD`) and the same curve at the league's
fitted width from `LINE_TABLES` (`_fitted_total_sd`), when that width is larger. Wider width only lowers a strike below
the book total, and the `min` keeps a strike above it unchanged. Leagues without a fitted width (euroleague) and
hockey/soccer (Poisson) are unchanged. Not done: the learned "too good to be true" check, the book-line display, team
naming, live-score matching, `_bet_kind` exactness and the ESPN date match (items 2-7: display/matching or a product call).

Live numbers that could move: ONLY the old-model fair chance for totals in ncaamb, nba, ncaaf, ncaawb and nfl, and only downward or
unchanged: strikes below the book total get a lower chance (for example ncaamb with a 9-point gap: about 74% becomes about 71%), strikes
above it are unchanged (the `min` makes a higher chance impossible). So totals can only get stricter: a smaller edge, fewer recommendations
on Build, Best bets and the panel. `line_fairs.fair_old` (the old-vs-new comparison feeding `line_gate`) moves the same way.

Indirect effect: `fair_old` feeds `line_gate`'s live old-vs-new comparison (`line_accuracy`/`line_live_stats`). After 200+ settled games the gate
could flip either way for a league/kind; worst case is a few cents of edge on a few strikes.

##### #374 Killer skipped deals are scored (measurement only)
`killer_skipped_summary()` adds `skipped` to `killer_summary()`: how many skipped deals, how many settled, and what they
would have won or lost in dollars, split into overlap skips (including "couldn't check your open bets") and the rest, so
the 2-bet / 8% defaults can be tuned from data. Records nothing, buys nothing, changes no skip. Items 1 (unreadable-read
alert) and the 429 cooldown part of 3 were already on develop; the read cache and combo dedupe are not done (a cache
could hide a fresh bet and loosen the guard; the dedupe needs a real Kalshi combo record).

Live numbers that could move: none (a new read-only field).

##### Skipped from the middle third of the money list
- #286: already covered by PR #595.
- #309: overlaps open PR #594 (learn-c). #312: overlaps open PR #467 (hedge-vs-skip).
- #287: needs a learned per-league bar from `live_fairs` (design call).
- #316 items 3-5, #383, #382: change sell behaviour or need Pete's call (retry floors, hedge vs back-off, back-off counts).
  #382's wording is already done (#424, #428).

##### Tests
`t_money_h144.py` (new; never-higher total curve, skipped-deal scoring).

##### Buy path follow-ups to the CBB totals report (#482 items 5-7, release 148)

Three stricter-only fixes; none adds spending, loosens a gate or size, or touches Pause, the caps or rule 8.
- **Date on the ESPN match (item 6).** `line_candidates` priced a Kalshi event from an ESPN game on the two team codes
  alone, so a later rematch of the same teams could be priced from today's book total. `_event_day_ok` now requires the
  event ticker's own day (`26NOV27`) to be the local day of the ESPN start (start minus 10 hours, one day only, so
  tonight's book total never prices tomorrow night's rematch). An unreadable ticker date or start skips the market.
- **Pace only for full-game totals (item 5/7).** `_full_game_total` is true only for a league's `<series>TOTAL` ticker.
  The Live card's "On track / Not on track" text (`_single_how`) is no longer claimed for first-half or team totals,
  whose line is not the whole game's points. Display only: `_bet_kind`, the score lookup and smart sell are unchanged.
- **Alert path runs the Build page's checks (item 7).** `line_pass` now calls `_line_rec_one` (learned bar at the real
  book, a route to profit under smart sell's exit policy, expected-dollars floor) and drops a strike it refuses or
  cannot read; the idea's contracts are capped at what fills inside the edge (`rec["n"]`; a NaN, None or 0 fill count means no idea).

Not done here: item 3 (learned "too good to be true" shrink; needs settled history and a design call), item 4 (the
"game not found" badge wording, display only), and the live-score last-three-letters lookup (changing it would change
the state smart sell reads for held totals, so it needs its own money review).

Tests: `t_buypath482.py` (date window, full-game-total names, `line_pass` refusal, fail-closed error, contract cap 7 not
47); `t_push_gate.py` and `t_orderbook.py` stub the new checks.

### Kalshi's pots (cash by exchange shard) and moving money between them (issue #144)
- Kalshi keeps API cash in a separate **pot per exchange shard** (GET /portfolio/balance's `balance_breakdown`; public
  `/exchange/status` names them: 0 Default, 1 Combos, 2 Crypto & Commodities, 3 Tennis, Baseball, Basketball), and an
  API order can only use its market's pot (`shard_of`). Kalshi's own app moves cash for its own orders; API orders don't.
  An `insufficient_balance` refusal says which pot is short (`balance_words`). Settings › Money › Kalshi balance by pot
  lists them.
- **Money moves between pots only on Pete's tap** (a confirm sheet with both pots before/after, then "Tap again"):
  the Buy straight sheet refused for its pot offers "Move $X from <pot> to <pot>" (`pot_shortfall`: shortfall + $0.50,
  rounded up to whole dollars, from the largest other pot), and Settings has "Move money between pots".
  `pot_transfer` (on the Mac via hub op `pot_move`; the web app runs it under the tap lock) refuses while paused,
  re-reads the balance fresh, caps a move at $200, sends `POST /portfolio/intra_exchange_instance_transfer` (amount in
  centicents, a UUID `client_transfer_id` per sheet so a double tap is one move), polls its status ~7 s, and logs every
  move in `combo_pot_moves.json`. Rule 8 applies: an unknown outcome is `check`, never resent, and blocks further moves
  (as does a pending one) until Pete clears it in Settings. The hub's generic Kalshi relay refuses transfer paths.
  **Automatic rebalancing (Kalshi's `target_balance_allocation`) is not used**: it would be new automatic money
  movement and needs Pete's explicit opt-in.

### The daily panel (Build page, top)
- Up to ~10 bets a day (size scales with games: 6–14), across combos, single games, spreads/totals and
  sell-early favorites, chosen together for the **most expected profit in dollars** (fees counted, from the same
  simulation) **while the chance the whole day finishes ahead stays over a floor**: 55%, and within 10 points of the
  best chance those bets could reach (when even the best is under 55%: within 5 points of it, as before). Profit
  audit #142 leak 2 (`choose_panel`, `_ahead_floor`, `PANEL_AHEAD_FLOOR`/`PANEL_AHEAD_GIVE`); Settings › Money ›
  **Pick the panel by expected dollars** (`panel_rank_dollars`, shared, on) switches back to the old rule (the chance
  first, profit breaking ties). The NFL/pay-index priorities are small dollar nudges. Sport-aware: NFL weekly slate (with time-slot combos and checkpoints, small NFL priority on NFL
  days), NBA/NHL daily, bigger panels on heavy nights. Overlap rules: both sides of one game only when both are
  fairly priced, ≤ 2 bets per game, one straight bet per game, spreads/totals ≤ 30% of the panel.
- Combos need a predicted price ≥ the cut-off: **starts at 95% of fair, self-adjusts weekly per league and size,
  floor 85%, no ceiling**, counting the whole trip (value at game time × exit factor), learning from skipped quotes,
  moving only on solid data. Pete considered 80% and agreed 95% start; the combo lab tests lower levels on paper.
  Borrowing (`_cut_level`, `combo_cutoff(code, n, legs)`, file `combo_cutoffs.json`): a league inside a sport
  (e.g. `epl:2`) uses its own level once it has 30+ quotes or has moved, starting from its sport's; until then it
  follows its sport's live (`soccer:2`, the old keys, read exactly as before). A sport with no level of its own
  borrows everyone's (`all:2`, once that has 30+ quotes) **only upward: max(everyone's, 95%)** (Pete, #37 M2;
  `CUT_START`). `adjust_cutoffs` saves such a sport marked `"borrowed": true` (ignored by `_cut_level`, hidden in
  Settings) until it has 30+ quotes of its own, so a borrowed level is never kept as its own; it becomes its own
  at 30+ quotes or when its own record moves it. Only a group's own record can take it below 95% (to the 85% floor).
- The panel's sport tie-break (`sport_pay_index`/`pay_index_of`) uses a league's own pay index once it has 10+
  quotes, else its sport's. Sizing reads league results through the calibrated chance.
- Pete approves once; **the Mac buys each bet right after he approves it** (Pete's decision, issue #51: waiting
  until ~45 min before the game gave up the price he approved; the old lead-time code, `PANEL["buy_before"]` and
  `best_combo_lead`, is gone and bets carry no `buy_at`). Approve and Add leave `panel_buy.flag` (`ask_buy`); the
  watcher's `panel_loop` (`panel_wait`) sees it within ~2 s and runs `panel_exec`, otherwise it runs every minute. Each
  bet still gets the fresh price recheck first (newest candidates via `_fresh`, then Kalshi's book/quote in
  `_buy_panel_bet`), swaps in a similar bet (bought on the pass right after) or skips; prices too old to judge wait
  (the item gets `hold: "price"` and its sport joins `sports_near` via `BUY_WAIT`, so it's re-collected within ~2.5
  min; Pause / no key set `hold: "paused"` / `"no key"`, shown on the card). Items approved before this change keep a
  stored `buy_at` and wait for it (no surprise buys on the update). `panel_settle` runs every 5 min by the clock.
  A bet whose game is hours or days away is bought now too. Unchanged: Pause, the start rules (`_start_ok`), sizing
  and budget, claim-before-buy under `panel_tx` (no double buy), unknown outcome = "check". The panel card says
  "buys when you approve" (or "when you add it") before, "Buying now" once approved (or why not yet), then
  "Bought"; after Approve/Add the page re-checks a few times (`pBuyWatch`). The paper panel
  buys at once the same way. Price at build, at buy (`bought_at`) and game time are still recorded, so CLV works. "Build a fresh panel" (after a Stop) and the empty card's
  "Look now" start at once: the tap leaves `panel_rebuild.flag`, the watcher's `rebuild_loop` thread sees it within
  ~2 s and runs `panel_rebuild` (collects every shadow sport fresh, then the usual `panel_pass`; drafts only, never
  buys or approves). Progress is noted in `combo_rebuild.json` (`rebuild_status`: asked / running "Looking at NBA…
  2 of 6 sports" / done with a count, or why none). The Build page polls it every 2 s, redraws the card in place,
  and swaps in the new panel by itself. No screen promises a 10-minute wait (the old "check back shortly" card
  waited for the shadow's next round, and a rebuild from a stale pool silently found nothing). After approval the Mac keeps looking
  (every ~2.5 min for sports with games within 2 h) and offers "🆕 New since you approved" extras (one
  notification each, Add button, inside the remaining budget). A skipped/swapped (or left-out) bet can come back as an
  extra; one that is scheduled, buying, bought, "check" or failed (Kalshi turned it down at buy time) never comes back
  or gets added again that day (`PANEL_TRIED`), and extras on a game a live panel bet covers are hidden
  (`panel_extras`/`_extras_filter`, used by the Build page and the rebuild status). **Add is safe to repeat (#62):**
  `panel_add` checks and adds inside one `panel_tx`, so two taps or two phones at once add a bet once; an added extra
  is dropped from the extras row at once; the page disables the button ("Adding…" then "✓ Added"), ignores taps while
  one is on its way (`S.pSend`/`pPost`, gives up waiting after 30 s), and hides just-added extras for 2 min unless
  today's panel doesn't have them. Approve works the same way (already idempotent in `panel_approve`).
- **Games already under way (Pete's decision, replaces the old "never buys or approves a game that has started"):**
  the panel picks on the chance of a profit, not on whether a game has started. Settings › Money › **Include games
  already under way** (`panel_live`, shared setting, **on** by default; `live_panel_on()` reads the shared settings
  file) lets `panel_collect` add started games via `panel_live_games`. A game under way **never uses its pre-game
  fair price**: it gets a fresh live sportsbook line (odds-service line read after the start, ≤ `LIVE_LINE_AGE` 180 s:
  `line_live`/`line_at` from `attach_fair`) or else the **live model** (`live_model_chance`: points sports = normal
  margin, hockey/soccer = Poisson goals, on the closing line from `closes` as the prior, ESPN's win chance (football, NBA and college basketball, where the feed has it)
  averaged in), calibrated per league by its own record of live chances (`live_fairs` table, `calib_fair(...,
  table="live_fairs")`, resolved in `resolve_closes`). Eligible only with a **fresh score** (`score_age` ≤
  `LIVE_SCORE_AGE` 120 s; missing/stale = out), the game **in play** (never finished), Kalshi bid/ask gap ≤ 6¢, not
  nearly decided (≥ 95%), and Kalshi's mid within 8 points of the live chance (a wider gap is treated as something the
  score doesn't show, not a bargain). **EuroLeague, UFC and tennis stay out once started** (only Kalshi's display-only
  live data, no clock); spreads/totals and sell-early favorites stay pre-game only. Live candidates carry `live`,
  `kick_pre` and per-leg `live`/`pre`; `_start_ok` replaces the old start-time checks in `build_panel`,
  `panel_approve`, `panel_add`, `panel_exec`, `prune_drafts` and `_replacement` (pre-game-priced bets still need
  20 min/5 min before the start). Live prices older than `LIVE_POOL_AGE` (6 min) are never offered or bought; sports
  with a live-priced game are re-checked every 2.5 min (`LIVE_NOW` in `sports_near`). Buying: bought straight away;
  `_buy_panel_bet` re-prices every live leg on a fresh score (`live_recheck`) and still rechecks Kalshi's price; any
  refusal before an order (stale score, finished game, price moved, Kalshi won't price the combo: `get_offer` errors
  are caught) is **skipped**, never "check"; rule 8 unchanged. Pause still wins; the switch turned off after approval
  skips live bets. Same cut-offs, sizing and per-league learning; CLV isn't counted for live buys (the closing price
  predates them); Results › What's working › Bet types shows **Bought during the game, by league** (`analytics()["live"]`).
- **Profit-audit quick wins (#142, `t_profit.py`; every check failed on the code before):**
  - **Stale sharp lines (leak 4):** every line carries when it was read (`at`, free lines too). A pre-game line read
    more than `PRE_LINE_AGE` (45 min: it missed the Mac's 40-minute near-game refresh) ago, or at an unknown time, for
    a game starting within `PRE_LINE_NEAR` (4 h) is
    stale (`line_stale`): `merge_books` then prefers a fresh free line for that team, and `panel_collect` drops what is
    still stale (`drop_stale_lines`: src None, Kalshi's own chance; no game-winner single, combo or closing price uses
    it; spreads/totals come from ESPN's own lines, not checked here). The near-game refresh also counts the sharp
    lines' own start times (`soonest`), so leagues without free lines (tennis, UFC, EuroLeague, AHL) get it. The
    Mac's `HubOdds.get` drops the old sharp snapshot when the odds service answers empty and retries after the near
    TTL (never on every call).
  - **Green Buy and buy ideas (leak 3):** `green_bar` = max(your cut-off setting, the league's `combo_cutoff`) decides
    the green Buy for every combo but the panel's own (`get_offer` returns `bar`; the quote line names it);
    `notify_bar` = max(that, 100% of `calib_fair`-corrected fair) gates the Mac's buy-idea and better-price alerts in
    `shadow_pass`. Settings › Money › **Stricter green Buy** (`idea_bar_strict`, shared, on). The panel's 95% start is
    unchanged (#137 stage 2 decides it).
  - **Close learning (leak 6):** `record_closes` also stores Kalshi's mid (`close_mids` table; ask kept in `closes.price`
    for history; no mid when the gap is over 10¢). `adjust_cutoffs` and CLV read `close_prices(..., mid=True)`;
    re-quotes of the same set of games count once (`_by_games`); the rule is symmetric: raise when combos just over
    the bar were worth under 97% of cost, lower when the ones just under were worth over 103% (`CUT_BAND`; bigger
    step at ±15%, `CUT_BIG`).
  - **News guard (leak 5):** `_qualifies` (pool, `_fresh`, swaps) and `_buy_panel_bet` skip a pick priced
    `NEWS_GAP` (6 points) or more under its chance while one of its teams has fresh injury news (`news_gap`, the
    `single_pass` rule; an unreadable report never blocks).
  - **Minor:** `single_fee(p, n)` rounds an order's fee up to the cent (the panel's buy recheck and its simulation use
    it); a swapped-in bet is sized for itself, never above the stake it replaces (`_swap_stake`).
  - **Second batch (`t_profit2.py`; every check failed on the code before):**
    - **Combos under fair (leak 1, Pete 2026-11-20 "Keep 95% but only when smart sell is likely to profit"):** with
      Smart Buy on, a combo whose `pct` (share of fair) is under 100% (`SB_UNDER_FAIR`) is skipped unless
      `smart_buy_ok` on its exit simulation (a likely profitable cash-out or a good hold, ≥ `SB_EV_MIN`), at **any**
      dial level, learning leagues included (`_sb_under_fair` in `smart_buy_gate`: panel, longer plays, swaps), and
      again on Kalshi's real quote in `_buy_panel_bet` before any accept (`_sb_quote_under_fair`; a skip drops the RFQ);
      no simulation or an error = skipped (fail closed). Buy ideas (`smart_buy_ideas_gate`): a combo idea under fair
      shows only once the shadow's check of that very quote (`cand` "idea:idea:<id>") says `new` (smart_buy_ok);
      unchecked = "still checking"; the gate erroring still leaves them out. The shadow log records it as a skip. Skip-only:
      stakes, cut-offs and every cap unchanged; Smart Buy off = off. The panel's 95% cut-off itself is unchanged.
      `_size`'s $2 for a non-positive edge is then only reached by such combos (singles/lines qualify with an edge after fees).
    - **Panel P/L from real fills (leak 8, measurement):** `panel_settle` counts a single's contracts really bought
      (`filled`, the order's fee rounded up; `_panel_contracts`), and for real bets takes the profit from Kalshi's own
      record (`_panel_fill_pl`: the `ledger` row, sales and fees included) when that row is this bet's alone (opening
      cost within max($0.10, 3%; combos 9%) of the bet's, `PANEL_FILL_TOL`) as `pl_real` (`pl_src: "fills"`); a row that
      arrives later is picked up on the next pass. `pl`/`result` keep meaning "held to the end" (the replays, tuners,
      knob stepper and calibration compare against that). `panel_pl(c)` (= `pl_real`, else `pl`) feeds `panel_record`
      and `month_profit`'s skim. Paper bets (the $300 gate) are unchanged.
    - **Standing orders (leak 10):** watch mode counts a fill only when the ask trades a cent through the price
      (`MAKER_THROUGH`); orders are priced from `maker_fair` = min(books' chance, `calib_fair`) (only ever lower);
      `maker_summary`'s profit subtracts the resting fee.
    - **`smart_tune` holdout:** each league's settled bets split in two by a hash of their games (`_tune_half`, the
      game part of the ticker, so a game's spreads land with it); the
      step is picked on one half only and must also gain ≥ `SMART_MIN_GAIN` on the other (and on all); each half
      needs ≥ `SMART_HOLD_N` (10) bets or nothing moves. (`_sl_tune`, the stop-loss switch's tuner, is not changed.)
  - Still open in #142: live-football single ideas (leak 7), Build's "more combo ideas" (leak 9; spreads/totals done
    in #117 B), combo fees in the simulation (Kalshi's RFQ fee not
    verified), `_size`'s $2 minimum rounding up a tiny positive edge (#328, #329).
- Sizing: quarter Kelly on a shrunk edge, $2 minimum, ≤ 5% of the base per bet; base grows ≤ 10%/week, drops
  immediately; half of each month's profit is set aside (reminder until Pete says he moved it). A Kalshi balance
  that can't be read is never guessed (#143): `sizing_base` returns None, the draft is marked `base_guess`, and it
  can't be approved or added; approved bets wait (`hold: "balance"`) until the balance reads again.
- Paper panel runs alongside (the $300 gate). The **combo lab** paper-buys up to 3 combos a day in each band
  (80–85, 85–90, 90–95, 95–100, 100+% of fair) from real quotes, $5 each, separate from the gate.

- **The panel's funnel (#341 A).** `panel_collect` keeps `PANEL_FUNNEL[code]` (games not started / under way, no
  outside line, stale lines, priced sides, singles, combos predicted and at the cut-off, spreads/totals priced and short
  of the bar, ESPN days unread, candidates by kind); `choose_panel` adds the bar's rejections by kind, the pool, why each
  qualifying bet wasn't picked (`left`: overlap, line share, budget, full, ranked out) and the floor trim; `build_panel`
  adds `kick`, `held`, old prices, Smart Buy and odds-credit skips. All in `stats["funnel"]`, with `funnel_words` in
  `["why"]`; logged "panel funnel: ..." on change (≤ every 10 min); `combo_funnel.json` keeps the last (`api_panel` →
  `funnel`, under an hour old). Build's pool line and the empty panel card have "Why so few?" (`funnelOpen`). Display
  and log only.
- **Core 2-5 leg combos (#341 D).** `value_combos(..., per_n=2)` returns the old search first, unchanged, then up to 6
  more of each length 2-5 (`extra: True`, each pick in ≤ 2 of a length's extras). `core_combos` keeps the old ones that
  clear their cut-off and adds, for each length short of `CORE["per_n"]` (2), the next ones clearing **the same**
  `combo_cutoff` (`core: True`). `choose_panel` gives a length the panel has under 2 of a tie-break nudge
  (`CORE["nudge"]`, 0.1% of the budget in expected dollars) only while over the day's floor and adding expected dollars.
  Budget, `_size`, every bar, Smart Buy, caps, Pause, rule 8 untouched. Tests: `t_panelpipe.py`, `test_panelpipe_ui.py`.
- **Fresh price for Skipped / Didn't buy cards (#358).** The whole card (at least 44px) is tappable on the approved panel and
  calls the read-only act `panel_reprice` (`A.panel_reprice`): refused while paused; prices only that card's stored bet
  (rule 7); never a market with an unknown order outcome (rule 8; the card says "Check Kalshi"). A combo gets a fresh RFQ
  via `_with_ctx`/`_panel_combo`/`get_offer`, DELETEd at once and never accepted; a single reads Kalshi's book. It uses the
  bar the panel buys by (combo: `combo_cutoff`, then the under-fair rule; single: ask + fee + 2%, or at fair or better for an
  early bet, then the news gap; a bet under way also needs the in-play exit test). The panel is never changed; one price per
  card per 8 s. The card shows "Would buy at this price" / "Still wouldn't buy" / "No fair price right now", the reason and
  "a look only, nothing was bought". Each card says why in plain words (`pNote` maps the Mac's notes). The quote names its
  real bar ("104% of fair on the live chance · at or above your 100% bar"; `green_bar`, sent as `cut`), and says why when the
  bar isn't the reason (`qWhy`). **Never "recommended" without an edge:** `combo_offer` sets `small` ($2) whenever the quote
  isn't green or its expected profit isn't positive ("smallest bet" / "no edge").
  - **Wording batch 2: before fees, a plainer "wouldn't buy" (#290, #304, #307; text and display only, no buy, sell, sizing or
    gate logic).** A combo's "+X% expected" now says "before fees" (the combo entry fee is not counted in it), as do the combo
    screen's "Likely about X% of fair" guess, its "Kalshi will likely pay" line and the stake card's "Expected profit". Once
    "Tap for a fresh price" has answered on a Didn't-buy card (`S.prep[id].pct`), the card's own numbers are dimmed (opacity .75, `.pitem .pn.stl`) and say
    "earlier guess: pays about N% of fair", so one card no longer shows 106% and 99% side by side; on a combo screen with a
    fresh Kalshi quote the older "Likely" / "will likely pay" guess is hidden (`pStale` in `build.js`). A fresh-price reply for a skipped in-play bet is capitalised and ends in one period (`_cap1` in `panel_reprice`). The Overlap "Add anyway" slide (`flipSnap`/`flipPlay`) compares positions plus scroll, so a scroll during the refresh does not move the cards (#446). The **"Still wouldn't
    buy"** reason (`_sb_under_words`, `SB_UNDER_FAIR_WHY`) reads "Kalshi's price is about 1% under what we think it's worth, so
    on average you'd lose about 2¢ per $2 if you held it to the end. Selling early could still make a profit, but not often
    enough to make up for that, so it is left out." The doubled "99% of fair, but Kalshi pays 99%" is gone: the gap is rounded
    once (`_gap_words`) and a share just under 100% reads "a little under"; Smart sell is no longer named as the decider and
    both exits (sell early, hold) stay in the sentence. Skipped: #313 (shows live money settings), #283 and #261 (card
    restructuring, not wording), the rest of #290 (card layout) and #307 items 3 and 4 (the banner already says it keeps
    stricter numbers; the haptics list is not a wording change). Tests: `t_profit2.py` (A8, A8b, A8c), `t_sbgate.py`.
  - **Live combos are priced on the live chance (the 131% screenshot).** `get_offer` used the board's pre-game fair while a
    pick's game was under way, which fed the %, `stake_for`, `store_quote` (the predictor) and the take-profit price. Now each
    started pick goes through `combo_live_fair` (`live_side_fair` on a fresh score and the panel's live guards: two-sided book
    within `LIVE_SPREAD`, not nearly decided, Kalshi's mid within `LIVE_DISAGREE`). No live chance = no fair price: no %,
    nothing stored, never green, $2 sizing. **Loosening (Pete: "I'm okay with accepting recommendations on live games as long
    as they are good recommendations"):** a Build or idea combo under way may be green when every live guard passes, it
    clears `green_bar` on the live chance and passes `inplay_exit_ok` (before #358 never green, #255/#341). The panel's own
    combos are re-priced by `live_recheck` before a buy, as before.
  - **Big-edge audit.** A quote over `COMBO_SUSPECT` (130% of fair, a guess: the dev Mac has no quote history) is held back
    everywhere `get_offer` prices (never green, never a panel buy, logged; stricter only). Known, not changed: `ev` uses the
    uncalibrated fair while `notify_bar` uses `calib_fair` (display only, #361); the Kalshi-mid fallback fair is circular
    (labelled "Kalshi's price"); stale pre-game lines are already dropped by `drop_stale_lines`.
  - Tests: `t_combo_live_fair.py`, `t_panel_reprice.py` (read only: pause, rules 7 and 8, RFQ dropped, panel and CTX
    unchanged), `test_reprice_ui.py` (390px). `t_inplay_exit.py`'s offer case stubs the book and expects "no fair price".

#### Full auto: the real master switch, OFF by default (issue #7)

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

**Release 150: Button feedback follow-ups (UI only).**

Three fixes to `watcher/spa/press.js` after the Opus review of the button-feedback change. No request body, endpoint,
amount or server code changed.

1. One Cash out / Place hedge at a time per combo, even if the sheet is closed and reopened from the Live card while the
   first is still pending. `S.fbFly[ticker]` is set when the request goes out and cleared when the answer arrives or the
   request fails. `sell()`, `hedge()`, `fbSell()` and `fbHedge()` check it and show "still going through" instead.
2. A refusal that arrives after the sheet was closed or replaced now shows as a red toast (the button is no longer on
   screen). Unclear outcomes still open the Check Kalshi sheet.
3. Only the Mac's known refusal messages show red. Any other `ok:false`, including "That didn't work: <error>" (which can
   mean the outcome is unknown), is treated as Check Kalshi.

Tests: `tests/suite/test_buttonfeedback_ui.py` covers each case for both Cash out and Place hedge.

**Release 150: Button feedback (visual only, haptics-independent).**

With haptics off, every button that moves money or state now shows the same sequence on screen:
pressed (instant darken/scale), then pending (spinner, "Buying…", disabled, aria-busy, width locked so nothing jumps),
then a result: green check, red "Didn't go through" with the reason in plain words, or amber "Check Kalshi" when the
answer is unknown. An unknown answer is never shown as Bought/Sold/Hedged and never offers a blind retry (rule 8).

New files: `watcher/spa/press.js` (helper: fbPend / fbEnd / fbIdle / fbKind / fbNote, hidden `#fbsr` live region) and
`watcher/spa/press.css`. No request body, order logic or server code changed.

Buttons covered: Buy (build), Buy idea, Long-shot buy, Buy straight, Sell straight, Cash out, Place hedge, Move money
between pots, Panel approve/add, Restart panel, Stop panel.

New guards (a second tap while pending does nothing): Cash out, Place hedge, Restart panel, Stop panel. Existing guards
(S.buying, S.ibuy, s.sending, S.pSend, S.lsBusy) are kept and tested.

Behaviour changes worth a look in review: Place hedge no longer closes the sheet before sending; a Panel request timeout
now reads as "may or may not have gone through" (check) instead of a plain failure; a bought idea now ends on the Bought sheet.

**Release 150: Faster browser refresh (issue 21, package 1).**

Browser-only pacing change in `watcher/spa/` (`common.js` constants, `boot.js`, `moments.js`). Nothing in the watcher,
`game.js`, `games.*`, buy/sell logic or any external API is touched; the browser still only calls our own server.

- `TICK_GATE_MS` 1500 (was 4000): a stream "tick" refetches Live/Games when the last load is over 1.5 s old.
- Fallback poll every `POLL_EVERY_MS` 5000 (was 12000). It skips when the last load is under `POLL_SSE_SKIP_MS` 30000
  while the stream is up (unchanged), or under `POLL_NOSSE_SKIP_MS` 4000 when the stream is down (was 30000 only when up,
  so a down stream polled every 12 s). A hidden tab never polls (floor unchanged).
- Returning to the tab reloads Live or Games (was Live only) if the last load is over `FG_RELOAD_MIN_MS` 5000 old.
- Game-page redraw gate (4 s, `game.js` package) and server cadence are not changed here.

Test: `tests/suite/t_spa_refresh.py` (exact values and where each is used).

**Release 150: Faster game page (package 3).**

Browser-only pacing change for the open game sheet (`watcher/spa/game.js`, constants in `common.js`, one gate in `moments.js`).
The browser still only calls our own server. Server pacing (the 36/min, 4 s score pacer), engine score ages, `game_detail`
`max_age` and all buy/sell code are untouched, so ESPN and Kalshi volume cannot rise from this change.

- Stream tick redraws an open game after `GAME_TICK_GATE_MS` 3000 (was 4000).
- Fallback timer runs every `GAME_POLL_EVERY_MS` 2000 and redraws if the last draw is over `GAME_POLL_SKIP_MS` 3500 (was 5500).
  A hidden tab never polls.
- Returning to the tab with a game open redraws at once if the last draw is over `FG_RELOAD_MIN_MS` 5000 (the same gate Live and Games use).
- The existing "Updated / Prices ... scores ..." line on the game sheet greys (class `old`) after `GAME_STALE_S` 20 s (was 60 s) so stale data is visible.

Test: `tests/suite/t_game_refresh.py`.

**Release 150: Faster server cadence (faster-updates plan, package 2).**

Display freshness only. The web app's Live snapshot is now rebuilt every 5 s while a game is on (was 8 s) and its ESPN
score cache is 5 s (was 8 s); idle stays 30 s. Constants at the top of `watcher/combo_watcher.py` (`LIVE_FAST_SECS`,
`SCORES_FAST_SECS`, `SCORES_FLOOR_SECS` 4, `SCORES_BACKOFF_SECS` 8, ...). When a Live rebuild finishes the web app
publishes an extra `tick` on the BUS (at most one per `LIVE_TICK_MIN_GAP_SECS` = 2 s) so open pages refetch when data is new.

Rate-limit safety: `ScorePacer` wraps the web app's `fetch_scores`. Never faster than 4 s by default; at most
`SCORES_CALLS_PER_MIN_CAP` (36) ESPN scoreboard reads a minute across leagues (over it the cached copy is served);
after 2 failed reads in a row (error, no new timestamp, or an empty board after a non-empty one, which is how a 429 looks)
the age falls back to 8 s and doubles per further failure up to 60 s; one good read resets it. Kalshi account reads are
unchanged (the account cache is not touched); public market reads and live-kick reads rise about 1.6x with the faster cadence.

Never touches: the watcher engine's `E.SCORES_MAX_AGE` (8 s), `SL_FEED_AGE`, `LIVE_SCORE_AGE`, `SINGLES_SELL_AGE`, any
`max_age=0` guard read, buy/sell/stop-loss logic, Pause, caps, rule 8.

Test: `t_server_cadence.py`.

Review follow-ups (tighten only): while backing off, the score age is the longer of the normal age and the back-off (an idle board stays at 30s); failures are counted per league so a good read in one league cannot reset another; a failed read is never retried outside the pacer, the cached copy is served instead.

**Release 150: Field motion (package M1).**

The in-game field strip now moves. Display only: nothing here reads or changes a price, bet, cap, Pause or rule 8.
New files `watcher/spa/field.js` and `field.css` (listed in `MANIFEST.json` after `game.css` and `game_tabs.js`);
`game.js` and `game_tabs.js` are untouched: `field.js` wraps `gameAfterPaint`, `pbpRefresh` and `pbpFx` at load and
swallows its own errors.

- Ball and arrow glide from the old spot (a long gain hops in an arc); the drive trail grows in the team colour; the
  first-down line slides and locks in; touchdown, field goal, safety, turnover, possession-change and red-zone moments
  (banner, colour wash, end-zone pulse, ghost ball, uprights, crowd twinkle); richer team-coloured end zones; new
  play-by-play rows slide in (30 ms stagger, at most 6) and scoring rows pulse their rail.
- Honest motion: events fire only between two real consecutive snapshots (not after a gap over 90 s, not after a stale
  one, not when live and replay switch). The live dot pulses only while the game is live AND the feed is fresh; stale is
  a grey still dot. Reduced motion, a hidden tab or a stale feed means the final state only; loops pause offscreen.
- Only transform/opacity (WAAPI `translate`/`scale`), no layout shift, taps never delayed, numbers always final.
  Tokens from polish E are not merged yet, so durations use local values.

Tests: `t_field_motion.py` with `fixtures/field_replay.json` (exact values for yard-to-position, first-down line,
event classification, drive trail, glide kind, the animate-or-snap decision).

**Release 150: Live motion (package M2).**

Display only: nothing here reads or changes a price, bet, cap, Pause or rule 8. All of it lives in `watcher/spa/live.js`
(one small block at the end, called once from `renderLive` inside a try/catch) and `watcher/spa/live.css`. Only transform and
opacity animate, on the `--dur-*` tokens, and every block has its own reduced-motion rule.

- **Honest live dot.** The Live dots (hero and on in-play leg chips) pulse with a spreading ring only while the feed is fresh and
  the tab is visible. A stale feed (older than 60 s, network down, live link dropped) turns them grey and still. A hidden tab
  pauses them.
- **Leg hit.** When a leg turns into a win between two real consecutive refreshes, its chip pops once and a green ring spreads
  from it. A leg that turns into a loss only dims once (sober, no shake, no red flash).
- **Combo win and loss.** A combo that just won gets a gold sheen across the row (twice) and its verdict pill pops. A combo that
  just lost fades in grey, nothing else. A combo that first appears already settled is not celebrated.
- **Hot combos.** A pending combo whose real Kalshi offer is 80% or more of what it pays (or one flagged as a moment) gets a slow
  soft sheen while the feed is fresh. At most two rows at once, closest to paying first; estimates never count.
- **First paint.** Leg chips settle in 30 ms apart after their row (first six), on the first paint of the tab only.
- Existing and untouched: number roll on worth-now and the offer (`rollNums`), row stagger, `.fl-up/.fl-down` flashes.

Honest motion: moments fire only between two real snapshots (not after a gap over 90 s, not when the earlier one was stale, not
while hidden, never with reduced motion). Numbers are always final in the DOM.

Tests: `t_live_motion.py` (exact values for the hit/miss/win/loss diff, the gate, and the hot-combo rule).

**Release 150: Motion M3: Games tab, game sheet, Results.**

Display only. Nothing here touches a price, bet, cap, Pause or rule, and nothing fetches. New `watcher/spa/motion3.js` and `motion3.css` (last in their lists) wrap `renderGames`, `renderResults` and `paintGame`; each hook is in try/catch so an error leaves the page as drawn. Only transform and opacity animate, on the `--dur-*` tokens.

- **Honest motion.** A moment fires only between two real consecutive pictures: never on the first paint, after a gap over 90 s, after a stale picture, on a stale feed (page `.old` threshold, 60 s), in a hidden tab, or with reduced motion. Stale or hidden also hides the "+N" chips and pauses running animations.
- **Games tab.** A live score that goes up flips its digits and a "+7" rises off it (green for your side, grey for the other). A win-chance move of 3+ points shows a "+8 pts" chip; 10+ also sweeps a highlight across the bar. The bar is now a transform (`scaleX`, `data-m3b`) that eases from its old value, not a width. A card that just finished gets a win pop or a slow loss dim and keeps a calm tint (win) or dim (loss); spread and total cards are left plain. First paint or skeleton-to-content: cards rise in six at a time, 30 ms apart, and content fades in over a skeleton (the skeleton is never copied, so nothing is on the page twice).
- **Game sheet.** The scoreboard digits flip with a "+N" chip (`data-still` keeps the number roll off them), the win-chance number gets its move chip and a pop on a 10+ point move; first open staggers the KPI tiles and fades the chart in.
- **Results.** Numbers keep the existing roll; a real profit also pops the P/L figure once it has landed. Profit bars grow from their baseline, history rows settle in 30 ms apart, a winning row gets a thin green underline, a loss just fades.
- Tests: `t_motion_m3.py` (pure logic under node: gate, score and chance moves, final tone, diff gating, bar slide, stagger, tone, count text).

**Release 150: Celebrations, pull-to-refresh, boot and page transitions (package M4).**

Display only: nothing here reads or changes a price, bet, cap, Pause or rule 8; it fetches nothing.
New files `watcher/spa/motion4.js` and `motion4.css` (last in the css order, `motion4.js` before `moments.js` in
`MANIFEST.json`); `moments.js` and `boot.js` call into it. `live.js`, `build_cards.js`, `games.*`, `game.*`,
`results.*`, `common.js` and every money or server file are untouched.

- **Wins celebrate.** A big hit gets two confetti bursts (40 then 24 pieces, seeded, three shapes, drift and spin),
  a gold shimmer sweeping the payout, sparks leaving the number, and the label and profit chip rising in turn. A
  combo that wins gets one 32-piece burst; a sale at a real profit gets a small 18-piece burst, sparks off the check,
  and a soft glow on the amount and profit chip.
- **Losses stay sober.** A flat or losing sale gets no confetti and no sparks: a slower, opacity-only fade and a grey
  check or dash, no spring and no colour alarm.
- **Pull to refresh.** A halo ripples while the refresh really runs, the check pops when it lands. If the Mac link is
  down when it ends, the check becomes a grey dash, so the gesture never claims fresh data it did not get.
- **Boot.** The app opens under a brand-mark cover (painted by `<body>` on the first frame, so no white flash). It
  lifts once the first load finishes (held at least 0.45 s, gone by 1.5 s at the latest, and by itself after 2.4 s
  even if the script never runs), and the header settles in. It never blocks a tap.
- **Page transitions.** On a tab change the first six blocks rise 30 ms apart (never on a refresh); the browser's
  cross-fade is a quick fade-out and a rise; the chosen tab pops.
- **Rules kept.** Only transform and opacity (plus glow shadows on small elements), tokens `--dur-*`, `--elev-*`,
  `--ease`, `--out`, `--spring`. Reduced motion gets the final state only (no splash, no confetti, no stagger). Loops
  pause when the page is hidden; confetti is capped at 40 per burst and 64 on screen and removed when done, and
  skipped on a hidden page. `common.js` poll timing (#674) is not touched.

Tests: `t_motion_m4.py` (seeded confetti plan and caps, win/flat/loss tone, burst sizes, the motion gate, the
pull-to-refresh ending and the splash timing).

**Release 150: Polish A: Live / Your Combos (display only).**

Pete: the app is nowhere near Kalshi-level mobile polish. This is the Live tab's share (`watcher/spa/live.js`, new `live.css`
in `MANIFEST.json`, `tests/suite/test_polish_a_ui.py`). No money logic changed: no seller, buyer, threshold, guard or
endpoint is touched; only what is drawn.

- **Auto cash-out off is said once.** `autoNote()` draws one quiet note above Your combos ("Auto cash-out is off. Nothing
  sells on its own; offers below still update." plus a 44px Settings button) when `live.auto_sell === false` and something is
  riding. While it is off, a card hides its "Smart sell - off in Settings" chip (`ssChip`) and the "Take profit / Loss cut" lines
  (`ssLines`). A bet set to "I'll sell it" keeps its chip. With the switch on nothing is hidden and there is no note.
  The engine still sends the same `smart_profit` / `loss_chip` text; the page just does not repeat it.
- **One money rule on Live.** `lm()` (amount) and `lsm()` (signed change) always show cents ("$2.00", "$54.00", "$1,234.50",
  true minus "−$0.37", never "-$0.00"). Every card, single row, the hero, Do now and the settled pill use them, so the numbers in a row
  share decimals. The number roller gets two formats (`'lusd'`, `'labs'`) added to `fmtNum` from `live.js`, so a rolling cell
  does not snap back to `$13` when it animates; `common.js` is untouched (swap to the foundation helper if it lands).
- **Card hierarchy (phone).** Worth now leads (big, with its change on one line, "Offer now" for a real Kalshi offer,
  "Worth now" for an estimate), the chance sits beside it, what it paid and what it pays are the quiet second row, the next
  event line stays under the name. CSS only (`live.css`, grid order); the markup keeps the table order for the desktop table.
- **44px taps** on the filter chips (now one horizontally scrolling row), settled-filter chips, section toggles, the % / $ switch,
  the Smart sell chip, the card's action buttons and the new note's button.
- **No jumps, skeletons not spinners.** First paint shows three card-height skeleton blocks (`liveCardSkel`); asking Kalshi for an
  offer shows a shimmer pill instead of a spinner and the Ask button keeps its width (`.askb`).
- **Not done here (other packages own them):** type/space/radius tokens, shared freshness pill and the shared money helper
  (foundation), section header redesign (`ideas.js`).
- **Tests:** `test_polish_a_ui.py` compares exact strings for `lm`/`lsm`/roller formats, the settled pill, the note (once, off
  only), hidden chip/lines, the labels and numbers of an estimate, real-offer and cashed card, the skeleton and Ask button, and
  at 390px light and dark: one note, no "off in Settings" anywhere, taps >= 44px, worth-now above paid, no sideways scroll.

**Release 150: Polish D: Build and Settings chips, calmer phone Settings (display only).**

Changed (looks only; no setting, value, switch, save or Mac action changes, every control is still reachable):

- The Build league chips, the Build lines-type chips and the Settings sport chips were 32px tall and wrapped to three rows (about 215px above the
  content on Build). They are now one sideways row (`.chips.chrow`, in `build.css`): 44px chips, 8px gap, a 28px fade at the right edge, and the
  chosen chip scrolled into view (`chrowFit()`, scrolls the row only; Build keeps the row's scroll across redraws). Build's chip row went from about 205px to 48px.
- Settings jump chips are 44px tall. On a phone the grid's 32px gap no longer stacks between the title, Mac line, search and chips (`.set{gap:0}`
  under 1100px) and card spacing is 12px (8px when folded).
- A folded Settings section now keeps its one-line summary under the title (ellipsis), next to the existing "N of M on" badge.
- The Mac line, when its status can't be read, is grey (not the red alarm dot) and says "status can't be read right now".
- Not changed here: `app.css` tokens, `common.js`, `motion.css`, `chrome.css`, `haptics.js` (package E). The Settings search, jump chips, folds and
  the Build and Settings skeletons already existed (#212), so nothing was added there. The Knobs card already used 44px chips.
- The chips carry `data-hsw="0"` (no iOS tick switch), like the game tabs and Settings jump chips, so a sideways drag that starts on a chip still scrolls the row.

Tests: `tests/suite/st_polish_d.py` pins the exact CSS and markup values above; `test_settings_scroll` no longer expects switches on the sport chips.

**Release 150: Games tab and game sheet polish (package B, display only).**

- Game cards: one "Your pick" tag in the card header (not on the team row), team names clamp to two lines, scores are tabular and right-aligned, the empty chance row still keeps its height (kept from #664), bet chips stay on one row (two chips, then "+N"), section headers are 44px tall with plain helper text, bet-type chips are 44px.
- States: a loading skeleton (`aria-busy`) while games load, a plain "Games didn't load" card with Try again, and empty states ("No games to watch yet", "No games for this bet type" with Show all games).
- Game sheet: a friendly "This game didn't load" (Try again) or "This game isn't on the board" instead of "Game not found"; tabs are 44px; small labels are at least 11px; numbers are tabular; the buy bar is opaque, pinned, has safe-area padding and a one-line note that the price can differ slightly from the chance above; buy buttons carry a spoken label.
- Not done: a skeleton on tab switch (the tab data is already loaded, the swap is instant). `scoreboard.*` is the Results profit scoreboard (another package) and was left alone.

Tests: `tests/suite/test_games_polish.py`; `test_gamecard_opp`, `test_makeover2` and `t_nomoney_batch5` updated for the new markup.

**Release 150: Results screen polish (display only).**

Changed (no computed number changes, only how they are shown):

- The top tiles are now the profit or loss number first and largest, with "3 settled combos" under it (it used to wrap to three
  lines), then four equal tiles: Return on stake, Best result, Won, Cashed out ("Won - cashed 1 . 1" was cryptic).
- One money format on Results: dollars and cents always (`$9.40`, `$54.00`, `$1,234.50`), a sign only on a profit or loss.
  Win is green and loss is red everywhere, including Return on stake and the history rows.
- History rows lead with the Result, then Paid and Got back in aligned columns. The filter chips, sort menu, Day/Week toggle and
  What's working tabs are 44px tall.
- Loading shows a matching skeleton (one tall tile, four small). With nothing settled the tiles are hidden instead of showing zeros.
- The profit tiles no longer roll their money number (the roll used the old rounding); percent and counts still roll.
- The cut-losses explanation (#570) was already shortened on develop; left as is.

Tests: `tests/suite/test_polish_results.py` (exact strings, 44px, skeleton, empty state).

**Release 151: Check Kalshi lock and Sold cents (#695 item 4; client only).**

Client only (`press.js`, one guard each in `live.js` and `common.js`). Request bodies, endpoints, amounts and cids are unchanged:
Cash out still sends `{a:'go',t}` and Place hedge `{a:'hedgego',t}`.

- When Cash out or Place hedge ends on "Check Kalshi" (lost reply, timeout, non-JSON, a "may or may not" message, or no check mark),
  that ticker is locked for 90 seconds. Reopening Cash out or Place hedge for it (sheet, Live card or combo page) shows the
  "Check Kalshi" card instead of a sheet, and sends nothing. The label has no countdown.
- It unlocks after 90 s (checked when used, no timer), or as soon as a fresh Live read (`load('live', true)`) shows the position
  changed (cost, payout or hedge-done differs from just before the request). A combo merely missing from a read keeps the lock (fail closed).
- Only that ticker locks. A confirmed success or a plain refusal never starts the lock. The old in-flight flag still clears in `finally`.
- The Sold label shows cents ("Sold · $12.50", "Sold · $40.00").

Tests: `test_checkkalshi_lock_ui.py` (new); `test_buttonfeedback_ui.py` clears the lock between cases.

The Live card's Cash out / Hedge buttons look normal while locked; a tap shows the Check Kalshi card (chosen to keep the change small and in one place).

**Release 151: Timing log outside odds.lock (#649; record only).**

- #649: the buy-timing log (record-only) no longer runs inside `panel_settle` or inside panel_loop's `with odds.lock`
  block. The only caller is shadow_loop, right after its `with odds.lock` block is released. Its ledger read is limited to
  the tickers the bets need (read in chunks of 400) instead of the whole ledger. The pl/fees/stake refresh was already
  fixed in #662. No order, size, limit, brake or sale changed. Closes #649.
- #648 and #647 skipped (need Pete's decision, see the comments on each issue).
- Test only: t_sbaccel's 5-hour game lead crossed UTC midnight after 19:00 UTC and failed every evening; the lead now stops at midnight.

**Release 151: In-game field, round 2 (package M5).**

Display only: nothing here reads or changes a price, bet, cap, Pause or rule 8; it fetches nothing. Only
`watcher/spa/field.js` and `field.css` changed (game.js, game_tabs.js, game.css and every money or server file are
untouched; the strip is still drawn by `fieldStrip()` and decorated by `Field.update`). NFL only: the app has no court,
rink or diamond view for basketball, baseball or hockey, so there is nothing to animate there.

- **Ball arc.** A play of 15 yards or more flies in an arc (8 to 20 px high, half a pixel per yard) with a spin, and a
  shadow stays on the grass and shrinks while the ball is high. Shorter plays still slide.
- **Gliding markers.** A thin line-of-scrimmage line sits under the ball; it and the gold first-down marker (now with a
  knob) glide to their new spot instead of jumping. On a change of possession they fade in at the new spot.
- **Possession arrow** swings around (old way for an instant, then the new way) on a turnover or a change of ball.
- **Red zone glow** on the attacked end zone's last 20 yards, and a soft glow in the offence's colour on the end zone
  being attacked. Both are static, and breathe only while the game is live and the feed is fresh.
- **Team end zones**: stripes in the team's alternate colour and a shade toward the outer edge.
- **Scoring burst.** A TD sends 24 seeded particles out of the end zone in the scorer's colour (a field goal 14), with
  the existing wash, banner, ball flight and uprights. **When the other team scores** (the opponent of the pick on this
  game; no pick side on a game total) it is sober: a quiet grey tag, no wash, no crowd, no burst, no end zone pulse (the
  ball still flies so the play is shown). A turnover or change of ball that favours the opponent is grey too.
- **Down-and-distance chip** rolls in: up for the next down, down with a small pop for a new first down, a fade for any
  other change; the ball-spot text slides in.
- **Crowd band** along the bottom of the grass swells twice (team colour) when the win chance moves 4 points or more
  toward the pick between two consecutive fresh snapshots, bigger for a bigger swing (full at 20 points); a swing against
  it is one slow grey dip.
- **Rules kept.** Transform and opacity only, `--elev-1` for the knob. One-shot motion only between two real
  consecutive snapshots (not after a 90 s gap, not while stale, not across live/replay); every loop is under
  `.fxlive`; loops pause when hidden or offscreen (`.fxpaused`); reduced motion gets the final state only.

Tests: `t_field_m5.py` (arc height, pick side and tone, swing, chip change, seeded capped burst, consecutive rule, loop
gating and the sober branch). Existing `t_field_motion.py` and `test_fieldstrip.py` still pass.

**Release 151: Polish round 2 (#695, #697 client side; display and motion only).**

Display and motion only. No buy, sell, size, poll timing or server code changed. `field.js`, `field.css`, `common.js` and `press.js` untouched.

**Audit (390x844 phone, Live, Build, Games, game sheet, Results, Settings) and what changed:**
1. (Dropped) Games cards with no win chance keep their empty chance row on purpose so card heights match (existing page tests require it).
2. Games bet-type chips were clipped sideways; they now scroll with the edge fade (`.chips.scroll`).
3. New `motion5.js`/`motion5.css`: a hairline and soft shadow under the top bar once the page has scrolled (IntersectionObserver on a 1px sentinel; no scroll listener, nothing runs while hidden).
4. Switches (`.tg`): spring on the knob and a stretch while pressed.
5. Number flash: a gain lifts a touch; a loss is a short dim, no glow.
6. Sheets leave faster than they arrive, the backdrop blurs slightly, accordions fade as they fold.
7. The success check pops; segmented buttons ease between states.
8. Full auto rows ("Confidence" and its value) no longer run together (`.mini` gap, right-aligned value).

**#695 fixes:** game motion stops going stale at 20 s like the game feed (`staleLimit` in `motion3.js`, was 60 s); a lost reply on a panel tap says it may or may not have gone through and asks to check; the Sold sheet treats a $0 sale as break-even (neutral, "Closed", no tick or confetti).
**#697 client side:** leg scores escaped in `legTag`; `Motion4` calls guarded; `hedge()` guards a missing combo; dead `off` flag removed from `ssChip`.

**Deferred:** #695 item 4 (keep Cash out / Place hedge locked 90 s after an unknown answer) and the Sold label showing cents: money-request behaviour in `press.js`, needs its own reviewed PR. Left for the field builder: `field.js` stale/hidden items. Not done: `rollNums` hidden-tab gate (in `common.js`), `fbEnd` iOS haptics after an await, #697 server items.

Tests: `t_polish_r2.py`, `t_motion_m3.py` (stale limits).

**Release 151: No-money cleanup, queue batch r6 (timing report and test tightening).**

No-money cleanup from backlog queue 5. No trading code changed.

- `tools/timing_report.py --prod` now asks for up to 1000 rows (`--limit N`, was the 200-row default) and drops only real
  `{"error": ...}` lines instead of any line containing the word "error" (#651 part i).
- `t_timing_log` is tighter: it fails if the buy-path functions it guards are renamed, and checks that `timing_log_pass`
  is called from one place only (#650 part f).
- #650 part g (a stop-loss step UP test) already exists in `t_autopilot_633b`; noted on the issue.
- Skipped: #648, #647, #649 (money paths), #64 and #148 (large screen work in settings.js/build.js, areas under visual polish).

**Release 152: Score pacer counts ESPN 429s as bad reads (#694; display only).**
The score pacer's back-off (8s, doubling to 60s) never started after ESPN 429s. A 429 was saved as an empty board
with a fresh timestamp, so the pacer saw bad, good, bad, good and never reached two bad reads in a row.

- **Fix.** The engine's `fetch_scores` now records whether ESPN hit a 429 or 5xx (404/400 are not back-off reasons) (per thread, `SCORES_TLS`). The
  server pacer counts a read as bad when that flag is false, using a small `score_read_good` helper. The saved board
  is unchanged, so every other reader sees exactly what it saw before.
- **Unchanged.** 4s floor, 36 reads a minute across leagues, engine loop age of 8s. Reads with an explicit `max_age`
  (`_game_over`, `live_side_fair` and every other trading guard) still bypass the pacer entirely and are never slowed.
- **Tests.** `t_server_cadence.py` covers two and more 429s in a row backing off, a real empty 200 staying good, and
  the explicit `max_age` bypass.

**Release 152: Autopilot follow-ups (#645 partly, #682, #683; tighten-only).**
- #645 (partly): the open-slot evidence pre-filter no longer spends room on a bet that would not fit (it records evidence only; buys nothing). Skipped: flooring an old smart.json's stop-loss numbers at the start. It would change live loss-guard values that t_knobs and t_knobpr567 deliberately keep (a league's own value counts) and must match stoploss_params; commented on the issue. Issue stays open.
- #682: the Back to start card fails closed when the exit-knob file is damaged (`_ap_knob_braked(None)` now checks the file on disk), so it no longer shows Reset as allowed. Display only; the write already refused.
- #683: the weak `and ... or` asserts in t_autopilot_drift.py are parenthesised so they check the real condition.
- #665: the note() re-read, the smart-sell league brake on exit-knob resets and the raw caution check were already shipped in #676. Left open: `_event_day_ok` UTC-10h (watch skip counts; changing it would widen what is bought) and the issue stays open.
- Skipped: nothing that loosens a live value or moves money was changed.

**Release 152: Build, Settings and self-tuning motion (package M6; display only).**
Display only: nothing here reads or changes a price, bet, stake, cap, Pause, setting or rule, and it fetches nothing. New files
`watcher/spa/motion6.js` and `motion6.css` (listed last in `MANIFEST.json`) wrap the page's own functions after they run
(`renderBuild`, `renderSettings`, `renderResults`, `pick`, `stkSet`, `setv`, `saved`, `sShow`, `segInd`) and swallow every error, so
the page stays as drawn. Small edits: `build.css` (the confidence meter is a transform now), `build.js` and `build_cards.js`
(`data-m6e` spans around the expected-return and edge numbers). `press.js`, `common.js`, `field.*` and every server or money file are untouched.

- **Build.** Cards spring in (first six, 30 ms apart). Expected-return and edge numbers roll to the new value only between two real
  values: a gain lifts a little in green, a drop only dims (no colour alarm). The confidence meter fills from the left on first paint
  and refills from its old level when it moves. Adding a pick sends a dot flying in an arc to the slip bar, which pops on landing. The
  stake amount ticks up or down with the step, and the stepper buttons press in. Skeletons shimmer by a moving sweep (transform)
  and content fades in after them; empty states ease in.
- **Settings.** Opening or closing a section slides the sections below by FLIP (timed by the measured height, 180 to 420 ms) while the
  opened body fades and rises; skipped while searching. The segmented control's thumb slides by transform. A switch flip sends out a
  ring (green on, grey off). A changed setting's row gets a short colour wash. The Saved label gets a ring and a popping tick; Not saved
  just settles, no shake.
- **Self-tuning cards.** Each change row gets a small arrow in a neutral colour (a step is not a win or a loss) that nudges once when
  first seen; a new change gets a wash. A knob with two or more real changes gets a sparkline of its values that draws in (never drawn
  from fewer than two steps). The Undo chip pops once for each new thing it can undo.
- **Rules kept.** Transform and opacity only, tokens only (`--dur-*`, `--spring`, `--elev-2`, `--s*`). Reduced motion gets the final
  state only. Nothing animates while the page is hidden, and the shimmer pauses (`html.m6hide`). Nothing implies live data when the
  link is down (rolls snap). Wins are celebrated, losses sober.


Tests: `t_motion_m6.py` (exact-value tests of the pure logic under node, css and manifest checks).

**Release 153: Polish round 3 (display only).**
Results, Your Combos, notifications, empty/loading/error states and sheets got the same care as Build and Settings.

- **Pressed and working buttons:** a press is held at least 130 ms so a quick tap still shows; a busy button stays solid with a slow light sweep instead of going grey; summaries, section heads, ghost buttons and the +/- steppers have 44 px hit areas.
- **Empty, error, loading:** empty icons pop in once; the error card is an alert that settles in calmly (no shake); skeleton cards cascade in 30 ms apart.
- **Calm numbers:** numbers no longer roll or flash when the feed is over 60 s old, the link is down or the page is hidden (`calmNow` in `common.js`), so nothing looks live when it is not.
- **Results:** with no scoreboard history but older totals, the scoreboard is one compact line instead of a full hero above the numbers.
- **Live:** the status line (for example tennis "serving") wraps inside its column rather than running under the HOLD pill; the legend and "Change vs paid" bar share one spacing rhythm.

Files: `watcher/spa/polish3.css` (new, in `MANIFEST.json`), `common.js`, `scoreboard.js`. Test: `t_polish_r3.py`. No buy, sell, size or Pause path is touched.

**Release 153: Leftovers (#708, #709 part, #710 part, #717 part, #712 minor; display, wording and test only).**
No order body, amount, sale timing or full-auto limit changed.

- **#712 minor:** the knob-reset refusal in `_ap_reset_why` says "Smart sell's saved numbers file is damaged and needs repair" when the
  knob file can't be read (`_ap_raw_knobs()` false), instead of "own brake is on". Same fail-closed refusal; only the words differ.
- **#708:** the Sold sheet (`moments.js`) has a break-even sentence and shows "Amount unknown" when both amounts are missing.
- **#709:** `liveState` no longer undoes the offscreen pause (`dataset.off`); a game-total pick is sober (no TD cheer for an Under);
  the switch press animates `scaleX` not `width`; `.seg button` no longer transitions `box-shadow`.
- **#710:** Hedge button uses `data-t` and `this.dataset.t`; stray space in the `ssChip` class removed.
- **#717:** `t_polish_r2` compares motion5 to motion6 properly. The idea of `fetch_scores` keeping the last board on a 429/5xx was
  dropped: it changes what the buy/sell gates see, so it needs a decision (filed as its own issue).
- Skipped on purpose: #707 (the lock before-snapshot and server lock change when Cash out/Hedge taps are allowed), dimming
  locked buttons (#710), the #645 pre-filter test and the motion6 items (#717). Left for the field builder: the truncated folded
  note in this file about `field.js` stale/hidden items.
- Tests: `t_leftovers_r153.py`, `t_polish_r2.py`, `t_server_cadence.py`.

**Release 153: Backlog round 154 (#697, #681, #684, #695 leftovers; display, wording, log and test only).**
No order body, amount, sale timing or full-auto limit changed.

- **#697:** `ScorePacer` counts are now under a lock. The Build loop reads live scores longest-unread league first, so the 36/min
  ceiling does not always starve the same league (default-age reads only; every trading guard still passes an explicit max_age
  straight through). The "Faster server cadence" paragraph above carries the matching wording change about Kalshi reads.
- **#681/#684:** the Full auto card says why it stopped buying under the $2 minimum of loss room ("Taking a breather ..."). The view
  carries `loss_room` and `loss_room_min` for display only; buying still calls `_fa_loss_room` itself. `timing_log_pass` skips one
  bad older panel row instead of ending the fee-share count. A test pins `FA_LOSS_MARGIN >= 0.10`.
- **#695:** field motion goes still at `GAME_STALE_S` (20 s) for the game feed (item 1). Items 2, 3 and 5 were already done
  (#703, #709); item 4 skipped as told.
- **#697 already done:** `legTag` escapes, `soldSheet`/`bigWin` guard `Motion4`, `hedge()` guards a missing combo.
- Not done (needs money review or a decision): #697 tick publish under `alock` (watch tap latency; no change made); #676 hold dropped when
  the full-auto file is unreadable (full-auto hold); #681 sim check strengthening and counting open bets from earlier days /
  manual Kalshi bets in the loss room (full-auto limit: `_fa_loss_room` and the open_stake sum); `press.js` fbEnd haptics after an await
  (haptics are off for Pete; no-op).
- Tests: `t_backlog_r154.py`.

**Release 153: Live tab and Your Combos list motion (package M7; display only).**
Adds `watcher/spa/motion7.js` and `motion7.css` (listed after `motion6` in `MANIFEST.json`).
No buy, sell, hedge, amount, cap or Pause logic is touched; `press.js` is untouched and `api` is never wrapped.

What Pete sees on the Live tab and the Riding list, between two real fetches only:
- **Rows move**: a combo that changed place slides to its new spot; a new combo fades in; the rest wait while a settled one finishes.
- **A won combo**: the row stays a moment, the payout pill settles with a soft pop, a few green dots rise, then it lifts away. Calm; the existing confetti in `moments.js` is unchanged.
- **A lost combo**: the row greys and sinks slowly. No colour, no dots, no confetti.
- **Cashed out**: a short settle, then away.
- **Legs**: a hit pops its check, a leg taking the lead settles green with a short pop, a miss or falling behind only dims (never an alarm).
- **Worth now**: a small chip (+$0.50 green, a drop in calm grey) rises by the number when it moves by 10 cents and 2%.
- **Games you need**: the score pops when it changes.
- **Updating bar**: a thin sweep under the top bar when a tab's fetch takes over 700 ms (never with the network down).
- **Lists** crossfade when the filter changes and settle in on first paint after a skeleton.

Honest motion: nothing plays after a gap over 90 s, when the earlier picture was stale, on a tap, filter or open, while the page is hidden
or in reduced motion; cues that imply live data also stop when the feed is stale. After a gap the Live number memory is dropped so numbers
show the new value without a roll. Only transform and opacity (plus a grey filter on a loss) animate, on the `--dur-*` tokens.

Settled-row ghosts live in `#m7gl`, outside `#main`, so the page's repaints cannot wipe them. Effects are kept in `S.m7` with an expiry
and put back after each repaint.

Tests: `t_motion_m7.py` (pure logic under node, css and manifest checks). `t_motion_m6.py` manifest assertion loosened to allow motion7.

**Release 153: Test only: t_sbaccel no longer fails in the 00:00-05:00 UTC window.**
`t_sbaccel` built its fake spread event's date from the UTC date of the game's start. The engine's rule (`_event_day_ok`, #482) is the start minus 10 hours. The two only agree when the start falls at 10:00 UTC or later. The test now builds the date with the engine's own rule and uses a plain 5 hour lead, so it passes at any time of day. No engine code changed.

**Release 154: Autopilot step 8, buy-timing suggestion (propose only; issues #8, #145).**
Steps 5 to 7 were already in `AP_REG` with tests (`t_autopilot_borrow`, `t_autopilot_share`, `t_autopilot_stake`); step 8 had only the record-only timing log (`timing_log`, `tools/timing_report.py`). This adds its first piece, as a suggestion only.

`ap_timing_proposal(st, now)` (beside `fal_view`) reads the real full-auto rows of `timing_log` (won/lost, net dollars after fees, `pl_real` else `pl`, last 120 days) and, per hours-before-start window (`lt1h`, `1-6h`, `6-24h`, `24h+`), applies the shared gate's pieces (not `ap_gate` itself, which is tied to an AP_REG record's bounds and `min_n`; this has no value to move): at least `FAL_TIMING["min_n"]` (40) bets, losing money, `knob_evidence` (older 70% picks, newest 30% must agree) and a bootstrap low end above zero (`_guard_bootstrap`). It also waits until the timing data spans `FAL_TIMING["min_days"]` (42 days). States: `collecting`, `none`, `proposal`, `unreadable` (any error or bad number: no suggestion).

`fal_tick` saves the result in the autopilot's lessons status (`lessons.timing`); `fal_view` returns it as `timing`; the full-auto card (`watcher/spa/fullauto.js`) shows one plain line ("Buy timing suggestion (nothing was changed): ..."). The save re-reads the raw full-auto file (`_ap_raw_fa`, #665) and writes nothing when it is unreadable or autopilot is off.

**It changes nothing.** It is not an `AP_REG` record, so nothing steps, clamps, undoes or freezes it; no buy, size, skip or cap path reads it (the test counts the callers); it can only ever say "skip a window", never loosen. Pause, the Pi, rule 8 and Pete's limits ($300 bankroll, $30 daily cap, 15 open, $20 daily loss) are untouched. A real skip-only step is a later PR for Pete's decision.

Tests: `t_autopilot_timing.py`.

**Release 154: Smart Sell sale bar, learns from finished sales (RECORD-ONLY / PROPOSE-ONLY; no sale, price, timing or cap changes). SUPERSEDED: the sale bar went LIVE in release 157 (`SALEBAR_LIVE = True`, issue #720); read the Release 157 blocks for the current behaviour. The text below is the history of how it started.**
Smart Sell's weekly stepper (`knob_tune`) judges by replay and had no memory of how each real sale did against holding. `sell_bar_tick(now)` (called from `knob_pass` after `knob_tune`, own try/except, a no-op on the Pi, about daily with a per-league one-week rule) takes the last 120 days of automatic sales whose bets have settled (`_sbar_rows`: sold net of the sell fee via `knob_sale_expect`, expected hold at the time, and what holding really paid). Per league it proposes a "minimum sale margin": skip a sale whose net offer is under BAR x what holding was expected to pay. Start 0 (every sale passes), clamp 0 to 1, step 0.1.

Behaviours copied from the autopilot but kept OUT of `AP_REG` (a bad value can never stop a buy-side step, and the autopilot never loads or applies it): the shared evidence gate in net dollars after fees (oldest 70% picks the step, newest 30% must agree, bootstrap low end above zero, minimum 20 sales; `_sbar_gate` mirrors `ap_gate`); one small step a week per league; loosening never while `ap_brake_cautious(fa_state())` (unreadable = cautious); a tighter step that the next week's data shows lost money is put back; Undo (`sell_bar_undo`, back one step and held 14 days, `AP_HOLD`); freeze (`sell_bar_freeze`); a change log (last 30) on the Results card; unreadable data or any error means no step and no write.

Where: state file `combo_sellbar.json` (git-ignored by `combo_*.json`; `file_lock` + `save_json(strict=True)`), the only thing written. Results payload `analytics()["sell_bar"]`; the Results scoreboard shows "Smart Sell would change (record only, nothing sells differently)" (`pbBar` in `watcher/spa/scoreboard.js`). The scoreboard subtitle now says the all-time number is "after Kalshi's selling fee".

Honest limits: a skipped sale is scored as held to the end, but smart sell might have sold later; `sell_log` holds only sold bets (not declined offers); about 60 sales in total means most leagues will say "not enough evidence" for a while; combos without a ledger row use fee 0 (the RFQ fee is unverified) and held has no settlement fee. Going live (a sale reading the bar) needs Pete's opt-in and a minutes-left and lead-size record in `sell_log` first.

Never touches: Pause, `can_trade`, the Pi, rule 8, the caps, `exit_policy`, `autosell_pass`, `single_sell_reason`, `knob_live_value`, `smart_params`, `AP_REG`. Tests: `t_sellbar.py`.

**Release 154: Polish round 4 (tab bar, Results, toasts, empty states, skeletons; display only).**
New `watcher/spa/polish4.css` (listed after `motion7.css` in `MANIFEST.json`), plus two small edits in `common.js`. Transform and opacity only, tokens only (`--t-*`, `--s*`, `--r-*`, `--dur-*`, `--elev-*`), one `prefers-reduced-motion` block that switches every new transition and animation off. `press.js` is untouched.

- **Bottom tab bar.** The active-tab bar never slid: `chrome()` rebuilt `#tabbar.innerHTML` on every screen change, and `segInd()` moved it with `left`/`width`. `chrome()` now keeps the buttons (only toggles `.on`; rebuilds only if the tab count changes) and `segInd()` sets `transform: translateX(...)`, so the bar springs from tab to tab (first placement instant). A press shows a soft pill behind the icon on the first frame (`:active` and `.prs`).
- **Results.** The profit tile gets a soft green or red wash and `--elev-1`; a pressed history row shows a 3px accent edge; filter chips, Day/Week, sort buttons sink when pressed; verdict pills pop in with a stagger after the screen arrives (`main.arrived` only).
- **Notifications.** The in-app notification is the toast (settings rows are Settings > Notifications). Toasts lift on `--elev-2`, leave faster than they arrive, a good one gets a green hairline, a tappable one sinks under a thumb.
- **Empty states and skeletons.** An empty block eases up once on arrival; the Results answer skeleton and Settings skeleton get the shared `m6sweep` highlight (paused when hidden) and skeleton blocks cascade in with `p3rise`.

Tests: `t_polish_r4.py`.

**Release 154: Delight nits (#726) and backlog sweep r155 (#726 items 3-4, #664; display only).**
No buy, sell, hedge, amount or money logic changed; `press.js` untouched.

- **Status line vs HOLD.** A live row whose score just changed (`.trow.burst`) popped its digits on an inline-block that ran under the HOLD pill; it is now a block that wraps inside its column (`polish3.css`).
- **Win ghost not clipped.** The settled-row ghost (`motion7.js` `makeGhost`) now uses `min-height`, so the new pill cannot cut off the PAID/PAYS row.
- **Error card announced once.** `errCard` (`common.js`) puts `role="alert"` on only the first draw of a given message per screen (`S.errSaid`); Try again or a new message announces again.
- **Loss ghost** on Live says "Lost" (was "Out") with no old greyed worth-now; a leg hit no longer buzzes by itself (a haptic belongs to a tap); `settings.css` `.fa .fal label` uses `--mute` (it named an undefined `--muted`). #664 is fully done; #726 items 1, 2 and 5 stay open.
- Found already fixed on develop: #708, #683, #710, #651.

Tests: `t_nits_726.py`, `t_backlog_r155.py`.

**Release 155: Full-auto badge on bets (display only).**
A small "Auto" chip (robot glyph, tooltip and screen-reader label "Bought by full auto") marks bets full auto bought: Live rows (singles and combos), the combo page, and Results history rows (and the by-bar list's rows). It reuses the bet-wording files (`betlabel.js` `faChip`, `betlabel.css` `.fa`), has a fixed pill size like the "You, on Kalshi" chip, and follows the design tokens in dark and light.

Nothing new is recorded and no purchase code is touched. Full auto already writes the ids it chose into `combo_fullauto.json`'s ledger (`bets`, keyed `day|id`) before approving. `fa_bought_tickers()` (engine, just above `_fa_stamp`) walks the real panel rows, follows `swap_of` chains (a bet swapped in for a full-auto bet is full auto's), and returns the market tickers of bets that were actually bought (`state == "bought"`). A market that also has a bought bet that is not full auto's is left unmarked, so a hand-bought bet is never labelled. Bets bought before the ledger existed, or with an unreadable ledger, get no chip (never guessed). Kept 30 s; never raises; writes nothing. The watcher puts the list in the Live payload and in `/app/api/results` as `fa` (`fa_tickers()` in `combo_watcher.py`); the page marks a row when its ticker is in it. Not done: push notifications and the closed-bet detail page header chip. Never touches buying, sizing, timing, selling, Pause, caps, rule 8 or any order.

Tests: `t_fa_badge.py`, `test_fa_badge_ui.py`.

**Release 155: Full auto card, "what I learned" notes (display only).**
Under each change in the card's log, one plain line says what the change has done in real dollars. A weekly line sits above the log: "This week I made N changes; since the M I can measure, net $X after fees. Early numbers, they can flip."

- **Settings steps and kept notes.** The dollars are the bets that step changed since it was made, from the same per-bet numbers the gate already computes (`_fal_ds`, `post` = bets after the step with a real change, same `KNOB_EPS`). Under `KNOB_HOLD_MIN` (3) bets it says "Too early to tell" and shows no dollars. A "kept" entry uses the numbers it saved. Put-backs, no-change and other lines get no note.
- **Smart Sell steps** reuse the full-auto result `ap_knob_entries` already shows. It is every full-auto bet since the step, not only the ones the step touched, and the note says so. Under `AP_KNOB_REVIEW_MIN` (5) bets: "Too early to tell".
- **Weekly line.** Counts the changes of the last 7 days; only settings steps with 3+ measured bets add dollars (Smart Sell's figure is counted but not summed).
- **Honest by construction.** A record that can't be read says "Couldn't check how this change has done just now." A damaged saved state never raises and never invents a number. Bets are named bets, never "Combo N".
- **Display only.** `fal_view` returns `log_notes` (parallel to `log`, which is unchanged) and `week`; `fullauto.js` draws them. Per-record loads are cached in memory for 5 minutes (`_FAL_NOTE_CACHE`). Nothing is written to any state file, and no buy, size, skip, cap or step decision reads any of it (the test counts the references). Pause, the Pi, rule 8 and Pete's limits are untouched.

Tests: `t_learned_note.py`.

**Release 155: Smart Sell decline log (RECORD-ONLY; nothing reads it to decide any sell, hedge, buy or full-auto step). Note: the log itself stays record-only, but the sale bar and hedge raise that sit beside it are LIVE since release 157 (#720); any "HEDGE_RAISE_LIVE stays False" wording below is superseded.**
It gives later, separately approved work (the sale bar going live) the missing half of the record.

- `sell_log` (history file) gets two nullable columns, `mins_left` (minutes of game left, from the sport's period length and the cached score's share left) and `lead` (the pick side's score minus the opponent's), written beside every sale after the normal insert. Older files are migrated with `alter table`; old rows stay NULL. A failure writing them never touches the sale row. Combos use the live leg with least time left.
- Offers Smart Sell declined go in a separate file, `combo_sell_declined.json` (git-ignored by `combo_*.json`): `smart_sell_singles` records a hold where a bid existed and no rule fired, and `log_decision` records every "skipped" decision that carried an offer. Row: time, ticker, kind, offer, cost, chance, why, `mins_left`, `lead`. Combo holds with no reason are not recorded.
- Bounded: one row per bet per 5 minutes (`SELLDEC["gap"]`), at most 300 rows, rows older than 30 days dropped.
- Safe: scores already in memory only (no network); the write is wrapped in try/except; its own short lock is never held while an order is placed. A saved file that cannot be read is left exactly as it is and nothing is written over it (`_sell_declined_raw`, the #665 pattern).
- Consumer: `sell_declined_view()` in `analytics()["sell_declined"]` only (count and last 5 rows).

Test: `t_selldecline.py`.

**Release 155: Results wording and stale roadmap lines (display and docs only).**
On the Results page (`watcher/spa/results.js`): the paper card is titled "Practice auto-trading" (was "Shadow auto-trading") and still carries the "paper" tag; the Smart Buy preview line says "skipping saved $X" (was "shadow saved $X"; `test_analytics.py` pins the new words); the Bet types / Sports tables head their last column "Vs close" (was "CLV"), and the sentence above the table says "Vs close" too. No number, rule or money path changed.

**Release 155: Build page and Settings motion leftovers (display only; #652, #717).**
- **#652 fair-chance bars:** the thin bar under each Build pick (`.mrow .pickbtn::after`, width = fair chance) was green for every pick. A pick under 50% now gets the `lo` class (`build.js`) and a quiet grey bar (`build.css`); 50% and up stays green, a picked leg stays the accent colour. Colour only.
- **#717 motion6 minors:** the Saved line builds its text as a text node (no `innerHTML` from a message); ticker, stake key and setting key selectors go through `cssEsc` (`CSS.escape` with a fallback); the shimmer pause (`m6hide`) is also set at install; a number lift inside an accent button keeps the button's colour. Left alone: the #717 items that touch the score board or the autopilot (money gate), and the #695 items in `press.js`.

Tests: `t_polish_r157.py`; `t_motion_m6.py` and `t_polish_r2.py` still pass.

**Release 155: Delight nits from the release 154 review, backlog sweep r156 (display only).**
- The Smart Sell change log on the profit scoreboard shows its steps as percents ("0% to 2%", a half-point step shows "0.5%") instead of raw decimals.
- A league you paused reads "paused by you" instead of "frozen" (scoreboard card, full-auto card, Back to start sheet). Internal field names are unchanged. The green success toast's outline uses the app's `--ink` colour so it shows in dark and light mode. Test: `t_delight_nits_664.py` (its reset-sheet check expects "You paused it").
- The panel Approve and Add sheets said "Checking with Kalshi" for an unknown outcome; they now say "Check Kalshi" like every other buy flow (#695 note). Test: `t_backlog_r156.py`.
- Found already done and closed with evidence: #726, #664, #709, #438, #439, #435, #456, #196, #195, #213, #283, #290, #304, #307, #313. Still open on purpose: #695 (win-chance bar glide not gated on stale, focus-ring clip), #112, #281 (needs a device).

**Release 155: Error card no longer re-renders on every failed background poll (display only).**
When a screen could not load, the background poll (every ~5 s) failed again and `load()` re-rendered the identical error card each time, replacing its DOM, replaying its 200 ms settle-in and detaching the Try again button. `load()` (in `common.js`) now re-renders on a failure only when the message changed or the card is not on screen, and `warm()` (called at the start of every `load()`) repaints only when it just put a saved copy on screen. Successful loads still always render. `press.js` is untouched. `test_makeover3` (failed about 1 run in 3 with "element was detached from the DOM") now passes reliably. Also: adding a "New since you approved" extra now repaints the build screen itself right after the Added tick (it used to ride on a repaint inside `load()` that the deflake removed; found by `test_addonce_ui`).

**Release 156: Wording, quiet stale note, bold-flag and real-screen test (display only; #754, #755, #756).**
- **One word for the per-setting control (#754).** The Autopilot buttons said "Freeze this / Unfreeze this" while the rest of the card says "paused by you". They now say "Pause this / Resume this" (aria-labels "Pause <name>" / "Resume <name>"); the Back to start sheet says "Paused settings". Internal names (`faFreeze`, `autopilot_freeze`, `frozen`) are unchanged.
- **One label for an unknown outcome (#754).** Sheets and toasts in the web app said "Check Kalshi" in the title and "Check Live" in the body. Every client string (`checkLive` default title, build.js, ideas.js, longshots.js, press.js, sell_single.js, buy_straight.js) now says "Check Kalshi". Strings that come from the Mac (nfl_combo_planner.py) are untouched.
- **What-I-learned line (#754).** "since the 2 I can measure" now reads "I can measure 2 of them so far: net $X after fees."
- **Quiet stale note (#755).** When a refresh (`load`) fails but the screen keeps its last drawing, `staleNote()` shows "Showing the last update. It could not refresh just now, and it will try again." at the top of the screen (`#stalenote`, `role=status`). A good refresh removes it. The "Couldn't load this screen" card for a screen with nothing drawn is unchanged.
- **Weekly line bold from a flag (#756).** `fal_view` returns `week_quiet` (true for the no-changes week); `faLessons` uses it, and falls back to the old "made no changes" text match when the flag is absent.
- **Test placement (#756).** `test_fa_badge_ui.py` now injects the Full auto card data into the real Results and Settings screens and checks the card there, plus the new buttons and the stale note.

Tests: `test_fa_badge_ui.py`, `t_learned_note.py`, `t_nomoney_f.py`, `test_newversion.py`. Nothing in buying, selling or sizing changed.

**Release 156: Log why the Kalshi account read failed (#757, #759; diagnostic only).**
- When the Kalshi account read fails, the real reason is now written to the watcher log: "slow down" (429), "Kalshi said 5xx", or the error type, plus which of the four reads failed (fills, settlements, positions, balance). Before, only the generic fail-closed lines appeared.
- Written once per 10 minutes per place (spending-cap check, which also covers standing orders and killer deals; panel sizing) and reason. Only the reason and the read's name are logged, never a key or header.
- Nothing else changed: no retries, same caches and cap read age, same messages, and a failed read still stops buying and sizing exactly as before. The logging can never raise.

Tests: `tests/suite/t_read_fail_log.py`.

**Release 157: Sale bar and hedge cap raise go LIVE (Pete's opt-in; issue #720, with #750, #751, #752, #735, #769).**
`SALEBAR_LIVE = True` and `HEDGE_RAISE_LIVE = True`. Both sit under the #228 self-tuning opt-in and the shared evidence rule (small steps, outer bounds, undo and freeze, fail closed). Pete's one-time limits, Pause, the Pi, rule 8, the daily cap, the loss limit and bankroll are untouched; the bar only stops sales and the hedge change only blocks cap raises. Nothing new moves money.

- **Sale bar** (`salebar_blocks`, called in `auto_sell_now` for combos and in the singles pass before the daily-cap check; `sell_bar_tick`, called from `knob_pass`, writes only `combo_sellbar.json`). Per league, the least share of the expected hold value a Smart Sell exit must get. 20+ finished sales in a league showing that cheap sales then turned out wrong (holding paid more, after fees) steps the bar up one small step (one step a week per league, never above 100%); evidence that it stops sales that were right steps it down (never below 0%, the start = no bar). A sale under its league's bar is skipped and logged ("sale bar: this sale gets X% of what holding was expected to pay, under <league>'s Y% bar"). Stricter only: it can stop a Smart Sell exit, never cause or enlarge one. Never blocked: protective or chosen exits (`SBAR_PROTECTIVE`: cut loss, take profit, lock in, plan; only Smart Sell's own "smart" and "smart sell more" can be skipped), a frozen league, the Pi, and any doubt (damaged or unreadable bar file, a sale record with no chance, any error), because stopping an exit on a bad file could trap money.
- **The bar can come back down.** Each skipped sale lands in the `sell_decline` table under its own tag `sale_bar`; the bar reads those back (`_sbar_declined_rows`: only its tag, won or lost, scored; a bet skipped again counts once, a bet later sold anyway counts as the real sale; an unreadable table means no step). Loosening (one step, once a week per league, never while the full-auto brake is cautious) uses `_sbar_gate` (the 70/30 split, bootstrap above 0, 20 real sales; a copy of `ap_gate`'s body because `ap_gate` needs an `AP_REG` entry and the registry stays as it was). A step up is re-scored a week later: if at least 3 sales it skipped in the added band did net worse than selling, it goes back to the earlier number (not held up by the same-week rule).
- **One setting moves per league per week:** the sale bar and the live exit numbers never step in the same league in the same week (`sell_bar_tick` waits if the league's, its sport's or the "all" exit group stepped live in the last 7 days; `knob_tune` drops its live step for a group if the bar stepped in a league that group covers, `sbar_moved_week`). Pete's undo and the brake are not held up. Controls (Settings, sale-bar card): undo (back to the start, held 14 days) and freeze per league. `sell_bar_view` says `live: true`.
- **Honest hedge scoring and the cap raise.** `knob_cap_step` may raise the auto-hedge cap ($100 default) $10 at a time up to the $150 ceiling (never lowering Pete's own value; the brake still gives back a raise). A raise now ALSO needs the real record: `hedge_honest_rows` joins every placed hedge (`combo_hedges.json`, not marked "check") to Kalshi's ledger (fees and the hedge's cost counted) and compares what combo plus hedge really netted with selling the combo at the whole cash-out offer (`hedge_seen`). It needs at least 8 finished hedges (`HEDGE_HONEST_MIN`) and a total above zero; an honest loss, too few, or anything unreadable means no raise (fail closed). Unsettled or unmatched hedges are counted as skipped, never guessed. `combo_hedges.json` keeps no placement time, so each hedge is compared with the best offer ever recorded for its combo, which can only make the sale look better, so the join never makes a raise easier. Shown in Results analytics as `hedge_honest` (`hedge_honest_view`).
- **Off switches:** `SALEBAR_LIVE = False` (the bar only records what it would change) and `HEDGE_RAISE_LIVE = False` (the raise is only noted as "would step" and the honest record is not consulted); each needs an update install and a Mac watcher restart.
- Known limit: the bar check runs before the daily-cap and below-cost checks on the combo path, so a skipped sale might also have been skipped for those reasons; its score then says "selling would have won/lost" for a sale that would not have happened anyway. Tightening and loosening read it the same way, so this slows rather than breaks the loop.
- Tests: `t_salebar_hedge_live.py`, `t_sellbar.py`, `t_sellbar_loosen.py`, `t_selldecline.py`, `t_knobpr567.py` (new defaults).

**Release 157: Declined sales: reasons, batching, and what holding really paid (record only; #750, #751, #752, #735).**
Smart Sell keeps an honest record of the offers it turned down and, after the game, writes down what holding paid against the offer. Only the sale bar (above) reads it; no other sell, hedge or buy decision does.
- **Reason tags** (`sell_decline_tag`, `DECL_TAGS`): three are a real "no" (`below_cost`, `below_line`, `no_rule`); pauses are tagged but never counted as a no (`daily_cap`, `too_small`, `retry_guard`, `estimate_only`, `manual_tap`, `unreadable`, `gone`, `waiting`); unlisted words are `other`; the sale bar's own skips carry `sale_bar`.
- **#751 fix:** in the single-bet hold branch of `smart_sell_singles` the offer maths for the log sits in a try/except, so a bad number in a log can never skip a bet's sale check; the note carries `pays` (contracts).
- **#752 batching:** `sell_declined_note` no longer rewrites the file per decline: the once-per-gap check and the mark are made under one lock (`SELLDEC["lock"]`), declines wait in a bounded list (`SELLDEC["buf"]`, 500) and `sell_declined_flush` writes them in one pass at most every 30 s. A file that can't be read is never rewritten (#665 pattern).
- **What holding paid:** history table `sell_decline` (kept 90 days, 20,000 rows). `sell_decline_settle` runs at the end of `sale_outcomes` (existing 10-minute pass, no new loop): each unsettled row older than 10 minutes and under 60 days is read from Kalshi's public `/markets` results (up to 200 markets, 50 a call, no key) and gets `outcome`, `held_payout` and `delta` (held payout minus the declined offer; above 0 = declining was right). A failed read waits; void markets get no dollars.
- **Shown:** `analytics()["sell_declined"]["summary"]` (`sell_declined_summary`) feeds the Smart Sell card on the profit scoreboard (`pbDecl` in `watcher/spa/scoreboard.js`), only real finished declines scored. From the dev Mac: `tools/read_prod_logs.py --source db --table sell_decline --since <unix>` or a read-only `--sql`.
- Tests: `t_selldecline.py`.

**Release 157: Autopilot step 8: buy timing, skip only, ON by default (#145, #8; Pete's opt-in).**
`TIMING_LIVE = True`: autopilot may stop full auto from buying in a bad hours-before-start window, but does nothing until the data proves a window loses money. Skip-only and fail-open for the buyer (it can only remove a chosen bet); on unreadable data nothing is approved that pass.
- **Setting:** `timing`, one value per window (`timing:lt1h`, `timing:1-6h`, `timing:6-24h`, `timing:24h+`): 0 = buy as usual (start), 1 = skip full auto's buys in that window. "live" and unknown windows can never be skipped or saved. Split names (`<1h`, `Under 1h`, `0-1h`) merge before counting (`_TIMING_ALIAS`).
- **Evidence (shared gate, nothing new, `FAL_TIMING`):** full auto's own real settled bets in that window lost net after fees; the data spans 42 days (`min_days`), at least 40 bets (`min_n`), the older 70% lost, the newest 30% agree, and the bootstrap range clears zero. One window per step, one step per setting a week. Pete's own bets and paper bets are never judged; an unreadable timing row means no step that week. The closing-line value path (`_fal_clv_for`) gives a window no evidence (its rows carry no hours-before-start window).
- **The skip:** `fa_timing_skip` runs in full auto's buy pass (step 8) after bets are chosen and sized, just before the day's panel row is written. It only REMOVES a chosen bet: other bets keep their stakes, nothing is added, no cap, slot or bankroll is freed, no price or freshness rule moves. A bet with an unknown start or already under way is never skipped. Saved autopilot values unreadable: nothing approved that pass (logged). Autopilot off or Pete's full-auto switch off: no change.
- **A skip is not a delay:** each skipped bet is recorded for the panel day (`timing_skips`, key `<day>|<id>`); `_fa_candidates` leaves those ids out, so a skipped draft can't return as an extra in a later window that day. If the record can't be written or read, nothing is approved that pass. A new panel day starts clean. A bet in a skipped window is no longer fed to the open-slot skip evidence (`fa_slot_skips`).
- **A skipped window can earn its way back:** each skipped bet is tracked on paper; once every leg is settled (`timing_skip_settle`, run in the autopilot tick) it gets a held-to-the-end result after fees and joins the window's evidence in `_timing_load`; the shared gate judges loosening 1 to 0 on the same 42 day / 40 bet / 70-30 / bootstrap rule. Known limit: paper rows are held-to-end results while real rows use `pl_real`, so it is a fair read, not an exact one.
- **Log, undo, freeze:** the step writes a plain-English line with dollars, shows as a "buy timing" learned line on the card, and each skipped buy logs "full auto skipped a $X buy ...". `Undo`, `Freeze` (`timing:<window>` or `timing`) and `Reset` work as for every setting. The weekly "thin" review does not revert it (a skipped window produces no bets to judge).
- **Off:** `TIMING_LIVE = False` is a true no-op (nothing registered, `fa_timing_skip` returns its input, a leftover `timing:*` value is ignored). Pause, the caps and rule 8 untouched; no new order code. Tests: `t_autopilot_timing_skip.py`, `t_autopilot_timing.py`.

**Release 157: Autopilot learns from the bets it skipped: the skip filter (`skipfilter`; stricter only).**
It can only make full auto buy FEWER bets; Pause, rule 8, `can_trade()` and the Pi are untouched. Until now autopilot only judged bets it bought; the Smart Buy gate's skipped slots were measured on paper but nothing learned from them (in the data behind this, 114 skipped slots would have lost $124.98 and 5 both-sides blocks $19.03).
- New per-league `AP_REG` setting `skipfilter`, a level 0 to 4 (start 0 = no extra bar). Level n makes `fal_filter` leave out a bet whose expected dollars on a $5 reference (`_sb_sim`, net of fees) are under the Smart Buy dial's bar for level n (-$0.20, -$0.10, $0.00, +$0.10). A candidate whose simulation can't be read is also left out (fail closed). `fal_filter` still only removes items. At level 0 (every league at start) nothing changes.
- **Tighten** one level when that league's skipped slots, scored on what they would have returned net of fees, show the extra bar would have saved money and the shared gate passes: at least 20 rows (`FAL_SKIPF["min_n"]`), older 70% picks, newest 30% agree, bootstrap low end above zero. **Loosen** one level only when the slots the lower bar would let through would have net MADE money by the same rule; never below 0; a saved value outside 0 to 4 or not whole is unreadable (held). One step per setting per week and `AP_WEEK_MAX`; never tightened the same week as the Smart Buy dial (`AP_EXCL` pairs `skipfilter` with `sbev`); loosening blocked while the brake is cautious and after an Undo (14-day hold). Freeze and Undo as usual. The log line carries dollars; both-sides blocks (`expo_pos.blocked='both_sides'`) are context only.
- **Read:** `sb_paper` rows with `role='skip'`, excluding `source='backfill'`; dollars are their `plain` column (the $5 hold-to-settle result net of fees); `outcome` is 0 by design for skips and is not used. It is a proxy (the same candidates' expected dollars, i.e. the dollars the bar would have kept out). The loader is `_fal_load`, record `skipfilter`.
- **Void labelling:** `fa_slot_settle(now, limit=300)` labels a full-auto slot row with no result after 14 days (`FA_SLOT_VOID`) `outcome='void'`; the open-bet limit's loader counts only `won`/`lost` rows with a number, so a void row is never evidence (it can only thin that evidence). Tests: `t_autopilot_skipfilter.py`; `t_autopilot.py` registry list now has eight settings.

**Release 157: Full auto learns faster: closing-line value, thin-league borrowing, tighten fast (stricter only; CLV counts as evidence for tightening and ships enabled).**
None of these makes full auto spend more, bet bigger, hold more open bets or bar less, and none moves loosening. Unchanged: outer bounds, one step per setting at a time, undo, freeze, "no loosening while cautious", max 2 loosening moves a week, the 14-day slow loosening of risky settings, fail closed, Pause, the Pi, rule 8, every cap.
1. **Closing-line value (CLV) can pass a tightening early:** `ap_gate(..., clv=...)`. When Kalshi's price clearly moves against a league's real full-auto buys (`FAL_CLV`: 30+ fresh buys, mean at or under -2%, 2+ standard errors below zero, newest 30% also negative; `fal_clv_negative`), a step that SKIPS more bets passes without the full 2%-of-stake gain bar, but only if the bootstrap low end is still above zero, the older bets are enough and the newest 30% don't contradict. The log line says so. Loosening and non-tightening steps are judged as before; CLV is never used on borrowed evidence; unreadable timing data means no CLV evidence. A weekly CLV log entry and a CLV line on the card.
2. **Thin leagues borrow for tightening (combo bar and Smart Buy bar):** a league under its own sample minimum judges a tightening on its own bets at weight n/(n+30) plus the other leagues at the rest (`_fal_shrunk`; with no bets of its own it is the group exactly, as before). A borrowed tightening never goes past +1.5 for a combo bar or 2 levels for a Smart Buy bar, through the same gate (bootstrap and holdout). Loosening never borrows (the only borrowed loosening is the old timed ease-back of a borrowed combo bar). Unreadable group data means no step.
3. **(Superseded by #189: no calendar pacing, `FAL_FAST` is gone.)** A tightening may step again after a day (`FAL_FAST["tight_day"]` = 86400): for a setting whose last step was already judged, a candidate that tightens and passes the full gate (bootstrap above zero, newest 30% agreeing, the stepper's 20+ new results) may apply once the last step is a day old; loosening still waits the week (14 days for slow settings). A step still being judged is never stacked on; a step that passed only on the CLV early path waits the usual week. A share tightening is now at most 15 points per step with steps a day apart, so a league's share can fall faster (never rise).
- New and changed live code: `ap_gate`, `_fal_plan`, `_fal_apply`, `_fal_shrunk`, the CLV helpers. Tests: `t_autopilot_clv`, `t_autopilot_thin`, `t_autopilot_fast`, `t_autopilot_loosen_pin`, `t_autopilot_share`.

**Release 157: Learner health, learner evidence cleanup, knob budget, scorecard, challenger and "What it learned this week" (read-only or record-only).**
- **Learning health** (`learner_health_scan`, `learner_health_pass`, `LH`): a read-only monitor, because the exit tuner silently stopped writing on 11-27 and the Kalshi account read was failing about every 10 minutes unnoticed. It watches the exit tuner (weekly), autopilot's lessons (every few hours, only while full auto and Lessons are on), the Smart Buy paper book, the buy-timing log, the per-league shadow numbers and the exit recorder (each daily); a learner is flagged when it hasn't written for more than its usual period times a grace factor; a recorder quiet 21+ days (off-season) is not nagged; a tuner whose last run reports failure for 36 h (`bad_after`) is stuck; repeated account-read failures (`log_read_failure`, in 4 of the last 6 ten-minute windows) and a stall (bets older than 4 days but nothing settled for 4 days) are flagged; an unreadable learner is never flagged. Card row "Learning health" (`faHealth`, `full_auto_view()["learning"]`): green, amber "Needs a look", or a grey "Not checked" with "Learning health could not be read just now." when the check itself fails (never a green OK; the extra issues behind "(and N more)" are not repeated on screen, they still arrive as pushes). Push: the pass runs at most every 10 minutes (`LH["every"]`) through the existing notifier as an ordinary update (30-minute digest and 10 PM to 7 AM quiet hours apply); each issue is pushed at most once a day (`combo_learnhealth.json`, git-ignored, pruned; saved and read back before sending, so a failed save sends nothing; a push held by quiet hours goes out after 7 AM). No buy, sell, size, cap or brake reads it. Test: `t_learner_health.py`.
- **Learner evidence cleanup:** `canon_league(x)` is the one league key for learning evidence (lowercase code: `nba`, `ncaamb`, `epl`; accepts a code, display tag, long name or ticker; blank is None; unknown is lowercased, never invented). `timing_log.league` used to hold the display tag (`NBA`, `CBB`) so one league showed as two thin groups; `timing_row` now stores the code and `tools/timing_report.py` carries a copy of the map and groups old rows through it. `timing_log_pass` fills a settled real bet's blank `pl_real` from Kalshi's ledger (`_panel_fill_pl`) in the timing row only (panel body not edited, paper not filled, no ledger row stays blank; the proposal falls back to held-to-the-end `pl`, never 0). The live gate, shadow, knob replay and lessons already used codes and were not changed. Tests: `t_learner_evidence.py`, `t_timing_log.py`.
- **Knob budget (#760):** the weekly knob check logged "knobs: self-tuning ran out of time" and the knob table was not written since 11-27. A run cut short by the clock now earns its retry a doubled clock: 60, 120, 240, then 480 s (`KNOB_BUDGET_DOUBLINGS = 3`, `run.lvl`, `knob_level`, `knob_budget_for`); a finished run keeps its level; an explicit `budget=` is never escalated; groups done in a cycle are still skipped on a retry. The stepper now runs on its own daemon thread (`knob_tune_kick` in `watcher/combo_watcher.py`, `knob_tune_run` in the engine), one at a time and never waited for, so an 8-minute run can't outlast `LIVE_POOL_AGE` on the shadow loop; `knob_pass(tune=False)` still runs the brake there. Only the clock changed: every evidence bar and the brake are as before; with enough time more groups finish, so more knob steps can happen, each through the same gate. Not verified from the dev Mac: how long the largest group really takes in production (`tools/read_prod_logs.py --grep "self-tuning"`).
- **Learner scorecard:** `ap_scorecard(st)` (`lessons.scorecard`, "Did its steps make money?" fold under Drift, `faScore`) sums full auto's own settled bets after fees (`panel_pl`) in the 14 days before and after each autopilot step (never past a neighbouring step); per step "Before: ... After: ... Per bet that is $X better ... a clue, not proof"; under `KNOB_HOLD_MIN` (3) bets either side it says "Too early to tell". Read only: no file or table, a 5-minute memory cache, never raises, no other function reads it. Test: `t_knob_budget_scorecard.py`.
- **Challenger on paper (record only):** `ap_chal_pass(st, now)` (from `fal_tick`, every 6 hours, `APC["every"]`) asks for each autopilot setting what one step tighter and one looser (`_fal_moves`, inside bounds) would have earned on the same settled bets (`_fal_ds`, per panel day) and saves it in table `ap_chal` (`day, rec, key, variant, val, base, n, diff_n, net, staked, at`). Days within 3 (`settle_days`) are rewritten as results arrive; rows older than 60 days are pruned; hard cap 20,000 rows; errors swallowed. `ap_chal_view()` gives the card one line ("On paper, the last 30 days ... For reading only"), a number only with 5+ differing bets (`show_n`); `fal_view` carries it as `chal`, `faLessons` draws it. Raw rows: `tools/read_prod_logs.py --source db --table ap_chal`. It never touches `ap_gate`, `_fal_plan`, `_fal_apply`, `fal_filter`, the stepper, any buy or sell; `t_ap_chal.py` fails if any other function mentions the data. Feeding it to `ap_gate` later (rows written after this PR only, same `min_n` and 70/30 and bootstrap rule, stricter-only veto first, behind a switch that defaults off) needs Pete's explicit opt-in (ROADMAP).
- **"What it learned this week" (#758, display and read-only):** a folded section on the full-auto card (Settings and Results) lists each setting with its value now and either the last change with dollars ("Raised the NBA combo bar a little: on 20 past bets this would have made $9.00 more after fees"), "No change yet: 18 of 30 bets needed", or "No change yet: it has the 30 bets it needs and sees no clear lesson", plus the soft brake in words and the hard brake reason. The counts are the gate's own, so the card never disagrees with the autopilot. `fal_progress` builds it inside `fal_view` (`lessons.progress`); the code is `faLearnedWeek` in `watcher/spa/fullauto.js`. `GET /api/logs?source=autopilot` (optional `limit` 1 to 50) returns `fal_report` as plain text, and `python3 tools/read_prod_logs.py --source autopilot [--limit N] [--json]` prints it; same gates as every log source (off by default, tailnet only, rate limit, access code), same secret filter, empty 503 on an engine error, text and numbers only (no state file opened or sent, hard rule 9), `LOG_SOURCES` unchanged, extra or repeated query parameters are a 400 (`docs/LOG_ACCESS.md`). Tests: `t_autopilot_visible.py`, `t_logs_autopilot.py`, `test_fa_learned_ui.py`.

**Release 157: Safer, steadier Kalshi account reads (#760).**
Account reads (fills, settlements, positions, balance) retry up to 2 extra times on a temporary failure (429, 5xx, timeout, dropped connection), waiting 0.4 s then 0.8 s (`READ_RETRY_BACKOFF`; a Retry-After is honoured up to 2 s, `READ_RETRY_CAP`), with all waiting in one account read capped at 2.5 s. 401, 403 and other 4xx are never retried. A Mac hub error on a read is treated as a failed read (a note, no result) instead of a crash. Each retry is logged once per 10 minutes per read and reason (read name and status or error type only, never a key, header or URL). A read that still fails behaves as before: no balance, no bets, the spending-cap check stops buying and standing orders, nothing is treated as $0, no last-good balance reused. Caches, the 120 s cap read age, sizing and every decision untouched. Test: `t_read_retry.py`.

**Release 157: Results tab lag, the Results that never loads, and the stale-copy note (#758; display and speed only).**
- Why it was slow: the Mac rebuilt all of Results from scratch on every visit (about 13 s on a big history, mostly one-at-a-time Kalshi lookups) while holding the account lock, so Live, Build, Settings and taps queued behind it; each visit fired three or more requests and redrew up to 400 history rows. It sometimes never loaded because page reads had no timeout and were never cancelled.
- **Results cache (server):** Results is built in one background thread (single flight) and kept for 25 s (`RES_TTL_S` in the watcher, the webapp's `RES_TTL`). A visit gets the saved answer instantly; an older one is shown marked as stale while a fresh one is built. A tap or settings change makes the next Results fresh. A background loop (checks every 5 s, rebuilds once the copy is over `RES_WARM_S` = 12 s old, so a visit rarely meets one past 25 s) keeps it warm while Results was opened in the last 15 minutes and pre-warms 4 s after start (`res_warm_due`: stands aside while a tap waits for the account lock, like Live). Settled Kalshi results (yes/no never changes once settled) are remembered, removing about 11 s of lookups per build.
- **Page:** reads time out after 25 s (`GET_TIMEOUT_MS`) with "Your Mac took too long to answer" and a Try again button; switching tabs cancels other tabs' reads (money taps are never cancelled or timed out); a Results visit within 20 s of the last answer with no tap since does not re-ask; History draws 40 rows first (`HROWS`) with a "Show more" button (totals still use every row).
- **Stale note:** an older saved copy is never shown as fresh. While it is the older copy the page says "Showing results from N seconds (or minutes) ago. A fresh answer is on its way." (`S.stale.results`, drawn by `staleNote`) and keeps saying it through redraws until a fresh answer lands. The Results note shows only when the copy is 60 s or older, or the phone made its own tap after the copy was made (`S.actAt`; background `/app/push*` and `/app/mac*` posts do not count), or the quiet retries ran out (then it says "Couldn't refresh just now — tap to try again." and a tap retries), or the server marks the answer `moved` (money moved since the copy: balance and profit are out of date); a 27 s copy with no tap shows nothing. Minutes use floor (90 s reads "1 minute"), "1 second" is singular. The note grows in and shrinks away (nothing under reduced motion, no page jump); `S.staleShown` holds the screen it was shown on, so a fade-out never lands on another screen and each screen's first note is announced (`role=status` only on first insert, not on redraws); the Results redraw after analytics/promote reads landed calls `staleNote()` (#784). The tap stamp `S.actAt` is also set when a tap finishes, so the 20 s shortcut can't hide a tap still running when a Results read landed.
- Measured on a 2,500-bet history (phone-like): Results build 13.1 s every time to 0.0 s when saved (first build after a restart about 17 s, hidden by the pre-warm); first Results open 16.4 s to 1.1 s; Settings right after Results 11.7 s to 0.7 s; stalled request: skeleton forever to a Try again button at 25 s. Nothing about money changed. Tests: `test_results_lag.py`, `t_edge_results_memo.py`, `test_results_stale.py`.

**Release 157: Delight pass: calm moments, one-time count-up, faster tab switches (#195, #246, #456, #213; display only).**
No money number, price, decision, setting or request changes; nothing fetches or wraps the page's request function and it adds no haptic call (the winning-day burst is confetti only, `Motion4.confetti`, no buzz, since it can come from a background refresh). New `watcher/spa/delight.js` and `delight.css` (last in their lists in `MANIFEST.json`, `delight.js` just before `boot.js`). It wraps four display functions (`liveMoments`, `faCard`, `rollNums`, `renderLive`), each returning what it always returned; an error inside is swallowed.
- **Winning day:** when Today's profit crosses from zero or less to above zero between two consecutive real Live fetches (90 s apart at most, never a cached copy, hidden or reduced motion, at least one finished bet), the hero glows once (opacity only), a small burst fires (unless a win moment already did) and a toast says "Day in the green". Once per calendar day (`cw_dayup`).
- **New autopilot lesson:** "Full auto learned something: <lesson> — <dollar note>" (+N more; cut at 260 characters on code points with an ellipsis, so an emoji is never split), tap goes to Settings; first sight on a phone is silent (`cw_fa_seen`, 12 kept); shows only when the lessons card is drawn (Results and Settings).
- **Hero count-up (#195):** the four Live hero figures count up from 0 in 420 ms once per page load, only on the first fresh paint (never a refresh, cached copy, `data-still` figure, hidden or reduced motion); the real figure is in the aria-label from the first frame while the numbers on screen roll up for 420 ms; the last frame reads the figure as it is then, so a live push inside that window is not overwritten by the old number.
- **Tab switches under 150 ms:** view transition old 70 ms, new 120 ms, `main.enter`/slides 140 ms, staggered children 130-140 ms. **Press and release:** tappables spring back on release (`--spring`) only once the finger is up (pull-to-refresh left as it was: an overshoot curve let Results slide sideways, caught by test_fa_badge_ui). **#213:** a page that just reloaded for an update (`cw_vrl` under 8 s old) fades in over 350 ms. **#456:** the working button already locks its width (`fbPend`); the page test now checks it.
- **No-motion test mode:** `?nomo=1` (or `cw_nomo=1`) makes `matchMedia` report reduced motion and kills every animation and transition; Playwright `reduced_motion='reduce'` works too. Not done: #438 (results.js, in flight elsewhere), #206, #196 (need design calls). Tests: `t_delight.py`, `test_delight_ui.py`.

**Release 157: Historical priors research and offline script (#484; research only).**
`docs/research/historical-priors.md` lists the free historical sources per league, their terms and size, and how each would map onto combo pricing. `tools/historical_priors.py` reads a history file read-only and writes per-league hit rate vs price, fee-adjusted ROI and edge with confidence intervals, plus a shrunk starting estimate for thin leagues, as JSON. No live code reads it, no network call, no key, no order. Test: `tests/suite/t_historical_priors.py`.

**Release 158: Follow-ups from the release 157 reviews (no new automatic money movement; every change fails closed or is display, logging or test only).**
- **Results keeps the last good copy when the Kalshi read fails (#791).** `api_results_work` raises `ResultsReadFailed` when `fetch_account` returns no bets and a note (a failed read, not "no key set up"); `res_build` keeps the last good copy untouched and records `RES["err"]` as the fixed word `"account"` (or `"build"`), detail to the log only. `api_results` serves that copy flagged `stale`, `moved` and `failed` (age in `age`); `moved` is always true after a failed rebuild (the watcher reads the same account), and also if `money_check()` raises. While the account is unreadable the copy is kept up to `RES_STALE_FAIL_MAX` (6 h) instead of `RES_STALE_MAX` (15 min); past that, or with no earlier copy, the answer is a fixed plain sentence ("no recent copy to show"), never exception text and never the old copy shown as current. After a failed rebuild none starts for `RES_FAIL_PAUSE_S` (30 s), from a Results look or the warm loop (`RES["failat"]`). `staleNote()` (`watcher/spa/common.js`) shows at once for `failed`: "Couldn't reach Kalshi just now. Showing results from N ago; your balance and profit may have changed since. It will try again." No polling change; nothing touches Pause, caps or rule 8. Callers behind the 429s: Results, Live and the watcher's own reads share the 30 s (Results) to 60 s (default) read cache. Tests: `test_results_read_fail_791.py`, `test_results_fail_pause_791.py`.
- **Results rebuilds step aside for taps (#797; timing only).** The background rebuild (`res_build`, `api_results_work`) calls `res_yield` before each pass, before the account read and before the closing step: while a tap waits for the lock (`ACT.waiting`) it pauses in 50 ms steps, at most `RES_YIELD_S` = 2 s per step, so the tap goes first and the rebuild is never starved. Test: `t_res_build_yield_797.py`.
- **Stale note and plain words (#795; text and screen only).** A setting Pete stops Autopilot from changing is "paused" everywhere he sees it (stored key still `frozen`). Full-auto card: "Closing-line value" is "Price check", "the paper gate" is "its practice run (pretend bets, no real money)", "Learning health" is "Is it keeping up?"; the Autopilot paragraph is one sentence with the rest behind "More about Autopilot"; the challenger, timing and price-check lines sit behind one closed "More detail" expander (`faLessons`). `faHealth` always shows "(and N more)" with a "See the other problems" expander (`#fa_health_line`, `#fa_health_more`). Live, Games, Build and Settings are wrapped in `delight.js` so `staleNote()` runs after a direct redraw; it leaves an unchanged note alone (no replayed entrance, `role="status"` once only). A copy where money moved says: "Money moved since this copy was made, so the balance and profit here may be out of date. A fresh answer is on its way." Tests: `test_results_stale.py`, `test_delight_ui.py`, wording asserts in `t_autopilot*.py`.
- **Unknown saved keys are ignored (#792a).** `_fal_vals` skips a `prefix:x` key whose prefix this version does not know (`_fal_unknown_key`, `_FAL_KNOWN_RECS`, the single list that `_fal_split` also uses and a test ties to `AP_REG`) with a one-time console note; it is never applied and never blocks, so full auto no longer breaks after a rollback to 156. A key of a KNOWN kind with a malformed value (including `timing:badwindow`) still raises. `ap_reset("all")` also drops unknown-prefix keys from `lessons.vals`.
- **Autopilot timing and learner health (#792b-e, #793).** `_timing_load` skips and counts (`TIMING_BAD`) an unreadable row; it raises (no step) only when more than `FAL_TIMING["bad_rows"]` (3) rows AND over `bad_share` (5%) are bad. Learner health `told` notes compare as real dates (`date.fromisoformat`; a non-date is dropped). `ap_chal_pass` runs under its own non-blocking `_APC_LOCK` (a second caller returns 0) and deliberately not `_FA_LOCK`, which would block buys (#144). `_fal_plan` and `_fal_apply` share `_ap_week_full` (weekly limit) and `_timing_cap_hit` (timing cap). Autopilot never skips more than `FAL_TIMING["max_skipped"]` = 2 of the 4 buy windows by itself (a third waits: "waits: ..."); backing off a skip is never held; timing has no fast second step (one timing move a week). `timing_skip_share(now)` counts the last 7 days: ALERT when 8+ bets were seen and over 25% skipped, logged by `fa_timing_skip` at most daily and shown as the learner health line `timing_skip_share` (a message only).
- **`sbar_moved_week` fails closed (#793g).** A damaged or unreadable bar file, or any error, reads as "moved", so `knob_tune` holds the exit-number steps that week (it can only make a step wait); the message then says "waiting: sale-bar file unreadable", not "the sale bar stepped".
- **Rollback runbook (to 156 or earlier).** 156 does not know the `skipfilter:*` / `timing:*` keys and raises on them. Before rolling back: stop the watcher, remove every `skipfilter:*` and `timing:*` key from `lessons.vals` in the full-auto state file (`combo_fullauto.json`), then roll back and start. Rolling forward again is safe. Tests: `t_followups_792_793.py`; `t_sellbar_loosen.py` 5e now expects True for a damaged file.
- **Hedge cap raise re-checked at save time (#796).** The weekly self-tuning run used to decide a raise from a flag read once at the start (`cautious`; that start-of-run flag is intended and unchanged). New `_knob_cap_put_blocked` drops a live ("stepped") raise at save time if the brake is now cautious, any league is braked, Autopilot is off, the cap's setting (or all of smart sell's numbers) is paused, or the controls cannot be read (fails closed; a watch-only "would step" note is never blocked). A dropped raise is not saved, is left out of the report and move log, and the run says the cap was left as it was. Unchanged: the shared evidence gate, the $10 step, the $150 ceiling, never lowering Pete's own value, the honest-hedge check, the brake, Pause. Test: `t_salebar_hedge_live.py` (13 to 13k).
- **Console logs carry the fact, not the amount (#794).** `hedge_honest_rows` logs `hedge honest rows: read failed: <ErrorType>` only; the pot balance line (`note_pots`) logs which pots Kalshi listed ("amounts not logged"), once while that set is unchanged (Settings > Money > Kalshi balance by pot still shows the numbers); the `insufficient_balance` line logs the pot and whether the shortfall was in total or in that pot; pot-move log lines carry no amount (`combo_pot_moves.json` still records it); the start-up line is "Kalshi OK: N live combos, balance read". Prices and per-bet figures on sales are left as they were. Tests: `t_logs_noamount.py`; `t_buyfunds.py`, `t_pottransfer.py` updated.
- **"Checked, no change" log lines (#804, #799).** `loop_heartbeat(name, text, now, every=86400)` (beside `learner_health_pass`) writes one plain line, at most once per loop per `every` seconds per process, so a silent loop can be told from a stopped one. It only logs (no file, setting, gate, cap or decision; never raises; counts and reasons only). Lines: `fal_tick` ("full auto lessons: checked N records, no step ..."), `learner_health_pass` ("learning health: all N learners on schedule ..."), `knob_tune` (once per finished run with no change), `sell_bar_tick` ("sale bar checked N leagues, no change ..."). Not added: `ap_chal_pass` and the timing proposal. Test: `t_loop_heartbeat.py`.

**Release 159: Motion round 3 (display only), learning data for skips and past sales (record only), review follow-ups. No new automatic money movement; no buy, sell, hedge, size, gate, cap, Pause or rule 8 path changed.**
- **Motion package 0, the shared foundation.** Tokens at the top of `app.css`, defined once: durations `--dur-1/2/3` = 120 / 200 / 320 ms, celebrate tier (one-shot only) `--dur-c1/c2/c3` = 600 / 1000 / 1400 ms, `--stag` 30 ms, easings `--ease`, `--out`, `--in`, `--spring`. `Motion` helpers in `common.js`: `Motion.ok(o)` is the single gate (false for reduced motion, `<html data-motion="off">`, a hidden tab, or `o.live && o.stale`); `Motion.flip` (translate-only FLIP; always runs `change()`), `Motion.count` (text and `data-v` hold the TRUE value at once, a css overlay `.mcnt` counts for at most 600 ms and only from a real previous value), `Motion.pop` (`.mpop`), `Motion.countAt`, `Motion.D`, `Motion.EASE`. `?motion=off` or localStorage `cw_motion=off` sets `data-motion=off`. New `motion_base.css` (listed after `delight.css`) holds the ONE `prefers-reduced-motion` block, the kill switch, `html.mhide` (hidden tab pauses every animation), the stale gates, `.mpop`, `.mcnt` and transform sweeps replacing the old `background-position` shimmers. Keyframes animate only transform and opacity; dead duplicates removed; infinite loops pause on a hidden tab and the live ones stop when the feed is stale. Empty stubs (`motion8`, `motion_build`, `motion_live`, `motion_results` css/js) are listed in `MANIFEST.json`. Tests: `tests/suite/pwcalm.py` (every Playwright page defaults to reduced motion plus `data-motion=off`; a test opts in with `motion=True` and asserts end states and classes, never timing), `t_motion_rules.py` (no layout property or `background-position` in keyframes, infinite animations on a known list, every spa file in `MANIFEST.json`, `Motion` values under node).
- **Motion package 1, shell and chrome (`motion8.js/css`).** `go()` gets a direction from the tab order (`TABS`), so a tab tap slides the screen 8 px from its side (a caller that already passes a direction, the swipe, is left alone). A new toast while one shows hands off: the old one lifts as a non-interactive ghost (`.m8ghost`, `aria-hidden`, removed on `animationend` or after 500 ms); nothing is held back, an error or confirmation is never delayed. A tappable toast can be swiped away (past a third of the width or a flick over 24 px; a drag never counts as a tap). The bottom sheet follows the finger 1:1 to 110 px, then rubber-bands (0.55), the backdrop lightens with the pull, a flick over 36 px at 0.6 px/ms closes it. Not done: a tab badge pop (no badges exist) and a delaying toast queue. Tests: `t_motion_pkg1.py`, `test_motion_shell.py`.
- **Motion package 2, Build and approve (`motion_build.js/css`).** Approve, Add and Buy run first and unchanged; the motion is drawn afterwards from the DOM. Wraps `renderBuild`, `go`, `okSheet`, `closeModal` (original first, every hook in try/catch). Gated by `Motion.ok({live:true, stale})`. Survivors of a render slide (FLIP, translate only, 180 to 360 ms; moves over 1.5 screens or under 2 px ignored; switching tab, league or panel tab never slides, `go` resets the scene); new cards and bets rise in (first six, 30 ms apart, never under 60% opacity); gone ones fade as an inert `aria-hidden` ghost (at most four); new filter chips and a changed bet status tag pop once; after an Approved, Added or Bought sheet closes (never a failure) the panel gets one green ring flash, dropped after five minutes. Tests: `t_motion_build.py`, `test_motion_build.py`.
- **Motion package 3, Live, sell and Full auto (`motion_live.js/css`, new `fullauto.css` after `motion_live.css`).** Sell button morph is CSS only on `#sssell`, `#sellgo` and the Live single card's `.sacts .btn.yes` (arm nudge, working settle, `.fb-ok` pop, `.fb-bad` shake); no JS touches the sale. Alive dot in the Live hero, green and breathing only while `lvStale()` is false and the tab visible (`html.mlfresh`, set on each Live paint, on visibility change and every 5 s), grey and still otherwise, with an `aria-label`; its infinite loop `malive` is on the `LOOPS` allowlist. Value-change flashes: a see-through `::after` wash when a combo's Kalshi offer or a single's sell quote (bid and net) really changed between two consecutive real pictures; none on first sight, after a gap over 90 s, stale, hidden, reduced or off. Full auto card (`faCard` gets `data-fa` run/wait/off): one short entrance the first time it shows, status tag swap on a real change, one beat and light haptic when the open-bets count rises. Tests: `t_motion_live.py`, `test_motion_live.py`, `t_motion_rules.py`.
- **Motion package 4, Results and Games (`motion_results.js/css`).** Only the non-money Results KPI tiles (return %, won, cashed) count up (500 ms at most, `Motion.count`) on the first paint of a visit only (empty page or skeleton); zero, dashes, text, refreshes, filter taps and stale redraws never count. The dollar tiles (profit/loss, best result) never count and show their exact value from the first frame (#840). The Results loading skeleton ends in a heading plus three history-row shapes. Win-chance line on Games cards (first paint) and the value chart in a combo sheet or game page (not if drawn in the last 8 s) draw in with a clip reveal. A history filter or sort tap and the Games bet-type chip crossfade the list (120 ms). Only transform, opacity and clip-path animate; no new keyframes or loops. Tests: `t_motion_pkg4.py`, `test_motion_results.py`.
- **Learning data: skipped candidates keep their reason and close (record only).** New table `skip_learn(src, key, ts, day, role, why, setval, legs, p_ref, close, clv, done)`, primary key `(src, key)`, separate from `sb_paper` and `fa_slots` on purpose (those are replaced and pruned, with positional inserts). Written with `insert or ignore` (first reason stands) by `skip_note`, which never raises and never blocks a decision. `src`: `sb_paper` (`sb_paper_build` skip-role rows), `fa_filter` (`fa_check` skips: lessons filter `fal_filter`, `FaShareGuard` shares, `PANEL_OWN_MIN` or open slots; also `smart_buy_filter`), `fa_slots` (`fa_slot_skips`, with the open count), `league_shadow_q` (quotes the current cut-off skipped). `setval` is the setting's value then, as JSON. No dollar balance, account amount or dollar cap is stored. `skip_close_fill` (from `resolve_closes`) reuses `close_prices(..., mid=True)`; `close` is the legs' game-time prices multiplied (empty unless every leg has one, never a guess); `clv = close / p_ref - 1`. `record_closes` stores game-winner closes only, so a skipped spread or total keeps an empty close and is marked `done` after 10 days. Rows kept 120 days; writes stop at 150,000 rows. Rows are stamped when first seen after this ships, not retroactively.
- **Learning data: sale outcome backfill (RECORD ONLY; feeds no live decision).** `sell_log` gets guarded columns `bf_at` and `bf_n` (`_ledger_table`, `STORE["sell_bf"]`; an older file skips the backfill). `sale_backfill` (from `resolve_closes`) fills `outcome` and `held` for sold rows still empty, 100 a pass, from Kalshi's public settled result (`_market_results`), same formula as `sale_outcomes`. Only sales older than `SALE_FOLLOW_DAYS` (60 days) are touched, so the live follower is never pre-empted. It never overwrites and never guesses (no result, or a win with no recorded contracts, is left). A row that never resolves is looked at at most `SALE_BF_LOOKS` (5) times, a day apart (`SKIPL["relook"]`); a look that could not reach Kalshi is not counted. `SALE_BACKFILL = True`; False reads and writes nothing. `done` is deliberately left empty and every live reader of `outcome`/`held` (`_knob_items`, `_sbar_rows`, `flex_fb_events`, `sell_scorecard`) now requires `done is not null`, so their output is identical before and after a backfill (tested); `more_settled` already needed `done`. Request volume: one batched public read (no key) per history pass, at most 100 sales, only while some old sale is unanswered and under 5 looks; steady state zero. Using backfilled sales as evidence is a separate PR behind an owner opt-in (intended flag `SALE_BF_EVIDENCE=False`, not wired). Test `t_learning_data.py` (first reason stands, close/CLV, give-up after 10 days, rows survive an emptied `sb_paper`, real hooks write rows, backfill cases, old-`sell_log` migration, flag-off, and a source scan proving no decision function mentions `skip_learn` or `bf_at`).
- **Full auto card: "What I learned this week" note (display only).** `fal_learned_week(L, kst, now)` builds one line per autopilot settings step and Smart Sell step in the last 7 days (newest first, at most 8): what changed, from and to, why, and how the touched bets have done (`_fal_ds`, or "Too early to tell"). "Testing next" names a setting with a clear lesson but no step this week. No changes reads "No changes this week: there is not enough evidence yet." Combos are named by legs; no balances. Built only from the saved change log, Smart Sell step history and last-look status; `fal_view` returns it as `learned_week`; writes nothing, never raises, no decision reads it. Page: `faLearnedNote` in `fullauto.js`, no animation. Tests: `t_learned_week.py`, `test_fa_learned_week_ui.py`.
- **Review follow-ups (#816, #817, #822, #823, #824).** #816: a hedge cap raise blocked at save time (#796) keeps its `knob_shadow` row with status `blocked` and a why starting "not saved: a setting or the brake changed mid-run" (the `stepped` row and the "changed everyone" note are still removed; nothing reads `blocked` rows). #817: `t_knob_cap_wiring.py` drives `knob_tune` itself (brake cautious mid-run leaves the cap unwritten, an all-clear run saves and logs `stepped`, an expired league brake does not block, a live brake means no raise is judged). #822 (display): `load('results')` carries the server's own words when the answer has `building: true`; `api_results()` marks a copy `moved` only for `err == "account"` or a changed money stamp; the give-up note keeps cause and age; one `ago` phrase serves every `staleNote()` note; the Full auto switch reads "turn full auto off"; `faHealth` counts `h.issues` (else `h.n`) so "(and N more)" and "See the other N problems" agree; test `test_results_wording_822.py`. #823: the "phone pot move" log line no longer prints the amount or pots, and the "results rebuild" exception log prints the error type only (`t_logs_noamount`). #824a: `loop_heartbeat` sets its last-logged time only after the line logged. #824b: `_sbar_damaged` reads the sale-bar file twice (50 ms apart) before calling it damaged (two bad reads still fail closed). #824c/d: the knob_tune heartbeat is once a day; the empty sale-bar tick says "no leagues with finished sales to look at yet". #824g: test nits (`test_results_fail_pause_791` windows doubled to 8 s pause and 12 s stale). Not done: #824e, and `t_res_build_yield_797` still counts call sites by string.

**Release 160: three learning gates that only remove buys or block steps (CLV veto, challenger confirmation, hold-route win-chance bar), edge-decay tighten, four phone switches, Kalshi rate-limit back-off, exit-tuner timeout fix, Today strip and day-by-day Results, motion and celebration polish. No new automatic money movement; every new learning rule can only skip a buy or hold a step, never add, resize, sell or loosen. Pause, caps, rule 8 and the Pi are untouched.**
- **CLV veto (#847; veto-only, ON by default).** `fa_clv_veto` runs right after `fa_timing_skip` in `fa_check` and removes a chosen buy in an hours-before-start window (under 1h, 1-6h, 6-24h, 24h+; "live" never) when full auto's own settled bets in that window lost to the closing price (`timing_log.clv_buy`) AND lost money after fees. Evidence: 42 days per window, 40+ bets, the older 70% shows the loss and the newest 30% agrees, bootstrap low end of what skipping would have gained above zero; at most 2 windows at once. Never adds a buy, changes a stake or frees a cap or slot. A vetoed bet is written to `timing_skips` with `src='clv'` in ONE transaction (`timing_skip_record_many`); step 8's evidence and the skip-share alert read only `timing`/null rows, `timing_skip_ids` reads both so the bet stays blocked that day. Fail closed: no or thin data, unreadable rows, a database error or a failed write means no veto. `CLV_VETO["fresh_days"]` = 21: a window whose newest bet is older is not vetoed, and after a 21+ day gap it needs 12+ losing bets since the gap. Evidence recomputed at most hourly. Switch: state key `clv_veto` (false = off), Freeze via `ap_freeze("clv", True)`. Tests: `t_clv_veto.py`.
- **Challenger confirmation (#850; veto-only).** `ap_chal_confirm(rec, key, dirn, frm, to, now, st)`: a step `ap_gate` passed is taken only when the saved paper challenger (`ap_chal`) also backed that exact change over 30 days (7+ days it decided differently, total after fees above zero, at least half those days up, newest 30% of days above zero). It replays the same settled bets `ap_gate` used, so it is a consistency check, not out-of-sample. Thin data, a disagreeing newest slice, a missing row, an unreadable store or any exception vetoes; a veto is no step (never falls back to the ease-back entry or the other direction) and frees that setting's weekly and partner slot. Thin-record way out: vetoed only as "thin" for 4 weeks running (`CHAL["relax_weeks"]`, per setting and direction) with a live challenger: then the gated step goes through, logged `via: gate+thin`. 'disagrees', 'mixed', 'unreadable' or error never relaxes. Not confirmed: the brake week and both-negative tighten, closing-line early tighten, tighten-fast on the risky records, stale ease-back. Switch: `chal_confirm` (explicit false = old gate-only behaviour). Tests: `t_ap_chal_veto_only.py`, `t_ap_chal_confirm.py`.
- **Hold-route win-chance bar `sbwin` (#851, #852; skip-only).** Smart Buy lets a bet through on its hold route at win chance >= `SB_WIN_MIN` (40%, never changed). Autopilot keeps one extra bar per league in five levels (0 = today's rule, then 45, 50, 55, 60%). At level 1+ `fal_filter` leaves out a bet whose simulated route is "hold" and whose win chance is under the bar (no readable win chance at a raised level is left out). Same machinery as the other bars: `ap_gate`, the #850 confirm, one level a week, tightens fast and loosens slow, loosening only back toward level 0, nothing loosens while the brake is cautious, Freeze, Undo and Reset. Switch `sbwin` (false = no step, no revert, saved level ignored). Fails closed.
- **Edge-decay tighten (#861; ON by default, only tightens).** For `bar`, `sbev` and `sbwin` (`EDGE_DECAY["recs"]`), splitting the bets the setting lets through by 14 days: 20+ older and 8+ recent bets, the next tighter step would have left out 3+ recent bets, recent bets and the ones the step would leave out lost money after fees, a seeded bootstrap low end above zero, and for `bar` and `sbev` the closing-line value must also be below zero and below older. The setting has not moved for 14 days; tighter only; NaN or missing data fails closed. At most one step per setting per week. Reuses the `AP_REG` entries and arbitration (week cap, `AP_EXCL`, Freeze, Undo, outer bounds) but its own lighter test replaces `ap_gate`'s loosening-grade bar. The #850 confirm applies while `chal_confirm` is on; a decay step the weekly judge reverts is held 28 days. Logged as `ev.decay`. Switch `edge_decay`. Tests: `t_edge_decay.py`.
- **Four phone switches (#853, #861).** Settings, Full auto card, "Learning safety switches": `chal_confirm` ("Paper double-check"), `sbwin` ("Win-chance bar for hold bets"), `clv_veto` ("Closing-price veto") and `edge_decay`. Engine `AP_SWITCHES`, `ap_switch_states`, `ap_switch_set(key, on)`; the key must be one of them and `on` a real bool, else nothing is written; a tap writes an explicit true/false through `_fa_update` and, only on a real change, one plain autopilot-log line (kind `switch`, no dollars). Act `full_auto_switch` in `watcher/combo_watcher.py`; `fal_view` carries `switches`; SPA `faSwitches`/`faSwitchSet` in `fullauto.js` (turning one off asks first). Turning `chal_confirm`, `clv_veto` or `edge_decay` OFF removes a check (steps or buys go by the evidence gate alone; never adds a bet, sells or raises a limit); turning `sbwin` off makes a saved raised bar be ignored. Tests: `t_learning_switches.py`, `test_learning_switches_ui.py`.
- **Exit tuner finishes on time; signed dollars (#862, #865).** The weekly knob run replays smart sell over the last 60 days of settled bets once per trial setting; most of its time went into repeated lookups, now computed once (`_sl_played`, per-bet sport and swing weight) and recorded prices read once per game (`_tick_cache`, capped by `TICK_CACHE_ROWS` = 180,000). Same answers, same evidence, same gates. A run that runs out of time still takes no step and retries after a day with a longer clock (60, 120, 240, 480 s). The health card says "stuck" only after 1.5 days, names the stage, and "last finished" is the last real finish (`_done_at`). Learning sentences print signed dollars through `usd_signed` ("-$0.20", "+$0.10"; NaN or infinity shows a dash). Tests: `t_exit_tuner_timeout.py`, `t_signed_dollars.py`.
- **Kalshi rate-limit back-off (#863; touches the order posting path, Opus reviewed).** A background account read (fills, settlements, positions, balance) that still fails with 429 after its quick retries starts one shared cooldown: 5 s doubling on repeats, at most 60 s including jitter, Retry-After honoured up to 60, on `time.monotonic`, remaining wait clamped to 75 s. During it those reads answer instantly from what is saved with no request; only a genuine good read made outside a cooldown ends it (a read sent through a cooldown does not, and a good read that began before another thread's 429 does not wipe that cooldown); simultaneous callers share one read. Selling and auto cash-out are never delayed: the fresh read before a sale or hedge (max age 0) ignores the cooldown and fails closed if Kalshi says no, and so does the live loop's read while auto cash-out is on (`sell_read_urgent`); a 429 there still starts the cooldown. The watcher's two engine copies share one cooldown record (`share_account_cooldown`); the web app is another process whose reads go through the hub into the watcher's live-loop copy, so it is covered by that copy's cooldown, not a copy of its own (if the hub does not answer it reads Kalshi directly, outside the shared cooldown). Standing orders: a failed spending check schedules one more look when the cooldown ends, up to 5 tries; the retry runs the same `maker_pass` and cap check (still `CapUnknown` fail closed) and is dropped when standing orders are off. Nothing bought, sold, sized or capped differently; rule 8 unchanged. Tests: `t_kalshi_ratelimit.py`, `t_kalshi_ratelimit_paths.py`, `t_read_retry.py`.
- **Learning data and ledger follow-ups (#848, #838, #844; record only).** `skip_close_fill` finishes a skip with a spread or total leg at once. `SKIPL["src_max"]` (50,000) caps one source. The `sb_paper` skip key is `day|tickers`; old keys are renamed on first open (idempotent). `_ledger_table` serialises migrators with its own lock; `ledger_ok` is set only when every column exists, and a failed add retries after `LEDGER_RETRY` (5 minutes, doubling up to an hour). Tests: `t_ledger_race`, `t_learning_followups.py`.
- **Today strip on Live and Results day by day (#859; display only).** A compact "Today" card under the Live headline: today's profit or loss (or "Nothing settled yet", never an invented zero), settled count, open count, daily full-auto cap used, and what full auto is doing with bets bought today; a tap opens Results on the Day view. Results gets a Week / Day switch (Week default): arrows, a strip of the last 14 days, that day's bets, never the future. Days are Pacific days (`realized_buckets`, `sunday_of`); `api_results_work` builds `days` in the same loop as `weeks`, so days add up to weeks. Live's payload gains `fa_today` from `fa_today_view()` (read-only). Known edge: Live's Today and a Results Day can differ by a bet near midnight. New `today.js` and `today.css` (in `MANIFEST.json`). Tests: `test_today_results.py`, `t_fa_today.py`.
- **Motion polish 2 to 4 and the splash fix (#842, #849, #860, #864; display only).** One entrance when data replaces a skeleton; one price ticker; the chart draw skips the game sheet; only browse sheets close on a short fast flick. `Motion.claim(el, who, ms)` marks an element `data-mown` so one system animates it; `Motion.tick` is the only code adding the flash classes; dollar amounts never count up (`Motion.isMoney`); a check stamp springs in on a bought card after its sheet closes; status dots no longer pulse a box-shadow. `cheer.js`/`cheer.css` (before `boot.js` in `MANIFEST.json`): one small cheer only when something good really changed since this phone last looked (a win while away, a leg landed, today or the week passing a profit step, first win, a Full auto step); one cheer per event (`Motion.claim` plus a remembered key `cw_cheer`); the first look only seeds memory; never a loss; reduced motion keeps the words. (864) the splash's app-icon square used `animation-fill-mode: both` on `m4mark` and lingered up to 1 s; now `backwards`. Tests: `t_motion_rules.py`, `t_motion_pkg1.py`, `t_motion_polish3.py`, `t_motion_polish4.py`, `test_motion_build.py`, `test_cheer_ui.py`, `test_splash_mark.py`.
- **Test fix (#866).** `test_pbptabs` underline sampler samples until the rebuilt row is seen, not a fixed 40 frames (no product change).

**Release 161: Kalshi back-off fixes, learning safeguards, log privacy (reads, skips and wording only). No new automatic money movement; Pause, caps, rule 8 and the Pi are untouched.**
- **Learning nits (stricter or clearer only).** `learner_window_cap` keeps at least one pre-game window open across the CLV veto and the buy-timing skip combined: the timing skip's windows come first, and the veto's windows (worst first) are dropped when they would close the last one; the veto logs when it backs off. `timing_skip_share` and the daily "turned away too much" alert count CLV skips too. A thin or empty paper record no longer holds a fading-edge tighten back for ever: a decay tighten (it can only skip more bets) skips the challenger confirm when its own evidence passes and the log says "The paper check was not asked"; loosening steps still need the paper check; a step held for thin paper data says "held for thin data, not turned down". "The paper check agreed" now says it backed the step as a re-check of the same recent bets, not independent proof on a first pass. `ap_undo` ignores a saved Infinity or NaN hold and caps a saved hold at 28 days (text says "2 weeks" normally, the real number of weeks otherwise). The off text for the paper double-check, win-chance bar, closing-price veto and fading-edge tightening (`AP_SWITCHES`, and the confirm in `fullauto.js`) says plainly that turning it off makes full auto less cautious and that bankroll, daily cap, loss limit and Pause do not change. `watcher/spa/cheer.js` no longer stores today's or this week's profit (`dpl`/`wpl`) in `cw_cheer`, only which cheers have fired; a first look, or one after 36+ hours away, marks reached steps fired without celebrating; old keys are deleted on the next look. Tests: `t_r160_learning_nits.py` (new).
- **Kalshi back-off nits (reads and fail-closed only).** A good account read ends the cooldown but steps the escalation down by one (`acct_cooldown_good`), so the back-off no longer resets to 5 s. The live loop's read is exempt from the cooldown (`live_read_urgent`) so won/lost alerts survive with auto sell off. `hub_call("account")` carries `urgent` (only when true) and the hub's account op passes it on; a non-urgent hub read waits at most `HUB_FLIGHT_WAIT` (20 s) for the shared lock, under the web app's 30 s timeout. `maker_retry_round` reads the account before taking `odds.lock`. A raising `maker_pass` reschedules the due retry (still capped at 5 tries); nothing is bought on the exception. `autosell_pass` passes `urgent` while `sell_read_urgent()` is true. `acct_moved` treats a plain poll during a cooldown as not moved; buy-safety (fresh) and sell (urgent) reads still go out. The web app is covered through the hub's live-loop copy, not a copy of its own; a direct fallback read is outside it. Tests: `t_kalshi_ratelimit_paths.py` (n1 to n7).
- **Kalshi back-off follow-up (fewer calls, never more).** `live_read_urgent` is throttled to the current back-off step (5 s after the first slow-down notice, then 10, 20, 40, 60 s). A read sent through a cooldown (a sell, a guard read or an urgent live read) that succeeds leaves the cooldown and its step alone (`acct_cooldown_good(bypass=True)` does nothing); the cooldown ends on its own clock or on a genuine good read made with no cooldown on; a 429 on such a read still restarts and lengthens it. `share_account_cooldown` also shares `ACCT_LIVE_BYPASS` so the watcher's two engine copies share one bypass clock. Tests: `t_kalshi_ratelimit_paths.py` (f1 to f4).
- **Final nits.** `share_account_cooldown` skips quietly when an engine copy has no cooldown state (an older engine) instead of raising a missing-key error; the stale comment in the account read (it said every answered read ends the cooldown) now says only a genuine good read outside a cooldown clears it. A small test covers the first.
- **Log privacy: no dollar figures in logs.** Rule: real account balances and amounts never appear in logs, issues, tests, docs or commits (server logs are readable through `tools/read_prod_logs.py`). Audited every log, print and console call in `nfl_combo_planner.py`, `watcher/combo_watcher.py` and `tools/*.py`. Now percentages, counts or "amount not logged": the paper exposure line (percent of bankroll for the biggest game and the day; "made money / lost money" plus a percent return for settled bets the rules would have stopped), full auto timing skip, combo build note, auto cash-out retry note, momentum "would sell" note (says above or below), the watcher's web buy line, and the real-offer decision notes. Left on purpose: per-bet profit and loss in learning sentences on the app screen; the watcher's "real offer for ..." line (one held bet's exit price; revisit if Pete wants exit prices private); numeric `offer`, `bar` and `est` fields in decision-log rows; research tools printing cents per dollar on public market data. Guard: `tests/suite/t_log_no_dollars.py` runs the exposure line with a bankroll and checks no dollar sign appears, and scans audited call sites for a dollar literal or money formatter with a short reviewed allowlist.
- **Not done (own measured change).** Deduping `_one_per_combo` in the `ap_gate` and `ap_chal_rows` counts changes the gate's evidence counts and so when a step may fire; on the ROADMAP.

**Release 162: daily cadence and exploration floor for skip-only autopilot settings, hedge cap follows Pete's setting, full auto's overlap check fails closed, CI timeout. Skip-only, fail-closed or CI; no new automatic money movement. Pause, caps, rule 8 and the Pi are untouched.**
- **(Superseded by #189 evidence pacing: `AP_DAILY` and `_ap_watch_secs` are gone.) Autopilot: daily cadence for skip-only settings.** Autopilot used to wait a week after changing a setting before changing it again. A setting that can only make full auto buy LESS may now take its next step after one day, once its last step has been judged. `AP_DAILY` lists them: `bar`, `sbev`, `skipfilter`, `sbwin` and `timing` (only when live); each can only skip more bets when it tightens. `_ap_watch_secs(rec, last_step)` gives the watch window: one day (`FAL_FAST["tight_day"]`) for a TIGHTENING of one of those, one week (`FAL["week"]`) for everything else. Stays weekly: every loosening (even of a skip-only setting), every setting that can raise spending (stake, capuse, open, share, game), edge-decay and closing-line-only steps (a last step carrying `decay` keeps the week-long watch), and buy timing's old exemption is gone (it follows the one-day rule when tightening, still under its cap on skipped buy windows). A skip-only step that loses is now judged and put back after a day (a revert only restores the previous value; the revert log line says "since the step"; `t_autopilot_sim` exempts only the quick revert of a tightening). Unchanged: `ap_gate`, small steps, Pete's outer bounds, Undo and holds, Freeze, brake priority, the combined skip-filter cap, the partner-record rule, fail-closed behaviour; an unjudged last step still blocks a new one until it has enough bets or 14 days pass. Tests: `t_autopilot_daily_skip.py` (new), `t_followups_792_793.py`.
- **Exploration floor for the bar and Smart Buy level (skip only).** `EXPLORE = {"recs": ("bar", "sbev"), "max_skip": 0.85, "min_n": 20}`. Per league and bet type, over the evidence window, `ap_starved` counts the share of settled candidates the setting skips; over 85% (and 20+ candidates) the setting is "starved" and may not tighten further. `_fal_plan` still works out its tightening and edge-decay candidates (closing-line quick path included); if any would have qualified, the setting takes NO step either direction that look (a loosen is not allowed either, as with "both ways at once"). Only when nothing tightening qualifies can a one-step loosen toward the start value be proposed, through the same shared gate (`ap_gate`, paper veto, hold, weekly watch, one step a week). The floor never makes a loosen possible that was blocked before; no loosening in a brake week; every loosen is logged and undoable. Fail closed per league: unreadable numbers (non-finite, mismatched count) make `ap_starved` raise for that league only, so it takes no step while other leagues carry on. Once a day per setting the log says e.g. "The NBA combo bar already skips about 88% of its own buys, so autopilot won't raise it further." (shares, never money; the same words ride on the setting's status note). Tests: `t_autopilot_explore_floor.py`.
- **Hedge cap follows Pete's setting (#815).** A raise of the hedge cap is remembered as "Pete's setting when it was made, plus a step", and the cap in force is worked out each time a hedge is considered from his setting as it is now, so lowering his cap brings the raise down with it (before, the old flat raise kept the cap high). If Pete changes his cap while the weekly run is judging, that run drops its raise instead of saving it (the move log shows it blocked; the next run tries again). A raise saved before this change, with no record of what it was raised from, is ignored (cautious direction). A cap of zero or less means hedging is off: no raise applies. Unchanged: the evidence bar, step size, ceiling ($150), honest-hedge check, the brake giving a raise back, Pause and the other save-time checks; Pete's own value is never clamped or raised. Tests: `t_knob_cap_wiring.py` (cases 815a to 815o).
- **Account read fails closed everywhere (#818, #880, #883; skip-only).** Since #767 a failed account read returns `(None, None, note)`. An audit of every caller found all money gates already refuse (`cap_bets` raises `CapUnknown`; `killer_act`, `maker_pass`, `sizing_base`, `_overlap_base`/`killer_overlap`, `autosell_pass`, loss-cut and cash-out retries stop or skip; display paths show the note); sells and guard exits never need the balance. One gap: full auto's extras overlap check answered "all clear" when it could not read. #818: `_fa_account_ok` (via `cap_bets()`) reads the account once per pass and leaves every extra out with one log line if it cannot be read. #880: the check also reads settings, open singles, the panel and the balance (needed for the money-at-risk rule) strictly; any detectable unreadable source, or an unknown balance, skips every extra that pass with one plain log line. #883: the panel is no longer re-read through a database helper that swallows errors (full auto hands the panel it already holds in as `panel_items`), and open-singles memory that was never filled from an account read counts as unreadable in the strict path (an account that was read and truly has no singles still reads empty); `t_seen_flag` covers the real steps that mark the account and singles "read at least once" and that a failed positions read leaves the mark unset. The hub shortcut in the account read only applies to the web-app copy; the watcher's engine copies read directly and set the mark. Display lists, the watcher and killer deals' own overlap check keep the lenient path. Known gap: a real database error inside the panel helper elsewhere still looks like "no panel bets". Only ever leaves an extra out; with everything readable the answers are identical. Tests: `t_acct_failclosed.py`.
- **Release 161 review nits and CI (no product change in CI).** The live loop's "last read sent through a rate-limit pause" clock starts at minus infinity, not zero (the first such read after start could be held back by mistake); a read that began outside a pause and then succeeded no longer wipes a pause another thread started meanwhile (only a good read that began after the pause's end clears it; a test covers the race). The learner window cap's description now says only the closing-line veto's own share always leaves one pre-game window open; it does not undo the timing skip. CI: the `pages` job in the CI workflow has a 25-minute limit (was 15; PR #878's page tests were cancelled twice because the apt library step for the browsers took about 10 minutes); that step keeps its own 11-minute cap. Browsers are already cached; system libraries cannot be cached safely and WebKit's are needed by the iPhone haptics test.

**Release 163: strict account reads need a fresh read, exploration floor extended to the hold-route win-chance bar, log privacy, a Polymarket record-only price shadow, motion pass 4, and four offline research tools. Only #893 (stricter) and #896 (record-only) touch live code. No new automatic money movement. Pause, caps, rule 8 and the Pi are untouched.**
- **Strict read freshness (#893; fail-closed).** `_overlap_singles(strict=True)` now also needs the singles memory to have been filled from the account within `CAP_READ_AGE` (120 s). `SINGLES`/`ACCT_POS` carry a `read_at` stamp set only where the account was really read (`_fetch_account`, `open_singles`); a separate stamp is needed because a buy or sell zeroes `at` on purpose. No stamp or older than 120 s: the strict read raises ("open singles read is too old"), so `game_exposure(strict=True)`, `overlap_games(strict=True)` and `_fa_overlap_read` treat it as unreadable and every full-auto extra is skipped. `_overlap_base(strict=True)` returns None when the cached balance read is older than `CAP_READ_AGE` or was cleared, so `killer_overlap` fails closed. A strict singles read judges the stamp of the source it returns (SINGLES' own when it has items). Lenient callers and display lists are unchanged; a healthy full-auto pass refreshes the read first via `cap_bets()`. The one-time hub-path console warning is now tested. Tests: `t_strict_freshness.py` (new); `t_fullauto.py` and `t_acct_failclosed.py` fixtures stamp a fresh read.
- **Polymarket record-only price shadow (#896; default ON, read-only).** `pm_shadow_loop` (watcher daemon thread beside `accuracy_loop`) wakes every 5 minutes and, per shadow league with a game starting within 4 hours, reads the Kalshi winner games the app already holds (under the odds lock, in-memory steps only; Kalshi series read between with no lock held), then reads Polymarket's public market data off the lock and writes one row per matched game (side A) to the new history table `pm_shadow` (ts, league, event, ticker, team, kalshi, poly, sharp, mins, result), 120-day / 200,000-row bound. `pm_shadow_resolve` fills the result from Kalshi's own results (-1 for never settled after 3 days). Reuses `poly_games` (gained optional `timeout`/`headers`; existing callers send exactly what they did). Limits `PMS`: 6 s timeout, 10 s between reads, one pass per 5 minutes, generic client name, no key, no POST. Every step fails silent. Kill switch `CFG["polymarket_shadow"]` (default ON; saved `false` stops reads, writes and the resolver, read per league through `shared_flag`). Nothing decides from it (`t_polymarket_shadow.py` scans engine, watcher and web files). `tools/polymarket_gap_report.py [--db] [--fee-at-50] [--kalshi-fee-at-50]` reads it read-only (gap, beyond-fee count, Brier of Kalshi, Polymarket and the sharp line). Probabilities and counts only; no dollar figures.
- **Exploration floor extended to `sbwin` (#891; skip-only).** The Release 162 floor (`EXPLORE`, `ap_starved`, `_fal_plan`, `_explore_words`) now also caps the hold-route win-chance bar: if its level already skips more than 85% of a league's settled hold-route buys (20+), it may not tighten further. Tighten candidates are still computed; if one would have qualified there is no step either way, otherwise a gated loosen proceeds through the existing path. Per league fail closed (a non-finite `win` row is dropped by the loader). `skipfilter` is deliberately not floored: its evidence rows are slots the gate already skipped, so share skipped is near 100% at any level. Nothing buys, sizes or touches sells, guards, hedges, `SB_WIN_MIN`, Pause, caps or rule 8. Tests: `t_autopilot_explore_floor_sbwin.py`; `t_autopilot_explore_floor.py` includes `sbwin`.
- **Release 162 review nits (skip-only).** `_fal_plan` marks a starved key `dropped` only when a qualifying tighten was really removed, and only those go in `plan["explore"]`, so the daily "skips about N%" line no longer fills the 30-entry `FAL["log"]`. When `ap_starved` raises the league is still held but the card says it "had an unreadable row" (`_unreadable_words`). A borrowed (thin) setting reads "of the pooled leagues' buys it is judged on". `_fetch_account`'s hub early return logs one console line (`HUB_SEEN_WARNED`) the first time it is taken with nothing seen. Tests: `t_autopilot_explore_floor.py`.
- **Log privacy leftovers (display, log and test only).** The decision log's "REAL OFFER not asked/asked" lines carry `est_vs_bar` and `offer_vs_bar` (ratios) instead of dollar fields; the sale record's `est` became `est_vs_offer`; the flex cash-out text no longer names the "under the first offer" amount. `t_log_no_dollars` also scans `log_decision` calls and the flex text. Still logged (open question, not changed): the "real offer for ..." exit-price lines in `watcher/combo_watcher.py` (allowlisted), the sale record's `offer`, `cut_off`, `loss_cut.offer/cost`, `first_offer`, `tries[].offer`, loss-cut clock-retry skip records' `offer`, and the sold note "cashed out for about ...". #891 doc nits fixed.
- **Motion pass 4 (display only).** `watcher/spa/motion9.js` and `motion9.css` (in `MANIFEST.json` after `motion_results.*`): the settled count on the Live Today strip pops once when it really rose between two fresh pictures at most 90 s apart (`countRise`, `MAX_GAP_MS`, feed not stale, tab visible); on a real day change in Results Day view the day chip pops (`dayChanged`) and the first six verdict pills stagger in 30 ms apart (`rowCount`, `MAX_ROWS`); `.tdc` and `.tdsw button` scale .95 while pressed. Transform and opacity only, nothing loops, no digit animation; reduced motion, `data-motion=off` and a hidden tab switch it off. Tests: `t_motion_pass4.py`.
- **Declined-sales report (read-only tool).** The log already existed (`sell_declined_note` into `sell_decline` and `combo_sell_declined.json`). New `tools/declined_sales_report.py --db <copy> [--days N] [--json]` opens `mode=ro` and prints counts and ratios only: holds, pauses (never scored as a no), open, void, unscored, how often holding paid more, less or the same than the declined offer, cut by league, reason, minutes left, offer share of cost and win chance; groups under 20 scored holds flagged "too few". Tests: `t_declined_sales_report.py`.
- **Research tools (offline, read-only, no product change).** (1) `tools/resting_bid_replay.py`: would resting a buy a cent under the ask beat paying the ask? Replays settled buys over the recorded `price_path` with the engine's standing-order fill rule; fill rate, filled vs taker, bootstrap range, PROVE/KILL/INCONCLUSIVE; run on a COPY of the history file by Pete or the Air. (2) `tools/sharp_line_edge.py`: does a de-vigged sportsbook line say a Kalshi NFL winner price is cheap enough to pay the fee? First run: 413 matched games, INCONCLUSIVE (the "cheap by X cents" rule almost never fires). (3) `tools/weather_edge_backtest.py` (`fetch --estimate`, `fetch`, `report`): walk-forward test of free forecasts against Kalshi daily-high temperature brackets; first run verdict KILL (market better calibrated in every slice; even the optimistic maker variant loses). (4) `tools/model_vs_closing_line.py`: planner's base NFL margin curve vs the de-vigged closing line, 2,219 games; verdict KILL under the rule (model not better than the market, gap small, no interval excludes zero). Caches live outside the repo; the only network calls are public data downloads. Tests: `t_resting_bid_replay.py`, `t_sharp_line_edge.py`, `t_weather_edge_backtest.py`, `t_model_vs_closing_line.py`.

**Release 164: a fail-closed guard for combos that allow missed picks (#912, the one live money-path item), Release 163 review nits (#909), a longshot research tool (#911), and a Python 3.9 syntax guard with test nits and dead CSS removed (#913). #912 only refuses; nothing here adds an order, accept or quote call. No new automatic money movement. Pause, caps, rule 8 and the Pi are untouched.**
- **Fail closed on combos that allow missed picks (#910, Kalshi changes #899 / #903; stricter only).** Kalshi's multivariate collections, combo markets, RFQs and quotes carry `allowed_leg_misses`; an ABSENT field means unknown, not "standard". The engine prices, buys, values and settles a combo as "every pick must hit", so a combo that allows a miss would be mis-priced, mis-bought, mis-sold and mis-settled. We only create RFQs and read quotes (never POST a quote). Collections (`leg_misses`, `allows_misses`): absent or null = 0, logged once, until Kalshi's Dec 10 rollout; an explicit non-zero or unreadable value is refused (`find_collection`, `combo_rules`, PROBE skip it). Combo markets (anything with `mve_collection_ticker`; `market_misses`): missing, null or unreadable is UNKNOWN and refused, never assumed 0; unknown is not remembered (`UNKNOWN_MISSES` is process-only, re-read each time), one log line per ticker. The field comes from the create-market payload (`with_market_payload`, `combo_market_refused`) else `GET /markets/{market}`; RFQ answers and quotes are checked only when they carry it; a failed read refuses. `get_offer`, `check_combo`, `carry_quote` refuse a flagged or unknown market, RFQ or quote; our own RFQ is withdrawn by `withdraw_rfq` (a failed DELETE is retried once, then `mark_rfq_unsure`; `get_offer` withdraws in a `finally`); `carry_quote` re-reads an unreadable field (`_flag_known`) instead of pinning it. `accept_offer` refuses a flagged or unknown combo right after the Pause check. Held combos: `combo_legs` remembers a flagged combo (`LEG_MISSES`, saved under `_misses` in the legs cache); `combo_status`, `games_say` (both copies) and `combo_chance_now` never call it lost, won or valued, `autosell_pass` skips it, `edge_stats` leaves it out, and the Mine page shows "Needs review" with no hold or sell entry. Kalshi's own settlement is never overridden. A combo that says 0 behaves byte for byte as before. No new switch. Tests: `t_leg_misses.py`, `t_leg_misses_views.py`, `t_leg_misses_guards.py`.
- **Release 163 review nits (#908, #909; record-only shadow, no money path).** The REAL OFFER log doc now describes the ratios (`est_vs_bar`, `offer_vs_bar`). `pm_shadow_plan` plans only games kicking off within `PMS["near"]` (4 h, same as `PMS_NEAR`): about 48 rows per game instead of up to about 2,000, so the 200,000-row cap is no longer hit in days and `keep_days` (120) applies again; no extra request. `pm_shadow_loop` rests `PMS_BACKOFF` (30 s) after a Kalshi/Polymarket HTTP or network error (a 429 included) before the next league (`pm_backoff_secs`). The pass's first `odds.get` is `cached=True`. `tools/weather_edge_backtest.py` `load_events` reads candles through `cache_file`. Tests: `t_polymarket_shadow.py` section L.
- **Longshot and resting-entry check on our own data (#911; offline research tool, read-only).** `tools/longshot_own_data.py`: for settled single, spread and total entries (never combos), do cheap contracts (under about 10c) lose more than their price implies after the taker fee, and do resting entries beat taker entries? Entries come from `maker`, `ledger` (price recovered from `unit_cost`) and `sb_paper` rows, one per ticker (resting beats real beats paper). Per price bucket: count, hit rate vs price, break-even rate, net cents per $1 after fee with a 90% bootstrap interval resampling whole games. Verdicts use the shared evidence-gate style (70% older / 30% newer split; PROVE, KILL or INCONCLUSIVE; small samples under 40 / 25 / 12 are INCONCLUSIVE). Output is counts, ratios and cents only. Opens a COPY of the history file `mode=ro`: `python3 tools/longshot_own_data.py --db <copy> [--boot 2000] [--seed 1] [--out FILE]`. Caveat printed: resting entries are few real orders vs real plus paper takers, so that comparison is a lean. Nothing in the app reads it. Tests: `tests/suite/t_longshot_own_data.py`.
- **Python 3.9 guard, #824 follow-up tests, dead CSS (#913; chore).** The dev Mac's `python3` is 3.9, CI runs 3.10 and 3.12, prod 3.13. `tools/py39_syntax_check.py` parses every tracked `.py` with `ast.parse(feature_version=(3, 9))` and flags 3.10+ things that parse but fail at run time (`X | Y` in evaluated annotations, `isinstance(x, A | B)`, `zip(strict=)`, `itertools.pairwise`, `aiter`/`anext`, `dataclass(slots=/kw_only=)`, `except*`, a few `typing` names). It runs in the static group as `tests/suite/st_py39.py`; allowlist `ALLOW` is empty. Run by hand: `python3 tools/py39_syntax_check.py`. Test-only: `t_sellbar.py` 6d (one failed sale-bar read is not damage, two fail closed), `t_loop_heartbeat.py` (a heartbeat whose log call raised is logged again next call), `t_res_build_yield_797.py` counts `res_yield` calls from parsed code. Dead CSS: removed `.tdc.prs` and `.tdsw button.prs` from `watcher/spa/motion9.css` (`motion.css` `.prs` always won; no visual difference).

**Release 165: a state-aware loss-cut veto (#924, shadow first, evidence-gated, tighten-only), full auto adjusts Let it ride inside one notch of Pete's slider (#925, evidence-gated), missed-pick guard follow-ups (#917, #919, #920; stricter only), and sale-log privacy (#923). The two money-path items can only hold a sale or move the sell threshold within a fence; nothing here adds an order, accept or quote call. Pause, caps, rule 8 and the Pi are untouched.**
- **State-aware loss cut: a tighten-only veto beside the learned cut (#924; Smart Sell / loss cuts).** The learned loss cut fires on Kalshi's chance alone. The veto (`lcs_review`, `lcs_judge`, `lcs_collect`) also looks at score margin, time left and the model's comeback chance, and can only HOLD a cut the existing guards already cleared; it never sells and leaves the 97% retry rules and the clock retry alone. Each leg under `SL_UNDER` needs a game-winner leg, a fresh live score, a sport model and a pregame chance; the cut is held only if EVERY trouble leg is realistic: model chance at least Kalshi's plus `LCS["edge"]` (0.08), or the comeback table's recovery rate (only at n >= 15) at least `LCS["cb_rate"]` (0.5) AND the model at least Kalshi's chance. Missing or stale data, an unknown league, a spread or total leg, any trouble leg not in play, or any exception means no veto (today's behaviour). Hooked in `auto_sell_now` (so the clock retry reads the same `cut_ready`) and `smart_sell_singles`. **Shadow log** (`loss_cut_state` table, record-only): one row per cut candidate (league, Kalshi q, model q, ESPN wp, comeback rate, margin, minutes and fraction left, period, possession, guard result, would_veto, acted, ticker, `cutval` as a price fraction per contract of payout, never a dollar amount), buffered in memory (`_lcs_note`) so the sell path never touches the database, written by `lcs_flush` from `sale_outcomes` once per bet and reason per 6 hours, outcomes backfilled by `lcs_resolve`, pruned by age and row cap. **Kill switch** `shared_flag("loss_cut_state")` (default on; off means no veto and no rows). **Acts per league only after evidence** (`lcs_acts`, `lcs_tick`, state file `combo_losscut_state.json`): a league switches on at `LCS["min_n"]` (20) finished would-veto games with the realized replay (`_lcs_rows`, per contract of payout) clearing `knob_evidence` and a seeded bootstrap low end above 0 (older 70% / newest 30% split), no freeze or undo hold, one step a week, shared brake not cautious (read live each time the veto is about to act). It is put back off when the held cuts since the step net below zero (`KNOB_HOLD_MIN`). Fee basis is like for like (singles net of fees, combos gross both sides); rows with no usable cut path or ended void or unsettled are not counted. The Pi (`ROLE_BACKUP`) never acts; a damaged state file means no veto; a fresh install with no full-auto file counts as a calm brake, a damaged one as cautious. Plain-English line only on an actual veto: "Loss cut held back: model still gives X% to win". Report: `tools/loss_cut_state_report.py --db <copy of combo_history.db>` (read-only, no dollars). Undo and Freeze (`lcs_undo`, `lcs_freeze`) had no screen in release 165; release 166 wired them (#926, see Release 166 below). Deliberately NOT done: the experimental smart-sell-more path "B" (`more_eval`, key `cutB:`) is not hooked. `t_learnedguards.py` allows `lcs_collect` (reached only from `lcs_review`). Tests: `t_loss_cut_state.py` (mutation checks on the veto rules, the gate, the weekly step, the brake, the Pi guard, void handling and the hook try/excepts). **Correction (#942, #950; see the Release 167 block):** the veto has a time limit and holds singles only. It stands down once about 90% of the game is played, and a combo cut is never held (live `lcs_review` blocks only `kind == "single"`).
- **Full auto adjusts Let it ride (`ride_auto`, #925; Cash out / full auto).** Full auto now layers a small per-league multiplier (`ride_mult`, `L["vals"]["ride:<league>"]`, default 1.0 = just the slider, range 0.75 to 1.4 of the `RIDE_LAM` scale, steps of 0.05; higher sells sooner) on Pete's five-detent slider. **His slider is the start and the fence:** the value may never be more aggressive or more cautious than the min/max `RIDE_LAM` among the detents one step either side (`ride_bounds(idx)`), enforced when moves are offered (`_fal_moves`), when a value is read (`ride_mult`, so a stale or hand-edited file cannot widen it), when a step is saved (`_ride_in_fence`, against the slider as it is at that moment, including the league's whole risk weight smart_lam x swing_base x checkpoint_lam x this) and in the migration. Ride it out (fifth detent), Smart sell and Auto cash-out stay Pete's; it never turns selling on; with Smart sell off or Ride it out the multiplier reads 1.0 and the UI line is hidden. `ride_level()` (wait_value's bankroll multiple) is untouched. Migration: an old integer `ride` is the detent; saved multipliers record the detent they were learned for (`L["ride_idx"]`) and restart at 1.0 when the slider moves; missing or malformed reads 1.0. **One place for the two knobs:** `ride_lam(tickers)` is the only place the slider scale and the multiplier meet; `_ride_group_mults(key)` feeds `_knob_blocked`, which multiplies it into the KNOB_PRODUCT clamp so a `smart_lam` step is refused once the ride multiplier is folded in (a sport or group takes the worst case of its leagues; an unreadable ride record refuses the step). The replay takes a multiplier (`rm`). **Autopilot wiring:** `ride` in `AP_REG` on the shared gate, evidence is the replay/scorecard with the weekly bootstrap gate, at most one 0.05 step a week per record plus the same-week partner rule and two-a-week cap, paper rows at the new value before the next step; braked leagues never loosen (checked at the plan, the brake facts and apply) and a braked league's value below 1.0 reads as 1.0 until the brake clears; freeze `ride` or `ride:nba`; Undo scoped to Let it ride (`ap_undo(rec_only="ride")`). **Ships enabled** with a kill switch, the "Let full auto adjust Let it ride" toggle (`ride_auto`, shared flag); off reads 1.0 at once (`_fa_update` clears the 30 s `_RIDE_LIVE` cache after every save). Display: a line under the slider ("Full auto is managing this: now NBA Balanced+ ...") with Undo, Freeze and Resume in Settings > Cash out and `watcher/spa/settings.js`; steps are logged with band, from and to only, and `ap_chal_view` skips the record so no dollars show. The `your_switches` invariant text ("nothing tunes Let it ride") is rewritten on purpose: Pete's 2026-12-05 exception, with the slider as the fence. Known and left alone: the 30 s read cache is per process (Pi and Mac may differ by up to 30 s), the settings handler's older bool coercion, a replay haircut that applies only to the bolder side. Tests: `t_auto_ride.py` (engine group; mutations checked: flipped direction, dropped fence at moves and read time, dropped weekly limit, dropped ride factor in the product, dropped brake layers).
- **Let it ride replay accounts for the loss-cut veto (tighten-only, evidence only; shipped in develop after release 165, released in 166).** `_RidePasses._hold` removes, from the replay's loss-cut moments, the whole episode of a recorded would-veto shadow row for the same bet (from `LCS["replay_win"]` (150 s) before the row through the same run of cut moments, up to `LCS["gap"]` (6 h) after; a run that breaks is a new unrecorded dip, no veto), only where `lcs_acts(league)` is true now (kill switch on, not the Pi, league on, not frozen, calm brake; re-read on every bet, part of the cache key, so a flip acts at once). Always a subset of the cut moments; missing or stale data, another bet, or any error = no veto, byte-identical to before. Nothing live sells, buys or sizes differently; only the ride evidence the existing gate reads can change. The shared gate and every other replay are untouched. Test: `t_auto_ride_replay_veto.py`.
- **Missed-pick guard follow-ups (#917, #919, #920; stricter only).** Kalshi opened `KXMVECROSSCATEGORY-1MISS-R` ("a combo in which one leg may miss") on 2026-12-04 with collection answers that do not yet carry `allowed_leg_misses` (shows from Dec 10), so every 3 to 8 pick buy was refused: safe, but an outage. Collections are now also skipped by name and text (`collection_names_misses`, `collection_describes_misses`, `collection_unsafe`): a ticker or series containing `MISS` (any case), a title or description with the word miss, or a description that lacks the all-must-hit wording ("only resolve to YES if every associated market resolves to YES") and mentions legs missing counts as allowing misses; `find_collection`, `combo_rules` and `combo_probe` choose among the rest with the old tie rule. "Missouri" is not a signal; an absent description or field with no signal still reads 0. A held combo flagged unknown (`UNKNOWN_MISSES`) is re-read by `combo_legs` at most once a minute (`UNKNOWN_RECHECK`) and never while the account is paused (`acct_cooldown_left`); only a good read clears it (no blind expiry). After a 429 the re-read waits `UNKNOWN_RETRY_429` (25 s) plus up to `UNKNOWN_RETRY_429_JITTER` (5 s) (`_retry_rand`), and a 429 on the fallback `GET /markets/{t}` still refuses but does not count toward the unreadable-field banner (`combo_market_refused`). Two messages: "Couldn't read whether Kalshi lets this combo miss a pick" (`UNKNOWN_WORDS`, `UNKNOWN_ERROR`) vs "Kalshi lets this combo miss a pick and still pay" (`MISSES_WORDS`); a refusal still carries `misses: True`, an unreadable one also `unknown: True`. After 5 unreadable refusals in a row one console line and one push (`misses_alert`, "Check the combo in the Kalshi app; the app refused to buy it.") go out at most hourly; after `RATE_STREAK_N` (20) 429 refusals in a row one line and one push (`RATELIMIT_HOOK`, the watcher's `ratelimit_alert`) at most every `RATE_BANNER_GAP` (6 hours). `check_combo` always withdraws its request in a `finally`; `get_offer` and `carry_quote` fail closed on an unreadable `no_bid_dollars`; `withdraw_rfq` waits `WITHDRAW_RETRY_WAIT` (1.5 s) before its one retry so a 429 does not trigger the 2-hour `mark_rfq_unsure` block. **If a combo shows "Needs review" and you want out: sell it in the Kalshi app** (Portfolio, open the combo, Sell); the planner re-checks an unreadable one about once a minute and restores it when the answer reads. If Kalshi rewords the all-must-hit phrase, collections fail closed (compare the phrase with the collection's `functional_description` first). Tests: `t_leg_misses_followups.py`, `t_release164_followups.py`, `t_pr919_nits.py`; `t_leg_misses.py` resets the re-read window and `t_leg_misses_views.py` had a mis-bracketed `A and B or C` fixed.
- **Sale log privacy (#923; log text only).** The watcher's `estimate_offers` line "real offer for <combo>" printed the held bet's whole-bet offer and sell line, which shows the position size. It now says "Nc a contract (sells at Mc+)" (divided by the contracts held), or "received (amounts not logged)" with no count. The offer, line, cash record and sell decision are untouched; the allowlist entry in `t_log_no_dollars.py` is removed so the static scan covers the line. Reviewed and left: the whole-bet `offer` fields in `log_decision` skip rows and `sell_log` columns (stored learning data the scorecard reads; a per-contract field would need a scorecard migration, a separate decision for Pete), `read_prod_logs` field-allowlisting (`LOG_FIELDS`), and push notifications, which deliberately tell Pete what a bet pays on his own phone. Tests: `t_log_no_dollars.py`.

**Release 166: loss-cut veto controls (#926, #930; the only live money-behavior change: hold-only, no new sells), Let it ride replay accounts for the veto (#937, evidence only), and tests, cleanup and shadow research tools (#932-#936, #938; no live behavior). Nothing here adds an order, accept or quote call. Pause, caps, rule 8 and the Pi are untouched.**
- **Loss-cut veto controls: switch, Undo, Freeze, Resume, Autopilot log line, push (#926, #930; Selling / Smart Sell / loss cuts).** Supersedes the #924 sentence that says the switch is "hand-edit only" and that "no screen calls" Undo and Freeze. `loss_cut_state` (default on; it can only hold a cut back and does nothing until a league's own record passes the evidence gate) is a normal shared setting: CFG defaults, `SHARED_KEYS`, `WATCHER_SYNCED`, the watcher `SYNCED` and `SET_KEYS`, a toggle on the Mac settings (`switch("loss_cut_state", ...)`) and the phone settings (`settings.js`, `tgl('loss_cut_state', ...)`) right under the Let it ride toggle. Off means cuts sell exactly as before #924 (`lcs_on` reads `shared_flag("loss_cut_state")`). `lcs_view()` / `lcs_html()` (Mac) and `lcsLine()` / `lcsAct()` (phone) show one line, which leagues the app is holding cuts back in ("The app is holding back loss cuts in X ..."; the hold-back runs under its own switch, not Full auto), with Undo and Freeze, or Resume once frozen (frozen: "Frozen: no loss cuts are held back until you Resume.", because Freeze stops the hold-back, so cuts sell as before; the phone buttons carry aria-labels like "Freeze loss-cut hold-back" and the phone toggle greys out with Auto cash-out / Smart profit-taking off); hidden when the switch is off. Undo (`lcs_undo_act`) undoes every league that is on (`lcs_undo`, keeps it off 14 days). Freeze (`lcs_freeze_act`, one global key `LCS_ALL = "*"`) stops the veto holding anything and stops it stepping a league on; Resume lifts it. Watcher actions `lcs_undo` / `lcs_freeze`; Pythonista `lcs-undo` / `lcs-freeze` / `lcs-resume`. A damaged state file is never rewritten: the buttons refuse and say so in plain words. When the veto holds a cut, `lcs_flush` saves one plain line to the state file's `held` list (newest 20), "Loss cut held back in <League>: the model still gave it about N% to win, so the cut waited.", shown on the Autopilot log (`full_auto_view`) and in the `fal_report` knobs, once per held cut. When a league's veto turns ON through the gate, `lcs_tick` writes the `self-tuning loss cut state` log line and queues one push (`LCS_BUF["push"]`, handed to the watcher's notifier by `knob_pass`) in plain words with no dollar amounts: the league, what changed and where to stop it. `lcs_tick` saves its next-run time even when `sell_log` does not exist yet (no more "no such table: sell_log" on every call). Hold-only; with no evidence behavior is identical to before. Tests: `t_loss_cut_controls.py` (registration in every key list; each control flips real `auto_sell_now` behavior: switch, Freeze, Resume, Undo; damaged file; log lines; turn-on push through the real gate; no-`sell_log` tick; mutation checks including the combo-path veto in `auto_sell_now`). **Correction (#942, #950; see the Release 167 block):** the veto has a time limit and holds singles only. It stands down once about 90% of the game is played, and a combo cut is never held (live `lcs_review` blocks only `kind == "single"`).
- **Loss-cut cleanup (release 165 review nits, #933; no money behavior change).** The phone Settings help for `loss_cut_default` no longer quotes a dollar gain (it says the past-data gain was small and possibly flat); a test fails if that help text or any `tgl(...)` help for the loss-cut switches contains a dollar sign. `tools/loss_cut_state_report.py` builds its read-only `file:` URI with `pathlib.Path.as_uri()` so a database path with spaces, `?` or `#` opens the right file (tested).
- **Let it ride: real replay tests and review nits N1-N5 (#927, #932; selling behavior unchanged).** `t_auto_ride_replay.py` (engine group) seeds settled combos, recorded prices and real Kalshi offers into the history database and runs the real `_ride_load` -> `_RidePasses` -> `_replay_real` -> shared gate (`t_auto_ride.py` keeps its fakes for plumbing). It proves: the loader reads the seeded bets; a notch that sells sooner helps the bets it moves and hurts none, one that sells later gives up sales; the gate takes exactly one 0.05 notch, nothing more on a second look the same week, then one notch every other look, and stops AT the one-detent fence even though the evidence wants more (positive control); a Cautious slider never saves above 1.0 and a Bold one never below 1.0; a win world loosens a Balanced slider one notch; the kill switch, Smart sell off and Ride it out make the real loader read nothing and take no step; the step log has no dollars. N2: `_ride_stored` stays cached 30 s on the slider, Smart sell and the kill switch; a save in this process drops it at once, a brake or step from another process reaches this one within 30 s (a brake only tightens or parks, so accepted). N3: a Pi watcher without the full-auto file sells at the plain slider while the Mac applies the multiplier, so they can differ by one notch at most, inside the fence (documented in `ride_lam`). N4: when a league's multiplier is not 1.0, `ride_mult` no longer calls `smart_params` and two knob reads on every evaluation; the league's risk weight is cached per (league, single) next to the stored values and dropped with them (fresh read, save here, or `ride_cache_clear`); the fence is still applied on every read; tests count the calls. N5: the phone Settings wording for the Let it ride full-auto toggle says turning it off only sets the saved adjustments aside, and turning it on again brings them back (inside one step of the slider) unless Undo was pressed first.
- **Let it ride replay accounts for the loss-cut veto (#937; tighten-only, evidence only).** Closes the gap that `_RidePasses` -> `_replay_real` cut at every moment the guards allowed, even where the live veto would have held, so ride evidence could be mis-measured. Only `_RidePasses._res` changed: after `_cut_guard_ts`, the new `_RidePasses._hold` removes cut moments the veto would have held. `_replay_real`, `_knob_replay_at`, the shared gate (`ap_gate`, `knob_evidence`, bootstrap, weekly limit, row counting) and `_ride_load` are untouched. A moment is removed only when: the kill switch `loss_cut_state` is on and this is not the Pi; `lcs_acts(league)` is true now (league on, not frozen, brake not cautious, state file readable; the same test the live hook uses); and a recorded shadow row (`loss_cut_state`, `guard='ok'`, `would_veto=1`) for this very bet (combo: its market; single: its pick) sits within `LCS["replay_win"]` (150 s) of the cut moment. Anything else (no table or row, a row that would not veto or a guard held anyway, another bet or too far in time, league off, kill switch off, damaged file, the Pi, any error: `lcs_replay_rows` and `_hold` catch everything) leaves the moments as they were; the result is always a subset, so the veto can only delay or avoid a sale in the replay. The shadow table is read-only here (never created). Known limits: the shadow log writes one row per bet and reason per 6 hours, at the first cut candidate, which stands for the whole episode, so the replay holds every cut moment from 150 s before the row through the same run (no break over `SL_GAP` between cut moments) up to 6 h (`LCS["gap"]`) after; a run that breaks is a new unrecorded dip with no veto. Holding only the first moments would show a short dip's benefit and hide a long dip's cost (30 short-dip winners plus 30 long-dip losers read +1.5 window-only, -24.7 whole episode, -181.0 no veto, in the review's mixed world; the test reproduces the direction), so the result is the veto as the shadow log recorded it, not a bound either way. A bet the live veto held only partly is replayed as held for the whole run. Rows exist only since the shadow log started and inside `LCS["days"]`; older bets replay as before. Veto state is read on every replayed bet, so a flip acts at once even on the cached 25-minute look. A row with an unusable time is skipped alone. What can change live: nothing is sold, bought or sized differently by this code; only the ride evidence the weekly gate reads can differ for leagues where the veto is on and shadow rows exist, so the existing gate may take or decline one 0.05 step it would otherwise have judged differently (every other limit as before: one step a week per league, the slider's one-detent fence, brake and freeze rules, paper check, Undo). With no shadow rows or the kill switch off the replay is byte-identical. Tests: `t_auto_ride_replay_veto.py` (held cut flips the evidence; identical results with the kill switch off, league off, frozen, cautious brake, damaged file, the Pi, errors, would-not-veto rows, guard-held rows, stale or distant rows, other bets, no table, rows past the keep window; held set always a subset; gate still takes 0.05 steps inside the Cautious and Bold fences with and without the veto; no dollars in the step log); `t_auto_ride_replay.py` unchanged.
- **Maker drift shadow report (#934; offline research tool, no live behavior).** `tools/maker_drift_report.py` answers what `resting_bid_replay.py` left open: after a resting bid would have filled, did the price move against us? Reads a private read-only copy of `combo_history.db` (`Path.as_uri()` + `mode=ro`, paths with spaces work), makes no Kalshi call, never imports the engine, places no order, changes no setting; nothing in the app reads it. For each settled single, spread or total buy the replay's fill rule would have filled (a bid one cent, or `--cents`, under the ask, filled when a later ask goes `MAKER_THROUGH` under it), it measures the mid-price move 5, 15 and 60 minutes after the fill (`price_path`) against the same horizons for a taker who paid the ask. Net edge vs a taker, cents per contract: (resting drift minus maker fee) minus (taker drift minus taker fee). Splits (league, bet type, bid-ask width at the fill) are descriptive, not gated; the few real resting fills (`maker` rows, mode on) get their own mean drift. Fees: taker `FEE_RATE x p x (1-p)`, order rounded up for 10 contracts; the maker fee is the observed ratio on real resting fills when there are at least 3, else assumed equal to a taker's (cautious), with a quarter-fee sensitivity (Kalshi's maker schedule is unconfirmed). Gate (15-minute horizon, bootstrap resampling whole games): PROVE needs mean edge of at least 1 cent and a 95% low end above zero; KILL is the whole range below zero; else INCONCLUSIVE, always under 20 filled bets, with a small-sample caution under 100. A PROVE only means Pete may decide about widening `maker_mode`; nothing changes automatically. Output is cents and counts only. Run: `python3 tools/maker_drift_report.py --db <copy of combo_history.db> [--cents 1] [--boot 1000] [--seed 1] [--out FILE]`. Test: `t_maker_drift_report.py` (seeded PROVE, KILL and INCONCLUSIVE incl. a straddling mix, splits, path with spaces, byte-identical file, degraded file, real fills).
- **`_one_per_combo` pin (#935; test only, finding).** `_one_per_combo` is defined once and called once (the "bar" branch of `_edge_decay_check`), and `_leg_set` builds the `leg` key once in the "bar" loader, so there is no copied gate logic to merge. The ROADMAP item "Dedupe `_one_per_combo` in `ap_gate` / `ap_chal_rows` counts" really means making those two count one quote per combo; they count every quote today. `t_one_per_combo_pin.py` shows a combo quoted `min_n` times passes `ap_gate` now and would not once deduped, so that change moves when autopilot steps may fire: a money-path behavior change needing its own measurement and Pete's go. NOT made.
- **Gate count impact report (#936; offline research tool, shadow only).** `tools/gate_count_impact_report.py` measures how much counting every quote (#935) matters. It opens a private read-only copy of `combo_history.db` (`Path.as_uri()` + `mode=ro`), makes no Kalshi call, places no order and writes nothing back; it imports a throwaway copy of the engine file only to call the engine's OWN `_fal_load`, `_fal_moves` and `ap_gate` (nothing re-implemented), then drops it. For every registered autopilot setting and key (the tighter and looser neighbour of its start value) it compares the verdict as today with the verdict with one quote per combo (`_one_per_combo`, earliest quote of each leg set): rows counted, changed bets, mean edge (cents per changed bet), bootstrap low end (cents), gain share (percent), PASS or HOLD both ways, and whether verdict or row count differs, plus a summary of PASS-today-HOLD-deduped (and the reverse). Only the combo bar (`bar`, from `league_shadow_q` joined to `quotes`) carries a leg set, so only it can move; other settings are listed as unchanged by construction. Settings are judged from their start values; a saved autopilot position is not read. A table or setting it cannot read is named under `settings_not_readable`; with nothing readable the result is `NO DATA`; a missing history or engine file exits 2 with one plain line. Cents, percent and counts only: no ticker, game or dollar balance. Run: `python3 tools/gate_count_impact_report.py --db <copy of combo_history.db> [--now EPOCH] [--out FILE]`. Decision, not made here: if PASS-to-HOLD differences show up, deduping the gate needs Pete's go. `ap_gate`, `ap_chal_rows` and every setting behave exactly as before. Test: `t_gate_count_impact_report.py` (no difference, a PASS that flips to HOLD when deduped, same verdict with fewer rows, degraded / empty / missing file and engine, path with spaces, byte-identical file, no ticker or dollars, `ap_gate` does not call `_one_per_combo`).
- **`t_ap_chal` day-boundary flake (#938; test only).** `t_ap_chal.py` used the wall clock for `NOW` and built rows at `NOW - 1 day + 0..41 s`, then re-ran the pass at `NOW + 2`. The panel day is the Pacific date minus 4 hours, so it rolls over at 12:00 UTC in winter and 11:00 UTC in summer; within about 40 s before a rollover the rows landed on two panel days and "a recent day is rewritten with late results" failed (seen on CI for #937 about 11:59 UTC on Dec 6). `NOW` is now the current time snapped to 12:00 Pacific of that date, 8 hours from either rollover. The test also replays the scenario at fixed instants 20 s and 5 s before, at, and 5 s after the rollover for both offsets, and checks an unpinned clock 5 s before a rollover does split the rows. No engine or money change. Other tests that use `NOW = time.time()` with `_panel_day` (`t_autopilot_share`, `t_autopilot_stake`) compute the day from the instant they stamp the row with, so they do not split; not changed.

**Release 167: the loss-cut veto stands down late in the game (#942; hold-only, singles only, the only live money-behavior change), winning-day streak chip and toast (#943; display only), BTC and gas paper shadows (#945; record-only), reliability nits (#946), and two offline research tools (#944, #947). Nothing here adds an order, accept or quote call. Pause, caps, rule 8 and the Pi are untouched; no new automatic money movement.**
- **Loss-cut veto stands down once about 90% of the game is played (#942; Selling / state-aware loss cut; tighten-only).** The veto (#924) had no time limit, so it could hold a losing bet to the final whistle, when a comeback is unrealistic and the model is least trustworthy. `LCS["late_elapsed"]` = 0.90 (inclusive): once that much of the game is played the veto does not hold and the normal loss cut goes ahead. It uses the game clock the veto already collects (one number for every sport, soccer's counting-up clock included; overtime counts as late). Any trouble leg being late is enough. A missing or unreadable clock means no hold. The Let it ride replay follows the same rule (a replayed cut moment that is late, by the recorded score line, is never held; an unreadable clock counts as late). Shadow rows recorded with 10% or less of the game left, or with no clock, are not read by the replay or the weekly evidence check; new rows for late spots record "would not hold". The weekly evidence check scores "holding" the way the live rule would have played it, for cuts the app really made: **singles** are re-scored from their own recorded price path (which keeps recording after the sale): from the row's time, the first moment the game is 90% played with the pick still under the cut line, "held" is the after-fee sale value there (latest recorded bid within the sell-age window, less the fee); a later dip after the late mark counts; a pick back above the line when late, or already decided before the late stretch, is scored as it ended; a single with no prices after the row, no readable clock, no bid at the late moment or a no-side pick is left out, never scored on how it ended. **Combos that were cut are not counted at all** (their prices and offers are recorded only while held, so after the sale there is nothing to judge the late stretch by, and scoring on the final result would favour switching the veto on), and to keep that true in live code a combo cut is never held by the veto even when the league's switch is on from singles' evidence; only singles are held. The shadow log records one leg per row (the weakest leg; for a single, the pick) and its clock for every row. Shadow rows age out after 120 days but a single's price history is kept only about 30 days, so the singles evidence window is about 30 days. It can only remove a hold: never adds a sell, order or buy, never changes when the normal loss cut decides, never touches a guard. Tests: `t_loss_cut_late_game.py` (before and after the cutoff, exact boundary, missing and unreadable clocks, each sport's clock including overtime, the setting being the real knob, the whole review path), plus replay and evidence cases in `t_auto_ride_replay_veto.py` and `t_loss_cut_state.py`.
- **Winning-day streak chip and toast, and day-control polish (#943; display only).** From two winning days in a row a small green chip ("N days up") sits in the Today strip's top line. A winning day has at least one settled bet and profit above zero; days with no settled bets are skipped, a losing or flat day ends the streak, today counts once up and neither adds nor breaks the streak while empty, and a losing today shows no chip. It reads the day rows the Results screen already loads, so it appears once Results has been opened on that phone. At 3, 5, 7, 14 and 30 winning days in a row the app says "N winning days in a row" once (confetti when motion is allowed), a few seconds after the "Day in the green" toast so they never overlap; a phone's first look is silent (it only remembers where the streak stands), a reload never replays one, and the memory holds keys only, no money. The Week/Day switch and day chips get the same pressed shrink as the rest of the app, and the chip gives one small pop when the count changes. Dollar amounts still never count up. No layout shift (the chip lives in the strip's existing top line; tested at 390 and 360 px), reduced motion or `?nomo=1` removes pop, confetti and shrink, and errors in the new code are swallowed. New file `watcher/spa/streak.js` (in `MANIFEST.json` right after `today.js`). Tests: `t_streak.py` (streak math, words, milestone memory, css and manifest) and `test_streak_ui.py` (page; phone screenshots when `SHOTS` is set).
- **Bitcoin daily and weekly gas paper shadow (#945; Fair prices and data; record-only).** Measures, on paper only, what buying YES or NO at the ask a little before close on Kalshi's `KXBTCD` (hourly Bitcoin ladder, last four hours, a pass every 10 minutes) and `KXAAAGASW` (weekly gas, last three days, a pass an hour) would have returned after the taker fee. Places no order, holds no stake, needs no key, nothing decides from it. It reads the public open-markets list and keeps a strike only if its YES ask or NO ask is 2 to 98 cents. Table `ns_shadow` (created on first use); `nss_resolve` fills in Kalshi's results every 30 minutes (a market unsettled after 3 days is marked -1 and ignored). **Kill switch `nonsports_shadow`, default ON**, also read from the shared settings file. Rows older than 120 days are pruned and the table is capped at 200,000 rows. Every failure is swallowed; a crossed book or unreadable price writes no row; market reads take no lock; writes briefly share the history file's write lock (like the Polymarket log) and touch only its own table; it makes no request if the history file will not open. Listed in `FAL_NOT_WIRED` ("Bitcoin daily ladder practice run", "Weekly gas practice run"), deliberately NOT in `AP_REG` (nothing steps). Return maths: YES at ask `a` pays `result - a - 0.07*a*(1-a)`; NO at its ask pays `(1-result) - no_ask - 0.07*no_ask*(1-no_ask)` (smooth fee, not rounded up per order). Entry rule fixed in advance: the last snapshot at least 30 minutes (Bitcoin) or one day (gas) before close. Pre-registered hypothesis H1: NO at the ask on upside Bitcoin strikes whose YES ask is 2 to 35 cents (a third party measured +1.4 cents, not significant; that is the prior, not our result). The report resamples whole Eastern-time calendar days (13 hourly ladders of one day ride one Bitcoin path), only H1 gets a verdict (COLLECTING under 60 settled days, PROVE, KILL, INCONCLUSIVE), every other line is EXPLORATORY, and weekly gas is count-only (120 days of log never reaches the 60 weeks a verdict needs). `python3 tools/nonsports_shadow_report.py --db <copy of combo_history.db>` (read-only, no network, counts and cents only). A verdict changes nothing by itself; any money use needs a separate decision. Not built on purpose: AAA/EIA gas data and a Bitcoin spot feed. Tests: `t_nonsports_shadow.py` (exact rows and fee-net returns, window and dead-strike rules, swallowed failures, kill switch, cap and prune, resolver, isolation, day-level bootstrap, H1-only verdicts, the real watcher loop on a fake clock, report lines, read-only, tool and engine agree on every constant).
- **Reliability nits (#946; Reliability and rate limits; no sizing, selling, veto or gate change).** (1) `fetch_series_raw(series, pause_429=False)`: with `pause_429=True` a market page read pauses briefly on HTTP 429 and retries that page up to `SERIES_429_TRIES` (2) more times, honouring `Retry-After`, capped at `SERIES_429_CAP` (3 s), default 1 s then 2; after the last try it fails as before; other errors are never retried. Only the Polymarket shadow pass (no lock held) turns it on; `fetch_series` and `fetch_markets` keep the default, so every caller holding `odds.lock` still fails fast on a 429 with no sleep. (2) `RATE_STREAK` (the fallback combo market read's rate-limit counter, updated from several threads) is guarded by `RATE_STREAK_LOCK`; behaviour unchanged. (3) `pm_shadow`'s 200,000-row cap was checked (drops rows past the keep window, then rows more than `max_rows` behind the newest id; the id is the primary key so it is a lookup, not a scan) and now has a direct test. (4) The `carry_quote` test checks the real return (lowest YES among open quotes, ignoring closed or out-of-range ones, none when nothing usable, own request withdrawn exactly once and untouched when trading is held or someone else's request is open). Tests: `t_reliability_nits_167.py` (mutation-tested).
- **Kalshi incentive scan (#944; offline research tool, no live behavior).** `tools/incentive_scan.py` asks what resting orders would earn from Kalshi's liquidity incentive program (reported to end Jan 1 2027 unless renewed; it counts programs running past that) per dollar, against what a fill costs (maker fee plus the drift measured on our own resting fills). Public GET requests only (no login, key, order or cancel), never imports the engine, changes nothing live. It reads the active liquidity programs and each top market's public order book, finds the reference price (walk down from the best bid until one fifth of the target size is covered), assumes `--size` (100) contracts resting each side with the pool split half per side, and works out our share, the reward in cents per dollar resting per day, the cost per fill and the fill room. If the public endpoint is unusable it says so and falls back to a proxy (open markets ranked by 24h volume per cent of spread, which shows where a quote would be busy, not what it would pay). Run: `python3 tools/incentive_scan.py [--db <copy of combo_history.db>] [--size N] [--top N] [--out FILE] [--json]`; three `RESULT` lines: `incentive_api`, `incentive_scored`, `incentive_verdict` (`WORTH_A_LOOK`, `NOT_WORTH_IT_AS_MODELLED`, `PROXY_ONLY_NO_REWARD_DATA`, `INCONCLUSIVE`). Assumptions printed in every report: `period_reward` read as 1/100 of a cent (check against a market page), per-tick discount ignored, maker fee from at least 3 real resting fills else the taker formula, drift only with at least 20 replayed fills. Cents, ratios and counts only. Any live resting order for incentive capture needs Pete's decision and tax paperwork first. Test: `t_incentive_scan.py` (fake responses, no network: reference-price rule, both book shapes, share and reward maths, proxy fallback, unreachable Kalshi, read-only history, no engine import, GET only).
- **Ladder consistency report (#947; offline research tool, no live behavior).** Inside one game "over the higher number" can never be likelier than "over the lower number"; if recorded prices ever broke that order, buying the lower strike's YES and the higher strike's NO would pay at least one dollar. `tools/ladder_arb_report.py --db <copy of combo_history.db>` reads `price_path` (private read-only copy, no Kalshi call, never imports the engine, places no order) and checks each game's spread and total strike ladders for a crossed pair (higher-strike bid above lower-strike ask by more than both fees). Prints `RESULT ladder_counts` (pairs compared, locks seen net of fees in cents per contract, games, longest streak in minutes) and `RESULT ladder_verdict` (`NONE_SEEN`, `LOCKS_SEEN`, `INCONCLUSIVE` under 200 pairs). A count is a ceiling, not a profit estimate (rows a minute apart, size at the touch unknown, legging risk, per-series fee schedule unconfirmed); `LOCKS_SEEN` only means an order-level check is worth designing, and trading on it needs Pete's decision. Nothing reads it and there is no switch because there is no live path. Test: `t_ladder_arb_report.py`.
- **Replay never holds a combo cut; review-finding fixes (#950; Selling / Let it ride replay, Live page, Reliability).** Live `lcs_review` blocks only `kind == "single"`, so a combo cut is never held live, but `_RidePasses._hold` still looked up `("combo", market)` shadow rows and removed combo cut moments, which skewed the evidence behind the automatic 0.05 ride step. `_hold` now returns `cut_at` untouched for a combo, so replay and live agree; old combo shadow rows are ignored by the replay. `_lcs_rows` skips an `acted=1` row whose kind is not `single`, so old held-combo rows are no evidence for the veto gate. Streak: `Streak.now()` reads Results' day rows only when `S.res.day_today` equals today's date, so an app left open past midnight cannot carry yesterday's snapshot through a losing day; the Today button's spoken label now includes the streak words (`Streak.words`); a `Streak.chip` error can no longer break the Today strip. `incentive_scan`: the API-supplied ticker is percent-escaped (`urllib.parse.quote(ticker, safe='')`) in the order book path. Tests: `t_auto_ride_replay_veto.py`, `t_loss_cut_state.py`, `t_streak.py`, `t_incentive_scan.py`, `test_streak_ui.py`.

**Release 168: the spending-cap check may reuse a fresh combo record when only the balance request is throttled (#957, MONEY-GATE; substitutes a fresher spend record for an older one, the one money-path item), shadow readers stay out of the account reads' way (#956), measure-only leg-miss logging and report (#953, #955, #959), and review nits (#954, #958, #960). Nothing here adds an order, accept or quote call, a new way to buy, or a change to size, price or bar. Pause, caps, rule 8 and the Pi are untouched.**
- **Account read keeps the combo record when only the balance request is throttled (#957, issue #168; Reliability and rate limits, Spending caps; MONEY-GATE).** An account read is four requests (fills, settlements, positions, balance). The balance request is last, so a 429 on it threw away three good reads, and for the next seconds every cap check, standing-orders pass and panel sizing failed closed straight from the shared cooldown, about 12 times an hour on the live Air. Now `_fetch_account`: when only the balance request fails with a transient error (429, 5xx, timeout, dropped connection) after the in-line retries, the read still FAILS for every caller exactly as before (no bets, no balance, the same note, the same shared cooldown on a 429, `ACCT_FAIL["step"] == "balance"`); the only difference is that the fresh combo record is kept aside in `ACCT_PARTIAL` (never in `ACCT_CACHE["value"]`, so no balance consumer ever sees it). `cap_bets` (the one rule for every cap: combos, ideas, Buy straight, killer deals, standing orders) may use that record when its own read failed, and only when ALL of these hold (`acct_partial_bets`): the switch is on; the record is at most `ACCT_PARTIAL_AGE` = 20 s old on BOTH the monotonic and the wall clock (measured from when the read began; the monotonic clock stops while the Mac sleeps, the wall clock does not; a negative or NaN age is refused); the key ID is the one the read actually used; every combo's legs were read (else nothing is kept, a left-out combo would under-count spend); and nothing has written `ACCT_CACHE["at"]` since. A buy, sale, hedge or any newer read writes it (`_AcctCache` drops the record on any write to "at" or "value", and a write while the read was running keeps nothing), so a record can never hide money that moved after it was read. It only wins when it is fresher than the old fallback (the last good read, still accepted up to `CAP_READ_AGE` = 120 s, unchanged), so it never accepts anything older than the rules already did; past 20 s, or on any doubt, `CapUnknown` as before. **Switch `acct_partial_cap_read` (shared_flag; Settings file or CFG): ON unless turned off.** Off = the old behaviour exactly. It ships on because it can only substitute a fresher spend record for an older one; it opens no new data path and changes no size, price or bar. The shared cooldown starts at once on a balance 429, before the record is assembled; an error while assembling it still comes back as the usual failed read. **Deliberately not done:** no balance cache or haircut for sizing (`sizing_base` already accepts a cached balance up to 600 s old, and a haircut would lower the saved sizing base, so it would not be tighten-only in effect; panel sizing still fails closed on an unreadable balance); no change to dedupe (background reads already share one read through `_ACCT_FLIGHT` and the 60 s cache); selling paths, cooldown length, retries and the live loop's bypass are untouched. Each engine copy (E, H, A) has its own record. Tests: `t_acct_partial_cap_read.py` (read unchanged on a balance 429, reuse inside the age also in the cooldown with 0 requests, expiry at 20 s and negative age, invalidation by buy/sale/newer read/changed key ID, unread combo, fresher-only rule and the 120 s fallback unchanged, sizing not helped, kill switch, auth and non-transient errors not partial, no dollar figure printed); also `t_kalshi_ratelimit.py`, `t_kalshi_ratelimit_paths.py`, `t_pr919_nits.py`, `t_release164_followups.py`, `t_leg_misses_followups.py`.
- **Account-read partial record: two hardening items (#960).** After the record is saved, the engine checks the account-write counter once more and drops the record if a buy or sale stamped the account cache in that tiny gap, so a stale record can never be left behind. A new test proves the age handed back is the larger of the monotonic and wall-clock ages. The "usable exactly at the limit" boundary check no longer mixes real clocks with float arithmetic at the 20 s edge (it could fail on a slow runner); it uses fixed, exactly representable values on both clocks. The 20 s limit and all production behaviour are unchanged; nothing prints a figure. Test: `t_acct_partial_cap_read.py`.
- **Shadow readers stay out of the account reads' way (#956; Reliability and rate limits; measure-only shadows).** The measure-only shadow readers also hit Kalshi's public `/markets` from the same machine, uncoordinated with the account-read cooldown (`ACCT_COOL`). The nonsports shadow (`nss_run`, Bitcoin and gas) and the Polymarket shadow (`pm_shadow_pass`) now skip their pass while `ACCT_COOL` is active and try again next cycle (no request, no row, no error log). Before each Kalshi read they wait a bounded random 0 to 5 seconds (`SHADOW_JITTER_MAX`, `shadow_jitter()`), with no lock held (not the odds lock, not the history-store lock), and re-check the cooldown after the wait. Helpers `shadow_cooling` and `shadow_jitter` are in the engine; an older engine without them runs the watcher pass as before. Shadow-only: no account read, order, sizing, spending-cap or buying code changed, the kill switches `nonsports_shadow` and `polymarket_shadow` still win first. Test: `t_shadow_stagger.py`.
- **15-minute commodity window log (measure only; Fair prices and data).** Records Kalshi's 15-minute up/down commodity markets (every `fifteen_min` series in the Commodities category, found by `c15_discover`: gold, silver, WTI, Brent, natural gas, copper, platinum, palladium; coffee exists but has no open market) every ~15 s into `c15_snap`, with settled outcomes in `c15_result`, so `tools/commodity15_report.py` can say whether buying a side near 20 cents with a resting sell a few cents higher beats holding, after the fee and the spread. Places no order, reads no account, nothing decides from it. Kill switch `commodity15_shadow` (default ON); capped at 800,000 rows and 21 days; shares the shadow cooldown and jitter. It can only become live later through the shared evidence gate plus an Opus review of the money path. Full details: the Release 176 section ("15-minute commodity window log").
- **Leg-miss combo pricing report (#953; Fair prices and data; offline research tool, measure only).** Kalshi combos that let one or more legs miss and still pay (`allowed_leg_misses` above 0: the "1MISS" collection today, the planned "2MISS" collection from 2027-01-01) are refused by the engine (#910). `tools/leg_miss_report.py --db <copy of combo_history.db>` measures whether Kalshi's price for them is fair against our own leg-probability model: private read-only copy of the history file (reuses `resting_bid_replay`), no Kalshi call, never imports the engine, no order, no switch (no live path), no dollar balance in the output. It reads `quotes` and `refused_quotes`; a quote counts as leg-miss when `allowed_leg_misses` (or `misses`) is above 0, else when its source or a leg ticker contains `MISS`. Our chance it pays is the chance at most k of n legs miss (`at_most_k_miss`, independent legs); Kalshi's implied chance is stake over pays; the gap is ours minus Kalshi's in cents per dollar of payout. Output `RESULT leg_miss_counts` and `RESULT leg_miss_verdict`: `NO_DATA`, `INCONCLUSIVE` under 200 quotes, then `KALSHI_CHEAP` / `FAIR` / `KALSHI_RICH` by the mean gap against a plus or minus 2 cent band. Caveats: legs in one game are correlated, prices exclude the fee, a quote is not a fill. A cheap verdict only means a paper study is worth designing; trading on it needs Pete's decision. Test: `t_leg_miss_report.py`.
- **Leg-miss quote logging (#955; Fair prices and data; measure only).** The `quotes` table now has a nullable integer column `allowed_leg_misses` (the name the report already reads). Migration: `store_open` runs `alter table quotes add column allowed_leg_misses int` (failure or "duplicate column" ignored), then checks `pragma table_info` and sets `STORE["miss_col"]`; additive, old rows stay NULL, opening again is harmless; if the column cannot be added, `store_quote` falls back to the old insert so no quote is lost. `store_quote(..., misses=)` writes the count only when Kalshi's answer explicitly carried it (the quote's own field, else the combo market's answer via `note_seen_misses` into the bounded process-only dict `SEEN_MISSES`; `quote_misses` picks it in `get_offer`); missing, null or junk is NULL, never assumed 0. Only quotes that reach `store_quote` are recorded, which are combos the #910 guard already allowed, so the report keeps saying `NO_DATA` until the refused-price logging below (or a later Pete-approved change) supplies leg-miss rows. Unchanged: which combos are bought or refused, pricing, sizing, selling. Nothing reads `SEEN_MISSES` or the column in a decision; no new switch. Test: `t_leg_miss_logging.py`.
- **Refused leg-miss combo prices (#959; Fair prices and data; measure only, never bought).** To have data before the 2MISS collection opens, the engine keeps the price of a combo it refuses for allowing leg misses, without ever buying it. Rows go to a NEW table `refused_quotes` (ts, source, sport, n, legs, stake, pays, allowed_leg_misses, hours), created with `create table if not exists` (safe on old files), not `quotes`, because `quotes` has about ten readers (predictor, back-test, `resolve_quotes`, shadow logs) and `resolve_quotes` would even mark such a row won or lost on the all-picks-must-hit rule. `note_refused_quote` logs only when data we already hold carries both an explicit `allowed_leg_misses` of 1 or more and a price: source `refused_market` uses the create-market payload's `yes_ask_dollars` (indicative, not firm); source `refused_quote` uses an open quote (YES price = 1 minus its NO bid) from a request already made. Called from the refusal branches of `get_offer`, `check_combo` and `carry_quote`, as bare statements before the existing `misses_refusal`, so the refusal and its return value are identical. No new requests (no RFQ, GET or POST). At most one row per combo per `REFUSED_GAP` (30 minutes), process-local and bounded (2000 entries, cleared when full). The whole helper is inside `try/except Exception`; it touches no `CTX["offers"]`, never raises and returns nothing. `load_quotes` in the report also reads `refused_quotes` when it exists. Unchanged: which combos are bought, priced, refused, valued or sold; no switch; no automatic money movement. Tests: `t_refused_leg_miss_quotes.py`; `t_leg_miss_logging.py` test E also allows the logger to read `SEEN_MISSES`.
- **Release 167 nits (#954; Selling learned loss cut, Live page; no price, cap, veto or sell decision changed).** `_lcs_rows` (loss-cut state replay) now skips every row whose kind is not "single" BEFORE the one-per-game evidence dedupe, so a combo row (a shadow cut) can never use up a game's evidence slot ahead of a single (`t_loss_cut_state.py`). `t_auto_ride_replay_veto.py` gains a single-only `run_gate` test. Streak chip (`watcher/spa/streak.js`, `today.css`): the chip shrinks first and truncates with an ellipsis, then the profit figure, while "Today" and the arrow never shrink, so a 4-digit profit on a 360px phone stays on one line; `plan` flags a streak running past the 60-day look-back as `capped` and `milestonePlan` then yields no keys, so a milestone key no longer re-fires daily past 60 days (`t_streak.py`).
- **UI nits (#958, issue #169; display only).** Streak (`watcher/spa/streak.js`): a streak unbroken down to the oldest day Results has loaded may really have begun on a day that is not loaded, so `plan` now flags it `edge` (a lower bound). An edge streak celebrates nothing (no milestone keys, same as `capped`), and the chip and spoken label read "N+ days up" / "at least N winning days in a row". A streak that ends on a real losing day is unchanged. Settings (`watcher/spa/settings.js`): the "Today's limit" row and its "Used today" line now use the shared `fmtMoney` rule like every other row instead of hand-built text; slider value units and the fixed help sentences were left alone. Nothing is bought, sold, sized or stored. Tests: `t_streak.py` (edge plan, milestones, chip and words, a settings.js check).

**Release 169: loss-cut shadow and report work (measure only), a safer Freeze/Resume on an unreadable full-auto file, a no-notifier warning, streak and Clean sheet celebrations (display only), a phone boot fix with browser storage blocked, and two tighten-only account-cache nits (#963-#970). Nothing here adds an order, accept or quote call, a new way to buy, or a change to size, price or bar. Pause, caps, rule 8 and the Pi are untouched.**
- **Release 170 small nits (#963; Reliability, Autopilot Freeze, Alerts; no money behavior change).** (1) `tools/gate_count_impact_report.py` loaded a helper script at import time; that now happens only when the report runs, and its output is unchanged. (2) Freeze and Resume fail closed when the saved full-auto file is damaged or unreadable: the button says in plain English that it can't read the state and that nothing was frozen, and leaves the file exactly as found instead of writing over it. (3) When the watcher's background checks run with no notifier set up, their phone alerts have nowhere to go; the watcher now logs one plain line each time, and Settings > The Mac > Alerts shows a short heads-up. No alert is sent or held differently and no new request is made. Known narrow case left on purpose: if the file reads fine but its `caution` or `brake` part is damaged, Freeze is refused while the knob autopilot keeps treating a damaged caution record as cautious (an existing, tested rule); both are safe directions. Test: `t_small_nits_170.py`.
- **Loss-cut shadow rows keep every leg's game clock (#964, issue #171; Paper recorders, `loss_cut_state`; measure only).** A shadow row used to record the game clock (`frac`, share of the game still to play) of only its weakest leg. It now also stores a new optional text column `leg_fracs`: a short list, one entry per leg, with the ticker, side, the market's chance and that leg's share of the game left (empty when the leg has no fresh in-play score). Old rows stay empty. The column is added the first time the table is opened (the same add-if-missing step as the other columns); every existing column and every reader that names its columns is unchanged. No gate, bar, size, sale or veto reads it; it uses only scores already in memory, so no new request. Exception-safe: if the extra column cannot be written the row is written the old way, and any error building the list leaves the column empty. Test: `t_shadow_leg_fracs.py`.
- **Loss-cut shadow report summarises every leg's clock (#966, issue #174; Tools, `tools/loss_cut_state_report.py`; measure only).** A third part uses `leg_fracs`: for rows that carry it, it counts how often the lowest leg clock differs from the stored weakest-leg `frac`, and how often more than one leg has under half the game left. Rows with no list are counted `absent` and skipped; a list that cannot be read (bad JSON or wrong shape) is counted `unreadable`; neither stops the report. It ends with one `RESULT leg_fracs ...` line of counts, no dollar or account amounts. The file is still opened read-only and no decision reads the data. Test: `t_loss_cut_leg_fracs_report.py`.
- **Loss cuts that decided to sell but have no recorded sale (#967, issue #175; Paper recorders / reports; measure only).** Some shadow rows say the cut decided to sell (`acted=1`) yet no later sale was recorded, so existing reports skip or mis-score them. New read-only `tools/loss_cut_acted_final_report.py` counts those rows and joins each to the combo's final settled result already stored in the shadow table (`out`: won, lost, or void/never settled; empty until settled). It prints counts only (total with no later sale, settled won, settled lost, unsettled/unknown with void counted as unknown) plus a `RESULT` line, with no dollar amounts, tickers or keys. A "later sale" is a `sold` row in `sell_log` for the same combo at or after the shadow row's time. It opens the history file read-only, makes no network request, and counts a missing table or column as zero with a note. `tools/loss_cut_state_report.py` is untouched. Test: `t_loss_cut_acted_final.py`.
- **Post-sale prices for combos and the combo loss-cut veto (#191; released in 170; Selling / state-aware loss cut; hold-only, evidence-gated).** Supersedes the #942/#950 sentences that say combos are never held and that cut combos are never counted. New record-only table `combo_post_sale` (`pse_pass` from `record_view`, bounded: 180 s gap, 120 rows a combo, 40 combos, 3 days, 40000 rows, pruned past the evidence lookback plus an Undo hold; no network, no sleep, never odds.lock). `_lcs_held_late_combo` scores a cut combo against the late-held value (discount x chance x combo haircut; unknown never counts, never zero). Combos are their own gate pool, state key `league|combo` (`_lcs_key`; `lcs_acts(lg, kind)`), so singles' evidence never turns combos on; live `lcs_review` blocks combos only when `guard_ok` and the combo pool is on (hold-only, same 90% stand-down, same fail-closed rules). The one Undo and Freeze cover both pools. Decision change to review: `_lcs_rows` now counts old `acted=1` held-combo rows (excluded by #950) toward the combo pool; those predate #942's late stand-down. The automatic loosen unlock for the loss-guard knobs (`_lg265_loosen_ok`, `MORE_PROG_MIN`) has since shipped in #193 (#988) in Release 170 (replaced by `lg_marker` / `more_prog_floor`). Not done: learning `BRK_LIVE`/`HEDGE_LOCK_*` (no adequate judge). See `docs/changes/191-post-sale-evidence.md`. Tests: `t_post_sale_evidence.py`. Review fixes: held late value needs a complete record (every unsettled leg's game late, or decided before the late mark with nothing settled and clocks readable; the final all-settled row never counts), uses the lower of the two discounts, held-combo rows count only from `LCS_COMBO_HELD_FROM`, Freeze of a league also freezes its combo pool.
- **Streak nits (#965, issue #173; display only; `watcher/spa/streak.js`, `today.css`).** (1) A brand-new account whose loaded history is only winning days has no losing day to mark where the streak began, so it was treated as "at least N" and its 3/5/7 day cheers were held back for good. Now a step at or under the number of winning days we can see is celebrated once, because it is true whatever older days hold. It is remembered on the phone under a start-free key (`edge:3`, `edge:5`, `edge:7`; same `cw_streak` storage, in try/catch), so a reload or later refresh never repeats it. A phone's very first look is still silent, a streak past the 60 day look-back is still silent, the toast is the same plain "N winning days in a row" with no dollar amount, and the chip still says "N+ days up". (2) On 320 to 380 px phones the chip shrinks to the flame and the count (the spoken label keeps the whole phrase), keeps its room, and the page does not scroll sideways; wider phones are unchanged. Tests: `t_streak`, `test_streak_ui`.
- **Clean sheet celebration (#968, issue #176; Live page / Today; display only; `watcher/spa/clean.js`).** Already celebrating (all display only): the Sold sheet and win/loss sheets, Cheers (a combo or leg that won while away, profit milestones, first win and first green week, Full auto step), Delight (day in the green, new autopilot lesson, hero count-up), and the 3/5/7/14/30 winning-day streak toast with confetti. Missing was a moment for a day with several wins and no loss. Now, when today reaches three wins with no loss while the page is open, one toast "Clean sheet: N wins, no losses today" and one soft transform-only pulse of the Today strip. No dollar amount shown or stored. Once per day: the memory (`cw_clean`) holds only calendar days, in try/catch; with storage blocked a per-page-load memory still keeps it to once a day. Silent on a phone's very first look, on reload, and on an upgrade onto a day that is already clean (the day is just remembered); it needs a watched step from under three wins on the same page load. A loss today means no clean sheet that day. Timing: the toast and pulse wait 5300 ms together (like the streak toast) so the win toast for the win that earned it, and any winning-day toast, is read first and not replaced (the app has one toast slot); the streak toast now waits 10600 ms so it never lands with the Clean sheet one. The day is remembered when the step is seen, not when the wait ends, so a redraw or reload inside the wait never doubles or replays it. Reduced motion: the words show, the pulse does not. Fits 320 px. No network, no money logic. Tests: `t_clean`, `test_clean_ui` (incl. a pending-to-won third win: win toast first, Clean sheet after), `test_streak_ui`.
- **App boots with browser storage blocked (#969, issue #177; Reliability, phone app; display and settings only).** Some browsers (certain private windows, "block all site data") throw on every read and write of the phone's saved settings, and the app then showed nothing (`Cannot access 'S' before initialization`). Cause: `watcher/spa/common.js` read the saved tab and league straight from `localStorage` while building the main state object `S`, with no safety net. Those two reads now go through a tiny helper that returns nothing when storage throws (the pattern the rest of the app already uses). With storage working nothing changes; with storage blocked the app opens on Live and the NBA/default league and choices (tab, filters) are not remembered after a reload. Test: `test_boot_storage_blocked` (every storage call throws; the app must render, switch tabs, and raise no uncaught page errors).
- **Two small safety nits on the partial account read (#970, issue #178; tighten-only).** (1) Emptying the whole account cache (`ACCT_CACHE.clear()`) now also drops the partial cap-read record (release 168), counts as an account write, and leaves the cache in its starting state (never read), so a stale partial read can never be reused after a clear. Nothing in the app calls it today; this closes the hole for later code. (2) A new test forces the exact order of the gap race (a buy or sale stamps the cache right after the record is saved) and proves the record is dropped, the read still fails, and the cap check fails closed; the code already guaranteed this, so no code change for that item. Test: `t_acct_partial_cap_read.py` (checks 6o, 6p, 6q).

**Release 170: autopilot steps on evidence instead of the calendar (#984), full auto learns which leagues or bet types to leave out and how much panel budget to use (#987), post-sale combo prices and a combo loss-cut veto (#986), loss guards that loosen on evidence with hard outer floors (#988), a read-only "What full auto is doing" status (#981), five offline measure-only research tools and an early-cut shadow recorder (#975, #976, #978, #980, #982), and UI and test fixes (#973, #977, #979, #983, #985). The money-gate changes are #984, #986, #987 and #988; each is evidence-gated, and each keeps Pause, caps, rule 8 and the Pi untouched. No new way to buy and no order, accept or quote call was added.**
- **Toast follow-ups (#973, issue #179; display only).** A streak that ran to the oldest loaded day is remembered under `edge:N`; when more history loaded and its start became known the same step used another key and could toast twice. The two keys are now one step, so each milestone toasts at most once. The Clean sheet (5300 ms) and streak (10600 ms) toasts re-check that Live is still showing when the wait ends and are skipped if you left (the day or step stays remembered). `today.css` comment fixed. Tests: `t_streak.py`, `test_streak_ui.py`, `test_clean_ui.py`.
- **Small nits (#977, issue #183; display, logging, cache bookkeeping).** The SPA has one toast slot: the win, Clean sheet and streak toasts hold it (`celebHold` in `common.js`) for their wait plus showing, and a 6 s score toast arriving inside that window waits (`celebWait`) unless the page is hidden. "No notifier" is logged once per loop per process (`note_no_notifier`), not every ~10 minutes; the Settings flag still turns on at the first call. `ACCT_CACHE.clear()` sets `at`/`value` first, then deletes the rest, so a reader never sees an empty cache; `pop`, `popitem`, `setdefault` and `del` also count as a write and drop the partial combo record. No read, cap, price or order decision changed. Test: `t_nits_183.py`.
- **`test_gtabscroll` flake (#979, issue #184; test only).** The test, not the app, was at fault: fixed 0.3 to 1.0 s waits let a touch drag's momentum glide still run on a slow runner. New `settle()` polls the row's `scrollLeft` until unchanged for 5 samples (0.1 s apart, bounded 6 s) and the tap-target lookup polls (bounded 3 s). Assertions unchanged. No app code changed.
- **Two small delights (#983, issue #186; UI only).** A green "Best in 7 days" tag on the Today strip (`record.js`) when today has settled bets, is in profit and beats each of the last 7 days that had settled bets (at least two; a tie does not count); one soft toast a day when the page watches today climb into that spot, queued through `celebHold`; remembered by calendar day only (`cw_best`); silent on first look, reload and an already-best day. The first win of the Pacific day says "first win today" (`Delight.firstWinPlan`, `moments.js`). No dollar figure counts up (owner rule). Tests: `t_record.py`, `test_record_ui.py`.
- **The winning-day toast waits its turn (#985, issue #192; UI only).** The "Day in the green" toast used to replace the win toast on the same fetch. `dayMoment` and `dayToast` in `delight.js` now wait behind the win, streak and Clean sheet toasts via `celebHold` / `celebWait`, hold the slot for their own showing, and re-check when their turn comes. Hero glow, the one-a-day rule and reduced motion are as before. A combo that settles as a win over the live feed now holds the slot (`celebHold`) and its plain "X won" text is skipped, so the first-win toast is not replaced. Test: `test_delight_toast_192.py`.
- **"What full auto is doing" (#981, issue #187; Autopilot card; display and reporting only).** One read-only status at the top of the Autopilot card (`faStatus` in `watcher/spa/fullauto.js`; engine `ap_status_view(st, now, prog)` next to `fal_progress`, `fal_view` carries it as `status`, `fal_report` adds `ap_status_lines` to the `source=autopilot` log). A headline, a brake line, and every autopilot setting in exactly one state: Moving (changed in 30 days), Waiting for data (X of Y bets, the gate's own `min_n`), Held (brake careful or the 2-week Undo hold), Frozen, Steady, Off or Unknown. Also Let it ride per league (`_ride_stored`, so a brake-parked value shows as parked) and the loss-cut hold-back shadow per league against `LCS["min_n"]` (20). Anything unreadable shows Unknown, never a guess; the view never raises; no balances or dollar text; 44px tap targets; no animation. Nothing trades, sizes, sells or steps from it. Test: `t_autopilot_status.py`.
- **Early-cut shadow recorder and report (#982, issue #188; Selling loss cut; measure only).** Pete's question: should the fixed half-game clock (`SL_DEFAULT["prog"]` 0.50) exist at all? At exactly the `stop_loss_leg` branch that returns "too early in the game", `_ecs_note(...)` first queues one in-memory row when every other guard passed (game, league, share of game left, lead, the live model's chance, price, the clock floor that held it, the held two-sided book if already in `BOOK_DEPTH`, and a would-cut flag when the model is at least 2 cents under the net price). The answer `stop_loss_leg` returns is unchanged. Bounds: one row per pick per 15 minutes (`ECS["gap"]`), queue 300, table 5000 rows / 60 days, own try/except, no network, file or database call; kill switch `ECS["on"]`. The sale follow-up pass calls `ecs_tick`, which writes the new `early_cut_shadow` table and fills `leg_out` from the public results `lcs_resolve` already reads (at most 100 markets). Rows are pick-level, so combo rows are a proxy. `tools/early_cut_report.py --db ~/combowatch/combo_history.db` is read-only (`mode=ro`), no network, and replays "cut early when the model says the pick is worth 2+ cents less than the net bid" against holding, net of fee, with the shared evidence gate shape (oldest 70% gain with t >= 2 on 10+ rows, newest 30% on 3+, bootstrap 5th percentile above 0, 20+ would-cut rows). RESULT lines `early_cut_counts`, `early_cut_h1`, `early_cut_verdict` (COLLECTING | QUALIFIES | FAILS). Test: `t_early_cut_report.py`. (#193 below reuses this evidence.)
- **Research tools, profit sweep round 2 (#975, #976, #978, #980, issues #180, #181, #182, #185; offline, measure only, nothing in the app reads them).** Four standalone commands Pete runs by hand, all with the same safety pattern: no order, no account call, no import of trading code (the fee rate is read from `FEE_RATE` as text), no `~/combowatch`, never inside an app loop (so never under `odds.lock`); public GETs only, enforced by an allowlist in code; 0.4 s gap, Retry-After honoured, 4 tries with doubling back-off, hard `--max-requests` cap (2500), stop after 3 give-ups in a row; answers cached under `~/dev/research/<name>` so reruns resume; anything cut short prints INCOMPLETE, exits 2 and gives no verdict. Fee = ceil to the cent of 0.07 x series multiplier x p x (1-p). Gate (cents per contract, whole Eastern-time days as the unit where days move together): COLLECTING under 60 days; PROVE needs the cell picked from the OLDEST 70% of days (mean above 0, 100+ contracts there), a seeded bootstrap 5th percentile above 0, 60+ days, 200+ contracts and the newest 30% positive; KILL when the bootstrap high end is below 0; else INCONCLUSIVE; quarter Kelly on the lower-bound win rate is an INFO line only. A PROVE only justifies a forward shadow, never a trade. Output is cents, fractions and counts only, no dollars, balances or tickers. Run `--estimate` first (sends nothing). No network in tests.
  - `tools/flscan_report.py` (#975): does any price band and side of a Kalshi non-sports series win more often than price plus fee? About 14 whitelisted series (`WHITELIST`, `--series`), taker at the ask (2 to 98c) and a paper resting maker (bid + 1c, filled only if the next hourly candle trades through it, a quarter of the taker fee via `MAKER_FEE_MULT`, so optimistic), quotes at 24h, 4h and 1h before close, bands 2-10, 10-35, 35-65, 65-90, 90-98c. Lines: `RESULT fls_counts`, `fls_cell`, `fls_verdict`. Test: `t_flscan_report.py`.
  - `tools/wxtail_report.py` (#976): H1, the cheapest tail brackets (YES ask 2 to 6c) of daily-high-temperature markets settle YES more often than ask plus fee; H2, buying the tail NO returns under 1 cent (INFO only). Default 8 city series, 120 days, only the two tail brackets per city per day (`--ladder` adds the middle for the overround). 1c asks are reported apart and never count. PROVE only if both the 24h and 4h entries PROVE; KILL if the high end is below 0 at both. Limits: no book depth in hourly candles, no NWS forecast column. Lines: `RESULT wx_counts`, `wx_h1`, `wx_verdict`, `INFO wx_h2`. Test: `t_wxtail_report.py`.
  - `tools/polygap_report.py` (#978): when Polymarket's price for the same non-sports question differs from Kalshi's by more than fee plus a slippage allowance (`--slip-c` 1c), does buying the cheaper Kalshi side make money? Only the daily Bitcoin and Ethereum "above X, 7PM ET" ladders against Kalshi `KXBTCD` / `KXETHD` (central 5 thresholds per day, strike within one dollar), marks 50 and 20 minutes before close; Fed, CPI and jobs markets are not matched (titles cannot be paired reliably). Polymarket is a signal, never a place to buy. Honest first result: Polymarket's daily crypto books are nearly empty (367 of 390 probe pairs had under 100 lifetime volume, skipped by `--min-poly-volume` 100 and counted), leaving about 25 scored pairs in 40 days, so the verdict stays COLLECTING (`INFO polygap_thin`); rerun as the books deepen. Legal note: Polymarket's international exchange is not available to US residents, its US product needs an account, state eligibility and Pete's explicit opt-in, VPN or borrowed accounts must never be used, and income is reportable; none of that is needed for the measurement. Lines: `RESULT polygap_counts`, `polygap_h1`, `polygap_verdict`. Test: `t_polygap_report.py`.
  - `tools/macro_report.py` (#980): H1, cheap economic-release brackets (CPI, core CPI, payrolls, unemployment, Fed, GDP, core PCE; YES ask 2 to 6c) settle YES more often than ask plus fee; default 400 days, entries at 168h, 24h, 4h, 1h, tested at 24h and 4h. NOT built: Kalshi versus a public nowcast or consensus (no key-free point-in-time history; revised numbers would be look-ahead). Macro has about 30 release days a year, so 60 days takes about two years of history and the verdict may stay COLLECTING; the tool never stretches days or lowers a gate. Smoke run (700-request cap, 5 of 10 series, INCOMPLETE): 15 release days, cheap brackets lost money, nowhere near the bar. A real run needs a higher `--max-requests`. Lines: `RESULT macro_counts`, `macro_h1`, `macro_verdict`. Test: `t_macro_report.py`.
- **Autopilot steps on evidence, not the calendar (#984, issue #189; Autopilot; MONEY-GATE, Opus money review).** Pete: "that is another hard limit for no reason." The weekly wait between steps, the 14-day wait before loosening bet size, cap share, open bets or a budget share, and the two-loosenings-a-week cap are gone. A setting takes its next step when enough NEW settled bets (settled after its last step; bets that justified a step never count again) have come in AND the shared proof gate passes on those new bets only. The card and log say "waiting for 12 more settled bets", not a date. `ap_pace_n(rec)` is the new-bet need for a LOOSENING: 20 for bar, Smart Buy level, skip filter, `sbwin`, timing, Let it ride and game limit; 25 for open bets (`FAL_OPEN["min_n"]`); 40 for budget share, bet size and cap use (`FAL_SHARE`, `FAL_RISK`, `EXPO["dollar_n"]` 20 is the floor); each is `max(20, the record's own minimum)`, so it follows those constants. A tightening is never paced (it needs only the gate's own 20, or the CLV early path, or edge decay with its 14-day cooldown). New valve `AP_DAY_MAX = 6`: at most 6 steps in any rolling 24 hours (stamped in `lessons["stepslog"]`, two days kept, at most 200); it holds back only a loosening, is re-checked at the write, and a tightening or put-back still counts toward it. Unchanged: tightening never held back, loosening needs a not-cautious brake, bet size and cap share still need `_ap_quiet` / `_ap_risk`, bounds and step sizes, Undo (14-day `AP_HOLD`), Freeze, master switch, fail closed on unreadable saved state, Pete's outer limits never written, the #265 exit-knob lock and the weekly exit-knob stepper (`knob_tune`). Still on a calendar on purpose: the 28-day stale-bar ease-back (`FAL["stale"]`), the 14-day thin-league revert (`FAL["judge_max"]`), `EDGE_DECAY["cool"]`, `AP_HOLD`, `knob_tune` and the weekly sale-bar, loss-cut and line-edge steppers. Judging: a LOOSENING step is judged after 3 new settled bets (`KNOB_HOLD_MIN`, putting it back only tightens); a TIGHTENING step only after `ap_pace_n` new bets (putting it back is a loosening); tightenings of bet size, cap use and timing are marked judged and never put back. Money-review fixes: a loosening is never marked "kept" early; if the soft brake fired after a risky loosening it is put back at once; only one loosening at a time (waits while another setting's last step is an unjudged loosening, at most one per plan) and at most `AP_LOOSE_DAY_MAX` (2) per rolling 24 hours, separate from `AP_DAY_MAX`; a moved setting with no readable last-step time (`_ap_since_ok`) never loosens, a damaged `since` is never replaced for a loosening, a plan action with no `pace` snapshot is refused at the write unless it tightens; after a loosening was put back for losing, that setting waits twice the pace (`_ap_pace_need`); loosening still needs twice the sample (`loose_mult` 2) for open bets, budget share, bet size and cap use. Tests: `t_autopilot_evidence_pacing.py` (new); the autopilot tests that encoded the old calendar were updated and `t_autopilot_daily_skip` was removed.
- **Full auto learns which leagues or bet types to leave out and how much panel budget to use (#987, issue #190; Autopilot; MONEY-GATE, Opus money review; both settings skip-only).** Pete: "full auto should be able to adjust almost everything as long as there is evidence to support it." Two new records. `excl:<league>`, `excl:@combo`, `excl:@single`: leave a weak league or bet type out of full auto's buys; start 0 (included), 0 or 1, at most 2 leagues at once, never both bet types, never the mixed-sports key. `pbudget:all`: the share of the daily panel budget used; start 1.0, 50% to 100%, never above Pete's number, 5-point steps (at most 3 per tightening, one step back when loosening). `CFG["panel_budget"]` is never written; `FaShareGuard` applies the learned share in the buy pass and can only skip a bet. Same gate (oldest-70% pick, newest-30% agree, net of fees, bootstrap lower bound above 0, minimum sample 40). Leaving something out needs a higher bar: `FAL_EXCL["out_min_n"]` 60 bets and a Bonferroni-corrected bound (`FAL_EXCL["tests"]` 10). Putting a league back or giving budget back is a loosening and needs ALL of: brake quiet 14 days and not cautious (`AP_NEEDS_QUIET`), twice the sample (80), #984's pace of new settled bets on its own key with the gate passing on that fresh window (both are in `AP_PACE_SPEND`, so `ap_pace_n` is 40), non-negative readable closing-line value (10+ rows), the paper double-check with no thin-data relax, not frozen or held, master switch on. Tightening floor: a second league is not left out, and the budget share is not cut again, within 2 days of that record's last step (`_tight_floor_wait`, at the look and again at apply). Cross-blocks: leaving a league out and a bet-size or cap-use move block each other in the same week. The budget key is the colon form so an older version after a rollback skips it as unknown. The budget guard judges the share against the smaller of Pete's panel budget and today's cap. A learned value with no recorded move time is never given back. Quarter-Kelly cap on the EXISTING `stake` record (0.5x to 1.5x; base stake itself is not new): an increase above Pete's size is refused unless the typical bet, as a share of Pete's bankroll (read raw from his saved file; missing or broken refuses), is at most a quarter of the Kelly fraction (p/l - (1-p)/w) measured on full auto's own settled bets, checked at plan and again at write; coming back up to Pete's size is never blocked; a learned size above Pete's with no stored Kelly numbers reads as Pete's size until re-earned. Outer limits (bankroll, daily cap, loss limit, streak limit, max open bets, Pause, master switch) never written; unreadable saved state fails closed. Undo, Freeze, Back to start and Drift cover both records; log wording "Left NBA out of full auto's buys". `watcher/combo_watcher.py` and `fullauto.js` are generic over records. Not done: a weekly review of a left-out league. Test: `t_auto_size_mix.py`.
- **Post-sale combo prices and the combo loss-cut veto, details beyond the Release 170 paragraph above (#986, issue #191; hold-only, evidence-gated, Opus money review).** (A) record-only: new table `combo_post_sale(ts, combo, q, lost, legs)`, one bounded row per cashed combo that a loss-cut row names, written by `pse_pass` from `record_view`; combo chance is the product of the legs' chances (a settled-no leg is 0 and flagged lost; a leg with no chance, an open leg with no live chance, or two open legs from one game gives None, never zero); each leg stores ticker, chance, settled state and share of the game left (`_pse_frac`). Bounds: one row per 180 s per combo, 1440 rows a combo, 40 combos at once, 3 days, stops once every leg settled, `PSE['max_rows']` 60000, pruned hourly (`PSE["keep"]` = lookback + 14-day Undo hold + 7 days); no network, no sleep, never `odds.lock`, never raises, off on the Pi and with `loss_cut_state` off; a combo's slot is freed when it leaves the view. (B) combos have their own pool, state key `league|combo` (`LCS_COMBO`, `_lcs_key`); `lcs_acts(lg, kind)`; every fail-closed rule applies; mixed-league combos never on; freezing the base league also freezes `nba|combo`. Evidence is `_lcs_held_late_combo` (from the cut, the first moment a leg under `SL_UNDER` has its game 90% played gives the modelled sale value using the LOWER of Kalshi's usual discount and the discount logged at the real sale; "how it ended" only on positive evidence, a gap of more than 3x `PSE['every']` or a later undecided row makes it uncounted). `lcs_review` blocks for combos only when `guard_ok` and `lcs_acts(lg, "combo")`; `auto_sell_now` only ever sets `cut_ready[t] = False`, so it can never create or speed a sale. Held (`acted=1`) combo rows count toward the combo pool only from `LCS_COMBO_HELD_FROM` (2026-12-07 00:00 UTC). One Undo and one Freeze cover both pools; Settings, log, held note and push say "NBA combos". Not included: (C) automatic unlock of the loss guards was done separately in #988; (D) learnable `BRK_LIVE` and `HEDGE_LOCK_*` stay watch-only (no judge for them). Tests: `t_post_sale_evidence.py`, `t_loss_cut_state.py` (drives the real `auto_sell_now` with the combo pool on).
- **Loss guards loosen on evidence, with hard outer floors, details beyond the section "Loss guards unlock on evidence" (#988, issue #193; Selling; MONEY-GATE, Opus money review).** `lg265_loosen_ok` is now a force-off only: `false` or a damaged or non-boolean value never loosens; missing or `true` lets the evidence decide. It survives `_knob_save` rewriting a damaged file (the copy is kept as `.damaged.<timestamp>`, never overwritten, and the marker is written `false`). A loosening is a trial: kept only after `LGU_KEEP_N` (10) fresh settled bets that the looser setting actually CHANGED (none = stays pending and blocks more loosening), and put back on its own if going back would have gained; one watched loosening per league at a time across all five guards. Hard floors never crossed: `sl_prog` 35%, `sl_drop` 10 points, `sl_checks` 3, `sl_span` 180 to 600 s, `sl_gap` 120 s; `sl_feed_age` and the fresh-score, in-play, two-sided-book and halftime safety floors never loosen. `sl_checks`, `sl_span`, `sl_gap` start at their bound, so they only loosen back toward the start from a tightened value (4 to 3, 210 to 180 s, 270 to 300 s). `sl_prog` below its 50% start is per league: `ecg_gate` (ported from `tools/early_cut_report.py`, parity-tested with the constants pinned) replays the league's own `early_cut_shadow` rows in [proposed clock, 50%), one result per real game and side (date-and-teams part of the ticker), comparing the cut with the LATER cut at 50% else holding; the floor steps 45, 40, 35 only while each wider window also qualifies, and a step also needs the strict `ecg_unlock_gate` (30 would-cut results since the league's last step, t of 3, bootstrap 2.5th percentile); COLLECTING, FAILS or unreadable stays at 50%. The sell path trusts a saved `sl_prog` under 50% only while the league's fresh in-memory verdict backs it (`stoploss_params` uses `max(saved, more_prog_floor(now, league))`, memory only, verdicts older than 6 hours count for nothing); under 50% both `stop_loss_leg` and singles B also need the live condition (`early_cut_live`, via the shared `early_cut_cond`); singles B keeps `max(learned, 0.50)` unless the fixed gate and live condition hold and clamps `sl_drop` to the 20-point start. The older smart-table fallback in `stoploss_params` uses the same `more_prog_floor`. `MORE_PROG_MIN` is gone (dead code). Log wording: "the loss cut can now act earlier: 45% of the game instead of 50%"; Undo, Freeze, Back to start and Drift cover the steps; a Loss guards row in the status view and Full auto tab. Known limits: later-cut comparison uses the latest recorded later row of the pick (no row at exactly 50%; none means hold to the end); the combo branch of `stoploss_params` is not model-gated, as before; the report's per-league section mirrors the engine's gate but not the strict one. Brake, `sl_feed_age`, the judge, Pause and caps unchanged. Tests: `t_lossguard_unlock193.py` (new), `t_lossguard265.py`, `t_knobpr567.py`.

**Release 171: UX polish (#993), evidence-paced loosening follow-ups with a cross-system lock between autopilot and the loss guards (#994), a bet-size answer cache (#995), a fix so the early-cut and loss-cut recorders fill (#996), and nits (#997).** Nothing new is bought, and no size or price changes. Pause, the caps, the loss limit and the master switch still bind; anything unreadable fails closed.
- **UX polish from the Release 170 review (#993, issue #194; screen and wording only).** One toast shows at a time. "Day in the green" shows before "best day", or is skipped when the best-day toast is coming. A live-score toast waits at most about 6 s behind a celebration (was about 21) and is dropped if the slot is still held. Loss and other generic toasts wait for a showing win toast instead of replacing it (and re-check the slot after waiting, so a newer win toast is not covered); an urgent `alert` (cash out, decide now) never waits, and a win no longer gets a second plain toast. "Day in the green" only shows on the Live page. The Today button's spoken label now includes "Best day in the last 7 days". Plain-English rewrites ("games where it would have held a cut back", "the earliest point in a game it may cut a loss"). A league whose loss-cut hold-back is active reads "On", not "Moving". State tags: waiting and steady are neutral, held and frozen are muted, all readable (4.5:1) in light and dark. Reduced motion keeps the "Day in the green" words and drops only the confetti and glow. On phones Let it ride, loss-cut and loss guards fold under one "More detail" (44px). Tests: new `tests/suite/test_ux_polish_194.py`; `t_delight`, `test_delight_toast_192`, `t_nits_183`, `t_autopilot_status`, `t_lossguard_unlock193` updated.
- **Tools hardening (#992, issue #195; tools and words only).** `tools/flscan_report.py`, `wxtail_report.py`, `macro_report.py` and `polygap_report.py` checked only the first URL against their allowlist; each now installs an `AllowlistRedirect` handler (default opener `SAFE_OPENER`) that re-runs `Client.allowed()` on every hop; an off-list redirect is refused as a plain HTTP 3xx give-up after one request, an on-list one is followed. The polygap price-history cache file is now `h<first 32 hex of sha256(whole token)>.json` (`token_cache_name`); old prefix-named files are never matched (refetched; the old file can be deleted by hand). Kelly typical stake (`lessons["kelly"]["base"]`, a dollar figure) was checked: `fal_view`, `full_auto_view`, `ap_status_view`, `ap_status_lines` and the learner-health row never carry it, so it is unchanged; a test plants a marker and fails if any view carries it. The autopilot status view's loss-guard "Early-cut check" line says "the early-cut evidence is stale (last refreshed about N hours ago)" when `ecs_tick` keeps exiting early and the 6-hour verdict has aged out; a never-read verdict keeps "no fresh look yet". Words only (`more_prog_floor` unchanged). Tests: `tests/suite/t_tools_hardening195.py`.
- **Auto-size and league-exclusion follow-ups; the two loosening locks see each other (#994, issue #196; MONEY-GATE, every change only more careful or a put-back faster).** (1) Saved Kelly numbers no longer go stale: a bet-size multiple above Pete's size must still fit a quarter of Kelly on Pete's saved bankroll, and once a pace of new settled bets (`ap_pace_n("stake")`) has come in since they were saved, or their saved time is missing or unreadable, the Kelly share is measured again on full auto's own settled bets and the multiple comes down to the largest one that fits; no readable bets or no edge means Pete's size; the result is always between Pete's size and the gate's multiple, never higher. (2) A brake that fires after a loosening now reverts it at once for every setting that needs the quiet record: `AP_NEEDS_QUIET` covers `stake`, `capuse`, `excl` and `pbudget`; a revert is not held by the cautious-brake or day-count rules. (3) Leaving a league out stays a tightening and unpaced: the 60-bet minimum in `_excl_out_ok` counts all rows as before. (4) Autopilot's one-unjudged-loosening lock (`_ap_loose_busy`) and the loss guards' one-trial-per-league lock (`lgu`) now see each other: a loss-guard loosening waits while any autopilot loosening is unjudged (ignored while full auto is off), and an autopilot loosening waits while a loss-guard trial is still watched, for at most 14 days from its start (`LGU_BLOCK_MAX`, the autopilot's judging age), so a trial the weekly run cannot judge cannot block forever; it still holds the loss guards' own loosening of that league. No readable start time or an unreadable `combo_knobs.json` still blocks (fails closed). Each side reads the other's saved file straight from disk (no lock, no deadlock). Loosening only, at the look and again at the write; tightening, Undo, reverts and verdicts are never held. The status card names the wait (another autopilot loosening, a loss-guard loosening still being checked, or "the loss guards' saved numbers can't be read"); the loss guards' weekly note says so when it skips a league only because of an autopilot loosening. Known limit: the Kelly re-measure uses the same window as the gate (`FAL["days"]`). Tests (`tests/suite/t_auto_mix_followups.py`): the Bonferroni divisor across bet counts and win rates, the old Kelly formula where a loss is not a whole dollar, the quiet-brake check at the look only and at the write only.
- **Bet-size cache and more follow-ups (#995, issue #197; MONEY-GATE, only more careful, faster or clearer).** `_lgu_trial_state` returns `'bad'` (still blocks, fails closed, shows the unreadable note) for a trial start more than a day in the future instead of treating it as open; up to a day ahead is an ordinary open trial. `_stake_kelly_cap_cached` keeps the Kelly re-measure answer for `STAKE_CAP_TTL` (60 s) on the live clock only, keyed on the saved Kelly numbers, the multiple, Pete's saved bankroll and how many bet sizes are recorded, and is emptied on every `panel_tx` write made by the same engine copy; the key also holds `_panel_sig()` (row count, the panel's max `ts` which is only its creation time, and the total body length of the saved panel rows; the total body length is what detects a settlement, since settling adds result, pl and fill fields), so a bet settled by ANOTHER engine copy changes the key and the next ask re-measures (the answer can only be lower or equal); the generation check and the store run under `_STAKE_CAP_LOCK`; a call given a time always measures. The re-measure is taken on the whole window and again on only the bets after the saved numbers' time (the last 14 days when unreadable) and takes the LOWER of the two (at least 10 recent bets with a win and a loss, else Pete's start size). In `_fal_plan` the week-long watch for a "decay" step applies only to a tightening, and a decay mark is only written on a tightening. Tests: `tests/suite/t_followups_197.py` (new), one changed line in `t_auto_mix_followups.py`.
- **Early-cut and loss-cut records reach the database from the engine copy that queued them (#996, issue #198; MONEY-GATE: the learned early-cut verdict now reaches the live sell path).** The watcher loads engine copies `E` (live loop, loss checks, sells), `H` (odds engine; the only place `sale_outcomes` ran) and `A` (web app). `_ecs_note` and `_lcs_note` queue into the queuing copy's `ECS_BUF` / `LCS_BUF`, but the writers (`ecs_tick`, `lcs_flush` via `lcs_resolve`) ran only in `H`, so `early_cut_shadow` and `loss_cut_state` stayed empty, and `ecg_gate()` filled only `H`'s `ECG_CACHE` while the sell path (`more_prog_floor`, `ecg_cached`, smart-sell-more B) reads `E`'s: the progress floor was stuck at 50%. Fix: `shadow_flush(now)` run by new watcher thread `shadow_flush_loop` (every 30 s, own thread, never the live loop, never under `odds.lock`, no network) on `E` in `main()` and on `A` in `webapp_main()`; it writes the rows this copy queued (`ecs_flush`, split out of `ecs_tick`; `lcs_flush`) and refreshes this copy's verdict (`ecg_gate`) when older than 30 minutes (verdict good for `ECG["ttl"]`, 6 h). It does not fill results (`leg_out`, `out`): `H`'s pass does. Errors are swallowed; an unreadable table is the UNREADABLE verdict (every floor back to 50%). No double inserts: each row is queued in exactly one copy and leaves the queue when a flush takes it; `lcs_flush`'s fallback insert runs only when the first failed; `SELLDEC`, the momentum shadow, `price_flush` and `_bp_flush` have no cross-copy gap. Now live: (1) the early-cut loosening of #193, governed by the LENIENT bar of `ecg_gate_rows` (at least 20 settled would-cut rows, t 2.0, bootstrap low end above 5%, replay beats holding after fees), not the strict bar the weekly stepper (`ecg_unlock_gate`) uses; a league that qualifies may step the progress floor 45, 40, 35% (never under 35%), only for a modelled win pick with a fresh two-sided narrow book where the live rule says cut (`early_cut_live`), and only down to a value the stepper wrote (`lv`); everything else stays 50%. (2) Clamp: a saved smart-table (legacy) `sl_prog` is never below `SL_DEFAULT["prog"]` (50%) in `stoploss_params` (the bet's own key, the sport, then "all"), `_knob_own_live` and `_knob_sl`; only a stepper-written step may go under 50%. (3) `loss_cut_state` now fills from E, so the evidence-gated loss-cut veto (#171: `lcs_tick` / `_lcs_rows`) and the Let-it-ride replay input (`lcs_replay_rows`) go live per league once enough settled rows exist (tables start empty, so nothing changes until then); their guards are unchanged (shared evidence gate, one row per pool and game, kill switch, freeze, brake, never on the Pi). Tests: `t_two_copy_flush171.py` (two engine copies on one database; flush wiring asserted by parsing the watcher, mutant-checked; the `leg_fracs` insert branch; legacy `sl_prog` 40% stays 50% in both knob-switch states).
- **Small review nits from #995 and #996 (#997, issue #199; only more careful, display, comment and test changes).** Every clear of the bet-size cache goes through `_stake_cap_clear`, which bumps a generation counter; a measure notes the generation first and stores its answer only if unchanged, so a measure that read bets just before a settlement cannot store an older, larger multiple after `panel_tx` cleared the cache (callers without `odds.lock` such as `full_auto_view` and `fa_today_view`). A comment records that `panel_restart`'s raw write deliberately leaves the cache alone. The Selling page (`smart_summary`) shows a legacy smart-table `sl_prog` as at least 50% (`_sl_prog_shown`: a null, text, bool or non-finite value shows the default, so one bad entry cannot blank the list), and `_knob_seed` never seeds the stepper below 50%. Shadow inserts were left as they are (`executemany` not worth the risk).

**Release 172: stricter early-cut verdict (#999), toast coordination (#1002), force-off puts a loosened loss guard back (#1001), small cleanups (#1004), and two measure-only research tools: crypto fair value (#1003) and observed-high lock (#1005).** Nothing new is bought; no sizes or prices change.

- **Early-cut floor: a loosening cannot ride a stale lenient verdict (#999, issue #200; MONEY-GATE, only more careful).** **The gap.** The live early-cut verdict (`ecg_gate`, read by `more_prog_floor` on the sell path) uses the lenient bar (20 results, t of 2, 5% bootstrap) over the
whole record. The strict bar (30 results, t of 3, 2.5% bootstrap, only results since the league's last step) runs only in the weekly stepper. So a floor below 50%
could keep standing on an older lenient pass after the results since the league's last self-tuning step had turned against it. (A floor below 50% still needs the
stepper-written `lv` value: `more_prog_floor` only ever raises the clock, never below `lv`.)
  **The fix.** `ecg_gate` now reads each league's last step from `combo_knobs.json`: the loss-cut clock's own (`lat["sl_prog"]`), else the league's last step of any kind
(`lstep_at`), else none (the whole record). A window that qualifies on the lenient bar only counts while the results since that step do not turn against it. The window
goes STALE (and the floor stops above it) when those newer results FAIL the lenient bar, or when there are too few for a verdict (under 20) but at least `hold_min` (3)
of them and they average a loss or nothing. A small window that is winning, or has only 1-2 results, does not block: the record the stepper already judged stands until
fresh results contradict it. No clock or calendar: only results decide. A stale window only stops the floor at the window above it (a stale 40% window leaves 45%).
When every window is stale the overall verdict is a verdict against it (FAILS), not COLLECTING.
  **Fail closed.** A damaged `combo_knobs.json` (not valid JSON, or not a JSON object, or empty) makes the whole verdict UNREADABLE, so every floor is 50%; before, it read as
"no step yet" and the lenient verdict stood. A missing file still means no step yet. An unreadable table is UNREADABLE as before.
  **Post-sale recorder.** `pse_pass` used to clear its whole `done` set past 2000 entries, so combos it had finished could start recording again. `done` is now an ordered
dict and the oldest entries are evicted one by one.
  **Tests.** `t_early_cut_strict200.py` (stale pass drops the floor, agreeing fresh results keep it, small losing / winning / tiny windows, stale 40% stops at 45%, anchor on sl_prog's own step, damaged and missing knob file, no recorded step unchanged) and a
case in `t_post_sale_evidence.py`. Each was mutant-checked (check disabled, since-window ignored, small-window rule removed or loosened, FAILS label, anchor order, damaged-file check, eviction turned back into a reset).

- **Force-off also puts an already-loosened loss guard back (#1001, issue #201; MONEY-GATE, only more careful).** Pete's force-off (`lg265_loosen_ok` false in `combo_knobs.json`) used to stop only NEW loosening. Since the loss guards can loosen live
(#193), it now also takes back a guard that already loosened.
  What it reverts: the five loss guards (`sl_prog`, `sl_drop`, `sl_checks`, `sl_span`, `sl_gap`), per group (league, sport, "all"), when the
group's own live value (`lv`) is loosened. Loosened means looser than the registry's start (e.g. `sl_prog` under 50%, `sl_drop` under 20 pts),
or the end of a live, not-undone loosening step in the group's history (e.g. `sl_checks` 5 -> 4: still stricter than the start, but a loosening).
Each goes back to its value from before the loosening (the history is walked back through every kept step that led there; a value with no value
of its own before is written as the start), and never past the registry's start: a gap in the history, or a result that still reads looser than the
start, goes to the start itself (`sl_prog` back to 50%). The history walk only follows steps that are adjacent: it skips other guards' steps, undone steps and Pete's own Reset to start lines (a reset is never reverted), ends at any brake line, and ends at the first live step of the guard that is not a loosening onto the current value (so a tightening in between, or a brake, never links an older loosening). The revert is therefore idempotent and never goes back further than the value before the loosening run. Tighter-than-start values, the hedge / smart-sell knobs and everything else are untouched.
  How: `lg_force_off_pass` (called first in `knob_pass`, the watcher's loop) writes through `_knob_save` (the same locked read-modify-write the
stepper, brake and Undo use) with the Undo path's bookkeeping: the group's value, its test value, last-step time (the next step waits for new
bets), the loosening steps marked undone (and `forced_off`), the watched `lgu` trial closed (`done: "forced_off"`), plus one history line
("<league> <setting>: back to X from Y. You turned loosening off, so the looser number was taken back."), which is what the Autopilot log and
status view show (`ap_knob_entries`). No dollars in it. No calendar, clock or evidence gate.
  The revert leaves the group's `lat` stamp (when the value was set) exactly as it was. In `_knob_own_live` the stamp decides whether the group's own
value or the smart table's is in use, so keeping it means the revert can never swap a stricter smart-table number for the looser start: the
value in use only ever goes up (stricter), never down. Closing the watched trial (`done: "forced_off"`) also releases the cross-system hold
that an open loosening trial put on other loosenings.
  Safety: fail closed. Only an explicit false does anything (no marker, true, a non-yes/no value or a damaged file do nothing in the write pass; a damaged file
is already treated as "no values" there). On the READ path a damaged file or a non-yes/no marker counts as off (fail closed), so the clamp applies. The marker is re-checked inside the lock, so a stale decision never reverts after Pete turned loosening back
on. Idempotent (a second run finds nothing loosened and writes nothing). The two engine copies (watcher and web app) each read the same file and
write only under its lock; racing runs produce exactly one revert. It can only tighten (`lg_revert_plan` always returns a stricter value). The
backup (Pi) role never writes. The stepper's own save is skipped for a group the revert changed (its group signature changes, as with Undo).
  Immediate on the read path: while the force-off holds, `_knob_own_live` returns the pre-loosening value (`_lg_clamp`, force-off re-read at most
every 5 s; a knob-file save resets that cache only in the copy that wrote it, the other copy catches up within 5 s) for a loosened loss guard in BOTH engine copies, so the web app stops acting on the looser number at once,
before the watcher writes the revert. Undo can never loosen past the force-off (`_ap_undo_knob` refuses, checked again inside the file lock; the revert line is not offered for Undo),
and the status view no longer lists a loosened league while it is on.
  Tests: `t_forceoff_revert201.py` (explicit-false only, chains, prev_own, start clamp, all five guards, tighter values untouched, locked re-check,
read-path clamp in both copies, Undo guard, `knob_pass` wiring, status view, racing copies and threads, backup role, a randomized never-loosens
property). Mutant-checked: removing the locked re-check, the read clamp, the Undo guard, the start clamp, the undone marks, the trial close or
the `knob_pass` call each fails a test.

- **Toast coordination: celebrations say what is coming (#1002, issue #201; screen only, no money path).** `Record.willToast` (record.js) used to guess whether the best-day toast would show by re-running its own step check. That
guess was wrong once the check had already run (the step is then no longer "not best -> best", so the winning-day words
showed next to the best-day toast), and wrong when the toast would be dropped at its turn (page left Live or hidden).
  Now a small registry in `moments.js` (`intentReg(id, ms)`, `intentHas(id)`, `intentDone(id)`, kept in `S.intents`) lets a
celebration register that a toast is coming when it schedules it and clear it when it has shown or been dropped. Every
intent also expires by itself, so a toast that never fires cannot answer "yes" for ever. `Record.check` registers
`'best'` when it schedules the toast (safety-net expiry `TOAST_DELAY + 5000`) and clears it at the toast's turn.
`Record.willToast` returns true for a registered intent, false when the page is hidden or not on Live, else the old read-only
step check. `delight.js` is unchanged: it still asks `willToast` and skips the winning-day words when the best-day toast is coming.
  Slot rules are unchanged: an urgent `alert` toast never waits; other non-score toasts re-check the slot up to 6 times, then
drop silently; a score toast waits at most `SCORE_WAIT_MS`; no dollar amount is ever counted up. No celebration was removed:
the best-day toast, the winning-day toast, confetti and glow all still happen; only the wrong "both at once" case is gone.
  Test: `tests/suite/test_toast_coord_201.py` (registry, `willToast` with and without an intent and off Live, end to end shown
and dropped). Mutant-checked: ignoring the intent, dropping the view guard, never clearing, never registering and no expiry
each fail it.

- **Small cleanups from the #999 / #1001 reviews (no new money behaviour) (#1004, issue #172; words and bookkeeping only).** Undo of a loosening step, refused at the locked re-check because Pete turned loosening off in the gap, now says so plainly ("it would loosen a loss guard, and loosening is turned off") instead of "no longer where autopilot left it". The early-cut status line now has plain words for the small "too few results but losing" window (`fresh: "LOSING"`): it is named in the Autopilot status view when the overall verdict is against acting early. The step-log line for a force-off revert that was not taken back no longer appends an empty string. `lg_force_off_pass` no longer creates an empty `lat` record for a group that had none.

- **Crypto fair-value report (#1003, issue #172; offline measure-only tool).** `tools/cryptofair_report.py` is an offline, hand-run command that asks one question: does a plain Black-Scholes fair price for
Kalshi's hourly/daily Bitcoin and Ether "above X" markets (KXBTCD, KXETHD) beat the ask by enough to pay the taker fee? It changes
no trading code, places no order, reads no account and never starts the app.
  **How it measures.** For every settled market of the last 120 days it takes entry snapshots 60, 30, 10 and 5 minutes before close.
Spot is the Coinbase Exchange 1-minute close; vol is the stdev of 1-minute log returns over the prior 60 minutes (`--vol-window
1440` for the 24h variant); fair = N(d2), zero drift, d2 = (ln(spot/strike) - s^2/2) / s with s = vol x sqrt(minutes left).
Strikes within 0.05% of spot are dropped. The quote is Kalshi's bid/ask candle (YES ask; NO ask = 1 - YES bid), net return per
contract = payoff - ask - 0.07 x ask x (1 - ask) (the same smooth fee as `nonsports_shadow_report.py`).
  **Pre-registered, before any data was looked at.** H1: buying the side where model fair beats the ask by >= 5 cents nets a
positive return per contract after the fee. H2 (counter): the market is efficient, net <= 0. Only H1 gets a verdict: PROVE =
>= 60 Eastern-time days AND >= 300 contracts AND the 5th percentile of the whole-day bootstrap (`day_bootstrap`, 2000 resamples,
seeded) of mean net cents > 0; KILL = same sample AND the 95th percentile < 0; everything else, and any cut-short download,
INCONCLUSIVE. Edge buckets (3/5/10 cents), minutes to expiry, BTC vs ETH, YES vs NO and the calibration table (model vs realized
by decile) print counts and averages only. The last line is a paste-able `RESULT: cryptofair verdict=... contracts=... days=...
mean_net_c=... p5_c=... p95_c=...`. Cents per contract only; no dollar amounts, balances or tickers.
  **Gate for any later live use** (a decision for Pete, never acted on here): 60+ days, >= 300 contracts at the 5-cent edge, a
positive lower (5th percentile) bootstrap bound, and Pete's explicit go-ahead.
  **Safety (copied from flscan).** Public GETs only; the allowlist is per host (`api.elections.kalshi.com` market and candle paths,
`api.exchange.coinbase.com` BTC-USD/ETH-USD candles) and is re-checked on every redirect. A gap between requests, Retry-After
honoured, doubling back-off, a hard `--max-requests` budget (default 15000), a stop after 3 give-ups (INCOMPLETE, no PROVE or
KILL). Answers cache to `~/dev/research/cryptofair` (outside the repo), so reruns resume. `--estimate` prints the request count and
sends nothing. Run it by hand, never from the app loops. To save requests, strikes more than 5% from spot (>10 sigma at 60 minutes,
asks near 1c or 99c) skip the Kalshi candle download.
  **Caveats to read the output with.** (1) Kalshi settles on the CF Benchmarks BRTI, a 60-second multi-venue average; spot here is
Coinbase alone, so there is a basis that blurs strikes near spot. (2) Hourly candles are coarse: at the 30/10/5-minute snapshots
the last completed candle can be up to an hour old, and a stale ask could not have been hit; that flatters H1 when the model has
fresher information than the quote. The report prints the median quote age and a fresh-quote (<= 15 min) count. `--candle-minutes
1` uses minute candles for a fair test at many more requests. (3) Contracts are market x snapshot entries and are correlated
inside a day, which is why whole days are resampled. (4) Taker fee is the smooth formula; the real fee rounds up per order.
  **Tests:** `tests/suite/t_cryptofair_report.py` (fee and N(d2) math, vol, entry rows, bootstrap by day, verdict logic, network
allowlist, retry/budget, full faked run), each rule paired with a mutant that must be caught. No network.

- **Observed-high lock report (#1005, issue #172; offline measure-only tool).** `tools/tempdead_report.py` is an offline, hand-run command that asks one question about Kalshi's daily high-temperature markets
(KXHIGH*): by mid/late afternoon the day's high is largely fixed, so does the market still sell the sure side cheaply? It changes no
trading code, places no order, reads no account and never starts the app. It does not duplicate the weather tools already in the repo:
`wxtail_report` tests the cheap tail brackets from the settled history alone, and `weather_edge_backtest` tests a forecast model against
the day-before price. This one uses what has already happened that day (the running maximum), not a forecast.
  **How it measures.** For about 8 cities (NYC, CHI, MIA, AUS, LAX, DEN, PHL, HOU) over the last 150 days, and for each local hour from
15:00 to 22:00: the observed max is the highest airport reading (Iowa Environmental Mesonet ASOS archive, keyless; routine and special
reports) over the climate day, rounded half up to whole degrees F. A bracket is **ruled out** once that max is above the bracket's top,
and an "or above" bracket is **hit** once the max is at or above its bottom. The tool takes the last hourly Kalshi bid/ask candle at or
before the entry and buys the sure side at its ask: NO on a ruled-out bracket (NO ask = 1 - YES bid) only if its YES bid is at least 4
cents (above 3), YES on a hit bracket only if its YES ask is at most 96 cents (below 97). It settles each entry on the real market
result, net of the taker fee 0.07 x P x (1 - P) (the same smooth fee as the other reports). Brackets within 1 F of the observed max (the
rounding risk zone, gap under 2 whole degrees from the bracket edge) are left out of H1 and printed as their own count.
  **The settlement window.** Settlement is the NWS Daily Climate Report in whole degrees F over the local standard-time day, which is
midnight to midnight standard time, i.e. 1am to 1am during daylight saving. `lst_start()` builds that window (the January offset of the
city's zone), entries use wall-clock hours (`entry_ts`). METARs are tenths of a degree converted from Celsius, so the whole-degree report
and the METAR-derived max can differ by 1 F; hourly METARs also miss between-report peaks, which can only understate the max (a lock built
on it stays true). The risk the other way, a preliminary high that the final report lowers (Kalshi may delay settlement until the final
report), is why the 1 F zone is excluded and why every bracket that settled against its lock is counted (`settled_against_lock`).
  **Pre-registered, before any data was looked at.** H1: buying the locked side nets a positive return per contract after the fee. H2
(counter): the market already prices the lock, net <= 0. Only H1 gets a verdict: PROVE = >= 60 local days AND >= 300 contracts AND the 5th
percentile of the whole-day bootstrap (`day_bootstrap`, 2000 resamples, seeded) of mean net cents > 0; KILL = same sample AND the 95th
percentile < 0; everything else, and any cut-short download, INCONCLUSIVE. Contracts are bracket x hour entries and are heavily
correlated inside a day, which is why whole local days are resampled. Everything else (side, local hour, city, the 1 F risk zone, first
hour per bracket) prints counts and averages only. The last line is a paste-able `RESULT: tempdead verdict=... contracts=... days=...
mean_net_c=... p5_c=... p95_c=... against_lock=... median_quote_age_min=... fresh_contracts=... complete=...`. Cents per contract, counts
and fractions only; no dollar amounts, balances or tickers.
  **Stale quotes flatter H1.** Hourly candles can be old: the last completed candle at or before the entry is used (up to 2 hours old,
`--max-quote-age-min`), and a stale quote could not have been hit. The sure side was usually dearer later in the day, so a stale-quote
win overstates what anybody could have bought. The report prints the median quote age and the count of fresh (<= 15 minute) contracts;
read the fresh line before believing a PROVE.
  **Gate for any later live use** (a decision for Pete, never acted on here): 60+ days, >= 300 contracts, a positive lower (5th percentile)
bound, a fresh-quote subset that still points the same way, and Pete's explicit go-ahead. A PROVE here would be a reason to start a
forward shadow that logs depth at the touch, not a reason to trade.
  **Safety (copied from `cryptofair_report`).** Public GETs only: Kalshi market and candle paths and `mesonet.agron.iastate.edu`
`/cgi-bin/request/asos.py`; per-host exact-path allowlist, re-checked on every redirect. A gap between requests (0.4 s), Retry-After
honoured, doubling back-off, a hard `--max-requests` budget (default 6000), a stop after 3 give-ups (INCOMPLETE, no PROVE or KILL).
Answers cache to `~/dev/research/tempdead` (outside the repo), so reruns resume. `--estimate` prints the request count and sends nothing.
To save requests the Kalshi candle download is skipped for brackets that the observed max never locks (decided from observations only,
never from the result), and the historical market list, which is newest first and ignores a date filter, stops paging once it passes the
window. Run it by hand, never from the app loops.
  **Tests:** `tests/suite/t_tempdead_report.py` (fee, bracket and lock rules, the standard-time day in winter and summer, the IEM parser,
entry rows with the risk zone, price limits, quote age and wrong locks, bootstrap by day, verdict logic, network allowlist and redirects,
retry/budget, paging stop, a full faked run with a rerun from cache), each rule paired with a mutant that must be caught. No network.

**Release 173: record-only measurement and display (no new automatic money movement): hedge outcomes (#1009), parity-lock report (#1010), release 172 review nits (#1011), rank shadow (#1013), weekly football slate plan shadow and report (#1014), per-combo action chooser shadow (#1015), refused cash-out offer recorder (#1016), and the spectacular visual pass (#1017).** Nothing new is bought, sold or hedged; no sizes, prices or settings change. Every new recorder is write-only into memory then a table, swallows its own errors, and has a kill switch. The open PR #1018 (live full-slate combo) is NOT in this release.

- **Hedge outcomes: measure only (issue #172, PR 1).**


Nothing here changes a sale or a hedge. It starts collecting the evidence a later change would need to judge whether hedging a
combo's last pick beats cashing it out.

- `hedge_seen` (one row per combo per 10 minutes, as before) gets extra columns, added in place to an older table and safe to
  repeat: the last pick's ticker and side, the hedge's contracts, the combo's payout, the hedge's ask, the hedge book's spread, a
  `blocked_by` tag and `leg_out`. Hedges that were weighed and then held back are recorded too. `blocked_by` is `none` (went
  through), `worse` (did not beat the cash-out), `guard`, `cap`, `stale`, `break` or `confirm`.
- `hedge_tick` (run with the other record-only settle passes) fills `leg_out` (1 the pick won, 0 it lost, -1 void or never settled in
  5 days) from Kalshi's public market results, the same way the early-cut shadow does.
- `hedge_gate_rows(rows, group, since, strict)` is a pure, read-only gate like `ecg_gate_rows`: on settled rows it compares what the
  hedge would have paid with selling at the whole cash-out offer, both net of fees (the sale's fee is the single-market fee, the same
  unconfirmed assumption as `combo_sale_net_info`). Verdict COLLECTING, QUALIFIES or FAILS: older 70% picks, the newest 30% must
  agree, positive mean, t of 2 (3 strict), bootstrap low end above 0. One row per combo (its earliest). Anything unreadable,
  unsettled or junk keeps it COLLECTING.
- "What full auto is doing" (Settings, More detail) gets one plain "Hedge check" line with the verdict, in counts only (no dollars).
- Switch `hedge_shadow` (default on) turns all of it off: the thin old row is then written exactly as before. Every failure is
  swallowed; nothing sleeps, and no sale or hedge waits on it.
- Check: `tests/suite/t_hedge_outcomes.py`.

- **Parity-lock report (issue #172).**


`tools/parity_report.py` is an offline, hand-run command that asks one question about Kalshi's crypto and index families (BTC, ETH,
S&P 500, Nasdaq-100): do the "above" ladders (KXBTCD, KXETHD, KXINXU, KXNASDAQ100U) and the range brackets (KXBTC, KXETH, KXINX,
KXNASDAQ100) ever disagree by more than the fees, for long enough to act on? P(above K1) - P(above K2) should equal the range bracket
between them, and the brackets of one event should sum to about 1. It changes no trading code, places no order, reads no account and
never starts the app.

**Two modes.** `--record` polls the public market list every few minutes (default 300 s, never under 60 s) into a local sqlite file
outside the repo (`~/dev/research/parity/parity.sqlite`; a path inside the repo is refused), bounded by `--max-requests` (hard cap, default
400) and `--duration-min`. The market list carries best bid, best ask and the size at each, so no per-market orderbook calls are needed.
`--report` reads the file and prints the verdict; `--estimate` prints the request count and sends nothing.

**Lock kinds** (events pair when the ladder and range series share the event suffix and the same close time):

- `ladder_mono`: buy YES above a and NO above b (a < b); pays at least 100.
- `twin`: the same edge in both families (an "or above" tail, or a "below" tail); YES/NO combinations pay exactly 100.
- `bracket_diff`: YES bracket + YES above b + NO above a pays 100; the mirror (three opposite sides) pays 200.
- `range_sum`: all brackets of an event, all YES (pays 100) or all NO (pays 100 x (n - 1)).

**Money rules.** A YES leg costs the YES ask; a NO leg costs 100 minus the YES bid. Fee per leg is 100 x 0.07 x P x (1 - P) cents, on
ALL legs. gross = payoff - cost, net = gross - fees; a break is net > 0, i.e. a gross gap larger than every leg's fee. **Executable** means
every leg's market has a two-sided book (bid > 0, ask < 100) with size >= 1 on both sides; anything else is a paper break, counted apart
and never in the verdict.

**Episodes.** An episode is the first sighting of an executable break (the key was not a break in the previous round of that family).
It persisted if the same break is still there in the next consecutive round (gap <= 900 s); captured net is that next round's net if so,
and 0 if not (no look-ahead, nothing is traded on a vanished break). No usable next round (last round, a gap, the family missing) is
censored and counted. `lasted` is first to last consecutive sighting (a lower bound).

**Pre-registered.** H1: executable parity breaks (net > 0 after all leg fees) persist at least one polling interval, and trading the next
snapshot's price nets a positive amount per break on average. H2 (counter): breaks vanish inside an interval or never clear the fees.
Only H1 gets a verdict. **PROVE** = >= 14 observed UTC days (a day needs >= 12 rounds) AND >= 50 episodes AND >= 30 persisted AND the 5th
percentile of the whole-day bootstrap (seeded) of mean captured net cents > 0. **KILL** = >= 14 days AND >= 200 rounds AND fewer than 5
persisted episodes. Everything else, and any incomplete recording, is INCONCLUSIVE. Episodes are clustered by UTC day. Counts and cents
only, no dollars. The last line is a paste-able `RESULT: parity verdict=... episodes=... persisted=... days=... rounds=...
mean_captured_net_c=... p5_c=... p95_c=... median_lasted_s=... paper_sightings=... complete=yes|no`.

**Daily-max is not measured.** No open daily-max series exists on Kalshi's public list for these families, so the "ladder versus
daily-max" comparison in the issue is out of scope here; only the ladder, bracket and twin-edge identities are tested.

**Gate for any later live use** (a decision for Pete, never acted on here): the PROVE thresholds above plus Pete's explicit go-ahead; any
live step starts as a tiny smoke test only. This report changes nothing.

**Safety (copied from `cryptofair_report` and `tempdead_report`).** GET only; the allowlist is the single path
`https://api.elections.kalshi.com/trade-api/v2/markets`, re-checked on every redirect; a polite gap (0.5 s) between requests, Retry-After
honoured, doubling back-off, a hard request budget, a stop after 3 give-ups (INCOMPLETE). Data goes to a sqlite file outside the repo.
Run it by hand, never from the app loops.

**Live smoke.** One real round: 376 BTC rows (36 with a two-sided book) and 599 ETH rows (20), zero locks, as expected for efficient,
thin books.

**Tests:** `tests/suite/t_parity_report.py` (fee, strike edges, parsing, hand-worked numbers for every lock kind with all legs' fees, the
executable-book rule, episodes (persisted, not, censored, gap, family missing), bootstrap and verdict thresholds, sqlite store and the
repo-path refusal, allowlist and redirects, retry/Retry-After/budget, a full faked recording, isolation), each key rule paired with a
mutant that must be caught. No network.

- **Release 172 review nits (no behaviour change to money decisions).**


- `tools/cryptofair_report.py` and `tools/tempdead_report.py` now read each HTTP answer with a hard cap of 50 MB
  (`MAX_BODY_BYTES`), both the raw bytes and the unzipped result (a small gzip file that unpacks to something huge is refused too). An
  oversize answer stops with a plain error ("answer too big ... refused") and is not retried. A damaged or cut-off gzip answer is still
  retried like any other transport error.
- Answers of the wrong shape (a list where an object is expected, a non-JSON page, `markets` or `candlesticks` that is not a list, a
  candle entry that is not an object, and for Coinbase an object or non-list rows) now give a clear `RuntimeError` naming what was
  expected, instead of an `AttributeError`. The runs already treat that as "the data source would not answer" and report the run as
  incomplete. Empty answers still mean "nothing".
- `tools/parity_report.py` (open PR #1010) is untouched here.
- `watcher/spa/record.js`: the comment on `willToast` wrongly said `check()` runs before the question on a normal Live refresh. It
  does not: delight.js asks from `liveMoments`, which runs before render, and `check()` runs after `todayFx`. Comment only.
- Early-cut status line: when the "does not back acting early" verdict comes only from a stale older window with a losing recent run
  (no older window fails on its own), the line now leads with "The older record backs acting earlier, but in at least one league the
  few newer results since its last change are too few for a verdict but average a loss, so cutting early stays at 50% or later." When an
  older window also fails by itself, the plain sentence stays and the losing-run sentence is added, ending "so cutting early stays at
  50% or later" (was "so that holds it back"). Plain English, no dollar figures. Floors and the sell path are unchanged.
- Tests: `t_cryptofair_report.py`, `t_tempdead_report.py` (size cap, gzip bomb, wrong shapes), `t_cleanup172.py` (wording).

- **205: rank shadow (#172), record-only.**

The suspicion: combos are chosen on Kalshi's price against the books' prices (`value_combos` ranks by pct = prod(fair/p) x maker ratio,
`core_combos` cuts by `combo_cutoff`, `choose_panel` is greedy by expected dollars), not on how likely they are to PROFIT. The combo fee and the
book spread are not in the ranking, and there is no combo-level calibration by bet type, leg count or odds bucket. This PR measures it. It
changes nothing live.

**What it records.**
- `rank_shadow` table (history DB): one row per straight and combo candidate per ~10 minutes (`RS["gap"]`): day, game, candidate id, kind,
  leg count, league (mix), odds bucket (`rs_bucket`: <3x, 3-6x, 6-12x, 12-25x, 25x+), `price_edge_rank` (today's order, by pct) and
  `cal_ev_rank` (by calibrated EV) within that pass, `chance_books` (product of the legs' un-calibrated `fair_book`), `chance_cal`,
  `chance_model` (the panel's own calibrated chance), `own_n`, pct, pay multiple, `ev_per_dollar_cal` = chance_cal x M - 1 - fee,
  `fee_in` = FEE_RATE x (1 - 1/M) (the combo taker fee is UNVERIFIED: the single-order formula at the pay multiple), `spread_est` (1 - prod(bid/ask),
  empty when a bid is unknown, never invented), the leg tickers, and after settlement `bought`, `hit` (1/0, -1 void), `net_per_dollar`.
- `own_hit_rate(kind, n_legs, odds_bucket, league, prior=)`: our own settled hit rate shrunk toward the books' chance:
  (hits + 20 x prior) / (games + 20). Counts are one vote per GAME (a game's bets are averaged), from `bets`, `closes` and `sb_paper`. Fewer than
  5 games or an unknown cell = the books' chance, never zero (clipped to 0.1%..99.9%); no prior and no data = unknown (None).
- `rank_shadow(code, cands, games)` is called from `panel_collect` right after the `core_combos` loop, in its own try/except. Write-only into an
  in-memory buffer (`RS_BUF`): no database, no network, nothing sleeps under `odds.lock`; it builds new dicts and never touches a candidate or a
  leg. `own_hit_rate` reads only the cache (`RS_OWN`) that the follow-up pass refreshes. Slate and two-week NFL combos are appended later in
  `panel_collect` and are not recorded.
- Written and scored by the copy that queued the rows: `sale_outcomes` (odds copy H) calls `rs_tick` (flush, cache refresh, settlement from
  Kalshi's public results: any losing leg settles a combo as lost at once, all yes is a hit, void stays void, `bought` = a bet/position on the same
  legs opened within 36 hours); `shadow_flush` (E/A) calls `rs_flush`. Caps: buffer 400 rows, table 60000 rows / 90 days.
- Kill switch: `CFG["rank_shadow"]` (default on); registered in `FAL_NOT_WIRED` as measurement only.
- `rank_gate_rows(rows)`: pure, for a later go-live (known calibrated chance, at least 5 own games, EV minus spread above 2 cents). Nothing calls it.

**Scoring: `tools/rank_shadow_report.py`.**
Read-only (`mode=ro`), counts, cents per $1 and percent only, no dollar figures. Per price-edge decile, per calibrated-EV decile and per odds
bucket: rows, hit rate vs the books' chance and the calibrated chance, realized net after fee vs predicted. Then the head-to-head: the top 30% by
price edge vs the top 30% by calibrated EV (do the sets differ, which earned more) and a day-clustered bootstrap verdict on the oldest 70% and
newest 30%: PROVE needs at least 2 standard errors ahead in both parts, KILL needs 2 behind in the newest; everything else, or fewer than 10 days
in a part, is INCONCLUSIVE. Ends with `RESULT rank_shadow_verdict ...`.

**Tests.**
`tests/suite/t_rank_shadow.py` (live candidates and the chooser's picks and stakes byte-identical with the switch on, off and broken; failure
swallowed; caps; once per 10 minutes; fallbacks; settlement; nothing reads the table; the gate is not wired; mutants) and
`tests/suite/t_rank_shadow_report.py` (verdict logic, no dollars, read-only open, mutants).

- **Refused-offer measurement (issue #172).**


MEASURE ONLY: no behaviour change, no money movement. Prod logs showed auto cash-outs ("take a profit") ending with
`stop='offer too low'`: the first accepted offer was backed out by Kalshi (the quote expired), the bot asked for a fresh offer, and
the retry check refused it because it was 4-16% under the smart-sell bar; in 4 of 4 cases the offer later got worse. Before touching that
bar there has to be evidence, so this records every refusal and what happened next.

- **Recorder (`rfo_note`)**: at the `offer too low` stop in `_accept_with_retries` one row is queued in memory (no database call, no
  network, one short lock; never raises; at most one per combo per `RFO["gap"]` = 120 s; `RFO["on"]` is the kill switch). `rfo_flush`
  writes it (from `shadow_flush`, and from `rfo_tick`), prunes by age (90 days) and row cap (5000). Table `refused_offer`: `ts`,
  `ticker`, `league`, `purpose` (take a profit / cut a loss / tap), `auto`, `rnd` (round), `ratio_bar` (offer / smart-sell bar),
  `ratio_floor` (net offer / cost floor), `offer_share` (offer per contract of payout, a 0-1 number, not money), `p_start` (win chance
  when the round began), `p_now` (Flexible's chance at the refusal, when it ran), `p_trend` (the difference), `first_fail` (the first
  accept's status) and `fail_note` (Kalshi's words with every number scrubbed). **No dollar amounts or balances are stored or printed.**
- **Filler (`rfo_tick`)**, run from `sale_outcomes` (the existing sale follow-up pass, `ecs_tick`'s neighbour): once a window has closed
  it fills `b5`/`b15`/`b30` (best later real offer in the `offers` table over the refused one; -1 = none recorded) and `l30` (the last
  one at 30 minutes), `sold_later` (the combo was sold by another path, from `sell_log`) and `outcome` (won / lost / void from Kalshi's
  public market result, at most 100 markets a pass; `unknown` after 5 days with no result).
- **Gate (`refused_offer_gate_rows`)**: the shared KNOB_EVIDENCE bar via `knob_evidence`, one row for all and one per league. Per row the
  gain is `1 - l30` on a unit stake, so it asks whether taking the refused offer beat waiting. QUALIFIES = refusing is costing money on
  this evidence (a later PR may use it to loosen the retry bar); it changes nothing by itself and nothing reads it yet.
- **Report**: `tools/refused_offer_report.py --db <history db>` (read-only, `mode=ro`): counts, median ratio to the bar, share improved vs
  worsened, share sold later, won/lost, and the gate rows (`RESULT refused_offer_counts`, `refused_offer_gate_rows`, `refused_offer_verdict`).
- **Never touches** Pause, caps, rule 8, the retry check itself (the `low = ...` line is unchanged), or any sell/buy decision. Test:
  `t_refused_offer.py` (table, recorder through a real faked round, same result with the recorder off or broken, filler, gate parity with the
  report, report on an empty db).

- **Weekly football slate plan (shadow, measure only).**


Pete's ask: for football, one full slate each week that full auto does its absolute best to put together, then watches in real time
for hold, sell and double down. Singles (including spreads and totals) and the smaller combos still count. This first piece only
measures. It changes nothing that is bought, ranked or sized.

**What it records.** Each panel pass, `slate_build` (NFL Thursday to Monday, college football Thursday to Saturday, each its own
week) lines up every bet the live panel already priced: singles, spreads, totals, small 2-3 pick combos and bigger combos. Every
game gets a stated decision, either the planned bet(s) or "skip: no edge". A game with nothing worth betting is never padded. Bets
that share a game or a pick sit in one cluster. Two rankings are stored: price against price, and calibrated chance of a profit.
The calibrated chance is used (not an open PR's hit rate). Rows go to a new `slate_plan` table through an in-memory buffer; any
error is swallowed, nothing touches the network or the database on the buy or sell path, and nothing sleeps under the odds lock.
Switch: `slate_plan` in settings (default on); off writes nothing. Row and age caps keep the table small.

**The full-slate combo (NFL only).** One combo, one leg per game of the week, the best side of each ranked on calibrated chance.
Its own bet type, `full` (label "Full-slate combo"), recorded and scored separately. It fails closed: a week with a game already
under way is frozen, and a game that is stale, unpriced or without a quote means the row is "skip: N of M games not priced, so no
full slate", never padded or forced. Leg cap: Kalshi states no leg limit on the standard multi-game collections (stated size 0),
so the plan uses a conservative cap of 16 legs, lowered if a collection states a smaller size. A full NFL week is about 16 games, so
it normally fits; over the cap it keeps the best games by calibrated chance and says "partial: best 16 of 20 games". The 3-8 leg
"1MISS" collection is skipped as unsafe. It went live in release 174 (see the release 174 section): smallest stake share, strictest bar.

**The report.** `tools/slate_report.py` is read-only (sqlite `mode=ro`, no network) and prints counts and percents only, no dollars.
At settlement it compares the shadow slate to the real buys, net of fees, clustered by game, per league and per bet type, with
"covered N of M games", which mix did best, and a paste-able RESULT line. Gate: oldest 70% of clusters must be above zero, newest
30% must agree, the bootstrap low end above zero, at least 40 clusters; otherwise COLLECTING or INCONCLUSIVE (KILL when the high
end is below zero). Only whole-league lines and the full-slate line get a verdict; per-type lines are exploratory. The full-slate
combo uses a stricter 1st-percentile low end, at least 40 weeks, and a hit rate at least equal to the model's own chance. It prints
the leg cap and the model chance to win as a percent.

**Limits.** College football covers only the games the panel pass reads. No screen was added: `slate_plan_lines` exists for a
later plain-English view. Tests: `tests/suite/t_slate_plan.py`, `tests/suite/t_slate_report.py`.

- **Shadow weekly slate allocation, record only (slate PR 2, issue #172).** `salloc_flush` runs from the plan flush (follow-up pass,
  never under `odds.lock`, no network) and works out which plan bets it WOULD buy for the week: every game covered in kickoff order where
  a bet has positive own-results EV (`own_hit_rate`, cents per contract after fees), then the best remaining by EV, no bet type past half
  the slots, at most 2 picked bets per game, at most Pete's open-bet limit, each bet a percent share of its kickoff day's cap (25% max,
  the full slate 3%, the day scaled by the confidence cap knob; never dollars). Rows go to `slate_alloc` (created on demand, upserts,
  frozen once the game kicks off, `bought` only 0 to 1, `won` copied once) so both processes can write. Switch `slate_alloc` (default
  on, needs `slate_plan`), listed in `FAL_NOT_WIRED`; every error is swallowed. It never places, sizes, ranks or filters a real bet:
  `choose_panel` and `FaShareGuard` are byte-identical with it on, off or broken. `tools/slate_shadow_report.py` (read-only) prints RESULT
  lines comparing the shadow slate with what was actually bought. Tests: `tests/suite/t_slate_alloc.py`. Details: the Release 175 section ("Shadow weekly slate allocation").

- **Per-combo action chooser, record only (issue #172, PR A).**


The Let-it-ride setting is a global dial. Full auto should instead pick, bet by bet, the best of HOLD / SELL / HEDGE / CUT. This PR only
RECORDS what that chooser would do, next to what the current rules actually did, and scores both at settlement. Nothing that sells,
hedges or buys reads any of it: with the switch on or off the live decisions are byte-identical (`t_chooser_shadow.py` runs the real
`auto_sell_now` three ways, on / off / every chooser call raising, with every trading call faked, and compares the calls, the sell log and
the whole `MINE` state).

- **`combo_decide(combo, ctx)`** (pure): returns the action, the value of each action in cents per contract of payout after fees (`None` when
  that action is not available, never 0), a plain-English reason and the inputs used. HOLD = `100*(q - lam*sqrt(q(1-q))) - cost` with the
  existing `ride_lam` x `smart_params` x `swing_lambda` scale. SELL / CUT = the net bid (`combo_sale_net_info`; singles net of `single_fee`) x
  the learned slip (`knob_auto_slip`, never above 1) minus cost; labelled CUT when the bid is under cost. HEDGE = `hedge_for` locked per
  contract x `KNOB_HAIRCUT["hedge"]`, only when the same eligibility the live hedge uses holds (`hedge_lock_cost`, `hedge_cap_now`,
  `hedge_beats` against a real sale offer). A non-HOLD action must beat HOLD by more than `CHOOSER["edge_c"]` (5 cents per contract); a tie
  goes to HOLD. Doubling down is never decided.
- **Fails closed to HOLD** on: a missing score, a stale feed for a live game (`SL_FEED_AGE`), an unknown league (`LCS_NOLG`), any spread / total
  / other leg, no chance, no cost, smart sell off or "Ride it out" (no scale). Unknown inputs are never read as zero.
- **Context builders** (`_chooser_inputs`, `_chooser_inputs_single`) read memory only: `fresh_offer`, the cached book, `hedge_for`, scores
  already fetched. They never call anything that mutates, fetches or logs (`stop_loss_check`, `hedge_guard`, `fresh_live_score`, ...).
- **Rows** go to `chooser_shadow` (one per bet per `CHOOSER["gap"]` = 10 minutes), queued in `CH_BUF` in memory (no database or network call on
  the sell path, nothing sleeps under `odds.lock`) and written by `chooser_flush` from the sale follow-up pass (`sale_outcomes`) AND the
  watcher copy's `shadow_flush` (that copy runs `auto_sell_now`; the other copy resolves). Queue cap 400, table cap 20000 rows / 90 days.
  Own try/except at every hook. Kill switch Settings key `chooser_shadow` (default on; in `SHARED_KEYS`, the watcher's synced keys and
  `WATCHER_SYNCED`). Off = no rows at all.
- **What the rules did** (`rules_did`): `log_decision` calls `chooser_did_note(rec)`; a sale writes a forced row (SELL, or CUT for a loss cut)
  and a hedge writes HEDGE, valued from the record when it is sane (else unknown); every other held bet's periodic row says HOLD. The
  periodic hook (`chooser_cycle`, `chooser_cycle_singles`) runs after the candidate loop and `smart_sell_singles` in `auto_sell_now`, in its own
  try/except, so it never eats the pass's cash-out budget. Deviation from "beside the `lcs_review` calls": singles use their own function over
  `SINGLES["items"]` because `smart_sell_singles` has many early exits.
- **Settlement** (`chooser_resolve`, from `sale_outcomes`, the only part that uses the network): fills `out` from Kalshi's public results and
  scores what the rules did and what the chooser would have done, both in cents per contract of payout after fees; `gain_c` = chooser minus
  rules. HOLD uses the settled result, or the late-game value from `_lcs_held_late_combo` when a combo's post-sale record has one. A value
  that is not known leaves the row unscored (never 0); void is unscored.
- **Also recorded:** `chooser_edge` (model chance minus board price minus buying fee per open leg, cents per contract, with the realized
  result; the board price is the Build page's price for that side, a proxy for the ask) and `chooser_exposure` (one snapshot per 10 minutes:
  open and live counts, top leg and top game as a percent of the open stake, combos sharing a leg, at-risk as a percent of bankroll).
  Counts and percents only; no table has a dollar column.
- **`chooser_gate_rows`** (pure; `tools/chooser_report.py` is its read-only twin, held equal by a parity test): only rows where the chooser and
  the rules disagree, only the FIRST such row of each bet (an episode, so near-copy rows cannot inflate t), oldest 70% train / newest 30% hold
  out, 20+ episodes (10+ train, 3+ holdout), both slices gaining, t >= 2, bootstrap low end > 0. Verdict COLLECTING / QUALIFIES / FAILS; anything
  unreadable is COLLECTING. Nothing consumes the verdict yet. The "Chooser check" status line is skipped (no such pattern on develop).
- Report: `python3 tools/chooser_report.py [--db ...]` ends with `RESULT chooser_counts`, `RESULT chooser_gain`, `RESULT chooser_verdict`.

Tests: `t_chooser_shadow.py` (decisions per scenario, ties to HOLD, fail-closed inputs, no dollars, byte-identical live behaviour, failures
swallowed, flush/prune/caps, settlement scoring, gate, and mutants: margin removed, None as 0, spread check dropped, tie to action, kill switch
ignored, gate dedupe removed), `t_chooser_report.py`.

- **Per-combo action chooser, SELL goes live (issue #172, PR B; see the Release 175 section).** In Full auto only, an ordinary held combo (never a
  `fs_frozen` / `fs_ice` ticket) is sold when `combo_decide` says SELL (beats HOLD by more than 5 cents per contract, ties hold) AND that
  league's own `chooser_gate_rows` verdict is QUALIFIES (`chooser_live_refresh` fills `CH_LIVE` off the sell path from `chooser_tick` and
  `shadow_flush`; `chooser_live_gate` reads memory only, fails closed on no read / a read older than `CHOOSER["live_ttl"]` / unknown league).
  `chooser_live_pick` runs in the profit-rules loop of `auto_sell_now` (only when `take_profit_reason` gave nothing), adds the candidate
  why = "chooser sell" with its gross line, and the existing candidate loop does the rest (Pause, cap, hands-off, sale bar, real-ask gate,
  retries, Flexible price) after `chooser_recheck` (kill switch, Full auto, gate, whole position, real young offer, two-sided book and fresh
  score on every open leg, SELL still winning on the real net bid, profit only). No hedge from this why. Kill switch `chooser_live` (default
  on, registered like `fullslate`); `chooser_live_view` is the Settings line (counts only). Gate not passed = byte-identical to PR A. HOLD
  never vetoes the rules' own smart sell (the evidence is SELL-vs-HOLD only). A chooser sale gets ONE try and no Flexible price
  (`_CASH_CTX.one`; `fs` stays for the full slate's gross-line swap). Its `chooser_shadow` row says the rules HELD, `acted=1`, real net in
  `rules_val_c`; `chooser_resolve` scores it against the held outcome and `chooser_gate_rows` lets it replace the bet's model row. The gate
  reads in-play (`live=1`) SELL rows only. Test: `t_chooser_live.py`.

- **Per-combo action chooser, CUT and HEDGE go live (issue #172, PR C; see the Release 175 section).** Same shape as PR B, one evidence record PER ACTION:
  `chooser_live_refresh` fills `CH_LIVE["by"]` (SELL) and `CH_LIVE["act"]` (CUT, HEDGE; in-play `live=1` rows of that action; HEDGE on the strict
  bar, `KNOB_EVIDENCE_STRICT` t >= 3 and `HEDGE_MIN_N`); `chooser_live_gate(league, now, action)` fails closed on an unknown action or a read over 6
  hours old. Kill switch `chooser_cuthedge` (default on, registered like `chooser_live`; needs `chooser_shadow` on too, `chooser_cuthedge_on`).
  CUT: `chooser_cut_pick` in the profit-rules loop of `auto_sell_now`, only where no loss rule is ready or triggered
  (`sl_ready`/`cut_ready`/`cut_trig`) and the combo has no hedge; why = "chooser cut"; `chooser_recheck(..., "CUT")` on the real offer; ONE try,
  no cost floor, no Flexible price (`_CASH_CTX.one`); purpose "chooser cut" (never the learned loss cut). HEDGE: `chooser_hedge_pick` then
  `chooser_hedge_act` places ONE `place_hedge` order after re-reading every guard (strict gate, hedge guards, fresh two-sided price, whole position,
  never over the original stake or hedge cap, `fa_check` not braked with room, free money and a slot, daily cap, hands-off, Pause, fresh verdict).
  Every live fill writes an `acted=1` row (rules HOLD, real value) through `chooser_did_note`; an unknown or count-less hedge logs "hedge check" (counts toward the cap via `sold_today`, no acted row). `place_hedge` exposes its own fill in `_HEDGE_FILLED`. A hedged combo is never sold, cut or hedged again by the chooser (`_chooser_hedged`). Full-slate and frozen tickets excluded. Test:
  `t_chooser_cuthedge.py`.


- **Graduated live chooser: the chooser acts from day one on a small, capped share (PR #1078, #248).** This
  SUPERSEDES the older "the chooser acts only where the gate passes" wording above for SELL and CUT (HEDGE joins after 10 real fills). Switch
  `chooser_graduated` (default ON; `SHARED_KEYS`, the watcher's synced keys and both Settings lists, strict read: a malformed value is OFF; needs
  `chooser_shadow`). `chooser_live_fraction(league, action)` is the share of positions the chooser decides: 100% where the old strict
  `chooser_live_gate` passes (so the chooser then also overrules smart-sell there), otherwise 10% to start plus an evidence term from the pooled
  `chooser_posterior` (P(beats HOLD) and n, refreshed hourly off the sell path by `chooser_grad_refresh` into `CH_GRAD`), capped at 50% without the
  gate. Membership is per position: sha256 of salt `chooser-explore-v1` and the position id, so one in at 10% stays in at 20% and the Mac and the Pi
  agree. `_chooser_allowed(t, league, now, action)` returns (ok, "gate" or "explore") and replaces the bare gate in the three pickers,
  `chooser_recheck`, `chooser_hedge_act` and `chooser_ask_nominee`. Inside the share the chooser's own EV (5 cent edge) decides; the fixed
  `EXIT_Q_MIN` smart/checkpoint sell and the learned/default loss cut (`GRAD["overruled"]`) are only the fail-closed fallback for positions outside
  the share, a stale or unreadable share, any exception, or a HOLD with no real offer (`chooser_grad_overrule` returns None). Pete's own rules (stop-loss
  `sl_ready`, plan cash-out, full slate, take-profit, lock-in) are outer limits and are never overruled. An exploration decision NEVER runs on the
  unshrunk model chance: `_grad_shrunk` pulls it halfway to what the real offer implies (today the Kalshi mid beats our win-chance models, so any edge
  must come from price, state, fees and variance), and no real offer means no decision. HARD BUDGET on the EXPECTED GIVE-UP (mid-implied hold value minus real net after fee, not the sale value): 15% of the effective daily cap per week, plus at most 10 explore acts per week, under the existing per-act limits (`chooser_grad_budget_ok`, pending approvals persist to `chooser_grad_pend.json`, re-read at act time with Pause, the daily cap, Full auto's brake and the loss limit by `chooser_grad_act_ok`; a failed sale gives its approval back). The old rule is silenced ONLY when the chooser demonstrably acts: any budget, limit or recheck refusal puts the rule back. A veto of a rule SELL/CUT needs HOLD to beat it by more than the 5 cent edge, explore share only, and writes an acted explore row (`would_do=HOLD`, `rules_did=<rule>`) once per position per 6h so back-down and the posterior see it. Gate-passed leagues go to 100% and the chooser also overrules smart-sell there. Pete's stop-loss (`sl_ready`) is never overruled, by a sale or a hold veto; a veto also needs Pause off, Full auto on and not braked, and the loss limit and daily cap clear, else the rule stands. BACK-DOWN: real acted exploration rows with P(beats HOLD) < 0.2 over 15+ episodes, or a fill gap (model value minus what fills got) over twice the 5 cent edge across 15+ pairs, halve the
  share (again at 30+ and 60+); under 2% reads as 0, the only path to zero, and it recovers by itself as the evidence does (stateless, no stored off
  switch). HEDGE share is 0 until 10 real SELL/CUT fills. Double-down is untouched. Acted rows carry `source='explore'` and `contracts` (new columns);
  a sale that agrees with an overruled rule is stamped with that rule's action in `rules_did` (not HOLD) so it is never scored as beating HOLD.
  Console line and Settings text (`chooser_grad_line`, `chooser_why_lines`) show counts and percents only. Test: `t_chooser_graduated_live.py`.

- **Chooser gate hardening (see the Release 176 section).** Six review items on the live chooser: the CUT record drops rows where the league's loss cut-off
  already applied (`_chooser_loss_bar`, q <= bar, never acted rows); a CUT line and recheck never go under `_chooser_cut_floor` (live discount x
  chance x payout x combo haircut; no floor, no cut); full-slate and frozen tickets are skipped by every gate (`_chooser_gate_skip`, fails
  closed); SELL, CUT and HEDGE need 3+ distinct local dates (`min_days`, `CHOOSER["live_days"]`; the shared gate default stays 0);
  `shared_flag(key, strict=True)` reads a malformed money switch as OFF (only true, "true", 1 are ON); the full-slate failure log uses
  `_short_err`. Chooser actions share the daily automatic-sale cap, and only HEDGE checks Full auto's brake, room and slots. Test:
  `t_chooser_hardening.py`.
- **Chooser DOUBLE DOWN (see the Release 176 section; OFF by default).** One more per-combo chooser action: buy more of a held combo. Own switch
  `chooser_doubledown` (default False, strict read, registered in CFG, SHARED_KEYS, WATCHER_SYNCED, watcher SYNCED/SET_KEYS and a settings.js
  row; needs `chooser_shadow`, Auto cash-out and Full auto) and its own strict per-league gate: `DD_MIN_N` 30 settled episodes, t >= 3, 3+ days,
  train and holdout gaining, bootstrap low > 0, read under 6h, fail closed, `live=1` rows of `DOUBLE_DOWN` only (`chooser_gate_rows` counts
  them only when that action is asked for). `chooser_dd_decide` is pure and FORWARD-looking (sunk cost never enters: HOLD unless one more contract's risk-adjusted
  value less its all-in price after fees is MORE than the 5-cent margin and q >= `DD["min_q"]`; a tie holds). Shadow/acted rows carry `rule_v`
  (`DD["rule_v"]`, 3; in-play rows only, quote gate adds Kalshi's fee to the pre-fee quote): the gate reads only the current version. Record-only rows from `chooser_cycle` (`chooser_dd_shadow`, behind
  `chooser_shadow`, skipped for already-doubled combos); the ask is the board-price product x `dd_buy_ratio` (median of ALL real quotes from the existing
  `combo_buy_ratio.json`, which `get_offer` fills before the cut-off check; same board base as `_chooser_board_price`; default 1.12 until 8 quotes) plus the Kalshi fee and a pad. Scoring is
  settlement-only (ignores early-sale fees).
  `chooser_dd_act`: one try, marker `combo_doubled.json` written BEFORE the order (unreadable = done), a `real#dd` panel bet in Full auto's
  own book, never above the original stake, never on hedged / full-slate / frozen / pending-sell combos, counts toward every Full auto limit,
  re-judged on the real quote in `chooser_dd_quote_gate`. Results `doubled` / `double check` / `double failed` (not in `SALE_RESULTS`, NOT in the shared
  `sold_today` cap: own cap `DD["day_cap"]` via `dd_today()`). No dollars anywhere. Tests: `t_chooser_doubledown.py`.
- **209: Spectacular pass (issue 172), display only.**
- **Spectacular review fixes (display only).** The leg-progress strip now replaces the per-leg dots in the row title on 3+ leg combos (`.trow:has(>.spx-prog) .sweat` is hidden), so there is one picture of leg progress and one colour meaning; the leg-landed glow is a soft radial glow kept near the strip, the score pulse is a uniform small grow, a strip redrawn mid-animation resumes (negative delay from elapsed time), hover lift also shows on keyboard focus, the Sold/Bought check mark draws under reduced motion, `html.nomo` and `data-motion=off`, and the Autopilot practice label reads "Ranking practice run".

Nothing here reads or changes a price, bet, cap, Pause, setting or rule. No dollar amount ever counts up.

- **Leg-progress strip** (`watcher/spa/spectacular.js` + `.css`). A thin strip along the bottom edge of every waiting combo with 3 or more
  legs: one segment per leg (bucketed to 24 for a huge slate), green won, red lost, amber under way, grey waiting. Absolutely positioned,
  so no row moves. Ticks in once on first sight; a segment springs and glows when a leg lands.
- **Live-score pulse.** One soft ring on a leg chip whose score really changed between two pictures (6 per paint at most).
- **Sold / Bought lock-in.** A profitable sale sends two rings from the check and a soft green halo; a loss or flat close stays sober.
- **Depth and hover lift.** A 1 px top-edge light on cards (dark and light), and a 2 px spring lift on tappable cards for a mouse only.
- **Vector app icon.** `/icon.svg` (same mark as the PNG), listed in the web manifest next to the PNG, linked in `index.html`, and drawn
  in the boot splash mark so it is crisp on any screen.
- **Safety.** All effects are gated on `Motion.ok({live:true,stale})` (reduced motion, `data-motion=off`, a hidden tab and a stale feed give
  the final state with no animation) and claimed with `Motion.claim`. Keyframes animate transform and opacity only; nothing loops.
- **Tests.** `tests/suite/t_spectacular.py` (pure logic under node, static checks) and `tests/suite/test_spectacular_ui.py` (page test:
  strip, no layout shift, landed-leg spring, score pulse, Sold rings, reduced-motion path, hover, no count-up).

**Release 174: the live NFL full-slate combo with a net-of-fee exit policy (#1018, issue #210).** The only new automatic money movement is the Pete-requested live NFL full-slate combo: one smallest-share stake per week, full auto only, fail-closed, gated by the `fullslate` switch, the daily cap, Pause and the outer limits. No other bet type, size, price or setting changes. The `fullslate` switch ships ON but only acts when Full auto is on; it is a new automatic buy and sell path. The ticket holds one max-open-bets slot until it settles. The switch off stops buying and stops automatic sales for it (a held ticket is only held), but the held-ticket identity freeze (`fs_frozen`) applies whatever the switch says: it does not mean "everything else works exactly as before". A claim with no market saved counts as unknown only until its own week ends (`fs_claim_week_over`), and an exception before the market was saved puts the claim back to idle rather than "check"; a claim with a market saved keeps the full `identity_days` window. Display: the Live card for a full-slate ticket shows a "Full-slate combo" badge and the policy's own reason instead of take-profit, smart-sell, nudge or hedge text; the Settings line (`fullslate_view`) says plainly when Full auto is off, the outcome is unknown, the week is over with no purchase (with the skip reason), or a freeze is active, and says "won all N!" for a winning ticket.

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

### Live state recorder (#1082, #251; measure only)

**Section:** "Fair prices and data" (next to the price recorder and the signal-events recorder); status line in the full-auto card's health rows.

**What it is.** A second-by-second, MEASURE-ONLY recorder so the live model (the `live_q_stack`, H4) can learn from per-game-state history
instead of waiting on a few bets a day. For every game in play that we hold a position in or that the engine already watches, it writes
Kalshi's best bid / ask / mid for the relevant markets about once a second, and ESPN's game state (both scores, period, clock, possession)
only when something changed. It writes its OWN file, `live_ticks.db` (WAL, `.gitignore`d by `*.db*` and an explicit line), tables
`lt_quote`, `lt_game` and `lt_meta`. Nothing reads these tables to decide a buy, sale, size, cap or brake.

**Where it lives.** One block in `nfl_combo_planner.py` (functions `lr_*`, state `LR` / `LR_ST`, status `live_recorder_view`), started once by
the watcher (`E.lr_start()`, not on the Pi) on two daemon threads: a collector (`lr_tick`, once a second) and a writer (`lr_flush`, every 2 s).
`tools/live_ticks_report.py` reads the file read-only: rows per league and game, gaps in each market's record, drop rate.

**Never on the sell or buy path (the review checklist).**
- Own threads, own bounded queue (20 000 rows, drop-oldest, a drop counter), own SQLite connection. It never opens or writes the history
  file, and takes none of the money locks (`_SQ`, `_SLOCK`, `SELL_LOG_LOCK`, ...). `t_live_recorder.py` holds all of them and shows the
  recorder still finishes, and checks the block's source names none of them and none of the order, hedge or price-cache functions.
- Every exception is swallowed and counted (`errors`); a database that cannot be opened means the recorder is silently off (retried every
  5 minutes); a failed batch is dropped and counted, never retried forever.
- It does no ESPN call (it reads the `SCORES_BY` cache the live loop already fills) and writes nothing into `PRICE_SEEN`, `BOOK_DEPTH` or any
  other engine cache, so a sale's price checks cannot be touched by it.

**Targets.** `lr_targets`: markets in `PRICE_WATCH` (what the engine already watches: held singles, the panel and the shadows) plus held singles
in the cached account read (`ACCT_POS`, peeked, never fetched), only where the game is in play (cached ESPN state, or the kickoff window when none is
cached). Capped at 30 games and 200 markets (see 252), nearest to now first. Held combos are covered through their legs when the legs are watched.

**Kalshi rate rules.** There is no websocket client in the engine (signed websocket plus a new dependency was out of scope), so the source is
Kalshi's public batch order-book read (`GET /markets/orderbooks`, up to 100 markets a call), at most one call every 2 s and 30 a minute (about 5%
of a basic read allowance), skipped entirely while the shared account cooldown (`acct_cooldown_left`) is on, with its own back-off on any reply that is not OK (5 s doubling
to 120 s; see 252). It never starts the shared cooldown, so it can never slow anything else. Between polls it reads the engine's own
`PRICE_SEEN` when that is under 15 s old (no call). A websocket source can replace `LR["fetch"]` later without touching the rest.

**What is written.** A quote row when bid or ask changed, plus a heartbeat every 10 s so a quiet market still shows no gap (the report counts a
gap as over 20 s). A state row only when a score, the period or clock, or possession changed (teams ordered by abbreviation so a game reads
the same from either side). Prices are 0..1 probabilities; no dollar amounts are stored or shown anywhere.

**Retention.** `keep_days` = 30 and a `max_mb` = 400 size cap on used pages (oldest fifth of each table goes until under), checked hourly, with
a passive WAL checkpoint.

**Setting.** `live_recorder`, default ON, strict read (a malformed value reads OFF): `CFG` defaults, `SHARED_KEYS`, `WATCHER_SYNCED`, the
watcher's `SYNCED` and `SET_KEYS`. The Settings page row was added in 252. Off writes nothing: rows already queued are discarded.
The Pi (alerts-only backup) never runs it.

**Status line.** `live_recorder_view()` (read from the recorder's own `lt_meta`, so the web app's process sees the watcher's recorder) adds
`recorder` to `full_auto_view`, shown by `faRecorder` in `fullauto.js` under the Learning health row: "Live recorder: N rows/min, N dropped,
last write N s ago." (or "off" / "waiting"). No dollars.

**Tests.** `t_live_recorder.py`: queue overflow drops the oldest and counts, exceptions never propagate, retention and size cap, WAL and
`executemany` batches, change-only ESPN rows, switch off writes nothing, the Pi never starts it, cooldown skip, 429 back-off, per-minute
budget, no write into the engine's caches, the sell-path source and lock checks, the status line, the report tool, and registration in every
key list.

### Live recorder data quality (#1083, #252; measure only)

Follow-up to 251. The recorder is still measure-only: it takes no money lock, writes nothing into the price caches (PRICE_SEEN, BOOK_DEPTH,
PRICE_WATCH), never starts the shared cooldown, and changes no decision or threshold.

#### What changed

1. **Team matching.** ESPN scores are now found through the engine's own matcher (`leg_score`: team code, league tables and aliases, the ESPN
   `@ABBR` key, the pick's own day), not a substring test on the ticker. GS/GSW, NY/NYK, NO/NOP, SA/SAS, UTAH/UTA, WSH/WAS (basketball), LA/LAK,
   NJ/NJD, TB/TBL (hockey), WSH/WAS, JAX, LAR (football) and college picks now get state rows; NO inside NOV or LA inside LAL no longer
   matches the wrong game. A total or spread market (no team in its name) uses the two team codes written in the event name.
2. **Possession.** Read from both team entries of the game. `poss` is the team that has the ball, `none` (football, nobody has it) or `unknown`
   (no possession data, e.g. basketball). New column `poss_side` (`home` / `away` / `none` / `unknown`). Existing files get the column added on
   open.
3. **Market count.** Up to 200 markets are tracked; Kalshi takes 100 per call, so they are read in rotating chunks of at most 100, one chunk per
   poll. The call rate is unchanged (one call per 2 s, 30 a minute at most), so every market is reached every other poll or so.
4. **Held combos.** The legs of a held combo are recorded (each leg's own quote); the combo's own market is not. Legs come from the legs file the
   engine already keeps, read-only and at most once a minute; a combo whose legs are not cached yet is skipped until they are. The recorder never
   calls the engine's leg reader (it can fetch and mark combos for review).
5. **Switch off writes nothing.** No rows and no status numbers; queued rows are thrown away. The hourly 30-day retention still runs when off, and
   never creates a file that does not exist.
6. **Error replies.** Any reply that is not OK (400, 401, 403, 404 as well as 429 and 5xx) backs off 5 s doubling to 120 s and adds to an error
   counter, now shown in the status line ("N errors").
7. **Settings page.** New switch "Record live games so the Mac can learn from them" next to the other automatic features.
8. **Tests.** The real threads are started and stopped (`lr_stop`, the recorder can be started again); the real HTTP function is run against a
   local stub server for 200, 400, 401, 403, 404, 429 and 5xx on the batch and single reads.

#### Coverage: watcher engine vs hub engine

The watcher process holds two engine copies, E (the live loop that trades and fills ACCT_POS, PRICE_WATCH and SCORES_BY) and H (the shadow /
standing-orders copy), and the web app (Combo Hub) is a separate process with its own engine whose account reads go through the hub into E. The
recorder is started only in E (`E.lr_start()`, not on the Pi). H and the hub's engine do not run it and their caches are not recorded. All
copies read the same legs file next to the engine, so held combos are covered only through legs already in that file (the combo's own market is
never recorded; a combo whose legs are not cached yet is skipped until they are).

#### Data

`lt_game` gains `poss_side text`. `tools/live_ticks_report.py` is unaffected. No dollar amounts are recorded or shown.

### live_q_stack: per-game-state win-chance model (#1084, #253; shadow only)

Nothing here drives a buy, sale, size or veto. The model's number is written next to Kalshi's mid in the chooser's shadow rows and read only by an offline report.

#### What it is

A small regularised logistic model per league family (basketball, football, hockey, other), fitted on game state:

- z = lead / (sd * sqrt(time left)), capped at +-8, with the lead taken from the pick's team's side.
- possession (+1 pick's team has the ball, -1 the opponent, 0 neither or unknown).
- the Kalshi mid, as a log-odds input, for the stacked variant.

`state` is the model from the game state alone. `stack` is the model with the mid as an input, ridge-pulled toward "weight 1 on the mid, everything else 0", so with no evidence it equals the mid. League intercept and z-weight offsets are shrunk toward the pooled fit, so a thin league cannot swing it. The pure functions (`lqs_*`) live in the engine file because the updater ships specific files; the report loads a throwaway engine copy, so there is one copy of the maths.

#### The gate (per league)

PASS only if all hold on out-of-sample rows: 1,000+ game-states from 100+ games; Brier below the mid's, with the 95% range (whole games resampled) entirely below 0; every decile with 20+ states within 2 points of observed. Anything else is FAIL, with the reasons printed.

#### The report: `tools/live_q_stack_report.py`

Offline and read-only. `--ticks` (live_ticks.db) is the only source with the mid next to the state, so it is the only one the gate reads. Games are placed by the day of their first state row and cut into forward-chaining folds: each fold is fitted on earlier days only and scored on the next block, so no game is in both and the future never trains the past. `--history-db` supplies who won (wp_outcome); without it a winner is read from a game's last state only if that state is final, otherwise the game is dropped and counted. `--cache` runs the state model against the base rate on hist_bootstrap data (latest season held out); that data has no mid and no date, so it is never a test against the mid. Output is probabilities, counts and verdicts only.

#### In-game trading S0: `tools/live_entry_report.py` (measure only)

Design in `docs/design/in_game_trading.md`. Offline and read-only (`?mode=ro` on `live_ticks.db` and `combo_history.db`; no network, no writes); prints `RESULT` lines in cents, percents and counts only (no tickers, dates or dollars). It changes no engine code, setting, order, size or cap. It computes the lead/lag audit (does the book move before our score feed), E1 and E2 event studies with a latency grid, E3 calibration by price bucket and the E3 buy-and-hold strategy, the round-trip cost table (gap + both fees + 1 cent), E5 counts, and a per-league, per-strategy verdict. The verdict is `COLLECTING` until the holdout has 40+ games on 5+ days and 150+ signals. `PASS` needs, on the holdout at 10 s latency and 1 cent slippage: the game-bootstrap lower end above zero and above a shifted-trigger null, positive on train and holdout (holdout at least half of train), positive log-growth, positive across the latency grid, and still positive without the best game or best day. The cell is chosen on the earlier days only. A PASS only earns a shadow recorder (S1); it never switches anything on. Test: `tests/suite/t_live_entry_report.py` (synthetic DB with a planted edge that passes and a fair league that fails).

#### The shadow hook

`lqs_hook(ticker, side, inp)` is called once from `_chooser_row` (inside a try/except that ignores any error), for a live single win pick with a fresh score and a two-sided book. It reads the in-memory score cache and the cached book only, takes no lock, does no I/O, and returns seven values: `lqs_mid`, `lqs_state`, `lqs_stack`, `lqs_d` (lead), `lqs_t` (time left), `lqs_poss`, `lqs_v` (version). Defaults (state weights, stack mix 0.2) are untuned placeholders.

New nullable columns on `chooser_shadow` are added by the existing `_add_column` loop in `_chooser_table`; if they cannot be added the chooser keeps writing its old row (`chooser_flush` only includes them when they exist). Old rows stay NULL.

#### Honest expectation

The market mid currently beats our models, so the expected verdict is FAIL for every league until the recorder has gathered enough games. A FAIL is a result, not a bug. Nothing should consume these columns until a league passes and an isolation review says so.

#### Tests

`tests/suite/t_live_q_stack.py`: model maths, calibration, no leakage across the time split, the gate verdict (size, tie, worse, miscalibrated), the report on a synthetic live_ticks.db (read-only, no tickers or dates printed), hook exception-safety and decision parity (on, off, raising), and old-database migration including a failed column add.

### Copy and nits after release 181 (#1088, #255)


Wording and small safety fixes from the release 181 reviews. No behaviour or threshold change to anything that buys or sells, and no version bump.

- **Recorder status line in plain English.** "Live recorder: recording live games (last saved a few seconds ago).", "Live recorder: on; no game is being recorded right now (last saved 2 days ago).",
  and "Live recorder: having trouble saving; it will keep retrying." Times use seconds, minutes, hours or days. Trouble is judged on the last 10 minutes of errors and drops
  (the recorder saves a running count), not the lifetime total, and Kalshi's slow-down (429) replies never count.
- **"Waiting" split three ways.** Nothing ever saved: "Live recorder: no game recorded yet." Stopped while a game was in play: "Live recorder: stopped saving; check the Mac." The Pi: "Live recorder: runs on the main Mac only."
- **Hidden when off.** The full-auto card no longer shows "Live recorder: off."
- **Settings text** says it asks Kalshi for public prices about every 2 seconds, with a hard limit of 30 a minute, records games you hold a bet in or the app is watching, and slows down or stops when Kalshi asks.
- **Spend line** reads like "Daily cap at 30% of yours (cut back after recent losses, and trimmed by autopilot)", no "x" arithmetic.
- **Trial actions** wording is left as is: the count mixes sales, cuts and hedges and is not split by kind, so "trial sales" would not be accurate.
- **Nits.** `live_ticks.db` (and its WAL files) set to owner-only after opening, best effort. The status view and `tools/live_ticks_report.py` open the file through `Path.as_uri()` plus `?mode=ro`.
  The single-market order-book URL quotes the ticker. The size cap thins only the larger table. On a 429 the recorder stands down on its own back-off even if the account cooldown is not running,
  counted as a slow-down, not an error. Errors are counted by place and shown by the report tool. A restart no longer overwrites the saved last-save time with zero.
- **Tests.** `t_live_recorder.py` (every state, recent-window trouble, 429 not an error, chmod, URI, URL quoting, large-table prune, errors by place), `t_autopilot_stake.py`, `t_post180_cleanups.py`.

### Graduated knobs: one-step-tighter share for the four per-bet bars (#1089, #256)


The autopilot's per-bet bars used to move only when the strict evidence gate cleared (older 70% picks the step, newest 30% must agree, bootstrap low end above zero). Until then every bet was judged at the saved value. They now also use the graduated scheme the chooser already uses: a live share of bets that starts small, rises on evidence, is capped, and falls back to the old rule when anything is missing.

### Which knobs, how far

Tightening only, one step, on a share of bets. Each is a skip-only filter that already existed; nothing is added, enlarged or loosened.

| Knob | Saved-value range (step) | Graduated test |
|---|---|---|
| Combo bar (`bar`) | 0 to 5 points (0.5) | the next 0.5 points tighter |
| Smart Buy bar (`sbev`) | levels 0 to 4 (1) | one level tighter |
| Skip filter (`skipfilter`) | levels 0 to 4 (1) | one level tighter |
| Hold win-chance bar (`sbwin`) | levels 0 to 4 (1), only when that bar is on | one level tighter |

- **Share:** nothing below 4 look days, 6 changed bets and 55% chance the step helps. Then 5% rising to a 25% cap with the evidence. Halved when the newest 30% of days lost. Under 2% reads as 0.
- **Evidence:** a normal-normal posterior on return per stake per day, pooled with the same bar in the other leagues (prior mean shrunk by 10 days), over the bets the step would change.
- **Budget:** at most 12 bets per setting and 40 in total per week decided differently (a count, no dollars). A bet is counted once. The week's count comes from the saved act rows, and a look always runs before the first buy pass after a restart, so a restart cannot reset the budget.
- **Membership:** a stable hash of the bet id, nested as the share rises, so a bet's answer does not flip from pass to pass.
- **Fail closed:** any doubt (stale entry over 12 hours, saved value moved, frozen, held for the 2 weeks after Pete's undo or the 28 days after an evidence revert, step still being watched, unreadable evidence or budget, an error) means the old rule decides. A look that fails clears the saved shares at once.

### What does not change

- The strict gate, the saved values and the weekly steps. A full step or revert drops that key's graduated entry.
- Pete's limits (bankroll, daily cap, loss limit, streak limit, max open bets, Pause, master switch), undo and freeze, the fresh-score, in-play and two-sided-book floors.
- The global records (game, open, share, stake, capuse, pbudget, ride, timing, excl) and `knob_tune` (the exit-knob stepper) are out of scope.
- No new automatic money movement. Previews do not use budget.

### Kill switch and records

- `knob_grad` in the full-auto file; only an explicit False turns it off (Learning switches card, "Graduated tightening"). Off: shadow rows keep being written with live 0.
- Tables `knob_grad` (one row per day, setting and key: counts, probabilities, share) and `knob_grad_act` (one row per bet decided differently). Pruned at 60 days and 20,000 rows.
- `tools/knob_graduated_report.py --db` reads them read-only; counts and percents only.
- Tests: `t_knob_graduated.py` (pure maths, look, real plan to apply to filter path, budget, switch, scope scans, three mutants); `t_learning_switches.py` updated for the fifth switch.

### Post-181 follow-ups (#1091, #258)


Small non-blocking follow-ups from the release-181 reviews. No decision, gate or threshold changes; no dollar amounts shown or stored.

### Sell and approval path (one line)

- `chooser_grad_act_ok` reads Full auto's on / brake state fresh for every act-time check (the hold-veto's check and the trial approval both go through it). Release 183 (#1094) removed the per-pass cache this note first worked around: `FA_PASS`, `_fa_pass_begin`, `_fa_pass_end` and `_fa_check_pass` are gone, and `chooser_grad_act_ok` calls `fa_check(paused=trading_paused())` directly. The call sits inside the function's existing try, so a failure still returns "refuse" (fail closed). Behaviour is the same; the cost is one Full auto read per candidate, as outside a loop.

### Display counts

- The console line (`chooser_grad_line`) and the "trial actions" words in the chooser's explanation now read `chooser_grad_count()`, the same locked count the budget uses, instead of adding `acts` and `pend` by hand.

### Live recorder (measure only; same rules: no money lock, never starts the shared cooldown, never writes PRICE_SEEN / BOOK_DEPTH, drop-oldest bounded queue, at most 30 calls a minute)

- **Doubleheader names.** `_LR_EVENT` accepts an optional game number after the two teams (`...NYYBOSG2`, `...NYYBOS2`); the teams are still the letters before it.
- **Aliases per league.** New `lr_alias(code, abbr)`: NFL aliases (WSH/WAS, JAX/JAC, LAR/LA) apply only to the NFL, AHL's only to the AHL, in `lr_game_of`. (`tools/live_q_stack_report.py` still applies both everywhere; it is an offline report and was left alone.)
- **Rotating coverage.** `lr_poll` keeps a cursor into the sorted ticker list (`LR_ST["cur"]`), reads up to 100 from it, wraps at the end, and moves it only after a good read. With a steady list every market is reached within ceil(n / 100) good polls; when the list grows or shrinks, a ticker inserted ahead of the cursor is picked up on the next wrap; a failed chunk is tried again. Call rate unchanged.
- **One connection.** The batch and single reads use a recorder-only `requests.Session` (`_lr_http`, public reads, no keys), so a read every 2 seconds reuses one TLS connection. Any failure closes the session and the next read builds a new one.
- **Starts on its own.** In `combo_watcher.py`, `E.lr_start()` is now outside the "history off" try, in its own try (logs "live recorder off" if it fails), still only when not the Pi backup.
- **File size.** `lr_vacuum` runs at the end of the hourly prune (writer thread only; the collector and the sell path never see it), at most once per 6 hours (`vacuum_every`), only when the free pages are at least 64 MB (`vacuum_min_mb`) and a quarter of the file. New files are made with incremental auto-vacuum (`lr_db` sets it before turning on WAL; afterwards the pragma does nothing) and are trimmed in about 20 MB slices; an older file is converted once with a full VACUUM (skipped unless the free disk is at least twice the file). The recorder file also gets `journal_size_limit` (64 MB) so a failed checkpoint cannot leave a live-size WAL, and `lr_stop` closes the recorder's session. The queue keeps dropping oldest while the writer is busy.

### Tests

`tests/suite/t_post181_followups.py` (new): the fresh read inside a loop (brake seen at once, unreadable refuses), display counts, doubleheader names, aliases per league, cursor coverage over 250 markets (also with a changing list, after a failure, wrapping), session reuse and reset against a stub server, watcher start placement, vacuum on old and new files, interval and size guards, and a source scan that the new code touches no money lock or price cache. `t_post180_cleanups` (the loop no longer caches the act-time read) and `t_live_recorder` (session seam, watcher text) updated.

### Dead Full auto per-pass cache removed (#1094; cleanup, no behaviour change)

Since release 181 (docs/changes/258) `chooser_grad_act_ok` cleared the sell pass's remembered Full auto answer before every act-time check, so the per-pass cache was never used. Removed: `FA_PASS`, `_fa_pass_begin`, `_fa_pass_end`, `_fa_check_pass`, the `try` / `finally` that opened and closed it around `auto_sell_now`'s candidate loop, and the line that cleared it after a hedge. `chooser_grad_act_ok` now calls `fa_check(paused=trading_paused())` directly and uses the answer from that call (no shared state to re-read).

Behaviour is identical: every act-time check (the hold-veto's and the trial approval's) does a fresh full `fa_check`; Pause and the daily cap are still checked first; any error (including an unreadable Full auto state) still refuses ("the trial limits could not be read"). No dollar amounts, thresholds or settings change.

Tests: `t_post180_cleanups.py` (section 5 now asserts a fresh read per candidate and that the cache is gone), `t_post181_followups.py` (two consecutive checks each call `fa_check`; an exception refuses). The stale `FA_PASS` paragraph in the Post-181 follow-ups above was rewritten at release 183.

### Post-182 follow-ups (#1096)

Follow-ups from the Opus review of release 182. Nothing here touches the sell path (`fa_check`, `_fa_check_pass`, `chooser_grad_act_ok`, `FA_PASS`).

- **Graduated tightening statistics (buy-path gate area, needs an Opus review).** The per-day spread floor in `_kg_post` was a flat 0.20 of the stake, too low for longshot combos
  where a run of losing days is normal. `_kg_floor(wmax)` now scales it with the biggest win a skipped bet really showed (1 + win share is about 1 / price): `max(0.20, 0.10 * (1 + wmax))`,
  never above `KG["sd_floor_max"]` (0.60). `kg_compute` also needs at least one skipped bet that WON and one that LOST in the sample before the share rises above `KG["start"]` (5%);
  until then it stays at the 5% start (note on the shadow row: "start share only"). Skip-only, fail-closed, caps and budgets unchanged. Four straight losing longshot days no longer drive the share toward 25%.
- **Honest wording.** ROADMAP now says graduated tightening "stays at 0% until existing history qualifies", with an Honest expectation line (small effect at best, may be slightly negative early).
- **Plain-English copy.** The live recorder description and status lines all start "Live recorder: ..."; the graduated tightening switch text is plain ("... may skip a small share of bets (at most 1 in 4) that a slightly stricter bar would skip"), its off text leads with "This makes full auto less cautious:"; the spend line reads "(cut back after recent losses, and trimmed by autopilot)".
  The "What full auto is doing" card gets one count line ("Graduated tightening left out N bets this week."), `ap_status_view["gradskip"]`, hidden when 0 or the switch is off. No dollars.
- **Distinct skip reason (buy-path gate area).** `fal_filter(..., hits=set)` collects the ids that only the graduated share left out; `_fa_candidates` records them in `skip_learn` as "graduated tightening" instead of "autopilot filter". Record only; the skip itself is unchanged.
- **Recorder.** `lr_vacuum` needs twice the file size PLUS a fixed 1 GB (`LR["vacuum_margin"]`) free before a full VACUUM. The recorder file is created under `umask(0o077)` so there is no permission gap, and `lr_chmod()` sets 0600 on the file, `-wal` and `-shm` again after the first write. `_kg_tables` only marks the tables ready when both creates worked.
- Tests: `t_knob_graduated.py` (payoff-scaled floor, longshot losing days stay at the start share, win-and-loss requirement, graduated skip reason, tables flag), `t_live_recorder.py`, `t_post181_followups.py`, `t_autopilot_stake.py`, `t_post180_cleanups.py`.

### In-game trading S0: live entry report (#1095; measure only)

New read-only `tools/live_entry_report.py` answers one question before any code trades in play: does any live-entry idea clear its costs out of sample? It reads `live_ticks.db` and `combo_history.db` through `Path.as_uri()` plus `?mode=ro`, makes no network call and writes nothing. Output is `RESULT` lines in cents, percents and counts (no tickers, dates or dollars).

It prints the data audit and round-trip cost table (gap + both fees from the engine's `FEE_RATE` + 1 cent), the lead/lag audit (mid move toward the scorer in the 30 s before versus after our score row; `BOOK_LEADS` kills E1 "follow"), E1 and E2 event studies with latency 2/5/10/20 s and exit horizons 15 s to 5 min or settlement, E3 calibration by ask bucket and E3 buy-and-hold, E5 ladder counts, and a verdict per league and strategy: `COLLECTING`, `PASS`, `FAIL` or `REFUTED`. Games are the bootstrap unit; the earlier ~60% of days train (the cell is chosen there) and the rest are the holdout; the null moves each trigger to a random time in the same game. PASS needs 40+ holdout games on 5+ days and 150+ signals, bootstrap lower end above zero and above the null's 95th percentile, positive train and holdout, positive log-growth, positive across the latency grid, and not driven by one game or day.

No engine, setting, order, size, cap or Pause change. A PASS only earns a shadow recorder (S1, a separate PR). Test: `tests/suite/t_live_entry_report.py`. Design: `docs/design/in_game_trading.md`.

### Live recorder: top-of-book depth and unheld in-play games (#1098; recorder only)

Two additions to the live recorder so the in-game-trading research has data it could not have before. Nothing reads these rows to decide a buy,
sale, size, cap or brake; no money path, lock or price cache is touched.

- **Depth.** `lt_quote` gets nullable `bid_sz` and `ask_sz` (contracts at the best bid and best ask). `_lr_sizes` reads them from the same
  order-book answer the recorder already fetches, with the engine's own pure parsers (`book_info`, `book_levels`; both book formats). The fetch
  seam may return `(bid, ask)` (older, depth NULL) or `(bid, ask, bid_sz, ask_sz)`. A quote taken from the engine's already-seen price carries
  its ask size and no bid size. A one-sided book has NULL, never zero, for the missing side. Rows are still written on a price change or the
  10-second heartbeat only (a size change alone writes nothing, to keep the row rate).
- **Held flag.** `lt_quote.held` (1 = a market we hold or watch, 0 = an unheld sample, NULL = a row from before the flag). Held / watched
  markets are a biased sample (we are in them because we liked them); the unheld ones are the unbiased comparison.
- **Safe migration.** `lr_db` adds the three columns to an existing `live_ticks.db` with `alter table ... add column` (nullable, instant, only
  when missing, a racing duplicate-column error is tolerated); old rows stay NULL; the schema for a new file has them from the start. An older
  8-field queued quote row is padded with NULLs on write.
- **Wider targets.** `lr_targets` still builds the held / watched / combo-leg list first, then `lr_unheld_targets` adds, for games IN PLAY
  (ESPN state `in`, no kickoff guess) that none of those markets is on, ONE main market per game: the moneyline, else the spread, else the total,
  the smallest ticker within that series. The market list is the engine's own `PRICE_SEEN` (read only, no call), rebuilt at most every 30 s
  (`unheld_every`), limited to `unheld_leagues` (nfl, nba, nhl, ncaaf, ncaamb, ncaawb), games dated within a day of now, prices seen within the
  last hour (`catalog_age`). At most `unheld_games` (10) unheld games, inside the existing `max_games` (30) and `max_tickers` (200) caps (held
  count first). The order is by league and game name, so a game keeps its slot until it ends and the choice does not depend on the order the
  engine happened to see markets in. Their ESPN state rows (`lt_game`) are recorded like any target's.
- **Budget unchanged.** Still one call per 2 s, at most 30 a minute, 100 tickers per call, nothing while `acct_cooldown_left()` is positive,
  the recorder's own back-off, drop-oldest queue, 400 MB cap and 30-day retention. `lr_poll` now puts every held / watched market first in every
  call and rotates the unheld ones through the leftover room (cursor `LR_ST["curu"]`, moved only after a good read); with more held markets than
  one call holds, the held ones rotate and no unheld market is read. With no held list (as before) everything rotates as it did.
- **Report.** `tools/live_ticks_report.py` prints quote rows and games for held / watched, unheld and unknown (old rows), and the count of rows
  with depth.
- **Tests.** `t_live_recorder.py`: migration of an old-schema file (old rows NULL, repeatable, 8-field row still writes), depth parsing in both
  book formats and one-sided books, unheld selection (one main market, not-in-play / stale / far-dated / other league / combo excluded, stable
  under input order, game and ticker caps, a watched market is held), the held flag in written rows, budget (30 per minute, 2 s gap, 100 per call
  with 490 targets, cooldown, switch off), held-first priority and rotation, report counts, and a full tick and flush with every sale lock held
  and every money / price-cache function replaced by one that raises.

### In-game trading S1: live entry shadow log (#1099; shadow only)

A new low-priority daemon thread (`live-entry-shadow`, started beside the recorder, never on the Pi) writes down the moments three candidate live strategies WOULD have entered, with what each would have cost and how it turned out. It buys, sells, quotes and hedges nothing, takes none of the money locks, writes no engine cache (not PRICE_SEEN, PRICE_WATCH or BOOK_DEPTH) and makes no Kalshi or ESPN call of its own: it only reads the file the recorder already writes. No order, size, cap, brake or other setting reads these rows (S2 will, through a gate).

**Strategies logged** (name in the `strategy` column): `E3_ask_LO_HI` (in-play ask in a price bucket, hold to settlement), `E2_jJ_wW` (a jump of J cents in W seconds with no score change in the previous max(20, W) seconds, fade it), and `E4_model` (the untuned `lqs_*` state-plus-mid chance differs from the price by at least 2 cents after the fee and 1 cent slippage). E1 (follow the score) is not shadowed: S0 expects the book to lead our score feed. Entries are spaced (E3 and E4 120 s, E2 60 s) and capped per market.

**Table `live_entry_shadow`:** ts, league, game, market, strategy, side, entry ask, bid, spread, fee, cost estimate (to settlement and for a round trip), the exit plan written at entry (thesis, time limit, invalidation, reference price), lead, time left, possession, edge, score age, whether the guards (spread at most 6 cents, score at most 60 s old) held, then filled later: the price 10 s after the signal, the bid at +30 s / +2 min / +10 min, net cents for each, settlement result, settlement net cents and where the result came from. Everything is cents per contract; there are no dollar columns. Net = exit minus exit fee minus entry minus entry fee minus 1 cent slippage.

**Storage choice:** its own file `live_entry_shadow.db` beside `live_ticks.db` (WAL, owner-only, git-ignored), not a table inside the recorder's file. Reason: lowest risk. A second writer in `live_ticks.db` would share the recorder's write lock and could stall its flushes; the recorder's 30-day retention and `max_mb` prune/vacuum would also touch these rows; and a failure here would sit in the recorder's file. With its own file, the recorder is untouched (its block and tests are unchanged), the shadow reads the recorder's file through a short-lived `?mode=ro` connection per pass, and a file that cannot be opened simply means the feature is off.

**Safety:** switch `live_entry_shadow` (default ON, strict read so a malformed value is OFF, read every 5 s; Settings page row; registered in the engine defaults, `SHARED_KEYS`, `WATCHER_SYNCED`, the watcher's SYNCED and SET_KEYS). Off writes nothing and starts no reads (only the hourly retention). Every exception is swallowed and counted; E4 fails alone so a model error never costs the other two their rows. Bounded: 60 days and a 200,000-row cap (oldest first), hourly, plus per-market spacing and caps. Rows younger than 5 s are not read, so a half-flushed recorder batch is never seen.

**Outcomes:** `lte_fill` (every 30 s pass) fills the entry price and marks from the recorder's ticks (a mark is the last bid at or before the target, at most 30 s stale; missing stays NULL, nothing is invented). `lte_settle` (every 10 min) infers the result, 30 minutes after the signal, from the market's final recorded book (bid at 99 cents or more = yes, ask at 1 cent or less = no) and labels the row `settle_src=book`. After 3 days unresolved, the row is closed with a NULL result.

**Report:** `tools/live_entry_report.py` now also reads the table (path via `--shadow`, default beside `--ticks`) and prints, per league and strategy, counts, games, days, entered share, guards-held share, share settled from the book, average costs and mean net cents at +30 s / +2 min / +10 min and at settlement with a game-clustered 95% range. It says COLLECTING until 30 games, 150 signals and 5 days; after that NOT_YET or CANDIDATE (the low end above zero at 2 min, 10 min or settlement). CANDIDATE is in-sample only: S0's holdout and null still decide.

**Honest limits:** E1 and E2's event time is our score row, not the real event time (the book leads our feed), so E2 can fire on a move the book already explained; the "no score change" test uses a single score source. Settlement is inferred only from the recorder's final book (the history file's `wp_outcome` is deliberately not read: the ESPN win-chance recorder's test forbids any other reader of its tables, and a later PR can add it behind a reviewed exception) (a market that stops quoting before settling stays unresolved). Entry is priced 10 s after the signal from the recorded book, not simulated depth. The recorder only watches targeted markets, so games where we hold nothing are mostly missing (S0 5.4). Possession in E4 depends on how the recorder wrote the possession text (team abbreviation); an unmatched value counts as no possession tilt. E4's model is the untuned starting point and the design expects it to fail.

Test: `tests/suite/t_live_entry_shadow.py` (synthetic signals, marks, settlement, retention, switch off, fail-closed, Pi, registration, source scan, report). Design: `docs/design/in_game_trading.md`.

### Live recorder: status line in the engine log (#1100; visibility only)

Pete could not tell from the Air's logs whether the live recorder (`live_ticks.db`) was writing. The engine now logs one plain line about it.

- **Every 5 minutes, only while the recorder is on:** `live recorder: <status text> rows_last_5m=N drops=N errors=N held_games=N unheld_games=N db_mb=N`.
  The status text is the same sentence the full-auto card already shows (without the lead and the final period). `rows_last_5m` is the rows written
  since the previous line; `drops` and `errors` are totals since the engine started; `held_games` / `unheld_games` are the games the last target pass
  recorded through held / watched markets and through unheld samples; `db_mb` is the file with its `-wal` and `-shm`. No dollar amounts.
- **Start and stop:** one line when the recorder starts (`live recorder: started`), one when it stops, and one when the master switch turns it off
  (`switched off; nothing is being recorded`); nothing more is logged while it is off, and a switch back on logs a line straight away.
- **Where it runs:** at the end of the recorder's existing writer-thread loop (`lr_log_status`); no new thread. It reads the recorder's own counters
  and its own status read only: no Kalshi call, no lock, no price cache, no money path. It never raises.
- **Full-auto card:** unchanged. The card's recorder line (`faRecorder`) already shows the same status sentence from the recorder's own file, so it is
  not blank.
- **Tests:** `tests/suite/t_live_recorder.py` section 22 (line format, 5-minute throttle on a fake clock, off / on transitions, bad state never raises,
  runs with every sale lock held and calls no money function).

### Test date-dependence audit, second pass (#1090, #257; test only)


Audit of `tests/suite` for tests that depend on the real date, time, weekday or season, and could fail on a future date. No engine, watcher or web-app change; one test changed.

**How it was checked.** All 372 engine tests (`t_*.py`) were run in the normal harness (`CHECK_GROUPS=engine`) with a faked clock (`time.time`, `time.localtime`/`gmtime`/`strftime`, `datetime.now`/`utcnow`/`today`, `date.today`, and file modification times shifted to match), `TZ=America/Los_Angeles`, started at: 2027-01-01 00:00:10 Pacific (year rollover), 2027-03-14 01:59:50 Pacific (DST starts 10 seconds later), and 2027-09-09 16:30 Pacific (NFL season start). A second sweep ran the 218 tests that read the real clock or the panel day, each started 8 seconds before: the winter and summer panel-day rollovers (12:00 / 11:00 UTC), Pacific midnight, the DST jump, the Monday-night to Tuesday NFL week end, and 2028-02-29. Ten date-sensitive page tests (`test_realdate`, `test_today_results`, `test_settled`, `test_oddscredits`, `test_moneyrefresh`, `test_toast_coord_201`, `test_ux_polish_194`, `test_gamedetail_api`, ...) were run the same way with the browser's clock set too, at 2027-01-01 and 2027-09-09.

**Result.** Hard-coded dates in tests (about 120 files carry 2026 dates) are fixtures: nothing aged out at those instants. One real date-dependence found and fixed:

- `t_sbgate.py`: `build_panel` reads the real clock, so a run that straddled the 04:00 Pacific panel-day rollover (11:59:52 UTC in winter, 10:59:52 UTC in summer) built the ungated and gated panels on two panel days and "a subset of the ungated panel" and "the bets under the bar are gone" failed (same class as #938). The test now waits out a rollover that is under 90 seconds away before taking `now` (at most 90 seconds, a few times a year). Passes at all the instants above.

**Not date bugs (harness artifacts of faking time, left alone).** Faking `time.time` without moving file times made five file-age tests fail until file times were shifted too; `t_moneyflag`'s `os.utime(.., (1, 1))` is incompatible with a shifted clock; `test_record_ui` fails with the browser clock installed even at the real current time. `t_auto_ride_replay` failed in 4 of 6 boundary runs started together (6 runs at once) but passed in 12 serial or 4-at-once reruns at the same instants, so it looks load-sensitive (it floors `NOW` to the hour); not changed, worth a watch if it flakes on CI.

### Clean-ups 2 after release 180 (#1085, #254)

**Section:** the per-game chooser's trial budget, the H4 live_q_stack shadow columns and report

Small, behaviour-preserving fixes from review. No decision, gate or threshold changes, and no version bump.

- **Trial budget count under the lock.** `chooser_grad_budget_ok` read the saved act count and the unsaved approvals outside `GRAD_LOCK`, so a refresh landing
  between the two reads could pair an old count with already-flushed approvals. A new helper, `chooser_grad_count`, returns both together under the lock.
- **Failed read fails closed.** `chooser_grad_refresh` read the week's rows with `store_rows`, which returns an empty list on a failed read, so a database hiccup
  published zero spend and zero acts and opened the budget. It now uses `store_rows_strict`; on a read error the refresh keeps the previous spend, act count
  and limit (the slice is still switched off for that pass, as before) and the next good read recovers.
- **H4 spread by family.** EuroLeague is in the basketball family. The shadow hook returns nothing for the `other` family (soccer, tennis, UFC) instead of
  using a spread of 1.0 that was never fitted.
- **Failed shadow-column add is told once.** `_lqs_add_columns` adds quietly; it now prints one console note per pass when an add fails.
- **Report join.** `tools/live_q_stack_report.py` opens its files with `Path.as_uri()` plus `?mode=ro`, joins a market to its game by the event's two team codes
  read exactly (engine event reader and aliases) instead of a substring test, and `events_not_joined` now counts events with no market that found a game.
- **Guard.** `t_review_followups_176.py` also checks that `_lqs_add_columns` adds every column through `_add_column`.
- **Tests.** `t_post180_cleanups.py` (count helper, failed read keeps totals), `t_live_q_stack.py` (families, hook for the other family, one note, flush after a failed add lands
  the old insert, exact join, the vacuous flush check replaced), `t_review_followups_176.py`.

### Post-178 cleanups (issue #232)


Small cleanup after release 178. Wording and one housekeeping change only; no order, price, cap or switch is touched.

- `smartCheckLine` (`watcher/spa/live.js`): the cut/hedge line now ends "but per-game cut and hedge decisions are turned off", matching the
  Settings switch name (`chooser_cuthedge`, "Per-game cut and hedge decisions"). Display only. `test_card_verdict_line.py` updated.
- `FAL_NOT_WIRED` (`nfl_combo_planner.py`): the slate allocation practice run reason is plain English (no `slate_feed` key, no "slate gate
  says QUALIFIES"). Text only.
- `chooser_ask_gate`: now saves the account-wide ask list with entries older than an hour dropped, exactly as the old gate does. It never
  touches the combo's old-rule list (`by[t]`, `low[t]`). No decision changes; the list just stops carrying expired entries until the next ask.
- Known, unchanged: nominated asks are counted in the account-wide hourly total and in their own per-combo list (`ch_asks`), not in the old
  rules' per-combo list, so one combo can see up to 15 nominated plus 20 old-rule asks an hour. Left as designed.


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
down is blocked (above); the older rule-based hedge and the chooser cut are not, and neither is affected by this note. A full fix needs the
position split by order, which is a larger change.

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

### Live card shows what the per-combo chooser says: Smart check (#1044, #226; display only)

The Live card showed only the old fixed-line text ("Take profit: waiting, win chance 21% is below the 50% needed", "Loss cut: off (this league hasn't earned it yet)") and the HOLD badge, so it looked as if full auto still ran on fixed lines. The per-combo chooser (`combo_decide`) decides for every combo, but its answer was never shown.

- **New `card_verdict(t, h)`** (engine, next to `chooser_live_gate`): for a held combo that is in play, runs `combo_decide(_chooser_inputs(t, h))` and returns `ch_verdict` (`hold`/`sell`/`cut`/`hedge`, or empty when not in play or unreadable), `ch_reason` (its plain words) and `ch_gate` (the league has passed the evidence gate for that action). Memory only: no fetch, no write, no counter, no log; wrapped so it never raises. `live_view` adds the three fields to each card (full-slate and frozen tickets do not get them).
- **Card (`watcher/spa/live.js`, `smartCheckLine` and `ssLines`).** A "Smart check:" line leads the smart-sell block: "holding for now — selling would not beat holding by enough", "no buyer offer to compare yet", the chooser's own reason otherwise. If the chooser would sell/cut/hedge but the league has not qualified: "Smart check would sell, but this league has not earned live selling yet". Qualified but the app is not selling this one: says so. The old rule lines stay underneath, smaller, each labelled "Old rule:". With no verdict (pregame, unreadable) the card is unchanged.
- No change to any order, gate, price, setting or selling behaviour. No dollar amounts of the account; only cents per contract.

Tests: `t_card_verdict.py` (engine), `test_card_verdict_line.py` (page).

### The chooser gets a real price to compare with: offer probe (#1045, #227; record only, default ON)

Record only. Nothing is sold, accepted, sized or priced differently by this change.

**The problem.** The per-combo chooser only gets a bid when a real Kalshi offer is on hand, and a real offer is only asked for when the
combo's estimate clears the old smart-sell bar. A combo at about a 21% win chance never clears it, so every row said "holding: no real offer
or hedge to compare with", the chooser could never say SELL or CUT, no row could ever be scored, and no league could qualify.

**The fix.** `chooser_offer_probe` runs once per auto cash-out pass, just before `chooser_cycle`, and asks Kalshi for ONE price on ONE held
combo that is in play and due for a row. The answer fills `bid_c` and `slip` on that row (`_chooser_inputs(..., probe_ok=True)`, passed only by
the record-only `chooser_cycle`), so `chooser_resolve` can score it once the game settles. `rules_did` stays HOLD: the old rules never saw it.

**Is a request a pure read? No.** Verified in the code and in Kalshi's docs (create-RFQ and rate-limit pages):
- Creating a request is a write that market makers can see, and it is in the same write bucket as orders. Kalshi notes that creating a
  request "can cost more for accounts that create a large number of RFQs and rarely accept a quote", which is why the probe is throttled hard.
- It commits Pete to nothing: a price becomes a trade only when the requester calls accept, which the probe never does. The probe also
  withdraws its own request in a `finally` on every way out (a price, no price, a refusal, any error), so nothing is left open for a maker
  to fill. The withdraw itself is a request and can fail (a dropped connection): then the request simply lapses on Kalshi's side, and the
  probe's open-request read keeps later probes off that market until it does.
- **Tap race.** If Pete taps Cash out while a probe's request is open (a few seconds), his tap deletes every open request on that market
  (including the probe's) and sends its own; the probe's later withdraw is then a harmless 404. A probe never runs while a tap is mid-sale,
  and it aborts if ANY request of Pete's is already open. Kalshi allows one open request per market, so a second would be refused anyway.
- A probe's refusal (even a region-looking 403) has its own refusal scope: it never starts the account-wide sell hold that blocks automatic
  sales, never shows Pete a failed-tap message and never clears a real hold.
- The normal `get_cash_offer` first deletes every open request of Pete's on that market and teaches the learned discount. Probe mode
  (`get_cash_offer(t, probe=True)`) does neither: it reads Pete's open requests and aborts without sending anything if any exist, never
  writes the offer to `MINE["cash"]` and never calls `note_discount`.

**Where the offer lives.** `MINE["ch_probe"]`, never `MINE["cash"]`, so Sell now, the plan, the nudge and every sale loop cannot see it.
Only the record-only cycle reads it. The live pickers (`chooser_live_pick`, `chooser_cut_pick`, `chooser_hedge_pick`) and `chooser_recheck`
are unchanged and still see real offers only. The per-league gates (`chooser_live_gate`, `chooser_cut_gate`, the hedge gate), the daily
cap, Pause, hands-off and Auto cash-out are untouched.

**Limits (`CH_PROBE`).** One probe per combo per 10 minutes, one per pass, 6 an hour in all; it also checks the existing `real_ask_gate`
(switch, one a minute per combo, hourly caps, back-off) and counts itself in the account-wide hourly list (`real_asks["all"]`) but NEVER in
the combo's own ask history (`real_asks["by"][t]`), so a probe can never delay a real stop-loss or lock-in ask on that combo. It waits whenever real sale asks have
used all but 20 of the hour's 60 (or all but 5 of a combo's 20), so real sale asks keep their room. It skips when the pass has under 40 s
of budget left, during a 429 cooldown or a restriction, on Pause, on the backup copy, for hands-off, tap-in-progress, in-sale, unsure,
frozen full-slate and not-in-play combos, and when a real offer is already held for the combo.
Worst case with N in-play combos: min(N / 10 min, 1 per pass, 6 an hour) probes, each about 5 to 6 requests (open-request read, create,
2 to 4 quote reads over an 8 s poll that stops once it has a price and 3 s have passed, delete), so at most about 36 extra requests an hour.

**Switch.** `chooser_offer_probe` (Settings, default on, strict shared read, needs `chooser_shadow`). Off = rows without a bid, as before.

**Evidence tag.** Rows carry `bid_src` (nullable, additive column): "probe" when the bid came from the probe, NULL for a real offer, so gate
analysis can tell the two kinds of evidence apart. The console logs each probe with its count this hour and the price in cents (no balances).

**Tests.** `tests/suite/t_chooser_offer_probe.py`, with mutants for each guard.

**Follow-up (not here):** once a league qualifies, the live SELL/CUT pickers still need a real offer on hand; letting a probe nominate a
combo for the existing re-ask-and-recheck path is a separate, Opus-reviewed change.

**Release 176: chooser gate hardening, a double down that is OFF by default, a measure-only 15-minute commodity recorder, and review follow-ups (#1029, #1031, #1032, #1033).** The hardening takes effect at once and mostly tightens the live SELL, CUT and HEDGE gates (in some leagues, dropping rows that were never comparable may let a league qualify that failed before; it still has to pass the full gate): CUT evidence rows that the loss rules would have handled anyway are dropped, a CUT never takes an offer under its floor, full-slate and frozen tickets are left out of every gate, each action needs episodes on at least 3 different days, and the money switches (`chooser_shadow`, `chooser_live`, `chooser_cuthedge`, `fullslate`, `slate_alloc`) read a malformed value as OFF. The new per-game DOUBLE DOWN (`chooser_doubledown`) is OFF by default and nothing turns it on by itself; it needs the strict gate, Full auto and the record-only rows. The 15-minute commodity recorder (`commodity15_shadow`) defaults ON but only records public market prices (about 32 small public requests a minute from a new watcher thread) and places no order. Switches this release adds or changes, default state: `chooser_doubledown` OFF, `commodity15_shadow` ON (record only); `chooser_live`, `chooser_cuthedge`, `chooser_shadow`, `fullslate` and `slate_alloc` unchanged in default but now strict-read.

### Chooser gate hardening (follow-up to releases 174 and 175, #1029)

**Section:** Selling and hedging (Full auto). Hardening only: the chooser's live SELL, CUT and HEDGE become harder to qualify and harder to
fool. Nothing new is switched on. No dollar amounts anywhere in this note.

**What it fixes (six items from the release-175 money and security review).**

1. **The CUT record measures the group live acts on.** Live CUT is skipped wherever a loss rule is ready or triggered, but the record also
   counted those moments, so small steady "the chooser would cut now, the rules cut later" episodes inflated CUT's t. The refresh now drops
   a CUT row whose recorded chance was already at or under the league's own loss cut-off (the higher of the cautious default and the
   league's learned loss cut, so it can only drop more). A row with no recorded chance, or a league with no cut-off read, is dropped
   (fails closed). Rows the chooser really acted on are never dropped. It works on old rows too, so no schema change. Known limit: the
   plain stop-loss switch is not covered, only the learned and default loss cut.
2. **A CUT never takes a lowball offer.** HOLD's value can be negative, which made the CUT line about zero, so any offer cleared. The line
   is now never under a floor: the typical live discount times the chance times the payout times the combo haircut. Applied in the pick
   AND in the recheck on the real offer. No floor (unknown chance or payout) means no cut.
3. **Full-slate and frozen tickets are left out of every gate.** `chooser_live_refresh` skips the held frozen tickets and every market of
   every full-slate claim (any state, so settled old weeks too). If the identity cannot be read, nothing goes live (fails closed).
4. **At least 3 different days of evidence.** SELL, CUT and HEDGE each need episodes whose first row falls on 3 or more distinct local
   dates, per league per action, on top of the existing counts and t bar. This is a floor, in plain terms: one big Sunday can no longer
   qualify a league by itself. It lives in the live layer (`min_days`, `CHOOSER["live_days"]`), so the shared evidence bar and PR A
   behavior are unchanged (the default is 0 days).
5. **The money switches read a malformed value as OFF.** `shared_flag(key, strict=True)` for `chooser_shadow`, `chooser_live`,
   `chooser_cuthedge`, `fullslate` and `slate_alloc`: only true, "true" or 1 is ON; text "false", 0, empty, null or a list is OFF. A
   missing key still uses the saved default (and a malformed saved default is OFF). Other switches behave as before.
6. **The full-slate failure log keeps no raw exception text.** It writes the type name plus at most 80 characters of the message with
   digits removed (`_short_err`).

**Notes for readers.** Chooser actions share the daily automatic-sale cap with every other automatic sale. Only HEDGE checks Full auto's
brake, room and slots; SELL and CUT do not.

**Tests.** `t_chooser_hardening.py` (new), plus fixture updates in `t_chooser_cuthedge.py`, `t_chooser_live.py`, `t_chooser_shadow.py` and
`t_slate_alloc.py` for the 3-day floor and the strict reads. A mutation script (40 mutants) breaks each rule in turn; every mutant is caught.

### Per-game chooser, part D: DOUBLE DOWN, OFF by default (chooser PR D, #1031)

**Section:** Selling and hedging (Full auto). Adds one more per-combo chooser action. **It is OFF by default and nothing turns it on by
itself.** No dollar amounts anywhere in this note, in the app, in the phone message or in the logs.

**What it is.** For a combo you hold, with every pick still to play and a game in play, the chooser can now also say "buy more of the same
bet". The rule looks FORWARD only. What was already paid for the contracts held is sunk and never enters it, so a price that fell below
what was paid is no reason to buy (that would be averaging down on a sunk cost), and a price that rose is no reason not to. The only
question is whether ONE MORE contract is worth more than its all-in price from here: the risk-adjusted chance of the bet times its payout,
less the price after fees, must be MORE than the usual 5-cent margin (a tie holds) and the chance must be at least 10 percent
(`DD["min_q"]`). The combo's own chooser decision must also be HOLD (nothing else beats holding). It is judged in cents per contract.

**How it turns on (it does not turn on by itself).** Settings > Selling > "Per-game double down (Full auto)", the switch
`chooser_doubledown` (default off, read strictly: only true, "true" or 1 is on; any malformed value is off). It also needs Auto cash-out on,
Full auto on and the record-only rows (`chooser_shadow`) on, because those rows are its evidence. Even then, a league acts only after its OWN
double-down record passes the strict bar (below). Turning the switch off at any time stops it; the rows keep being recorded.

**The evidence gate (per league, this action's own rows only).** Read from `live=1` rows of `would_do = DOUBLE_DOWN` and nothing else. At
least 30 settled episodes (`DD_MIN_N`), t of 3 or more (`KNOB_EVIDENCE_STRICT`), train AND holdout both gaining, bootstrap low end over
zero, and episodes on at least 3 different days. The read must be under 6 hours old and fails closed (an unreadable table or a missing read
leaves nothing live). Real double downs write an acted row scored on the price actually paid against not buying, so a bad run pulls the
record back under the bar. Double-down rows are never seen by the SELL, CUT or HEDGE gates (`chooser_gate_rows` only counts them when its
own action is asked for), and theirs never read those.

**Rule version.** Rows carry `rule_v` (now 3, `DD["rule_v"]`). The gate (`chooser_gate_rows`, so also the live refresh) reads only
`DOUBLE_DOWN` rows of the current version; rows with no version or an older one (recorded under the first, averaging-down rule, or at an
unrealistic price, or before the in-play rule and the quote-fee fix) are never evidence. Only rows from a game IN PLAY count ("live" on a row means in play, not the live-money flag): the shadow records nothing pre-game, the act only runs in play, and the gate and the live refresh skip any double-down row that is not in play. The database column is added to older databases on start.

**Record-only rows.** `chooser_cycle` records a `DOUBLE_DOWN` row (behind `chooser_shadow`, not behind the new switch) for a held, unhedged
combo that has not already been doubled, whose estimated ALL-IN price would pass the rule above. Once per ten-minute gap per combo. The
estimate (`_chooser_dd_ask`) is the open picks' board prices multiplied (the same board prices the quote ratio is measured against), times a
multiple, plus Kalshi's own fee and a small pad. The multiple is learned from the existing quote record (`combo_buy_ratio.json`, written by
`get_offer` through `note_buy_ratio` for EVERY readable quote, before the cut-off is looked at, so expensive quotes that were refused count
too): the median of what real quotes cost over the board product, for the same number of picks, never under 1.0 (with an even count, the middle that gives the HIGHER price multiple), used once at least 8
quotes are known. With fewer it fails toward collecting: a conservative default markup of 12 percent. The fee is always added (the quotes
are priced before it), so a row is only recorded when the bet still looks good at a pessimistic price. Nothing learned by the first version of
this record (`combo_buyratio.json`) is read. Scored later as one more contract bought at that price against not buying it
(`100 x outcome - price`). **Scoring is settlement-only:** it assumes the extra contract is held to the end and ignores the fee and price of
any early sale, and a real double down is scored the same way on the price actually paid. That is the intended comparison (buy and hold vs
not buying), but early-sale fees are not in the record.

**Safety rules (all re-read right before the order).**
- Its OWN small daily limit (`DD["day_cap"]`, 2 tries a day, `dd_today()`): double downs are not counted in the shared automatic-sale cap
  (`sold_today`), so one can never use up a slot a stop-loss or cut needs.
- Counts toward Full auto's room, spend, open-bet count, loss limit, brake, Pause, hands-off and outer limits: the new bet is a
  `real#dd` panel bet recorded in Full auto's own book before the order, sized by the same sizing code, and never above the original stake.
- One try, never retried. A marker file (`combo_doubled.json`) is written BEFORE the order; a combo with a marker is never doubled again.
  An unreadable or malformed marker means "already doubled" (fails closed). An unknown outcome is marked "check", logged and never retried.
- Never on a hedged combo, a full-slate or frozen ticket, a combo with a sell order resting, or one already being sold, hedged or worked on
  (a pending or unknown buy or sell). The whole position must still be held and the combo must still be a plain Full auto bet whose picks are
  all still open.
- Needs a fresh score and a two-sided book on every open pick, live prices for every pick, and the fresh chance.
- Judged again on Kalshi's REAL quote inside the buy (`chooser_dd_quote_gate`): the quote must be for the market already held, and at the
  real all-in price (the quote is priced before Kalshi's fee, so the fee is added to it; the added fee is also what the evidence row records) its forward value must still be more than the margin. Otherwise nothing is bought and the quote is
  dropped. The try still counts as used.
- Checked again at the moment of the order: the marker, `can_trade`, the cap and the guards all sit before the account is read, and the
  panel claim refuses an item already on the book (checked, not assumed).
- The log lines are `doubled`, `double check` and `double failed`; only `doubled` and `double check` count toward the double down's own daily limit (a refused or failed try does not, though it still uses the combo's one try); none are sales. The phone
  message is plain words ("bought more of <combo>"), never an amount.

**Where it sits in the sell pass.** `auto_sell_now`: after the hedge pick, only when no cut and no hedge was picked. A double down never
goes on top of a sale or a hedge in the same pass.

**Files.** `nfl_combo_planner.py` (the DD block after the cut/hedge block, hooks in `auto_sell_now`, `_buy_panel_bet`, `chooser_cycle`,
`chooser_did_note`, `chooser_resolve`, `chooser_gate_rows`, `chooser_live_refresh`, `chooser_live_gate`, `sold_today`; new `ev_dd` column),
`watcher/combo_watcher.py` (the switch is synced and settable, a line shows its state), `watcher/spa/settings.js` (the row and its line),
`tools/chooser_report.py` (double-down rows are not counted as disagreements).

**Tests.** `t_chooser_doubledown.py` (new): registration, the strict switch, the pure decision (price up but still worth it buys; price below what was paid but not worth it holds; margin, tie, zero value, chance floor, sunk cost never changes the answer), the rule version, the learned buy ratio and the all-in ask, the own daily limit, the gate, scoring,
shadow rows, every guard through a fake Kalshi with zero orders, the one-try marker, the quote gate, the full order path, order of events,
Full auto limits, and the sell pass with the switch off (zero orders, identical to a failing gate). A mutation script (123 mutants) breaks
each rule in turn; every mutant is caught, none dropped (the act-time marker, `can_trade` and asked-stamp guards are pinned by their own tests).

**Known limits (follow-ups, from the release 176 review).** The double-down pass runs BEFORE the sale loop in `auto_sell_now`, so it could use some of the pass time budget before sales are looked at (follow-up: move it after the sale loop). The original bet and its double down share one market, so early-sale profit and loss accounting for them falls back to held-to-the-end (follow-up).

### 15-minute commodity window log (measure only, #1032)

**Section:** Fair prices and data (record-only). Places no order, holds no stake, reads no account, needs no key, and nothing decides
from it. No dollar amounts anywhere in this note or in the report. It can become a live feature only later, through the shared evidence
gate (the same bar the chooser and the other learning features pass) and only after an Opus review of the money path.

**The idea being measured.** Kalshi lists a 15-minute up/down market for several commodities. Pete's observation: one side drifts to about
20 cents mid-window. If that is real, buying there and leaving a resting sell a few cents higher could collect small returns without
holding to the end. This change only records the markets and reports what a rule like that WOULD have returned, after Kalshi's fee and
the spread. It buys and sells nothing.

**What Kalshi has (read from the public API, 8 December 2026).** One window per series at a time, a new one every 15 minutes (cadence
`fifteen_min`, category Commodities). YES means "up" (`strike_type` greater_or_equal; `floor_strike` is the window-start price,
`expiration_value` the final one). Fee type `quadratic`, multiplier 1 on every series: taker fee 0.07 x p x (1 - p) per contract, and a
resting (maker) order pays no fee on this fee type. Tick: `tapered_deci_cent` on gold, silver and WTI; `linear_cent` on the rest.

| Series | Commodity | Tick | Open now |
|---|---|---|---|
| `KXGOLD15M` | Gold | tapered_deci_cent | yes |
| `KXSILVER15M` | Silver | tapered_deci_cent | yes |
| `KXWTI15M` | WTI oil | tapered_deci_cent | yes |
| `KXBRENT15M` | Brent oil | linear_cent | yes |
| `KXNATGAS15M` | Natural gas | linear_cent | yes |
| `KXCOPPER15M` | Copper | linear_cent | yes |
| `KXPLATINUM15M` | Platinum | linear_cent | yes |
| `KXPALLADIUM15M` | Palladium | linear_cent | yes |
| `KXCOFFEE15M` | Coffee | not listed | series exists, no market open (not recorded until one opens) |

Looked for and not found: corn and other grains, sugar, cocoa, a hogs or cattle 15-minute series. Discovery is generic, so any new
`fifteen_min` Commodities series is picked up within an hour with no code change.

**How it records.** `c15_discover` reads `/series?category=Commodities` at most hourly and keeps every `fifteen_min` series (falls back to
the seed list in `C15["seed"]` when the read fails). `c15_run` (called every 15 s by the watcher thread `c15shadow`, `c15_shadow_loop`)
reads each series' one open market through the shared `fetch_series_raw` (fails fast on a 429, no pause held), at most once per 15 s per
series, and `c15_write` stores one row per open window in table `c15_snap`: best yes bid and ask, no bid and ask, last price, volume,
strike, seconds into the window (`tin`) and seconds to close (`tleft`). A crossed book, a closed or not-yet-open window or a priceless
market writes nothing. `c15_resolve` (every 10 minutes, one batched read) copies Kalshi's result into `c15_result` (1 = up, 0 = down; a
window never settled after 3 days is marked -1 and ignored). Every failure is swallowed; no history file means no request at all; a
refused read rests the recorder 1, 2, 4 ... up to 5 minutes. It skips its pass while the account-read cooldown (`shadow_cooling`) is
active and waits the shared random 0 to 5 s (`shadow_jitter`) once per pass, with no lock held. Rows older than 21 days are pruned and
the table is capped at 800,000 rows (about 46,000 rows a day with 8 series, so the cap bites near 17 days). **Kill switch
`commodity15_shadow`, default ON**, also read from the shared settings file. Listed in `FAL_NOT_WIRED` ("15-minute commodity practice
run"), deliberately NOT in `AP_REG`.

**Rate budget.** 8 series x one small request per 15 s is about 32 requests a minute of public market reads, plus one discovery an hour
and one batched resolve read every 10 minutes. It backs off on the account-read cooldown like the other shadows.

**The report.** `python3 tools/commodity15_report.py --db <copy of combo_history.db>` (repeat `--db` to add the backfill file; read-only, no
network, cents per contract only, never a balance). RESULT lines per series and pooled: counts, price path by minute of the window, how
often each side touches 15, 20, 25 and 30 cents in minutes 4 to 11, and the strategy grid. Method, fixed in advance: enter at the ASK of the
first snapshot in minutes 4 to 11 where a side's ask is between 5 cents and the threshold (nothing from a later snapshot is used); a
resting sell at +3, +5, +8, +10 or +15 cents fills only if a LATER snapshot's bid reaches it; a sell that never fills is held to settlement
(counted, not dropped); the entry pays the taker fee and the resting sell pays none (a second column also charges a taker fee on the
exit, the worst case). "Always buy at 20 cents" is compared with the settlement base rate to say whether 20 cents is fairly priced
(`RESULT calib`). The interval is a bootstrap that resamples whole Eastern-time days (windows within a day are correlated), with a
70/30 train and holdout split by day. Only the one pre-registered cell (pooled, either side, 20 cents, sell +5) gets a verdict:
COLLECTING under 30 settled days, PROVE (low end above 0 and a positive holdout), KILL, INCONCLUSIVE. Everything else, including the
per-series ranking and the best-cell lines, is EXPLORATORY: with this many cells a best one picked after looking is not evidence.

**First backfill (labelled coarse).** `tools/commodity15_backfill.py` reads Kalshi's public settled history and one-minute candlesticks
(public GETs only, an allowlist of three paths, cached, spaced out) into the same two tables. The candles carry only each minute's
CLOSING bid, ask and last, so the path has 15 points a window instead of about 60 and a fill that happened inside a minute is missed. That
is conservative for the entry and the exit, so it understates how often the thing happens; it is a first look, never a verdict. The
15-second live recorder is the real test.

**Not changed.** No order, sizing, cap, buying or selling code, no account read, no web-app file. The engine outside the block never
mentions the tables; the watcher outside its loop never mentions them.

**Tests.** `t_commodity15_shadow.py`: discovery parsing, exact row shape and skipped markets, writes, cap and age prune, kill switch,
the per-series 15 s clock, the cooldown skip, failure rest, the settlement join (1, 0, void, never twice), isolation (no order, account
or dollar words), the real watcher loop on a fake clock, the report maths (fee exact, entry rule, no look-ahead, missed fill held, NO side,
day bootstrap, holdout, verdicts), report lines end to end and read-only, the backfill allowlist and candle rows, and the engine and
backfill tables matching column for column.

### Review follow-ups from the release 175 and 176 reviews (#1033)

**Section:** Selling and hedging (Full auto), Settings wording, Live card. Cleanup only. No new switch, no dollar amounts anywhere in this note.
Existing money-path behaviour is unchanged except where an item below says so.

**Code.**

1. **Safe column adds.** `_chooser_table` adds `acted`, `ev_dd` and `rule_v` through `_add_column` (under the store lock; a duplicate-column race is fine).
2. **The per-game hedge drops a stale cash-out price** (`drop_cash`) before its order, as the other hedge paths do.
3. **Over the pass budget, hedge and double down wait.** In `auto_sell_now` a per-game hedge or double down no longer starts once `AUTO_CASH_BUDGET` seconds
   have passed; nothing is marked as asked, so the next check tries again.
4. **An error after a sent hedge is never silent.** `chooser_hedge_act` tracks that the order may have gone out; any later error goes to
   `_chooser_hedge_unknown`: the bet is marked for a look (no more automatic action on it), a "hedge check" decision is logged (it counts toward the
   daily cap like any unknown outcome) and a phone message goes out, no dollars. Errors before the order stay a quiet "no hedge".
5. **Chooser memory is pruned.** `chooser_line_prune` forgets `MINE["ch_line"]` and `MINE["ch_pick"]` of combos no longer held, every pass.
6. **One writer for the shadow allocation.** `salloc_flush` returns at once in the web app process; only the watcher writes `slate_alloc` (the two built
   different plans and overwrote each other). Reads are untouched.
7. **`salloc_pick` compares by a stable key** (the row key, kept in a set) instead of comparing whole dicts.
8. **Double down fees.** The quote gate passes the order's contract count to `single_fee` (the per-order fee rounds up, so it is never lower than the plain
   fee and the 5 cent margin test is the same or stricter). The recorded price when the gate left no note (`_dd_paid_fallback`) now includes the fee, or is empty.
9. **A non-dict settings file** falls back safely: `load_json_dict` returns `{}` for a list or number, used at every read of the shared settings file.
10. **The "unreadable identity" message** (full-slate identity unknown) now says in plain words what is paused and that it resumes by itself.
11. **Acted rows in the skip set:** already true in `chooser_gate_rows` (the skip set is applied before the acted-row logic); locked by a test.

**Wording.** The chooser Settings lines say whether the Mac is still keeping score (the false "learning is still recorded" is gone when score-keeping is
off) and drop the jargon. The per-game notes are plainer. The full-slate Settings line replaces raw limit names and raw error text (`fs_why_plain`,
display only). The scoreboard and combo detail show Auto-sold early, Cut a loss, Hedged and Bought more instead of the raw chooser labels. The Live card
(`ch_sell`) no longer says "no offer can beat waiting" or a single sell line when the per-game sale is live for that league.

**Deferred (money paths, need their own design and review).** Counting hedge spending in Full auto's spend room; reserving a daily-cap slot for
protective sales (stop-loss, cut, hedge).

Tests: `tests/suite/t_review_followups_176.py` (each item above, with mutants).

**Release 175: per-league live SELL, CUT and HEDGE decisions (chooser PR B and PR C), the shadow slate allocation, and two small fixes (#1022, #1024, #1025, #1026, #1027).** The new automatic money movement is the per-combo action chooser acting in Full auto, per league, only where that league's own settled record for that action has passed an evidence gate. Three actions, each with its own gate and its own record: SELL (`chooser_live`, default on; the ordinary gate), CUT, a sale under what was paid, and HEDGE (both behind `chooser_cuthedge`, default on; CUT on the ordinary gate and HEDGE on the strict gate, at least 30 settled comparisons and t >= 3, because a hedge adds exposure). Both switches also need the record-only rows switch `chooser_shadow` on, and the Mac only (never the backup copy). A league with too little evidence, a stale read (older than 6 hours) or a failed read does nothing, so most leagues do nothing at first; a league whose live results fall behind holding drops back to learning by itself. No double down (that is PR D, off by default, strict gate, Opus review). The slate allocator (`slate_alloc`, default on) is measure only: it records which bets it would buy for the week and moves nothing. The two smaller changes: release 174's review nits and a fix so a full-slate buy no longer briefly pauses automatic sales. Switches this release adds or turns on, default state: `chooser_live` ON (evidence-gated), `chooser_cuthedge` ON (evidence-gated), `slate_alloc` ON (record only), with `chooser_shadow` already ON from release 173.

### Cleanup of small follow-ups (issue #173)

**Section:** Behind the scenes (record-keeping, efficiency, safety). No change to what is bought or sold, and no new automatic money
movement. No dollar amounts anywhere in this note.

**Done**
1. Hedge "seen" records are queued and written by the watcher's flush, not inline (`hedge_seen_note`, `hedge_seen_tag`, `hedge_flush`).
2. The slate plan write moved off `odds.lock`: `slate_build` only fills the buffer; `_slate_flush` writes it from `shadow_flush` and `sale_outcomes`.
3. `sale_outcomes` now runs after `knob_pass` in the watcher loop (reordered only; no time budget was added).
4. `rs_own_refresh` reads only the last `RS["own_days"]` (120) days.
5. The chooser reads the self-sell set once per cycle.
6. A failed `ALTER` in the hedge table is retried every five minutes instead of being given up on.
7. `slate_resolve` marks plan rows that never settled and are over `SLATE_PLAN["void_days"]` (7) days old as `won=-1`.
8. `_slate_flush` is an upsert that keeps `won` and a `bought` flag of 1 (kickoff no longer wipes it).
9. The rank-shadow "bought" match compares legs as a set and `bets(first_seen)` has an index.
10. `tools/parity_report.py` caps the body size and the unzipped size of every answer (same cap as `cryptofair_report`).
11. `tools/slate_report.py` opens the log with a read-only URI (paths with spaces, `#`, `?` work).
12. The chooser byte-identical test now compares the globals as well and covers the fresh-offer and hedge paths.
13. The tick-in animation plays for at most 6 combos a paint; the keyboard focus lift now works outside the hover media query.
14. `t_fullslate_exit` has a control: the same roughly 8% ticket is sold when it is an ordinary combo with known identity.
15. The `fs_quote_gate` docstring names `fs_edge_needed(n)`.
16. A market-less buying/check claim stops freezing once its own week is over: this is release 174's `fs_claim_week_over` rule (no second timer added). While the week is live it still fails closed.
17. `fs_identity` prints one line an hour (no amounts) when identity is unknown because the history file is missing or erroring.
18. Standing-sell paths (`autosell_pass`, `retarget_one`, `place_take_profit`) skip a frozen full-slate ticket. They are dead today (`RESTING_SELLS_OK` is False), so nothing changes.

**Skipped:** none.

**Added after release 174 (display and text only):** the Settings line says "No full slate this week" only when the tries are used up or fewer than 6 games remain ahead (otherwise "not bought yet (reason)"); the Live card shows the full-slate policy reason once; the Settings skip reason for a failure before any order is a fixed plain sentence (the raw error goes to the log only); the `fs_claim_week_over` docstring says it ends Wednesday 00:00 Pacific; the Live screen keeps tracking the run-up high of a frozen ticket (`peak_note`). Item 16 now relies on release 174's `fs_claim_week_over` alone (the extra timer was dropped as redundant). The optional restart-mid-purchase change was not made.

### Full-slate buy no longer pauses automatic sales for a moment

**Section:** Behind the scenes (safety). No change to what is bought, and no new automatic money movement. No dollar amounts anywhere in
this note.

**What was wrong.** Each full-slate buy attempt first marks its claim as "buying", then saves the combo's Kalshi market, then sends the
order. In the seconds between the first step and the second, the claim had no market, and `fs_identity` read that as "a held ticket's market
is unknown". Automatic sales of long-shot and many-leg combos paused briefly on every attempt (every 30 minutes while the price was under
the cut-off), and the log line told the person so.

**Fix.** A market-less claim in state "buying" that is under 120 seconds old (`FS["buy_grace"]`) no longer counts as unknown. This is safe
because the market is saved strictly before any order can be accepted (`fs_record_identity`; if it can't be saved nothing is bought), so a
claim with no market cannot have an order yet. `_fullslate_pass` still turns a "buying" claim older than 300 seconds into "check" (fail
closed, unchanged); between 120 and 300 seconds it counts as unknown. An age that is missing or in the future is also unknown.

**Not changed.** "check" and "bought" claims, claims that have a market, and the no-history-file and database-error paths freeze exactly as
before.

**The line printed twice.** The once-an-hour throttle lived in `MINE`, which is per process, and the watcher and the browser-app process
each have their own, so each printed once. The throttle (`_fs_told_hourly`) now takes a lock and also keeps a small stamp file next to the
engine, so both processes share the hour. It covers both the "market is unknown" line and the "can't tell which held tickets" line.

### Per-game sell decisions go live in Full auto (chooser PR B)

**Section:** Selling (Full auto). This is a money-gate change: it can sell a held combo on its own. No dollar amounts anywhere in this note.

**What it does.** In Full auto, for an ordinary held combo (not the full-slate ticket), the chooser's SELL verdict now sells, through the
existing automatic cash-out path, but only when ALL of these hold:
1. The Settings switch "Per-game sell decisions (Full auto)" is on (default on, meaning evidence-gated live) and this is not the backup Mac. Live selling also needs the record-only rows switch (`chooser_shadow`) on: with no evidence recording a sale could leave no row, so `chooser_live_on` fails closed and the Settings line says so.
2. Full auto is on. Manual mode is unchanged and still uses the Let it ride slider.
3. The combo's league has passed the evidence gate for the 'chooser_sell' action (see below), read from memory.
4. A game is in play, a fresh score is read, and a real, fresh, whole-position cash-out offer is already known.
5. Selling beats holding by more than the existing 5 cents per contract margin (a tie holds), on the net-of-fee bid and the learned slip.
6. At the moment of the sale `chooser_recheck` re-reads everything on the REAL offer: switch, Full auto, the league gate, the whole position,
   a young real offer, every open leg has a two-sided book, a fresh live score, SELL still wins by the margin, and the net is not under what
   was paid (a profit only; never routed as a loss cut).

Then the normal path takes over: hands-off, Pause, the daily cap, the sale bar, the real-ask gate and the account check. These sales get
ONE try on the offer `chooser_recheck` just approved, and no Flexible price: the normal retries would re-read only Pause, automatic selling
and the account, not the switch, Full auto, the gate, a fresh score or SELL-still-wins, so a backed-out first accept could otherwise sell on
a fresh, worse offer. A new offer is a new decision on the next round. The single-try marker is its own flag (`_CASH_CTX.one`), set for
the full slate and for "chooser sell"; the full slate's gross-line swap still keys on the full slate alone. Hedging is switched off for
these sales. No double down, cut or hedge comes from this change.

**The evidence gate.** `chooser_live_refresh` runs off the sell path (from `chooser_tick` and the watcher copy's `shadow_flush`, at most
every 10 minutes). It reads the scored `chooser_shadow` rows where the chooser said SELL AND a game was in play (`live=1`: live selling only fires in play, so a
pregame row is not evidence for it), and runs the shared `chooser_gate_rows` per league
(one row per bet, oldest 70% train / newest 30% holdout, 20+ settled comparisons, both slices gaining, t >= 2, bootstrap low end > 0). The
league must QUALIFY on its own record. A read older than `CHOOSER["live_ttl"]` (6 hours; a freshness rule, not a calendar limit), a
database that cannot be read, an unknown league or any other verdict means NOT live. A league that later FAILS drops back to learning by
itself.

**What a live sale writes (evidence integrity).** `log_decision` calls `chooser_did_note` for every sale. For the chooser's own sale
(why = "chooser sell") the row says the rules HELD (true by construction: the chooser only acts when `take_profit_reason` gave nothing) with
the REAL net per contract, would_do SELL, and `acted=1` (a new column, added to older databases by an ALTER). `chooser_resolve` scores an
acted row as the real net against the settled or late held value, and the "next rules action" lookup (which matches only SELL, CUT and
HEDGE rows) no longer picks the chooser's own sale up. `chooser_gate_rows` counts the acted row as the bet's row (it replaces the earlier
model-valued row of the same bet), so live losses reach the gate: a league whose live sales do worse than holding falls out of QUALIFIES.
The HOLD value in every row is the model's, which uses `ride_lam` (the Let it ride setting); each row records `lam` so reports can separate
them.

**Known limit.** The gate is read again every 10 minutes on a growing record, and its holdout is the newest 30% of that record, so it is
not a fixed, untouched holdout: repeated looks can pass a league by chance. The holdout minimum is unchanged (3) to keep PR A's recorded
behaviour byte-identical; the live sales' own results now feed the same gate and pull a league back out if they do worse. A fixed holdout
was added in change 236 (see the Release 179 section "Chooser gate: a fixed holdout"): a bet is holdout or train once, by a hash of its id, and a pass needs both the
rolling rule and the fixed rule. That split was per bet, so combos on the same game day (which win and lose together) landed on both sides. Change 238
(see "Chooser gate: the fixed holdout is split by game day" in the Release 179 sections) adds a second fixed holdout split by league and game day (fixed US Eastern time, 6 a.m. cutover), so a whole day is train or holdout; it needs
2 or more holdout days as well as 3 holdout bets, and a holdout mean at least one standard error above 0. Still tightening only, and a pass still
needs every earlier check. The game day is the Eastern date of the bet's first disagreeing row, never moved by a later sale and never dependent on the machine's time zone (the rows record no separate game date), and the gate is
still re-read every 10 minutes, so repeated looks are not eliminated, only made harder to pass by chance.

**Until the gate passes the run is exactly as before (PR A):** shadow rows only. The chooser's inputs are not even built unless the gate
has passed, and nothing is written to the sell state unless a pick is made.

**Settings.** One switch (`chooser_live`, default on) registered like the full-slate switch (`CFG`, `SHARED_KEYS`, `WATCHER_SYNCED`, the
watcher `SYNCED` and `SET_KEYS`, the web Settings page and the older Settings page) and a read-only line, for example "Per-game sell
decisions: learning (4 of the 20 settled comparisons needed in the furthest league; nothing is sold from it yet)" or "live in NBA". Counts
only.

**Deviations from the brief (for the reviewer).**
- The chooser's HOLD verdict does not veto the rules' own smart sell. The evidence only covers SELL against HOLD, so the slider's influence
  is replaced only by ADDING verdict-driven sales where the gate passed. The slider still shapes the risk scale inside the HOLD value.
- The pick needs an already-fresh real offer in memory and does not itself ask Kalshi for one. The normal sell path may request an offer if
  the cached one has aged out; `chooser_recheck` (including the backup-copy check) then judges that real offer before anything is sold.
- The gate is per league, not global.

Tests: `tests/suite/t_chooser_live.py` (gate and freshness, refresh from the database, the pick, the recheck, the live path with every
trading call faked: one sale through accept, gate not passed, kill switch off, manual mode, ties, one-sided and stale books, a price under
what was paid, a frozen full-slate ticket, Pause, the daily cap; the view; mutants; and the review fixes: a cancelled first accept is not
retried, no Flexible price, a hold value that rose before the sale, no hedge with auto-hedge on, Full auto and the backup copy re-read in
the recheck, a live sale scored against holding, a league falling out of QUALIFIES on losing live sales, pregame and HOLD rows ignored). `t_chooser_shadow.py` still proves the PR A runs are
byte-identical.

### Per-game cut and hedge decisions go live in Full auto (chooser PR C)

**Section:** Selling and hedging (Full auto). This is a money-gate change: it can sell a held combo below what was paid, and it can buy a
hedge, on its own. No dollar amounts anywhere in this note.

**What it does.** PR B let the chooser's SELL verdict act. PR C does the same for its CUT (a sale under what was paid) and HEDGE verdicts,
each behind its own evidence record, so a league can be live for SELL and still learning for CUT or HEDGE. Settings switch "Per-game cut
and hedge decisions (Full auto)" (`chooser_cuthedge`, default on, meaning evidence-gated live; registered everywhere `chooser_live` is: the
shared keys, the watcher's synced and settable keys, the settings payload, both Settings pages). It also needs the record-only rows switch
(`chooser_shadow`): every live action must leave an evidence row, so with no recording nothing acts (fails closed, and the Settings line
says why).

**The evidence gate, per action.** `chooser_live_refresh` now reads each action's own scored in-play rows (`live=1`, the chooser said that
action) and runs the shared `chooser_gate_rows` per league: SELL as in PR B; CUT on the same bar; HEDGE on the strict bar (at least 30
settled comparisons and t >= 3, `KNOB_EVIDENCE_STRICT`), because a hedge adds exposure. Results sit in `CH_LIVE["by"]` (SELL) and
`CH_LIVE["act"]` (CUT, HEDGE). `chooser_live_gate(league, now, action)` reads memory only and fails closed on no read, a read older than 6
hours, an unknown league or action, or any verdict but QUALIFIES. The default arguments of the gate function are byte-identical to PR B.

**CUT.** `chooser_cut_pick` (memory only) wants: the switch, Full auto, not the backup copy, the league's CUT gate, a game in play, no hedge
on the combo, `combo_decide` saying CUT (the bid is under what was paid and cutting beats holding by more than 5 cents per contract, a
tie holds) and a gross line. It is asked only in the profit-rules loop of `auto_sell_now` and only where NO existing loss rule is
involved: a stop-loss or learned loss cut that is ready or has triggered (`sl_ready`, `cut_ready`, `cut_trig`; a loss rule that is only configured but not triggered does not block it) keeps the combo, so there
is never a double act. The 90-second ask throttle and the selling mark apply as for any sale. The candidate (why = "chooser cut") then goes
through the normal path after `chooser_recheck(..., "CUT")` re-reads everything on the real offer: switch, Full auto, the CUT gate, no
hedge, the whole position, a young real offer, a fresh score and a two-sided book on every open leg, CUT still beating HOLD by the margin on
the real net bid, and the net really under what was paid. Like PR B it gets ONE try and no Flexible price (`_CASH_CTX.one`), and it is not
turned into a guarded stop-loss tag. Its purpose is "chooser cut", so it never counts as the learned loss cut, and it is listed as a
protective exit for the sale bar.

**HEDGE.** `chooser_hedge_pick` is the same shape on the HEDGE gate. `chooser_hedge_act` then places ONE immediate-or-cancel order
through `place_hedge` (never retried, a partial fill is not topped up, an unknown result is marked for a look) only after re-reading every
guard: the switch, Full auto, the strict HEDGE gate, hands-off, Pause, the daily cap, no cash-out or hedge already running, Kalshi
accepting orders, buying not restricted, the auto-hedge setting, no hedge yet, the existing hedge guards (fresh score, 3 or more
confirmations), a fresh two-sided price on the hedge side, the hedge covering the whole position, never costing more than the original
bet nor the hedge cap, a game in play with a two-sided book, Full auto's own limits (not braked, money room today, free money, an open
slot), the whole position confirmed on the account, and HEDGE still beating HOLD by the margin on the fresh price. The daily cap counts a
hedge (`sold_today` already counted "hedged" results). A combo with any hedge on record (or an unknown hedge) is left to the rules: no second chooser hedge, no chooser cut and no chooser sale on top of a hedge (`_chooser_hedged`, in the picks and in `chooser_recheck`).

**What a live action writes (evidence integrity).** `chooser_did_note` writes, for each of "chooser sell", "chooser cut" and "chooser
hedge", a row saying the rules HELD, with the chooser's own action as would_do, `acted=1` and the real value per contract (the real net
for a sale, what the hedge locks in for a hedge). It replaces the bet's earlier model row in the gate, so real losses reach the gate of
THAT action: a league whose live cuts or hedges do worse than holding falls out of QUALIFIES for it alone. The next-rules-action lookups
and the sale bar's evidence queries leave chooser cuts out.

**Hedge outcomes.** `place_hedge` now exposes the count Kalshi says filled (`_HEDGE_FILLED`, set before the save, so a failed save still shows it). The chooser logs result "hedged" (with the acted row, valued on the filled share) only for a check-mark with a fill count. A check-mark with no count, or an unknown outcome (the order may or may not have filled), logs "hedge check": it counts toward the daily cap (`sold_today` now counts "hedge check") and hands the combo off, but writes NO acted row, because the fill is not known. A refusal or no fill is "hedge failed". The existing guarded auto-hedge already logged "hedge check"; it now also counts toward the cap, a small tightening (an unsure automatic hedge uses up one of the day's slots, as an unsure sale already did).

**Settings switch note.** An unreadable settings file falls back to the saved default (on); the evidence gate and `chooser_on` are what fail closed.

**Not done here.** Full-slate and frozen tickets are excluded as in PR B. No double down. The chooser's HOLD verdict still never vetoes a
rule. A hedge whose fill is unknown leaves no acted row (see Hedge outcomes); the combo is still handed off.

**Review follow-ups (release 176; see the Release 176 section).** An error AFTER a per-game hedge order was sent is never
swallowed: the bet is marked for a look, a "hedge check" is logged (it counts toward the daily cap) and the phone is told, no dollars
(`_chooser_hedge_unknown`). The per-game hedge drops a stale cash-out price first, and neither it nor a double down starts past the pass
budget. Only the watcher (not the web app) writes `slate_alloc`. Not done, on purpose: Full auto's spend room does not yet count hedge
spending, and no daily-cap slot is reserved for protective sales (stop-loss, cut, hedge).

Tests: `tests/suite/t_chooser_cuthedge.py` (per-action gates, the strict HEDGE bar, the refresh, the picks, the CUT recheck, the live CUT
path with every trading call faked, the HEDGE order with each guard checked on its own, a cancelled first accept not retried, record-only
rows off, a gate not passed, a gate older than 6 hours, a frozen ticket, an armed loss rule, a league live for SELL only, acted rows, the
Settings line, the switch registered everywhere). Mutation script run: every mutant caught.

### Shadow weekly slate allocation (slate PR 2, measure only)

**Section:** Behind the scenes (measurement). Nothing is bought, sized, ranked or filtered from it, and no automatic money movement
changes. No dollar amounts anywhere in this note, the table or the report.

**What it does.** Each time the plan flush runs (`_slate_flush`, the follow-up pass, never under `odds.lock`, no network, no database
read on the buy path), `salloc_flush` takes the weekly slate plan rows that `slate_build` already holds in memory and works out which of
them it WOULD buy for the week, per league and week (`salloc_pick`, pure, never changes its input):

- Price every row on our own settled results (`own_hit_rate` and `rs_bucket`, the rank shadow's cache): EV in cents per contract after
  fees = (own hit rate - cost) x 100, where cost already has the fee in. Only bets with EV above zero can be picked. Nothing is padded:
  a game with no positive bet stays a stated skip (the week summary says "covered 5 of 6").
- Coverage first: games in kickoff order, each gets its best positive bet. Then the remaining open-bet slots are filled best EV first.
  The full-slate combo goes last, only into a spare slot.
- Diversification: no bet type past half the slots (never fewer than 2), no game in more than 2 picked bets.
- Limits: the number of picks is at most Pete's open-bet limit (`fa_state` max_open); each bet's size is a plain share (percent) of its
  kickoff day's spend cap, a Kelly-style weight inside the day, at most 25% for one bet (3% for the full slate), the day's total at most
  the confidence level's cap factor (`_fa_knob`). Shares are percents only, never dollars. The learned FaShareGuard shares are not
  applied (the real guard still decides real buys).

**What it records.** A new table `slate_alloc` (one row per week, league and plan key; picked or not with the reason, rank, games
covered, EV, own settled count, share, plus a `sum:<week>` summary row with games / covered / picks / types). It is created on demand
(`create table if not exists`), rows are upserts, and a row whose game has kicked off is frozen in memory and in the database
(`where kick > now`). `bought` goes 0 to 1 only (from the same held-ticket sets the plan flush uses) and `won` is copied once from the
plan, so the browser-app process and the watcher can both write without duplicates or overwrites. The summary row's kick is the first
kickoff of the week, so its coverage counts are as of the first game.

**Fail closed.** Switch `slate_alloc` (default on; registered in CFG / DEFAULTS, `SHARED_KEYS`, `WATCHER_SYNCED`, both watcher synced
lists and `FAL_NOT_WIRED` as "paper only, no pass mark yet"); it also needs `slate_plan` on. Off writes nothing and creates no table.
Every error is swallowed with a console note; a broken allocator never stops the plan flush's own rows. Row and age caps (8000 rows,
45 days) keep the table small; memory is capped too.

**The report.** `tools/slate_shadow_report.py` is read-only (sqlite `mode=ro`, no network). It compares the shadow slate with what was
actually bought, per league and clustered by game, in cents per contract after fees, with coverage and picks per bet type, and uses
`slate_report.py`'s gate (at least 40 clusters, oldest 70% above zero, newest 30% agree, bootstrap low end above zero; fewer is
COLLECTING). Output is RESULT lines (`RESULT slate_alloc league=... covered=A/B shadow_c=... actual_c=... diff_c=... verdict=...`).

**Proof it cannot move a real bet.** `choose_panel` and `FaShareGuard` outputs are byte-identical with the shadow on, off and broken, and
the candidates are untouched (`t_slate_alloc.py` D). Source scans show nothing outside the block, except the one call in the plan flush
and the settings lists, mentions the allocator, and the block has no network, sleep, order or sizing call (E). Mutants (no EV filter, no
type cap, no slot limit, no freeze, no share cap, no coverage pass, mutated input, switch ignored, own results ignored, bought flips
back, result overwritten) are caught (G).

**Tests.** `tests/suite/t_slate_alloc.py`, plus the existing `t_slate_plan.py` and `t_slate_report.py` still pass unchanged.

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

#### Ask Kalshi for a real offer when an estimate reaches the bar (issue #227)

When an estimate-driven plan SELL or smart-sell trigger fires in `auto_sell_now`, auto cash-out may ask Kalshi for a
REAL combo offer (`get_cash_offer`). It sells **only** if that real offer meets the same bar as any real offer: the
`exit_policy` bar, 97% of the line (`AUTO_CASH_SLIP`) on a fresh quote, and the below-cost skip (stricter than the
`FLEX_COST_SHARE` 95% floor) unless it is a real loss cut. **Never on the estimate alone.** The manual Sell tap is untouched.

- **Throttle** (`real_ask_gate(t, exempt=)`, state `MINE["real_asks"]`, noted by `real_ask_note(t)` and
  `real_ask_result(t, cleared)`): at most one request per combo per `REAL_ASK_GAP` (60 s), `REAL_ASK_HOUR_COMBO` (20) a
  combo and `REAL_ASK_HOUR_ALL` (60) in all per hour (all per process, in memory). **Back-off:** a combo whose last real
  offer came in under the bar (or none came) waits 60, 120, 240, 480 then `REAL_ASK_BACKOFF_MAX` (600) s between asks
  (about 9 asks an hour); an offer that clears the bar resets it. Three stuck combos therefore cannot use up the overall
  budget. **Exempt:** lock-in and a guarded stop-loss (`sl_ready`) only ever wait the plain 60 s gap: no back-off, no
  per-combo hourly cap, no all-combos cap (a stop-loss never waits minutes); an exempt ask never lengthens the back-off.
  Unreadable state fails closed (no request). Ask history, back-off and told-notes of combos no longer held are pruned
  each pass (`real_ask_prune`). Learned loss cuts ("cut loss") bypass the
  gate on purpose, so the #396 clock-retry behaviour is unchanged.
- **Log:** every request and outcome is a `log_decision` line: "REAL OFFER asked (...)" with ratios only (`est_vs_bar` / `offer_vs_bar`, "(amounts not logged)") and, when the
  gate refuses, "REAL OFFER not asked: ...; the estimate (...) never sells on its own" (one per combo per 300 s).
- **Switch off (`real_offer_ask` false) is stricter than before the switch:** automatic selling never asks Kalshi for
  an offer, lock-in and the guarded stop-loss included (the Settings text names them, #542); it sells only on a real offer already in hand that clears the bar (so a plan part-sale waits too). Kept on purpose
  (the safe direction); a learned loss cut still asks. The Settings text says so in plain English.
- **Card wording (#513):** the card reads the throttle read-only (`real_ask_gate(..., readonly=True)`, no state change, same
  exemption via the `MINE["sl_ready"]` copy that `auto_sell_now` keeps); while throttled it says "holding off asking Kalshi". `smart_trigger` keeps "will ask Kalshi for a real offer once the estimate reaches $X"; with the
  switch off it says "won't ask Kalshi (switched off)".
- **Untouched:** Pause (read first; unreadable = nothing), rule 8 (`rfq_unsure`), no live data = no sale, the daily cap,
  accept path, hedges.
- Test: `t_realoffer_227.py` (includes the drain case: 3 stuck combos, a 4th still gets its ask).
- **Error-dict stored offer (#514):** when Kalshi answered a real-offer ask with "no offers", the stored offer was an error
  dict with no `offer` key, and the next `auto_sell_now` pass raised `KeyError: 'offer'` (the "REAL OFFER not asked" note
  and the estimate-vs-bar checks) and aborted the whole pass, stop-loss included. A stored offer without a numeric `offer`
  is now treated as the plain estimate (the same as no offer stored): it can never sell, the throttle and Pause / Rule 8
  checks still apply, and the pass carries on to the next combo. No new automatic sale paths. Test:
  `t_offer_keyerror.py` (an error-dict combo first, then a cut-loss combo and a normal estimate combo).

#### Momentum shadow recorder and the real smart-sell trigger on combo cards

First deliverable of `momentum-exit-design.md` section 5. **Nothing here sells or buys.** It records and explains.

- **Recorder (`mom_record`, tables `mom_shadow`, `mom_after`, `mom_peak`).** Called once at the end of `take_profit_reason`
  (combos) and `single_sell_reason` (singles, live pass only: `track=True`, no `more`, no `cap`), each time inside its own
  try/except, with numbers the exit rule had already worked out. It never changes a return value. One `mom_shadow` row per
  evaluation when any verdict changes, else every 120 s per bet: win chance q, its high over the last 10 min, the drop
  `dq`, a placeholder `sigma` (0.05, nothing learned yet) and `z = -dq / sigma`, the real offer net of fees, the steady
  estimate, quote age, cost, payout, the peak, today's decision / reason / line, a plain `why_not` (`q<50%`,
  `no real quote`, `below floor`, `peak<arm`, `no live data`, `smart sell off`), two HYPOTHETICAL verdicts and the Pause
  flag (recorded only). Hypothetical `m_protect`: real offer, `z >= 2.0`, offer >= cost - 5% of cost, holding worth
  <= offer x 1.10. `m_cut`: stricter (`z >= 2.5`), holding worth less than the offer, offer >= 30% of cost.
  `mom_after` is opened for rows where something fired and fills the offer at +30 s, +1, +5, +15, +60 min (from the first
  evaluation after each time) and the lowest seen; `mom_settle` (from `live_view`, once per bet per run) adds the
  outcome (`won`, `lost`, `cashed`) and payout. `mom_peak` keeps each bet's peak so a restart does not lose it; it is
  reloaded only into the recorder's own dict, never into `MINE["peak"]`.
- **Bounds.** Setting `mom_shadow` (default ON for recording; false = off; a plain DEFAULTS key like `sig_shadow`, not in
  `SHARED_KEYS` or the watcher list). Throttled, 100k-row cap, 60-day prune (every 6 h), every error swallowed through
  `console_note`. Pause, rule 8 and the no-live-data guards are untouched: nothing in the recorder places an order.
- **Log lines (console).** `MOMENTUM would sell <ticker> rule=protect z=2.4 q 61%->44% offer net $4.91 vs cost $4.99
  (today: hold, q<50%)` once per episode; `NO SELL <ticker>: blocked by <q below 50% | offer under floor $X | lock-in not
  armed (peak $Y < $Z) | no real quote | no live data>` every 10 min per live position.
- **Off the sell path.** `mom_record` does only in-memory work and appends the DB writes to a bounded queue; a daemon
  thread (`mom-shadow-writer`) writes them, and the prune runs there too. Errors are swallowed. Each row carries a process
  tag (`main` / `web`) and a `sid` dedupe key (`proc:ms:ticker`), so the web app and the watcher never double-write.
  `MOM["pend"]` entries expire (about 90 min), are capped (400), `mom_after` has a `ts` index and a row cap, and a bet's
  peak is reset when its cost changes or it has not been seen for 6 h (a re-bought single does not inherit the old peak);
  `mom_settle` removes its `mom_peak` row. `why_not` judges a combo on the better of estimate and gross offer, a single on
  the net offer, and uses the tuned `q_min`.
- **Combo cards.** `smart_trigger(t, h)` (display only) adds `smart_at`, `smart_over`, `smart_txt`, `smart_chip`,
  `smart_state`, `lock_at`. It says "should sell on the next check" only when Auto cash-out is on and nothing blocks it
  (`auto_sell_blockers`: Pause, daily limit, "I'll sell it", Kalshi refusing sales, unclear last sale, cannot trade here);
  otherwise it says why it won't sell right now, and shows nothing when Auto cash-out is off or the bet is "I'll sell it".
  The old let-it-ride number is relabelled **Sell at** (card) and "sells once the offer reaches $X" (row), plain words from polish-143 (#572). Lock in reads "Protects a profit once the offer has
  reached $X."
- **Tests.** `t_mom_shadow.py` (synthetic DB: rows written, a failing recorder changes nothing for selling, log lines,
  kill switch, throttle, pruning, nothing reads the tables back, card text).

#### Money-guard batch: fee-aware "profit" (#432) and Combo Buy legs re-check gaps (#498)

Three small safety tightenings. Each makes the app do less; nothing new buys or sells, and Pause, caps, quarter Kelly and
rule 8 are untouched.

- **#432, "a profit" is after the selling fee.** The auto cash-out cost floor was already net of the fee on the first
  offer (`auto_sell_now`, `combo_sale_net`) and on a retry (`FLEX_COST_SHARE`, 95% of cost net). Two places still said
  "at or above cost" on the gross offer. `flex_decide` now judges its `profit` flag on `min(offer, net)` (net passed by
  `_accept_with_retries`; with no net passed, a manual tap, it is the offer as before; a NaN or unreadable net is never "a profit": that yes is refused), so a retry that nets under cost
  can no longer be taken as "a profit, and the chance has dropped". `cash_nudge` (alert only, never sells) stays quiet
  when the offer nets under cost. `combo_sell_fee` still switches the fee model off (then net = gross). Singles already net
  the fee (`single_sell_reason`).
- **#498 (1), sent-but-empty legs list.** `accept_offer(..., legs_sent_empty=True)` / `buy_legs_refusal(sent_empty=True)`
  refuse with "the page sent an empty legs list" (nothing sent, offer kept). The web app's Buy sets it when the page's `legs`
  key is a list with nothing in it. A page that sends no `legs` key at all (an older page or a hand-made post; longshots.js always sends real tickers) is
  unchanged: still held to offer = card.
- **#498 (2), hub build-form Buy.** The hub's `/simple` Build form now carries the card's leg tickers in a hidden `legs`
  field; `builder.buy(i, legs)` refuses a Buy with no legs ("That page is out of date ... Nothing was bought") and passes
  them to `accept_offer(expect_legs=...)`, which checks them against the stored offer and the combo now on that card
  (hard rule 7). An old page open across the upgrade just has to be reloaded.
- **Skipped on purpose (commented on the issues):** #365 (a per-game overlap skip on killer, standing orders and the
  panel changes which automatic buys happen and needs Pete's thresholds), #328 (no real combo fee data: no ledger on this
  machine to read, and guessing a fee would change sizing).
- Test: `t_money_guards.py` (synthetic engine, faked Kalshi). Existing `t_buy_legs_203`, `t_flexcostfloor`, `t_combofee`,
  `t_cashnudge` still hold.

#### Do-now batch A: small safety and docs tidy-ups (no display change, no money logic)

- **#458 (hub write ids).** The phone-to-Mac hub no longer accepts an id made only of dots (for example
  `DELETE /portfolio/orders/.`). Real ids that contain dots still work. Refs #458.
- **#457 (money stamp).** Failed cash-outs with no bet id no longer share one key, so two different failures cannot hide
  each other's "money moved" stamp for a minute. The `money_note` double-stamp half is not changed. Refs #457.
- **#434 (Pause read).** If the Pause read fails, the app still treats it as paused (nothing sells or buys by itself), and
  now prints one plain console line, at most once a minute. Refs #434.
- **#441 (exit replay one-liner).** `docs/EXIT_REPLAY.md` now downloads a fixed commit of the script and checks its
  fingerprint before running it; a test keeps the doc in step with the script. Refs #441.

#### Combo trail: a read-only tool that traces what happened to a team's combos

`tools/combo_trail.py` answers "why did that combo ride to settlement?" without touching anything. Run from the app folder:

    python3 tools/combo_trail.py --team nuggets --date 2026-11-23

- Finds every combo or single whose legs name the team (case-insensitive; names are decoded from the leg tickers using the
  engine's own team tables) within 2 days of the date.
- Prints legs by name, cost, payout, when bought; a timeline of at most ~60 lines (combo chance, Kalshi offer real vs
  estimate, the smart-sell line when logged, every auto-sell decision with its reason and the Let-it-ride setting, the
  result); then peak offer vs cost vs sell line. Also saved to `~/combo_trail_summary.txt` (`--out` to change).
- Reads `combo_history.db` (sqlite `mode=ro`) and `combo_autosell_log.jsonl` (where skips and their reasons live; only
  sales are in the database). No network, no Kalshi keys, never starts the watcher, never writes. Only a fixed list of
  fields is printed: no tokens, keys, order ids or balances. Missing tables or files print a "skipped:" line.
- The decision log names combos only as "Combo N"; the tool prints that name next to the legs so the two can be matched.
- Test: `tests/suite/t_combo_trail.py`. No trading logic is touched.
- Importable: `build_report(db, log, team, day)` takes any open sqlite connection plus the decision-log records, so a remote read-only front end can reuse it; the local command stays as a fallback.

#### Wider log and data access for the dev Mac (follow-up to #377)

- **Console log 503 fixed.** The scrubber rebuilt URLs with a parser that raises on a malformed URL (and, on newer Pythons, on its
  own `https://[host]` placeholder), which failed the whole answer. URL handling is now regex-only, scrubbing is idempotent, and one
  bad line is withheld on its own.
- **Only credentials are scrubbed now.** API keys, tokens, private keys, auth headers and passwords are masked and the answer still
  fails closed on them. Team names, tickers, prices, balances, outcomes, emails and hostnames are kept.
- **Auto cash-out records name the legs** (`picks`) instead of only "Combo N".
- **Read-only data window** (`source=db`): SELECT-only questions about the collected data over the same endpoint, same code, same
  Tailscale-only reach, same "Let the dev Mac read logs" switch. Client: `tools/read_prod_logs.py --source db --table X --since ...`
  or `--sql`. The database file is never sent.
- Settings sheet wording: plain English, no Terminal steps.
- CLAUDE.md hard rule 9 reworded: query results over the endpoint are allowed; the database file, key and `~/combowatch` are not.
- **Money follow-ups from the independent review (#499, #500, #496; nothing loosens a guard).** `flex_fb_events` returns ONE entry per sale (its
  first comparable retry, stamped with the sale's last retry time), so the learned fallback share (`FLEX_FB_MIN_N` = 20) needs 20 different sales,
  not 20 retries; the per-league pre-check counts distinct positions too (`t_flexlearn.py`). `book_depth_shared` (a fetch at most 3 s old, else
  fresh) serves the two selling-guard reads (`break_ok`, the learned score-age check); `max_age=0` stays a truly fresh read for every buy, sale
  and hedge check (`t_bookshare.py`). `ledger_price_paid` with no saved `unit_cost` is `(cost - sell_fees) / n_bought` (display only;
  `t_storecounts.py` C3b). #498 was already done by #515. #501 (learn the loss-cut clock cadence) skipped: bounds not agreed, no evidence.
- **Money batch D (#421, #452, #450; no new switch).** `autosell_pass` (standing take-profit, dormant while `RESTING_SELLS_OK` is False) returns
  at once when `trading_paused()` (unreadable = paused); Pete's Cash out taps do not use it. `order_legacy_body` keeps the forced `reduce_only` for
  a sell intent (#443). `fetch_account(max_age=0)` sends `fresh` so the hub's `account` op skips its 3 s `HUB_FRESH_FLOOR` and reads
  Kalshi once; other `max_age` values are unchanged (#271), an older watcher ignores the key. Test: `t_money_d.py`.

**Release 142: Cautious default loss cut: 12.5% win chance, on from day one (Pete, option A).**

**What changed.** The learned "cut loss" in `exit_policy` used to be off until a league had its own 30+ results. It now starts
ON for every league's combos at a **12.5% win chance** (`LOSS_CUT_DEFAULT`), through `smart_params` (`loss`, `loss_src:
"default"`). Singles are not included (the evidence was combos only).

**Nothing else loosened.** Every guard is unchanged: `stop_loss_leg` (fresh live score, not halftime, at least half the game,
pick under 50% and 20+ points under its pregame chance, 3+ checks over 3+ minutes), a real Kalshi offer, at least 2% of cost
(`CUT_ACCEPT`), at least 97% of the first offer, Pause, and the Auto cash-out and Smart profit-taking switches. No new money
movement: it only changes the starting value from "never".

**Per-league tuning replaces it.** A league's own value (30+ results, `SMART_BOUNDS["loss"]` 10-30%) wins over the default.
`smart_tune` now tunes from 12.5% rather than from "never", and marks `loss_off` if it ever chooses to stop cutting; only that
explicit choice (or self-tuning's smart_loss set off) keeps a league off. A borrowed sport/everyone value is still never used.

**Switch.** `loss_cut_default` (Settings > Cash out, default ON, synced to the Pi). Off = exactly the old behaviour.

**Measurement.** Every firing is logged in the sell log as `loss_cut`: `{src: "default"|"league", cutoff, chance, offer, cost,
legs}` next to the usual `offer`, `cost`, `chance`, `picks`. Re-run the replay (fit first 70% by time, score last 30%,
game-day bootstrap) at about 30 settled combos per league; move the default or switch it off if a winner is cut or the extra
dollars turn negative.

**Evidence is thin (be honest about it).** 131 settled combos, about 13 game days. At 12.5%: 18 cuts, no winner cut, about +$59
versus holding but only about +$10 versus what prod already did. Out of sample: 4 cuts, about +$13 versus prod, bootstrap range
roughly $0 to +$39, so it may be flat. 15% cut a winner. This is a cautious start to be re-measured, not a proven gain.

**Stepper.** Self-tuning (knob) stepping now judges a league from 12.5% (what live really uses) unless the league was explicitly
turned off, and a brake resets a league's loss cut to 12.5%, not to "off". The default is never double-applied: a step or a
league's own value replaces it. The Bet card / loss chip (PR feat/loss-chip) reads the same `smart_params` fields, unchanged.

**Tests.** `tests/suite/t_cutloss_default.py` (default fires under guards; not above 12.5%; not when any guard fails; switch off
restores old behaviour; league value overrides; firing record). `t_cutloss.py`/`t_tune.py`/`t_knoblive.py` updated for the new default.

**Release 142: Money batch E: real-offer card, veto flapping, per-call fresh read (#525, #475, #536/#450).**

- **#525 (card wording only).** Smart sell's card said "holding off asking Kalshi" while a combo was backing off, even when Lock in
  (armed: the peak reached its arm line) or a guarded stop-loss could still ask Kalshi, because auto cash-out sends those two asks past the
  back-off. The card now treats an armed Lock in like a ready stop-loss. Display only: `real_ask_gate(readonly=True)` still changes nothing.
  The "over the bar but under cost" test in `t_realoffer_227.py` now also checks the decision log says "below what you paid", so it is the
  cost rule that stops the sale, not the bar (it fails when that rule is removed). Item 3 of the issue (no hourly cap on exempt asks) is left as
  it is: same 60 s cadence as before #514, a cap on a stop-loss would delay a loss cut; open for a decision.
- **#475.** `mkt_learn`'s recency check (the newest 30% of a group's markets) now has to clear zero by `MKT["hold_se"]` (1.0) standard errors of
  that slice, not just be above zero, and a group that was vetoed stays vetoed until the check has held on every run for `MKT["hold_wait"]`
  (2 hours). So a `hold_gain` hovering near zero no longer flips the weight, and `longshot_leg_fair` with it, from one run to the next. Only
  stricter than before: a weight the old rule vetoed is never given. The history (`MKT_VETO`) is in memory; after a restart a group that was never
  vetoed is judged by the margin alone with no wait. The Settings switch `mkt_hold` off still means the in-sample bar alone. Test: `t_mkthold.py` section 8.
- **#536 (follow-up to #450).** The must-be-fresh flag for the hub's `account` read is now an argument of that one call
  (`_fetch_account(fresh=True)`), not the module global `ACCT_FRESH`, so a read another thread starts or finishes in between can no longer clear a
  guard's flag. Behaviour is otherwise as in #533. Test: `t_money_d.py`. The sibling flag `ACCT_HUB_STALE` is still a module global (it only decides
  whether a held-back copy is cached; guard reads never use the cache): left alone, noted for review.

**Release 142: Wording batch C: self-tuning card and test push (display and notification wording only).**

Nothing about when or whether a sale, hedge or buy happens changed, and no number the app tunes changed.

- **#304:** the "The brake" sentence on the registry card is one short line: "if 4 automatic sales in a row, or 5% of a month's
  automatic-sale stake, got less than holding was worth at the time, a league goes back to its starting numbers for 14 days
  (any number it had made stricter stays)."
- **#283:** a change the app made since you last opened "What self-tuning changed" now carries a small "New" tag (opening the
  card counts as a visit; the very first open tags nothing). The "self-tuning test, nothing changed" brake message no longer
  sends a phone push when self-tuning is off; it stays on the Results card. The live brake push (self-tuning on) is unchanged.
- **Already done on develop, no change here:** #313 (Selling at a loss says where Let it tune itself is on; Prefer hedging has no fixed
  "5%"; dimmed rows say why), #307 items 3-4 (brake banner says "keeping any number it had made stricter"; haptics card lists the
  folded Settings headers), #304 first half (one phrase, "worth at the time"; header counts a brake), #283 intro split into
  what moves / the bar / the brake with "clearly more than luck", and "Where it stands now" not repeating a Changed value,
  #290 (one progress line per league; "skips helping" only when it holds a league back, PR #547).


#### Fee focus: what fees really cost, and would fewer, bigger bets help (measurement only)

**Section:** Selling > "Early-exit value test, phase 1" (next to `tools/exit_replay.py`)

`tools/fee_focus.py` is a read-only analysis script, one standalone file (it copies exit_replay's read-only helpers, so
it needs nothing else). The Air's updater copies only the app's own files, so `tools/` is not in `~/combowatch`; one line
fetches the script (public code, no key) and runs it (from a full clone: `python3 tools/fee_focus.py --out ~/fee_focus_summary.json`):

```
curl -fsSL https://raw.githubusercontent.com/peetah-138/nfl-combo-planner/develop/tools/fee_focus.py -o ~/combowatch/fee_focus.py && python3 ~/combowatch/fee_focus.py --out ~/fee_focus_summary.json
```
 It opens `combo_history.db` with the same read-only helper as
`exit_replay.py` (sqlite URI `mode=ro`), never writes to it, makes no network call and needs no key. It prints and writes
**group aggregates only**: no tickers, no dates of individual bets, no order ids, no balances; any cell with fewer than 20
bets prints "n<20, hidden". Missing tables or columns print "skipped: ..." for that part and the rest still runs. It is
descriptive: nothing in the app, no buy, sell, sizing, cap or gate reads it, and no live behaviour changes.

**Part A, fees (ledger).** (1) Recorded entry fee vs the standard `ceil(0.07 x n x p x (1-p))` per order, by single vs
combo, both against the unrounded and the cent-rounded formula (this answers the open "what do combos pay" question; the
combo ratio is exact on single-fill rows, `nf == 1`; zero-fee combos stay in the sample, so a true "combos pay no entry fee" shows as a ratio near 0 and Part B then uses that ratio). (2) Fee as % of stake by stake bucket ($0-1, 1-2, 2-5, 5-10, 10-25,
25+) and price bucket (<15c, 15-30, 30-60, 60-85, 85+), and the rounding excess (the cent round-up) as % of stake.
(3) Round-trip fees for bets sold early vs held, per bucket, and whether rebates or refunds show (negative or zero fee
rows; the ledger keeps only fee totals, so a refund netted inside a positive total is invisible).

**Part B, few strategic bets.** Net return per $ staked after fees, with game-level bootstrap 95% ranges, by grade, EV
quartile, stake bucket and bets that day (1-2 / 3-5 / 6+), on the real ledger and on the settled `sb_paper` book (every
paper bet re-scored at the app's flat $5 with whole contracts and the fee rounded up; combos use the Part A ratio).
The same grade and EV cuts are also run on the REAL ledger bets that the paper book scored too (matched on the sorted leg
tickers; `real_bets_by_paper_grade_and_ev`). Then the what-if: only the top N (1, 2, 3, 5) bets a day by EV, at 1x, 2x and 3x the paper stake, fees recomputed with
rounding. The rule is picked on the first 70% of days (best per-dollar among the 2x and 3x rules) and scored on the last
30%; `paper_book_as_staked` (the paper book at its own stakes, not real P/L) is printed beside it.

**Caveats the output states.** Lost singles have no recorded size unless a `sell_log` row exists, so price-bucket and ratio
cells lean toward won and sold rows. `ledger.fees` sums over fills (ratio exact only for one fill). `sb_paper` covers
about 60 days, is a different population from real buys, and its recorded `plain` uses the app's unrounded fee model.
Top-N cells shrink fast; hidden cells mean "too few to say". A past sample, not a decision.

Tests: `t_feefocus.py` (synthetic history: byte-identical file after, no tickers or dates in the output, cells under 20
hidden, the combo fee ratio read right at 1x and 2x, the 70/30 simulation grid, missing tables and files degrade).

#### Loss-cut default: review fixes (#556 follow-up)

- **Pre-marker "never cut" leagues stay off.** A league with 30+ results and no loss cut, with no `loss_off` key at all (tuned
  to "never" before the marker existed), is now treated as having chosen "never cut", so the 12.5% default does not override it.
  Read-time only, nothing is rewritten. An explicit `loss_off: false` or a league under 30 results still gets 12.5%.
- **Fails closed.** If `_loss_cut_chosen_off` cannot read the settings it now returns True (no default cut), not False.
- **Doc fix.** `loss-cut-default.md` said a brake resets a league to 12.5%; the code applies no default while braked.
- Tests: `tests/suite/t_cutloss_default_legacy.py`; `t_cutloss_default.py` untouched-league case now uses under 30 results.

#### The loss guards are judged on the decisions that really run (issue #265)

the full change (not the "worse of two" shortcut) after the Opus review of #576 held this out.

`sl_prog`, `sl_drop`, `sl_checks`, `sl_span` and `sl_gap` gate two decisions: the manual stop-loss switch and smart sell's
learned loss cut (`stoploss_params`, `sl_confirm_params`, `_cut_guard_ts`). The weekly stepper judged them on the switch's
replay alone (`_sl_replay`), so a step could be justified by a feature that is off and move a number a live feature uses.

##### What changed

- `knob_judge("sl", ...)` for those five knobs now calls `_knob_res_loss` per bet, on `knob_loss_drivers(vals)`:
  the **learned cut** runs when smart sell is on and the group has a cut-off (the cautious default 12.5% included); the
  **stop-loss** runs under Settings > Selling at a loss = Allow, or under Let it tune itself when the group's own
  `sl_auto` is on. Cut only: the cut's real-record replay (`_knob_replay_at`, i.e. `_replay_real`, the guards gating its
  loss cut). Stop-loss only: `_sl_replay`. Both: whichever would have sold **first** on that bet (on a tie the lower
  result), because both would sell the same bet once. Neither: the bet's settled result, so the step gains nothing.
- Net dollars after fees: the replays' sale prices are Kalshi's offers (or the estimate, with the 3% haircut on a loosening
  step, #285) against what the bet cost; singles are not in this judge (loss guards are combos).
- Out of sample: unchanged `knob_evidence` (only bets after the group's last step, step picked on the older 70%, the newest
  30% must also gain). Brake, one mover per value, borrowed values only stricter, the start while braked: unchanged.
- New for a **loosened** loss guard (also held tighten-only, see below) (`sl_prog` or `sl_drop` below the live value; the counts can't go below their start): the
  bootstrap range of its net gain must be above zero too (the same check `sl_feed_age` and `brk_*` already had).
  A tightening step keeps the ordinary bar.
- Fail closed: no price record or damaged evidence for a bet raises `KnobJudgeUnreadable`; the stepper marks that knob
  `unread` (logged, nothing moves) and carries on with the league's other knobs.
- Untouched: `sl_auto`'s own judge, `_sl_tune` and everything smart_tune does with "Let smart sell tune its own numbers" OFF
  (the old numbers exactly), the guards themselves, Pause, caps, rule 8. No new automatic money movement: it only changes
  which step the existing self-tuning may take. The registry text for the five knobs now names the new judge.

##### Loss guards unlock on evidence (#193; replaced the tighten-only first run)

Pete: full auto should adjust almost everything when the evidence backs it. The five loss guards no longer wait for a hand-set
marker to LOOSEN. A loosening step goes live (one small step, paced by new settled results since the group's last live step,
never the calendar) when ALL hold: the existing judge clears the whole shared bar (older 70% pick, newest 30% agree, net of
fees, bootstrap low end above 0, min sample); the brake is not cautious; the setting is not frozen, paused or held after an
Undo; the saved-numbers file and the control file read cleanly; Pete has not forced it off; the step is one registry step inside
the bounds. Otherwise it is logged `would have loosened` with the reason in words. Tightening is never gated.
- `lg_unlock(...)` is the decision; `lg_bounds_ok` the outer floors; `lg_marker()` reads `lg265_loosen_ok` from the file itself.
  The marker is now only a force-OFF: `false`, a damaged file, or any non-boolean value = never loosen (fail closed); missing or
  `true` = the evidence decides (`true` adds no power). `_knob_put_blocked` rechecks it at save time.
- Hard outer floors, never crossed: `sl_prog` never under 35% (`SL_PROG_FLOOR`), `sl_drop` not under 10 pts, `sl_checks` not
  under 3, `sl_span` inside 180-600 s, `sl_gap` not under 120 s. `sl_feed_age` and the fresh-score, in-play, two-sided-book and
  halftime-break floors are not loss guards here and are never loosened.
- A loosening is a trial: `e["lgu"]` = {knob, from, to, at}. `lg_trial_verdict` keeps it pending until `LGU_KEEP_N` (10) fresh settled
  bets, then keeps it, or reverts it (a live tightening step back to `from`) when going back would have gained. `lg_unlock` refuses any
  loosening in a league while one is still pending (one at a time across the five guards). Never mark kept before the fresh-bet count.
- `sl_checks`, `sl_span`, `sl_gap` start AT their bound (3, 180 s, 300 s): they cannot loosen past their start. Their only loosening is
  back toward the start from a tightened value. Do not read the bounds tests as proving a loosening range that is not there.
- `_knob_save` over a damaged file keeps a `.damaged` copy and writes `lg265_loosen_ok: false` (loosening stays off; the save is not refused
  because the brake and Undo use it too).
- `sl_prog` going BELOW its 50% start is decided PER LEAGUE. `ecg_gate(now)` returns `{verdict, n, need, leagues: {lg: {floor, by}}}`:
  for each league it replays that league's own `early_cut_shadow` rows (`ecg_gate_rows(rows, lo, group, since, strict)`) in the played
  window [lo, 50%), one result per real game and side (`ecg_real_game`: the date-and-teams part of the ticker), the cut compared with
  the later cut at 50% (else holding), and steps the floor 45, 40, 35 only while each wider window qualifies. A loosening step also needs
  the strict per-group gate `ecg_unlock_gate` (30 results since the group's last step, t of 3, bootstrap 2.5th percentile) because
  `knob_tune` asks it for sl_prog going under 50%. The shared rule is `early_cut_cond` (the same function the offline report's `would_cut`
  mirrors; a parity test pins both, plus `LIVE_SPREAD` and `FEE_RATE`). The verdict is kept in memory (`ECG_CACHE`, refreshed by
  `ecs_tick` and each weekly run, 6 hour ttl) so the sell path never reads the database.
- The sell path: `more_prog_floor(now, league)` is the league's floor only while the cache is fresh and its verdict is QUALIFIES (else 50%).
  `stoploss_params` uses `max(saved sl_prog, more_prog_floor)` so a saved value under 50% is never trusted without the verdict, and
  marks `early`. Below 50% `stop_loss_leg` and singles B (`more_eval`) both also need `early_cut_live` (a modelled win pick, a fresh
  two-sided book, `early_cut_cond` true). B keeps `max(learned, 0.50)` unless that league's gate and the live condition both hold, and
  clamps `sl_drop` to the 20-point start. `MORE_PROG_MIN` no longer exists.
- Log wording: "the loss cut can now act earlier: 45% of the game instead of 50%" (and the matching lines for the other four).
  Undo, Freeze, Back-to-start and Drift treat these steps like any other knob step. `ap_status_view` has a `lossguards` block
  (state, plain text, early-cut line from a FRESH verdict only, leagues where a guard has loosened) shown in the Full auto tab and `ap_status_lines`.
- Tests: `t_lossguard_unlock193.py`; `t_lossguard265.py` section 6b now covers the marker as a force-off.

##### Known gap, not fixed here

With the self-tuning switch OFF, smart_tune's older mover `_sl_tune` (writing `sl_prog`/`sl_drop` into smart.json, read
by `_knob_sl` near `nfl_combo_planner.py:26647`) can still loosen those two guards on its own stop-loss-only score. This
change and its tighten-only rule do not touch that path ("off = the old numbers exactly"). Filed as a separate issue.

##### Which live numbers can move, and by how much

Only these, only one step per league per weekly run, and only when the bar is cleared; bounds are the registry's:
`sl_prog` 35-90% of the game (step 5 points, start 50%), `sl_drop` 10-45 points (step 5, start 20), `sl_checks` 3-6 (step 1,
start 3), `sl_span` 180-600 s (step 30), `sl_gap` 120-300 s (step 30). The counts never loosen below their start. A league
borrows only the stricter value of its sport's or everyone's.

What moves versus the old judge (the old one's answer vs the new one's, dollars on one recorded game, stake $10 payout $20,
a pick falling from 60% to 10% late in Q3; reproduced in `t_lossguard265.py`):

| Settings | Step | Old judge | New judge |
|---|---|---|---|
| Let it tune itself, sl_auto off (a cut-off set) | `sl_prog` 50 to 55% | -0.98 | 0.00 (the cut is unmoved) |
| same | `sl_drop` 20 to 15 pts (a LOOSENING step) | +0.66 | 0.00 (no stop-loss runs) |
| same | `sl_span` 180 to 210 s | -0.98 | -1.64 (the cut would not have confirmed) |
| Allow (guarded) | `sl_prog` 50 to 55% | -0.98 | -0.98 |
| Allow (guarded) | `sl_drop` 20 to 15 pts | +0.66 | +0.64 |

So for the common setting (the cut on, the stop-loss off) the old judge could have loosened `sl_drop` on a feature that
was off; the new one cannot. Steps the old judge would have taken for stop-loss reasons stop; steps that matter to the cut
(and were invisible before) can now qualify. Under Allow the answers are close, because the stop-loss sells first.

Honest limit: Pete's real price history is not on this machine (it lives in the watcher's database), so there is no
replay over it here; the table is a recorded-game fixture plus the random-state tests. The first weekly run after release
logs every guard step it considers in `knob_shadow` (status `qualifies`, `vetoed`, `below`, `unread`), so the effect on the
real record is readable before a second step is taken.

##### Tests

`t_lossguard265.py` (drivers per setting; the old vs new numbers above; earliest sale, tie, one rides on, neither;
neither runs = no gain; `sl_auto` judge unchanged; unreadable record = no step and the other knobs still judged; the five
use the new judge; `_sl_tune` untouched). Existing `t_knobpr567.py`, `t_knobstep.py`, `t_knoblive.py`, `t_knobreal.py`,
`t_knobs.py` and `t_stoploss.py` pass unchanged.

#### money-i-144: money backlog, last third (#551, #300, #302)

Three guard-side fixes. Nothing here adds an automatic buy, sell or hedge, loosens a guard, or touches Pause, caps or rule 8.

- **#551a, books-weight veto (`mkt_learn`):** a run where a group is not earned at all used to delete its veto entry, so the next
  good run was earned at once and the 2 h wait (`MKT['hold_wait']`) was skipped. The entry now stays and its clock restarts
  (`since = None`). Stricter only. The Settings switch off (`mkt_hold`) behaves as before (in-sample bar alone).
- **#551b, Live card:** the "Lock in" line (`lock_at`, `lock_armed` in `_smart_trigger`) now uses the tuned `trail_arm` and
  `trail_arm_cost` that `exit_policy` really sells on (via `knob_exit_prm`), not the fixed 60% / 1.5x. Display only.
- **#300, brake footing:** the combo discount at the sale (`rec["disc"]`, already in the decision file) is now stored in
  `sell_log` (new `disc` column, added to old files) and `knob_sale_expect` uses `max(today's discount, the one logged at the
  sale)`, ignoring unusable values. Never lower than before, so the brake can only trip sooner, never later.
- **Fallback:** if only the `disc` column cannot be added, `sale_store` still stores `live` and `ask` (`STORE["sell_disc"]`).
- **#302, test only:** `t_money_i.py` adds the `auto_sell_now`-level test (learned 0.99 slip: an offer at 0.98 x the line is
  skipped, 0.995 x sells, 0.97 control sells at 0.98).

##### Live numbers that could move

1. The self-tuning brake (`knob_brake_check`) can trip a little sooner for a league whose combo sales were made when Kalshi's
   discount was higher than it is now. A brake puts that league's tuned exit numbers back to their starts (the strict direction).
   Single sales, thresholds, `KNOB_EPS`, the streak length and the 30-day share are unchanged.
2. A books-weight (`MKT_W` weights, so `longshot_leg_fair`'s blend vs Kalshi's mid in the 65-80% long-shot band) can stay 0 for up
   to 2 h longer for a group that flaps between not earned and earned. Weights are only ever removed, never added or raised.
   The veto record is in memory, so a restart still clears it, as before.
3. A braked league loses the default 12.5% loss cut (existing behaviour: no cut is the strictest while a brake holds), and the brake can now trip sooner, so the default cut is dropped sooner. Worst case about $1 of salvage on a $10 payout per combo that would have been cut. Pinned by `t_money_i.py`.
4. The Live card's "Lock in arms at $X" figure changes for a league whose arm numbers were tuned. Display only; the sale is unchanged.

Nothing else: no stake, price, floor, slip, cap or buy decision changes.

##### Not done (from the last third of the money list)

- #519 (needs Pete: whether a Settings card / enforcement is wanted, and the caps), #299 (needs Pete's view on the #284 wording and
  the band), #301 (needs a design decision: pricing both judge directions the same way moves tuned values), #353 (the server half
  adds a card state on the buy path; the client half already ships), #246 (PR #593 is open on it; the rest is the sell-path text).
- #302's replay differences (auto cap, retries at 0.97, ask throttle, offer timestamps) change the judge's results and wait for a
  decision; only its requested test is added here.

#### learn-c-144: learning follow-ups (#477 #476 #474 #309 #291)

**Already on develop, skipped on purpose (nothing changed for them):**
- #477 league blend double counting: fixed in #549 (`_lgsh_minus`, disjoint counts; `calib_fair` unchanged).
- #476 league shadow dollars gate: shipped in #549 (`league_shadow_q`, `lgsh_gate`).
- #474 mkt_learn holdout: #549 made the weight pick on the oldest 70% and require a gain on the newest 30% (stricter-only), #566 added `mkt_holdout_report`. What is left (a holdout that may pick a weight the old rule would not, and the inert `hold_min`) is a measure-before-change pass on real settled data and would loosen a live number, so it stays open.
- #291 paper book: #566 added the panel's one-per-game-and-family, spread/total share and daily-size rules. The rest (ahead floor, fill cap by depth, buying at approval time, a stage-3 extras budget) needs data that is not recorded or a stage-3 definition that does not exist yet; paper only, left open.
- #309 bullets 1 (labels, #564) and the `ideas.js` NaN check (`pct(null)` already returns a dash, `common.js`).

**Done (#309 nits, read/record side):**
- `_knob_items`: a cashed combo's `kick` is now its game start (`_knob_game_kick`: recorded kickoff, else the first in-play tick, else the buy time as before; never earlier than the buy, so a combo bought in play replays from its buy as before), so the stepper's "after the last step" filter and 70/30 holdout place it right.
- `sb_resolve`: the second (universe) look skips rows the first batch already holds, so a full batch no longer wastes its second look on repeats (more universe results resolve per pass; nothing else changes).
- `_sb_results` reads `exit_shadow` in pages of 20,000 by (ts, rowid) (`_sb_rows_chunked`) instead of one read of up to 200k rows under the store lock the panel buy thread shares. Same rows, same order; a read error in any page raises (`store_rows_strict`) instead of truncating.
- Test gap: `t_knobfloor_309.py` runs `auto_sell_now` with `auto_slip` at its lowest allowed value (0.90) and shows a profit sale under cost is not made and the daily cap still stops the next sale; it also pins that `cut_accept` 0 and values below a knob's minimum are refused.

**Live numbers that could move:** none directly (no buy, sell, size, price or cut-off is changed). Indirectly, the knob stepper's judgement of the cashed combos moves with the corrected start time (which bets count as before/after a step and which fall in the newest 30%), so a knob step could land one round earlier or later; the stepper's own bounds and stricter-only rules are unchanged. `sb_resolve` may settle more Smart Buy universe rows per pass, which feeds only the stricter-only early look.

Tests: `t_learnc_309.py` (kick, paging, resolve), `t_knobfloor_309.py` (lowest knob values through a real sell pass). Both fail on the old code.

#### Hedge weighed before a below-cost cash-out (#312): hedge weighed before skipping a below-cost cash-out (#312)

Split out of #599 because it adds a NEW automatic hedge BUY trigger (a below-cost sale offer can now lead to an automatic hedge). Pete opted in on 2026-11-27 ("Yes, build it in"); Opus-reviewed OK.

- Switch `hedge_before_loss_skip` (default ON): in `auto_sell_now`, when the offer is below cost (and not a guarded stop-loss), a hedge is weighed first. Requires `auto_hedge`, all existing hedge guards, the fresh-price check, and a hedge that locks in at least the cost. Otherwise the old skip stays. A below-cost sale never happens on this path.
- Hedge records on this path are not tagged `stop_loss`/`fee_loss` (they are not stop-loss sales).
- Live number that could move: auto cash-out may place a hedge buy it previously skipped.

Tests: `tests/suite/t_rank_e312.py`, `t_combofee.py` (source assertion).

Pete opted in on 2026-11-27.

## Product notes (moved here from CLAUDE.md)

Log access for the dev Mac (#377; hard rule 9). The watcher hub answers `GET /api/logs?source=console|autosell&since=&limit=`
with a redacted tail of `watcher.log` or `combo_autosell_log.jsonl` plus a status line (versions, uptime, Pause, role, auto
cash-out on/off). Off by default; Settings › This Mac › "Let the dev Mac read logs" (only on the Mac itself, `mac_settings` action
`logaccess` → `log_access_set`) makes a `secrets.token_urlsafe(32)` code shown once and stores only its SHA-256 in `watcher.json`
(`log_access`). Gates in order: on + tailnet only (`log_client_ok`: 100.64/10, fd7a:115c:a1e0::/48, the Mac itself, Tailscale serve
with a user; LAN and Funnel refused) → 404; `LogGate` 30/min per client, 5 wrong codes per client / 30 overall per 10 min → 429;
Bearer only, `hmac.compare_digest` on the hash → 401; bad params → 400; any read or redaction error, or a live secret surviving
(`LogLeak` tripwire) → 503 with an empty body. POST → 405 with `Allow: GET` while on, 404 while off. Caps: 200 lines default, 500
max, 200 KB, last 1.5 MB of a file, 2000 chars a line. Scrubbing is for credentials only (`log_redact`, `log_fields`; control and zero-width characters
stripped first, patterns bounded against huge lines): live secret values (and their URL/JSON forms), PEM blocks (any case), auth
headers, JWTs, the `cw` cookie, credential-named `key=value`/JSON pairs, `user:pass@` and secret query values, long random strings.
Ordinary content (team names, tickers, prices, balances, emails, IPs, hostnames) is kept. It is idempotent and regex-only, and one line that
cannot be scrubbed is withheld on its own (`log_safe`) instead of failing the answer (the old 503 came from `urlsplit` raising on a
malformed URL); `log_tripwire` is the last check. Autosell records keep every field except credential-named ones and carry `picks` (leg names).
`source=db` (`log_db_answer`): `tables=1`, `table=X[&since=]` or `sql=<one SELECT>`; fresh `mode=ro` connection, `query_only`, authorizer
(SELECT/READ only, function allowlist, no `pragma_*`), 5 s deadline, 1000 rows, 1.5 MB, one query at a time (429); credential-named columns
masked, blobs not sent; a bad question is a 400 with a short JSON reason. It never takes a lock and never touches a money path; Pause, the Pi and rule 8 are unaffected. Tests: `t_logs_redact.py`,
`t_logs_failclosed.py`, `t_logs_auth.py`, `t_logs_readonly.py`, `t_logs_caps.py`, `t_logs_allowlist.py`, `t_logs_default_off.py`.


Data window hardening: credential-named columns read as NULL (authorizer), rows read one at a time with a byte budget, 64 KB value limit, sql= refused when SQLite limits are unavailable, no printf/format/replace/char/hex/quote; web-push endpoint URLs, topic and endpoint values are masked. The column mask is best-effort (shape-based).

**Release 147: #316 sell follow-up (item 3); items 4-5 and #382 wording checked.**

- **Item 3 (fixed):** `_cut_guard_ts` (the replay that learns the loss cut, used by `smart_tune` and `sim_exit`) now confirms with
  `sl_confirm_params(tickers)` (the league's live checks / span / gap) when no counts are passed, and its "too few ticks" test
  uses those checks. Before, it used the starting constants. Learned counts can only be as strict as or stricter than the start
  (their minimum is the start), so the replay now cuts the same or less often, never more. A caller that passes `cf`
  (the knob judge) is unchanged.
- **Item 4 (not done):** a tighten-only relay guard would stop Pete's own Allow from reaching the seller (it only gets settings via the relay). It needs a deliberate 'loosened now' signal from his own save; tracked in a new issue.
- **Item 5 (skipped, already fixed):** an automatic sale that is not a loss cut passes `_CASH_CTX.cost_floor` to
  `_accept_with_retries` (profit-taking sales never retry below cost, net of fee); a loss cut keeps 97% of its first offer.
  Pete's own Cash out tap still retries to 97% of the price he confirmed (his decision, left alone).
- **#382 wording (skipped, moot):** the "Never sell at a loss" choice was removed (#479); no label or explainer still offers it,
  and the retry wording (`below_cost`, auto cash-out explainer) already describes the profit/loss-cut rules.
- Unchanged: $300 bankroll, $30 cap, $20 loss limit, Pause, Pi never trades. Nothing here adds spending or sells more.
- Tests: `t_sell_followups316.py` (exact guard times under live counts of 3, 4, 5, a 300 s span, 99).

### Live page
- **Buy idea cards say which game they are for (GitHub #129, display only).** `live_suggestions` adds, per idea, `league_name`,
  `icon`, `legs_info` (per leg: matchup "Away at Home" / "A vs B" when home and away aren't known, plain pick "wins by 8 or
  more" / "Over 7.5 total goals", start time or the cached live score, `live`) and `chance`/`price_c`/`fair_c`/`edge`/`profit`
  (all from the idea's own stake, pays and pct: chance = stake·pct/pays, profit = stake·(pct−1)). `store_suggestion` saves the
  per-leg facts in `suggestions.info`; older ideas are worked out from their tickers (`idea_describe`, `idea_legs_info`,
  `_idea_matchup`, `_idea_plain`); nothing is fetched, and an unknown field is left out. A single's card body opens its game
  page (`ideaOpen`); a combo's leg rows open their games. A game you hold nothing on gets its page from the idea
  (`idea_game_leg`, only games named by a current idea). Tests: `t_ideacards.py`, `test_ideacards.py`.
- Hero card: worth now if sold (rolling number), change vs what's in, a profit/loss chart,
  riding / staked / chance one pays / most it can pay — covering combos **and** singles/spreads.
- Hero chart (`heroChart`/`wireChart`, issue #221): plots **profit and loss**, not worth. Day (16 h, `pnl` in
  `/app/api/live`) or Week (`/app/api/pulse?h=168` → `pnl`; read-only, pulse keeps 30 days) via a plain-text switcher
  (remembered, `cw_rng`). The engine's `pnl_series` (display only, cached 20 s, never raises, writes nothing) builds it:
  P/L(t) = (worth − cost of open bets) + (back − cost of bets that finished in the window: `ledger`, then `bets` for a
  combo the ledger lacks) − the open-bet sum at the window's start, so the window starts at $0, a bet bought in it counts
  from what was paid, a bet **already open at the start counts from its worth then** (the legend says so), and a bet
  leaving moves the line only by what it brought back beyond its last worth. A finished bet's cash is placed at the
  first pulse row (≤ 15 min after Kalshi's time) where its stake left the open list. `record_view` also writes
  `pulse_more(ts, xworth, xcost)` (a separate table so older 3-value inserts keep working): singles whose game is
  over but Kalshi hasn't paid (`_limbo_worth`: payout if decided, else bid, else cost), and one 0/0 row once nothing
  is open (the line then runs flat to now). Rows from before `pulse_more` make the chart say "Rough before <time>"
  (a finished single may dip until its payout lands). Partial cash-outs show only when the bet finishes. Drawn as a
  flat zero line, green above / red below (one gradient split at zero), the glowing end dot, and what was staked as a
  faint stepped band on its own scale. Press and drag to scrub: line and dot follow the finger, the readout shows
  "+$3.20 · $18 staked · 2:40 PM", each point ticks a haptic; the big "worth now if sold" number and its pill never
  change. Live refreshes wait while a finger is on it (`S.scrub`). Tests: `t_heropnl`, `test_heropnl`, `test_motion`.
- Combos table, "Single bets & spreads" section (tap opens the game page: score, chance it covers, your bets on
  that game), Settled view with profit/loss pills, outcome/sport/sort filters and a net total. Offer and chance
  numbers roll frame by frame to new values and the chance bars slide (`rollNums`, `data-num`/`data-bar`).
- **Sell a single by hand (GitHub #238; Pete's tap only, no new automatic selling).** Single bets/spreads/totals never
  had a manual Sell (only smart sell sold them). Each open card on Live › Single bets & spreads (and the game page's
  "Your bets") now has **Get new price** (`sellquote`: `single_sell_quote` reads the book with `book_depth(max_age=0)`,
  updates Worth now and shows what selling gets after the fee) and **Sell** (`watcher/spa/sell_single.js`: a sheet with
  the bid, what comes back, profit, holding's chance, warnings; two taps; `soldSheet` on success). `single_sell` (act
  `singlesell`, in `ORDER_ACTS`) uses the quote once (20 s, `_SQ`, a sell quote can never buy), works while paused (#245, below), refuses with no trading access, the unknown-outcome block or a lower bid on a fresh re-read, needs Sell anyway when the gap is over
  6¢, then one IOC reduce-only sale at the quoted bid (`sell_single_now`, `cw-ss-<quote>`); unclear = "check", blocked,
  never resent. Not logged in the sell log (that counts automatic cash-outs toward the daily cap). Totals' "On track"
  now follows the pace (`_single_how`: total so far over the share played), not the running total. Tests:
  `t_singlesell`, `test_singlesell_ui`.
- **Pete's own single-bet Sell works while paused (issue #245).**
  Pete's decision (2026-11-21, answering #245): Pause stops everything automatic and every buy, but it must not block his
  own tap that closes a position he already holds. So the manual single-bet Sell (Live's single cards and the game page:
  "Get new price" and "Sell", web app acts `sellquote` / `singlesell`, engine `single_sell_quote` / `single_sell`) no
  longer refuses while paused: the Pause refusal before the quote, the one after the quote and the re-read before the
  order are gone (`SELL_PAUSE_MSG` removed). `paused` is still passed in, only to add the sheet's calm grey line
  (`paused`/`paused_note` on the quote, `SELL_PAUSED_NOTE`: "Pause is on. This is your own sale, so it still works.",
  `.sbw.sbcalm` in `sell_single.css`, not a warning) and to note "while Pause is on (your own tap, #245)" in the log.
  Every other guard is unchanged: trading access (`can_trade()`; the Pi never trades, and both web app acts now also
  refuse first on `backup_now()`, the device's role read fresh, an unreadable settings file counting as the backup, since
  `paused_now()` used to cover that), the unknown-outcome block, one order per fresh 20 s quote, one IOC reduce-only order
  at the quoted bid, a lower bid on the fresh re-read refused, a gap over 6¢ needs Sell anyway, an unclear answer is
  "check", blocked and never resent (rule 8).
  Combo cash-out taps were checked and left alone: the web app's `go` / `ask` / `askhalf` / `keep` (`cash_action` ->
  `accept_cash`) never read Pause, so Pete's own combo cash-out already worked while paused; this change makes singles
  consistent with it, and `t_combosell_paused.py` locks the combo side in (including the unknown-outcome block, rule 8). One
  tightening: `auto_sell_now` (auto cash-out, smart sell, the singles pass) now also returns at once when Pause reads as on,
  instead of relying only on the settings flag the watcher flips; no automatic path was loosened and buys are unchanged. The
  manual **Hedge** tap (`hedgego` -> `place_hedge`) also doesn't read Pause, although a hedge is a
  buy: left as it was (out of scope here), flagged on the PR for Pete. Still stopped by Pause (tested): auto cash-out,
  smart sell (combos and singles), the learned loss cut and auto-hedge (`pause()` turns `auto_sell` off and
  `auto_sell_now` does nothing without it), killer deals and standing orders, the panel's buys, the combo quote/idea/Buy,
  Buy straight (`single_buy_quote` / `single_buy`), Live idea single buys (`idea_single_buy`), `accept_offer`, pot moves.
  Tests: `t_singlesell.py` (section 3 now asserts the sale works under Pause, including Pause turning on mid-sale and an
  unreadable Pause, with every other guard still holding; 3b asserts the buys and automatic sales still refuse under
  Pause; section 7 the Pi check in both acts), `test_singlesell_ui.py` (the calm note, a green Sell, one send while
  paused), `t_safety.py` unchanged.
- Game and combo detail pages **push** in Kalshi-style (`pushOpen`/`pushFill`): the page slides in from the right in
  270 ms (ease-out) while the page behind slides a third left and dims; flat skeleton blocks show until the content
  swaps in (never before the slide ends), then the content fades/staggers in. A sticky Back bar, or swipe right,
  goes back. Confirmations stay as bottom sheets (`modal()`); switching modes never animates a half-moved sheet.
- Loading shows a hero-shaped skeleton; an empty Live says "Nothing riding right now" with a button to today's bets.
- Pull to refresh, score-change row flashes, celebrations when a bet wins.
- **Score/swing alert wording (issue #324, text only):** `record_view`'s score, lead-change and swing events name the
  pick through `alert_pick(lg)` (kind, me, opp): the team from the score's own side (`sc.abbr`), else the ticker's team
  code, else the words before "wins by"/"to win" (never the last word of a bet description; the old `short_name` is
  gone); a spread adds its line ("Jets score against your Chargers (-2.5)"), a total says "Score! 13 total so far, your
  Over 47.5" (good for an Over, bad for an Under; no lead-change alert), swings say "to cover"/"to hit"/"to win".
  Ticks, plays and every buy/sell/pick_state path are untouched. Test: `t_alertwords`.
- **When a game starts (issue #223).** `game_start(event, ticker, exp)` → (time, source), in order of trust: the
  sportsbooks' kickoff (`KICKOFF`, a spread/total uses its game's), the score feed's scheduled start for that exact game
  (`feed_game`: ESPN / the AHL feed, cached scores only, memoised per score refresh in `FEED_MEMO`; ESPN's
  `timeValid: false` "TBD" dates ignored), then the old estimate (Kalshi's `expected_expiration_time` minus the sport's
  hours). Kalshi's expected settle time is a placeholder for many college football games (23:00 UTC for most of a
  Saturday's slate, noon and night kickoffs alike), so the estimate alone put Kentucky at Missouri five hours early.
  `start_dt`, `leg_start` and `started` all use it; `started` is also True whenever the feed shows the game in play or
  over. `EVENT_TICK` (filled in `week_games`/`fetch_results`) finds a game's market from its event code. Pre-game panel
  buys still need the sportsbooks' kickoff (`_kick_ts`) and live-priced ones a fresh in-play score (`live_side_fair`),
  so a wrong estimate never bought anything. Test: `t_gamestart` (fixture `game_start_223.json`, real shapes).
- **Honest status for sports with no live score source** (tennis, UFC, EuroLeague, AHL): the engine's `run_status`
  says "Started 42 min ago · no live score" while inside a sport-typical length (`DONE_HOURS`), then "Probably
  finished · started 5h ago, waiting on Kalshi" (legs stop looking like they are winning/losing; the Games tab files
  them under "Probably finished"). Display only: `pick_state` and all money logic are unchanged, the pick stays open
  until Kalshi settles it. Tennis, EuroLeague and UFC now usually have Kalshi's live data instead (above), so these
  words are the fallback when it has nothing. With a score source, `run_status` also says "Not started yet · was due
  20 min ago" (phase `waiting`: a match running late is never shown as live; the combo row says "Not started yet")
  and "Match/Fight/Game over · <score> · waiting on Kalshi to settle" (phase `over`; the Games tab files these under
  "Finished", not "Playing now").
- **Fast live numbers (display only, GitHub #21).** The web app keeps a league's scores for 8 s while any game is
  live (30 s when none; `A.SCORES_MAX_AGE` in `webapp_main`, the old default was 45 s) and rebuilds the Live snapshot
  when it is older than 8 s (30 s idle) and serves the **fresh** one, not the one-refresh-behind copy; if a build
  fails or is stuck behind another job it serves the last good copy and retries in ~5 s. The warmer keeps it ready
  (~6 s while a page has asked in the last 90 s). The hub's read cache (`HubCache`) keeps ESPN scores 6 s, prices
  12 s, series 120 s, warms only what was asked for recently (quick) and drops entries nobody has asked for in 30
  min; a host answering 429/5xx or timing out is backed off per host (Retry-After honoured, doubling to 60 s) while
  the last good copy is served. **None of this touches trading:** the watcher's `E`/`H` loops, smart sell, auto
  cash-out, the panel and every buy/sell decision read their own data on their own timing.
  `/app/api/live`, `/game` and `/games` carry `fresh` (`now`, `built`, `scores` = age of the live leagues' scores
  (or, with none live, the newest score cache), `live` = a game is under way, `fast`); the page shows a small freshness stamp (Live hero, Games tab, game sheet) that counts on its own.
  **It names what it measures (issue #80):** while the server says a game is under way (`fresh.live`, not merely a scores cache) it reads "Prices Ns ago · scores Ns ago" — the
  snapshot/build age (how old the dollar numbers on screen actually are) and the live scores' age, kept separate so a
  stale snapshot and stale scores are never conflated into one misleading "Updated N ago". With no game live it falls
  back to the single "Updated N ago" (build age). It goes red after a minute **on the snapshot/prices age** (the
  number's own age), not on the scores age (`frBuilt`/`frScores`/`frTxt`, `frTick` toggles `.old`). (The "worth now if
  sold" dollar number is a model estimate that in the web app only moves when a leg resolves, not on every price tick —
  driving it off live leg prices was investigated under #80 and is a separate, larger change, not done here.)
  The open **game sheet redraws itself**: on every Mac tick, and on a 2 s timer when the
  link is down; it repaints only when something changed and keeps its scroll place. Between updates the clock counts
  down by itself, only for NBA/college basketball/NHL/AHL, and only once two polls showed it running (a clock that
  hasn't moved for 25 s is treated as stopped); football and soccer show the last value. Tests: `t_hubcache.py`,
  `test_livefresh.py`.
- **Live and Results catch up right after a sale (issue #242, display and caches only).** A sale is made by the Mac
  watcher, but the pages are drawn by the web app with its own caches (account 60 s/30 s, open singles 30 s, the Live
  snapshot, `profit_board` 2 min, the hero's profit line `PNL` 20 s), so a sold bet could stay on Live for over a minute
  and Results never refreshed by itself. Now the engine's `money_mark()` writes a small stamp, `combo_money.json` next
  to the engine (git-ignored by `combo_*.json`; only its time matters, `money_seen()`), for every sale-type sell-log line
  (`log_decision`: sold, hedged, check, failed, hedge check/failed) and, after every direct account read, when anything a
  screen shows changed (`money_note`: a combo's status/cost/back/pays, any position, the balance; a process's first read
  only remembers). It never raises and never waits (one small file write), so the trading loop is never held up. The
  hub's `account` op reads Kalshi fresh (`max_age=0`) when the stamp is newer than its cached copy; the web app's
  `money_check()` (one file stat) drops its account, singles, scoreboard and profit-line caches when the stamp moves;
  `api_live` rebuilds when the stamp is newer than the moment the snapshot on hand began (`LIVE["from"]`), the warmer
  does it ahead of an open page, and `api_results` checks it first. Each Mac tick carries the stamp (`{"kind": "tick",
  "money": ...}`); `moneyTick` re-reads Live/Games and Results when it moves (a finger on a chart or an open sheet waits
  for the next tick); a Sold moment for a Mac sale re-reads Live 3 s later (`soldReload`). Nothing here buys, sells or
  decides; `analytics()` (10 min) is unchanged. Tests: `t_moneyflag.py`, `test_moneyrefresh.py`.
  **No stamp from incomplete reads, and a floor on forced fresh reads (issue #271; display only, nothing that buys, sells
  or sizes reads the stamp).** `money_note(bets, positions, balance, incomplete=0)`: `_fetch_account` counts combos left
  out because their legs couldn't be read (`unread`). An incomplete read no longer compares or updates the combo
  fingerprint (a combo dropping out then coming back used to stamp twice), but it still compares positions + balance
  (`MONEY_FP["pb"]`), so a real sale or balance change still stamps. The skip is logged once per change ("money stamp
  skipped: N combo(s) couldn't be read"). `log_decision`: a plain `failed` / `hedge failed` cash-out on the same bet stamps
  at most once per `MONEY_FAIL_GAP` (60 s), so a loop logging a failure each pass stops forcing a fresh account read each
  pass; `sold`, `hedged`, `check` and `hedge check` (money may have moved) always stamp, and retry logic is untouched. The
  hub `account` op's forced fresh read (`max_age=0`) now needs the cached copy to be older than `HUB_FRESH_FLOOR` (3 s);
  when held back, the reply carries `held_back: true` and the hub logs why. The web app uses that copy but does not keep it
  as fresh (`ACCT_CACHE["at"]=0`), so the very next call asks again and gets the fresh read: a displayed balance is never
  cached stale because of the floor. The watcher's own `fetch_account(max_age=0)` calls (pre-trade checks) are unchanged.
  Test: `t_moneyflag.py`.
- **Live football game page (GitHub #72, display only).** On a live NFL/college-football game sheet the engine's
  `game_detail` (one ESPN summary fetch, cached 6 s; `_parse_game_detail`, `_situation_info`) feeds `api_game`'s `detail`
  block: the field strip (`fieldStrip`: ball, first-down line, red zone, possession arrow; everything inside `.grass` is
  positioned in % of the grass box = yards from the left goal line), the situation line, the last play and the scoreboard's
  timeout dots and possession ball. Slice 2 adds `detail.pbp` (`_parse_pbp`/`_pbp_play`: ESPN `drives.previous[]` + `current`,
  at most `PBP_MAX_PLAYS` newest plays, short keys) and a generic **game-page tab framework** in the SPA (`GAME_TABS`: a per-sport
  list of `{k, l, has(r), html(r, ov)}`; football = Overview + Play-by-play; a sport with no spec, or a tab whose data is missing,
  shows no tab row and the page is as before; the chosen tab, stepped play and collapsed sections live in `S.gtab`/`S.pbpStep`/
  `S.pbpOpen` and survive the 2 s redraws; a redraw puts the tab row back where the finger left it and only scrolls to the chosen tab when the tab changes, and no redraw happens while a finger is on the row or for 0.5 s after it glides, `gtabHeld`, #218). The Play-by-play tab has a latest-play card with prev/next stepping (the strip shows
  the ball as it stood after that play, from the play's `yardsToEndzone` and the team whose end zone it is), Back to live,
  collapsible quarters and drives, and tinted scoring/turnover plays, newest first. Stepping (and a new live play) plays a small
  illustration (pass arc, run trail, sack, kick, flag, touchdown, turnover) driven only by play type and yardage: **illustrations
  only, there is no player tracking** (the tab says so); `prefers-reduced-motion` turns the motion off, the text and ball spot still
  update. **Isolation:** none of this is read by any buy/sell/panel path or takes the tap lock; a bad or missing feed hides the
  tab and is logged once per game (`klive_log_once("gamedetail", ...)`). Tests: `t_gamedetail`, `test_fieldstrip`,
  `test_gamedetail_api`, `test_pbptabs` (fixture `espn_game_detail.json`). Slice 3 adds five football tabs (Box score, Team
  stats, Injury report, Last 5 games, Season leaders). Box score (`detail.box`, `_parse_box`: passing/rushing/receiving, then
  defence/kicking, per side with a team switch), team stats (`detail.tstats`, `_parse_team_stats`/`_ts_num`: 13 head-to-head rows,
  share bars; made-att rows compare success rates, possession compares seconds) and injuries (`detail.inj`, `_parse_injuries`,
  worst first) come off the same summary. Last 5 games and season leaders (`detail.last5`/`detail.leaders`) come from each
  team's ESPN schedule (regular season, plus the postseason in the playoffs; last season in the preseason) and ESPN's
  core-feed season leaders (`game_extras`: a background thread, `GX` cache 30/60 min, a player's name 24 h in `ATH`, any
  failure backs off 30 s doubling to 30 min, Retry-After honoured; these GETs carry an Accept header so they go straight to
  ESPN, never through the hub's warm cache; **nothing waits for them**: the first open returns at once with `detail.gxp`
  (still fetching) and the page shows skeletons on Last 5 / Season leaders, re-polls in ~2.5 s and fills them in quietly;
  `gxp` ends after `GX_PENDING_MAX` 45 s so a fetch that never lands cannot leave a skeleton forever; a caller may still pass
  `budget` to wait). **Warm-up (`game_prefetch`, route `/app/api/game_warm`):** the Games tab asks the Mac to warm a LIVE
  football game when its card is shown or hovered/pressed (`warmGame`: once a minute per game, 2 at a time, 6 per 5 minutes in
  the page; the Mac again dedupes 30 s, backs off a failed game 60 s doubling to 10 min, 2 at once, 8 a minute); it only runs
  `game_detail`, nothing that prices, buys or sells. Last-5 dates
  are UTC kickoffs shown in the phone's own time zone. Same isolation rule. **Injuries:** a side shows a real report (or "No
  injuries reported") only when ESPN sent that team's own list; a side it sent nothing for says "Injury report isn't available
  right now" (the tab shows when ESPN sent injuries, or the box score / team stats loaded without them). **Team stats:** rows where fewer is better (turnovers, sacked,
  penalties; `TS_LOWER`) carry `lo`/`ld` from `_ts_leader`: the side with the lower number leads, its number is emphasised, its
  bar is the longer one, a tie is neutral (even bar). An absent block hides its tab, an empty one says so
  ("Recent results aren't available right now", "Not available"). Bars and numbers slide/roll when the game changes them.
  The `GAME_DETAIL` sweep walks a copy (another web thread may insert). Tests: `t_gametabs`, `test_gametabs` (fixture
  `espn_game_tabs.json`: trimmed real ESPN responses). Other sports' tabs are still to come (#72).
- **Buy ideas: ration, dismiss, fold, detail (GitHub #141, display and filtering only; buying still goes through
  `priceIdea`/`buyIdea`/`buySingle` and the guarded Mac paths).** `live_ideas()` (engine) ranks the ideas by expected
  profit in dollars at the suggested stake (`ep` = stake x (share of fair - 1), fields the idea already holds; ideas
  under the green Buy's bar, `green_bar`, or a single with no edge left sort last and say "below your bar"), gives each a
  stable `idea_id`/`key` (the sorted leg tickers, same on every re-offer), and marks a price older than 2 minutes
  `stale` ("refreshing"; the card stays, Get today's price is the refresh). Dismissed ideas (X, swipe left, Not now,
  Clear all) live in `combo_idea_dismiss.json` (today only; back when the edge improves 3+ points or the price drops
  2+ cents; Undo toast), bought ones never come back (kept 3 days); `idea_dismiss`/`idea_undo`/`idea_depth` are
  acts on the web app that take no app lock and move no money. Settings > Money > "Buy ideas shown" (`ideas_shown`,
  default 3, 1-10, shared) sets how many show; the rest fold under "N more ideas". A pre-game idea whose game has
  started is dropped. Live's three sections (Buy ideas, Your combos, Single bets & spreads) fold with a chevron
  button (`cw_fold_*` per phone, count badge stays). Tapping a card body pushes a detail page (`openIdea`: price vs
  fair, edge, chance, stake and expected profit, why it was picked, price line, bid/ask depth for a single, game link).
  The X and fold buttons are compact controls (they get the haptic overlay switch); the whole card does not. The code
  is `watcher/spa/ideas.js`. Tests: `t_ideas_ration.py`, `test_ideas2.py`.
  **The Mac marks a Buy idea bought itself (#270).** Before, only the phone's follow-up `idea_dismiss why=bought` marked
  an idea bought, so a lost reply (or a dismiss that never landed) left it live and a second Get price + Buy could buy it
  twice. Now `idea_mark_bought(legs)` writes `st["bought"][idea_key(legs)]` in `combo_idea_dismiss.json`. It is called
  inside `idea_single_buy` on an ok buy and on an unclear ("check") answer, only when an idea key came with the tap, and in
  the web app's combo `buy` handler on an ok buy or a "check", after `accept_offer`, for that combo's tickers. A definite
  refusal (Pause, cap, block, nobody selling) marks nothing, so the idea stays live. The mark never raises and never
  changes the order's answer; hiding an idea only ever takes it off the list. Nothing here sends, retries or sizes an order
  (rule 8: an unclear outcome stays "check" and is never resent). Phone (`ideas.js`): a lost reply (`r.lost`, "may have
  gone through, check Live") now hides the idea like a check, and `ideaButtons` draws the disabled Pass + "Buying..." row
  whenever a buy is on its way, not only while the 20-second quote is fresh. Tests: `t_singlebuy.py` (marks on ok and
  check, not on a refusal, unwritable file harmless, combo handler order), `test_ideas2.py` (Buying row with no fresh quote).
  **Pass after Get price dismisses the idea (#211):** on a card (and its detail page), Pass closes the idea like the X:
  `ideaPass` drops the quote and its countdown (`S.ideaTid`), then goes through the same dismiss path (`ideaX` /
  `ideaNotNowSheet`: slides out, remembered in `combo_idea_dismiss.json`, Undo toast). Pass is disabled while a buy is
  on its way (`S.ibuy[id]`, set around `buyIdea` / `buySingle`). Display only. Test: `test_ideas2.py`.
  **The Buy button is never green and dead (#252, display only; the Mac's buy paths and guards unchanged).** `ideaVerdict(x, q)`
  reads the fresh price: a single with no edge left after the fee says so in full ("No longer a good bet. Kalshi wants 60¢
  and the fair chance is now 40% (it was 54% when this idea was found), so there's no edge left after the fee."), shows no
  Buy and offers **Get a new price**; a single whose fair chance fell 5+ points since it was found or is under the bar, and
  a combo under the green bar (`clears` false), get a yellow **Buy anyway** with the reason; otherwise the green Buy. The Buy
  is `disabled` only while that buy is on its way ("Buying…"). `ideaBuyGo` (behind `buyIdea`/`buySingle`) ends every tap with
  a plain answer in `S.ideaAns[id]`, drawn on the card and the detail page (`.ians`): bought, Kalshi's or the guard's own
  refusal words, "check", "That price ran out before your tap, so nothing was sent", or "Couldn't reach your Mac, so this
  may or may not have gone through"; a second tap while one is on its way sends nothing. On the detail page a refusal shows
  on the page; a buy or "check" closes it with a toast; toasts now sit above sheets and pages (`z-index:70`). Once a fresh
  price is on screen the numbers from when the idea was found are dimmed under "When this idea was found · 3m old"
  (`ideaOld`); the fresh single block reads Price now, Fair chance, Edge after fee, "Buy now: 4 contracts · $2.47", "Pays if
  it wins: $4"; "Contracts at the ask: 94k" (`ideaCount`). Untouched: Pause, caps (fail closed), rule 8, one order per
  idea/market per 2 min, the fresh book re-read, the Mac's `IDEA_Q` size/price check. Open doubt for Pete: a single idea's
  fresh quote takes its fair chance from the Build board's side for that game (`api_act` "idea"). Test:
  `test_idea_detail_buy.py`.
  **Pass clears the idea and keeps it cleared (#256, hides only).** Pass (the card's X / Not now, and the detail page's
  Pass) removes the idea at once, shows Undo and stays gone. With the Mac unreachable the idea stays hidden
  (`S.idHide[key]` until the Mac confirms, then the usual 9 s mask) and the dismiss is retried in the background
  (`ideaSave`, `IDEA_SAVE_WAIT`: now, 2.5 s, 7 s, 15 s, 30 s, 1 min, 1 min, 2 min); after four failures "Hidden on this
  phone. Your Mac hasn't got that yet, still trying."; if all fail it says the idea may come back after a refresh. Undo
  waits for a save on its way, so Undo is always the last word; a second tap sends nothing. The detail page's Pass no
  longer clears the quote first (the card slides out as it is). The phone sends the fresh price and edge it showed
  (`seen`) and the Mac measures the way back from the better of that and the listed price (`idea_dismiss(..., seen=)`,
  `_idea_seen`; only ids it dismisses, at most 40, numbers checked), which only ever raises the bar to come back; a clearly
  better price (3 points of edge or 2 cents under what he saw) still brings it back. The Undo bar is as wide as its words.
  Test: `test_pass_detail.py`.
- **Buy idea fresh price: a game under way is priced only on a live fair chance (issue #255).**
  Pete's ruling (2026-11-21, option 2). A single-game Buy idea's fresh price ("Get today's price", web app act `idea`)
  used to take its fair chance from the Build board's side for that game. For a game under way that number can be the
  pre-game price (the board was built before the start, or `screen_live` left the game out) or Kalshi's own mid from when
  Build was built, never a real live fair. Now the quote goes through the engine's `idea_single_fair(tk, side, pfair,
  book, kick, row_live)`:
  - **Before the game: unchanged.** The board side's fair (else the idea's own `pfair`, the model chance for a
    spread/total), the same number, edge, sizing and green-Buy rule (`edge >= SINGLE_MIN_EDGE * 0.6`) as before. The
    answer now also names the source (`fair_src`: "sportsbooks", "line model", "Kalshi's price", "when found").
    Note: this path still does not apply Buy straight's 12-minute `SINGLE_FAIR_AGE` rule, `calib_fair` or `_size` (it
    never did); filed as #286 rather than changed here.
  - **Under way** (`started()` on the board side, the idea's start time passed, or the idea saved as live): the fair
    chance comes only from `live_side_fair`, exactly as Buy straight prices it: a live sportsbook line read in the last
    `LIVE_LINE_AGE` (180 s), else the live model on a fresh score (`LIVE_SCORE_AGE`). Spreads/totals under way have none.
    A finished game = "That game is over" (gone, no quote). Buy straight's cautions come along (`warn`): under way (with
    the source), nearly decided (`LIVE_DECIDED`), Kalshi's mid far from the live chance (`LIVE_DISAGREE`), thin (gap over
    `LIVE_SPREAD` or nobody bidding). Under way, thin, nearly decided or far-from-Kalshi is never green (yellow Buy anyway;
    the panel leaves such games out). Build's live side (`screen_live`) holds Kalshi's own mid with the odds' `line_live`/
    `line_at` still on it, so a side marked `live` is never taken as a live sportsbook line (`line_live` off: the live
    model instead).
  - **No live fair:** the quote still gives Kalshi's price, contracts and payout, with `fair`/`edge`/`pct`/`ev` null,
    `fair_src: "none"` and `nofair` (why). The card and the detail page show "—" for the fair chance and the edge with "no
    fair price" under it, "No fair price to check this against: <why>. You'd be going on Kalshi's price alone." and a
    yellow **Buy anyway** (never green, no "no longer a good bet"/"under your bar" math). Suggested stake = Buy straight's
    $2 (`max(OWN_MIN, 2.0)`), labelled "smallest bet" / "Smallest $2", never "recommended" (`stakeCtl`'s `small`).
  - **Combos with a game under way:** found today: they price at Kalshi's RFQ against the board's leg chances
    (`add_own_combo`), and a leg under way there holds either the pre-game price (Build built before the start, or its live
    checks left the game out) or Kalshi's own mid from when Build was built (circular, minutes old). Same hole, so any leg
    under way (`idea_combo_live_gap`) = no fair price: the quote is asked at $2 (when Pete set no amount, never sized on
    that edge) and comes back `clears: false`, `pct`/`ev` null, `fair_src: "none"`, `rec` $2 and `nofair` ("the X game has
    started, and a combo with a game under way has no live fair price"): yellow Buy anyway.
  - Card and detail page: "Kalshi's price now · game under way" when live, a small source line under Fair chance /
    Share of fair (`ideaSrc`: "live line" / "live model" / "none" / the pre-game source) and the cautions (`ideaWarn`,
    Buy straight's `.sbw` style); a thin market under way says so (not "under your bar"); the "chance has dropped" line is
    skipped for a live chance (it moves all game); "Why it was picked" starts "Before the game:" for a game under way;
    "Could you sell it?" says "selling now" during a game. `watcher/spa/ideas.js`, `ideas.css` (`.ifsrc`), `stake.js`.
  - **Buy straight** (`single_buy_quote`) gets the same two tightenings: a `live` side is never a live line, and a
    nearly decided or far-from-Kalshi game under way is never green.
  Unchanged: every buy guard (Pause, the market's own league cap failing closed, the unknown-outcome block, one order per
  idea and per market per `IDEA_TAP_SECS`, the Mac's own quoted size and price only (`IDEA_Q`), IOC at the ask, rule 8:
  "check" never resent). This changes only which fair chance a quote shows and when it is green. `api_act` `idea` also logs
  the reason (`fi["nofair"]`) whenever a game under way falls back to no fair price (log only). Tests: `t_idea_inplay.py`
  (live line, stale live line rejected, live model = Buy straight's number, neither, stale score, spread under way,
  finished game, cautions, pregame unchanged, hiccups, combo legs, Kalshi's mid never a live line, Buy straight's
  "nearly decided" never green, the watcher wiring), `test_idea_inplay_ui.py` (card
  and detail states, buttons, no green without a live fair, the combo case).
- **"Time to cash out" only when smart sell would sell (GitHub #210, alerts and navigation only).** The Live toast
  "Combo N: time to cash out" used to fire on every hold→sell flip of the older Let it ride plan (`plan_cashout`), which
  takes the watcher's *estimated* offer as a fresh one (`fresh_offer` accepts `rfq="estimate"`) and, for a long shot
  with a big payout, prefers a sure few dollars to a ~1% shot (log utility on the bankroll); the Monte Carlo chance's
  noise (8,000 runs) pushes the estimate over its line now and then, so the verdict flickered and the toast repeated.
  Now `cash_nudge(t, h)` decides every cash-out nudge: smart sell's rule (`take_profit_reason`/`exit_policy`) says
  sell, a **real** fresh Kalshi offer (never an estimate), at or above cost and ≥ 97% of the rule's line, and a game
  still to play is under way. `live_view` sets `v["nudge"]`; `nudge_event` (in `record_view`) raises the toast once
  when it turns on (≤ 1 per `NUDGE_GAP` 10 min), worded "smart sell is cashing out at $X" with Auto cash-out on;
  the phone's `cash_alerts` push needs it too. On the page, a combo smart sell looks after (not "I'll sell it") shows
  SELL, the moment bar, the Do now cash-out/"check Kalshi's price" cards and the plan's sentence only with `nudge`
  (`planOn`/`verdictShown`/`whyShown`); "I'll sell it" combos keep the plan's advice. Nothing that sells reads it:
  `auto_sell_now`, smart sell, hedges are unchanged (they already refused a sale below cost and re-quote an estimate).
  **Tapping opens the combo:** the toast is a button (`toast(m, ms, tone, onTap)`, `.toast.tap`) → `openCombo`; an
  urgent push about exactly one combo carries `/#c=<ticker>` (watcher `combo_link`: the text names one "Combo N" on
  this refresh's list; ticker `[A-Za-z0-9._-]` only), and `comboFromHash` (boot.js) opens Live, waits for its data and
  pushes the combo only when it is on Live (unknown, old or malformed = just Live). Tests: `t_cashnudge`,
  `t_push_target`, `test_cashnudge_ui`.
- The Winning now / Losing now / Tied / Won / Lost legend sits right above the combos table and lists only the
  states currently on screen. **A known score decides a live leg's colour (GitHub #320, display only):** `legCls` (chips,
  leg rings, legend, Games card, game page board) says ahead = green, behind = red, level = Tied (a 0-0 kickoff is never
  red because the chance is under 50%); only a leg with no numeric score (a fight, a feed with no points) falls back to the
  chance (≥ 60% green, ≤ 40% red). `pick_state` and every money path never read it. Test: `test_tiedleg.py`.
- Toasts always fade: each has a deadline swept every second (and on touch/scroll/focus), is hidden after the fade and
  dismisses on tap. A Buy idea whose game Kalshi no longer lists shows a calm "not available" card and drops off.
- **Every bet says what it is on, which game and which league (#381/#389).** Spreads and totals showed only Kalshi's bare label
  ("Over 144.5 points"). `bet_describe` / `label_bets` / `label_game_page` (engine) and `betlabel.js` (app) now give every
  single bet and combo leg a plain line: "Over 144.5 total points", "Duke -6.5 (wins by 7+)", "UNC +6.5 (loses by 6 or fewer,
  or wins)", "Duke to win", plus "LEAGUE · Duke vs UNC"; the game page header reads "Game: Duke vs UNC" with "Your bet: ..."
  under it; a game whose teams can't be found shows the ticker's best guess and "game not found". Display only. Tests:
  `t_betlabels.py`, `test_betlabels_ui.py` (390px, dark and light).
- **Tapping a trade alert opens that combo or bet (#391).** `trade_link(E, msg)` = `combo_link` (`/#c=<ticker>`) or the new
  `single_link` (`/#b=<ticker>`, the bet whose label the text names; two different bets = no link), used by `Notifier.add`,
  `E.notify`, the panel and killer-deal pushes and passed to `push`, which adds the ntfy `Click` header (and the Web Push url)
  only when an address is configured (`hub_base(conf)`, never hard-coded). The link holds only the market ticker; opening it
  signs nobody in. `betFromHash` (`boot.js`, beside `comboFromHash`) opens the same bet page as tapping its row; a bet that is
  gone or malformed leaves you on Live. `Notifier.URGENT` gains the robot emoji so the automatic single-sale line goes out at
  once instead of in the 30-minute digest. Tests: `t_tradelink.py`, `test_betlink_ui.py`.
- **Closed bets have a detail page (#392/#393).** The read-only `/app/api/closed?t=<ticker>` (`api_closed`) validates the
  ticker with the combo-link pattern and reads only what the app stores (the account's won/lost/cashed bets, `sell_log`, the
  combo's `combo_autosell_log.jsonl` rows, price history; no account-level data; unknown ids answer `found: false`). The app
  (`openClosed` / `closedFill` in `combo.js`) shows a summary card (league, matchup, bet label, chance, Cost, Paid out or Sold
  for, Profit in dollars and percent, when it closed, a WON / LOST / SOLD EARLY / EXPIRED stamp), why it closed, the chart, the
  picks and what the auto-sell did including retries and back-out notes. Opens from notification links, Results history rows
  and skipped / failed / cancelled / swapped / left-out panel rows (`panelClosed`); an unknown id shows "We can't find that
  bet". Test: `test_closed_ui.py`.
- **Overlap guard: games you already have enough on are held back (#359).** Every pick list holds back a game with **2 or more
  open bets** (`overlap_n`) **or 8% or more of the panel's sizing base at risk** (`overlap_pct`): greyed, sorted last, "You
  already have N open bets on this game ($X at risk)." with an **Add anyway** button that works only on Pete's own tap.
  **Engine** (block before `panel_add`): `overlap_key` maps a game-winner, spread or total market (or event) and any combo leg
  to one game key; `game_exposure()` counts open bets per game from what's already read (account combos, `SINGLES`, today's
  panel items not yet on the account; a combo counts its full cost once on each game it touches; a `check` bet counts, settled/
  failed/skipped never); `overlap_games(allow, base, exposure)` applies the thresholds (base = `_overlap_base`; no balance
  read = count rule only); `overlap_allow` cleans the page's allow list (at most `OVERLAP_ALLOW_MAX` 20); `overlap_note(legs)`
  is the quote line. On display lists any failure = no guard. **Settings › Money:** "Hold back games I already have bets on"
  (`overlap_guard`, on), "Held back from" (1-5 bets, default 2), "Or once this much is riding on it" (2-25%, default 8); all in
  `SHARED_KEYS` and the watcher's `SET_KEYS`. **Where it shows:** Build board, Surprise me, Best bets (inputs on held games
  aren't fed to `best_bets_feed`; a "Left out" card lists them), single games, long shots, Buy ideas and the panel's extras
  (not counted in "Add N"). `/app/api/build`, `/live` and `/panel` take `?allow=`; `panel_add` for `view=extra` drops extras on
  a held game unless the request's `allow` names it (`overlap_extra_ids`) and **fails closed** (refuses if open bets can't be
  read); "Another" and Flip send the allow list too. Quotes carry `overlap` / a `warn` `{"k":"overlap"}` line (display only:
  price, `clears` and Buy unchanged). Rule 7 holds (nothing removed from `CTX`; only a per-request `over` flag); the allow list
  lives only in the page (`S.ovAllow`), never saved. Tests: `t_overlap.py`, `test_overlap_ui.py` (390x844).
  - **Killer deals skip them too (#365/#386).** Both automatic killer paths (killer combo in `shadow_pass`, killer single in
    `single_pass`) skip, never buy, a deal touching a game already at the line, with the same switch and numbers. One check in
    `killer_act`'s `on` branch after the day caps and spending cap and before the `buying` record (`killer_overlap(legs)`
    returns None or the reason; logged "killer deal skipped: ... you already have 2 open bets ($7 at risk) on this game").
    `killer_exposure` counts Kalshi's combos (`cap_bets`, fresh or last good read within `CAP_READ_AGE`), every single/spread/
    total position, today's panel bets, standing orders (`maker`, mode on, `posted`) and killer deals bought, `check` or still
    `buying` in the last day with no outcome yet, each bet once. **Fails closed:** if anything can't be read the deal is skipped
    ("couldn't check your open bets on this game"; retried after 2 minutes, `KILLER_UNREAD_RETRY`); a deal skipped for the
    line isn't looked at again for 6 hours. Switch off = exactly as before. Positions are read through the Mac hub when one
    answers. Known limit: one position per market, so a second killer buy on the same market counts once. Not touched: the
    hedge, standing orders, the panel's auto-buy (#374), watch mode. The killer deals list in Settings shows a skipped deal's
    reason. Test: `t_killer_overlap.py` (`t_safety` section 5 and `t_orders_v2` stub the guard).
  - **Read guards and one alert (#401, #399, #374 part; guards and logging only, nothing is bought that was not before).**
    `killer_act`'s retry exemption matches the reason by prefix (`substr(why, 1, len) = KILLER_OVERLAP_UNREAD`), so the
    "(the setting couldn't be read)" variant is looked at again after `KILLER_UNREAD_RETRY` (2 min) like the other unreadable
    skip, not held 6 hours; the retry re-runs the full overlap check, which still fails closed. `_positions_strict` keeps one
    shared cooldown (`POS_COOL`, `POS_COOL_SECS` = 60) after a 429 (also recognised through the Mac hub's words); while it runs
    the read raises, so every killer candidate skips as unreadable (no buy) instead of hitting Kalshi again (the read itself
    moved to `_positions_read`; closes the "shared cooldown" ask of #399 and the read-load point (3) of #374).
    `killer_unread_watch`: three different killer deals in a row skipped as unreadable send one alert a day
    (`KILLER_UNREAD_RUN`, `KILLER_UNREAD_TOLD`), alert only. Left for #374: scoring the skipped deals in dollars (2), the
    combo dedupe check (4), the stake-in-risk note (5). Tests: `t_killer_overlap.py` (setting retry, cooldown, alert).
- **Surprise me: All | ★ Only, and no star on live combos (#362/#363).** Build › Surprise me has an **All | ★ Only N** switch
  (`surToggle`/`surList`/`setSur` in `build.js`, remembered in `cw_sur`) showing just the "★ Value pick" combos
  (`kind == 'value'`); display only. A combo with a pick under way never carries the star or the "Likely about X% of fair" guess
  (learned from pre-game prices): `value_label(legs)` (used by `value_combos`) labels it `mix` / "Live pick", and `combo_star(c)`
  (used by `combo_view`) re-checks at view time; a live combo also gets no `pred`, `est` or auto-size. Uses
  `idea_combo_live_gap` (a leg it can't judge counts as live; fail closed). Tests: `t_surprise_star.py`, `test_surprise_star.py`.
- **Change vs paid on Live rows, hero and combo detail (#100; display only).** Combo rows (next to the offer, `offNow`),
  single/spread/total rows (Worth now) and the combo detail's Offer carry the change against what was paid: "−7%" over
  "−$0.22" (`chgHtml` in `live.js`; formats `chg`/`chgd`/`absm` in `fmtNum`; dollars always with cents; rounding symmetric on
  magnitude, `rndm`; a zero prints no sign). Both parts are rolling `data-num` numbers, tabular, always two lines so a sign
  flip never moves the row. An estimate (no real Kalshi offer) is prefixed with "≈". The colour follows what is SHOWN in the
  chosen mode (`data-b` both / `data-p` % / `data-u` $: paid $10, offer $9.97 in % mode is a grey "0%"). The hero pill rolls
  its percent and signed dollar change the same way (`heroChg`). A "Change vs paid" switch (`% + $` / `%` / `$`, 44pt hit
  targets, `aria-pressed`, `:focus-visible`) shows above every table with a change line; it only sets `<html data-chg>`
  (`setChg`, remembered as `cw_chg`), so CSS shows the parts and nothing redraws. Same number the row already shows; no
  engine, sell or valuation change. CSS lives in `ideas.css`. Test: `test_pctchange.py`.
- **A newer version reaches an open page (#150, display only).** The web app fills the running version into the page
  (`PAGE_VER`, `__CWVER__` in `SPA`, from `A.VERSION`; the page is `no-store`). Every live/games/game answer carries it
  (`fresh.ver`), and any view also asks the small read-only `GET /app/api/ver` (same sign-in, no app lock, no money) on the
  Mac's tick, every 12 s and when the app comes back (`verPoll`), so a phone parked on Build/Results/Settings notices too.
  `watcher/spa/update.js` (`verSeen`) compares it with `PAGE_VER`. Different + idle = reload by itself with a quiet fade,
  then an "Updated to <version>" toast; busy = a "New version ready: tap to refresh" pill (44 px, labelled, hidden = not
  focusable; `verTap` fires the light haptic inside the real tap, then reloads). **Busy (`verBusy`)** = a finger down, a
  scrub, a sheet or pushed page (game/combo/idea) open, `S.buying`/`S.pSend`/a pot move sending, **any POST still in flight**
  (`api()` counts them in `S.inflight`), a 15 s hold after a buy/go/hedge/single buy/pot move/panel
  approve/add/cancel/restart result (`S.verHold`, so its message can be read), `S.busy`, quote/buy entries
  (`S.qpend`/`S.bpend`) younger than 60 s, a flip, a combo quote or custom offer under 25 s old, a Live Buy-idea quote
  (`S.ideaq`) under 25 s old, a visible bad or "check" toast, a field being typed in, an armed Approve/Add. Idle also needs
  1.5 s since the last touch, scroll or key. The "already reloaded for this version" note (5 min) is kept in sessionStorage
  and localStorage; if neither can be written, or it is there, only the pill shows (no loop). An unreadable version does
  nothing. The service worker has no fetch handler (caches nothing) and carries `WATCHER_VERSION`, so every release changes
  it. Settings > The Mac shows "Up to date" with the app version, or "A newer version is ready" with a Reload button. Tests:
  `t_newversion`, `test_newversion`. Follow-ups: #213, #214.
- **Game page: the "Chance to win" chart starts at kickoff (#486; display only).** Pete: the chart began hours before the
  game (12:41 PM for a later kickoff), a long flat line with the real game squeezed into the last sliver, because the Mac
  records each game's price from long before kickoff and the chart ran from the first sample. No buy, sell, pricing or size
  decision changes, and nothing in the trading loop reads any of this. `api_game` (`watcher/combo_watcher.py`) now also
  returns `start`: the game's kickoff as epoch seconds, from `A.game_start`, but only when it comes from the sportsbooks or
  the score feed (the settle-time estimate, which can be hours off, #223, is never offered; then `start` is null). A failure
  is logged once (`gamestart`) and the page works without it. The page (`winRange` in `watcher/spa/game_tabs.js`, used by
  `paintGame`) takes `t0` = `start`, else the first sample marked in play, else the first score change. Samples before `t0`
  (and any still marked pre-game) are not drawn and cannot be scrubbed. The x-axis starts at `t0` (left label = kickoff
  time); score-change markers use the same scale, so they stay aligned. With nothing to anchor on, every in-game sample is
  drawn as before. A game that has not started (start in the future, or state pre with no start) shows "Kicks off at 7:30 PM.
  The win-chance line starts at kickoff..." (or "Starts <label>") instead of a flat line. "Drag to look back" works across
  the played game from kickoff on; it cannot reach pre-game history any more (that would need a separate pre-game axis, left
  out on purpose). Tests: `test_chartstart_ui.py` (synthetic series with 4 hours of pre-game samples; axis, point count,
  scrub range, marker x, both fallbacks, not-started notes, 390x844 dark and light), `test_gamedetail_api.py` (`start` from a
  book kickoff; an estimate is never offered).

#### Live hero estimate: a leg price with no timestamp is stale (issue #112)

`live_offer_est` (display only, the Live hero's "worth now if sold") used to treat a leg price with no timestamp in
`MARKET_INFO` as fresh. It now counts as stale and returns None, so the frozen estimate stays. No buy, sell, size or
Pause path reads it. Test: `t_offer_live.py`.

Refs #112. Also filed as follow-ups: #517 (inline onclick + no CSP), #518 (#473 delight nits), #519 (#481 findings).
Verified already done on develop: #331, #298, #26 (closed with evidence), #247 (closed; #423 shipped the data-* move).
- **Names by picks (#520).** `combo_names()` / `short_leg()` (engine, next to `team_short`) name a combo `Nuggets + Chiefs +2`: up to 3 picks
  joined with " + ", then "+N more"; pro teams by nickname, a spread stays on its team, player markets and college teams keep their name, cut at
  24 characters; duplicates get the first kickoff ("Nuggets (Nov 23)"), then "(2)". Display only (the ticker is the id). `mine_page` builds the
  names once for `label` (cards, `views[].label`), `MINE["snap"]`, `MINE["hold"]`, so notifications, sheets, toasts and `record_view` use them; the
  old number stays as `num`. Autosell `log_decision`: `combo` is the picks, `combo_id` the old "Combo N", `picks` unchanged; `sell_log.combo` follows.
  `combo_link` (watcher) finds a combo by its picks or number, whole text only. Tests: `t_combonames.py`, `t_push_target.py`.
- **Live hero shows Kalshi's value (#413, #140; display only).** The hero chart is gone (`heroChart`, `wireChart`, `setRng`, `pulseWeek`, `plMoney`,
  `plCol`, `test_heropnl.py`). The big number is "Worth now on Kalshi" with our "If sold now" small beside it; `kalshiNow()` in `live.js` = each open
  combo's `cost` (Kalshi marks a combo at its last trade; includes fees, so it can read a little high) plus each open single's `worth`. `cash_now` and
  valuation unchanged. Result moments (Bought, Sold, Big hit, Approved) have no auto-close: a good result ends on a real `<button class="nice">`
  Nice (44-64px), losses and "Check Kalshi" on OK or Done; bets named by legs (`momName`). A changed score glows its Live row (`.trow.burst`, `S.burst`
  with expiry, off under reduced motion). `btnFail(host,msg,btn)` shakes the button and shows the reason under it (`.berr`, `role="status"`, 15 s,
  `S.berr`/`paintErr()`) for Buy, Buy anyway, Approve, Add; an unknown buy outcome still says "Check Kalshi" and is never retried (rule 8). Tests:
  `test_fun1_ui.py`; `test_motion.py` lost its hero checks.
- **Display polish (#196, #213, #214, #246).** "Change vs paid" keeps its 44px tap area but draws the highlight at text height (24px `::before`).
  The "New version ready" pill sits above sheets (z-index 65, under toasts), has a 44px x (hides it for that version), shrinks to a dot after ~20 s,
  enters softer; a page reloaded for an update fades in (`body.verin`, skipped for reduced motion). `.btn.sm` is 44px tall; "Price it" in Best bets
  opens a folded "More combo ideas"; a tappable toast is `role=button`. Pages open before the first auto-reload release need one manual reload.
  Test: `test_batch_e_ui.py`. Not done: #246 number-roll, settled `#c=` toast, #112 cap message.
- **Leg flip loading (#206).** A row awaiting a flip keeps its size and shimmers (`.lrow.wait`, `lshim` in `build.css`; flat tint under reduced
  motion), text slightly dimmed; `lfold` is gone, `lturn` unchanged. No flip-logic change. `test_flipleg.py`.
- **Small a11y and wording fixes (#455, #437, #435, #438, #313, #304, #283, #307).** "Buying..." rows are `role="status" aria-busy="true"`
  (`test_comeback_ui.py`); the toast is a polite live region (set in `smallwins.js`). After a reprice, focus returns to the card's button and the
  result is read via the never-redrawn `#repLive` (`test_smallwins_ui.py`); `cbTog` fades the Comebacks body over 220 ms (skipped for reduced
  motion). The brake reads "less than holding was worth at the time"; the registry intro is split into What moves / The bar / The brake; a value
  under Changed is not repeated under "Where it stands now". The Selling-at-a-loss row says where "Let it tune itself" is on (`sl_auto` from
  display-only `sl_auto_view()`), "Prefer hedging" no longer prints a fixed "up to 5%". Test: `t_batchf_text.py`.

**Release 142: Inline handlers to data attributes, report-only CSP, delight follow-ups (issues #517, #246).**

**#517.** The Live "Do now" cards (`doNow` in `live.js`: Keep, Cash out, Hedge, Get offer) and the overlap bar's Add anyway
(`ovBar` in `overlap.js`) no longer paste an id or game name inside an `onclick` string. Each button carries it as
`data-t` / `data-game` (escaped with `esc()`) and the handler reads `this.dataset`; same functions, same endpoints, same
guards. `test_onclick_data_ui.py` now taps every one of these with a hostile id and also guards the source.
The hub, web app and login page now send `Content-Security-Policy-Report-Only` (`CSP_REPORT_ONLY` in `combo_watcher.py`).
It is report-only on purpose: the SPA still has hundreds of inline `onclick` handlers (and inline `<script>`), so a policy
that forbids inline script would break the page. The header only makes the browser log what a policy would block, so it
cannot break anything. It already forbids plugins, `<base>` tricks, framing and outside connections; the next step is to
convert the remaining inline handlers screen by screen, then enforce. No enforcing CSP header is sent.

**#246 (items not done in #535).** The panel header's chance-up %, Expected and range carry `data-num` (new `fmtNum` format
`sm` = signed money) so they roll like the amount when `panel_whatif` returns; a tappable toast now gets the press feedback
and tick (`#toast.tap` in the `TAP` selector in `common.js`); a `#c=` link to a bet that is no longer live opens its page
with a calm toast; the sell sheet drops "no sellers" and says "contracts wanted". Left open from #246: the stake-control
rounding, "Rough before 9 AM" (text not found in the code), "expected +$" formatting, the `.sacts` hint taps, and the raw
`get_offer` exception string (server side, touches the sell path). #213 and #214 were fully done in #535 (their issues can be closed).

Tests: `test_queue_hygiene_ui.py`, `test_onclick_data_ui.py`.

**Release 142: Dismiss a hedge card, and clear Moments rows (display only).**

Pete: "There's also no way to clear this hedge notification." The Do-now hedge card ("X: lock in $N with a hedge") had
Details and Hedge only. It now has a third thumb-sized (44px) **Dismiss** button.

**What Dismiss does.** `act hedge_dismiss` (web app, same shape as `selfsell`) calls `hedge_dismiss(ticker)` in the engine,
which writes today's `combo_hedge_dismiss.json` (`{day, items: {combo ticker: {locked, cost}}}`; gitignored by
`combo_*.json`). The combo payload carries `hedge_dismissed`, and `live.js` leaves a dismissed hedge out of Do now. The
phone hides the card at once and puts it back with a message if the Mac could not save.

**When it comes back (one simple rule).** `hedge_dismissed(ticker, hg)` stays true only while it is still the same day AND
neither what the hedge locks in nor what it costs has moved by BOTH 20% (`HEDGE_RE_MOVE`) and $0.50 (`HEDGE_RE_MIN`) since
the dismiss. A new day starts over. Any error or unreadable file shows the card (the safe side).

**Moments rows.** The Moments card (the in-app list of live alerts, including hedge advice) had no way to clear a row.
Each row now has a 44px X; the row's text is remembered for the day in this phone's `localStorage` (`cw_mom_x`, capped at
100), so it stays gone after a reload. The lock-screen push itself is the phone's to swipe away.

**Display only.** Nothing places, cancels or blocks an order: the action is not in `ORDER_ACTS`, takes no app lock and has no
Pause check; `hedge_for` (what the Hedge button, the combo page's hedge button and auto-hedge use) is untouched, and sells and
hedges are never blocked. Hedge pushes and auto-hedge behave exactly as before.

**Spinner over the card title (screenshot).** That ring was the pull-to-refresh indicator (`#ptr`, a fixed overlay centred
70px below the top) caught mid-spin while the page reloaded; it is meant to float above content and clears itself. Not a bug,
no change.

**Tests.** `tests/suite/t_hedge_dismiss.py` (engine: dismiss, persists, small wobble stays hidden, 20%+$0.50 move and a new
day bring it back, hedge numbers unchanged, wiring) and `tests/suite/test_hedge_dismiss_ui.py` (page, 390px light and dark:
button size, card hides, exactly one non-order action, reload, Moments clear).

**Release 142: Buy-idea pushes follow the Smart Buy gate; an unclear order hides an idea only while it may be live (issues #177, #451; #352 already done).**

- **#177 push gate.** `idea_push_ok(sid)` reads the idea's own stored row and asks `smart_buy_ideas_gate`, the same gate the
  Live page uses, whether it would be shown. The combo push ("Buy idea" and "Better price") and the single-game push
  (`single_pass`) go out only if it says yes. Skip-only: it can only hold a push back; the idea card is stored and shown by
  the page's own rule as before. It fails closed (no stored row, any error: no push). Effects to know: a push is only tried when the idea is first seen or improves 5 points, at which moment the shadow has
  no verdict on that exact quote yet, so an under-fair combo idea (under 100% of fair, possible when the league's cut-off is
  below 100%) gets no push at all (it is not deferred; the card still shows once the shadow clears it). A gated idea also
  skips the Notifier's live "idea" event. With Smart Buy off, pregame ideas are pushed as before (in-play ones never reach
  a push, #341).
- **#451 unclear order.** A buy whose answer was lost or unclear (single `check`, combo `check`, the phone's lost reply,
  sent by the page as `why: 'unsure'`) is written with `idea_mark_bought(..., unsure=True)` / `idea_dismiss(bought='unsure')`.
  Such an idea is hidden only for `IDEA_UNSURE_SECS` (2 hours, the span of the order-unsure block; the buy is fill-now-or-
  cancel), and comes back only if the Mac has a read of what you hold built after the unclear order and no older than
  `IDEA_VIEW_FRESH_SECS` (10 min; `MINE['view']` with `MINE['view_at']`, singles and combos, no error) and you don't hold it; a fill shows as held and keeps it off. A definite buy (`ok`) still hides it `IDEA_BOUGHT_DAYS` (3 days)
  and always overrides an unclear mark; an unclear mark never softens a definite one. The order-unsure block on the market
  (`order_unsure`, `rfq_unsure`) and the one-order-per-tap guard are untouched, so no order is ever resent.
- **#352** was already fixed in #357 (#348): `smart_buy_ideas_gate` judges in-play ideas whatever the switch
  (`t_comeback.py`: "even with Smart Buy switched off"). Nothing to do.
- Tests: `t_money_g.py` (push gate for combos and singles, the single path end to end, every unclear-order case).

**Release 142: Buy-idea pushes use the same gate as the Live page.**

**Problem.** Buy-idea pushes arrived but the idea was not on Live. Pushes and the page used different gates: the
single-line push (`line_pass`) had no gate at all (only "starts 5+ minutes away"), and the combo/single pushes used
only the Smart Buy part of the page's filter, failing open when the shadow had not yet written its row.

**Now.** One gate, `idea_push_ok(sid)`, covers all three push paths (`line_pass`, `shadow_pass`, `single_pass`):

- The idea must be on the page's own list right now (`live_ideas`: dismissed, bought, held, started, Smart Buy,
  low-credit and the top-15 cut all apply), and it must be the very quote the push links to.
- The game must start at least 15 minutes away (was 5, and absent for line ideas). No kick time on file: no push.
- Where Smart Buy's dial is active, the shadow's verdict must already be written; before, a missing row let it through.
  That verdict is written every 10 minutes after the idea is stored, so a push held only for it is not lost: it waits
  in a small in-memory queue (`push_idea` / `flush_idea_pushes`) and goes out right after the shadow pass writes the
  verdict, once, and only if the page still lists the idea and the game is still 15+ minutes away. It is dropped if the
  page hides the idea, the game gets within 15 minutes, it waited over an hour, or anything errors. A restart drops the
  queue (a held push is lost, never doubled).
- Anything unreadable or missing: no push (fails closed).
- `line_pass` pushes a given idea once; it re-stores after 2 hours as before, but only pushes again if the price got
  3+ points better.

**Findability.** The push already links to `/#s=<id>`; opening it runs `ideaReveal`, which unfolds the Buy ideas
section and the "N more ideas" list and scrolls to the card. An overlap-greyed idea is still listed (display only),
so it is found the same way.

**Unchanged.** Skip-only: this only holds pushes back. The idea cards, Smart Buy itself, and every buy, sell and
order path are untouched. Tests: `tests/suite/t_push_gate.py`.

**Release 142: Bet-card chip "AT THE BAR" renamed "Ready to sell" (wording only).**

The grey chip on a Live bet card that shows the estimate has reached smart sell's line, but something is stopping the
sale right now (`smart_state` "reached"), now reads **Ready to sell** instead of "AT THE BAR". The green **SET TO SELL**
chip (`smart_state` "go") is unchanged. Changed in `watcher/spa/live.js` and the page check in
`tests/suite/t_mom_shadow.py`. No logic, setting, push text or money path is touched; the push text never used the old
words (the chip text the engine sends, `smart_chip`, is unchanged).

**Release 142: Smart sell reads as one feature: Take profit and Loss cut lines on the card (wording only).**

A pending combo card now shows one **Smart sell** block with two plain lines, both display only (no selling behaviour
changes, nothing is written):

- **Take profit:** the old chip text, reworded with the live numbers: "waiting, win chance 11% is below the 50% needed",
  or, when the offer is what is short, "waiting, offer $1.00 is below the $6.50 it sells at". Field `smart_profit`
  (from `smart_chip`) in `smart_trigger`.
- **Loss cut:** new field `loss_chip` from `stop_loss_chip(t, h)`: "off (this league hasn't earned it yet)" (`smart_params`
  loss is None), "armed at 20% win chance", "waiting for half the game" (the loss guard's `stoploss_params` prog, read
  off each live pick's fresh score), "off (Auto cash-out is off in Settings)", "off (you sell this one)", "off (Smart
  sell is off)", plus "(Pause is on, nothing sells)" when paused.

`smart_chip` text changed ("waiting (needs 50%+ win chance)" gone); the card button is now just "Smart sell" when the
two lines exist (`ssLines` in `watcher/spa/live.js`, `.sslines` in `app.css`). Tests: section K and the updated F
checks in `tests/suite/t_mom_shadow.py`.


#### Games page: sorted by next game (display order only)

**Section:** Screens > Games

Pete: "The games page should be sorted by next game." Order now (all leagues mixed, no money logic touched):

1. **Playing now** (live) first, earliest start first.
2. **Coming up**, soonest start first. A game with no known start time goes after the timed ones.
3. **Finished** at the bottom, most recent first (then "Probably finished", same rule).

Ties break on the ticker, so cards never shuffle between refreshes. The section headings are unchanged.
The Games page has no league filter or tabs, so there was none to keep working.

How: `api_games` (watcher) adds `start_ts` (epoch seconds from the engine's `start_dt`, the same start the game page uses;
null when unknown) and sorts by the same rule; `renderGames` (`spa/games.js`) sorts again with `gameOrder`, so the page does
not depend on the server's order. Test: `tests/suite/test_games_sort.py`.

**Release 147: Games and Build phone polish (display only).**

Gaps found at 390px (before/after shots in `~/dev/wt/screens/polish-games-ui/`):

- Games cards were busy: a big dash where the chance isn't known yet, a loud blue YOURS badge, "$ riding" jammed against the bet chips.
- The board put two teams side by side, so names were cut ("Bosto...", "Den...") and price and fair chance were tiny.
- The combo tray was a bright blue bar with a cut-off sentence.

Changed (markup, CSS and labels only; no pricing, buying, selling, sizing or data code):

- Games card: rounder, quieter header, chance shown as one pill (or hidden when unknown), footer "$X riding" on the left and "Open game ›" on the right.
- Board: one calm card per game, teams stacked with full names, a thin bar under each sized by its fair chance (the number already shown).
- Combo tray: dark card with "YOUR COMBO" (or "YOUR BET"), a plain headline that wraps instead of cutting, 44px buttons.

Not done: a sideways-scrolling chip row (tried; the haptic-switch rules forbid sideways-scrolling strips of switches, tests test_hsw and test_chips_stay), a Moneyline/Total/Spread chip row (we have no bet-type filter; that is a feature), team marks/records, volume in the footer.

**Release 147: Games and Build phone polish, round two (display only).**

Before/after phone shots (390px, light and dark): `~/dev/wt/screens/polish-games-2/`.

Changed (markup, CSS and one client-side filter; no pricing, buying, selling, sizing, limits, gates or data code):

- **Bet-type chips on Games** (`All`, `Moneyline`, `Total`, `Spread`, each with a count). A sideways row that scrolls inside itself, the selected chip outlined, 44px tall.
  It only hides cards you already have, by the kind of bet on them. A chip shows only when a card of that kind exists, and the whole row only when there is a choice.
  The row is added to `HSWX` (sideways strips get no see-through haptic switches, scrolling first, as the game page's tabs do), so `test_hsw` and `test_gtabscroll` keep their meaning; the chips therefore get no see-through haptic switch, so on iOS a chip tap gives no tick (corrected in nomoney-batch-5). No test needed changing.
- Games loading state: a heading placeholder and shimmering card placeholders. One 12px gap between cards (was 14px, the Build board used 12px).
- Build board: each game card's league and start time share one line (was two).

Not done, and what is missing:

- **Team Total chip, and Total/Spread chips on the Build board:** the Build board only carries moneyline sides (`board[].sides`); spread/total prices are not in that payload (`lines` is sent but unused by the page). A real chip row there needs the board to carry those markets: server work, a feature.
- **Team records (e.g. 3-8):** not in the Games or Build payloads. Records exist only in the game page's ESPN summary (`game_detail`, per game, fetched when a game is opened). Needs the scoreboard feed's `record` carried into `sc` / the board.
- **Game volume in the card footer:** Kalshi volume is stored per quote row in the engine's database, but not sent to Games or Build. Needs a field added to `api_games` / the board.

#### Polish 143: hedge card words and a shorter Settings page (issues #572, #574)

**Section:** Live (Do now hedge card), Settings

Display and wording only: nothing about buying, selling, sizing, hedging or any setting's value changes.

- **#572 hedge card.** The card used to show Offer now, Holding is worth, "Let-it-ride line" and You paid, which read as
  look-alike dollar figures. The hedge card now shows four named numbers: Hedge costs, Locks in, the cash-out offer (or
  "Likely cash-out" when it is an estimate) and You paid. It also says plainly: "Dismiss hides this for today. It comes back
  if the hedge price or the amount it locks in changes by 20% and at least 50¢" (the real rule, `HEDGE_RE_MOVE` and
  `HEDGE_RE_MIN`, unchanged). The jargon "Let-it-ride line" is gone everywhere on Live: the number is "Sell at" on the Do now
  cards and "sells once the offer reaches $X" on a combo row.
- **#574 Settings length.** Every long explanation under a setting (toggles, sliders, Selling at a loss) now shows two lines
  with a **More** button. The rest of the text is still in the page, so Search finds it, and tapping More never flips the
  setting. On a phone the default page goes from about 3,900px to about 3,400px, and with every section opened from about
  12,800px to about 11,000px (Cash out & hedging 4,050px to 2,730px). The sections already fold (#212), and the Haptics test
  card was left alone.
- **Already done on develop, no change here:** #195 (the hero pill is `data-still` when only an estimate backs it), #196 (the
  switch's highlight is drawn 24px tall inside the 44px hit area, #535), #438 (Comebacks panel slides closed), and #518 items
  1 to 3 (no "recommended" beside a red profit, exit-route log names legs by team, "based on how your past bets did, before
  fees"). Item 4 of #518 (a single's break episode never closed) is the separate #316 item 1 and is not touched.
- **Tests.** `test_hedge_dismiss_ui` (numbers named, comes-back sentence, no let-it-ride), `test_settingsfold` (More opens the
  text and never flips a switch), `t_mom_shadow` and `test_singlesell_ui` (new wording).
- Screenshots: `~/dev/wt/screens/polish-143/`.

### Build page
- Panel on top, sport chips (All = mix board), then **⭐ Best bets today**, "Build your own": the games board (live score,
  period, clock for games under way), more combo ideas — each section folds separately (remembered). The old all-strikes
  "Spreads & totals" board is gone (Pete, #63: only recommendations).
- **Best bets today (issue #63, recommend-only, display only).** `best_bets_feed` (engine; called by the web app's
  `api_build`, answer key `best`) ranks single games (`single_candidates`), spreads/totals (the **already vetted** `line_recommend` rows, issue
  #117: learned bar, CLV block, fillable stake, exit route; listed with their own fillable stake and expected dollars, never
  re-priced or loosened; the feed adds only the injury-news guard and the held-combo exposure trim, which can only shrink or
  drop a row; they show even when the balance can't be read for sizing singles/combos, since their stake comes from what fills)
  and value combos (predicted share of fair ≥ 100% and the cut-off) in **one list by expected dollars**:
  each must have an edge at a fair price after fees **and** a likely route to profit, i.e. `smart_buy_ok(simulate_exit)`
  (same exit policy as Smart Sell: a good chance to cash out at +10%, or a hold with `SB_WIN_MIN` win chance and
  `SB_EV_MIN` dollars). Expected dollars = the simulator's `ev` on $5 scaled to the suggested stake (`_size`, quarter
  Kelly, never above it after the exposure cut `exposure_factor`). Rows show type, league, game, pick, Kalshi vs fair,
  edge, stake, expected dollars, the route in plain words, and a real exposure warning ("Kites is already in 7 of your 9
  open combos"). **Fails closed:** an unreadable balance (no stake), a bet the simulator can't model, a pre-game sportsbook
  line too old for how soon the game starts (`line_stale`), or any error = not listed; empty = "Nothing clears your bar right
  now" plus how many were checked. Games already under way and sell-early favorites are not in it. At most `BEST_MAX` (6)
  rows, `BEST_LOOK` (30) simulated per build (memoised 5 min). Nothing is bought from the feed: a single/line's button is
  "Buy straight" (the guarded sheet: fresh quote, cap, Pause, rule 8); a combo's is "Price it" (scrolls to its own card and
  asks for the price there). It is not behind a switch (it only recommends; the Smart Buy switch does not hide it). Type
  chips filter it (`cw_bftype`). Code: `watcher/spa/build.js` (`bestFeed`, `bfRow`). Tests: `t_bestbets.py`,
  `test_bestbets.py`. Still to do (ROADMAP): confidence per league and type, realized return per type, a detail page.
- **Best bets: cash-out time in plain words and just-bought markets (#415, #414).** `exitWhen(mins)` (`build_sections.js`) words
  the likely cash-out time from now: "about 41 min in" up to 90 min, then "in about 5 h" up to 2 days, then "in about 3 days".
  The 73% itself is not changed (the simulator's `p_exit`, which includes pre-game drift, ranks the card). `held_markets()`
  (single markets held on the account, bought in the last 10 minutes via `RECENT_BUYS`, or carrying an unclear-order block) is
  read by `build_page` to drop, from the page only, a held market (either side) from Best bets, the Single games card and the
  spreads/totals list. `buy_single` only records the ticker in `RECENT_BUYS` (a dict write); nothing about whether or how it
  buys changed, and the panel and auto paths do not read the list. Tests: `t_bestbets.py` (`held_markets`), `test_bestbets.py`
  (`exitWhen`).
- **The date range lives on Build (#248) and the combo slip sits with the games board (#249), placement only.** The
  per-league dates combos and the board are built over (`next_day` today/tomorrow for daily leagues and the Mix's "same
  day"; `thursday`/`saturday`/`monday` for slate-week leagues, Sunday always in; `mix_window`, `MIX_WINDOWS`) moved from
  Settings › Games & picks (now one pointer row with Open Build) to a compact card at the top of Build under the league
  chips (`dayRange(d)` in `watcher/spa/build_sections.js`). Same keys and per-league values (not in `SHARED_KEYS`), saved
  through `/app/api/settings` with the league (`api_settings`, `send_synced`), read by the Mac's `by_day`/`day_on` as
  before. `setDays(vals)` ticks, shows the choice at once, saves, reloads Build, drops picks and any quote from the old
  board (a combo is only priced from what is on screen), and on a refused save puts the old choice back ("Nothing was
  changed"). Up to 1360px (`narrowBuild()`) the "Your combo" slip renders right under the games board, before "More combo
  ideas" (`.slip.inl`); wider it stays in the sticky side column. Exactly one slip is ever in the page; crossing the line
  re-renders and keeps the picks (`S.slip`). The floating slip bar, quote/Buy phases, the Buy straight sheet and the flip-leg
  animation are untouched. Tests: `test_buildlayout.py` (plus `test_days.py`, `test_singlebuy_ui.py`, `test_motion.py`).
- Get price → green "Buy" when it clears the cut-off, yellow "Buy anyway" when it doesn't.
- **Over the cap (issue #71):** the Buy/Get price answer (`cap_msg`) says what the spending would reach, how much room
  is left, and the setting to change ("Settings > Money > Weekly cap/Daily cap/Mix cap for <league>"; Pete renamed
  "Weekend cap" to **Weekly cap** on #71). Its window word (`cap_window`) matches what `week_spend` counts:
  "today"/"tomorrow" for daily leagues, "this week (Tue to Mon)" for the slate-week leagues (football, soccer, UFC;
  never "this weekend"), "on games still to play" for the Mix. The rule, the windows and the cap amount are unchanged.
- **Caps fail closed (issue #136).** Every cap check reads spend through `cap_bets` (a fresh Kalshi account read, or
  after a failed one the last good read only while ≤ `CAP_READ_AGE` = 120 s old; else `CapUnknown`). `week_spend` raises
  instead of counting $0; Get price / Buy / Live ideas / the phone's batch refuse with "Couldn't check your weekly cap
  right now, try again in a minute"; killer deals skip; standing orders post nothing new that pass (logged once per
  10 min). `week_spend_shown` is the display-only copy (Build's "spent"). The daily panel's buys are limited by its own
  daily panel budget (`panel_budget`, from the history database) and never read Kalshi spend, so they are unchanged.
  **Single bets use their own league's cap** (`single_cap_block` → `manual_cap`: the market's league from its ticker,
  that league's budget and slate, its combos + manual singles), never the loaded league's or the Mix's: Buy straight
  and Live's single-game buy ideas (`api_act` "idea" quote and "singlebuy" by idea → `idea_single_buy`, which also
  checks Pause, trading access and the unknown-outcome block, allows one order per idea and per market per 2 min
  (`IDEA_TAP_SECS`, marked before the order, freed again when Kalshi clearly bought nothing), sends a sub-cent price rounded down, notes the buy in `manual_buys`, and marks an unclear
  answer "check"). Mix combos keep the Mix cap. `manual_spend` fails closed too (no history database = its own words,
  `NO_HISTORY_MSG`; a failed read = `CapUnknown`, never $0; manual-buy reads and writes use `store_x_strict`/`store_rows_strict`, which raise
  where `store_x` swallows; with no ticker it counts the loaded league's own window, today for daily leagues).
  `_manual_note` never loses a filled buy: tried twice, then kept in memory (`MANUAL_MEM`, still counted by the cap until
  the app restarts), logged "MANUAL BUY NOT SAVED" and pushed to Pete once (`MANUAL_ALERT`, set by the web app). A
  market's kind (win/spread/total) comes from its ticker; a side's `kind` only fills in when the ticker can't tell. The window words say "Tue to Mon" because `sunday_of` puts a Tuesday
  game in the coming Sunday's week (Pete's #71 note said Wed to Mon; the counting itself was not changed).
- **Buy straight (manual single buys, issue #113; Pete's tap only, no automatic buying).** With one team picked the slip
  has a **Single bet / Combo** switch (`slipMode`; Single bet keeps one pick and its button is "Buy straight"); the slip
  card offers "Buy <team> straight" too; spreads & totals rows, Best bets and the Single games card open the same sheet;
  the game page pins one big button per team ("Colts · 24% · 3.96x" = Kalshi's ask and $1's return after the fee;
  `api_game` → `buy` from `event_sides`, display only). The **buy sheet** (`sbOpen`/`sbQuote`/`sbBuy`, a `modal()`)
  shows Kalshi's ask now, our fair chance and the edge, presets $3/$5/$10/custom (`SINGLE_PRESETS`) plus the suggested
  stake, contracts, payout, room under the cap, warnings and a 20 s draining bar; green Buy or yellow Buy anyway; stakes
  over `SINGLE_ARM` ($25) need a second tap; at most `SINGLE_MAX` ($100). Engine: `single_buy_quote(x, stake, paused)`
  reads the book fresh (`book_depth(max_age=0)`), checks the market is open (`market_open`), prices fair as the panel does
  (sportsbooks via `calib_fair`; a game under way **only** via `live_side_fair`, else "no live fair price"; spreads/totals
  under way have none), sizes with `_size` (quarter Kelly, shrunk edge, $2 minimum), warns (thin > 6¢ gap, little for
  sale, live, nearly decided, live price far from the live chance, above fair, no fair price) and blocks (Pause, the
  unknown-outcome block, under one contract, account unreadable, over the cap: `week_spend` (Kalshi's combo record, which
  never sees singles) **plus** `manual_spend` (that league's manual singles in the same window; an unclear one included;
  table `manual_buys`), against the cap of **the market's own league** (from its ticker, never the one Build has loaded
  or the Mix), via `single_cap_block` → `manual_cap`/`manual_cap_msg` (issues #133, #136); the cap check, the order and
  its note run under one lock, `_SQ["buy"]`). The board's fair price
  is used only while under 12 min old (`SINGLE_FAIR_AGE`, `fair_at`; no read time = stale); spreads/totals need the board's 4¢ `LINE_MIN_EDGE` for a green Buy and size
  on a 30%-shrunk model edge; a finished game (`_game_over`) gets no quote; a start time it can't tell = a warning, yellow. It keeps a
  quote id (16 hex) for 20 s (`_SQ`). `single_buy(qid, ticker, anyway, paused)` checks the quote is the one on screen,
  unused, fresh, not blocked and (unless Buy anyway) clear; marks it used **before** sending (one order per quote, ever);
  re-reads the book and refuses a higher ask; rechecks a live game isn't over (market status and the score feed), the block and the cap; then
  `buy_single(..., coid="cw-sb-<qid>", exact=True)`: one IOC limit at the quoted ask (sub-cent asks sent as dollars,
  rounded down). An unclear answer = "check", the market blocked 2 h (`_mark_unsure`), never resent; a refusal is plain
  words and a fresh price may be asked. Bought markets are marked the app's (`app_bets.how = 'manual'`), so they show on
  Live under Single bets & spreads with smart sell on by default. Web app actions: `singlequote`, `singlebuy` with `q`
  (Pause read fresh from `watcher.json` each time: `paused_now`); `single_side` finds the side on the board on screen
  or a saved board (`SNAP`), read only, never rebuilding or switching it. The sheet's answer always shows (a sheet, else a
  toast), and Cancel from a game page goes back to it. Tests: `t_singlebuy.py`, `test_singlebuy_ui.py`.
- **Your own bet amount (issue #145; Pete's tap only, no new automatic buying).** Combo cards, the slip, Live Buy ideas
  (singles and combos) and panel bets before Approve/Add get an amount row (`watcher/spa/stake.js`, `stakeCtl`): the
  recommended size first ("Recommended $X"), presets $2/$5/$10/$20, a "Last $X" chip (the last amount chosen, kept on
  this phone only, `cw_stk_last`; the default stays the recommended size), -/+ by $1 and a typed amount, the expected
  profit in dollars, "N× the recommended size: more risk for the same edge" at 1.5×+, and the cap room. A changed amount
  drops the old price: singles re-price at once, combos show "Get price · $X". **The Mac checks every amount**
  (`own_stake`: a real finite number, $1-$100 (`OWN_MIN`/`OWN_MAX`), rounded down to the cent; bad = refused with
  words, never clamped): the combo quote and Live idea quote (`combo_offer` in the web app: `get_offer` at that amount,
  plus `rec`, `ev`, `room`, `max`), Buy straight (`single_buy_quote` now refuses a bad amount instead of clamping), and
  the panel (`own_panel_stakes`: $2 to the panel budget; `panel_approve(..., stakes)` refuses when the bets riding would
  pass the budget; `panel_add(..., stakes)` counts them in the same room; the item keeps `rec_stake` and `own`; the card's
  stats are re-simulated; `panel_whatif` (read-only, no app lock) updates the ring while he edits). A Live single
  idea's Buy (`singlebuy` by id) must match the size and price the Mac quoted in the last 25 s (`IDEA_Q`), else nothing is
  sent. Combo buys still accept exactly the cached offer (rule 7/8 unchanged); caps, Pause and the unknown-outcome
  block are unchanged. Tests: `t_ownstake.py`, `test_ownstake_ui.py`.
- **Combo idea card buttons (issue #65):** the button row (`.brow`, primary `.pri` + secondary `.sec`) wraps, and long
  labels wrap instead of widening the button, so "Not this one" never leaves the card (360–430 pt). A card with a price
  asked for (`S.qpend`), a live quote or a buy under way (`S.bpend`) has a phase (`data-ph`, `ccPhase`): `renderBuild`
  puts the same DOM node back across any redraw (refresh, rebuild, load), so the button is never replaced, flickers or
  loses a tap; the countdown ("Ns left", `qTick`) only edits its number in place, and the card is redrawn once when the
  quote runs out. "Not this one" is off while a price or buy is in flight. `test_buildbuttons.py` covers it.
- **Flipping a leg on a combo idea (issue #104, display only; `flip`/`swap` acts, quotes and buys unchanged).** Tapping a
  leg row (`flipLeg`) drops any fetched Kalshi quote on that card **at once** (Buy can't be tapped on a price for other
  legs; `buy()` and `quote()` also return early in the phase) and puts the card in phase `flip` (`S.fpend[i]` is the
  flip's own token object, kept across redraws like `ask`/`buy`): the row folds, the numbers that depend on the flip
  (`.dep`: fair payout, chance, estimate line and the previous "Good flip" note) shimmer, Get price is a disabled
  "Updating…" (`data-stale`), Not this one is off, a second tap does nothing. The quote line's space is kept (`.qgap`,
  covering the quote line **and** the amount row `stakeCtl`, which hides while a flip is on its way: the distance from
  the first of `.qline`/`.stk` to the buttons minus the card's 10 px row gap) and the note box and button widths are
  fixed, so nothing jumps. After at least `FLIP_MIN` (220 ms) the answer is applied **only if** this flip still owns
  the card (token), the league (`S.lg`) is the same and the card still has the tapped legs (`ccSig`); otherwise it is
  dropped and the card just redraws. Applied: the new row turns in, numbers roll, the note slides in. Failed: a short
  shake on the row, an inline "Couldn't flip" note and a toast. One page-level polite announcer (`#flipsay`,
  `flipSay`) says "Updating…" then the verdict. Reduced motion = a crossfade. No `hap()` in the flip (the global tap
  tick only; iOS ignores later ones). Leg rows are keyboard buttons (44 px, focus ring). Test: `test_flipleg.py`.
- **Every panel card names its game** (GitHub #61): a league tag in the header, and a line "Flyers at Bruins" (spreads/totals) or "Flyers vs Bruins" (singles, sell-early, each leg of a combo; pick first), from `stamp_games`/`_cand` (`game`, `vs`, `league`; no lookups); notifications and the recap use `bet_text`. The buy chip says "buys when you approve" until approved, then the buy state.
  Combo-idea legs, the slip, the board and the Bought sheet use `legRow` (sport icon, pick, "vs opponent · league · time", chance; tap a combo idea row to flip it).

- **Long shots (#341).** Replace "More combo ideas" at the top of Build's combo area (the random `build_combos` ideas
  stay under a "🎲 Surprise me" fold). `longshot_build` runs **off the app lock** (`longshots_kick`/`longshots_work`, a
  thread per sport, ≤ every 15 min `LS_EVERY`) and returns ≤ 3 (`LONGSHOT["per_day"]`) by expected dollars. Legs
  (`longshot_pool`/`longshot_leg_fair`): one team per game, **pregame only** (20+ min before a known start), 65-80%;
  the chance is Kalshi's mid (`_mkt_side_mid`; no bid or gap > 10¢ = out) moved toward `calib_fair` only by the earned
  `mkt_weight` (0 until earned), never by disagreeing free lines (> 3 points) or stale lines. Combos
  (`longshot_combos`): 6-8 legs from the 12 best picks, joint chance ≥ 7%, any two sharing ≤ half their picks. Fail
  closed: Pause (`paused_now`), no trading/the Pi, `hold_refusal` strict, `rfq_unsure`, a combo with a live quote on
  Pete's screen (never re-quoted under him); asks multiplying to over chance/0.9 aren't quoted (`pre_ratio`). Kalshi's
  makers quote it via `carry_quote` (withdrawn at once, never accepted). **Pete's hold-to-win test** (`longshot_hold`,
  not `smart_buy_ok`): whole contracts in the stake, fee rounded up, ≥ 7% to hit, payout ≥ fair after the fee
  (`min_pct` 1.0), expected dollars > 0 held to the end; stake quarter Kelly on `_manual_base`, ≤ $5, under $1 = not
  shown; `get_offer`'s green Buy for a long shot runs the same test. The fee is unverified for RFQ trades:
  `longshot_fee` charges the standard taker fee (`FEE_RATE` 0.07, per order, rounded up, never zero;
  `LONGSHOT["fee_rate"]` once confirmed). Logged in `longshot_log`. Card (`watcher/spa/longshots.js`): hit %, expected
  dollars after the fee, stake, payout, picks. **Get price** = act `longshot` (server matches id and shown picks,
  refuses while paused, re-prices each pick fresh, kind `longshot`, `get_offer` at its stake); **Buy** = the usual act
  `buy` → `accept_offer` (caps, Pause, rule 8), which now refuses an offer for other picks than shown (rule 7, every
  combo Buy). An unknown outcome leaves "Check Kalshi" on the card. Nothing buys by itself. Tests: `t_longshots.py`,
  `test_longshots_ui.py`.
- **Scope of the legs check (release 507 review):** the check below (#203, extended in #445) covers only the web app's Buy
  (`combo_watcher.py` ~4076, `expect_legs=shown`). Older callers of `accept_offer(i)` without `expect_legs` skip it: the planner's
  own terminal flows (~14000, ~18673), the panel's own buy (~22204) and `combo_watcher.py` ~2433. They buy only on Pete's tap or an
  approved panel, so this is a documented gap, not a change.
- **Combo Buy re-checks the page's legs (#203, rule 7; guard only: nothing new is bought and no price, size or cap
  changes).** The web app's Buy sends the legs it shows (it already did, since #347). The Mac now checks them in
  `accept_offer(i, expect_legs=...)` (`buy_legs_refusal`): they must equal BOTH the stored offer's legs and the combo now on
  that card (`CTX["combos"][i-1]`), compared as sets of tickers, exactly as `quote` checks the card. Any mismatch sends
  nothing, keeps the offer, prints `buy combo N: refused before the accept (reason); page=... offer=... card=...`, and
  answers "That price was for a different combo, or this page is out of date. Reload the page..." (`legs_mismatch`), so a
  combo-changing path that forgets to pop its offer can no longer buy legs other than the ones on screen. **Pages that send
  no legs:** the idea Buy used to send none, and a stale tab may too. They are NOT refused for missing legs (that would have
  blocked every multi-game idea Buy) but are held to offer = card, so a combo that changed under its offer is still refused.
  The idea price (`a: "idea"`) now returns the combo's `legs`; `ideas.js` keeps them (`S.ideaq[id].legs`) and sends them with
  Buy, so idea Buys are checked against the page's own legs too. The panel, killer and other callers of `accept_offer` pass
  no `expect_legs` and are unchanged. Tests: `t_buy_legs_203.py` (engine) and `test_buy_legs_203.py` (real `/app/api/act`:
  idea Buy with and without legs, other legs, flip without popping the offer, Build card, long shot).
- **Overlap re-grey after Add anyway, overlap log, own request kept (#366, #367, #350).** **#366, never looser:** "Add
  anyway" now carries the game's exposure at the tap (`KEY~n~risk`; `overlap.js` `S.ovAllow` is a Map). `overlap_allow`
  returns a set subclass with the exposure; `overlap_games` greys the game again when more bets (`n`) or more dollars at risk
  than at the tap are riding. Exposure that fell never greys by itself. An older page that sends a plain key is let through
  as before. Malformed or negative values are dropped; duplicates keep the stricter one. **#367, measurement:**
  `overlap_log(kind, game, n, risk, why)` writes greyed games ("grey", once per 30 minutes per game and exposure) and Add
  anyway taps ("add") to the `overlap_log` table; it never raises and never changes the answer. **#350:** `carry_quote` no
  longer withdraws Pete's own open "Get price" request on the same combo: if any request is open (or the list cannot be read)
  it makes no quote instead of calling `clear_my_rfqs`. Tests: `t_guards2.py`.
- **iPhone tap, scroll and layout polish (#274, #273, #272, #178, #186; Build, Results, Live toasts and sheets).** Build date
  card: the "Sunday is always in" note is plain text (no tappable-looking span), the day and week chips are 44px high
  targets, and a refused date change shows an inline `.derr` alert inside the card (from `S.dayErr`) instead of a toast that
  vanished. While the board reloads after a change, the card is kept on screen (`S.dayHold`, rendered by the skeleton branch
  of `build.js`) so it no longer jumps. When a date change clears picks, `setDays` toasts "Picks cleared for the new dates."
  (#274, #273). Toasts: `toast()` drops its tap action while a sheet (`#modal.on`) is open, and `app.css` blocks pointer
  events and the chevron behind the sheet, so a toast can no longer be tapped through a sheet (#272). Idea dismiss/undo: the
  delayed save sleep is cancellable (`job.wake`), so Undo brings the idea back immediately with a "Bringing it back..." toast
  and no server round trip when nothing was saved yet (#178). Results: the Smart Buy "Bigger stakes" line is a collapsible
  `<details class="sbmore">`; the Stopped column uses plain-English `BUCKET_WORDS`, and the engine mirrors that with
  `LINE_BUCKET_WORDS` / `line_bucket_words` in the `line_clv_block` message. Best Bets line cards show "avg N¢" when the
  average fill differs from the quoted price; `line_fill` now returns `avg` and `best_bets_feed` passes it through (display
  only, no pricing or stake change) (#186). Already done on develop and not rebuilt: #281, #151, #218. #205 already works at
  normal row height (rows taller than 64px skip the see-through switch). #196's switch no longer exists. #206 needs a
  real-phone look and a design decision. Tests: `t_tap_polish.py` (engine), `test_tap_polish.py` (page),
  `test_buildlayout.py` (extended).
- **Release 507 review follow-ups (display and wording only; #508, #509).** The sale rules from the review (95%-of-cost profit
  floor, fee-only loss as a stop-loss, 97% guard kept on guarded stop-loss back-outs) are described under Selling. Screens: the
  Settings text is plain English (the guards line names the league, 95% of cost, the ~$800/day smart-sell-more limit, paused
  until a date); stake and slip notes say "before fees"; the Results "more" row (`.sbmore summary`) is a block with a 44px
  minimum so the arrow sits right after the label; the Learned guards switch shows off and disabled with "Off for now: turn on
  ... first." when Auto cash-out or self-tuning is off (`tgl` takes an optional `why`); the Ideas card's "Expected profit" sits on
  its own line at the left (`.stkev` full width); the chart's pre-game note is only "The win-chance line fills in once play
  begins." (the banner above already says the kickoff time; kickoff wording stays out because the app is multi-sport).
  `combo_sell_fee` is a Mac-file-only key (`t_newkeys.py` documents it); `t_neverloss.py` marks its stub. Tests:
  `t_flexcostfloor.py`, `t_flexsell.py`, `t_combofee.py`, `t_losscutclock.py`, `test_chartstart_ui.py`, `test_learnedguards_ui.py`.

**Release 142: Winner vs total independence, and never both sides of one market (money-h).**

Pete's rule: a bet on a game's WINNER must not hide or block a TOTAL-points buy on the same game, and a spread and a
total never block each other. A winner and a spread are nearly the same bet, so they keep hiding each other. The same
market is never bought twice by the panel, and the other side of the same market is never bought.

**Families** (`bet_family`): a winner and a spread are one family ("side"), a total is its own. A straight bet is held
by (game, family) (`_fams_of`, `_busy_of`, `_busy_hit`); a combo still holds its whole game (open question).

**What changed (each only ever frees a total/spread, never a same-market repeat):**
- `choose_panel`: "one straight bet per game" is now one per game and family (a winner and a total can both be picked).
  `per_game` (2 bets a game) and `line_share` are untouched.
- `_extras_filter`, `panel_add`, `panel_pass` (extras), `_replacement`, `build_panel`: a live panel straight bet hides
  only its own family on the game. A held combo, or a candidate combo, behaves as before.
- Pete's own account: `note_held` now also saves `fams` (his single bets by game and family) and `combo_events`;
  `account_held()` gives `build_panel` what to leave out. An older file without them, or a stale one, behaves as before.

**New guard (stricter only): `opposite_side_refusal`**, called first in `buy_single`, so every single buy goes through it
(panel auto-buy, Buy ideas, killer single, Pete's own Buy tap). It refuses when the account holds, has a waiting buy
order on, has an order with no clear answer on (`order_blocks`), or just bought (`RECENT_BUYS`) the opposite side of the
same market on the same game: the other team to win or cover, NO on the same ticker, under against over. It reads
positions and waiting orders fresh (`_positions_strict`, `GET /portfolio/orders`) and fails closed ("Couldn't check your
open bets on this game, so nothing was bought"). It reuses `overlap_key`, `_expo_stance` and `_expo_opposed`. A winner
never blocks a total. The same side again is not touched. Hedges and combos never come through it.

**Not changed (questions for Pete):** the overlap guard and its Add anyway, `killer_overlap`/`killer_exposure` and the
per-game exposure caps count every bet on a game together (a winner counts toward the 2-bet line); combos that contain
a winner leg; combos whose legs contradict a held single; buying the same side twice (nothing stops it but the 120 s
repeat on idea buys).

Tests: `t_money_h.py` (fails on the old code).

**Round 2 (Pete):**
- A combo with a leg that goes against a single he holds (holds Chicago to win, combo has Detroit to win) is hidden from
  idea lists, the panel pool/extras/replacements and Best bets (`hide_contradicting`, one read per list, fails closed,
  reused 10 s), and refused on every buy path (`accept_offer`, the panel's combo buy before any quote:
  `combo_contradiction`, fresh read, fails closed, names the teams). Same-side legs and totals beside a winner stay.
- Standing orders (`maker_mode` on): `_maker_post` now runs `opposite_side_refusal` (fails closed).
- A panel bet refused with "couldn't check your open bets" goes back to scheduled (hold `bets`), not failed.
- The waiting-orders read pages through (`ORDER_PAGES_MAX`) and fails closed if pages never end.

**Release 142: Polish batch B: stable Buy button width, one log-access description in CLAUDE.md (display and docs only).**

- **#456:** on a Buy idea, the Buy button keeps the same minimum width when "Buy · 12s" turns into "Buying…", so the buttons
  beside it no longer shift (CSS only, `smallwins.css`). Nothing about when or whether a buy happens changed.
- **#544:** `CLAUDE.md` hard rule 9 no longer repeats the log-access details. It keeps the rule (the dev Mac never gets the
  Kalshi key, `~/combowatch`, a copy of the history DB file or any `combo_*.json` file; read-only, credential-scrubbed log and
  SELECT access only; not a money path) and points at `docs/LOG_ACCESS.md` and the "Reading production logs from the dev Mac"
  bullet. The meaning of the rule is unchanged (reviewer: please check). This PR edits `CLAUDE.md` on purpose, because the issue is about that file.
- **Already done on develop, no change here:** #528 (`SQLITE_LIMIT_COLUMN` is set in `combo_watcher.py`), #378 (log-access sheet
  uses `modal()`), #435 (`pReprice` restores focus and announces via `#repLive`), #438 (comebacks panel slides closed, `cbTog`),
  #439 (Add anyway shows a spinner and "Showing…", `ovAdd`).


#### Rank on your own record: Best bets and the flip verdict (issues #243, #204; #265 held)

**Section:** Build page (Best bets), Fair prices and data, Selling (self-tuning). Display and ranking only: nothing here buys or sells, and no live cut or guard changes.

- **#243 Best bets rank on the calibrated chance.** `best_bets_feed` used to pick the top `BEST_LOOK` (30) candidates by the books' raw
  edge, then size and simulate them on the raw chance. `_best_calibrate(c)` now puts every single and combo on the chance
  corrected by your own record (`calib_fair` per leg, as the panel and the sheet's "on your record" profit do) before that
  cut: the legs' `fair`, `chance`, the ranking return (`ret`), the stake (`_size`) and the exit simulation all read it. A
  combo's return is `pct x corrected chance / books' chance - 1`. A candidate with no edge left on your record, or under the single bar
  (`SINGLE_MIN_EDGE` 2.5c after fee and 4%, as in `single_candidates`), is dropped (never simulated, still counted in `looked`). The books' chance stays on each row as `chance_book`. An empty record or a
  leg `calib_fair` cannot correct changes nothing. Spreads and totals are untouched (already on `calib_line`). It can only
  reorder or drop a row.
- **#204 The flip verdict is in dollars.** `flip_pick` adds `flip_ev` (stake / combo price x (corrected chance - price - fee),
  fee = the standard taker fee on the combo's price, as Kalshi's combo fee is not verified) before and after, shown as
  "Expected profit at $S, after fees and on your own record: $a -> $b". "Good flip" now also needs expected dollars not to
  fall (more than a cent); a likelier flip whose dollars fall is a Trade-off, or Worse bet when it is not also clearly
  likelier. Without prices the note is as before.
- **#265 shipped in release 144** (see "The loss guards are judged on the decisions that really run" under Selling). Loosening the five loss guards was tighten-only until Pete set `lg265_loosen_ok`; #193 replaced that with an automatic evidence unlock (the marker is now a force-off).
- **Not done / checked:** none of the three was already built. No screenshots: the only visible change is the order of the
  Best bets rows and one added sentence in the flip note (no layout or style change).
- **Tests:** `t_ranke.py` (record flips the ranking and the simulated chance, an edge that exists only on the raw chance is
  dropped, combo return, empty record unchanged, flip dollars and verdict); `t_bestbets.py`,
  the knob tests are unchanged and passing.

#### rank-e-144: Best bets and paper live bar (#243, #287)

Rules kept: fail closed, no new automatic money movement, nothing loosened, switch `live_bar_learn` defaults ON.

##### Done
- **#243 Best bets.** Singles are dropped when the board is older than 12 min (`fair_at`); up to 10 extra candidates by expected dollars are simulated beyond the cut. (Calibrated ranking and #204 were already fixed in #576.)
- **#287 learned in-play green bar:** PAPER ONLY. `live_single_bar` is reported as `live_bar` on the live quote and noted when it would have changed green; it gates nothing.
- "Game not found" badge has a hover explanation (text unchanged).

##### Live numbers that could move
- Best bets: singles vanish when the board is stale; extra candidates are simulated.
- Paper `live_bar` field only; no buy decision changes.

##### Skipped / needs Pete
- #482 totals curve and #286 pregame idea fair: landed on develop meanwhile (dropped from this PR).
- #312: its own PR (#603), needs Pete.
- #204, #243 part 1: already fixed (#576).
- #287 enforcing the learned bar and two-side normalisation: needs Pete.
- #482 items 3 to 7 and changing the badge text.

Tests: `tests/suite/t_rank_e144.py` (new).

#### Leftover small items from the 144 backlog sweep (#246)

Display wording only. The Best bets heading total now uses the app's one signed-money formatter (`smoney`, same as the
rest of the page) instead of a hand-built `+$` string, so big totals read `+$1,200` like every other figure.

Checked and already done on develop, so not touched: #517 (inline handlers moved to `data-*`, report-only CSP, #552),
#214 (#535), #379 (Copy setup command and `--problems`, #575), #414 (`held_markets()`, #419), #569 #570 #571 #573 (#580).

Left out on purpose: #519 (needs Pete's decisions on a hedge marker, caps and a Settings card before any code), and from
#246 the `get_offer` raw exception text (server side, sits on the sell path), the stake-control rounding, the `.sacts`
hint taps and "Rough before 9 AM" (text not found in the code).

Tests: `test_bestbets.py` (heading total).

#### Leftover small items: lost-reply note, cap wording, quick accessibility wins (issues #453, #112, #140)

Display and wording only. Nothing here touches buy, sell or sizing logic, the caps themselves, Pause or smart sell.

- **#453 Lost-reply buy:** when a buy's reply is lost (the phone could not reach the Mac) or comes back unclear, Build
  cards, Long shots and Live buy ideas now leave a sheet that stays until tapped ("Check Live" for a lost reply,
  "Check Kalshi" for an unclear one) instead of a 6 to 9 second toast. If another sheet is already open it falls back
  to a long toast. New `checkLive(msg, title)` in `moments.js`; the three buy paths flag a lost reply with `lost:true`.
  The straight-bet sheet already behaved this way.
- **#112 cap message:** the "over your cap" message now says to raise the cap to the next $10 step (what the Settings
  slider can actually be set to, up to $200), e.g. "at least $60" for a $54 total. `cap_msg` only; the check
  `spent + stake > budget` is unchanged.
- **#140 quick wins:** the toast is a polite live region (`role=status`), buttons, links and fields get a keyboard focus
  ring (`chrome.css`), and the grey "mute" text is a little darker in light mode (`#6f7890`) and lighter in dark mode
  (`#8790a3`) for contrast.

Checked and left to the other branch: nomoney-d-144 only touches the Best bets heading and housekeeping, no overlap.
Left out: #431 (open PR #465, money wording decision), #494 (research outside the repo), #512 (adds new quote pulls
and a recorder; not a small add-on), #63 #64 #69 #72 #78 #148 #187 (large, or need Pete's call on design), the rest of
#140 (hold-to-buy and celebration changes alter the buy tap), and the other #112 items (paper test and hero estimate
sit near the sell path).

Tests: `t_nomoney_f.py` (source checks), `t_capmsg.py` (new $10-step wording).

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

### Look and feel (the makeover)
- CSS class names are global: `<main>` is marked `arrived` for 1.6 s after a screen change (never `fresh`, which is the small
  "Updated Ns ago" stamp: nowrap, small grey text). Reusing it made every new screen draw too wide for a moment (GitHub #52);
  `test_loadwidth.py` samples every frame after each tab switch.
- One motion system: rolling numbers with green/red flashes, staggered entrances, page fades (View Transitions),
  swipe left/right between tabs, sliding tab and segmented indicators, spring bottom sheets with drag-to-close,
  press feedback, a drawn-check "Bought" moment, haptics everywhere (`hap()`: in-app via `combo://haptic`, iOS 18
  Safari via the `<input switch>` trick), and `prefers-reduced-motion` respected.
- **Press feedback + haptic on every control, from one place** (makeover phase 1): anything matching `TAP` (buttons,
  links, `[onclick]`, chips, rows, labels, selects, switches, sliders) shrinks while pressed (`.prs`; rows and settings
  lines highlight instead) and ticks on tap via a global capture listener, so new controls get it for free. Tabs,
  chips, segments and switches tick as `selection`, the rest `light`; sliders tick per step. Distinct patterns:
  success = 2 ticks, warning = 2 slower, error = 3. A control's own `hap()` right after the tap folds into the same
  tick (no double buzz). Sheets tick on open/close and when a drag crosses the close threshold; pull-to-refresh ticks
  at its threshold. `test_motion.py` audits every screen: no visible clickable element may miss press + haptic.
  **Exception (#151, scrolling first):** on iPhones the tick is a see-through switch over each control (`.hsw`,
  method N), and a switch under the finger can stop iOS scrolling. So big scroll surfaces (`hswBig`: taller than
  64px, or wider than 70% of the screen unless a real button/chip/tab) get **no switch and no iOS tick** (the tap still
  works); their compact buttons/chips inside keep theirs. Switches and their controls have `touch-action:manipulation`,
  and while the finger scrolls (momentum included) `html.hswscr` makes switches `pointer-events:none` until 150 ms
  after the last scroll. The audit counts big cards/rows as exempt; `test_hsw.py` checks drags from them scroll.
  **Haptics on iOS (issue #60):** Pete's test on iOS 27.2.1 (Home Screen app): only G, H and I tick, i.e. only when the
  finger itself lands on a real `<input type=checkbox switch>`; every scripted click (A-F, J, K) does nothing. So the
  default (`HAPDEF = 'N'`) is **method N**: every tappable control (`HSWQ`: buttons, `[onclick]`, chips, rows)
  gets a see-through switch (`.hsw`, opacity .01, appearance none, tabindex -1, aria-hidden) as its **first child**,
  covering it; the control becomes `position:relative` through a zero-specificity rule while `html.hswon` is set. The
  tap flips that switch (the tick) and the same real click bubbles on to the control's own handler; nested controls
  paint above their row's switch; icons/chance lines inside a control let taps through (`.hsw~svg`, `.mline`); disabled
  controls hide theirs; a field appearing inside a control removes its switch (`hswFix`); the switches' change/input
  events never reach the app. Skipped (`HSWNO`/`HSWIN`): links (no tick: a switch would take their navigation and
  long-press menu), labels (their checkboxes carry `switch` themselves, method I), selects, sliders,
  text fields, scrub charts, sideways strips, the test card's other buttons. **Controls inside a sideways-scrolling strip get no switch either** (`HSWX`: the game page's tab row `.gtabs`, the scoreboard's `.pbt`, wide tables `.gtw`, the Settings index `.sidx`; GitHub #218): WebKit's switch grabs a drag that starts on it as a slide of its knob, so a row of tabs that each carried one couldn't be scrolled sideways on Pete's iPhone. They keep press feedback and their tap (no iOS tick); a new sideways strip must be added to `HSWX` (`test_gtabscroll` fails on any overflowing strip with switches inside). A MutationObserver adds them to new content
  (never two per control). Only on iPhones/iPads, not in the Pythonista app, and off with the Haptics switch or reduced
  motion (`hswSync`). `hap()` still tries the scripted switch for a pattern's extra ticks and for gestures with no tap
  (chart scrub, pull-to-refresh, sheet drag, tab swipe, slider steps): iOS 27 ignores those, so they stay silent there.
  Settings › Test haptics (`hapCard`, `HAPM`/`HT`) lists N first, marks G/H/I "Pete confirmed" and the scripted ones
  "did nothing on iOS 27", and asks whether every tap ticks now. Tests: `test_hsw.py` (Chromium and, where installed,
  WebKit; CI installs it), `test_haptics.py`, the iPhone audit in `test_motion.py`. The card's on/off switch is per phone (`cw_hapoff`); helper switches carry class `hapx`,
  test buttons `data-hapt` (N's also `data-hsw`).
- **Settings scrolls on an iPhone again (issue #281).**
  Pete (iOS 27.2.1, Home Screen app): swiping up or down on Settings was really bad. Cause: the Settings folds (#212,
  shipped in 2026.11.21.131) made every section header a full-width 56pt button (`.sfold`, about 360x56 at 390 wide),
  and the Mac line (`.smac`, 362x44) is one too. Real buttons count as compact in `hswBig` unless taller than 64px, so
  each got a see-through iOS switch (method N). With most sections folded (only Money and The Mac start open) those
  headers stack up: measured at 390x844 in WebKit and Chromium, 55-65% of a screen of Settings was see-through switch
  (Live and Build: at most ~24%, Results ~15%), and a switch under the finger can stop iOS scrolling (#151). Ruled out
  by measurement: no re-render while scrolling (Settings isn't in the refresh loop; 2 DOM mutations over a full scroll),
  no long tasks (p95 frame ~18 ms in both engines), the tab swipe and pull-to-refresh skip inputs and only act on a
  mostly sideways / at-the-top drag, native switches (`.tg`) and sliders cover 1-6% of a screen, no `touch-action`,
  `will-change` or blur layer specific to Settings.
  Fix: `.sfold` and `.smac` carry `data-hsw="0"` (already in `HSWNO`), so they get no switch: scrolling first, as in
  #151. They keep press feedback and their tap (fold/unfold, jump to The Mac); they no longer tick on iOS 27. Every small
  Settings control (chips, choice and stepper buttons, the Mac's buttons) keeps its switch. Settings at 390x844 is now at
  most ~11% switch (the league chips). UI only: no setting, save, money, buy/sell, Pause or cap code touched.
  Tests: `test_settings_scroll.py` (new; fails on the old code): folded and unfolded, a drag from every kind of Settings
  line (section header, Mac line, switch row, slider row, Let it ride, choice row, moved-to-Build row, combo-mix row, the
  Mac's facts and buttons) starts on the line itself, never on a switch or slider (WebKit and Chromium), and in Chromium
  (real touch events through CDP) scrolls ~the dragged 216px and changes no setting or fold; no screen of Settings is
  over 25% switch; header and Mac line still work on a tap; small controls keep their switches. `test_motion.py`'s
  iPhone audit counts `[data-hsw="0"]` controls as exempt scroll surfaces.
- **Makeover phase 2** (UI only; no buy/sell/panel logic touched):
  - **Games** shows one live card per game you have money on, combos **and** single bets, spreads and totals
    (`api_games` puts a single on its game's card by the game code, or gives it a card of its own). Card: league and
    clock (red live dot), your side ("YOURS") and theirs with the score, the chance (rolling, with a bar) and a chance
    line with a glowing end dot (the Mac's `ticks`, plus what the page saw itself in `S.gh`), and chips for the bets
    riding on it. When someone scores the card pulses green (your side) or red (theirs), the number bumps and the
    phone ticks (`scoreWatch`). Tap pushes the game page. Skeleton cards while loading. `renderGames` calls `scoreWatch(allG)` (every game, not the chip-filtered list), so score memory (`S.gsc`) keeps updating for cards a bet-type chip hides and switching chips never fires a stale scored pulse (display only).
    **Both teams and both scores on every card (issue #95, display only):** their row shows the full opponent name, else the
    short code on the score (`sc.opp_abbr`), else "Opponent" when only their score is known; a card with no opponent score
    (tennis/UFC on Kalshi's live data) shows no number, never a fake 0 (a real 0 shows). The server fills the leg/single
    `opp` from the score when no odds-book match names the other side (college hoops). `test_gamecard_opp.py` covers it.
  - **Charts you can scrub** (`wireScrubs` + a spec in `S.scr[name]`): the game page's chance chart (readout of time
    and chance) and the Results profit bars; a haptic tick per point, refreshes wait while a finger is down
    (`S.scrub`), a short tap can open the point.
  - **The Sold moment** (`soldSheet`): a successful cash-out tap (the reply starts with ✅) gets the drawn-check sheet
    with what came back, the profit and %, a "You paid / Got back" stub. A loss gets a calm grey version (dash
    instead of a check, light haptic). While the page is open, sales smart sell / auto cash-out made by themselves
    show the same card stamped "SOLD BY SMART SELL" (`api_live` now returns `sales`, read-only from the sell log;
    only sales made after the page opened; each once). If a sheet is already open it's a toast instead.
  - **Wins** (`liveMoments`, diffing two Live loads): a small win = confetti + toast; a **big hit** (profit ≥ $50, or
    ≥ $15 at 5×+) = a full-screen moment (`bigWin`): the payout rolls up, rings pulse, two confetti waves, a double
    success haptic; tap to close. Each win once (`S.momSeen`).
  - **Results**: "Profit by day / week" bars (Day = last 14 days with results, Week = last 12 weeks; remembered),
    drag across for a readout, tap a bar for that day's or week's bets in a sheet. Skeletons for Results and the
    Build panel; empty states point to Build. `test_makeover2.py` covers all of this.
    **Dated by when the money moved (issue #91, display only):** both bars group each settled bet by when the
    transaction actually happened — the cash-out sell for a bet cashed early, else Kalshi's settlement time, else the
    Mac's detection time (`settled`), and only as a last resort the game/slate date — not the NFL game date. The engine
    captures the last sell fill as `cashed_at` and the settlement time as `settled_at` in `_fetch_account`;
    `realized_buckets(a, st)` derives the day and the week from that one realized date in the Mac's local tz (the week
    is `sunday_of` that day, the same rounding `week_of` uses), so day and week can't land in different buckets.
    `api_results` buckets both the per-day `day` and the per-week grouping with it; the detail sheet shows the buy date
    and the cash-out/settlement date so the grouping explains itself. No bet, P/L or buy/sell/panel logic changed.
    `t_realdate.py` and `test_realdate.py` cover it.
    **Live > Settled cards carry the date too (issue #207, display only):** `mine_page` adds `done_at` to each settled combo
    view (`done_stamp` = `realized_ts`: cash-out sell, else Kalshi's settlement time, else the Mac's own `bets.settled`; None
    = no date shown, never a guess; pending = None). The card shows a small grey line under the picks ("Today",
    "Yesterday", "Sat Nov 21", year only when it isn't this one) in the phone's own time zone (`doneWord`, `.sdt`), and
    "Newest" sorts by it. Results' History rows already carry the day; settled singles on Live are open positions with no
    realized time, so they have none. Tests: `t_realdate.py`, `test_settled.py`.
- **Makeover phase 3** (UI only; no buy/sell/panel logic or thresholds touched): every remaining screen in the same
  motion system.
  - **Offline / reconnecting**: `api()` reports each answer to `netUp()`; a failed request or a dropped live link
    (`S.live_ok===false`, or the phone offline) for more than ~1.2 s brings up a calm pill under the header,
    "Reconnecting to your Mac · Updated 40s ago" (the stamp counts from the last good answer, `S.okAt`), which says
    "Back online" briefly when it returns. A screen with nothing to show yet gets an error card with **Try again**
    (`errCard`/`retry`) instead of an endless skeleton. Settings and What's working have their own skeletons.
  - **Header** tucks in once you scroll on a phone (`body.hc`, with hysteresis). **Pull to refresh** works on every
    tab: rubber band, a ring that fills, a tick at the threshold, a spin, then a check (`load(view, true)`).
  - **Safe areas** for the Home Screen app (side insets, bottom sheets clear the home indicator), **keyboard-aware
    sheets** (`visualViewport` → `--kb`, `kbSet()`; the sheet rides above the keyboard and the field stays in view),
    sheet content staggers in, a light backdrop blur.
  - **Settings**: Let it ride is a slider with five detents (a haptic tick per step, the name pops, dots follow;
    same `ride` value 0–4). Every slider's value pops as it moves; switches have a springier knob; "Saved" pops.
    Buttons that do something on the Mac report back on the button itself (`btnBusy`/`btnState`: spinner, then
    "✓ Done"/"✓ Sent" or "✕ Didn't work"), and **Update now asks first** (it restarts the watcher).
  - **Build**: board prices, panel stakes and combo chances roll with green/red flashes (`data-num`, `cent` format);
    picking a team pops; the slip bar slides in once; a fresh quote rises in with a bar draining over its 20 s (also
    on Live's idea Buy buttons and the slip's Buy); Buy anyway stays the yellow button; fold chevrons turn and
    sections rise in; leaving a panel bet out animates; the first Approve/Add tap arms the button (orange, "Tap again",
    a 4 s draining bar). Panel cards show a **tiny price line** (Kalshi price, or a combo's share of fair) from what
    this phone has seen in the last 36 h (`cw_pxh` in localStorage); it appears only with 2+ readings.
  - **Results**: KPIs roll, the edge bars grow in on arrival, What's working tabs crossfade (rows stagger) and it
    says "updated just now" (not "now ago").
  - **Morning recap streak** (`streakNote`): 2+ days up = a flame, "N days up in a row" and a dot per day (up to 7);
    one day up = a gentle "another good day starts a streak"; a down day shows nothing.
  - **Login page**: soft entrance (logo pops), press feedback, a haptic on every tap and on a Face ID failure.
  - **Light mode** fixes (`color-scheme`, a theme colour per scheme, warmer "You, on Kalshi" tag, softer shadows,
    visible switch track), and a fix for Settings › Accounts showing "Not connected" as a label.
  - `test_makeover3.py` covers all of this at phone (dark and light) and desktop sizes, plus the login page and a
    reduced-motion run.
- **Settings folds, jump chips, search and the Mac line (GitHub #212, UI only; no setting, switch, save or Mac action changed).**
  Every Settings section (`scard`, `watcher/spa/settings.js`) folds with a chevron: the header is one real button
  (`.sfold`, 56 pt, under `hswBig`'s 64 pt so it keeps its iOS tick) and the body is the same `.fold` grid as Live's
  sections, remembered per phone as `cw_fold_set_<id>` (`sOpen`/`sShow`/`sTog`; Money and The Mac start open, the rest
  folded). A folded card's badge (`sBadges`: "N of M on" switches, Watching/Off for Killer and Standing orders, the version
  on The Mac, Kalshi connected) updates on every change. The body stays in the page (hidden), so nothing re-renders to open
  it; a test that needs a folded control calls `sShow('<id>', true)` first. The chips (`.sidx` buttons, never links, so they
  get the haptic tick) jump to a section and open it: a sticky row under the header on a phone (`--toph`, kept by
  `sAfter`), the side index on a desktop. The search box (`sFind`, `S.sq`, the input keeps focus across redraws) filters
  rows (`.srow`, `.kv>div`, `.mixr`, `.sact`) by name and description across every section **in the DOM, without
  touching the saved folds** (`.set.sq` forces sections open; clearing restores them; "No settings match" when empty). The
  "The Mac · version X · up to date / update available" line (`macLine`) sits under the title and opens The Mac. Test:
  `test_settingsfold`.
- **Small no-money UI wins (#404 #405 #406 #408 #353 #368 #402 #403 #275; presentation only, nothing in buying, selling, sizing
  or the order paths changed).** Touches Results, Build, Live, Long shots, Overlap and the Closed-bet page.
  - **#404 Comebacks header** is a real `<button class="cbh">` with a keyboard focus ring, `aria-expanded` and a one-shot open
    animation (`cbin`, `cbchev`); `cbTog()` puts focus back on the header after the redraw.
  - **#405 Tappable rows:** Results history rows (`.hrow2`) are `role=button` with a tab stop; Enter and Space work (a global
    handler in `smallwins.js` for any `[role=button][tabindex]` that is not a real button). The Build "Skipped" card is no
    longer a button wrapped around a button: the card opens the detail and "Tap for a fresh price" is its own 44px button
    (`.prbtn`).
  - **#406 Closed bet:** a network error or malformed answer shows "Couldn't load that bet" with Try again; "We can't find
    that bet" shows only when the server says `found:false`. The retry area keeps its height so the page does not jump.
  - **#408 Inline handlers:** game, combo and pick ids are passed through `data-t` / `data-ev` and read with `this.dataset`, not
    interpolated into `onclick` strings (`pToggle` and `pStakeSheet` ids were left alone). `onclick` stays because the press and
    haptic layers key off `[onclick]`.
  - **#402 #403 Reprice feedback:** `pReprice` no longer fires a haptic or toast after the await. A failed or unreachable
    reprice shows inline on the card (`pRepFail`: "Check Kalshi", "Paused", "Just priced", or "Couldn't get a fresh price",
    each ending "Nothing was bought."), and a later success replaces it. Only `panel_reprice` is called.
  - **#353 (client half only):** a long-shot price failure shows an inline `.lsfail` reason instead of a toast, and an unknown
    outcome (`res.check`) keeps saying "Check Kalshi" across Build refreshes in this page (`S.lsChecked`); display state
    only. Skipped: carrying the unknown-outcome state from the server, because it touches the buy path and rule 8.
  - **#368 Overlap:** "Add anyway" keeps its width (`min-width`) and the list re-renders with a FLIP slide
    (`flipSnap`/`flipPlay`) instead of jumping; the error haptic after the await is gone.
  - **#275:** a "bad" idea answer shakes once (`shk`, one-shot); reduced-motion turns every new animation off.
  - Files: `watcher/spa/smallwins.js`, `smallwins.css` (new, in `MANIFEST.json`), `results.js`, `build.js`, `combo.js`, `games.js`,
    `game.js`, `ideas.js`, `live.js`, `longshots.js`, `overlap.js`. Tests: `test_smallwins_ui.py` (dark and light at 390x844:
    roles, keyboard, focus ring, one-shot animations, failure feedback, retry, no JS errors, no sideways scroll);
    `test_reprice_ui`, `test_comeback_ui`, `test_closed_ui`, `test_overlap_ui`, `test_longshots_ui` still pass.
- Next makeover work (Kalshi-style game page drill-down, shareable result card, more charts): `ROADMAP.md` and issue #12.
- **Tickers and ids travel as data, not as code, in tap handlers (#247, part of #408).** Buttons in the web app used to paste
  a ticker or id straight into the JavaScript of their `onclick` (`ssPrice('${x.t}',this)`). Even with `esc()` that is not
  safe: the browser decodes `&#39;` back to `'` before it runs the handler, so a ticker holding a quote could end the string
  and run code. Now each such button carries the value in a `data-*` attribute (escaped with `esc()`) and the handler reads
  `this.dataset.<name>` when tapped. The handler stays inline on purpose (not a document-level listener):
  `event.stopPropagation()` and bubbling work exactly as before. Same actions, endpoints and guards; nothing about buying,
  selling, Pause or rule 8 changed. Converted: `sell_single.js` (Sell sheet buttons), `build.js` (panel Skip/amount, Buy
  straight in rows, slip bar and slip card, Flip a team), `build_cards.js` (singles card), `combo.js` (Hedge/Ask/Sell),
  `game.js` (Buy a team), `ideas.js` (price/buy/pass/not now/dismiss/open), `longshots.js` (quote/buy), `live.js` (cash-out,
  smart-sell chip, row open, Hedge sheet, Cash out sheet; NOT the Decision cards at `live.js` lines 97-103, whose Keep, Cash
  out, Hedge and Ask buttons still paste the ticker into an inline `onclick`), `access.js` (copy link). Still inline (not converted, no change in this release): `overlap.js` line 15 (Add anyway), `pick(...)`
  in `build.js`, `openCombo`/`openGame`/results/overlap handlers, and `game.js` line 35. Test: `test_onclick_data_ui.py`
  renders each of these with a ticker holding a quote, angle brackets and an ampersand, taps every button and checks the
  handler got the exact string, nothing ran as code and the onclick text never contains the ticker; plus a source check that
  converted handlers stay converted.

#### UI polish batch 2 (issues #436, #454, #455, #437, #440, #281)

- **44px tap targets (#436, #454):** one rule in `app.css` gives `.dbtns .btn` (Pass / Buying / Cash out / Hedge), `.sheet .btn`
  (Done, Copy code, Copy address, closed-bet Try again), `.srow .btn` (Settings rows such as Secure address › Try again),
  `.empty .btn` (the "Couldn't load this screen" Try again) and `.sbgo .btn` a `min-height:44px`.
- **Screen readers (#455, #437):** every `<span class="spin">` is `aria-hidden`; the disabled "Buying…" buttons carry `aria-busy`.
  The shared sheet (`#sheet`) is now `role="dialog" aria-modal="true"` and `modal()` names it from its first `<h3>`.
  The one-time log-access code sheet keeps its short wording; its button row just gets a little breathing room.
- **Best bets wording (#440):** `exitWhen` reads "about 41 min from now" (minutes from now, not minutes into the game).
- **Settings scroll (#281, partial, not confirmed on a device):** range sliders get `touch-action:pan-y` so a vertical swipe that
  starts on a slider scrolls the page. The other suspects were checked and are already fine: the swipe-between-tabs, pull-to-refresh
  and scroll listeners are all passive, and Settings has no backdrop blur. #281 stays open until Pete says it feels right.
- **Tests:** new page test `test_polish2_ui.py` (phone size, dark and light: heights, aria, dialog role, wording, slider
  touch-action); `test_bestbets.py` expects the new wording.
- **Dev Mac log access hardening (#528, #380, #378).** `log_db_connect` sets `SQLITE_LIMIT_COLUMN` to `LOG_DB_COLUMNS_MAX` (100), so a result
  with more columns is refused ("too many columns", a plain 400) before a huge row is built (`t_logs_db.py`). In `log_answer` a line over
  `LOG_LINE_HUGE` (20,000 chars) becomes `[line too long]` before scrubbing (`t_logs_caps.py`); lowering `LOG_RATE` to 10 a minute waits on
  measuring the real Mac. Turning log reading off and "New code" ask in the app's bottom sheet (`modal()`), not `confirm()` (`test_logaccess_ui.py`).

**Release 142: Polish C: real-offer switch wording, calm error box, error buzz on iPhone (issues #542 #545).**

Display and wording only: no buy, sell, sizing or setting behaviour changes.

- **#542 Real-offer switch wording** (`watcher/spa/settings.js`, CLAUDE.md "Switch off" bullet). The "Off" text now says the switch
  covers every sale it lists: take profit, lock-in, smart sell, plan sales and the guarded stop-loss. Each sells only on a real
  offer already in hand. The code is unchanged (the stricter behaviour stays, as CLAUDE.md says is deliberate); only the words
  were wrong. If Pete would rather lock-in and stop-loss keep asking when the switch is off, that is a scope change for him to
  decide.
- **#545 Error box fades in once** (`paintErr` in `common.js`, `.berr.still` in `app.css`). A repaint rebuilds the box, so it used
  to fade in again each time. It now remembers it was shown and is rebuilt already settled; a new failure still fades in.
- **#545 Error buzz on iPhone** (`hap`/`hapOwed` in `haptics.js`, tap listener in `common.js`). iPhone ignores a buzz that comes
  after an await. On an iPhone, `hap('error')` outside a tap now leaves an 8 second note, and the next real tap plays the error
  pattern inside itself (once). The inline box and toast still show the reason at once. Not verifiable on a real phone here.
- **Already done, nothing added:** #213 and #196 (batch E, PR #535), #195 and #518 items 1 to 3 (PR #547). #518 item 4 (a single's
  break episode never closed) is #316 item 1 and belongs with the money-path work.

Tests: `test_polish_c_ui.py` (phone, dark and light).


#### Polish E: no double refresh after an incomplete account read (issue #457)

**Section:** every screen that refreshes when money moves

Display refresh only: nothing about buying, selling, sizing or balances changes.

- **#457 (double-stamp half):** when an account read left a combo out (its legs couldn't be read) and a position or the
  balance really changed, screens were told to refresh. The very next complete read then saw the same change against its older
  copy and told them to refresh again. Now that second read stays quiet when only the already-announced money change differs and
  no combo changed (`money_note`, `nfl_combo_planner.py`). The no-id failed-sale key half was already fixed in #523.
- **Already done on develop, no change here:** #435 (`pReprice` restores focus and announces via `#repLive`), #438 (Comebacks
  panel slides closed), #439 (Add anyway spinner and "Showing..."), #456 (Buy button keeps its width, polish-b / #557),
  #414 (Best bets, Single games and Buy-lines already drop any market Pete holds, just bought or has an unclear order on, via
  `held_markets()`, #419). Only a combo card that happens to include a held single stays listed; that is a different bet.
- No screenshots: this PR has no visible change.

#### Log access batch E: one-paste setup for the dev Mac (display and tooling only)

**Section:** Settings › This Mac › "Let the dev Mac read logs"; `tools/read_prod_logs.py`

Nothing about buying, selling, sizing or any number the app tunes changed. Log access stays read-only.

- **#379:** the one-time code sheet has a **Copy setup command** button. It copies one Terminal line that saves the address and
  the code in the dev Mac's keychain (under the names `read_prod_logs.py` already reads), then prints a hint. The line is built in the page
  from what is on screen and goes only to the clipboard (never sent, logged or stored); its leading space keeps it out of shell history where that is on.
  `tools/read_prod_logs.py --problems` is a one-word grep for `refused|check|failed|held|Traceback`.
  Tests: `test_logaccess_ui.py` (button, command shape, quote escaping, 44px, light and dark), `t_logs_problems.py`.
- **Already done on develop, no change here:** #528 (result column limit, `LOG_DB_COLUMNS_MAX`), #378 (app sheet instead of `confirm()`
  in `logaccess.js`), #380 (long-line cut to "[line too long]" and the under-1-second worst-case assertion in `t_logs_caps.py`).
  PR #532. `LOG_RATE` stays at 30/min until a real-Mac measurement says otherwise.

#### Housekeeping pass (#544, #542, #433, #478, #559)

No product behaviour changed.
  - Already on develop, nothing built: #544 (CLAUDE.md hard rule 9 already points at `docs/LOG_ACCESS.md` and the tool; one description of the rules), #542 (Settings wording names every sale the switch covers; CLAUDE.md folded it in release 142), #433 (signal_shadow DDL once per open database, PR #534), #478 (PR #546).
  - Test added (`t_push_gate`): a held Buy-idea push goes out at the end of a real `panel_collect` pass, once, and only after Smart Buy's verdict is written.
  - `t_orderbook` "caps at the whole contracts on sale" passes on develop. It reads the watcher's source from `wtest/combo_watcher.py`, which only `tests/run_checks.sh` sets up; run on its own outside that folder it reads an empty string and fails. Not a code bug.

## Kalshi API watch (GitHub issue #82)

- `.github/workflows/kalshi-api-watch.yml` runs on GitHub (not the Mac) every 6 hours and runs `tools/kalshi_feed_watch.py`, which reads Kalshi's API changelog RSS feed (`docs.kalshi.com/changelog/rss.xml`) and opens one issue per new entry from the last 14 days (max 5 a run, deduped by the feed id in the body, open or closed), labelled `kalshi-api-change`; two tiers: a removal/deprecation word (deprecat/remov/no longer/sunset/migrat/410...) AND an app area (orders, portfolio, RFQ/quotes, order book, market fields, signing, rate limit, websocket...) in the title/description gets `breaking` + an "ACTION LIKELY NEEDED" first line; everything else is filed as a plain "FYI" issue (2 of the 15 entries at launch were breaking). It never touches `wip:*` labels.
- **Alerts appear as GitHub issues**: GitHub emails/notifies Pete (the repo owner) for each one. A dead feed exits quietly; after 4 failed runs in a row it opens one "Kalshi API watch is failing" issue (count kept in the `kalshi-watch-failures` label's description). Try it with `python3 tools/kalshi_feed_watch.py --dry-run` (prints, changes nothing).
- Feed text is untrusted: stripped to plain text, trimmed, fenced, never run. Permissions are only `contents: read` + `issues: write`. Tested by `tests/suite/t_kalshi_feed_watch.py`. Scheduled runs start only once the file is on `main`.

## Open items

All planned work that isn't built yet (what it's waiting on, and the suggested order) is in **`ROADMAP.md`**.
Read it before starting new work, and keep it current: when something ships, describe it here and remove it there.

## Code map (where to look)

Engine: Smart Buy evidence `sb_universe_stash`, `smart_buy_universe`, `smart_buy_backfill`, `sb_paper_build`,
`sb_paper_leagues`, `_sb_early`, `_sb_game`; self-tuning `KNOBS`, `knob_view`, `knob_tune`, `knob_live_value`,
`knob_brake_pass`, `knob_sale_expect`, `_replay_real`; `panel_collect`, `build_panel`, `choose_panel`, `panel_pass`, `panel_exec`, `panel_approve`, `panel_add`,
`prune_drafts`, `panel_rebuild`/`rebuild_status`/`panel_look_now`, `panel_settle`, `panel_record`, `adjust_cutoffs`, `combo_cutoff`, `lab_pass`, `lab_ticks`,
`_replay`/`sim_exit`, `smart_tune`/`smart_params`, `analytics`, `take_profit_reason`, `auto_sell_now`,
`single_sell_reason`, `smart_sell_singles`, `open_singles`, `live_view`, `record_view`, `mine_page`,
`fetch_account`/`_fetch_account`, `kalshi_send` (records app buys via `note_app_order`), `get_offer`,
`accept_offer`, `add_own_combo`, `set_league`, `LEAGUES`/`SPORTS`/`SPORT_PREFIX`.
Watcher: `shadow_loop`, `quick_rounds`, `panel_loop`, `rebuild_loop`, `update_loop`/`update_if_newer`/`repo_now`/`repo_sha`, `spa_assemble`/`spa_fetch`/`spa_swap`/`spa_repair`, `start_hub`,
`webapp_main` (`api_live`, `api_build`, `api_act`, `api_panel`, `api_results`, `api_game`), `mac_settings`,
`tailscale_clis`/`tailscale_env`/`tailscale_run`/`tailscale_status`/`tailscale_https`/`https_loop` (secure address: tries
every Tailscale CLI with a launchd-safe env; "signed out" only when BackendState is NeedsLogin; retries every 5 min until on), `push`/`web_push`
(every ntfy alert also goes to web push unless `web=False` or a topic is given; the Pi has no subscribers so it stays alerts-only). SPA (in `watcher/spa/`): `renderLive`/`heroLive`, `renderBuild`, `renderResults`/`anBlock`, `renderSettings`,
`afterPaint` (number rolls, stagger, indicators), `go`, `modal`, `okSheet`, `toast`, `hap`.
Tools and docs: `tools/exit_replay.py` (read-only early-exit value test, `docs/EXIT_REPLAY.md`; see "Early-exit value test" under
Fair prices and data), `tools/read_prod_logs.py` (the dev Mac's client for the production Mac's logs; keychain `nfl-combo-logs-url` /
`nfl-combo-logs-token`; `docs/LOG_ACCESS.md`), `watcher/spa/smallwins.js` / `smallwins.css` (small UI wins, keyboard handler for
`[role=button]`, one-shot animations), `watcher/spa/logaccess.js` (the Settings › This Mac "Let the dev Mac read logs" row).
**Log access for the dev Mac (#377; hard rule 9).** The watcher hub answers `GET /api/logs?source=console|autosell&since=&limit=`
with a redacted tail of `watcher.log` or `combo_autosell_log.jsonl` plus a status line (versions, uptime, Pause, role, auto
cash-out on/off). Off by default; Settings › This Mac › "Let the dev Mac read logs" (only on the Mac itself, `mac_settings` action
`logaccess` → `log_access_set`) makes a `secrets.token_urlsafe(32)` code shown once and stores only its SHA-256 in `watcher.json`
(`log_access`). Gates in order: on + tailnet only (`log_client_ok`: 100.64/10, fd7a:115c:a1e0::/48, the Mac itself, Tailscale serve
with a user; LAN and Funnel refused) → 404; `LogGate` 30/min per client, 5 wrong codes per client / 30 overall per 10 min → 429;
Bearer only, `hmac.compare_digest` on the hash → 401; bad params → 400; any read or redaction error, or a live secret surviving
(`LogLeak` tripwire) → 503 with an empty body. POST → 405 with `Allow: GET` while on, 404 while off. Caps: 200 lines default, 500
max, 200 KB, last 1.5 MB of a file, 2000 chars a line. Redaction (`log_redact`, `log_fields`; control and zero-width characters
stripped first, patterns bounded against huge lines): live secret values (and their URL/JSON forms), PEM blocks (any case), auth
headers, JWTs, the `cw` cookie, sensitive `key=value`/JSON pairs, non-allowlisted URL hosts, emails, `*.ts.net`, IPs, UUIDs, home
paths, long random strings, balance/pot amounts; autosell records are field-allowlisted (`LOG_FIELDS`). Tickers and per-trade amounts
are kept. It never takes a lock and never touches a money path; Pause, the Pi and rule 8 are unaffected. Tests: `t_logs_redact.py`,
`t_logs_failclosed.py`, `t_logs_auth.py`, `t_logs_readonly.py`, `t_logs_caps.py`, `t_logs_allowlist.py`, `t_logs_default_off.py`.
