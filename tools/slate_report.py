#!/usr/bin/env python3
"""Read-only report on the weekly football slate plan (`slate_plan`, written by the record-only `slate_build`).

    python3 tools/slate_report.py --db ~/combowatch/combo_history.db [--boot 2000]

Opens the history file read-only (`mode=ro`), changes nothing, makes no network request. Output is counts, percents and
percent-of-stake only: no account amounts, no balances, no dollar figures.

What it compares, at settlement, net of Kalshi's fees (every planned row was priced with its fee in: a straight bet pays
price + fee, a combo pays its estimated quote):
  - the shadow slate (every bet the plan would have made: singles, spreads, totals, small 2-3 pick combos, bigger combos)
    against the bets actually bought in the same weeks (the panel's real bets, net result over stake);
  - per league (NFL, college football) and per bet type;
  - clustered by the real game (a bet and a combo that share a game are one cluster; a week is one cluster for the
    full-slate combo), never by single bets;
  - the price-order against the calibrated-chance order (does the top half by calibrated chance beat the top half by price?).
It also says "covered N of M games": how many of the week's games had a planned bet instead of a skip.

The gate is the project's usual one (it picks nothing, it only judges): the clusters are ordered by kickoff, the oldest 70%
must be above zero and the newest 30% must agree, the bootstrap range (5th to 95th percentile over whole clusters) must have
its low end above zero, and there must be at least MIN_CLUSTERS clusters. Fewer clusters = COLLECTING. PROVE = all of that;
KILL = range's high end below zero; anything else INCONCLUSIVE. Missing or unreadable data never proves anything (fail closed).
The full-slate combo (one leg per game, NFL only) is judged on its own with a stricter bar: its low end is the 1st percentile
and, on top of the gate, its hit rate must reach the model's own chance. Its week is its cluster. Only whole-slate lines per
league and the full-slate line get a verdict; per-type lines are EXPLORATORY (no verdict), so slicing many ways cannot
manufacture a result. Nothing here changes what is bought, sized or ranked.
"""
import argparse
import json
import math
import os
import pathlib
import random
import re
import sqlite3
import sys
import zlib

MIN_CLUSTERS = 40
HOLDOUT = 0.30
LEAGUES = ("nfl", "ncaaf")
TYPES = ("single", "spread", "total", "small", "large")
LOW_Q, FULL_LOW_Q = 0.05, 0.01
MIN_TYPE_ROWS = 20                         # a bet type needs this many settled rows to be named "best"


def connect(db_path):
    uri = pathlib.Path(os.path.expanduser(db_path)).absolute().as_uri() + "?mode=ro"   # (#173) percent-encodes spaces, '?' and '#' in the path
    return sqlite3.connect(uri, uri=True)


def load(db_path):
    """(plan rows, real settled buys). Plan rows are dicts; [] when the table is missing."""
    con = connect(db_path)
    con.row_factory = sqlite3.Row
    plan, buys = [], []
    try:
        plan = [dict(r) for r in con.execute("select * from slate_plan")]
    except sqlite3.Error:
        plan = []
    try:
        for r in con.execute("select day, mode, body from panel where mode = 'real' or mode like 'real#%'"):
            try:
                items = json.loads(r["body"]).get("items", [])
            except (TypeError, ValueError):
                continue
            for c in items:
                if c.get("state") == "bought" and c.get("result") in ("won", "lost") and (c.get("stake") or 0) > 0 \
                        and c.get("pl") is not None and c.get("code") in LEAGUES and c.get("kick"):
                    ev = re.sub(r"(SPREAD|TOTAL)-", "GAME-", ((c.get("legs") or [{}])[0].get("event")) or "")
                    buys.append({"league": c["code"], "kick": float(c["kick"]), "cluster": ev or "?",
                                 "net": float(c["pl"]) / float(c["stake"])})
    except sqlite3.Error:
        buys = []
    con.close()
    return plan, buys


def net_of(row):
    """Net result per 1 staked after fees, from the cost recorded per 1 of payout; None when the row cannot be read."""
    cost, won = row.get("cost"), row.get("won")
    if won not in (0, 1) or not cost or not 0 < cost < 1:
        return None
    return (1.0 / cost - 1.0) if won == 1 else -1.0


def cluster_bootstrap(clusters, boot=2000, seed="slate", q=LOW_Q):
    """(mean, low, high) of the pooled mean over whole clusters ([[net, ...], ...]); low/high at q and 1-q. Deterministic."""
    cl = [c for c in clusters if c]
    n = sum(len(c) for c in cl)
    if not cl or not n:
        return None
    mean = sum(sum(c) for c in cl) / n
    if len(cl) < 2:
        return mean, -math.inf, math.inf
    rng = random.Random(zlib.crc32(seed.encode()))
    sums = [(sum(c), len(c)) for c in cl]
    means = []
    for _ in range(boot):
        pick = rng.choices(sums, k=len(sums))
        means.append(sum(s for s, _ in pick) / sum(m for _, m in pick))
    means.sort()
    return mean, means[int(q * (boot - 1))], means[int((1 - q) * (boot - 1))]


def gate(groups, boot=2000, seed="slate", min_clusters=MIN_CLUSTERS, q=LOW_Q):
    """Pure. groups = [(kick, [net, ...])], one per cluster. Returns numbers (fractions) and `verdict`. Fails closed."""
    gs = sorted((g for g in groups if g[1]), key=lambda g: g[0])
    n = len(gs)
    out = {"clusters": n, "rows": sum(len(g[1]) for g in gs), "mean": None, "train": None, "hold": None, "low": None, "high": None,
           "verdict": "COLLECTING"}
    if not n:
        return out
    pooled = lambda part: (sum(sum(g[1]) for g in part) / sum(len(g[1]) for g in part)) if part else None
    cut = max(1, min(n - 1, int(n * (1 - HOLDOUT)))) if n > 1 else 1
    out["train"], out["hold"] = pooled(gs[:cut]), pooled(gs[cut:])
    b = cluster_bootstrap([g[1] for g in gs], boot, seed, q)
    if b:
        out["mean"], out["low"], out["high"] = b
    if n < min_clusters or b is None or out["hold"] is None:
        return out
    if out["train"] > 0 and out["hold"] > 0 and out["low"] > 0:
        out["verdict"] = "PROVE"
    elif out["high"] < 0:
        out["verdict"] = "KILL"
    else:
        out["verdict"] = "INCONCLUSIVE"
    return out


def settled(plan, league=None, types=None):
    out = []
    for r in plan:
        if not r.get("planned") or r.get("bet_type") in (None, "none", "full"):
            continue
        if league and r.get("league") != league or types and r.get("bet_type") not in types:
            continue
        v = net_of(r)
        if v is not None:
            out.append((r, v))
    return out


def by_cluster(pairs):
    cl = {}
    for r, v in pairs:
        k = (r.get("wk"), r.get("cluster"))
        e = cl.setdefault(k, [r.get("kick") or 0.0, []])
        e[0] = min(e[0], r.get("kick") or e[0])
        e[1].append(v)
    return [(k, v) for k, v in cl.values()]


def mean(xs):
    return sum(xs) / len(xs) if xs else None


def coverage(plan, league):
    """(games with a planned bet, all games the plan stated a decision for) over the non-full rows of a league."""
    allg, got = set(), set()
    for r in plan:
        if r.get("league") != league or r.get("bet_type") == "full":
            continue
        gs = (r.get("games") or r.get("game") or "").split()
        allg.update(gs)
        if r.get("planned"):
            got.update(gs)
    return len(got), len(allg)


def order_test(plan, league):
    """Top half of each week by calibrated rank against top half by price rank: (n_weeks, mean net each) or None."""
    wks = {}
    for r, v in settled(plan, league):
        wks.setdefault(r.get("wk"), []).append((r, v))
    cal, pri, n = [], [], 0
    for rows in wks.values():
        rows = [x for x in rows if x[0].get("rank_cal") and x[0].get("rank_price")]
        if len(rows) < 4:
            continue
        k = len(rows) // 2
        cal += [v for _, v in sorted(rows, key=lambda x: x[0]["rank_cal"])[:k]]
        pri += [v for _, v in sorted(rows, key=lambda x: x[0]["rank_price"])[:k]]
        n += 1
    return (n, mean(cal), mean(pri)) if n else None


def full_slate(plan, boot):
    """The full-slate combo per week: one row per week. Returns a dict of numbers or None when there are no rows."""
    fr = sorted((r for r in plan if r.get("bet_type") == "full"), key=lambda r: r.get("wk") or "")
    if not fr:
        return None
    planned = [r for r in fr if r.get("planned")]
    res = [(r, net_of(r)) for r in planned]
    res = [(r, v) for r, v in res if v is not None]
    groups = [(r.get("kick") or 0.0, [v]) for r, v in res]
    g = gate(groups, boot, "slate|full", MIN_CLUSTERS, FULL_LOW_Q)
    hit = mean([float(r["won"]) for r, _ in res])
    chance = mean([r["chance"] for r, _ in res if r.get("chance")])
    if g["verdict"] == "PROVE" and (hit is None or chance is None or hit < chance):
        g["verdict"] = "INCONCLUSIVE"           # the stricter bar: it has to hit at least as often as the model says
    return {"weeks": len(fr), "planned": len(planned), "settled": len(res), "gate": g, "hit": hit, "chance": chance,
            "legs": mean([r["n_legs"] for r in planned if r.get("n_legs")]),
            "partial": sum(1 for r in planned if str(r.get("skip_reason") or "").startswith("partial")),
            "not_planned": [(r.get("wk"), r.get("skip_reason")) for r in fr if not r.get("planned")][-5:],
            "recent": [(r.get("wk"), r.get("n_legs"), r.get("chance"), r.get("won")) for r in planned[-6:]]}


def analyse(plan, buys, boot=2000):
    res = {"plan_rows": len(plan), "weeks": len({r.get("wk") for r in plan}), "leagues": [], "full": full_slate(plan, boot)}
    for lg in LEAGUES:
        rows = [r for r in plan if r.get("league") == lg and r.get("bet_type") != "full"]
        if not rows:
            continue
        pairs = settled(plan, lg)
        cg = by_cluster(pairs)
        whole = gate(cg, boot, "slate|" + lg)
        a, m = coverage(plan, lg)
        kicks = [r.get("kick") or 0 for r in rows]
        mine = [b for b in buys if b["league"] == lg and min(kicks) - 86400 <= b["kick"] <= max(kicks) + 86400]
        actual = gate([(b["kick"], [b["net"]]) for b in {(x["cluster"], x["kick"]): x for x in mine}.values()], boot, "slate|act|" + lg)
        types = []
        for t in TYPES:
            ps = settled(plan, lg, (t,))
            nets = [v for _, v in ps]
            ch = [r["chance"] for r, _ in ps if r.get("chance")]
            g = gate(by_cluster(ps), boot, f"slate|{lg}|{t}")
            types.append({"type": t, "planned": sum(1 for r in rows if r.get("planned") and r.get("bet_type") == t),
                          "rows": len(nets), "clusters": g["clusters"], "net": mean(nets), "low": g["low"], "high": g["high"],
                          "hit": mean([float(r["won"]) for r, _ in ps]), "chance": mean(ch)})
        best = max((t for t in types if t["rows"] >= MIN_TYPE_ROWS), key=lambda t: t["net"], default=None)
        res["leagues"].append({"league": lg, "covered": a, "games": m, "skips": sum(1 for r in rows if not r.get("planned")),
                               "planned": sum(1 for r in rows if r.get("planned")), "settled": len(pairs), "whole": whole,
                               "actual": actual, "actual_rows": len(mine), "types": types, "best": best,
                               "order": order_test(plan, lg)})
    return res


def pct(x):
    return "n/a" if x is None or not math.isfinite(x) else "%+.1f%%" % (100 * x)


def pc(x):
    return "n/a" if x is None else "%.1f%%" % (100 * x)


def render(res):
    out = ["Weekly football slate plan: shadow only, nothing was bought, sized or ranked from it.",
           "Net is the result per unit staked after fees, as a percent. Counts, percents only.",
           f"plan rows {res['plan_rows']}, weeks {res['weeks']}", ""]
    if not res["plan_rows"]:
        out.append("RESULT slate COLLECTING (no plan rows yet)")
        return "\n".join(out)
    verdicts = []
    for L in res["leagues"]:
        w, a = L["whole"], L["actual"]
        out += [f"== {L['league'].upper()}: covered {L['covered']} of {L['games']} games with a planned bet, "
                f"{L['skips']} skip rows, {L['planned']} planned bets, {L['settled']} settled",
                f"  shadow slate: net {pct(w['mean'])} over {w['clusters']} game-clusters, train {pct(w['train'])}, newest 30% "
                f"{pct(w['hold'])}, range {pct(w['low'])} to {pct(w['high'])}  -> {w['verdict']}",
                f"  actual buys in the same weeks: net {pct(a['mean'])} over {a['clusters']} games ({L['actual_rows']} bets)"]
        for t in L["types"]:
            out.append(f"  RESULT {L['league']} type={t['type']} planned={t['planned']} settled={t['rows']} clusters={t['clusters']} "
                       f"hit={pc(t['hit'])} chance={pc(t['chance'])} net={pct(t['net'])} range={pct(t['low'])}..{pct(t['high'])} EXPLORATORY")
        if L["best"]:
            out.append(f"  best mix so far: {L['best']['type']} (net {pct(L['best']['net'])} over {L['best']['rows']} settled bets; "
                       f"exploratory, no verdict)")
        else:
            out.append(f"  best mix so far: none (no bet type has {MIN_TYPE_ROWS} settled bets yet)")
        if L["order"]:
            n, c, p = L["order"]
            out.append(f"  order test over {n} weeks: top half by calibrated chance net {pct(c)}, top half by price net {pct(p)}")
        verdicts.append(f"{L['league']}={w['verdict']}")
        out.append("")
    F = res["full"]
    if F:
        g = F["gate"]
        out += ["== FULL-SLATE COMBO (NFL, one leg per game, best side each, its own strict bar)",
                f"  weeks {F['weeks']}, planned {F['planned']}, settled {F['settled']}, legs on average {F['legs'] and round(F['legs'], 1)}, "
                f"cut to the leg cap in {F['partial']} weeks",
                f"  model chance {pc(F['chance'])} to win, hit rate {pc(F['hit'])}",
                f"  net {pct(g['mean'])} per week-cluster, range {pct(g['low'])} to {pct(g['high'])} (1st to 99th percentile), "
                f"{g['clusters']} weeks  -> {g['verdict']}"]
        for wk, why in F["not_planned"]:
            out.append(f"  week {wk}: not planned ({why})")
        for wk, n, ch, won in F["recent"]:
            out.append(f"  week {wk}: {n} legs, model chance {pc(ch)}, " + ("won" if won == 1 else "lost" if won == 0 else "not settled"))
        verdicts.append(f"full={g['verdict']}")
        out.append("")
    out.append("RESULT slate " + " ".join(verdicts or ["COLLECTING"]) +
               "".join(f" covered_{L['league']}={L['covered']}/{L['games']}" for L in res["leagues"]) +
               (f" full_chance={pc(F['chance'])} full_hit={pc(F['hit'])}" if F else ""))
    return "\n".join(out)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--db", default=os.path.expanduser("~/combowatch/combo_history.db"))
    ap.add_argument("--boot", type=int, default=2000, help="bootstrap resamples")
    a = ap.parse_args(argv)
    try:
        plan, buys = load(a.db)
    except sqlite3.Error as err:
        print(f"cannot read the log: {type(err).__name__}")
        return 1
    print(render(analyse(plan, buys, max(100, a.boot))))
    return 0


if __name__ == "__main__":
    sys.exit(main())
