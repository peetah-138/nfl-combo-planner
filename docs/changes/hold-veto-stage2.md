# Hold-veto Stage 2: the chooser's HOLD can stop a rule's smart sell or loss cut (graduated, evidence-gated)

**Section:** Selling / chooser

Stage 1 (hold_veto_shadow) measured, per rule, what holding would have earned against what the rule's sale banked. Stage 2 uses that evidence live. It only SUPPRESSES a sale; it adds no order path.

**What it does.** When a rule (`smart`, `checkpoint`, `cut loss`) wants to sell a position, `hvl_review` asks the state-aware chooser. If the chooser itself says HOLD, HOLD beats the sale by more than a hurdle, the position is in the share, and every floor passes, the sale is skipped (a "veto"). Anything else leaves the rule's sale exactly as before. Pete's stop-loss, take profit, lock in, plan and full-slate sales are never reviewed.

**Lock-in is weighed, not binary.** Hurdle = the chooser's edge + 0.5 x (profit the sale banks) x (chance holding loses it). A cut banks no profit, so it needs only the margin. A sure bet adds almost nothing; a toss-up on a big banked profit needs a bigger margin.

**Graduated share (percent only, no dollars).** Per rule, pooled across leagues: 0% with fewer than 20 saved episodes, P(holding wins) under 0.6, or a non-positive mean. Otherwise the chooser's own ramp (10% start, 50% cap), with back-down halving from real vetoes that lost. A league whose own strict Stage 1 gate verdict is QUALIFIES gets 100% (halved per back-down). Stable nested hash buckets (own salt) so a position stays in or out. Refreshed hourly from the tick; stale (6h), unreadable or switch off is 0%.

**Protected rules are never hidden.** `exit_policy` returns only the lowest-bar label, so take profit or lock in can sit behind a smart/checkpoint/cut-loss label. Before ANY veto (Stage 1 `chooser_grad_overrule` and Stage 2), `protected_rule_fires` re-runs `exit_policy` with smart sell off; if take profit or lock in would fire on its own (or anything is unreadable), the rule's sale stands.

**Fail closed.** The review is memory only. It needs: Full auto on, not the backup role, not hedged, the position in the share, at least one leg live on a fresh score, no leg decided-but-unsettled, a fresh (under 60s, from the cache, never fetched) two-sided book on every leg, the chooser's shrunk (not raw) chance, a real fresh offer, Full auto's act-time limits (Pause, daily cap, brake) and room in the shared weekly trial budget. Any error means the rule sells.

**Switch.** `hold_veto_live` (default on, strict read, in SHARED_KEYS and the watcher's synced lists). It also needs `hold_veto`, `chooser_shadow` and `chooser_graduated`. Evidence-gated, so on means 0% until the saved rows earn a share.

**Shared budget.** A veto goes through `chooser_grad_veto_note`: it is recorded as an acted HOLD row (source explore), charged to the weekly trial budget (15% of the daily cap, max 10 acts) and counted at once. Those rows also drive back-down.

**Assumptions to review.**
- Pooled across leagues; floors of 20 episodes and P >= 0.6 with a positive mean; cap 50% below the gate; 100% only where a league's strict gate qualifies.
- `lock_w` = 0.5.
- Stage 2 shares the exploration trial budget and act cap.
- Acted explore veto rows (exploration and Stage 2 are not distinguishable in the table) feed back-down.
- Selection effect: a vetoed position stops producing shadow rows for that sale, so ongoing evidence comes from the acted veto rows.
- The `chooser_recheck` checks are duplicated in `hvl_review`, not refactored.
- Naming `hvl_*` keeps the Stage 1 source scans (SELL_FUNCS stay free of hold_veto names). `t_hold_veto_shadow` allows `hvl_on` and `hvl_refresh` only.

Separate tally rules unchanged.

Tests: `t_hold_veto_live.py` (new: hurdle, share, fail-closed table, isolation scans, shared budget, switch, mutants); `t_hold_veto_shadow.py` (scan allowed set widened by the two hvl functions); `t_fullauto` and the chooser tests unchanged and green.
