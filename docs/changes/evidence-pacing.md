# Evidence pacing: new settled results pace the learning, not the clock

**Section:** Full auto, exit tuner, Smart Buy, panel edge bars, smart sell more

Pete: "even the one per week rule is dumb". Calendar and clock pacing is replaced by evidence pacing (issue #1173). A recurring look now waits for new settled results, and each fixed edge bar is its base plus a premium that shrinks as pooled settled evidence grows. Never binary.

The bar. `epc_bar(base, league, origin)` is `base + 0.5 * (base - origin) / sqrt(n + 1)`, never below the base and never over 1.5 times it (measured from `origin`, 0 for a chance or edge, 1.0 for a profit multiple). n is the settled Smart Buy results in the learning window: the league's own plus a quarter of every other league's. Today's constant is the base, so a thin record is never given a looser bar than before. Applies to `SB_WIN_MIN`, `SB_ROUTE_EXIT`, `SB_EV_MIN` (`sb_bars`, `smart_buy_ok`, the stage-2 gate), `SINGLE_MIN_EDGE` (`single_min_edge`, the panel, ideas and the watcher), `LINE_MIN_EDGE`'s start (`line_start_bar`; a bar learned from 30+ settled games is untouched), `MORE_FLOOR` (`more_floor`, from 1.0) and `MORE_CHECKS_MIN` (`more_checks_min`, never under 3).

The pacing. `epc_gate` lets a look run once `EPC_*_NEW` new settled results have come in, behind a short CPU throttle. Smart Buy's learner (was hourly) looks after any new result, at most every 10 minutes. The exit tuner (was weekly, daily retry) runs after 20 new results, never more often than every 30 minutes, and a cut-short or failed run retries after an hour. Autopilot's 24-hour step valve (`AP_DAY_MAX`, `AP_LOOSE_DAY_MAX`) counts steps among the last 20 settled full-auto bets instead of the last 24 hours. The paper book's two bets a game becomes two plus one per 100 settled paper results, at most four (paper only).

Left alone on purpose: `MORE_CAP_DEFAULT` (a daily cap, one of the safety floors). Never touched: Pete's outer limits, every daily cap, Pause, the loss and streak limits, the brake, fail-closed reads, a fresh score, in play, a two-sided book, the cost floor and every 429 / rate-limit backoff. An unreadable evidence count means the old number or the old clock.

Kill switch: `evidence_pacing_off` (Settings, default False = on; True, junk or an unreadable settings file = every number and clock above is exactly as before). Registered in the CFG defaults, `SHARED_KEYS`, `WATCHER_SYNCED` (engine and `combo_watcher.py`), the phone `switch()` and `settings.js`.

Tests: `t_evidence_pacing.py` (the switch and its registration, the bar's shape, the gate, every site, the safety-floor scans, mutants). Six older tests that assert the fixed numbers (`t_autopilot_evidence_pacing`, `t_autopilot_stake`, `t_bestbets` and the ones listed in the PR) now run with the switch off.

ROADMAP: none
