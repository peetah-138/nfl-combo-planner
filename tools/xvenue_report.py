#!/usr/bin/env python3
"""Read-only report on the cross-venue price log (`xvenue`, written by the record-only recorder, issue #1308).

    python3 tools/xvenue_report.py --db ~/combowatch/combo_history.db [--slip 0.01] [--max-gap 900] [--min-games 60]

Opens the history file read-only (`mode=ro`), changes nothing, makes no network request, imports nothing from the engine.
Prices are fractions of 1; no account amounts and no dollar figures anywhere.

Each row is one team in one game at one moment: Kalshi's real bid / ask / mid beside ONE other venue's implied price
(venue = polymarket, sportsbook or sharp). For every venue, split before the game (pre) and in play (live):

  LEAD / LAG   consecutive samples of the same ticker, at most --max-gap seconds apart.
               other_leads  = correlation of (other mid - Kalshi mid) now with Kalshi's mid change to the next sample, plus
                              how often the sign of the gap matches the sign of that move (hit rate; chance is 50%).
               kalshi_leads = the same the other way round (does Kalshi's gap now predict the OTHER venue's next move).
               Both are positive when prices are noisy and mean-revert, so compare the two: only a clear
               other_leads > kalshi_leads is a lead. Sampling is minutes apart, so this cannot see second-level leads.
  CALIBRATION  Brier score of Kalshi's mid and of the other venue's mid against the final result, on the SAME rows (settled
               games only), the difference with a 95% game-resampled range, and a 5-bucket calibration table.
  TRADE TEST   after fees, out of sample. Buy YES at Kalshi's ask when (other mid - ask) beats the taker fee + --slip, or NO at
               1 - bid when (bid - other mid) does. One trade per ticker (its first signal). The gap threshold is picked on
               the OLDEST 70% of games and applied unchanged to the NEWEST 30%, with a 95% game-resampled range.

VERDICT  CANDIDATE only if, for a venue, the out-of-sample range is above zero on 30+ games AND the venue's Brier is better
         than Kalshi's with its range below zero. NO_EDGE when there is enough settled data (--min-games) and that is not met.
         COLLECTING otherwise. The likeliest honest answer is NO_EDGE: Kalshi's own mid currently beats our models, and prior
         work on Polymarket found no gap beyond fees. A CANDIDATE is a reason to look harder, never a setting change.

CAVEATS: sportsbook and sharp prices come from the app's cached snapshot (age unknown, pre-game only), so only Polymarket
rows can say anything about lead/lag. Rows of one game are correlated: count GAMES. No depth, fill or latency is modelled.
"""
import argparse
import math
import os
import random
import sqlite3
import sys

FEE_RATE = 0.07            # keep equal to the engine's FEE_RATE (a test pins single_fee(p) == fee(p))
VENUES = ("polymarket", "sportsbook", "sharp")
THRESHOLDS = (0.02, 0.03, 0.05, 0.08)
BOOT = 1000
COLS = "ts, league, event, ticker, venue, k_bid, k_ask, k_mid, o_mid, live, mins, result"


def fee(p):
    """Kalshi taker fee per contract at price p (fraction), the engine's `single_fee` without per-order rounding."""
    return FEE_RATE * p * (1.0 - p)


def load(db_path):
    con = sqlite3.connect("file:" + os.path.abspath(os.path.expanduser(db_path)) + "?mode=ro", uri=True)
    try:
        cur = con.execute(f"select {COLS} from xvenue where k_mid is not null and o_mid is not null order by ticker, ts")
        return cur.fetchall()
    finally:
        con.close()


def corr(xs, ys):
    n = len(xs)
    if n < 3:
        return None
    mx, my = sum(xs) / n, sum(ys) / n
    sx = math.sqrt(sum((x - mx) ** 2 for x in xs))
    sy = math.sqrt(sum((y - my) ** 2 for y in ys))
    if sx == 0 or sy == 0:
        return None
    return sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / (sx * sy)


def sign(x, eps=1e-9):
    return 1 if x > eps else -1 if x < -eps else 0


def lead_lag(rows, max_gap=900, min_gap=0.01):
    """rows: tuples as in COLS for ONE venue and ONE regime. Returns a dict of pair counts, correlations and hit rates."""
    by = {}
    for r in rows:
        by.setdefault(r[3], []).append(r)
    gx, dk, ko, do = [], [], [], []
    for series in by.values():
        series.sort(key=lambda r: r[0])
        for a, b in zip(series, series[1:]):
            if not 0 < b[0] - a[0] <= max_gap:
                continue
            gx.append(a[8] - a[7])
            dk.append(b[7] - a[7])
            ko.append(a[7] - a[8])
            do.append(b[8] - a[8])
    hits = tot = hits2 = tot2 = 0
    for g, d, k, o in zip(gx, dk, ko, do):
        if abs(g) >= min_gap and sign(d):
            tot += 1
            hits += sign(g) == sign(d)
        if abs(k) >= min_gap and sign(o):
            tot2 += 1
            hits2 += sign(k) == sign(o)
    return {"pairs": len(gx), "other_leads": corr(gx, dk), "kalshi_leads": corr(ko, do),
            "hit_other": hits / tot if tot else None, "n_other": tot,
            "hit_kalshi": hits2 / tot2 if tot2 else None, "n_kalshi": tot2}


def settled(rows):
    return [r for r in rows if r[11] in (0, 1)]


def boot_ci(per_game, seed=7, n=BOOT):
    """95% range of the mean of per-game values, resampling games. (None, None) under 5 games."""
    vals = list(per_game)
    if len(vals) < 5:
        return None, None
    rng = random.Random(seed)
    means = sorted(sum(rng.choice(vals) for _ in vals) / len(vals) for _ in range(n))
    return means[int(0.025 * n)], means[int(0.975 * n) - 1]


def brier(rows):
    """Mean Brier of Kalshi's mid and the other mid on settled rows, and the per-game mean of (other - Kalshi) Brier."""
    rs = settled(rows)
    if not rs:
        return None
    bk = sum((r[7] - r[11]) ** 2 for r in rs) / len(rs)
    bo = sum((r[8] - r[11]) ** 2 for r in rs) / len(rs)
    games = {}
    for r in rs:
        games.setdefault(r[2], []).append((r[8] - r[11]) ** 2 - (r[7] - r[11]) ** 2)
    per_game = [sum(v) / len(v) for v in games.values()]
    lo, hi = boot_ci(per_game)
    return {"rows": len(rs), "games": len(games), "kalshi": bk, "other": bo, "diff": bo - bk, "lo": lo, "hi": hi}


def calibration(rows, bins=5):
    rs = settled(rows)
    out = []
    for i in range(bins):
        a, b = i / bins, (i + 1) / bins
        k = [r for r in rs if a <= r[7] < b or (i == bins - 1 and r[7] == 1)]
        o = [r for r in rs if a <= r[8] < b or (i == bins - 1 and r[8] == 1)]
        out.append({"lo": a, "hi": b,
                    "k_n": len(k), "k_pred": sum(r[7] for r in k) / len(k) if k else None,
                    "k_real": sum(r[11] for r in k) / len(k) if k else None,
                    "o_n": len(o), "o_pred": sum(r[8] for r in o) / len(o) if o else None,
                    "o_real": sum(r[11] for r in o) / len(o) if o else None})
    return out


def trade(r, thr, slip):
    """Profit per contract after fee for one settled row at gap threshold `thr`, or None when no signal.
    YES at the ask when other - ask > fee + slip + thr; NO at 1 - bid when bid - other > fee + slip + thr."""
    bid, ask, om, res = r[5], r[6], r[8], r[11]
    if ask is not None and 0 < ask < 1 and om - ask > fee(ask) + slip + thr:
        return res - ask - fee(ask)
    if bid is not None and 0 < bid < 1 and bid - om > fee(1 - bid) + slip + thr:
        return (1 - res) - (1 - bid) - fee(1 - bid)
    return None


def first_trades(rows, thr, slip):
    """{ticker: (event, first ts, profit)}: the first signalling settled row per ticker."""
    out = {}
    for r in sorted(settled(rows), key=lambda r: r[0]):
        if r[3] in out:
            continue
        p = trade(r, thr, slip)
        if p is not None:
            out[r[3]] = (r[2], r[0], p)
    return out


def per_game_profit(tr):
    g = {}
    for ev, _, p in tr.values():
        g.setdefault(ev, []).append(p)
    return {ev: sum(v) / len(v) for ev, v in g.items()}


def oos_trade_test(rows, slip=0.01, split=0.7):
    """Pick the threshold on the oldest `split` of games, apply it to the newest. None when under 10 settled games."""
    rs = settled(rows)
    first = {}
    for r in rs:
        first[r[2]] = min(first.get(r[2], r[0]), r[0])
    order = sorted(first, key=first.get)
    if len(order) < 10:
        return None
    cut = max(1, min(len(order) - 1, int(len(order) * split)))
    old, new = set(order[:cut]), set(order[cut:])
    train = [r for r in rs if r[2] in old]
    test = [r for r in rs if r[2] in new]
    best = None
    for thr in THRESHOLDS:
        pg = per_game_profit(first_trades(train, thr, slip))
        if len(pg) < 3:
            continue
        m = sum(pg.values()) / len(pg)
        if best is None or m > best[1]:
            best = (thr, m, len(pg))
    if best is None:
        return {"thr": None, "train_games": len(old), "test_games": len(new), "train_mean": None, "n": 0, "mean": None,
                "lo": None, "hi": None}
    pg = per_game_profit(first_trades(test, best[0], slip))
    lo, hi = boot_ci(pg.values())
    return {"thr": best[0], "train_games": len(old), "test_games": len(new), "train_mean": best[1], "train_n": best[2],
            "n": len(pg), "mean": sum(pg.values()) / len(pg) if pg else None, "lo": lo, "hi": hi}


def verdict(venue_stats, min_games=60):
    """One line per the module docstring. venue_stats: {venue: {"games": settled games, "brier": ..., "oos": ...}}."""
    cands, enough = [], False
    for v, st in venue_stats.items():
        if st["games"] >= min_games:
            enough = True
        b, o = st.get("brier"), st.get("oos")
        if b and o and b["hi"] is not None and b["hi"] < 0 and o["lo"] is not None and o["lo"] > 0 and o["n"] >= 30:
            cands.append(v)
    if cands:
        return ("CANDIDATE: " + ", ".join(cands) + " beat Kalshi's mid on calibration and made money after fees out of sample. "
                "Treat it as a reason to look harder (more games, other seasons), not as a setting change.")
    if enough:
        return ("NO_EDGE: no other venue beat Kalshi's mid after fees out of sample, and none was better calibrated with a range "
                "that excludes zero. Kalshi's own mid remains the number to beat; nothing here justifies a change.")
    return (f"COLLECTING: fewer than {min_games} settled games for every venue so far, so there is no verdict yet. "
            "Kalshi's own mid currently beats our models; expect NO_EDGE unless the data says otherwise.")


def analyse(rows, slip=0.01, max_gap=900, min_games=60):
    out = {"rows": len(rows), "venues": {}}
    stats = {}
    for v in VENUES:
        vr = [r for r in rows if r[4] == v]
        d = {"rows": len(vr), "games": len({r[2] for r in vr}), "settled_games": len({r[2] for r in settled(vr)})}
        d["pre"] = lead_lag([r for r in vr if not r[9]], max_gap)
        d["live"] = lead_lag([r for r in vr if r[9]], max_gap)
        d["gap_mean"] = sum(r[8] - r[7] for r in vr) / len(vr) if vr else None
        d["gap_abs"] = sum(abs(r[8] - r[7]) for r in vr) / len(vr) if vr else None
        d["brier"] = brier(vr)
        d["calib"] = calibration(vr)
        d["oos"] = oos_trade_test(vr, slip)
        out["venues"][v] = d
        stats[v] = {"games": d["settled_games"], "brier": d["brier"], "oos": d["oos"]}
    out["verdict"] = verdict(stats, min_games)
    return out


def f(x, nd=3, pct_=False):
    if x is None:
        return "n/a"
    return f"{x * 100:.1f}%" if pct_ else f"{x:+.{nd}f}"


def render(a):
    lines = [f"Cross-venue report: {a['rows']} rows", ""]
    for v, d in a["venues"].items():
        lines.append(f"== {v}: {d['rows']} rows, {d['games']} games ({d['settled_games']} settled)")
        if not d["rows"]:
            lines.append("   no rows yet")
            continue
        lines.append(f"   gap (other - Kalshi mid): mean {f(d['gap_mean'], 4)}  mean |gap| {f(d['gap_abs'], 4)}")
        for reg in ("pre", "live"):
            ll = d[reg]
            lines.append(f"   lead/lag {reg}: {ll['pairs']} pairs; other leads corr {f(ll['other_leads'])} hit {f(ll['hit_other'], pct_=True)}"
                         f" (n {ll['n_other']}); Kalshi leads corr {f(ll['kalshi_leads'])} hit {f(ll['hit_kalshi'], pct_=True)} (n {ll['n_kalshi']})")
        b = d["brier"]
        if b:
            lines.append(f"   Brier on {b['games']} settled games: Kalshi {b['kalshi']:.4f}  {v} {b['other']:.4f}  "
                         f"diff {b['diff']:+.4f} (95% {f(b['lo'], 4)} to {f(b['hi'], 4)}; negative = {v} better)")
            for c in d["calib"]:
                if c["k_n"] or c["o_n"]:
                    lines.append(f"     {c['lo']:.1f}-{c['hi']:.1f}: Kalshi n {c['k_n']} said {f(c['k_pred'])} real {f(c['k_real'])}"
                                 f" | {v} n {c['o_n']} said {f(c['o_pred'])} real {f(c['o_real'])}")
        else:
            lines.append("   no settled games yet: no Brier, no trade test")
        o = d["oos"]
        if o:
            lines.append(f"   after-fee trade test: threshold {o['thr']} chosen on {o['train_games']} oldest games; "
                         f"newest {o['test_games']} games: {o['n']} traded, mean {f(o['mean'], 4)} per contract "
                         f"(95% {f(o['lo'], 4)} to {f(o['hi'], 4)})")
    lines += ["", "VERDICT: " + a["verdict"]]
    return "\n".join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--db", required=True)
    ap.add_argument("--slip", type=float, default=0.01)
    ap.add_argument("--max-gap", type=int, default=900)
    ap.add_argument("--min-games", type=int, default=60)
    args = ap.parse_args(argv)
    try:
        rows = load(args.db)
    except sqlite3.Error as err:
        print(f"cannot read the xvenue table: {err}")
        return 1
    print(render(analyse(rows, args.slip, args.max_gap, args.min_games)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
