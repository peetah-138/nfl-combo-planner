#!/usr/bin/env python3
"""Maker drift report (profit research, shadow only). READ-ONLY and offline: it reuses resting_bid_replay's private
read-only copy of the history file (source opened with Path.as_uri() + mode=ro), makes no network call, places no order,
never imports the engine and changes no live behavior. Run it on a COPY of combo_history.db:

    python3 tools/maker_drift_report.py --db ~/combowatch/combo_history.db [--cents 1] [--window-mins 180] [--boot 1000] [--json]

Question left open by resting_bid_replay: for each replayed resting-bid FILL, where did the price go in the 5, 15 and 60
minutes after the fill (adverse-selection drift, the "markout")? And net of fees, is a resting fill really better than
paying the ask at the moment of the buy?

Per fill (single / spread / total buys only, never combos; same fill rule as resting_bid_replay):
  rest markout(h)  = mid(fill + h) - our bid          (mid = (bid+ask)/2 from the first price_path row at or after the target)
  taker markout(h) = mid(buy + h)  - the ask at buy   (what taking the ask at the moment of the buy would have done)
  edge(h)          = rest markout - maker fee  -  (taker markout - taker fee), in cents per contract
A positive edge means resting beat taking. Drift is positive when the price moved in our favour (a long YES buy).

ASSUMPTIONS (printed in the report): the taker fee is FEE_RATE x p x (1-p) per contract, order rounded up for a typical order
of FEE_ORDER_N contracts. The maker fee is the OBSERVED ratio from past real resting fills when there are enough, else the
same as a taker (cautious); a quarter-fee sensitivity is shown. Kalshi's maker fee schedule is unconfirmed.

Gate (headline horizon 15 minutes, whole games resampled): PROVE if mean edge >= PROVE_CENTS and the bootstrap low end is
above zero; KILL if the whole range is below zero; otherwise INCONCLUSIVE. Under MIN_FILLS filled bets it is always
INCONCLUSIVE. A PROVE means Pete may decide about widening maker_mode; nothing here changes anything by itself.

Maker-vs-taker per attempt (design note on PR #1338, idea 3's falsifier): `maker_vs_taker` turns the same fills into the number that matters for a
resting entry, cents per contract per ATTEMPTED buy = fill rate x mean 15-minute edge (a resting bid that never fills earns and costs nothing here: the
trade is simply not made), overall and per league, each with a one-sided 95% LOWER bound (fill rate x the bootstrap's 2.5% end; a deliberately cautious
stand-in for the 5th percentile). The falsifier line says STOP when the per-attempt mean is under 1 cent and its lower bound is under zero. The drift is
read from `price_path` (the recorded top of book: best bid and ask each minute). `real_resting_fills_drift_check` also shows the saving of the few real
resting fills against the ask at the time and the same-fee-ratio edge that implies (a real fill's own adverse selection is the drift columns beside it).

Output is cents and counts only: no ticker, no game name, no dollar balance.
"""
import argparse
import json
import re
import sys
import importlib.util
from pathlib import Path

HERE = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("resting_bid_replay_for_drift", HERE / "resting_bid_replay.py")
R = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(R)

HORIZONS = (5, 15, 60)         # minutes after the fill
HEADLINE = 15                  # the gated horizon
TOL_MINS = {5: 3, 15: 6, 60: 20}   # how late after the target a path row may be and still count
MIN_FILLS = 20                 # fewer filled replays than this: INCONCLUSIVE whatever the numbers say
MIN_SPLIT_N = 8                # a split group below this shows its mean but no range
PROVE_CENTS = R.PROVE_CENTS
SMALL_FILLED_N = R.SMALL_FILLED_N


def classify(ticker):
    """(league, bet type) from a Kalshi sports ticker such as KXNBAGAME-..., KXNFLSPREAD-..., KXNBATOTAL-..."""
    m = re.match(r"KX([A-Z0-9]+?)(GAME|SPREAD|TOTAL)(?:-|$)", ticker or "")
    if not m:
        return "other", "other"
    return m.group(1), {"GAME": "win", "SPREAD": "spread", "TOTAL": "total"}[m.group(2)]


def spread_bucket(width):
    c = round(width * 100)
    return "1c or less" if c <= 1 else "2c" if c == 2 else "3-4c" if c <= 4 else "5c or more"


def mid_after(rows, target, tol_s):
    """Mid of the first row with ts >= target and within tol_s of it, else None. rows: [(ts, bid, ask)] by ts."""
    for ts, bid, ask in rows:
        if ts >= target:
            return (bid + ask) / 2.0 if ts - target <= tol_s and bid is not None and ask is not None else None
    return None


def path_rows(db, ticker, start, end):
    return [(r["ts"], r["bid"], r["ask"]) for r in db.execute(
        "select ts, bid, ask from price_path where ticker=? and ts>=? and ts<=? and ask is not null "
        "and bid is not null order by ts", (ticker, start, end))]


def find_fills(db, buys, cents, through, window_s, kick_cache):
    """One dict per FILLED buy: bid, fill time, the spread at the fill, plus the path rows needed for the markouts."""
    out = []
    for b in buys:
        bid = round(b["ask"] - cents / 100.0, 2)
        if bid < 0.01:
            continue
        end = b["ts"] + window_s
        kick = R.kick_of(db, b["ticker"], kick_cache)
        if kick:
            end = min(end, kick - R.CANCEL_MINS * 60)
        if end <= b["ts"]:
            continue
        win = db.execute("select ts, bid, ask from price_path where ticker=? and ts>? and ts<=? and ask is not null "
                         "order by ts", (b["ticker"], b["ts"], end)).fetchall()
        fill = next((r for r in win if r["ask"] <= bid - through + 1e-9), None)
        if fill is None:
            continue
        width = (fill["ask"] - fill["bid"]) if fill["bid"] is not None else None
        far = max(max(HORIZONS) * 60 + TOL_MINS[max(HORIZONS)] * 60, 1)
        rows = path_rows(db, b["ticker"], b["ts"], fill["ts"] + far)
        out.append({"buy": b, "bid": bid, "fill_ts": fill["ts"], "width": width, "rows": rows})
    return out


def edges(fill, ratio):
    """{h: {'drift': c, 'taker_drift': c, 'edge': c}} in cents per contract, for the horizons that have a path row."""
    b, bid, res = fill["buy"], fill["bid"], {}
    fee_rest = ratio * R.fee_per_contract(bid, R.FEE_ORDER_N) * 100
    fee_take = R.fee_per_contract(b["ask"], R.FEE_ORDER_N) * 100
    for h in HORIZONS:
        tol = TOL_MINS[h] * 60
        m_rest = mid_after(fill["rows"], fill["fill_ts"] + h * 60, tol)
        m_take = mid_after(fill["rows"], b["ts"] + h * 60, tol)
        if m_rest is None or m_take is None:
            continue
        drift, tdrift = 100 * (m_rest - bid), 100 * (m_take - b["ask"])
        res[h] = {"drift": drift, "taker_drift": tdrift, "edge": (drift - fee_rest) - (tdrift - fee_take)}
    return res


def boot_range(by_game, boot, seed):
    """95% range of the mean edge (cents), resampling whole games. by_game: {game: [sum, n]}."""
    games = list(by_game.values())
    if len(games) < 2 or boot < 20:
        return None
    rng = R.random.Random(seed)
    out = []
    for _ in range(boot):
        s = n = 0.0
        for g in rng.choices(games, k=len(games)):
            s += g[0]
            n += g[1]
        if n:
            out.append(s / n)
    if len(out) < 20:
        return None
    return [round(R.quantile(out, 0.025), 2), round(R.quantile(out, 0.975), 2)]


def summarize(fills, ratio, boot, seed, want_range=True):
    """Per horizon: how many fills had a path, mean drift (rest and taker), mean edge, bootstrap range of the edge."""
    out = {"n_filled": len(fills)}
    per = [edges(f, ratio) for f in fills]
    for h in HORIZONS:
        got = [(f, e[h]) for f, e in zip(fills, per) if h in e]
        if not got:
            out[f"{h}m"] = {"n": 0, "mean_drift_cents": None, "mean_taker_drift_cents": None,
                            "mean_edge_cents": None, "edge_95": None}
            continue
        n = len(got)
        by_game = {}
        for f, e in got:
            g = by_game.setdefault(f["buy"]["game"], [0.0, 0])
            g[0] += e["edge"]
            g[1] += 1
        out[f"{h}m"] = {
            "n": n,
            "mean_drift_cents": round(sum(e["drift"] for _, e in got) / n, 2),
            "mean_taker_drift_cents": round(sum(e["taker_drift"] for _, e in got) / n, 2),
            "mean_edge_cents": round(sum(e["edge"] for _, e in got) / n, 2),
            "edge_95": boot_range(by_game, boot, seed) if want_range and n >= MIN_SPLIT_N else None}
    return out


def split(fills, keyfn, ratio, boot, seed):
    groups = {}
    for f in fills:
        groups.setdefault(keyfn(f), []).append(f)
    return {k: summarize(v, ratio, boot, seed) for k, v in sorted(groups.items())}


def verdict(main, small_note=""):
    nf = main["n_filled"]
    h = main.get(f"{HEADLINE}m") or {}
    size = f"{nf} filled, {h.get('n', 0)} with a {HEADLINE}-minute path"
    mean, rng = h.get("mean_edge_cents"), h.get("edge_95")
    if nf < MIN_FILLS or mean is None or rng is None:
        return f"INCONCLUSIVE ({size}): fewer than {MIN_FILLS} filled bets with a path, too few to judge.{small_note}"
    if mean >= PROVE_CENTS and rng[0] > 0:
        return (f"PROVE ({size}): after drift and fees a resting fill beat taking the ask by {mean:g} cents per contract "
                f"at {HEADLINE} minutes and the bootstrap low end ({rng[0]:g}) is above zero.{small_note}")
    if rng[1] < 0:
        return (f"KILL ({size}): the whole bootstrap range ({rng[0]:g} to {rng[1]:g} cents per contract) is below zero: "
                f"the price moves against a resting fill by more than the saving (adverse selection).{small_note}")
    return f"INCONCLUSIVE ({size}): mean edge {mean:g} cents per contract, range {rng[0]:g} to {rng[1]:g}; neither the prove nor the kill rule is met.{small_note}"


def per_attempt(summary_block, n_attempts):
    """{n_attempts, n_filled, fill_rate, mean_edge_cents, edge_95_low_cents, per_attempt_cents, per_attempt_low_cents} from one summarize() block (headline horizon)."""
    h = summary_block.get(f"{HEADLINE}m") or {}
    nf = summary_block.get("n_filled", 0)
    rate = round(nf / n_attempts, 4) if n_attempts else None
    mean, rng = h.get("mean_edge_cents"), h.get("edge_95")
    return {"n_attempts": n_attempts, "n_filled": nf, "fill_rate": rate, "mean_edge_cents": mean,
            "edge_95_low_cents": rng[0] if rng else None,
            "per_attempt_cents": round(rate * mean, 3) if rate is not None and mean is not None else None,
            "per_attempt_low_cents": round(rate * rng[0], 3) if rate is not None and rng else None}


def falsifier(pa):
    """The design note's stop rule: fill rate x mean edge under 1 cent per contract with a 95% low end under zero = stop."""
    m, lo = pa.get("per_attempt_cents"), pa.get("per_attempt_low_cents")
    if m is None or lo is None:
        return "INCONCLUSIVE: too few filled bets with a path to compute a per-attempt edge and its lower bound."
    if m < 1.0 and lo < 0:
        return f"STOP: per attempted buy a resting entry is worth {m:g} cents per contract (lower bound {lo:g}); under 1 cent with a low end below zero."
    return f"KEEP MEASURING: per attempted buy {m:g} cents per contract (lower bound {lo:g}); the stop rule is not met."


def real_fills(db, boot_unused=None):
    """Cross-check from the few REAL resting fills (maker rows, mode 'on', filled): mean drift per horizon vs their price."""
    if R.need(db, "maker", ["ts", "ticker", "mode", "price", "filled"]) or R.need(db, "price_path", ["ts", "ticker", "bid", "ask"]):
        return {"n": 0, "note": "no maker table or price_path: no real resting fills to check"}
    sums = {h: [] for h in HORIZONS}
    saving = []
    n = 0
    for r in db.execute("select ts, ticker, price from maker where mode='on' and filled>0 and price is not null and ts is not null"):
        n += 1
        rows = path_rows(db, r["ticker"], r["ts"], r["ts"] + 60 * 60 + TOL_MINS[60] * 60)
        before = db.execute("select ask from price_path where ticker=? and ts<=? and ts>=? and ask is not null order by ts desc limit 1",
                            (r["ticker"], r["ts"], r["ts"] - 600)).fetchone()
        if before is not None:       # what the resting price saved against paying the ask then (cents per contract, before fee differences)
            saving.append(100 * (before["ask"] - r["price"]))
        for h in HORIZONS:
            m = mid_after(rows, r["ts"] + h * 60, TOL_MINS[h] * 60)
            if m is not None:
                sums[h].append(100 * (m - r["price"]))
    return {"n": n, **{f"{h}m": {"n": len(v), "mean_drift_cents": round(sum(v) / len(v), 2) if v else None}
                       for h, v in sums.items()},
            "saving_vs_ask": {"n": len(saving), "mean_cents": round(sum(saving) / len(saving), 2) if saving else None}}


def run(path, cents=1.0, window_mins=180, boot=1000, seed=1, through=None, out=None):
    """(exit code, summary dict). Prints the report. Code 0 for a usable-or-degraded file; 2 if unreadable."""
    through = R.MAKER_THROUGH if through is None else through
    try:
        db, cleanup, note = R.open_copy(path)
    except (FileNotFoundError, R.sqlite3.Error) as e:
        print("maker_drift_report: cannot open the history file: " + str(e))
        return 2, {}
    try:
        gates = {"source": note, "cents_under_ask": cents, "window_mins": window_mins,
                 "through_cents": round(through * 100, 2)}
        summary = {"data_quality": gates}
        why = R.need(db, "price_path", ["ts", "ticker", "bid", "ask"])
        buys = R.load_buys(db, gates) if not why else []
        if why:
            gates["price_path"] = "MISSING: " + why + ". Drift after a fill needs the recorded bid and ask each minute."
        kick_cache = {"_has": not R.need(db, "closes", ["ticker", "kick"])}
        fills = find_fills(db, buys, cents, through, window_mins * 60, kick_cache)
        gates.update({"settled_buys_found": len(buys), "filled_replays": len(fills)})
        fee = R.resting_fee(db)
        obs = fee.get("ratio_to_taker")
        ratio = obs if obs is not None else 1.0
        summary["assumptions"] = {
            "taker_fee": f"{R.FEE_RATE:g} x p x (1-p) per contract, order of {R.FEE_ORDER_N} contracts rounded up to the cent",
            "maker_fee_ratio_used": ratio,
            "maker_fee_basis": (f"observed on {fee['n']} real resting fills" if obs is not None
                                else "ASSUMED the same as a taker (no usable observed ratio); the Kalshi maker schedule is unconfirmed"),
            "markout": "mid = (bid+ask)/2 from the first recorded path row at or after the target time",
            "edge": "(rest drift - maker fee) - (taker drift from the buy moment - taker fee), cents per contract"}
        main = summarize(fills, ratio, boot, seed)
        summary["overall"] = main
        summary["quarter_maker_fee_sensitivity"] = summarize(fills, 0.25, boot, seed)
        summary["by_league"] = split(fills, lambda f: classify(f["buy"]["ticker"])[0], ratio, boot, seed)
        summary["by_bet_type"] = split(fills, lambda f: classify(f["buy"]["ticker"])[1], ratio, boot, seed)
        summary["by_spread_at_fill"] = split(
            fills, lambda f: spread_bucket(f["width"]) if f["width"] is not None else "unknown", ratio, boot, seed)
        summary["real_resting_fills_drift_check"] = real_fills(db)
        attempts = {}
        for b in buys:
            lg = classify(b["ticker"])[0]
            attempts[lg] = attempts.get(lg, 0) + 1
        mvt = {"overall": per_attempt(main, len(buys)),
               "by_league": {k: per_attempt(v, attempts.get(k, 0)) for k, v in summary["by_league"].items()},
               "basis": "fill rate x mean 15-minute edge vs taking the ask, cents per contract per attempted buy; an unfilled bid is a trade not made (0)"}
        mvt["falsifier"] = falsifier(mvt["overall"])
        summary["maker_vs_taker"] = mvt
        small = f" Small sample (under {SMALL_FILLED_N} filled): treat as a lean, not a result." \
            if main["n_filled"] < SMALL_FILLED_N else ""
        summary["verdict"] = verdict(main, small)
        summary["note"] = "Shadow only: reads a copy, makes no Kalshi call, changes nothing live. Splits are descriptive, not gated."
        text = json.dumps(summary, indent=2, default=str)
        print(text)
        print("VERDICT: " + summary["verdict"])
        print("FALSIFIER: " + mvt["falsifier"])
        if out:
            Path(out).write_text(text + "\nVERDICT: " + summary["verdict"] + "\nFALSIFIER: " + mvt["falsifier"] + "\n")
        return 0, summary
    finally:
        cleanup()


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--db", default=None, help="history file (a copy; default: combo_history.db next to the repo, then ~/combowatch)")
    ap.add_argument("--cents", type=float, default=1.0, help="post the bid this many cents under the ask (default 1)")
    ap.add_argument("--window-mins", type=int, default=180, help="longest wait for a fill (default 180)")
    ap.add_argument("--boot", type=int, default=1000, help="bootstrap rounds (default 1000)")
    ap.add_argument("--seed", type=int, default=1, help="bootstrap seed (default 1)")
    ap.add_argument("--through", type=float, default=None, help="ask must trade this far under our bid to fill (default MAKER_THROUGH)")
    ap.add_argument("--out", default=None, help="also write the report to this file")
    ap.add_argument("--json", action="store_true", help="accepted for symmetry; the report is always JSON plus a VERDICT line")
    a = ap.parse_args(argv)
    path = a.db
    if not path:
        for c in (HERE.parent / "combo_history.db", HERE / "combo_history.db", Path.home() / "combowatch" / "combo_history.db"):
            if c.is_file():
                path = str(c)
                break
    if not path:
        print("maker_drift_report: no history file found; pass --db FILE (a copy of combo_history.db)")
        return 2
    return run(path, a.cents, a.window_mins, a.boot, a.seed, a.through, a.out)[0]


if __name__ == "__main__":
    sys.exit(main())
