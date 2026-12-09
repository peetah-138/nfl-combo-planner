#!/usr/bin/env python3
"""Does the live_q_stack (H4, issue #253) beat the Kalshi mid out of sample? Offline, READ-ONLY report. SHADOW ONLY: nothing here, and
nothing the engine does with its output, drives a buy, sale, size or veto.

Prints `RESULT` lines: probabilities, counts and verdicts only (no tickers, dates, balances or dollar amounts).

Sources (each optional; a missing one prints SKIPPED and the rest still runs):
  --ticks FILE   the live recorder's live_ticks.db (lt_quote + lt_game). The only source that has Kalshi's mid next to the game state, so the
                 only one the gate can be read from. A win market is joined to its game by league, the two team codes in the event name and
                 time; a market whose team code is not the ESPN code (an alias) is skipped and counted, never guessed.
  --history-db   the history database; its wp_outcome table (ticker -> yes/no) supplies who won. Without it the winner is read from each
                 game's LAST recorded state, only when that state is final (almost no time left, scores not level); every other game is
                 dropped and counted.
  --cache DIR    tools/hist_bootstrap.py's cache of public play-by-play states (~/dev/research/game-history). It has NO mid and no date, so it can
                 only score the state model against the base rate (train on earlier seasons, test on the latest). It is never a mid test.

Method (live ticks): games are placed by the day of their first state row (US Eastern, fixed UTC-5). Days are cut into forward-chaining
folds: each fold is fitted on EARLIER days only and scored on the next block of days, so a game is never in both and the future never trains
the past. The pooled held-out predictions are what is scored. The gate per league (lqs_gate in the engine): 1,000+ game-states from 100+ games,
Brier below the mid's with the 95% range (whole games resampled) entirely below 0, and every decile within 2 points. PASS or FAIL.

    python3 tools/live_q_stack_report.py --ticks ~/combowatch/live_ticks.db --history-db ~/combowatch/combo_history.db
    python3 tools/live_q_stack_report.py --cache ~/dev/research/game-history
"""
import argparse
import bisect
import os
import sqlite3
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import hold_veto_report as HV  # noqa: E402  (load_engine: a throwaway copy of the engine, so there is one copy of the model)

ET_SHIFT_S = 5 * 3600
MAX_QUOTE_AGE_S = 60.0
FOLDS = 4                                  # forward-chaining test blocks (needs FOLDS + 1 days at least)
BUCKETS = ((0.75, 9.0, "75-100%"), (0.50, 0.75, "50-75%"), (0.25, 0.50, "25-50%"), (0.10, 0.25, "10-25%"), (-1.0, 0.10, "0-10%"))
FINAL_FRAC = 0.02                          # a game's last state counts as final only at or under this share of regulation left


def f4(x):
    return "n/a" if x is None else "%.4f" % x


def day_of(ts):
    return int((ts - ET_SHIFT_S) // 86400)


def bucket_of(t):
    for lo, hi, name in BUCKETS:
        if lo <= t < hi:
            return name
    return BUCKETS[-1][2]


# ---------------------------------------------------------------- the time split (pure, tested)
def time_folds(game_day, folds=FOLDS):
    """[(train_games, test_games)] forward-chaining. `game_day` = {game: day number}. Distinct days are cut into folds+1 consecutive blocks;
    fold i trains on blocks 0..i and tests on block i+1, so every training game's day is STRICTLY before every test game's day and no game is in
    both. Fewer than 2 days -> []. With fewer days than folds+1 each day is its own block."""
    days = sorted(set(game_day.values()))
    if len(days) < 2:
        return []
    nb = min(folds + 1, len(days))
    blocks = [days[i * len(days) // nb:(i + 1) * len(days) // nb] for i in range(nb)]
    out = []
    for i in range(1, nb):
        tr = {d for b in blocks[:i] for d in b}
        te = set(blocks[i])
        out.append(({g for g, d in game_day.items() if d in tr}, {g for g, d in game_day.items() if d in te}))
    return out


# ---------------------------------------------------------------- loading live ticks
def event_has_teams(E, ev, a, b):
    """True when the event name's two team codes are exactly team `a` and team `b` (either order, an engine alias allowed for each). Never a
    substring test (that read LA inside LAL and NO inside NOV). `ev` is the recorder's event (`KXNBAGAME-26NOV19LALBOS`, or just the last part)."""
    m = E._LR_EVENT.match(str(ev).upper().rsplit("-", 1)[-1])
    if not m:
        return False
    tail = m.group(1)
    names = lambda c: (c,) + tuple(E.NFL_ALIAS.get(c, ())) + tuple(E.AHL_ALIAS.get(c, ()))
    return any(tail in (x + y, y + x) for x in names(a) for y in names(b))


def need(db, table, cols):
    have = {r[1] for r in db.execute("pragma table_info(%s)" % table).fetchall()}
    if not have:
        return "no table %s" % table
    miss = [c for c in cols if c not in have]
    return "table %s lacks %s" % (table, ",".join(miss)) if miss else None


def load_outcomes(path):
    """{ticker: 1/0} from wp_outcome in the history db (read-only), or {} with a reason."""
    if not path or not os.path.exists(path):
        return {}, "no history db"
    db = sqlite3.connect(Path(os.path.expanduser(path)).absolute().as_uri() + "?mode=ro", uri=True, timeout=3)
    try:
        why = need(db, "wp_outcome", ["ticker", "outcome"])
        if why:
            return {}, why
        return {t: (1 if o == "yes" else 0) for t, o in db.execute("select ticker, outcome from wp_outcome") if o in ("yes", "no")}, None
    finally:
        db.close()


def load_ticks(path, outcomes=None, E=None):  # E = the engine module (for its event reader and team aliases)
    """(rows, counts, why). A row: league, game, day, lead, t, poss, mid, y (the pick's team won). One market per game (the one with most
    quotes), the lead and possession from that team's view, the mid = its latest quote at or before the state row and under MAX_QUOTE_AGE_S old."""
    if not path or not os.path.exists(path):
        return None, None, "no live_ticks file"
    if E is None:
        raise ValueError("load_ticks needs the engine module (E)")
    db = sqlite3.connect(Path(os.path.expanduser(path)).absolute().as_uri() + "?mode=ro", uri=True, timeout=3)
    try:
        why = need(db, "lt_quote", ["ts", "ticker", "league", "game", "mid"]) or need(
            db, "lt_game", ["ts", "league", "game", "team_a", "team_b", "score_a", "score_b", "poss", "frac"])
        if why:
            return None, None, why
        quotes = {}
        for ts, tk, lg, ev, mid in db.execute("select ts, ticker, league, game, mid from lt_quote where mid is not null order by ts"):
            head, tail = str(tk).split("-")[0], str(tk).rsplit("-", 1)[-1].upper()
            if not head.upper().endswith("GAME") or str(tk).count("-") < 2 or not 0.0 < mid < 1.0:
                continue
            quotes.setdefault((lg, str(ev).upper(), tail, tk), []).append((ts, mid))
        states = {}
        for ts, lg, gid, a, b, sa, sb, poss, frac in db.execute(
                "select ts, league, game, team_a, team_b, score_a, score_b, poss, frac from lt_game where frac is not null order by ts"):
            states.setdefault((lg, gid), []).append((ts, str(a).upper(), str(b).upper(), sa, sb, str(poss or "").upper(), frac))
    finally:
        db.close()
    cnt = {"markets": len(quotes), "unmapped": 0, "no_outcome": 0, "games": 0, "outcome_from_last_state": 0}
    # the market of an event -> the state game that shares the two team codes and overlaps in time (the most overlap wins)
    best = {}
    matched = set()                            # events with at least one market that found its game
    for (lg, ev, tail, tk), qs in quotes.items():
        for (lg2, gid), ss in states.items():
            if lg2 != lg:
                continue
            a, b = ss[0][1], ss[0][2]
            if tail not in (a, b) or not event_has_teams(E, ev, a, b):
                continue
            lo, hi = max(qs[0][0], ss[0][0]), min(qs[-1][0], ss[-1][0])
            if hi <= lo:
                continue
            matched.add((lg, ev))
            k = (lg, gid)
            if k not in best or len(qs) > best[k][0]:
                best[k] = (len(qs), tk, tail, qs)
    cnt["unmapped"] = len({(lg, ev) for (lg, ev, _t, _k) in quotes} - matched)
    rows = []
    for (lg, gid), (_n, tk, tail, qs) in best.items():
        ss = states[(lg, gid)]
        a, b = ss[0][1], ss[0][2]
        other = b if tail == a else a
        last = ss[-1]
        lead_last = (last[3] - last[4]) * (1 if tail == a else -1)
        if outcomes and tk in outcomes:
            y = outcomes[tk]
        elif last[6] is not None and last[6] <= FINAL_FRAC and lead_last != 0:
            y, cnt["outcome_from_last_state"] = 1 if lead_last > 0 else 0, cnt["outcome_from_last_state"] + 1
        else:
            cnt["no_outcome"] += 1
            continue
        qts = [q[0] for q in qs]
        day = day_of(ss[0][0])
        cnt["games"] += 1
        for ts, _a, _b, sa, sb, poss, frac in ss:
            i = bisect.bisect_right(qts, ts) - 1
            if i < 0 or ts - qts[i] > MAX_QUOTE_AGE_S or sa is None or sb is None:
                continue
            lead = (sa - sb) * (1 if tail == a else -1)
            rows.append({"league": lg, "game": "%s|%s" % (lg, gid), "day": day, "lead": lead, "t": min(max(float(frac), 0.0), 1.0),
                         "poss": 1 if poss == tail else -1 if poss == other else 0, "mid": qs[i][1], "y": y})
    return rows, cnt, None


# ---------------------------------------------------------------- scoring (the engine's own model)
def oos_predictions(E, rows, folds=FOLDS):
    """Out-of-sample {state, stack} chances for the rows of ONE league family: each fold fitted on earlier days only. Rows never scored (the
    first block, or a fold that could not be fitted) get no prediction and are not counted anywhere. Returns (scored_rows, info)."""
    game_day = {r["game"]: r["day"] for r in rows}
    out, info = [], {"folds": 0}
    for tr_g, te_g in time_folds(game_day, folds):
        tr = [r for r in rows if r["game"] in tr_g]
        te = [r for r in rows if r["game"] in te_g]
        fs, fk = E.lqs_fit_family(tr, False), E.lqs_fit_family(tr, True)
        if not fs or not fk or not te:
            continue
        info["folds"] += 1
        for r in te:
            out.append(dict(r, p_state=E.lqs_predict(fs, r["league"], r["lead"], r["t"], r["poss"]),
                            p_stack=E.lqs_predict(fk, r["league"], r["lead"], r["t"], r["poss"], r["mid"])))
    return out, info


def league_lines(E, lg, scored, say):
    """RESULT lines and the verdict for one league's out-of-sample rows. Returns the gate dict."""
    gate = E.lqs_gate([{"game": r["game"], "y": r["y"], "mid": r["mid"], "p": r["p_stack"]} for r in scored])
    ys = [r["y"] for r in scored]
    say("RESULT stack league=%s games=%d states=%d brier_mid=%s brier_state=%s brier_stack=%s logloss_mid=%s logloss_state=%s logloss_stack=%s "
        "diff_stack_minus_mid=%s ci95=[%s,%s]" % (
            lg, gate["games"], gate["states"], f4(gate["brier_mid"]), f4(E.lqs_brier([r["p_state"] for r in scored], ys)), f4(gate["brier_model"]),
            f4(gate["logloss_mid"]), f4(E.lqs_logloss([r["p_state"] for r in scored], ys)), f4(gate["logloss_model"]),
            f4(gate["diff"]), f4(gate["lo"]), f4(gate["hi"])))
    for name, lo_hi in ((b[2], b[:2]) for b in BUCKETS):
        sub = [r for r in scored if lo_hi[0] <= r["t"] < lo_hi[1]]
        gs = len({r["game"] for r in sub})
        if len(sub) < 20:
            say("RESULT stack_bucket league=%s time_left=%s hidden=n<20_states" % (lg, name))
            continue
        sy = [r["y"] for r in sub]
        say("RESULT stack_bucket league=%s time_left=%s games=%d states=%d brier_mid=%s brier_stack=%s diff=%s" % (
            lg, name, gs, len(sub), f4(E.lqs_brier([r["mid"] for r in sub], sy)), f4(E.lqs_brier([r["p_stack"] for r in sub], sy)),
            f4(E.lqs_brier([r["p_stack"] for r in sub], sy) - E.lqs_brier([r["mid"] for r in sub], sy))))
    for c in gate["calibration"]:
        flag = "" if c["n"] < E.LQS["gate"]["cal_min_n"] else (" OFF" if abs(c["gap"]) > E.LQS["gate"]["cal_pts"] else " ok")
        say("RESULT stack_calibration league=%s decile=%d states=%d mean_pred=%.4f observed=%.4f gap_points=%+.1f%s" % (
            lg, c["bin"] + 1, c["n"], c["mean_pred"], c["observed"], 100 * c["gap"], flag))
    say("RESULT stack_verdict league=%s %s%s" % (lg, gate["verdict"], "" if gate["verdict"] == "PASS" else " reasons=" + "; ".join(gate["reasons"])))
    return gate


def run_ticks(E, path, history_db, say):
    outcomes, why_o = load_outcomes(history_db)
    if history_db and why_o:
        say("RESULT stack_source ticks note=history outcomes unavailable (%s); winners read from the last state of each game" % why_o)
    rows, cnt, why = load_ticks(path, outcomes, E)
    if why:
        say("RESULT stack_source ticks SKIPPED %s" % why)
        return {}
    say("RESULT stack_source ticks games=%d state_rows=%d markets=%d events_not_joined=%d dropped_no_outcome=%d outcome_from_last_state=%d"
        % (cnt["games"], len(rows), cnt["markets"], cnt["unmapped"], cnt["no_outcome"], cnt["outcome_from_last_state"]))
    verdicts = {}
    fams = {}
    for r in rows:
        fams.setdefault(E.lqs_family(r["league"]), []).append(r)
    scored_by_league = {}
    for fam, rs in sorted(fams.items()):
        sc, info = oos_predictions(E, rs)
        say("RESULT stack_family family=%s rows=%d games=%d days=%d folds_fitted=%d" % (
            fam, len(rs), len({r["game"] for r in rs}), len({r["day"] for r in rs}), info["folds"]))
        for r in sc:
            scored_by_league.setdefault(r["league"], []).append(r)
    for lg in sorted({r["league"] for r in rows}):
        sc = scored_by_league.get(lg) or []
        if not sc:
            say("RESULT stack_verdict league=%s FAIL reasons=no out-of-sample rows (needs 2+ game days and both outcomes in the training days)" % lg)
            verdicts[lg] = "FAIL"
            continue
        verdicts[lg] = league_lines(E, lg, sc, say)["verdict"]
    return verdicts


def run_cache(E, cache, say):
    """The state model against the base rate on public history (leave the LATEST season out; no mid exists there, so this is never the gate)."""
    import hist_bootstrap as HB
    for sport in HB.SPORTS:
        seasons = sorted({int(p.stem.split("_")[1].split(".")[0]) for p in (Path(cache) / "states").glob(sport + "_*.json.gz")}) \
            if (Path(cache) / "states").is_dir() else []
        if len(seasons) < 2:
            say("RESULT stack_hist sport=%s SKIPPED needs 2+ cached seasons (have %d)" % (sport, len(seasons)))
            continue
        states = HB.load_states(cache, sport, seasons)
        def conv(s):
            return {"league": sport, "game": s["game"], "lead": s["m"], "t": s["t"], "poss": s.get("poss", 0.0), "y": s["y"], "mid": None}
        tr = [conv(s) for s in states if s["season"] != seasons[-1]]
        te = [conv(s) for s in states if s["season"] == seasons[-1]]
        if len(tr) > 60000:
            import random
            tr = random.Random(1).sample(tr, 60000)
        fit = E.lqs_fit_family(tr, False)
        if not fit or not te:
            say("RESULT stack_hist sport=%s SKIPPED the fit was not possible" % sport)
            continue
        ps = [E.lqs_predict(fit, sport, r["lead"], r["t"], r["poss"]) for r in te]
        ys = [r["y"] for r in te]
        base = sum(r["y"] for r in tr) / len(tr)
        say("RESULT stack_hist sport=%s train_seasons=%d test_season=latest states=%d games=%d brier_state=%s brier_base_rate=%s logloss_state=%s "
            "(no Kalshi mid in this data: NOT a test against the mid)" % (
                sport, len(seasons) - 1, len(te), len({r["game"] for r in te}), f4(E.lqs_brier(ps, ys)), f4(E.lqs_brier([base] * len(ys), ys)),
                f4(E.lqs_logloss(ps, ys))))
        for c in E.lqs_calibration(ps, ys):
            say("RESULT stack_hist_calibration sport=%s decile=%d states=%d mean_pred=%.4f observed=%.4f" % (sport, c["bin"] + 1, c["n"], c["mean_pred"], c["observed"]))


def main(argv=None, say=print):
    ap = argparse.ArgumentParser(description="Does the live_q_stack beat the Kalshi mid out of sample? (offline, read-only, shadow only)")
    ap.add_argument("--ticks", default=os.path.expanduser("~/combowatch/live_ticks.db"), help="live_ticks.db (lt_quote + lt_game)")
    ap.add_argument("--history-db", default=os.path.expanduser("~/combowatch/combo_history.db"), help="history db with wp_outcome (who won)")
    ap.add_argument("--cache", default=None, help="hist_bootstrap cache folder (state model vs base rate only)")
    ap.add_argument("--engine", default=None)
    a = ap.parse_args(argv)
    E, cleanup = HV.load_engine(a.engine)
    try:
        verdicts = run_ticks(E, a.ticks, a.history_db, say)
        if a.cache:
            run_cache(E, os.path.expanduser(a.cache), say)
        say("RESULT stack_summary leagues=%d pass=%d fail=%d note=shadow only; the mid is the bar and the model must beat it" % (
            len(verdicts), sum(v == "PASS" for v in verdicts.values()), sum(v == "FAIL" for v in verdicts.values())))
    finally:
        cleanup()
    return 0


if __name__ == "__main__":
    sys.exit(main())
