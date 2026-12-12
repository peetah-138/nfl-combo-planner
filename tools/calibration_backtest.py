#!/usr/bin/env python3
"""Calibration backtest (issue #1175): does our live win chance beat the Kalshi mid, out of sample, by more than it costs to trade? Offline,
READ-ONLY, MEASURE ONLY: it changes no engine code, setting, order, size or cap, and nothing the engine does reads its output.

Sources (the same as tools/live_q_stack_report.py, whose recorder join and forward-chaining split it reuses, so there is one copy of each):
  --ticks FILE       the live recorder's live_ticks.db (lt_quote + lt_game): the only source with Kalshi's mid next to the game state.
  --history-db FILE  the history database's wp_outcome table (who won); without it a winner is read from a game's last state, only when final.
  --md-out FILE      also write the short markdown report there.

Walk-forward, no look-ahead: days are cut into forward-chaining folds; the state model of each fold is fitted on EARLIER days only and scored on the
next block. The pooled blend weight below is likewise fitted on strictly earlier days of the held-out rows only.

Three forecasts are scored (Brier and log-loss) per league, time-left bucket and lead bucket (the lead in units of the sport's score spread):
  (a) mid     the Kalshi mid
  (b) model   our state model (the engine's `lqs_predict`, no mid)
  (c) post    the live-posterior blend of #1168: w * model + (1 - w) * mid. Three weights: 0.50 (its day-one weight), 0.85 (its top weight),
              and a POOLED walk-forward weight: the best weight on all earlier held-out days across every league, shrunk back toward 0.50 by
              n / (n + POOL_K) games (the pooled shrinkage). The pooled one is the headline.

Policy P&L (per contract, in cents): in a bucket, per game, the FIRST state where the posterior and the mid differ by at least GAP; buy YES when the
posterior is above the mid, buy NO when below, at the mid, hold to settlement; subtract a round-trip cost of 4c and of 5c (spread + both fees + slippage;
charged in full although a hold to settlement never pays the exit, so it is conservative). One trade per game per bucket (a game's states are not
independent). The 90% interval resamples whole games. The question: is the interval's low end above 0 after cost, in ANY bucket?

Honesty rules: cells under MIN_GAMES games are flagged THIN and never counted as a finding; with many buckets tested a few 'wins' appear by luck, so the
report prints how many to expect by chance (5% of the cells tested, one-sided); the mid is executed at its midpoint (optimistic), so the cost is a floor.
Output is `RESULT` lines and a markdown file: probabilities, cents and counts only (no tickers, dates, balances or dollar amounts).

    python3 tools/calibration_backtest.py --ticks ~/combowatch/live_ticks.db --history-db ~/combowatch/combo_history.db --md-out report.md
"""
import argparse
import math
import os
import random
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import hold_veto_report as HV  # noqa: E402  (load_engine: a throwaway copy of the engine, so there is one copy of the model)
import live_q_stack_report as LQ  # noqa: E402  (the recorder join, the forward-chaining split and the time buckets)

W0, WMAX = 0.50, 0.85                      # #1168's model weight on day one and at most (the mid always keeps a say)
POOL_K = 100.0                             # games of pooled history at which the fitted weight is trusted halfway
POOL_MIN_GAMES = 20                        # fewer earlier games than this: the pooled weight stays at W0
GAP = 0.03                                 # trade only when posterior and mid differ by at least this much
COSTS = (0.04, 0.05)                       # the round trip, per contract
MIN_GAMES = 30                             # a cell with fewer traded games is THIN
MIN_STATES = 200
BOOT = 1000
EPS = 1e-4
LEAD_BUCKETS = ((-1e9, -1.0, "trail>1sd"), (-1.0, -0.25, "trail"), (-0.25, 0.25, "close"), (0.25, 1.0, "lead"), (1.0, 1e9, "lead>1sd"))
ALL = "ALL"


def f4(x):
    return "n/a" if x is None else "%.4f" % x


def cents(x):
    return "n/a" if x is None else "%+.2f" % (100.0 * x)


# ---------------------------------------------------------------- pure maths (tested)
def clip(p):
    return min(max(float(p), EPS), 1.0 - EPS)


def brier1(p, y):
    return (p - y) ** 2


def logloss1(p, y):
    p = clip(p)
    return -math.log(p if y else 1.0 - p)


def blend(model, mid, w):
    """The #1168 live posterior: w * model + (1 - w) * mid. No model = the mid."""
    if model is None:
        return mid
    return w * model + (1.0 - w) * mid


def lead_bucket(lead, sd):
    z = lead / sd if sd else 0.0
    for lo, hi, name in LEAD_BUCKETS:
        if lo <= z < hi:
            return name
    return LEAD_BUCKETS[-1][2]


def fit_weight(rows):
    """The model weight in [0, 1] (grid step 0.05) with the lowest Brier of w*p_state + (1-w)*mid on `rows`; W0 on no rows."""
    if not rows:
        return W0
    best, bw = None, W0
    for i in range(21):
        w = i / 20.0
        s = sum(brier1(blend(r["p_state"], r["mid"], w), r["y"]) for r in rows)
        if best is None or s < best - 1e-12:
            best, bw = s, w
    return bw


def pooled_weight(prior_rows):
    """The pooled shrunk weight from strictly-earlier held-out rows of every league: W0 + (w_fit - W0) * n / (n + POOL_K), n = games.
    Fewer than POOL_MIN_GAMES games: W0. Never leaves [0, 1]."""
    n = len({r["game"] for r in prior_rows})
    if n < POOL_MIN_GAMES:
        return W0
    k = n / (n + POOL_K)
    return min(1.0, max(0.0, W0 + (fit_weight(prior_rows) - W0) * k))


def add_posteriors(rows):
    """Copies of `rows` (held-out, with p_state) plus p_w50, p_w85 and p_pool. The pooled weight for a day uses only rows of strictly earlier days,
    so it never sees the day it scores (no look-ahead). Returns (rows, {day: weight})."""
    by_day = {}
    for r in rows:
        by_day.setdefault(r["day"], []).append(r)
    out, weights, prior = [], {}, []
    for d in sorted(by_day):
        w = pooled_weight(prior)
        weights[d] = w
        for r in by_day[d]:
            out.append(dict(r, p_w50=blend(r["p_state"], r["mid"], W0), p_w85=blend(r["p_state"], r["mid"], WMAX),
                            p_pool=blend(r["p_state"], r["mid"], w), w_pool=w))
        prior.extend(by_day[d])
    return out, weights


def boot_ratio(parts, rng, draws=BOOT):
    """(point, lo90, hi90) of sum(num)/sum(den) over `parts` = [(num, den)] resampled by WHOLE games. None when empty."""
    parts = [p for p in parts if p[1] > 0]
    n = len(parts)
    if not n:
        return None
    tot = sum(p[1] for p in parts)
    point = sum(p[0] for p in parts) / tot
    if n < 2:
        return point, None, None
    vals = []
    for _ in range(draws):
        sn = sd = 0.0
        for _i in range(n):
            a, b = parts[rng.randrange(n)]
            sn += a
            sd += b
        if sd > 0:
            vals.append(sn / sd)
    vals.sort()
    return point, vals[int(0.05 * (len(vals) - 1))], vals[int(math.ceil(0.95 * (len(vals) - 1)))]


def score_cell(rows, rng, draws=BOOT):
    """Brier and log-loss of the mid, the model and the three posteriors on `rows` (states of one cell), and the pooled posterior's Brier and
    log-loss difference to the mid with a 90% interval (games resampled). Negative = better than the mid."""
    by_game = {}
    for r in rows:
        by_game.setdefault(r["game"], []).append(r)
    n = len(rows)
    out = {"games": len(by_game), "states": n}
    for name, key in (("mid", "mid"), ("model", "p_state"), ("w50", "p_w50"), ("w85", "p_w85"), ("pool", "p_pool")):
        out["brier_" + name] = sum(brier1(r[key], r["y"]) for r in rows) / n
        out["ll_" + name] = sum(logloss1(r[key], r["y"]) for r in rows) / n
    for tag, fn in (("brier", brier1), ("ll", logloss1)):
        parts = [(sum(fn(r["p_pool"], r["y"]) - fn(r["mid"], r["y"]) for r in g), len(g)) for g in by_game.values()]
        out["d_" + tag] = boot_ratio(parts, rng, draws)
    return out


def trade_pnl(rows_of_game, gap=GAP):
    """Gross P&L per contract of the one trade a game gives in this cell, or None: the FIRST state (in row order) where |p_pool - mid| >= gap,
    long YES above the mid and long NO below it, at the mid, held to settlement."""
    for r in rows_of_game:
        d = r["p_pool"] - r["mid"]
        if abs(d) >= gap:
            return (1 if d > 0 else -1) * (r["y"] - r["mid"])
    return None


def policy_cell(rows, rng, costs=COSTS, gap=GAP, draws=BOOT):
    """{"games": traded games, "gross": (mean, lo, hi), "net": {cost: (mean, lo, hi)}} for the entry policy on `rows` (90% interval over games)."""
    by_game = {}
    for r in rows:
        by_game.setdefault(r["game"], []).append(r)
    pnl = [x for x in (trade_pnl(g, gap) for g in by_game.values()) if x is not None]
    out = {"games": len(pnl), "gross": boot_ratio([(x, 1) for x in pnl], rng, draws), "net": {}}
    for c in costs:
        out["net"][c] = boot_ratio([(x - c, 1) for x in pnl], rng, draws)
    return out


def verdict(pol, cost):
    """'BEATS' when enough games traded and the 90% interval's low end is above 0 after `cost`; 'THIN' when too few games; else 'no'."""
    if pol["games"] < MIN_GAMES:
        return "THIN"
    net = pol["net"].get(cost)
    return "BEATS" if net and net[1] is not None and net[1] > 0 else "no"


def cells_of(rows, E):
    """{(league, time_bucket, lead_bucket): rows} for every league and for ALL leagues pooled; '*' = any. Time x lead grid, both margins and the whole."""
    out = {}
    for r in rows:
        sd = E.LQS["sd"].get(E.lqs_family(r["league"]), 1.0)
        tb, lb = LQ.bucket_of(r["t"]), lead_bucket(r["lead"], sd)
        for lg in (r["league"], ALL):
            for key in ((lg, tb, lb), (lg, tb, "*"), (lg, "*", lb), (lg, "*", "*")):
                out.setdefault(key, []).append(r)
    return out


# ---------------------------------------------------------------- run
def run(E, ticks, history_db, say, seed=7, draws=BOOT):
    """Run the backtest; returns a dict (for the markdown writer and tests): {"status", "rows", "cells", "tested", ...}."""
    outcomes, why_o = LQ.load_outcomes(history_db)
    if history_db and why_o:
        say("RESULT cal_source note=history outcomes unavailable (%s); winners read from the last state of each game" % why_o)
    rows, cnt, why = LQ.load_ticks(ticks, outcomes, E)
    if why:
        say("RESULT cal_source ticks SKIPPED %s" % why)
        return {"status": "SKIPPED", "why": why}
    say("RESULT cal_source ticks games=%d state_rows=%d markets=%d events_not_joined=%d dropped_no_outcome=%d" % (
        cnt["games"], len(rows), cnt["markets"], cnt["unmapped"], cnt["no_outcome"]))
    fams = {}
    for r in rows:
        fams.setdefault(E.lqs_family(r["league"]), []).append(r)
    scored = []
    for _fam, rs in sorted(fams.items()):
        sc, _info = LQ.oos_predictions(E, rs)
        scored.extend(sc)
    if not scored:
        say("RESULT cal_source ticks SKIPPED no out-of-sample rows (needs 2+ game days and both outcomes in the training days)")
        return {"status": "SKIPPED", "why": "no out-of-sample rows"}
    scored, weights = add_posteriors(scored)
    rng = random.Random(seed)
    cells = {}
    tested = beats4 = beats5 = 0
    for key, rs in sorted(cells_of(scored, E).items()):
        games = len({r["game"] for r in rs})
        if len(rs) < MIN_STATES or games < MIN_GAMES:
            cells[key] = {"thin": True, "games": games, "states": len(rs)}
            continue
        sc, pol = score_cell(rs, rng, draws), policy_cell(rs, rng, draws=draws)
        cells[key] = {"thin": False, "score": sc, "policy": pol}
        v4, v5 = verdict(pol, 0.04), verdict(pol, 0.05)
        if key[1] != "*" and key[2] != "*":
            tested += 1                    # every league (and pooled) x time x lead cell is one test in the family the chance count is for
            beats4 += v4 == "BEATS"
            beats5 += v5 == "BEATS"
        say("RESULT cal_cell league=%s time_left=%s lead=%s games=%d states=%d brier_mid=%s brier_model=%s brier_post=%s ll_mid=%s ll_model=%s ll_post=%s "
            "d_brier_post_minus_mid=%s ci90=[%s,%s] traded_games=%d gross_c=%s net4_c=%s net4_lo90_c=%s net5_c=%s net5_lo90_c=%s verdict4=%s verdict5=%s" % (
                key[0], key[1], key[2], sc["games"], sc["states"], f4(sc["brier_mid"]), f4(sc["brier_model"]), f4(sc["brier_pool"]),
                f4(sc["ll_mid"]), f4(sc["ll_model"]), f4(sc["ll_pool"]),
                f4(sc["d_brier"][0] if sc["d_brier"] else None), f4(sc["d_brier"][1] if sc["d_brier"] else None), f4(sc["d_brier"][2] if sc["d_brier"] else None),
                pol["games"], cents(pol["gross"][0] if pol["gross"] else None), cents(pol["net"][0.04][0] if pol["net"][0.04] else None),
                cents(pol["net"][0.04][1] if pol["net"][0.04] else None), cents(pol["net"][0.05][0] if pol["net"][0.05] else None),
                cents(pol["net"][0.05][1] if pol["net"][0.05] else None), v4, v5))
    chance = 0.05 * tested
    say("RESULT cal_summary cells_tested=%d beats_at_4c=%d beats_at_5c=%d expected_by_chance_at_one_sided_5pct=%.1f games=%d pooled_weight_last=%s" % (
        tested, beats4, beats5, chance, len({r["game"] for r in scored}), f4(weights[max(weights)]) if weights else "n/a"))
    return {"status": "OK", "rows": scored, "cells": cells, "tested": tested, "beats4": beats4, "beats5": beats5, "chance": chance, "weights": weights,
            "counts": cnt}


# ---------------------------------------------------------------- markdown
def markdown(res, ticks_path_given=True):
    """A short markdown report from run()'s dict (or a plain 'no data' note)."""
    L = ["# Calibration backtest: live posterior vs the Kalshi mid (out of sample)", "",
         "Measure-only (issue #1175). Walk-forward by game day; 90% intervals resample whole games; cents are per contract.", ""]
    if res.get("status") != "OK":
        L += ["## Result: no verdict", "", "The recorder data could not be read (%s). `live_ticks.db` is written on the production Air only; this dev Mac has no copy."
              % res.get("why", "no file"), "Copy it (or run the tool there, read-only) and rerun `tools/calibration_backtest.py`.", ""]
        return "\n".join(L)
    cells, cnt = res["cells"], res["counts"]
    L += ["## Sample", "", "%d games, %d scored held-out game states (first block of days is training only), %d markets not joined, %d games dropped for no outcome."
          % (len({r["game"] for r in res["rows"]}), len(res["rows"]), cnt["unmapped"], cnt["no_outcome"]), ""]
    L += ["## Pooled score (lower is better)", "", "| league | games | Brier mid | Brier model | Brier post | post minus mid (90%) | log-loss mid | log-loss post | traded games | net 4c (low90) | net 5c (low90) |",
          "|---|---|---|---|---|---|---|---|---|---|---|"]
    for lg in sorted({k[0] for k in cells}, key=lambda x: (x != ALL, x)):
        c = cells.get((lg, "*", "*"))
        if not c or c["thin"]:
            L.append("| %s | %d | THIN | | | | | | | | |" % (lg, c["games"] if c else 0))
            continue
        s, p = c["score"], c["policy"]
        d = s["d_brier"]
        n4, n5 = p["net"][0.04], p["net"][0.05]
        L.append("| %s | %d | %s | %s | %s | %s [%s, %s] | %s | %s | %d | %s (%s) | %s (%s) |" % (
            lg, s["games"], f4(s["brier_mid"]), f4(s["brier_model"]), f4(s["brier_pool"]), f4(d[0] if d else None), f4(d[1] if d else None),
            f4(d[2] if d else None), f4(s["ll_mid"]), f4(s["ll_pool"]), p["games"], cents(n4[0] if n4 else None), cents(n4[1] if n4 else None),
            cents(n5[0] if n5 else None), cents(n5[1] if n5 else None)))
    L += [""]
    grid = [(k, v) for k, v in cells.items() if not v["thin"] and k[1] != "*" and k[2] != "*"]
    grid.sort(key=lambda kv: -(kv[1]["policy"]["net"][0.04][1] if kv[1]["policy"]["net"][0.04] and kv[1]["policy"]["net"][0.04][1] is not None else -9))
    L += ["## Best buckets by the low end of the 90% interval after a 4c round trip", "", "| league | time left | lead | games | traded | gross c | net 4c | low90 4c | low90 5c | verdict 4c / 5c |", "|---|---|---|---|---|---|---|---|---|---|"]
    for k, v in grid[:8]:
        p = v["policy"]
        n4, n5 = p["net"][0.04], p["net"][0.05]
        L.append("| %s | %s | %s | %d | %d | %s | %s | %s | %s | %s / %s |" % (
            k[0], k[1], k[2], v["score"]["games"], p["games"], cents(p["gross"][0] if p["gross"] else None), cents(n4[0] if n4 else None),
            cents(n4[1] if n4 else None), cents(n5[1] if n5 else None), verdict(p, 0.04), verdict(p, 0.05)))
    if not grid:
        L.append("| (no bucket has %d+ traded games) | | | | | | | | | |" % MIN_GAMES)
    L += ["", "## Verdict", "",
          "Buckets tested (league x time x lead, %d+ games each): %d. Beat the mid by more than cost with the 90%% low end above 0: %d at a 4c round trip, %d at 5c. "
          "Expected by luck alone (5%% one-sided per bucket): %.1f." % (MIN_GAMES, res["tested"], res["beats4"], res["beats5"], res["chance"]),
          "", "A bucket only counts if it clears the bar AND the count of such buckets is clearly above the luck count; confirm any survivor on newer days before acting. "
          "Thin cells (under %d games) are never counted. The mid is traded at its midpoint, so real costs are at least what is shown." % MIN_GAMES, ""]
    return "\n".join(L)


def main(argv=None, say=print):
    ap = argparse.ArgumentParser(description="Calibration backtest: live posterior vs the Kalshi mid, out of sample (offline, read-only, measure only)")
    ap.add_argument("--ticks", default=os.path.expanduser("~/combowatch/live_ticks.db"), help="live_ticks.db (lt_quote + lt_game)")
    ap.add_argument("--history-db", default=os.path.expanduser("~/combowatch/combo_history.db"), help="history db with wp_outcome (who won)")
    ap.add_argument("--md-out", default=None, help="write the markdown report here")
    ap.add_argument("--engine", default=None)
    ap.add_argument("--seed", type=int, default=7)
    a = ap.parse_args(argv)
    E, cleanup = HV.load_engine(a.engine)
    try:
        res = run(E, a.ticks, a.history_db, say, seed=a.seed)
    finally:
        cleanup()
    if a.md_out:
        Path(a.md_out).write_text(markdown(res), encoding="utf-8")
        say("RESULT cal_report written")
    return 0


if __name__ == "__main__":
    sys.exit(main())
