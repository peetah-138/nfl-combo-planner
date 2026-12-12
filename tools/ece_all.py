#!/usr/bin/env python3
"""One ECE line per probability model, on a frozen holdout.

Measure only: opens the history db read-only (`?mode=ro`), changes no setting and calls nothing. ECE is the expected calibration
error: predictions are cut into 10 equal-width bins, and the error is the share-weighted gap between each bin's mean predicted
chance and its observed win rate (0 is perfectly calibrated). Brier and the base rate are printed beside it.

The holdout is frozen by a hash of the bet or market id (the same rule and salt as the chooser's fixed holdout): an id whose
bucket is below 30 is holdout, so a model's numbers do not move as rows arrive for the same ids and no model was tuned on them.

Models (a table that is missing, or has too few settled rows, prints COLLECTING / SKIPPED, never a number it cannot back):
  closes.fair                     the line-implied chance at close          outcome yes | no
  live_fairs.fair                 the in-play fair (last row per ticker)    outcome yes | no
  line_fairs.fair_old/new/cal     the three line-fair versions              outcome yes | no (void is left out)
  mkt_fair.p / fair_book / fair_mkt   the market-fair log, per phase         outcome yes | no
  wp_shadow.wp / model / blend / mid  the live win-chance sources, joined to wp_outcome
  chooser_shadow.q                the exit chooser's win chance (scored rows) out = 1 | 0

Usage: python3 tools/ece_all.py [--db ~/combowatch/combo_history.db] [--bins 10] [--min-n 30]
Ends with RESULT ece lines (one per model) and RESULT ece_all.
"""
import argparse
import hashlib
import os
import pathlib
import sqlite3
import sys

SALT = "chooser-fixed-holdout-v1"          # twin of chooser_report.FIXED_SALT
HOLDOUT_PCT = 30
BINS = 10
MIN_N = 30


def bucket(key):
    """0..99 from sha256 of the id; None for no usable id."""
    if not isinstance(key, str) or not key.strip():
        return None
    return int(hashlib.sha256((SALT + "|" + key).encode("utf-8")).hexdigest()[:12], 16) % 100


def in_holdout(key):
    b = bucket(key)
    return b is not None and b < HOLDOUT_PCT


def ece(pairs, bins=BINS):
    """(ece, brier, n, mean_p, base_rate) from [(p, y)] with p in 0..1 and y 0/1; None for an empty list."""
    pts = [(float(p), int(y)) for p, y in pairs if p is not None and y in (0, 1) and 0.0 <= float(p) <= 1.0]
    n = len(pts)
    if not n:
        return None
    acc = [[0, 0.0, 0] for _ in range(bins)]
    for p, y in pts:
        i = min(bins - 1, int(p * bins))
        acc[i][0] += 1
        acc[i][1] += p
        acc[i][2] += y
    e = sum(abs(a[1] / a[0] - a[2] / a[0]) * a[0] for a in acc if a[0]) / n
    return {"ece": e, "brier": sum((p - y) ** 2 for p, y in pts) / n, "n": n,
            "mean_p": sum(p for p, _ in pts) / n, "base": sum(y for _, y in pts) / n}


def _yn(v):
    return 1 if v == "yes" else 0 if v == "no" else None


# name -> (sql returning key, p, outcome; how to read the outcome). The key is what the holdout hash reads.
MODELS = [
    ("closes.fair", "select ticker, fair, outcome from closes where fair is not null and outcome in ('yes','no')", _yn),
    ("live_fairs.fair", "select ticker, fair, outcome from live_fairs where fair is not null and outcome in ('yes','no') "
                        "and ts = (select max(ts) from live_fairs b where b.ticker = live_fairs.ticker)", _yn),
    ("line_fairs.fair_old", "select ticker, fair_old, outcome from line_fairs where fair_old is not null and outcome in ('yes','no')", _yn),
    ("line_fairs.fair_new", "select ticker, fair_new, outcome from line_fairs where fair_new is not null and outcome in ('yes','no')", _yn),
    ("line_fairs.fair_cal", "select ticker, fair_cal, outcome from line_fairs where fair_cal is not null and outcome in ('yes','no')", _yn),
    ("mkt_fair.p", "select id, p, outcome from mkt_fair where p is not null and outcome in ('yes','no')", _yn),
    ("mkt_fair.fair_book", "select id, fair_book, outcome from mkt_fair where fair_book is not null and outcome in ('yes','no')", _yn),
    ("mkt_fair.fair_mkt", "select id, fair_mkt, outcome from mkt_fair where fair_mkt is not null and outcome in ('yes','no')", _yn),
    ("wp_shadow.wp", "select s.ticker, s.wp, o.outcome from wp_shadow s join wp_outcome o on o.ticker = s.ticker "
                     "where s.wp is not null and o.outcome in ('yes','no')", _yn),
    ("wp_shadow.model", "select s.ticker, s.model, o.outcome from wp_shadow s join wp_outcome o on o.ticker = s.ticker "
                        "where s.model is not null and o.outcome in ('yes','no')", _yn),
    ("wp_shadow.blend", "select s.ticker, s.blend, o.outcome from wp_shadow s join wp_outcome o on o.ticker = s.ticker "
                        "where s.blend is not null and o.outcome in ('yes','no')", _yn),
    ("wp_shadow.mid", "select s.ticker, s.mid, o.outcome from wp_shadow s join wp_outcome o on o.ticker = s.ticker "
                      "where s.mid is not null and o.outcome in ('yes','no')", _yn),
    ("chooser_shadow.q", "select ticker, q, out from chooser_shadow where q is not null and scored = 1 and out in (0, 1)",
     lambda v: v if v in (0, 1) else None),
]


def connect(path):
    uri = pathlib.Path(os.path.expanduser(path)).absolute().as_uri() + "?mode=ro"
    return sqlite3.connect(uri, uri=True)


def measure(conn, bins=BINS, min_n=MIN_N):
    """One dict per model: {model, status OK|COLLECTING|SKIPPED, n, ece, brier, mean_p, base, why}."""
    out = []
    for name, sql, read in MODELS:
        row = {"model": name, "status": "SKIPPED", "n": 0, "ece": None, "brier": None, "mean_p": None, "base": None, "why": ""}
        try:
            got = conn.execute(sql).fetchall()
        except sqlite3.Error as err:
            row["why"] = "table or column not readable (%s)" % type(err).__name__
            out.append(row)
            continue
        pairs = [(p, read(y)) for k, p, y in got if in_holdout(k)]
        m = ece(pairs, bins)
        row["rows_all"] = len(got)
        if m is None:
            row["status"] = "COLLECTING"
            row["why"] = "no settled holdout rows yet (%d settled rows in all)" % len(got)
        else:
            row.update({"n": m["n"], "ece": m["ece"], "brier": m["brier"], "mean_p": m["mean_p"], "base": m["base"]})
            row["status"] = "OK" if m["n"] >= min_n else "COLLECTING"
            row["why"] = "" if m["n"] >= min_n else "thin: n<%d, read the number as a hint only" % min_n
        out.append(row)
    return out


def render(rows, bins=BINS):
    L = ["ECE per probability model on the frozen holdout (%d%% of ids by hash; %d bins; lower is better; measure only)." % (HOLDOUT_PCT, bins), ""]
    for r in rows:
        if r["ece"] is None:
            L.append("RESULT ece model=%s %s n=%d %s" % (r["model"], r["status"], r["n"], r["why"]))
        else:
            L.append("RESULT ece model=%s %s n=%d ece=%.4f brier=%.4f mean_p=%.3f base_rate=%.3f%s" % (
                r["model"], r["status"], r["n"], r["ece"], r["brier"], r["mean_p"], r["base"], " (%s)" % r["why"] if r["why"] else ""))
    ok = [r for r in rows if r["status"] == "OK"]
    L.append("RESULT ece_all models=%d scored=%d collecting=%d skipped=%d holdout_pct=%d" % (
        len(rows), len(ok), sum(1 for r in rows if r["status"] == "COLLECTING"), sum(1 for r in rows if r["status"] == "SKIPPED"), HOLDOUT_PCT))
    return "\n".join(L)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--db", default="~/combowatch/combo_history.db")
    ap.add_argument("--bins", type=int, default=BINS)
    ap.add_argument("--min-n", type=int, default=MIN_N)
    a = ap.parse_args(argv)
    try:
        conn = connect(a.db)
        rows = measure(conn, a.bins, a.min_n)
        conn.close()
    except sqlite3.Error as err:
        print("RESULT ece_all SKIPPED history db not readable (%s)" % type(err).__name__)
        return 2
    print(render(rows, a.bins))
    return 0


if __name__ == "__main__":
    sys.exit(main())
