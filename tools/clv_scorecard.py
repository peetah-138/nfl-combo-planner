#!/usr/bin/env python3
"""Closing-line-value scorecard. READ-ONLY (same access as tools/timing_report.py): opens the history file with mode=ro, or
asks the production Mac's read-only log window through tools/read_prod_logs.py. Never writes, never starts the watcher, never
places an order, no other network call, nothing the app calls.

    python3 tools/clv_scorecard.py --db ~/combowatch/combo_history.db
    python3 tools/clv_scorecard.py --prod [--limit N]
    python3 tools/clv_scorecard.py --db FILE --json
    python3 tools/clv_scorecard.py --prod --since 2026-12-19        # only bets from that day on (after a rule change)
    python3 tools/clv_scorecard.py --prod --until 2026-12-18        # and the bets before it

The question: do we buy at a better price than the market ends up at? CLV here is the market's closing price minus the price we
paid, in cents per contract (positive = the market moved our way after we bought). It is the quickest honest read on "smarter =
bets more likely to make money", because it needs no result: it is known at kickoff, so it fills in far faster than profit.

Cut by league, bet type (single / 2-3 legs / 4+ legs), how long before the start we bought (live / under 1h / 1-6h / 6-24h /
24h+), cheap longshots (paid under 30 cents a contract) and live-entry against pregame. Live buys have no closing price (the
close came before them), so they show a count and realised cents per contract only. Output is counts, rates and cents per
contract: never dollar balances, account amounts or identity. A group under MIN_N bets is flagged TOO FEW and never ranked.

It reads `timing_log` (price paid `p_buy`, closing price `close`, stake, result, net) and the saved panel bets (leg count).
Overlap with tools/timing_report.py: that one cuts net dollars and ROI by hours-before and league, with CLV against the
build price; this one is cents-per-contract CLV against the price actually paid, adds bet type, longshots and live-vs-pregame,
crosses league with bet type and timing, and ends with a plain-English summary. It reuses that tool's league names and the same bucket cut-offs.
"""
import argparse
import datetime
import importlib.util
import json
import math
import os
import pathlib
import sqlite3
import subprocess
import sys
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
MIN_N = 30                      # under this many bets (with a close for CLV; settled for net): "too few to tell", never ranked
COVER_WARN = 0.80               # pregame bets with a close under this share: CLV may be biased (which bets get a close?)
LONGSHOT = 0.30                 # paid under 30 cents a contract
MATERIAL = 1.0                  # cents: a clear gap smaller than this is called tiny
DEFAULT_LIMIT = 1000
AGES = (("live", "During the game"), ("lt1h", "Under 1 hour before"), ("1-6h", "1-6 hours before"),
        ("6-24h", "6-24 hours before"), ("24h+", "A day or more before"), (None, "Unknown timing"))
AGE_NAME = dict(AGES)
TYPES = (("single", "Single"), ("2-3", "2-3 legs"), ("4+", "4+ legs"), ("combo?", "Combo, legs unknown"), ("?", "Unknown type"))
TYPE_NAME = dict(TYPES)

TIMING_SQL = ("select key, mode, day, kind, league, live, bucket, p_buy, close, stake, result, pl, pl_real from timing_log order by day desc")
LEGS_SQL = ("select panel.mode mode, panel.day day, json_extract(i.value,'$.id') id, json_array_length(i.value,'$.legs') nlegs "
            "from panel, json_each(panel.body,'$.items') i where (panel.mode in ('real','paper','lab') or panel.mode like 'real#%') "
            "and json_extract(i.value,'$.state') in ('bought','paper') order by panel.day desc")


def _load_timing_report():
    spec = importlib.util.spec_from_file_location("timing_report", os.path.join(HERE, "timing_report.py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


TR = _load_timing_report()          # canon_league (one league key for every spelling)


def _num(x):
    return float(x) if isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x) else None


def type_of(kind, nlegs):
    n = nlegs if isinstance(nlegs, int) and not isinstance(nlegs, bool) and nlegs > 0 else None
    if n is not None:
        return "single" if n == 1 else "2-3" if n <= 3 else "4+"
    return "single" if kind == "single" else "combo?" if kind == "combo" else "?"


def normalise(r, legs):
    """One timing_log row (plus the leg-count map) to what the card needs. Unreadable numbers stay None, never 0."""
    pb, cl, stake = _num(r.get("p_buy")), _num(r.get("close")), _num(r.get("stake"))
    pb = pb if pb is not None and 0 < pb < 1 else None
    live = bool(r.get("live")) or r.get("bucket") == "live"
    key = r.get("key") or ""
    nlegs = legs.get(key)
    net = _num(r.get("pl_real"))
    if net is None:
        net = _num(r.get("pl"))
    won_lost = r.get("result") in ("won", "lost")
    contracts = stake / pb if (stake and pb) else None
    return {"mode": str(r.get("mode") or "").split("#")[0] or "?", "league": TR.canon_league(r.get("league")) or "unknown",
            "type": type_of(r.get("kind"), nlegs), "age": r.get("bucket") if r.get("bucket") in AGE_NAME else None, "live": live,
            "longshot": pb is not None and pb < LONGSHOT, "pb": pb,
            # live buys have no usable close (it came before the buy)
            "clv": None if live or pb is None or cl is None or not 0 <= cl <= 1 else (cl - pb) * 100,
            "net": net if won_lost and contracts else None, "contracts": contracts if won_lost else None}


def stats(rows):
    """{n, clv_n, clv_c, clv_up, se, settled, net_c} for rows: counts, mean cents per contract, share beating the close."""
    cl = [r["clv"] for r in rows if r["clv"] is not None]
    setl = [r for r in rows if r["net"] is not None]
    n = len(cl)
    mean = sum(cl) / n if n else None
    se = None
    if n >= 2:
        var = sum((x - mean) ** 2 for x in cl) / (n - 1)
        se = math.sqrt(var / n)
    cts = sum(r["contracts"] for r in setl)
    pre = sum(1 for r in rows if not r.get("live"))          # live buys never have a close, so coverage is judged on pregame bets
    cov = n / pre if pre else None
    return {"n": len(rows), "clv_n": n, "clv_c": round(mean, 2) if mean is not None else None,
            "clv_up": round(sum(1 for x in cl if x > 0) / n, 3) if n else None, "se": round(se, 2) if se is not None else None,
            "settled": len(setl), "net_c": round(sum(r["net"] for r in setl) / cts * 100, 2) if cts else None,
            "few": n < MIN_N, "few_clv": n < MIN_N, "few_net": len(setl) < MIN_N,
            "cover": round(cov, 3) if cov is not None else None, "uneven": cov is not None and n > 0 and cov < COVER_WARN,
            "band": round(1.96 * se, 2) if se is not None else None}


def verdict(s):
    """'losing' / 'fine' when the 95% band around the mean CLV clears zero, 'unclear' inside it, 'too few' under MIN_N."""
    if s["few"] or s["clv_c"] is None:
        return "too few"
    lo = s["se"] or 0
    if s["clv_c"] + 1.96 * lo < 0:
        return "losing"
    if s["clv_c"] - 1.96 * lo > 0:
        return "fine"
    return "unclear"


def cuts(rows):
    """Every cut for one mode: {dimension: {group: stats}}."""
    dims = {"league": lambda r: r["league"], "bet type": lambda r: r["type"], "entry age": lambda r: r["age"],
            "price": lambda r: "cheap longshot (<30c)" if r["longshot"] else "30c and up" if r["pb"] is not None else "price unknown",
            "entry": lambda r: "live entry" if r["live"] else "pregame"}
    out = {}
    for d, f in dims.items():
        g = defaultdict(list)
        for r in rows:
            g[f(r)].append(r)
        out[d] = {k: stats(v) for k, v in g.items()}
    return out


def crosses(rows):
    """League x bet type, and the same split by how long before the start, pregame bets only (live buys have no close). Only
    groups with MIN_N closes are listed, worst CLV first; the rest are counted, so a thin group is never ranked."""
    out = {}
    for name, f in (("league x bet type", lambda r: (r["league"], r["type"])),
                    ("league x bet type x timing", lambda r: (r["league"], r["type"], r["age"]))):
        g = defaultdict(list)
        for r in rows:
            if not r["live"]:
                g[f(r)].append(r)
        st = [(k, stats(v)) for k, v in g.items()]
        listed = sorted((x for x in st if not x[1]["few"]), key=lambda x: x[1]["clv_c"])
        out[name] = {"groups": [dict(s, league=k[0], type=k[1], age=k[2] if len(k) > 2 else "all", verdict=verdict(s)) for k, s in listed],
                     "too_few": len(st) - len(listed)}
    return out


def build(timing_rows, legs_rows):
    legs = {f"{r.get('mode')}|{r.get('day')}|{r.get('id')}": r.get("nlegs") for r in legs_rows}
    rows = [normalise(r, legs) for r in timing_rows]
    out = {"min_n": MIN_N, "n": len(rows), "modes": {}}
    for mode in sorted({r["mode"] for r in rows}):
        rs = [r for r in rows if r["mode"] == mode]
        out["modes"][mode] = {"all": stats(rs), "cuts": cuts(rs)}
        out["modes"][mode]["summary"] = summary(out["modes"][mode]["cuts"])
        out["modes"][mode]["crosses"] = crosses(rs)
    return out


def _name(dim, k):
    return AGE_NAME.get(k, str(k)) if dim == "entry age" else TYPE_NAME.get(k, str(k)) if dim == "bet type" else str(k)


def _band(s):
    h = s["band"] or 0
    return f"{s['clv_c'] - h:+.1f} to {s['clv_c'] + h:+.1f}"


def _phrase(s, v):
    """Plain wording: only a 95% band clear of zero is 'clearly'; a tiny clear gap is said to be tiny."""
    if v == "losing":
        return "clearly behind the close" if abs(s["clv_c"]) >= MATERIAL else "behind the close, but only by a tiny amount"
    if v == "fine":
        return "clearly ahead of the close" if abs(s["clv_c"]) >= MATERIAL else "ahead of the close, but only by a tiny amount"
    return ("slightly behind the close, can't tell from noise" if s["clv_c"] < 0
            else "slightly ahead of the close, can't tell from noise" if s["clv_c"] > 0 else "level with the close")


def summary(cut):
    """Plain-English top 5: the groups (CLV on >= MIN_N bets) whose average CLV is clearly (95% band) away from zero."""
    items = []
    few = 0
    for dim, grp in cut.items():
        for k, s in grp.items():
            v = verdict(s)
            if v == "too few":
                few += 1
            else:
                items.append((dim, k, s, v))
    clear = sorted((i for i in items if i[3] != "unclear"), key=lambda i: -abs(i[2]["clv_c"]))[:5]
    lines = []
    for dim, k, s, v in clear:
        warn = " Close data is patchy for this group, so treat it with care." if s["uneven"] else ""
        lines.append(f"{_name(dim, k)} ({dim}) is {_phrase(s, v)}: {s['clv_c']:+.1f} cents a contract on average over {s['clv_n']} bets "
                     f"with a close (95% band {_band(s)}), {s['clv_up']*100:.0f}% beat the close.{warn}")
    return {"top": lines, "unclear": sum(1 for i in items if i[3] == "unclear"), "too_few": few}


def _fmt(x, f):
    return "   n/a" if x is None else f.format(x)


def _note(s):
    out = []
    if s["few_clv"] and s["clv_n"]:
        out.append(f"CLV: too few closes ({s['clv_n']} of {MIN_N})")
    elif s["few_clv"]:
        out.append("CLV: no closes")
    if s["few_net"]:
        out.append(f"net: too few settled ({s['settled']} of {MIN_N})")
    if s["uneven"]:
        out.append("close coverage uneven, CLV may be biased")
    if not s["few_clv"] and s["clv_c"] is not None:
        out.append(_phrase(s, verdict(s)) + (f" (95% band {_band(s)})" if s["band"] is not None else ""))
    return "; ".join(out)


def render(rep):
    lines = [f"CLV scorecard: {rep['n']} bought bets. CLV = closing price minus price paid, cents per contract (positive = the market "
             f"moved our way).",
             "  CLV columns count only bets WITH a closing price. Net c/ct counts only SETTLED (won/lost) bets. These are different "
             "subsets of the bets, so compare them with care.",
             f"  CLV and net are each flagged too few under {rep['min_n']} bets in their own subset and never ranked. 'Close %' is the share "
             f"of pregame bets with a close (live buys never have one); under {COVER_WARN*100:.0f}% the CLV may be biased."]
    if not rep["modes"]:
        lines.append("No bought bets found.")
    for mode, sec in rep["modes"].items():
        a = sec["all"]
        lines += ["", f"=== [{mode}] {a['n']} bets, {a['clv_n']} with a closing price, {a['settled']} settled; average CLV "
                      f"{_fmt(a['clv_c'], '{:+.1f}')} cents/contract (on bets with a close) ==="]
        for dim, grp in sec["cuts"].items():
            order = ([k for k, _ in AGES] if dim == "entry age" else [k for k, _ in TYPES] if dim == "bet type"
                     else sorted(grp, key=lambda k: -grp[k]["n"]))
            lines += ["", f"[{mode}] by {dim}", f"  {'group':<26}{'bets':>5}{'w/close':>8}{'close %':>8}{'CLV c (w/close)':>16}{'beat close':>11}"
                                               f"{'settled':>8}{'net c/ct (settled)':>19}  note"]
            for k in order:
                if k not in grp:
                    continue
                s = grp[k]
                up = "   n/a" if s["clv_up"] is None else f"{s['clv_up']*100:.0f}%"
                cv = "   n/a" if s["cover"] is None else f"{s['cover']*100:.0f}%"
                lines.append(f"  {_name(dim, k):<26}{s['n']:>5}{s['clv_n']:>8}{cv:>8}{_fmt(s['clv_c'], '{:+.1f}'):>16}{up:>11}{s['settled']:>8}"
                             f"{_fmt(s['net_c'], '{:+.1f}'):>19}  {_note(s)}")
        for name, x in sec.get("crosses", {}).items():
            lines += ["", f"[{mode}] by {name} (pregame, worst first; {x['too_few']} groups under {rep['min_n']} closes not listed)"]
            for g in x["groups"]:
                when = "" if g["age"] == "all" else ", " + AGE_NAME.get(g["age"], "Unknown timing")
                label = f"{g['league']}, {TYPE_NAME.get(g['type'], g['type'])}{when}"
                lines.append(f"  {label:<52}{g['clv_n']:>5} closes {g['clv_c']:>+6.1f} c  95% {_band(g)}  {g['verdict']}")
            if not x["groups"]:
                lines.append("  No group has enough closes yet.")
        lines.append("  With this many groups, one can look clearly off by luck alone: check a group again on later bets before acting on it.")
        sm = sec["summary"]
        lines += ["", f"[{mode}] What is behind the close and what is not (top 5, plain English)"]
        lines += [f"  {i}. {t}" for i, t in enumerate(sm["top"], 1)] or ["  Nothing is clearly ahead of or behind the close yet."]
        lines.append(f"  Not ranked: {sm['unclear']} groups are inside the noise (can't tell), {sm['too_few']} have too few bets with a close "
                     f"to tell (under {rep['min_n']}).")
    lines += ["", "Footer: CLV is averaged over bets with a closing price; net c/ct (net cents per contract bought) is over settled bets. "
                  "They are different subsets, so a group can have a solid net and a thin CLV or the reverse."]
    return "\n".join(lines)


def legs_sql(since=None, until=None):
    """LEGS_SQL cut to the same days, so its row limit covers the same bets."""
    w = _days("panel.day", since, until)
    return LEGS_SQL.replace(" order by", "".join(" and " + c for c in w) + " order by")


def _days(col, since, until):
    return [f"{col} {op} '{datetime.date.fromisoformat(d).isoformat()}'" for op, d in ((">=", since), ("<=", until)) if d]


def timing_sql(since=None, until=None):
    """TIMING_SQL cut to the bet days asked for (both inclusive). Filtered in the query, so the row limit counts only those
    days. The dates are re-written from parsed values, never pasted through."""
    w = _days("day", since, until)
    return TIMING_SQL.replace(" order by", " where " + " and ".join(w) + " order by") if w else TIMING_SQL


def _day(text):
    try:
        return datetime.date.fromisoformat(text).isoformat()
    except ValueError:
        raise argparse.ArgumentTypeError(f"not a date like 2026-12-19: {text!r}")


def _query(con, sql):
    cur = con.execute(sql)
    cols = [c[0] for c in cur.description]
    return [dict(zip(cols, r)) for r in cur.fetchall()]


def from_db(path, since=None, until=None):
    con = sqlite3.connect(pathlib.Path(os.path.expanduser(path)).absolute().as_uri() + "?mode=ro", uri=True)
    try:
        timing = _query(con, timing_sql(since, until))
        try:
            legs = _query(con, legs_sql(since, until))
        except sqlite3.Error:
            legs = []
        return timing, legs
    finally:
        con.close()


def from_prod(limit=DEFAULT_LIMIT, since=None, until=None):
    out = []
    for sql in (timing_sql(since, until), legs_sql(since, until)):
        p = subprocess.run([sys.executable, os.path.join(HERE, "read_prod_logs.py"), "--source", "db", "--sql", sql, "--json",
                            "--limit", str(limit)], capture_output=True, text=True, timeout=120)
        sys.stderr.write(p.stderr or "")                    # includes the "answer was cut short" warning
        if p.returncode:
            raise subprocess.SubprocessError(f"the production read failed (exit {p.returncode})")
        out.append(TR.parse_prod_lines(p.stdout))
    return out[0], out[1]


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--db", help="path to combo_history.db (opened read-only)")
    ap.add_argument("--prod", action="store_true", help="read through tools/read_prod_logs.py")
    ap.add_argument("--limit", type=int, default=DEFAULT_LIMIT)
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--since", type=_day, help="only bets from this day on (YYYY-MM-DD, inclusive)")
    ap.add_argument("--until", type=_day, help="only bets up to this day (YYYY-MM-DD, inclusive)")
    a = ap.parse_args(argv)
    if not a.db and not a.prod:
        ap.error("give --db FILE or --prod")
    try:
        timing, legs = from_db(a.db, a.since, a.until) if a.db else from_prod(a.limit, a.since, a.until)
    except (sqlite3.Error, OSError, ValueError, subprocess.SubprocessError) as err:
        print(f"skipped: could not read the data ({type(err).__name__}: {err})")
        return 1
    rep = build(timing, legs)
    if (a.since or a.until) and not a.json:
        print(f"Only bets from {a.since or 'the start'} to {a.until or 'now'}.")
    print(json.dumps(rep, indent=1) if a.json else render(rep))
    return 0


if __name__ == "__main__":
    sys.exit(main())
