# Record final verdicts for non-sports measure-only tools (issue #1235; docs only)

**Problem.** `docs/design/new_profit_surfaces.md` (#1223) found no recorded final verdicts for wxtail, tempdead, flscan,
parity, cryptofair and the Polymarket gap recorder.

**Change.** New `docs/design/non_sports_verdicts.md`: per tool, the sample size, an after-fee edge with an honest range, a
verdict (kill / keep measuring / promote) and the rule that would change it. wxtail, tempdead and the Polymarket gap are
killed; flscan, parity, cryptofair and the BTC/gas shadow keep measuring; nothing is promoted.

**Money paths.** None changed. No trading code, config or tool was edited; reports were run on copies of the data.

**Tests.** None needed (docs only).
