# CHECK: group=engine
# tools/live_replay_labels.py (per-second replay labeller, #1177): offline, read-only, measure only. On a synthetic live_ticks.db with a known
# answer: the table has the promised columns and no ticker / date / dollar, features never read past their own second (walk-forward safe),
# labels equal a hand-computed price path, train and holdout days do not mix, label_end covers every label, the lead/lag label tells a book
# that leads our score feed from one that follows it, and the replay summary shows more independent decisions per day than settled games.
import os, re, csv, gzip, hashlib, sqlite3, tempfile, importlib.util, traceback
REPO = os.environ.get("REPO") or os.path.abspath("../..")
import sys
sys.path.insert(0, os.path.join(REPO, "tools"))
spec = importlib.util.spec_from_file_location("RL", os.path.join(REPO, "tools", "live_replay_labels.py"))
RL = importlib.util.module_from_spec(spec); spec.loader.exec_module(RL)
LE = RL.LE
ok = lambda n, c, *why: print(("PASS " if c else "FAIL ") + n + ("" if c or not why else f" {why}"))
TMP = tempfile.mkdtemp()
T0 = 1_700_000_000
SCHEMA = ("create table lt_quote(ts real, ticker text, league text, game text, bid real, ask real, mid real, src text);"
          "create table lt_game(ts real, league text, game text, team_a text, team_b text, score_a int, score_b int, period text, clock text, poss text, frac real, poss_side text);"
          "create table lt_meta(k text primary key, v real);")


def section(name, fn):
    try:
        fn()
    except Exception:
        print("FAIL " + name + " raised: " + traceback.format_exc().strip().splitlines()[-1])


def sha(p):
    return hashlib.sha256(open(p, "rb").read()).hexdigest()


def code(n):
    return "".join(chr(65 + (n // d) % 26) for d in (676, 26, 1))


def build(path, hist, days=16, per=5, leagues=(("nba", 5), ("nfl", -10)), flat=False, cut=None):
    """Games of 20 minutes, a quote every 5 s. The main team scores at t=300 (the score row). Price .50, and +6c after the book reacts at
    t=300+delay (nba: 5 s after our score row, nfl: 10 s BEFORE it, the book leads). flat=True: no event, price .50 all game. cut: drop quote
    rows after that many seconds (to test that earlier rows do not depend on later ones). The main team wins in every other game."""
    db = sqlite3.connect(path); db.executescript(SCHEMA)
    hdb = sqlite3.connect(hist); hdb.execute("create table wp_outcome(ticker text primary key, outcome text, ts real)")
    k = 0
    for lg, delay in leagues:
        for d in range(days):
            for j in range(per):
                a, b = code(2 * k), code(2 * k + 1)
                ev = "KX%sGAME-26NOV%02d%s%s" % (lg.upper(), 1 + d % 28, a, b)
                tk = ev + "-" + a
                t0 = T0 + d * 86400 + j * 3600
                for i in range(0, 1200, 5):
                    if cut is not None and i > cut:
                        break
                    p = 0.56 if (not flat and i >= 300 + delay) else 0.50
                    db.execute("insert into lt_quote values(?,?,?,?,?,?,?,?)", (t0 + i, tk, lg, "-".join(ev.split("-")[:2]), p - 0.01, p + 0.01, p, "book"))
                for i in range(0, 1200, 60):
                    sa = 2 if (not flat and i >= 300) else 0
                    db.execute("insert into lt_game values(?,?,?,?,?,?,?,?,?,?,?,?)", (t0 + i, lg, "G%d" % k, a, b, sa, 0, "1", "", "", 1 - i / 1200.0, ""))
                hdb.execute("insert into wp_outcome values(?,?,?)", (tk, "yes" if k % 2 == 0 else "no", t0 + 5000))
                k += 1
    db.commit(); db.close(); hdb.commit(); hdb.close()


P, H = os.path.join(TMP, "p.db"), os.path.join(TMP, "ph.db")
build(P, H)
ROWS, EVENTS, GAMES, AUDIT = RL.build(P, H)


def table():
    out = os.path.join(TMP, "labels.csv")
    ev = os.path.join(TMP, "events.csv.gz")
    lines = []
    rc = RL.main(["--ticks", P, "--history-db", H, "--out", out, "--events-out", ev, "--boots", "50"], lines.append)
    ok("main exits 0 and writes the table", rc == 0 and os.path.exists(out))
    rows = list(csv.reader(open(out)))
    ok("the header is exactly the promised columns", rows[0] == RL.COLUMNS, rows[0][:5])
    ok("one table row per second per game, all leagues pooled", len(rows) - 1 == len(ROWS) and {r["league"] for r in ROWS} == {"nba", "nfl"}, len(rows))
    ok("rows are one per second of the game, so a 5 s feed gives a row per tick", len({(r["game"], r["t"]) for r in ROWS}) == len(ROWS))
    with gzip.open(ev, "rt") as f:
        er = list(csv.reader(f))
    ok("the events table is written (gzip) with its header", er[0] == RL.EVENT_COLUMNS and len(er) - 1 == len(EVENTS) > 0, er[0])
    text = "\n".join(lines) + open(out).read() + "\n".join(",".join(r) for r in er)
    ok("no ticker in the output", not re.search(r"KX[A-Z]+GAME|[0-9]{2}[A-Z]{3}[0-9]{2}", text))
    ok("no date, clock or dollar amount in the output", not re.search(r"\d{4}-\d{2}-\d{2}|\d{2}:\d{2}:\d{2}", text) and "$" not in text)
    ok("every summary line is a RESULT line", all(l.startswith("RESULT ") for l in lines), lines[:2])
    ok("missing recorder file: exit 1, COLLECTING", (lambda o: RL.main(["--ticks", os.path.join(TMP, "nope.db")], o.append) == 1 and "COLLECTING" in o[0])([]))


def readonly():
    before = (sha(P), sha(H))
    RL.main(["--ticks", P, "--history-db", H, "--boots", "20"], lambda s: None)
    ok("the recorder and history files are byte-identical after a run", before == (sha(P), sha(H)))
    ok("no -wal, -shm or -journal file appears", not any(os.path.exists(f + s) for f in (P, H) for s in ("-wal", "-shm", "-journal")))


def folds():
    tr = {(r["day"]) for r in ROWS if r["fold"] == "train"}
    ho = {(r["day"]) for r in ROWS if r["fold"] == "holdout"}
    ok("train and holdout both exist, no day on both sides, the holdout is later", tr and ho and not (tr & ho) and max(tr) < min(ho), sorted(tr)[-1:], sorted(ho)[:1])
    ok("every game sits in one fold only", all(len({r["fold"] for r in ROWS if r["game"] == g}) == 1 for g in {r["game"] for r in ROWS}))


def walk_forward():
    cp, ch = os.path.join(TMP, "c.db"), os.path.join(TMP, "ch.db")
    build(cp, ch, cut=700)
    rows2, _e, _g, _a = RL.build(cp, ch)
    key = lambda r: (r["league"], r["game"], r["t"])
    full = {key(r): r for r in ROWS}
    feats = RL.FEATURES + RL.DECISIONS
    same = [r for r in rows2 if r["t"] <= 500]
    bad = [r for r in same if any(full[key(r)][c] != r[c] for c in feats if c != "y")]
    ok("rows up to 500 s exist in both builds", len(same) > 100, len(same))
    ok("every feature and decision is identical when the later quotes are removed (nothing reads the future)", not bad, bad[:1])
    late = [r for r in rows2 if r["t"] > 600]
    ok("near the cut the long labels go blank, they are never guessed", all(r["buy_net_yes_300"] is None and r["fwd_mid_300"] is None for r in late))
    ok("label_end is always after the row and past the longest horizon", all(r["label_end"] >= r["t"] + max(RL.HORIZONS) for r in ROWS))
    ok("with an outcome, label_end reaches the end of the game", all(r["label_end"] >= 1190 for r in ROWS if r["y"] is not None))


def labels():
    r = next(x for x in ROWS if x["league"] == "nba" and x["t"] == 100 and x["y"] == 1)
    p = 0.50
    cost = (p + 0.01) + LE.fee(p + 0.01) + LE.SLIP
    exit_ = (p - 0.01) - LE.fee(p - 0.01)
    ok("flat book: buy_net_yes_15 = bid - fee - (ask + fee + 1c), in cents", abs(r["buy_net_yes_15"] - 100 * (exit_ - cost)) < 0.01, r["buy_net_yes_15"], 100 * (exit_ - cost))
    ok("a yes win: buy_net_yes_settle = 1 - cost", abs(r["buy_net_yes_settle"] - 100 * (1 - cost)) < 0.01, r["buy_net_yes_settle"])
    ok("a yes win: the no side loses its whole cost at settlement", r["buy_net_no_settle"] < -45, r["buy_net_no_settle"])
    ok("flat book: selling now loses only the 1c slippage against holding 60 s", abs(r["sell_gain_yes_60"] + 1.0) < 0.01, r["sell_gain_yes_60"])
    ok("flat book: the mid does not move", r["fwd_mid_60"] == 0.0 and r["spread_c"] == 2.0 and r["mid"] == 50.0)
    r2 = next(x for x in ROWS if x["league"] == "nba" and x["t"] == 400)
    ok("after the step, 6c is already in the price, nothing further", r2["fwd_mid_60"] == 0.0 and r2["mid"] == 56.0, r2["mid"])
    r3 = next(x for x in ROWS if x["league"] == "nba" and x["t"] == 295)
    ok("just before the book reacts, the forward mid move shows the 6c", abs(r3["fwd_mid_15"] - 6.0) < 0.01, r3["fwd_mid_15"])
    ok("...and buying then, after latency, pays the new price (the step is over by the time the order lands)", r3["buy_net_yes_15"] < 0, r3["buy_net_yes_15"])
    ok("margin and frac come from the last state row at or before t", r2["margin"] == 2 and abs(r2["frac"] - (1 - 360 / 1200.0)) < 1e-9, r2["margin"], r2["frac"])
    ok("y is the main market's own outcome", all(x["y"] in (0, 1) for x in ROWS))


def decisions():
    r = next(x for x in ROWS if x["league"] == "nba" and x["t"] == 310)
    ok("10 s after the main team scored: follow buys yes, fade buys no", r["follow_side"] == 1 and r["fade_side"] == -1 and r["since_event_s"] == 10.0 and r["last_event_side"] == 1, r)
    r = next(x for x in ROWS if x["league"] == "nba" and x["t"] == 400)
    ok("after the 30 s window no follow or fade", r["follow_side"] == 0 and r["fade_side"] == 0)
    r = next(x for x in ROWS if x["league"] == "nba" and x["t"] == 100)
    ok("before any score change there is no last event", r["since_event_s"] is None and r["last_event_side"] is None and r["follow_side"] == 0)
    # an unexplained jump: a flat game with a 8c step and no score row near it
    jp, jh = os.path.join(TMP, "j.db"), os.path.join(TMP, "jh.db")
    build(jp, jh, days=3, per=2, leagues=(("nba", 5),), flat=True)
    db = sqlite3.connect(jp); db.execute("update lt_quote set bid=bid+0.08, ask=ask+0.08, mid=mid+0.08 where (cast(ts - ? as integer) % 3600) >= 600", (T0,)); db.commit(); db.close()
    rows, _e, _g, _a = RL.build(jp, jh)
    dips = [x for x in rows if x["dip_side"] != 0]
    ok("an unexplained 8c jump up makes a dip rule that buys NO (fades the move)", dips and all(x["dip_side"] == -1 for x in dips), len(dips))
    ok("...and only inside the 60 s after the jump", dips and all(600 <= x["t"] <= 665 for x in dips), sorted({x["t"] for x in dips})[:3])


def leadlag():
    nba = [e for e in EVENTS if e["league"] == "nba"]
    nfl = [e for e in EVENTS if e["league"] == "nfl"]
    ok("each game has one score change", len(nba) == 80 and len(nfl) == 80, len(nba), len(nfl))
    ok("the book that follows our feed: lag +5 s", all(e["lag_s"] == 5.0 for e in nba), {e["lag_s"] for e in nba})
    ok("the book that leads our feed: lag -10 s (negative = the book led)", all(e["lag_s"] == -10.0 for e in nfl), {e["lag_s"] for e in nfl})
    ok("reaction after the score row is large when the book follows, nil when it led", abs(nba[0]["after_30_c"] - 6.0) < 0.01 and abs(nfl[0]["after_30_c"]) < 0.01 and abs(nfl[0]["before_30_c"] - 6.0) < 0.01, nba[0], nfl[0])
    lines = []
    RL.summarize(ROWS, EVENTS, GAMES, AUDIT, lines.append, boots=20)
    ev = [l for l in lines if "live_replay_event scope=nfl" in l]
    ok("the summary reports the book leading in nfl", ev and "book_led_share=1.00" in ev[0] and "lag_median_s=-10.0" in ev[0], ev)


def summary():
    lines = []
    res = RL.summarize(ROWS, EVENTS, GAMES, AUDIT, lines.append, boots=50, cost_c=4.5)
    sp = res["speed"]
    ok("settlement gives one label per settled game per day", abs(sp["settle_per_day"] - 10.0) < 1e-9 and sp["settled_games"] == 160, sp)
    ok("replay gives more independent labelled decisions per day than settlement", sp["replay_per_day"] > sp["settle_per_day"] and sp["speedup"] > 1.0, sp)
    ok("a decision waits about a minute for its label in replay, far longer for settlement", sp["label_wait_replay_s"] == 60.0 and sp["label_wait_settle_s"] > 600.0, sp)
    ok("the speed line is printed", any(l.startswith("RESULT live_replay_speed ") and "speedup=" in l for l in lines))
    f = res["rules"]["follow"]["holdout"]
    ok("follow in the holdout: 1 decision per game (thinned), 60 s net is below zero after cost on this flat-after-step path", f["n"] > 0 and f["n"] == f["games"] and f["net_c"] < 0, f)
    ok("flat-cost view = 60 s mid move times side minus the 4.5c budget (6c caught in one league, 0 in the other)", abs(f["flat_c"] - (-1.5)) < 0.01, f["flat_c"])
    ok("the summary never says PASS or a verdict (descriptive only)", not any(" PASS" in l or " verdict" in l for l in lines))
    thin_lines = []
    tp, th = os.path.join(TMP, "t.db"), os.path.join(TMP, "th.db")
    sqlite3.connect(tp).executescript(SCHEMA)
    sqlite3.connect(th).execute("create table wp_outcome(ticker text primary key, outcome text, ts real)")
    rc = RL.main(["--ticks", tp, "--history-db", th], thin_lines.append)
    ok("an empty recorder says COLLECTING, no table", rc == 0 and thin_lines and "COLLECTING" in thin_lines[0], thin_lines)
    ok("the engine's fee is the one used", RL.LE.FEE_RATE == LE.FEE_RATE)


for name, fn in (("table", table), ("readonly", readonly), ("folds", folds), ("walk_forward", walk_forward), ("labels", labels),
                 ("decisions", decisions), ("leadlag", leadlag), ("summary", summary)):
    section(name, fn)
