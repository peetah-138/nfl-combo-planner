# Early-cut shadow recorder and report (issue #188)

**Section:** Selling (loss cut), next to the state-aware loss-cut shadow (#924/#926)

Measure only. Pete's question: should the fixed "half the game must be played" clock (`SL_DEFAULT["prog"]` 0.50, and the second floor
`MORE_PROG_MIN` 0.50 for smart-sell-more singles) exist at all, or should full auto decide from the game state? This PR adds the data and the
yardstick; it changes no sell decision, flips no flag, and loosens nothing (the five loss guards stay tighten-only behind `lg265_loosen_ok`, #265).

**Recorder (engine).** `stop_loss_leg` already returns `(False, "too early in the game")` when the clock is the thing holding a pick. At exactly
that branch it now calls `_ecs_note(...)` first, which queues one row in memory when every other guard passed (fresh in-play score, not at a
break, under `SL_UNDER`, at least the drop below its pregame chance): game, league, share of the game left, lead, the live model's chance
(same calibrated chain as `lcs_collect`, game-winner picks in `LIVE_MODEL` only), the price, the clock floor that held it (so a `MORE_PROG_MIN`
hold is visible), the held two-sided book if one is already in `BOOK_DEPTH` (never fetched), and a would-cut flag (model at least 2 cents under
the net price). The answer `stop_loss_leg` returns is unchanged. `_ecs_note` has its own try/except, makes no network, file or database call,
and is bounded: one row per pick per 15 minutes (`ECS["gap"]`), queue 300, table 5000 rows / 60 days. Kill switch for tests: `ECS["on"]`.
The sale follow-up pass (next to `lcs_resolve`) calls `ecs_tick`, which writes the queue to the new `early_cut_shadow` table, prunes it, and
fills `leg_out` (did the pick win) from the same public Kalshi results read `lcs_resolve` already makes there (at most 100 markets). Nothing
reads the table to decide anything. Rows are pick-level: for a combo leg the result is that leg's, so combo rows are a proxy for the leg, not the bet.

**Report.** `tools/early_cut_report.py --db ~/combowatch/combo_history.db`: read-only (`mode=ro`), no network, cents/counts/fractions only.
Replays "cut early when the model says the pick is worth 2+ cents less than the net bid" against holding to the end, net of Kalshi's fee, on
rows with a two-sided book within `LIVE_SPREAD`; no book or a wide one is counted and skipped. Applies the shared evidence gate shape (oldest
70% gain with t >= 2 on 10+ rows, newest 30% gain on 3+ rows, seeded bootstrap 5th percentile above 0, 20+ would-cut rows overall). Also counts
`knob_shadow` "would have loosened" rows for `sl_prog` / `sl_drop` and how many had a positive logged gain and holdout. RESULT lines:
`early_cut_counts`, `early_cut_h1`, `early_cut_verdict` (COLLECTING | QUALIFIES | FAILS). Starts COLLECTING: no rows exist until this ships.

Tests: `t_early_cut_report.py` (replay, gate, knob summary, read-only file run, recorder never changes the returned answer, never raises,
no network, bounded, follow-up pass). No version bump.

ROADMAP: none
