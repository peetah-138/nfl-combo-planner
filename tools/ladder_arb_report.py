#!/usr/bin/env python3
"""Ladder consistency report (profit research, shadow only). READ-ONLY and offline: it reuses resting_bid_replay's private
read-only copy of the history file, makes no network call, places no order, never imports the engine and changes no live
behavior. Run it on a COPY of combo_history.db:

    python3 tools/ladder_arb_report.py --db ~/combowatch/combo_history.db [--pair-secs 90] [--n 10] [--json] [--out FILE]

Question (Dec 5 and Dec 6 profit research, structural consistency): our `price_path` already records bid and ask for every
spread and total market we watched. Within one game, a ladder of strikes must be ordered: the chance of "over the HIGHER
strike" can never be bigger than the chance of "over the LOWER strike". When the recorded prices break that order there is a
lock: buy YES on the lower strike at its ask and NO on the higher strike (cost 1 minus its bid); that pair pays at least one
dollar whatever happens, so it is profitable whenever the higher strike's bid is above the lower strike's ask by more than
the two fees. Do such locks ever show up in the prices we saw, how big are they net of fees, and how long do they last?

Method: tickers are grouped into ladders by series, game and (for spreads) team; the number at the end is the strike. Two
neighbouring strikes are compared only when both have a recorded row in the same minute (the nearest rows within
--pair-secs, since rows are a minute apart and not simultaneous). Fee per leg is FEE_RATE x p x (1-p), order of --n
contracts rounded up (the same rule as the other tools). Net lock = (higher bid - lower ask) minus both fees, in cents per
contract. A violation counts only when the net lock is above zero.

CAVEATS (printed): rows are about a minute apart, so a lock seen in recorded rows may have been gone before an order could
land; size at the touch is unknown (a lock can be one contract); two legs can move between orders (legging risk); Kalshi's
fee schedule for each series is unconfirmed. A count of locks is a ceiling on what was available, not a profit estimate.
Nothing here is read by the app, and no order is ever placed.

Output is cents and counts only: no ticker, no game name, no dollar balance.
"""
import argparse
import importlib.util
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("resting_bid_replay_for_ladder", HERE / "resting_bid_replay.py")
R = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(R)

PAIR_SECS = 90                 # both strikes must have a row this close to each other
MIN_PAIRS = 200                # fewer comparable pairs than this: the verdict is always INCONCLUSIVE
TICKER_RE = re.compile(r"^(KX[A-Z0-9]+?(?:SPREAD|TOTAL))-([A-Z0-9]+)-([A-Z]*)(\d+)$")


def parse(ticker):
    """(ladder key, strike) for a spread or total ticker, else None. Spreads keep the team letters in the key."""
    m = TICKER_RE.match(ticker or "")
    if not m:
        return None
    series, game, team, num = m.groups()
    return (series, game, team), int(num)


def net_lock(lo_ask, hi_bid, n):
    """Cents per contract locked by YES lower at its ask plus NO higher at 1 minus its bid, after both fees (can be < 0)."""
    gross = hi_bid - lo_ask
    fees = R.fee_per_contract(lo_ask, n) + R.fee_per_contract(1.0 - hi_bid, n)
    return round((gross - fees) * 100, 4)


def load_ladders(db):
    ladders = defaultdict(lambda: defaultdict(dict))        # key -> strike -> minute -> (ts, bid, ask)
    for r in db.execute("select ts, ticker, bid, ask from price_path where bid is not null and ask is not null "
                        "and (ticker like 'KX%SPREAD-%' or ticker like 'KX%TOTAL-%')"):
        p = parse(r["ticker"])
        if p and r["bid"] is not None and r["ask"] is not None and 0 <= r["bid"] <= r["ask"] <= 1:
            key, strike = p
            ladders[key][strike].setdefault(int(r["ts"] // 60), (r["ts"], r["bid"], r["ask"]))
    return ladders


def scan(ladders, pair_secs, n):
    pairs = 0
    viol = []                       # (net cents, key, lo, hi, minute)
    for key, strikes in ladders.items():
        order = sorted(strikes)
        for lo, hi in zip(order, order[1:]):
            for minute, (ts_lo, _b, ask_lo) in strikes[lo].items():
                row_hi = strikes[hi].get(minute)
                if row_hi is None or abs(row_hi[0] - ts_lo) > pair_secs:
                    continue
                pairs += 1
                net = net_lock(ask_lo, row_hi[1], n)
                if net > 0:
                    viol.append((net, key, lo, hi, minute))
    return pairs, viol


def runs(viol):
    """Lengths in minutes of unbroken streaks of violating minutes per neighbouring pair."""
    by = defaultdict(list)
    for _net, key, lo, hi, minute in viol:
        by[(key, lo, hi)].append(minute)
    out = []
    for mins in by.values():
        mins.sort()
        run = 1
        for a, b in zip(mins, mins[1:]):
            if b - a == 1:
                run += 1
            else:
                out.append(run)
                run = 1
        out.append(run)
    return out


def verdict(pairs, viol):
    if pairs < MIN_PAIRS:
        return "INCONCLUSIVE"
    return "NONE_SEEN" if not viol else "LOCKS_SEEN"


def run(path, pair_secs=PAIR_SECS, n=R.FEE_ORDER_N):
    db, cleanup, note = R.open_copy(path)
    try:
        miss = [t for t in ("price_path",) if t not in R.tables(db)]
        if miss:
            return {"error": "history file has no price_path table", "verdict": "INCONCLUSIVE"}
        ladders = load_ladders(db)
        pairs, viol = scan(ladders, pair_secs, n)
    finally:
        cleanup()
    nets = sorted(v[0] for v in viol)
    rl = runs(viol)
    games = {(v[1][0], v[1][1]) for v in viol}
    return {
        "source": note, "ladders": len(ladders), "pairs_compared": pairs, "locks_seen": len(viol),
        "distinct_pair_games": len(games), "longest_run_mins": max(rl) if rl else 0,
        "median_run_mins": R.quantile(sorted(rl), 0.5) if rl else 0,
        "net_cents_median": R.quantile(nets, 0.5) if nets else None, "net_cents_max": nets[-1] if nets else None,
        "verdict": verdict(pairs, viol),
        "assumptions": {"pair_secs": pair_secs, "fee": f"{R.FEE_RATE:g} x p x (1-p) per contract, order of {n} rounded up",
                        "caveats": "rows are about a minute apart; size at the touch unknown; legging risk; fee schedule unconfirmed"},
    }


def render(res):
    if res.get("error"):
        return f"ladder_arb_report: {res['error']}\nRESULT ladder_verdict: INCONCLUSIVE\n"
    a = res["assumptions"]
    lines = ["Ladder consistency report (read-only, offline, cents and counts only)", f"source: {res['source']}",
             f"ladders: {res['ladders']}  neighbouring strike pairs compared: {res['pairs_compared']}",
             f"locks seen (net of fees, above zero): {res['locks_seen']} across {res['distinct_pair_games']} game ladders",
             f"longest streak: {res['longest_run_mins']} min  median streak: {res['median_run_mins']} min",
             f"net lock cents per contract: median {res['net_cents_median']}  max {res['net_cents_max']}",
             f"assumptions: pairs within {a['pair_secs']}s; fee {a['fee']}", f"caveats: {a['caveats']}",
             "A count of locks is a ceiling on what was available, not a profit estimate. Nothing here trades.",
             f"RESULT ladder_counts: pairs={res['pairs_compared']} locks={res['locks_seen']} games={res['distinct_pair_games']} "
             f"longest_run_mins={res['longest_run_mins']}",
             f"RESULT ladder_verdict: {res['verdict']}"]
    return "\n".join(lines) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--db", required=True)
    ap.add_argument("--pair-secs", type=float, default=PAIR_SECS)
    ap.add_argument("--n", type=int, default=R.FEE_ORDER_N)
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--out")
    a = ap.parse_args(argv)
    try:
        res = run(a.db, a.pair_secs, a.n)
    except FileNotFoundError as e:
        print(f"ladder_arb_report: {e}")
        return 2
    txt = json.dumps(res, indent=2) + "\n" if a.json else render(res)
    if a.out:
        Path(a.out).write_text(txt)
    sys.stdout.write(txt)
    return 0


if __name__ == "__main__":
    sys.exit(main())
