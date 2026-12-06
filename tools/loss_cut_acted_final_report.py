#!/usr/bin/env python3
"""Read-only report: loss-cut shadow rows where the cut decided to sell (acted=1) but no later sale was recorded.

    python3 tools/loss_cut_acted_final_report.py --db ~/combowatch/combo_history.db

Those rows have no sale price to score, so other reports skip them or score them wrong. Here they are matched to the combo's
final settled result when one is stored (`loss_cut_state.out`: 1 won, 0 lost, -1 void or never settled, empty = not yet known).
Opens the history file read-only (`mode=ro`), changes nothing, makes no network request, and feeds no gate, bar, sale, size or
veto. Prints counts only: no dollar figures, account amounts, tickers or keys. A missing table or column counts as zero.
A "later sale" is a sell_log row with result 'sold' for the same ticker at or after the shadow row's time.
"""
import argparse
import os
import pathlib
import sqlite3
import sys


def _cols(con, table):
    try:
        return {r[1] for r in con.execute("pragma table_info(%s)" % table)}
    except sqlite3.Error:
        return set()


def load(db_path):
    """Returns (counts dict, notes list). Never raises on a missing table or column."""
    uri = pathlib.Path(os.path.expanduser(db_path)).absolute().as_uri() + "?mode=ro"
    con = sqlite3.connect(uri, uri=True)
    notes = []
    c = {"acted_no_sale": 0, "won": 0, "lost": 0, "unknown": 0}
    try:
        lc = _cols(con, "loss_cut_state")
        if not {"ts", "ticker", "acted"} <= lc:
            return c, ["loss_cut_state table or columns missing: counted as zero"]
        has_out = "out" in lc
        if not has_out:
            notes.append("loss_cut_state.out missing: every row counts as unknown")
        rows = con.execute("select ts, ticker, acted, %s from loss_cut_state where acted=1"
                           % ("out" if has_out else "null")).fetchall()
        sc = _cols(con, "sell_log")
        sales = {}
        if {"ts", "ticker", "result"} <= sc:
            for ts, tk in con.execute("select ts, ticker from sell_log where result='sold'"):
                sales.setdefault(tk, []).append(ts)
        else:
            notes.append("sell_log table or columns missing: no sales known")
        for ts, tk, _a, out in rows:
            if any(s is not None and ts is not None and s >= ts for s in sales.get(tk, ())):
                continue                                    # a later sale exists: scored elsewhere
            c["acted_no_sale"] += 1
            c["won" if out == 1 else "lost" if out == 0 else "unknown"] += 1
        return c, notes
    except sqlite3.Error as e:
        return {"acted_no_sale": 0, "won": 0, "lost": 0, "unknown": 0}, ["could not read: %s" % e]
    finally:
        con.close()


def render(c, notes=()):
    lines = ["loss-cut rows that acted (decided to sell) with no later recorded sale",
             "  acted_no_sale total: %d" % c["acted_no_sale"],
             "    settled won: %d" % c["won"],
             "    settled lost: %d" % c["lost"],
             "    unsettled or unknown (incl. void): %d" % c["unknown"]]
    lines += ["  note: " + n for n in notes]
    lines.append("RESULT acted_no_sale=%d won=%d lost=%d unknown=%d" % (c["acted_no_sale"], c["won"], c["lost"], c["unknown"]))
    return "\n".join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--db", default="~/combowatch/combo_history.db")
    a = ap.parse_args(argv)
    try:
        c, notes = load(a.db)
    except sqlite3.Error as e:
        print("could not open the history file (read-only): %s" % e)
        return 1
    print(render(c, notes))
    return 0


if __name__ == "__main__":
    sys.exit(main())
