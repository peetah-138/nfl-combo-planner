#!/usr/bin/env python3
"""Plain round-trip replay for the 15-minute commodity markets (gold first). MEASURE ONLY: it places nothing, reads no account, makes no
network request, opens each history file read-only and prints cents per contract and counts only. Nothing acts on it.

    python3 tools/scalp15_roundtrip.py --db ~/combowatch/combo_history.db [--db scalp.db] [--series KXGOLD15M] [--kmax 10]
                                       [--exit hold|stop3|stop5|stop10|time3m|s5+t3m] [--contracts 10] [--maker-coef 0]

The same file can come from the production Mac with `python3 tools/scalp15_pull.py --out scalp.db --since 7d` (public quote rows only).

THE QUESTION: rest a BUY, and once it fills rest a SELL k cents above it. Over every 15-minute window, how often do both fill, and what does
one round trip net after fees? k runs 1..--kmax (default 10); no k is privileged. It is the plain per-k view of the simulator in
tools/scalp15_report.py (same fill model, same fees; that file also searches price levels, states and exits and holds out the last days).

WHEN THE BUY IS PLACED: not only at the window start. Every price level the bid (maker) or ask (taker) FIRST reaches inside a window, on each
side (YES, and NO as the mirror), is one attempt, from minute 4 until 2 minutes are left (earlier entries are shown apart as a control).
Attempts inside one window overlap and are NOT independent; counts of windows and days are printed so the width of the interval can be judged.

ASSUMPTIONS, STATED PLAINLY
  MAKER buy   rests AT the bid. Queue position is unknown, so it fills only if a later tick's ask traded THROUGH it by 1c (the conservative model,
              used for every verdict). Cancelled with 3 minutes left. The optimistic model (a mere touch fills) is printed beside it as a ceiling.
  TAKER buy   pays the ask at once; the sell then rests at ask + k.
  SELL        rests and fills only on a LATER tick whose bid went THROUGH the target by 1c (never the entry tick), at its own limit price.
  UNFILLED    a sell that never fills is closed by the exit rule (default hold: sold at the bid with 1 minute left, taker fee).
  FEES        Kalshi quadratic taker fee ceil(0.07 x N x P x (1-P) x 100) cents per order of N contracts (default 10; 1.8c per contract at 50c).
              A RESTING order pays NO fee on this fee type (series metadata); --maker-coef 0.0175 charges Kalshi's maker schedule as a sensitivity.
  THE PRICE TO BEAT: a taker-in, taker-out round trip costs about 2 x the fee plus the spread, roughly 4-5c at mid prices.
  DATA        live rows are 5-10 second samples, so a spike between samples is invisible (fills are under-counted there, and the stop/exit prices
              are sampled); candle rows are 1-minute high/low. Neither shows queue position or the underlying price.

VERDICT per k and overall: NO EDGE (mean <= 0, or the whole interval below 0), CANDIDATE (enough attempts and days and the lower end of the
day-cluster bootstrap interval, widened for the number of k and modes tried, above 0), else COLLECTING. CANDIDATE here is IN-SAMPLE and only
a lead: tools/scalp15_report.py must confirm it on held-out days. Too few windows or days is said so, never smoothed over.
"""
import argparse
import os
import sqlite3
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import scalp15_report as R  # noqa: E402

MIN_WINDOWS = 30            # below this the report only says how much it has seen
MIN_DAYS = 3
MIN_ATTEMPTS = 100
ALPHA = 0.05
TIME_BANDS = ((120.0, 300.0, "2-5 min left"), (300.0, 600.0, "5-10 min left"), (600.0, 901.0, "10-11 min left (min 4-5)"))


def cell_verdict(n, ndays, mean, lo, hi):
    if n > 0 and (mean <= 0 or hi < 0):
        return "NO EDGE"
    if n >= MIN_ATTEMPTS and ndays >= MIN_DAYS and lo > 0:
        return "CANDIDATE"
    return "COLLECTING"


def overall(cells, windows, days):
    if windows < MIN_WINDOWS or days < MIN_DAYS:
        return "COLLECTING"
    if any(c == "CANDIDATE" for c in cells):
        return "CANDIDATE"
    if cells and all(c == "NO EDGE" for c in cells):
        return "NO EDGE"
    return "COLLECTING"


def rows_for(evs, mode, k, ex, mdl="c"):
    """(summary tuple, day-agg) of the not-early events of one mode for one k/exit/model."""
    sel = [e for e in evs if e["mode"] == mode and not e["early"]]
    d = R.agg_days(sel, R.CI[(mdl, k, ex)])
    return R.summarise(d), d


def fmt(x, dg=2):
    return R.fmt(x, dg)


def report_one(series, src, windows, a, out):
    p = out.append
    days = sorted({w["day"] for w in windows})
    evs = []
    for w in windows:
        evs.extend(R.build_events(w, a.contracts, "stop", a.maker_coef))
    p("")
    p(f"=== {series} ({src} rows): {len(windows)} settled windows, {len(days)} days ({days[0]} .. {days[-1]}), {len(evs)} entry attempts ===")
    if len(windows) < MIN_WINDOWS or len(days) < MIN_DAYS:
        p(f"SMALL DATA: {len(windows)} windows over {len(days)} days is under the {MIN_WINDOWS} windows / {MIN_DAYS} days this report wants; "
          f"the numbers below are shown for orientation only and carry no verdict.")
    spreads = sorted(e["spread"] for e in evs)
    med_sp = spreads[len(spreads) // 2] if spreads else None
    fee50 = R.fee_c(0.5, a.contracts)
    p(f"price to beat: taker in + taker out at 50c = 2 x {fee50:.2f}c fee + median spread {fmt(med_sp, 1)}c = about "
      f"{fmt(2 * fee50 + (med_sp or 0), 1)}c per round trip")
    ntests = 2 * a.kmax
    conf = 1.0 - ALPHA / ntests
    cells_v = []
    for mode, label in (("M", "MAKER buy at the bid, resting sell +k"), ("T", "TAKER buy at the ask, resting sell +k")):
        p("")
        p(f"{label}   (exit rule for an unfilled sell: {a.exit}; conservative fill model; entries from minute 4 on)")
        p("  k   attempts  buy fills  sell fills(of buys)  net/attempt  net/round-trip  interval  optimistic net/attempt  verdict")
        for k in range(1, a.kmax + 1):
            s, d = rows_for(evs, mode, k, a.exit)
            n, mean, bf, sf, per_fill, _pos, nd = s
            if n == 0:
                p(f"  {k:<3d} no attempts")
                continue
            lo, hi = R.boot_interval(d, sorted(d), conf=conf, B=a.boot)
            v = cell_verdict(n, nd, mean, lo, hi)
            cells_v.append(v)
            so = rows_for(evs, mode, k, "hold", "o")[0]
            iv = "wide (1 day)" if lo == float("-inf") else f"{fmt(lo)}..{fmt(hi)}"
            p(f"  {k:<3d} {n:8d}  {bf * 100:8.0f}%  {sf * 100:18.0f}%  {fmt(mean):>11s}  {fmt(per_fill):>14s}  {iv:>14s}  {fmt(so[1]):>22s}  {v}")
            p(f"RESULT roundtrip series={series} src={src} mode={mode} k={k} attempts={n} buy_fill={bf:.3f} sell_fill={sf:.3f} "
              f"net_per_attempt={mean:.3f} net_per_roundtrip={per_fill:.3f} lo={lo:.3f} hi={hi:.3f} verdict={v}")
    best = None
    for mode in ("M", "T"):
        for k in range(1, a.kmax + 1):
            s, _d = rows_for(evs, mode, k, a.exit)
            if s[0] and (best is None or s[1] > best[0]):
                best = (s[1], mode, k, s[0])
    if best:
        p("")
        p(f"best-looking cell (IN-SAMPLE, picked after seeing the data, so flattering): mode {best[1]} k={best[2]} nets {fmt(best[0])}c per attempt "
          f"over {best[3]} attempts. With {ntests} cells tried a positive best is expected by chance; do not trade on it.")
        ctrl = [e for e in evs if e["mode"] == best[1] and e["early"]]
        if ctrl:
            cs = R.summarise(R.agg_days(ctrl, R.CI[("c", best[2], a.exit)]))
            p(f"control, same cell with entries in the first 4 minutes: {cs[0]} attempts, net {fmt(cs[1])}c per attempt")
        p("by time left at entry, same cell (attempts, net per attempt):")
        for lo_t, hi_t, name in TIME_BANDS:
            sel = [e for e in evs if e["mode"] == best[1] and not e["early"] and lo_t <= e["tleft"] < hi_t]
            sm = R.summarise(R.agg_days(sel, R.CI[("c", best[2], a.exit)]))
            p(f"  {name:28s} {sm[0]:6d}  {fmt(sm[1]) if sm[0] else '   -':>8s}")
    v = overall(cells_v, len(windows), len(days))
    p("")
    if v == "NO EDGE":
        why = "every k, maker and taker, nets zero or less after fees and unfilled sells (in-sample)"
    elif v == "CANDIDATE":
        why = "at least one k beats zero with the widened interval; a LEAD only, confirm on held-out days with tools/scalp15_report.py"
    elif len(windows) < MIN_WINDOWS or len(days) < MIN_DAYS:
        why = f"only {len(windows)} windows over {len(days)} days seen; not enough to say anything"
    else:
        why = "the intervals still straddle zero; not proven either way, keep recording"
    p(f"VERDICT {series} {src}: {v}: {why}")
    p(f"RESULT roundtrip_verdict series={series} src={src} windows={len(windows)} days={len(days)} verdict={v}")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--db", action="append", required=True)
    ap.add_argument("--series", default="KXGOLD15M", help="comma list or 'all'")
    ap.add_argument("--src", default="auto", choices=("auto", "live", "candle"))
    ap.add_argument("--kmax", type=int, default=10, help="sell offsets 1..kmax cents (max 20)")
    ap.add_argument("--exit", default="hold", choices=R.EXN)
    ap.add_argument("--contracts", type=int, default=10)
    ap.add_argument("--maker-coef", type=float, default=0.0)
    ap.add_argument("--boot", type=int, default=300)
    a = ap.parse_args(argv)
    a.kmax = max(1, min(a.kmax, max(R.KS)))
    flt = None if a.series == "all" else {x for x in a.series.split(",") if x}
    out = ["Round-trip replay (MEASURE ONLY): resting buy + resting sell on 15-minute commodity windows"]
    try:
        data = R.load(a.db, flt)
    except (sqlite3.Error, OSError) as err:
        print(f"RESULT roundtrip_verdict COLLECTING cannot open a history file read-only ({type(err).__name__}); nothing was read")
        return 2
    shown = 0
    for (series, src) in sorted(data):
        if a.src != "auto" and src != a.src:
            continue
        report_one(series, src, data[(series, src)], a, out)
        shown += 1
    if not shown:
        out.append("RESULT roundtrip_verdict COLLECTING 0 settled windows with top-of-book rows seen (run the recorder, or "
                   "python3 tools/scalp15_pull.py to copy the rows from the production Mac)")
    print("\n".join(out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
