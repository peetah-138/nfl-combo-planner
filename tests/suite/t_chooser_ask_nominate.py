# CHECK: group=engine
# Design 178: nominate a qualified per-game verdict into the real-ask path. A held combo with no real offer, whose saved PRACTICE price
# (the chooser's evidence probe) says SELL, CUT or HEDGE would beat holding by more than the margin, in a league whose own record for that exact
# action passed its gate, may cost ONE real Kalshi request (never more than one a pass, inside the shared ask throttle with a reserve kept for the
# old rules). The practice price decides only "worth asking": it never reaches MINE["cash"], an accept, a recheck or the net-price math. The REAL
# price is judged again from scratch by the unchanged pickers and the unchanged sale loop. Every Kalshi call is faked; no dollar amounts.
import os, io, ast, re, json, time, tempfile, importlib.util, contextlib
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
spec = importlib.util.spec_from_file_location("E", "wahome/engine.py"); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
DEFAULT_ON_AT_LOAD = E.CFG.get("chooser_ask_nominate")
E.store_open(os.path.join(tempfile.mkdtemp(), "h.db")); E.HERE = tempfile.mkdtemp()
E.SMART_FILE = os.path.join(E.HERE, "smart.json"); E.SMART_CACHE["at"] = 0
E.SELL_LOG = os.path.join(E.HERE, "sells.jsonl"); E.PREGAME = os.path.join(E.HERE, "pregame.json")
E.LCS_FILE = os.path.join(E.HERE, "combo_losscut_state.json")
ok = lambda n, c: print(("PASS " if c else "FAIL ") + n)
ENG = open("wahome/engine.py", encoding="utf-8").read()
NOW = time.time()
T, T2 = "KXNBAGAME-26NOV19LALBOS-LAL", "KXNBAGAME-26NOV19NYKMIA-NYK"


def func_src(name):
    i = ENG.index("\ndef %s(" % name) + 1
    j = ENG.index("\n\n\n", i)
    return ENG[i:j] + "\n"


def mutate(name, old, new):
    real = getattr(E, name)
    src = func_src(name)
    assert src.count(old) == 1, (name, old, src.count(old))
    exec(src.replace(old, new), E.__dict__)
    changed = getattr(E, name)
    setattr(E, name, real)
    return changed


def mutate_many(name, pairs):
    real = getattr(E, name)
    src = func_src(name)
    for old, new in pairs:
        assert src.count(old) == 1, (name, old, src.count(old))
        src = src.replace(old, new)
    exec(src, E.__dict__)
    changed = getattr(E, name)
    setattr(E, name, real)
    return changed


def with_mut(name, old, new, fn):
    """Run fn() with E.<name> replaced by a mutant, then restore it. Returns fn()'s answer."""
    real = getattr(E, name)
    setattr(E, name, mutate(name, old, new))
    try:
        return fn()
    finally:
        setattr(E, name, real)


SC = {"sc": None}
E.leg_score = lambda l: SC["sc"]
E.SCORES_BY["nba"] = {"at": NOW, "by": {}}
E.leg_start = lambda l, s: E.dt.datetime.fromtimestamp(NOW - 3600, E.dt.timezone.utc)
live = {"state": "in", "frac": 0.4, "detail": "Q3 7:12", "brk": False, "me": 95, "opp": 100, "wp": 0.5}
E.CFG.update(smart_sell=True, ride=2, take_profit=0, lock_trail=False, stop_loss=False, auto_hedge=False, auto_cap=5, loss_cut_default=False,
             chooser_shadow=True, chooser_live=True, chooser_cuthedge=True, chooser_ask_nominate=True, auto_sell=True, real_offer_ask=True)
E.save_json(E.SMART_FILE, {"nba": {"floor": 1.5, "lam": 1.0, "loss": 0.2, "n": 40}}); E.SMART_CACHE["at"] = 0
h = {"label": "Combo 1", "need": [(("yes", T), "Lakers")], "pre_of": {T: 0.6}, "ch_of": {T: 0.5},
     "legs_left": [(0.5, True, 0)], "cost": 10, "p": 0.5, "pays": 20, "won_some": False, "left": 1}
hl = dict(h, p=0.3, legs_left=[(0.3, True, 0)])
hl2 = dict(hl, label="Combo 2", need=[(("yes", T2), "Knicks")], pre_of={T2: 0.6}, ch_of={T2: 0.5})
BOOK = {"bid": 0.45, "ask": 0.48}
E.book_depth = lambda tk, max_age=60: dict(BOOK) if BOOK else None
E.fresh_live_score = lambda tk, side, x=None, **k: (SC["sc"], "")
FA = {"on": True}
E.fa_state = lambda: {"on": FA["on"]}
E.ROLE_BACKUP = False
E.role_backup = lambda: False
HEDGES_F = os.path.join(E.HERE, "hedges.json")
E.HEDGES = HEDGES_F
HGD = {"ticker": "HT", "n": 20, "locked": 14.0, "cost": 2.0, "done": 0}
HG = {"hg": None}
E.hedge_for = lambda t, price=None: dict(HG["hg"]) if HG["hg"] else None
E.hedge_beats = lambda *a, **k: True
E.hedge_cap_now = lambda: 5.0
E.manual_selling = lambda t: False
E.trading_paused = lambda: False
E.restriction_holding = lambda *a, **k: False
E.can_trade = lambda: True
E.hands_off = lambda t: False
E.hub_up = lambda: False
E.has_kalshi_key = lambda: True
E.MINE["busy"] = False; E.MINE.setdefault("selling", set())
E.save_json(E.LCS_FILE, {"v": {}})
SC["sc"] = live


def mkgate(sell="QUALIFIES", cut="QUALIFIES", hedge="QUALIFIES", at=None, lg="nba"):
    a = NOW if at is None else at
    d = lambda v: {lg: {"verdict": v, "n": 40, "need": 20, "hold_n": 9}}
    return {"at": a, "ran": a, "by": d(sell), "act": {"CUT": d(cut), "HEDGE": d(hedge)}}


def gate(g):
    E.CH_LIVE.clear(); E.CH_LIVE.update(json.loads(json.dumps(g)))


def real_o(x, at=None):
    return {"rfq": "R1", "quote": "Q1", "price": x / 20.0, "contracts": 20, "offer": x, "frac": 1.0, "at": time.time() if at is None else at}


def probe_o(x, at=None):
    return dict(real_o(x, at), rfq="P1", probe=True)


def put_probe(t, x, age=5):
    st = E.MINE.setdefault("ch_probe", {"offer": {}, "at": {}, "all": []})
    st["offer"][t] = {"o": probe_o(x), "at": time.time() - age}


def fresh(held=None, price=None, gt=None, ptick=None):
    """Clean state: held combos, no real offer, an optional practice price on C1, the all-QUALIFIES gate, switches on."""
    E.MINE["hold"] = held if held is not None else {"C1": dict(hl)}
    E.MINE["cash"] = {}; E.MINE["selling"] = set(); E.MINE.pop("ch_probe", None); E.MINE.pop("real_asks", None); E.MINE.pop("ch_asks", None)
    E.MINE["tp_asked"] = {}
    for k_ in ("ch_line", "ch_pick"):
        E.MINE[k_] = {}
    HG["hg"] = None
    E.save_json(HEDGES_F, {}); E._HEDGE_UNSURE_MEM.clear()
    E.CFG.update(chooser_shadow=True, chooser_live=True, chooser_cuthedge=True, chooser_ask_nominate=True, auto_hedge=False, real_offer_ask=True)
    E.CFG["chooser_ask_nominate"] = True
    E.ROLE_BACKUP = False
    E.role_backup = lambda: False
    E.trading_paused = lambda: False; E.can_trade = lambda: True; E.hands_off = lambda t: False; E.manual_selling = lambda t: False
    E.hub_up = lambda: False; E.has_kalshi_key = lambda: True; E.restriction_holding = lambda *a, **k: False
    E.ACCT_COOL["until"] = 0.0
    E.doubled_seen = REAL["doubled_seen"]
    FA["on"] = True
    E.SCORES_BY["nba"]["at"] = time.time()
    gate(gt or mkgate(at=time.time()))
    if price is not None:
        put_probe("C1", price)


REAL = {"doubled_seen": E.doubled_seen}
SELL_P, CUT_P = 14.0, 8.0          # a practice price that says SELL beats holding / one under what was paid that says CUT does
fresh(price=SELL_P)
n_ = E.chooser_ask_nominee("C1", dict(hl), time.time())
ok("nominee SELL: a good practice price in a qualified league nominates SELL (cents only)", bool(n_) and n_["action"] == "SELL" and n_["league"] == "nba" and n_["gain_c"] > E.CHOOSER["edge_c"])
fresh(price=CUT_P)
n_ = E.chooser_ask_nominee("C1", dict(hl), time.time())
ok("nominee CUT: a practice price under what was paid nominates CUT", bool(n_) and n_["action"] == "CUT")
fresh(price=CUT_P); HG["hg"] = dict(HGD); E.CFG["auto_hedge"] = True
n_ = E.chooser_ask_nominee("C1", dict(hl), time.time())
ok("nominee HEDGE: a hedge on offer that beats holding nominates HEDGE", bool(n_) and n_["action"] == "HEDGE")
ok("nominee is pure: it wrote nothing (no asks, no cash store, no ask-history, no log)", "real_asks" not in E.MINE and E.MINE["cash"] == {} and not os.path.exists(E.SELL_LOG))

# ---- nominee None cases, each alone
def nom_with(**kw):
    price = kw.pop("price", SELL_P); gt = kw.pop("gt", None)
    fresh(price=price, gt=gt)
    return kw


def N(hold=None):
    return E.chooser_ask_nominee("C1", dict(hold or hl), time.time())


fresh(price=SELL_P); E.CFG["chooser_ask_nominate"] = False
ok("nominee: its own switch off: nothing", N() is None)
fresh(price=SELL_P); E.CFG["chooser_shadow"] = False
ok("nominee: record-only rows off (the chooser itself off): nothing", N() is None)
fresh(price=SELL_P, gt=mkgate(sell="COLLECTING"))
ok("nominee SELL: this league's SELL gate not passed: nothing", N() is None)
fresh(price=SELL_P, gt=mkgate(cut="QUALIFIES", sell="COLLECTING", hedge="QUALIFIES"))
ok("nominee SELL: only CUT and HEDGE passed: still nothing for a SELL verdict (gate per action)", N() is None)
fresh(price=CUT_P, gt=mkgate(cut="COLLECTING"))
ok("nominee CUT: this league's CUT gate not passed: nothing", N() is None)
fresh(price=CUT_P, gt=mkgate(cut="FAILS", sell="QUALIFIES"))
ok("nominee CUT: SELL passed but CUT failed: nothing", N() is None)
fresh(price=CUT_P, gt=mkgate(hedge="COLLECTING")); HG["hg"] = dict(HGD); E.CFG["auto_hedge"] = True
ok("nominee HEDGE: this league's HEDGE gate not passed: nothing", N() is None)
fresh(price=SELL_P, gt=mkgate(at=time.time() - 7 * 3600))
ok("nominee: a gate read older than six hours: nothing", N() is None)
fresh(price=SELL_P); E.CFG["chooser_live"] = False
ok("nominee SELL: the per-game sell switch off: nothing", N() is None)
fresh(price=CUT_P); E.CFG["chooser_cuthedge"] = False
ok("nominee CUT: the per-game cut/hedge switch off: nothing", N() is None)
fresh(price=SELL_P); FA["on"] = False
ok("nominee: Full auto off: nothing", N() is None)
fresh(price=SELL_P); E.ROLE_BACKUP = True
ok("nominee: backup role: nothing", N() is None)
fresh(price=SELL_P); E.save_json(HEDGES_F, {"C1": {"n": 5.0}})
ok("nominee: an already hedged combo: nothing", N() is None)
fresh(price=SELL_P); E.save_json(HEDGES_F, {"C1": {"check": True}})
ok("nominee: a hedge marked for a look: nothing", N() is None)
fresh(price=CUT_P); HG["hg"] = dict(HGD); E.CFG["auto_hedge"] = True; E.doubled_seen = lambda t: True
ok("nominee HEDGE: a doubled combo is never nominated for a hedge", N() is None)
fresh()
ok("nominee: no practice price at all: nothing", N() is None)
fresh(price=SELL_P); E.MINE["ch_probe"]["offer"]["C1"]["at"] = time.time() - 600; E.MINE["ch_probe"]["offer"]["C1"]["o"]["at"] = time.time() - 600
ok("nominee: an expired practice price: nothing", N() is None)
fresh(price=SELL_P); E.MINE["cash"]["C1"] = real_o(SELL_P)
ok("nominee: a fresh REAL offer is held: nothing (the real pickers already ran on it)", N() is None)
fresh(price=0.3)
ok("nominee: a practice price too low to beat holding (verdict HOLD): nothing", N() is None)
fresh(price=SELL_P, gt=mkgate(lg="nfl"))
ok("nominee: this league has no record at all: nothing", N() is None)
hu = dict(hl, need=[(("yes", "KXFOO-26NOV19AABB-AA"), "x")])
fresh(held={"C1": hu}, price=SELL_P)
ok("nominee: a league that is not known: nothing", N(hu) is None)
fresh(held={}, price=SELL_P)
ok("nominee: a combo that is not held any more: nothing", N() is None)
fresh(price=SELL_P)
ok("nominee: an empty or missing combo: nothing and no raise", E.chooser_ask_nominee("C1", None, time.time()) is None and E.chooser_ask_nominee("C1", {}, time.time()) is None)
for lab, bad in (("a bool chance", dict(hl, p=True)), ("a NaN chance", dict(hl, p=float("nan"))), ("a NaN cost", dict(hl, cost=float("nan"))),
                 ("a bool payout", dict(hl, pays=True)), ("a text chance", dict(hl, p="0.3"))):
    fresh(held={"C1": bad}, price=SELL_P)
    ok("nominee: %s in the combo: nothing and no raise" % lab, N(bad) is None)
fresh(price=SELL_P)
for lab, bad_now in (("a bool clock", True), ("a text clock", "now")):
    ok("nominee: %s: falls back to the real clock, still decides, never raises" % lab, E.chooser_ask_nominee("C1", dict(hl), bad_now) is not None)
bad_probe = probe_o(SELL_P); bad_probe["offer"] = float("nan")
fresh(); E.MINE["ch_probe"] = {"offer": {"C1": {"o": bad_probe, "at": time.time()}}, "at": {}, "all": []}
ok("nominee: a NaN practice price: nothing", N() is None)
bad_probe = probe_o(SELL_P); bad_probe["offer"] = True
fresh(); E.MINE["ch_probe"] = {"offer": {"C1": {"o": bad_probe, "at": time.time()}}, "at": {}, "all": []}
ok("nominee: a bool practice price: nothing", N() is None)
# an exception anywhere is no nomination
fresh(price=SELL_P)
real_ci = E._chooser_inputs
E._chooser_inputs = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("boom"))
ok("nominee: an exception reading the inputs: nothing (fails closed)", N() is None)
E._chooser_inputs = real_ci
# a tie goes to HOLD
fresh(price=SELL_P)
real_cd = E.combo_decide
E.combo_decide = lambda inp, ctx=None: {"action": "SELL", "ev": {"HOLD": 1.0, "SELL": 1.0 + E.CHOOSER["edge_c"]}, "reason": "x", "inputs": {}}
ok("nominee: a gain of exactly the margin is a tie: nothing", N() is None)
E.combo_decide = lambda inp, ctx=None: {"action": "SELL", "ev": {"HOLD": 1.0, "SELL": 1.0 + E.CHOOSER["edge_c"] + 0.5}, "reason": "x", "inputs": {}}
ok("nominee: a gain over the margin: nominated", N() is not None)
E.combo_decide = lambda inp, ctx=None: {"action": "SELL", "ev": {"HOLD": None, "SELL": 9.0}, "reason": "x", "inputs": {}}
ok("nominee: an unknown hold value: nothing", N() is None)
E.combo_decide = lambda inp, ctx=None: {"action": "DOUBLE_DOWN", "ev": {"HOLD": 0.0}, "reason": "x", "inputs": {}}
ok("nominee: an action that is not SELL, CUT or HEDGE: nothing", N() is None)
E.combo_decide = real_cd
# the margin really is passed to the decision
seen_ctx = []
E.combo_decide = lambda inp, ctx=None: (seen_ctx.append(ctx), real_cd(inp, ctx))[1]
N(); E.combo_decide = real_cd
ok("nominee: the decision runs with the chooser's own margin", seen_ctx and seen_ctx[0] == {"edge_c": E.CHOOSER["edge_c"]})

# ---- the practice price never becomes a real offer
fresh(price=SELL_P)
ok("leak: fresh_offer never returns a practice price, even one stored in the cash store by mistake", (E.MINE["cash"].__setitem__("C1", probe_o(SELL_P)), E.fresh_offer("C1"))[1] is None)
E.MINE["cash"]["C1"] = real_o(SELL_P)
ok("leak: the same offer without the practice flag is a normal fresh offer", E.fresh_offer("C1") is not None)
E.MINE["cash"] = {}
okr, why = E.chooser_recheck("C1", dict(hl), probe_o(SELL_P), "SELL")
ok("leak: chooser_recheck refuses a practice price (SELL)", okr is False and "real" in why)
okr, why = E.chooser_recheck("C1", dict(hl), probe_o(CUT_P), "CUT")
ok("leak: chooser_recheck refuses a practice price (CUT)", okr is False and "real" in why)
fresh(price=SELL_P)
ok("leak: the real SELL picker sees no real offer when only a practice price exists", E.chooser_live_pick("C1", dict(hl), time.time()) is None)
ok("leak: the real CUT and HEDGE pickers see no real offer either", E.chooser_cut_pick("C1", dict(hl), time.time()) is None and E.chooser_hedge_pick("C1", dict(hl), time.time()) is None)
fresh(price=SELL_P)
ok("leak: the inputs default (probe_ok False) carry no bid from a practice price", E._chooser_inputs("C1", dict(hl), time.time()).get("bid_c") is None)
ok("leak: asked explicitly (probe_ok True) the bid comes labelled as a practice price", E._chooser_inputs("C1", dict(hl), time.time(), probe_ok=True).get("bid_src") == "probe")

# source pins
tree = ast.parse(ENG)
def enclosing_functions(pred):
    hits = []
    for fn in [n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)]:
        for n in ast.walk(fn):
            if pred(n):
                hits.append(fn.name)
    return set(hits)
def _probe_true(n):
    return isinstance(n, ast.keyword) and n.arg == "probe_ok" and isinstance(n.value, ast.Constant) and n.value.value is True
ok("pin: probe_ok=True is passed in chooser_cycle, chooser_ask_nominee and nowhere else", enclosing_functions(_probe_true) == {"chooser_cycle", "chooser_ask_nominee"})
ok("pin: the _chooser_inputs default is still probe_ok=False", "def _chooser_inputs(t, h, now=None, probe_ok=False):" in ENG)
ok("pin: probe_offer() is read only inside the inputs builder _chooser_inputs_x (and its own definition)",
   enclosing_functions(lambda n: isinstance(n, ast.Call) and getattr(n.func, "id", "") == "probe_offer") == {"_chooser_inputs_x"})
def _cash_store_write(n):
    return (isinstance(n, ast.Assign) and any(isinstance(t_, ast.Subscript) and isinstance(t_.value, ast.Subscript) and isinstance(t_.value.value, ast.Name)
            and t_.value.value.id == "MINE" and getattr(t_.value.slice, "value", getattr(t_.value.slice, "s", None)) == "cash" for t_ in n.targets))
def _mentions_probe(fn):
    return any(isinstance(n, ast.Call) and getattr(n.func, "id", "") == "probe_offer" for n in ast.walk(fn)) or '"ch_probe"' in ast.get_source_segment(ENG, fn)
bad_fns = [fn.name for fn in ast.walk(tree) if isinstance(fn, ast.FunctionDef) and _mentions_probe(fn) and any(_cash_store_write(n) for n in ast.walk(fn))]
ok("pin: no function that touches a practice price also writes MINE[\"cash\"]", bad_fns == [])
ask_run_ast = [n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == "chooser_ask_run"][0]
gco = [n for n in ast.walk(ask_run_ast) if isinstance(n, ast.Call) and getattr(n.func, "id", "") == "get_cash_offer"]
ok("pin: the nominated ask is the normal request: get_cash_offer called once, no probe argument", len(gco) == 1 and not gco[0].keywords and len(gco[0].args) == 2)
ok("pin: the ask run never reads the practice store itself", "probe_offer" not in func_src("chooser_ask_run") and "ch_probe" not in func_src("chooser_ask_run"))
ok("pin: fresh_offer and chooser_recheck name the practice flag explicitly", 'not o.get("probe")' in func_src("fresh_offer") and 'o.get("probe")' in func_src("chooser_recheck"))
ok("pin: chooser_ask_nominee and chooser_ask_run take nothing but memory (no kalshi call in the nominee)", "kalshi_send" not in func_src("chooser_ask_nominee") and "get_cash_offer" not in func_src("chooser_ask_nominee"))

# ---- switch plumbing
ok("switch: default ON in the saved defaults", DEFAULT_ON_AT_LOAD is True)
WSRC = open("wtest/combo_watcher.py", encoding="utf-8").read()
SJS = open("wtest/spa/settings.js", encoding="utf-8").read()
ok("switch: shared across the Mac and the web app (SHARED_KEYS, WATCHER_SYNCED)", "chooser_ask_nominate" in E.SHARED_KEYS and "chooser_ask_nominate" in E.WATCHER_SYNCED)
ok("switch: the watcher lists it twice (what it syncs and what it accepts)", WSRC.count('"chooser_ask_nominate"') == 2)
ok("switch: the phone/web Settings page has it, in plain words (no jargon)", "tgl('chooser_ask_nominate'" in SJS and not re.search(r"tgl\('chooser_ask_nominate','[^']*(chooser|RFQ|EV\b)", SJS))
ok("switch: the planner Settings page has it, in plain words (no jargon)", 'switch("chooser_ask_nominate", "Ask Kalshi for a real price' in ENG)
fresh(price=SELL_P); E.CFG.pop("chooser_ask_nominate", None)
ok("switch: a missing saved value reads ON (the default), strict like the other money switches", E.chooser_ask_on() is True)
E.CFG["chooser_ask_nominate"] = "false"
ok("switch: the text 'false' reads OFF (strict read)", E.chooser_ask_on() is False)
E.CFG["chooser_ask_nominate"] = 0
ok("switch: 0 reads OFF", E.chooser_ask_on() is False)
E.CFG["chooser_ask_nominate"] = True

# ---- the run
CALLS = []
REAL_ANSWER = {"o": None}
def fake_gco(t, frac=1.0, probe=False):
    CALLS.append(("offer", t, frac, probe))
    o = REAL_ANSWER["o"]
    return dict(o, at=time.time()) if isinstance(o, dict) and "offer" in o else (o if o is not None else {"error": "No cash-out offers came in.", "at": time.time()})
E.get_cash_offer = fake_gco


def RUN(queue=("C1",), cands=None, asked=None, began=None, now=None):
    cands = [] if cands is None else cands
    asked = {} if asked is None else asked
    began = time.time() if began is None else began
    with contextlib.redirect_stdout(io.StringIO()):
        n = E.chooser_ask_run(list(queue), cands, asked, began, now)
    return n, cands, asked


def ready(price=SELL_P, real=SELL_P + 1.0, held=None):
    CALLS.clear()
    fresh(held=held, price=price)
    REAL_ANSWER["o"] = real_o(real) if real is not None else None
    if os.path.exists(E.SELL_LOG):
        os.remove(E.SELL_LOG)


def asks_logged():
    return [json.loads(x) for x in open(E.SELL_LOG, encoding="utf-8")] if os.path.exists(E.SELL_LOG) else []


ready()
n, cands, asked = RUN()
ok("run SELL: one real request goes out, the normal kind (no practice flag)", n == 1 and CALLS == [("offer", "C1", 1.0, False)])
ok("run SELL: the real price is what sits in the cash store, and it is not a practice price", E.MINE["cash"]["C1"].get("rfq") == "R1" and not E.MINE["cash"]["C1"].get("probe"))
ok("run SELL: a real price that confirms it joins the sale loop as a per-game sell with its line and pick", cands == [("C1", 1.0, "chooser sell")]
   and E.MINE["ch_line"]["C1"] > 0 and E.MINE["ch_pick"]["C1"]["league"] == "nba")
ok("run SELL: the ask counts in the account-wide hourly total and its OWN per-combo list, never the old rules' per-combo history", len(E.MINE["ch_asks"]["by"]["C1"]) == 1 and len(E.MINE["real_asks"]["all"]) == 1 and "C1" not in E.MINE["real_asks"].get("by", {}))
lg = asks_logged()
ok("run SELL: logged in cents and ratios only, no dollar sign, no balance", len(lg) == 1 and lg[0]["why"] == "chooser ask" and "$" not in json.dumps(lg) and lg[0]["chooser"]["gain_c"] > 0)
ready(price=CUT_P, real=CUT_P - 1.0)
n, cands, asked = RUN()
ok("run CUT: a real price that confirms it joins as a per-game cut", n == 1 and cands == [("C1", 1.0, "chooser cut")])
ready(price=CUT_P, real=CUT_P - 1.0); HG["hg"] = dict(HGD); E.CFG["auto_hedge"] = True
n, cands, asked = RUN()
ok("run HEDGE: one real request, but nothing is placed or queued here (the next pass's own hedge branch decides)", n == 1 and cands == [] and asked == {})
ok("run HEDGE: the real offer is kept for that next pass", E.MINE["cash"]["C1"].get("rfq") == "R1")
# real price worse than the practice price
ready(real=0.3)
n, cands, asked = RUN()
ok("run: the real price is far under the practice price: asked once, nothing queued, asked[t] untouched", n == 1 and cands == [] and asked == {})
ok("run: ...and the back-off grows (the same doubling the old asks get)", E.MINE["ch_asks"]["low"]["C1"] == 1 and "C1" not in E.MINE["real_asks"].get("low", {}))
ready()
n, cands, asked = RUN()
ok("run: a real price that confirms resets the back-off", E.MINE["ch_asks"]["low"].get("C1", 0) == 0)
ready(real=None)
n, cands, asked = RUN()
ok("run: an ask that fails (an error answer): no sale queued, asked[t] untouched, back-off grows, no raise",
   n == 1 and cands == [] and asked == {} and E.MINE["ch_asks"]["low"]["C1"] == 1 and E.fresh_offer("C1") is None)
ready(real=None); REAL_ANSWER["o"] = {"error": "x", "at": time.time(), "offer": "bad"}
n, cands, asked = RUN()
ok("run: an answer whose offer is not a number: nothing queued", n == 1 and cands == [])
ready()
n, cands, asked = RUN()
ok("run: a confirmed sale marks the old 90 s slot like any other chooser sale", "C1" in asked)
ready()
n, cands, asked = RUN(asked={"C1": time.time() - 30})
ok("run: the old rule's 90 s slot taken a moment ago: not asked again", n == 0 and CALLS == [])
ready()
n, cands, asked = RUN(cands=[("C1", 1.0, "lock in")])
ok("run: a combo the old rules already queued this pass: not asked", n == 0 and CALLS == [])

# caps
ready(held={"C1": dict(hl), "C2": dict(hl2)}); put_probe("C2", SELL_P)
n, cands, asked = RUN(queue=("C1", "C2"))
ok("per pass: two nominated combos, one request", n == 1 and len([c for c in CALLS if c[0] == "offer"]) == 1)
m = mutate("chooser_ask_run", 'if sent >= CH_ASK["per_pass"]:', "if False:")
ready(held={"C1": dict(hl), "C2": dict(hl2)}); put_probe("C2", SELL_P)
real_run = E.chooser_ask_run; E.chooser_ask_run = m
n, _, _ = RUN(queue=("C1", "C2")); E.chooser_ask_run = real_run
ok("mutant: no per-pass cap is caught", n == 2)
ready()
n, _, _ = RUN(began=time.time() - 100)
ok("pass budget: under 60 s of the pass left: no request", n == 0 and CALLS == [])
ready()
n, _, _ = RUN(began=time.time() - 59)
ok("pass budget: just over 60 s left: the request goes out", n == 1)
for lab, setup in (("Pause", lambda: setattr(E, "trading_paused", lambda: True)),
                   ("can_trade false", lambda: setattr(E, "can_trade", lambda: False)),
                   ("backup role (function)", lambda: setattr(E, "role_backup", lambda: True)),
                   ("backup role (flag)", lambda: setattr(E, "ROLE_BACKUP", True)),
                   ("429 cooldown", lambda: E.ACCT_COOL.update(until=time.monotonic() + 100)),
                   ("a sell refusal being waited out", lambda: setattr(E, "restriction_holding", lambda *a, **k: {"holding": True})),
                   ("a hub-routed device without a key", lambda: (setattr(E, "hub_up", lambda: True), setattr(E, "has_kalshi_key", lambda: False))),
                   ("real-offer asks switched off in Settings", lambda: E.CFG.update(real_offer_ask=False)),
                   ("the nomination switch off", lambda: E.CFG.update(chooser_ask_nominate=False))):
    ready(); setup()
    n, _, _ = RUN()
    ok("skip: %s: no request" % lab, n == 0 and CALLS == [])
ready()
for lab, setup in (("hands-off", lambda: setattr(E, "hands_off", lambda t: True)),
                   ("a cash-out tap in progress", lambda: setattr(E, "manual_selling", lambda t: True)),
                   ("a sale already running on it", lambda: E.MINE["selling"].add("C1")),
                   ("a cash-out with an unknown outcome", lambda: setattr(E, "rfq_unsure", lambda t=None, kind="buy", legs=None: True)),
                   ("a hedge with an unknown outcome", lambda: setattr(E, "hedge_unsure", lambda t: True)),
                   ("a real offer already held (a tap may be confirming it)", lambda: E.MINE["cash"].__setitem__("C1", real_o(1.0, at=time.time() - 9999)))):
    real_ru, real_hu = E.rfq_unsure, E.hedge_unsure
    ready(); setup()
    n, _, _ = RUN()
    E.rfq_unsure, E.hedge_unsure = real_ru, real_hu
    ok("skip: %s: no request" % lab, n == 0 and CALLS == [])
    E.hands_off = lambda t: False; E.manual_selling = lambda t: False
# the shared throttle
ready(); E.MINE["real_asks"] = {"by": {"C1": [time.time() - 30]}, "all": [time.time() - 30]}
n, _, _ = RUN()
ok("throttle: one request per combo per minute: asked 30 s ago, no request", n == 0 and CALLS == [])
ready(); E.MINE["real_asks"] = {"by": {"C1": [time.time() - 90]}, "all": [time.time() - 90]}
n, _, _ = RUN()
ok("throttle: asked 90 s ago: the request goes out", n == 1)
m = mutate("chooser_ask_run", "ok, _ = chooser_ask_gate(t, now)", "ok = True")
ready(); E.MINE["real_asks"] = {"by": {"C1": [time.time() - 30]}, "all": [time.time() - 30]}
E.chooser_ask_run = m; n, _, _ = RUN(); E.chooser_ask_run = real_run
ok("mutant: skipping the shared throttle is caught", n == 1)
ready(); E.MINE["real_asks"] = {"by": {"C1": [time.time() - 100 - 10 * i for i in range(E.REAL_ASK_HOUR_COMBO - E.CH_ASK["reserve_combo"])]}, "all": []}
n, _, _ = RUN()
ok("reserve: a combo's own asks have used 15 of 20: no nominated ask (5 stay for the old rules)", n == 0 and CALLS == [])
ready(); E.MINE["real_asks"] = {"by": {"C1": [time.time() - 100 - 10 * i for i in range(E.REAL_ASK_HOUR_COMBO - E.CH_ASK["reserve_combo"] - 1)]}, "all": []}
n, _, _ = RUN()
ok("reserve: 14 of 20 used: the nominated ask still goes out", n == 1)
ready(); E.MINE["real_asks"] = {"by": {}, "all": [time.time() - 5 * i for i in range(E.REAL_ASK_HOUR_ALL - E.CH_ASK["reserve_all"])]}
n, _, _ = RUN()
ok("reserve: all combos together have used 45 of 60: no nominated ask (15 stay for the old rules)", n == 0 and CALLS == [])
ready(); E.MINE["real_asks"] = {"by": {}, "all": [time.time() - 5 * i for i in range(E.REAL_ASK_HOUR_ALL - E.CH_ASK["reserve_all"] - 1)]}
n, _, _ = RUN()
ok("reserve: 44 of 60 used: the nominated ask still goes out", n == 1)
ok("reserve: it is 15 of 60 and 5 of 20", E.CH_ASK["reserve_all"] == 15 and E.CH_ASK["reserve_combo"] == 5 and E.REAL_ASK_HOUR_ALL == 60 and E.REAL_ASK_HOUR_COMBO == 20 and E.CH_ASK["per_pass"] == 1)
ready(); E.MINE["real_asks"] = {"by": {}, "all": [time.time() - 5 * i for i in range(E.REAL_ASK_HOUR_ALL - E.CH_ASK["reserve_all"])]}
ok("reserve: an exempt (lock-in / stop-loss) ask is still open at that point (they keep priority)", E.real_ask_gate("C1", time.time(), exempt=True)[0] and E.real_ask_gate("C1", time.time())[0])
for lab, old, new, st_ in (("all-combos reserve", '>= REAL_ASK_HOUR_ALL - CH_ASK["reserve_all"]', ">= 10 ** 9", lambda: {"by": {}, "all": [time.time() - 5 * i for i in range(45)]}),
                           ("per-combo reserve", '>= REAL_ASK_HOUR_COMBO - CH_ASK["reserve_combo"]', ">= 10 ** 9", lambda: {"by": {"C1": [time.time() - 100 - 10 * i for i in range(15)]}, "all": []})):
    mm = mutate("chooser_ask_gate", old, new)
    ready(); E.MINE["real_asks"] = st_()
    real_g0 = E.chooser_ask_gate; E.chooser_ask_gate = mm; n, _, _ = RUN(); E.chooser_ask_gate = real_g0
    ok("mutant: removing the %s is caught" % lab, n == 1)
# the old probe's own reserve is unchanged (they do not stack beyond the shared hourly cap)
ok("probes keep their own reserve of 20 and 5 (unchanged)", E.CH_PROBE["reserve_all"] == 20 and E.CH_PROBE["reserve_combo"] == 5)

# the practice price is never written anywhere a sale path reads
ready(real=None)
mm = mutate("chooser_ask_run", 'MINE["cash"][t] = o', 'MINE["cash"][t] = o if o.get("offer") else probe_offer(t, now)')
E.chooser_ask_run = mm; RUN(); E.chooser_ask_run = real_run
ok("mutant: copying the practice price into the cash store after a failed ask is caught", bool(E.MINE["cash"]["C1"].get("probe")))
ready(real=None); RUN()
ok("the failed ask leaves no offer anywhere a sale path reads", E.fresh_offer("C1") is None and not E.MINE["cash"]["C1"].get("offer"))

# mutants: guards in the run
for lab, old, new, cfg in (("the 429 cooldown", "if acct_cooldown_left() > 0 or restriction_holding(\"sell\"):\n            return 0", "if restriction_holding(\"sell\"):\n            return 0", lambda: E.ACCT_COOL.update(until=time.monotonic() + 100)),
                           ("the Pause read", "or trading_paused() or not can_trade():\n            return 0", "or not can_trade():\n            return 0", lambda: setattr(E, "trading_paused", lambda: True)),
                           ("the hub check", "if hub_up() and not has_kalshi_key():", "if False:", lambda: (setattr(E, "hub_up", lambda: True), setattr(E, "has_kalshi_key", lambda: False))),
                           ("the pass budget", 'if AUTO_CASH_BUDGET - (now - began) < CH_ASK["min_left"]:', "if False:", None)):
    mm = mutate_many("chooser_ask_run", [(old, new), ("if trading_paused() or acct_cooldown_left() > 0:\n                return sent", "if False:\n                return sent")])
    ready()
    if cfg:
        cfg()
    began_ = time.time() - (100 if cfg is None else 0)
    E.chooser_ask_run = mm; n, _, _ = RUN(began=began_); E.chooser_ask_run = real_run
    ok("mutant: dropping %s is caught" % lab, n == 1)
mm = mutate("chooser_ask_run", "chooser_ask_note(t, now)", "pass")
ready(); E.chooser_ask_run = mm; RUN(); E.chooser_ask_run = real_run
ok("mutant: not noting the ask is caught", not E.MINE.get("real_asks", {}).get("all") and not any((E.MINE.get("ch_asks", {}).get("by") or {}).values()))
mm = mutate("chooser_ask_run", "            sent += 1\n            o = get_cash_offer", "            sent += 1\n            asked[t] = now\n            o = get_cash_offer")
ready(real=0.3); E.chooser_ask_run = mm; n, cands, asked = RUN(); E.chooser_ask_run = real_run
ok("mutant: writing the old rule's slot on every ask is caught (a failed ask leaves it alone)", "C1" in asked)

# ---- nominee mutants
mm = mutate("chooser_ask_nominee", "if not _chooser_allowed(t, league, now, action)[0]:\n            return None", "if False:\n            return None")
fresh(price=SELL_P, gt=mkgate(sell="COLLECTING")); real_nm = E.chooser_ask_nominee; E.chooser_ask_nominee = mm
r_ = N(); E.chooser_ask_nominee = real_nm
ok("mutant: dropping the league gate is caught", r_ is not None)
mm = mutate("chooser_ask_nominee", "_chooser_allowed(t, league, now, action)[0]", '_chooser_allowed(t, league, now, "SELL")[0]')
fresh(price=CUT_P, gt=mkgate(sell="QUALIFIES", cut="COLLECTING")); E.chooser_ask_nominee = mm
r_ = N(); E.chooser_ask_nominee = real_nm
ok("mutant: checking the SELL gate for a CUT verdict is caught", r_ is not None)
mm = mutate("chooser_ask_nominee", "or _chooser_hedged(t):", ":")
fresh(price=SELL_P); E.save_json(HEDGES_F, {"C1": {"n": 5.0}}); E.chooser_ask_nominee = mm
r_ = N(); E.chooser_ask_nominee = real_nm
ok("mutant: nominating a hedged combo is caught", r_ is not None)
mm = mutate("chooser_ask_nominee", "or not _chooser_full_auto()", "")
fresh(price=SELL_P); FA["on"] = False; E.chooser_ask_nominee = mm
r_ = N(); E.chooser_ask_nominee = real_nm
ok("mutant: ignoring Full auto is caught", r_ is not None)
mm = mutate("chooser_ask_nominee", "if action == \"HEDGE\" and doubled_seen(t):", "if False:")
fresh(price=CUT_P); HG["hg"] = dict(HGD); E.CFG["auto_hedge"] = True; E.doubled_seen = lambda t: True; E.chooser_ask_nominee = mm
r_ = N(); E.chooser_ask_nominee = real_nm
ok("mutant: nominating a hedge on a doubled combo is caught", r_ is not None)
mm = mutate("chooser_ask_nominee", 'or inp.get("bid_src") != "probe"', "")
fresh(price=SELL_P); E.MINE["cash"]["C1"] = real_o(SELL_P); E.chooser_ask_nominee = mm
r_ = N(); E.chooser_ask_nominee = real_nm
ok("mutant: nominating without a practice price (a real offer is held) is caught", r_ is not None)
mm = mutate("chooser_ask_nominee", "    except Exception:\n        return None", '    except Exception:\n        return {"action": "SELL", "league": "nba", "gain_c": 99.0}')
fresh(price=SELL_P); E._chooser_inputs = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("boom")); E.chooser_ask_nominee = mm
r_ = N(); E.chooser_ask_nominee = real_nm; E._chooser_inputs = real_ci
ok("mutant: returning a nomination from the exception path is caught", r_ is not None)
mm = mutate("chooser_ask_nominee", 'if a_ev is None or h_ev is None or not a_ev - h_ev > CHOOSER["edge_c"]:', "if a_ev is None or h_ev is None:")
fresh(price=SELL_P); E.combo_decide = lambda inp, ctx=None: {"action": "SELL", "ev": {"HOLD": 1.0, "SELL": 1.0 + E.CHOOSER["edge_c"]}, "reason": "x", "inputs": {}}
E.chooser_ask_nominee = mm; r_ = N(); E.chooser_ask_nominee = real_nm; E.combo_decide = real_cd
ok("mutant: a tie nominating (margin dropped from the final check) is caught", r_ is not None)
# edge_c -> 0 in the decision itself: find a practice price that beats holding by less than the margin
found = None
for px in [x / 8.0 for x in range(8, 200)]:
    fresh(price=px)
    inp_ = E._chooser_inputs("C1", dict(hl), time.time(), probe_ok=True)
    d0, d1 = E.combo_decide(inp_, {"edge_c": 0}), E.combo_decide(inp_, {"edge_c": E.CHOOSER["edge_c"]})
    if d0["action"] != "HOLD" and d1["action"] == "HOLD":
        found = px; break
mm = mutate_many("chooser_ask_nominee", [('combo_decide(inp, {"edge_c": CHOOSER["edge_c"]})', 'combo_decide(inp, {"edge_c": 0})'), ('not a_ev - h_ev > CHOOSER["edge_c"]', 'not a_ev - h_ev > 0')])
if found is not None:
    fresh(price=found); E.chooser_ask_nominee = mm; r_ = N(); E.chooser_ask_nominee = real_nm
    ok("mutant: a margin of zero is caught (a price that beats holding by less than the margin is not nominated)", r_ is not None and real_nm("C1", dict(hl), time.time()) is None)
else:
    ok("mutant: a margin of zero: a price inside the margin band was found", False)
# probe_ok default True: the real SELL picker would then price off a practice price
mm = mutate("_chooser_inputs", "now=None, probe_ok=False):", "now=None, probe_ok=True):")
fresh(price=SELL_P); E._chooser_inputs = mm; r_ = E.chooser_live_pick("C1", dict(hl), time.time()); E._chooser_inputs = real_ci
ok("mutant: probe_ok defaulting to True (the real pickers pricing off a practice price) is caught", r_ is not None)
mm = mutate("fresh_offer", ' and not o.get("probe")', "")
fresh(price=SELL_P); E.MINE["cash"]["C1"] = probe_o(SELL_P); E.fresh_offer, real_fo = mm, E.fresh_offer
r_ = E.fresh_offer("C1"); E.fresh_offer = real_fo
ok("mutant: fresh_offer accepting a practice price is caught", r_ is not None)
mm = mutate("chooser_recheck", ' or o.get("probe")', "")
fresh(price=SELL_P); E.chooser_recheck, real_rc = mm, E.chooser_recheck
r_ = E.chooser_recheck("C1", dict(hl), probe_o(SELL_P + 1.0), "SELL"); E.chooser_recheck = real_rc
ok("mutant: chooser_recheck accepting a practice price is caught", r_[0] is True)
# switch default flipped
def default_on(src):
    return re.search(r'"chooser_ask_nominate":\s*True', src) is not None
ok("mutant: flipping the switch default to off is caught", default_on(ENG) and not default_on(ENG.replace('"chooser_ask_nominate": True', '"chooser_ask_nominate": False')))

# ---- end to end through auto_sell_now: the sale loop is unchanged and judges the REAL price
ACC = []
E.accept_cash = lambda t, floor=None: (ACC.append((t, floor)), "✅ sold")[1]
E.fetch_account = lambda **k: ([{"ticker": "C1", "status": "pending", "pays": 20}], None)
E.sold_today = lambda: 0
E.smart_sell_singles = lambda: []
E.break_watch_held = lambda: None
E.place_hedge = lambda *a, **k: (ACC.append(("HEDGE-ORDER",)), "✅ hedged")[1]
E.kalshi_send = lambda *a, **k: (ACC.append(("SEND",)), {})[1]
real_cd2 = E.chooser_offer_probe
E.chooser_offer_probe = lambda now=None, began=None: 0     # this test owns the practice price; the real probe is covered by its own test
plan = {"acts": {}}
RN = {"n": 0}


def e2e(practice, real, hold=None, gt=None, setup=None):
    ACC.clear(); CALLS.clear(); E.COMBO_WAIT.clear()
    RN["n"] += 1
    t0 = NOW + 30000 * RN["n"]
    E.time.time = lambda: t0
    try:
        fresh(held={"C1": dict(hold or hl)}, gt=(gt(t0) if callable(gt) else gt) or mkgate(at=t0))
        E.SCORES_BY["nba"]["at"] = t0
        E.MINE["sl_ready"] = {}; E.MINE["peak"] = {}
        if practice is not None:
            E.MINE["ch_probe"] = {"offer": {"C1": {"o": probe_o(practice, at=t0), "at": t0}}, "at": {}, "all": []}
        REAL_ANSWER["o"] = real_o(real, at=t0) if real is not None else None
        if os.path.exists(E.SELL_LOG):
            os.remove(E.SELL_LOG)
        if setup:
            setup()
        with contextlib.redirect_stdout(io.StringIO()):
            outs = E.auto_sell_now(plan)
    finally:
        E.time.time = time.time
    recs = [json.loads(x) for x in open(E.SELL_LOG, encoding="utf-8")] if os.path.exists(E.SELL_LOG) else []
    return outs, recs


outs, recs = e2e(SELL_P, SELL_P + 1.0)
ok("e2e SELL: exactly one real request, then one sale through the normal accept path", [c for c in CALLS if c[0] == "offer"] == [("offer", "C1", 1.0, False)] and ACC == [("C1", None)])
ok("e2e SELL: logged as an ask and then as a per-game sell, cents only, never a dollar sign", [r_["why"] for r_ in recs] == ["chooser ask", "chooser sell"] and "$" not in json.dumps(recs)
   and "$" not in "".join(str(o_) for o_ in outs))
outs, recs = e2e(SELL_P, 0.5)
ok("e2e: a real price far under the practice price: asked once, nothing sold", [c for c in CALLS if c[0] == "offer"] and ACC == [])
outs, recs = e2e(SELL_P, None)
ok("e2e: Kalshi gives no offer: nothing sold, no order, no retry", ACC == [] and len([c for c in CALLS if c[0] == "offer"]) == 1)
outs, recs = e2e(None, SELL_P + 1.0)
ok("e2e: no practice price: no request at all", CALLS == [] and ACC == [])
outs, recs = e2e(SELL_P, SELL_P + 1.0, gt=lambda t0: mkgate(sell="COLLECTING", at=t0))
E.CH_LIVE.clear()
ok("e2e: gate passed for the nominee but the league gate not QUALIFIED: no request, no sale", CALLS == [] and ACC == [])
outs, recs = e2e(SELL_P, SELL_P + 1.0, setup=lambda: E.CFG.update(chooser_ask_nominate=False))
ok("e2e: the new switch off: exactly the old behaviour (no request, no sale)", CALLS == [] and ACC == [])
outs, recs = e2e(SELL_P, SELL_P + 1.0, setup=lambda: setattr(E, "trading_paused", lambda: True))
E.trading_paused = lambda: False
ok("e2e: Pause: no request, no sale", CALLS == [] and ACC == [])
outs, recs = e2e(SELL_P, SELL_P + 1.0, setup=lambda: FA.update(on=False))
ok("e2e: Full auto off: no request, no sale", CALLS == [] and ACC == [])
outs, recs = e2e(SELL_P, SELL_P + 1.0, setup=lambda: E.CFG.update(auto_sell=False))
E.CFG["auto_sell"] = True
ok("e2e: auto cash-out off: nothing at all", CALLS == [] and ACC == [])
real_ru = E.chooser_recheck
E.chooser_recheck = lambda *a, **k: (False, "refused")
outs, recs = e2e(SELL_P, SELL_P + 1.0)
E.chooser_recheck = real_ru
ok("e2e: the unchanged sale loop's own recheck has the last word: refused there, nothing sold", ACC == [] and len([c for c in CALLS if c[0] == "offer"]) == 1)
rc_calls = []
E.chooser_recheck = lambda t, h_, o, action="SELL": (rc_calls.append((action, bool(o.get("probe")), o.get("rfq"))), real_ru(t, h_, o, action))[1]
outs, recs = e2e(SELL_P, SELL_P + 1.0)
E.chooser_recheck = real_ru
ok("e2e: the recheck saw the REAL offer (rfq R1), never the practice price (P1)", rc_calls == [("SELL", False, "R1")])
outs, recs = e2e(CUT_P, CUT_P - 1.0)
ok("e2e CUT: nominated, asked once, cut once on the real price", ACC == [("C1", None)] and recs and recs[-1]["why"] == "chooser cut")
HG["hg"] = None
outs, recs = e2e(CUT_P, CUT_P - 1.0, setup=lambda: (HG.update(hg=dict(HGD)), E.CFG.update(auto_hedge=True)))
ok("e2e HEDGE: where the existing hedge pick already fires (its own guards decide), the nominee adds no request and no sale", ACC == [] and CALLS == [])
E.CFG["auto_hedge"] = False; HG["hg"] = None
outs, recs = e2e(SELL_P, SELL_P + 1.0, setup=lambda: E.save_json(HEDGES_F, {"C1": {"n": 5.0}}))
ok("e2e: a hedged combo: no request, no sale", CALLS == [] and ACC == [])
real_sl = E.stop_loss_check
E.stop_loss_check = lambda *a, **k: (True, "")
E.CFG.update(stop_loss=True)
outs, recs = e2e(CUT_P, CUT_P - 1.0)
E.stop_loss_check = real_sl; E.CFG.update(stop_loss=False)
ok("e2e: where the old stop-loss rule is ready the nominee asks nothing (the old rule owns it)", not any(r_.get("why") == "chooser ask" for r_ in recs))
outs, recs = e2e(SELL_P, SELL_P + 1.0, setup=lambda: E.MINE.__setitem__("tp_asked", {"C1": E.time.time() - 10}))
ok("e2e: the old 90 s slot taken: no nominated request", CALLS == [] and ACC == [])
outs, recs = e2e(SELL_P, SELL_P + 1.0, setup=lambda: E.MINE["real_asks"].update(all=[]) if "real_asks" in E.MINE else None)
ok("e2e: asked[t] is written only by a combo that joins the sale loop (checked above); the sale loop is the old one", ACC == [("C1", None)])
E.chooser_offer_probe = real_cd2

# ---- review fixes: no queued sale is ever pushed back, and a nomination never slows an old-rule ask on the same combo
ready(held={"C1": dict(hl), "C2": dict(hl2)}); put_probe("C2", SELL_P)
n, cands, asked = RUN(queue=("C1",), cands=[("C2", 1.0, "stop loss")])
ok("queued sale: a stop-loss already in cands: no nominated ask at all", n == 0 and CALLS == [] and cands == [("C2", 1.0, "stop loss")])
for why_ in ("lock in", "chooser cut", "full slate", "take profit"):
    ready(); n, _, _ = RUN(cands=[("C2", 1.0, why_)])
    ok("queued sale: %s already queued: no nominated ask" % why_, n == 0 and CALLS == [])
ready(); n, _, _ = RUN(cands=[])
ok("queued sale: nothing queued: the ask goes out", n == 1)
mm = mutate("chooser_ask_run", "        if cands:\n            return 0", "        if False:\n            return 0")
ready(); E.chooser_ask_run = mm; n, _, _ = RUN(cands=[("C2", 1.0, "stop loss")]); E.chooser_ask_run = real_run
ok("mutant: asking while a sale is queued is caught", n == 1)
# a failed nomination leaves the old rules' history and back-off alone
ready(real=0.3)
RUN()
st_ = E.MINE.get("real_asks") or {}
ok("old rules untouched: a failed nomination adds nothing to the old per-combo history or back-off", "C1" not in (st_.get("by") or {}) and "C1" not in (st_.get("low") or {}))
now_ = time.time()
ok("old rules untouched: a take-profit ask on that combo is not delayed (gate open)", E.real_ask_gate("C1", now_)[0])
ok("old rules untouched: a stop-loss / lock-in ask on that combo is not delayed (exempt gate open)", E.real_ask_gate("C1", now_, exempt=True)[0])
for i_ in range(6):
    ready(real=0.3); E.MINE["ch_asks"] = {"by": {}, "low": {}}
    RUN()
    E.MINE["ch_asks"]["by"]["C1"] = []
ready(real=0.3)
for i_ in range(6):
    E.MINE["ch_asks"] = {"by": {}, "low": {"C1": i_}}; CALLS.clear(); RUN(); E.MINE["real_asks"].get("by", {}).pop("C1", None)
ok("old rules untouched: six failed nominations in a row still leave the take-profit gate open and its back-off at zero", E.real_ask_gate("C1", time.time())[0] and not (E.MINE["real_asks"].get("low") or {}).get("C1"))
for lab, old_, new_ in (("noting in the old per-combo history", "chooser_ask_note(t, now)", 'real_ask_note(t, now)'),
                        ("the old back-off", "chooser_ask_result(t, bool(pick))", "real_ask_result(t, bool(pick))")):
    mm = mutate("chooser_ask_run", old_, new_)
    ready(real=0.3); E.chooser_ask_run = mm; RUN(); E.chooser_ask_run = real_run; low_ = (E.MINE["real_asks"].get("low") or {}).get("C1", 0)
    ok("mutant: %s is caught (the old rules' ask is then delayed)" % lab, low_ > 0 or not E.real_ask_gate("C1", time.time(), exempt=True)[0])
# its own throttle
ready(); E.MINE["ch_asks"] = {"by": {"C1": [time.time() - 30]}, "low": {}}
n, _, _ = RUN()
ok("own throttle: a nominated ask 30 s ago: no new one", n == 0 and CALLS == [])
ready(); E.MINE["ch_asks"] = {"by": {"C1": [time.time() - 90]}, "low": {"C1": 3}}
n, _, _ = RUN()
ok("own back-off: three misses wait 480 s: a nominated ask 90 s ago is refused", n == 0 and CALLS == [])
ready(); E.MINE["ch_asks"] = {"by": {"C1": [time.time() - 700]}, "low": {"C1": 3}}
n, _, _ = RUN()
ok("own back-off: asked 700 s ago: goes out", n == 1)
ready(); E.MINE["ch_asks"] = {"by": {"C1": [time.time() - 100 - 10 * i for i in range(15)]}, "low": {}}
n, _, _ = RUN()
ok("own per-combo budget: 15 nominated asks this hour: no more (5 stay for the old rules)", n == 0 and CALLS == [])
ready(); E.MINE["real_asks"] = {"by": {"C1": [time.time() - 30]}, "all": [time.time() - 30]}
n, _, _ = RUN()
ok("an old rule asked this combo 30 s ago: no nominated ask on top of it", n == 0 and CALLS == [])
mm = mutate("chooser_ask_gate", "if mine and now - max(mine) < wait:", "if False:")
ready(); E.MINE["ch_asks"] = {"by": {"C1": [time.time() - 30]}, "low": {}}
real_g = E.chooser_ask_gate; E.chooser_ask_gate = mm; n, _, _ = RUN(); E.chooser_ask_gate = real_g
ok("mutant: no own throttle is caught", n == 1)
print("done")
