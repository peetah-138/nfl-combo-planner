# CHECK: group=engine
# (issue 179, Stage 2, MONEY; evidence-driven per league, kill switch `refused_tol_off`) Refused-offer tolerance goes live in the most conservative reading:
#  A  kill switch set = the Stage 1 round, byte for byte (stop 'offer too low', one ask, one accept at most)
#  B  kill switch clear + a league pick: an automatic PROFIT sale's retry offer within that tolerance of the bar goes through; one beyond it is refused as ever
#  C  fail closed: no pick, other league, stale refresh, unreadable settings, junk
#  D  never for a tap, a loss cut, a one-try sale, Flexible's verdict, a held Kalshi restriction, or a failed cost floor
#  E  the league-day budget; a broken helper cannot change the round
#  F  refresh: per league only (never "all"), the smallest qualifying tolerance, kill switch = no read, throttled, stale lapses
#  H  the back-down: tolerated sales that slipped (or cannot be audited) withdraw that league's tolerance; the kill switch's own readings
#  J  post-193 redesign: pooled evidence + shrinkage, a combo judged on ALL its legs (min), a small exploration slice, the audited allowance (grows, shrinks, withdraws)
#  G  wiring: one call site, the switch is registered everywhere, the block has no network, no order, no sleep; mutants
import os, time, tempfile, importlib.util, inspect, random, json
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
ok = lambda n, c: print(("PASS " if c else "FAIL ") + n)
spec = importlib.util.spec_from_file_location("E", "wahome/engine.py"); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
E.store_open(os.path.join(tempfile.mkdtemp(), "h.db")); E.HERE = tempfile.mkdtemp()
ENG = open("wahome/engine.py", encoding="utf-8").read()
T = "KXMVECROSS-26NOV19AAA"
NFL_LEG, NBA_LEG = "KXNFLGAME-26NOV19AAA-X", "KXNBAGAME-26NOV19BBB-Y"
def hold(*toks, tk=T):
    E.MINE.setdefault("hold", {})[tk] = {"need": [((None, x), None) for x in toks]}
for tk_ in [T] + [T + str(k_) for k_ in range(12)]:
    hold(NFL_LEG, tk=tk_)
LG = E.league_key(NFL_LEG)
NOW = time.time()
E.MAIN_SAVED = os.path.join(tempfile.mkdtemp(), "main_settings.json")      # no shared settings file: the saved default applies
ok("the fixture's leg is real leagues (nfl, nba)", LG == "nfl" and E.league_key(NBA_LEG) == "nba")
ok("default: kill switch NOT set (evidence-driven, no opt-in)", E.CFG.get("refused_tol_off") is False and E.rtl_on() is True)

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
    E.CFG["refused_tol_off"] = not on
    E.MAIN_SAVED = os.path.join(tempfile.mkdtemp(), "main_settings.json")
    E.RTL.update(at=NOW - age, pick={LG: 0.04} if pick is None else pick, pool=None, none=set(), allow={}, total={}, noted=0.0, seen={}, out={}, explore=0.0, xtotal=0, audited=True)
    for tk_ in [T] + [T + str(k_) for k_ in range(12)]:
        hold(NFL_LEG, tk=tk_)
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
for junk in ("{not json", "[]", ""):
    setup(); open(E.MAIN_SAVED, "w").write(junk)
    ok("C unreadable settings file (%r): refused, closed" % junk, E.rtl_on() is None and refused(run(offer=8.9)))
setup(); open(E.MAIN_SAVED, "w").write(json.dumps({"refused_tol_off": True}))
ok("C explicit kill switch in the shared settings wins over the default", E.rtl_on() is False and refused(run(offer=8.9)))
for v in ("true", 1, "junk", None, [], "yes"):
    setup(); open(E.MAIN_SAVED, "w").write(json.dumps({"refused_tol_off": v}))
    ok("C a kill-switch value that is not a clean 'off' (%r) kills it" % (v,), E.rtl_on() is False and refused(run(offer=8.9)))
for v in (False, "false", 0):
    setup(); open(E.MAIN_SAVED, "w").write(json.dumps({"refused_tol_off": v}))
    ok("C a clean not-killed value (%r) leaves the evidence in charge" % (v,), E.rtl_on() is True and taken(run(offer=8.9)))
setup(); open(E.MAIN_SAVED, "w").write(json.dumps({"refused_tol_live": False, "other": 1}))
ok("C the old saved refused_tol_live=false (every install that ever saved settings) is NOT a kill switch", E.rtl_on() is True)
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
ok("E allowance floor: two tolerated sales per league per day while nothing is audited, then refuse", res == [0.04, 0.04, None, None] and E.RTL["total"][LG] == 2)
ok("E one sale's later tries count once", E.rtl_take(T + "0", {"offer": 8.9}, 9.0, 6.0, 8.9, False, NOW + 30, sale=1.0) == 0.04 and E.RTL["total"][LG] == 2)
ok("E a NEW sale of the same ticker a moment later checks the count again", E.rtl_take(T + "0", {"offer": 8.9}, 9.0, 6.0, 8.9, False, NOW + 40, sale=2.0) is None)
E.RTL["seen"].clear(); E.RTL["total"].clear()
ok("E the count survives a restart (it is on disk)", E.rtl_take(T + "9", {"offer": 8.9}, 9.0, 6.0, 8.9, False, NOW, sale=3.0) is None)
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
setup(); real = E._rtl_leagues; E._rtl_leagues = lambda t: 1 / 0
ok("E a broken league lookup: refuse, no raise", refused(run(offer=8.9))); E._rtl_leagues = real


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
    res = []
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
E.RTL.update(at=0.0, pick={}, total={}, noted=0.0, out={})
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
ok("F on: nfl picks its smallest qualifying tolerance (4%); thin nba BORROWS the pooled 4% (shrunk, its own 5 rows agree); 'all' is never a league", E.RTL["pick"] == {"nfl": 0.04, "nba": 0.04} and E.RTL["pool"] == 0.04 and E.RTL["at"] == NOW)
E.rtl_refresh(NOW + 30)
ok("F throttled to every 10 minutes", E.RTL["at"] == NOW)
fill([row(i, "nfl", 1.2, (1, 1, 1)) for i in range(40)])
E.rtl_refresh(NOW + 700)
ok("F evidence turns (later offers improved): the pick lapses at the next refresh", E.RTL["pick"] == {} and E.RTL["pool"] is None and "nfl" in E.RTL["none"])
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
# F2 tolerated sales are recorded but never evidence (the back-down audit is stubbed out here: it has its own section H)
real_audit, real_aa = E.rtl_audit, E.rtl_allow_audit; E.rtl_audit = lambda now: {}; E.rtl_allow_audit = lambda now, out: {}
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
E.rtl_audit, E.rtl_allow_audit = real_audit, real_aa
ok("F2 the hourly note leaves tolerated rows out too", "coalesce(tolerated, 0) = 0" in inspect.getsource(E.rfo_gate_note))

# H the back-down (tolerated sales that slipped, or cannot be audited, withdraw that league's tolerance)
E.store_x("create table if not exists combo_post_sale(ts real, combo text, q real, lost integer, legs text)")
E.store_x("create table if not exists bets(combo text primary key, status text)")
good = [row(i, "nfl", 0.85 + (0.01 if i % 2 else -0.01), (0, 1, 1)) for i in range(40)]
RN = NOW + 9000
def tolerated(n, drift, age=4000, post=True, lg="nfl", start=0):
    """n tolerated profit sales; the combo's chance moves by `drift` (a fraction of itself) in the 30 minutes after the sale."""
    for i in range(start, start + n):
        ts = RN - age - i * 50
        E.store_x("insert into refused_offer(ts, ticker, league, offer_share, purpose, tolerated) values(?,?,?,?,?,1)", (ts, "tt%d" % i, lg, 0.9, "take a profit"))
        if post:
            E.store_x("insert into combo_post_sale(ts, combo, q, lost) values(?,?,?,0)", (ts + 60, "tt%d" % i, 0.5))
            E.store_x("insert into combo_post_sale(ts, combo, q, lost) values(?,?,?,0)", (ts + 1790, "tt%d" % i, 0.5 * (1 + drift)))
def reset(rows=None):
    fill(rows if rows is not None else good); E.store_x("delete from combo_post_sale"); setup(); E.RTL.update(at=0.0, pick={}, out={})
def refresh(): E.RTL.update(at=0.0); E.rtl_refresh(RN)
reset(); refresh()
ok("H control: no tolerated sales yet, nfl keeps its 4%", E.RTL["pick"] == {"nfl": 0.04} and E.RTL["out"] == {})
reset(); tolerated(5, -0.05); refresh()
ok("H control: 5 tolerated sales that did well (chance fell after) keep the tolerance", E.RTL["pick"] == {"nfl": 0.04} and E.RTL["out"] == {})
reset(); tolerated(5, 0.05); refresh()
ok("H 5 tolerated sales whose combo then got better (slippage negative): nfl withdrawn", E.RTL["pick"] == {} and "nfl" in E.RTL["out"])
ok("H ...and rtl_take refuses even if the pick were somehow left in memory", (E.RTL["pick"].update({LG: 0.04}) or True) and E.rtl_take(T, {"offer": 8.9}, 9.0, 6.0, 8.9, False, NOW, sale=77.0) is None)
reset(); tolerated(4, 0.05); refresh()
ok("H only 4 scored sales: not enough to withdraw", E.RTL["pick"] == {"nfl": 0.04})
reset(); tolerated(2, 0.05); tolerated(3, -0.05, start=2); refresh()
ok("H 5 sales netting positive (2 slipped 5%, 3 gained 5%) keep it: the sum decides", E.RTL["pick"] == {"nfl": 0.04})
reset(); tolerated(3, 0.05); tolerated(2, -0.05, start=3); refresh()
ok("H 5 sales netting negative (3 slipped 5%, 2 gained 5%) withdraw it", E.RTL["pick"] == {} and "nfl" in E.RTL["out"])
reset(); tolerated(6, 0.0, post=False); refresh()
ok("H 6 tolerated sales with no post-sale record cannot be audited: withdrawn (closed)", E.RTL["pick"] == {} and "nfl" in E.RTL["out"])
reset(); tolerated(1, 0.0, post=False); refresh()
ok("H ONE aged tolerated sale with no post-sale record: withdrawn (closed, no count to wait for)", E.RTL["pick"] == {} and "nfl" in E.RTL["out"])
reset(); tolerated(5, -0.05); tolerated(1, 0.0, post=False, start=5); refresh()
ok("H 5 good sales and ONE unscored one: still withdrawn", E.RTL["pick"] == {} and "nfl" in E.RTL["out"])
reset(); tolerated(1, 0.0, post=False); E.store_x("insert into bets(combo, status) values('tt0','pending')"); refresh()
ok("H a tolerated offer whose combo is still pending was never sold: not judged", E.RTL["pick"] == {"nfl": 0.04} and E.RTL["out"] == {})
E.store_x("delete from bets")
reset(); tolerated(1, -0.05); json.dump({"day": "x", "n": {}, "sales": [["nfl", RN - 4000, "ghost"]]}, open(E._rtl_budget_file(), "w")); refresh()
ok("H a sale in the budget file with NO tolerated row (record missing): withdrawn", E.RTL["pick"] == {} and "nfl" in E.RTL["out"])
reset(); tolerated(1, -0.05); json.dump({"day": "x", "n": {}, "sales": [["nfl", RN - 4000 - 0 * 50, "tt0"]]}, open(E._rtl_budget_file(), "w")); refresh()
ok("H a sale in the budget file that has its row and a good record: kept", E.RTL["pick"] == {"nfl": 0.04})
reset(); tolerated(1, -0.05); json.dump({"day": "x", "n": {}, "sales": [["nfl", RN - 100, "ghost"]]}, open(E._rtl_budget_file(), "w")); refresh()
ok("H a recent sale (window still open) with no row yet: not judged", E.RTL["pick"] == {"nfl": 0.04})
reset(); open(E._rtl_budget_file(), "w").write("{broken"); tolerated(1, -0.05); refresh()
ok("H an unreadable budget file: cannot audit, no tolerance", E.RTL["pick"] == {})
reset(); tolerated(6, 0.05, age=600); refresh()
ok("H sales whose 30-minute window has not closed are not judged yet", E.RTL["pick"] == {"nfl": 0.04})
reset(); tolerated(5, 0.05, lg="nba"); refresh()
ok("H another league's slippage does not withdraw nfl", E.RTL["pick"] == {"nfl": 0.04} and "nba" in E.RTL["out"])
reset(); tolerated(5, 0.05); E.RTL.update(at=0.0, pick={"nfl": 0.04}); real_s = E.store_rows_strict
E.store_rows_strict = lambda *a, **k: 1 / 0; refresh(); E.store_rows_strict = real_s
ok("H an unreadable tolerated-sales record clears the pick (cannot audit, no tolerance), never raises", E.RTL["pick"] == {})
ok("H lost combo after the sale = chance 0 = a good sale", E.rtl_slip_gain([{"ts": 1010.0, "q": 0.6, "lost": 0}, {"ts": 2800.0, "q": 0.9, "lost": 1}], 1000.0) == 1.0)
ok("H gain sign: chance 0.5 to 0.55 = -0.10", abs(E.rtl_slip_gain([{"ts": 1010.0, "q": 0.5, "lost": 0}, {"ts": 2800.0, "q": 0.55, "lost": 0}], 1000.0) + 0.1) < 1e-9)
ok("H no start row near the sale: not scored", E.rtl_slip_gain([{"ts": 1900.0, "q": 0.5, "lost": 0}, {"ts": 2800.0, "q": 0.55, "lost": 0}], 1000.0) is None)
ok("H record stops at 10 minutes: not scored", E.rtl_slip_gain([{"ts": 1010.0, "q": 0.5, "lost": 0}, {"ts": 1600.0, "q": 0.55, "lost": 0}], 1000.0) is None)
ok("H junk chance: not scored", E.rtl_slip_gain([{"ts": 1010.0, "q": "x", "lost": 0}, {"ts": 2800.0, "q": 0.55, "lost": 0}], 1000.0) is None
   and E.rtl_slip_gain([{"ts": 1010.0, "q": 0.0, "lost": 0}, {"ts": 2800.0, "q": 0.55, "lost": 0}], 1000.0) is None)
real_w = E.rtl_withdrawn
for name, (a, b) in {"back-down skipped": ('len(gains) >= RTL["slip_min_n"] and sum(gains) < -KNOB_EPS', "False"),
                     "slippage sign flipped": ("sum(gains) < -KNOB_EPS", "sum(gains) > KNOB_EPS"),
                     "unauditable ignored": ('if len(gains) < len(gs):', "if False:"),
                     "missing record ignored": ('and not any(r.get("ticker") == tk', "and any(r.get('ticker') == tk"),
                     "still-held offer judged": ('and r.get("ticker") not in held]', "]"),
                     "unclosed windows judged": ('RTL["audit_wait"] <= now - float(r["ts"])', "0 <= now - float(r[\"ts\"])"),
                     "old sales never age out": ('<= RTL["audit_days"] * 86400.0 and', "and")}.items():
    real_ar = E._rtl_aged_rows
    E._rtl_aged_rows = mutant(real_ar, a, b) if a in inspect.getsource(real_ar) else real_ar
    E.rtl_withdrawn = mutant(real_w, a, b) if a in inspect.getsource(real_w) else real_w      # (mutated after the helper: its copy of the globals must hold the mutated helper)
    killed = []
    reset(); tolerated(5, 0.05); refresh(); killed.append(E.RTL["pick"] != {})
    reset(); tolerated(6, 0.0, post=False); refresh(); killed.append(E.RTL["pick"] != {})
    reset(); tolerated(1, -0.05); json.dump({"day": "x", "n": {}, "sales": [["nfl", RN - 4000, "ghost"]]}, open(E._rtl_budget_file(), "w")); refresh(); killed.append(E.RTL["pick"] != {})
    reset(); tolerated(1, 0.0, post=False); E.store_x("insert into bets(combo, status) values('tt0','pending')"); refresh(); killed.append(E.RTL["pick"] == {}); E.store_x("delete from bets")
    reset(); tolerated(6, 0.05, age=600); refresh(); killed.append(E.RTL["pick"] == {})
    reset(); tolerated(5, 0.05, age=15 * 86400); refresh(); killed.append(E.RTL["pick"] == {})
    ok("H mutant caught: " + name, any(killed))
    E._rtl_aged_rows = real_ar
E.rtl_withdrawn = real_w
reset(); tolerated(5, 0.05); E.store_rows_strict = lambda *a, **k: 1 / 0
mr = mutant(real_r := E.rtl_refresh, "            if out is None or allow is None:", "            if False:")
E.RTL.update(at=0.0, pick={"nfl": 0.04}); mr(RN); kept = E.RTL["pick"] != {}
E.store_rows_strict = real_s
ok("H mutant caught: a refresh that keeps the pick when the sales record is unreadable (the real one clears it)", kept)

# I end to end: a tolerated sale makes its OWN post-sale record through the real recorder (single or combo, loss cut off) and its own row
E.lcs_on = lambda: False
E._CASH_CTX.cutting = False
E.store_x("drop table refused_offer"); E.RFO_BUF["ddl"] = None; ok("I the real refused_offer table is in place", E._rfo_table())      # the engine's own schema, not this test's slim one
def fresh_i():
    reset(); E.PSE_TOL.clear(); E.PSE_STATE.update(cands=(0.0, frozenset()), n={}, first={}, at={}, done={})
    E.RFO_BUF["rows"].clear(); E.RFO_BUF["seen"].clear(); E.store_x("delete from refused_offer"); E.store_x("delete from combo_post_sale"); E.store_x("delete from bets")
    E.RTL.update(at=NOW, pick={LG: 0.04}, out={})
def view_i(q, tk=T):
    return {"combos": [{"group": "cashed", "t": tk, "legs": [{"ticker": tk, "side": "yes", "live": q, "res": ""}]}]}
def sale_i(note=real_note, flush=True, twice=True, forget_mem=False, tk=T):
    got = E.rtl_take(tk, {"offer": 8.9}, 9.0, 6.0, 8.9, False, NOW, sale=5.0)
    for _ in range(2 if twice else 1):
        note(tk, {"offer": 8.9, "contracts": 10}, 9.0, 6.0, 8.9, None, h, 0, {}, True, tolerated=True)
    if flush: E.rfo_flush()
    if forget_mem: E.PSE_TOL.clear(); E.PSE_STATE["cands"] = (0.0, frozenset())
    return got
def after_i(drift=-0.05, tk=T):
    rows = E.store_rows("select ts from refused_offer where tolerated = 1 order by ts")
    t0 = rows[0]["ts"] if rows else NOW
    w1 = E.pse_pass(view_i(0.5, tk), t0 + 60); w2 = E.pse_pass(view_i(0.5 * (1 + drift), tk), t0 + 1790)
    return rows, w1 + w2, t0
fresh_i(); got = sale_i(); rows, w, t0 = after_i()
ok("I the real path: tolerance taken, BOTH tolerated tries leave a row (no 120 s dedupe), the sale gets its own post-sale record, loss cut off", got == 0.04 and len(rows) == 2 and w == 2)
E.store_x("insert into bets(combo, status) values(?, 'cashed')", (T,))
ok("I ...and that record scores the sale from the real recorder's rows (audit keeps the league)", E.rtl_audit(t0 + 4000) == {} and E.rtl_slip_gain(E.store_rows("select ts, q, lost from combo_post_sale where combo=? order by ts", (T,)), t0) is not None)
fresh_i(); sale_i(); rows, w, t0 = after_i(0.05); E.store_x("insert into bets(combo, status) values(?, 'cashed')", (T,))
fresh_i(); sale_i(flush=False); rows, w, t0 = after_i(); ok("I a sale not yet flushed to the table is recorded too (memory candidate)", w == 2 and not rows)
fresh_i(); sale_i(forget_mem=True); rows, w, t0 = after_i(); ok("I after a restart (memory empty) the table's tolerated rows keep the bet a candidate", w == 2)
fresh_i(); E.pse_pass(view_i(0.5), NOW + 60); ok("I control: a cashed bet that was never tolerated is NOT recorded with the loss cut off", E.store_rows("select count(*) n from combo_post_sale")[0]["n"] == 0)
fresh_i(); sale_i(); E.lcs_on = lambda: True; E.PSE_STATE["cands"] = (0.0, frozenset()); rows, w, t0 = after_i(); E.lcs_on = lambda: False
ok("I with the loss cut on it records the same", w == 2)
fresh_i(); sale_i(); json.dump({"day": "x", "n": {}, "sales": [["nfl", t0 - 10, "ghost"]]}, open(E._rtl_budget_file(), "w")); rows, w, t0 = after_i()
for name, fn, args in (("recorder gated on the loss cut again", E.pse_pass, ('if ROLE_BACKUP or not STORE.get("db") or not view:', 'if ROLE_BACKUP or not STORE.get("db") or not view or not lcs_on():')),
                       ("tolerated rows not candidates after a restart", E._pse_cands, ("where tolerated = 1 and ts > ?", "where tolerated = 7 and ts > ?"))):
    E.__dict__[fn.__name__], keep_fn = mutant(fn, *args), fn
    fresh_i(); sale_i(forget_mem=("restart" in name or "after" in name)); rows, w, t0 = after_i()
    E.__dict__[fn.__name__] = keep_fn
    ok("I mutant caught: " + name, w == 0)
fresh_i(); sale_i(note=lambda *a, **k: None, flush=False); rows, w, t0 = after_i()
ok("I the sale alone (no row yet, nothing flushed) makes the bet a candidate", w == 2)
real_take = E.rtl_take; E.rtl_take = mutant(real_take, "            PSE_TOL[ticker] = now", "            pass")
fresh_i(); sale_i(note=lambda *a, **k: None, flush=False); rows, w, t0 = after_i(); E.rtl_take = real_take
ok("I mutant caught: the sale not remembered as a recording candidate", w == 0)
E.rfo_note = real_note
fresh_i(); sale_i(note=mutant(real_note, "if not tolerated:", "if True:")); rows = E.store_rows("select ts from refused_offer where tolerated = 1")
ok("I mutant caught: the 120 s dedupe applied to tolerated sales (second row lost)", len(rows) == 1)
E.rfo_note = lambda *a, **k: None
fresh_i(); sale_i(note=lambda *a, **k: None); rows, w, t0 = after_i()
ok("I a tolerated sale that wrote NO row is caught by the audit (budget file names it)", LG in (E.rtl_audit(NOW + 9000) or {}))

# H2 the report mirrors the engine's back-down
import sqlite3
spec_r = importlib.util.spec_from_file_location("R", os.path.join(os.environ["REPO"], "tools", "refused_offer_report.py")); R = importlib.util.module_from_spec(spec_r); spec_r.loader.exec_module(R)
for n_, d_, post_ in ((5, 0.05, True), (5, -0.05, True), (6, 0.0, False), (4, 0.05, True), (5, 0.0, False)):
    reset(); tolerated(n_, d_, post=post_)
    tol = E.store_rows("select ts, ticker, league, purpose from refused_offer where tolerated = 1")
    pb = {r["ticker"]: E.store_rows("select ts, q, lost from combo_post_sale where combo=? order by ts", (r["ticker"],)) for r in tol}
    mine = E.rtl_withdrawn(tol, pb, RN); theirs = {b["league"]: b["verdict"] for b in R.backdown_rows(tol, pb, RN)}
    ok("H2 report and engine agree (%d sales, drift %+.2f, record %s): %s" % (n_, d_, post_, theirs), (("nfl" in mine) == (theirs.get("nfl") == "withdrawn")))
dbf = os.path.join(tempfile.mkdtemp(), "h.db"); reset(); tolerated(5, 0.05)
con = sqlite3.connect(dbf); con.execute("create table refused_offer(id integer primary key, ts real, ticker text, league text, offer_share real, l30 real, would_2 integer, would_4 integer, would_8 integer, purpose text, tolerated integer)")
con.execute("create table combo_post_sale(ts real, combo text, q real, lost integer, legs text)")
for r in E.store_rows("select * from refused_offer where tolerated = 1"):
    con.execute("insert into refused_offer(ts, ticker, league, offer_share, purpose, tolerated) values(?,?,?,?,?,1)", (r["ts"], r["ticker"], r["league"], r["offer_share"], r["purpose"]))
for r in E.store_rows("select ts, combo, q, lost from combo_post_sale"):
    con.execute("insert into combo_post_sale(ts, combo, q, lost) values(?,?,?,?)", (r["ts"], r["combo"], r["q"], r["lost"]))
con.commit(); con.close()
import io, contextlib
buf = io.StringIO(); real_t = R.time.time; R.time.time = lambda: RN
with contextlib.redirect_stdout(buf): R.main(["--db", dbf])
R.time.time = real_t
ok("H2 the report prints a RESULT refused_tol_backdown line with counts and ratios only", "RESULT refused_tol_backdown league=nfl tolerated_n=5 aged=5 scored=5 gain_sum=-0.25 verdict=withdrawn" in buf.getvalue() and "$" not in buf.getvalue().split("refused_tol_backdown")[1].split("\n")[0])

# J post-193 redesign: pooled evidence, combo judged on all legs, exploration, allowance
KEYS = ("ts", "league", "offer_share", "l30", "would_2", "would_4", "would_8", "purpose", "tolerated")
def rd(i, lg, l30, w=(0, 1, 1), purpose="take a profit"):
    return dict(zip(KEYS, (1000.0 + i, lg, 0.8, l30, w[0], w[1], w[2], purpose, 0)))
def good_rows(lg, n, base=0, gain=0.15): return [rd(base + i, lg, 1 - gain + (0.01 if i % 2 else -0.01)) for i in range(n)]
# J1 pooled prior + shrinkage (pure)
pk, pl, nn = E.rtl_pick(good_rows("nfl", 40) + [rd(100 + i, "nba", 0.95, (1, 1, 1)) for i in range(5)])
ok("J1 pooled prior lends a thin league (5 rows) the pool's 4%, and the pool itself is 4%", pk == {"nfl": 0.04, "nba": 0.04} and pl == 0.04 and nn == set())
pk, pl, nn = E.rtl_pick(good_rows("nfl", 200) + [rd(300 + i, "nba", 1.5, (1, 1, 1)) for i in range(10)])
ok("J1 shrinkage LOWERS: a thin league whose own rows are bad (10 rows, gain -0.5) is pulled under 0 even though the pool qualifies; it is in `none`", pl == 0.04 and "nba" not in pk and "nba" in nn and pk.get("nfl") == 0.04)
pk, pl, nn = E.rtl_pick(good_rows("nfl", 40) + [rd(100 + i, "nba", 1.5, (1, 1, 1)) for i in range(40)])
ok("J1 pool fails (nba drags it under) but nfl's OWN strict gate still raises nfl to 4%; nba gets nothing", pl is None and pk == {"nfl": 0.04} and nn == {"nba"})
ok("J1 a league with NO rows borrows the pool; one in `none` never does", E.rtl_league_tol("mlb", {"nfl": .04}, .04, {"nba"}) == .04 and E.rtl_league_tol("nba", {"nfl": .04}, .04, {"nba"}) is None and E.rtl_league_tol("nfl", {"nfl": .02}, .04, set()) == .02)
pk, pl, nn = E.rtl_pick(good_rows("nfl", 40) + [{"league": "nba", "l30": "junk", "would_4": 1}, {"league": None}, {}])
ok("J1 junk rows are skipped, never raise", pk.get("nfl") == 0.04)
pk, pl, nn = E.rtl_pick(good_rows("nfl", 40) + good_rows("nba", 40, 100, 0.15))
ok("J1 own evidence qualifies each league with its own record", pk == {"nfl": 0.04, "nba": 0.04})
mp = mutant(E.rtl_pick, "est = (k * float(allr[\"boot_low\"]) + sum(gains)) / (k + len(gains))", "est = float(allr[\"boot_low\"])")
pk, pl, nn = mp(good_rows("nfl", 200) + [rd(300 + i, "nba", 1.5, (1, 1, 1)) for i in range(10)])
ok("J1 mutant caught: no shrinkage (the pooled bound alone would let the bad league through)", "nba" in pk)
# J2 combo = min over ALL legs
P, PO = {"nfl": 0.02, "nba": 0.08}, 0.04
ok("J2 a two-league combo takes the MIN of its legs (2%, not 8%)", E.rtl_combo_tol(("nba", "nfl"), P, PO, set()) == 0.02)
ok("J2 a leg whose league earned nothing = none for the whole combo", E.rtl_combo_tol(("nba", "nfl"), {"nfl": 0.02}, PO, {"nba"}) is None)
ok("J2 a leg with no rows borrows the pool inside the min", E.rtl_combo_tol(("nba", "mlb"), P, PO, set()) == 0.04)
ok("J2 no legs = none (min over nothing is NOT zero risk)", E.rtl_combo_tol((), P, PO, set()) is None)
mm = mutant(E.rtl_combo_tol, "return min(ts)", "return max(ts)")
mn = mutant(E.rtl_combo_tol, "    if not lgs:\n        return None\n", "")
ok("J2 mutant caught: max instead of min", mm(("nba", "nfl"), P, PO, set()) != 0.02)
try: r_ = mn((), P, PO, set())
except Exception: r_ = "raised"
ok("J2 mutant caught: empty legs no longer refused", r_ is not None)
# J2 end to end through rtl_take: the combo is judged on ALL its legs
def take(o, s, tk=T, **k): return E.rtl_take(tk, {"offer": o, "contracts": 10}, 9.0, 6.0, o, False, NOW, sale=s, **k)
setup(pick={"nfl": 0.04, "nba": 0.02}); hold(NFL_LEG, NBA_LEG)
ok("J2 combo nfl+nba, picks 4%/2%: 1.1% under is taken at the combo's 2%", take(8.9, 1.0) == 0.02)
ok("J2 ...2.8% under would pass nfl's 4% but the combo is held to 2%: refused", take(8.75, 2.0) is None)
setup(pick={"nfl": 0.04}); hold(NFL_LEG, NBA_LEG); E.RTL["none"] = {"nba"}
ok("J2 combo with a leg whose league earned nothing: refused", take(8.9, 3.0) is None)
setup(pick={"nfl": 0.04, "nba": 0.04}); hold(NFL_LEG, NBA_LEG); E.RTL["out"] = {"nba": "slipped"}
ok("J2 combo with one withdrawn leg league: refused", take(8.9, 4.0) is None)
setup(pick={"nfl": 0.04, "nba": 0.04}); hold(NFL_LEG, NBA_LEG)
ok("J2 control: both legs fine and fresh: taken", take(8.9, 5.0) == 0.04)
E.RTL["seen"].clear()
for name, legs in (("no hold record at all", None), ("empty legs", ()), ("a leg with an unknown league", (NFL_LEG, "KXZZZZ-1")), ("a leg with no ticker", (NFL_LEG, ""))):
    setup(pick={"nfl": 0.04, "nba": 0.04, "other": 0.04, "mix": 0.04}); E.MINE["hold"].pop(T, None)
    if legs is not None: hold(*legs)
    ok("J2 unreadable legs (%s): refused even with picks for every league name" % name, take(8.9, 6.0) is None)
setup(pick={}); E.RTL.update(pool=0.04); hold(NFL_LEG, NBA_LEG)
ok("J2 pooled prior alone (no league rows at all) tolerates a combo of two unseen leagues", take(8.9, 7.0) == 0.04)
# J2 a combo spends from EVERY leg's allowance, all or none
setup(pick={"nfl": 0.04, "nba": 0.04}); hold(NFL_LEG, NBA_LEG); E.RTL["allow"] = {"nfl": 2, "nba": 1}
bf = E._rtl_budget_file()
ok("J2 combo sale spends one from each leg's league in ONE write", take(8.9, 8.0) == 0.04 and json.load(open(bf))["n"] == {"nba": 1, "nfl": 1} and [x[0] for x in json.load(open(bf))["sales"]] == ["nba", "nfl"] and all(len(x) == 3 for x in json.load(open(bf))["sales"]))
ok("J2 nba is now full (allowance 1): the next combo sale is refused and nfl's count on disk is UNCHANGED (all or none)", take(8.9, 9.0) is None and json.load(open(bf))["n"] == {"nba": 1, "nfl": 1})
hold(NFL_LEG, tk=T + "1")
ok("J2 an nfl-only sale still has room (2)", take(8.9, 10.0, tk=T + "1") == 0.04 and json.load(open(bf))["n"]["nfl"] == 2)
ms = mutant(E._rtl_budget_spend, "            for lg in lgs:\n                c = d[\"n\"].get(lg, 0)", "            for lg in lgs[:1]:\n                c = d[\"n\"].get(lg, 0)")
E._rtl_budget_spend, keep_s = ms, E._rtl_budget_spend
setup(pick={"nfl": 0.04, "nba": 0.04}); hold(NFL_LEG, NBA_LEG); E.RTL["allow"] = {"nfl": 0, "nba": 2}
r_ = take(8.9, 11.0); E._rtl_budget_spend = keep_s
ok("J2 mutant caught: only the first leg's allowance checked (a combo would sneak past a full second league)", r_ is not None)
setup(pick={"nfl": 0.04, "nba": 0.04}); hold(NFL_LEG, NBA_LEG); E.RTL["allow"] = {"nfl": 2, "nba": 0}
ok("J2 a leg league with allowance 0 (withdrawn / used) refuses the combo", take(8.9, 12.0) is None)
mb = mutant(E._rtl_budget_spend, "or c >= lim:", "or False:")
E._rtl_budget_spend = mb; setup(); E.RTL["allow"] = {LG: 0}; r_ = take(8.9, 13.0); E._rtl_budget_spend = keep_s
ok("J2 mutant caught: the allowance never checked", r_ is not None)
ok("J2 a junk allowance value refuses (closed)", (setup() or True) and not E._rtl_budget_spend(["nfl"], "2026-02-02", "x", NOW, {"nfl": "many"}) and not E._rtl_budget_spend([], "2026-02-02") and not E._rtl_budget_spend(["nfl", ""], "2026-02-02"))
# J3 exploration slice
hits = sum(E.rtl_explore_hit(T, float(i), 0.15) for i in range(4000))
ok("J3 the exploration share is about 15% (deterministic per sale)", 0.12 < hits / 4000 < 0.18 and E.rtl_explore_hit(T, 7.0, 0.15) == E.rtl_explore_hit(T, 7.0, 0.15))
ok("J3 never above explore_max (25%) even if asked for 100%; a junk or zero share never", sum(E.rtl_explore_hit(T, float(i), 1.0) for i in range(4000)) / 4000 < 0.30 and not E.rtl_explore_hit(T, 1.0, 0) and not E.rtl_explore_hit(T, 1.0, "x"))
ok("J3 the exploration tolerance is 1 cent per contract: 10 contracts on a $9.00 bar = 1.11%; capped at 2%; missing contracts = none",
   abs(E.rtl_explore_gap(10, 9.0) - 0.01 * 10 / 9.0) < 1e-12 and E.rtl_explore_gap(100, 9.0) == 0.02 and E.rtl_explore_gap(0, 9.0) is None and E.rtl_explore_gap(None, 9.0) is None and E.rtl_explore_gap(10, 0) is None)
hit_s = next(float(i) for i in range(4000) if E.rtl_explore_hit(T, float(i), 0.15)); miss_s = next(float(i) for i in range(4000) if not E.rtl_explore_hit(T, float(i), 0.15))
def xsetup(**k):
    setup(pick={}); E.RTL.update(explore=0.15, **k); hold(NFL_LEG)
xsetup(); ok("J3 no graduated tolerance, a sale in the slice, 1 cent per contract under the bar: taken (day one, no evidence)", take(8.9, hit_s) == E.rtl_explore_gap(10, 9.0) and E.RTL["xtotal"] == 1 and E.RTL["total"][LG] == 1)
xsetup(); ok("J3 a sale outside the slice: refused as before", take(8.9, miss_s) is None)
xsetup(); ok("J3 2 cents per contract under (beyond the 1c exploration): refused", take(8.8, hit_s) is None)
xsetup(); E.RTL["none"] = {LG}; ok("J3 a league that earned nothing still explores", take(8.9, hit_s) is not None)
xsetup(); ok("J3 exploration with no contracts count: refused", E.rtl_take(T, {"offer": 8.9}, 9.0, 6.0, 8.9, False, NOW, sale=hit_s) is None)
xsetup(); E.CFG["refused_tol_off"] = True; ok("J3 kill switch stops exploration", take(8.9, hit_s) is None)
xsetup(); ok("J3 a cost floor that fails stops exploration", E.rtl_take(T, {"offer": 8.9, "contracts": 10}, 9.0, 8.95, 8.9, False, NOW, sale=hit_s) is None)
xsetup(); ok("J3 a one-try sale: never", E.rtl_take(T, {"offer": 8.9, "contracts": 10}, 9.0, 6.0, 8.9, True, NOW, sale=hit_s) is None)
xsetup(); ok("J3 no cost floor set: never", E.rtl_take(T, {"offer": 8.9, "contracts": 10}, 9.0, None, 8.9, False, NOW, sale=hit_s) is None)
xsetup(); E._CASH_CTX.cutting = True; r_ = take(8.9, hit_s); E._CASH_CTX.cutting = False; ok("J3 a loss cut: never", r_ is None)
xsetup(); E.restriction_holding = lambda scope="buy": {"holding": True}; r_ = take(8.9, hit_s); E.restriction_holding = lambda scope="buy": None; ok("J3 Kalshi's sale restriction holding: never", r_ is None)
xsetup(); E.RTL["out"] = {LG: "slipped"}; ok("J3 a withdrawn league: no exploration", take(8.9, hit_s) is None)
xsetup(); E.RTL["out"] = {"*": "slipped"}; ok("J3 the whole book withdrawn: no exploration", take(8.9, hit_s) is None)
xsetup(); E.RTL["at"] = NOW - 7 * 3600; ok("J3 a stale refresh: no exploration", take(8.9, hit_s) is None)
xsetup(); E.MINE["hold"].pop(T, None); ok("J3 unreadable legs: no exploration", take(8.9, hit_s) is None)
second = next(float(i) for i in range(5000, 9000) if E.rtl_explore_hit(T, float(i), 0.15))
xsetup(); E.RTL["allow"] = {LG: 1}; r1 = take(8.9, hit_s); r2 = take(8.9, second)
ok("J3 exploration spends the SAME allowance (1 allowed: the second sale is refused)", r1 is not None and r2 is None)
real_hit = E.rtl_explore_hit
xsetup(); E.rtl_explore_hit = lambda *a, **k: True
r = run(offer=8.9); ok("J3 end to end through the real round: the slice's refused offer within 1c per contract is taken, with a tolerance noted", taken(r) and abs(r[1]["tolerance"] - 1 / 90.0) < 1e-9)
xsetup(); E.trading_paused = lambda: True; r = run(offer=8.9); E.trading_paused = lambda: False
ok("J3 Pause still stops the round (exploration cannot sell through it)", r[1].get("stop") in ("paused", "offer too low") and r[2][1] <= 1)
xsetup(); r = run(offer=8.9, cost_floor=8.95); ok("J3 the cost floor still binds in the real round", refused(r))
xsetup(); r = run(offer=8.9, cutting=True); ok("J3 a loss cut is never explored in the real round", refused(r))
xsetup(); r = run(offer=8.9, auto=False); ok("J3 a tap is never explored in the real round", refused(r))
E.rtl_explore_hit = real_hit
xsetup(); E.RTL["explore"] = 0.0; ok("J3 explore share 0 = off (the older batteries rely on it)", take(8.9, hit_s) is None)
mx = mutant(E.rtl_explore_hit, 'min(float(share), RTL["explore_max"])', "float(share)")
ok("J3 mutant caught: the explore cap removed (100% would explore everything)", sum(mx(T, float(i), 1.0) for i in range(2000)) > 1900 and sum(E.rtl_explore_hit(T, float(i), 1.0) for i in range(2000)) < 700)
# J4 allowance: grows with audited results, shrinks and withdraws on negative slippage (pure)
BASE = 2000000.0
def mk(specs):
    rows, post = [], {}
    for i, (lg, d, age) in enumerate(specs):
        ts = BASE - age - i * 50; tk_ = "pp%d" % i
        rows.append({"ts": ts, "ticker": tk_, "league": lg, "purpose": "take a profit"})
        if d is not None:
            post[tk_] = [{"ts": ts + 60, "q": 0.5, "lost": 0}, {"ts": ts + 1790, "q": 0.5 * (1 + d), "lost": 0}]
    return rows, post
al = lambda specs, out=None: E.rtl_allowance(*mk(specs)[:1], mk(specs)[1], BASE, (), out)
ok("J4 no audited sales: no entry (the caller's floor of 2 applies)", al([]) == {})
ok("J4 2 audited sales that did well: 2 + 1 = 3", al([("nfl", -0.05, 4000)] * 2) == {"nfl": 3})
ok("J4 4 good sales: 4; 6: 5", al([("nfl", -0.05, 4000)] * 4) == {"nfl": 4} and al([("nfl", -0.05, 4000)] * 6) == {"nfl": 5})
ok("J4 a flat sale (gain 0) is not a loss: it counts as good", al([("nfl", 0.0, 4000)] * 2) == {"nfl": 3})
ok("J4 ceiling: 40 good sales still allow only 10", al([("nfl", -0.05, 4000)] * 40) == {"nfl": 10})
ok("J4 negative realized slippage (2+ sales summing under -0.005): shrinks to 1 and does not grow", al([("nfl", 0.05, 4000)] * 4) == {"nfl": 1} and al([("nfl", 0.05, 4000)] * 2 + [("nfl", -0.05, 4000)] * 3) == {"nfl": 3})
ok("J4 a net-negative record with MANY good sales stays at 1 (the sum decides)", al([("nfl", 0.30, 4000)] * 1 + [("nfl", -0.05, 4000)] * 4) == {"nfl": 1} and True)
ok("J4 a single bad sale does not shrink (not enough to read): the floor", al([("nfl", 0.05, 4000)]) == {"nfl": 2})
ok("J4 unaudited sales (no post-sale record) add nothing: taking more never earns more allowance", al([("nfl", None, 4000)] * 10) == {})
ok("J4 sales whose window has not closed add nothing", al([("nfl", -0.05, 600)] * 6) == {})
ok("J4 sales older than the 14-day audit window drop out", al([("nfl", -0.05, 15 * 86400)] * 6) == {})
ok("J4 a withdrawn league has allowance 0; the whole book withdrawn zeroes every listed league", al([("nfl", -0.05, 4000)] * 2, out={"nfl": "x"}) == {"nfl": 0} and al([("nfl", -0.05, 4000)] * 2 + [("nba", -0.05, 4000)] * 2, out={"*": "x"}) == {"nfl": 0, "nba": 0})
ok("J4 a combo's sale (label nfl+nba) counts for BOTH legs", al([("nfl+nba", -0.05, 4000)] * 2) == {"nfl": 3, "nba": 3})
for name, (a_, b_) in {"allowance ceiling removed": ('min(RTL["allow_ceiling"], RTL["allow_floor"] + good // RTL["allow_step"])', 'RTL["allow_floor"] + good // RTL["allow_step"]'),
                       "no shrink on negative slippage": ("elif len(gains) >= 2 and sum(gains) < -KNOB_EPS:", "elif False:"),
                       "withdrawn not zeroed": ('if lg in out or "*" in out:', "if False:"),
                       "growth from sales TAKEN (unscored count too)": ("if g is not None:\n                for lg in _rtl_row_leagues(r):", "if True:\n                for lg in _rtl_row_leagues(r):"),
                       "floor ignored": ('RTL["allow_floor"] + good // RTL["allow_step"]', '0 + good // RTL["allow_step"]')}.items():
    ma = mutant(E.rtl_allowance, a_, b_)
    sp = [("nfl", -0.05, 4000)] * 2 + [("nfl", None, 4000)] * 4
    bad = [ma(*mk(x)[:1], mk(x)[1], BASE, (), o) != E.rtl_allowance(*mk(x)[:1], mk(x)[1], BASE, (), o) for x, o in
           ((sp, None), ([("nfl", -0.05, 4000)] * 40, None), ([("nfl", 0.05, 4000)] * 4, None), ([("nfl", -0.05, 4000)] * 2, {"nfl": "x"}), ([("nfl", -0.05, 4000)] * 3, None))]
    ok("J4 mutant caught: " + name, any(bad))
# J5 the back-down: whole-book pooled withdrawal, combo charged to every leg, 14-day recovery (pure)
wd = lambda specs, held=(): E.rtl_withdrawn(mk(specs)[0], mk(specs)[1], BASE, [], held)
ok("J5 a combo's slipped sales (label nfl+nba) withdraw BOTH leg leagues", set(wd([("nfl+nba", 0.05, 4000)] * 5)) == {"nfl", "nba", "*"})
ok("J5 small leagues cannot hide: 3 leagues x 2 slipped sales (each under 5) withdraw the whole book (*)", set(wd([("nfl", 0.05, 4000)] * 2 + [("nba", 0.05, 4000)] * 2 + [("nhl", 0.05, 4000)] * 2)) == {"*"})
ok("J5 pooled gains net positive keep the book", wd([("nfl", 0.05, 4000)] * 2 + [("nba", -0.05, 4000)] * 4) == {})
ok("J5 slipped sales older than 14 days no longer count: a withdrawn league recovers", wd([("nfl", 0.05, 15 * 86400)] * 6) == {} and "nfl" in wd([("nfl", 0.05, 4000)] * 6))
ok("J5 a recovered record (older bad sales out, newer good ones in) is not withdrawn", wd([("nfl", 0.05, 15 * 86400)] * 6 + [("nfl", -0.05, 4000)] * 3) == {})
ok("J5 the report mirrors: combo labels, pooled *, window", {b["league"]: b["verdict"] for b in R.backdown_rows(mk([("nfl+nba", 0.05, 4000)] * 5)[0], mk([("nfl+nba", 0.05, 4000)] * 5)[1], BASE)} == {"nba": "withdrawn", "nfl": "withdrawn", "*": "withdrawn"}
   and R.allowance_rows(mk([("nfl+nba", -0.05, 4000)] * 2)[0], mk([("nfl+nba", -0.05, 4000)] * 2)[1], BASE) == {"nfl": 3, "nba": 3}
   and {b["league"]: b["verdict"] for b in R.backdown_rows(mk([("nfl", 0.05, 15 * 86400)] * 6)[0], mk([("nfl", 0.05, 15 * 86400)] * 6)[1], BASE)} == {"nfl": "kept"})
for rows_ in (good_rows("nfl", 40) + [rd(100 + i, "nba", 0.95, (1, 1, 1)) for i in range(5)], good_rows("nfl", 200) + [rd(300 + i, "nba", 1.5, (1, 1, 1)) for i in range(10)], good_rows("nfl", 40) + [rd(100 + i, "nba", 1.5, (1, 1, 1)) for i in range(40)]):
    ok("J5 the report's pooled pick equals the engine's (%s)" % (E.rtl_pick(rows_),), R.pooled_pick(rows_) == E.rtl_pick(rows_))
# J5b a cut row (would_4 = 1) before 192 must not leak into the report's pooled prior; "mix"/"other" never show as leagues
cut_rows = good_rows("nfl", 40) + [rd(500 + i, "nfl", 1.5, (1, 1, 1), purpose="cut a loss") for i in range(60)]
ok("J5 the report's pooled pick ignores loss-cut rows exactly as the engine does", R.pooled_pick(cut_rows) == E.rtl_pick([r for r in cut_rows if r["purpose"] == "take a profit"]) and R.pooled_pick(cut_rows) != E.rtl_pick(cut_rows))
mixr = good_rows("nfl", 40) + [rd(700 + i, "mix", 0.85, (1, 1, 1)) for i in range(40)]
ok("J5 cross-league ('mix') refusals feed the pool only: never a pick or none entry (engine and report)", not ({"mix", "other"} & (set(E.rtl_pick(mixr)[0]) | E.rtl_pick(mixr)[2])) and not ({"mix", "other"} & (set(R.pooled_pick(mixr)[0]) | set(R.pooled_pick(mixr)[2]))))
# J6a mutant: no `none` guard (a league with a bad own record falls back to the pool) is caught THROUGH rtl_take
setup(pick={}); E.RTL.update(pool=0.04, none={LG}, explore=0.0)
ok("J6a a league in `none` is refused even when the pool qualifies (offer 1.1% under the bar)", take(8.9, 1.0) is None)
real_lt = E.rtl_league_tol
E.rtl_league_tol = mutant(real_lt, "if lg in none:\n        return None\n    ", "")
setup(pick={}); E.RTL.update(pool=0.04, none={LG}, explore=0.0)
ok("J6a mutant caught: no `none` guard takes the sale the real code refuses", take(8.9, 1.0) is not None)
E.rtl_league_tol = real_lt
# J7 an unreadable audit stops EVERYTHING, exploration and the floor of 2 included (Opus review of 1ef266c)
setup(pick={}); E.RTL["explore"] = 0.15; reset(); tolerated(2, -0.05)
real_s2 = E.store_rows_strict
E.store_rows_strict = lambda *a, **k: 1 / 0; refresh(); E.store_rows_strict = real_s2
ok("J7 after a failed audit read the refresh leaves audited False", E.RTL["audited"] is False)
E.RTL.update(explore=0.15, at=NOW - 60)           # `at` fresh, exactly as the failed refresh leaves it in production
ok("J7 ...and rtl_take takes NOTHING (an exploration hit, empty allowance table, fresh `at`)", all(take(8.9, float(i)) is None for i in range(5000, 5200)))
refresh(); E.RTL["at"] = NOW - 60
ok("J7 the next successful refresh sets audited True again", E.RTL["audited"] is True)
E.RTL["explore"] = 1.0
ok("J7 ...and exploration works again (positive control)", any(take(8.9, float(i)) is not None for i in range(5000, 5200)))
real_take = E.rtl_take
E.rtl_take = mutant(real_take, 'RTL.get("audited") is not True or ', "")
setup(pick={}); E.RTL.update(explore=1.0, audited=False)
ok("J7 mutant caught: without the audited guard a failed audit still lets exploration sell", any(take(8.9, float(i)) is not None for i in range(5000, 5200)))
E.rtl_take = real_take
# J6 refresh end to end: allowance from audited sales, applied by rtl_take; refused row label
reset(); tolerated(4, -0.05); refresh()
ok("J6 refresh: 4 good audited tolerated sales raise nfl's allowance to 4", E.RTL["allow"] == {"nfl": 4} and E.RTL["pick"] == {"nfl": 0.04})
E.RTL["explore"] = 0.0
res = [E.rtl_take(T + str(k), {"offer": 8.9}, 9.0, 6.0, 8.9, False, RN, sale=1.0) for k in range(6)]
ok("J6 ...so the 5th sale of the day is refused, not the 3rd", res == [0.04] * 4 + [None, None])
reset(); tolerated(4, 0.05); refresh()
ok("J6 refresh: 4 audited sales whose combos then got better (slippage negative) shrink nfl's allowance to 1 (4 sales: not enough to withdraw)", E.RTL["allow"] == {"nfl": 1} and E.RTL["pick"] == {"nfl": 0.04} and E.RTL["out"] == {})
E.RTL["explore"] = 0.0
res = [E.rtl_take(T + str(k), {"offer": 8.9}, 9.0, 6.0, 8.9, False, RN, sale=1.0) for k in range(3)]
ok("J6 ...one tolerated sale a day while it earns its way back", res == [0.04, None, None])
reset(); tolerated(5, 0.05); refresh()
ok("J6 refresh: 5 slipped sales withdraw the league (pick gone, allowance 0)", E.RTL["pick"] == {} and "nfl" in E.RTL["out"] and E.RTL["allow"] == {"nfl": 0})
reset(); tolerated(2, 0.05, lg="nfl+nba"); refresh()
ok("J6 a combo's tolerated rows (nfl+nba) feed both leagues' allowance audit", E.RTL["allow"] == {"nfl": 1, "nba": 1})
real_alloc = E.rtl_allowance; E.rtl_allowance = lambda *a, **k: None
reset(); tolerated(4, -0.05); E.RTL.update(pick={"nfl": 0.04}); refresh(); E.rtl_allowance = real_alloc
ok("J6 an unreadable allowance (cannot audit) clears the picks: closed", E.RTL["pick"] == {})
real_aa = E.rtl_allow_audit; E.rtl_allow_audit = lambda *a, **k: 1 / 0
reset(); E.RTL.update(pick={"nfl": 0.04}); refresh(); E.rtl_allow_audit = real_aa
ok("J6 an allowance audit that raises clears the picks: closed", E.RTL["pick"] == {})
real_rows = E.store_rows
E.store_rows = lambda *a, **k: 1 / 0
E.RTL.update(at=0.0, pick={"nfl": 0.04}); E.rtl_refresh(RN); E.store_rows = real_rows
ok("J6 a failed read leaves the old picks to go stale", E.RTL["pick"] == {"nfl": 0.04})

# G
i = ENG.index("# ---- (#179) refused-offer tolerance, STAGE 2"); j = ENG.index("def _lcs_held_late_combo")
blk = ENG[i:j]
ok("G the block has no network, order, sleep or database write", all(w_ not in blk for w_ in ("requests.", "urllib", "sleep(", "store_x", "place_order", "create_order", "accept_once", "kalshi_req")))
ok("G one call site, inside _accept_with_retries", ENG.count("rtl_take(") == 2 and "rtl_take(" in inspect.getsource(E._accept_with_retries))
ok("G the `low = ...` line is unchanged", "low = (o[\"offer\"] < bar or (floor is not None and net_ < floor - 0.005)) if fx is None else not fx[\"ok\"]" in ENG)
ok("G registered in the shared keys and the engine's synced list", ENG.count('"slate_manage_live", "refused_tol_off"') == 2 and "refused_tol_live" not in ENG.split("def rtl_on")[0][-200:])
w = open(os.path.join(os.environ.get("REPO") or os.path.abspath("../.."), "watcher", "combo_watcher.py"), encoding="utf-8").read()
ok("G watcher lists carry the key", w.count('"slate_manage_live", "refused_tol_off"') == 2)
ok("G refresh is called from rfo_tick", "rtl_refresh(now)" in inspect.getsource(E.rfo_tick))
def battery(fn):
    E.rtl_take = fn
    out = []
    setup(); out.append(refused(run(cutting=True, offer=8.9)))
    setup(on=False); out.append(refused(run(offer=8.9)))
    setup(); E.RTL["allow"] = {LG: 0}; out.append(refused(run(offer=8.9)))
    setup(pick={"nba": 0.08}); out.append(refused(run(offer=8.9)))
    setup(); E.RTL["out"] = {"*": "slipped"}; out.append(refused(run(offer=8.9)))
    setup(); E.restriction_holding = lambda scope="buy": {"holding": True}; out.append(refused(run(offer=8.9))); E.restriction_holding = lambda scope="buy": None
    setup(age=7 * 3600); out.append(refused(run(offer=8.9)))
    setup(pick={}); out.append(refused(run(offer=8.9)))
    setup(); out.append(refused(run(offer=8.9, cost_floor=None)))
    setup(); E.RTL["out"] = {LG: "slipped"}; out.append(refused(run(offer=8.9)))
    setup(); open(E.MAIN_SAVED, "w").write("{broken"); out.append(refused(run(offer=8.9)))
    setup(); open(E.MAIN_SAVED, "w").write(json.dumps({"refused_tol_off": True})); out.append(refused(run(offer=8.9)))
    return all(out)
orig = E.rtl_take
ok("G battery passes on the real rule", battery(orig))
for name, (a, b) in {"kill switch ignored": ("if rtl_on() is not True or one", "if one"),
                     "unreadable settings read as allowed": ("if rtl_on() is not True or one", "if rtl_on() is False or one"),
                     "withdrawn league still acts": ('or any(lg in RTL["out"] for lg in lgs)', ""),
                     "whole-book withdrawal ignored": ('or "*" in RTL["out"]', ""),
                     "cut allowed": ('or getattr(_CASH_CTX, "cutting", False)', ""),
                     "restriction ignored": ('bool(restriction_holding("sell"))', "False"),
                     "stale ok": ('not 0 <= now - RTL["at"] <= RTL["ttl"] or ', "False or "),
                     "no cost floor needed": ("or floor is None or getattr", "or getattr")}.items():
    try:
        killed = not battery(mutant(orig, a, b))
    except Exception:
        killed = True
    ok("G mutant caught: " + name, killed)
E.rtl_take = orig
