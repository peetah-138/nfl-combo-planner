# Profit harvest brake: review follow-ups (issue #1266)

**Money-adjacent: the brake's per-sale score changes scale and shape; the harvest's margin rule and every safety floor are unchanged.**

- **Score per dollar of cost, not log growth (M1).** A finished harvest sale is now scored `(what the sale kept after the rounded fee - what holding paid) / cost`. The old nominal-5% log form was concave and leaned toward selling. Constants rescaled so sensitivity is the same at small gaps: `scale` 0.02 to 0.4, `sd_floor` 0.01 to 0.2; the `f` setting is gone. Caps, shrinkage, minimum evidence, the loosening bar and fail-closed behavior are unchanged.
- **Part fills (L2).** When a harvest sale fills only part of the position, its history row now uses the house part-sale layout (offer = the part sold, `pays` and `cost` = the full position, `frac` = the share sold; readers multiply by `frac`), and the score skips it. Other rows are written as before.
- **Done filter (L3).** A mutant now proves a sale not yet marked `done` is never scored.
- **Report tool (L4).** `tools/spring_brake_report.py` now loads the engine's own maths (`spring_sale_delta`, `spring_brake_calc`, `bet_key`, `SB`) from a throwaway copy and picks rows by the same rule (done, newest 400, league from the ticker). `--f` is removed, `--engine` added. The test compares the tool's table with the engine's real brake table on the same file.
- **App line (L7).** Says "better/worse than waiting" from the shrunk value the brake uses, and says plainly that the harvest is switched off when `bars_spring_off` is on. The header no longer claims it never switches off.

ROADMAP: none
