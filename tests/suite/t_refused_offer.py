# CHECK: group=engine
# (#172) Refused-offer measurement: an auto cash-out round that stops with "offer too low" leaves ONE compact row in `refused_offer`
# (ratios only, no dollars), a follow-up pass fills what the offer did next (5/15/30 minutes) and how the combo ended, and
# tools/refused_offer_report.py (read-only) prints it with the shared evidence gate. MEASURE ONLY: the round's result is identical with
# the recorder on, off or broken. Fake data; every trading call is faked.
import os, time, tempfile, importlib.util, sqlite3, io, contextlib
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
ok = lambda n, c: print(("PASS " if c else "FAIL ") + n)
spec = importlib.util.spec_from_file_location("R", os.path.join(os.environ["REPO"], "tools", "refused_offer_report.py"))
R = importlib.util.module_from_spec(spec); spec.loader.exec_module(R)
spec = importlib.util.spec_from_file_location("E", "wahome/engine.py"); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
dbp = os.path.join(tempfile.mkdtemp(), "h.db")
E.store_open(dbp); E.HERE = tempfile.mkdtemp()
now = time.time()
T = "KXMVECROSS-26NOV19AAA"


def fresh():
    E.RFO_BUF["rows"].clear(); E.RFO_BUF["seen"].clear(); E.RFO_BUF["ddl"] = None
    E._rfo_table(); E._ledger_table()
    E.store_x("delete from refused_offer"); E.store_x("delete from offers"); E.store_x("delete from sell_log")


ok("the table is created", E._rfo_table() and bool(E.store_rows("select 1 from sqlite_master where name='refused_offer'")))
cols = {r["name"] for r in E.store_rows("pragma table_info(refused_offer)")}
ok("no column can hold dollars (no offer/cost/pays/balance columns)", not ({"offer", "cost", "pays", "balance", "amount", "dollars"} & cols))

# ---- a real round through _accept_with_retries: first accept backed out, the fresh offer is under the bar
fresh()
state = {"asks": 0, "accepts": 0}
def fake_offer(t, frac=1.0):
    state["asks"] += 1
    return {"offer": 8.0, "contracts": 10, "frac": 1.0, "rfq": "r2", "quote": "q2", "ticker": t}
def fake_accept(o, ticker=None):
    state["accepts"] += 1
    E.ACCEPT_ERR[ticker or ""] = "quote 12.50 expired"
    return "cancelled"
E.get_cash_offer = fake_offer; E.accept_once = fake_accept
E.flex_on = lambda: False
E._cash_pause = lambda *a, **k: None
E.cash_gap = lambda: 0
E.trading_paused = lambda: False
E.can_trade = lambda: True
E.resting_sells = lambda: {}
E.CFG["auto_sell"] = True
first = {"offer": 9.5, "contracts": 10, "frac": 1.0, "rfq": "r1", "quote": "q1", "ticker": T}
h = {"cost": 6.0, "pays": 10, "p": 0.80, "label": "test combo"}
def run(auto=True, cutting=False):
    state.update(asks=0, accepts=0)
    E._CASH_CTX.auto, E._CASH_CTX.line, E._CASH_CTX.cost_floor, E._CASH_CTX.cutting = auto, 9.0, 6.0, cutting
    E._CASH_CTX.first_offer = None
    E.MINE["cash"][T] = first
    try:
        return E._accept_with_retries(T, first, h, "lbl", 1.0, 9.5)
    finally:
        E._CASH_CTX.auto, E._CASH_CTX.line, E._CASH_CTX.cost_floor, E._CASH_CTX.cutting = False, None, None, False
msg_on = run()
info = dict(E.CASH_LAST.get(T) or {})
ok("the round stops with offer too low", info.get("stop") == "offer too low")
ok("one row was queued, nothing written on the sell path", len(E.RFO_BUF["rows"]) == 1 and not E.store_rows("select 1 from refused_offer"))
q = E.RFO_BUF["rows"][0]
ok("ratio to the bar (8 / 9)", abs(q["ratio_bar"] - 0.8889) < 1e-3)
ok("ratio to the cost floor is a ratio", q["ratio_floor"] is not None and 1.2 < q["ratio_floor"] < 1.5)
ok("offer share of payout, purpose, round, why the first accept failed",
   abs(q["offer_share"] - 0.8) < 1e-9 and q["purpose"] == "take a profit" and q["rnd"] == 1 and q["first_fail"] == "cancelled")
ok("Kalshi's words are kept with every number scrubbed", "12" not in q["fail_note"] and "expired" in q["fail_note"])
ok("no dollar sign or amount in the row", "$" not in repr(q) and not any(k in q for k in ("offer", "cost", "pays")))
ok("the win-chance start is recorded (flex off: no 'now', no trend)", q["p_start"] == 0.8 and q["p_now"] is None and q["p_trend"] is None)
n = E.rfo_flush(now)
rows = E.store_rows("select * from refused_offer")
ok("flush writes the row", n == 1 and len(rows) == 1 and rows[0]["ticker"] == T and rows[0]["b30"] is None)

# a cut-a-loss round, a tap, and the two-minute gap
msg_dup = run()
ok("a second refusal of the same combo inside the gap is not queued again", not E.RFO_BUF["rows"])
E.RFO_BUF["seen"].clear()
run(cutting=True)
ok("a loss cut is labelled so", E.RFO_BUF["rows"][-1]["purpose"] == "cut a loss")
E.RFO_BUF["seen"].clear()
run(auto=False)
ok("a tap is labelled so", E.RFO_BUF["rows"][-1]["purpose"] == "tap")

# ---- zero behaviour change: the same round with the recorder off or broken returns the same text and the same stop
E.RFO_BUF["rows"].clear(); E.RFO_BUF["seen"].clear()
E.RFO["on"] = False
msg_off = run(); info_off = dict(E.CASH_LAST.get(T) or {})
E.RFO["on"] = True
E.RFO_BUF["seen"].clear()
real_note = E.RFO_BUF["lock"]
class Boom:
    def __enter__(self): raise RuntimeError("boom")
    def __exit__(self, *a): return False
E.RFO_BUF["lock"] = Boom()
msg_boom = run(); info_boom = dict(E.CASH_LAST.get(T) or {})
E.RFO_BUF["lock"] = real_note
ok("recorder off or broken: same message, same stop, same asks and accepts",
   msg_on == msg_off == msg_boom and info_off.get("stop") == info_boom.get("stop") == "offer too low" and state["accepts"] == 1)
E.RFO_BUF["rows"].clear()
ok("rfo_note never raises on junk", E.rfo_note(None, None, None, None, None, None, None, 1, None, True) is None
   and E.rfo_note(T, {"offer": "x"}, 0, None, None, {"p_now": "bad"}, "notadict", 0, {"tries": [None]}, True) is None)
E.store_close() if hasattr(E, "store_close") else None

# ---- the filler
fresh()
t0 = now - 3 * 3600
def ins(ts, tk=T, share=0.80, lg="nba"):
    E.store_x("insert into refused_offer(ts, ticker, league, purpose, auto, rnd, ratio_bar, ratio_floor, offer_share, p_start, p_now, p_trend, "
              "first_fail, fail_note) values(?,?,?,?,?,?,?,?,?,?,?,?,?,?)", (ts, tk, lg, "take a profit", 1, 1, 0.9, 1.3, share, 0.8, None, None, "cancelled", ""))
ins(t0)
ins(now - 120, tk="KXMVECROSS-26NOV19BBB")              # too fresh: nothing to fill yet
def off(ts, offer, pays=10, tk=T, real=1):
    E.store_x("insert into offers values(?,?,?,?,?,?,?,?)", (ts, tk, 0.8, pays, 7.0, offer, real, "x"))
off(t0 + 60, 7.6); off(t0 + 400, 8.4); off(t0 + 1000, 6.4); off(t0 + 1700, 7.2); off(t0 + 1790, 9.9, real=0); off(t0 + 4000, 9.9)
E.store_x("insert into sell_log(ts, ticker, result, why) values(?,?,?,?)", (t0 + 5000, T, "sold", "plan"))
res = {T: "yes"}
E._market_results = lambda tks, failed=None: {k: v for k, v in res.items() if k in tks}
E.rfo_tick(now)
r = E.store_rows("select * from refused_offer order by ts")
a, b = r[0], r[1]
ok("best later offer within 5 / 15 / 30 minutes over the refused one", abs(a["b5"] - 0.95) < 1e-3 and abs(a["b15"] - 1.05) < 1e-3 and abs(a["b30"] - 1.05) < 1e-3)
ok("the last real offer in 30 minutes (a not-real one and a later one ignored)", abs(a["l30"] - 0.9) < 1e-3)
ok("sold later by another path and the settled result", a["sold_later"] == 1 and a["outcome"] == "won")
ok("a fresh row waits (no windows, no outcome)", b["b5"] is None and b["outcome"] is None)
E.store_x("delete from refused_offer"); ins(t0, tk="KXMVECROSS-26NOV19CCC"); res.clear()
E.rfo_tick(now)
c = E.store_rows("select * from refused_offer")[0]
ok("a window with no real offer is marked -1, no result yet = still open, not sold", c["b30"] == -1.0 and c["l30"] == -1.0 and c["outcome"] is None and not c["sold_later"])
E.rfo_tick(now + 6 * 86400)
c = E.store_rows("select * from refused_offer")[0]
ok("after follow_days with no result: unknown, sold_later settled to 0", c["outcome"] == "unknown" and c["sold_later"] == 0)
res["KXMVECROSS-26NOV19CCC"] = "no"
E.store_x("update refused_offer set outcome=null"); E.rfo_tick(now); ok("a no result is lost", E.store_rows("select outcome from refused_offer")[0]["outcome"] == "lost")
E.store_x("delete from refused_offer")
ok("the filler never raises with the file closed or the network down", (setattr(E, "_market_results", lambda *a, **k: 1 / 0), E.rfo_tick(now))[1] is not None)

# ---- the gate: engine and report agree
def grow(i, l30, lg="nba"):
    return {"ts": 1000.0 + i, "league": lg, "l30": l30}
worse = [grow(i, 0.85 + (0.01 if i % 2 else -0.01)) for i in range(30)]
g = E.refused_offer_gate_rows(worse)
ok("the offers got worse by about 15%: QUALIFIES (taking the refused offer beat waiting)", g[0]["group"] == "all" and g[0]["verdict"] == "QUALIFIES")
better = [grow(i, 1.15 + (0.01 if i % 2 else -0.01)) for i in range(30)]
ok("the offers got better: the gate does not qualify", E.refused_offer_gate_rows(better)[0]["verdict"] == "FAILS")
ok("thin data and rows with no later offer: COLLECTING", E.refused_offer_gate_rows(worse[:8])[0]["verdict"] == "COLLECTING"
   and E.refused_offer_gate_rows([grow(i, -1.0) for i in range(30)])[0]["verdict"] == "COLLECTING" and E.refused_offer_gate_rows([])[0]["verdict"] == "COLLECTING")
mixed = worse + [grow(100 + i, 1.2, "nfl") for i in range(5)]
gm = E.refused_offer_gate_rows(mixed)
ok("one gate row for all plus one per league", [x["group"] for x in gm] == ["all", "nba", "nfl"] and gm[2]["verdict"] == "COLLECTING")
strip = lambda rows: [{k: v for k, v in x.items()} for x in rows]
ok("the report's gate equals the engine's on the same rows", strip(R.gate_rows(mixed)) == strip(gm) and strip(R.gate_rows(better)) == strip(E.refused_offer_gate_rows(better)))
ok("the report's bar is the engine's shared bar", R.KNOB_EVIDENCE == E.KNOB_EVIDENCE and R.KNOB_HOLD_MIN == E.KNOB_HOLD_MIN and R.KNOB_EPS == E.KNOB_EPS)

# ---- the report on a file
d = tempfile.mkdtemp(); p = os.path.join(d, "h.db")
con = sqlite3.connect(p)
con.execute("create table refused_offer(id integer primary key, ts real, ticker text, league text, purpose text, auto integer, rnd integer, ratio_bar real, "
            "ratio_floor real, offer_share real, p_start real, p_now real, p_trend real, first_fail text, fail_note text, b5 real, b15 real, b30 real, "
            "l30 real, sold_later integer, outcome text, done real)")
for i in range(30):
    con.execute("insert into refused_offer(ts,ticker,league,purpose,auto,rnd,ratio_bar,ratio_floor,offer_share,p_trend,b5,b15,b30,l30,sold_later,outcome) values(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (1000 + i, "T%d" % i, "nba", "take a profit", 1, 1, 0.92, 1.2, 0.8, -0.02, 0.95, 0.9, 0.95, 0.85 + (0.01 if i % 2 else -0.01), i % 3 == 0, "won" if i % 4 else "lost"))
con.commit(); con.close()
before = open(p, "rb").read()
buf = io.StringIO()
with contextlib.redirect_stdout(buf):
    rc = R.main(["--db", p])
out = buf.getvalue()
ok("main exits 0 and prints the RESULT lines", rc == 0 and all(("RESULT " + k) in out for k in ("refused_offer_counts", "refused_offer_gate_rows", "refused_offer_verdict")))
ok("counts: rows, median ratio to the bar, worsened share, sold later share", "rows=30 " in out and "median_ratio_bar=0.92" in out and "worsened=1.0" in out and "sold_later=0.333" in out)
ok("verdict QUALIFIES on 30 clean worse-later rows", "RESULT refused_offer_verdict QUALIFIES" in out)
ok("no dollar sign anywhere", "$" not in out)
ok("the file is untouched (read-only)", open(p, "rb").read() == before)
p2 = os.path.join(d, "empty.db"); sqlite3.connect(p2).close()
buf = io.StringIO()
with contextlib.redirect_stdout(buf):
    rc = R.main(["--db", p2])
ok("an empty db (no table): COLLECTING, exit 0", rc == 0 and "RESULT refused_offer_verdict COLLECTING" in buf.getvalue() and "rows=0 " in buf.getvalue())
p3 = os.path.join(d, "emptytable.db"); c3 = sqlite3.connect(p3); c3.execute("create table refused_offer(id integer primary key, ts real, ticker text, league text, l30 real)"); c3.commit(); c3.close()
buf = io.StringIO()
with contextlib.redirect_stdout(buf):
    rc = R.main(["--db", p3])
ok("an empty table: COLLECTING, exit 0", rc == 0 and "RESULT refused_offer_verdict COLLECTING" in buf.getvalue())
buf = io.StringIO()
with contextlib.redirect_stdout(buf):
    rc = R.main(["--db", os.path.join(d, "missing.db")])
ok("a missing file: exit 1, no crash", rc == 1)
# tolerated sales (tolerated = 1) are sales the live tolerance took: out of every count and verdict, reported on their own line
p4 = os.path.join(d, "tol.db"); c4 = sqlite3.connect(p4)
c4.execute("create table refused_offer(id integer primary key, ts real, ticker text, league text, l30 real, tolerated integer)")
for i in range(30):
    c4.execute("insert into refused_offer(ts, ticker, league, l30, tolerated) values(?,?,?,?,?)", (1000.0 + i, "a%d" % i, "nfl", 0.8, 1 if i < 25 else 0))
c4.commit(); c4.close()
buf = io.StringIO()
with contextlib.redirect_stdout(buf):
    rc = R.main(["--db", p4])
out4 = buf.getvalue()
ok("tolerated rows are left out of the counts (5 refusals, not 30)", rc == 0 and "RESULT refused_offer_counts rows=5 " in out4)
ok("tolerated rows never feed the verdict (25 would-be QUALIFIES rows left out: COLLECTING)", "RESULT refused_offer_verdict COLLECTING" in out4)
ok("tolerated rows are reported on their own line", "RESULT refused_offer_tolerated rows=25" in out4)
rs, ts_ = R.split_tolerated([{"tolerated": 1}, {"tolerated": 0}, {"tolerated": None}, {}])
ok("split_tolerated: only tolerated = 1 is set aside (null / missing / 0 stay refusals)", len(rs) == 3 and len(ts_) == 1)
