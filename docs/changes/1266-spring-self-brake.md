# Profit harvest gets its own evidence brake (issue #1266)

**Money path: the in-game profit harvest (`harvest_spring`) now adjusts itself from its own results.**

The profit harvest (release 200) lets a live single be sold at a profit below the fixed exit bar when the live chance is clearly under what the sale nets. It had no back-down of its own. Now each finished harvest sale is scored against what holding to settlement would have returned, and the harvest's margin moves smoothly with that evidence. It never switches the harvest off and never waits on a clock.

**Measure.** From `sell_log` rows with `spring = 1`, `result = 'sold'`, a settled outcome (won or lost; void and open are skipped), a recorded `done`, and a whole-position sale (`frac` = 1). Per sale, in log growth at a nominal 5 percent stake: `ln(1 + f*(sold-1)) - ln(1 + f*(held-1))`, where sold is the offer net of the rounded order fee over cost, and held is pays/cost if it won, 0 if it lost. Above zero means the harvest beat waiting.

**Shrinkage.** Pooled mean is `sum/(n+10)`, needing at least 5 scored sales. A league's mean is `(sum + 15*pooled)/(n_league + 15)`. League key is the same as the posterior's league.

**Move.** Negative shrunk mean: the margin (the "live chance must be this far under the net" edge) widens by up to 0.06, reaching the cap at a shrunk mean of -0.02. Loosening is harder: only a league with at least 30 scored sales whose lower confidence bound (1.64 standard errors, spread floored at 0.01) is above zero, and by at most 0.01 (floor: half the base edge). The harvest therefore never turns off, and is never looser than today's rule unless the evidence supports it.

**Fail closed.** Any read error, missing `sell_spring` column, unknown league or too little evidence gives a move of 0, which is exactly today's rule (the call to the margin rule is unchanged when the move is 0). Cached 10 minutes (2 minutes after an error), newest 400 rows.

**Unchanged safety floors:** fresh score, in play, two-sided book, cost floor, Pause, daily cap, outer limits, kill switch `bars_spring_off` (still turns the whole harvest, brake included, off). No new setting. The live loss cut (`live_cut_leg`) is untouched.

**What changes money behavior:** `harvest_cond` takes an optional margin move; `harvest_spring` passes the brake's move for the position's league. With no evidence it is identical to before.

**Visibility.** `analytics()` adds `spring_brake`; the scoreboard shows one plain-English line, no dollar counts-up. New read-only `tools/spring_brake_report.py` (`--db`, `--f`, `--json`) prints counts and a verdict (COLLECTING, BEATS_HOLDING, LEAKING, EVEN) from the same math.

**Tests:** `t_spring_brake.py`, `t_spring_brake_report.py`, with mutants; `t_bars_spring.py` mutant anchors updated.

ROADMAP: none
