#!/usr/bin/env python3
"""Leg-miss combo pricing report (shadow, measure only). READ-ONLY and offline: it reuses resting_bid_replay's private
read-only copy of the history file, makes no network call, places no order, never imports the engine and changes no live
behavior. Run it on a COPY of combo_history.db:

    python3 tools/leg_miss_report.py --db ~/combowatch/combo_history.db [--json] [--out FILE]

Question: Kalshi combos that let one or more legs miss and still pay (`allowed_leg_misses` above 0, the "1MISS" collection
now, the planned "2MISS" collection from 2027-01-01) are not "every pick must hit". Is Kalshi's price for them fair against
OUR leg-probability model? The engine refuses to buy or value these combos today (#910), so this tool only measures.

Method: it reads the `quotes` table (every combo quote seen: legs as [ticker, market chance, our fair chance], stake, pays).
A row counts as a leg-miss quote when it says so: an optional `allowed_leg_misses` (or `misses`) column above 0, else a
`MISS` marker in the row's source or in a leg ticker (`2MISS` means 2). Our chance that the combo pays is the chance at
most k of the n legs miss, from each leg's own chance (fair if recorded, else market) treating legs as independent (a
Poisson-binomial). Kalshi's implied chance is stake / pays. Gap = our chance minus the implied chance, in cents per $1 of
payout: positive means Kalshi charges LESS than our model says it is worth.

CAVEATS (printed): legs in one game are correlated and independence understates how often they miss together, so the gap is a
rough guide; quote prices exclude the fee; the stored `outcome` column assumes every pick must hit, so it is NEVER used for
these combos; a quote is not a fill. Nothing here is read by the app, and no order is ever placed.

Output is counts and cents only: no ticker, no game name, no dollar balance.
"""
import argparse
import importlib.util
import json
import re
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("resting_bid_replay_for_leg_miss", HERE / "resting_bid_replay.py")
R = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(R)

MIN_QUOTES = 200               # fewer leg-miss quotes than this: the verdict is always INCONCLUSIVE
FAIR_BAND_CENTS = 2.0          # a mean gap inside plus or minus this is called fair
MISS_COLS = ("allowed_leg_misses", "misses")
MISS_RE = re.compile(r"(\d+)\s*MISS", re.I)


def misses_from_text(*texts):
    """Allowed misses named in a source or ticker: '2MISS' is 2, a bare 'MISS' is 1, nothing is 0."""
    for t in texts:
        if t and "MISS" in str(t).upper():
            m = MISS_RE.search(str(t))
            return int(m.group(1)) if m and int(m.group(1)) > 0 else 1
    return 0


def at_most_k_miss(chances, k):
    """Chance that no more than k legs miss, each leg hitting with its own chance, independent (Poisson-binomial)."""
    dist = [1.0]                                    # dist[j] = chance exactly j legs missed so far
    for p in chances:
        p = min(1.0, max(0.0, p))
        nxt = [0.0] * (len(dist) + 1)
        for j, w in enumerate(dist):
            nxt[j] += w * p
            nxt[j + 1] += w * (1 - p)
        dist = nxt
    return sum(dist[:k + 1])


def load_quotes(db):
    """[(k, n, our chance, implied chance)] for every leg-miss quote that has usable numbers; plus counts of rows skipped."""
    have = R.columns(db, "quotes")
    col = next((c for c in MISS_COLS if c in have), None)
    sources = [f"select source, legs, stake, pays, {col or 'null'} as m_ from quotes"]
    # (#168) combos the engine refused for allowing leg misses keep their price in their own table, never in `quotes`
    if "refused_quotes" in R.tables(db) and not R.need(db, "refused_quotes", ["source", "legs", "stake", "pays", "allowed_leg_misses"]):
        sources.append("select source, legs, stake, pays, allowed_leg_misses as m_ from refused_quotes")
    out, skipped = [], 0
    for r in (row for q in sources for row in db.execute(q)):
        try:
            legs = json.loads(r["legs"] or "[]")
        except (TypeError, ValueError):
            legs = []
        k = 0
        if r["m_"] is not None:
            try:
                k = int(r["m_"])
            except (TypeError, ValueError):
                k = 0
        if k <= 0:
            k = misses_from_text(r["source"], *[l[0] for l in legs if isinstance(l, list) and l])
        if k <= 0:
            continue
        chances = []
        for l in legs:
            try:
                p = float(l[2]) if len(l) > 2 and l[2] else float(l[1])
            except (TypeError, ValueError, IndexError):
                p = 0.0
            chances.append(p)
        try:
            stake, pays = float(r["stake"]), float(r["pays"])
        except (TypeError, ValueError):
            skipped += 1
            continue
        if not chances or any(p <= 0 for p in chances) or stake <= 0 or pays <= 0 or stake >= pays:
            skipped += 1
            continue
        out.append((k, len(chances), at_most_k_miss(chances, k), stake / pays))
    return out, skipped


def verdict(n, mean_gap):
    if n < MIN_QUOTES:
        return "INCONCLUSIVE"
    if mean_gap > FAIR_BAND_CENTS:
        return "KALSHI_CHEAP"
    if mean_gap < -FAIR_BAND_CENTS:
        return "KALSHI_RICH"
    return "FAIR"


def run(path):
    db, cleanup, note = R.open_copy(path)
    try:
        why = R.need(db, "quotes", ["source", "legs", "stake", "pays"])
        if why:
            return {"error": why, "verdict": "NO_DATA"}
        rows, skipped = load_quotes(db)
    finally:
        cleanup()
    if not rows:
        return {"source": note, "quotes": 0, "skipped": skipped, "by_misses": {}, "verdict": "NO_DATA"}
    gaps = sorted((q - px) * 100 for _k, _n, q, px in rows)
    mean_gap = sum(gaps) / len(gaps)
    return {
        "source": note, "quotes": len(rows), "skipped": skipped, "by_misses": dict(sorted(Counter(r[0] for r in rows).items())),
        "mean_our_chance": round(sum(r[2] for r in rows) / len(rows), 4),
        "mean_kalshi_chance": round(sum(r[3] for r in rows) / len(rows), 4),
        "gap_cents_mean": round(mean_gap, 3), "gap_cents_median": round(R.quantile(gaps, 0.5), 3),
        "share_kalshi_cheap": round(sum(1 for g in gaps if g > 0) / len(gaps), 4),
        "verdict": verdict(len(rows), mean_gap),
        "assumptions": {"fair_band_cents": FAIR_BAND_CENTS, "min_quotes": MIN_QUOTES,
                        "caveats": "legs treated as independent; quote prices exclude the fee; stored outcome not used; a quote is not a fill"},
    }


def render(res):
    if res["verdict"] == "NO_DATA":
        why = res.get("error") or "no combo quote in the history says it allows a leg to miss"
        return (f"Leg-miss combo pricing report: no data yet ({why}).\n"
                "The engine refuses these combos today, so nothing is recorded until a quote carries the miss count.\n"
                "RESULT leg_miss_counts: quotes=0\nRESULT leg_miss_verdict: NO_DATA (no data yet)\n")
    a = res["assumptions"]
    by = " ".join(f"{k}miss={v}" for k, v in res["by_misses"].items())
    lines = ["Leg-miss combo pricing report (read-only, offline, cents and counts only)", f"source: {res['source']}",
             f"leg-miss quotes: {res['quotes']} ({by}); rows skipped for unusable numbers: {res['skipped']}",
             f"our mean chance it pays: {res['mean_our_chance']}  Kalshi's implied: {res['mean_kalshi_chance']}",
             f"gap (ours minus Kalshi's) cents per dollar of payout: mean {res['gap_cents_mean']}  median {res['gap_cents_median']}  "
             f"share of quotes where Kalshi is cheaper than our model: {res['share_kalshi_cheap']}",
             f"assumptions: fair band plus or minus {a['fair_band_cents']} cents; needs {a['min_quotes']} quotes", f"caveats: {a['caveats']}",
             "Positive gap means Kalshi charges less than our model says it is worth. A guide, not a profit estimate. Nothing here trades.",
             f"RESULT leg_miss_counts: quotes={res['quotes']} {by}".rstrip(),
             f"RESULT leg_miss_verdict: {res['verdict']}"]
    return "\n".join(lines) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--db", required=True)
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--out")
    a = ap.parse_args(argv)
    try:
        res = run(a.db)
    except FileNotFoundError as e:
        print(f"leg_miss_report: {e}")
        return 2
    txt = json.dumps(res, indent=2) + "\n" if a.json else render(res)
    if a.out:
        Path(a.out).write_text(txt)
    sys.stdout.write(txt)
    return 0


if __name__ == "__main__":
    sys.exit(main())
