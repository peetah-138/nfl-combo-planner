#!/usr/bin/env python3
"""Combo live-posterior shadow report (MEASURE ONLY). READ-ONLY and offline: it opens a private read-only copy of the history file (resting_bid_replay's
`open_copy`), makes no network call, places no order, never imports the engine, changes no setting; nothing in the app reads it.

    python3 tools/combo_post_report.py --db ~/combowatch/combo_history.db [--boot 2000] [--seed 1] [--out FILE]

Question: the combo exit bar (EXIT_Q_MIN) judges a combo on a chance built from each game's market price; a single already uses a live posterior. Each
cycle the engine wrote, for every open combo with a game in play, what the fixed bar said (hold / sell) beside what the same exit rule WOULD say if the
combo's chance came from the live per-leg posteriors (table `combo_post`, written by `cps_record`). This report says how often the two agree, and for the
cases where they disagree whether the posterior's call turned out better than the bar's.

  * agreement rate = share of recorded rows (a new row only when the pair of answers changes, else every 2 minutes per combo) where both said the same.
    Rows the shadow skipped (rough combo, no live posterior) are counted apart and never enter the rate.
  * a disagreement observation = the FIRST row per combo and direction where the answers differ (so one combo is never counted many times):
      A  posterior would SELL, the bar HELD     edge = sale_c - hold_c      (selling then, instead of holding to the end)
      B  posterior would HOLD, the bar SOLD     edge = hold_c - sale_c
    sale_c = what a sale would have brought, in cents of a $1 payout (the real offer when there was one, else the steady estimate), before the sale fee;
    hold_c = 100 if the combo won, 0 if it lost. Only settled combos count (a cashed-out combo counts once its own picks have finished). A positive edge
    means the posterior's call was the better one.
  * lower bound = one-sided 95% lower bound of the mean edge: the 5th percentile of a bootstrap that resamples whole DAYS (combos of one day share games);
    under 3 days it is not computed.

Verdict line: READY only when there are at least MIN_N disagreement observations over at least MIN_DAYS days and the lower bound of the overall mean edge
is above zero; otherwise KEEP MEASURING. READY justifies a forward trial behind its own gate, never a trade. Output is counts, rates and cents only: no
ticker, no game name, no balance.
"""
import argparse
import importlib.util
import json
import random
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("resting_bid_replay_for_combo_post", HERE / "resting_bid_replay.py")
R = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(R)

MIN_N, MIN_DAYS, MIN_BOOT_DAYS = 30, 5, 3
COLS = ["ts", "ticker", "day", "fix_sell", "post_sell", "sale_c", "outcome", "skip"]


def observations(rows):
    """PURE. rows = (ts, ticker, day, fix_sell, post_sell, sale_c, outcome) with a posterior (no skip), any order.
    -> [(direction 'A'|'B', day, edge_cents)] for the first disagreement per combo and direction, settled combos only; plus the count of unsettled ones."""
    seen, out, open_n = set(), [], 0
    for ts, t, day, fx, ps, sale, outc in sorted(rows, key=lambda r: (r[0], r[1])):
        if fx is None or ps is None or fx == ps:
            continue
        direction = "A" if ps == 1 else "B"
        if (t, direction) in seen:
            continue
        seen.add((t, direction))
        if outc not in ("won", "lost") or sale is None:
            open_n += 1
            continue
        hold = 100.0 if outc == "won" else 0.0
        out.append((direction, day, (sale - hold) if direction == "A" else (hold - sale)))
    return out, open_n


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


def cell(obs, boot, seed):
    if not obs:
        return {"n": 0, "days": 0, "mean_edge_cents": None, "lcb95_cents": None, "better": None}
    by_day = {}
    for _, day, e in obs:
        d = by_day.setdefault(day, [0.0, 0])
        d[0] += e
        d[1] += 1
    return {"n": len(obs), "days": len(by_day), "mean_edge_cents": round(sum(e for *_, e in obs) / len(obs), 3),
            "lcb95_cents": lcb95(by_day, boot, seed), "better": sum(1 for *_, e in obs if e > 0)}


def verdict(overall):
    """PURE. ('READY' | 'KEEP MEASURING', plain reason)."""
    n, days, low = overall["n"], overall["days"], overall["lcb95_cents"]
    if n >= MIN_N and days >= MIN_DAYS and low is not None and low > 0:
        return "READY", f"{n} settled disagreements over {days} days and the lower bound {low:+.2f}c is above zero"
    why = []
    if n < MIN_N:
        why.append(f"{n} of {MIN_N} settled disagreements")
    if days < MIN_DAYS:
        why.append(f"{days} of {MIN_DAYS} days")
    if low is None:
        why.append("no lower bound yet")
    elif low <= 0:
        why.append(f"lower bound {low:+.2f}c is not above zero")
    return "KEEP MEASURING", "; ".join(why)


def summarize(rows, skips, boot=1000, seed=1):
    """rows: posterior rows (see `observations`) plus a trailing sold flag is not needed. skips: {reason: count}."""
    obs, open_n = observations(rows)
    agree = sum(1 for r in rows if r[3] is not None and r[4] is not None and r[3] == r[4])
    total = sum(1 for r in rows if r[3] is not None and r[4] is not None)
    out = {"rows_with_posterior": total, "agreement_rate": round(agree / total, 4) if total else None,
           "skipped_rows": dict(sorted(skips.items())), "disagreements_unsettled": open_n,
           "A_posterior_sells_bar_holds": cell([o for o in obs if o[0] == "A"], boot, seed),
           "B_posterior_holds_bar_sells": cell([o for o in obs if o[0] == "B"], boot, seed),
           "overall": cell(obs, boot, seed)}
    out["verdict"], out["reason"] = verdict(out["overall"])
    return out


def load(db):
    """((posterior rows, skip counts), note). A missing table or column gives a plain reason instead of a traceback."""
    why = R.need(db, "combo_post", COLS)
    if why:
        return ([], {}), why
    rows, skips = [], {}
    for r in db.execute("select ts, ticker, day, fix_sell, post_sell, sale_c, outcome, skip from combo_post"):
        if r[7]:
            skips[r[7]] = skips.get(r[7], 0) + 1
        else:
            rows.append(tuple(r[:7]))
    return (rows, skips), None


def run(path, boot=1000, seed=1, out=None):
    """(exit code, summary). Prints the report. 0 for a usable-or-degraded file; 2 if unreadable."""
    try:
        db, cleanup, note = R.open_copy(path)
    except (FileNotFoundError, R.sqlite3.Error) as e:
        print("combo_post_report: cannot open the history file: " + str(e))
        return 2, {}
    try:
        (rows, skips), why = load(db)
        summary = {"data_quality": {"source": note, "combo_post": ("MISSING: " + why) if why else "ok"}}
        summary.update(summarize(rows, skips, boot, seed))
        summary["assumptions"] = {"edge": "cents of a $1 payout: sale_c (real offer else steady estimate, before the sale fee) against 100 if the combo won, 0 if it lost",
                                  "unit": "the first disagreement per combo and direction; settled combos only",
                                  "lower_bound": "5th percentile of a day-resampling bootstrap of the mean edge (one-sided 95%)",
                                  "verdict": f"READY needs n>={MIN_N}, days>={MIN_DAYS} and lower bound above 0; descriptive only, never a trade signal"}
        text = json.dumps(summary, indent=2, default=str)
        print(text)
        o = summary["overall"]
        print("RESULT combo_post agreement=%s rows=%d disagreements=%d days=%d mean=%s lcb95=%s" % (
            "n/a" if summary["agreement_rate"] is None else "%.1f%%" % (100 * summary["agreement_rate"]), summary["rows_with_posterior"], o["n"], o["days"],
            "n/a" if o["mean_edge_cents"] is None else "%+.2fc" % o["mean_edge_cents"], "n/a" if o["lcb95_cents"] is None else "%+.2fc" % o["lcb95_cents"]))
        print("%s (%s)" % (summary["verdict"], summary["reason"]))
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
    ap.add_argument("--out", default=None, help="also write the report to this file")
    a = ap.parse_args(argv)
    path = a.db
    if not path:
        for c in (HERE.parent / "combo_history.db", HERE / "combo_history.db", Path.home() / "combowatch" / "combo_history.db"):
            if c.is_file():
                path = str(c)
                break
    if not path:
        print("combo_post_report: no history file found; pass --db FILE (a copy of combo_history.db)")
        return 2
    return run(path, a.boot, a.seed, a.out)[0]


if __name__ == "__main__":
    sys.exit(main())
