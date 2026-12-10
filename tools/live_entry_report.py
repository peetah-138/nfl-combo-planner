#!/usr/bin/env python3
"""In-game trading S0 (docs/design/in_game_trading.md): does ANY live-entry idea clear its costs out of sample? Offline, READ-ONLY, MEASURE ONLY.
Nothing here, and nothing the engine does with its output, drives a buy, sale, size, switch or veto.

    python3 tools/live_entry_report.py [--ticks ~/combowatch/live_ticks.db] [--history-db ~/combowatch/combo_history.db] [--shadow ~/combowatch/live_entry_shadow.db] [--json]

Opens its files with `?mode=ro`; never writes, never calls Kalshi or ESPN. Prints `RESULT` lines: counts, cents and percents only (prices
are 0..1 inside, cents outside; no tickers, dates, balances or dollar amounts).

What it computes (design section 5.1):
  1. data audit and the round-trip COST table (fee + gap + 1 cent, by price bucket)
  2. LEAD/LAG audit: does the book move BEFORE our score feed shows the event? (decides whether E1 "follow the score" can work at all)
  3. event studies E1 (reaction after a score change, follow or fade) and E2 (fade an unexplained jump), with latency sensitivity
  4. E3 calibration by price bucket (ask vs realised win rate) and the E3 strategy (buy in a bucket, hold to settlement)
  5. counts only for E5 (ladder arithmetic after fees); E4 is the live_q_stack_report's job
  6. the success-criteria VERDICT per league and strategy, or COLLECTING when the data is too thin

Method. The unit is the GAME (whole games are resampled in the bootstrap; trades in one game are not independent). Games are split by the day
of their first quote: the EARLIER ~60% of days are the training fold, the rest the untouched holdout, so no game is on both sides and the
future never trains the past. The cell (strategy parameters x exit horizon) is chosen on TRAIN only at 10 s latency and 1 cent slippage, then
judged ONCE on the holdout. Entry = first ask at or after signal time + latency (within 20 s), exit = the bid in force at the horizon (a
fee on each side) or settlement (one fee). Every cell tried is counted. The null shifts each trigger to a random time inside the same game
(same side, same states, no signal) and the cell must beat the null's 95th percentile too.
"""
import argparse
import bisect
import json
import math
import os
import random
import re
import sqlite3
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent


def _fee_rate():
    """Kalshi's fee rate, read from the engine's own line (`FEE_RATE = 0.07`) so there is ONE number; 0.07 if the engine file is not beside us."""
    try:
        m = re.search(r"^FEE_RATE\s*=\s*([0-9.]+)", (HERE.parent / "nfl_combo_planner.py").read_text(errors="replace"), re.M)
        return float(m.group(1)) if m else 0.07
    except OSError:
        return 0.07


FEE_RATE = _fee_rate()


def fee(p):
    """The engine's single_fee(p) without the per-order rounding: FEE_RATE * p * (1 - p) per contract (0..1 units)."""
    return FEE_RATE * p * (1.0 - p)


ET_SHIFT_S = 5 * 3600
EVENT = re.compile(r"^\d{2}[A-Z]{3}\d{2}(?:\d{4})?([A-Z]{4,14}?)(?:G?\d)?$")      # the engine's _LR_EVENT: the teams are the letters
SLIP = 0.01                       # extra cents of slippage on entry, as the success criteria say
LATENCIES = (2.0, 5.0, 10.0, 20.0)
CRIT_LATENCY = 10.0
HORIZONS = (15.0, 30.0, 60.0, 120.0, 300.0, None)      # None = hold to settlement
MAX_WAIT = 20.0                   # the entry row must come within this many seconds of signal + latency
MAX_STALE = 30.0                  # the book row used for an exit may be at most this old
TRAIN_SHARE = 0.6
TINY_F = 0.02                     # the fixed tiny sizing fraction for log-growth
MIN_GAMES, MIN_SIGNALS, MIN_DAYS = 40, 150, 5
MIN_TRAIN_SIGNALS = 20            # a cell needs this many training signals to be eligible for selection
REFUTE_SIGNALS = 200
BUCKETS = ((0.0, 0.10), (0.10, 0.25), (0.25, 0.50), (0.50, 0.75), (0.75, 0.90), (0.90, 1.01))
E3_BUCKETS = ((0.05, 0.15), (0.15, 0.30), (0.30, 0.50), (0.50, 0.70), (0.70, 0.85), (0.85, 0.97))
E2_JUMPS, E2_WINDOWS = (0.03, 0.05, 0.08), (10.0, 30.0)
E3_MAX_ENTRIES, E3_SPACING = 4, 120.0     # up to 4 entries per game and bucket, 2 minutes apart (one bet really: the bootstrap is by game)


def day_of(ts):
    return int((ts - ET_SHIFT_S) // 86400)


def c(x):
    """0..1 price (or net) to cents text."""
    return "n/a" if x is None else "%.2f" % (x * 100.0)


def pct(x):
    return "n/a" if x is None else "%.1f" % (x * 100.0)


# ---------------------------------------------------------------- loading (read-only)
def ro(path):
    return sqlite3.connect(Path(os.path.expanduser(path)).absolute().as_uri() + "?mode=ro", uri=True, timeout=3)


def has_cols(db, table, cols):
    have = {r[1] for r in db.execute("pragma table_info(%s)" % table).fetchall()}
    return bool(have) and all(x in have for x in cols)


class Series:
    """One market's quote record: parallel lists, time ordered. Prices are 0..1 or None."""
    __slots__ = ("ticker", "tail", "ts", "bid", "ask", "y")

    def __init__(self, ticker, tail):
        self.ticker, self.tail, self.ts, self.bid, self.ask, self.y = ticker, tail, [], [], [], None

    def mid_at(self, t):
        """(mid, row age) of the last two-sided row at or before t, else (None, None)."""
        i = bisect.bisect_right(self.ts, t) - 1
        while i >= 0:
            if self.bid[i] is not None and self.ask[i] is not None:
                return (self.bid[i] + self.ask[i]) / 2.0, t - self.ts[i]
            i -= 1
        return None, None


class Game:
    __slots__ = ("league", "event", "day", "series", "main", "states", "span", "first", "last")


def load(ticks_path, history_path=None):
    """([Game], audit). A Game is one event (both team markets) joined to its lt_game state rows by league, the two team codes and time overlap;
    `main` is the one market with the most quote rows (the sibling reports do the same). Events with no state rows are counted, not guessed."""
    audit = {"events": 0, "no_state": 0, "outcomes": 0, "quote_rows": 0}
    db = ro(ticks_path)
    try:
        if not (has_cols(db, "lt_quote", ["ts", "ticker", "league", "game", "bid", "ask"])
                and has_cols(db, "lt_game", ["ts", "league", "game", "team_a", "team_b", "score_a", "score_b", "frac"])):
            return [], dict(audit, why="the recorder file lacks lt_quote or lt_game")
        quotes = {}
        for ts, tk, lg, ev, bid, ask in db.execute("select ts, ticker, league, game, bid, ask from lt_quote order by ts"):
            tk = str(tk)
            if tk.count("-") < 2:
                continue
            s = quotes.setdefault((lg, str(ev).upper()), {}).setdefault(tk, Series(tk, tk.rsplit("-", 1)[-1].upper()))
            s.ts.append(float(ts))
            s.bid.append(bid if bid is not None and 0.0 <= bid <= 1.0 else None)
            s.ask.append(ask if ask is not None and 0.0 <= ask <= 1.0 else None)
            audit["quote_rows"] += 1
        states = {}
        for ts, lg, gid, a, b, sa, sb, frac in db.execute("select ts, league, game, team_a, team_b, score_a, score_b, frac from lt_game order by ts"):
            states.setdefault((lg, gid), []).append((float(ts), str(a).upper(), str(b).upper(), sa, sb, frac))
    finally:
        db.close()
    outcomes = {}
    if history_path and os.path.exists(os.path.expanduser(history_path)):
        hdb = ro(history_path)
        try:
            if has_cols(hdb, "wp_outcome", ["ticker", "outcome"]):
                outcomes = {t: (1 if o == "yes" else 0) for t, o in hdb.execute("select ticker, outcome from wp_outcome") if o in ("yes", "no")}
        finally:
            hdb.close()
    games = []
    for (lg, ev), tks in quotes.items():
        audit["events"] += 1
        m = EVENT.match(ev.rsplit("-", 1)[-1])
        q0 = min(s.ts[0] for s in tks.values())
        q1 = max(s.ts[-1] for s in tks.values())
        best, over = None, 0.0
        for (lg2, gid), ss in states.items():
            if lg2 != lg or not m:
                continue
            a, b = ss[0][1], ss[0][2]
            if m.group(1) not in (a + b, b + a):
                continue
            o = min(q1, ss[-1][0]) - max(q0, ss[0][0])
            if o > over:
                best, over = ss, o
        if best is None:
            audit["no_state"] += 1
            continue
        g = Game()
        g.league, g.event, g.series, g.states = lg, ev, tks, best
        g.first, g.last = q0, q1
        g.day = day_of(q0)
        g.span = (best[0][0], best[-1][0])
        for s in tks.values():
            if s.ticker in outcomes:
                s.y = outcomes[s.ticker]
                audit["outcomes"] += 1
        a, b = best[0][1], best[0][2]
        mine = [s for s in tks.values() if s.tail in (a, b)] or list(tks.values())
        g.main = max(mine, key=lambda s: (len(s.ts), s.ticker))
        games.append(g)
    games.sort(key=lambda g: (g.first, g.event))
    return games, audit


def split_days(games):
    """(train_days, holdout_days) by the day of each game's first quote: the earlier ~60% of distinct days train, the rest test."""
    days = sorted({g.day for g in games})
    if len(days) < 2:
        return set(days), set()
    k = min(len(days) - 1, max(1, int(math.ceil(len(days) * TRAIN_SHARE))))
    return set(days[:k]), set(days[k:])


# ---------------------------------------------------------------- one trade
def entry(s, side, t):
    """(row index, price paid 0..1) of the first row at or after t (within MAX_WAIT) with an executable price on this side."""
    i = bisect.bisect_left(s.ts, t)
    while i < len(s.ts) and s.ts[i] - t <= MAX_WAIT:
        p = s.ask[i] if side > 0 else (None if s.bid[i] is None else 1.0 - s.bid[i])
        if p is not None and 0.0 < p < 1.0:
            return i, p
        i += 1
    return None


def exit_value(s, side, t):
    """The price we could sell at (0..1) at time t: the bid in force (last row at or before t, under MAX_STALE old), or None. Never reads past t."""
    if not s.ts or t > s.ts[-1]:
        return None
    j = bisect.bisect_right(s.ts, t) - 1
    if j < 0 or t - s.ts[j] > MAX_STALE:
        return None
    q = s.bid[j] if side > 0 else (None if s.ask[j] is None else 1.0 - s.ask[j])
    return q if q is not None and 0.0 <= q <= 1.0 else None


def trade(s, side, t, lat, h, slip=SLIP):
    """(net, settle_net, cost) per contract in 0..1 units, or None. cost = price paid + its fee + slippage (the basis). h None = hold to settlement."""
    e = entry(s, side, t + lat)
    if e is None:
        return None
    i, p = e
    cost = p + fee(p) + slip
    settle = None if s.y is None else (s.y if side > 0 else 1 - s.y) - cost
    if h is None:
        return None if settle is None else (settle, settle, cost)
    q = exit_value(s, side, s.ts[i] + h)
    if q is None:
        return None
    return q - fee(q) - cost, settle, cost


# ---------------------------------------------------------------- triggers
def e1_triggers(g):
    """[(side_if_follow, size_class, t)] one per score change where exactly one side scored (size 1 or 2+ points), on the game's main market."""
    out, prev = [], None
    a = g.states[0][1]
    for ts, _a, _b, sa, sb, _f in g.states:
        if sa is None or sb is None:
            continue
        if prev is not None:
            da, db_ = sa - prev[0], sb - prev[1]
            if (da > 0) != (db_ > 0) and da >= 0 and db_ >= 0:
                scorer = a if da > 0 else g.states[0][2]
                delta = max(da, db_)
                out.append((1 if g.main.tail == scorer else -1, "1" if delta == 1 else "2+", ts))
        prev = (sa, sb)
    return out


def e2_triggers(g, jump, window):
    """[(side, t)]: the mid moved by `jump` or more within `window` s, with NO state row in the previous max(20 s, window), then faded (buy the other way).
    Uses only rows at or before t. 60 s of quiet after each trigger."""
    s, out, last_t = g.main, [], -1e18
    st = [x[0] for x in g.states]
    for i, ts in enumerate(s.ts):
        if ts - last_t < 60.0 or s.bid[i] is None or s.ask[i] is None:
            continue
        now = (s.bid[i] + s.ask[i]) / 2.0
        before, _age = s.mid_at(ts - window)
        if before is None or abs(now - before) < jump:
            continue
        k = bisect.bisect_left(st, ts - max(20.0, window))
        if k < len(st) and st[k] <= ts:
            continue                                     # the score feed moved too: an event, not an unexplained jump
        out.append((-1 if now > before else 1, ts))
        last_t = ts
    return out


def e3_triggers(g, lo, hi):
    """[(side, t)] up to E3_MAX_ENTRIES: in play (inside the state record), the main market's ask in [lo, hi), spaced E3_SPACING apart. Buy yes."""
    s, out, last_t = g.main, [], -1e18
    for i, ts in enumerate(s.ts):
        if not g.span[0] <= ts <= g.span[1] or s.ask[i] is None or ts - last_t < E3_SPACING:
            continue
        if lo <= s.ask[i] < hi:
            out.append((1, ts))
            last_t = ts
            if len(out) >= E3_MAX_ENTRIES:
                break
    return out


def cells():
    """Every (strategy, params) trigger set times every exit horizon: the pre-registered grid. Returns [(label, strategy, params, h)]."""
    out = []
    for size in ("1", "2+"):
        for d in ("follow", "fade"):
            for h in HORIZONS:
                out.append(("E1 size=%s %s exit=%s" % (size, d, "settle" if h is None else "%ds" % h), "E1", (size, d), h))
    for j in E2_JUMPS:
        for w in E2_WINDOWS:
            for h in HORIZONS:
                out.append(("E2 jump=%dc window=%ds exit=%s" % (round(j * 100), w, "settle" if h is None else "%ds" % h), "E2", (j, w), h))
    for lo, hi in E3_BUCKETS:
        out.append(("E3 ask %d-%dc hold to settle" % (round(lo * 100), round(hi * 100)), "E3", (lo, hi), None))
    return out


def triggers_for(g, strat, params, cache):
    key = (id(g), strat, params)
    if key not in cache:
        if strat == "E1":
            cache[key] = [(sd if params[1] == "follow" else -sd, t) for sd, sz, t in e1_triggers(g) if sz == params[0]]
        elif strat == "E2":
            cache[key] = e2_triggers(g, params[0], params[1])
        else:
            cache[key] = e3_triggers(g, params[0], params[1])
    return cache[key]


# ---------------------------------------------------------------- statistics
def per_game(trades):
    """{game index: [sum, count]} of a field list of (game index, value)."""
    out = {}
    for gi, v in trades:
        a = out.setdefault(gi, [0.0, 0])
        a[0] += v
        a[1] += 1
    return out


def boot_mean(pg, rng, draws):
    """(mean, lo, hi): the pooled mean of a per-game {gi: [sum, n]}, with the game-resampled 95% range."""
    items = list(pg.values())
    n_all = sum(x[1] for x in items)
    if not items or not n_all:
        return None, None, None
    mean = sum(x[0] for x in items) / n_all
    ms, G = [], len(items)
    for _ in range(draws):
        s = n = 0
        for _k in range(G):
            x = items[rng.randrange(G)]
            s += x[0]
            n += x[1]
        ms.append(s / n if n else 0.0)
    ms.sort()
    return mean, ms[int(0.025 * (len(ms) - 1))], ms[int(math.ceil(0.975 * (len(ms) - 1)))]


def run_cell(games, strat, params, h, lat, tcache, slip=SLIP, shift=None):
    """[(game index, net, settle, cost)] over `games` (list of (index, Game)). `shift(g, t)` replaces each trigger time (the null)."""
    out = []
    for gi, g in games:
        for side, t in triggers_for(g, strat, params, tcache):
            if shift is not None:
                t = shift(g, strat, params, h, lat, t)
                if t is None:
                    continue
            r = trade(g.main, side, t, lat, h, slip)
            if r is not None:
                out.append((gi, r[0], r[1], r[2]))
    return out


def make_shift(rng):
    def shift(g, strat, params, h, lat, t):
        s = g.main
        if strat == "E3":
            rows = [i for i, ts in enumerate(s.ts) if g.span[0] <= ts <= g.span[1] and s.ask[i] is not None]
            return None if not rows else s.ts[rows[rng.randrange(len(rows))]] - lat
        lo, hi = s.ts[0], s.ts[-1] - (h or 0.0) - lat - MAX_WAIT
        return None if hi <= lo else rng.uniform(lo, hi)
    return shift


def log_growth(trades, f, rng, draws):
    """Game-clustered mean of log(1 + f * r), r = net / cost basis per trade."""
    pg = {}
    for gi, net, _st, cost in trades:
        a = pg.setdefault(gi, [0.0, 0])
        a[0] += math.log(max(1e-9, 1.0 + f * (net / cost)))
        a[1] += 1
    return boot_mean(pg, rng, draws)


def verdict_for(league, strat, tr_games, ho_games, cs, rng, boots, nulls, lead_lag):
    """The success-criteria verdict for one (league, strategy). Returns a dict (verdict COLLECTING / PASS / FAIL / REFUTED, counts, the reasons)."""
    mine = [x for x in cs if x[1] == strat]
    tcache = {}
    best = None
    for label, _s, params, h in mine:                      # choose on TRAIN only, at the criterion latency
        tr = run_cell(tr_games, strat, params, h, CRIT_LATENCY, tcache)
        if len(tr) >= MIN_TRAIN_SIGNALS:
            m = sum(x[1] for x in tr) / len(tr)
            if best is None or m > best[0]:
                best = (m, len(tr), label, params, h, tr)
    out = {"league": league, "strategy": strat, "cells_tried": len(mine)}
    ho = []
    if best is not None:
        ho = run_cell(ho_games, strat, best[3], best[4], CRIT_LATENCY, tcache)
    games_by = dict(ho_games)
    ho_games_n = len({x[0] for x in ho})
    ho_days = len({games_by[x[0]].day for x in ho})
    out.update(train_signals=best[1] if best else 0, holdout_signals=len(ho), holdout_games=ho_games_n, holdout_days=ho_days)
    short = []
    if best is None:
        short.append("no cell has %d training signals" % MIN_TRAIN_SIGNALS)
    if ho_games_n < MIN_GAMES:
        short.append("games %d of %d" % (ho_games_n, MIN_GAMES))
    if len(ho) < MIN_SIGNALS:
        short.append("signals %d of %d" % (len(ho), MIN_SIGNALS))
    if ho_days < MIN_DAYS:
        short.append("days %d of %d" % (ho_days, MIN_DAYS))
    if short:
        out.update(verdict="COLLECTING", reasons=short)
        return out
    out["cell"] = best[2]
    tr_mean = best[0]
    mean, lo, hi = boot_mean(per_game([(x[0], x[1]) for x in ho]), rng, boots)
    # the null: same triggers moved to random times inside the same game (same side), the pooled mean per draw
    nm = []
    for _ in range(nulls):
        t = run_cell(ho_games, strat, best[3], best[4], CRIT_LATENCY, tcache, shift=make_shift(rng))
        if t:
            nm.append(sum(x[1] for x in t) / len(t))
    nm.sort()
    null95 = nm[int(math.ceil(0.95 * (len(nm) - 1)))] if nm else None
    # latency grid on the holdout (per game means), slippage unchanged
    lat_means = {}
    for L in LATENCIES:
        t = run_cell(ho_games, strat, best[3], best[4], L, tcache)
        lat_means[L] = (sum(x[1] for x in t) / len(t)) if t else None
    with_settle = [x for x in ho if x[2] is not None]
    hold = (sum(x[2] for x in with_settle) / len(with_settle)) if with_settle else None
    gs = {}
    for gi, net, _st, _c in ho:
        gs[gi] = gs.get(gi, 0.0) + net
    ds = {}
    for gi, net, _st, _c in ho:
        ds[games_by[gi].day] = ds.get(games_by[gi].day, 0.0) + net
    n = len(ho)
    drop_game = (sum(gs.values()) - max(gs.values())) / max(1, n - sum(1 for x in ho if x[0] == max(gs, key=gs.get)))
    top_day = max(ds, key=ds.get)
    drop_day = (sum(ds.values()) - ds[top_day]) / max(1, n - sum(1 for x in ho if games_by[x[0]].day == top_day))
    r2 = sum((x[1] / x[3]) ** 2 for x in ho) / n
    fq = max(0.0, min(0.25, 0.25 * (lo / max(1e-9, sum(x[3] for x in ho) / n)) / r2)) if lo and lo > 0 and r2 else 0.0
    g_tiny = log_growth(ho, TINY_F, rng, boots)
    g_q = log_growth(ho, fq, rng, boots) if fq > 0 else None
    crit = {}
    crit["feed_not_behind_book"] = not (strat == "E1" and best[3][1] == "follow" and lead_lag == "BOOK_LEADS")
    crit["bootstrap_lower_above_zero"] = lo is not None and lo > 0
    crit["beats_shifted_null"] = null95 is not None and lo is not None and lo > null95
    crit["beats_hold_to_settle_or_mid"] = (mean is not None and (best[4] is None and mean > 0 or hold is not None and mean > hold))
    crit["train_and_holdout_positive"] = tr_mean > 0 and mean is not None and mean > 0 and mean >= 0.5 * tr_mean
    crit["log_growth_lower_above_zero"] = g_tiny[1] is not None and g_tiny[1] > 0 and (g_q is None or (g_q[1] is not None and g_q[1] > 0))
    crit["stable_over_latency_grid"] = all(v is not None and v > 0 for L, v in lat_means.items() if L >= 5.0)
    crit["not_one_game_or_day"] = drop_game > 0 and drop_day > 0
    out.update(mean=mean, lo=lo, hi=hi, train_mean=tr_mean, null95=null95, hold=hold, lat=lat_means, g_tiny=g_tiny, g_q=g_q, f_q=fq,
               worst_game=min(gs.values()), worst_day=min(ds.values()), criteria=crit, drop_game=drop_game, drop_day=drop_day)
    if all(crit.values()):
        out["verdict"] = "PASS"
    elif hi is not None and hi <= 0 and n >= REFUTE_SIGNALS:
        out["verdict"] = "REFUTED"
    else:
        out["verdict"] = "FAIL"
    out["reasons"] = [k for k, v in crit.items() if not v]
    return out


# ---------------------------------------------------------------- audits
def lead_lag(games):
    """Per league: around each score change (our row's time T), the mid move toward the scorer in the 30 s BEFORE T versus the 30 s AFTER."""
    by = {}
    for g in games:
        s = g.main
        for sd, _sz, t in e1_triggers(g):
            m0, a0 = s.mid_at(t - 30.0)
            m1, a1 = s.mid_at(t)
            m2, a2 = s.mid_at(t + 30.0)
            if None in (m0, m1, m2):
                continue
            r = by.setdefault(g.league, {"pre": [], "post": [], "first": [], "censored": 0})
            r["pre"].append((m1 - m0) * sd)
            r["post"].append((m2 - m1) * sd)
            k = bisect.bisect_right(s.ts, t)
            hit = None
            while k < len(s.ts) and s.ts[k] - t <= 120.0:
                if s.bid[k] is not None and s.ask[k] is not None and abs((s.bid[k] + s.ask[k]) / 2.0 - m1) >= 0.01 - 1e-9:
                    hit = s.ts[k] - t
                    break
                k += 1
            if hit is None:
                r["censored"] += 1
            else:
                r["first"].append(hit)
    out = {}
    for lg, r in by.items():
        n = len(r["pre"])
        pre, post = sum(r["pre"]) / n, sum(r["post"]) / n
        fs = sorted(r["first"])
        if n < 30:
            v = "COLLECTING"
        elif pre >= 0.005 and pre >= 0.5 * max(post, 0.0):
            v = "BOOK_LEADS"
        else:
            v = "NO_BOOK_LEAD"
        out[lg] = {"events": n, "pre": pre, "post": post, "median_first_move_s": fs[len(fs) // 2] if fs else None, "censored": r["censored"], "verdict": v}
    return out


def audit_league(games):
    """Data audit and the round-trip cost table, from every quote row of the league's joined games."""
    rows = two = 0
    cost = {b: [0, 0.0, 0.0] for b in BUCKETS}              # n, spread sum, 2-fee sum (0..1 units)
    for g in games:
        for s in g.series.values():
            for i in range(len(s.ts)):
                rows += 1
                if s.bid[i] is None or s.ask[i] is None:
                    continue
                two += 1
                mid = (s.bid[i] + s.ask[i]) / 2.0
                for b in BUCKETS:
                    if b[0] <= mid < b[1]:
                        x = cost[b]
                        x[0] += 1
                        x[1] += s.ask[i] - s.bid[i]
                        x[2] += fee(s.ask[i]) + fee(s.bid[i])
                        break
    return rows, two, cost


def calibration(games, rng, boots):
    """E3 table: per ask bucket, the realised win rate against the ask, net of one fee, per entry (game-clustered range)."""
    out = []
    for lo, hi in BUCKETS:
        pg, wins, asks, n = {}, 0, 0.0, 0
        for gi, g in enumerate(games):
            s = g.main
            if s.y is None:
                continue
            for _side, t in e3_triggers(g, lo, hi):
                i = bisect.bisect_left(s.ts, t)
                p = s.ask[i]
                v = s.y - p - fee(p)
                a = pg.setdefault(gi, [0.0, 0])
                a[0] += v
                a[1] += 1
                wins += s.y
                asks += p
                n += 1
        if n:
            m, l, h = boot_mean(pg, rng, boots)
            out.append({"bucket": (lo, hi), "n": n, "games": len(pg), "ask": asks / n, "win": wins / n, "net": m, "lo": l, "hi": h})
    return out


def ladder_counts(games):
    """E5, counts only: instants where both teams' asks plus both fees are under 1 (buy both sides, paid either way)."""
    n = best = 0
    games_hit = set()
    for gi, g in enumerate(games):
        ss = [s for s in g.series.values() if s.tail in (g.states[0][1], g.states[0][2])]
        if len(ss) != 2:
            continue
        a, b = ss
        for i, ts in enumerate(a.ts):
            if a.ask[i] is None:
                continue
            j = bisect.bisect_right(b.ts, ts) - 1
            if j < 0 or ts - b.ts[j] > 10.0 or b.ask[j] is None:
                continue
            edge = 1.0 - (a.ask[i] + b.ask[j] + fee(a.ask[i]) + fee(b.ask[j]))
            if edge > 0:
                n += 1
                best = max(best, edge)
                games_hit.add(gi)
    return n, best, len(games_hit)


# ---------------------------------------------------------------- the S1 shadow log (read-only)
SHADOW_COLS = ("league", "game", "strategy", "ts", "ent10_c", "net30_c", "net2m_c", "net10m_c", "settle_net_c", "settle_src", "guards", "cost_exit_c", "cost_settle_c", "spread_c")
SHADOW_MIN_GAMES, SHADOW_MIN_SIGNALS, SHADOW_MIN_DAYS = 30, 150, 5      # design S1 exit: 500+ signals over 30+ games in one league; the verdict floor is lower so the first numbers show


def shadow_report(path, say, boots=500, seed=7):
    """Per (league, strategy): signals, games, days, realised cents after costs at +30 s / +2 min / +10 min and at settlement, game-clustered 95% range.
    Reads the table `live_entry_shadow` that the engine's shadow thread fills (nothing here writes it). Verdict: COLLECTING until the floor is met,
    then NOT YET (the range's low end is not above zero) or CANDIDATE (it is). CANDIDATE is only in-sample: S0's holdout and null still decide."""
    if not path or not os.path.exists(os.path.expanduser(path)):
        say("RESULT live_entry_shadow COLLECTING reason=no shadow file yet")
        return {}
    db = ro(path)
    try:
        if not has_cols(db, "live_entry_shadow", SHADOW_COLS):
            say("RESULT live_entry_shadow COLLECTING reason=no shadow table yet")
            return {}
        rows = db.execute("select " + ", ".join(SHADOW_COLS) + " from live_entry_shadow").fetchall()
    finally:
        db.close()
    if not rows:
        say("RESULT live_entry_shadow COLLECTING reason=no shadow signals yet")
        return {}
    by = {}
    for r in rows:
        by.setdefault((r[0], r[2]), []).append(dict(zip(SHADOW_COLS, r)))
    out = {}
    rng = random.Random(seed)
    for (league, strat) in sorted(by):
        rs = by[(league, strat)]
        games = sorted({x["game"] for x in rs})
        gi = {g: i for i, g in enumerate(games)}
        days = {day_of(x["ts"]) for x in rs}
        info = {"signals": len(rs), "games": len(games), "days": len(days)}
        parts = []
        best_lo = None
        for key, label in (("net30_c", "net_30s"), ("net2m_c", "net_2m"), ("net10m_c", "net_10m"), ("settle_net_c", "net_settle")):
            vals = [(gi[x["game"]], x[key] / 100.0) for x in rs if x[key] is not None]
            mean, lo, hi = boot_mean(per_game(vals), rng, boots) if vals else (None, None, None)
            info[label] = {"n": len(vals), "mean_c": None if mean is None else mean * 100.0, "lo_c": None if lo is None else lo * 100.0}
            parts.append("%s_n=%d %s_c=%s %s_range_c=%s..%s" % (label, len(vals), label, c(mean), label, c(lo), c(hi)))
            if key in ("net2m_c", "net10m_c", "settle_net_c") and lo is not None and len(vals) >= SHADOW_MIN_SIGNALS:
                best_lo = lo if best_lo is None else max(best_lo, lo)
        n = len(rs)
        entered = [x for x in rs if x["ent10_c"] is not None]
        guards = sum(1 for x in rs if x["guards"])
        book = sum(1 for x in rs if x["settle_src"] == "book")
        cost = [x["cost_exit_c"] for x in rs if x["cost_exit_c"] is not None]
        scost = [x["cost_settle_c"] for x in rs if x["cost_settle_c"] is not None]
        short = []
        if len(games) < SHADOW_MIN_GAMES:
            short.append("games %d of %d" % (len(games), SHADOW_MIN_GAMES))
        if n < SHADOW_MIN_SIGNALS:
            short.append("signals %d of %d" % (n, SHADOW_MIN_SIGNALS))
        if len(days) < SHADOW_MIN_DAYS:
            short.append("days %d of %d" % (len(days), SHADOW_MIN_DAYS))
        if short:
            verdict = "COLLECTING"
        else:
            verdict = "CANDIDATE" if best_lo is not None and best_lo > 0 else "NOT_YET"
        info["verdict"] = verdict
        out[(league, strat)] = info
        say("RESULT live_entry_shadow league=%s strategy=%s %s signals=%d games=%d days=%d entered_pct=%s guards_ok_pct=%s book_settled_pct=%s cost_exit_c=%s cost_settle_c=%s %s%s"
            % (league, strat, verdict, n, len(games), len(days), pct(len(entered) / n), pct(guards / n), pct(book / n),
               c(sum(cost) / len(cost) / 100.0 if cost else None), c(sum(scost) / len(scost) / 100.0 if scost else None), " ".join(parts),
               " reason=" + "; ".join(short) if short else ""))
    tot = {v: sum(1 for i in out.values() if i["verdict"] == v) for v in ("COLLECTING", "NOT_YET", "CANDIDATE")}
    say("RESULT live_entry_shadow_summary groups=%d collecting=%d not_yet=%d candidate=%d note=in-sample shadow log, cents per contract after fees and 1c slippage; entry priced %ds after the signal; CANDIDATE still needs the S0 holdout and null before any live slice"
        % (len(out), tot["COLLECTING"], tot["NOT_YET"], tot["CANDIDATE"], 10))
    return out


# ---------------------------------------------------------------- the report
def run(ticks, history, say, boots=1000, nulls=200, seed=7, as_json=False):
    games, au = load(ticks, history)
    res = {"leagues": {}, "summary": {}}
    if au.get("why"):
        say("RESULT live_entry_verdict COLLECTING reason=%s" % au["why"])
        return res
    say("RESULT live_entry_source events=%d joined_games=%d events_without_state=%d quote_rows=%d outcomes=%d note=measure only; no order, size or setting reads this"
        % (au["events"], len(games), au["no_state"], au["quote_rows"], au["outcomes"]))
    if not games:
        say("RESULT live_entry_verdict COLLECTING reason=no joined games yet")
        return res
    ll = lead_lag(games)
    cs = cells()
    counts = {"PASS": 0, "FAIL": 0, "COLLECTING": 0, "REFUTED": 0}
    for league in sorted({g.league for g in games}):
        gl = [g for g in games if g.league == league]
        rng = random.Random(seed)
        tr_days, ho_days = split_days(gl)
        idx = list(enumerate(gl))
        tr = [(i, g) for i, g in idx if g.day in tr_days]
        ho = [(i, g) for i, g in idx if g.day in ho_days]
        rows, two, cost = audit_league(gl)
        say("RESULT live_entry_audit league=%s games=%d days=%d quote_rows=%d two_sided_pct=%s train_games=%d holdout_games=%d"
            % (league, len(gl), len({g.day for g in gl}), rows, pct(two / rows if rows else None), len(tr), len(ho)))
        for b, (n, sp, f2) in cost.items():
            if n:
                say("RESULT live_entry_cost league=%s bucket=%d-%d%% quotes=%d gap_c=%s fees_c=%s round_trip_c=%s note=gap + both fees + 1c slippage is the edge to beat"
                    % (league, round(b[0] * 100), min(100, round(b[1] * 100)), n, c(sp / n), c(f2 / n), c(sp / n + f2 / n + SLIP)))
        l = ll.get(league)
        if l:
            say("RESULT live_entry_leadlag league=%s %s events=%d move_before_c=%s move_after_c=%s median_first_move_s=%s no_move_in_120s=%d"
                % (league, l["verdict"], l["events"], c(l["pre"]), c(l["post"]),
                   "n/a" if l["median_first_move_s"] is None else "%.0f" % l["median_first_move_s"], l["censored"]))
        else:
            say("RESULT live_entry_leadlag league=%s COLLECTING events=0" % league)
        for r in calibration(gl, rng, min(boots, 500)):
            say("RESULT live_entry_calibration league=%s ask=%d-%d%% entries=%d games=%d mean_ask_c=%s win_pct=%s net_after_fee_c=%s range_c=%s..%s"
                % (league, round(r["bucket"][0] * 100), min(100, round(r["bucket"][1] * 100)), r["n"], r["games"], c(r["ask"]), pct(r["win"]),
                   c(r["net"]), c(r["lo"]), c(r["hi"])))
        n5, best5, g5 = ladder_counts(gl)
        say("RESULT live_entry_e5 league=%s ladder_opportunities=%d games=%d best_edge_c=%s note=counts only" % (league, n5, g5, c(best5 if n5 else None)))
        res["leagues"][league] = {}
        for strat in ("E1", "E2", "E3"):
            v = verdict_for(league, strat, tr, ho, cs, rng, boots, nulls, (l or {}).get("verdict"))
            res["leagues"][league][strat] = v
            counts[v["verdict"]] += 1
            line = ("RESULT live_entry_verdict league=%s strategy=%s %s cells_tried=%d holdout_games=%d holdout_days=%d holdout_signals=%d"
                    % (league, strat, v["verdict"], v["cells_tried"], v["holdout_games"], v["holdout_days"], v["holdout_signals"]))
            if v["verdict"] == "COLLECTING":
                line += " reason=" + "; ".join(v["reasons"])
            else:
                line += (" cell=\"%s\" net_c=%s range_c=%s..%s null95_c=%s train_net_c=%s hold_to_settle_c=%s latency_c=%s growth_pct_tiny=%s..%s worst_game_c=%s worst_day_c=%s"
                         % (v["cell"], c(v["mean"]), c(v["lo"]), c(v["hi"]), c(v["null95"]), c(v["train_mean"]), c(v["hold"]),
                            "/".join(c(v["lat"][L]) for L in LATENCIES), pct(v["g_tiny"][1]), pct(v["g_tiny"][2]), c(v["worst_game"]), c(v["worst_day"])))
                if v["reasons"]:
                    line += " failed=" + ",".join(v["reasons"])
            say(line)
    say("RESULT live_entry_summary leagues=%d pass=%d fail=%d refuted=%d collecting=%d note=PASS is a candidate for a shadow recorder (S1), never a switch; E4 is read in live_q_stack_report.py"
        % (len(res["leagues"]), counts["PASS"], counts["FAIL"], counts["REFUTED"], counts["COLLECTING"]))
    res["summary"] = counts
    if as_json:
        say(json.dumps(res, default=str, sort_keys=True))
    return res


def main(argv=None, say=print):
    ap = argparse.ArgumentParser(description="In-game trading S0: does any live-entry idea clear its costs out of sample? (offline, read-only, measure only)")
    ap.add_argument("--ticks", default=os.path.expanduser("~/combowatch/live_ticks.db"), help="the recorder's live_ticks.db (lt_quote + lt_game)")
    ap.add_argument("--history-db", default=os.path.expanduser("~/combowatch/combo_history.db"), help="history db with wp_outcome (who won)")
    ap.add_argument("--shadow", default=None, help="the engine's live_entry_shadow.db (S1); default: beside --ticks")
    ap.add_argument("--boots", type=int, default=1000)
    ap.add_argument("--nulls", type=int, default=200)
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--json", action="store_true", help="also print the full result as one JSON line")
    a = ap.parse_args(argv)
    shadow = a.shadow or os.path.join(os.path.dirname(os.path.expanduser(a.ticks)), "live_entry_shadow.db")
    if not os.path.exists(os.path.expanduser(a.ticks)):
        say("RESULT live_entry_verdict COLLECTING reason=no recorder file")
        shadow_report(shadow, say, min(a.boots, 500), a.seed)
        return 1
    run(a.ticks, a.history_db, say, a.boots, a.nulls, a.seed, a.json)
    shadow_report(shadow, say, min(a.boots, 500), a.seed)
    return 0


if __name__ == "__main__":
    sys.exit(main())
