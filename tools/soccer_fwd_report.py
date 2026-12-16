#!/usr/bin/env python3
"""Read-only report on the soccer forward log (`soccer_fwd`, written by the record-only recorder).

    python3 tools/soccer_fwd_report.py --db ~/combowatch/combo_history.db [--boot 2000] [--seed 7]

Opens the history file read-only (`mode=ro`), changes nothing, makes no network request, imports nothing from the engine. Every
number is a count, a percentage or whole cents per contract; there are no account amounts and no dollar figures.

Why it exists: the factor study (docs/FACTOR_STUDY_RESULTS.md) found ONE soccer candidate in 10 seasons of closing odds: an evening
kickoff (UK clock 19:00 or later, football-data.co.uk's kickoff column) with a home underdog (sportsbook 3-way fair home chance
35% or less). Home teams won less often than the price implied. That was a candidate to replicate forward, not a finding, and
there was no Kalshi price for most of those matches. The recorder notes each match's last pre-kickoff Kalshi price and who won.

The trade the candidate implies is BUY NO ON THE HOME TEAM: pay 1 - home bid, collect 1 if the home team does not win (a draw or an
away win), minus Kalshi's taker fee at the price paid, 0.07 * p * (1 - p) per contract (the engine's `single_fee`, unrounded).
Net edge = mean of that profit per match, in cents, over settled matches with a real two-sided Kalshi price.

Cells: the ONE pre-registered cell is TARGET = evening kickoff AND fair home chance <= 35% AND a league the study covered
(EPL, La Liga, Serie A, Bundesliga, Ligue 1). The verdict line uses ONLY that cell. Every other cell is printed for context and
is never a finding: looking at many cells brings back the multiple-testing problem the study controlled for.

Bounds: resample whole KICKOFF DAYS (matches on one day share weather, news and congestion) with replacement; the mean net edge
of each resample gives a distribution. The ONE-SIDED 95% LOWER bound is its 5th percentile (the upper bound its 95th).

Verdict (pre-set, from the study's gate; change it here, in the open, never after looking at the numbers):
  GATE_N = 1500 settled, tradable TARGET matches AND a lower bound above zero  ->  KEEP MEASURING, gate met: a reason to talk, never a setting change
  fewer than GATE_N matches                                                     ->  KEEP MEASURING
  STOP when the 95% UPPER bound is at or below zero from STOP_N = 400 matches on, or the lower bound is not above zero at GATE_N matches.
Nothing in this tool places an order, changes a setting or a gate. Live use needs Pete's decision either way.
"""
import argparse
import os
import random
import sqlite3
import sys

FEE_RATE = 0.07            # keep equal to the engine's FEE_RATE (a test pins single_fee(p) == fee(p))
STUDY_LEAGUES = ("epl", "laliga", "seriea", "bundesliga", "ligue1")
DOG = 35                   # "home chance 35% or less", whole cents of the 3-way fair chance
GATE_N = 1500
STOP_N = 400
MIN_DAYS = 10
BOOT = 2000
EVEN_C = 2                 # Kalshi home and away mids within 2 cents = no favourite
COLS = "kt, lg, bucket, h_bid, h_ask, a_bid, a_ask, fair_h, result"


def fee(p):
    """Kalshi taker fee per contract at price p (fraction), the engine's `single_fee` without per-order rounding."""
    return FEE_RATE * p * (1.0 - p)


def load(db_path):
    con = sqlite3.connect("file:" + os.path.abspath(os.path.expanduser(db_path)) + "?mode=ro", uri=True)
    try:
        return con.execute(f"select {COLS} from soccer_fwd order by kt").fetchall()
    finally:
        con.close()


def net_cents(h_bid, home_won):
    """Profit in cents per contract of buying NO on the home team at 1 - home bid, after fee. None without a real bid."""
    if h_bid is None or not 0 < h_bid < 100:
        return None
    p = (100 - h_bid) / 100.0
    return 100.0 * ((0 if home_won else 1) - p - fee(p))


def prep(rows):
    """Settled, tradable matches as dicts: day, league, bucket, fair home cents, Kalshi home mid, favourite, home result, net cents."""
    out = []
    for kt, lg, bucket, hb, ha, ab, aa, fair, res in rows:
        if res not in (0, 1) or hb is None or ha is None or ab is None or aa is None:
            continue
        n = net_cents(hb, res == 1)
        if n is None:
            continue
        hm, am = (hb + ha) / 2.0, (ab + aa) / 2.0
        fav = "even" if abs(hm - am) <= EVEN_C else ("home favourite" if hm > am else "away favourite")
        out.append({"day": int(kt // 86400), "lg": lg, "bucket": bucket, "fair": fair, "hm": hm, "fav": fav, "res": res, "net": n})
    return out


def bounds(ms, boot=BOOT, seed=7):
    """(one-sided 95% lower, one-sided 95% upper) of the mean net edge, resampling kickoff days. (None, None) under MIN_DAYS days."""
    days = {}
    for m in ms:
        s = days.setdefault(m["day"], [0.0, 0])
        s[0] += m["net"]
        s[1] += 1
    vals = list(days.values())
    if len(vals) < MIN_DAYS:
        return None, None
    rng = random.Random(seed)
    k = len(vals)
    means = []
    for _ in range(boot):
        tot = cnt = 0
        for _ in range(k):
            a, b = vals[rng.randrange(k)]
            tot += a
            cnt += b
        means.append(tot / cnt)
    means.sort()
    return means[int(0.05 * boot)], means[min(boot - 1, int(0.95 * boot))]


def cell(ms, boot=BOOT, seed=7):
    n = len(ms)
    if not n:
        return {"n": 0, "days": 0, "mean": None, "lo": None, "hi": None, "win": None, "mid": None}
    lo, hi = bounds(ms, boot, seed)
    return {"n": n, "days": len({m["day"] for m in ms}), "mean": sum(m["net"] for m in ms) / n, "lo": lo, "hi": hi,
            "win": 100.0 * sum(m["res"] for m in ms) / n, "mid": sum(m["hm"] for m in ms) / n}


def is_target(m):
    return m["bucket"] == "evening" and m["fair"] is not None and m["fair"] <= DOG and m["lg"] in STUDY_LEAGUES


def verdict(c):
    """(label, text) for the TARGET cell only. Pure."""
    n, lo, hi = c["n"], c["lo"], c["hi"]
    if n >= STOP_N and hi is not None and hi <= 0:
        return "STOP", (f"STOP: over {n} matches the 95% upper bound of the net edge is {hi:+.2f} cents, at or below zero. "
                        "The pattern does not replicate with a tradable price; stop recording and drop the candidate.")
    if n >= GATE_N:
        if lo is not None and lo > 0:
            return "KEEP MEASURING", (f"KEEP MEASURING: gate met ({n} matches, lower bound {lo:+.2f} cents above zero). "
                                      "This is a reason to discuss, never a setting change; no live use without Pete's decision.")
        return "STOP", (f"STOP: {n} matches and the one-sided 95% lower bound is {lo if lo is None else format(lo, '+.2f')} cents, not above zero. "
                        "The gate was not met; stop recording and drop the candidate.")
    return "KEEP MEASURING", (f"KEEP MEASURING: {n} of {GATE_N} tradable matches so far in the target cell"
                              + ("" if lo is None else f" (lower bound {lo:+.2f} cents, upper {hi:+.2f}; STOP only if the upper bound is at or below 0 from {STOP_N} matches)")
                              + ".")


def fmt(label, c):
    if not c["n"]:
        return f"  {label:<46} n=0"
    b = "n/a (under %d days)" % MIN_DAYS if c["lo"] is None else f"lower95 {c['lo']:+6.2f}  upper95 {c['hi']:+6.2f}"
    return (f"  {label:<46} n={c['n']:<5} days={c['days']:<4} net {c['mean']:+6.2f}c  {b}  "
            f"home won {c['win']:.0f}% vs Kalshi mid {c['mid']:.0f}%")


def report(rows, boot=BOOT, seed=7):
    ms = prep(rows)
    lines = ["SOCCER FORWARD LOG (measure only; buy NO on the home team at 1 - home bid, after Kalshi's fee; cents per contract)",
             f"  matches logged {len(rows)}, settled with a two-sided Kalshi price {len(ms)}", ""]
    tgt = [m for m in ms if is_target(m)]
    c = cell(tgt, boot, seed)
    lines += ["TARGET CELL (pre-registered): evening kickoff (UK clock 19:00+), fair home chance <= %d%%, study leagues" % DOG, fmt("target", c), ""]
    lines.append("CONTEXT ONLY (never a finding, many cells):")
    lines.append(fmt("same, every league logged (adds MLS, Liga MX)", cell([m for m in ms if m["bucket"] == "evening" and m["fair"] is not None and m["fair"] <= DOG], boot, seed)))
    for b in ("early", "afternoon"):
        lines.append(fmt(f"{b} kickoff, fair home <= {DOG}%, study leagues",
                         cell([m for m in ms if m["bucket"] == b and m["fair"] is not None and m["fair"] <= DOG and m["lg"] in STUDY_LEAGUES], boot, seed)))
    for b in ("early", "afternoon", "evening"):
        for f in ("home favourite", "away favourite", "even"):
            lines.append(fmt(f"{b} kickoff, {f} (Kalshi), all leagues", cell([m for m in ms if m["bucket"] == b and m["fav"] == f], boot, seed)))
    lines += ["", "No sportsbook fair chance is stored for a match the books did not list: it is left out of the fair-chance cells.",
              "Matches whose home team could not be told are never logged. Rows of one day share a bootstrap draw (days are resampled).", ""]
    label, text = verdict(c)
    lines.append("VERDICT (target cell only): " + text)
    return "\n".join(lines), label


def main(argv=None):
    ap = argparse.ArgumentParser(description="Read-only report on the soccer forward log.")
    ap.add_argument("--db", default="~/combowatch/combo_history.db")
    ap.add_argument("--boot", type=int, default=BOOT)
    ap.add_argument("--seed", type=int, default=7)
    a = ap.parse_args(argv)
    try:
        rows = load(a.db)
    except sqlite3.Error as err:
        print(f"Cannot read the soccer forward log from {a.db}: {err}. Nothing recorded yet?")
        return 1
    text, _ = report(rows, max(200, min(a.boot, 20000)), a.seed)
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
