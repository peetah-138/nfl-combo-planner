#!/usr/bin/env python3
"""Crypto recorder report: out of sample, after fees, does cryptofair's fair price beat Kalshi's crypto quotes? MEASURE ONLY.

    python3 tools/crypto_rec_report.py --db <history.db>
    python3 tools/crypto_rec_report.py --db <history.db> --quiet-unless-positive    # prints nothing unless the verdict is CANDIDATE

Reads what the engine's crypto recorder wrote (tables cryp_tob, cryp_spot, cryp_result: public Kalshi top of book about once a minute
beside the public Coinbase spot price, then Kalshi's settled answer). Read-only (sqlite mode=ro), no network, no account, never starts the
app, never imports trading code. Same model as tools/cryptofair_report.py (zero-drift Black-Scholes N(d2), vol = stdev of 1-minute log
returns over the prior 60 minutes of RECORDED spot, taker fee 0.07 x P x (1 - P)), now on fresh two-sided quotes instead of 1-hour candles.

How it measures (fixed before any data was looked at):
  * Entries are taken at 60, 30, 10 and 5 minutes before close, from the recorded row nearest each mark (within 90 s). Strikes within
    0.05% of spot are dropped (the CF Benchmarks basis blurs them). YES is bought at the ask, NO at 1 - yes bid; the side with the larger
    edge is taken, only if that side's size is positive.
  * Whole Eastern-time days are split: the first 70% TRAIN, the last 30% TEST. Train picks ONE cell from a small grid (vol scale x edge
    threshold); the test days judge that one cell ONCE. Nothing is tuned on the test days.
  * Net per contract (cents) = payoff - ask - taker fee. The 5th percentile of a whole-day bootstrap, corrected for the grid size
    (Bonferroni), must be above 0.
  * Verdict: CANDIDATE needs test days >= 5, test entries >= 100, a positive train mean for the chosen cell and the corrected lower bound
    above 0. NO EDGE: the same sample size and a test mean that is not positive (or an upper bound below 0). COLLECTING: not enough days
    or entries yet. INCONCLUSIVE: enough data, a positive mean, but not proven. A CANDIDATE is a question for Pete, never an action.
  * Also printed, information only: Brier score of the model vs the market mid on the test days (is the model a better probability
    forecast than the market?). The verdict rests on net cents after fees, not on that.
Caveats: the CF Benchmarks settlement (a 60-second multi-venue average) is not Coinbase alone; contracts are correlated inside a day
(hence whole-day resampling); the real taker fee rounds up per order (the smooth formula flatters slightly); a sample of weeks is short.
Output is cents per contract, fractions and counts only. No dollar amounts, balances, keys or tickers.
"""
import argparse
import math
import random
import sqlite3
import sys
import zlib
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import cryptofair_report as CF  # noqa: E402  (pure functions only: fee, N(d2), vol; its network client is never started here)

MARKS_MIN = (60, 30, 10, 5)
MARK_TOL_S = 90                   # a row within this many seconds of a mark is that mark's snapshot
VOL_WINDOW = 60                   # minutes of recorded spot behind the vol estimate
VOL_SCALES = (0.8, 1.0, 1.25, 1.5)
EDGES_C = (3.0, 5.0, 10.0)
CELLS = len(VOL_SCALES) * len(EDGES_C)
TRAIN_FRAC = 0.7
MIN_TRAIN_N = 30                  # a train cell needs this many entries to be chosen
MIN_TEST_DAYS = 5
MIN_TEST_N = 100
NBOOT = 2000
ALPHA = 0.05
BRIER_MID_BAND = (0.02, 0.98)


def fee(p):
    return CF.fee(p)


# ---------------------------------------------------------------- load (read-only)
def connect_ro(path):
    return sqlite3.connect(Path(path).absolute().as_uri() + "?mode=ro", uri=True)


def has_table(db, name):
    return db.execute("select 1 from sqlite_master where type='table' and name=?", (name,)).fetchone() is not None


def mark_rows_sql(tob, res):
    """(#1285) The WHERE clause that keeps only the rows the report can ever use: rows of settled markets (a result of 0 or 1) within MARK_TOL_S
    of one of MARKS_MIN before the close, which is exactly what `pick` accepts. Everything else in a 4M-row table was loaded and then ignored.
    Same float arithmetic as `pick` (close - ts - mark*60, absolute, <= tol), so the rows picked are identical. `tob` and `res` are table names
    this module and tools/altcrypto_rec_report.py pass in, never user input."""
    marks = " or ".join(f"abs((close_ts - ts) - {m * 60}) <= {MARK_TOL_S}" for m in MARKS_MIN)
    return f"ticker in (select ticker from {res} where result in (0, 1)) and ({marks})"


def load(path):
    """({ticker: [row dicts by ts]}, {product: [(ts, price)]}, {ticker: result 0/1}). Missing tables = empty. The recorder table is read through
    one streaming cursor and only the mark rows are kept (#1285), so memory is a few rows per market, not every recorded row."""
    db = connect_ro(path)
    try:
        tob, spot, res = defaultdict(list), defaultdict(list), {}
        if has_table(db, "cryp_tob"):
            keep = mark_rows_sql("cryp_tob", "cryp_result") if has_table(db, "cryp_result") else "0"
            cur = db.execute("select ts, series, ticker, product, close_ts, strike, yes_bid, yes_ask, yes_bid_sz, yes_ask_sz, spot, tleft "
                             "from cryp_tob where " + keep + " order by ts")
            for r in cur:
                tob[r[2]].append(dict(zip(("ts", "series", "ticker", "product", "close_ts", "strike", "yes_bid", "yes_ask", "yes_bid_sz",
                                           "yes_ask_sz", "spot", "tleft"), r)))
        if has_table(db, "cryp_spot"):
            for ts, prod, px in db.execute("select ts, product, price from cryp_spot order by ts"):
                spot[prod].append((ts, px))
        if has_table(db, "cryp_result"):
            res = {t: r for t, r in db.execute("select ticker, result from cryp_result where result in (0, 1)")}
        return tob, spot, res
    finally:
        db.close()


def closes_of(spot_rows):
    """{minute start ts: last recorded spot price in that minute}. Rows must be ordered by ts."""
    out = {}
    for ts, px in spot_rows:
        out[int(ts // 60) * 60] = px
    return out


def eastern_day(ts):
    return CF.eastern_day(ts)


# ---------------------------------------------------------------- entries
def pick(rows, close_ts, mark_min, tol=MARK_TOL_S):
    """The row whose time to close is nearest mark_min minutes, within tol seconds, else None."""
    best, bd = None, None
    for r in rows:
        d = abs((close_ts - r["ts"]) - mark_min * 60)
        if d <= tol and (bd is None or d < bd):
            best, bd = r, d
    return best


def entries(tob, spot, res, vol_window=VOL_WINDOW):
    """One dict per (market, mark) with a model probability at vol scale 1 (`sig` = per-minute vol), both sides' prices and the outcome.
    Only settled markets (a result of 0 or 1) with a usable recorded vol are included."""
    closes = {p: closes_of(v) for p, v in spot.items()}
    out = []
    for tk, rows in tob.items():
        if tk not in res or not rows:
            continue
        for mark in MARKS_MIN:
            r = pick(rows, rows[0]["close_ts"], mark)
            if r is None or r["spot"] is None or r["strike"] is None:
                continue
            if abs(r["strike"] / r["spot"] - 1.0) < CF.EXCLUDE_NEAR:
                continue
            t = int(r["ts"] // 60) * 60
            cl = closes.get(r["product"], {})
            sig = CF.vol_1m(cl, t, vol_window)
            if not sig:
                continue
            out.append({"day": eastern_day(r["ts"]), "mark": mark, "asset": r["product"], "series": r["series"], "spot": r["spot"], "strike": r["strike"],
                        "minutes": (r["close_ts"] - r["ts"]) / 60.0, "sig": sig, "bid": r["yes_bid"], "ask": r["yes_ask"],
                        "bid_sz": r["yes_bid_sz"], "ask_sz": r["yes_ask_sz"], "result": res[tk]})
    return out


def fair(e, scale=1.0):
    return CF.fair_above(e["spot"], e["strike"], e["sig"] * scale, e["minutes"])


def trade(e, scale, edge_c):
    """The best side at this vol scale if its edge is at least edge_c cents: {side, ask, edge_c, net_c}, else None."""
    p = fair(e, scale)
    if p is None:
        return None
    opts = []
    if e["ask"] is not None and (e["ask_sz"] or 0) > 0:
        opts.append(("YES", e["ask"], (p - e["ask"]) * 100.0, 1 if e["result"] == 1 else 0))
    if e["bid"] is not None and (e["bid_sz"] or 0) > 0:
        ask_no = 1.0 - e["bid"]
        opts.append(("NO", ask_no, ((1.0 - p) - ask_no) * 100.0, 1 if e["result"] == 0 else 0))
    if not opts:
        return None
    side, ask, edge, win = max(opts, key=lambda o: o[2])
    if edge < edge_c - 1e-9:
        return None
    return {"side": side, "ask": ask, "edge_c": edge, "net_c": (win - ask - fee(ask)) * 100.0}


# ---------------------------------------------------------------- statistics
def boot(clusters, key, lo_q=ALPHA, hi_q=1 - ALPHA, n=NBOOT):
    """(mean, lo, hi): pooled per-contract mean and its bootstrap quantiles, resampling WHOLE days. Seeded: same data, same answer."""
    cl = [(sum(v), len(v)) for v in clusters.values() if v]
    tot = sum(k for _, k in cl)
    if not tot:
        return None
    mean = sum(s for s, _ in cl) / tot
    if len(cl) < 2:
        return mean, -math.inf, math.inf
    rng = random.Random(zlib.crc32(key.encode()))
    ms = sorted(sum(s for s, _ in p) / sum(k for _, k in p) for p in (rng.choices(cl, k=len(cl)) for _ in range(n)))
    return mean, ms[int(lo_q * (n - 1))], ms[min(n - 1, int(hi_q * (n - 1)))]


def by_day(rows, field):
    d = defaultdict(list)
    for r in rows:
        d[r["day"]].append(r[field])
    return d


def split_days(days):
    """(train days, test days): the earlier TRAIN_FRAC of whole days train, the rest test. Never overlapping."""
    ds = sorted(set(days))
    k = int(len(ds) * TRAIN_FRAC)
    return ds[:k], ds[k:]


def cell_rows(ents, scale, edge_c):
    rows = []
    for e in ents:
        t = trade(e, scale, edge_c)
        if t:
            rows.append(dict(t, day=e["day"], mark=e["mark"], asset=e["asset"]))
    return rows


def choose_cell(train):
    """The (scale, edge_c) with the best mean net among cells with >= MIN_TRAIN_N train entries, with that mean and n; None when none qualifies."""
    best = None
    for sc in VOL_SCALES:
        for ec in EDGES_C:
            rows = cell_rows(train, sc, ec)
            if len(rows) < MIN_TRAIN_N:
                continue
            m = sum(r["net_c"] for r in rows) / len(rows)
            if best is None or m > best[2]:
                best = (sc, ec, m, len(rows))
    return best


def verdict(test_days, n, mean, lo, hi, train_mean):
    """CANDIDATE / NO EDGE / COLLECTING / INCONCLUSIVE, per the rules in the module docstring."""
    if test_days < MIN_TEST_DAYS or n < MIN_TEST_N:
        return "COLLECTING"
    if train_mean is not None and train_mean > 0 and lo is not None and lo > 0:
        return "CANDIDATE"
    if mean <= 0 or (hi is not None and hi < 0):
        return "NO EDGE"
    return "INCONCLUSIVE"


def brier_gain(ents, days):
    """Information only: on the given days, entries with a two-sided quote, mean (mid - outcome)^2 minus (model - outcome)^2 in thousandths
    (positive = the model forecasts better than the market mid) with a whole-day bootstrap interval. None when there is nothing."""
    rows = []
    for e in ents:
        if e["day"] not in days or e["bid"] is None or e["ask"] is None:
            continue
        mid = (e["bid"] + e["ask"]) / 2.0
        p = fair(e)
        if p is None or not (BRIER_MID_BAND[0] < mid < BRIER_MID_BAND[1]):
            continue
        y = float(e["result"])
        rows.append({"day": e["day"], "g": ((mid - y) ** 2 - (p - y) ** 2) * 1000.0})
    if not rows:
        return None
    b = boot(by_day(rows, "g"), "brier")
    return (len(rows),) + b


# ---------------------------------------------------------------- analysis and output
def analyse(ents):
    days = sorted({e["day"] for e in ents})
    tr, te = split_days(days)
    res = {"entries": len(ents), "days": len(days), "train_days": len(tr), "test_days": len(te), "cell": None, "verdict": "COLLECTING"}
    if len(days) < 2 or not tr or not te:
        return res
    train = [e for e in ents if e["day"] in set(tr)]
    test = [e for e in ents if e["day"] in set(te)]
    cell = choose_cell(train)
    res["cell"] = cell
    if cell is None:
        res["verdict"] = "COLLECTING" if len(te) < MIN_TEST_DAYS else "NO EDGE"
        res["note"] = "no train cell had enough entries with a positive-edge trade" if len(te) >= MIN_TEST_DAYS else None
        res["brier"] = brier_gain(ents, set(te))
        return res
    rows = cell_rows(test, cell[0], cell[1])
    res["test_n"] = len(rows)
    res["test_days_with_trades"] = len({r["day"] for r in rows})
    b = boot(by_day(rows, "net_c"), "test", ALPHA / CELLS, 1 - ALPHA / CELLS) if rows else None
    if b:
        res.update(mean=b[0], lo=b[1], hi=b[2])
        res["verdict"] = verdict(res["test_days_with_trades"], len(rows), b[0], b[1], b[2], cell[2])
    else:
        res["verdict"] = "COLLECTING" if len(te) < MIN_TEST_DAYS else "NO EDGE"
    res["cuts"] = {k: _cut(rows, k) for k in ("asset", "mark", "side")}
    res["brier"] = brier_gain(ents, set(te))
    return res


def _cut(rows, key):
    d = defaultdict(list)
    for r in rows:
        d[r[key]].append(r["net_c"])
    return {k: (len(v), sum(v) / len(v)) for k, v in sorted(d.items())}


def _c(x):
    return "n/a" if x is None else ("-inf" if x == -math.inf else ("inf" if x == math.inf else f"{x:+.2f}"))


def render(res):
    L = ["Crypto recorder: does cryptofair beat the market, out of sample, after fees?",
         f"  settled entries {res['entries']} on {res['days']} Eastern days (train {res['train_days']} / test {res['test_days']})"]
    if res["cell"]:
        sc, ec, m, n = res["cell"]
        L.append(f"  cell chosen on TRAIN only: vol x{sc}, edge >= {ec:g}c; train mean {_c(m)}c over {n} entries")
    if "mean" in res:
        L.append(f"  TEST (judged once): {res['test_n']} entries on {res['test_days_with_trades']} days, mean net {_c(res['mean'])}c per contract, "
                 f"corrected 95% interval [{_c(res['lo'])}, {_c(res['hi'])}] (grid of {CELLS}, Bonferroni)")
        for k, cut in res.get("cuts", {}).items():
            L.append("    by " + k + ": " + "; ".join(f"{a}: n={n} mean {_c(m)}c" for a, (n, m) in cut.items()))
    elif res.get("note"):
        L.append("  " + res["note"])
    br = res.get("brier")
    if br:
        L.append(f"  information only, model vs market mid as a probability forecast on the test days: {br[0]} entries, Brier gain {_c(br[1])} thousandths "
                 f"(positive = model better), 90% interval [{_c(br[2])}, {_c(br[3])}]; this is not a trading result")
    v = res["verdict"]
    L.append({"CANDIDATE": "  CANDIDATE: a positive after-fee edge survived the test days. Not proven and not live: a decision for Pete only, "
                           "with more days and his go-ahead.",
              "NO EDGE": "  NO EDGE: out of sample the model does not beat the market after fees. Nothing to act on.",
              "COLLECTING": f"  COLLECTING: not enough yet (need >= {MIN_TEST_DAYS} test days and >= {MIN_TEST_N} test entries). Let the recorder run.",
              "INCONCLUSIVE": "  INCONCLUSIVE: the test mean is positive but the corrected interval includes zero. Keep recording."}[v])
    L.append(f"RESULT: cryptorec verdict={v} entries={res['entries']} days={res['days']} test_n={res.get('test_n', 0)} "
             f"mean_net_c={_c(res.get('mean'))} lo_c={_c(res.get('lo'))} hi_c={_c(res.get('hi'))}")
    return "\n".join(L)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--db", required=True, help="the history sqlite file the recorder writes (opened read-only)")
    ap.add_argument("--vol-window", type=int, default=VOL_WINDOW, help="minutes of recorded spot behind the vol estimate (default 60)")
    ap.add_argument("--quiet-unless-positive", action="store_true", help="print nothing unless the verdict is CANDIDATE")
    a = ap.parse_args(argv)
    if not Path(a.db).exists():
        print(f"no such file: {a.db}", file=sys.stderr)
        return 2
    tob, spot, res = load(a.db)
    r = analyse(entries(tob, spot, res, a.vol_window))
    if a.quiet_unless_positive and r["verdict"] != "CANDIDATE":
        return 0
    print(render(r))
    return 0


if __name__ == "__main__":
    sys.exit(main())
