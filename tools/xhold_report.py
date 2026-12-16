#!/usr/bin/env python3
"""Extreme-price hold-to-settlement shadow report (profit research, MEASURE ONLY). READ-ONLY and offline: it opens a private read-only copy of the history
file (resting_bid_replay's `open_copy`), makes no network call, places no order, never imports the engine, changes no setting; nothing in the app reads it.

    python3 tools/xhold_report.py --db ~/combowatch/combo_history.db [--boot 2000] [--seed 1] [--cells-out FILE] [--out FILE]

Question (design note on PR #1338, idea 1): for every market the broad recorder (`bp_mkt` / `bp_path`) saw with a settled result, would BUYING the extreme
contract and HOLDING it to settlement have paid after the one fee leg (settlement is free)?

  * a "bet" = the FIRST recorded row where the contract that would be bought costs 90-98 cents (band `fav`: the near-certain side) or 2-10 cents (band `long`:
    the longshot side); YES is bought at the ask, NO at 1 - the YES bid. One bet per market, side and band. Buying NO at 90-98 is the same payoff as selling
    the 2-10 cent YES longshot, so "sell the longshot" is the `fav` / `no` cell.
  * net cents per contract = 100 x (it won) - its price in cents - the taker fee on a 10-contract order rounded up (`fee_per_contract(p, 10)`).
  * only resolver labels count (`rs` 1-4); the price-implied label (`rs` 9) is circular in exactly these price bands and is left out. Combos (KXMVE) too.
  * cells per (league, bet kind, band, side), plus roll-ups per (band, side) and per (league, band, side). Each shows n, wins, the win rate against the average price
    paid, mean net cents, and the ONE-SIDED 95% LOWER BOUND of the mean (5th percentile of a bootstrap that resamples whole entry DAYS, since markets of one
    day move together; under 3 days the lower bound is not computed).

Verdict per cell (descriptive, never gated here; the project's evidence gate still decides): CANDIDATE only when n >= MIN_N, days >= MIN_DAYS and the
lower bound is above zero (a CANDIDATE justifies a forward shadow, never a trade); NO EDGE when the mean is not above zero; else INCONCLUSIVE.

`--cells-out FILE` writes the same cells in the pool's account-free shadow format (counts and cents only; the engine's own upload goes through `sp_export`).
Output is cents and counts only: no ticker, no game name, no dollar balance.
"""
import argparse
import importlib.util
import json
import random
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("resting_bid_replay_for_xhold", HERE / "resting_bid_replay.py")
R = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(R)

BP_SCALE = 1000                    # bp_path stores price x 1000 (the engine's BP_SCALE)
BANDS = {"fav": (90, 98), "long": (2, 10)}
MIN_N, MIN_DAYS, MIN_BOOT_DAYS = 100, 10, 3
Z95 = 1.645
LABELS = (1, 2, 3, 4)              # resolver labels; rs 9 (price-implied) is excluded


def fee_c(p):
    """Cents per contract: the taker fee on a 10-contract order, rounded up to the cent."""
    return R.fee_per_contract(p, 10) * 100


def select_bets(rows):
    """PURE. rows = (m, league, cat, result, ts, bid, ask) ordered by (m, ts), bid/ask in tenths of a cent. -> [(league, cat, band, side, day, net_cents, won, price_cents)]."""
    seen, out = set(), []
    for m, lg, cat, res, ts, bid, ask in rows:
        if res not in (0, 1) or not bid or not ask or bid <= 0 or ask < bid or ask >= BP_SCALE:
            continue
        for side, price, won in (("yes", ask / BP_SCALE, res == 1), ("no", 1 - bid / BP_SCALE, res == 0)):
            c = int(round(price * 100))
            for band, (lo, hi) in BANDS.items():
                if lo <= c <= hi and (m, side, band) not in seen:
                    seen.add((m, side, band))
                    out.append((str(lg or "other").lower(), str(cat or "other").lower(), band, side, int(ts // 86400),
                                100.0 * won - 100.0 * price - fee_c(price), bool(won), 100.0 * price))
    return out


def lcb95(by_day, boot, seed):
    """One-sided 95% lower bound of the mean (5th percentile of a day-resampling bootstrap). by_day: {day: [sum, n]}. None under MIN_BOOT_DAYS days."""
    days = list(by_day.values())
    if len(days) < MIN_BOOT_DAYS or boot < 50:
        return None
    rng = random.Random(seed)
    means = []
    for _ in range(boot):
        s = n = 0.0
        for d in rng.choices(days, k=len(days)):
            s += d[0]
            n += d[1]
        if n:
            means.append(s / n)
    return round(R.quantile(means, 0.05), 3) if len(means) >= 50 else None


def cell(bets, boot, seed):
    n = len(bets)
    by_day = {}
    for b in bets:
        d = by_day.setdefault(b[4], [0.0, 0])
        d[0] += b[5]
        d[1] += 1
    mean = sum(b[5] for b in bets) / n
    wins = sum(1 for b in bets if b[6])
    low = lcb95(by_day, boot, seed)
    if n >= MIN_N and len(by_day) >= MIN_DAYS and low is not None and low > 0:
        v = "CANDIDATE"
    elif mean <= 0:
        v = "NO EDGE"
    else:
        v = "INCONCLUSIVE"
    return {"n": n, "wins": wins, "days": len(by_day), "win_rate": round(wins / n, 4), "mean_net_cents": round(mean, 3), "lcb95_cents": low,
            "sum_c": round(sum(b[5] for b in bets), 3), "sum_c2": round(sum(b[5] ** 2 for b in bets), 3), "avg_price_cents": round(sum(b[7] for b in bets) / n, 2), "verdict": v}


def summarize(bets, boot=1000, seed=1):
    groups = {"cells": {}, "by_band_side": {}, "by_league_band_side": {}}
    keyed = {"cells": lambda b: (b[0], b[1], b[2], b[3]), "by_band_side": lambda b: ("all", "all", b[2], b[3]),
             "by_league_band_side": lambda b: (b[0], "all", b[2], b[3])}
    for name, kf in keyed.items():
        g = {}
        for b in bets:
            g.setdefault(kf(b), []).append(b)
        for k, v in sorted(g.items()):
            c = cell(v, boot, seed)
            groups[name]["/".join(k)] = c
    return groups


def load_rows(db):
    """(rows, note). Candidate rows from the history copy; a missing table or column gives a plain reason instead of a traceback."""
    why = R.need(db, "bp_mkt", ["id", "ticker", "sp", "kind", "result", "rs"]) or R.need(db, "bp_path", ["ts", "m", "bid", "ask"])
    if why:
        return [], why
    q = ("select k.id m, k.sp lg, k.kind cat, k.result res, p.ts ts, p.bid bid, p.ask ask from bp_mkt k join bp_path p on p.m = k.id "
         "where k.result is not null and k.rs in (%s) and k.ticker not like 'KXMVE%%' and p.bid > 0 and p.ask >= p.bid "
         "order by k.id, p.ts" % ",".join(str(x) for x in LABELS))
    return [(r["m"], r["lg"], r["cat"], r["res"], r["ts"], r["bid"], r["ask"]) for r in db.execute(q)], None


def run(path, boot=1000, seed=1, cells_out=None, out=None):
    """(exit code, summary). Prints the report. 0 for a usable-or-degraded file; 2 if unreadable."""
    try:
        db, cleanup, note = R.open_copy(path)
    except (FileNotFoundError, R.sqlite3.Error) as e:
        print("xhold_report: cannot open the history file: " + str(e))
        return 2, {}
    try:
        rows, why = load_rows(db)
        bets = select_bets(rows)
        summary = {"data_quality": {"source": note, "markets_with_rows": len({r[0] for r in rows}), "bets": len(bets),
                                    "labels_used": "resolver labels rs 1-4 only; price-implied rs 9 and combos excluded"}}
        if why:
            summary["data_quality"]["bp_tables"] = "MISSING: " + why
        summary.update(summarize(bets, boot, seed) if bets else {"cells": {}, "by_band_side": {}, "by_league_band_side": {}})
        summary["assumptions"] = {"entry": "first recorded row with the bought contract at 90-98c (fav) or 2-10c (long); YES at the ask, NO at 1 - YES bid",
                                  "fee": "taker formula on a 10-contract order rounded up, one leg only (settlement is free)",
                                  "lower_bound": "5th percentile of a day-resampling bootstrap of the mean net cents per contract (one-sided 95%)",
                                  "verdict": f"CANDIDATE needs n>={MIN_N}, days>={MIN_DAYS} and lower bound above 0; descriptive only, never a trade signal"}
        text = json.dumps(summary, indent=2, default=str)
        print(text)
        for name in ("by_band_side", "cells"):
            for k, c in summary[name].items():
                print("RESULT xhold_%s %s n=%d days=%d win=%.1f%% mean=%+.2fc lcb95=%s %s" % (
                    name[:-1] if name == "cells" else "roll", k, c["n"], c["days"], 100 * c["win_rate"], c["mean_net_cents"],
                    "n/a" if c["lcb95_cents"] is None else "%+.2fc" % c["lcb95_cents"], c["verdict"]))
        if cells_out:
            Path(cells_out).write_text(json.dumps([
                {"league": k.split("/")[0], "cat": k.split("/")[1], "band": k.split("/")[2], "side": k.split("/")[3], "n": c["n"], "wins": c["wins"],
                 "days": c["days"], "sum_c": c["sum_c"], "sum_c2": c["sum_c2"]} for k, c in summary["cells"].items()], indent=1))
        if out:
            Path(out).write_text(text + "\n")
        return 0, summary
    finally:
        cleanup()


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--db", default=None, help="history file (a copy; default: combo_history.db next to the repo, then ~/combowatch)")
    ap.add_argument("--boot", type=int, default=1000, help="bootstrap rounds (default 1000)")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--cells-out", default=None, help="write the per-cell counts and sums (pool shadow format, no suppression) to this file")
    ap.add_argument("--out", default=None, help="also write the report to this file")
    a = ap.parse_args(argv)
    path = a.db
    if not path:
        for c in (HERE.parent / "combo_history.db", HERE / "combo_history.db", Path.home() / "combowatch" / "combo_history.db"):
            if c.is_file():
                path = str(c)
                break
    if not path:
        print("xhold_report: no history file found; pass --db FILE (a copy of combo_history.db)")
        return 2
    return run(path, a.boot, a.seed, a.cells_out, a.out)[0]


if __name__ == "__main__":
    sys.exit(main())
