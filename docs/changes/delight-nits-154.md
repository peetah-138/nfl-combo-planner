# Delight nits from release 154 review (display only)

**Section:** Results / Autopilot cards / toasts

- The Smart Sell change log on the profit scoreboard shows its steps as percents ("0% to 2%", a half-point step shows "0.5%") instead of raw decimals.
- A league you paused reads "paused by you" instead of "frozen" (scoreboard card, full-auto card, Back to start sheet). Internal field names are unchanged.
- The green success toast's outline now uses the app's `--ink` colour so it is visible in dark and light mode.

Display only: no money, trading or state code touched. Tests: `t_delight_nits_664.py` (extended; its reset-sheet check now expects "You paused it").

ROADMAP: none.
