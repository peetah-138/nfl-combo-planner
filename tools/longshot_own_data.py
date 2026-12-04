#!/usr/bin/env python3
"""Longshot / resting-entry research on OUR OWN recorded bets. READ-ONLY and offline: it copies the history file to a private
temp file (sqlite backup API, so the watcher's WAL is included) and opens the copy with mode=ro; no network call, no order, never
imports the engine. Run it on a COPY of combo_history.db:

    python3 tools/longshot_own_data.py --db ~/combowatch/combo_history.db [--boot 2000] [--seed 1] [--out FILE]

Two questions, answered from settled single / spread / total entries only (never combos):
  1. Do cheap contracts (under about 10 cents) lose more than their price implies, after Kalshi's taker fee?
  2. Do resting (maker-style) entries beat taker entries?

Entries and where they come from (a ticker is counted once; resting beats real beats paper):
  resting  `maker` rows with mode 'on', some contracts filled and a settled outcome (won/lost): our own standing buy, at its price.
  real     `ledger` rows kind win/spread/total held to settlement (nothing sold early: n_sold empty), status or outcome won/lost.
           The ledger stores no entry price per contract, only the all-in `unit_cost`; the price is that cost with the taker fee
           taken back out (solve p + FEE_RATE x p x (1-p) = unit_cost). Rows with no unit_cost are counted and left out.
  paper    `sb_paper` rows kind single/line with a price and a settled `plain` (plain > 0 won, < 0 lost).
Money is always per $1 staked: stake = price + FEE_RATE x price x (1 - price) (the engine's single_fee, a resting fill assumed to
pay the same fee, with a quarter-fee reading shown alongside). Output is COUNTS, RATIOS and cents per $1 only: no ticker, no
account amount, no dollar balance.

Verdicts use the shared evidence-gate style: entries sorted by time and split 70% older / 30% newer. The older part must show the
effect with the whole 90% bootstrap interval (resampling whole games) on one side of zero AND the newer part must agree in
sign, with a minimum sample in each part. PROVE = the claim holds, KILL = the opposite holds, INCONCLUSIVE otherwise, and always
when the sample is small (the sizes are printed with every verdict).
"""
import argparse
import json
import math
import os
import random
import re
import sqlite3
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
MIN_N = 40                    # fewer settled entries than this in a comparison: INCONCLUSIVE (the engine's evidence rule uses 40 bets)
MIN_OLDER = 25                # and at least this many in the older 70%
MIN_NEWER = 12                # and at least this many in the newer 30% (the holdout)
HOLDOUT = 0.30
CI_LO, CI_HI = 0.05, 0.95     # a 90% bootstrap interval
BUCKETS = ((0.0, 0.05, "<5c"), (0.05, 0.10, "5-10c"), (0.10, 0.20, "10-20c"), (0.20, 0.40, "20-40c"), (0.40, 1.01, "40c+"))
CHEAP_BELOW = 0.10
MAKER_FEE_QUARTER = 0.25      # the sensitivity reading: a resting fill paying a quarter of the taker fee


def _engine_const(name, default):
    for src in (HERE.parent / "nfl_combo_planner.py", HERE / "nfl_combo_planner.py"):
        try:
            hit = re.search(r"^%s\s*=\s*([0-9.]+)" % name, src.read_text(errors="ignore"), re.M)
        except OSError:
            continue
        if hit:
            return float(hit.group(1))
    return default


FEE_RATE = _engine_const("FEE_RATE", 0.07)               # no engine file beside the script: Kalshi's published 7%


def fee_per_contract(p):
    """The engine's single_fee: FEE_RATE x p x (1-p) a contract."""
    return FEE_RATE * p * (1 - p)


def price_from_unit_cost(u):
    """Entry price from an all-in cost per contract: solve p + FEE_RATE x p x (1-p) = u. None when it has no sensible root."""
    r = FEE_RATE
    if u is None or u <= 0:
        return None
    if r <= 0:
        return u if 0 < u < 1 else None
    disc = (1 + r) ** 2 - 4 * r * u
    if disc < 0:
        return None
    p = ((1 + r) - math.sqrt(disc)) / (2 * r)
    return p if 0.0 < p < 1.0 else None


# ---------------------------------------------------------------- the database: a private copy, opened read-only
def open_copy(path):
    """(connection, cleanup, note). The source is opened mode=ro and copied with the backup API into a temp file that is
    opened mode=ro; the source file is never written. If the copy fails the source itself is used (still mode=ro)."""
    p = Path(path).expanduser().resolve()
    if not p.is_file():
        raise FileNotFoundError("history file not found")
    src = sqlite3.connect(p.as_uri() + "?mode=ro", uri=True, timeout=10)
    tmpdir = tempfile.mkdtemp(prefix="lso_")
    dst_path = os.path.join(tmpdir, "copy.db")
    try:
        dst = sqlite3.connect(dst_path)
        src.backup(dst)
        dst.execute("pragma journal_mode=delete")
        dst.commit()
        dst.close()
        src.close()
        db = sqlite3.connect(Path(dst_path).as_uri() + "?mode=ro", uri=True)
        note = "analysed a private read-only copy"
    except sqlite3.Error:
        db, note = src, "copy failed: analysed the source file itself, opened read-only"

    def cleanup():
        try:
            db.close()
        finally:
            for f in os.listdir(tmpdir):
                os.remove(os.path.join(tmpdir, f))
            os.rmdir(tmpdir)
    db.row_factory = sqlite3.Row
    return db, cleanup, note


def tables(db):
    return {r[0] for r in db.execute("select name from sqlite_master where type='table'")}


def columns(db, table):
    return {r[1] for r in db.execute("pragma table_info(%s)" % table)}


def need(db, table, cols):
    """None when the table has all the columns, else a plain reason it can't be used."""
    if table not in tables(db):
        return "table %s is missing" % table
    miss = [c for c in cols if c not in columns(db, table)]
    return ("table %s lacks column(s) %s" % (table, ", ".join(miss))) if miss else None


def game_of(ticker):
    return "-".join(str(ticker).split("-")[:2])


def _ticker_of_bet(bet):
    try:
        tk = json.loads(bet)
        return tk[0] if isinstance(tk, list) and tk else str(bet)
    except (ValueError, TypeError):
        return str(bet)


# ---------------------------------------------------------------- the entries
def load_entries(db, dq):
    """[{ts, game, price, won, style, source}] for settled single/spread/total entries; dq gets what was left out and why."""
    out, seen = [], set()
    why = need(db, "maker", ["ticker", "mode", "price", "filled", "outcome", "ts"])
    if why:
        dq["resting"] = "skipped: " + why
    else:
        for r in db.execute("select ticker, price, ts, outcome from maker where mode='on' and filled > 0 "
                            "and outcome in ('won','lost') and price is not null and ts is not null order by ts"):
            if r["ticker"] in seen or not 0.01 <= r["price"] <= 0.99:
                continue
            seen.add(r["ticker"])
            out.append({"ts": r["ts"], "game": game_of(r["ticker"]), "price": r["price"], "won": r["outcome"] == "won",
                        "style": "resting", "source": "maker"})
    dq["resting_entries"] = len(out)
    why = need(db, "ledger", ["ticker", "kind", "status", "outcome", "opened", "unit_cost", "n_sold"])
    n_real = no_cost = sold_early = 0
    if why:
        dq["real"] = "skipped: " + why
    else:
        for r in db.execute("select ticker, status, outcome, opened, unit_cost, n_sold from ledger "
                            "where kind in ('win','spread','total') and opened is not null"):
            if r["ticker"] in seen:
                continue
            res = r["outcome"] if r["outcome"] in ("won", "lost") else r["status"] if r["status"] in ("won", "lost") else None
            if not res:
                continue
            if (r["n_sold"] or 0) > 0:                         # sold before the end: not a hold-to-settlement result
                sold_early += 1
                continue
            p = price_from_unit_cost(r["unit_cost"])
            if p is None or not 0.01 <= p <= 0.99:
                no_cost += 1
                continue
            seen.add(r["ticker"])
            n_real += 1
            out.append({"ts": r["opened"], "game": game_of(r["ticker"]), "price": p, "won": res == "won",
                        "style": "taker", "source": "real"})
    dq["real_entries"] = n_real
    dq["real_left_out_no_unit_cost"] = no_cost
    dq["real_left_out_sold_early"] = sold_early
    why = need(db, "sb_paper", ["bet", "ts", "kind", "price", "plain"])
    n_paper = 0
    if why:
        dq["paper"] = "skipped: " + why
    else:
        have_game = "game" in columns(db, "sb_paper")
        sel = ("select bet, ts, price, plain" + (", game" if have_game else "") +
               " from sb_paper where kind in ('single','line') and price is not null and ts is not null")
        for r in db.execute(sel):
            t = _ticker_of_bet(r["bet"])
            p, o = r["price"], r["plain"]
            if t in seen or not 0.01 <= p <= 0.99 or o is None or o == 0:       # unsettled or void: no result to score
                continue
            seen.add(t)
            n_paper += 1
            out.append({"ts": r["ts"], "game": (r["game"] if have_game and r["game"] else None) or game_of(t), "price": p,
                        "won": o > 0, "style": "taker", "source": "paper"})
    dq["paper_entries"] = n_paper
    return out


# ---------------------------------------------------------------- money per $1 staked
def entry_vec(e, resting_ratio=1.0):
    """[net, stake, hit, price, 1] for one entry: stake = price + fee (a resting fill at resting_ratio x the taker fee)."""
    ratio = resting_ratio if e["style"] == "resting" else 1.0
    stake = e["price"] + ratio * fee_per_contract(e["price"])
    hit = 1.0 if e["won"] else 0.0
    return [hit - stake, stake, hit, e["price"], 1.0]


def sum_vecs(vs):
    s = [0.0] * 5
    for v in vs:
        for i in range(5):
            s[i] += v[i]
    return s


def net_cpd(s):
    return None if s[1] <= 0 else 100.0 * s[0] / s[1]


def gap_cents(s):
    """Realized hit rate minus the average price, in cents per contract (before any fee): negative = lost more than the price implies."""
    return None if s[4] <= 0 else 100.0 * (s[2] - s[3]) / s[4]


def by_game(entries, ratio):
    g = {}
    for e in entries:
        v = entry_vec(e, ratio)
        s = g.setdefault(e["game"], [0.0] * 5)
        for i in range(5):
            s[i] += v[i]
    return list(g.values())


def quantile(xs, q):
    xs = sorted(xs)
    return xs[min(len(xs) - 1, max(0, int(q * len(xs))))]


def boot_ci(groups_a, stat, boot, seed, groups_b=None):
    """90% interval of stat(sum A) [- stat(sum B)] resampling whole games, each side on its own. None when too thin."""
    if not groups_a or (groups_b is not None and not groups_b) or boot < 20:
        return None
    rng = random.Random(seed)
    out = []
    for _ in range(boot):
        a = sum_vecs(rng.choices(groups_a, k=len(groups_a)))
        va = stat(a)
        if va is None:
            continue
        if groups_b is not None:
            vb = stat(sum_vecs(rng.choices(groups_b, k=len(groups_b))))
            if vb is None:
                continue
            va -= vb
        out.append(va)
    if len(out) < 20:
        return None
    return [round(quantile(out, CI_LO), 2), round(quantile(out, CI_HI), 2)]


def r2(x):
    return None if x is None else round(x, 2)


# ---------------------------------------------------------------- the evidence gate
def split_older_newer(entries):
    """(older, newer): sorted by time, the first 70% and the last 30%; the newest side always keeps at least one."""
    s = sorted(entries, key=lambda e: e["ts"])
    cut = min(int(len(s) * (1 - HOLDOUT)), max(len(s) - 1, 0))
    return s[:cut], s[cut:]


def gate(label_a, entries_a, boot, seed, entries_b=None, ratio=1.0, stat=net_cpd):
    """The shared evidence-gate style verdict for 'A's cents per $1 [minus B's] is above zero'.
    Returns a dict: sizes, the older 70% estimate and 90% interval, the newer 30% estimate, and the verdict. PROVE: the older
    interval's low end is above zero and the newer 30% is above zero. KILL: the older interval's high end is below zero and the
    newer 30% is below zero. Anything else, or too few entries in either part: INCONCLUSIVE."""
    pool = list(entries_a) + list(entries_b or [])
    older, newer = split_older_newer(pool)
    cut_ts = max([e["ts"] for e in older]) if older else None
    old_a = [e for e in entries_a if cut_ts is not None and e["ts"] <= cut_ts]
    new_a = [e for e in entries_a if cut_ts is None or e["ts"] > cut_ts]
    if entries_b is None:
        old_b = new_b = None
    else:
        old_b = [e for e in entries_b if cut_ts is not None and e["ts"] <= cut_ts]
        new_b = [e for e in entries_b if cut_ts is None or e["ts"] > cut_ts]

    def est(a, b):
        va = stat(sum_vecs([entry_vec(e, ratio) for e in a])) if a else None
        if b is None or va is None:
            return va
        vb = stat(sum_vecs([entry_vec(e, ratio) for e in b])) if b else None
        return None if vb is None else va - vb
    n_old = len(old_a) + len(old_b or [])
    n_new = len(new_a) + len(new_b or [])
    sizes = {"n": len(pool), "n_older": n_old, "n_newer": n_new}
    if entries_b is not None:
        sizes.update({"n_side_a": len(entries_a), "n_side_b": len(entries_b)})
    e_old, e_new, e_all = est(old_a, old_b), est(new_a, new_b), est(list(entries_a), entries_b)
    ci = boot_ci(by_game(old_a, ratio), stat, boot, seed,
                 None if old_b is None else by_game(old_b, ratio)) if (old_a and (old_b is None or old_b)) else None
    out = {"sizes": sizes, "all": r2(e_all), "older_70": r2(e_old), "older_90_interval": ci, "newer_30": r2(e_new)}
    small = (len(pool) < MIN_N or n_old < MIN_OLDER or n_new < MIN_NEWER or (entries_b is not None and (not old_b or not new_b))
             or not old_a or not new_a)
    size_txt = "%d entries (%d older / %d newer)" % (len(pool), n_old, n_new)
    if small or ci is None or e_new is None:
        out["verdict"] = ("INCONCLUSIVE (%s): too few settled entries for the gate (needs %d in all, %d older, %d newer)"
                          % (size_txt, MIN_N, MIN_OLDER, MIN_NEWER))
    elif ci[0] > 0 and e_new > 0:
        out["verdict"] = "PROVE (%s): older 70%% %.2f, 90%% interval low end %.2f above zero, newer 30%% %.2f also above zero" % (
            size_txt, e_old, ci[0], e_new)
    elif ci[1] < 0 and e_new < 0:
        out["verdict"] = "KILL (%s): older 70%% %.2f, 90%% interval high end %.2f below zero, newer 30%% %.2f also below zero" % (
            size_txt, e_old, ci[1], e_new)
    else:
        out["verdict"] = "INCONCLUSIVE (%s): the older interval %s and the newer 30%% (%.2f) do not agree on one side of zero" % (
            size_txt, ci, e_new)
    out["claim"] = label_a
    return out


# ---------------------------------------------------------------- the report
def bucket_of(price):
    for lo, hi, name in BUCKETS:
        if lo <= price < hi:
            return name
    return BUCKETS[-1][2]


def bucket_table(entries, boot, seed):
    rows = []
    for lo, hi, name in BUCKETS:
        es = [e for e in entries if lo <= e["price"] < hi]
        rows.append((name, es))
    rows.append(("cheap (<10c)", [e for e in entries if e["price"] < CHEAP_BELOW]))
    rows.append(("all", list(entries)))
    out = {}
    for name, es in rows:
        s = sum_vecs([entry_vec(e) for e in es])
        row = {"n": len(es), "hit_rate": None, "implied_price": None, "gap_cents_per_contract": None,
               "break_even_hit_rate": None, "net_cents_per_dollar": None, "net_90_interval": None,
               "gap_90_interval": None, "verdict": "INCONCLUSIVE (0 entries)"}
        if es:
            row["hit_rate"] = round(s[2] / s[4], 4)
            row["implied_price"] = round(s[3] / s[4], 4)
            row["break_even_hit_rate"] = round(s[1] / s[4], 4)
            row["gap_cents_per_contract"] = r2(gap_cents(s))
            row["net_cents_per_dollar"] = r2(net_cpd(s))
            g = by_game(es, 1.0)
            row["net_90_interval"] = boot_ci(g, net_cpd, boot, seed)
            row["gap_90_interval"] = boot_ci(g, gap_cents, boot, seed)
            row["verdict"] = gate("net cents per $1 above zero in " + name, es, boot, seed)["verdict"]
        out[name] = row
    return out


def run(path, boot=1000, seed=1, out=None):
    """(exit code, summary dict). Prints the report. Code 0 for a usable-or-degraded file; 2 if unreadable."""
    try:
        db, cleanup, note = open_copy(path)
    except (FileNotFoundError, sqlite3.Error) as e:
        print("longshot_own_data: cannot open the history file: " + str(e))
        return 2, {}
    try:
        dq = {"source": note, "fee_rate": FEE_RATE}
        entries = load_entries(db, dq)
        dq["settled_entries"] = len(entries)
        if not entries:
            dq["note"] = "no settled single/spread/total entry with a recorded price in this file"
        summary = {"data_quality": dq}
        summary["by_price_bucket_taker_entries"] = bucket_table([e for e in entries if e["style"] == "taker"], boot, seed)
        summary["by_price_bucket_all_entries"] = bucket_table(entries, boot, seed)
        cheap = [e for e in entries if e["price"] < CHEAP_BELOW]
        rest = [e for e in entries if e["price"] >= CHEAP_BELOW]
        summary["q1_cheap_net_after_fee_above_zero"] = gate("cheap (<10c) entries make money after the taker fee", cheap, boot, seed)
        summary["q1_rest_minus_cheap"] = gate("entries at 10c and up earn more per $1 than cheap ones (a longshot discount)",
                                              rest, boot, seed, entries_b=cheap)
        taker = [e for e in entries if e["style"] == "taker"]
        rest_e = [e for e in entries if e["style"] == "resting"]
        summary["q2_resting_minus_taker_all_prices"] = gate("resting entries beat taker entries (same fee)", rest_e, boot, seed,
                                                            entries_b=taker)
        summary["q2_resting_minus_taker_quarter_fee"] = gate("resting entries beat taker entries if a resting fill paid a quarter fee",
                                                             rest_e, boot, seed, entries_b=taker, ratio=MAKER_FEE_QUARTER)
        tc = [e for e in taker if e["price"] < CHEAP_BELOW]
        rc = [e for e in rest_e if e["price"] < CHEAP_BELOW]
        summary["q2_resting_minus_taker_cheap_only"] = gate("cheap resting entries beat cheap taker entries", rc, boot, seed, entries_b=tc)
        summary["notes"] = ("Resting entries are our own real standing orders (few), taker entries are real buys plus paper buys: a "
                            "different population, so the resting comparison is a lean, not a controlled test. KILL on a 'beat' "
                            "claim means the opposite was shown. Net is per $1 staked after the fee.")
        text = json.dumps(summary, indent=2, default=str)
        lines = ["VERDICT cheap (<10c) make money after fee: " + summary["q1_cheap_net_after_fee_above_zero"]["verdict"],
                 "VERDICT cheap lose more than the rest per $1: " + summary["q1_rest_minus_cheap"]["verdict"],
                 "VERDICT resting beats taker: " + summary["q2_resting_minus_taker_all_prices"]["verdict"]]
        print(text)
        for ln in lines:
            print(ln)
        if out:
            Path(out).write_text(text + "\n" + "\n".join(lines) + "\n")
        return 0, summary
    finally:
        cleanup()


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--db", default=None, help="history file (a copy of combo_history.db; default: next to the script, then ~/combowatch)")
    ap.add_argument("--boot", type=int, default=1000, help="bootstrap rounds (default 1000)")
    ap.add_argument("--seed", type=int, default=1, help="bootstrap seed (default 1)")
    ap.add_argument("--out", default=None, help="also write the report to this file")
    a = ap.parse_args(argv)
    path = a.db
    if not path:
        for c in (HERE.parent / "combo_history.db", HERE / "combo_history.db", Path.home() / "combowatch" / "combo_history.db"):
            if c.is_file():
                path = str(c)
                break
    if not path:
        print("longshot_own_data: no history file found; pass --db FILE (a copy of combo_history.db)")
        return 2
    return run(path, a.boot, a.seed, a.out)[0]


if __name__ == "__main__":
    sys.exit(main())
