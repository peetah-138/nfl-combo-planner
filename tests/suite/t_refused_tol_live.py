# CHECK: group=engine
# (issue 179, Stage 2, MONEY, `refused_tol_live`, OFF by default) Refused-offer tolerance goes live in the most conservative reading:
#  A  switch off (default) = the Stage 1 round, byte for byte (stop 'offer too low', one ask, one accept at most)
#  B  switch on + a league pick: an automatic PROFIT sale's retry offer within that tolerance of the bar goes through; one beyond it is refused as ever
#  C  fail closed: no pick, other league, stale refresh, unreadable switch, junk
#  D  never for a tap, a loss cut, a one-try sale, Flexible's verdict, a held Kalshi restriction, or a failed cost floor
#  E  the league-day budget; a broken helper cannot change the round
#  F  refresh: per league only (never "all"), the smallest qualifying tolerance, switch off = no read, throttled, stale lapses
#  G  wiring: one call site, the switch is registered everywhere, the block has no network, no order, no sleep; mutants
import os, time, tempfile, importlib.util, inspect, random
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
ok = lambda n, c: print(("PASS " if c else "FAIL ") + n)
spec = importlib.util.spec_from_file_location("E", "wahome/engine.py"); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
E.store_open(os.path.join(tempfile.mkdtemp(), "h.db")); E.HERE = tempfile.mkdtemp()
ENG = open("wahome/engine.py", encoding="utf-8").read()
T = "KXMVECROSS-26NOV19AAA"
LG = E._rfo_league(T)
NOW = time.time()
ok("default is off", importlib.util.module_from_spec(spec) is not None and E.CFG.get("refused_tol_live") is False)

state = {"asks": 0, "accepts": 0, "offer": 8.9}
def fake_offer(t, frac=1.0):
    state["asks"] += 1
    return {"offer": state["offer"], "contracts": 10, "frac": 1.0, "rfq": "r2", "quote": "q2", "ticker": t}
def fake_accept(o, ticker=None):
    state["accepts"] += 1
    E.ACCEPT_ERR[ticker or ""] = "quote expired"
    return "cancelled"
E.get_cash_offer = fake_offer; E.accept_once = fake_accept
E.flex_on = lambda: False
E._cash_pause = lambda *a, **k: None
E.cash_gap = lambda: 0
E.trading_paused = lambda: False
E.can_trade = lambda: True
E.resting_sells = lambda: {}
E.restriction_holding = lambda scope="buy": None
E.fetch_account = lambda **k: ([{"ticker": T, "status": "pending", "pays": 10}], None)
E.CFG["auto_sell"] = True
real_note = E.rfo_note
E.rfo_note = lambda *a, **k: None
E.flex_fallback_bar = lambda *a, **k: 9.0          # a loss cut keeps the usual share of its first offer; pin it so the cut case really tests the rule
first = {"offer": 9.5, "contracts": 10, "frac": 1.0, "rfq": "r1", "quote": "q1", "ticker": T}
h = {"cost": 6.0, "pays": 10, "p": 0.80, "label": "test combo"}

def setup(on=True, pick=None, age=60.0):
    E.CFG["refused_tol_live"] = on
    E.shared_flag = lambda key, default=True, strict=False: bool(E.CFG.get(key, default))
    E.RTL.update(at=NOW - age, pick={LG: 0.04} if pick is None else pick, total={}, noted=0.0, seen={}, day_max=2)
    try: os.remove(E._rtl_budget_file())
    except OSError: pass

def run(auto=True, cutting=False, cost_floor=6.0, offer=None, one=False):
    state.update(asks=0, accepts=0)
    if offer is not None:
        state["offer"] = offer
    E._CASH_CTX.auto, E._CASH_CTX.line, E._CASH_CTX.cost_floor, E._CASH_CTX.cutting = auto, 9.0, cost_floor, cutting
    E._CASH_CTX.one = one; E._CASH_CTX.first_offer = None
    E.MINE["cash"][T] = first
    try:
        msg = E._accept_with_retries(T, first, h, "lbl", 1.0, 9.5)
    finally:
        E._CASH_CTX.auto, E._CASH_CTX.line, E._CASH_CTX.cost_floor, E._CASH_CTX.cutting, E._CASH_CTX.one = False, None, None, False, False
    info = dict(E.CASH_LAST.get(T) or {})
    return msg, info, (state["asks"], state["accepts"])

refused = lambda r: r[1].get("stop") == "offer too low" and r[2][1] == 1
taken = lambda r: r[1].get("stop") != "offer too low" and r[1].get("tolerance") and r[2][1] >= 2

# A
setup(on=False)
r = run(offer=8.9)
ok("A off: 1.1% under the bar is refused exactly as in Stage 1", refused(r) and "tolerance" not in r[1])
base = run(offer=8.9)
E.RTL["pick"] = {}
ok("A off: the same round with no pick at all", run(offer=8.9)[0] == base[0])

# B
setup()
r = run(offer=8.9)
ok("B on, league at 4%: 1.1% under is taken (tolerance noted)", taken(r) and r[1]["tolerance"] == 0.04)
setup(); r = run(offer=8.65)
ok("B 3.9% under: taken", taken(r))
setup(); r = run(offer=8.6)
ok("B 4.4% under: beyond the league's 4%, refused", refused(r))
setup(pick={LG: 0.02}); r = run(offer=8.7)
ok("B league at 2%: 3.3% under refused (never the next tolerance up)", refused(r))
setup(); r = run(offer=9.2)
ok("B an offer already over the bar never reaches the tolerance", r[1].get("tolerance") is None)

# C
setup(pick={"nba": 0.08}); ok("C another league's pick is not borrowed", refused(run(offer=8.9)))
setup(pick={}); ok("C no pick: refused", refused(run(offer=8.9)))
setup(age=7 * 3600); ok("C stale refresh (over 6 hours): refused", refused(run(offer=8.9)))
setup(); E.shared_flag = lambda *a, **k: 1 / 0; ok("C unreadable switch: refused", refused(run(offer=8.9)))
setup(pick={LG: "junk"}); ok("C junk pick: refused", refused(run(offer=8.9)))
setup(pick={LG: 0.5}); ok("C a tolerance above 8% is never taken, even if memory said so", refused(run(offer=7.0)) or run(offer=7.0)[1].get("tolerance") is None)

# D
setup(); ok("D a tap", refused(run(auto=False, offer=8.9)))
setup(); ok("D a loss cut", refused(run(cutting=True, offer=8.9)))
setup(); ok("D a one-try sale", run(one=True, offer=8.9)[1].get("tolerance") is None)
setup(); E.restriction_holding = lambda scope="buy": {"holding": True} if scope == "sell" else None
ok("D Kalshi's sale restriction holding", refused(run(offer=8.9)))
E.restriction_holding = lambda scope="buy": None
setup(); ok("D a failed cost floor (net under the floor)", refused(run(offer=8.9, cost_floor=8.95)))
setup(); ok("D no cost floor set", refused(run(offer=8.9, cost_floor=None)))
setup(); E.flex_on = lambda: True
E.flex_decide = lambda *a, **k: {"mode": "flex", "ok": False, "why": "wait"}
ok("D Flexible's own verdict stands", run(offer=8.9)[1].get("tolerance") is None)
E.flex_on = lambda: False
setup(); E.trading_paused = lambda: True
ok("D Pause still stops the round", run(offer=8.9)[1].get("stop") in ("paused", "offer too low") and run(offer=8.9)[2][1] <= 1)
E.trading_paused = lambda: False

# E
setup()
res = [E.rtl_take(T + str(k), {"offer": 8.9}, 9.0, 6.0, 8.9, False, NOW, sale=1.0) for k in range(4)]
ok("E two tolerated sales per league per day, then refuse", res == [0.04, 0.04, None, None] and E.RTL["total"][LG] == 2)
ok("E one sale's later tries count once", E.rtl_take(T + "0", {"offer": 8.9}, 9.0, 6.0, 8.9, False, NOW + 30, sale=1.0) == 0.04 and E.RTL["total"][LG] == 2)
ok("E a NEW sale of the same ticker a moment later checks the count again", E.rtl_take(T + "0", {"offer": 8.9}, 9.0, 6.0, 8.9, False, NOW + 40, sale=2.0) is None)
E.RTL["seen"].clear(); E.RTL["total"].clear()
ok("E the count survives a restart (it is on disk)", E.rtl_take(T + "9", {"offer": 8.9}, 9.0, 6.0, 8.9, False, NOW, sale=3.0) is None)
import json
tom = NOW + 86400
E.RTL["at"] = tom - 60
ok("E a new day starts a new count", E.rtl_take(T, {"offer": 8.9}, 9.0, 6.0, 8.9, False, tom, sale=4.0) == 0.04 and json.load(open(E._rtl_budget_file()))["n"][LG] == 1)
for junk in ("{not json", "[]", json.dumps({"day": "x", "n": []}), json.dumps({"day": E._panel_day(tom), "n": {LG: "a"}})):
    open(E._rtl_budget_file(), "w").write(junk); E.RTL["seen"].clear()
    ok("E an unreadable budget file means the brake is spent: " + junk[:12], E.rtl_take(T, {"offer": 8.9}, 9.0, 6.0, 8.9, False, tom, sale=5.0) is None)
setup(); E.RTL["seen"].clear()
real_sj = E.save_json; E.save_json = lambda *a, **k: (_ for _ in ()).throw(OSError("disk"))
ok("E a failed write of the count refuses", E.rtl_take(T, {"offer": 8.9}, 9.0, 6.0, 8.9, False, NOW, sale=6.0) is None); E.save_json = real_sj
setup(); E.RFO_BUF["rows"].clear(); E.RFO_BUF["seen"].clear(); E.rfo_note = real_note
E.RFO["on"] = True; E.restriction_holding = lambda scope="buy": None
run(cutting=True, offer=8.9); q = E.RFO_BUF["rows"][-1] if E.RFO_BUF["rows"] else None
ok("E a loss-cut row is recorded but never scored for a tolerance (would_* all 0)", q is not None and q["purpose"] == "cut a loss" and (q["would_2"], q["would_4"], q["would_8"]) == (0, 0, 0))
E.RFO_BUF["rows"].clear(); E.RFO_BUF["seen"].clear(); setup()
r = run(offer=8.9)
ok("E a tolerated sale leaves a row (evidence keeps flowing), marked a profit sale", taken(r) and E.RFO_BUF["rows"] and E.RFO_BUF["rows"][-1]["purpose"] == "take a profit")
ok("E the tolerated row carries tolerated=1 (a sale, not a refusal)", E.RFO_BUF["rows"][-1].get("tolerated") == 1)
E.RFO_BUF["rows"].clear(); E.RFO_BUF["seen"].clear(); setup(); r = run(offer=8.5)
ok("E a plain refusal carries tolerated=0", refused(r) and E.RFO_BUF["rows"] and E.RFO_BUF["rows"][-1].get("tolerated") == 0)
E.rfo_note = lambda *a, **k: None
setup(); real = E.rfo_would; E.rfo_would = lambda *a, **k: 1 / 0
ok("E a broken rule: refuse, no raise", refused(run(offer=8.9))); E.rfo_would = real
setup(); real = E._rfo_league; E._rfo_league = lambda t: 1 / 0
ok("E a broken league lookup: refuse, no raise", refused(run(offer=8.9))); E._rfo_league = real


def mutant(fn, old, new):
    s = inspect.getsource(fn); assert old in s, old
    ns = dict(E.__dict__); exec(s.replace(old, new), ns); return ns[fn.__name__]

# E2 two processes at once: the count must not come up short
import threading
def race():
    try: os.remove(E._rtl_budget_file())
    except OSError: pass
    real_sj = E.save_json
    E.save_json = lambda *a, **k: (time.sleep(0.05), real_sj(*a, **k))[1]      # widen the read-modify-write window
    E.RTL["day_max"] = 2; res = []
    th = [threading.Thread(target=lambda: res.append(E._rtl_budget_spend(LG, "2026-01-01"))) for _ in range(6)]
    [t_.start() for t_ in th]; [t_.join() for t_ in th]
    E.save_json = real_sj
    return sum(res)
ok("E2 six interleaved callers (as separate processes would be) spend exactly the daily count", race() == 2)
ok("E2 the budget read-modify-write sits under file_lock", "with file_lock(path)" in inspect.getsource(E._rtl_budget_spend))
ml = mutant(E._rtl_budget_spend, "with file_lock(path):", "if True:")
E._rtl_budget_spend, keep = ml, E._rtl_budget_spend
ok("E2 mutant caught: file_lock removed (the count comes up short)", race() > 2)
E._rtl_budget_spend = keep
real_fl = E.file_lock
class BadLock:
    def __init__(s, p): pass
    def __enter__(s): raise OSError("no lock")
    def __exit__(s, *a): return False
E.file_lock = BadLock
ok("E2 a lock that cannot be taken means the brake is spent", E._rtl_budget_spend(LG, "2026-01-01") is False); E.file_lock = real_fl
ok("E2 the day is the panel day (4 a.m. Pacific), not the machine's midnight", "_panel_day(now)" in inspect.getsource(E.rtl_take) and "localtime" not in inspect.getsource(E.rtl_take))

# F
E.RTL.update(at=0.0, pick={}, total={}, noted=0.0)
rng = random.Random(7)
def row(i, lg, l30, w=(1, 1, 1), purpose="take a profit"):
    return (1000.0 + i, lg, 0.8, l30, w[0], w[1], w[2], purpose)
E.store_x("drop table if exists refused_offer")
E.store_x("create table refused_offer(id integer primary key autoincrement, ts real, ticker text, league text, offer_share real, l30 real, would_2 integer, would_4 integer, would_8 integer, purpose text, tolerated integer)")
def fill(rows):
    E.store_x("delete from refused_offer")
    for ts, lg, sh, l30, a, b, c, pu in rows:
        E.store_x("insert into refused_offer(ts, ticker, league, offer_share, l30, would_2, would_4, would_8, purpose) values(?,?,?,?,?,?,?,?,?)", (ts, "x%d" % ts, lg, sh, l30, a, b, c, pu))
fill([row(i, "nfl", 0.85 + (0.01 if i % 2 else -0.01), (0, 1, 1)) for i in range(40)] + [row(100 + i, "nba", 0.95, (1, 1, 1)) for i in range(5)])
setup(on=False); E.RTL.update(at=0.0, pick={})
E.rtl_refresh(NOW)
ok("F switch off: no read, nothing copied", E.RTL["pick"] == {} and E.RTL["at"] == 0.0)
setup(); E.RTL.update(at=0.0, pick={})
E.rtl_refresh(NOW)
ok("F on: nfl picks its smallest qualifying tolerance (4%); thin nba and the 'all' row pick nothing", E.RTL["pick"] == {"nfl": 0.04} and E.RTL["at"] == NOW)
E.rtl_refresh(NOW + 30)
ok("F throttled to every 10 minutes", E.RTL["at"] == NOW)
fill([row(i, "nfl", 1.2, (1, 1, 1)) for i in range(40)])
E.rtl_refresh(NOW + 700)
ok("F evidence turns (later offers improved): the pick lapses at the next refresh", E.RTL["pick"] == {})
real = E.store_rows; E.store_rows = lambda *a, **k: 1 / 0
E.RTL["pick"] = {"nfl": 0.04}; E.rtl_refresh(NOW + 5000); E.store_rows = real
ok("F a failed read keeps the old copy to go stale, never raises", E.RTL["pick"] == {"nfl": 0.04} and E.RTL["at"] == NOW + 700)
good = [row(i, "nfl", 0.85 + (0.01 if i % 2 else -0.01), (0, 1, 1)) for i in range(40)]
fill([row(i, "nfl", 0.85 + (0.01 if i % 2 else -0.01), (0, 1, 1), "cut a loss") for i in range(40)] + [row(200 + i, "nfl", 0.85, (1, 1, 1), "tap") for i in range(40)])
E.RTL.update(at=0.0, pick={}); E.rtl_refresh(NOW + 9000)
ok("F loss-cut and tap rows alone would qualify the league on the gate, yet earn NO profit-sale tolerance",
   E.refused_tol_pick(E.refused_tol_gate_rows([dict(zip(("ts", "league", "offer_share", "l30", "would_2", "would_4", "would_8", "purpose"), x)) for x in
   [row(i, "nfl", 0.85 + (0.01 if i % 2 else -0.01), (0, 1, 1), "cut a loss") for i in range(40)]])).get("nfl") == 0.04 and E.RTL["pick"] == {})
fill(good + [row(100 + i, "nfl", 1.5, (1, 1, 1), "cut a loss") for i in range(60)])
E.RTL.update(at=0.0, pick={}); E.rtl_refresh(NOW + 9000)
ok("F cut rows that would hurt do not block a profit record either", E.RTL["pick"] == {"nfl": 0.04})
fill([row(i, "nfl", 0.85 + (0.01 if i % 2 else -0.01), (0, 1, 1), "cut a loss") for i in range(40)])
real_rows = E.store_rows; E.store_rows = lambda q, a=(): real_rows(q.replace(" where purpose = ? and", " where"), ())
mf = mutant(E.rtl_refresh, 'if r.get("purpose") == RTL_PROFIT and', 'if True and')
E.RTL.update(at=0.0, pick={}); setup(); E.RTL.update(at=0.0, pick={}); mf(NOW + 9000)
ok("F mutant caught: the purpose filter dropped (cut rows would then earn a pick)", E.RTL["pick"] == {"nfl": 0.04}); E.store_rows = real_rows
E.RTL.update(at=0.0, pick={})
src = inspect.getsource(E.rtl_refresh)
ok("F per league only: 'all' is dropped", '!= "all"' in src)
# F2 tolerated sales are recorded but never evidence
fill([row(i, "nfl", 0.85 + (0.01 if i % 2 else -0.01), (0, 1, 1)) for i in range(40)])
E.store_x("update refused_offer set tolerated = 1")
E.RTL.update(at=0.0, pick={}); E.rtl_refresh(NOW + 9000)
ok("F2 profit rows that would qualify the league, all marked tolerated, earn NO tolerance", E.RTL["pick"] == {})
fill([row(i, "nfl", 0.85 + (0.01 if i % 2 else -0.01), (0, 1, 1)) for i in range(40)])
E.store_x("update refused_offer set tolerated = 0")
E.RTL.update(at=0.0, pick={}); E.rtl_refresh(NOW + 9000)
ok("F2 the same rows unmarked do qualify (control)", E.RTL["pick"] == {"nfl": 0.04})
E.store_x("update refused_offer set tolerated = 1")
real_rows = E.store_rows; E.store_rows = lambda q, a=(): real_rows(q.replace(" and coalesce(tolerated, 0) = 0", ""), a)
mt = mutant(E.rtl_refresh, ' and not r.get("tolerated")]', ']')
E.RTL.update(at=0.0, pick={}); setup(); E.RTL.update(at=0.0, pick={}); mt(NOW + 9000)
ok("F2 mutant caught: tolerated filter dropped (the gate would feed on its own sales)", E.RTL["pick"] == {"nfl": 0.04}); E.store_rows = real_rows
E.RTL.update(at=0.0, pick={})
ok("F2 the hourly note leaves tolerated rows out too", "coalesce(tolerated, 0) = 0" in inspect.getsource(E.rfo_gate_note))

# G
i = ENG.index("# ---- (#179) refused-offer tolerance, STAGE 2"); j = ENG.index("def _lcs_held_late_combo")
blk = ENG[i:j]
ok("G the block has no network, order, sleep or database write", all(w_ not in blk for w_ in ("requests.", "urllib", "sleep(", "store_x", "place_order", "create_order", "accept_once", "kalshi_req")))
ok("G one call site, inside _accept_with_retries", ENG.count("rtl_take(") == 2 and "rtl_take(" in inspect.getsource(E._accept_with_retries))
ok("G the `low = ...` line is unchanged", "low = (o[\"offer\"] < bar or (floor is not None and net_ < floor - 0.005)) if fx is None else not fx[\"ok\"]" in ENG)
ok("G registered in the shared keys and both watcher lists", ENG.count('"slate_manage_live", "refused_tol_live"') == 2)
w = open(os.path.join(os.environ.get("REPO") or os.path.abspath("../.."), "watcher", "combo_watcher.py"), encoding="utf-8").read()
ok("G watcher lists carry the key", w.count('"slate_manage_live", "refused_tol_live"') == 2)
ok("G refresh is called from rfo_tick", "rtl_refresh(now)" in inspect.getsource(E.rfo_tick))
def battery(fn):
    E.rtl_take = fn
    out = []
    setup(); out.append(refused(run(cutting=True, offer=8.9)))
    setup(on=False); out.append(refused(run(offer=8.9)))
    setup(); E.RTL["day_max"] = 0; out.append(refused(run(offer=8.9)))
    setup(); E.restriction_holding = lambda scope="buy": {"holding": True}; out.append(refused(run(offer=8.9))); E.restriction_holding = lambda scope="buy": None
    setup(age=7 * 3600); out.append(refused(run(offer=8.9)))
    setup(pick={}); out.append(refused(run(offer=8.9)))
    setup(); out.append(refused(run(offer=8.9, cost_floor=None)))
    return all(out)
orig = E.rtl_take
ok("G battery passes on the real rule", battery(orig))
for name, (a, b) in {"switch ignored": ("if rtl_on() is not True or one", "if one"),
                     "cut allowed": ('or getattr(_CASH_CTX, "cutting", False)', ""),
                     "no budget": ('>= RTL["day_max"]', ">= 10 ** 9"),
                     "restriction ignored": ('bool(restriction_holding("sell"))', "False"),
                     "stale ok": ("or not 0 <= now - RTL[\"at\"] <= RTL[\"ttl\"]", ""),
                     "league borrowed": ("RTL[\"pick\"].get(lg)", "next(iter(RTL[\"pick\"].values()), None)"),
                     "no cost floor needed": ("or floor is None ", "")}.items():
    try:
        killed = not battery(mutant(orig, a, b))
    except Exception:
        killed = True
    ok("G mutant caught: " + name, killed)
E.rtl_take = orig
