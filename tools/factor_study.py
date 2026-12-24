#!/usr/bin/env python3
"""Multi-factor pattern mining for win likelihood, MEASURE-ONLY (issue #1313).

Pete's question: is there any factor (rest, weather, toss/deferral, referee, travel, ...) or pair of factors that predicts the
winner BEYOND the market price, out of sample, by more than the fees? Many factors guarantee false patterns, so the tool is
built around not fooling itself:

  * Every game is one row: outcome (home won), the market's home win chance `p` (a closing line or a Kalshi mid) and a set of
    binary "cells" (factor flags known BEFORE the game: "home rest >= 10 days", "wind >= 15 mph", "home receives the 2nd half" ...).
  * The market is first RE-CALIBRATED on the training window only (Platt: a + b * logit p), so a factor is not credited for
    undoing the favourite-longshot bias. Residual = outcome - recalibrated market chance.
  * Time-ordered split: the first `--train-frac` of games by date are the training window, the rest is the test window. The
    direction of a cell's effect is picked on the training window only; the test window is scored ONCE.
  * Every single cell and every PAIR of cells is tested (one family per sport). p-value = one-sided z test of the test-window
    mean residual in the training direction. Benjamini-Hochberg (q = 0.10) is applied over the WHOLE family.
  * Shuffled-label baseline: the whole pipeline is repeated with the factor flags shuffled across games inside each season
    (keeps the factors' correlations, destroys any link to the outcome). The number of BH "discoveries" noise makes is
    printed next to the real one, so a real count that is no bigger than noise is read as no signal.
  * A regularized joint model (logistic on logit(market) plus an intercept, L1 + L2 by ISTA, strength picked on the last part
    of the training window) is scored out of sample against the same model WITHOUT the factors, with a game bootstrap interval
    and its own shuffled baseline.
  * Only cells that pass BH are checked against fees: buy the side the training direction points at, at the market price plus
    half a cent of spread, pay Kalshi's taker fee 0.07 * p * (1 - p) per contract, hold to settlement; report the net cents
    per contract with a bootstrap interval. "Survives fees" needs the lower end of that interval above zero.

Nothing here trades, writes a setting or touches the app. Aggregates only are printed or written (no game ids, no dates of
single games). Core is stdlib only (py39); the loaders read files outside the repo (default ~/dev/research) and import pandas
lazily, so run real data with a Python that has pandas + pyarrow (the nba / nfl-toss loaders).

    python3 tools/factor_study.py nfl [--kalshi] [--out results.json]
    python3 tools/factor_study.py nba | soccer | mlb | all
    python3 tools/factor_study.py selftest        # planted-signal sanity run, no data files needed
"""
import argparse
import csv
import gzip
import itertools
import json
import math
import os
import random
import sys
from collections import defaultdict
from pathlib import Path

RESEARCH = Path(os.environ.get("FACTOR_RESEARCH", str(Path.home() / "dev" / "research")))
CACHE = Path(os.environ.get("FACTOR_CACHE", str(RESEARCH / "factor-study")))
FEE_RATE = 0.07            # Kalshi taker fee per contract = 0.07 * p * (1 - p), the app's own unrounded form
HALF_SPREAD = 0.01         # one tick: we pay the ask, not the mid
Q = 0.10                   # Benjamini-Hochberg false discovery rate


# ------------------------------------------------------------------ small maths
def sigmoid(x):
    if x >= 0:
        return 1.0 / (1.0 + math.exp(-x))
    e = math.exp(x)
    return e / (1.0 + e)


def logit(p):
    p = min(max(p, 1e-6), 1 - 1e-6)
    return math.log(p / (1 - p))


def norm_sf(z):
    return 0.5 * math.erfc(z / math.sqrt(2.0))


def mean_se(xs):
    n = len(xs)
    if n == 0:
        return 0.0, float("inf")
    m = sum(xs) / n
    if n < 2:
        return m, float("inf")
    v = sum((x - m) ** 2 for x in xs) / (n - 1)
    return m, math.sqrt(v / n)


def fee(price):
    return FEE_RATE * price * (1.0 - price)


def bh(pvals, q=Q):
    """Benjamini-Hochberg: the set of indices whose p-value is rejected at false discovery rate q."""
    m = len(pvals)
    order = sorted(range(m), key=lambda i: pvals[i])
    cut = 0
    for rank, i in enumerate(order, 1):
        if pvals[i] <= q * rank / m:
            cut = rank
    return {order[k] for k in range(cut)}


def bootstrap_ci(xs, reps=400, seed=7, alpha=0.05):
    """Percentile interval of the mean, resampling games."""
    n = len(xs)
    if n < 2:
        return (float("nan"), float("nan"))
    rng = random.Random(seed)
    ms = []
    for _ in range(reps):
        ms.append(sum(xs[rng.randrange(n)] for _ in range(n)) / n)
    ms.sort()
    return ms[int(alpha / 2 * reps)], ms[min(reps - 1, int((1 - alpha / 2) * reps))]


# ------------------------------------------------------------------ rows
# A row: {"d": "YYYY-MM-DD", "s": season, "y": 1/0 home won, "p": market home win chance in (0,1), "c": set(cell names)}
def split_by_date(rows, train_frac):
    """Time-ordered split; one date is never split across the boundary. Returns (train, test)."""
    rows = sorted(rows, key=lambda r: r["d"])
    k = max(1, min(len(rows) - 1, int(len(rows) * train_frac)))
    while k > 1 and rows[k - 1]["d"] == rows[k]["d"]:
        k -= 1
    return rows[:k], rows[k:]


def platt_fit(train, iters=60):
    """a + b * logit(p) fitted on the training window only (Newton, 2 parameters)."""
    a, b = 0.0, 1.0
    xs = [logit(r["p"]) for r in train]
    ys = [r["y"] for r in train]
    for _ in range(iters):
        g0 = g1 = h00 = h01 = h11 = 0.0
        for x, y in zip(xs, ys):
            q = sigmoid(a + b * x)
            w = q * (1 - q)
            g0 += q - y
            g1 += (q - y) * x
            h00 += w
            h01 += w * x
            h11 += w * x * x
        h00 += 1e-6
        h11 += 1e-6
        det = h00 * h11 - h01 * h01
        if abs(det) < 1e-12:
            break
        da = (h11 * g0 - h01 * g1) / det
        db = (h00 * g1 - h01 * g0) / det
        a, b = a - da, b - db
        if abs(da) + abs(db) < 1e-8:
            break
    return a, b


def calibrate(rows, ab):
    a, b = ab
    for r in rows:
        r["q"] = sigmoid(a + b * logit(r["p"]))


# ------------------------------------------------------------------ the family of tests
def cell_index(rows):
    idx = defaultdict(set)
    for i, r in enumerate(rows):
        for c in r["c"]:
            idx[c].add(i)
    return idx


def family(train, test, min_train=60, min_test=60, pairs=True, flags=None):
    """All single and pair cells with enough games in BOTH windows. `flags` (optional) replaces row i's cell set with
    flags[i] (used by the shuffled baseline). Returns a list of test dicts (no p-value correction yet). Indices in
    t["idx"] count train rows first, then test rows."""
    n_tr = len(train)
    rows = train + test
    if flags is not None:
        idx = defaultdict(set)
        for i, cs in enumerate(flags):
            for c in cs:
                idx[c].add(i)
    else:
        idx = cell_index(rows)
    res = [r["y"] - r["q"] for r in rows]
    singles = sorted(c for c, s in idx.items()
                     if sum(1 for i in s if i < n_tr) >= min_train and sum(1 for i in s if i >= n_tr) >= min_test)
    cells = [(c,) for c in singles]
    if pairs:
        cells += list(itertools.combinations(singles, 2))
    out = []
    for key in cells:
        s = idx[key[0]] if len(key) == 1 else idx[key[0]] & idx[key[1]]
        if len(key) == 2 and (len(s) == len(idx[key[0]]) or len(s) == len(idx[key[1]])):
            continue                                    # a pair that is just one of its parts adds no new test
        tr = [res[i] for i in s if i < n_tr]
        te = [res[i] for i in s if i >= n_tr]
        if len(tr) < min_train or len(te) < min_test:
            continue
        # The effect is the cell's mean residual MINUS the other games' mean residual in the same window, so a window-wide
        # drift in the market (or in the fit) cannot masquerade as a factor. Welch standard error.
        rest_tr = [res[i] for i in range(n_tr) if i not in s]
        rest_te = [res[i] for i in range(n_tr, len(res)) if i not in s]
        if len(rest_tr) < 2 or len(rest_te) < 2:
            continue
        e_tr = sum(tr) / len(tr) - sum(rest_tr) / len(rest_tr)
        sign = 1.0 if e_tr >= 0 else -1.0
        m1, se1 = mean_se(te)
        m0, se0 = mean_se(rest_te)
        m, se = m1 - m0, math.sqrt(se1 ** 2 + se0 ** 2)
        z = sign * m / se if se and se != float("inf") else 0.0
        out.append({"cell": key, "n_train": len(tr), "n_test": len(te), "train_effect": e_tr, "test_effect": m,
                    "se": se, "sign": sign, "z": z, "p": norm_sf(z), "idx": s})
    return out


def shuffled_flags(rows, rng):
    """Cell sets moved to other games of the SAME season (correlations between cells are kept, the outcome link is not)."""
    by = defaultdict(list)
    for i, r in enumerate(rows):
        by[r["s"]].append(i)
    flags = [None] * len(rows)
    for ids in by.values():
        perm = ids[:]
        rng.shuffle(perm)
        for a, b in zip(ids, perm):
            flags[a] = rows[b]["c"]
    return flags


def fee_check(test_rows, sign):
    """Net dollars per contract if these test-window games were bought on the training direction at the market price plus
    half a cent, fee at that price, held to settlement. Returns (mean, lo, hi)."""
    nets = []
    for r in test_rows:
        if sign > 0:
            price = min(0.99, r["p"] + HALF_SPREAD)
            nets.append(r["y"] - price - fee(price))
        else:
            price = min(0.99, (1 - r["p"]) + HALF_SPREAD)
            nets.append((1 - r["y"]) - price - fee(price))
    lo, hi = bootstrap_ci(nets)
    return sum(nets) / len(nets), lo, hi


def season_agreement(rows, sign):
    """Share of seasons (with >= 15 games in the cell) whose mean residual has the training sign."""
    by = defaultdict(list)
    for r in rows:
        by[r["s"]].append(r["y"] - r["q"])
    good = tot = 0
    for v in by.values():
        if len(v) >= 15:
            tot += 1
            good += (sum(v) / len(v)) * sign > 0
    return good, tot


def run_family(rows, train_frac=0.6, nulls=20, seed=11, min_n=60, pairs=True, q=Q):
    """The whole single + pair study for one market on one set of rows. Returns a dict (aggregates only)."""
    if len(rows) < 4 * min_n:
        return {"error": "too few games (%d)" % len(rows), "games": len(rows)}
    train, test = split_by_date(rows, train_frac)
    ab = platt_fit(train)
    calibrate(train, ab)
    calibrate(test, ab)
    fam = family(train, test, min_n, min_n, pairs)
    n_single = sum(1 for t in fam if len(t["cell"]) == 1)
    keep = bh([t["p"] for t in fam], q) if fam else set()
    n_tr = len(train)
    hits = []
    for k in sorted(keep, key=lambda k: fam[k]["p"]):
        t = fam[k]
        members = [test[i - n_tr] for i in t["idx"] if i >= n_tr]
        fm, flo, fhi = fee_check(members, t["sign"])
        good, tot = season_agreement(members, t["sign"])
        hits.append({"cell": " & ".join(t["cell"]), "n_train": t["n_train"], "n_test": t["n_test"],
                     "train_effect_pp": round(100 * t["train_effect"], 2), "test_effect_pp": round(100 * t["test_effect"], 2),
                     "ci95_pp": [round(100 * (t["test_effect"] - 1.96 * t["se"]), 2), round(100 * (t["test_effect"] + 1.96 * t["se"]), 2)],
                     "p": t["p"], "net_cents": round(100 * fm, 2), "net_ci_cents": [round(100 * flo, 2), round(100 * fhi, 2)],
                     "survives_fees": bool(flo > 0), "seasons_agree": "%d/%d" % (good, tot)})
    rng = random.Random(seed)
    all_rows = train + test
    null_counts, null_min_p = [], []
    for _ in range(nulls):
        nf = family(train, test, min_n, min_n, pairs, flags=shuffled_flags(all_rows, rng))
        null_counts.append(len(bh([t["p"] for t in nf], q)) if nf else 0)
        null_min_p.append(min((t["p"] for t in nf), default=1.0))
    top = sorted(fam, key=lambda t: t["p"])[:8]
    return {"games": len(rows), "train_games": len(train), "test_games": len(test), "tests": len(fam), "single_tests": n_single,
            "pair_tests": len(fam) - n_single, "bh_q": q, "discoveries": len(keep), "hits": hits,
            "null_discoveries": null_counts, "null_runs": nulls,
            "null_smallest_p_median": sorted(null_min_p)[len(null_min_p) // 2] if null_min_p else None,
            "smallest_real_p": min((t["p"] for t in fam), default=None),
            "top_by_p": [{"cell": " & ".join(t["cell"]), "n_test": t["n_test"], "test_effect_pp": round(100 * t["test_effect"], 2),
                          "p": t["p"]} for t in top],
            "calibration": {"a": round(ab[0], 4), "b": round(ab[1], 4)}}


# ------------------------------------------------------------------ the joint (multi-factor) model
def _ll(y, q):
    q = min(max(q, 1e-9), 1 - 1e-9)
    return -(y * math.log(q) + (1 - y) * math.log(1 - q))


def fit_joint(rows, feats, l1, l2=0.002, iters=120):
    """Logistic on logit(p) offset + intercept + binary features by ISTA (L1 on the features only, L2 small).
    Returns (intercept, {feature: weight})."""
    n = len(rows)
    fs = set(feats)
    w = {f: 0.0 for f in feats}
    b0 = 0.0
    off = [logit(r["p"]) for r in rows]
    ys = [r["y"] for r in rows]
    xs = [[f for f in r["c"] if f in fs] for r in rows]
    step = 4.0 / (1 + max((len(x) for x in xs), default=0))        # 1 / Lipschitz bound of the mean log loss
    for _ in range(iters):
        g0 = 0.0
        g = defaultdict(float)
        for o, y, x in zip(off, ys, xs):
            e = sigmoid(o + b0 + sum(w[f] for f in x)) - y
            g0 += e
            for f in x:
                g[f] += e
        b0 -= step * g0 / n
        for f in feats:
            v = w[f] - step * (g[f] / n + l2 * w[f])
            thr = step * l1
            w[f] = 0.0 if abs(v) <= thr else v - math.copysign(thr, v)
    return b0, w


def joint_gain(train, test, feats, l1_grid=(0.0005, 0.002, 0.006), flags_tr=None, flags_te=None):
    """Out-of-sample mean log-loss gain of (market + factors) over (market + intercept), per test game."""
    def with_flags(rows, flags):
        return rows if flags is None else [dict(r, c=fl) for r, fl in zip(rows, flags)]
    tr, te = with_flags(train, flags_tr), with_flags(test, flags_te)
    k = int(len(tr) * 0.75)
    fit_part, val_part = tr[:k], tr[k:]
    best, best_l = None, l1_grid[0]
    for l1 in l1_grid:                                  # strength chosen on the last quarter of the TRAIN window
        b0, w = fit_joint(fit_part, feats, l1)
        v = sum(_ll(r["y"], sigmoid(logit(r["p"]) + b0 + sum(w[f] for f in r["c"] if f in w))) for r in val_part) / len(val_part)
        if best is None or v < best:
            best, best_l = v, l1
    b0, w = fit_joint(tr, feats, best_l)
    base0, _ = fit_joint(tr, [], 0.0)
    diffs = []
    for r in te:
        qm = sigmoid(logit(r["p"]) + b0 + sum(w[f] for f in r["c"] if f in w))
        qb = sigmoid(logit(r["p"]) + base0)
        diffs.append(_ll(r["y"], qb) - _ll(r["y"], qm))
    lo, hi = bootstrap_ci(diffs)
    return {"gain": sum(diffs) / len(diffs), "ci": (lo, hi), "l1": best_l,
            "nonzero": sorted((f for f, v in w.items() if v), key=lambda f: -abs(w[f]))[:6]}


def run_joint(rows, train_frac=0.6, nulls=3, seed=3, min_n=60):
    train, test = split_by_date(rows, train_frac)
    idx = cell_index(train + test)
    n_tr = len(train)
    feats = sorted(c for c, s in idx.items() if sum(1 for i in s if i < n_tr) >= min_n)
    if not feats:
        return {"error": "no cell with enough games"}
    real = joint_gain(train, test, feats)
    rng = random.Random(seed)
    allr = train + test
    nullg = []
    for _ in range(nulls):
        fl = shuffled_flags(allr, rng)
        nullg.append(joint_gain(train, test, feats, flags_tr=fl[:n_tr], flags_te=fl[n_tr:])["gain"])
    return {"features": len(feats), "gain_nats_per_game": round(real["gain"], 6), "ci95": [round(real["ci"][0], 6), round(real["ci"][1], 6)],
            "l1": real["l1"], "top_weights": real["nonzero"], "shuffled_gain_nats": [round(g, 6) for g in nullg],
            "beats_market": bool(real["ci"][0] > 0 and real["gain"] > max(nullg, default=0.0))}


def named_report(rows, names, train_frac=0.6):
    """PRE-SPECIFIED hypotheses (named before looking, e.g. Pete's toss example): the effect over ALL games and over the test
    window only, with a two-sided p. Each name is its own single pre-registered test, not part of the BH family."""
    train, test = split_by_date(rows, train_frac)
    calibrate(train, platt_fit(train))
    calibrate(test, platt_fit(train))
    out = []
    for nm in names:
        allm = [r for r in train + test if nm in r["c"]]
        resto = [r for r in train + test if nm not in r["c"]]
        tem = [r for r in test if nm in r["c"]]
        rest_te = [r for r in test if nm not in r["c"]]
        if len(allm) < 20 or len(resto) < 20:
            out.append({"cell": nm, "n_all": len(allm), "note": "too few games"})
            continue
        # cell minus the other games in the same window (a window-wide drift cannot masquerade as the factor)
        m1, s1 = mean_se([r["y"] - r["q"] for r in allm])
        m0, s0 = mean_se([r["y"] - r["q"] for r in resto])
        m, se = m1 - m0, math.sqrt(s1 ** 2 + s0 ** 2)
        if len(tem) > 1 and len(rest_te) > 1:
            t1, u1 = mean_se([r["y"] - r["q"] for r in tem])
            t0, u0 = mean_se([r["y"] - r["q"] for r in rest_te])
            mt, set_ = t1 - t0, math.sqrt(u1 ** 2 + u0 ** 2)
        else:
            mt, set_ = float("nan"), float("inf")
        out.append({"cell": nm, "n_all": len(allm), "effect_all_pp": round(100 * m, 2),
                    "ci95_all_pp": [round(100 * (m - 1.96 * se), 2), round(100 * (m + 1.96 * se), 2)],
                    "p_two_sided": 2 * norm_sf(abs(m / se)) if se else 1.0, "n_test": len(tem),
                    "effect_test_pp": round(100 * mt, 2) if mt == mt else None,
                    "ci95_test_pp": [round(100 * (mt - 1.96 * set_), 2), round(100 * (mt + 1.96 * set_), 2)] if mt == mt else None})
    return out


def study(rows, train_frac=0.6, nulls=20, seed=11, min_n=60, pairs=True, joint_nulls=3, named=()):
    out = run_family(rows, train_frac, nulls, seed, min_n, pairs)
    if "error" not in out:
        out["joint"] = run_joint(rows, train_frac, joint_nulls, seed, min_n)
        if named:
            out["named"] = named_report(rows, named, train_frac)
    return out


# ------------------------------------------------------------------ helpers shared by the loaders
def num(v):
    try:
        x = float(v)
        return x if math.isfinite(x) else None
    except (TypeError, ValueError):
        return None


def fav_cells(p, c, prefix="home"):
    """Market-price bucket cells (the price itself, so 'beyond the market' includes 'is the favourite shaded correctly')."""
    if p >= 0.65:
        c.add(prefix + " fav >=65%")
    elif p >= 0.55:
        c.add(prefix + " fav 55-65%")
    elif p > 0.45:
        c.add("pick-em 45-55%")
    elif p > 0.35:
        c.add(prefix + " dog 35-45%")
    else:
        c.add(prefix + " dog <=35%")


def group_excess(rows, keyf, name_hi, name_lo, min_prior=25, thr=0.06):
    """Leak-free group tendency (a referee): the group's mean (outcome - market) over STRICTLY EARLIER games only."""
    hist = defaultdict(list)
    for r in sorted(rows, key=lambda r: r["d"]):
        k = keyf(r)
        if k is None:
            continue
        h = hist[k]
        if len(h) >= min_prior:
            m = sum(h) / len(h)
            if m >= thr:
                r["c"].add(name_hi)
            elif m <= -thr:
                r["c"].add(name_lo)
        h.append(r["y"] - r["p"])


def ml_prob(ml):
    """American moneyline -> implied probability (with vig)."""
    ml = num(ml)
    if ml is None or ml == 0:
        return None
    return 100.0 / (ml + 100.0) if ml > 0 else -ml / (-ml + 100.0)


def days(d):
    from datetime import date
    return date(int(d[:4]), int(d[5:7]), int(d[8:10])).toordinal()


# ------------------------------------------------------------------ NFL loader
NFL_ALIAS = {"OAK": "LV", "SD": "LAC", "STL": "LA", "LAR": "LA", "WSH": "WAS", "JAC": "JAX"}
# code: (lat, lon, tz hours from UTC in standard time, altitude ft) of the team's home stadium region
NFL_TEAMS = {
    "ARI": (33.53, -112.26, -7, 1100), "ATL": (33.76, -84.40, -5, 1000), "BAL": (39.28, -76.62, -5, 30), "BUF": (42.77, -78.79, -5, 600),
    "CAR": (35.23, -80.85, -5, 750), "CHI": (41.86, -87.62, -6, 600), "CIN": (39.10, -84.52, -5, 500), "CLE": (41.51, -81.70, -5, 600),
    "DAL": (32.75, -97.09, -6, 600), "DEN": (39.74, -105.02, -7, 5280), "DET": (42.34, -83.05, -5, 600), "GB": (44.50, -88.06, -6, 640),
    "HOU": (29.68, -95.41, -6, 40), "IND": (39.76, -86.16, -5, 715), "JAX": (30.32, -81.64, -5, 10), "KC": (39.05, -94.48, -6, 750),
    "LV": (36.09, -115.18, -8, 2000), "LAC": (33.95, -118.34, -8, 100), "LA": (33.95, -118.34, -8, 100), "MIA": (25.96, -80.24, -5, 10),
    "MIN": (44.97, -93.26, -6, 830), "NE": (42.09, -71.26, -5, 270), "NO": (29.95, -90.08, -6, 5), "NYG": (40.81, -74.07, -5, 10),
    "NYJ": (40.81, -74.07, -5, 10), "PHI": (39.90, -75.17, -5, 10), "PIT": (40.45, -80.02, -5, 730), "SF": (37.40, -121.97, -8, 20),
    "SEA": (47.60, -122.33, -8, 10), "TB": (27.98, -82.50, -5, 10), "TEN": (36.17, -86.77, -6, 400), "WAS": (38.91, -76.86, -5, 50)}


def nfl_team(code):
    code = (code or "").upper()
    return NFL_ALIAS.get(code, code)


def haversine_mi(a, b):
    la1, lo1, la2, lo2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 3959 * 2 * math.asin(math.sqrt(h))


def nfl_row(g, home_recv_2h=None, weather=None):
    """One nflverse games.csv row (dict of strings) -> study row, or None if it has no result or no closing moneyline.
    `weather` ({"temp": F, "wind": mph}) fills an OUTDOOR game whose recorded weather is blank."""
    hs, as_ = num(g.get("home_score")), num(g.get("away_score"))
    if hs is None or as_ is None or hs == as_:
        return None
    ph, pa = ml_prob(g.get("home_moneyline")), ml_prob(g.get("away_moneyline"))
    if ph is None or pa is None:
        return None
    p = ph / (ph + pa)
    c = set()
    fav_cells(p, c)
    home, away = nfl_team(g.get("home_team")), nfl_team(g.get("away_team"))
    hr, ar = num(g.get("home_rest")), num(g.get("away_rest"))
    if hr is not None and ar is not None:
        if hr >= 10:
            c.add("home rest >=10d (bye)")
        if ar >= 10:
            c.add("away rest >=10d (bye)")
        if hr - ar >= 3:
            c.add("home rest edge >=3d")
        if ar - hr >= 3:
            c.add("away rest edge >=3d")
        if hr <= 5:
            c.add("home short week (<=5d)")
    if str(g.get("div_game")) == "1":
        c.add("division game")
    wd, gt = g.get("weekday"), g.get("gametime") or ""
    if wd == "Thursday":
        c.add("Thursday game")
    if wd == "Monday":
        c.add("Monday game")
    if gt >= "19:00" and wd in ("Sunday", "Monday", "Thursday", "Saturday"):
        c.add("primetime (>=19:00 ET)")
    if gt and gt < "13:30" and wd == "Sunday":
        c.add("early Sunday window")
    wk = num(g.get("week")) or 0
    if g.get("game_type") != "REG":
        c.add("playoff")
    elif wk >= 14:
        c.add("late season (wk>=14)")
    elif wk <= 2:
        c.add("early season (wk<=2)")
    roof, surf = g.get("roof") or "", g.get("surface") or ""
    outdoor = roof in ("outdoors", "open")
    if roof in ("dome", "closed"):
        c.add("dome / closed roof")
    if surf.startswith("grass"):
        c.add("natural grass")
    elif surf:
        c.add("artificial turf")
    temp, wind = num(g.get("temp")), num(g.get("wind"))
    if weather and outdoor:
        temp = weather.get("temp") if temp is None else temp
        wind = weather.get("wind") if wind is None else wind
    if outdoor:
        if temp is not None and temp <= 32:
            c.add("outdoor <=32F")
        if temp is not None and temp >= 80:
            c.add("outdoor >=80F")
        if wind is not None and wind >= 15:
            c.add("outdoor wind >=15mph")
        if wind is not None and wind >= 10:
            c.add("outdoor wind >=10mph")
    th, ta = NFL_TEAMS.get(home), NFL_TEAMS.get(away)
    if th and ta:
        if th[3] >= 4000:
            c.add("altitude home (DEN)")
        if haversine_mi(th, ta) >= 1500:
            c.add("away travels >=1500mi")
        if ta[2] - th[2] <= -2 and gt and gt < "13:30":
            c.add("west team plays early east game")
        if ta[2] - th[2] >= 2:
            c.add("east team travels west")
    if home_recv_2h is True:
        c.add("home receives 2nd-half kickoff")
        if p >= 0.55:
            c.add("home recv 2H & fav>=55%")
        if p < 0.45:
            c.add("home dog & recv 2H")
    elif home_recv_2h is False:
        c.add("away receives 2nd-half kickoff")
        if p >= 0.55:
            c.add("home fav>=55% & away recv 2H")
    return {"d": g["gameday"], "s": int(g["season"]), "y": 1 if hs > as_ else 0, "p": p, "c": c, "ref": g.get("referee") or None,
            "home": home, "away": away, "gt": gt}


def load_nfl_toss(raw_dir):
    """{nflverse game_id: True if the home team receives the 2nd-half kickoff}. nflverse pbp has `home_opening_kickoff`
    (1 when the home team received the opening kickoff), so the 2nd-half receiver is the other team in a normal game. This is a
    PROXY for 'won the toss and deferred': the toss itself (winner and choice) is not in the nflverse data."""
    import pandas as pd
    out = {}
    for f in sorted(Path(raw_dir).glob("play_by_play_*.parquet")):
        d = pd.read_parquet(f, columns=["game_id", "home_opening_kickoff"]).dropna().drop_duplicates("game_id")
        for gid, v in zip(d["game_id"], d["home_opening_kickoff"]):
            out[gid] = (int(v) == 0)
    return out


def load_kalshi_nfl(kdir, rows_by_key):
    """Kalshi pre-game mid (1 hour before kickoff) per nflverse game: {key: p}. kdir = ~/dev/research/kalshi-history.
    rows_by_key: {(gameday, home, away): row}. Prices in the candle files are in 1/10000 dollars."""
    from datetime import datetime, timezone
    from zoneinfo import ZoneInfo
    mo = {m: i + 1 for i, m in enumerate("JAN FEB MAR APR MAY JUN JUL AUG SEP OCT NOV DEC".split())}
    by_day = defaultdict(list)
    for key in rows_by_key:
        by_day[key[0]].append(key)
    out = {}
    for f in (Path(kdir) / "candles").glob("KXNFLGAME-*.json.gz"):
        parts = f.name[:-8].split("-")
        if len(parts) != 3 or parts[1][2:5] not in mo:
            continue
        ev, side = parts[1], parts[2]
        day = "20%s-%02d-%s" % (ev[:2], mo[ev[2:5]], ev[5:7])
        hit = next((k for k in by_day.get(day, []) if nfl_team(k[2]) + nfl_team(k[1]) == ev[7:] or k[2] + k[1] == ev[7:]), None)
        if hit is None or nfl_team(side) != nfl_team(hit[1]):          # only the home-team market; the other side mirrors it
            continue
        try:
            dt = datetime.strptime(day + " " + (rows_by_key[hit]["gt"] or "13:00"), "%Y-%m-%d %H:%M").replace(tzinfo=ZoneInfo("America/New_York"))
            candles = json.load(gzip.open(f))["rows"]
        except (OSError, ValueError, KeyError):
            continue
        t0 = dt.astimezone(timezone.utc).timestamp() - 3600
        best = None
        for r in candles:
            if r[0] <= t0 and r[1] is not None and r[2] is not None:
                best = r
        if best and t0 - best[0] <= 6 * 3600 and 0 < best[1] < best[2] < 10000 and best[2] - best[1] <= 1000:
            out[hit] = (best[1] + best[2]) / 20000.0
    return out


def load_nfl(research=None, kalshi=False, weather_fill=None):
    research = Path(research or RESEARCH)
    if weather_fill is None:                                  # backfilled Open-Meteo weather (tools/factor_backfill.py nfl-weather), if any
        try:
            weather_fill = json.loads((CACHE / "nfl_weather.json").read_text())
        except (OSError, ValueError):
            weather_fill = {}
    games = research / "nfl" / "raw" / "games.csv"
    if not games.exists():
        games = research / "model-vs-line" / "games.csv"
    toss = {}
    try:
        toss = load_nfl_toss(research / "nfl" / "raw")
    except (ImportError, OSError, ValueError):
        pass
    rows, by_key = [], {}
    for g in csv.DictReader(open(games, newline="")):
        r = nfl_row(g, toss.get(g.get("game_id")), (weather_fill or {}).get(g.get("game_id")))
        if r:
            rows.append(r)
            by_key[(g["gameday"], g["home_team"], g["away_team"])] = r
    group_excess(rows, lambda r: r["ref"], "referee historically favours home", "referee historically favours away")
    meta = {"source": "nflverse closing moneyline, de-vigged (sportsbook close, not Kalshi)", "toss_games": len(toss)}
    krows = []
    if kalshi:
        for k, p in load_kalshi_nfl(research / "kalshi-history", by_key).items():
            r = dict(by_key[k])
            r["p"] = p
            c = {n for n in r["c"] if " fav " not in n and " dog " not in n and not n.startswith("pick-em") and "fav>=55%" not in n and "dog &" not in n}
            fav_cells(p, c)
            if "home receives 2nd-half kickoff" in c and p >= 0.55:
                c.add("home recv 2H & fav>=55%")
            if "home receives 2nd-half kickoff" in c and p < 0.45:
                c.add("home dog & recv 2H")
            if "away receives 2nd-half kickoff" in c and p >= 0.55:
                c.add("home fav>=55% & away recv 2H")
            r["c"] = c
            krows.append(r)
    return rows, krows, meta


# ------------------------------------------------------------------ NBA loader
def load_nba(research=None):
    import pandas as pd
    research = Path(research or RESEARCH)
    d = pd.read_parquet(research / "basketball" / "built" / "nba_games.parquet")
    d = d[d["pre_margin"].notna() & d["home_win"].notna()].sort_values("date")
    # market chance from the closing spread: a logistic of the spread with the slope fitted on the first 60% by date
    head = d.iloc[:int(len(d) * 0.6)]
    k = 0.15
    for _ in range(40):                                     # 1-parameter Newton on the slope
        g = h = 0.0
        for m, y in zip(head["pre_margin"], head["home_win"]):
            q = sigmoid(k * m)
            g += (q - y) * m
            h += q * (1 - q) * m * m
        k -= g / (h + 1e-9)
    fouls_hi = d["crew_fouls"].quantile(0.8)
    dev_hi, dev_lo = d["crew_dev"].quantile(0.8), d["crew_dev"].quantile(0.2)
    rows = []
    for r in d.itertuples(index=False):
        p = sigmoid(k * float(r.pre_margin))
        c = set()
        fav_cells(p, c)
        rh, ra = num(r.rest_h), num(r.rest_a)
        if rh is not None and rh <= 1:
            c.add("home back-to-back")
        if ra is not None and ra <= 1:
            c.add("away back-to-back")
        if rh is not None and ra is not None:
            if rh - ra >= 2:
                c.add("home rest edge >=2d")
            if ra - rh >= 2:
                c.add("away rest edge >=2d")
            if rh <= 1 and ra >= 2:
                c.add("home B2B vs rested away")
            if ra <= 1 and rh >= 2:
                c.add("away B2B vs rested home")
        if bool(r.is_post):
            c.add("playoffs")
        if bool(r.neutral):
            c.add("neutral site")
        dt = str(r.date)[:10]
        mth = int(dt[5:7])
        if mth in (10, 11):
            c.add("Oct-Nov")
        if mth in (3, 4):
            c.add("Mar-Apr")
        cd = num(r.crew_dev)
        if cd is not None:
            if cd >= dev_hi:
                c.add("crew calls many more fouls than average")
            if cd <= dev_lo:
                c.add("crew calls fewer fouls than average")
        cf = num(r.crew_fouls)
        if cf is not None and cf >= fouls_hi:
            c.add("high-foul crew")
        ph, pa = num(r.pace_prior_h), num(r.pace_prior_a)
        if ph is not None and pa is not None and ph + pa >= 200:
            c.add("both teams fast (pace prior)")
        tot = num(r.pre_total)
        if tot is not None and tot >= 230:
            c.add("high total (>=230)")
        if tot is not None and tot <= 215:
            c.add("low total (<=215)")
        rows.append({"d": dt, "s": int(r.season), "y": int(r.home_win), "p": p, "c": c})
    return rows, [], {"source": "closing spread -> logistic chance (nba_games.parquet); Kalshi NBA mid not joined", "slope": round(k, 4)}


# ------------------------------------------------------------------ soccer and MLB loaders (cached backfill files)
def load_soccer(cache=None):
    cache = Path(cache or CACHE) / "soccer"
    files = sorted(cache.glob("*_*.csv")) if cache.exists() else []
    rows = []
    for f in files:
        lg = f.name.split("_")[0]
        for g in csv.DictReader(open(f, newline="", encoding="utf-8-sig", errors="replace")):
            try:
                dd = g["Date"].split("/")
                yr = int(dd[2]) + (2000 if len(dd[2]) == 2 else 0)
                day = "%04d-%02d-%02d" % (yr, int(dd[1]), int(dd[0]))
            except (KeyError, ValueError, IndexError):
                continue
            h = num(g.get("PSCH") or g.get("AvgCH") or g.get("B365CH"))
            dr = num(g.get("PSCD") or g.get("AvgCD") or g.get("B365CD"))
            a = num(g.get("PSCA") or g.get("AvgCA") or g.get("B365CA"))
            if not (h and dr and a) or g.get("FTR") not in ("H", "D", "A"):
                continue
            inv = [1 / h, 1 / dr, 1 / a]
            rows.append({"d": day, "s": yr if int(day[5:7]) >= 7 else yr - 1, "y": 1 if g["FTR"] == "H" else 0, "p": inv[0] / sum(inv),
                         "c": set(), "ref": g.get("Referee") or None, "lg": lg, "home": g["HomeTeam"], "away": g["AwayTeam"],
                         "t": g.get("Time") or ""})
    rows.sort(key=lambda r: r["d"])
    last = {}
    for r in rows:
        c = r["c"]
        fav_cells(r["p"], c)
        c.add("league " + r["lg"])
        for side in ("home", "away"):
            prev = last.get(r[side])
            if prev:
                dd = days(r["d"]) - days(prev)
                if dd <= 3:
                    c.add(side + " played <=3 days ago")
                if dd >= 10:
                    c.add(side + " rested >=10 days")
        last[r["home"]] = last[r["away"]] = r["d"]
        from datetime import date
        if date.fromordinal(days(r["d"])).weekday() in (1, 2, 3):
            c.add("midweek match")
        if r["t"] >= "19:00":
            c.add("evening kickoff")
        mth = int(r["d"][5:7])
        if mth in (12, 1, 2):
            c.add("winter month")
        if mth in (4, 5):
            c.add("run-in (Apr-May)")
        if mth in (8, 9):
            c.add("season start (Aug-Sep)")
    group_excess(rows, lambda r: r["ref"], "referee historically favours home", "referee historically favours away")
    return rows, [], {"source": "football-data.co.uk results + closing odds (Pinnacle, else average), 3-way de-vigged", "files": len(files)}


def load_mlb(cache=None):
    """MLB games from the cached MLB Stats API schedule files. There is NO free market price here: the baseline is a
    home-field Elo built from earlier games only, so findings are 'beyond a simple strength model', NOT 'beyond the market'."""
    cache = Path(cache or CACHE) / "mlb"
    games = []
    for f in sorted(cache.glob("sched_*.json")) if cache.exists() else []:
        try:
            js = json.load(open(f))
        except (OSError, ValueError):
            continue
        for day in js.get("dates", []):
            for g in day.get("games", []):
                if g.get("status", {}).get("detailedState") != "Final" or g.get("gameType") != "R":
                    continue
                hs, as_ = g["teams"]["home"].get("score"), g["teams"]["away"].get("score")
                if hs is None or as_ is None or hs == as_:
                    continue
                v = g.get("venue", {})
                games.append({"d": day["date"], "t": g["gameDate"], "home": g["teams"]["home"]["team"]["id"], "away": g["teams"]["away"]["team"]["id"],
                              "hs": hs, "as": as_, "dn": g.get("dayNight"), "dh": g.get("doubleHeader") != "N", "venue": v.get("id"),
                              "roof": ((v.get("fieldInfo") or {}).get("roofType") or "").lower(),
                              "hp": (g["teams"]["home"].get("probablePitcher") or {}).get("id"),
                              "ap": (g["teams"]["away"].get("probablePitcher") or {}).get("id")})
    games.sort(key=lambda g: g["t"])
    wx = load_mlb_weather(cache)
    elo, last, rows = defaultdict(lambda: 1500.0), {}, []
    starts = defaultdict(int)
    for g in games:
        diff = elo[g["home"]] - elo[g["away"]] + 24.0
        p = sigmoid(diff * math.log(10) / 400.0)
        c = set()
        fav_cells(p, c)
        if g["dn"] == "night":
            c.add("night game")
        if g["dh"]:
            c.add("doubleheader")
        for side in ("home", "away"):
            prev = last.get(g[side])
            if prev is not None:
                dd = days(g["d"]) - prev
                if dd == 1:
                    c.add(side + " played yesterday")
                if dd >= 4:
                    c.add(side + " 4+ days rest")
        roofed = g["roof"] in ("dome", "retractable")
        if roofed:
            c.add("roof / dome park")
        w = wx.get((g["venue"], g["t"][:13]))
        if w and not roofed:
            if w["temp"] <= 50:
                c.add("outdoor <=50F")
            if w["temp"] >= 88:
                c.add("outdoor >=88F")
            if w["wind"] >= 15:
                c.add("outdoor wind >=15mph")
            if w["precip"] >= 0.1:
                c.add("outdoor rain")
        m = int(g["d"][5:7])
        if m <= 4:
            c.add("April")
        if m >= 9:
            c.add("Sep-Oct")
        for side, key in (("home", "hp"), ("away", "ap")):
            if g[key] and starts[g[key]] < 5:
                c.add(side + " starter has <5 earlier starts in the file")
        for key in ("hp", "ap"):
            if g[key]:
                starts[g[key]] += 1
        y = 1 if g["hs"] > g["as"] else 0
        rows.append({"d": g["d"], "s": int(g["d"][:4]), "y": y, "p": p, "c": c})
        e = 1.0 / (1.0 + 10 ** (-diff / 400.0))
        mov = math.log(abs(g["hs"] - g["as"]) + 1) + 1.0
        elo[g["home"]] += 4.0 * mov * (y - e)
        elo[g["away"]] -= 4.0 * mov * (y - e)
        last[g["home"]] = last[g["away"]] = days(g["d"])
    return rows, [], {"source": "MLB Stats API schedule + Open-Meteo weather; baseline is an Elo, NOT a market", "market": False}


def load_mlb_weather(cache):
    """{(venue id, 'YYYY-MM-DDTHH' UTC): {"temp": F, "wind": mph, "precip": inches}} from cached Open-Meteo files wx_<venue>_<year>.json."""
    out = {}
    for f in sorted(Path(cache).glob("wx_*.json")):
        try:
            js = json.load(open(f))
            vid = int(f.name.split("_")[1])
        except (OSError, ValueError, IndexError):
            continue
        h = js.get("hourly") or {}
        for t, te, wd, pr in zip(h.get("time", []), h.get("temperature_2m", []), h.get("wind_speed_10m", []), h.get("precipitation", [])):
            if te is not None and wd is not None:
                out[(vid, t[:13])] = {"temp": te * 9 / 5 + 32, "wind": wd * 0.621371, "precip": (pr or 0) / 25.4}
    return out


# ------------------------------------------------------------------ NHL and NCAAMB (issue #1313 follow-up)
# Indoor sports: weather is not a factor (NHL outdoor classics are a handful of games; NCAAMB is always indoors), so it is
# not tested. There is no coin toss. The "market" is ESPN's pre-game moneyline (consensus where it exists), a free source whose
# coverage is partial (NHL: recent seasons only), so each sport runs twice: against an Elo on every game (not "beyond the
# market"), and against the ESPN moneyline on the games that have one (the real test).
NHL_TEAMS = {   # abbreviation: (lat, lon) of the arena city
    "ANA": (33.81, -117.88), "ARI": (33.53, -112.26), "UTA": (40.77, -111.90), "BOS": (42.37, -71.06), "BUF": (42.88, -78.88),
    "CGY": (51.04, -114.05), "CAR": (35.80, -78.72), "CHI": (41.88, -87.67), "COL": (39.75, -105.01), "CBJ": (39.97, -83.01),
    "DAL": (32.79, -96.81), "DET": (42.34, -83.06), "EDM": (53.55, -113.50), "FLA": (26.16, -80.33), "LAK": (34.04, -118.27),
    "MIN": (44.94, -93.10), "MTL": (45.50, -73.57), "NSH": (36.16, -86.78), "NJD": (40.73, -74.17), "NYI": (40.72, -73.59),
    "NYR": (40.75, -73.99), "OTT": (45.30, -75.93), "PHI": (39.90, -75.17), "PIT": (40.44, -79.99), "SEA": (47.62, -122.35),
    "SJS": (37.33, -121.90), "STL": (38.63, -90.20), "TBL": (27.94, -82.45), "TOR": (43.64, -79.38), "VAN": (49.28, -123.11),
    "VGK": (36.10, -115.18), "WSH": (38.90, -77.02), "WPG": (49.89, -97.14), "ATL": (33.76, -84.40), "PHX": (33.53, -112.26)}
ESPN_NHL_ALIAS = {"SJ": "SJS", "NJ": "NJD", "TB": "TBL", "LA": "LAK", "WAS": "WSH", "UTAH": "UTA", "VGS": "VGK", "LV": "VGK"}


PROJECTION_SITES = ("numberfire", "teamrankings")


def devig_ml(h, a):
    """Two-way American moneylines -> de-vigged home chance (None when a price is missing or the overround is not 1.00 to 1.12:
    a real two-way pre-game line; anything else is a stale, live or mixed snapshot)."""
    ph, pa = ml_prob(h), ml_prob(a)
    if ph is None or pa is None or ph + pa < 1.0 or ph + pa > 1.12:
        return None
    return ph / (ph + pa)


def espn_market(path):
    """Home chance from a cached slim ESPN odds file: the consensus provider if present, else the first with both moneylines."""
    try:
        js = json.load(open(path))
    except (OSError, ValueError):
        return None, None
    best = None
    for o in js.get("odds", []):
        p = devig_ml(o.get("home_ml"), o.get("away_ml"))
        if p is None:
            continue
        if (o.get("provider") or "").lower() in PROJECTION_SITES:
            continue                                     # model projections, not a sportsbook
        if (o.get("provider") or "").lower() == "consensus":
            return p, js
        best = best if best is not None else p
    return best, js


def elo_p(elo, home, away, hfa):
    return sigmoid((elo[home] - elo[away] + hfa) * math.log(10) / 400.0)


def elo_update(elo, home, away, hfa, y, margin, k):
    e = elo_p(elo, home, away, hfa)
    mov = math.log(abs(margin) + 1) + 1.0
    elo[home] += k * mov * (y - e)
    elo[away] -= k * mov * (y - e)


def local_hour_cells(c, hour, weekday):
    if weekday >= 5:
        c.add("weekend game")
    if hour < 16:
        c.add("afternoon start (before 4pm local)")
    elif hour >= 21:
        c.add("late start (9pm local or later)")


def load_nhl(cache=None):
    """NHL regular-season games from the cached NHL stats API schedule. Factors: rest, back-to-backs, 3-in-4, travel distance and
    time-zone shift (from the previous game's arena), road-trip length, last result, start hour, weekday, month, neutral site.
    Baseline rows: Elo on every game (NOT a market). Second set: the games that have an ESPN moneyline (the market)."""
    from datetime import datetime, timedelta
    cache = Path(cache or CACHE) / "nhl"
    games = {}
    for f in sorted(cache.glob("sched_*.json")) if cache.exists() else []:
        try:
            for g in json.load(open(f)):
                if g.get("type") == 2 and g.get("state") in ("OFF", "FINAL") and g.get("hs") is not None and g.get("as") is not None \
                        and g.get("hs") != g.get("as") and g.get("utc") and g.get("id"):
                    games[g["id"]] = g
        except (OSError, ValueError):
            continue
    ordered = sorted(games.values(), key=lambda g: g["utc"])
    # ESPN odds joined by (Eastern date, home, away)
    odds = {}
    for f in cache.glob("espn_sb_*.json"):
        d = f.name[len("espn_sb_"):-5]
        try:
            for e in json.load(open(f)):
                h, a = ESPN_NHL_ALIAS.get(e["home"], e["home"]), ESPN_NHL_ALIAS.get(e["away"], e["away"])
                odds[(d, h, a)] = e["id"]
        except (OSError, ValueError, KeyError):
            continue
    elo, last, trip, lastres, recent = defaultdict(lambda: 1500.0), {}, defaultdict(int), {}, defaultdict(list)
    rows, mrows = [], []
    for g in ordered:
        utc = datetime.strptime(g["utc"][:19], "%Y-%m-%dT%H:%M:%S")
        try:
            off = int(g["off"][:3]) + (int(g["off"][4:6]) * (1 if g["off"][0] != "-" else -1)) / 60.0
        except (TypeError, ValueError, IndexError):
            off = None
        local = utc + timedelta(hours=off) if off is not None else None
        day = (local or utc).strftime("%Y-%m-%d")
        h, a = g["home"], g["away"]
        p = elo_p(elo, h, a, 35.0)
        c = set()
        fav_cells(p, c)
        for side, tm in (("home", h), ("away", a)):
            prev = last.get(tm)
            if prev:
                pd_, pdt, poff, ploc = prev
                dd = (utc - pdt).total_seconds() / 86400.0
                if dd <= 1.3:
                    c.add(side + " back-to-back")
                if dd >= 3:
                    c.add(side + " rested 3+ days")
                n4 = sum(1 for t in recent[tm] if (utc - t).total_seconds() <= 4 * 86400)
                if n4 >= 2:
                    c.add(side + " 3rd game in 4 nights")
                if side == "away" and ploc in NHL_TEAMS and h in NHL_TEAMS:
                    mi = haversine_mi(NHL_TEAMS[ploc], NHL_TEAMS[h])
                    if mi >= 1500:
                        c.add("away team travelled 1500+ mi since last game")
                    if poff is not None and off is not None and abs(off - poff) >= 2:
                        c.add("away team crossed 2+ time zones since last game")
                if side == "home" and ploc in NHL_TEAMS and h in NHL_TEAMS and haversine_mi(NHL_TEAMS[ploc], NHL_TEAMS[h]) >= 1500:
                    c.add("home team just returned from a 1500+ mi trip")
            lr = lastres.get(tm)
            if lr is not None:
                c.add(side + (" won last game" if lr else " lost last game"))
        if trip[a] >= 3:
            c.add("away team 4th+ game of a road trip")
        if g.get("neutral"):
            c.add("neutral site")
        if local is not None:
            local_hour_cells(c, local.hour, local.weekday())
        m = int((local or utc).month)
        if m in (10, 11):
            c.add("Oct-Nov")
        if m in (3, 4):
            c.add("Mar-Apr")
        if "home back-to-back" in c and "away back-to-back" not in c:
            c.add("home B2B vs rested away")
        if "away back-to-back" in c and "home back-to-back" not in c:
            c.add("away B2B vs rested home")
        y = 1 if g["hs"] > g["as"] else 0
        season = int(g["utc"][:4]) if int(g["utc"][5:7]) >= 9 else int(g["utc"][:4]) - 1
        rows.append({"d": day, "s": season, "y": y, "p": p, "c": c})
        eid = odds.get((day if local is None else day, h, a)) or odds.get((et_day(g["utc"]), h, a))
        if eid:
            mp, _ = espn_market(cache / ("odds_%s.json" % eid))
            if mp is not None:
                mc = set(c)
                for k in [x for x in mc if x.startswith(("home fav", "home dog", "pick-em"))]:
                    mc.discard(k)
                fav_cells(mp, mc)
                mrows.append({"d": day, "s": season, "y": y, "p": mp, "c": mc})
        elo_update(elo, h, a, 35.0, y, g["hs"] - g["as"], 4.0)
        for side, tm in (("home", h), ("away", a)):
            last[tm] = (day, utc, off, h)
            recent[tm] = [t for t in recent[tm] if (utc - t).total_seconds() <= 4 * 86400] + [utc]
            lastres[tm] = (y == 1) if side == "home" else (y == 0)
        trip[h] = 0
        trip[a] += 1
    meta = {"source": "NHL stats API schedule/results; baseline is an Elo on every game, NOT a market", "market": False,
            "alt_name": "ESPN pre-game moneyline (games that have one)", "alt_source": "ESPN pickcenter moneyline, consensus where present, two-way de-vigged"}
    return rows, mrows, meta


def et_day(utc):
    from datetime import datetime, timezone
    from zoneinfo import ZoneInfo
    return datetime.strptime(utc[:19], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=timezone.utc).astimezone(ZoneInfo("America/New_York")).strftime("%Y-%m-%d")


def load_ncaamb(research=None, cache=None):
    """NCAAMB games from the research folder's mbb_games.parquet. Factors: rest and back-to-backs, neutral site, postseason,
    month, ESPN tip hour (Eastern) and weekday, referee-crew foul tendency, pace. Baseline rows: Elo on every game (NOT a market).
    Second set: the seeded random sample of games that have an ESPN consensus moneyline (the market)."""
    import pandas as pd
    from datetime import datetime, timezone
    from zoneinfo import ZoneInfo
    research = Path(research or RESEARCH)
    d = pd.read_parquet(research / "basketball" / "built" / "mbb_games.parquet")
    d = d[d["home_win"].notna()].sort_values(["date", "game_id"])
    ocache = Path(cache or CACHE) / "ncaamb"
    cd_hi, cd_lo = d["crew_dev"].quantile(0.8), d["crew_dev"].quantile(0.2)
    elo, last_season = defaultdict(lambda: 1500.0), {}
    rows, mrows = [], []
    for r in d.itertuples(index=False):
        season = int(r.season)
        for t in (r.home_id, r.away_id):
            if last_season.get(t, season) != season:
                elo[t] = 1500.0 + (elo[t] - 1500.0) * 0.7     # roster churn: pull toward the mean between seasons
            last_season[t] = season
        hfa = 0.0 if bool(r.neutral) else 90.0
        p = elo_p(elo, r.home_id, r.away_id, hfa)
        dt = str(r.date)[:10]
        c = set()
        fav_cells(p, c)
        rh, ra = num(r.rest_h), num(r.rest_a)
        if rh is not None and rh <= 1:
            c.add("home back-to-back")
        if ra is not None and ra <= 1:
            c.add("away back-to-back")
        if rh is not None and ra is not None:
            if rh - ra >= 3:
                c.add("home rest edge >=3d")
            if ra - rh >= 3:
                c.add("away rest edge >=3d")
        if bool(r.neutral):
            c.add("neutral site")
        if bool(r.is_post):
            c.add("postseason")
        m = int(dt[5:7])
        if m in (11, 12):
            c.add("Nov-Dec")
        if m in (2, 3):
            c.add("Feb-Mar")
        cdv = num(r.crew_dev)
        if cdv is not None and cdv >= cd_hi:
            c.add("crew calls many more fouls than average")
        if cdv is not None and cdv <= cd_lo:
            c.add("crew calls fewer fouls than average")
        ph, pa = num(r.pace_prior_h), num(r.pace_prior_a)
        if ph is not None and pa is not None and ph + pa >= 300:     # about the top quarter of the file's pace sums
            c.add("both teams fast (pace prior)")
        if ph is not None and pa is not None and ph + pa <= 276:      # about the bottom fifth
            c.add("both teams slow (pace prior)")
        y = int(r.home_win)
        rows.append({"d": dt, "s": season, "y": y, "p": p, "c": c})
        op = ocache / ("odds_%d.json" % int(r.game_id))
        if op.exists():
            mp, js = espn_market(op)
            if mp is not None:
                mc = {x for x in c if not x.startswith(("home fav", "home dog", "pick-em"))}
                fav_cells(mp, mc)
                tip = (js or {}).get("date") or ""
                try:
                    et = datetime.strptime(tip, "%Y-%m-%dT%H:%M").replace(tzinfo=timezone.utc).astimezone(ZoneInfo("America/New_York"))
                    local_hour_cells(mc, et.hour, et.weekday())
                    if et.hour >= 21:
                        mc.discard("late start (9pm local or later)")
                        mc.add("late tip (9pm Eastern or later)")
                    if et.hour < 16:
                        mc.discard("afternoon start (before 4pm local)")
                        mc.add("afternoon tip (before 4pm Eastern)")
                except ValueError:
                    pass
                mrows.append({"d": dt, "s": season, "y": y, "p": mp, "c": mc})
        elo_update(elo, r.home_id, r.away_id, hfa, y, num(r.home_margin) or 0.0, 18.0)
    meta = {"source": "ESPN game ids and results in mbb_games.parquet; baseline is an Elo on every game, NOT a market", "market": False,
            "alt_name": "ESPN consensus moneyline (seeded random sample)", "alt_source": "ESPN pickcenter consensus moneyline, two-way de-vigged"}
    return rows, mrows, meta


# ------------------------------------------------------------------ report
def render(name, meta, res):
    L = ["## " + name, "", "Market: " + str(meta.get("source", "?"))]
    if "error" in res:
        return "\n".join(L + ["", "Not run: " + res["error"]])
    L += ["", "Games %d (train %d, test %d). Tests: %d single + %d pair = %d, BH q=%.2f." % (
        res["games"], res["train_games"], res["test_games"], res["single_tests"], res["pair_tests"], res["tests"], res["bh_q"]),
        "Survivors after BH: **%d**. Shuffled-flag baseline survivors in %d noise runs: %s (median smallest noise p %.4g; smallest real p %.4g)." % (
            res["discoveries"], res["null_runs"], res["null_discoveries"], res["null_smallest_p_median"] or 0, res["smallest_real_p"] or 0)]
    if res["hits"]:
        L += ["", "| cell | n test | test effect (pp) | 95% CI (pp) | net cents/contract (95% CI) | survives fees | seasons agree |", "|---|---|---|---|---|---|---|"]
        for h in res["hits"]:
            L.append("| %s | %d | %+.2f | %+.2f..%+.2f | %+.2f (%+.2f..%+.2f) | %s | %s |" % (
                h["cell"], h["n_test"], h["test_effect_pp"], h["ci95_pp"][0], h["ci95_pp"][1], h["net_cents"], h["net_ci_cents"][0],
                h["net_ci_cents"][1], "YES" if h["survives_fees"] else "no", h["seasons_agree"]))
    else:
        L += ["", "No cell survives multiple-testing control. Smallest raw p-values (context only, NOT findings):", ""]
        for t in res["top_by_p"][:5]:
            L.append("- %s: n=%d, test effect %+.2f pp, raw p=%.4f" % (t["cell"], t["n_test"], t["test_effect_pp"], t["p"]))
    j = res.get("joint")
    if j and "error" not in j:
        L += ["", "Joint regularized model (%d factors): out-of-sample gain over the market alone %+.5f nats/game, 95%% CI [%+.5f, %+.5f]; shuffled-flag gains %s. Beats market: **%s**." % (
            j["features"], j["gain_nats_per_game"], j["ci95"][0], j["ci95"][1], j["shuffled_gain_nats"], "YES" if j["beats_market"] else "no")]
    for h in res.get("named", []):
        if "note" in h:
            L.append("\nPre-specified: %s: n=%d, %s." % (h["cell"], h["n_all"], h["note"]))
        else:
            L.append("\nPre-specified (one test, outside the BH family): **%s**: n=%d, effect %+.2f pp (95%% CI %+.2f..%+.2f, two-sided p=%.3f); test window only n=%d, %s pp %s." % (
                h["cell"], h["n_all"], h["effect_all_pp"], h["ci95_all_pp"][0], h["ci95_all_pp"][1], h["p_two_sided"], h["n_test"],
                h["effect_test_pp"], h["ci95_test_pp"] or ""))
    return "\n".join(L)


NAMED = {"nfl": ("home recv 2H & fav>=55%", "home receives 2nd-half kickoff", "home fav>=55% & away recv 2H", "outdoor wind >=15mph", "outdoor <=32F"),
         "nba": ("home back-to-back", "away back-to-back"),
         "nhl": ("home back-to-back", "away back-to-back", "home B2B vs rested away", "away B2B vs rested home"),
         "ncaamb": ("home back-to-back", "away back-to-back", "neutral site")}


def planted_rows(n=4000, effect=0.08, seed=1):
    """Synthetic world: 20 random factors, ONE of them ('f3') really moves the win chance by `effect`."""
    rng = random.Random(seed)
    rows = []
    for i in range(n):
        p = min(0.9, max(0.1, rng.gauss(0.5, 0.15)))
        c = {"f%d" % k for k in range(20) if rng.random() < 0.3}
        pt = p + (effect if "f3" in c else 0.0)
        rows.append({"d": "%04d-%02d-%02d" % (2018 + i * 6 // n, 1 + (i * 12 // n) % 12, 1 + i % 27), "s": 2018 + i * 6 // n,
                     "y": 1 if rng.random() < min(0.99, pt) else 0, "p": p, "c": c})
    return rows


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("sport", choices=["nfl", "nba", "soccer", "mlb", "nhl", "ncaamb", "all", "selftest"])
    ap.add_argument("--kalshi", action="store_true", help="NFL: also run on the games with a Kalshi pre-game mid (small sample)")
    ap.add_argument("--research", default=None)
    ap.add_argument("--cache", default=None)
    ap.add_argument("--train-frac", type=float, default=0.6)
    ap.add_argument("--nulls", type=int, default=20)
    ap.add_argument("--no-pairs", action="store_true")
    ap.add_argument("--min-n", type=int, default=60)
    ap.add_argument("--out", default=None, help="write the aggregate json here (never game rows)")
    a = ap.parse_args(argv)
    if a.sport == "selftest":
        print(render("selftest (planted effect f3)", {"source": "synthetic"}, study(planted_rows(), nulls=8)))
        return 0
    sports = ["nfl", "nba", "soccer", "mlb", "nhl", "ncaamb"] if a.sport == "all" else [a.sport]
    allres = {}
    for sp in sports:
        try:
            if sp == "nfl":
                rows, krows, meta = load_nfl(a.research, kalshi=a.kalshi)
            elif sp == "nba":
                rows, krows, meta = load_nba(a.research)
            elif sp == "soccer":
                rows, krows, meta = load_soccer(a.cache)
            elif sp == "nhl":
                rows, krows, meta = load_nhl(a.cache)
            elif sp == "ncaamb":
                rows, krows, meta = load_ncaamb(a.research, a.cache)
            else:
                rows, krows, meta = load_mlb(a.cache)
        except (ImportError, OSError) as err:
            print("## %s\n\nNot run: %s: %s\n" % (sp, type(err).__name__, err))
            allres[sp] = {"error": str(err)}
            continue
        res = study(rows, a.train_frac, a.nulls, 11, a.min_n, not a.no_pairs, named=NAMED.get(sp, ())) if rows else {"error": "no rows loaded", "games": 0}
        print(render(sp.upper(), meta, res) + "\n")
        allres[sp] = {"meta": meta, "result": res}
        if krows:
            kres = study(krows, a.train_frac, a.nulls, 11, max(25, a.min_n // 2), not a.no_pairs, named=NAMED.get(sp, ()))
            print(render(sp.upper() + " vs " + meta.get("alt_name", "Kalshi pre-game mid (1h before kickoff)"),
                         {"source": meta.get("alt_source", "Kalshi 1-minute candles, mid of bid/ask")}, kres) + "\n")
            allres[sp + "_kalshi"] = {"result": kres}
    if a.out:
        Path(a.out).write_text(json.dumps(allres, indent=1, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())
