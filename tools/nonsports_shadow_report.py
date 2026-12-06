#!/usr/bin/env python3
"""Read-only report on the paper-only Bitcoin-daily / weekly-gas ladder log (`ns_shadow`, written by the record-only shadow).

    python3 tools/nonsports_shadow_report.py --db ~/combowatch/combo_history.db [--boot 2000]

Opens the history file read-only (`mode=ro`), changes nothing, makes no network request. Prices are fractions of 1; the
output is counts and cents per contract only: no account amounts, no balances, no dollar figures.

For each series, side (buy YES at the ask / buy NO at the ask) and price band it prints one RESULT line: contracts, days,
mean cents per contract NET of Kalshi's taker fee (0.07 x P x (1 - P), smooth: the real fee is rounded up per order with a
1 cent minimum, so small orders pay a little more), and a bootstrap range (5th to 95th percentile).
KXBTCD is HOURLY (about 13 expiries a day, all on one Bitcoin path), so the bootstrap resamples WHOLE CALENDAR DAYS
(Eastern-time date of the close; every hourly ladder that closes that day together), never single strikes or single hours.
Weekly gas has one expiry a week, so its day is its week. Entry = per strike, the last snapshot at least `entry_mins`
before the close (no later look). Only H1 gets a verdict (measurement only, nothing acts on it); every other line is
EXPLORATORY and prints no verdict, so slicing the data many ways cannot manufacture a result:
  COLLECTING    fewer than MIN_CLUSTERS settled days
  PROVE         range's low end above 0 cents
  KILL          range's high end below 0 cents
  INCONCLUSIVE  anything else
Pre-registered hypothesis H1: NO at the ask on upside strikes with a 2c-35c YES ask, KXBTCD (band `upside_yes_2_35c`).
Gas (KXAAAGASW) is count-only: the log keeps 120 days (about 17 weeks), never the 60 weeks a verdict would need.
"""
import argparse
import math
import os
import random
import sqlite3
import sys
import zlib
from datetime import datetime, timedelta, timezone

FEE = 0.07                       # Kalshi taker fee coefficient: FEE * P * (1 - P) per contract
BAND = (0.02, 0.35)              # the YES-ask band H1 is about
MIN_CLUSTERS = 60
ENTRY_MINS = {"KXBTCD": 30, "KXAAAGASW": 1440}    # same numbers as the engine's NSS (a test ties them together)
BANDS = ("all", "yes_2_35c", "upside_yes_2_35c")
H1 = ("KXBTCD", "NO", "upside_yes_2_35c")        # the only pre-registered line; the rest are exploratory

try:
    from zoneinfo import ZoneInfo
    ET = ZoneInfo("America/New_York")
except Exception:                                  # no tz database: a fixed offset still groups hours into days
    ET = timezone(timedelta(hours=-5))


def day_key(close_ts, event):
    """The resampling unit: the Eastern-time calendar date of the close (all hourly ladders of one day together)."""
    try:
        return datetime.fromtimestamp(float(close_ts), ET).strftime("%Y-%m-%d")
    except (TypeError, ValueError, OverflowError, OSError):
        return str(event)


def fee(p):
    return FEE * p * (1.0 - p)


def load(db_path):
    """Rows (series, event, ticker, kind, yes_bid, yes_ask, mins, result, ts, close_ts) of logged strikes; [] when the table is missing."""
    con = sqlite3.connect("file:" + os.path.abspath(os.path.expanduser(db_path)) + "?mode=ro", uri=True)
    try:
        try:
            cur = con.execute("select series, event, ticker, kind, yes_bid, yes_ask, mins, result, ts, close_ts from ns_shadow")
            return cur.fetchall()
        except sqlite3.OperationalError:
            return []
    finally:
        con.close()


def entries(rows):
    """One entry snapshot per ticker: the latest row at least that series' entry_mins before the close. Unsettled and void
    (-1) markets are dropped from the returns but counted by `counts`."""
    best = {}
    for series, event, ticker, kind, bid, ask, mins, result, ts, close_ts in rows:
        need = ENTRY_MINS.get(series)
        if need is None or mins is None or mins < need or ts is None:
            continue
        cur = best.get(ticker)
        if cur is None or ts > cur[8]:
            best[ticker] = (series, event, ticker, kind, bid, ask, mins, result, ts, close_ts)
    return list(best.values())


def counts(rows, ents):
    series = sorted({r[0] for r in rows})
    out = {"rows": len(rows), "entries": len(ents), "series": {}}
    for s in series:
        e = [x for x in ents if x[0] == s]
        done = [x for x in e if x[7] in (0, 1)]
        out["series"][s] = {"rows": sum(1 for r in rows if r[0] == s), "strikes": len(e), "settled": len(done),
                            "void": sum(1 for x in e if x[7] == -1), "days": len({day_key(x[9], x[1]) for x in done})}
    return out


def returns(ents, series, side, band):
    """{day: [per-contract net return as a fraction]} for settled strikes of `series` in `band`, buying `side` at the ask."""
    out = {}
    for s, event, ticker, kind, bid, ask, mins, result, ts, close_ts in ents:
        if s != series or result not in (0, 1):
            continue
        if band != "all":
            if ask is None or not BAND[0] <= ask <= BAND[1]:
                continue
            if band == "upside_yes_2_35c" and kind != "greater":
                continue
        if side == "YES":
            if ask is None or not 0 < ask < 1:
                continue
            r = result - ask - fee(ask)
        else:
            if bid is None or not 0 < bid < 1:
                continue
            na = 1.0 - bid
            r = (1 - result) - na - fee(na)
        out.setdefault(day_key(close_ts, event), []).append(r)
    return out


def cluster_bootstrap(clusters, boot=2000, seed="ns"):
    """(mean, low 5th pct, high 95th pct) of the pooled per-contract mean, resampling whole days. Deterministic."""
    cl = [c for c in clusters.values() if c]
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
        tot = sum(s for s, _ in pick)
        k = sum(m for _, m in pick)
        means.append(tot / k)
    means.sort()
    return mean, means[int(0.05 * (boot - 1))], means[int(0.95 * (boot - 1))]


def verdict(n_clusters, lo, hi):
    if n_clusters < MIN_CLUSTERS:
        return "COLLECTING"
    if lo > 0:
        return "PROVE"
    if hi < 0:
        return "KILL"
    return "INCONCLUSIVE"


def analyse(rows, boot=2000):
    ents = entries(rows)
    res = {"counts": counts(rows, ents), "results": []}
    for series in sorted(res["counts"]["series"]):
        for side in ("YES", "NO"):
            for band in BANDS:
                cl = returns(ents, series, side, band)
                n = sum(len(c) for c in cl.values())
                b = cluster_bootstrap(cl, boot, f"{series}|{side}|{band}") if n else None
                row = {"series": series, "side": side, "band": band, "contracts": n, "days": len(cl)}
                if b:
                    row.update(mean_c=b[0] * 100, low_c=b[1] * 100, high_c=b[2] * 100)
                else:
                    row.update(mean_c=None, low_c=None, high_c=None)
                if (series, side, band) == H1:
                    row["verdict"] = verdict(len(cl), b[1], b[2]) if b else "COLLECTING"
                else:
                    row["verdict"] = "EXPLORATORY"
                res["results"].append(row)
    return res


def _c(x):
    return "n/a" if x is None else ("inf" if x == math.inf else "-inf" if x == -math.inf else f"{x:.2f}")


def render(res):
    c = res["counts"]
    L = ["Non-sports ladder paper log (record only; nothing here places or changes anything). Cents per contract, net of fee.",
         f"Rows: {c['rows']}   entry strikes: {c['entries']}"]
    for s, v in sorted(c["series"].items()):
        L.append(f"COUNT series={s} rows={v['rows']} strikes={v['strikes']} settled={v['settled']} void={v['void']} "
                 f"days={v['days']}")
    if not c["rows"]:
        L.append("No rows yet.")
    for r in res["results"]:
        L.append(f"RESULT series={r['series']} side={r['side']} band={r['band']} contracts={r['contracts']} days={r['days']} "
                 f"mean_cents={_c(r['mean_c'])} low_cents={_c(r['low_c'])} high_cents={_c(r['high_c'])} verdict={r['verdict']}")
    L.append("H1 (pre-registered) is the line: series=KXBTCD side=NO band=upside_yes_2_35c. It alone gets a verdict; the rest are "
             "EXPLORATORY. KXAAAGASW is count-only (the log is too short for a verdict).")
    L.append("Fee note: the smooth 0.07*P*(1-P) is used; Kalshi rounds up per order with a 1 cent minimum, so real small orders pay more.")
    return "\n".join(L)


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
    return 0


if __name__ == "__main__":
    sys.exit(main())
