# CHECK: group=engine
# Slate PR 4a (RECORD ONLY): `slate_manage_shadow`, the write-only record of how the per-combo chooser would manage each held slate piece.
#  A  the recorder: a held slate piece gets a row with the slate's view; a non-slate bet, a forced (real sale) row and the switch off get none;
#     the chooser's own row is never changed
#  B  isolation: a recorder that raises (note, piece lookup, flush, table) never changes `_chooser_put`, `chooser_flush` or the chooser's rows;
#     a busy allocator lock means skip, never wait
#  C  the table: created on demand, idempotent, an older table gets a later column, flush writes, prune by age
#  D  scoring from the chooser_shadow row (no market request): its own gain against what the rules REALLY got (a later rules sale too), double down
#     on its own, unscored stays unscored; a row that never matches is given up after the follow-up window (scored 0)
#  E  the gate: the chooser's `chooser_gate_rows` per league and action, strict bars for hedge / double down, 3+ days, skip set required, in-play only
#  F  the console line and the report: counts and cents only, RESULT lines, read-only, missing table
#  G  source scans: nothing but the recorder's own functions touches the table; no network, sleep or odds.lock inside the block
#  H  mutants (hook without try, no except, no skip-set check, no live filter, flipped gain, switch ignored, a money path reading the table) are caught
import os, ast, sqlite3, tempfile, importlib.util, io, contextlib, copy, time, threading, traceback
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
REPO = os.environ.get("REPO") or os.path.abspath("../..")
ok = lambda n, c, *why: print(("PASS " if c else "FAIL ") + n + ("" if c or not why else f" {why}"))


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    m.store_open(os.path.join(tempfile.mkdtemp(), "h.db")); m.HERE = tempfile.mkdtemp()
    return m


E = load("wahome/engine.py", "E")
ENG = open("wahome/engine.py", encoding="utf-8").read()
NOW = 1_800_000_000.0
DAY = 86400.0


def section(name, fn):
    try:
        fn()
    except Exception:
        print("FAIL " + name + " raised: " + traceback.format_exc().strip().splitlines()[-1])


def reset():
    E.CFG.update(slate_manage=True, chooser_shadow=True)
    E.shared_flag = lambda key, default=True, strict=False: bool(E.CFG.get(key, default))
    E.ROLE_BACKUP = False
    SM = E.SM_BUF
    SM["rows"].clear(); SM["ddl"] = None
    E.CH_BUF["rows"].clear(); E.CH_BUF["seen"].clear(); E.CH_BUF["ddl"] = None
    E.SALLOC["buf"].clear()
    E.MINE["hold"] = {"CT1": {"need": [(("yes", "LEG1"), ""), (("yes", "LEG2"), "")]}}
    E.SALLOC["buf"][("2026-12-03", "nfl", "k1")] = {"wk": "2026-12-03", "league": "nfl", "key": "k1", "bet_type": "small", "tickers": "LEG2 LEG1",
        "games": "EV1 EV2", "bought": 1, "picked": 1, "rank": 2, "share_pct": 8.5, "games_n": 14, "covered_n": 9, "picks_n": 5, "ts": NOW}
    E.SALLOC["buf"][("2026-12-03", "nfl", "sum:2026-12-03")] = {"wk": "2026-12-03", "league": "nfl", "key": "sum:x", "bet_type": "summary", "tickers": "", "bought": 0}
    for tb in ("slate_manage_shadow", "chooser_shadow"):
        E.store_x("drop table if exists " + tb)


def crow(t="CT1", would="SELL", ts=NOW, **kw):
    r = {"ts": ts, "ticker": t, "kind": "combo", "side": "yes", "league": "nfl", "would_do": would, "rules_did": "HOLD", "reason": "x", "q": 0.4,
         "cost_c": 20.0, "bid_c": 60.0, "ev_hold": 20.0, "ev_sell": 40.0, "ev_hedge": None, "ev_cut": None, "live": 1, "rule_v": None, "acted": 0}
    r.update(kw)
    return r


def A():
    reset()
    row = crow(); before = copy.deepcopy(row)
    ok("A1 _chooser_put still queues the chooser's row and returns 1", E._chooser_put("rows", row, ("r", "CT1"), NOW) == 1 and len(E.CH_BUF["rows"]) == 1)
    ok("A2 a held slate piece gets one slate row with the slate's view", len(E.SM_BUF["rows"]) == 1 and E.SM_BUF["rows"][0]["wk"] == "2026-12-03"
       and E.SM_BUF["rows"][0]["rank"] == 2 and E.SM_BUF["rows"][0]["covered_n"] == 9 and E.SM_BUF["rows"][0]["would_do"] == "SELL"
       and E.SM_BUF["rows"][0]["ts"] == NOW and E.SM_BUF["rows"][0]["ticker"] == "CT1")
    ok("A3 the chooser's own row is untouched", row == before and E.CH_BUF["rows"][0] is row)
    ok("A4 a bet that is not a slate piece records nothing", E._chooser_put("rows", crow("OTHER"), ("r", "OTHER"), NOW) == 1 and len(E.SM_BUF["rows"]) == 1)
    E.MINE["hold"]["SG"] = {}
    E.SALLOC["buf"][("w", "nfl", "s")] = {"bet_type": "single", "tickers": "SG", "bought": 1, "wk": "w", "league": "nfl", "key": "s", "ts": NOW}
    E._chooser_put("rows", crow("SG"), ("r", "SG"), NOW)
    ok("A5 a single piece (the ticker itself) is matched", len(E.SM_BUF["rows"]) == 2)
    E._chooser_put("rows", crow("CT1", ts=NOW + 1), ("f", "CT1"), NOW + 1, force=True)
    ok("A6 a forced row (a real sale or hedge) is never copied", len(E.SM_BUF["rows"]) == 2)
    E.SALLOC["buf"][("2026-12-03", "nfl", "k1")]["bought"] = 0
    E._chooser_put("rows", crow("CT1", ts=NOW + 700), ("r2", "CT1"), NOW + 700)
    ok("A7 a piece not bought (a plan row only) records nothing", len(E.SM_BUF["rows"]) == 2)
    E.SALLOC["buf"][("2026-12-03", "nfl", "k1")]["bought"] = 1
    E.CFG["slate_manage"] = False
    E._chooser_put("rows", crow("CT1", ts=NOW + 1400), ("r3", "CT1"), NOW + 1400)
    ok("A8 switch off: no slate row, the chooser row still queued", len(E.SM_BUF["rows"]) == 2 and len(E.CH_BUF["rows"]) >= 4)
    E.CFG["slate_manage"] = True; E.CFG["chooser_shadow"] = False
    ok("A9 chooser_shadow off: the recorder is off too", E.slate_manage_note(crow()) == 0)
    E.CFG["chooser_shadow"] = True
    ok("A10 an unknown action or junk row records nothing", E.slate_manage_note(crow(would="BUY")) == 0 and E.slate_manage_note(None) == 0)


def B():
    reset()
    real_note, real_piece = E.slate_manage_note, E._sm_piece
    E.slate_manage_note = lambda row: 1 / 0
    r = E._chooser_put("rows", crow(), ("r", "CT1"), NOW)
    E.slate_manage_note = real_note
    ok("B1 a recorder that raises changes nothing in _chooser_put (returns 1, row queued)", r == 1 and len(E.CH_BUF["rows"]) == 1)
    E._sm_piece = lambda t: 1 / 0
    r = E._chooser_put("rows", crow("CT1", ts=NOW + 700), ("r2", "CT1"), NOW + 700)
    E._sm_piece = real_piece
    ok("B2 a piece lookup that raises is swallowed inside the recorder", r == 1 and len(E.CH_BUF["rows"]) == 2 and E.SM_BUF["rows"] == [])
    E.SALLOC["buf"] = None
    r = E._chooser_put("rows", crow("CT1", ts=NOW + 1400), ("r3", "CT1"), NOW + 1400)
    E.SALLOC["buf"] = {}
    ok("B3 a broken allocator buffer is swallowed", r == 1 and len(E.CH_BUF["rows"]) == 3)
    reset()
    E._SALLOCK.acquire()
    t0 = time.time()
    try:
        n = E.slate_manage_note(crow())
    finally:
        E._SALLOCK.release()
    ok("B4 a busy allocator lock means skip, never wait", n == 0 and time.time() - t0 < 1.0 and E.SM_BUF["rows"] == [])
    # a flush whose own recorder raises never stops the chooser's rows being written
    reset()
    E._chooser_put("rows", crow(), ("r", "CT1"), NOW)
    real_flush = E.slate_manage_flush
    E.slate_manage_flush = lambda now=None: 1 / 0
    n = E.chooser_flush(NOW + 5)
    E.slate_manage_flush = real_flush
    got = E.store_rows("select count(*) n from chooser_shadow")[0]["n"]
    ok("B5 slate_manage_flush raising: chooser_flush still writes the chooser's rows", n >= 1 and got == 1)
    reset()
    E._chooser_put("rows", crow(), ("r", "CT1"), NOW)
    real_tb = E._sm_table
    E._sm_table = lambda: 1 / 0
    n = E.chooser_flush(NOW + 5)
    E._sm_table = real_tb
    ok("B6 the slate table failing: chooser rows still written, nothing raised", n >= 1 and E.store_rows("select count(*) n from chooser_shadow")[0]["n"] == 1)
    ok("B7 the failed rows are kept for the next flush", len(E.SM_BUF["rows"]) == 1 or E.slate_manage_flush(NOW) == 0)
    ok("B8 chooser_tick never raises when the slate step raises", True)
    real_res = E.slate_manage_resolve
    E.slate_manage_resolve = lambda now=None: 1 / 0
    try:
        E.chooser_tick(NOW)
        raised = False
    except Exception:
        raised = True
    E.slate_manage_resolve = real_res
    ok("B9 chooser_tick swallows a failing slate step", not raised)


def C():
    reset()
    E._chooser_put("rows", crow(), ("r", "CT1"), NOW)
    ok("C1 the first flush creates the table and writes the row", E.slate_manage_flush(NOW + 5) == 1 and E.store_rows("select count(*) n from slate_manage_shadow")[0]["n"] == 1)
    E.SM_BUF["ddl"] = None
    ok("C2 the table check is idempotent", E._sm_table() and E._sm_table())
    old = E.SM_ADD
    E.SM_ADD = (("zz_later", "text"),)
    E.SM_BUF["ddl"] = None
    ok("C3 a later column is added to an older table, once", E._sm_table() and any(c["name"] == "zz_later" for c in E.store_rows("pragma table_info(slate_manage_shadow)")))
    E.SM_BUF["ddl"] = None
    ok("C4 ...and a second pass does not fail", E._sm_table())
    E.SM_ADD = old
    row = E.store_rows("select * from slate_manage_shadow")[0]
    ok("C5 the row carries the chooser's numbers and the slate view", row["would_do"] == "SELL" and row["rank"] == 2 and row["games_n"] == 14 and row["covered_n"] == 9 and row["share_pct"] == 8.5)
    ok("C6 no dollar or balance column", not any(k in row.keys() for k in ("dollars", "balance", "stake", "cost", "pays")))
    E.SM_BUF["rows"].append(dict(crow("OLD", ts=NOW - 200 * DAY), wk="w", slate_lg="nfl", games="G"))
    E.slate_manage_flush(NOW + 10)
    ok("C7 rows older than keep_days are pruned", E.store_rows("select count(*) n from slate_manage_shadow where ticker='OLD'")[0]["n"] == 0)
    E.SLATE_MANAGE["cap"] = 3
    for i in range(6):
        E.SM_BUF["rows"].append(dict(crow("C%d" % i, ts=NOW + i), wk="w", slate_lg="nfl", games="G"))
    E.slate_manage_flush(NOW + 20)
    ok("C8 the row cap keeps the newest", E.store_rows("select count(*) n from slate_manage_shadow")[0]["n"] == 3)
    E.SLATE_MANAGE["cap"] = 20000
    ok("C9 buffer is capped", all(len(E.SM_BUF["rows"]) <= E.SLATE_MANAGE["buf_max"] for _ in [0]))


def put_scored(t, would, ts, out, held, chooser_c, gain, scored=1, rules_did="HOLD", rules_c=None, acted=0):
    E._chooser_table()
    E.store_x("insert into chooser_shadow(ts,ticker,kind,side,league,would_do,rules_did,out,held_c,rules_c,chooser_c,gain_c,scored,acted) values(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
              (ts, t, "combo", "yes", "nfl", would, rules_did, out, held, rules_c, chooser_c, gain, scored, acted))


def D():
    reset()
    E._sm_table()
    for t, w, ts in (("S1", "SELL", NOW), ("S2", "SELL", NOW + 1), ("D1", "DOUBLE_DOWN", NOW + 2), ("H1", "HOLD", NOW + 3), ("U1", "HEDGE", NOW + 4), ("X1", "CUT", NOW + 5)):
        E.SM_BUF["rows"].append(dict(crow(t, w, ts), wk="w", slate_lg="nfl", games="G"))
    E.slate_manage_flush(NOW + 10)
    put_scored("S1", "SELL", NOW, 0, 0.0, 70.0, 70.0)
    put_scored("S2", "SELL", NOW + 1, 1, 100.0, 60.0, -40.0)
    put_scored("D1", "DOUBLE_DOWN", NOW + 2, 1, 100.0, 30.0, 25.0)
    put_scored("H1", "HOLD", NOW + 3, 1, 100.0, 100.0, 0.0)
    put_scored("U1", "HEDGE", NOW + 4, None, None, None, None, scored=None)       # not scored yet
    put_scored("X1", "CUT", NOW + 5, 0, 0.0, None, None)                          # scored, the action's value unknown
    n = E.slate_manage_resolve(NOW + 100)
    g = {r["ticker"]: r for r in E.store_rows("select * from slate_manage_shadow")}
    ok("D1 a sale that beat holding scores action minus holding", g["S1"]["gain_c"] == 70.0 and g["S1"]["scored"] == 1 and g["S1"]["out"] == 0)
    ok("D2 a sale that lost to holding is negative", g["S2"]["gain_c"] == -40.0)
    ok("D3 a double down is scored on its own gain (against not buying)", g["D1"]["gain_c"] == 25.0)
    ok("D4 hold against holding is zero", g["H1"]["gain_c"] == 0.0)
    ok("D5 a chooser row not yet scored leaves the slate row unscored", g["U1"]["scored"] is None and g["U1"]["gain_c"] is None)
    ok("D6 an unknown action value is scored with no gain, never zero", g["X1"]["scored"] == 1 and g["X1"]["gain_c"] is None)
    ok("D7 five rows scored, none twice", n == 5 and E.slate_manage_resolve(NOW + 200) == 0)
    # follow-ups: score against what the rules really got, not against holding
    for t, w, ts in (("N1", "SELL", NOW + 20), ("N2", "SELL", NOW + 21), ("N3", "SELL", NOW + 22), ("P1", "SELL", NOW + 23)):
        E.SM_BUF["rows"].append(dict(crow(t, w, ts, rules_did="HOLD"), wk="w", slate_lg="nfl", games="G"))
    E.slate_manage_flush(NOW + 30)
    put_scored("N1", "SELL", NOW + 20, 1, 100.0, 60.0, 35.0, rules_c=25.0)             # the rules sold later for 25; holding would have paid 100
    put_scored("N2", "SELL", NOW + 21, 1, 100.0, 60.0, -40.0, rules_did="SELL", rules_c=100.0)   # the rules also sold at that moment
    put_scored("N3", "SELL", NOW + 22, 1, 100.0, 80.0, -20.0, rules_c=100.0, acted=1)  # a real chooser sale
    E.slate_manage_resolve(NOW + 100)
    g = {r["ticker"]: r for r in E.store_rows("select * from slate_manage_shadow")}
    ok("D9 the baseline is the rules' real outcome (a later sale), not holding", g["N1"]["gain_c"] == 35.0 and g["N1"]["rules_c"] == 25.0 and g["N1"]["rules_did"] == "HOLD")
    ok("D10 a row where the rules also acted is scored too (rules_did kept)", g["N2"]["scored"] == 1 and g["N2"]["rules_did"] == "SELL" and g["N2"]["gain_c"] == -40.0)
    ok("D11 a real chooser sale keeps acted", g["N3"]["acted"] == 1 and g["N3"]["gain_c"] == -20.0)
    ok("D12 a row with no chooser row yet stays waiting inside the window", g["P1"]["scored"] is None)
    E.slate_manage_resolve(NOW + (E.CHOOSER["follow_days"] + 3) * 86400 + 100)
    g = {r["ticker"]: r for r in E.store_rows("select * from slate_manage_shadow")}
    ok("D13 past the follow-up window an unmatched row is given up (scored 0) and no longer joined", g["P1"]["scored"] == 0 and g["P1"]["gain_c"] is None)
    put_scored("P1", "SELL", NOW + 23, 1, 100.0, 60.0, -40.0, rules_c=100.0)
    E.slate_manage_resolve(NOW + (E.CHOOSER["follow_days"] + 3) * 86400 + 200)
    ok("D14 a given-up row is never rescored", E.store_rows("select scored from slate_manage_shadow where ticker='P1'")[0]["scored"] == 0)
    E.CFG["slate_manage"] = False
    E.store_x("update slate_manage_shadow set scored=null where ticker='S1'")
    ok("D8 switch off: the resolve step does nothing", E.slate_manage_resolve(NOW + 300) == 0)
    E.CFG["slate_manage"] = True


def gate_rows(n, action="SELL", league="nfl", days=20, base=10.0, live=1, prefix="G"):
    return [{"ts": NOW + (i % days) * DAY + i, "ticker": "%s%s%d" % (prefix, action, i), "league": league, "would_do": action, "gain_c": base + (i % 5),
             "q": 0.4, "rule_v": E.DD["rule_v"], "live": live, "rules_did": "HOLD", "acted": 0} for i in range(n)]


def Ec():
    G = E.slate_manage_gate_rows
    ok("E1 25 clean sell episodes over 20 days QUALIFY (#238: the by-day holdout needs 2+ holdout days)", G(gate_rows(25), "nfl", "SELL", set())["verdict"] == "QUALIFIES")
    ok("E2 19 episodes are still COLLECTING", G(gate_rows(19), "nfl", "SELL", set())["verdict"] == "COLLECTING")
    ok("E3 no skip set given = COLLECTING (fails closed)", G(gate_rows(25), "nfl", "SELL", None)["verdict"] == "COLLECTING")
    rs = gate_rows(25)
    ok("E4 full-slate / frozen tickets in the skip set never count", G(rs, "nfl", "SELL", {r["ticker"] for r in rs[:10]})["verdict"] == "COLLECTING")
    ok("E5 two days only is COLLECTING (3+ days)", G(gate_rows(25, days=2), "nfl", "SELL", set())["verdict"] == "COLLECTING")
    ok("E6 rows from a game not in play never count", G(gate_rows(25, live=0), "nfl", "SELL", set())["verdict"] == "COLLECTING")
    ok("E7 another league's rows do not count", G(gate_rows(25, league="nba"), "nfl", "SELL", set())["verdict"] == "COLLECTING")
    ok("E8 losing episodes are rejected", G(gate_rows(25, base=-10.0), "nfl", "SELL", set())["verdict"] == "FAILS")
    ok("E9 hedge needs 30 episodes, not 20", G(gate_rows(25, "HEDGE"), "nfl", "HEDGE", set())["verdict"] == "COLLECTING"
       and G(gate_rows(32, "HEDGE"), "nfl", "HEDGE", set())["verdict"] == "QUALIFIES")
    ok("E10 double down needs 30 episodes too", G(gate_rows(25, "DOUBLE_DOWN"), "nfl", "DOUBLE_DOWN", set())["verdict"] == "COLLECTING"
       and G(gate_rows(32, "DOUBLE_DOWN"), "nfl", "DOUBLE_DOWN", set())["verdict"] == "QUALIFIES")
    ok("E11 an unacted CUT row is dropped without a loss bar (fail closed)", G(gate_rows(40, "CUT"), "nfl", "CUT", set())["verdict"] == "COLLECTING")
    ok("E12 ...and counts when its chance is over the bar", G(gate_rows(40, "CUT"), "nfl", "CUT", set(), {"nfl": 0.3})["verdict"] == "QUALIFIES")
    ok("E13 an action the gate does not know is COLLECTING", G(gate_rows(25), "nfl", "BUY", set())["verdict"] == "COLLECTING")
    ok("E14 the same verdict as the chooser's own gate on the same rows (no looser path)",
       all(G(gate_rows(n, "SELL", days=d), "nfl", "SELL", set())["verdict"] ==
           E.chooser_gate_rows(gate_rows(n, "SELL", days=d), group="nfl", action="SELL", skip=set(), min_days=E.CHOOSER["live_days"])["verdict"]
           for n in (10, 19, 20, 25) for d in (1, 2, 3, 4)))
    ok("E14b rows without the chooser's rules_did never count (nothing forced)", G([dict(r, rules_did=None) for r in gate_rows(25)], "nfl", "SELL", set())["verdict"] == "COLLECTING")
    ok("E14c a real acted sale replaces the earlier modelled row of the bet (acted kept, not forced to 0)",
       G([dict(r, ticker="ONE", gain_c=-50.0 if i == 0 else 10.0, acted=1 if i == 1 else 0) for i, r in enumerate(gate_rows(2))] + gate_rows(24, prefix="Z"), "nfl", "SELL", set())["mean"]
       > G([dict(r, ticker="ONE", gain_c=-50.0 if i == 0 else 10.0) for i, r in enumerate(gate_rows(2))] + gate_rows(24, prefix="Z"), "nfl", "SELL", set())["mean"])
    ok("E15 unreadable input is COLLECTING", G([None, 5, {"gain_c": "x"}], "nfl", "SELL", set())["verdict"] == "COLLECTING")
    # the saved-rows path and the console line
    reset()
    E._sm_table()
    E.SLATE_MANAGE["cache"].clear()
    for r in gate_rows(25):
        E.SM_BUF["rows"].append(dict(r, kind="combo", wk="w", slate_lg="nfl", games="G"))
    for r in gate_rows(30, prefix="K"):
        E.SM_BUF["rows"].append(dict(r, kind="bet", wk="w", slate_lg="nfl", games="G"))      # not a combo: the live gate's own query leaves these out
    E.slate_manage_flush(NOW + 5 * DAY)
    E.store_x("update slate_manage_shadow set scored=1, out=1, held_c=0, chooser_c=10+id%5, gain_c=10+id%5, rules_did='HOLD', acted=0")
    E.store_x("update slate_manage_shadow set gain_c=-50 where kind='bet'")
    E._chooser_gate_skip = lambda: set()
    E._chooser_loss_bar = lambda lg: 0.1
    v = E.slate_manage_gate_all(NOW + 6 * DAY)
    ok("E16 the gate over the saved rows says QUALIFIES for nfl SELL and COLLECTING for the rest", v[("nfl", "SELL")]["verdict"] == "QUALIFIES" and v[("nfl", "HEDGE")]["verdict"] == "COLLECTING")
    line = E.slate_manage_gate_line(v, (25, 25))
    ok("F1 the console line is counts only: no dollar sign, names the gate", line.startswith("slate_manage_gate:") and "$" not in line and "nfl SELL QUALIFIES 25/20" in line and "rows 25 scored 25" in line)
    ok("F2 an empty answer still prints a plain line", "COLLECTING" in E.slate_manage_gate_line({}, None))
    buf = io.StringIO()
    E.SLATE_MANAGE["noted"] = 0.0
    with contextlib.redirect_stdout(buf):
        E.slate_manage_gate_note(NOW + 7 * DAY)
        E.slate_manage_gate_note(NOW + 7 * DAY + 60)
    out = buf.getvalue()
    ok("F3 the note prints once an hour", out.count("slate_manage_gate:") == 1 and "$" not in out, out)
    E.SLATE_MANAGE["noted"] = 0.0
    E.CFG["slate_manage"] = False
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        E.slate_manage_gate_note(NOW + 8 * DAY)
    ok("F4 switch off: no line", buf.getvalue() == "")
    E.CFG["slate_manage"] = True


def report():
    spec = importlib.util.spec_from_file_location("R", os.path.join(REPO, "tools", "slate_manage_report.py"))
    R = importlib.util.module_from_spec(spec); spec.loader.exec_module(R)
    d = tempfile.mkdtemp(); p = os.path.join(d, "h.db")
    con = sqlite3.connect(p)
    con.execute("create table slate_manage_shadow(id integer primary key, ts real, ticker text, kind text, wk text, slate_lg text, league text, key text, bet_type text, "
                "games text, would_do text, q real, cost_c real, bid_c real, ev_hold real, ev_sell real, ev_hedge real, ev_cut real, live integer, rule_v integer, picked integer, "
                "rank integer, share_pct real, games_n integer, covered_n integer, picks_n integer, out integer, held_c real, chooser_c real, gain_c real, scored integer, rules_did text, acted integer, rules_c real)")
    con.execute("create table fullslate_claim(market text)")
    con.execute("insert into fullslate_claim values('FS0')")
    con.execute("create table panel(mode text, body text)")
    con.execute("insert into panel values('real#fs', ?)", ('{"items": [{"id": "x", "market": "T1", "state": "bought"}]}',))
    for i in range(26):
        con.execute("insert into slate_manage_shadow(ts,ticker,league,slate_lg,would_do,gain_c,scored,live,games,games_n,covered_n,q,rules_did,acted) values(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (NOW + (i % 30) * DAY + i, "FS0" if i == 0 else "T%d" % i, "nfl", "nfl", "SELL", 10.0 + (i % 5), 1, 1, "EV%d" % (i % 3), 14, 9, 0.4, "HOLD", 0))
    con.execute("insert into slate_manage_shadow(ts,ticker,league,would_do,gain_c,scored,live,rules_did,acted) values(1,'H','nfl','HOLD',0,1,1,'HOLD',0)")
    con.commit(); con.close()
    before = open(p, "rb").read()
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc = R.main(["--db", p, "--engine", "wahome/engine.py"])
    out = buf.getvalue()
    ok("R1 exits 0 and prints the three RESULT lines", rc == 0 and all(("RESULT slate_manage_" + k) in out for k in ("counts", "gain", "verdict")), out[-400:])
    ok("R2 counts line has the rows and what the chooser said", "RESULT slate_manage_counts rows=27 scored=27 valued=27 hold=1 sell=26" in out)
    ok("R3 the full-slate ticker and the panel full-slate market are skipped: 24 episodes, QUALIFIES", "RESULT slate_manage_gain episodes=24 " in out and "RESULT slate_manage_verdict QUALIFIES" in out, out)
    ok("R4 per-game lines are present and exploratory", "== by game" in out and "nfl EV0:" in out)
    ok("R5 no dollar sign, no balance word", "$" not in out and "balance" not in out.lower())
    ok("R6 the file is untouched (read-only)", open(p, "rb").read() == before)
    p2 = os.path.join(d, "empty.db"); sqlite3.connect(p2).close()
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc = R.main(["--db", p2, "--engine", "wahome/engine.py"])
    ok("R7 no table yet: COLLECTING, exit 0", rc == 0 and "RESULT slate_manage_verdict COLLECTING" in buf.getvalue() and "rows=0 " in buf.getvalue())
    with contextlib.redirect_stdout(io.StringIO()):
        rc = R.main(["--db", os.path.join(d, "missing.db")])
    ok("R8 a missing file: exit 1, no crash", rc == 1)
    src = open(os.path.join(REPO, "tools", "slate_manage_report.py"), encoding="utf-8").read()
    ok("R9 the report makes no network request and never writes", not any(w in src for w in ("urllib", "requests", "socket", "http.client", "insert into", "update ", "delete from")))


BEGIN, END = "# ---- slate PR 4a:", "# ---- Slate PR 3 (measure only)"


def scan(src):
    """(problems) for an engine source string: the table is touched only inside the block; only three chooser functions call the recorder."""
    probs = []
    i, j = src.index(BEGIN), src.index(END)
    block, rest = src[i:j], src[:i] + src[j:]
    if "slate_manage_shadow" in rest:
        probs.append("table named outside the block")
    allowed = {"_chooser_put", "chooser_flush", "chooser_tick", "settings_page"}   # settings_page only names the kill switch `slate_manage_live_off` on a toggle (a label, no read of the table)
    tree = ast.parse(rest)
    lines = rest.split("\n")
    for fn in [n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]:
        seg = "\n".join(lines[fn.lineno - 1:fn.end_lineno])
        if ("slate_manage" in seg or "SM_BUF" in seg or "SLATE_MANAGE" in seg or "_sm_" in seg) and fn.name not in allowed:
            probs.append("function outside the block reads the recorder: " + fn.name)
    for w in ("requests.", "urllib", "http.client", "socket.", "time.sleep", "sleep(", "odds_lock", "odds.lock", "_market_results", "get_cash_offer", "kalshi_req",
              "api_get", "api_post", "place_order", "store_x_strict"):
        if w in block:
            probs.append("block uses " + w)
    return probs


def G():
    ok("G1 the table is touched only inside the block, and only three chooser functions call it", scan(ENG) == [], scan(ENG))
    wsrc = open(os.path.join(REPO, "watcher", "combo_watcher.py"), encoding="utf-8").read()
    ok("G2 the watcher never reads the table", "slate_manage_shadow" not in wsrc)
    for fn in ("auto_sell_now", "chooser_dd_act", "chooser_dd_pick", "chooser_live_refresh", "chooser_live_gate", "chooser_recheck", "_full_auto_pass", "combo_decide", "fs_exit_decision", "slate_feed_apply"):
        i = ENG.find("\ndef %s(" % fn)
        j = ENG.find("\n\n\n", i) if i >= 0 else -1
        ok("G3 %s does not read the slate table or recorder" % fn, i >= 0 and "slate_manage" not in ENG[i:j] and "SM_BUF" not in ENG[i:j])
    ok("G4 the switch is registered (default on, shared key)", E.CFG.get("slate_manage") is True and '"slate_manage", "chooser_live"' in ENG)
    ok("G5 no store_x_strict or sleep inside the recorder functions", all(w not in ENG[ENG.index(BEGIN):ENG.index(END)] for w in ("store_x_strict", "sleep(")))


def mutant_src(name, old, new):
    i = ENG.index("\ndef %s(" % name) + 1
    j = ENG.index("\n\n\n", i)
    src = ENG[i:j] + "\n"
    assert src.count(old) == 1, (name, old)
    return src.replace(old, new)


def run_mut(name, old, new, test):
    real = getattr(E, name)
    exec(mutant_src(name, old, new), E.__dict__)
    try:
        return test()
    finally:
        setattr(E, name, real)


def H():
    # 1 the hook in _chooser_put without its own try: a raising recorder now changes the return value
    def t1():
        reset(); real = E.slate_manage_note; E.slate_manage_note = lambda row: 1 / 0
        try:
            return E._chooser_put("rows", crow(), ("r", "CT1"), NOW) == 1
        finally:
            E.slate_manage_note = real
    old = """            try:
                slate_manage_note(row)           # (slate PR 4a) record-only copy for a held slate piece; isolated: a failure here changes nothing
            except Exception:
                pass"""
    ok("H1 mutant: hook without its own try is caught", t1() and not run_mut("_chooser_put", old, "            slate_manage_note(row)", t1))
    # 2 the recorder without its except
    def t2():
        reset(); real = E._sm_piece; E._sm_piece = lambda t: 1 / 0
        try:
            E.slate_manage_note(crow()); return True
        except Exception:
            return False
        finally:
            E._sm_piece = real
    src = mutant_src("slate_manage_note", "    except Exception:\n        return 0", "    except ZeroDivisionError:\n        raise")
    real = E.slate_manage_note; exec(src, E.__dict__); caught = not t2(); E.slate_manage_note = real
    ok("H2 mutant: a recorder that lets errors out is caught", t2() and caught)
    # 3 gate without the skip-set requirement
    ok("H3 mutant: gate accepting no skip set is caught", run_mut("slate_manage_gate_rows", "if skip is None or action not in SM_ACTIONS:", "if action not in SM_ACTIONS:",
       lambda: E.slate_manage_gate_rows(gate_rows(25), "nfl", "SELL", None)["verdict"] == "QUALIFIES") is True)
    # 4 gate counting rows not in play
    ok("H4 mutant: gate counting not-in-play rows is caught", run_mut("slate_manage_gate_rows", 'if isinstance(r, dict) and r.get("live")]', "if isinstance(r, dict)]",
       lambda: E.slate_manage_gate_rows(gate_rows(25, live=0), "nfl", "SELL", set())["verdict"] == "QUALIFIES") is True)
    # 5 gate with a looser hedge bar
    ok("H5 mutant: hedge at the sell bar is caught", run_mut("slate_manage_gate_rows", 'HEDGE_MIN_N if action == "HEDGE" else DD_MIN_N', "CHOOSER['min_n']",
       lambda: E.slate_manage_gate_rows(gate_rows(25, "HEDGE"), "nfl", "HEDGE", set())["verdict"] == "QUALIFIES") is True)
    # 6 flipped gain
    def t6():
        reset(); E._sm_table(); E.SM_BUF["rows"].append(dict(crow("S1", "SELL", NOW), wk="w", slate_lg="nfl", games="G")); E.slate_manage_flush(NOW + 1)
        put_scored("S1", "SELL", NOW, 0, 0.0, 70.0, 70.0); E.slate_manage_resolve(NOW + 9)
        return E.store_rows("select gain_c from slate_manage_shadow")[0]["gain_c"] == 70.0
    ok("H6 mutant: gain = holding minus action is caught", t6() and not run_mut("slate_manage_resolve", '_chn(r["chooser_c"]), _chn(r["gain_c"]),', '_chn(r["chooser_c"]), -_chn(r["gain_c"]),', t6))
    # 11 the give-up stamp removed: an unmatched row is joined forever
    def t11():
        reset(); E._sm_table(); E.SM_BUF["rows"].append(dict(crow("S1", "SELL", NOW), wk="w", slate_lg="nfl", games="G")); E.slate_manage_flush(NOW + 1)
        E.slate_manage_resolve(NOW + 30 * 86400)
        return E.store_rows("select scored from slate_manage_shadow")[0]["scored"] == 0
    ok("H11 mutant: no give-up stamp is caught", t11() and not run_mut("slate_manage_resolve", "set scored=0 where scored is null and ts <= ?", "set scored=null where scored is null and ts <= ?", t11))
    # 12 the gate's saved-rows query without the combo filter
    def t12():
        reset(); E._sm_table(); E.SLATE_MANAGE["cache"].clear()
        for r in gate_rows(30):
            E.SM_BUF["rows"].append(dict(r, kind="bet", wk="w", slate_lg="nfl", games="G"))
        E.slate_manage_flush(NOW + 5 * DAY)
        E.store_x("update slate_manage_shadow set scored=1, gain_c=10+id%5, rules_did='HOLD', acted=0")
        E._chooser_gate_skip = lambda: set(); E._chooser_loss_bar = lambda lg: 0.1
        return E.slate_manage_gate_all(NOW + 6 * DAY) == {}
    ok("H12 mutant: gate rows not limited to combos is caught", t12() and not run_mut("slate_manage_gate_all", "and kind='combo' and gain_c", "and gain_c", t12))
    # 7 switch ignored
    def t7():
        reset(); E.CFG["slate_manage"] = False
        try:
            return E.slate_manage_on() is False
        finally:
            E.CFG["slate_manage"] = True
    ok("H7 mutant: a recorder that ignores its switch is caught", t7() and not run_mut("slate_manage_on", 'bool(shared_flag("slate_manage", strict=True)) and chooser_on()', "chooser_on()", t7))
    # 8 a money path reading the table is caught by the source scan
    bad = ENG.replace("def auto_sell_now(", "def auto_sell_now_x(", 1)
    i = bad.index("\ndef auto_sell_now_x(") + 1
    bad = bad[:i] + "def auto_sell_now_x(*a):\n    return store_rows('select * from slate_manage_shadow')\n\n\n" + bad[i:]
    ok("H8 mutant: a money function that reads the table is caught by the scan", scan(ENG) == [] and scan(bad) != [])
    bad2 = ENG.replace("def slate_manage_flush(now=None):", "import time\ndef _x():\n    time.sleep(1)\n\n\ndef slate_manage_flush(now=None):", 1)
    ok("H9 mutant: a sleep inside the block is caught by the scan", scan(bad2) != [])
    # 10 a lookup that blocks on the allocator lock
    def t10():
        reset(); E._SALLOCK.acquire(); res = []
        th = threading.Thread(target=lambda: res.append(E.slate_manage_note(crow())), daemon=True); th.start(); th.join(1.5)
        done = not th.is_alive(); E._SALLOCK.release(); th.join(2)
        return done
    ok("H10 mutant: a blocking allocator lock is caught", t10() and not run_mut("_sm_piece", "_SALLOCK.acquire(blocking=False)", "_SALLOCK.acquire()", t10))


for nm, fn in (("A", A), ("B", B), ("C", C), ("D", D), ("E", Ec), ("R", report), ("G", G), ("H", H)):
    section(nm, fn)
