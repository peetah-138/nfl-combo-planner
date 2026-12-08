#!/usr/bin/env python3
"""Offline, hand-run backfill for the 15-minute commodity measure (measure only: no key, no account, no order).

    python3 tools/commodity15_backfill.py --list
    python3 tools/commodity15_backfill.py --out ~/dev/research/commodity15/backfill.db [--days 10] [--series KXGOLD15M,...]
    python3 tools/commodity15_report.py --db ~/dev/research/commodity15/backfill.db

Public GETs only, to Kalshi's market-data host, a fixed allowlist of paths (`/series`, `/markets`, and one market's
`candlesticks`), spaced out (`--gap` seconds, default 0.15) with a back-off on HTTP 429. Nothing is sent but query strings; no
key, no cookie, no account path. Every answer is cached on disk (`--cache`, default next to `--out`) so a rerun resumes and
repeats no request.

What it builds: for every SETTLED 15-minute commodity window it reads Kalshi's one-minute candlesticks and writes one snapshot per
minute (the minute's CLOSING yes bid / yes ask / last price) into the same two tables the live recorder uses (`c15_snap`,
`c15_result`), so `tools/commodity15_report.py` reads either. This is a COARSE path (15 points a window, closes only): a
sell is counted only when a minute's CLOSING bid reaches the target, so a fill that happened inside a minute and fell back is
missed. That is conservative for the exit and for the entry (the entry is the minute-closing ask), so this backfill
understates how often the thing Pete watches happens; it is a first look, not a verdict. Prices are fractions of 1.
"""
import argparse
import datetime as dt
import hashlib
import json
import os
import sqlite3
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

HOST = "https://api.elections.kalshi.com/trade-api/v2"
CATEGORIES = ("Commodities",)
SEED = ("KXGOLD15M", "KXSILVER15M", "KXWTI15M", "KXBRENT15M", "KXNATGAS15M", "KXCOPPER15M", "KXPLATINUM15M",
        "KXPALLADIUM15M", "KXCOFFEE15M")          # only used when the live /series read fails; same list as the engine's seed
MAX_BODY = 50_000_000                              # bytes read from any one answer

DDL = ("create table if not exists c15_snap(id integer primary key, ts real, series text, ticker text, event text, open_ts real, "
       "close_ts real, yes_bid real, yes_ask real, no_bid real, no_ask real, last real, vol real, strike real, tin real, tleft real)",
       "create index if not exists c15_snap_t on c15_snap(ticker, ts)",
       "create index if not exists c15_snap_ts on c15_snap(ts)",
       "create table if not exists c15_result(ticker text primary key, series text, event text, open_ts real, close_ts real, "
       "strike real, final_value real, result integer, ts real)",
       "create index if not exists c15_result_close on c15_result(close_ts)")


def allowed(path):
    """The only paths this tool ever asks for (a test pins this)."""
    return path in ("/series", "/markets") or (path.startswith("/series/") and path.endswith("/candlesticks")
                                               and path.count("/") == 5)


def get(path, params, cache_dir, gap, state):
    """One cached public GET. Returns parsed JSON, or None after repeated 429/5xx. Never sends anything but the query string."""
    if not allowed(path):
        raise ValueError("path not allowed")
    q = urllib.parse.urlencode(sorted((k, str(v)) for k, v in params.items()))
    key = hashlib.sha1((path + "?" + q).encode()).hexdigest()
    fp = os.path.join(cache_dir, key[:2], key + ".json") if cache_dir else None
    if fp and os.path.exists(fp):
        try:
            with open(fp) as f:
                return json.load(f)
        except (OSError, ValueError):
            pass
    for attempt in range(6):
        if state.get("req", 0) >= state.get("max", float("inf")):
            return None                                 # --max-requests reached: no further network request is made
        state["req"] = state.get("req", 0) + 1          # --max-requests counts real network requests (cache hits and retries: retries count)
        wait = state["next"] - time.time()
        if wait > 0:
            time.sleep(wait)
        state["next"] = time.time() + gap
        try:
            req = urllib.request.Request(HOST + path + ("?" + q if q else ""), headers={"User-Agent": "combo-planner-research/1.0"})
            with urllib.request.urlopen(req, timeout=30) as r:
                raw = r.read(MAX_BODY + 1)
            if len(raw) > MAX_BODY:
                return None
            data = json.loads(raw)
            if fp:
                os.makedirs(os.path.dirname(fp), exist_ok=True)
                with open(fp, "w") as f:
                    json.dump(data, f)
            return data
        except urllib.error.HTTPError as err:
            if err.code in (429, 500, 502, 503, 504):
                state["429"] = state.get("429", 0) + (1 if err.code == 429 else 0)
                time.sleep(min(30, 2 ** attempt))
                continue
            return None
        except (urllib.error.URLError, OSError, ValueError):
            time.sleep(min(30, 2 ** attempt))
    return None


def discover(payload):
    """{ticker: info} of the 15-minute series in the listed categories (pure; the engine's c15_parse_series does the same)."""
    out = {}
    for s in (payload or {}).get("series", []) or []:
        try:
            t = str(s.get("ticker") or "")
            if s.get("frequency") != "fifteen_min" or s.get("category") not in CATEGORIES or t.endswith("TEST") or not t:
                continue
            out[t] = {"title": s.get("title"), "category": s.get("category"), "fee_type": s.get("fee_type"),
                      "fee_multiplier": s.get("fee_multiplier")}
        except AttributeError:
            continue
    return out


def px(x):
    """A dollar string/number as a fraction of 1; None when absent, zero, one or unreadable."""
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return v if 0 < v < 1 else None


def num(x):
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return v if v == v and abs(v) != float("inf") else None


def iso_ts(x):
    try:
        return dt.datetime.fromisoformat(str(x).replace("Z", "+00:00")).timestamp()
    except (TypeError, ValueError):
        return None


def candle_rows(series, m, candles):
    """The snapshot rows of one settled window from its one-minute candles (closing bid/ask/last of each minute). Pure."""
    o, c = iso_ts(m.get("open_time")), iso_ts(m.get("close_time"))
    if o is None or c is None:
        return []
    ev = str(m.get("event_ticker") or "")
    strike = num(m.get("floor_strike"))
    rows = []
    for k in sorted(candles or [], key=lambda x: x.get("end_period_ts") or 0):
        ts = num(k.get("end_period_ts"))
        if ts is None or ts <= o or ts > c:
            continue
        yb = px((k.get("yes_bid") or {}).get("close_dollars"))
        ya = px((k.get("yes_ask") or {}).get("close_dollars"))
        last = px((k.get("price") or {}).get("close_dollars"))
        if yb is None and ya is None and last is None:
            continue
        if yb is not None and ya is not None and yb > ya + 1e-9:
            continue                                            # a crossed book is bad data
        rows.append((ts, series, m["ticker"], ev, o, c, yb, ya, None if ya is None else 1.0 - ya, None if yb is None else 1.0 - yb,
                     last, num(k.get("volume_fp")), strike, ts - o, c - ts))
    return rows


def result_row(series, m):
    r = m.get("result")
    if r not in ("yes", "no"):
        return None
    return (m["ticker"], series, str(m.get("event_ticker") or ""), iso_ts(m.get("open_time")), iso_ts(m.get("close_time")),
            num(m.get("floor_strike")), num(m.get("expiration_value")), 1 if r == "yes" else 0, iso_ts(m.get("settlement_ts")))


def settled_markets(series, days, cache, gap, state, now=None):
    """Settled markets of `series` that closed within `days`, newest first (paged)."""
    now = now or time.time()
    out, cursor = [], None
    while True:
        p = {"series_ticker": series, "status": "settled", "limit": 1000}
        if cursor:
            p["cursor"] = cursor
        # the cursor pages are not cached by content of time, so a rerun may read a longer list: that is fine
        d = get("/markets", p, cache, gap, state)
        if not d:
            break
        got = d.get("markets", []) or []
        out += [m for m in got if (iso_ts(m.get("close_time")) or 0) >= now - days * 86400]
        cursor = d.get("cursor")
        last = iso_ts(got[-1].get("close_time")) if got else None
        if not cursor or not got or (last is not None and last < now - days * 86400):
            break
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--list", action="store_true", help="only list the 15-minute commodity series Kalshi has and their open markets")
    ap.add_argument("--out", default=os.path.expanduser("~/dev/research/commodity15/backfill.db"))
    ap.add_argument("--cache", default=None)
    ap.add_argument("--days", type=float, default=10.0)
    ap.add_argument("--series", default="")
    ap.add_argument("--gap", type=float, default=0.15, help="seconds between requests")
    ap.add_argument("--max-requests", type=int, default=20000)
    a = ap.parse_args(argv)
    state = {"next": 0.0, "max": a.max_requests}
    cache = a.cache or os.path.join(os.path.dirname(os.path.abspath(a.out)), "cache")
    found = discover(get("/series", {"category": CATEGORIES[0]}, cache if not a.list else None, a.gap, state))
    if not found:
        print("series list unreadable; using the seed list")
        found = {t: {} for t in SEED}
    names = [s for s in a.series.split(",") if s] or sorted(found)
    if a.list:
        for t in names:
            info = found.get(t, {})
            d = get("/markets", {"series_ticker": t, "status": "open", "limit": 5}, None, a.gap, state) or {}
            ms = d.get("markets", [])
            m = ms[0] if ms else {}
            print(f"SERIES {t} title={info.get('title')} fee_type={info.get('fee_type')} fee_mult={info.get('fee_multiplier')} "
                  f"open_now={len(ms)} tick={m.get('price_level_structure')} strike_type={m.get('strike_type')} "
                  f"window={m.get('open_time')}..{m.get('close_time')}")
        return 0
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    con = sqlite3.connect(a.out)
    for s in DDL:
        con.execute(s)
    for t in names:
        ms = settled_markets(t, a.days, cache, a.gap, state)
        done = 0
        for m in ms:
            rr = result_row(t, m)
            if rr is None or rr[3] is None or rr[4] is None:
                continue
            if con.execute("select 1 from c15_result where ticker=?", (m["ticker"],)).fetchone():
                continue
            d = get(f"/series/{urllib.parse.quote(t, safe='')}/markets/{urllib.parse.quote(m['ticker'], safe='')}/candlesticks",
                    {"start_ts": int(rr[3]), "end_ts": int(rr[4]), "period_interval": 1}, cache, a.gap, state)
            if d is None:
                if state.get("req", 0) >= a.max_requests:
                    break
                continue
            rows = candle_rows(t, m, d.get("candlesticks", []))
            if rows:
                con.executemany("insert into c15_snap(ts,series,ticker,event,open_ts,close_ts,yes_bid,yes_ask,no_bid,no_ask,last,vol,"
                                "strike,tin,tleft) values(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", rows)
                con.execute("insert or replace into c15_result values(?,?,?,?,?,?,?,?,?)", rr)
                done += 1
            if done % 50 == 0:
                con.commit()
            if state.get("req", 0) >= a.max_requests:
                break
        con.commit()
        print(f"BACKFILL series={t} windows={done} of {len(ms)} listed 429s={state.get('429', 0)}")
        if state.get("req", 0) >= a.max_requests:
            print("stopped at --max-requests; rerun resumes from the cache")
            break
    con.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
