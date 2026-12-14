#!/usr/bin/env python3
"""Offline, hand-run backfill for the 15-minute commodity SCALP measure (MEASURE ONLY: no key, no account, no order).

    python3 tools/scalp15_backfill.py --out ~/dev/research/scalp15/scalp.db [--days 14] [--series KXGOLD15M,...]
    python3 tools/scalp15_report.py --db ~/dev/research/scalp15/scalp.db

Same public, allowlisted, cached, spaced-out GETs as tools/commodity15_backfill.py (it imports that tool's request helper), but it
keeps what that tool throws away: each one-minute candle's HIGH of the yes bid and LOW of the yes ask inside the minute (`bid_hi`,
`ask_lo`), so the report can see a resting sell that was touched and fell back inside the minute. Rows go into table `c15_tob`
(`src='candle'`), the same table the live recorder writes (`src='live'`, `bid_hi`/`ask_lo` NULL there), plus `c15_result`.
Granularity limit: ONE MINUTE. No order-book sizes, no seconds. Prices are fractions of 1.
"""
import argparse
import os
import sqlite3
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import commodity15_backfill as cb  # noqa: E402  (public-GET helper, discovery, result rows)

DDL = ("create table if not exists c15_tob(id integer primary key, ts real, series text, ticker text, open_ts real, close_ts real, "
       "yes_bid real, yes_ask real, yes_bid_sz real, yes_ask_sz real, last real, vol real, strike real, tin real, tleft real, "
       "bid_hi real, ask_lo real, src text)",
       "create index if not exists c15_tob_t on c15_tob(ticker, ts)",
       "create index if not exists c15_tob_ts on c15_tob(ts)",
       "create table if not exists c15_result(ticker text primary key, series text, event text, open_ts real, close_ts real, "
       "strike real, final_value real, result integer, ts real)",
       "create index if not exists c15_result_close on c15_result(close_ts)")
INS = ("insert into c15_tob(ts,series,ticker,open_ts,close_ts,yes_bid,yes_ask,yes_bid_sz,yes_ask_sz,last,vol,strike,tin,tleft,"
       "bid_hi,ask_lo,src) values(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)")


def candle_tob_rows(series, m, candles):
    """Rows of one settled window from its one-minute candles: closing bid/ask/last plus the minute's bid high and ask low. Pure."""
    o, c = cb.iso_ts(m.get("open_time")), cb.iso_ts(m.get("close_time"))
    if o is None or c is None:
        return []
    strike = cb.num(m.get("floor_strike"))
    rows = []
    for k in sorted(candles or [], key=lambda x: x.get("end_period_ts") or 0):
        ts = cb.num(k.get("end_period_ts"))
        if ts is None or ts <= o or ts > c:
            continue
        yb = cb.px((k.get("yes_bid") or {}).get("close_dollars"))
        ya = cb.px((k.get("yes_ask") or {}).get("close_dollars"))
        if yb is None or ya is None or yb > ya + 1e-9:
            continue                                            # no two-sided book, or crossed: not a usable state
        bh = cb.px((k.get("yes_bid") or {}).get("high_dollars"))
        al = cb.px((k.get("yes_ask") or {}).get("low_dollars"))
        bh = yb if bh is None else max(bh, yb)
        al = ya if al is None else min(al, ya)
        rows.append((ts, series, m["ticker"], o, c, yb, ya, None, None, cb.px((k.get("price") or {}).get("close_dollars")),
                     cb.num(k.get("volume_fp")), strike, ts - o, c - ts, bh, al, "candle"))
    return rows


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", default=os.path.expanduser("~/dev/research/scalp15/scalp.db"))
    ap.add_argument("--cache", default=None)
    ap.add_argument("--days", type=float, default=14.0)
    ap.add_argument("--series", default="")
    ap.add_argument("--gap", type=float, default=0.15)
    ap.add_argument("--max-requests", type=int, default=20000)
    a = ap.parse_args(argv)
    state = {"next": 0.0, "max": a.max_requests}
    cache = a.cache or os.path.join(os.path.dirname(os.path.abspath(a.out)), "cache")
    found = cb.discover(cb.get("/series", {"category": cb.CATEGORIES[0]}, cache, a.gap, state)) or {t: {} for t in cb.SEED}
    names = [s for s in a.series.split(",") if s] or sorted(found)
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    con = sqlite3.connect(a.out)
    for s in DDL:
        con.execute(s)
    for t in names:
        ms = cb.settled_markets(t, a.days, cache, a.gap, state)
        done = 0
        for m in ms:
            rr = cb.result_row(t, m)
            if rr is None or rr[3] is None or rr[4] is None:
                continue
            if con.execute("select 1 from c15_result where ticker=?", (m["ticker"],)).fetchone():
                continue
            d = cb.get(f"/series/{cb.urllib.parse.quote(t, safe='')}/markets/{cb.urllib.parse.quote(m['ticker'], safe='')}/candlesticks",
                       {"start_ts": int(rr[3]), "end_ts": int(rr[4]), "period_interval": 1}, cache, a.gap, state)
            if d is None:
                if state.get("req", 0) >= a.max_requests:
                    break
                continue
            rows = candle_tob_rows(t, m, d.get("candlesticks", []))
            if rows:
                con.executemany(INS, rows)
                con.execute("insert or replace into c15_result values(?,?,?,?,?,?,?,?,?)", rr)
                done += 1
                if done % 50 == 0:
                    con.commit()
            if state.get("req", 0) >= a.max_requests:
                break
        con.commit()
        print(f"SCALP15_BACKFILL series={t} windows={done} of {len(ms)} listed 429s={state.get('429', 0)}", flush=True)
        if state.get("req", 0) >= a.max_requests:
            print("stopped at --max-requests; rerun resumes from the cache")
            break
    con.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
