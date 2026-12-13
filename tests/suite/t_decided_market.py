# CHECK: group=engine
# tools/decided_market_report.py (candidate 3, late-game decided-market capture): offline, read-only, measure-only, on a synthetic
# live_ticks.db + history db with a known answer. Checked: fee is the engine's own, the safe-margin table, one call per game inside the last
# N minutes only, exact ask / gap / net / wrong rate, unresolved games excluded, latency grid, verdicts (COLLECTING / CANDIDATE / NO_EDGE),
# files byte-identical, no ticker / date / dollar in the output, no engine/watcher code reads it. Then MUTANTS: each deliberately broken
# copy of the tool must fail at least one check.
import os, re, hashlib, sqlite3, tempfile, importlib.util, traceback, types
REPO = os.environ.get("REPO") or os.path.abspath("../..")
TOOL = os.path.join(REPO, "tools", "decided_market_report.py")
SRC = open(TOOL).read()
ok = lambda n, c, *why: print(("PASS " if c else "FAIL ") + n + ("" if c or not why else f" {why}"))
TMP = tempfile.mkdtemp()
T0 = 1_700_000_000
SCHEMA = ("create table lt_quote(ts real, ticker text, league text, game text, bid real, ask real, mid real, src text, bid_sz real, ask_sz real, held int);"
          "create table lt_game(ts real, league text, game text, team_a text, team_b text, score_a int, score_b int, period text, clock text, poss text, frac real, poss_side text);"
          "create table lt_meta(k text primary key, v real);")


def load(src=SRC):
    mod = types.ModuleType("dmr")
    mod.__file__ = TOOL                      # the tool finds live_entry_report.py and the engine's FEE_RATE beside itself
    exec(compile(src, TOOL, "exec"), mod.__dict__)
    return mod


def code(n):
    return "".join(chr(65 + (n // d) % 26) for d in (676, 26, 1))


def build(path, hist, n=100, wrong=0, ask=0.96, lg="nba", lead_late=20, unresolved=0, extra=None, early=0):
    """n games. Score 50-48 with 24 min left (no call), then lead_late with 5 min left (the call, first row inside 10 min), the leader's ask is `ask`
    at the call (a quote 20 s later is 99.5c). The first `wrong` leaders LOSE (the planted wrong calls); the last `unresolved` have no outcome."""
    db = sqlite3.connect(path); db.executescript(SCHEMA)
    hdb = sqlite3.connect(hist); hdb.execute("create table wp_outcome(ticker text primary key, outcome text, ts real)")
    for k in range(n):
        a, b = code(2 * k), code(2 * k + 1)
        ev = "KX%sGAME-26NOV%02d%s%s" % (lg.upper(), 1 + k % 28, a, b)
        tk, g, t0 = ev + "-" + a, "-".join(ev.split("-")[:2]), T0 + k * 10000
        for ts, bid, ak in ((t0, ask - 0.20, ask - 0.19), (t0 + 90, ask - 0.01, ask), (t0 + 120, 0.99, 0.995)):
            db.execute("insert into lt_quote values(?,?,?,?,?,?,?,?,?,?,?)", (ts, tk, lg, g, bid, ak, (bid + ak) / 2, "book", None, None, None))
        db.execute("insert into lt_quote values(?,?,?,?,?,?,?,?,?,?,?)", (t0 + 90, ev + "-" + b, lg, g, 0.03, 0.05, 0.04, "book", None, None, None))
        for ts, sa, sb, left in ((t0, 50 + early, 48, 24.0), (t0 + 100, 48 + lead_late, 48, 5.0), (t0 + 160, 50 + lead_late, 48, 1.0)):
            db.execute("insert into lt_game values(?,?,?,?,?,?,?,?,?,?,?,?)", (ts, lg, "G%d" % k, a, b, sa, sb, "4", "", "", left / 48.0, ""))
        if k < n - unresolved:
            hdb.execute("insert into wp_outcome values(?,?,?)", (tk, "no" if k < wrong else "yes", t0 + 5000))
    for fn in (extra or []):
        fn(db, hdb)
    db.commit(); db.close(); hdb.commit(); hdb.close()


def mk(**kw):
    d = tempfile.mkdtemp()
    t, h = os.path.join(d, "t.db"), os.path.join(d, "h.db")
    build(t, h, **kw)
    return t, h


def go(M, t, h, minutes=10.0):
    out = []
    res = M.run(t, h, out.append, minutes=minutes, boots=200)
    return res, out


def checks(M):
    """All behavioural checks against a loaded module; returns a list of (name, passed). Used for the real tool and for every mutant."""
    R = []
    add = lambda n, c: R.append((n, bool(c)))
    f = M.fee
    add("fee 0.07*p*(1-p)", abs(f(0.5) - 0.0175) < 1e-12 and f(0.0) == 0 and f(1.0) == 0 and abs(f(0.96) - 0.07 * 0.96 * 0.04) < 1e-12)
    add("need_margin nba 5 min z3.5 = 14", M.need_margin("nba", 5.0, 3.5) == 14)
    add("need_margin floor holds at 0 min", M.need_margin("nba", 0.0, 3.5) == 8 and M.need_margin("nhl", 1.0, 3.5) == 3)
    add("need_margin unknown league is None", M.need_margin("curling", 5.0, 3.5) is None)
    # planted: 100 decided games, all won, ask 96c
    t, h = mk()
    r, _ = go(M, t, h)
    c = r["cells"]["ALL|3.5|10"]
    clean = 1 - 0.96 - M.fee(0.96)
    add("100 calls, 0 wrong", c["n"] == 100 and c["wrong"] == 0)
    add("gap to 100c is 4c", abs(c["gap_to_100"] - 0.04) < 1e-9 and abs(c["mean_ask"] - 0.96) < 1e-9)
    add("spread is 1c", abs(c["mean_spread"] - 0.01) < 1e-9)
    add("net per contract = 1 - ask - fee", abs(c["net_per_contract"] - clean) < 1e-9)
    add("share at or under 98c is 100%", c["share_ask_le_98c"] == 1.0)
    add("candidate verdict on a clean planted edge", c["verdict"] == "CANDIDATE" and r["verdict"] == "CANDIDATE")
    add("one call per game", r["calls"]["decided"] == 100 and r["calls"]["games"] == 100)
    add("latency 30 s sees the 99.5c book: nothing tradeable", r["cells"]["ALL|3.5|30"]["n"] == 0)
    # 5 wrong of 100: wrong rate exact, net = mean(y) - ask - fee, verdict NO_EDGE
    t, h = mk(wrong=5)
    r, _ = go(M, t, h)
    c = r["cells"]["ALL|3.5|10"]
    add("5 wrong of 100 counted", c["n"] == 100 and c["wrong"] == 5 and abs(c["wrong_rate"] - 0.05) < 1e-9)
    add("net with wrong calls exact", abs(c["net_per_contract"] - (0.95 - 0.96 - M.fee(0.96))) < 1e-9)
    add("wrong calls beat the gain: NO_EDGE", c["verdict"] == "NO_EDGE" and c["net_per_contract"] < 0)
    add("upper bound above the rate", c["wrong_upper95"] > 0.05)
    # 1 wrong of 100 at 96c: wrong rate 1% is under breakeven 3.7c? no: breakeven wrong rate = 1-ask-fee = 3.7%, so the gain exists
    t, h = mk(wrong=1)
    r, _ = go(M, t, h)
    c = r["cells"]["ALL|3.5|10"]
    add("1 wrong of 100 at 96c still positive", abs(c["net_per_contract"] - (0.99 - 0.96 - M.fee(0.96))) < 1e-9 and c["net_per_contract"] > 0)
    # 99c ask, none wrong in 100: the interval is above zero but one wrong call in 27 would erase it, so the bound says NO_EDGE
    t, h = mk(ask=0.99)
    r, _ = go(M, t, h)
    c = r["cells"]["ALL|3.5|10"]
    add("99c ask, 0 wrong of 100: bound above breakeven is NO_EDGE", c["n"] == 100 and c["net_lo95"] > 0 and c["wrong_upper95"] > c["breakeven_wrong_rate"] and c["verdict"] == "NO_EDGE")
    # the book row used must be fresh
    S = types.SimpleNamespace(ts=[100.0], bid=[0.9], ask=[0.95])
    add("quote_at: fresh row used, old row refused, future row never", M.quote_at(S, 130.0) == (0.9, 0.95) and M.quote_at(S, 100.0 + 61.0) is None and M.quote_at(S, 99.0) is None)
    # thin data
    t, h = mk(n=10)
    r, _ = go(M, t, h)
    add("10 calls is COLLECTING", r["verdict"] == "COLLECTING")
    # window: a 20-point lead with 24 min left is NOT a call when only the last 10 min count; with minutes=30 the 50-48 row is no call either
    t, h = mk(lead_late=5)
    r, _ = go(M, t, h)
    add("lead 5 with 5 min left is under the table: no call", r["calls"]["decided"] == 0 and r["cells"]["ALL|3.5|10"]["n"] == 0)
    t, h = mk()
    r30, _ = go(M, t, h, minutes=30.0)
    add("window widens only to rows that meet the table", r30["calls"]["decided"] == 100)
    t, h = mk()
    r2, _ = go(M, t, h, minutes=2.0)
    add("window of 2 min: the 5-min-left row is outside, the 1-min row (lead 22) is the call", r2["calls"]["decided"] == 100)
    # a huge lead 24 min out is outside a 10 minute window (the call waits for the 5-min row, ask 96c) but is the call in a 30 minute window
    t, h = mk(n=40, early=35)
    r10, _ = go(M, t, h, minutes=10.0)
    r30, _ = go(M, t, h, minutes=30.0)
    add("window: early lead waits for the last 10 min", abs(r10["cells"]["ALL|3.5|10"]["mean_ask"] - 0.96) < 1e-9)
    add("window: 30 min window takes the early call", abs(r30["cells"]["ALL|3.5|10"]["mean_ask"] - 0.77) < 1e-9)
    # a tie at the late row is never a call
    t, h = mk(lead_late=0)
    r, _ = go(M, t, h)
    add("tie is never decided", r["calls"]["decided"] == 0)
    # unknown league
    t, h = mk(lg="curling")
    r, _ = go(M, t, h)
    add("league with no table is skipped and counted", r["calls"]["decided"] == 0 and r["calls"]["no_table"] == 100)
    # unresolved games are left out, not counted as wins or losses
    t, h = mk(n=100, unresolved=40)
    r, _ = go(M, t, h)
    c = r["cells"]["ALL|3.5|10"]
    add("unresolved calls excluded", c["n"] == 60 and c["wrong"] == 0)
    # reversal and lapse are counted: the last row ties the game
    def flip(db, hdb):
        db.execute("insert into lt_game select ts + 1000, league, game, team_a, team_b, 50, 50, period, clock, poss, 0.01, poss_side from lt_game where game='G0' and score_a=70")
    t, h = mk(n=40, extra=[flip])
    r, _ = go(M, t, h)
    add("a reversed call is counted", r["cells"]["ALL|3.5|10"]["reversed"] == 1)
    # read-only: files byte-identical, output has no ticker, date or dollar sign
    t, h = mk(wrong=2)
    before = [hashlib.sha256(open(p, "rb").read()).hexdigest() for p in (t, h)]
    r, out = go(M, t, h)
    after = [hashlib.sha256(open(p, "rb").read()).hexdigest() for p in (t, h)]
    add("read only: both files byte-identical", before == after)
    txt = "\n".join(out)
    add("no ticker, date or dollar in the output", not re.search(r"KX[A-Z]|26NOV|\$|\d{4}-\d{2}-\d{2}", txt) and "RESULT VERDICT" in txt)
    return R


def real():
    M = load()
    res = checks(M)
    for n, c in res:
        ok(n, c)
    return res


def static():
    eng = open(os.path.join(REPO, "nfl_combo_planner.py")).read()
    rate = float(re.search(r"^FEE_RATE\s*=\s*([0-9.]+)", eng, re.M).group(1))
    ok("tool fee rate is the engine's own", abs(load().FEE_RATE - rate) < 1e-12, rate)
    wat = open(os.path.join(REPO, "watcher", "combo_watcher.py")).read()
    ok("no engine or watcher code reads the tool", "decided_market_report" not in eng and "decided_market_report" not in wat)
    ok("tool opens nothing for writing and imports no network library", not re.search(r"\.execute\(\s*[\"'](insert|update|delete|create|drop)|urllib|requests|socket|open\([^)]*[\"']w", SRC, re.I))
    ok("no recorder or setting added: no decided_capture_off key exists", "decided_capture_off" not in eng)


MUTANTS = {
    "fee drops the (1-p) factor": ("return FEE_RATE * p * (1.0 - p)", "return FEE_RATE * p"),
    "wrong counts the winners": ("wrong = sum(1 for x in tr if x[\"y\"] == 0)", "wrong = sum(1 for x in tr if x[\"y\"] == 1)"),
    "net forgets the fee": ("\"net\": s.y - ask - fee(ask)", "\"net\": s.y - ask"),
    "window ignored": ("if left > minutes or sa == sb:", "if sa == sb:"),
    "floor removed": ("return max(floor, int(math.ceil(", "return max(0, int(math.ceil("),
    "stale book accepted without a limit": ("if i < 0 or t - s.ts[i] > stale:", "if i < 0:"),
    "book from the future": ("i = bisect.bisect_right(s.ts, t) - 1", "i = bisect.bisect_right(s.ts, t + 40) - 1"),
    "unresolved treated as a loss": ("if s.y is None:\n            unres += 1\n            continue", "if s.y is None:\n            s.y = 0"),
    "ask at 100c taken": ("if ask >= 0.995:", "if ask >= 1.5:"),
    "verdict ignores the wrong-call bound": ("and wu is not None and wu < clean and n >= MIN_PASS_CALLS", "and n >= MIN_PASS_CALLS"),
    "collecting threshold removed": ("if n < MIN_CALLS:", "if n < 1:"),
    "the loser's market is bought": ("mk = [s for s in g.series.values() if s.tail == team]", "mk = [s for s in g.series.values() if s.tail != team]"),
}


def mutants():
    for name, (old, new) in MUTANTS.items():
        if SRC.count(old) != 1:
            ok("mutant text found once: " + name, False, SRC.count(old))
            continue
        try:
            res = checks(load(SRC.replace(old, new)))
            caught = any(not c for _, c in res)
        except Exception:
            caught = True
        ok("mutant caught: " + name, caught)


def section(name, fn):
    try:
        fn()
    except Exception:
        print("FAIL " + name + " raised: " + " | ".join(traceback.format_exc().strip().splitlines()[-3:]))


section("real", real)
section("static", static)
section("mutants", mutants)
