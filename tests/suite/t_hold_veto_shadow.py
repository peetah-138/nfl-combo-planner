# CHECK: group=engine
# Hold-veto PR 1 (RECORD ONLY): `hold_veto_shadow`, where the old rules sold (smart sell / loss cut) but the chooser's EV says HOLD beats the sale by the margin.
#  A  the recorder: a rule sale with HOLD ahead by MORE than 5c gets a row (smart sell and loss cut); exactly 5c, a take-profit, a chooser's own sale,
#     a hedge, an unknown ev, the switch off and chooser_shadow off get none; the chooser's own row is never changed
#  B  isolation: a recorder / flush / table / resolve that raises never changes the chooser's rows, flush or tick; the recorder makes no database call
#  C  the table: created on demand, idempotent, an older table gets a later column, flush writes, prune by age and cap
#  D  scoring from the chooser_shadow row (no market request): gain = held - sold, unknown stays unscored, a row that never matches is given up
#  E  the gate: the chooser's `chooser_gate_rows` per league at the strict bar (30 episodes, t >= 3, 3+ days), skip set required, in play only
#  F  the console line and the report: counts and cents only, RESULT lines, read-only, missing table
#  G  source scans: no sell / cut / hedge / buy function reads the table or the recorder; the block has no network, sleep or lock of the sale path
#  H  mutants (margin >=, switch ignored, chooser sale recorded, flipped gain, unknown sold read as 0, no skip check, no live filter, loose bar,
#     recorder without except, a sell function reading the table) are caught
import os, ast, sqlite3, tempfile, importlib.util, io, contextlib, traceback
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
REAL_INPUTS = E._chooser_inputs
REAL_SINGLE = E._chooser_inputs_single


def section(name, fn):
    try:
        fn()
    except Exception:
        print("FAIL " + name + " raised: " + traceback.format_exc().strip().splitlines()[-1])


def reset():
    E.CFG.update(hold_veto=True, chooser_shadow=True)
    E.shared_flag = lambda key, default=True, strict=False: bool(E.CFG.get(key, default))
    E.ROLE_BACKUP = False
    E.HV_BUF["rows"].clear(); E.HV_BUF["ddl"] = None
    E.CH_BUF["rows"].clear(); E.CH_BUF["seen"].clear(); E.CH_BUF["ddl"] = None
    E.HOLD_VETO["cache"].clear(); E.HOLD_VETO["noted"] = 0.0
    E.MINE["hold"] = {"CT1": {"pays": 10.0, "need": []}}
    for tb in ("hold_veto_shadow", "chooser_shadow"):
        E.store_x("drop table if exists " + tb)


def inp(q=0.8, lam=0.5, cost=30.0, bid=40.0, kind="combo"):
    # HOLD = 100*(q - lam*sqrt(q(1-q))) - cost = 100*(0.8-0.2) - 30 = 30; SELL = bid - cost
    return {"kind": kind, "league": "nfl", "kinds": ["win"], "q": q, "lam": lam, "cost_c": cost, "bid_c": bid, "slip": 1.0, "hedge_c": None,
            "legs_left": 1, "live": True, "score": "fresh", "score_why": ""}


def sale(why="smart", purpose="take a profit", t="CT1", offer=4.0, **kw):
    return dict({"ticker": t, "result": "sold", "why": why, "purpose": purpose, "offer": offer, "kind": "combo"}, **kw)


def did(rec, i=None):
    E._chooser_inputs = lambda t, h, now=None, probe_ok=False: i or inp()
    E._chooser_inputs_single = lambda x, now=None, *a, **k: i or inp(kind="single")
    try:
        E.chooser_did_note(rec)
    finally:
        E._chooser_inputs = REAL_INPUTS
        E._chooser_inputs_single = REAL_SINGLE
    return list(E.HV_BUF["rows"])


def A():
    reset()
    rows = did(sale())
    r = rows[0] if rows else {}
    ok("A1 a smart sell where HOLD beats the sale by more than 5c records one row", len(rows) == 1 and r.get("rule") == "smart sell" and r.get("would_veto") == 1
       and r.get("league") == "nfl" and r.get("rules_did") == "SELL" and r.get("kind") == "combo", rows)
    ok("A2 the row carries the chooser's cents per action and the margin", r.get("ev_hold") == 30.0 and r.get("ev_sell") == 10.0 and r.get("margin_c") == 20.0 and r.get("ev_cut") is None)
    ok("A3 the chooser's own row is queued as before (rules_did SELL, not acted)", len(E.CH_BUF["rows"]) == 1 and E.CH_BUF["rows"][0]["rules_did"] == "SELL" and not E.CH_BUF["rows"][0]["acted"])
    reset()
    rows = did(sale(why="cut loss", purpose="cut a loss"), inp(bid=20.0))
    ok("A4 a loss cut (bid under cost) uses the cut ev and says loss cut", len(rows) == 1 and rows[0]["rule"] == "loss cut" and rows[0]["rules_did"] == "CUT" and rows[0]["ev_cut"] == -10.0 and rows[0]["margin_c"] == 40.0, rows)
    reset()
    ok("A5 a checkpoint sale counts as a smart sell", did(sale(why="checkpoint"))[0]["rule"] == "smart sell")
    reset()
    ok("A6 HOLD ahead by exactly 5c records nothing (a tie of the margin goes to the sale)", did(sale(), inp(bid=55.0)) == [])
    reset()
    ok("A6b HOLD ahead by 5.5c records", len(did(sale(), inp(bid=54.5))) == 1)
    reset()
    ok("A7 the sale better than holding records nothing", did(sale(), inp(bid=90.0)) == [])
    reset()
    ok("A8 a take profit sale is not a smart sell or a loss cut: nothing", did(sale(why="take profit")) == [])
    reset()
    ok("A9 lock in / plan / full slate sales: nothing", all(did(sale(why=w)) == [] for w in ("lock in", "plan", "full slate")))
    reset()
    ok("A10 the chooser's own sale or cut is never recorded", did(sale(why="chooser sell")) == [] and did(sale(why="chooser cut", purpose="chooser cut")) == [])
    reset()
    ok("A11 a hedge is not a sale: nothing", did({"ticker": "CT1", "result": "hedged", "why": "auto hedge", "locked": 5.0}) == [])
    reset()
    ok("A12 an unknown hold value (no chance) records nothing", did(sale(), inp(q=None)) == [])
    reset()
    ok("A13 no real bid (so no sale ev) records nothing", did(sale(), inp(bid=None)) == [])
    reset()
    E.CFG["hold_veto"] = False
    ok("A14 switch off: no row, the chooser row still queued", did(sale()) == [] and len(E.CH_BUF["rows"]) == 1)
    reset()
    E.CFG["chooser_shadow"] = False
    ok("A15 chooser_shadow off: the recorder is off too", E.hold_veto_note({}, sale()) == 0 and E.hold_veto_on() is False)
    reset()
    ok("A16 junk input records nothing and never raises", E.hold_veto_note(None, None) == 0 and E.hold_veto_note({}, {}) == 0 and E.hold_veto_row("x", 5) is None)
    reset()
    E.ROLE_BACKUP = True
    ok("A17 the Pi (backup role) records nothing", did(sale()) == [])
    reset()
    ok("A18 a single bet's rule sale is recorded with kind single", (lambda rs: len(rs) == 1 and rs[0]["kind"] == "single")(
        (E.SINGLES["items"].append({"t": "SG1", "side": "yes", "n": 10.0}), did(sale(t="SG1", kind="single"), inp(kind="single")))[1]))
    E.SINGLES["items"].clear()
    ok("A19 hold_veto_rule: pure mapping (only the rule's own why counts; purpose never relabels)", E.hold_veto_rule({"why": "smart"}) == "smart sell"
       and E.hold_veto_rule({"why": "cut loss"}) == "loss cut" and E.hold_veto_rule({"why": "x", "purpose": "cut a loss"}) is None
       and E.hold_veto_rule({"why": "smart", "purpose": "cut a loss"}) == "smart sell" and E.hold_veto_rule({"why": "checkpoint", "purpose": "cut a loss"}) == "smart sell"
       and E.hold_veto_rule({"why": "chooser cut", "purpose": "cut a loss"}) is None and E.hold_veto_rule(None) is None)
    reset()
    ok("A20 take profit / lock in / plan / full slate sales with purpose 'cut a loss' (a guarded stop-loss sale) record nothing",
       all(did(sale(why=w, purpose="cut a loss")) == [] for w in ("take profit", "lock in", "plan", "full slate")))
    reset()
    ok("A21 a smart sell with purpose 'cut a loss' is recorded as a smart sell (CUT), not a loss cut", (lambda r: len(r) == 1 and r[0]["rule"] == "smart sell" and r[0]["rules_did"] == "CUT")(
        did(sale(why="smart", purpose="cut a loss"), inp(bid=20.0))))


def B():
    reset()
    real_note = E.hold_veto_note
    E.hold_veto_note = lambda row, rec: 1 / 0
    rows = did(sale())
    E.hold_veto_note = real_note
    ok("B1 a recorder that raises changes nothing in chooser_did_note: the chooser's row is queued", rows == [] and len(E.CH_BUF["rows"]) == 1)
    reset()
    real_row = E.hold_veto_row
    E.hold_veto_row = lambda row, rec, edge=None: 1 / 0
    n = E.hold_veto_note({}, {})
    E.hold_veto_row = real_row
    ok("B2 a row builder that raises is swallowed inside the recorder", n == 0)
    reset()
    calls = []
    real_x, real_r = E.store_x, E.store_rows
    E.store_x = lambda *a, **k: calls.append(a) or None
    E.store_rows = lambda *a, **k: calls.append(a) or []
    try:
        did(sale())
    finally:
        E.store_x, E.store_rows = real_x, real_r
    ok("B3 the recorder makes no database call", calls == [] and len(E.HV_BUF["rows"]) == 1)
    reset()
    E.chooser_did_note.__globals__  # noqa
    E._chooser_put("rows", {"ts": NOW, "ticker": "CT1", "kind": "combo", "league": "nfl", "would_do": "HOLD", "rules_did": "HOLD", "live": 1}, ("r", "CT1"), NOW)
    E.HV_BUF["rows"].append({"ts": NOW, "ticker": "CT1", "rules_did": "SELL", "league": "nfl", "live": 1, "would_veto": 1})
    real_flush = E.hold_veto_flush
    E.hold_veto_flush = lambda now=None: 1 / 0
    n = E.chooser_flush(NOW + 5)
    E.hold_veto_flush = real_flush
    ok("B4 hold_veto_flush raising: chooser_flush still writes the chooser's rows", n >= 1 and E.store_rows("select count(*) n from chooser_shadow")[0]["n"] == 1)
    reset()
    E._chooser_put("rows", {"ts": NOW, "ticker": "CT1", "kind": "combo", "league": "nfl", "would_do": "HOLD", "rules_did": "HOLD", "live": 1}, ("r", "CT1"), NOW)
    E.HV_BUF["rows"].append({"ts": NOW, "ticker": "CT1", "rules_did": "SELL", "league": "nfl", "live": 1, "would_veto": 1})
    real_tb = E._hv_table
    E._hv_table = lambda: 1 / 0
    n = E.chooser_flush(NOW + 5)
    E._hv_table = real_tb
    ok("B5 the hold-veto table failing: chooser rows still written, nothing raised", n >= 1 and E.store_rows("select count(*) n from chooser_shadow")[0]["n"] == 1)
    ok("B6 ...and its rows are kept for the next flush", len(E.HV_BUF["rows"]) == 1 and E.hold_veto_flush(NOW + 9) == 1)
    real_res, real_note2 = E.hold_veto_resolve, E.hold_veto_gate_note
    E.hold_veto_resolve = lambda now=None: 1 / 0
    try:
        E.chooser_tick(NOW)
        raised = False
    except Exception:
        raised = True
    E.hold_veto_resolve = real_res
    ok("B7 chooser_tick swallows a failing hold-veto step", not raised)
    E.hold_veto_gate_note = lambda now: 1 / 0
    try:
        E.chooser_tick(NOW)
        raised = False
    except Exception:
        raised = True
    E.hold_veto_gate_note = real_note2
    ok("B8 chooser_tick swallows a failing hold-veto console line", not raised)
    E.HV_BUF["rows"][:] = [{"ts": 1.0}] * (E.HOLD_VETO["buf_max"] + 50)
    E.hold_veto_note(E._chooser_row("CT1", "yes", inp(), "SELL", NOW, 20.0), sale())
    ok("B9 the buffer is capped", len(E.HV_BUF["rows"]) <= E.HOLD_VETO["buf_max"])


def vrow(t="CT1", ts=NOW, **kw):
    r = {"ts": ts, "ticker": t, "kind": "combo", "league": "nfl", "rule": "smart sell", "rules_did": "SELL", "q": 0.8, "cost_c": 30.0, "bid_c": 40.0, "live": 1,
         "ev_hold": 30.0, "ev_sell": 10.0, "ev_cut": None, "ev_hedge": None, "margin_c": 20.0, "would_veto": 1}
    r.update(kw)
    return r


def C():
    reset()
    E.HV_BUF["rows"].append(vrow())
    ok("C1 the first flush creates the table and writes the row", E.hold_veto_flush(NOW + 5) == 1 and E.store_rows("select count(*) n from hold_veto_shadow")[0]["n"] == 1)
    E.HV_BUF["ddl"] = None
    ok("C2 the table check is idempotent", E._hv_table() and E._hv_table())
    old = E.HV_ADD
    E.HV_ADD = (("zz_later", "text"),)
    E.HV_BUF["ddl"] = None
    ok("C3 a later column is added to an older table, once", E._hv_table() and any(c["name"] == "zz_later" for c in E.store_rows("pragma table_info(hold_veto_shadow)")))
    E.HV_BUF["ddl"] = None
    ok("C4 ...and a second pass does not fail", E._hv_table())
    E.HV_ADD = old
    row = E.store_rows("select * from hold_veto_shadow")[0]
    ok("C5 the row carries league, rule, the chooser's cents and would_veto", row["league"] == "nfl" and row["rule"] == "smart sell" and row["ev_hold"] == 30.0 and row["would_veto"] == 1 and row["scored"] is None)
    ok("C6 no dollar or balance column", not any(k in row.keys() for k in ("dollars", "balance", "stake", "pays", "offer")))
    E.HV_BUF["rows"].append(vrow("OLD", ts=NOW - 300 * DAY))
    E.hold_veto_flush(NOW + 10)
    ok("C7 rows older than keep_days are pruned", E.store_rows("select count(*) n from hold_veto_shadow where ticker='OLD'")[0]["n"] == 0)
    E.HOLD_VETO["cap"] = 3
    for i in range(6):
        E.HV_BUF["rows"].append(vrow("C%d" % i, ts=NOW + i))
    E.hold_veto_flush(NOW + 20)
    ok("C8 the row cap keeps the newest", E.store_rows("select count(*) n from hold_veto_shadow")[0]["n"] == 3)
    E.HOLD_VETO["cap"] = 20000


def put_scored(t, ts, out, held, rules_c, rules_did="SELL", scored=1):
    E._chooser_table()
    E.store_x("insert into chooser_shadow(ts,ticker,kind,side,league,would_do,rules_did,out,held_c,rules_c,scored,acted) values(?,?,?,?,?,?,?,?,?,?,?,?)",
              (ts, t, "combo", "yes", "nfl", "HOLD", rules_did, out, held, rules_c, scored, 0))


def D():
    reset()
    E._hv_table()
    for t, ts in (("S1", NOW), ("S2", NOW + 1), ("S3", NOW + 2), ("S4", NOW + 3), ("S5", NOW + 4)):
        E.HV_BUF["rows"].append(vrow(t, ts))
    E.hold_veto_flush(NOW + 10)
    put_scored("S1", NOW, 1, 100.0, 40.0)          # the bet won: holding 100, the sale netted 40 -> +60
    put_scored("S2", NOW + 1, 0, 0.0, 40.0)         # the bet lost: holding 0, the sale got 40 -> -40
    put_scored("S3", NOW + 2, 1, 100.0, None)       # the sale's net unknown: never a zero
    put_scored("S4", NOW + 3, -1, None, 40.0)       # void: held unknown
    # S5: the chooser row is not scored yet
    put_scored("S5", NOW + 4, None, None, None, scored=None)
    n = E.hold_veto_resolve(NOW + 100)
    g = {r["ticker"]: r for r in E.store_rows("select * from hold_veto_shadow")}
    ok("D1 gain is holding minus what the sale netted: the bet won", g["S1"]["gain_c"] == 60.0 and g["S1"]["held_c"] == 100.0 and g["S1"]["sold_c"] == 40.0 and g["S1"]["out"] == 1 and g["S1"]["scored"] == 1)
    ok("D2 ...and negative when the sale was right", g["S2"]["gain_c"] == -40.0)
    ok("D3 an unknown sale net leaves gain empty, never 0", g["S3"]["scored"] == 1 and g["S3"]["gain_c"] is None)
    ok("D4 a void bet is scored with no gain", g["S4"]["scored"] == 1 and g["S4"]["gain_c"] is None)
    ok("D5 a chooser row not yet scored leaves the row waiting", g["S5"]["scored"] is None)
    ok("D6 four rows scored, none twice", n == 4 and E.hold_veto_resolve(NOW + 200) == 0)
    E.HV_BUF["rows"].append(vrow("P1", NOW + 30)); E.hold_veto_flush(NOW + 31)
    E.hold_veto_resolve(NOW + (E.CHOOSER["follow_days"] + 3) * 86400 + 100)
    ok("D7 past the follow-up window an unmatched row is given up (scored 0)", E.store_rows("select scored from hold_veto_shadow where ticker='P1'")[0]["scored"] == 0)
    put_scored("P1", NOW + 30, 1, 100.0, 40.0)
    E.hold_veto_resolve(NOW + (E.CHOOSER["follow_days"] + 3) * 86400 + 200)
    ok("D8 a given-up row is never rescored", E.store_rows("select scored from hold_veto_shadow where ticker='P1'")[0]["scored"] == 0)
    put_scored("S6", NOW + 50, 1, 100.0, 40.0, rules_did="CUT")
    E.HV_BUF["rows"].append(vrow("S6", NOW + 50, rules_did="SELL")); E.hold_veto_flush(NOW + 60)
    E.hold_veto_resolve(NOW + 100)
    ok("D9 the join needs the same rules_did (a CUT chooser row never scores a SELL row)", E.store_rows("select scored from hold_veto_shadow where ticker='S6'")[0]["scored"] is None)
    E.CFG["hold_veto"] = False
    E.store_x("update hold_veto_shadow set scored=null where ticker='S1'")
    ok("D10 switch off: the resolve step does nothing", E.hold_veto_resolve(NOW + 300) == 0)
    E.CFG["hold_veto"] = True


def gate_rows(n, league="nfl", days=20, base=10.0, live=1, prefix="G", would_veto=1):
    return [vrow("%s%d" % (prefix, i), NOW + (i % days) * DAY + i, league=league, gain_c=base + (i % 5), live=live, would_veto=would_veto) for i in range(n)]


def Ec():
    G = E.hold_veto_gate_rows
    ok("E1 35 clean episodes over 20 days QUALIFY", G(gate_rows(35), "nfl", set())["verdict"] == "QUALIFIES")
    ok("E2 29 episodes are COLLECTING (30 needed)", G(gate_rows(29), "nfl", set())["verdict"] == "COLLECTING")
    ok("E2b 25 episodes are COLLECTING (not the chooser's 20)", G(gate_rows(25), "nfl", set())["verdict"] == "COLLECTING" and G(gate_rows(30), "nfl", set())["need"] == 30)
    ok("E3 no skip set given = COLLECTING (fails closed)", G(gate_rows(35), "nfl", None)["verdict"] == "COLLECTING")
    rs = gate_rows(35)
    ok("E4 full-slate / frozen tickets in the skip set never count", G(rs, "nfl", {r["ticker"] for r in rs[:10]})["verdict"] == "COLLECTING")
    ok("E5 two days only is COLLECTING (3+ days)", G(gate_rows(35, days=2), "nfl", set())["verdict"] == "COLLECTING")
    ok("E6 sales from a game not in play never count", G(gate_rows(35, live=0), "nfl", set())["verdict"] == "COLLECTING")
    ok("E6b rows with would_veto 0 never count", G(gate_rows(35, would_veto=0), "nfl", set())["verdict"] == "COLLECTING")
    ok("E7 another league's rows do not count", G(gate_rows(35, league="nba"), "nfl", set())["verdict"] == "COLLECTING")
    ok("E8 episodes where the sale was right are rejected", G(gate_rows(35, base=-10.0), "nfl", set())["verdict"] == "FAILS")
    ok("E9 a mean whose bootstrap low end is not above 0 is not QUALIFIES",
       G([dict(r, gain_c=(60.0 if i % 2 else -55.0)) for i, r in enumerate(gate_rows(36))], "nfl", set())["verdict"] != "QUALIFIES")
    ok("E10 the same verdict as the chooser's own gate at the same bars on the same rows (no looser path)",
       all(G(gate_rows(n, days=d), "nfl", set())["verdict"] ==
           E.chooser_gate_rows([dict(r, would_do="HOLD", acted=0) for r in gate_rows(n, days=d)], group="nfl", action="HOLD", skip=set(), min_days=E.CHOOSER["live_days"],
                               t_bar=E.KNOB_EVIDENCE_STRICT["se"], min_n=30)["verdict"] for n in (10, 29, 30, 35) for d in (1, 2, 3, 4)))
    ok("E11 unreadable input is COLLECTING", G([None, 5, {"gain_c": "x"}], "nfl", set())["verdict"] == "COLLECTING")
    rs = gate_rows(36)
    by_day = E.hold_veto_gate_rows(rs, "nfl", set())
    ok("E12 the by-game-day holdout is part of the verdict (the gate reports its day holdout)", by_day["verdict"] == "QUALIFIES" and by_day["dy_hold_days"] >= 2)
    reset()
    E._hv_table(); E.HOLD_VETO["cache"].clear()
    for r in gate_rows(35):
        E.HV_BUF["rows"].append(r)
    for r in gate_rows(40, prefix="K", would_veto=0):
        E.HV_BUF["rows"].append(r)
    E.hold_veto_flush(NOW + 5 * DAY)
    E.store_x("update hold_veto_shadow set scored=1, out=1, held_c=100, gain_c=10+(id%5), sold_c=90-(id%5) where would_veto=1")
    E.store_x("update hold_veto_shadow set scored=1, gain_c=-50 where would_veto=0")
    E._chooser_gate_skip = lambda: set()
    v = E.hold_veto_gate_all(NOW + 6 * DAY)
    ok("E13 the gate over the saved rows says QUALIFIES for nfl and ignores would_veto 0", v.get("nfl", {}).get("verdict") == "QUALIFIES" and v["nfl"]["n"] == 35, v)
    E._chooser_gate_skip = lambda: 1 / 0
    E.HOLD_VETO["cache"].clear()
    ok("E14 an unreadable skip set means no answer at all (COLLECTING everywhere)", E.hold_veto_gate_all(NOW + 7 * DAY) == {})
    line = E.hold_veto_gate_line(v, (75, 35))
    ok("F1 the console line is counts and cents only: no dollar sign, names the gate", line.startswith("hold_veto_gate:") and "$" not in line and "nfl QUALIFIES 35/30" in line and "rows 75 scored 35" in line, line)
    ok("F2 an empty answer still prints a plain line", "COLLECTING" in E.hold_veto_gate_line({}, None))
    reset()
    E._chooser_gate_skip = lambda: set()
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        E.hold_veto_gate_note(NOW + 7 * DAY)
        E.hold_veto_gate_note(NOW + 7 * DAY + 60)
    out = buf.getvalue()
    ok("F3 the note prints once an hour", out.count("hold_veto_gate:") == 1 and "$" not in out, out)
    E.HOLD_VETO["noted"] = 0.0
    E.CFG["hold_veto"] = False
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        E.hold_veto_gate_note(NOW + 8 * DAY)
    ok("F4 switch off: no line", buf.getvalue() == "")
    E.CFG["hold_veto"] = True
    reset()
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        E.chooser_tick(NOW + 9 * DAY)
    ok("F5 chooser_tick prints the hourly hold_veto_gate line", "hold_veto_gate:" in buf.getvalue())


def report():
    spec = importlib.util.spec_from_file_location("R", os.path.join(REPO, "tools", "hold_veto_report.py"))
    R = importlib.util.module_from_spec(spec); spec.loader.exec_module(R)
    d = tempfile.mkdtemp(); p = os.path.join(d, "h.db")
    con = sqlite3.connect(p)
    con.execute("create table hold_veto_shadow(id integer primary key, ts real, ticker text, kind text, league text, rule text, rules_did text, q real, cost_c real, bid_c real, live integer, "
                "ev_hold real, ev_sell real, ev_cut real, ev_hedge real, margin_c real, would_veto integer, out integer, held_c real, sold_c real, gain_c real, scored integer)")
    con.execute("create table fullslate_claim(market text)")
    con.execute("insert into fullslate_claim values('FS0')")
    for i in range(36):
        con.execute("insert into hold_veto_shadow(ts,ticker,kind,league,rule,rules_did,live,would_veto,gain_c,scored) values(?,?,?,?,?,?,?,?,?,?)",
                    (NOW + (i % 30) * DAY + i, "FS0" if i == 0 else "T%d" % i, "combo", "nfl", "smart sell" if i % 3 else "loss cut", "SELL", 1, 1, 10.0 + (i % 5), 1))
    con.execute("insert into hold_veto_shadow(ts,ticker,league,rule,rules_did,live,would_veto,gain_c,scored) values(1,'H','nfl','smart sell','SELL',1,1,NULL,1)")
    con.commit(); con.close()
    before = open(p, "rb").read()
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc = R.main(["--db", p, "--engine", "wahome/engine.py"])
    out = buf.getvalue()
    ok("R1 exits 0 and prints the three RESULT lines", rc == 0 and all(("RESULT hold_veto_" + k) in out for k in ("counts", "gain", "verdict")), out[-400:])
    ok("R2 counts line has rows, scored, valued and the rules", "RESULT hold_veto_counts rows=37 scored=37 valued=36 smart=" in out and "cut=12 " in out, out)
    ok("R3 the full-slate ticker is skipped: 35 episodes, QUALIFIES", "RESULT hold_veto_gain episodes=35 " in out and "RESULT hold_veto_verdict QUALIFIES" in out, out)
    ok("R4 per-rule lines are present and exploratory", "== by rule" in out and "loss cut:" in out and "smart sell:" in out)
    ok("R5 no dollar sign, no balance word", "$" not in out and "balance" not in out.lower())
    ok("R6 the file is untouched (read-only)", open(p, "rb").read() == before)
    p2 = os.path.join(d, "empty.db"); sqlite3.connect(p2).close()
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc = R.main(["--db", p2, "--engine", "wahome/engine.py"])
    ok("R7 no table yet: COLLECTING, exit 0", rc == 0 and "RESULT hold_veto_verdict COLLECTING" in buf.getvalue() and "rows=0 " in buf.getvalue())
    with contextlib.redirect_stdout(io.StringIO()):
        rc = R.main(["--db", os.path.join(d, "missing.db")])
    ok("R8 a missing file: exit 1, no crash", rc == 1)
    src = open(os.path.join(REPO, "tools", "hold_veto_report.py"), encoding="utf-8").read()
    ok("R9 the report makes no network request and never writes", not any(w in src for w in ("urllib", "requests", "socket", "http.client", "insert into", "update ", "delete from")))
    # parity: the report's verdict equals the engine's gate on the same rows
    ok("R10 the report calls the engine's own gate (one copy of the rules)", "E.hold_veto_gate_rows" in src)


BEGIN, END = "# ---- hold-veto PR 1 (MEASURE FIRST", "# ---- Slate PR 3 (measure only)"
SELL_FUNCS = ("auto_sell_now", "smart_sell_singles", "take_profit_reason", "exit_policy", "lcs_review", "lcs_judge", "chooser_live_pick", "chooser_cut_pick",
              "chooser_hedge_pick", "chooser_hedge_act", "chooser_recheck", "chooser_live_gate", "chooser_live_refresh", "chooser_dd_act", "chooser_dd_pick",
              "combo_decide", "_chooser_inputs", "_chooser_row", "chooser_ask_run", "fs_exit_decision", "slate_feed_apply", "stop_loss_check", "more_eval",
              "real_ask_gate", "salebar_blocks", "get_cash_offer", "place_order")


def scan(src):
    """(problems) for an engine source string: the table is touched only inside the block; only three chooser functions call the recorder."""
    probs = []
    i, j = src.index(BEGIN), src.index(END)
    block, rest = src[i:j], src[:i] + src[j:]
    if "hold_veto_shadow" in rest:
        probs.append("table named outside the block")
    allowed = {"chooser_did_note", "chooser_flush", "chooser_tick", "hvl_on", "hvl_refresh", "hvl_note"}   # Stage 2 (hvl_*): the switch check and the tick's hourly refresh; the sell-path functions stay clean
    tree = ast.parse(rest)
    lines = rest.split("\n")
    for fn in [n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]:
        seg = "\n".join(lines[fn.lineno - 1:fn.end_lineno])
        if ("hold_veto" in seg or "HV_BUF" in seg or "HOLD_VETO" in seg or "_hv_" in seg) and fn.name not in allowed:
            probs.append("function outside the block reads the recorder: " + fn.name)
    for w in ("requests.", "urllib", "http.client", "socket.", "time.sleep", "sleep(", "odds_lock", "odds.lock", "_market_results", "get_cash_offer", "kalshi_req",
              "api_get", "api_post", "place_order", "store_x_strict", "SELL_LOG_LOCK", "_SALLOCK", "MINE["):
        if w in block:
            probs.append("block uses " + w)
    return probs


def G():
    ok("G1 the table is touched only inside the block, and only three chooser functions call the recorder", scan(ENG) == [], scan(ENG))
    wsrc = open(os.path.join(REPO, "watcher", "combo_watcher.py"), encoding="utf-8").read()
    ok("G2 the watcher never reads the table", "hold_veto_shadow" not in wsrc)
    for fn in SELL_FUNCS:
        i = ENG.find("\ndef %s(" % fn)
        j = ENG.find("\n\n\n", i) if i >= 0 else -1
        seg = ENG[i:j]
        ok("G3 %s does not read the hold-veto table or recorder" % fn, (i >= 0 or fn in ("place_order", "chooser_hedge_act", "chooser_dd_act")) and not any(w in seg for w in ("hold_veto", "HV_BUF", "HOLD_VETO", "_hv_")))
    ok("G4 the switch is registered in every list (CFG default on, SHARED_KEYS, WATCHER_SYNCED)", E.CFG.get("hold_veto") is True and '"hold_veto", "slate_manage", "chooser_live"' in ENG
       and ENG.count('"hold_veto"') >= 2)
    wlists = [ln for ln in wsrc.split("\n") if '"slate_manage"' in ln]
    ok("G5 the watcher's SYNCED and SET_KEYS carry it too", len(wlists) >= 2 and all('"hold_veto"' in ln for ln in wlists) and wsrc.count('"hold_veto"') == len(wlists))
    ok("G6 no sleep or store_x_strict inside the block", all(w not in ENG[ENG.index(BEGIN):ENG.index(END)] for w in ("store_x_strict", "sleep(")))
    ok("G7 the recorder is called only after the sale: the call sits in chooser_did_note, which log_decision calls inside its own try",
       "chooser_did_note(rec)" in ENG and ENG.count("hold_veto_note(") == 2 and "def hold_veto_note(" in ENG)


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
    def t1():
        reset(); return did(sale(), inp(bid=55.0)) == []
    ok("H1 mutant: margin >= instead of > is caught", t1() and not run_mut("hold_veto_row", "not hold - sale > edge", "not hold - sale >= edge", t1))

    def t2():
        reset(); E.CFG["hold_veto"] = False
        try:
            return did(sale()) == []
        finally:
            E.CFG["hold_veto"] = True
    ok("H2 mutant: a recorder that ignores its switch is caught", t2() and not run_mut("hold_veto_on", 'bool(shared_flag("hold_veto", strict=True)) and chooser_on()', "chooser_on()", t2))

    def t3():
        reset(); return did(sale(why="chooser sell")) == [] and E.hold_veto_rule({"why": "chooser cut", "purpose": "cut a loss"}) is None
    ok("H3 the chooser's own sale or cut is never labelled a rule sale", t3())

    def t4():
        reset(); E._hv_table(); E.HV_BUF["rows"].append(vrow("S1", NOW)); E.hold_veto_flush(NOW + 1)
        put_scored("S1", NOW, 1, 100.0, 40.0); E.hold_veto_resolve(NOW + 9)
        return E.store_rows("select gain_c from hold_veto_shadow")[0]["gain_c"] == 60.0
    ok("H4 mutant: gain = sale minus holding is caught", t4() and not run_mut("hold_veto_resolve", "None if held is None or sold is None else held - sold", "None if held is None or sold is None else sold - held", t4))

    def t5():
        reset(); E._hv_table(); E.HV_BUF["rows"].append(vrow("S1", NOW)); E.hold_veto_flush(NOW + 1)
        put_scored("S1", NOW, 1, 100.0, None); E.hold_veto_resolve(NOW + 9)
        return E.store_rows("select gain_c from hold_veto_shadow")[0]["gain_c"] is None
    ok("H5 mutant: an unknown sale net read as 0 is caught", t5() and not run_mut("hold_veto_resolve", "None if held is None or sold is None else held - sold", "None if held is None else held - (sold or 0.0)", t5))
    ok("H6 mutant: gate accepting no skip set is caught", run_mut("hold_veto_gate_rows", "if skip is None:", "if False:",
       lambda: E.hold_veto_gate_rows(gate_rows(35), "nfl", None)["verdict"] == "QUALIFIES") is True)
    ok("H7 mutant: gate counting sales not in play is caught", run_mut("hold_veto_gate_rows", 'if isinstance(r, dict) and r.get("live") and r.get("would_veto")]', 'if isinstance(r, dict) and r.get("would_veto")]',
       lambda: E.hold_veto_gate_rows(gate_rows(35, live=0), "nfl", set())["verdict"] == "QUALIFIES") is True)
    ok("H8 mutant: gate at the chooser's 20-episode bar is caught", run_mut("hold_veto_gate_rows", 'min_n=HOLD_VETO["min_n"]', "min_n=CHOOSER['min_n']",
       lambda: E.hold_veto_gate_rows(gate_rows(25), "nfl", set())["verdict"] == "QUALIFIES") is True)
    def spread(sd):
        return [dict(r, gain_c=10.0 + sd * ((k % 7) - 3) / 3.0) for k, r in enumerate(gate_rows(36))]
    sd = next((x for x in range(5, 200, 3) if E.hold_veto_gate_rows(spread(x), "nfl", set())["verdict"] != "QUALIFIES"
               and E.chooser_gate_rows([dict(r, would_do="HOLD", acted=0) for r in spread(x)], group="nfl", action="HOLD", skip=set(),
                                       min_days=E.CHOOSER["live_days"], t_bar=E.CHOOSER["t_bar"], min_n=30)["verdict"] == "QUALIFIES"), None)
    ok("H9 mutant: gate at the plain t bar is caught (a spread that passes t_bar but not the strict bar exists)", sd is not None and run_mut(
        "hold_veto_gate_rows", 't_bar=KNOB_EVIDENCE_STRICT["se"]', 't_bar=CHOOSER["t_bar"]',
        lambda: E.hold_veto_gate_rows(spread(sd), "nfl", set())["verdict"] == "QUALIFIES") is True, sd)

    def t16():
        return E.hold_veto_rule({"why": "smart", "purpose": "cut a loss"}) == "smart sell" and E.hold_veto_rule({"why": "lock in", "purpose": "cut a loss"}) is None
    ok("H16 mutant: relabelling by purpose (a guarded stop-loss sale counted as a loss cut) is caught", t16() and not run_mut(
        "hold_veto_rule", 'return HV_RULES[rec.get("why")]', 'return "loss cut" if rec.get("purpose") == "cut a loss" else HV_RULES[rec.get("why")]', t16))

    def t10():
        reset()
        real = E.hold_veto_row
        E.hold_veto_row = lambda row, rec, edge=None: 1 / 0
        try:
            E.hold_veto_note({}, {}); return True
        except Exception:
            return False
        finally:
            E.hold_veto_row = real
    src = mutant_src("hold_veto_note", "    except Exception:\n        return 0", "    except ZeroDivisionError:\n        raise")
    real = E.hold_veto_note; exec(src, E.__dict__); caught = not t10(); E.hold_veto_note = real
    ok("H10 mutant: a recorder that lets errors out is caught", t10() and caught)

    def t11():
        reset(); r = vrow("A1", acted=1)
        return E.hold_veto_row(dict(r, ev_hold=30.0, ev_sell=10.0, acted=1), sale()) is None
    ok("H11 mutant: recording a row where the chooser really acted is caught", t11() and not run_mut("hold_veto_row", 'or row.get("acted") or', "or", t11))

    def t12():
        reset(); E._hv_table(); E.HOLD_VETO["cache"].clear()
        for r in gate_rows(35, would_veto=0):
            E.HV_BUF["rows"].append(r)
        E.hold_veto_flush(NOW + 5 * DAY)
        E.store_x("update hold_veto_shadow set scored=1, gain_c=10+id%5")
        E._chooser_gate_skip = lambda: set()
        return E.hold_veto_gate_all(NOW + 6 * DAY) == {}
    ok("H12 mutant: the saved-rows query without would_veto is caught", t12() and not run_mut("hold_veto_gate_all", "and live=1 and would_veto=1 order", "and live=1 order", t12))
    bad = ENG.replace("def auto_sell_now(", "def auto_sell_now_x(", 1)
    i = bad.index("\ndef auto_sell_now_x(") + 1
    bad = bad[:i] + "def auto_sell_now_x(*a):\n    return store_rows('select * from hold_veto_shadow')\n\n\n" + bad[i:]
    ok("H13 mutant: a sell function that reads the table is caught by the scan", scan(ENG) == [] and scan(bad) != [])
    bad2 = ENG.replace("def hold_veto_flush(now=None):", "import time\ndef _x():\n    time.sleep(1)\n\n\ndef hold_veto_flush(now=None):", 1)
    ok("H14 mutant: a sleep inside the block is caught by the scan", scan(bad2) != [])
    bad3 = ENG.replace("def take_profit_reason(", "def take_profit_reason_x(*a):\n    return hold_veto_on()\n\n\ndef take_profit_reason(", 1)
    ok("H15 mutant: a sell rule calling the recorder is caught by the scan", scan(bad3) != [])


for nm, fn in (("A", A), ("B", B), ("C", C), ("D", D), ("E", Ec), ("R", report), ("G", G), ("H", H)):
    section(nm, fn)
