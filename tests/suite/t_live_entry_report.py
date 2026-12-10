# CHECK: group=engine
# tools/live_entry_report.py (in-game trading S0): offline, read-only live-entry measurement on a synthetic live_ticks.db with a known
# answer. Read-only (files byte-identical), no ticker / date / dollar in the output, costs from the engine's own FEE_RATE, no game on both
# sides of the train/holdout split, a planted edge PASSES, a no-edge league FAILS, thin data says COLLECTING, and the lead/lag audit
# tells a book that leads our feed from one that does not.
import os, re, hashlib, random, sqlite3, tempfile, importlib.util, traceback
REPO = os.environ.get("REPO") or os.path.abspath("../..")
spec = importlib.util.spec_from_file_location("LE", os.path.join(REPO, "tools", "live_entry_report.py"))
LE = importlib.util.module_from_spec(spec); spec.loader.exec_module(LE)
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


def build(path, hist, planted=True, thin=False, leagues=("nba",)):
    """Games over several days. Price path per game: a third at .40, a third at .60, a third at .80. PLANTED: the .40 third wins 85% (an edge in
    that bucket only). NO EDGE: the game wins with the probability of its first price, so every bucket is fair. Scores never change."""
    db = sqlite3.connect(path); db.executescript(SCHEMA)
    hdb = sqlite3.connect(hist); hdb.execute("create table wp_outcome(ticker text primary key, outcome text, ts real)")
    rng = random.Random(5)
    k, days, per = 0, (3 if thin else 20), (4 if thin else 12)
    for lg in leagues:
        for d in range(days):
            for j in range(per):
                a, b = code(2 * k), code(2 * k + 1)
                ev = "KX%sGAME-26NOV%02d%s%s" % (lg.upper(), 1 + d % 28, a, b)
                tk = ev + "-" + a
                t0 = T0 + d * 86400 + j * 3600
                for i in range(0, 1200, 10):
                    p = 0.40 if i < 400 else 0.60 if i < 800 else 0.80
                    db.execute("insert into lt_quote values(?,?,?,?,?,?,?,?)", (t0 + i, tk, lg, "-".join(ev.split("-")[:2]), p - 0.01, p, p - 0.005, "book"))
                for i in range(0, 1200, 60):
                    db.execute("insert into lt_game values(?,?,?,?,?,?,?,?,?,?,?,?)", (t0 + i, lg, "G%d" % k, a, b, 0, 0, "1", "", "", 1 - i / 1200.0, ""))
                win = rng.random() < (0.85 if planted else 0.40)
                hdb.execute("insert into wp_outcome values(?,?,?)", (tk, "yes" if win else "no", t0 + 5000))
                k += 1
    db.commit(); db.close(); hdb.commit(); hdb.close()


def go(ticks, hist, **kw):
    out = []
    res = LE.run(ticks, hist, out.append, **kw)
    return res, out


def costs():
    src = open(os.path.join(REPO, "nfl_combo_planner.py")).read()
    rate = float(re.search(r"^FEE_RATE\s*=\s*([0-9.]+)", src, re.M).group(1))
    ok("fee rate is the engine's own", abs(LE.FEE_RATE - rate) < 1e-12, LE.FEE_RATE, rate)
    ok("fee at 50c is FEE_RATE * .25", abs(LE.fee(0.5) - rate * 0.25) < 1e-12)
    ok("fee is zero at the ends and symmetric", LE.fee(0.0) == 0 and LE.fee(1.0) == 0 and abs(LE.fee(0.3) - LE.fee(0.7)) < 1e-12)
    s = LE.Series("KXNBAGAME-26NOV01AAABBB-AAA", "AAA")
    s.ts, s.bid, s.ask, s.y = [0.0, 10.0, 70.0], [0.49, 0.49, 0.55], [0.50, 0.50, 0.56], 1
    net, settle, cost = LE.trade(s, 1, 0.0, 2.0, 60.0, slip=0.01)       # buy ask .50 at t=10 (first row at or after 2), sell the bid in force at 70 -> .55
    ok("round trip = exit bid - fee - (ask + fee + slip)", abs(net - ((0.55 - LE.fee(0.55)) - (0.50 + LE.fee(0.50) + 0.01))) < 1e-9, net)
    ok("hold to settle pays one fee", abs(settle - (1 - (0.50 + LE.fee(0.50) + 0.01))) < 1e-9, settle)
    ok("the exit never reads past its time", LE.exit_value(s, 1, 39.0) == 0.49 and LE.exit_value(s, 1, 69.0) is None and LE.exit_value(s, 1, 500.0) is None)
    ok("buying the other side pays 1 - bid and exits at 1 - ask", abs(LE.entry(s, -1, 0.0)[1] - 0.51) < 1e-9)


def planted_and_null():
    p, h = os.path.join(TMP, "p.db"), os.path.join(TMP, "ph.db"); build(p, h, planted=True)
    res, out = go(p, h, boots=300, nulls=100)
    v = res["leagues"]["nba"]["E3"]
    ok("planted edge: E3 verdict is PASS", v["verdict"] == "PASS", v["verdict"], v.get("reasons"), v.get("cell"))
    ok("planted edge: the chosen cell is the .30-.50 bucket", "ask 30-50c" in v.get("cell", ""), v.get("cell"))
    ok("planted edge: net lower end above zero and above the null", v["lo"] > 0 and v["lo"] > v["null95"], v.get("lo"), v.get("null95"))
    ok("planted edge: positive at every latency", all(x > 0 for x in v["lat"].values()))
    q, qh = os.path.join(TMP, "q.db"), os.path.join(TMP, "qh.db"); build(q, qh, planted=False)
    res2, out2 = go(q, qh, boots=300, nulls=100)
    v2 = res2["leagues"]["nba"]["E3"]
    ok("no edge: E3 verdict is not PASS (costs eat a fair price)", v2["verdict"] in ("FAIL", "REFUTED"), v2["verdict"], v2.get("reasons"))
    ok("no edge: nothing else passes either", all(res2["leagues"]["nba"][s]["verdict"] != "PASS" for s in ("E1", "E2", "E3")))
    ok("E1 says COLLECTING (the data has no score changes)", res["leagues"]["nba"]["E1"]["verdict"] == "COLLECTING")
    ok("E2 (fading the planted step-ups) does not pass", res["leagues"]["nba"]["E2"]["verdict"] != "PASS", res["leagues"]["nba"]["E2"]["verdict"])
    ok("summary line counts one PASS", any(re.search(r"live_entry_summary .* pass=1 ", l) for l in out), [l for l in out if "summary" in l])
    return p, h, out


def readonly_and_output(p, h, out):
    before = (sha(p), sha(h))
    go(p, h, boots=50, nulls=20)
    ok("the recorder and history files are byte-identical after a run", before == (sha(p), sha(h)))
    for f in (p, h):
        for suf in ("-wal", "-shm", "-journal"):
            ok("no %s file appears" % suf, not os.path.exists(f + suf))
    text = "\n".join(out)
    ok("every line is a RESULT line", all(l.startswith("RESULT ") for l in out))
    ok("no ticker in the output", not re.search(r"KX[A-Z]+GAME|[0-9]{2}[A-Z]{3}[0-9]{2}", text))
    ok("no date or clock in the output", not re.search(r"\d{4}-\d{2}-\d{2}|\d{2}:\d{2}:\d{2}", text))
    ok("no dollar amount in the output", "$" not in text and "dollar" not in text.lower().replace("no dollar", ""))
    ok("cost table, calibration and E5 count are present", all(k in text for k in ("live_entry_cost", "live_entry_calibration", "live_entry_e5", "live_entry_leadlag")))
    cost = [l for l in out if "live_entry_cost" in l and "bucket=25-50%" in l]
    m = re.search(r"gap_c=([0-9.]+) fees_c=([0-9.]+) round_trip_c=([0-9.]+)", cost[0]) if cost else None
    ok("round-trip cost = gap + both fees + 1c", bool(m) and abs(float(m.group(1)) + float(m.group(2)) + 1.0 - float(m.group(3))) < 0.02, cost[:1])
    ok("missing recorder file: exit 1, COLLECTING", (lambda o: LE.main(["--ticks", os.path.join(TMP, "nope.db")], o.append) == 1 and "COLLECTING" in o[0])([]))


def no_leak():
    p, h = os.path.join(TMP, "l.db"), os.path.join(TMP, "lh.db"); build(p, h)
    games, au = LE.load(p, h)
    tr, ho = LE.split_days(games)
    ok("train and holdout days do not overlap and both exist", tr and ho and not (tr & ho) and max(tr) < min(ho), sorted(tr)[-1:], sorted(ho)[:1])
    ok("every game falls on one side only", all((g.day in tr) != (g.day in ho) for g in games))
    ok("all games joined to their state rows", au["no_state"] == 0 and len(games) == 240, au, len(games))
    # selection must not see the holdout: change holdout outcomes, the chosen cell (train only) must not move
    cs = LE.cells()
    a = LE.verdict_for("nba", "E3", [(i, g) for i, g in enumerate(games) if g.day in tr], [(i, g) for i, g in enumerate(games) if g.day in ho], cs, random.Random(1), 100, 20, None)
    for g in games:
        if g.day in ho:
            for s in g.series.values():
                s.y = 1 - (s.y or 0)
    b = LE.verdict_for("nba", "E3", [(i, g) for i, g in enumerate(games) if g.day in tr], [(i, g) for i, g in enumerate(games) if g.day in ho], cs, random.Random(1), 100, 20, None)
    ok("flipping every holdout result does not change the train-chosen cell", a["cell"] == b["cell"], a["cell"], b["cell"])
    ok("...but it does flip the holdout verdict (it is out of sample)", a["verdict"] == "PASS" and b["verdict"] != "PASS", a["verdict"], b["verdict"])


def thin():
    p, h = os.path.join(TMP, "t.db"), os.path.join(TMP, "th.db"); build(p, h, thin=True)
    res, out = go(p, h, boots=50, nulls=20)
    vs = [res["leagues"]["nba"][s]["verdict"] for s in ("E1", "E2", "E3")]
    ok("thin data: every strategy says COLLECTING", vs == ["COLLECTING"] * 3, vs)
    ok("the reason names the shortfall", any("COLLECTING" in l and ("games" in l or "no cell" in l) for l in out))
    e = os.path.join(TMP, "e.db"); sqlite3.connect(e).executescript(SCHEMA)
    o = []
    LE.run(e, None, o.append)
    ok("empty file: COLLECTING, no crash", any("COLLECTING" in l for l in o), o)


def leadlag(book_leads):
    """Score changes every 100 s. A book that LEADS has already moved 3c toward the scorer 10 s before our row; one that follows moves 3c after."""
    p = os.path.join(TMP, "ll%d.db" % book_leads); db = sqlite3.connect(p); db.executescript(SCHEMA)
    for k in range(40):
        a, b = code(2 * k), code(2 * k + 1); ev = "KXNBAGAME-26NOV01%s%s" % (a, b); tk = ev + "-" + a
        t0 = T0 + k * 5000
        for i in range(0, 600, 10):
            moved = 0.03 if (i >= 190 and book_leads) or (i >= 210 and not book_leads) else 0.0
            moved += 0.03 if i >= 390 and book_leads or i >= 410 and not book_leads else 0.0
            pr = 0.50 + moved
            db.execute("insert into lt_quote values(?,?,?,?,?,?,?,?)", (t0 + i, tk, "nba", "-".join(ev.split("-")[:2]), pr - 0.01, pr + 0.01, pr, "book"))
        for i in range(0, 600, 20):
            sa = (1 if i >= 200 else 0) + (1 if i >= 400 else 0)           # our row first shows each point at +200 and +400
            db.execute("insert into lt_game values(?,?,?,?,?,?,?,?,?,?,?,?)", (t0 + i, "nba", "G%d" % k, a, b, sa, 0, "1", "", "", 0.5, ""))
    db.commit(); db.close()
    games, _ = LE.load(p)
    return LE.lead_lag(games).get("nba")


def leads():
    a, b = leadlag(True), leadlag(False)
    ok("a book that moves before our row is called BOOK_LEADS", a and a["verdict"] == "BOOK_LEADS", a)
    ok("a book that moves after our row is NO_BOOK_LEAD", b and b["verdict"] == "NO_BOOK_LEAD", b)
    ok("the move is measured toward the scorer in cents", abs(a["pre"] - 0.03) < 0.005 and abs(b["post"] - 0.03) < 0.005, a["pre"], b["post"])
    ok("time to first move is read", b["median_first_move_s"] is not None and 0 < b["median_first_move_s"] <= 60, b["median_first_move_s"])


def triggers():
    p = os.path.join(TMP, "tr.db"); db = sqlite3.connect(p); db.executescript(SCHEMA)
    ev = "KXNBAGAME-26NOV01AAABBB"
    for i in range(0, 300, 10):
        pr = 0.50 + (0.08 if i >= 150 else 0.0)                      # a jump of 8c at t=150 with NO state row near it
        db.execute("insert into lt_quote values(?,?,?,?,?,?,?,?)", (T0 + i, ev + "-AAA", "nba", ev, pr - 0.01, pr + 0.01, pr, "book"))
    for i, (sa, sb) in ((0, (0, 0)), (60, (0, 0)), (100, (2, 0)), (200, (2, 1))):
        db.execute("insert into lt_game values(?,?,?,?,?,?,?,?,?,?,?,?)", (T0 + i, "nba", "G", "AAA", "BBB", sa, sb, "1", "", "", 0.5, ""))
    db.commit(); db.close()
    games, _ = LE.load(p)
    g = games[0]
    e1 = LE.e1_triggers(g)
    ok("E1 finds both score changes with their size and side", [(s, z) for s, z, _t in e1] == [(1, "2+"), (-1, "1")], e1)
    e2 = LE.e2_triggers(g, 0.05, 30.0)
    ok("E2 finds the unexplained 8c jump and fades it (buys the other side)", len(e2) == 1 and e2[0][0] == -1, e2)
    near = LE.e2_triggers(g, 0.05, 10.0)
    ok("E2 uses only rows up to the trigger time", all(t <= T0 + 300 for _s, t in near))
    db = sqlite3.connect(p); db.execute("insert into lt_game values(?,?,?,?,?,?,?,?,?,?,?,?)", (T0 + 140, "nba", "G", "AAA", "BBB", 2, 0, "1", "", "", 0.5, "")); db.commit(); db.close()
    g2 = LE.load(p)[0][0]
    ok("...and a state row inside the window vetoes it", LE.e2_triggers(g2, 0.05, 30.0) == [])


for name, fn in (("costs", costs), ("triggers", triggers), ("leads", leads), ("thin", thin), ("no_leak", no_leak)):
    section(name, fn)
try:
    p, h, out = planted_and_null()
    readonly_and_output(p, h, out)
except Exception:
    print("FAIL planted/readonly raised: " + traceback.format_exc().strip().splitlines()[-1])
