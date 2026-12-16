# Kalshi API watch, open items and code map

_Moved verbatim from `CLAUDE.md` (the product section). Where to look in the code. Index: `CLAUDE.md`._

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

**Post-192 follow-up (refused-offer tolerance evidence).** Default-ON record change: `refused_offer` rows for loss cuts and taps no longer score the 2/4/8% tolerances (`would_2/4/8` = 0), and a new `tolerated` column (added by the `_rfo_table` migration) marks a row recorded for a sale the live tolerance took (`tolerated=1`). `rtl_refresh` and the hourly gate note leave tolerated rows out, so the gate never reads its own sales as evidence; they stay in the table for reporting. `refused_tol_live` stays default OFF. `refused_tol_budget.json` is git-ignored.
- **Results never errors while an older copy exists (resfix; serving and screen only, no money path).** `api_results` now serves a copy older than 15 minutes (labelled stale with its age) while the rebuild runs, instead of the building error. With no copy ever, the first look waits up to 20 s (under the page's 25 s read limit) and then answers `warming: true`; the page shows a quiet "Getting your results ready" note and asks again every 3 s (up to 14 times), reads only, no timers on POSTs. An old copy older than 15 min says "Updating... showing results from N ago"; quiet retries for an old copy went from 4 to 10. The background loop also refreshes Results about every 10 minutes with nobody looking (one rebuild, bounded; a failed one waits the full gap). The rebuild still holds the account lock through the Kalshi read: left as is (changing it risks the money path). Tests: `test_results_warming.py`, `test_results_stale.py`, `test_results_wording_822.py`.

**Live scenes (display only).** `watcher/spa/scenes.js` and `scenes.css` (listed in `MANIFEST.json`) draw a hockey rink (power play, 5v4/5v3, penalty countdown, attacking-zone shimmer, goal horn) and a basketball half court (run meter, clutch glow) on the game page; `game.js` only calls `Scenes.sceneStrip`. The football field polish is in `field.css`. Hockey data is not on the scoreboard, so `hockey_scene()` in `nfl_combo_planner.py` reads the ESPN NHL summary (own cache, fail-closed, no Kalshi calls) and `api_game` returns it as `scene`. The man count and timer show only when the penalty list fully explains them (never in OT); anything murky shows just "Power play". Basketball run and clutch come from recorded score changes plus the scoreboard clock (margin 5 or less, Q4/OT/H2, under 5:00). No baseball (the app has no MLB feed) and no soccer scene yet; never fake a field the feed lacks. Tests: `t_hockeyscene.py`, `t_scenes_logic.py`, `test_scenes.py`.

- Trade ticker (display only): `A.trade_ticker` reads sell_log, manual_buys and bets into plain-English rows (no dollars, no balances); GET `/app/api/ticker` serves it; `watcher/spa/ticker.js` draws the global strip (`#tkr`) and the game page "Activity" list. No order call lives in ticker.js. The game page now puts the live field first; the pinned Buy buttons still open the Buy straight sheet (`singlequote` then `singlebuy` -> `A.single_buy_quote` / `A.single_buy`).

**Nightly pool analysis (#1238; money path untouched).** `pa_start`/`pa_tick`/`pa_run` in the engine, started from the watcher beside `sp_start`. Runs `tools/pool_analyze.py` as a niced `python -I` subprocess once per UTC day (after 09:00 UTC plus a per-day jitter, 3 tries/day, 3h apart) on the ONE install with `pool_analysis_host` literally True (default false). Gates, fail closed: `pool_analysis_off` (tri-state via `kill_allows`), `sp_on()`, not the Pi, tool/key in `combo_sharedpool.json` (`analysis_tool` named `pool_analyze.py`, `analysis_key` mode 600; both absolute, regular files, no links), `fcntl.flock` on `combo_sharedpool/analysis.lock`, and `SP_RUN["lock"]` (shared with `sp_tick` so git never runs twice in the pool folder). Only the `RESULT` counts lines are parsed; the state file `analysis_state.json` and the one console line hold counts only. The kept pack is re-verified by `sp_import_pack` (signature, pinned key). It does not touch `sp_pooled_verdict`, `sp_skip_cells` or `cell_table`. Read-only report: `tools/pool_status.py`. Test: `t_pool_nightly.py`. Hardening (#1244): `_pa_tool_ok` (owner, no group/other write on tool or folder, outside the pool), `_pa_env` (minimal env), `_pa_spawn` (own session, killpg on timeout), a run is done only when `sp_import_pack` accepts the pack, and `pool_analyze.MAX_AGE_DAYS = 14` drops an install's stale newest cells file.
