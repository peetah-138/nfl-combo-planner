# Post-191 wording nits (display and docs only; money behaviour unchanged)

**Section:** Full auto display

1. The Full auto card and the Today strip now say the same thing when a record can't be read: "Full auto can't read today's hedge record, so it's holding off for now." and "Full auto can't read its record of in-game bets, so it's holding off for now." ("live-entry record" was jargon.)
2. The Today strip keeps the "N bought today" count when a record is unreadable (appended after the reason).
3. "A hedge with no recorded cost is counted at its limit" now names the amount: "counted at $X, the most one hedge may spend" (X is `hedge_cap_now()`), so it no longer looks contradictory beside "cap is used up".
4. `CLAUDE.md` Stage 2 section corrected: the share refreshes every 10 minutes (`HVL['gap']` = 600; only the console note is hourly); the `t_hold_veto_shadow` allowlist also permits `hvl_note`; the scan allowlists in `t_chooser_graduated` and `t_learnedguards` were narrowly widened, not unchanged. Stray double blank lines after the Stage 2 and Post-190 headings removed.

Tests: `t_post190_display.py`, `t_hedge_budget.py` (strings).
