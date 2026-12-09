#!/usr/bin/env python3
"""Does an in-game win-chance model beat the Kalshi mid out of sample? Offline, READ-ONLY report (issue #246).

Nothing here touches the engine, the watcher or any order. It reads data the recorder already wrote and prints `RESULT`
lines: probabilities, cents and counts only (no tickers, dates, balances or dollar amounts).

Three sources, each answering only what it can:
  * wp_shadow (+ wp_outcome): the only table with Kalshi's mid, our pure model, ESPN's win chance, the 50/50 blend, the
    bid/ask, the lead and the share of regulation left (`frac`) on the SAME rows. This is the real mid-vs-model-vs-ESPN test.
  * wp_hist: ESPN's play-by-play win chance (no score, no clock, no Kalshi price). It can only score ESPN's own calibration.
    The outcome is the last play's home chance (>= .99 -> home won, <= .01 -> home lost; other games are dropped and counted);
    the last play is not scored. Time left is approximated by the share of the game's plays still to come (an approximation).
  * the Kalshi 1-minute candlestick cache (tools/kalshi_history_replay.py loaders; ~/dev/research/kalshi-history on the dev
    Mac): the mid's calibration and the in-game exit cost (half the spread + the fee) by sport and time left. Time left there
    is measured to the market's close (when the result was known), so it is hindsight: a report bucket, never a model input.

Method (wp_shadow): every source is scored on the SAME rows (mid, model and ESPN all present). A "stack" (logistic regression
on the logits of mid, model and ESPN) is fitted leaving one game day out at a time and scored only on that held-out day, so
no game is ever in both the fit and the score. The Brier difference is `brier(source) - brier(mid)`: NEGATIVE means the
source beat the mid. Its 95% range resamples whole games.

    python3 tools/live_q_report.py --db ~/combowatch/combo_history.db
    python3 tools/live_q_report.py --source db                # the production Mac, SELECT-only, 30 requests a minute
    python3 tools/live_q_report.py --candles ~/dev/research/kalshi-history --no-shadow

A missing table, file or cache prints a `SKIPPED` line and the rest still runs.
"""
import argparse
import importlib
import math
import random
import sqlite3
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import exit_replay as X  # noqa: E402  (the read-only opener, the fee rate, the small statistics)

HIDE_N = 20                                   # a group with fewer games than this is never shown
EPS = 1e-3
SRC = ("mid", "model", "wp", "blend")         # the four recorded chances (wp = ESPN's)
NAMES = {"mid": "mid", "model": "model", "wp": "espn", "blend": "blend", "stack": "stack"}
FEATURES = ("mid", "model", "wp")             # what the stack combines
BUCKETS = ((0.75, 9.0, "75-100%"), (0.50, 0.75, "50-75%"), (0.25, 0.50, "25-50%"), (0.10, 0.25, "10-25%"), (-1.0, 0.10, "0-10%"))
PAGE = 1000                                   # the production Mac sends at most this many rows a request
PAUSE_S = 2.1                                 # 30 requests a minute is the Mac's limit
ET_SHIFT_S = 5 * 3600                         # a game's "day" is its first row in US Eastern (fixed UTC-5, close enough to split nights)
DEFAULT_CACHE = Path.home() / "dev" / "research" / "kalshi-history"
GRID_S = 300                                  # the candle cache is sampled every 5 minutes inside the game


# ---------------------------------------------------------------- logistic regression (pure python)
def solve(a, b):
    """Solve a x = b by Gauss elimination with partial pivoting (small systems). Returns None when singular."""
    n = len(b)
    m = [row[:] + [b[i]] for i, row in enumerate(a)]
    for c in range(n):
        p = max(range(c, n), key=lambda r: abs(m[r][c]))
        if abs(m[p][c]) < 1e-12:
            return None
        m[c], m[p] = m[p], m[c]
        for r in range(c + 1, n):
            f = m[r][c] / m[c][c]
            for k in range(c, n + 1):
                m[r][k] -= f * m[c][k]
    x = [0.0] * n
    for i in range(n - 1, -1, -1):
        x[i] = (m[i][n] - sum(m[i][k] * x[k] for k in range(i + 1, n))) / m[i][i]
    return x


def sigmoid(z):
    if z >= 0:
        return 1 / (1 + math.exp(-z))
    e = math.exp(z)
    return e / (1 + e)


def logit(p):
    p = min(max(p, EPS), 1 - EPS)
    return math.log(p / (1 - p))


def fit_logistic(xs, ys, ridge=1.0, iters=25, prior=None):
    """Weights (the last column of xs should be the constant 1) by Newton's method with a ridge pull toward `prior`
    (default 0) on every weight but the last. Returns None for too little data. Pure python."""
    n = len(xs)
    if n < 5 or len({round(y) for y in ys}) < 2:
        return None
    d = len(xs[0])
    prior = prior or [0.0] * d
    w = list(prior)
    w[-1] = 0.0
    for _ in range(iters):
        g, h = [0.0] * d, [[0.0] * d for _ in range(d)]
        for x, y in zip(xs, ys):
            p = sigmoid(sum(a * b for a, b in zip(w, x)))
            s = max(p * (1 - p), 1e-6)
            for i in range(d):
                g[i] += (p - y) * x[i]
                for j in range(i, d):
                    h[i][j] += s * x[i] * x[j]
        for i in range(d - 1):
            g[i] += ridge * (w[i] - prior[i])
            h[i][i] += ridge
        for i in range(d):
            for j in range(i):
                h[i][j] = h[j][i]
            h[i][i] += 1e-9
        step = solve(h, g)
        if step is None:
            return None
        w = [a - b for a, b in zip(w, step)]
        if max(abs(s) for s in step) < 1e-7:
            break
    return w


# ---------------------------------------------------------------- loading
def day_of(ts):
    return int((ts - ET_SHIFT_S) // 86400)


def game_of(ticker):
    return str(ticker).rsplit("-", 1)[0]


def bucket_of(frac):
    for lo, hi, name in BUCKETS:
        if lo <= frac < hi:
            return name
    return None


def load_shadow(db):
    """(rows, why). A row: sport, game, day, frac, y, p{mid,model,wp,blend}, bid, ask. Only rows with an outcome."""
    why = X.need(db, "wp_shadow", ["ts", "ticker", "league", "wp", "model", "blend", "bid", "ask", "mid", "frac"]) \
        or X.need(db, "wp_outcome", ["ticker", "outcome"])
    if why:
        return None, why
    out = []
    for r in db.execute("select s.ts, s.ticker, s.league, s.wp, s.model, s.blend, s.mid, s.bid, s.ask, s.frac, o.outcome "
                        "from wp_shadow s join wp_outcome o on o.ticker = s.ticker order by s.ts"):
        if r["outcome"] not in ("yes", "no") or r["frac"] is None:
            continue
        out.append({"sport": r["league"], "game": game_of(r["ticker"]), "ts": r["ts"], "frac": r["frac"],
                    "y": 1.0 if r["outcome"] == "yes" else 0.0, "bid": r["bid"], "ask": r["ask"],
                    "p": {"mid": r["mid"], "model": r["model"], "wp": r["wp"], "blend": r["blend"]}})
    first = {}
    for r in out:
        first.setdefault(r["game"], r["ts"])
    for r in out:
        r["day"] = day_of(first[r["game"]])
    return out, None


def common(rows):
    """Rows where mid, model and ESPN all exist, so every source is scored on exactly the same rows."""
    return [r for r in rows if all(r["p"][s] is not None and 0 < r["p"][s] < 1 for s in FEATURES)]


def load_hist(db):
    """(rows, counts, why) from wp_hist: one row per play except each game's last, y = did the home team win."""
    why = X.need(db, "wp_hist", ["league", "game", "seq", "home_wp"])
    if why:
        return None, None, why
    games = {}
    for r in db.execute("select league, game, seq, home_wp from wp_hist where home_wp is not null order by league, game, seq"):
        games.setdefault((r["league"], r["game"]), []).append(r["home_wp"])
    rows, cnt = [], {"games": len(games), "undecided": 0}
    for (lg, g), ws in games.items():
        if len(ws) < 10 or not (ws[-1] >= 0.99 or ws[-1] <= 0.01):
            cnt["undecided"] += 1
            continue
        y = 1.0 if ws[-1] >= 0.99 else 0.0
        for i, w in enumerate(ws[:-1]):
            rows.append({"sport": lg, "game": g, "frac": 1 - i / (len(ws) - 1), "y": y, "p": {"wp": w}})
    return rows, cnt, None


def remote_rows(table, fetch_db, settings, sleep=time.sleep, max_rows=300000, log=None):
    """All rows of one table from the production Mac (SELECT-only, rowid paging, a pause between requests)."""
    url, tok = settings()
    cols, rows, last, need_pause = None, [], 0, False
    while len(rows) < max_rows:
        if need_pause:
            sleep(PAUSE_S)
        need_pause = True
        ans = fetch_db(url, tok, sql="select rowid as _rid, * from %s where rowid > %d order by rowid limit %d"
                       % (table, last, PAGE), limit=PAGE)
        cols = ans.get("columns") or cols
        got = ans.get("rows") or []
        if not got or not cols:
            break
        rows.extend(r[1:] for r in got)
        last = got[-1][0]
        if log and len(rows) % 20000 < PAGE:
            log("  %s: %d rows so far" % (table, len(rows)))
        if len(got) < PAGE and not ans.get("truncated"):
            break
    return [c for c in (cols or []) if c != "_rid"], rows


def remote_db(want_hist, hist_rows, log=print, sleep=time.sleep):
    """An in-memory sqlite holding the production tables, so every report runs the same code as with --db."""
    rp = importlib.import_module("read_prod_logs")
    db = sqlite3.connect(":memory:")
    db.row_factory = sqlite3.Row
    tables = [("wp_shadow", 400000), ("wp_outcome", 400000)] + ([("wp_hist", hist_rows)] if want_hist else [])
    for table, cap in tables:
        cols, rows = remote_rows(table, rp.fetch_db, rp.settings, sleep=sleep, max_rows=cap, log=log)
        if not cols:
            continue
        db.execute("create table %s(%s)" % (table, ", ".join('"%s"' % c for c in cols)))
        db.executemany("insert into %s values(%s)" % (table, ",".join("?" * len(cols))), rows)
    return db


# ---------------------------------------------------------------- scoring
def sq(p, y):
    p = min(max(p, EPS), 1 - EPS)
    return (p - y) ** 2


def ll(p, y):
    p = min(max(p, EPS), 1 - EPS)
    return -math.log(p if y else 1 - p)


def stack_oof(rows, ridge=1.0, features=FEATURES):
    """Out-of-sample stacked chance for every row: fit on every OTHER game day, score the held-out day. Returns
    ({id(row): p}, full-sample weights or None). Fewer than 3 days -> ({}, None)."""
    days = sorted({r["day"] for r in rows})
    if len(days) < 3:
        return {}, None
    prior = [1.0 / len(features)] * len(features) + [0.0]

    def xy(rs):
        return [[logit(r["p"][f]) for f in features] + [1.0] for r in rs], [r["y"] for r in rs]

    pred = {}
    for d in days:
        tr = [r for r in rows if r["day"] != d]
        w = fit_logistic(*xy(tr), ridge=ridge, prior=prior)
        if w is None:
            continue
        for r in rows:
            if r["day"] == d:
                pred[id(r)] = sigmoid(sum(a * b for a, b in zip(w, xy([r])[0][0])))
    return pred, fit_logistic(*xy(rows), ridge=ridge, prior=prior)


def per_game(rows, getp, sources):
    """{game: {src: [sum sq err, sum log loss]}, "_n": rows} over rows where every source has a chance."""
    g = {}
    for r in rows:
        ps = {s: getp(r, s) for s in sources}
        if any(v is None for v in ps.values()):
            continue
        e = g.setdefault(r["game"], {"n": 0, **{s: [0.0, 0.0] for s in sources}})
        e["n"] += 1
        for s, p in ps.items():
            e[s][0] += sq(p, r["y"])
            e[s][1] += ll(p, r["y"])
    return g


def brier_diff(games, src, base="mid", boot=1000, seed=3):
    """(diff, low, high): brier(src) - brier(base) over `games` (list of per-game dicts), 95% range resampling whole
    games. NEGATIVE = src beat base."""
    def stat(gs):
        n = sum(g["n"] for g in gs)
        return (sum(g[src][0] for g in gs) - sum(g[base][0] for g in gs)) / n if n else None
    pt = stat(games)
    if pt is None or len(games) < 2:
        return pt, None, None
    rng = random.Random(seed)
    vals = []
    for _ in range(boot):
        v = stat([games[i] for i in rng.choices(range(len(games)), k=len(games))])
        if v is not None:
            vals.append(v)
    if len(vals) < 20:
        return pt, None, None
    return pt, X.quantile(vals, 0.025), X.quantile(vals, 0.975)


def f4(x):
    return "n/a" if x is None else "%.4f" % x


def score_group(rows, pred, boot):
    """The numbers for one group of rows: per source Brier / log loss, the diff vs mid with its range, row and game counts."""
    getp = lambda r, s: pred.get(id(r)) if s == "stack" else r["p"][s]
    srcs = SRC + (("stack",) if pred else ())
    sub = [r for r in rows if (not pred) or id(r) in pred]
    g = per_game(sub, getp, srcs)
    games = list(g.values())
    n = sum(x["n"] for x in games)
    if len(games) < HIDE_N or not n:
        return None
    out = {"games": len(games), "rows": n, "src": {}}
    for s in srcs:
        d, lo, hi = brier_diff(games, s, "mid", boot) if s != "mid" else (0.0, None, None)
        out["src"][s] = {"brier": sum(x[s][0] for x in games) / n, "logloss": sum(x[s][1] for x in games) / n,
                         "diff": d, "lo": lo, "hi": hi}
    return out


def line(tag, keys, res):
    kv = " ".join("%s=%s" % kv for kv in keys)
    if res is None:
        return "RESULT %s %s hidden=n<%d_games" % (tag, kv, HIDE_N)
    parts = ["games=%d" % res["games"], "rows=%d" % res["rows"]]
    for s, v in res["src"].items():
        parts.append("brier_%s=%s" % (NAMES[s], f4(v["brier"])))
        parts.append("logloss_%s=%s" % (NAMES[s], f4(v["logloss"])))
    for s, v in res["src"].items():
        if s != "mid":
            parts.append("diff_%s_minus_mid=%s ci95=[%s,%s]" % (NAMES[s], f4(v["diff"]), f4(v["lo"]), f4(v["hi"])))
    return "RESULT %s %s %s" % (tag, kv, " ".join(parts))


def calibration(rows, getp, name, bins=10):
    out = []
    cells = {}
    for r in rows:
        p = getp(r)
        if p is None:
            continue
        c = cells.setdefault(min(int(p * bins), bins - 1), [0, 0.0, 0.0])
        c[0] += 1
        c[1] += p
        c[2] += r["y"]
    for b in sorted(cells):
        n, sp, sy = cells[b]
        if n >= HIDE_N:
            out.append("%s bin=%d-%d%% rows=%d mean_pred=%s observed=%s" % (name, b * 100 // bins, (b + 1) * 100 // bins, n, f4(sp / n), f4(sy / n)))
    return out


def exit_cost_c(bid, ask):
    """Cents per contract to leave at the bid: half the spread plus the fee on the sale (both 0..1 prices)."""
    return 50.0 * (ask - bid) + 100.0 * X.FEE_RATE * bid * (1 - bid)


def med(xs):
    xs = sorted(xs)
    return xs[len(xs) // 2]


# ---------------------------------------------------------------- reports
def report_shadow(rows, boot, out):
    sports = sorted({r["sport"] for r in rows if r["sport"]})
    for sp in sports:
        srows = [r for r in rows if r["sport"] == sp]
        com = common(srows)
        pred, w = stack_oof(com)
        if w is None:
            out("RESULT shadow_stack sport=%s SKIPPED needs 3+ game days of rows with mid, model and ESPN all present" % sp)
        else:
            out("RESULT shadow_stack sport=%s days=%d w_mid=%.3f w_model=%.3f w_espn=%.3f intercept=%.3f (full-sample fit; scored leave-one-day-out)"
                % (sp, len({r["day"] for r in com}), w[0], w[1], w[2], w[3]))
        out(line("shadow", [("sport", sp), ("bucket", "all")], score_group(com, pred, boot)) + " convention=source_minus_mid_negative_is_better")
        for lo, hi, name in BUCKETS:
            sub = [r for r in com if lo <= r["frac"] < hi]
            out(line("shadow", [("sport", sp), ("bucket", name)], score_group(sub, pred, boot)))
        if com:
            for src in ("mid", "model", "wp"):
                for c in calibration(com, lambda r, s=src: r["p"][s], "RESULT calibration sport=%s src=%s" % (sp, NAMES[src])):
                    out(c)
            for c in calibration([r for r in com if id(r) in pred], lambda r: pred.get(id(r)), "RESULT calibration sport=%s src=stack" % sp):
                out(c)
        ex = [r for r in srows if r["bid"] and r["ask"] and 0 < r["bid"] < r["ask"] < 1]
        for lo, hi, name in (((-1.0, 9.0, "all"),) + BUCKETS):
            sub = [exit_cost_c(r["bid"], r["ask"]) for r in ex if lo <= r["frac"] < hi]
            if len({r["game"] for r in ex if lo <= r["frac"] < hi}) >= HIDE_N:
                out("RESULT exit_cost sport=%s bucket=%s rows=%d median_c=%.2f mean_c=%.2f (half spread + fee at the bid, cents per contract)"
                    % (sp, name, len(sub), med(sub), sum(sub) / len(sub)))


def report_hist(rows, cnt, boot, out):
    out("RESULT hist games=%d undecided_or_short_dropped=%d scored_rows=%d (time left = share of plays still to come: an approximation)"
        % (cnt["games"], cnt["undecided"], len(rows)))
    for lg in sorted({r["sport"] for r in rows}):
        lrows = [r for r in rows if r["sport"] == lg]
        for name, sub in (("all", lrows),) + tuple((n, [r for r in lrows if lo <= r["frac"] < hi]) for lo, hi, n in BUCKETS):
            g = per_game(sub, lambda r, s: r["p"][s], ("wp",))
            n = sum(x["n"] for x in g.values())
            if len(g) < HIDE_N or not n:
                out("RESULT hist_espn league=%s bucket=%s hidden=n<%d_games" % (lg, name, HIDE_N))
                continue
            out("RESULT hist_espn league=%s bucket=%s games=%d rows=%d brier_espn=%s logloss_espn=%s"
                % (lg, name, len(g), n, f4(sum(x["wp"][0] for x in g.values()) / n), f4(sum(x["wp"][1] for x in g.values()) / n)))
        for c in calibration(lrows, lambda r: r["p"]["wp"], "RESULT hist_calibration league=%s src=espn" % lg):
            out(c)


def candle_rows(cache):
    """(rows, counts, why) from the Kalshi candle cache: one row every 5 minutes inside the game, per game-winner market."""
    K = importlib.import_module("kalshi_history_replay")
    cache = Path(cache).expanduser()
    if not (cache / "lists").is_dir():
        return None, None, "no Kalshi history cache at that folder (the dev Mac has one; the repo does not)"
    rows, cnt = [], {}
    for sport, series in K.SPORTS.items():
        f = cache / "lists" / (series["game"] + ".json.gz")
        if not f.exists():
            continue
        ok, _ = K.prep(K.read_gz(f))
        c = cnt.setdefault(sport, {"markets": 0, "with_candles": 0})
        for m in ok:
            c["markets"] += 1
            cf = K.candle_file(cache, m["ticker"])
            if not cf.exists():
                continue
            crow = K.read_gz(cf).get("rows")
            if not crow:
                continue
            s = K.Series(crow)
            c["with_candles"] += 1
            kick = K.kick_of(m, sport)[0]
            span = m["close"] - kick
            if span <= 0:
                continue
            y = 1.0 if m["settle"] >= 10000 else 0.0
            t = kick
            while t < m["close"]:
                i = s.idx(t)
                if i is not None and s.bid_fresh(i, t) and s.ask_fresh(i, t) and s.bid[i] < s.ask[i]:
                    rows.append({"sport": sport, "game": K.game_key(m), "ts": t, "frac": (m["close"] - t) / span, "y": y,
                                 "bid": s.bid[i] / 10000.0, "ask": s.ask[i] / 10000.0,
                                 "p": {"mid": (s.bid[i] + s.ask[i]) / 20000.0}})
                t += GRID_S
    return rows, cnt, None


def report_candles(rows, cnt, boot, out):
    for sp, c in sorted(cnt.items()):
        out("RESULT candles sport=%s markets=%d with_candles=%d (time left is hindsight: measured to the close)" % (sp, c["markets"], c["with_candles"]))
    for sp in sorted({r["sport"] for r in rows}):
        srows = [r for r in rows if r["sport"] == sp]
        for name, lo, hi in (("all", -1.0, 9.0),) + tuple((n, a, b) for a, b, n in BUCKETS):
            sub = [r for r in srows if lo <= r["frac"] < hi]
            g = per_game(sub, lambda r, s: r["p"][s], ("mid",))
            n = sum(x["n"] for x in g.values())
            if len(g) < HIDE_N or not n:
                out("RESULT candles_mid sport=%s bucket=%s hidden=n<%d_games" % (sp, name, HIDE_N))
                continue
            costs = [exit_cost_c(r["bid"], r["ask"]) for r in sub]
            out("RESULT candles_mid sport=%s bucket=%s games=%d rows=%d brier_mid=%s logloss_mid=%s exit_cost_median_c=%.2f exit_cost_mean_c=%.2f"
                % (sp, name, len(g), n, f4(sum(x["mid"][0] for x in g.values()) / n), f4(sum(x["mid"][1] for x in g.values()) / n),
                   med(costs), sum(costs) / len(costs)))
        for c in calibration(srows, lambda r: r["p"]["mid"], "RESULT candles_calibration sport=%s src=mid" % sp):
            out(c)


# ---------------------------------------------------------------- main
def run(db, candles, boot, out=print, shadow=True, hist=True):
    """The whole report from an open sqlite connection (or None) and a candle-cache folder (or None). Returns the lines."""
    lines = []

    def emit(s):
        lines.append(s)
        out(s)
    if db is not None and shadow:
        rows, why = load_shadow(db)
        if why:
            emit("RESULT shadow SKIPPED %s" % why)
        elif not rows:
            emit("RESULT shadow SKIPPED no settled rows yet (wp_shadow joined to wp_outcome is empty)")
        else:
            emit("RESULT shadow rows=%d games=%d (all settled rows; scored on rows with mid, model and ESPN present)"
                 % (len(rows), len({r["game"] for r in rows})))
            report_shadow(rows, boot, emit)
    if db is not None and hist:
        hrows, cnt, why = load_hist(db)
        if why:
            emit("RESULT hist SKIPPED %s" % why)
        else:
            report_hist(hrows, cnt, boot, emit)
    if candles:
        try:
            crows, cnt, why = candle_rows(candles)
        except (OSError, ValueError, KeyError) as err:
            crows, cnt, why = None, None, "the candle cache could not be read (%s)" % type(err).__name__
        if why:
            emit("RESULT candles SKIPPED %s" % why)
        else:
            report_candles(crows, cnt, boot, emit)
    return lines


def main(argv=None):
    ap = argparse.ArgumentParser(description="Offline, read-only: does a win-chance model beat the Kalshi mid out of sample?")
    ap.add_argument("--db", help="a combo_history.db (opened read-only), or a copy of one")
    ap.add_argument("--source", choices=("db",), help="db: read the tables from the production Mac (SELECT only, 30 requests a minute)")
    ap.add_argument("--candles", nargs="?", const=str(DEFAULT_CACHE), help="Kalshi candle cache folder (default ~/dev/research/kalshi-history)")
    ap.add_argument("--no-shadow", action="store_true", help="skip the wp_shadow report")
    ap.add_argument("--no-hist", action="store_true", help="skip the wp_hist report (it is the slow table over --source db)")
    ap.add_argument("--hist-rows", type=int, default=250000, help="--source db: most wp_hist rows to read")
    ap.add_argument("--boot", type=int, default=1000, help="bootstrap resamples")
    a = ap.parse_args(argv)
    if a.db and a.source:
        ap.error("use --db or --source db, not both")
    if not (a.db or a.source or a.candles):
        ap.error("give --db FILE, --source db or --candles")
    db = None
    try:
        if a.db:
            db = X.open_ro(a.db)
        elif a.source:
            db = remote_db(not a.no_hist, a.hist_rows, log=lambda s: print("#", s, file=sys.stderr))
    except FileNotFoundError:
        print("RESULT db SKIPPED history file not found")
    except SystemExit as err:
        print("RESULT db SKIPPED the production Mac is not set up for this machine (%s)" % str(err).splitlines()[0][:80])
    except Exception as err:                                    # the Mac was unreachable, refused, or answered nonsense
        print("RESULT db SKIPPED the production tables could not be read (%s: %s)" % (type(err).__name__, str(err)[:120]))
    run(db, a.candles, a.boot, shadow=not a.no_shadow, hist=not a.no_hist)
    return 0


if __name__ == "__main__":
    sys.exit(main())
