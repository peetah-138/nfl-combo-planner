#!/usr/bin/env python3
"""Resting-bid replay (profit opportunity A: cheaper entries). READ-ONLY and offline: it copies the history file to a
private temp file (sqlite backup API, so the watcher's WAL is included) and opens the copy with mode=ro; it makes no network
call, places no order, never imports the engine and never touches a live path. Run it on a COPY of combo_history.db:

    python3 tools/resting_bid_replay.py --db ~/combowatch/combo_history.db [--cents 1] [--window-mins 180] [--boot 1000] [--json]

Question: had we posted a resting buy `--cents` under the ask at the moment of each SETTLED single/spread/total buy (paper
`sb_paper` buys, then real `ledger` buys), how often would it have filled, and was a filled bet better than taking the ask?

Fill rule (the engine's watch-mode MAKER_THROUGH): the bid fills only when a later recorded ask in `price_path` goes
`through` (default 1 cent) under our price, inside the window. Touching our price says nothing about our place in the queue.
The window ends `--window-mins` after the buy or 20 minutes before kick (the maker rule's cancel_mins, kick from `closes`),
whichever is first.

Money is always per $1 staked, after fees (stake = price + the entry fee). The fee on a resting fill is the observed
fee ratio from past real resting fills (`maker` rows with mode 'on' joined to the ledger's `fees`) when there are at least
MIN_FEE_N of them; otherwise it assumes the maker pays the SAME fee as a taker (the cautious reading) and also shows the
quarter-fee assumption the engine's maker_fee uses. Output is aggregates only: counts, fractions, cents per $1, ranges.

What the history file must have (else the tool says what is missing and stops with a message, never a crash):
  price_path(ts, ticker, bid, ask)   one row a minute while a ticker is watched. THE essential table: without rows after a
                                     buy's time there is no path to replay and the buy is counted as "no path".
  sb_paper(bet, ts, kind, price, plain)   paper buys and what they made held to the end at a flat stake (plain > 0 won).
  ledger(ticker, kind, side, status, outcome, opened)   real buys; the entry ask is the price_path ask nearest `opened`
                                     because the ledger stores no entry price per contract (unit_cost when present is not used).
  closes(ticker, kick)               optional: caps the window before kick.
  maker(ticker, mode, price, filled), ledger.fees   optional: the fee actually charged on real resting fills.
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
MIN_FEE_N = 3                 # fewer real resting fills than this: the observed fee ratio is not trusted
FEE_ORDER_N = 10              # contracts assumed for the per-order fee rounding (a typical $5 order)
CANCEL_MINS = 20              # the maker rule stops a resting order this long before kick (MAKER["cancel_mins"])
PROVE_CENTS = 1.0             # filled must beat taker by at least this many cents per $1 (and the range's low end above 0)
KILL_FILL_RATE = 0.40         # below this fill rate with unfilled bets doing better = adverse selection
SMALL_FILLED_N = 100          # fewer filled replays than this: the verdict carries a small-sample caution
FEE_LOWER = 0.95              # an observed maker/taker fee ratio under this counts as "lower"


def _engine_const(name, default):
    for src in (HERE.parent / "nfl_combo_planner.py", HERE / "nfl_combo_planner.py"):
        try:
            hit = re.search(rf"^{name}\s*=\s*([0-9.]+)", src.read_text(errors="ignore"), re.M)
        except OSError:
            continue
        if hit:
            return float(hit.group(1))
    return default


FEE_RATE = _engine_const("FEE_RATE", 0.07)               # no engine file beside the script: Kalshi's published 7%
MAKER_THROUGH = _engine_const("MAKER_THROUGH", 0.01)


def fee_per_contract(p, n=None):
    """The engine's single_fee: FEE_RATE x p x (1-p) a contract; with n, the order's fee rounded up to the cent."""
    f = FEE_RATE * p * (1 - p)
    if not n or n <= 0:
        return f
    return math.ceil(round(n * f * 100, 6)) / 100 / n


# ---------------------------------------------------------------- the database: a private copy, opened read-only
def open_copy(path):
    """(connection, cleanup, note). The source is opened mode=ro and copied with the backup API into a temp file that is
    opened mode=ro; the source file is never written. If the copy fails the source itself is used (still mode=ro)."""
    p = Path(path).expanduser().resolve()
    if not p.is_file():
        raise FileNotFoundError("history file not found")
    src = sqlite3.connect(p.as_uri() + "?mode=ro", uri=True, timeout=10)
    tmpdir = tempfile.mkdtemp(prefix="rbr_")
    dst_path = os.path.join(tmpdir, "copy.db")
    try:
        dst = sqlite3.connect(dst_path)
        src.backup(dst)
        dst.execute("pragma journal_mode=delete")      # a copied WAL header cannot be opened mode=ro without a -shm file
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
    return {r[1] for r in db.execute(f"pragma table_info({table})")}


def need(db, table, cols):
    """None when the table has all the columns, else a plain reason it can't be used."""
    if table not in tables(db):
        return f"table {table} is missing"
    miss = [c for c in cols if c not in columns(db, table)]
    return f"table {table} lacks column(s) {', '.join(miss)}" if miss else None


def quantile(xs, q):
    xs = sorted(xs)
    return xs[min(len(xs) - 1, max(0, int(q * len(xs))))]


# ---------------------------------------------------------------- the buys
def load_buys(db, gates):
    """Settled single/spread/total buys: [{game, ts, ask, won, ticker, source}]. Paper first, then real ledger buys."""
    buys, seen = [], set()
    why = need(db, "sb_paper", ["bet", "ts", "kind", "price", "plain"])
    if why:
        gates["sb_paper"] = "skipped: " + why
    else:
        have_game = "game" in columns(db, "sb_paper")
        sel = ("select bet, ts, kind, price, plain" + (", game" if have_game else "") +
               " from sb_paper where kind in ('single','line') and price is not null and ts is not null")
        for r in db.execute(sel):
            try:
                tk = json.loads(r["bet"])
                t = tk[0] if isinstance(tk, list) and tk else str(r["bet"])
            except (ValueError, TypeError):
                t = str(r["bet"])
            p, o = r["price"], r["plain"]
            if not 0.01 < p < 0.99 or o is None or o == 0:        # unsettled or void: no result to score
                continue
            game = (r["game"] if have_game and r["game"] else None) or "-".join(t.split("-")[:2])
            buys.append({"game": game, "ts": r["ts"], "ask": p, "won": o > 0, "ticker": t, "source": "paper"})
            seen.add(t)
    why = need(db, "ledger", ["ticker", "kind", "side", "opened", "status", "outcome"])
    if why or need(db, "price_path", ["ts", "ticker", "ask"]):
        gates["ledger"] = "skipped: " + (why or "table price_path is missing")
        return buys
    n = no_side = 0
    for r in db.execute("select ticker, side, opened, status, outcome from ledger "
                        "where kind in ('win','spread','total') and opened is not null"):
        if r["ticker"] in seen:
            continue
        if (r["side"] or "yes") != "yes":                       # price_path holds the YES bid/ask: a NO position is left out
            no_side += 1
            continue
        res = r["outcome"] if r["outcome"] in ("won", "lost") else r["status"] if r["status"] in ("won", "lost") else None
        if not res:
            continue
        near = db.execute("select ask from price_path where ticker=? and ts between ? and ? and ask is not null "
                          "order by abs(ts-?) limit 1", (r["ticker"], r["opened"] - 600, r["opened"] + 600,
                                                        r["opened"])).fetchone()
        if not near or not 0.01 < near["ask"] < 0.99:
            continue
        buys.append({"game": "-".join(r["ticker"].split("-")[:2]), "ts": r["opened"], "ask": near["ask"],
                     "won": res == "won", "ticker": r["ticker"], "source": "real"})
        n += 1
    gates["real_buys_with_entry_price"] = n
    gates["real_no_side_buys_left_out"] = no_side
    return buys


def kick_of(db, ticker, cache):
    if ticker not in cache:
        cache[ticker] = None
        if cache.get("_has"):
            r = db.execute("select kick from closes where ticker=?", (ticker,)).fetchone()
            cache[ticker] = r["kick"] if r and r["kick"] else None
    return cache[ticker]


def replay_one(db, buy, cents, through, window_s, kick_cache):
    """Dict for one buy: filled flag and the fill price, or {'nopath': True} when no path exists after the buy."""
    bid = round(buy["ask"] - cents / 100.0, 2)
    if bid < 0.01:
        return {"nopath": True}
    end = buy["ts"] + window_s
    kick = kick_of(db, buy["ticker"], kick_cache)
    if kick:
        end = min(end, kick - CANCEL_MINS * 60)
    rows = db.execute("select ask from price_path where ticker=? and ts>? and ts<=? and ask is not null order by ts",
                      (buy["ticker"], buy["ts"], end)).fetchall()
    if not rows:
        return {"nopath": True}
    filled = any(r["ask"] <= bid - through + 1e-9 for r in rows)
    return {"nopath": False, "filled": filled, "bid": bid}


# ---------------------------------------------------------------- money per $1 staked
def money(buy, price, ratio):
    """(net, stake) per contract bought at `price`: stake = price + entry fee, net = payout - stake."""
    stake = price + ratio * fee_per_contract(price, FEE_ORDER_N)
    return (1.0 if buy["won"] else 0.0) - stake, stake


def cpd(net, stake):
    return None if stake <= 0 else round(100.0 * net / stake, 2)


def bootstrap(games, boot, seed):
    """95% range of the filled-minus-taker gap (cents per $1) over the filled bets, resampling whole games.
    games: list of [net_resting, stake_resting, net_taker, stake_taker] sums per game."""
    n = len(games)
    if n < 2 or boot < 20:
        return None
    rng = random.Random(seed)
    idx = list(range(n))
    out = []
    for _ in range(boot):
        s = [0.0, 0.0, 0.0, 0.0]
        for i in rng.choices(idx, k=n):
            for k in range(4):
                s[k] += games[i][k]
        if s[1] > 0 and s[3] > 0:
            out.append(100.0 * (s[0] / s[1] - s[2] / s[3]))
    if len(out) < 20:
        return None
    return [round(quantile(out, 0.025), 2), round(quantile(out, 0.975), 2)]


def summarize(rows, ratio, boot, seed):
    """rows: [(buy, result)] for buys that had a path. Everything per $1 staked, after fees."""
    n = len(rows)
    filled = [(b, r) for b, r in rows if r["filled"]]
    unfilled = [(b, r) for b, r in rows if not r["filled"]]
    out = {"n_replayed": n, "n_filled": len(filled), "n_unfilled": len(unfilled),
           "fill_rate": round(len(filled) / n, 4) if n else None}
    if not n:
        return out

    def tot(group, rule):
        net = stake = 0.0
        for b, r in group:
            m = money(b, r["bid"], ratio) if rule == "rest" else money(b, b["ask"], 1.0)
            net += m[0]
            stake += m[1]
        return net, stake
    fr, ft, ut, at = tot(filled, "rest"), tot(filled, "taker"), tot(unfilled, "taker"), tot(rows, "taker")
    out["filled_resting_cents_per_dollar"] = cpd(*fr)
    out["filled_taker_cents_per_dollar"] = cpd(*ft)
    out["unfilled_taker_cents_per_dollar"] = cpd(*ut)
    out["all_taker_cents_per_dollar"] = cpd(*at)
    out["filled_minus_taker_cents_per_dollar"] = None
    if filled and fr[1] > 0 and ft[1] > 0:
        out["filled_minus_taker_cents_per_dollar"] = round(100 * (fr[0] / fr[1] - ft[0] / ft[1]), 2)
        g = {}
        for b, r in filled:
            m, t = money(b, r["bid"], ratio), money(b, b["ask"], 1.0)
            s = g.setdefault(b["game"], [0.0, 0.0, 0.0, 0.0])
            s[0] += m[0]; s[1] += m[1]; s[2] += t[0]; s[3] += t[1]
        out["filled_minus_taker_95"] = bootstrap(list(g.values()), boot, seed)
    else:
        out["filled_minus_taker_95"] = None
    # the whole policy: rest on every bet, take nothing when it does not fill, against taking every bet at the ask
    out["policy_minus_taker_cents_per_dollar_of_all_stake"] = (
        round(100 * (fr[0] - at[0]) / at[1], 2) if at[1] > 0 else None)
    out["unfilled_net_cents_per_dollar_of_all_stake"] = round(100 * ut[0] / at[1], 2) if at[1] > 0 else None
    return out


# ---------------------------------------------------------------- the fee actually charged on past resting fills
def resting_fee(db):
    """Ratio of the fee the ledger recorded on real resting (maker mode 'on') fills to the standard taker formula."""
    if need(db, "maker", ["ticker", "mode", "price", "filled"]) or need(db, "ledger", ["ticker", "fees"]):
        return {"n": 0, "note": "no maker table or ledger fees: the fee on resting fills is not recorded here"}
    paid = want = 0.0
    n = 0
    for r in db.execute("select m.price, m.filled, l.fees from maker m join ledger l on l.ticker=m.ticker "
                        "where m.mode='on' and m.filled>0 and l.fees is not null and m.price is not null"):
        paid += r["fees"]
        want += fee_per_contract(r["price"]) * r["filled"]
        n += 1
    if n < MIN_FEE_N or want <= 0:
        return {"n": n, "note": f"only {n} real resting fills with a recorded fee (need {MIN_FEE_N}): not enough to tell"}
    return {"n": n, "ratio_to_taker": round(paid / want, 3)}


# ---------------------------------------------------------------- verdict
def verdict(main, fee_obs, small_note):
    n, nf = main["n_replayed"], main["n_filled"]
    size = f"{nf} filled of {n} replayed"
    diff, lo = main.get("filled_minus_taker_cents_per_dollar"), (main.get("filled_minus_taker_95") or [None])[0]
    if not n:
        return f"INCONCLUSIVE ({size}): no buy had a recorded price path to replay."
    if diff is not None and lo is not None and diff >= PROVE_CENTS and lo > 0:
        return (f"PROVE ({size}): filled bets beat taking the ask by {diff:g} cents per $1 and the bootstrap low end "
                f"({lo:g}) is above zero.{small_note}")
    fr, unf, fil = main["fill_rate"], main.get("unfilled_taker_cents_per_dollar"), main.get("filled_taker_cents_per_dollar")
    if fr < KILL_FILL_RATE and unf is not None and fil is not None and unf > fil:
        return (f"KILL ({size}): only {fr:.0%} would fill and the bets that did not fill did better "
                f"({unf:g} vs {fil:g} cents per $1 taken): we would miss the good ones.{small_note}")
    pol = main.get("policy_minus_taker_cents_per_dollar_of_all_stake")
    if fee_obs is not None and fee_obs >= FEE_LOWER and pol is not None and pol <= 0:
        return (f"KILL ({size}): resting fills carry the same fee as a taker (ratio {fee_obs:g}) and the 1-cent gain "
                f"does not cover the missed bets (policy minus taker {pol:g} cents per $1 of all stake).{small_note}")
    return f"INCONCLUSIVE ({size}): neither the prove nor the kill rule is met.{small_note}"


# ---------------------------------------------------------------- run
def run(path, cents=1.0, window_mins=180, boot=1000, seed=1, through=None, out=None):
    """(exit code, summary dict). Prints the report. Always code 0 for a usable-or-degraded file; 2 if unreadable."""
    through = MAKER_THROUGH if through is None else through
    try:
        db, cleanup, note = open_copy(path)
    except (FileNotFoundError, sqlite3.Error) as e:
        print("resting_bid_replay: cannot open the history file: " + str(e))
        return 2, {}
    try:
        gates = {"source": note, "fee_rate": FEE_RATE, "through_cents": round(through * 100, 2), "cents_under_ask": cents,
                 "window_mins": window_mins}
        summary = {"data_quality": gates}
        why = need(db, "price_path", ["ts", "ticker", "ask"])
        buys = load_buys(db, gates) if not why else []
        if why:
            gates["price_path"] = ("MISSING: " + why + ". The replay needs the minute-by-minute ask recorded after each buy; "
                                   "nothing else in the file can say whether a resting bid would have filled.")
        kick_cache = {"_has": not need(db, "closes", ["ticker", "kick"])}
        rows, nopath = [], 0
        for b in buys:
            r = replay_one(db, b, cents, through, window_mins * 60, kick_cache)
            if r["nopath"]:
                nopath += 1
            else:
                rows.append((b, r))
        gates.update({"settled_buys_found": len(buys), "buys_with_no_path_after_buy": nopath})
        if buys and not rows:
            gates["price_path"] = ("no settled buy has any price_path row after its buy time (inside the window): "
                                   "price paths are not recorded for these tickers, so nothing can be replayed")
        fee = resting_fee(db)
        summary["resting_fill_fee"] = fee
        obs = fee.get("ratio_to_taker")
        ratio = obs if obs is not None else 1.0
        fee["assumed_in_replay"] = ratio if obs is not None else "1.0 (same as taker: no observed ratio)"
        main = summarize(rows, ratio, boot, seed)
        summary["replay"] = main
        summary["by_source"] = {s: summarize([x for x in rows if x[0]["source"] == s], ratio, boot, seed)
                                for s in ("paper", "real")}
        summary["if_maker_fee_were_a_quarter"] = {
            k: v for k, v in summarize(rows, 0.25, boot, seed).items()
            if k in ("filled_resting_cents_per_dollar", "filled_minus_taker_cents_per_dollar", "filled_minus_taker_95",
                     "policy_minus_taker_cents_per_dollar_of_all_stake")}
        small = f" Small sample (under {SMALL_FILLED_N} filled): treat as a lean, not a result." \
            if main["n_filled"] < SMALL_FILLED_N else ""
        summary["verdict"] = verdict(main, obs, small)
        text = json.dumps(summary, indent=2, default=str)
        print(text)
        print("VERDICT: " + summary["verdict"])
        if out:
            Path(out).write_text(text + "\nVERDICT: " + summary["verdict"] + "\n")
        return 0, summary
    finally:
        cleanup()


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--db", default=None, help="history file (a copy; default: combo_history.db next to this script, then ~/combowatch)")
    ap.add_argument("--cents", type=float, default=1.0, help="post the bid this many cents under the ask (default 1)")
    ap.add_argument("--window-mins", type=int, default=180, help="longest wait for a fill (default 180; also stops 20 min before kick)")
    ap.add_argument("--boot", type=int, default=1000, help="bootstrap rounds (default 1000)")
    ap.add_argument("--seed", type=int, default=1, help="bootstrap seed (default 1)")
    ap.add_argument("--through", type=float, default=None, help="ask must trade this far under our bid to fill (default the engine's MAKER_THROUGH)")
    ap.add_argument("--out", default=None, help="also write the report to this file")
    a = ap.parse_args(argv)
    path = a.db
    if not path:
        for c in (HERE.parent / "combo_history.db", HERE / "combo_history.db", Path.home() / "combowatch" / "combo_history.db"):
            if c.is_file():
                path = str(c)
                break
    if not path:
        print("resting_bid_replay: no history file found; pass --db FILE (a copy of combo_history.db)")
        return 2
    return run(path, a.cents, a.window_mins, a.boot, a.seed, a.through, a.out)[0]


if __name__ == "__main__":
    sys.exit(main())
