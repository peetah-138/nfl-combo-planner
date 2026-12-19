#!/usr/bin/env python3
"""Read-only summary of the PER-BET AUDIT TRAIL: one row per bought bet (why it was bought, the prices and checks at the time, how it ended).
MEASURE ONLY: nothing here, and nothing in the recorder behind it, decides a buy, a sale or a size.

    python3 tools/audit_trail_report.py --db ~/combowatch/combo_history.db

Opens the history file read-only (`mode=ro`), changes nothing, makes no network request. Output is counts, percent and cents per contract
only: no dollar figures and no account amounts anywhere.

Per bet kind (combo, single, fullslate, doubledown, live_entry), per exploration-vs-normal, and per kind by exploration: bets, how many are
finished (held to settle or sold; open bets are counted but left out of the rest), the win rate of the finished ones and the average net cents
per contract (before fees: the exit price or the settle value minus the price paid). Then the model against the books and Kalshi on the
rows that have them, and the stops: how many, what the sale paid and what holding would have paid (the stop regret).

Ends with a paste-able RESULT line: audit_trail.
"""
import argparse
import os
import pathlib
import sqlite3
import sys

KINDS = ("combo", "single", "fullslate", "doubledown", "live_entry")


def connect(db_path):
    uri = pathlib.Path(os.path.expanduser(db_path)).absolute().as_uri() + "?mode=ro"
    con = sqlite3.connect(uri, uri=True)
    con.row_factory = sqlite3.Row
    return con


def load(con):
    try:
        return [dict(r) for r in con.execute("select * from audit_trail order by ts")]
    except sqlite3.Error:
        return []


def _mean(v):
    v = [x for x in v if x is not None]
    return sum(v) / len(v) if v else None


def _win(r):
    """1 when the bet made money (finished only), 0 when it did not, None while it is open or unreadable."""
    n = r.get("net_c")
    if r.get("exit") in (None, "open") or n is None:
        return None
    return 1 if n > 0 else 0


def summarize(rows):
    """One line of numbers for a group of rows: bets, finished, win rate (share of finished bets that made money), mean net cents per contract."""
    fin = [r for r in rows if _win(r) is not None]
    wins = [_win(r) for r in fin]
    return {"bets": len(rows), "done": len(fin), "win": _mean(wins), "net_c": _mean([r["net_c"] for r in fin])}


def groups(rows):
    """{label: rows} for the kinds, for normal vs exploration, and for each kind split by exploration."""
    out = {}
    for k in KINDS:
        sub = [r for r in rows if r.get("kind") == k]
        if sub:
            out["kind " + k] = sub
    for name, flag in (("normal", 0), ("exploration", 1)):
        sub = [r for r in rows if (1 if r.get("explore") else 0) == flag]
        if sub:
            out["share " + name] = sub
    for k in KINDS:
        for name, flag in (("normal", 0), ("exploration", 1)):
            sub = [r for r in rows if r.get("kind") == k and (1 if r.get("explore") else 0) == flag]
            if sub:
                out["%s / %s" % (k, name)] = sub
    return out


def _pct(x):
    return "-" if x is None else "%.1f%%" % (x * 100)


def _c(x):
    return "-" if x is None else "%+.1f" % x


def model_block(rows):
    """On rows with all three chances: the mean model chance, books' chance and Kalshi price, so a gap is visible."""
    both = [r for r in rows if r.get("p_model") is not None and r.get("p_consensus") is not None and r.get("p_kalshi") is not None]
    if not both:
        return ["model vs books vs Kalshi: no rows carry all three yet"]
    return ["model vs books vs Kalshi (%d bets): model %s, books %s, Kalshi price %s" % (
        len(both), _pct(_mean([r["p_model"] for r in both])), _pct(_mean([r["p_consensus"] for r in both])), _pct(_mean([r["p_kalshi"] for r in both])))]


def stops_block(rows):
    stops = [r for r in rows if r.get("exit") == "stop"]
    if not stops:
        return ["stops: none"]
    reg = [r for r in stops if r.get("regret_c") is not None]
    return ["stops: %d (%d with the hold result known). Sale paid %s cents per contract; holding would have paid %s; regret %s (positive = the stop cost us)" % (
        len(stops), len(reg), _c(_mean([r["exit_c"] for r in reg])), _c(_mean([r["held_c"] for r in reg])), _c(_mean([r["regret_c"] for r in reg])))]


def render(rows):
    lines = ["PER-BET AUDIT TRAIL (record only). %d bets, %d still open." % (len(rows), sum(1 for r in rows if r.get("exit") in (None, "open"))), ""]
    lines.append("%-26s %6s %6s %8s %12s" % ("group", "bets", "done", "win", "net c/contract"))
    for label, sub in groups(rows).items():
        s = summarize(sub)
        lines.append("%-26s %6d %6d %8s %12s" % (label, s["bets"], s["done"], _pct(s["win"]), _c(s["net_c"])))
    lines += ["", model_block(rows)[0], stops_block(rows)[0], "",
              "Net is before fees. Exit prices and held values are cents per contract; the checks were re-judged when each bet was first seen."]
    allsum = summarize(rows)
    lines.append("RESULT audit_trail bets=%d done=%d win=%s net_c=%s" % (allsum["bets"], allsum["done"], _pct(allsum["win"]), _c(allsum["net_c"])))
    return "\n".join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--db", default="~/combowatch/combo_history.db")
    a = ap.parse_args(argv)
    try:
        con = connect(a.db)
    except sqlite3.Error as err:
        print("cannot open the history file read-only: %s" % err)
        print("RESULT audit_trail bets=0")
        return 1
    print(render(load(con)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
