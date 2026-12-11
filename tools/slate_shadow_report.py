#!/usr/bin/env python3
"""Read-only report on the shadow weekly slate ALLOCATION (`slate_alloc`, written by the record-only `salloc_flush`).

    python3 tools/slate_shadow_report.py --db ~/combowatch/combo_history.db [--boot 2000]

Opens the history file read-only (`mode=ro`), changes nothing, makes no network request. Output is counts, percents and
cents per contract only: no account amounts, no balances, no dollar figures.

What it compares, once results are in (cents per contract AFTER fees: a contract pays 1, `cost` already has the fee in, so a win
is 100 - cost and a loss is -cost):
  - the SHADOW slate (the bets the allocator would have bought: every game covered where a bet cleared the bar, a mix of bet
    types, inside the open-bet limit, ranked on our own settled results) against
  - what was ACTUALLY bought (`bought` = the bet was held at some point before kickoff),
  both per league, clustered by the real game (bets that share a game are one cluster), never by single bets.
It also prints coverage (games with a picked bet out of the week's games), the picks per bet type, and the average share of a day's
spend cap the shadow gave each bet (percent). The gate is slate_report.py's: oldest 70% above zero, newest 30% agree, bootstrap low
end above zero, at least 40 clusters; fewer is COLLECTING. It only judges: nothing here changes what is bought, sized or ranked.
"""
import argparse
import math
import os
import re
import sqlite3
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import slate_report as SR  # noqa: E402  (same folder: the shared gate and bootstrap)

LEAGUES = SR.LEAGUES


def load(db_path):
    """The alloc rows (dicts); [] when the table is missing."""
    con = SR.connect(db_path)
    con.row_factory = sqlite3.Row
    try:
        return [dict(r) for r in con.execute("select * from slate_alloc")]
    except sqlite3.Error:
        return []
    finally:
        con.close()


def cents(row):
    """Result in cents per contract after fees, from the cost recorded per 1 of payout; None when it cannot be read."""
    cost, won = row.get("cost"), row.get("won")
    if won not in (0, 1) or not cost or not 0 < cost < 1:
        return None
    return 100.0 * ((1.0 - cost) if won == 1 else -cost)


def cluster_of(r):
    g = re.sub(r"(SPREAD|TOTAL)-", "GAME-", (r.get("games") or "").split(" ")[0])
    return (r.get("wk"), g or r.get("key"))


def groups(rows):
    cl = {}
    for r in rows:
        v = cents(r)
        if v is None:
            continue
        e = cl.setdefault(cluster_of(r), [r.get("kick") or 0.0, []])
        e[0] = min(e[0], r.get("kick") or e[0])
        e[1].append(v)
    return list(cl.values())


def mean(xs):
    return sum(xs) / len(xs) if xs else None


def league_block(rows, lg, boot):
    mine = [r for r in rows if r.get("league") == lg]
    bets = [r for r in mine if r.get("bet_type") not in (None, "summary")]
    summ = {r["wk"]: r for r in mine if r.get("bet_type") == "summary"}
    picked = [r for r in bets if r.get("picked") == 1]
    bought = [r for r in bets if r.get("bought") == 1]
    sh, ac = groups(picked), groups(bought)
    gs, ga = SR.gate(sh, boot, "alloc-shadow-" + lg), SR.gate(ac, boot, "alloc-actual-" + lg)
    games = sum(s.get("games_n") or 0 for s in summ.values())
    cov = sum(s.get("covered_n") or 0 for s in summ.values())
    shares = [r["share_pct"] for r in picked if r.get("share_pct") is not None]
    types = {}
    for r in picked:
        types[r["bet_type"]] = types.get(r["bet_type"], 0) + 1
    both = [r for r in picked if r.get("bought") == 1]
    diff = None if gs["mean"] is None or ga["mean"] is None else gs["mean"] - ga["mean"]
    feed = feed_verdict(gs, ga, diff)
    return {"league": lg, "weeks": len(summ), "rows": len(bets), "picked": len(picked), "bought": len(bought), "both": len(both),
            "games": games, "covered": cov, "types": types, "share": mean(shares), "shadow": gs, "actual": ga, "diff": diff, "feed": feed,
            "settled_shadow": gs["rows"], "settled_actual": ga["rows"],
            "picks_per_week": (len(picked) / len(summ)) if summ else None}


def feed_verdict(gs, ga, diff):
    """The slate PR 3 readiness gate (same rule as the app's `salloc_gate_rows`): QUALIFIES only when the shadow slate PASSES the gate (at
    least 40 clusters, oldest 70% and newest 30% above zero, bootstrap low end above zero), the actual buys also have at least 40
    clusters, and the shadow beat them. Enough clusters and not passing = FAILS; anything less = COLLECTING. Judges only."""
    if gs["clusters"] < SR.MIN_CLUSTERS or ga["clusters"] < SR.MIN_CLUSTERS or diff is None or gs["verdict"] == "COLLECTING":
        return "COLLECTING"
    return "QUALIFIES" if gs["verdict"] == "PROVE" and diff > 0 else "FAILS"


def analyse(rows, boot=2000):
    return {"rows": len(rows), "leagues": [league_block(rows, lg, boot) for lg in LEAGUES
                                           if any(r.get("league") == lg for r in rows)]}


def c1(x):
    return "n/a" if x is None or not math.isfinite(x) else "%+.1f" % x


def render(res):
    out = ["Shadow weekly slate allocation: measure only, nothing was bought, sized or ranked from it.",
           "Results are cents per contract after fees (a contract pays 100). Counts, percents and cents only.",
           f"alloc rows {res['rows']}", ""]
    if not res["rows"]:
        out.append("RESULT slate_alloc COLLECTING (no allocation rows yet)")
        return "\n".join(out)
    verdicts = []
    for L in res["leagues"]:
        s, a = L["shadow"], L["actual"]
        cov = f"{L['covered']}/{L['games']}" if L["games"] else "0/0"
        covp = "n/a" if not L["games"] else "%.0f%%" % (100.0 * L["covered"] / L["games"])
        mix = ", ".join(f"{k} {v}" for k, v in sorted(L["types"].items())) or "none"
        out += [f"== {L['league'].upper()}: {L['weeks']} weeks, {L['picked']} shadow picks ({mix}), {L['bought']} really bought, "
                f"{L['both']} in both; covered {cov} games ({covp})",
                f"  shadow slate: {c1(s['mean'])} cents per contract over {s['clusters']} game-clusters, train {c1(s['train'])}, "
                f"newest 30% {c1(s['hold'])}, range {c1(s['low'])} to {c1(s['high'])}  -> {s['verdict']}",
                f"  actual buys: {c1(a['mean'])} cents per contract over {a['clusters']} game-clusters  -> {a['verdict']}",
                f"  shadow minus actual: {c1(L['diff'])} cents per contract"]
        out.append(f"  RESULT slate_alloc league={L['league']} weeks={L['weeks']} rows={L['rows']} picked={L['picked']} "
                   f"bought={L['bought']} both={L['both']} covered={cov} shadow_c={c1(s['mean'])} actual_c={c1(a['mean'])} "
                   f"diff_c={c1(L['diff'])} settled_shadow={L['settled_shadow']} settled_actual={L['settled_actual']} "
                   f"avg_share_pct={'n/a' if L['share'] is None else '%.1f' % L['share']} verdict={s['verdict']}")
        out.append(f"  RESULT slate_alloc_feed league={L['league']} verdict={L['feed']} shadow_clusters={s['clusters']} "
                   f"actual_clusters={a['clusters']} need={SR.MIN_CLUSTERS} (the live feed follows this evidence by itself; see the share lines below)")
        verdicts.append(f"{L['league']}={s['verdict']}")
        out.append("")
    out.append("RESULT slate_alloc " + " ".join(verdicts or ["COLLECTING"]) +
               "".join(f" covered_{L['league']}={L['covered']}/{L['games']}" for L in res["leagues"]))
    return "\n".join(out)


def share_lines(rows):
    """Count-and-percent lines for the live feed's evidence share (the engine's own pooled posterior, loaded as a throwaway copy). Percentages only,
    no dollar amounts. Any problem: one line saying the share could not be worked out."""
    try:
        import slate_manage_report as SMR  # noqa: E402  (same folder)
        E, cleanup = SMR.load_engine(None)
    except Exception as err:
        return ["slate feed share: unavailable (%s)" % type(err).__name__, "RESULT slate_alloc_share unavailable"]
    try:
        settled = [r for r in rows if r.get("won") is not None]
        post = E.salloc_post(settled)
        out, parts = ["slate feed evidence share (a league not yet QUALIFIES is fed in a stable share of its picked bets; QUALIFIES = all):"], []
        for lg in sorted({r.get("league") for r in settled if isinstance(r.get("league"), str)}):
            v = E.salloc_gate_rows(settled, lg).get("verdict")
            fr = E.salloc_share_frac(v, post, lg)
            d = (post.get("leagues") or {}).get(lg) or post.get("pool") or {}
            out.append("  %s: %.0f%% (%s, chance the slate beats the buys %.0f%%, %d game-clusters)" % (lg, 100.0 * fr, v, 100.0 * d.get("p", 0.5), d.get("n", 0)))
            parts.append("%s=%.0f%%" % (lg, 100.0 * fr))
        day1 = E.salloc_share_frac("COLLECTING", post, None)
        out.append("  any league with no record yet: %.0f%%" % (100.0 * day1))
        out.append("RESULT slate_alloc_share " + (" ".join(parts) or "none") + " other=%.0f%%" % (100.0 * day1))
        return out
    except Exception as err:
        return ["slate feed share: could not be worked out (%s)" % type(err).__name__, "RESULT slate_alloc_share unavailable"]
    finally:
        cleanup()


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--db", default=os.path.expanduser("~/combowatch/combo_history.db"))
    ap.add_argument("--boot", type=int, default=2000, help="bootstrap resamples")
    a = ap.parse_args(argv)
    try:
        rows = load(a.db)
    except sqlite3.Error as err:
        print(f"cannot read the log: {type(err).__name__}")
        return 1
    print(render(analyse(rows, max(100, a.boot))))
    if rows:
        print("\n".join(share_lines(rows)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
