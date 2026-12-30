#!/usr/bin/env python3
"""How often the panel's $2 minimum bets more than its own sizing rule, and what those bets returned (issue #329). Read only:
opens a database file read-only, or asks the production Mac's read-only log window through tools/read_prod_logs.py.

    python3 tools/min_stake_report.py --db FILE
    python3 tools/min_stake_report.py --prod

The panel sizes a bet at a quarter of Kelly on an edge cut by 30%, but never under $2. This recomputes that figure from what
each bought panel bet stored, and groups the bets by how far the $2 rounded them up. Returns are per dollar staked, no dollar
amounts. It changes nothing the app buys.
"""
import argparse, json, os, sqlite3, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import clv_scorecard as CS  # noqa: E402  (the same read-only access)

FEE_RATE = 0.07
MIN_STAKE = 2.0
MIN_N = 30
GROUPS = ("rule said $2 or more", "rounded up, less than double", "rounded up, double or more", "no edge by the rule (bought anyway)")
SQL = ("select panel.mode mode, panel.day day, json_extract(panel.body,'$.base') base, json_extract(i.value,'$.id') id, "
       "json_extract(i.value,'$.kind') kind, json_extract(i.value,'$.stake') stake, json_extract(i.value,'$.chance') chance, "
       "json_extract(i.value,'$.price') price, json_extract(i.value,'$.exit') exit_price, json_extract(i.value,'$.pct') pct, "
       "json_extract(i.value,'$.fair_mult') fair_mult from panel, json_each(panel.body,'$.items') i "
       "where (panel.mode in ('real','paper','lab') or panel.mode like 'real#%') "
       "and json_extract(i.value,'$.state') in ('bought','paper') order by panel.day desc")


def fee(p):
    return FEE_RATE * p * (1 - p)


def rule_stake(r):
    """The engine's quarter-Kelly figure before its $2 floor and its cap; 0 = no edge; None = can't tell."""
    try:
        q, base = float(r["chance"]), float(r["base"])
        if r["kind"] == "early":
            p, x = float(r["price"]), float(r["exit_price"])
            b = (x - p - fee(p) - fee(x)) / (p + fee(p))
        elif r["kind"] == "combo":
            b = float(r["pct"]) * float(r["fair_mult"]) - 1
        else:
            p = float(r["price"])
            b = (1 - p - fee(p)) / (p + fee(p))
    except (KeyError, TypeError, ValueError, ZeroDivisionError):
        return None
    if base <= 0:
        return None
    if b <= 0 or not 0 < q < 1 or q * b - (1 - q) <= 0:
        return 0.0
    return 0.25 * 0.7 * (q * b - (1 - q)) / b * base


def group(s):
    if s <= 0:
        return GROUPS[3]
    if s >= MIN_STAKE:
        return GROUPS[0]
    return GROUPS[1] if s > MIN_STAKE / 2 else GROUPS[2]


def build(items, timing):
    done = {t["key"]: t for t in timing if t.get("result") in ("won", "lost", "sold")}
    out, skipped = {}, 0
    for r in items:
        s = rule_stake(r)
        if s is None:
            skipped += 1
            continue
        mode = str(r["mode"]).split("#")[0]
        g = out.setdefault(mode, {k: {"bets": 0, "settled": 0, "staked": 0.0, "pl": 0.0} for k in GROUPS})[group(s)]
        g["bets"] += 1
        t = done.get(f"{r['mode']}|{r['day']}|{r['id']}")
        pl = None if not t else (t.get("pl_real") if t.get("pl_real") is not None else t.get("pl"))
        if pl is not None and t.get("stake"):
            g["settled"] += 1
            g["staked"] += float(t["stake"])
            g["pl"] += float(pl)
    for groups in out.values():
        for g in groups.values():
            staked, pl = g.pop("staked"), g.pop("pl")
            g["return_pct"] = round(100 * pl / staked, 1) if staked else None
    return {"modes": out, "skipped": skipped, "min_n": MIN_N}


def render(rep):
    lines = ["The $2 minimum against the sizing rule (returns are per dollar staked, after fees)"]
    for mode, groups in sorted(rep["modes"].items()):
        total = sum(g["bets"] for g in groups.values())
        lines += ["", f"[{mode}] {total} bought panel bets"]
        for name in GROUPS:
            g = groups[name]
            ret = "no settled bets" if g["return_pct"] is None else f"return {g['return_pct']:+.1f}%"
            few = "  (too few to judge)" if 0 < g["settled"] < rep["min_n"] else ""
            lines.append(f"  {name:<38}{g['bets']:>5} bets {g['settled']:>5} settled  {ret}{few}")
    if not rep["modes"]:
        lines.append("No bought panel bets found.")
    lines += ["", f"{rep['skipped']} bets left out (not enough stored to recompute)."]
    return "\n".join(lines)


def read(a):
    if a.db:
        import pathlib
        con = sqlite3.connect(pathlib.Path(os.path.expanduser(a.db)).absolute().as_uri() + "?mode=ro", uri=True)
        try:
            return CS._query(con, SQL), CS._query(con, CS.timing_sql())
        finally:
            con.close()
    out = []
    for sql in (SQL, CS.timing_sql()):
        p = subprocess.run([sys.executable, os.path.join(HERE, "read_prod_logs.py"), "--source", "db", "--sql", sql, "--json",
                            "--limit", str(a.limit)], capture_output=True, text=True, timeout=120)
        sys.stderr.write(p.stderr or "")
        if p.returncode:
            raise subprocess.SubprocessError(f"the production read failed (exit {p.returncode})")
        out.append(CS.TR.parse_prod_lines(p.stdout))
    return out[0], out[1]


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--db", help="path to combo_history.db (opened read-only)")
    ap.add_argument("--prod", action="store_true", help="read through tools/read_prod_logs.py")
    ap.add_argument("--limit", type=int, default=CS.DEFAULT_LIMIT)
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    if not a.db and not a.prod:
        ap.error("give --db FILE or --prod")
    try:
        rep = build(*read(a))
    except (sqlite3.Error, OSError, ValueError, subprocess.SubprocessError) as err:
        print(f"skipped: could not read the data ({type(err).__name__}: {err})")
        return 1
    print(json.dumps(rep, indent=1) if a.json else render(rep))
    return 0


if __name__ == "__main__":
    sys.exit(main())
