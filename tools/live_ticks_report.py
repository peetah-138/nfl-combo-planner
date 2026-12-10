#!/usr/bin/env python3
"""Read-only report on the live state recorder's file (live_ticks.db, H3): rows per league and game, gaps in each market's
quote record, and the drop rate. Meant for the live_q_stack model work (H4) to see what history exists before it learns.

    python3 tools/live_ticks_report.py [path/to/live_ticks.db] [--since-hours N] [--gap SECONDS]

Opens the file read-only; never writes, never calls Kalshi or ESPN. Prices are 0..1 probabilities; there are no dollar amounts.
Also shows how many quote rows and games are held / watched (biased: we were in them) versus unheld (a sample of in-play games we did not hold),
and how many rows carry top-of-book depth. A file made before the held flag and the depth columns reports all of its rows as "unknown".
"""
import argparse, os, sqlite3, sys, time
from pathlib import Path


def report(path, since=None, gap=20.0):
    """{'quotes': {league: {game: rows}}, 'states': {league: {game: rows}}, 'gaps': [(ticker, start_ts, seconds)], 'gap_count',
    'tickers', 'drop_rate', 'meta'}. A gap is two quote rows of one market more than `gap` seconds apart (the recorder writes a
    heartbeat every 10 s, so a longer silence is a real hole, not a quiet market)."""
    db = sqlite3.connect(Path(os.path.abspath(path)).as_uri() + "?mode=ro", uri=True, timeout=3)
    try:
        lo = float(since or 0)
        out = {"quotes": {}, "states": {}, "gaps": [], "meta": {}}
        for lg, gm, n in db.execute("select league, game, count(*) from lt_quote where ts >= ? group by league, game", (lo,)):
            out["quotes"].setdefault(lg, {})[gm] = n
        for lg, gm, n in db.execute("select league, game, count(*) from lt_game where ts >= ? group by league, game", (lo,)):
            out["states"].setdefault(lg, {})[gm] = n
        cols = {r[1] for r in db.execute("pragma table_info(lt_quote)").fetchall()}
        held = {"held": [0, set()], "unheld": [0, set()], "unknown": [0, set()]}      # kind -> [quote rows, games]
        if "held" in cols:
            for h, gm, n in db.execute("select held, game, count(*) from lt_quote where ts >= ? group by held, game", (lo,)):
                k = held["held" if h == 1 else "unheld" if h == 0 else "unknown"]
                k[0] += n
                k[1].add(gm)
        else:
            for gm, n in db.execute("select game, count(*) from lt_quote where ts >= ? group by game", (lo,)):
                held["unknown"][0] += n
                held["unknown"][1].add(gm)
        out["held"] = {k: {"rows": v[0], "games": len(v[1])} for k, v in held.items()}
        out["depth_rows"] = (db.execute("select count(*) from lt_quote where ts >= ? and (bid_sz is not null or ask_sz is not null)", (lo,)).fetchone()[0]
                             if "bid_sz" in cols and "ask_sz" in cols else 0)
        last = {}
        for t, ts in db.execute("select ticker, ts from lt_quote where ts >= ? order by ticker, ts", (lo,)):
            p = last.get(t)
            if p is not None and ts - p > gap:
                out["gaps"].append((t, p, round(ts - p, 1)))
            last[t] = ts
        out["tickers"] = len(last)
        out["gap_count"] = len(out["gaps"])
        try:
            out["meta"] = dict(db.execute("select k, v from lt_meta").fetchall())
        except sqlite3.Error:
            out["meta"] = {}
        out["errors_by"] = {k[4:]: int(v) for k, v in out["meta"].items() if k.startswith("err_")}      # where the recorder's errors happened
        rows, drops = out["meta"].get("rows", 0.0), out["meta"].get("drops", 0.0)
        out["drop_rate"] = round(drops / (rows + drops), 4) if rows + drops else 0.0
        return out
    finally:
        db.close()


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("path", nargs="?", default=os.path.expanduser("~/combowatch/live_ticks.db"))
    ap.add_argument("--since-hours", type=float, default=None)
    ap.add_argument("--gap", type=float, default=20.0)
    a = ap.parse_args(argv)
    if not os.path.exists(a.path):
        print("no recorder file at", a.path)
        return 1
    r = report(a.path, time.time() - a.since_hours * 3600 if a.since_hours else None, a.gap)
    for title, key in (("Quote rows", "quotes"), ("Game-state rows", "states")):
        print(title)
        for lg in sorted(r[key]):
            print(f"  {lg}: {sum(r[key][lg].values())} rows over {len(r[key][lg])} games")
            for gm, n in sorted(r[key][lg].items(), key=lambda kv: -kv[1])[:10]:
                print(f"     {gm}: {n}")
    print("Held / watched (biased) vs unheld (unbiased sample): " + "; ".join(f"{k} {v['rows']} rows over {v['games']} games" for k, v in r["held"].items()))
    print(f"Rows with top-of-book depth (bid_sz / ask_sz): {r['depth_rows']}")
    print(f"Markets recorded: {r['tickers']}; gaps over {a.gap:.0f} s: {r['gap_count']}")
    for t, ts, s in sorted(r["gaps"], key=lambda g: -g[2])[:10]:
        print(f"     {t}: {s:.0f} s after {time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(ts))}")
    print(f"Drop rate: {r['drop_rate'] * 100:.2f}% (rows dropped / rows offered); errors counted: {int(r['meta'].get('errors', 0))}; Kalshi slow-down replies: {int(r['meta'].get('slow', 0))}")
    if r["errors_by"]:
        print("Errors by place: " + ", ".join(f"{k} {n}" for k, n in sorted(r["errors_by"].items(), key=lambda kv: -kv[1])))
    return 0


if __name__ == "__main__":
    sys.exit(main())
