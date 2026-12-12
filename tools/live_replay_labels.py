#!/usr/bin/env python3
"""Per-second replay labeller (issue #1177, North Star PR 6). Offline, READ-ONLY, MEASURE ONLY. Turns the live recorder's ticks plus settled
outcomes into one labelled table, so in-game ideas get evidence from every second of every recorded game instead of one label per settled bet.
Nothing here, and nothing the engine does with its output, drives a buy, sale, size, switch or veto.

    python3 tools/live_replay_labels.py [--ticks ~/combowatch/live_ticks.db] [--history-db ~/combowatch/combo_history.db]
                                        [--out labels.csv[.gz]] [--events-out events.csv[.gz]] [--step 1] [--latency 10] [--cost-c 4.5] [--json]

Opens its files with `?mode=ro`; never writes them, never calls Kalshi or ESPN. It reads games with the loader of `live_entry_report.py`
(one pooled table across leagues; the day split is the same earlier ~60% / later ~40%). Output rows carry no ticker, date or dollar amount:
games are numbered, days are counted from the first day, prices are cents.

The table (one row per game per `--step` seconds, on the game's main market):
  FEATURES at time t, using only rows at or before t (walk-forward safe): league, game, day, fold (train|holdout), t (s since the first quote),
    frac (share of game left, last state row at or before t), margin (main team's score minus the other's), bid, ask, mid, spread_c,
    since_event_s and last event (side, size), mid_chg_60 (mid now minus mid 60 s ago, cents), y (the main market's outcome, once settled).
  DECISIONS (a simple, neutral rule each; 0 = no, +1 / -1 = buy yes / buy no): follow_side (0-30 s after a score change, buy the scorer),
    fade_side (same window, buy the other way), dip_side (mid moved 5c+ in 60 s with no score change in that time: buy the move's reverse).
  LABELS (look forward from t; they are not features): fwd_mid_{15,60,300} (cents, yes side); buy_net_{yes,no}_{15,60,300,settle} (cents per
    contract: entry at the first ask at or after t + latency, exit at the bid at the horizon or settlement, a fee each side and 1c slippage,
    the real spread inside) and sell_gain_{yes,no}_{15,60,300,settle} (cents: selling now beat holding to the horizon or settlement, after the fee
    and 1c slippage; positive = selling now was right). `label_end` is the last second any label of the row looks at: a learner must not
    train on a row whose label_end is past the time it is being used (purge). Missing = blank, never guessed.
EVENTS table (one row per score change): size, side, mid move toward the scorer before (30 s) and after (5/10/30/60 s) the score row, and
  lag_s = when the book first moved 2c toward the scorer, relative to our score row (negative = the book led our feed; blank = it never did).

SUMMARY (RESULT lines): rows, games, days, per fold; per decision rule the forward results (pooled and per league, game-resampled 95% range);
the evidence speed: independent decisions per day from replay (one per rule hit per game per 60 s) against one label per settled game, how long
each waits for its label, and the speed-up. Descriptive: there is no PASS or FAIL here, the gates stay in live_entry_report.py.
"""
import argparse
import bisect
import csv
import gzip
import json
import os
import random
import statistics
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import live_entry_report as LE  # noqa: E402  (the same loader, cost model and bootstrap, so there is ONE number for each)

HORIZONS = (15, 60, 300)
EVENT_WINDOW = 30.0               # a score change drives the follow / fade decisions for this many seconds
DIP_JUMP, DIP_WINDOW = 0.05, 60.0
LAG_MOVE = 0.02                   # the book "moved" when the mid is 2c toward the scorer
LAG_BEFORE, LAG_AFTER = 30.0, 60.0
THIN_S = 60.0                     # decisions closer than this in one game share a label window, so they count once
MIN_BOOT_GAMES = 5

FEATURES = ["league", "game", "day", "fold", "t", "frac", "margin", "bid", "ask", "mid", "spread_c", "since_event_s", "last_event_side",
            "last_event_size", "mid_chg_60", "y"]
DECISIONS = ["follow_side", "fade_side", "dip_side"]
LABELS = (["fwd_mid_%d" % h for h in HORIZONS]
          + ["buy_net_%s_%s" % (sd, h) for sd in ("yes", "no") for h in HORIZONS + ("settle",)]
          + ["sell_gain_%s_%s" % (sd, h) for sd in ("yes", "no") for h in HORIZONS + ("settle",)] + ["label_end"])
COLUMNS = FEATURES + DECISIONS + LABELS
EVENT_COLUMNS = ["league", "game", "day", "fold", "size", "side", "before_30_c", "after_5_c", "after_10_c", "after_30_c", "after_60_c", "lag_s"]


def cents(x):
    return None if x is None else round(x * 100.0, 2)


def _states(g):
    """([ts], [(margin for the main team, frac)]) of the game's state rows, time ordered."""
    a = g.states[0][1]
    mine_a = g.main.tail == a
    ts, vals = [], []
    for t, _a, _b, sa, sb, frac in g.states:
        ts.append(t)
        m = None if sa is None or sb is None else (sa - sb if mine_a else sb - sa)
        vals.append((m, frac))
    return ts, vals


def _mid(s, t):
    return s.mid_at(t)[0]


def game_events(g):
    """[(t, side_for_main (+1 the main team scored), size 1 or 2+)] from the state rows, using the same rule as the E1 study."""
    return [(t, sd, sz) for sd, sz, t in LE.e1_triggers(g)]


def event_rows(g, gi, fold, day0):
    """EVENT table rows for one game: the book's reaction around each score change, and when it moved against our score row."""
    s, out = g.main, []
    for t, sd, sz in game_events(g):
        ref, now = _mid(s, t - LAG_BEFORE), _mid(s, t)
        row = {"league": g.league, "game": gi, "day": g.day - day0, "fold": fold, "size": sz, "side": sd,
               "before_30_c": None if ref is None or now is None else cents(sd * (now - ref))}
        for h in (5, 10, 30, 60):
            later = _mid(s, t + h)
            row["after_%d_c" % h] = None if later is None or now is None else cents(sd * (later - now))
        lag = None
        if ref is not None:
            i = bisect.bisect_left(s.ts, t - LAG_BEFORE)
            while i < len(s.ts) and s.ts[i] <= t + LAG_AFTER:
                if s.bid[i] is not None and s.ask[i] is not None and sd * ((s.bid[i] + s.ask[i]) / 2.0 - ref) >= LAG_MOVE:
                    lag = round(s.ts[i] - t, 1)
                    break
                i += 1
        row["lag_s"] = lag
        out.append(row)
    return out


def sell_gain(s, side, t, h):
    """Cents-in-0..1: selling at t beat holding to horizon h (None = settlement), both after the exit fee, selling now with the 1c slippage."""
    q0 = LE.exit_value(s, side, t)
    if q0 is None:
        return None
    now = q0 - LE.fee(q0) - LE.SLIP
    if h is None:
        if s.y is None:
            return None
        return now - (s.y if side > 0 else 1 - s.y)
    q = LE.exit_value(s, side, t + h)
    return None if q is None else now - (q - LE.fee(q))


def game_rows(g, gi, fold, day0, step, latency, last_end):
    """The labelled rows of one game. `last_end` = when the game's record ends (the earliest the outcome could be known)."""
    s = g.main
    sts, svals = _states(g)
    events = sorted(game_events(g))
    ev_ts = [e[0] for e in events]
    rows, seen = [], set()
    for i, t in enumerate(s.ts):
        b = int((t - g.first) // step)
        nxt = s.ts[i + 1] if i + 1 < len(s.ts) else None
        if nxt is not None and int((nxt - g.first) // step) == b:
            continue                                  # keep the LAST row of each step: it is the book as it stood at the end of that second
        if b in seen or s.bid[i] is None or s.ask[i] is None:
            continue
        seen.add(b)
        bid, ask = s.bid[i], s.ask[i]
        mid = (bid + ask) / 2.0
        k = bisect.bisect_right(sts, t) - 1
        margin, frac = (svals[k] if 0 <= k and g.span[0] <= t <= g.span[1] else (None, None))
        e = bisect.bisect_right(ev_ts, t) - 1
        since = None if e < 0 else round(t - ev_ts[e], 1)
        last = events[e] if e >= 0 else None
        m60, _age = s.mid_at(t - DIP_WINDOW)
        chg = None if m60 is None else mid - m60
        follow = fade = dip = 0
        if last is not None and t - last[0] <= EVENT_WINDOW:
            follow, fade = last[1], -last[1]
        if chg is not None and abs(chg) >= DIP_JUMP:
            if e < 0 or t - ev_ts[e] > DIP_WINDOW:    # no score change in the window: an unexplained move
                dip = -1 if chg > 0 else 1
        r = {"league": g.league, "game": gi, "day": g.day - day0, "fold": fold, "t": round(t - g.first, 1), "frac": frac, "margin": margin,
             "bid": cents(bid), "ask": cents(ask), "mid": cents(mid), "spread_c": cents(ask - bid), "since_event_s": since,
             "last_event_side": None if last is None else last[1], "last_event_size": None if last is None else last[2],
             "mid_chg_60": cents(chg), "y": s.y, "follow_side": follow, "fade_side": fade, "dip_side": dip}
        for h in HORIZONS:
            f, age = s.mid_at(t + h)
            r["fwd_mid_%d" % h] = None if f is None or t + h > s.ts[-1] or age > LE.MAX_STALE else cents(f - mid)
        for name, sd in (("yes", 1), ("no", -1)):
            for h in HORIZONS + ("settle",):
                hh = None if h == "settle" else float(h)
                tr = LE.trade(s, sd, t, latency, hh)
                r["buy_net_%s_%s" % (name, h)] = None if tr is None else cents(tr[0])
                r["sell_gain_%s_%s" % (name, h)] = cents(sell_gain(s, sd, t, hh))
        # a conservative upper bound on the last second any label reads: the longest entry wait plus horizon, or the end of the game for settlement
        r["label_end"] = round(max(t + latency + LE.MAX_WAIT + max(HORIZONS), last_end if s.y is not None else 0.0) - g.first, 1)
        rows.append(r)
    return rows


def build(ticks, history, step=1.0, latency=10.0):
    """(rows, events, games, audit). Reads both files read-only; every game is labelled on the main market."""
    games, audit = LE.load(ticks, history)
    if not games:
        return [], [], [], audit
    train, _hold = LE.split_days(games)
    day0 = min(g.day for g in games)
    rows, events = [], []
    for gi, g in enumerate(games):
        fold = "train" if g.day in train else "holdout"
        rows.extend(game_rows(g, gi, fold, day0, step, latency, g.last))
        events.extend(event_rows(g, gi, fold, day0))
    return rows, events, games, audit


def write_table(path, columns, rows):
    path = os.path.expanduser(path)
    op = gzip.open if path.endswith(".gz") else open
    with op(path, "wt", newline="") as f:
        w = csv.writer(f)
        w.writerow(columns)
        for r in rows:
            w.writerow(["" if r.get(c) is None else r.get(c) for c in columns])


# ---------------------------------------------------------------- summary
RULES = (("follow", "follow_side"), ("fade", "fade_side"), ("dip", "dip_side"))


def thin(rows, key):
    """Rows of one rule thinned so that two decisions in one game closer than THIN_S count once (their labels share the same minute)."""
    out, last = [], {}
    for r in rows:
        if not r[key]:
            continue
        if r["t"] - last.get(r["game"], -1e18) >= THIN_S:
            out.append(r)
            last[r["game"]] = r["t"]
    return out


def side_value(r, col, side):
    """The label of the side the rule buys (+1 yes, -1 no), in cents, or None."""
    return r["%s_%s_60" % (col, "yes" if side > 0 else "no")]


def rule_results(rows, rng, boots, cost_c):
    """{rule: {fold: {...}}}: independent decisions, mean executable net at 60 s with its game-resampled range, and the flat-cost view."""
    out = {}
    for name, key in RULES:
        out[name] = {}
        for fold in ("train", "holdout"):
            sub = thin([r for r in rows if r["fold"] == fold], key)
            nets, flats = [], []
            for r in sub:
                v = side_value(r, "buy_net", r[key])
                if v is not None:
                    nets.append((r["game"], v))
                f = r["fwd_mid_60"]
                if f is not None:
                    flats.append((r["game"], r[key] * f - cost_c))
            games = {gi for gi, _v in nets}
            mean, lo, hi = (None, None, None)
            if len(games) >= MIN_BOOT_GAMES:
                mean, lo, hi = LE.boot_mean(LE.per_game(nets), rng, boots)
            elif nets:
                mean = sum(v for _g, v in nets) / len(nets)
            out[name][fold] = {"n": len(sub), "labelled": len(nets), "games": len(games), "net_c": mean, "lo": lo, "hi": hi,
                               "flat_c": (sum(v for _g, v in flats) / len(flats)) if flats else None,
                               "share_pos": (sum(1 for _g, v in nets if v > 0) / len(nets)) if nets else None}
    return out


def evidence_speed(rows, games, day_count):
    """Independent labelled decisions per day from replay against one label per settled game, and how long each waits for its label."""
    settled = [g for g in games if g.main.y is not None]
    rep_n, waits = 0, []
    for name, key in RULES:
        rep_n += sum(1 for r in thin(rows, key) if r["fwd_mid_60"] is not None)
    for r in rows:
        if r["follow_side"] or r["fade_side"] or r["dip_side"]:
            g = games[r["game"]]
            waits.append(g.last - (g.first + r["t"]))
    days = max(1, day_count)
    rep_day, set_day = rep_n / float(days), len(settled) / float(days)
    return {"replay_decisions": rep_n, "settled_games": len(settled), "days": day_count, "replay_per_day": rep_day, "settle_per_day": set_day,
            "speedup": (rep_day / set_day) if set_day else None, "label_wait_replay_s": THIN_S,
            "label_wait_settle_s": statistics.median(waits) if waits else None}


def fmt(x, nd=2):
    return "n/a" if x is None else ("%." + str(nd) + "f") % x


def summarize(rows, events, games, audit, say, boots=300, seed=7, cost_c=4.5):
    """Print the RESULT lines and return the same facts as a dict."""
    res = {"rows": len(rows), "events": len(events), "games": len(games)}
    if not rows:
        say("RESULT live_replay_labels COLLECTING reason=no joined games rows=0 events=%d" % audit.get("events", 0))
        return res
    rng = random.Random(seed)
    days = sorted({(r["fold"], r["day"]) for r in rows})
    day_count = len({d for _f, d in days})
    leagues = sorted({r["league"] for r in rows})
    res["days"], res["leagues"] = day_count, leagues
    say("RESULT live_replay_labels rows=%d games=%d days=%d leagues=%s events=%d settled_games=%d cost_budget_c=%s"
        % (len(rows), len(games), day_count, ",".join(leagues), len(events), sum(1 for g in games if g.main.y is not None), fmt(cost_c, 1)))
    for fold in ("train", "holdout"):
        sub = [r for r in rows if r["fold"] == fold]
        say("RESULT live_replay_fold fold=%s rows=%d games=%d days=%d" % (fold, len(sub), len({r["game"] for r in sub}), len({r["day"] for r in sub})))
    # event reaction and lead/lag, pooled and per league
    for scope, ev in [("pooled", events)] + [(lg, [e for e in events if e["league"] == lg]) for lg in leagues]:
        lags = [e["lag_s"] for e in ev if e["lag_s"] is not None]
        aft = [e["after_30_c"] for e in ev if e["after_30_c"] is not None]
        bef = [e["before_30_c"] for e in ev if e["before_30_c"] is not None]
        say("RESULT live_replay_event scope=%s n=%d moved=%d lag_median_s=%s book_led_share=%s before30_c=%s after30_c=%s"
            % (scope, len(ev), len(lags), fmt(statistics.median(lags) if lags else None, 1),
               fmt(sum(1 for x in lags if x < 0) / float(len(lags)) if lags else None, 2),
               fmt(sum(bef) / len(bef) if bef else None), fmt(sum(aft) / len(aft) if aft else None)))
    rr = rule_results(rows, rng, boots, cost_c)
    res["rules"] = rr
    for name, _k in RULES:
        for fold in ("train", "holdout"):
            x = rr[name][fold]
            say("RESULT live_replay_rule rule=%s fold=%s decisions=%d labelled=%d games=%d buy_net60_c=%s range=[%s,%s] flat_cost_net60_c=%s share_positive=%s"
                % (name, fold, x["n"], x["labelled"], x["games"], fmt(x["net_c"]), fmt(x["lo"]), fmt(x["hi"]), fmt(x["flat_c"]), fmt(x["share_pos"])))
    ev = evidence_speed(rows, games, day_count)
    res["speed"] = ev
    say("RESULT live_replay_speed days=%d replay_decisions=%d settled_games=%d replay_per_day=%s settle_per_day=%s speedup=%sx label_wait_replay_s=%s label_wait_settle_median_s=%s"
        % (ev["days"], ev["replay_decisions"], ev["settled_games"], fmt(ev["replay_per_day"], 1), fmt(ev["settle_per_day"], 1),
           fmt(ev["speedup"], 1), fmt(ev["label_wait_replay_s"], 0), fmt(ev["label_wait_settle_s"], 0)))
    return res


def main(argv=None, say=print):
    ap = argparse.ArgumentParser(description="Per-second replay labeller: recorder ticks plus outcomes into a labelled table (offline, read-only, measure only)")
    ap.add_argument("--ticks", default=os.path.expanduser("~/combowatch/live_ticks.db"), help="the recorder's live_ticks.db (lt_quote + lt_game)")
    ap.add_argument("--history-db", default=os.path.expanduser("~/combowatch/combo_history.db"), help="history db with wp_outcome (who won)")
    ap.add_argument("--out", default=None, help="write the labelled table here (.csv or .csv.gz); omit to print the summary only")
    ap.add_argument("--events-out", default=None, help="write the score-change table here (.csv or .csv.gz)")
    ap.add_argument("--step", type=float, default=1.0, help="seconds per row (default 1)")
    ap.add_argument("--latency", type=float, default=LE.CRIT_LATENCY, help="seconds between the decision and the order reaching the book")
    ap.add_argument("--cost-c", type=float, default=4.5, help="flat round-trip cost budget in cents for the mid-to-mid view (4 to 5)")
    ap.add_argument("--boots", type=int, default=300)
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--json", action="store_true", help="also print the summary as one JSON line")
    a = ap.parse_args(argv)
    if not os.path.exists(os.path.expanduser(a.ticks)):
        say("RESULT live_replay_labels COLLECTING reason=no recorder file")
        return 1
    rows, events, games, audit = build(a.ticks, a.history_db, a.step, a.latency)
    res = summarize(rows, events, games, audit, say, a.boots, a.seed, a.cost_c)
    if a.out and rows:
        write_table(a.out, COLUMNS, rows)
        say("RESULT live_replay_table rows=%d columns=%d" % (len(rows), len(COLUMNS)))
    if a.events_out and events:
        write_table(a.events_out, EVENT_COLUMNS, events)
    if a.json:
        say("RESULT live_replay_json " + json.dumps({k: v for k, v in res.items() if k != "rules"}, default=str, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
