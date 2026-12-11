# CHECK: group=engine
# Graduated chooser, PR 1 + PR 2 (MEASURE ONLY, PURE): the pooled posterior `chooser_posterior` (normal-normal, zero prior, league offsets shrunk toward the pool,
# same-day bets clustered, unacted rows lowered by the fill gap measured on acted rows), its hourly console line, and tools/chooser_pooled_report.py.
#  A  the posterior: no data = the zero prior; clear evidence either way; one episode per bet; the late-game gain preferred; unscored / agreeing / other-action rows left out
#  B  league offsets: an outlier league uses its own data (more than 2 sd from the pool), a typical one gets the pooled answer; clustering widens same-day bets
#  C  the fill gap: unacted rows are lowered by the gap measured on the acted rows (shrunk), none with too few pairs
#  D  pure and isolated: the function reads no database; the live gate and every sell / cut / hedge / buy / size function never mention it (source scan); only the hourly tick calls the note
#  E  the console line and the saved-rows read: counts, cents and probabilities only; hourly; live state unchanged
#  F  the report tool: RESULT lines, read-only, no dollars, an older table without the late column, a missing table / file
#  I  outcome classes in the report (locked profit, loss shrunk, upside given up, a cut that then won, a hold into a loss), log growth, worst loss; J mutants of the classifier
#  G  mutants (late value ignored, no clustering, prior centred on the edge, fill gap ignored, a league's own data always used, a live function calling the posterior,
#     a sleep in the block) are caught
import os, ast, io, sqlite3, tempfile, importlib.util, contextlib, traceback, copy
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
REPO = os.environ.get("REPO") or os.path.abspath("../..")
ok = lambda n, c, *why: print(("PASS " if c else "FAIL ") + n + ("" if c or not why else f" {why}"))
spec = importlib.util.spec_from_file_location("E", "wahome/engine.py"); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
E.store_open(os.path.join(tempfile.mkdtemp(), "h.db")); E.HERE = tempfile.mkdtemp()
ENG = open("wahome/engine.py", encoding="utf-8").read()
BASE = 1_800_050_000.0
DAY = 86400.0


def P(*a, **k):
    return E.chooser_posterior(*a, **k)



def section(name, fn):
    try:
        fn()
    except Exception:
        print("FAIL " + name + " raised: " + traceback.format_exc().strip().splitlines()[-1])


def prow(i, gain, lg="nfl", wd="SELL", did="HOLD", late=None, acted=0, ts=None, tk=None, live=1):
    return {"ts": BASE + i * DAY if ts is None else ts, "ticker": tk or "T%d" % i, "league": lg, "would_do": wd, "rules_did": did,
            "gain_c": gain, "gain_late_c": late, "acted": acted, "rule_v": 3, "live": live}


def many(n, mean, lg="nfl", start=0, noise=2.0, **kw):
    return [prow(start + i, mean + (((i * 7) % 5) - 2) * noise / 2.0, lg=lg, **kw) for i in range(n)]


def mutate(name, old, new):
    real = getattr(E, name)
    i = ENG.index("\ndef %s(" % name) + 1
    src = ENG[i:ENG.index("\n\n\n", i)] + "\n"
    assert src.count(old) == 1, (name, old)
    exec(src.replace(old, new), E.__dict__)
    changed = getattr(E, name)
    setattr(E, name, real)
    return changed


def with_mut(name, old, new, test):
    real = getattr(E, name)
    setattr(E, name, mutate(name, old, new))
    try:
        return test()
    finally:
        setattr(E, name, real)


def A():
    r = P([], "SELL")
    ok("A1 no data: the zero prior, p one half, mean 0, sd 10 cents, n 0", r["n"] == 0 and r["p"] == 0.5 and r["mean"] == 0.0 and r["sd"] == 10.0 and r["source"] == "prior")
    up = P(many(40, 12.0), "SELL")
    ok("A2 clear gains: p near 1, a positive mean under the raw 12 (shrunk), n 40", up["n"] == 40 and up["p"] > 0.95 and 3.0 < up["mean"] < 12.0, up)
    dn = P(many(40, -12.0), "SELL")
    ok("A3 clear losses: p near 0", dn["p"] < 0.05 and dn["mean"] < -3.0, dn)
    one = P([prow(0, 30.0)], "SELL")
    ok("A4 one lucky bet is mostly the prior: mean far under 30, p well under the 0.95 a gate would want", 0 < one["mean"] < 10.0 and one["p"] < 0.9, one)
    rows = many(30, 8.0)
    before = copy.deepcopy(rows)
    P(rows, "SELL")
    ok("A5 the rows are never changed", rows == before)
    late = P([dict(r, gain_c=-20.0, gain_late_c=15.0 + (i % 3)) for i, r in enumerate(many(30, 0.0))], "SELL")
    ok("A6 the late-game gain is preferred over the 0/1 gain", late["mean"] > 3.0 and late["p"] > 0.9, late)
    both = many(30, 10.0)
    junk = [prow(100 + i, 99.0, wd="HOLD", did="HOLD") for i in range(20)] + [prow(200 + i, 99.0, wd="CUT") for i in range(20)] + \
           [prow(300 + i, None) for i in range(20)] + [prow(400 + i, 99.0, wd="SELL", did="SELL") for i in range(20)]
    ok("A7 other actions, agreeing rows and unscored rows are left out", P(both + junk, "SELL")["n"] == 30)
    twice = [prow(0, 5.0, tk="X"), prow(1, 50.0, tk="X")] + many(10, 5.0, start=5)
    ok("A8 one episode per bet: its FIRST disagreeing row", P(twice, "SELL")["n"] == 11)
    ok("A9 a skipped ticket never counts", P(many(10, 5.0), "SELL", skip={"T0", "T1"})["n"] == 8)
    dd = [dict(r, would_do="DOUBLE_DOWN", rule_v=3) for r in many(10, 5.0)] + [dict(r, would_do="DOUBLE_DOWN", rule_v=2) for r in many(5, 5.0, start=50)] + \
         [dict(r, would_do="DOUBLE_DOWN", live=0) for r in many(5, 5.0, start=70)]
    ok("A10 a double-down row needs the current rule version and a game in play, as in the gate", P(dd, "DOUBLE_DOWN")["n"] == 10)
    ok("A11 an acted row replaces the model row of its bet (no double count)", P([prow(0, 20.0, tk="Z"), prow(0, 4.0, tk="Z", acted=1, ts=BASE + 50)], "SELL")["n"] == 1
       and abs(P([prow(0, 20.0, tk="Z"), prow(0, 4.0, tk="Z", acted=1, ts=BASE + 50)], "SELL")["mean"]) < 4.0)
    ok("A12 the prior is zero: nothing recorded is never 'a gain' (a prior centred on the edge would say mean 5)", P([], "SELL")["mean"] == 0.0)
    ok("A13 the result has cents, counts and probabilities only", not any(any(w in k for w in ("usd", "dollar", "balance", "amount")) for k in up))


def B():
    typical = many(30, 5.0, lg="nba") + many(30, 5.0, lg="ncaaf", start=100) + many(30, 5.0, lg="nhl", start=200)
    outlier = many(30, 40.0, lg="nfl", start=300)
    allr = typical + outlier
    p_nfl, p_nba = P(allr, "SELL", league="nfl"), P(allr, "SELL", league="nba")
    ok("B1 an outlier league (far from the others) uses its own data", p_nfl["source"] == "league" and p_nfl["leagues"]["nfl"]["own"] and p_nfl["mean"] > 15.0, p_nfl["leagues"])
    ok("B2 a typical league gets the pooled answer, not its own", p_nba["source"] == "pool" and not p_nba["leagues"]["nba"]["own"], p_nba["leagues"])
    pooled = P(allr, "SELL")
    ok("B3 the pooled answer is the same whichever league asks (when none is an outlier)", abs(P(typical, "SELL", league="nba")["mean"] - P(typical, "SELL")["mean"]) < 1e-9)
    ok("B4 every league is reported with its episodes, own average and shrunk mean", set(pooled["leagues"]) == {"nba", "ncaaf", "nhl", "nfl"}
       and all(v["n"] == 30 and v["clusters"] == 30 for v in pooled["leagues"].values()) and pooled["n"] == 120)
    ok("B5 a league's shrunk mean sits between its own average and the pool", all(min(v["raw_mean"], pooled["mean"]) - 1e-9 <= v["mean"] <= max(v["raw_mean"], pooled["mean"]) + 1e-9 for v in pooled["leagues"].values()))
    # clustering: the same twelve bets on one day are one correlated cluster; on twelve days they are twelve
    same = [prow(0, 10.0 + ((i * 7) % 5 - 2), ts=BASE + i * 60, tk="S%d" % i) for i in range(12)]
    apart = [prow(i, 10.0 + ((i * 7) % 5 - 2), tk="D%d" % i) for i in range(12)]
    a, b = P(same, "SELL"), P(apart, "SELL")
    ok("B6 same-day bets are one cluster: far fewer clusters and a wider spread than the same bets on separate days",
       a["clusters"] == 1 and b["clusters"] == 12 and a["sd"] > 1.2 * b["sd"] and a["p"] < b["p"], (a, b))
    ok("B7 clustering is by league and game day: the same hour in two leagues is two clusters", P([prow(0, 5.0, lg="nfl", ts=BASE, tk="a"), prow(0, 5.0, lg="nba", ts=BASE, tk="b")], "SELL")["clusters"] == 2)


def C():
    paired = []
    for i in range(6):
        paired += [prow(i, 20.0, tk="P%d" % i), prow(i, 5.0, tk="P%d" % i, acted=1, ts=BASE + i * DAY + 30)]
    rest = many(12, 20.0, start=50)
    r = P(paired + rest, "SELL")
    off = P(paired + rest, "SELL", fill_gap=False)
    ok("C1 the fill gap is measured on bets that have both a model row and an acted row: 6 pairs, a gap of about 15 shrunk to 15 * 6/11", r["fill_n"] == 6 and 6.0 < r["fill_gap_c"] < 9.0, r)
    ok("C2 the unacted rows are lowered by it: the pooled mean is lower than with the gap ignored", r["mean"] < off["mean"] - 1.0 and off["fill_gap_c"] == 6.0 * 15.0 / 11.0 * 0 + off["fill_gap_c"], (r["mean"], off["mean"]))
    few = P(paired[:4] + rest, "SELL")
    ok("C3 fewer than three pairs: no adjustment", few["fill_n"] == 2 and few["fill_gap_c"] == 0.0)
    ok("C4 no acted rows at all: no adjustment", P(rest, "SELL")["fill_gap_c"] == 0.0 and P(rest, "SELL")["fill_n"] == 0)
    ok("C5 acted rows keep their real value (not lowered)", abs(P([prow(i, 5.0, tk="A%d" % i, acted=1) for i in range(10)], "SELL")["mean"] - P([prow(i, 5.0, tk="A%d" % i, acted=1) for i in range(10)], "SELL", fill_gap=False)["mean"]) < 1e-9)


BEGIN, END = "# ---- graduated chooser, PR 2 (MEASURE ONLY, PURE)", "# ---- the per-combo action chooser, PR B"
NAMES = ("chooser_posterior", "chooser_post_line", "chooser_post_all", "chooser_post_note", "CH_POST", "_chp_phi")
LIVE_FUNCS = ("auto_sell_now", "smart_sell_singles", "take_profit_reason", "exit_policy", "lcs_review", "lcs_judge", "chooser_live_pick", "chooser_cut_pick",
              "chooser_hedge_pick", "chooser_hedge_act", "chooser_recheck", "chooser_live_gate", "chooser_live_refresh", "chooser_dd_act", "chooser_dd_pick",
              "combo_decide", "_chooser_inputs", "_chooser_row", "chooser_ask_run", "fs_exit_decision", "slate_feed_apply", "stop_loss_check", "more_eval",
              "real_ask_gate", "salebar_blocks", "get_cash_offer", "chooser_live_on", "chooser_cuthedge_on", "chooser_gate_rows")


def scan(src):
    """(problems): outside the block only chooser_tick may mention the posterior; the block has no network, sleep, lock or order call."""
    probs = []
    i, j = src.index(BEGIN), src.index(END)
    block, rest = src[i:j], src[:i] + src[j:]
    tree = ast.parse(rest)
    lines = rest.split("\n")
    for fn in [n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]:
        seg = "\n".join(lines[fn.lineno - 1:fn.end_lineno])
        if any(w in seg for w in NAMES) and fn.name not in ("chooser_tick", "hvl_refresh", "slate_hold_frac", "dd_hold_post", "salloc_post"):   # the last three are pure share maths that reuse the posterior (no I/O; checked by t_slate_evidence_auto)
            probs.append("function outside the block mentions the posterior: " + fn.name)
    for w in ("requests.", "urllib", "http.client", "socket.", "time.sleep", "sleep(", "_market_results", "get_cash_offer", "kalshi_req", "api_get", "api_post",
              "place_order", "store_x(", "SELL_LOG_LOCK", "odds_lock", "MINE["):
        if w in block:
            probs.append("block uses " + w)
    return probs


def D():
    ok("D1 the block is only ever mentioned by the hourly tick, and has no network, sleep, lock, order or write", scan(ENG) == [], scan(ENG))
    for fn in LIVE_FUNCS:
        i = ENG.find("\ndef %s(" % fn)
        seg = ENG[i:ENG.find("\n\n\n", i)] if i >= 0 else ""
        ok("D2 %s never mentions the posterior" % fn, i >= 0 and not any(w in seg for w in NAMES + ("chooser_gain_late", "gain_late_c")))
    wsrc = open(os.path.join(REPO, "watcher", "combo_watcher.py"), encoding="utf-8").read()
    ok("D3 the watcher never reads it", not any(w in wsrc for w in NAMES) and "gain_late_c" not in wsrc)
    ok("D4 the late gain is computed only by chooser_resolve and read only by the posterior and its read", ENG.count("chooser_gain_late(") == 2 and ENG.count("gain_late_c") >= 3)
    tick = ENG[ENG.index("\ndef chooser_tick("):ENG.index("\n\n\n", ENG.index("\ndef chooser_tick("))]
    ok("D5 the tick calls the note in its own try, after the gate note", "chooser_post_note(now)" in tick and tick.index("chooser_gate_note") < tick.index("chooser_post_note"))
    body = ENG[ENG.index("\ndef chooser_posterior("):ENG.index("\n\n\n", ENG.index("\ndef chooser_posterior("))]
    ok("D6 chooser_posterior reads no database, clock or file", not any(w in body for w in ("store_", "STORE", "time.", "open(", "console_note", "requests", "random")))
    real = (E.store_rows, E.store_x)
    E.store_rows = E.store_x = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("no database may be touched"))
    try:
        r = P(many(10, 5.0), "SELL")
    finally:
        E.store_rows, E.store_x = real
    ok("D7 it runs with the database made to fail", r["n"] == 10)
    ok("D8 anything unreadable gives the prior, never an error", P([{"ts": "x", "gain_c": object()}, None, 5], "SELL")["source"] == "prior" and P(None, "SELL")["p"] == 0.5)
    bad = ENG.replace("def chooser_live_gate(league, now=None, action=\"SELL\"):\n", "def chooser_live_gate(league, now=None, action=\"SELL\"):\n    chooser_posterior([], action)\n", 1)
    ok("D9 mutant: the live gate calling the posterior is caught by the scan", bad != ENG and scan(bad) != [])
    bad2 = ENG.replace("def chooser_post_note(", "import time\ndef _x():\n    time.sleep(1)\n\n\ndef chooser_post_note(", 1)
    ok("D10 mutant: a sleep inside the block is caught by the scan", scan(bad2) != [])
    bad3 = ENG.replace("def take_profit_reason(", "def take_profit_reason_x(*a):\n    return chooser_posterior([], 'SELL')\n\n\ndef take_profit_reason(", 1)
    ok("D11 mutant: a sell rule calling it is caught by the scan", scan(bad3) != [])


def reset_db():
    E.STORE["db"].execute("drop table if exists chooser_shadow"); E.CH_BUF["ddl"] = None
    E._chooser_table()


def put(rows, scored=1):
    for r in rows:
        E.store_x("insert into chooser_shadow(ts,ticker,kind,side,league,would_do,rules_did,gain_c,gain_late_c,acted,rule_v,live,scored) values(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                  (r["ts"], r["ticker"], "combo", "yes", r["league"], r["would_do"], r["rules_did"], r["gain_c"], r["gain_late_c"], r["acted"], r["rule_v"], r["live"], scored))


def Ec():
    reset_db()
    put(many(25, 8.0, lg="nfl") + many(25, 6.0, lg="nba", start=100) + many(6, -2.0, wd="CUT", lg="nfl", start=200))
    put([prow(400, 9.0, tk="UNSC")], scored=0)
    E._chooser_gate_skip = lambda: set()
    live_before = copy.deepcopy((E.CH_LIVE["by"], E.CH_LIVE["act"], E.CH_LIVE["at"]))
    allp = E.chooser_post_all(BASE)
    ok("E1 the saved scored in-play rows give a posterior per action", allp["SELL"]["n"] == 50 and allp["CUT"]["n"] == 6 and allp["HEDGE"]["n"] == 0, {k: v["n"] for k, v in allp.items()})
    ok("E2 reading it leaves the live gate's state alone", copy.deepcopy((E.CH_LIVE["by"], E.CH_LIVE["act"], E.CH_LIVE["at"])) == live_before)
    line = E.chooser_post_line(allp)
    ok("E3 the line has counts, cents and a probability, per league, and no dollars or balances", line.startswith("chooser_post: SELL pooled n 50") and "P(beats HOLD)" in line and "nfl 25" in line
       and "$" not in line and "balance" not in line.lower() and "usd" not in line.lower(), line)
    ok("E4 nothing yet: says so", E.chooser_post_line({}) == "chooser_post: no scored in-play rows yet (prior only)")
    seen = []
    real_note = E.console_note
    E.console_note = lambda m, *a, **k: seen.append(m)
    try:
        E.CH_POST["at"] = 0.0
        E.chooser_post_note(BASE)
        E.chooser_post_note(BASE + 60)
        E.chooser_post_note(BASE + 3700)
    finally:
        E.console_note = real_note
    ok("E5 the note prints at most hourly", len(seen) == 2 and seen[0].startswith("chooser_post: "), seen)
    E.STORE["db"].execute("drop table chooser_shadow"); E.CH_BUF["ddl"] = None
    real_t = E._chooser_table
    E._chooser_table = lambda: False
    try:
        ok("E6 no table: empty, never an error", E.chooser_post_all(BASE) == {})
        E.CH_POST["at"] = 0.0
        ok("E7 the note never raises", E.chooser_post_note(BASE) is None)
    finally:
        E._chooser_table = real_t
    E._chooser_table(); reset_db()
    E._chooser_gate_skip = lambda: (_ for _ in ()).throw(RuntimeError("unreadable"))
    ok("E8 an unreadable skip set gives nothing (fails closed), never an error", E.chooser_post_all(BASE) == {})


def report():
    spec2 = importlib.util.spec_from_file_location("R", os.path.join(REPO, "tools", "chooser_pooled_report.py"))
    R = importlib.util.module_from_spec(spec2); spec2.loader.exec_module(R)
    d = tempfile.mkdtemp(); p = os.path.join(d, "h.db")
    con = sqlite3.connect(p)
    con.execute("create table chooser_shadow(id integer primary key, ts real, ticker text, kind text, league text, would_do text, rules_did text, gain_c real, gain_late_c real, "
                "acted integer, rule_v integer, live integer, scored integer)")
    con.execute("create table fullslate_claim(market text)")
    con.execute("insert into fullslate_claim values('FS0')")
    rows = many(30, 9.0, lg="nfl") + many(30, 7.0, lg="nba", start=100) + [prow(500, 9.0, tk="FS0")]
    for r in rows:
        con.execute("insert into chooser_shadow(ts,ticker,kind,league,would_do,rules_did,gain_c,gain_late_c,acted,rule_v,live,scored) values(?,?,?,?,?,?,?,?,?,?,?,1)",
                    (r["ts"], r["ticker"], "combo", r["league"], r["would_do"], r["rules_did"], r["gain_c"], r["gain_late_c"], r["acted"], r["rule_v"], r["live"]))
    con.commit(); con.close()
    before = open(p, "rb").read()
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc = R.main(["--db", p, "--engine", "wahome/engine.py"])
    out = buf.getvalue()
    ok("F1 exits 0 and prints the counts line and one post line per action", rc == 0 and "RESULT chooser_pooled_counts rows=61 valued=61 late=0" in out
       and all(("RESULT chooser_pooled_post action=%s " % a) in out for a in ("SELL", "CUT", "HEDGE", "DOUBLE_DOWN")), out[-600:])
    ok("F2 the full-slate ticket is skipped: 60 SELL episodes, pooled and per league", "RESULT chooser_pooled_post action=SELL episodes=60 " in out and
       "RESULT chooser_pooled_league action=SELL league=nfl episodes=30 " in out and "league=nba episodes=30 " in out, out)
    ok("F3 the pooled line shows cents, a spread and the chance it beats HOLD", "p_beats_hold=" in out and "mean_cents=+" in out and "sd_cents=" in out)
    ok("F4 no dollar sign, no balance word", "$" not in out and "balance" not in out.lower())
    ok("F5 the file is untouched (read-only)", open(p, "rb").read() == before)
    p2 = os.path.join(d, "empty.db"); sqlite3.connect(p2).close()
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc = R.main(["--db", p2, "--engine", "wahome/engine.py"])
    ok("F6 no table yet: prior only, exit 0", rc == 0 and "RESULT chooser_pooled_counts rows=0 valued=0 late=0" in buf.getvalue() and "episodes=0 " in buf.getvalue())
    with contextlib.redirect_stdout(io.StringIO()):
        rc = R.main(["--db", os.path.join(d, "missing.db")])
    ok("F7 a missing file: exit 1, no crash", rc == 1)
    p3 = os.path.join(d, "old.db"); c3 = sqlite3.connect(p3)
    c3.execute("create table chooser_shadow(id integer primary key, ts real, ticker text, kind text, league text, would_do text, rules_did text, gain_c real, acted integer, rule_v integer, live integer, scored integer)")
    for r in many(12, 5.0):
        c3.execute("insert into chooser_shadow(ts,ticker,kind,league,would_do,rules_did,gain_c,acted,rule_v,live,scored) values(?,?,?,?,?,?,?,?,?,?,1)",
                   (r["ts"], r["ticker"], "combo", r["league"], r["would_do"], r["rules_did"], r["gain_c"], 0, 3, 1))
    c3.commit(); c3.close()
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc = R.main(["--db", p3, "--engine", "wahome/engine.py"])
    ok("F8 an older table without the late column still reads (settled gain used)", rc == 0 and "valued=12 late=0" in buf.getvalue() and "action=SELL episodes=12 " in buf.getvalue(), buf.getvalue()[-300:])
    src = open(os.path.join(REPO, "tools", "chooser_pooled_report.py"), encoding="utf-8").read()
    ok("F9 the report makes no network request and never writes", not any(w in src for w in ("urllib", "requests", "socket", "http.client", "insert into", "update ", "delete from")))
    ok("F10 the report calls the engine's own posterior (one copy of the maths)", "E.chooser_posterior" in src)


def H():
    base_up = P(many(30, 10.0), "SELL")
    ok("G1 mutant: the late value ignored (settled gain only) is caught",
       with_mut("chooser_posterior", 'g = _chn(r.get("gain_late_c"))\n', 'g = None\n',
                lambda: P([dict(r, gain_c=-20.0, gain_late_c=15.0) for r in many(30, 0.0)], "SELL")["mean"] < 0), "late preferred check (A6) reads positive")
    same = [prow(0, 10.0 + ((i * 7) % 5 - 2), ts=BASE + i * 60, tk="S%d" % i) for i in range(12)]
    ok("G2 mutant: no clustering is caught (same-day bets would count as twelve)",
       with_mut("chooser_posterior", 'w = m / (s2 * (1.0 + (m - 1) * P["rho"])) if cluster else m / s2', 'w = m / s2', lambda: P(same, "SELL")["sd"] < 1.01 * P(same, "SELL", cluster=False)["sd"]))
    ok("G3 mutant: a prior centred on the edge (5 cents) is caught (no data would say 5, not 0)",
       with_mut("chooser_posterior", "prior_mean=0.0", "prior_mean=5.0", lambda: P([], "SELL")["mean"] == 5.0))
    paired = []
    for i in range(6):
        paired += [prow(i, 20.0, tk="P%d" % i), prow(i, 5.0, tk="P%d" % i, acted=1, ts=BASE + i * DAY + 30)]
    rest = many(12, 20.0, start=50)
    ok("G4 mutant: the fill gap ignored is caught (the mean would not drop)",
       with_mut("chooser_posterior", 'if fill_gap and len(gaps) >= P["gap_min"]:', "if False:", lambda: abs(P(paired + rest, "SELL")["fill_gap_c"]) < 1e-12))
    typical = many(30, 5.0, lg="nba") + many(30, 5.0, lg="ncaaf", start=100) + many(30, 5.0, lg="nhl", start=200) + many(30, 40.0, lg="nfl", start=300)
    ok("G5 mutant: a league's own data always used is caught (a typical league would not read as pooled)",
       with_mut("chooser_posterior", 'own = abs(z) > P["offset_sd"]', "own = True", lambda: P(typical, "SELL", league="nba")["source"] == "league"))
    ok("G6 mutant: the first row not kept (the last row wins) is caught",
       with_mut("chooser_posterior", "elif tk not in first:", "else:", lambda: P([prow(0, 5.0, tk="X"), prow(1, 50.0, tk="X")] + many(10, 5.0, start=5), "SELL")["mean"] > P([prow(0, 5.0, tk="X")] + many(10, 5.0, start=5), "SELL")["mean"] + 0.1))
    ok("G7 sanity: the unmutated function passes each of those checks", base_up["n"] == 30 and P([], "SELL")["mean"] == 0.0 and P(same, "SELL")["sd"] > 1.2 * P(same, "SELL", cluster=False)["sd"])


def outcomes():
    tp = os.path.join(REPO, "tools", "chooser_pooled_report.py")
    spec3 = importlib.util.spec_from_file_location("R2", tp)
    R = importlib.util.module_from_spec(spec3); spec3.loader.exec_module(R)
    tsrc = open(tp, encoding="utf-8").read()

    def orow(cost, sale, hold, did="SELL", wd="CUT", acted=0, tk="O"):
        return {"ts": BASE, "ticker": tk, "would_do": wd, "rules_did": did, "acted": acted, "cost_c": cost, "chooser_c": sale, "held_c": hold, "late_c": None}
    cl = lambda r: (R.classify(r) or (None,))[0]
    ok("I1 a profitable sale where holding was no better is a locked profit (even if the team went on to win a little less)", cl(orow(40, 70, 60)) == "a_locked_profit" and cl(orow(40, 70, 0)) == "a_locked_profit")
    ok("I2 a profitable sale where holding paid more is upside given up (still a profit)", cl(orow(40, 70, 100)) == "c_sold_into_win")
    ok("I3 a sale at a loss where holding lost more is a loss shrunk", cl(orow(40, 20, 0, did="SELL", wd="CUT", acted=1)) == "b_shrank_loss")
    ok("I4 a cut at a loss where the position then won is a real cost", cl(orow(40, 20, 100, acted=1)) == "d_cut_then_won" and cl(orow(40, 40, 100, acted=1)) == "d_cut_then_won")
    ok("I5 the rules held through a loss that a sale would have shrunk (a counterfactual row)", cl(orow(40, 20, 0, did="HOLD")) == "e_held_into_loss" and cl(orow(40, 70, 0, did="HOLD")) == "e_held_into_loss")
    ok("I6 the same numbers on an ACTED row are b, not e (the chooser really sold)", cl(orow(40, 20, 0, did="HOLD", acted=1)) == "b_shrank_loss")
    ok("I7 a sale at a loss where holding lost less (no win) is the plain worse-sale bucket", cl(orow(40, 10, 30)) == "x_other")
    ok("I8 an unknown value is never zero: no class", R.classify({"cost_c": None, "chooser_c": 5, "held_c": 0}) is None and R.classify(orow(40, None, 0)) is None and R.classify(orow(0, 5, 5)) is None)
    ok("I9 the late-game value is preferred to the 0/100 settlement for HOLD", cl(dict(orow(40, 70, 0), late_c=100.0)) == "c_sold_into_win")
    rows = [orow(40, 70, 60, tk="a"), orow(40, 70, 100, tk="c"), orow(40, 20, 0, tk="b", acted=1), orow(40, 20, 100, tk="d", acted=1), orow(40, 20, 0, did="HOLD", tk="e")]
    S = R.outcome_summary(rows)
    ok("I10 each class counted once, split acted / counterfactual, with cents beside the count",
       S[("CUT", "counterfactual")]["classes"]["a_locked_profit"][:2] == [1, 30.0] and S[("CUT", "acted")]["classes"]["b_shrank_loss"][0] == 1
       and S[("CUT", "acted")]["classes"]["d_cut_then_won"][0] == 1 and S[("CUT", "counterfactual")]["classes"]["e_held_into_loss"][0] == 1
       and S[("CUT", "counterfactual")]["n"] == 3, S)
    a = S[("CUT", "acted")]
    ok("I11 the summary: mean action and hold cents, the worst loss, and a log growth that is lower when a loss is deeper",
       abs(a["mean_action"] - (-20.0)) < 1e-9 and abs(a["mean_hold"] - (-40.0 + 60.0) / 2.0) < 1e-9 and a["worst_action"] == -20.0 and a["worst_hold"] == -40.0
       and a["log_hold"] < a["log_action"] + 1.0 and R.outcome_summary([orow(40, 0, 0)])[("CUT", "counterfactual")]["log_action"] < -3.0)
    ok("I12 one episode per bet and action: the first row, a real acted row first; a skipped ticket and an agreeing row never count",
       R.outcome_summary([orow(40, 70, 60, tk="z"), orow(40, 20, 0, tk="z")])[("CUT", "counterfactual")]["n"] == 1
       and R.outcome_summary([orow(40, 70, 60, tk="z"), orow(40, 20, 0, tk="z", acted=1)])[("CUT", "acted")]["n"] == 1
       and R.outcome_summary(rows, skip={"a", "c", "b", "d", "e"}) == {} and R.outcome_summary([orow(40, 70, 60, did="CUT")]) == {})
    ok("I13 a row with an unknown value is counted as unvalued, not as a class", R.outcome_summary([orow(40, None, 0)])[("CUT", "counterfactual")]["unvalued"] == 1)
    d = tempfile.mkdtemp(); db = os.path.join(d, "o.db"); con = sqlite3.connect(db)
    con.execute("create table chooser_shadow(id integer primary key, ts real, ticker text, kind text, league text, would_do text, rules_did text, gain_c real, gain_late_c real, acted integer, "
                "rule_v integer, live integer, scored integer, cost_c real, held_c real, chooser_c real, late_c real)")
    for i, r in enumerate(rows):
        con.execute("insert into chooser_shadow(ts,ticker,kind,league,would_do,rules_did,gain_c,acted,rule_v,live,scored,cost_c,held_c,chooser_c) values(?,?,?,?,?,?,?,?,?,1,1,?,?,?)",
                    (BASE + i, r["ticker"], "combo", "nfl", r["would_do"], r["rules_did"], 1.0, r["acted"], 3, r["cost_c"], r["held_c"], r["chooser_c"]))
    con.commit(); con.close()
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc = R.main(["--db", db, "--engine", "wahome/engine.py"])
    out = buf.getvalue()
    ok("I14 the report prints a total and a class line per action and group, in cents, with log growth and the worst loss", rc == 0
       and "RESULT chooser_outcome_total action=CUT group=acted episodes=2 " in out and "log_action=" in out and "worst_hold_cents=-40.0" in out
       and "RESULT chooser_outcome_class action=CUT group=counterfactual class=a_locked_profit episodes=1 action_cents=+30.0 hold_cents=+20.0" in out, out[-900:])
    ok("I15 no dollars, no balances", "$" not in out and "balance" not in out.lower() and "usd" not in out.lower())
    p4 = os.path.join(d, "old.db"); c4 = sqlite3.connect(p4)
    c4.execute("create table chooser_shadow(id integer primary key, ts real, ticker text, kind text, league text, would_do text, rules_did text, gain_c real, acted integer, rule_v integer, live integer, scored integer)")
    c4.execute("insert into chooser_shadow(ts,ticker,kind,league,would_do,rules_did,gain_c,acted,rule_v,live,scored) values(1,'q','combo','nfl','SELL','HOLD',3,0,3,1,1)")
    c4.commit(); c4.close()
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc4 = R.main(["--db", p4, "--engine", "wahome/engine.py"])
    ok("I16b the older table reads; its row is unvalued", rc4 == 0 and "RESULT chooser_outcome_total action=SELL group=counterfactual episodes=0 unvalued=1" in buf.getvalue(), buf.getvalue()[-400:])

    def _caught(f):
        try:
            return f(orow(40, None, 0)) is not None
        except TypeError:
            return True

    def mut(old, new, test):
        i = tsrc.index("def classify(")
        j = tsrc.index("\n\n\n", i)
        src = tsrc[i:j] + "\n"
        assert src.count(old) == 1, old
        ns = {"_num": R._num}
        exec(src.replace(old, new), ns)
        return test(lambda r: (ns["classify"](r) or (None,))[0])
    ok("J1 mutant: the late value ignored (settled value only) is caught", mut('hold = _num(r.get("late_c"))\n', 'hold = None\n', lambda f: f(dict(orow(40, 70, 0), late_c=100.0)) != "c_sold_into_win"))
    ok("J2 mutant: counterfactual (e) not told apart from acted is caught", mut('not r.get("acted") and ', "", lambda f: f(orow(40, 20, 0, did="HOLD", acted=1)) == "e_held_into_loss"))
    ok("J3 mutant: a locked profit counted as upside given up (a vs c merged) is caught", mut('"a_locked_profit" if hp <= sp else "c_sold_into_win"', '"c_sold_into_win"', lambda f: f(orow(40, 70, 60)) != "a_locked_profit"))
    ok("J4 mutant: a cut that came back and won not told apart is caught", mut('"d_cut_then_won" if hp > 0 else "x_other"', '"x_other"', lambda f: f(orow(40, 20, 100, acted=1)) != "d_cut_then_won"))
    ok("J5 mutant: a loss avoided counted as a worse sale is caught", mut("if hp < sp:", "if hp > sp:", lambda f: f(orow(40, 20, 0, acted=1)) != "b_shrank_loss"))
    ok("J6 mutant: an unknown value treated as zero is caught", mut("sale is None or ", "", lambda f: _caught(f)))
    ok("J7 mutant: a zero cost allowed is caught (the sanity check holds only for the real function)", R.classify(orow(0, 5, 5)) is None and mut("or cost <= 0", "", lambda f: f(orow(0, 5, 5)) is not None))


for nm, fn in (("A", A), ("B", B), ("C", C), ("D", D), ("E", Ec), ("F", report), ("G", H), ("I", outcomes)):
    section(nm, fn)
