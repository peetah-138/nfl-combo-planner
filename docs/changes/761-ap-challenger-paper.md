# Autopilot champion/challenger on paper (record only)

**Section:** "Autopilot" (the Lessons card, `AP_REG`, `ap_gate`)

Plain English: real bets are few, so autopilot learns slowly from them. This adds a paper-only second opinion. For every autopilot setting (bars, Smart Buy level, per-game share, open-bet limit, budget share, stake size, cap use) the app also asks, every 6 hours, "what would one step tighter, and one step looser, have earned?" on the same settled bets the gate already reads, and saves the answer per day. Nothing is bought, sold or changed by it.

**How it works.** `ap_chal_pass(st, now)` is called once from `fal_tick` (after the planner, before the timing proposal). It replays each registered setting's loader (`AP_REG[rec]["load"]`), takes the tighter and looser neighbours from `_fal_moves` (the same one-step neighbours the stepper uses, inside the fixed bounds), and sums `_fal_ds` (dollars after fees, for the bets whose decision differs) per panel day. Variants are mechanical neighbours chosen without looking at results, so no selection bias. Unsettled bets (`d` None) and non-finite numbers are skipped.

**Table `ap_chal`** (history file, own table, created `if not exists`): `day, rec, key, variant (tighter|looser), val, base, n, diff_n, net, staked, at`, primary key `(day, rec, key, variant)`. `net` is hypothetical dollars after fees versus today's setting.

**Bounds.** One pass at most every 6 h (`APC["every"]`). Days within `APC["settle_days"]` (3) are rewritten as late results arrive; older days are written once and kept. Rows older than `APC["keep_days"]` (60) are pruned, and a hard cap `APC["max_rows"]` (20,000) deletes oldest first. Every error is swallowed and logged with `console_note`; no history file means a quiet zero.

**Where it shows.** `ap_chal_view()` (read-only, never raises) gives the full-auto card one line: "On paper, the last 30 days, against today's setting (dollars after fees): ... For reading only: nothing uses it to decide yet." A setting shows a number only with `APC["show_n"]` (5) differing bets. `fal_view` carries it as `chal`; `faLessons` in `watcher/spa/fullauto.js` draws it. The raw rows are readable from the dev Mac with `tools/read_prod_logs.py --source db --table ap_chal` (read-only SELECT, docs/LOG_ACCESS.md).

**What it never touches.** `ap_gate`, `_fal_plan`, `_fal_apply`, `fal_filter`, the stepper, any buy or sell, sizing, Pause, caps, rule 8, the Pi. It writes only `ap_chal`. Proof: `t_ap_chal.py` parses the engine and fails if any function other than `ap_chal_rows`, `ap_chal_pass`, `ap_chal_view`, `_apc_table`, `fal_tick` (the one write call) and `fal_view` (the display read) mentions the data.

**How a later PR would feed it to `ap_gate` (not done here; needs Pete's explicit opt-in).** Use only rows written after this PR landed (they are real out-of-sample: written at the time, never refit). Add them to the same `_fal_ds` / `knob_evidence` stream as extra evidence, with the same `min_n`, the same older-70% / newest-30% rule and the same bootstrap low end above zero, behind a switch that defaults off. Stricter-only to begin with: a challenger record that disagrees (enough bets, net below zero) can veto a step, and nothing lowers the bar for a loosening. Test that thin or disagreeing evidence still means no step.

Tests: `tests/suite/t_ap_chal.py` (rows and numbers, unsettled skipped, live state unchanged, throttle, idempotent, recent days rewritten, old days frozen, view wording and minimum, age prune and row cap, errors swallowed, isolation scan).

ROADMAP: adds "Autopilot challenger evidence into ap_gate: waits on a few weeks of ap_chal rows and Pete's opt-in; stricter-only first"
