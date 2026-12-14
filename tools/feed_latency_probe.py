#!/usr/bin/env python3
"""Measure how fast the live feeds really update (read-only, public endpoints, no key, no account, no money).

Polls one live game on ESPN's free scoreboard, ESPN's summary and Kalshi's public market list every `--step` seconds
for `--secs` seconds and prints, per source: how many requests, how many distinct updates, the median and 90th
percentile gap between updates, the HTTP Cache-Control / ETag / Age headers (does it support conditional requests?),
and the 429 / error count. Counts and seconds only: no tickers, no dollars.

  python3 tools/feed_latency_probe.py --league football/college-football --secs 240 --step 1.5
"""
import argparse
import json
import statistics
import time

import requests

ESPN = "https://site.api.espn.com/apis/site/v2/sports"
KALSHI = "https://api.elections.kalshi.com/trade-api/v2"


def pick_game(path):
    j = requests.get(f"{ESPN}/{path}/scoreboard", timeout=10).json()
    for ev in j.get("events", []):
        if ev["status"]["type"]["state"] == "in":
            names = [(c.get("team") or {}).get("shortDisplayName", "") for c in ev["competitions"][0]["competitors"]]
            return ev["id"], names
    return None, []


def sig_board(j, gid):
    for ev in j.get("events", []):
        if ev["id"] == gid:
            comp = ev["competitions"][0]
            st = ev["status"]
            sc = [c.get("score") for c in comp["competitors"]]
            lp = (comp.get("situation") or {}).get("lastPlay") or {}
            return json.dumps([st.get("displayClock"), st.get("period"), sc, lp.get("id")])
    return None


def sig_summary(j):
    hd = j.get("header", {}).get("competitions", [{}])[0]
    st = hd.get("status") or {}
    sc = [c.get("score") for c in hd.get("competitors", [])]
    plays = (j.get("drives", {}).get("current", {}) or {}).get("plays") or []
    return json.dumps([st.get("displayClock"), st.get("period"), sc, plays[-1].get("id") if plays else None])


def sig_kalshi(j):
    ms = j.get("markets", [])
    return json.dumps([[m.get("yes_bid_dollars", m.get("yes_bid")), m.get("yes_ask_dollars", m.get("yes_ask"))] for m in ms])


def sig_book(j):
    return json.dumps(j.get("orderbook_fp") or j.get("orderbook") or j, sort_keys=True)


def kalshi_tickers(series, words):
    """The game-winner market tickers whose title mentions one of the words (the live game's team names)."""
    j = requests.get(f"{KALSHI}/markets", params={"series_ticker": series, "status": "open", "limit": 1000}, timeout=10).json()
    return [m["ticker"] for m in j.get("markets", []) if any(w.lower() in m.get("title", "").lower() for w in words)]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--league", default="football/college-football")
    ap.add_argument("--series", default="KXNCAAFGAME")
    ap.add_argument("--secs", type=int, default=240)
    ap.add_argument("--step", type=float, default=1.5)
    a = ap.parse_args()
    gid, names = pick_game(a.league)
    if not gid:
        print("no game in play right now")
        return
    print("probing one live game; step", a.step, "s for", a.secs, "s")
    src = {"espn_scoreboard": [f"{ESPN}/{a.league}/scoreboard", {}, lambda j: sig_board(j, gid)],
           "espn_summary": [f"{ESPN}/{a.league}/summary", {"event": gid}, sig_summary],
           "kalshi_series_list": [f"{KALSHI}/markets", {"series_ticker": a.series, "status": "open", "limit": 1000}, sig_kalshi]}
    tks = kalshi_tickers(a.series, [n for n in names if n])
    if tks:                                         # the live order book of the game's first winner market (what a sale reads)
        src["kalshi_order_book"] = [f"{KALSHI}/markets/{tks[0]}/orderbook", {}, sig_book]
    st = {k: {"n": 0, "err": 0, "r429": 0, "last": None, "changes": [], "hdr": {}, "ms": []} for k in src}
    end = time.time() + a.secs
    while time.time() < end:
        for k, (url, params, sig) in src.items():
            s = st[k]
            t0 = time.time()
            try:
                r = requests.get(url, params=params, timeout=10)
                s["ms"].append((time.time() - t0) * 1000)
                s["n"] += 1
                if r.status_code == 429:
                    s["r429"] += 1
                    continue
                if not r.ok:
                    s["err"] += 1
                    continue
                s["hdr"] = {h: r.headers.get(h) for h in ("cache-control", "etag", "last-modified", "age")}
                g = sig(r.json())
                if g != s["last"]:
                    if s["last"] is not None:
                        s["changes"].append(t0)
                    s["last"] = g
            except Exception:
                s["err"] += 1
        time.sleep(a.step)
    for k, s in st.items():
        gaps = [b - a_ for a_, b in zip(s["changes"], s["changes"][1:])]
        print(f"\n{k}: {s['n']} requests, {len(s['changes'])} updates seen, {s['err']} errors, {s['r429']} 429s")
        if s["ms"]:
            print(f"  round trip median {statistics.median(s['ms']):.0f} ms")
        if gaps:
            gs = sorted(gaps)
            print(f"  gap between updates: median {statistics.median(gs):.1f} s, p90 {gs[int(len(gs) * .9) - 1 if len(gs) > 1 else 0]:.1f} s, min {gs[0]:.1f} s")
        print("  headers:", s["hdr"])


if __name__ == "__main__":
    main()
