# CHECK: group=engine
# (issue 179, Stage 1, SHADOW) Refused-offer tolerance: each `refused_offer` row also records whether a retry bar 2% / 4% / 8% lower would
# have taken the refused offer (would_2 / would_4 / would_8), net of the fee/cost floors and never while Kalshi's sale restriction holds;
# scored by the later l30 outcome on the STRICT bar (se 3.0); the report prints RESULT lines; one counts-only hourly console line.
# RECORD ONLY: `_accept_with_retries` and its `low` line are untouched and no money path reads the new columns (source scan below).
# Mutants: each broken copy of the rule must fail the battery. Fake data; every trading call is faked.
import os, re, time, tempfile, importlib.util, sqlite3, io, contextlib, inspect, random
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
ok = lambda n, c: print(("PASS " if c else "FAIL ") + n)
spec = importlib.util.spec_from_file_location("R", os.path.join(os.environ["REPO"], "tools", "refused_offer_report.py"))
R = importlib.util.module_from_spec(spec); spec.loader.exec_module(R)
spec = importlib.util.spec_from_file_location("E", "wahome/engine.py"); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
dbp = os.path.join(tempfile.mkdtemp(), "h.db")
E.store_open(dbp); E.HERE = tempfile.mkdtemp()
now = time.time()
T = "KXMVECROSS-26NOV19AAA"

# ---- the pure rule, and a battery every mutant must fail
def battery(w):
    """True when the `rfo_would` copy `w` gives the right answer on every case."""
    g = lambda offer, **k: w(offer, k.pop("bar", 10.0), k.pop("net", offer), k.pop("floor", None), k.pop("auto", True), k.pop("one", False), k.pop("fx", None), k.pop("held", False))
    return all([
        g(9.9) == {0.02: 1, 0.04: 1, 0.08: 1}, g(9.7) == {0.02: 0, 0.04: 1, 0.08: 1}, g(9.3) == {0.02: 0, 0.04: 0, 0.08: 1},
        g(9.1) == {0.02: 0, 0.04: 0, 0.08: 0}, g(8.0) == {0.02: 0, 0.04: 0, 0.08: 0},
        g(9.95, net=5.0, floor=6.0) == {0.02: 0, 0.04: 0, 0.08: 0}, g(9.95, net=6.0, floor=6.0) == {0.02: 1, 0.04: 1, 0.08: 1},
        g(9.95, net=None, floor=6.0) == {0.02: 0, 0.04: 0, 0.08: 0},
        g(9.9, held=True) == {0.02: None, 0.04: None, 0.08: None},
        g(9.9, auto=False) == {0.02: 0, 0.04: 0, 0.08: 0}, g(9.9, one=True) == {0.02: 0, 0.04: 0, 0.08: 0},
        g(9.9, fx={"mode": "flex", "ok": False}) == {0.02: 0, 0.04: 0, 0.08: 0},
        g(9.9, fx={"mode": "old", "ok": False}) == {0.02: 1, 0.04: 1, 0.08: 1},
        g(9.9, bar=0.0) == {0.02: 0, 0.04: 0, 0.08: 0}, g("junk") == {0.02: 0, 0.04: 0, 0.08: 0},
    ])
ok("the rule: 2/4/8% tolerance, floors, restriction, tap, one-try, Flexible veto, junk", battery(E.rfo_would))

def mutant(fn, old, new):
    src = inspect.getsource(fn)
    assert old in src, old
    ns = dict(E.__dict__); exec(src.replace(old, new), ns)
    return ns[fn.__name__]
M = {
    "drop the cap (any offer is taken at 8%+)": ("offer_ >= bar_ * (1.0 - t) - 1e-9", "offer_ >= 0"),
    "tolerance too wide": ("(1.0 - t)", "(1.0 - 2 * t)"),
    "drop the net-of-fee floor check": ("floor_ok = floor is None or (net is not None and float(net) >= float(floor) - 0.005)", "floor_ok = True"),
    "floor measured on the gross offer": ("float(net) >= float(floor)", "float(offer) >= float(floor)"),
    "a restriction counts as a refusal": ("if held:", "if False:"),
    "a tap is tolerated": ("if not auto or one", "if one"),
    "a one-try sale is tolerated": ("if not auto or one", "if not auto"),
    "Flexible's wait verdict is overridden": ('(fx is not None and fx.get("mode") == "flex")', "False"),
    "fail open on junk": ("out[t] = 0\n    return out", "out[t] = 1\n    return out"),
}
for name, (a, b) in M.items():
    try:
        killed = not battery(mutant(E.rfo_would, a, b))
    except Exception:
        killed = True
    ok("mutant caught: " + name, killed)

# ---- a real faked round: the round is byte-identical, the row carries the shadow answers
def fresh():
    E.RFO_BUF["rows"].clear(); E.RFO_BUF["seen"].clear(); E.RFO_BUF["ddl"] = None
    E._rfo_table(); E._ledger_table()
    E.store_x("delete from refused_offer"); E.store_x("delete from offers"); E.store_x("delete from sell_log")
fresh()
state = {"asks": 0, "accepts": 0, "offer": 8.9}
def fake_offer(t, frac=1.0):
    state["asks"] += 1
    return {"offer": state["offer"], "contracts": 10, "frac": 1.0, "rfq": "r2", "quote": "q2", "ticker": t}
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
E.restriction_holding = lambda scope="buy": None
E.CFG["auto_sell"] = True
first = {"offer": 9.5, "contracts": 10, "frac": 1.0, "rfq": "r1", "quote": "q1", "ticker": T}
h = {"cost": 6.0, "pays": 10, "p": 0.80, "label": "test combo"}
def run(auto=True, cutting=False, cost_floor=6.0, offer=None, one=False):
    state.update(asks=0, accepts=0)
    if offer is not None:
        state["offer"] = offer
    E.RFO_BUF["seen"].clear()
    E._CASH_CTX.auto, E._CASH_CTX.line, E._CASH_CTX.cost_floor, E._CASH_CTX.cutting = auto, 9.0, cost_floor, cutting
    E._CASH_CTX.one = one
    E._CASH_CTX.first_offer = None
    E.MINE["cash"][T] = first
    try:
        return E._accept_with_retries(T, first, h, "lbl", 1.0, 9.5)
    finally:
        E._CASH_CTX.auto, E._CASH_CTX.line, E._CASH_CTX.cost_floor, E._CASH_CTX.cutting, E._CASH_CTX.one = False, None, None, False, False
def last_row():
    return E.RFO_BUF["rows"][-1] if E.RFO_BUF["rows"] else None
msg_on = run(offer=8.9)
info_on = dict(E.CASH_LAST.get(T) or {})
q = last_row()
ok("1% under the bar: the round stops 'offer too low' as ever, the row says every tolerance would take it",
   info_on.get("stop") == "offer too low" and (q["would_2"], q["would_4"], q["would_8"]) == (1, 1, 1))
run(offer=8.6); q = last_row()
ok("4.4% under: only 8%", (q["would_2"], q["would_4"], q["would_8"]) == (0, 0, 1))
run(offer=7.0); q = last_row()
ok("22% under: none", (q["would_2"], q["would_4"], q["would_8"]) == (0, 0, 0))
run(offer=8.9, cost_floor=8.95); q = last_row()
ok("a profit sale under its cost floor (after the fee): no tolerance would take it", (q["would_2"], q["would_4"], q["would_8"]) == (0, 0, 0))
run(auto=False, offer=8.9); q = last_row()
ok("a tap: never", (q["would_2"], q["would_4"], q["would_8"]) == (0, 0, 0))
E.restriction_holding = lambda scope="buy": {"holding": True} if scope == "sell" else None
run(offer=8.9); q = last_row()
ok("Kalshi's sale restriction holding: unknown (null), never counted", (q["would_2"], q["would_4"], q["would_8"]) == (None, None, None))
E.restriction_holding = lambda scope="buy": None
# the real round is identical with the shadow answers on, broken, or the recorder off
state["offer"] = 8.9
msg_a = run(); info_a = dict(E.CASH_LAST.get(T) or {}); acc_a = (state["asks"], state["accepts"])
real = E.rfo_would
E.rfo_would = lambda *a, **k: 1 / 0
msg_b = run(); info_b = dict(E.CASH_LAST.get(T) or {}); acc_b = (state["asks"], state["accepts"]); qb = last_row()
E.rfo_would = real
ok("a broken shadow rule: same text, same stop, same asks and accepts; the row is still written (shadow columns empty)",
   msg_a == msg_b and info_a.get("stop") == info_b.get("stop") == "offer too low" and acc_a == acc_b and qb is not None and qb.get("would_2") is None)
real_hold = E.restriction_holding
E.restriction_holding = lambda scope="buy": 1 / 0
msg_c = run(); acc_c = (state["asks"], state["accepts"])
E.restriction_holding = real_hold
ok("a broken restriction read: same round", msg_a == msg_c and acc_a == acc_c)
E.RFO["on"] = False
msg_d = run(); acc_d = (state["asks"], state["accepts"])
E.RFO["on"] = True
ok("recorder off: same round", msg_a == msg_d and acc_a == acc_d)

# ---- flush writes the new columns; an old table gets them added
E.RFO_BUF["rows"].clear(); E.RFO_BUF["seen"].clear()
run(offer=8.6); n = E.rfo_flush(now)
r = E.store_rows("select would_2, would_4, would_8 from refused_offer")[0]
ok("flush writes would_2 / would_4 / would_8", n == 1 and (r["would_2"], r["would_4"], r["would_8"]) == (0, 0, 1))
E.store_x("drop table refused_offer"); E.store_x("create table refused_offer(id integer primary key autoincrement, ts real, ticker text, league text, "
          "purpose text, auto integer, rnd integer, ratio_bar real, ratio_floor real, offer_share real, p_start real, p_now real, p_trend real, "
          "first_fail text, fail_note text, b5 real, b15 real, b30 real, l30 real, sold_later integer, outcome text, done real)")
E.RFO_BUF["ddl"] = None
ok("a history file from before the shadow columns: they are added, once", E._rfo_table() and
   {"would_2", "would_4", "would_8"} <= {x["name"] for x in E.store_rows("pragma table_info(refused_offer)")} and E._rfo_table())
cols = {x["name"] for x in E.store_rows("pragma table_info(refused_offer)")}
ok("still no column can hold dollars", not ({"offer", "cost", "pays", "balance", "amount", "dollars"} & cols))

# ---- the strict gate
def row(i, l30, lg="nba", w=(1, 1, 1), share=0.8):
    return {"ts": 1000.0 + i, "league": lg, "l30": l30, "offer_share": share, "would_2": w[0], "would_4": w[1], "would_8": w[2]}
rng = random.Random(4)
noisy = [row(i, 1 - rng.gauss(0.05, 0.12)) for i in range(40)]      # t is about 2.3: passes the plain bar (se 2.0), not the strict one (3.0)
plain = E.knob_evidence([(r["ts"], 1.0 - r["l30"], 1.0) for r in noisy], 40, 0)
ok("test data: clears the plain bar but not the strict one", plain["ok"] and 2.0 <= plain["t"] < 3.0)
gn = E.refused_tol_gate_rows(noisy)
ok("strict gate (se 3.0): does not qualify where the plain gate would have qualified", gn[0]["group"] == "all" and gn[0]["tol"] == 0.02 and gn[0]["verdict"] == "FAILS")
clean = [row(i, 0.85 + (0.01 if i % 2 else -0.01)) for i in range(30)]
gc = E.refused_tol_gate_rows(clean)
ok("a clean 15% worse-later record qualifies at every tolerance", [x["verdict"] for x in gc if x["group"] == "all"] == ["QUALIFIES"] * 3)
ok("cents = mean cents per contract of payout lost by 30 min (0.8 * 0.15 * 100 = 12)", abs(gc[0]["cents"] - 12.0) < 0.2)
ok("thin data or no later offer: COLLECTING", E.refused_tol_gate_rows(clean[:8])[0]["verdict"] == "COLLECTING"
   and E.refused_tol_gate_rows([row(i, -1.0) for i in range(30)])[0]["verdict"] == "COLLECTING" and E.refused_tol_gate_rows([])[0]["verdict"] == "COLLECTING")
mixed = clean + [row(100 + i, 1.2, "nfl") for i in range(5)]
gm = E.refused_tol_gate_rows(mixed)
ok("per tolerance: all plus one per league, leagues isolated", [(x["tol"], x["group"]) for x in gm][:3] == [(0.02, "all"), (0.02, "nba"), (0.02, "nfl")]
   and [x["verdict"] for x in gm if x["group"] == "nfl"] == ["COLLECTING"] * 3 and [x["verdict"] for x in gm if x["group"] == "nba"] == ["QUALIFIES"] * 3)
tiered = [row(i, 0.9, w=(0, 0, 1)) for i in range(30)]
gt = E.refused_tol_gate_rows(tiered)
ok("only rows a tolerance would take are scored for it", [x["n"] for x in gt if x["group"] == "all"] == [0, 0, 30])
ok("a restricted row (null) is never scored", all(x["n"] == 0 for x in E.refused_tol_gate_rows([row(i, 0.8, w=(None, None, None)) for i in range(30)])))
ok("a worse-than-bar-loser record (the later offers improved) does not qualify", [x["verdict"] for x in E.refused_tol_gate_rows([row(i, 1.2 + (0.01 if i % 2 else -0.01)) for i in range(30)]) if x["group"] == "all"] == ["FAILS"] * 3)
strict_mut = mutant(E.refused_tol_gate_rows, "KNOB_EVIDENCE_STRICT", "KNOB_EVIDENCE")
ok("mutant caught: the strict bar swapped for the plain one", strict_mut(noisy)[0]["verdict"] != gn[0]["verdict"])
nwould = mutant(E.refused_tol_gate_rows, "r.get(col) == 1", "True")
ok("mutant caught: scoring rows the tolerance would NOT take", [x["n"] for x in nwould(tiered) if x["group"] == "all"] != [0, 0, 30])
strip = lambda rows_: [{k: v for k, v in x.items()} for x in rows_]
ok("the report's strict gate equals the engine's (noisy, clean, mixed, tiered)",
   all(strip(R.tol_gate_rows(d)) == strip(E.refused_tol_gate_rows(d)) for d in (noisy, clean, mixed, tiered, [])))
ok("the report's strict bar is the engine's", R.KNOB_EVIDENCE_STRICT == E.KNOB_EVIDENCE_STRICT and R.KNOB_EVIDENCE_STRICT["se"] == 3.0
   and tuple(R.TOLS) == tuple(zip(E.RFO["tols"], E.RFO_WOULD_COLS)))


# ---- (follow-up) the gate is a LOOSENING bar: 30+ scored rows AND a bootstrap lower bound above 0, one tolerance picked per group
ok("29 clean rows: COLLECTING; 30: QUALIFIES (the bar is ECG's strict_min_n)", E.RFO["tol_min_n"] == E.ECG["strict_min_n"] == R.TOL_MIN_N == 30
   and E.refused_tol_gate_rows(clean[:29])[0]["verdict"] == "COLLECTING" and E.refused_tol_gate_rows(clean)[0]["verdict"] == "QUALIFIES")
boot_fail = [row(i, 1.0 - x) for i, x in enumerate([0.15 + (0.01 if j % 2 else -0.01) for j in range(21)] + [-1.0] * 4 + [0.95] * 5)]
bev = E.knob_evidence([(r["ts"], 1.0 - r["l30"], 1.0) for r in boot_fail], 30, 0, E.KNOB_EVIDENCE_STRICT)
gb = E.refused_tol_gate_rows(boot_fail)
ok("test data: passes the strict shared gate but its bootstrap range includes zero", bev["ok"] and gb[0]["boot_low"] is not None and gb[0]["boot_low"] <= 0)
ok("a bootstrap range that includes zero does not qualify, at any tolerance", [x["verdict"] for x in gb if x["group"] == "all"] == ["FAILS"] * 3)
ok("a QUALIFIES row carries its bootstrap low end, above 0", all(x["boot_low"] > 0 and x["checks"]["bootstrap"] for x in E.refused_tol_gate_rows(clean) if x["verdict"] == "QUALIFIES"))
m_boot = mutant(E.refused_tol_gate_rows, 'if ev["ok"] and boot > 0 else', 'if ev["ok"] else')
ok("mutant caught: the bootstrap check dropped", m_boot(boot_fail)[0]["verdict"] == "QUALIFIES")
m_n = mutant(E.refused_tol_gate_rows, 'RFO["tol_min_n"]', 'RFO["gate_min_n"]')
ok("mutant caught: the 20-row floor instead of 30", m_n(clean[:24])[0]["verdict"] == "QUALIFIES" and E.refused_tol_gate_rows(clean[:24])[0]["verdict"] == "COLLECTING")
m_corr = mutant(E.refused_tol_gate_rows, 'GUARD_BOOT["pct"] / len(RFO["tols"])', 'GUARD_BOOT["pct"]')
ok("the 3-tolerance correction reads the bootstrap at a lower percentile than a single test would",
   E._guard_bootstrap([(1, x, 1.0) for x in range(-5, 20)], None, "s", pct=E.GUARD_BOOT["pct"] / 3) <= E._guard_bootstrap([(1, x, 1.0) for x in range(-5, 20)], None, "s")
   and "len(RFO" in inspect.getsource(E.refused_tol_gate_rows) and callable(m_corr))
# the pick: smallest qualifying tolerance only
def G(v2, v4, v8, grp="all"):
    return [{"group": grp, "tol": t, "verdict": v} for t, v in zip((0.02, 0.04, 0.08), (v2, v4, v8))]
def pick_battery(f):
    return all([f(G("QUALIFIES", "QUALIFIES", "QUALIFIES")) == {"all": 0.02}, f(G("FAILS", "QUALIFIES", "QUALIFIES")) == {"all": 0.04},
                f(G("FAILS", "FAILS", "QUALIFIES")) == {"all": 0.08}, f(G("COLLECTING", "FAILS", "FAILS")) == {"all": None},
                f(G("FAILS", "FAILS", "QUALIFIES", "nba") + G("COLLECTING", "COLLECTING", "COLLECTING")) == {"nba": 0.08, "all": None},
                f([]) == {} and f(None) == {}, f([{"group": "x", "tol": "junk", "verdict": "QUALIFIES"}]) == {"x": None}])
ok("pick: the smallest tolerance that qualifies, per group, fail closed", pick_battery(E.refused_tol_pick) and pick_battery(R.tol_pick))
ok("mutant caught: picks the largest qualifying tolerance", not pick_battery(mutant(E.refused_tol_pick, "float(g[\"tol\"]) < out[grp]", "float(g[\"tol\"]) > out[grp]")))
ok("mutant caught: a tolerance that did not qualify can be picked", not pick_battery(mutant(E.refused_tol_pick, 'g.get("verdict") == "QUALIFIES"', 'g.get("verdict") != "x"')))
ok("report parity incl. bootstrap and the pick (boot_fail, clean, noisy)",
   all(R.tol_gate_rows(d) == E.refused_tol_gate_rows(d) for d in (boot_fail, clean, noisy, mixed)) and R.GUARD_BOOT == E.GUARD_BOOT
   and R.tol_pick(R.tol_gate_rows(mixed)) == E.refused_tol_pick(E.refused_tol_gate_rows(mixed)))

# ---- (follow-up) the shadow marker: shadow_ok = 1 only when the step completed
fresh()
state["offer"] = 8.9
run(); q = last_row()
ok("a completed shadow step marks the row shadow_ok = 1", q["shadow_ok"] == 1)
E.restriction_holding = lambda scope="buy": {"holding": True} if scope == "sell" else None
run(); q = last_row()
ok("a restricted row: answers null, shadow_ok = 1 (so the report may call it restricted)", q["shadow_ok"] == 1 and q["would_2"] is None)
E.restriction_holding = lambda scope="buy": None
E.rfo_would = lambda *a, **k: 1 / 0
run(); q = last_row()
E.rfo_would = real
ok("a failed shadow step: shadow_ok = 0 and no answers, never read as restricted", q["shadow_ok"] == 0 and q.get("would_2") is None)
ok("flush writes shadow_ok", (E.rfo_flush(now) or 1) and sorted(x["shadow_ok"] for x in E.store_rows("select shadow_ok from refused_offer")) == [0, 1, 1])
ok("the migration adds shadow_ok to an older file", "shadow_ok" in cols)

# ---- (follow-up) a failing column migration notes once, pauses, and retries after the gap
E.store_x("drop table refused_offer"); E.store_x("create table refused_offer(id integer primary key autoincrement, ts real, ticker text, league text)")
E.RFO_BUF["ddl"] = None; E.RFO_BUF["mig_db"] = None; E.RFO_BUF["mig_at"] = 0.0
notes = []; real_note = E.console_note; E.console_note = lambda m, *a, **k: notes.append(str(m))
real_add = E._add_column; calls = []
E._add_column = lambda t, c, ty, quiet=False: calls.append(c)            # None = failed
res_ = [E._rfo_table() for _ in range(6)]
ok("a failing migration: the table stays unusable, ONE console note, and no retry inside the gap", res_ == [False] * 6 and len(notes) == 1 and len(calls) == len(set(calls)) == 5)
E.RFO_BUF["mig_at"] -= E.RFO["mig_retry"] + 1
E._rfo_table()
ok("after the gap it tries again, still one note", len(calls) == 10 and len(notes) == 1)
E._add_column = real_add; E.RFO_BUF["mig_at"] -= E.RFO["mig_retry"] + 1
ok("a migration that then works recovers", E._rfo_table() is True and E.RFO_BUF["mig_db"] is None)
E.console_note = real_note
ok("rfo_note's docstring tells the truth about its one small file read", "no I/O" not in E.rfo_note.__doc__ and "restriction file" in E.rfo_note.__doc__)
E.store_x("drop table refused_offer"); E.RFO_BUF["ddl"] = None
fresh()

# ---- the report on a file
d = tempfile.mkdtemp(); p = os.path.join(d, "h.db")
con = sqlite3.connect(p)
con.execute("create table refused_offer(id integer primary key, ts real, ticker text, league text, purpose text, auto integer, rnd integer, ratio_bar real, "
            "ratio_floor real, offer_share real, p_start real, p_now real, p_trend real, first_fail text, fail_note text, b5 real, b15 real, b30 real, "
            "l30 real, sold_later integer, outcome text, done real, would_2 integer, would_4 integer, would_8 integer, shadow_ok integer)")
for i in range(40):
    con.execute("insert into refused_offer(ts,ticker,league,purpose,auto,rnd,ratio_bar,ratio_floor,offer_share,l30,would_2,would_4,would_8,shadow_ok) values(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (1000 + i, "T%d" % i, "nba", "take a profit", 1, 1, 0.97, 1.2, 0.8, 0.85 + (0.01 if i % 2 else -0.01), 1, 1, 1 if i < 32 else None, 1))
for i in range(3):      # rows from before the marker: shadow_ok null, no answers
    con.execute("insert into refused_offer(ts,ticker,league,l30,shadow_ok) values(?,?,?,?,null)", (900 + i, "O%d" % i, "nba", 0.9))
for i in range(2):      # the shadow step failed on these: shadow_ok 0, no answers
    con.execute("insert into refused_offer(ts,ticker,league,l30,shadow_ok) values(?,?,?,?,0)", (950 + i, "F%d" % i, "nba", 0.9))
con.commit(); con.close()
before = open(p, "rb").read()
buf = io.StringIO()
with contextlib.redirect_stdout(buf):
    rc = R.main(["--db", p])
out = buf.getvalue()
res = [l for l in out.splitlines() if l.startswith("RESULT refused_tol")]
ok("main prints the tolerance RESULT lines (counts, cents, verdict)", rc == 0 and any(l.startswith("RESULT refused_tol_counts tol=2% would_take=40 scored=40") for l in res)
   and any("RESULT refused_tol_gate_rows tol=8% group=nba verdict=QUALIFIES n=32" in l and "cents=12.0" in l and "boot_low=" in l for l in res)
   and "RESULT refused_tol_pick group=all tol=2%" in out
   and "RESULT refused_tol_verdict tol=4% QUALIFIES" in out)
ok("restricted counts only marked rows (shadow_ok = 1): 8 held; the 3 older and 2 failed rows are named apart, not 'restricted'",
   "restricted=8 unmarked=3 shadow_failed=2" in out and "RESULT refused_offer_verdict" in out)
ok("the old RESULT lines are still there", "RESULT refused_offer_verdict" in out and "RESULT refused_offer_counts" in out)
ok("no dollar sign, no balance word in the report", "$" not in out and "balance" not in out.lower())
ok("the file is untouched (read-only)", open(p, "rb").read() == before)
p2 = os.path.join(d, "old.db"); c2 = sqlite3.connect(p2)
c2.execute("create table refused_offer(id integer primary key, ts real, ticker text, league text, l30 real)"); c2.execute("insert into refused_offer values(1,1,'a','nba',0.9)"); c2.commit(); c2.close()
buf = io.StringIO()
with contextlib.redirect_stdout(buf):
    rc = R.main(["--db", p2])
ok("an old file with no shadow columns: COLLECTING, exit 0, nothing restricted", rc == 0 and "RESULT refused_tol_verdict tol=2% COLLECTING" in buf.getvalue()
   and "restricted=0" in buf.getvalue())

# ---- the counts-only hourly console line
E.store_x("delete from refused_offer")
for r_ in clean:
    E.store_x("insert into refused_offer(ts, ticker, league, offer_share, l30, would_2, would_4, would_8) values(?,?,?,?,?,?,?,?)",
              (r_["ts"], "X", "nba", 0.8, r_["l30"], 1, 1, 1))
lines = []
E.console_note = lambda m, *a, **k: lines.append(str(m))
E.RFO["noted"] = 0.0
E.rfo_gate_note(now); E.rfo_gate_note(now + 60); E.rfo_gate_note(now + 3601)
ok("one line, then one more an hour later", len(lines) == 2)
ok("the line is counts and verdicts only", lines[0].startswith("low-offer tolerance (shadow, records only): rows=30 scored=30;") and "2% n=30 QUALIFIES" in lines[0]
   and "nba" in lines[0] and "$" not in lines[0] and not re.search(r"\d+\.\d\d", lines[0]))
E.RFO["on"] = False; E.RFO["noted"] = 0.0; lines.clear(); E.rfo_gate_note(now + 99999)
E.RFO["on"] = True
ok("recorder off: no line", not lines)
E.store_x("drop table refused_offer"); E.RFO["noted"] = 0.0
ok("a missing table never raises", E.rfo_gate_note(now + 200000) is None)

# ---- source scan: no money path reads the shadow columns, and the retry check is untouched
src = open("wahome/engine.py").read()
def owners(pattern):
    """The top-level def (or None = module level) each match sits in, found line by line."""
    got, cur = set(), None
    for line in src.splitlines():
        m = re.match(r"(?:def|class) (\w+)", line)
        if m:
            cur = m.group(1)
        elif line and not line[0].isspace() and not line.startswith(("#", ")", "]", "}")):
            cur = None                                   # a module-level statement ends the def above it
        if re.search(pattern, line):
            got.add(cur)
    return got
ALLOWED = {"rfo_would", "rfo_note", "_rfo_table", "refused_tol_gate_rows", "refused_tol_pick", "rfo_gate_note", "rfo_tick", "rtl_refresh", "rtl_take", "rtl_audit", "rtl_pick", None}   # rtl_*: Stage 2 (t_refused_tol_live.py), the only live readers, behind the kill switch `refused_tol_off`   # None = the module-level column constants
hits = owners(r"would_[248]\b|RFO_WOULD_COLS|refused_tol_gate_rows|rfo_would\b|rfo_gate_note")
ok("the shadow columns and gate are read only inside the recorder / gate / note functions (readers: %s)" % ",".join(sorted(str(x) for x in hits)),
   hits <= ALLOWED)
ok("no sell, accept, offer or flex function is among the readers", not any(h_ and re.search(r"accept|sell|cash|flex|offer_|buy|trade", h_) for h_ in hits - {"rfo_note", "rfo_would", "_rfo_table", "rtl_refresh", "rtl_take", "rtl_pick"}))
asrc = inspect.getsource(E._accept_with_retries)
ok("_accept_with_retries never mentions the shadow rule, its columns or its gate", not re.search(r"would_|rfo_would|refused_tol|RFO_WOULD|rfo_gate", asrc))
ok("the `low` line is exactly today's", 'low = (o["offer"] < bar or (floor is not None and net_ < floor - 0.005)) if fx is None else not fx["ok"]' in asrc
   and "rfo_note(ticker, o, bar, floor, net_, fx, h, attempt, info, auto)" in asrc)
for other in ("watcher/combo_watcher.py",):
    ws = open(os.path.join(os.environ["REPO"], other)).read()
    ok("the watcher never reads the shadow columns (%s)" % other, not re.search(r"would_[248]\b|refused_tol(?!_off)", ws))
sp = [f for f in os.listdir(os.path.join(os.environ["REPO"], "watcher", "spa"))]
ok("the web app never reads them", not any(re.search(r"would_[248]\b|refused_tol(?!_off)", open(os.path.join(os.environ["REPO"], "watcher", "spa", f), errors="ignore").read()) for f in sp))
