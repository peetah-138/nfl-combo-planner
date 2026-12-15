#!/usr/bin/env python3
"""Copy the 15-minute commodity quote rows from the production Mac into a LOCAL sqlite file (MEASURE ONLY, read-only on the Mac).

    python3 tools/scalp15_pull.py --out scalp.db [--series KXGOLD15M] [--since 7d]
    python3 tools/scalp15_roundtrip.py --db scalp.db          # or tools/scalp15_report.py --db scalp.db

Uses the same read-only access as tools/read_prod_logs.py (`--source db`: one SELECT per page, at most 1000 rows each; address and code from
CW_LOGS_URL / CW_LOGS_TOKEN or the keychain). It asks ONLY for the public top-of-book table `c15_tob` and the public settlement table
`c15_result`; nothing about the account is asked for or stored. Resumable: run it again and it continues after the newest row it has.
With no access set up, or the Mac asleep, it says so in one line and exits 2 (nothing is written half-way: each page is committed whole).
"""
import argparse
import os
import re
import sqlite3
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import read_prod_logs as RP  # noqa: E402
import scalp15_backfill as BF  # noqa: E402  (the table layout only; this file never calls the network helper there)

PAGE = 1000
TOB_COLS = ("id", "ts", "series", "ticker", "open_ts", "close_ts", "yes_bid", "yes_ask", "yes_bid_sz", "yes_ask_sz", "last", "vol", "strike",
            "tin", "tleft", "bid_hi", "ask_lo", "src")
RES_COLS = ("ticker", "series", "event", "open_ts", "close_ts", "strike", "final_value", "result", "ts")


def valid_series(s):
    return bool(re.fullmatch(r"[A-Z0-9]{2,24}", s or ""))


def resume_point(con, series):
    """The newest quote row id already stored for the series (0 = none): the next page starts after it."""
    return con.execute("select coalesce(max(id), 0) from c15_tob where series = ?", (series,)).fetchone()[0]


def _pages(fetch, sql_for, key_col, start, max_pages):
    """Yield (columns, rows) pages; `sql_for(last_key)` builds the next SELECT; stops on a short or empty page."""
    last = start
    for _ in range(max_pages):
        ans = fetch(sql_for(last))
        cols, rows = ans.get("columns") or [], ans.get("rows") or []
        if not rows:
            return
        yield cols, rows
        last = rows[-1][cols.index(key_col)]
        if len(rows) < PAGE and not ans.get("truncated"):
            return


def pull(out_path, series, since_ts, fetch, max_pages=5000):
    """Copy c15_tob rows (id order) and c15_result rows for `series` newer than since_ts. `fetch(sql) -> {columns, rows, truncated}`. Returns
    (tob_rows_added, result_rows_written). Pure apart from the output file; the fetcher is injected so tests need no network."""
    if not valid_series(series):
        raise ValueError("series must look like KXGOLD15M")
    con = sqlite3.connect(out_path)
    try:
        for s in BF.DDL:
            con.execute(s)
        top = resume_point(con, series)
        cols_sql = ", ".join(TOB_COLS)
        added = 0
        for cols, rows in _pages(fetch, lambda last: (f"select {cols_sql} from c15_tob where series = '{series}' and ts >= {float(since_ts):.0f} "
                                                      f"and id > {int(last)} order by id limit {PAGE}"), "id", top, max_pages):
            idx = {c: i for i, c in enumerate(cols)}
            con.executemany("insert or ignore into c15_tob(%s) values(%s)" % (cols_sql, ",".join("?" * len(TOB_COLS))),
                            [tuple(r[idx[c]] if c in idx else None for c in TOB_COLS) for r in rows])
            added += len(rows)
            con.commit()
        wrote = 0
        rcols = ", ".join(RES_COLS)
        for cols, rows in _pages(fetch, lambda last: (f"select rowid as rid, {rcols} from c15_result where series = '{series}' and "
                                                      f"close_ts >= {float(since_ts):.0f} and rowid > {int(last)} order by rowid limit {PAGE}"),
                                 "rid", 0, max_pages):
            idx = {c: i for i, c in enumerate(cols)}
            con.executemany("insert or replace into c15_result(%s) values(%s)" % (rcols, ",".join("?" * len(RES_COLS))),
                            [tuple(r[idx[c]] if c in idx else None for c in RES_COLS) for r in rows])
            wrote += len(rows)
            con.commit()
        return added, wrote
    finally:
        con.close()


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", required=True, help="local sqlite file to create or extend")
    ap.add_argument("--series", default="KXGOLD15M")
    ap.add_argument("--since", default="7d", help="30m, 2h, 7d, a unix time or an ISO date")
    a = ap.parse_args(argv)
    if not valid_series(a.series):
        print("RESULT scalp15_pull error series must look like KXGOLD15M")
        return 2
    try:
        url, tok = RP.settings()
        since = RP.parse_since(a.since)
    except SystemExit as err:
        print("RESULT scalp15_pull error " + str(err.code).splitlines()[0])
        return 2

    def fetch(sql):
        for attempt in range(3):
            try:
                return RP.fetch_db(url, tok, sql=sql, limit=PAGE)
            except RP.Failed as err:
                if not err.again or attempt == 2:
                    raise
                time.sleep(5)

    try:
        added, wrote = pull(a.out, a.series, since if since is not None else 0, fetch)
    except RP.Failed as err:
        print("RESULT scalp15_pull error " + str(err).splitlines()[0])
        return 2
    except sqlite3.Error as err:
        print(f"RESULT scalp15_pull error cannot write {a.out} ({type(err).__name__})")
        return 2
    print(f"RESULT scalp15_pull series={a.series} quote_rows_added={added} result_rows={wrote} out={a.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
