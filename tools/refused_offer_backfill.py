#!/usr/bin/env python3
"""RECORD-ONLY backfill of PAST refused cash-out offers, rebuilt from history that already exists. REPORT-ONLY evidence: nothing here is
read by the engine, `rtl_refresh` or any sell/buy decision, and nothing here moves money.

    python3 tools/refused_offer_backfill.py --db ~/combowatch/combo_history.db --log ~/combowatch/combo_autosell_log.jsonl          # dry run
    python3 tools/refused_offer_backfill.py --db ... --log ... --apply                                                              # write

Why it is possible: before the `refused_offer` recorder (#172) existed, every automatic round that stopped with "offer too low" still left
one `result=failed, stop="offer too low"` line in the auto cash-out log (`combo_autosell_log.jsonl`; failed rounds are never trimmed) with the
refused offer (`low_offer`), the smart-sell bar (`line`), the cost floor (`floor`), the payout (`pays`), the win chance (`chance`), why it was
sold (`why`, `purpose`) and the first accept's status (`tries`). What the price did NEXT is read exactly as the live filler does it, from the
`offers` table (real offers only, 5/15/30-minute windows), with `sell_log` for "sold later".

Where it goes: its OWN table `refused_offer_backfill` (never `refused_offer`), every row `backfilled = 1`, so the live gates, `rtl_refresh` and
`tools/refused_offer_report.py` cannot count it by accident. Idempotent: one row per (ticker, ts) (`insert or ignore`), later runs only fill
columns that were still empty. Ratios and 0/1 only; no dollar amounts or balances are stored or printed.

Same scoring as the live row (`rfo_note`): ratio_bar, ratio_floor, offer_share, would_2/4/8 (`rfo_would`'s rule, mirrored here and held equal by
tests/suite/t_refused_offer_backfill.py, which feeds a REAL faked round through both), b5/b15/b30/l30 (`_rfo_follow`'s rule, mirrored).

WHY IT IS REPORT-ONLY (not counted by `rtl_refresh`): the inputs are not identical to what the live recorder sees.
  * the offer and bar were logged rounded to the cent (a 2%/4%/8% edge case can flip);
  * the time is when the round was logged, a few seconds after the refusal (the later-offer windows start a little late);
  * Kalshi's sale restriction at that moment was never logged (held = unknown; the live recorder writes null for it);
  * Flexible's verdict is recovered from `flex_shadow` when a row matches; with no match and Flexible clearly on that day the row is left
    unscored (`flex_known = 0`, would_* null); the win-chance-now (`p_now`) exists only where a `flex_shadow` row matches;
  * the contracts are rebuilt as payout x fraction and the league from `ledger` (else "unknown");
  * a refusal with no logged bar (`line` null: the fallback bar was never logged) cannot be scored and is skipped.
Parity is MEASURED, not assumed: for refusals that both exist as a live row and as a backfilled one (the weeks since the live recorder
started) the tool prints how often ratio_bar and would_2/4/8 agree (`RESULT backfill_parity`). Only if that shows near-total agreement
over a real sample should a later change feed these rows to the tolerance gate; this PR does not.

Opens the history file read-write ONLY for its own table (`--apply`); a dry run opens it read-only. No network.
"""
import argparse
import json
import math
import os
import pathlib
import re
import sqlite3
import sys
import time

FEE_RATE = 0.07                      # copy of the engine's FEE_RATE (Kalshi's taker fee shape)
RFO = {"gap": 120, "wins": (5, 15, 30), "grace": 150, "tols": (0.02, 0.04, 0.08)}     # copies of the engine's RFO settings
WOULD = ("would_2", "would_4", "would_8")
PROFIT, CUT, TAP = "take a profit", "cut a loss", "tap"
ONE_TRY_WHYS = ("full slate", "chooser sell", "chooser cut")      # `_CASH_CTX.one` rounds: one try, never tolerated
FLEX_MATCH = 600                     # seconds before the log line to look for the round's flex_shadow row
FLEX_ON_NEAR = 6 * 3600              # any flex_shadow row this close means Flexible was on that day

COLS = ("ts", "ticker", "league", "purpose", "auto", "rnd", "ratio_bar", "ratio_floor", "offer_share", "p_start", "p_now", "p_trend",
        "first_fail", "fail_note", "would_2", "would_4", "would_8", "flex_known", "backfilled", "held_unknown", "overlaps_live")
DDL = ("create table if not exists refused_offer_backfill(id integer primary key autoincrement, ts real, ticker text, league text, "
       "purpose text, auto integer, rnd integer, ratio_bar real, ratio_floor real, offer_share real, p_start real, p_now real, "
       "p_trend real, first_fail text, fail_note text, b5 real, b15 real, b30 real, l30 real, sold_later integer, outcome text, "
       "would_2 integer, would_4 integer, would_8 integer, flex_known integer, backfilled integer not null default 1, "
       "held_unknown integer not null default 1, overlaps_live integer, unique(ticker, ts))")


def single_fee(p, n=None):
    """Mirror of the engine's `single_fee`."""
    f = FEE_RATE * p * (1 - p)
    if not n or n <= 0:
        return f
    return math.ceil(round(n * f * 100, 6)) / 100 / n


def num(x, nd=4):
    """Mirror of the engine's `_rfo_num`."""
    try:
        x = float(x)
        return round(x, nd) if math.isfinite(x) else None
    except (TypeError, ValueError):
        return None


def would(offer, bar, net, floor, auto, one, flex_mode, tols=None):
    """Mirror of the engine's `rfo_would` with the restriction answer fixed at 'not held' (it was never logged)."""
    out = {}
    for t in (RFO["tols"] if tols is None else tols):
        try:
            if not auto or one or flex_mode == "flex":
                out[t] = 0
                continue
            offer_, bar_ = float(offer), float(bar)
            floor_ok = floor is None or (net is not None and float(net) >= float(floor) - 0.005)
            out[t] = int(bool(bar_ > 0 and offer_ > 0 and math.isfinite(offer_) and offer_ >= bar_ * (1.0 - t) - 1e-9 and floor_ok))
        except Exception:
            out[t] = 0
    return out


def derive(rec, flex=None, league=None):
    """One auto-cash-out log line -> (row dict, None), or (None, why it is skipped). Pure. `flex` = None (no Flexible record that day, so
    Flexible was off), {"mode": .., "p_now": ..} (the round's flex_shadow row) or "unknown" (Flexible was on but no row matches)."""
    if not isinstance(rec, dict) or rec.get("result") != "failed" or rec.get("stop") != "offer too low":
        return None, "not a refusal"
    try:
        ts, offer, bar = float(rec["at"]), float(rec["low_offer"]), rec.get("line")
        if not (ts > 0 and offer > 0):
            return None, "no offer or time"
        if bar is None or not float(bar) > 0:
            return None, "no bar logged"
        bar = float(bar)
        n = float(rec.get("pays") or 0) * float(rec.get("frac") or 1.0)
        tk = str(rec.get("ticker") or "")
        if not tk:
            return None, "no ticker"
    except (KeyError, TypeError, ValueError):
        return None, "unreadable"
    floor = rec.get("floor")
    floor = None if floor is None else float(floor)
    net = offer - n * single_fee(min(max(offer / n, 0.0), 1.0), n) if n > 0 else offer      # combo_sale_net_info's rule
    purpose = CUT if rec.get("purpose") == CUT else PROFIT        # a chooser cut was live-recorded as a profit row (cutting was False)
    one = rec.get("why") in ONE_TRY_WHYS
    tries = [t for t in (rec.get("tries") or []) if isinstance(t, dict)]
    first = tries[0] if tries else {}
    p_start = num(rec.get("chance"))
    mode = flex.get("mode") if isinstance(flex, dict) else None
    p_now = num(flex.get("p_now")) if isinstance(flex, dict) else None
    row = {"ts": ts, "ticker": tk, "league": league or "unknown", "purpose": purpose, "auto": 1, "rnd": len(tries),
           "ratio_bar": num(offer / bar), "ratio_floor": num(net / floor) if floor and floor > 0 else None,
           "offer_share": num(offer / n) if n > 0 else None, "p_start": p_start, "p_now": p_now,
           "p_trend": num(p_now - p_start) if p_now is not None and p_start is not None else None,
           "first_fail": str(first.get("quote") or "")[:20], "fail_note": re.sub(r"[\d$.,]+", "#", str(first.get("error") or ""))[:60],
           "flex_known": 0 if flex == "unknown" else 1, "backfilled": 1, "held_unknown": 1}
    if flex == "unknown":
        w = {t: None for t in RFO["tols"]}              # Flexible was on but its verdict for this round is lost: not scored
    elif purpose != PROFIT:
        w = {t: 0 for t in RFO["tols"]}
    else:
        w = would(offer, bar, net, floor, True, one, mode)
    row.update(dict(zip(WOULD, (w.get(t) for t in RFO["tols"]))))
    return row, None


def read_log(path):
    """Refusal lines from the auto cash-out log, oldest first, thinned like the live recorder (one per ticker per RFO['gap'] seconds).
    A missing file is no lines; a half-written line is skipped."""
    out = []
    try:
        with open(os.path.expanduser(path), encoding="utf-8", errors="replace") as f:
            for line in f:
                if '"offer too low"' not in line:
                    continue
                try:
                    r = json.loads(line)
                except ValueError:
                    continue
                if isinstance(r, dict) and r.get("result") == "failed" and r.get("stop") == "offer too low":
                    out.append(r)
    except OSError:
        return []
    out.sort(key=lambda r: float(r.get("at") or 0))
    seen, kept = {}, []
    for r in out:
        t, a = r.get("ticker"), float(r.get("at") or 0)
        if t and a - seen.get(t, -1e18) >= RFO["gap"]:
            seen[t] = a
            kept.append(r)
    return kept


def _has(con, name):
    return bool(con.execute("select 1 from sqlite_master where type='table' and name=?", (name,)).fetchone())


def flex_for(con, rec):
    """The round's flex_shadow row ({"mode", "p_now"}), None when Flexible was off that day, "unknown" when it was on but no row matches."""
    if not _has(con, "flex_shadow"):
        return None
    at, tk = float(rec["at"]), rec["ticker"]
    r = con.execute("select mode, p_now from flex_shadow where ticker=? and auto=1 and ts between ? and ? order by ts desc limit 1",
                    (tk, at - FLEX_MATCH, at + 5)).fetchone()
    if r:
        return {"mode": r[0], "p_now": r[1]}
    near = con.execute("select 1 from flex_shadow where ts between ? and ? limit 1", (at - FLEX_ON_NEAR, at + FLEX_ON_NEAR)).fetchone()
    return "unknown" if near else None


def league_for(con, tk):
    if not _has(con, "ledger"):
        return None
    r = con.execute("select league from ledger where ticker=?", (tk,)).fetchone()
    return (r[0] or None) if r else None


def follow(con, row_id, ts, ticker, share, have, now):
    """Mirror of the engine's `_rfo_follow` for one row: {col: value} for the windows that have closed and are still empty."""
    out = {}
    for w, col in zip(RFO["wins"], ("b5", "b15", "b30")):
        if have.get(col) is not None or ts + w * 60 + RFO["grace"] > now:
            continue
        got = con.execute("select ts, offer, pays from offers where combo=? and ts > ? and ts <= ? and real_offer=1 and pays > 0 order by ts",
                          (ticker, ts, ts + w * 60)).fetchall() if _has(con, "offers") else []
        shares = [float(g[1] or 0) / float(g[2]) for g in got]
        out[col] = num(max(shares) / share) if shares and share and share > 0 else -1.0
        if col == "b30":
            out["l30"] = num(shares[-1] / share) if shares and share and share > 0 else -1.0
    return out


def overlaps(con, ts, ticker):
    """True when the live recorder also wrote a row for this refusal (same combo within the thinning gap): parity can be measured on it."""
    if not _has(con, "refused_offer"):
        return False
    return bool(con.execute("select 1 from refused_offer where ticker=? and ts between ? and ? limit 1",
                            (ticker, ts - RFO["gap"], ts + RFO["gap"])).fetchone())


def backfill(db_path, log_path, apply=False, now=None):
    """Returns a summary dict (counts only). Dry run: nothing written. Never touches any table except `refused_offer_backfill`."""
    now = now or time.time()
    p = pathlib.Path(os.path.expanduser(db_path)).absolute()
    con = sqlite3.connect(p.as_uri() + ("?mode=rw" if apply else "?mode=ro"), uri=True, timeout=30)
    con.row_factory = sqlite3.Row
    s = {"lines": 0, "rows": 0, "new": 0, "skipped": {}, "filled": 0}
    try:
        if apply:
            con.execute(DDL)
            con.execute("create index if not exists refused_offer_backfill_ts on refused_offer_backfill(ts)")
        lines = read_log(log_path)
        s["lines"] = len(lines)
        for rec in lines:
            row, why = derive(rec, flex_for(con, rec), league_for(con, rec.get("ticker")))
            if row is None:
                s["skipped"][why] = s["skipped"].get(why, 0) + 1
                continue
            s["rows"] += 1
            row["overlaps_live"] = int(overlaps(con, row["ts"], row["ticker"]))
            if apply:
                cur = con.execute("insert or ignore into refused_offer_backfill(%s) values(%s)" % (",".join(COLS), ",".join("?" * len(COLS))),
                                  tuple(row.get(c) for c in COLS))
                s["new"] += cur.rowcount
        if apply:
            s["filled"] = fill(con, now)
            con.commit()
        return s
    finally:
        con.close()


def fill(con, now):
    """The follow-up (b5/b15/b30/l30, sold_later, outcome) for backfilled rows, only where still empty. Returns the number of changes."""
    changed = 0
    for r in con.execute("select * from refused_offer_backfill where l30 is null or b5 is null or b15 is null or b30 is null or outcome is null "
                         "or coalesce(sold_later, 0) = 0 order by ts limit 5000").fetchall():
        upd = follow(con, r["id"], r["ts"], r["ticker"], r["offer_share"], dict(r), now)
        if _has(con, "sell_log"):
            if not r["sold_later"] and con.execute("select 1 from sell_log where ticker=? and result='sold' and ts > ? limit 1",
                                                   (r["ticker"], r["ts"])).fetchone():
                upd["sold_later"] = 1
            elif r["sold_later"] is None and (upd.get("b30") is not None or r["b30"] is not None):
                upd["sold_later"] = 0
            if r["outcome"] is None:
                o = con.execute("select outcome from sell_log where ticker=? and outcome in ('won','lost') limit 1", (r["ticker"],)).fetchone()
                if o:
                    upd["outcome"] = o[0]
        for col, val in upd.items():
            q = "update refused_offer_backfill set %s=? where id=? and %s" % (col, "coalesce(sold_later, 0) = 0" if col == "sold_later" else "%s is null" % col)
            changed += con.execute(q, (val, r["id"])).rowcount
    return changed


def load_rows(db_path):
    """Backfilled rows (read-only), oldest first; a missing table is no rows."""
    p = pathlib.Path(os.path.expanduser(db_path)).absolute()
    con = sqlite3.connect(p.as_uri() + "?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    try:
        if not _has(con, "refused_offer_backfill"):
            return [], []
        mine = [dict(r) for r in con.execute("select * from refused_offer_backfill order by ts")]
        live = [dict(r) for r in con.execute("select * from refused_offer order by ts")] if _has(con, "refused_offer") else []
        return mine, live
    finally:
        con.close()


def parity(mine, live):
    """For backfilled rows that also exist live (same combo, within the gap): how often the scoring agrees. Counts only."""
    n = rb = wd = 0
    by = {}
    for r in live:
        by.setdefault(r["ticker"], []).append(r)
    for b in mine:
        m = [x for x in by.get(b["ticker"], []) if abs(x["ts"] - b["ts"]) <= RFO["gap"] and not x.get("tolerated")]
        if not m:
            continue
        x = min(m, key=lambda z: abs(z["ts"] - b["ts"]))
        n += 1
        rb += int(b["ratio_bar"] is not None and x["ratio_bar"] is not None and abs(b["ratio_bar"] - x["ratio_bar"]) <= 0.002)
        wd += int(all(b[c] == x[c] for c in WOULD if x.get(c) is not None))
    return {"pairs": n, "ratio_bar_agree": rb, "would_agree": wd}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--db", default="~/combowatch/combo_history.db")
    ap.add_argument("--log", default="~/combowatch/combo_autosell_log.jsonl")
    ap.add_argument("--apply", action="store_true", help="write rows to refused_offer_backfill (default: dry run, nothing written)")
    a = ap.parse_args(argv)
    try:
        s = backfill(a.db, a.log, apply=a.apply)
    except sqlite3.Error as err:
        print("cannot use the history file: %s" % err)
        return 1
    print("Refused-offer backfill (%s; counts only, report-only evidence)" % ("APPLIED" if a.apply else "dry run, nothing written"))
    print("  refusal lines in the log: %d; scoreable rows: %d; new this run: %d; follow-up cells filled: %d" % (s["lines"], s["rows"], s["new"], s["filled"]))
    for why, k in sorted(s["skipped"].items()):
        print("  skipped (%s): %d" % (why, k))
    print("RESULT backfill_counts lines=%d rows=%d new=%d filled=%d skipped=%d" % (s["lines"], s["rows"], s["new"], s["filled"],
                                                                                    sum(s["skipped"].values())))
    try:
        mine, live = load_rows(a.db)
    except sqlite3.Error:
        mine, live = [], []
    if mine:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import refused_offer_report as R
        solo = [r for r in mine if not r["overlaps_live"] and r["purpose"] == PROFIT]
        tg = R.tol_gate_rows(solo)
        for g in tg:
            if g["group"] == "all":
                print("RESULT backfill_tol_gate tol=%d%% verdict=%s n=%d need=%d (backfilled-only, NOT used by the engine)"
                      % (round(g["tol"] * 100), g["verdict"], g["n"], g["need"]))
        pr = parity(mine, live)
        print("RESULT backfill_parity pairs=%d ratio_bar_agree=%d would_agree=%d (rows that exist both live and backfilled)"
              % (pr["pairs"], pr["ratio_bar_agree"], pr["would_agree"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
