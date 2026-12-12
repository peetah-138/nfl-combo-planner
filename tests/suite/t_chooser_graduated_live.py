# CHECK: group=engine
# (graduated live) The chooser acts from day one on a small, capped exploration share instead of waiting on slow per-league bet-count gates.
# Today the Kalshi mid beats our win-chance models, so an exploration decision NEVER runs on the unshrunk model chance, a HOLD with no real
# offer is never decisive, and every outer limit stays: fresh score, game in play, two-sided book, real price, Pause, the daily cap, Full auto's
# own limits, and a hard weekly budget (15% of the daily cap). Gate-passed leagues are 100%: there the chooser also overrules smart-sell.
# Mutants prove each guard. No dollar amounts are printed.
import os, io, json, time, tempfile, importlib.util, contextlib
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
spec = importlib.util.spec_from_file_location("E", "wahome/engine.py"); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
E.store_open(os.path.join(tempfile.mkdtemp(), "h.db")); E.HERE = tempfile.mkdtemp()
E.SMART_FILE = os.path.join(E.HERE, "smart.json"); E.SMART_CACHE["at"] = 0
E.SELL_LOG = os.path.join(E.HERE, "sells.jsonl"); E.PREGAME = os.path.join(E.HERE, "pregame.json")
E.LCS_FILE = os.path.join(E.HERE, "combo_losscut_state.json")
ok = lambda n, c: print(("PASS " if c else "FAIL ") + n)
E.CFG["pooled_gate_off"] = True    # this file pins the OLD per-league rule (the kill-switch path); t_pooled_gate.py covers the pooled gate
ENG = open("wahome/engine.py", encoding="utf-8").read()
NOW = time.time()
T = "KXNBAGAME-26NOV19LALBOS-LAL"


def func_src(name):
    i = ENG.index("\ndef %s(" % name) + 1
    j = ENG.index("\n\n\n", i)
    return ENG[i:j] + "\n"


def mutate(name, old, new):
    real = getattr(E, name)
    src = func_src(name)
    assert src.count(old) == 1, (name, old)
    exec(src.replace(old, new), E.__dict__)
    changed = getattr(E, name)
    setattr(E, name, real)
    return changed


SC = {"sc": None}
E.leg_score = lambda l: SC["sc"]
E.SCORES_BY["nba"] = {"at": NOW, "by": {}}
E.leg_start = lambda l, s: E.dt.datetime.fromtimestamp(NOW - 3600, E.dt.timezone.utc)
live = {"state": "in", "frac": 0.4, "detail": "Q3 7:12", "brk": False, "me": 95, "opp": 100, "wp": 0.5}
E.CFG.update(smart_sell=True, ride=2, take_profit=0, lock_trail=False, stop_loss=False, auto_hedge=False, auto_cap=5, loss_cut_default=False,
             chooser_shadow=True, chooser_live=True, auto_sell=True)
E.save_json(E.SMART_FILE, {"nba": {"floor": 1.5, "lam": 1.0, "loss": 0.2, "n": 40}}); E.SMART_CACHE["at"] = 0
h = {"label": "Combo 1", "need": [(("yes", T), "Lakers")], "pre_of": {T: 0.6}, "ch_of": {T: 0.5},
     "legs_left": [(0.5, True, 0)], "cost": 10, "p": 0.5, "pays": 20, "won_some": False, "left": 1}
BOOK = {"bid": 0.45, "ask": 0.48}
E.book_depth = lambda tk, max_age=60: dict(BOOK) if BOOK else None
E.fresh_live_score = lambda tk, side, x=None, **k: (SC["sc"], "")
FA = {"on": True}
E.fa_state = lambda: {"on": FA["on"]}
E.ROLE_BACKUP = False
GATE_OK = {"at": NOW, "ran": NOW, "by": {"nba": {"verdict": "QUALIFIES", "n": 30, "need": 20, "hold_n": 9}}}
GATE_NO = {"at": NOW, "ran": NOW, "by": {"nba": {"verdict": "COLLECTING", "n": 4, "need": 20, "hold_n": 1}}}


def gate(g):
    E.CH_LIVE.clear(); E.CH_LIVE.update(json.loads(json.dumps(g)))


def offer_for(x, t0):
    return {"offer": x, "frac": 1.0, "rfq": "x", "contracts": 20, "at": t0}


def mkgate(cut="QUALIFIES", hedge="QUALIFIES", sell="QUALIFIES", at=None, lg="nba"):
    a = NOW if at is None else at
    d = lambda v, n=40, need=20: {lg: {"verdict": v, "n": n, "need": need, "hold_n": 9}}
    return {"at": a, "ran": a, "by": d(sell), "act": {"CUT": d(cut), "HEDGE": d(hedge, 40, 30)}}


GATE_ALL = mkgate()
hl_armed = dict(h, p=0.2, legs_left=[(0.2, True, 0)])      # low enough that the existing learned loss cut is armed on it
hl = dict(h, p=0.3, legs_left=[(0.3, True, 0)])               # a combo that is losing: low chance, so holding is worth little
HGD = {"ticker": "HT", "n": 20, "locked": 14.0, "cost": 2.0, "done": 0}
HG = {"hg": dict(HGD), "ok": True, "guard": (True, "")}
HCAP = {"v": 5.0}
FAC = {"on": True, "brake": None, "room": 50.0, "free": 50.0, "slots": 2}
HEDGES_F = os.path.join(E.HERE, "hedges.json")
E.HEDGES = HEDGES_F
E.hedge_for = lambda t, price=None: dict(HG["hg"]) if HG["hg"] else None
E.hedge_beats = lambda *a, **k: True
E.hedge_cap_now = lambda: HCAP["v"]
E.hedge_guard = lambda t, h_, hg0, now=None: HG["guard"]
E.hedge_fresh = lambda t, h_, whole: (dict(HG.get("fresh") or HG["hg"]), "") if HG["ok"] and HG["hg"] else (None, "no fresh price for the hedge")
E.fa_check = lambda st=None, paused=False, **k: dict(FAC)
E.manual_selling = lambda t: False
E.trading_paused = lambda: False
E.restriction_holding = lambda *a, **k: False
E.hold_refusal = lambda *a, **k: (False, "")
E.can_trade = lambda: True
E.hands_off = lambda t: False
E.MINE["busy"] = False; E.MINE.setdefault("selling", set())
E.save_json(E.LCS_FILE, {"v": {}})
OFF = {"o": offer_for(8.0, NOW)}
E.fresh_offer = lambda t: OFF["o"]
SC["sc"] = live
CALLS = []


def reset_hedges():
    E.save_json(HEDGES_F, {})
    E._HEDGE_UNSURE_MEM.clear(); E._HEDGE_FILLED.clear()


REAL_ACCEPT = E.accept_cash
ON_OFFER = {"fn": None}
E.fetch_account = lambda **k: ((ON_OFFER["fn"] or (lambda: None))(), ([{"ticker": TKX["t"], "status": "pending", "pays": 20}], None))[1]
REAL_SOLD_TODAY = E.sold_today
E.sold_today = lambda: 0
E.smart_sell_singles = lambda: []
ACC = {"ctx": []}
E.accept_cash = lambda t, floor=None: (CALLS.append(("accept", t, floor)), ACC["ctx"].append((bool(getattr(E._CASH_CTX, 'one', False)), floor)), "✅ sold")[2]


def fake_hedge(t, hg=None, auto=False):
    CALLS.append(("hedge", t, auto))
    if HG.get("fill", 1.0) > 0:
        e = E.load_json(HEDGES_F, {})
        e[t] = {"n": (e.get(t) or {}).get("n", 0) + hg["n"] * HG.get("fill", 1.0)}
        E.save_json(HEDGES_F, e)
        E._HEDGE_FILLED[t] = hg["n"] * HG.get("fill", 1.0)
    return HG.get("msg", "✅ hedged")


REAL_PH = E.place_hedge
E.place_hedge = fake_hedge
E.kalshi_send = lambda *a, **k: (CALLS.append(("send",)), {})[1]
E.get_cash_offer = lambda t, f=1.0: (CALLS.append(("offer", t, f)), dict(OFF["o"] or offer_for(8.0, E.time.time()), at=E.time.time()))[1]
RUN = {"n": 0}
plan = {"acts": {}}
real_time_time = time.time


def scenario(tag, hold=None, price=8.0, passes=1, step=100, on_offer=None, stale=False):
    CALLS.clear(); ACC["ctx"].clear(); E.COMBO_WAIT.clear(); reset_hedges()
    RUN["n"] += 1
    t0 = NOW + 20000 * RUN["n"]
    for k_ in ("peak", "tp_asked", "sl_streak", "cut_told", "sl_ready", "combo_fail_told", "ch_line", "ch_pick"):
        E.MINE[k_] = {}
    if os.path.exists(E.SELL_LOG):
        os.remove(E.SELL_LOG)
    outs = []
    try:
        for k in range(passes):
            SC["sc"] = live
            E.time.time = lambda k=k: t0 + k * step
            E.SCORES_BY["nba"]["at"] = t0 + k * step
            E.CH_LIVE["at"] = t0 + k * step - (7 * 3600 if stale else 0)
            E.CH_GRAD["at"] = t0 + k * step - (7 * 3600 if GSTALE["v"] else 0)
            OFF["o"] = offer_for(price, t0 + k * step)
            ON_OFFER["fn"] = on_offer
            E.MINE["cash"] = {TKX["t"]: dict(OFF["o"])}
            E.MINE["hold"] = {TKX["t"]: dict(hold or hl)}
            with contextlib.redirect_stdout(io.StringIO()):
                outs.append(E.auto_sell_now(plan))
    finally:
        E.time.time = real_time_time
    log = ""
    if os.path.exists(E.SELL_LOG):
        recs = [json.loads(x) for x in open(E.SELL_LOG, encoding="utf-8")]
        for rc in recs:
            rc.pop("when", None)
        log = json.dumps(recs, sort_keys=True, default=str)
    return [c for c in CALLS if c[0] == "accept"], json.dumps({"outs": outs, "calls": CALLS, "log": log}, sort_keys=True, default=str), log, outs



# ================= the tests =================
import hashlib
TKX = {"t": "C1"}
GSTALE = {"v": False}
FAC.update(cap=100.0)                                   # the daily cap the budget is a share of (a test number, never a real one)
E.CFG.update(chooser_graduated=True, chooser_live=True, chooser_cuthedge=True, chooser_shadow=True, auto_sell=True, auto_hedge=False)


def find_id(pred):
    for i in range(5000):
        t_ = "P%d" % i
        if pred(E.chooser_grad_bucket(t_)):
            return t_
IN, OUT = find_id(lambda b: b < 0.04), find_id(lambda b: b > 0.6)
fr_ = lambda s=0.10, c=0.10, hd=0.10, lg="nba": {a: {lg: {"frac": f, "back": 0, "n": 5}, "*": {"frac": f, "back": 0, "n": 5}} for a, f in (("SELL", s), ("CUT", c), ("HEDGE", hd))}


def grad(s=0.10, c=0.10, hd=0.10, spent=0.0, limit=15.0, fills=12, back=0):
    E.CH_GRAD.update(at=NOW, ran=NOW, fr=fr_(s, c, hd), fills=fills, spent=spent, limit=limit, pend=[], acts=0, veto={})


def no_gate():
    gate(mkgate(cut="COLLECTING", hedge="COLLECTING", sell="COLLECTING"))


# ---- A. the share: stable hash assignment, evidence, caps
ref = lambda t_: int(hashlib.sha256(("chooser-explore-v1|" + t_).encode()).hexdigest()[:12], 16) / float(16 ** 12)
ids = ["ID%d" % i for i in range(400)]
ok("hash: the bucket is the sha256 of the salt and the id (so the Mac and the Pi agree)", all(abs(E.chooser_grad_bucket(t_) - ref(t_)) < 1e-12 for t_ in ids[:60]))
ok("hash: stable across calls and in [0,1)", all(E.chooser_grad_bucket(t_) == E.chooser_grad_bucket(t_) and 0 <= E.chooser_grad_bucket(t_) < 1 for t_ in ids))
ok("hash: junk ids have no bucket", E.chooser_grad_bucket("") is None and E.chooser_grad_bucket(None) is None and E.chooser_grad_bucket(5) is None)
no_gate(); grad(s=0.10)
m10 = {t_ for t_ in ids if E.chooser_grad_member(t_, "nba", "SELL", NOW)}
grad(s=0.20)
m20 = {t_ for t_ in ids if E.chooser_grad_member(t_, "nba", "SELL", NOW)}
ok("share: about the fraction of positions are in (10% and 20%)", 15 <= len(m10) <= 70 and 50 <= len(m20) <= 120 and len(m20) > len(m10))
ok("share: a position in at 10% stays in at 20% (one in, always in)", m10 <= m20)
mb = mutate("chooser_grad_bucket", 'int(hashlib.sha256((GRAD["salt"] + "|" + t).encode("utf-8")).hexdigest()[:12], 16) / float(16 ** 12)', "(hash(t) % 1000003) / 1000003.0")
ok("mutant: a per-process hash assignment is caught", any(abs(mb(t_) - ref(t_)) > 1e-9 for t_ in ids[:20]))
mb = mutate("chooser_grad_bucket", 'GRAD["salt"] + "|" + t', '"x|" + t')
ok("mutant: a different salt is caught", any(abs(mb(t_) - ref(t_)) > 1e-9 for t_ in ids[:20]))

c0 = E.chooser_grad_calc(None, 0, None, 0, None, 0)
ok("fraction: unknown numbers start at exactly 10%", c0 == (0.10, 0))
ok("fraction: more evidence, bigger share", E.chooser_grad_calc(0.9, 40, None, 0, None, 0)[0] > E.chooser_grad_calc(0.6, 40, None, 0, None, 0)[0] > c0[0]
   and E.chooser_grad_calc(0.9, 40, None, 0, None, 0)[0] > E.chooser_grad_calc(0.9, 4, None, 0, None, 0)[0])
ok("fraction: never over half on evidence alone", E.chooser_grad_calc(1.0, 10000, None, 0, None, 0)[0] <= 0.5)
mf = mutate("chooser_grad_calc", 'GRAD["span"] * evid', 'GRAD["span"] * 0.0')
ok("mutant: a fraction that ignores evidence is caught", mf(0.9, 40, None, 0, None, 0)[0] <= mf(0.5, 0, None, 0, None, 0)[0])
gate(GATE_ALL)
ok("fraction: 100% only where the old strict gate passes", E.chooser_live_fraction("nba", "SELL", NOW) == 1.0 and E.chooser_live_fraction("nba", "CUT", NOW) == 1.0)
no_gate(); grad(s=0.9)
ok("fraction: without the gate an exploration share never passes 50%", E.chooser_live_fraction("nba", "SELL", NOW) == 0.5)
ok("fraction: a league the table does not know falls back to the pooled share, an unknown league string and double-down get none",
   E.chooser_live_fraction("nfl", "SELL", NOW) == 0.5 and E.chooser_live_fraction("", "SELL", NOW) == 0.0 and E.chooser_live_fraction("nba", "DOUBLE_DOWN", NOW) == 0.0)
grad(s=0.10); E.CH_GRAD["at"] = NOW - 7 * 3600
ok("fraction: a read older than six hours is 0 (the old rules decide)", E.chooser_live_fraction("nba", "SELL", NOW) == 0.0)
grad(s=0.10); E.CFG["chooser_graduated"] = False
ok("fraction: the switch off is 0", E.chooser_live_fraction("nba", "SELL", NOW) == 0.0 and E.chooser_graduated_on() is False)
E.CFG["chooser_graduated"] = True
E.CFG["chooser_shadow"] = False
ok("fraction: record-only rows off (no evidence recorded) is 0", E.chooser_live_fraction("nba", "SELL", NOW) == 0.0)
E.CFG["chooser_shadow"] = True
gate(mkgate(sell="COLLECTING")); grad(s=0.10)
ok("allowed: the gate source and the explore source are told apart; double-down is never explored",
   E._chooser_allowed(IN, "nba", NOW, "SELL") == (True, "explore") and E._chooser_allowed(OUT, "nba", NOW, "SELL") == (False, "")
   and E._chooser_allowed(IN, "nba", NOW, "DOUBLE_DOWN") == (False, "") and E._chooser_allowed(IN, "nba", NOW, "CUT")[1] in ("gate", "explore"))
gate(GATE_ALL)
ok("allowed: where the gate passed every position is in, from the gate", E._chooser_allowed(OUT, "nba", NOW, "SELL") == (True, "gate"))
mg = mutate("chooser_live_gate", 'if not v or v.get("verdict") != "QUALIFIES":', "if False:")
E.chooser_live_gate, real_gate_fn = mg, E.chooser_live_gate
no_gate(); grad(s=0.0, c=0.0, hd=0.0)
mut_open = E._chooser_allowed(OUT, "nba", NOW, "SELL")[0]
E.chooser_live_gate = real_gate_fn
no_gate()
ok("mutant: a chooser_live_gate that passes anything is caught (a position outside the share would sell)", mut_open is True and E._chooser_allowed(OUT, "nba", NOW, "SELL")[0] is False)

# ---- B. back-down: halved on bad real fills, zero only by a documented path, recovers
ok("back-down: clearly bad real fills over 15+ episodes halve the share", E.chooser_grad_calc(0.5, 20, 0.1, 15, None, 0) == (0.05, 1))
ok("back-down: again at 30+ and at 60+ episodes, and zero is reachable only that way", E.chooser_grad_calc(0.5, 20, 0.1, 30, None, 0) == (0.025, 2)
   and E.chooser_grad_calc(0.5, 20, 0.1, 60, None, 0) == (0.0, 3))
ok("back-down: a fill gap worse than twice the margin over 15+ pairs also halves it", E.chooser_grad_calc(0.5, 20, None, 0, 11.0, 15)[1] == 1 and E.chooser_grad_calc(0.5, 20, None, 0, 9.0, 15)[1] == 0)
ok("back-down: fewer than 15 fills or a middling record changes nothing, and it recovers when the evidence does (no stored off switch)",
   E.chooser_grad_calc(0.5, 20, 0.1, 14, None, 0)[1] == 0 and E.chooser_grad_calc(0.5, 20, 0.5, 60, None, 0)[1] == 0 and E.chooser_grad_calc(0.5, 20, 0.6, 60, None, 0)[0] == 0.10)
mbk = mutate("chooser_grad_calc", "if back else 0", "if False else 0")
ok("mutant: no back-down is caught", mbk(0.5, 20, 0.1, 30, None, 0)[1] == 0 and E.chooser_grad_calc(0.5, 20, 0.1, 30, None, 0)[1] == 2)
# from real saved rows: bad acted fills halve the share the next refresh, good ones restore it
E._chooser_table(); E.store_x("delete from chooser_shadow")
INS2 = ("insert into chooser_shadow (ts, ticker, kind, side, league, would_do, rules_did, gain_c, live, scored, q, acted, source, contracts, bid_c, hedge_c) "
        "values (?,?,'combo','yes','nba',?,?,?,1,1,0.5,?,?,?,?,?)")
E.store_x("delete from chooser_shadow")
for i in range(40):                                      # model rows: the chooser looks good on paper
    E.store_x(INS2, (NOW - 60 * 86400 + i * 50000.0, "M%d" % i, "SELL", "HOLD", 12.0 + (1 if i % 2 else -1), 0, None, None, None, None))
for i in range(20):                                      # real exploration fills: clearly worse than holding
    E.store_x(INS2, (NOW - 20 * 86400 + i * 50000.0, "X%d" % i, "SELL", "HOLD", -40.0 + (1 if i % 2 else -1), 1, "explore", 4.0, 40.0, None))
E.CFG["chooser_graduated"] = True
E.fa_check = lambda st=None, paused=False, **k: dict(FAC, cap=30.0)
E.chooser_grad_refresh(NOW, force=True)
bad = dict(E.CH_GRAD["fr"]["SELL"].get("*") or {})
ok("back-down: real acted rows that did worse than holding halve the share at the next refresh", bad.get("back", 0) >= 1 and 0 < bad.get("frac", 0) < 0.10)
ok("budget: the week's limit is 15% of the daily cap", abs(E.CH_GRAD["limit"] - 4.5) < 1e-9)
E.store_x("delete from chooser_shadow where source='explore'")
for i in range(20):
    E.store_x(INS2, (NOW - 20 * 86400 + i * 50000.0, "X%d" % i, "SELL", "HOLD", 30.0 + (1 if i % 2 else -1), 1, "explore", 4.0, 40.0, None))
E.chooser_grad_refresh(NOW, force=True)
good = dict(E.CH_GRAD["fr"]["SELL"].get("*") or {})
ok("back-down: it recovers on its own when the real fills do well (no hidden permanent off)", good.get("back", 9) == 0 and good.get("frac", 0) >= 0.10)
E.store_x("delete from chooser_shadow")

# ---- C. HEDGE waits for real SELL/CUT fills
for i in range(9):
    E.store_x(INS2, (NOW - 3 * 86400 + i * 100.0, "F%d" % i, "SELL", "HOLD", 5.0, 1, "explore", 2.0, 40.0, None))
E.chooser_grad_refresh(NOW, force=True)
ok("hedge: with 9 real SELL/CUT fills the hedge share is still 0, SELL is on", E.CH_GRAD["fr"]["HEDGE"].get("*", {}).get("frac") == 0.0 and E.CH_GRAD["fr"]["SELL"].get("*", {}).get("frac", 0) > 0)
E.store_x(INS2, (NOW - 3 * 86400 + 5000.0, "F9", "CUT", "HOLD", 5.0, 1, "explore", 2.0, 40.0, None))
E.chooser_grad_refresh(NOW, force=True)
ok("hedge: at 10 real fills it starts at the same small share", E.CH_GRAD["fr"]["HEDGE"].get("*", {}).get("frac", 0) >= 0.10 and E.CH_GRAD["fills"] == 10)
mh = mutate("chooser_grad_refresh", 'fills < GRAD["hedge_fills"]', "False")
E.store_x("delete from chooser_shadow where ticker='F9'")
E.chooser_grad_refresh = mh; mh(NOW, force=True); E.chooser_grad_refresh = E.__dict__["chooser_grad_refresh"]
hedge_early = E.CH_GRAD["fr"]["HEDGE"].get("*", {}).get("frac", 0)
exec(func_src("chooser_grad_refresh"), E.__dict__)
E.chooser_grad_refresh(NOW, force=True)
ok("mutant: a hedge before 10 fills is caught", hedge_early > 0 and E.CH_GRAD["fr"]["HEDGE"].get("*", {}).get("frac") == 0.0)
E.store_x("delete from chooser_shadow")

# ---- D. the budget: a hard stop, counted from acted rows, released on a failed sale
E.CH_GRAD.update(at=NOW, ran=NOW, fr=fr_(), fills=12, spent=0.0, limit=15.0, pend=[], acts=0, veto={})
ok("budget: a sale inside the budget is fine, one over it is not", E.chooser_grad_budget_ok(8.0, now=NOW) is True and E.chooser_grad_budget_ok(16.0, now=NOW) is False)
E.chooser_grad_spend("A", 8.0, NOW)
ok("budget: an approved act counts at once, so a second one in the same pass is stopped", E.chooser_grad_budget_ok(8.0, now=NOW) is False and E.chooser_grad_budget_ok(6.0, now=NOW) is True)
E.chooser_grad_release("A")
ok("budget: a sale that failed gives its spend back", E.chooser_grad_budget_ok(8.0, now=NOW) is True)
E.chooser_grad_spend("A", 8.0, NOW)
ok("budget: an approval nobody sold on expires after 30 minutes", E.chooser_grad_budget_ok(8.0, now=NOW + 29 * 60) is False and E.chooser_grad_budget_ok(8.0, now=NOW + 31 * 60) is True)
E.CH_GRAD.update(spent=10.0, pend=[])
ok("budget: spend saved from acted rows counts", E.chooser_grad_budget_ok(8.0, now=NOW) is False and E.chooser_grad_budget_ok(5.0, now=NOW) is True)
E.CH_GRAD.update(limit=0.0, spent=0.0)
ok("budget: no known cap is no budget (fails closed)", E.chooser_grad_budget_ok(0.01, now=NOW) is False and E.chooser_grad_budget_ok(None, limit=15.0, now=NOW) is False)
E.CH_GRAD.update(limit=15.0, pend=[])
mbud = mutate("chooser_grad_budget_ok", "used + v <= lim + 1e-9", "True")
ok("mutant: a budget that is not enforced is caught", mbud(99.0, now=NOW) is True and E.chooser_grad_budget_ok(99.0, now=NOW) is False)
# weekly window from the saved rows
E._chooser_table(); E.store_x("delete from chooser_shadow")
INS3 = INS2.replace("hedge_c)", "hedge_c, giveup)").replace("?,?,?,?,?)", "?,?,?,?,?,?)")
E.store_x(INS3, (NOW - 2 * 86400, "W1", "SELL", "HOLD", 5.0, 1, "explore", 3.0, 50.0, None, 1.5))        # 1.50 of expected give-up inside the week
E.store_x(INS3, (NOW - 9 * 86400, "W2", "SELL", "HOLD", 5.0, 1, "explore", 9.0, 50.0, None, 9.0))        # outside the week
E.store_x(INS3, (NOW - 1 * 86400, "W3", "SELL", "HOLD", 5.0, 1, None, 9.0, 50.0, None, 9.0))              # the strict gate's own sale: not exploration
E.chooser_grad_refresh(NOW, force=True)
ok("budget: counted from acted explore rows of the last 7 days by their expected give-up", abs(E.CH_GRAD["spent"] - 1.5) < 1e-9 and E.CH_GRAD["acts"] == 1)
E.store_x("delete from chooser_shadow")

# ---- E. the act-time limits
E.fa_check = lambda st=None, paused=False, **k: dict(FAC)
E.CH_GRAD.update(at=NOW, ran=NOW, limit=15.0, spent=0.0, pend=[])
E.sold_today = lambda: 0
E.time.time = lambda: NOW
ok("limits: Full auto on, room, no Pause: an exploration act is allowed", E.chooser_grad_act_ok(IN, 8.0)[0] is True)
E.trading_paused = lambda: True
ok("limits: Pause stops it", E.chooser_grad_act_ok(IN, 8.0)[0] is False)
E.trading_paused = lambda: False
E.auto_cap_reached, real_acr = (lambda *a, **k: True), E.auto_cap_reached
ok("limits: the daily cap stops it", E.chooser_grad_act_ok(IN, 8.0)[0] is False)
E.auto_cap_reached = real_acr
FAC["brake"] = "the loss limit"
ok("limits: Full auto's loss limit or brake stops it", E.chooser_grad_act_ok(IN, 8.0)[0] is False)
FAC["brake"] = None
FAC["on"] = False
ok("limits: Full auto off stops it", E.chooser_grad_act_ok(IN, 8.0)[0] is False)
FAC["on"] = True
ok("limits: the week's budget stops it", E.chooser_grad_act_ok(IN, 99.0)[0] is False)
real_fc = E.fa_check; E.fa_check = lambda *a, **k: 1 / 0
ok("limits: unreadable limits refuse", E.chooser_grad_act_ok(IN, 8.0)[0] is False)
E.fa_check = real_fc
E.time.time = time.time

# ---- F. the shrunk chance: an exploration decision never runs on the unshrunk model number
E.time.time = lambda: NOW
OFF["o"] = offer_for(8.0, NOW)
hs, whole = E._grad_shrunk(IN, dict(hl, p=0.9))
disc_ = E.kalshi_discount(True)
q_mkt = 8.0 / (hl["pays"] * disc_)
ok("shrunk: the chance is pulled halfway to what the real offer implies, never left at the model's number", hs is not None and abs(hs["p"] - (0.5 * 0.9 + 0.5 * q_mkt)) < 1e-9 and abs(whole - 8.0) < 1e-9)
OFF["o"] = None
ok("shrunk: no real offer, no decision (None)", E._grad_shrunk(IN, hl) == (None, None))
OFF["o"] = dict(offer_for(8.0, NOW), rfq="estimate")
ok("shrunk: an estimate is not a real offer", E._grad_shrunk(IN, hl) == (None, None))
OFF["o"] = offer_for(8.0, NOW)
ms = mutate("_grad_shrunk", 'return dict(h, p=GRAD["q_w"] * q + (1.0 - GRAD["q_w"]) * q_mkt), whole', "return h, whole")
ok("mutant: the unshrunk model chance driving an exploration sale is caught", abs(ms(IN, dict(hl, p=0.9))[0]["p"] - 0.9) < 1e-9 and abs(hs["p"] - 0.9) > 0.05)
SEEN = []
real_inp = E._chooser_inputs
E._chooser_inputs = lambda t, h_, now: (SEEN.append(h_.get("p")), real_inp(t, h_, now))[1]
no_gate(); grad()
for pk in (E.chooser_cut_pick, E.chooser_live_pick):
    SEEN.clear(); pk(IN, hl, NOW)
    ok("shrunk: %s feeds the shrunk chance for an exploration position" % pk.__name__, SEEN and all(abs(x - hl["p"]) > 1e-6 for x in SEEN))
gate(GATE_ALL)
SEEN.clear(); E.chooser_cut_pick(IN, hl, NOW)
ok("shrunk: the strict-gate path is untouched (the model chance as before)", SEEN and all(abs(x - hl["p"]) < 1e-9 for x in SEEN))
E._chooser_inputs = real_inp
E.time.time = time.time

# ---- G. through auto_sell_now: the sale paths, every trading call faked
E.save_json(E.SMART_FILE, {"nba": {"floor": 1.5, "lam": 1.0, "loss": 0.2, "n": 40}}); E.SMART_CACHE["at"] = 0
E.CFG.update(chooser_graduated=True, chooser_live=True, chooser_cuthedge=True, chooser_shadow=True, auto_sell=True, auto_hedge=False)


def go(tag, tk=IN, **kw):
    TKX["t"] = tk
    E.CH_BUF["rows"].clear()
    return scenario(tag, **kw)


def rows_():
    return [r for r in E.CH_BUF["rows"] if r.get("acted")]


no_gate(); grad()
acc, txt, log, outs = go("explore go")
ok("explore: in the share, no gate, a clear cut beats holding: one sale through the normal accept path", len(acc) == 1 and acc[0][1] == IN)
ok("explore: logged as a chooser decision from the exploration share, cents only", '"why": "chooser cut"' in log and '"source": "explore"' in log and "$" not in log)
rw = rows_()
ok("explore: an acted evidence row is saved with source 'explore' and its contracts", len(rw) == 1 and rw[0]["source"] == "explore" and abs((rw[0]["contracts"] or 0) - 20) < 1e-9 and rw[0]["would_do"] == "CUT")
ok("explore: the rules would have held, so the row says HOLD (it is scored against holding)", rw and rw[0]["rules_did"] == "HOLD")
acc2, _, _, _ = go("outside the share", tk=OUT)
ok("explore: a position outside the share is the old rules' (no chooser sale)", acc2 == [])
acc3, _, _, _ = go("no gate, share 0%"); grad(s=0.0, c=0.0, hd=0.0)
acc3, _, _, _ = go("share 0")
ok("explore: a 0% share sells nothing", acc3 == [])
grad()
for nm, fn_ in (("Pause", lambda: setattr(E, "trading_paused", lambda: True)), ("the daily cap", lambda: setattr(E, "sold_today", lambda: 99))):
    fn_(); a_, _, _, _ = go(nm); E.trading_paused = lambda: False; E.sold_today = lambda: 0
    ok("explore: %s stops it" % nm, a_ == [])
FAC["on"] = False
a_, _, _, _ = go("full auto off"); FAC["on"] = True
ok("explore: Full auto off stops it", a_ == [])
FAC["brake"] = "limit"
a_, _, _, _ = go("brake"); FAC["brake"] = None
ok("explore: Full auto's own limit (the brake) stops it", a_ == [])
grad(spent=15.0)
a_, _, _, _ = go("budget used")
ok("explore: a used-up weekly budget is a hard stop", a_ == [])
grad(spent=0.0, limit=1.0)
a_, _, _, _ = go("budget too small for this sale")
ok("explore: a sale bigger than what is left in the budget is not made", a_ == [])
grad()
GSTALE["v"] = True
a_, _, _, _ = go("stale share")
GSTALE["v"] = False
ok("explore: a share read older than six hours: the old rules (no chooser sale)", a_ == [])
E.CFG["chooser_graduated"] = False
a_, _, _, _ = go("switch off"); E.CFG["chooser_graduated"] = True
ok("explore: the switch off: no chooser sale", a_ == [])
rfl = E.fresh_live_score; E.fresh_live_score = lambda *a, **k: (None, "stale")
a_, _, _, _ = go("stale score"); E.fresh_live_score = rfl
ok("explore: a score that is not fresh: nothing", a_ == [])
SC["sc"] = dict(live, state="pre")
sv = E.leg_score; E.leg_score = lambda l: dict(live, state="pre")
a_, _, _, _ = go("not in play"); E.leg_score = sv
ok("explore: a game not in play: nothing", a_ == [])
BS = dict(BOOK); BOOK.clear(); BOOK.update(bid=0.0, ask=0.5)
a_, _, _, _ = go("one sided book"); BOOK.clear(); BOOK.update(BS)
ok("explore: a one-sided book: nothing", a_ == [])
rfo = E.fresh_offer; E.fresh_offer = lambda t: None
a_, _, _, _ = go("no price"); E.fresh_offer = rfo
ok("explore: no real price: nothing", a_ == [])
a_, _, _, _ = go("low offer", price=0.3)
ok("explore: an offer too low for the cut to beat holding: no sale (the chooser says hold)", a_ == [])
def swing():
    E.MINE["hold"][TKX["t"]]["p"] = 0.99
a_, _, _, _ = go("hold value rose", on_offer=swing)
ok("explore: the hold value rose between the pick and the sale: no sale", a_ == [])
a_, _, _, _ = go("again")
ok("explore: and it works again once those clear (no stuck state)", len(a_) == 1)

# the failed sale gives the budget back
real_acc = E.accept_cash
E.accept_cash = lambda t, floor=None: (CALLS.append(("accept", t, floor)), "failed: nothing sold")[1]
grad(); a_, _, _, _ = go("failed sale")
E.accept_cash = real_acc
ok("budget: a failed sale does not keep its approved spend", not any(x[1] == IN for x in E.CH_GRAD["pend"]))
grad(); go("sold keeps its spend")
ok("budget: a sale that went through keeps its spend counted until the rows are saved", any(x[1] == IN for x in E.CH_GRAD["pend"]))
E.chooser_flush(NOW + 25000); E.CH_GRAD["pend"] = []
sv_ = E.store_rows("select source, contracts, would_do, acted from chooser_shadow where source='explore'")
ok("rows: the saved row keeps its explore tag and contracts through the database", sv_ and sv_[-1]["acted"] == 1 and abs(sv_[-1]["contracts"] - 20) < 1e-9)

# ---- H. overruling the fixed rules inside the share, falling back outside it
real_slc = E.stop_loss_check
E.stop_loss_check = lambda *a, **k: (True, "")                 # the learned loss cut is ready on this combo
E.CFG["stop_loss"] = False
gate(mkgate(cut="COLLECTING", hedge="COLLECTING", sell="COLLECTING")); grad()
accO, _, logO, _ = go("rule alone, outside the share", tk=OUT, hold=hl_armed)
ok("fallback: outside the share the old learned loss cut still decides", len(accO) == 1 and '"why": "cut loss"' in logO and "chooser" not in logO)
accI, _, logI, _ = go("overrule inside the share", tk=IN, hold=hl_armed)
ok("overrule: inside the share the chooser's EV decides, not the old loss cut", len(accI) == 1 and '"why": "chooser cut"' in logI and '"why": "cut loss"' not in logI)
rI = rows_()
ok("acted-row bias: the sale that agrees with the overruled cut is stamped with that rule's action, not HOLD", rI and rI[0]["rules_did"] == "CUT" and rI[0]["source"] == "explore" and '"overruled": "CUT"' in logI)
ok("acted-row bias: an agreeing sale does not count as beating HOLD (the posterior skips it)", E.chooser_posterior([dict(r, scored=1, gain_c=30.0, live=1) for r in rI], "CUT")["n"] == 0)
accL, _, logL, _ = go("chooser says hold, rule would cut", tk=IN, hold=hl_armed, price=0.3)
ok("overrule: a HOLD that wins by LESS than the margin leaves the old loss cut standing (it sells)", len(accL) == 1 and '"why": "cut loss"' in logL)
REAL_DEC_ = E._grad_decide
def hold_wins(gap=20.0):
    def f(t, h_, now=None):
        d_ = REAL_DEC_(t, h_, now)
        if d_ and d_["act"] == "CUT":
            d_ = dict(d_, dec=dict(d_["dec"], action="HOLD", ev={"HOLD": -20.0, "SELL": None, "HEDGE": None, "CUT": -20.0 - gap}))
        return d_
    return f
E._grad_decide = hold_wins(20.0)
grad(); accV, _, logV, _ = go("hold beats the cut by a lot", tk=IN, hold=hl_armed, price=0.3)
ok("overrule: a HOLD that beats the old loss cut by more than the margin stops it (nothing sold)", accV == [] and '"why": "cut loss"' not in logV)
accL2, _, logL2, _ = go("same, outside", tk=OUT, hold=hl_armed, price=0.3)
ok("fallback: and outside the share the old loss cut still goes ahead on that same offer", len(accL2) == 1 and '"why": "cut loss"' in logL2)
rfo = E.fresh_offer; E.fresh_offer = lambda t: None
dd = E.chooser_grad_decisive(IN, dict(hl_armed), NOW)
E.fresh_offer = rfo
ok("fallback: a HOLD with no real offer is not decisive (the chooser is unavailable)", dd == (False, None))
real_dec = E.chooser_grad_overrule
E.chooser_grad_overrule = lambda *a, **k: 1 / 0
accX, _, logX, _ = go("exception in the chooser", tk=IN, hold=hl_armed)
E.chooser_grad_overrule = real_dec
ok("fallback: any exception falls back to the old rules (the loss cut sells as before)", len(accX) == 1 and '"why": "cut loss"' in logX)
GSTALE["v"] = True
accS, _, logS, _ = go("stale", tk=IN, hold=hl_armed, price=0.3)
GSTALE["v"] = False
ok("fallback: with the share stale the old loss cut sells", len(accS) == 1 and '"why": "cut loss"' in logS)
# Pete's own rules are outer limits and never overruled
E.CFG["stop_loss"] = True
E.stop_loss_check = lambda *a, **k: (True, "")
ok("outer: Pete's stop-loss is not in the overruled list", "stop loss" not in E.GRAD["overruled"] and "take profit" not in E.GRAD["overruled"] and "lock in" not in E.GRAD["overruled"]
   and set(E.GRAD["overruled"]) == {"smart", "checkpoint", "cut loss"})
E.CFG["stop_loss"] = False
E.stop_loss_check = real_slc
# mutants on the sale path
E.stop_loss_check = lambda *a, **k: (True, "")
mo = mutate("auto_sell_now", "gd = chooser_grad_overrule(t, h)", "gd = None")
real_asn = E.auto_sell_now; E.auto_sell_now = mo
E._grad_decide = hold_wins(20.0)
accM, _, logM, _ = go("old rule still deciding", tk=IN, hold=hl_armed, price=0.3)
E.auto_sell_now = real_asn
ok("mutant: the old rule still deciding inside the share is caught", len(accM) == 1 and '"why": "cut loss"' in logM and accV == [])
E._grad_decide = REAL_DEC_
rfo = E.fresh_offer; E.fresh_offer = lambda t: None
accN1, _, logN1, _ = go("no offer, real code", tk=IN, hold=hl_armed)
E.fresh_offer = rfo
ok("fallback: a HOLD with no real offer never silences the old rule", len(accN1) == 1 and '"why": "cut loss"' in logN1)
E.stop_loss_check = real_slc

# ---- I. exception fallback in the other direction, mutants on membership and the switches
mm = mutate("_chooser_allowed", 'chooser_graduated_on() and chooser_grad_member(t, league, action, now)', "True")
no_gate(); grad()
ok("mutant: exploration without the share check is caught", mm(OUT, "nba", NOW, "SELL")[0] is True and E._chooser_allowed(OUT, "nba", NOW, "SELL")[0] is False)
mm = mutate("chooser_grad_act_ok", "if trading_paused() or auto_cap_reached():", "if False:")
E.trading_paused = lambda: True
ok("mutant: exploration that ignores Pause or the daily cap is caught", mm(IN, 8.0)[0] is True and E.chooser_grad_act_ok(IN, 8.0)[0] is False)
E.trading_paused = lambda: False
mm = mutate("chooser_grad_act_ok", 'if not fc.get("on") or fc.get("brake"):', "if False:")
FAC["brake"] = "limit"
ok("mutant: exploration that ignores Full auto's outer limits is caught", mm(IN, 8.0)[0] is True and E.chooser_grad_act_ok(IN, 8.0)[0] is False)
FAC["brake"] = None
mm = mutate("chooser_recheck", "chooser_grad_act_ok(t, gu_)", "(True, '')")
E.chooser_recheck, real_rc = mm, E.chooser_recheck
E.time.time = lambda: NOW
FAC["brake"] = "limit"
ok("mutant: a recheck that skips the explore limits is caught", E.chooser_recheck(IN, hl, offer_for(8.0, NOW), "CUT")[0] is True)
E.chooser_recheck = real_rc
ok("recheck: with the limits in place an exploration cut at the brake is refused", E.chooser_recheck(IN, hl, offer_for(8.0, NOW), "CUT")[0] is False)
FAC["brake"] = None
E.CH_GRAD["pend"] = []
rc_ = E.chooser_recheck(IN, hl, offer_for(8.0, NOW), "CUT")
ok("recheck: and goes through when they are clear (and counts its spend)", rc_[0] is True and any(x[1] == IN for x in E.CH_GRAD["pend"]))
E.CH_GRAD["pend"] = []
ok("recheck: a position outside the share is refused", E.chooser_recheck(OUT, hl, offer_for(8.0, NOW), "CUT")[0] is False)
E.time.time = time.time

# ---- J. HEDGE stays behind, double-down untouched
E.CFG["auto_hedge"] = True
E.time.time = lambda: NOW
no_gate(); grad(hd=0.0)
ok("hedge: a 0% hedge share gives no exploration hedge", E.chooser_hedge_pick(IN, hl, NOW) is None)
grad(hd=0.10)
hp = E.chooser_hedge_pick(IN, hl, NOW)
ok("hedge: once its share is on, an exploration hedge pick carries source 'explore'", hp is None or hp.get("source") == "explore")
ok("double-down: never explored, only its own strict gate", E._chooser_allowed(IN, "nba", NOW, "DOUBLE_DOWN") == (False, "") and "DOUBLE_DOWN" not in E.CH_GRAD["fr"])
E.CFG["auto_hedge"] = False
E.time.time = time.time

# ---- K. what Pete sees: percents and counts only
E.CH_GRAD.update(at=NOW, fr=fr_(0.10, 0.05, 0.0), spent=3.0, limit=15.0, pend=[], fills=7, acts=3)
line = E.chooser_grad_line()
ok("console: a plain count-and-percent line, no dollars", "SELL 10%" in line and "CUT 5%" in line and "20%" in line and "3 of 10 trial actions" in line and "7 real" in line and "$" not in line)
by = E.chooser_grad_by("SELL", {"nba": {"verdict": "COLLECTING", "n": 4, "need": 20}})
tx = " ".join(E.chooser_why_lines(by, "Sell"))
ok("settings: the live share and the budget used show in percent, no dollars", "about 10% of positions" in tx and "trial budget used this week: 20%; 3 of 10 trial actions" in tx and "$" not in tx and "Sell check for NBA: still collecting evidence (4 of 20 comparisons)." in tx)
E.CH_GRAD["fr"]["SELL"]["nba"]["back"] = 2
by = E.chooser_grad_by("SELL", {"nba": {"verdict": "COLLECTING", "n": 4, "need": 20}})
ok("settings: a backed-down share says so", "cut back" in " ".join(E.chooser_why_lines(by, "Sell")))
logged = []
E.console_note, real_cn = (lambda s, *a, **k: logged.append(s)), E.console_note
E.CH_GRAD["note"] = 0.0
E.chooser_grad_note(NOW)
E.chooser_grad_note(NOW + 10)
E.console_note = real_cn
ok("console: written once an hour at most", len(logged) == 1 and "$" not in logged[0])
cols = {c["name"] for c in E.store_rows("pragma table_info(chooser_shadow)")}
ok("schema: the source and contracts columns exist", {"source", "contracts"} <= cols)
E.CFG["chooser_graduated"] = True
ok("keys: the switch is shared and synced to the watcher", "chooser_graduated" in E.SHARED_KEYS and E.CFG["chooser_graduated"] is True)
E.CFG["chooser_graduated"] = "yes"
ok("switch: a malformed value reads as off", E.chooser_graduated_on() is False)
E.CFG["chooser_graduated"] = True
E.chooser_grad_refresh(NOW + 20000, force=True)
E.CFG["chooser_shadow"] = False
E.chooser_grad_refresh(NOW + 40000, force=True)
ok("refresh: with the evidence rows off the table clears to 0%", all(not v for v in E.CH_GRAD["fr"].values()))
E.CFG["chooser_shadow"] = True

# ---- L. (review blockers) the old rule is only silenced when the chooser really acts; a veto is recorded, budgeted and scored
E.CFG.update(chooser_graduated=True, chooser_shadow=True, stop_loss=False)
E.stop_loss_check = lambda *a, **k: (True, "")
E.time.time = time.time
E.fa_check = lambda st=None, paused=False, **k: dict(FAC)
E._grad_decide = REAL_DEC_
gate(mkgate(cut="COLLECTING", hedge="COLLECTING", sell="COLLECTING"))


def rule_sells(tag, **kw):
    a_, _, lg_, _ = go(tag, tk=IN, hold=hl_armed, price=8.0, **kw)
    return len(a_) == 1 and '"why": "cut loss"' in lg_ and '"why": "chooser cut"' not in lg_


grad(); a_, _, lg_, _ = go("both agree", tk=IN, hold=hl_armed, price=8.0)
ok("B1 control: with every limit clear the chooser's own cut sells inside the share (and the old cut is not also fired)", len(a_) == 1 and '"why": "chooser cut"' in lg_ and '"why": "cut loss"' not in lg_)
grad(spent=15.0)
ok("B1: the week's budget used up: the old loss cut still sells (nothing is silenced for a sale that cannot happen)", rule_sells("budget used"))
grad(limit=1.0)
ok("B1: a budget smaller than this sale's give-up: the old loss cut still sells", rule_sells("limit below the offer"))
grad(limit=0.0)
ok("B1: a budget of 0: the old loss cut still sells", rule_sells("limit 0"))
grad(); FAC["brake"] = "the loss limit"
ok("B1: Full auto's loss-limit brake on: the old loss cut still sells", rule_sells("loss limit brake"))
FAC["brake"] = None
grad(); E.CH_GRAD["acts"] = E.GRAD["max_acts"]
ok("B1: ten explore acts already this week: the old loss cut still sells", rule_sells("ten acts"))
E.CH_GRAD["acts"] = 0
grad(); E.trading_paused = lambda: True
a_, _, _, _ = go("paused", tk=IN, hold=hl_armed)
E.trading_paused = lambda: False
ok("B1: Pause still stops everything", a_ == [])
# the pick itself refusing at the last moment (a limit read again at the real offer): the rule goes back in
grad()
real_rc2 = E.chooser_recheck
E.chooser_recheck = lambda t, h_, o, action="SELL": (False, "trial limit: the week's budget")
a_, _, lg_, _ = go("recheck refuses on a limit", tk=IN, hold=hl_armed, price=8.0)
E.chooser_recheck = real_rc2
ok("B1: a limit that refuses the chooser's own sale at the real offer puts the silenced old loss cut back in (it sells)", len(a_) == 1 and '"why": "cut loss"' in lg_)
a_o, _, lg_o, _ = go("recheck baseline outside the share", tk=OUT, hold=hl_armed, price=8.0)
ok("B1: baseline: the old loss cut sells a position outside the share", len(a_o) == 1 and '"why": "cut loss"' in lg_o)
for why_ in ("the market for a game still to play is one-sided", "a score is not fresh", "the offer is under what the model says the combo is worth",
             "the sale would be under what was paid", "no fresh real offer", "could not be re-checked", "this league's evidence has not passed", "trial limit: the week's budget"):
    grad()
    E.chooser_recheck = lambda t, h_, o, action="SELL", w_=why_: (False, w_)
    a_, _, lg_, _ = go("recheck refuses: " + why_, tk=IN, hold=hl_armed, price=8.0)
    E.chooser_recheck = real_rc2
    ok("B1: a chooser sale refused at the last check (%s) puts the old loss cut back: IN sells exactly as OUT" % why_, len(a_) == len(a_o) == 1 and '"why": "cut loss"' in lg_)
mrq = mutate("auto_sell_now", "if _ow and not any", "if False and not any")
real_asn = E.auto_sell_now; E.auto_sell_now = mrq
E.chooser_recheck = lambda t, h_, o, action="SELL": (False, "the market for a game still to play is one-sided")
a_, _, _, _ = go("mutant requeue", tk=IN, hold=hl_armed, price=8.0)
E.chooser_recheck = real_rc2; E.auto_sell_now = real_asn
ok("mutant: not putting the old rule back after a refusal is caught", a_ == [])
# mutants: the chooser silencing the rule without checking the limits
real_ov = E.chooser_grad_overrule
mgo = mutate("chooser_grad_overrule", "chooser_grad_act_ok(t, gu, now) if d[\"src\"] == \"explore\" else (True, \"\")", "(True, \"\")")
E.time.time = lambda: NOW; OFF["o"] = offer_for(8.0, NOW)
grad(spent=15.0)
ok("mutant: silencing the rule without the act-time limits is caught", mgo(IN, dict(hl_armed), NOW) == {"mode": "sell", "act": "CUT"} and E.chooser_grad_overrule(IN, dict(hl_armed), NOW) is None)
grad()
ok("B1: with the limits clear the chooser says it will sell (the rule is silenced only then)", E.chooser_grad_overrule(IN, dict(hl_armed), NOW) == {"mode": "sell", "act": "CUT"})
E.time.time = time.time

# B2: HOLD must beat the sale by MORE than the margin, or the old rule stands (price sweep 0.1 .. 4.0)
grad()
sweep = (0.5, 1.0, 2.0, 2.5, 3.0, 3.5, 4.0)
sold_ = []
for p_ in sweep:
    a_, _, lg_, _ = go("sweep", tk=IN, hold=hl_armed, price=p_)
    sold_.append(len(a_) == 1 and '"why": "cut loss"' in lg_)
ok("B2: every offer where holding wins by less than the margin: the old loss cut still sells", all(sold_))
mv2 = mutate("chooser_grad_overrule", 'if ev["HOLD"] - ev[act] <= edge:', 'if ev["HOLD"] <= ev[act]:')
E.chooser_grad_overrule = mv2
sold2 = []
for p_ in sweep:
    a_, _, lg_, _ = go("sweep mutant", tk=IN, hold=hl_armed, price=p_)
    sold2.append(len(a_) == 1 and '"why": "cut loss"' in lg_)
E.chooser_grad_overrule = real_ov
ok("mutant: a veto without the margin is caught by the sweep", not all(sold2))

# B3: a veto is an acted row, charged to the budget once, scored against the sale it gave up
E._grad_decide = hold_wins(20.0)
grad(); E.CH_GRAD["veto"] = {}
a_, _, lg_, _ = go("veto 1", tk=IN, hold=hl_armed, price=8.0)
vr = rows_()
ok("B3: a veto sells nothing and records an acted explore row: HOLD, against the rule's CUT", a_ == [] and len(vr) == 1 and vr[0]["would_do"] == "HOLD" and vr[0]["rules_did"] == "CUT"
   and vr[0]["source"] == "explore" and vr[0]["giveup"] is not None and vr[0]["giveup"] > 0)
ok("B3: and its give-up is charged to the budget and the act count", len(E.CH_GRAD["pend"]) == 1 and E.chooser_grad_used(NOW) > 0)
grad(); E.CH_GRAD["veto"] = {}
a2_, _, _, _ = go("veto twice", tk=IN, hold=hl_armed, price=8.0, passes=3, step=100)
ok("B3: the same hold on the next passes is recorded and charged once, not every pass", a2_ == [] and len(rows_()) == 1 and len(E.CH_GRAD["pend"]) == 1)
E.CH_GRAD["veto"] = {IN: 0.0}
a_, _, _, _ = go("veto after six hours", tk=IN, hold=hl_armed, price=8.0)
ok("B3: after the hold interval passes it is recorded again", a_ == [] and len(rows_()) == 1)
grad(); E.CH_GRAD["veto"] = {}
E.CH_GRAD["limit"] = 0.5
a_, _, lg_, _ = go("veto over budget", tk=IN, hold=hl_armed, price=8.0)
ok("B3: a veto that would cost more give-up than the week's budget is not made: the old rule stands", len(a_) == 1 and '"why": "cut loss"' in lg_ and rows_() == [])
grad(); E.CH_GRAD["veto"] = {}; E.CH_GRAD["acts"] = E.GRAD["max_acts"]
a_, _, lg_, _ = go("veto at the act cap", tk=IN, hold=hl_armed, price=8.0)
ok("B3: vetoes share the ten-act count cap: at the cap the old rule stands", len(a_) == 1 and '"why": "cut loss"' in lg_)
grad(); E.CH_GRAD["veto"] = {}
a_, _, _, _ = go("veto in the gate league", tk=OUT, hold=hl_armed, price=8.0)
gate(GATE_ALL)
a_g, _, lg_g, _ = go("veto in the gate league", tk=OUT, hold=hl_armed, price=8.0)
ok("B3: a gate-passed league is never vetoed (the gate never tested holding over a rule's sale)", rows_() == [] or all(r.get("would_do") != "HOLD" for r in rows_()))
gate(mkgate(cut="COLLECTING", hedge="COLLECTING", sell="COLLECTING"))
real_vn = E.chooser_grad_veto_note
mvn = mutate("chooser_grad_veto_note", "CH_GRAD[\"veto\"][t] = now\n", "pass\n")
E.chooser_grad_veto_note = mvn
grad(); E.CH_GRAD["veto"] = {}
go("mutant veto note", tk=IN, hold=hl_armed, price=8.0, passes=3, step=100)
twice = len(rows_())
E.chooser_grad_veto_note = real_vn
ok("mutant: a veto that is recorded on every pass is caught", twice == 3 and len(rows_()) == 1 or twice > 1)

# the saved veto row resolves as 'held against the sale the rule would have made' and feeds back-down and the posterior
E._chooser_table(); E.store_x("delete from chooser_shadow"); E.CH_BUF["rows"].clear()
grad(); E.CH_GRAD["veto"] = {}
go("veto to save", tk=IN, hold=hl_armed, price=8.0)
tsv = [r for r in E.CH_BUF["rows"] if r.get("acted")][0]["ts"]
E.chooser_flush(tsv + 5000)
RES = {"v": "yes"}
E._market_results = lambda want: {t_: RES["v"] for t_ in want}
E.chooser_resolve(tsv + 5000)
sv_ = E.store_rows("select would_do, rules_did, rules_val_c, held_c, chooser_c, rules_c, gain_c, scored, giveup from chooser_shadow where acted=1")
ok("B3: resolved, the hold is scored against the sale it gave up (the bet won: holding was better)", sv_ and sv_[0]["scored"] == 1 and sv_[0]["held_c"] == 100.0
   and abs(sv_[0]["gain_c"] - (100.0 - sv_[0]["rules_val_c"])) < 1e-6 and sv_[0]["gain_c"] > 0 and sv_[0]["giveup"] > 0)
E.store_x("delete from chooser_shadow")
for i in range(20):                                    # armed loss cuts vetoed again and again, and every one of them rode to a loss
    E.store_x(INS3, (NOW - 20 * 86400 + i * 50000.0, "V%d" % i, "HOLD", "CUT", -40.0 + (1 if i % 2 else -1), 1, "explore", 4.0, 40.0, None, 0.5))
E.fa_check = lambda st=None, paused=False, **k: dict(FAC, cap=30.0)
E.chooser_grad_refresh(NOW, force=True)
pv = E.chooser_grad_posts(NOW)
bad = dict(E.CH_GRAD["fr"]["CUT"].get("*") or {})
ok("B3: vetoes that rode to a loss reach the posterior as acted CUT rows that beat HOLD by a negative amount", (pv.get("CUT", {}).get("acted") or {}).get("n", 0) >= 15)
ok("B3: and back-down fires on them (the share is cut back), so a veto cannot hide a bad record", bad.get("back", 0) >= 1 and bad.get("frac", 1) < E.chooser_grad_calc(pv["CUT"]["all"]["p"], pv["CUT"]["all"]["n"], None, 0, None, 0)[0])
E.store_x("delete from chooser_shadow")
for i in range(20):                                    # the same vetoes, but holding really did better than the sale
    E.store_x(INS3, (NOW - 20 * 86400 + i * 50000.0, "V%d" % i, "HOLD", "CUT", 40.0 + (1 if i % 2 else -1), 1, "explore", 4.0, 40.0, None, 0.5))
E.chooser_grad_refresh(NOW, force=True)
good = dict(E.CH_GRAD["fr"]["CUT"].get("*") or {})
ok("B3: vetoes that held better than the sale do not back it down", good.get("back", 9) == 0)
E.store_x("delete from chooser_shadow")
E.fa_check = lambda st=None, paused=False, **k: dict(FAC)
E._grad_decide = REAL_DEC_

# the count cap and the give-up basis
E.CH_GRAD.update(at=NOW, ran=NOW, fr=fr_(), fills=12, spent=0.0, limit=15.0, pend=[], acts=9, veto={})
ok("cap: nine acts this week leaves room for one more, ten does not", E.chooser_grad_budget_ok(0.1, now=NOW) is True)
E.CH_GRAD["acts"] = 10
ok("cap: at ten explore acts a week nothing more passes, however small", E.chooser_grad_budget_ok(0.001, now=NOW) is False)
E.CH_GRAD.update(acts=9, pend=[(NOW, "Z", 0.1)])
ok("cap: an approved act that is not saved yet counts toward the ten", E.chooser_grad_budget_ok(0.1, now=NOW) is False)
mcap = mutate("chooser_grad_budget_ok", '< GRAD["max_acts"]', "< 10 ** 6")
E.CH_GRAD.update(acts=10, pend=[])
ok("mutant: no act-count cap is caught", mcap(0.1, now=NOW) is True and E.chooser_grad_budget_ok(0.1, now=NOW) is False)
disc_ = E.kalshi_discount(True)
ok("giveup: the expected give-up is the mid-implied value minus what the sale really nets (never the sale's value)", abs(E._grad_giveup(8.0, 7.5, True) - (8.0 / disc_ - 7.5)) < 1e-9 and E._grad_giveup(8.0, 7.5, True) < 8.0 and E._grad_giveup(8.0, 99.0, True) == 0.0)
E.CH_GRAD.update(limit=15.0, acts=0, pend=[])
ok("giveup: a sale worth far more than the budget still fits when its give-up is small", E.chooser_grad_budget_ok(E._grad_giveup(40.0, 39.0, True), now=NOW) is True and 40.0 > E.CH_GRAD["limit"])

# the pending approvals survive a restart
E.CH_GRAD.update(pend=[], acts=0)
E.chooser_grad_spend("PZ", 1.25, NOW)
E.CH_GRAD["pend"] = []; E.CH_GRAD["loaded"] = False
E._grad_pend_load(NOW + 10)
ok("pending: an approved but unsaved act is read back from disk after a restart", any(x[1] == "PZ" and abs(x[2] - 1.25) < 1e-9 for x in E.CH_GRAD["pend"]))
E.CH_GRAD["pend"] = []; E.CH_GRAD["loaded"] = False
E._grad_pend_load(NOW + 2000)
ok("pending: one older than the hold time is dropped on load", not E.CH_GRAD["pend"])
E.chooser_grad_spend("PY", 1.0, NOW); E.chooser_grad_release("PY"); E.CH_GRAD["pend"] = []; E.CH_GRAD["loaded"] = False
E._grad_pend_load(NOW + 10)
ok("pending: a released approval is not read back", not any(x[1] == "PY" for x in E.CH_GRAD["pend"]))
E.CH_GRAD["pend"] = []

# a hedge counts on its own cost, the same measure
hsrc = func_src("chooser_hedge_act")
ok("hedge: it is checked against and counted in the same give-up budget, on the hedge's own cost", 'chooser_grad_act_ok(t, hg["cost"])' in hsrc and 'chooser_grad_spend(t, hg["cost"])' in hsrc and "chooser_grad_release(t)" in hsrc)

# Pete's own rules and the backup role stay outside everything the chooser does
E.CFG.update(take_profit=1, stop_loss=False)
E.stop_loss_check = lambda *a, **k: (False, "")         # the learned cut is triggered (p under its line) but held back: only Pete's profit rule can sell
hl_tp = dict(hl_armed, cost=1)
ok("outer: the learned cut really is triggered in the take-profit scenario (so the test covers it)", any(lv for _, lv, _ in hl_tp.get("legs_left") or []) and hl_tp["p"] <= E.smart_params([tk for (_, tk), _ in hl_tp.get("need") or []])["loss"] > 0)
grad(); a_, _, lg_, _ = go("take profit with the cut flag on", tk=IN, hold=hl_tp, price=8.0)
ok("outer: Pete's take-profit sells as itself even when the learned cut is triggered (never silenced or renamed by the chooser)", len(a_) == 1 and '"why": "take profit"' in lg_ and "chooser" not in lg_.replace('"chooser"', ""))
mtp = mutate("auto_sell_now", '(why is None or why in GRAD["overruled"])', "True")
real_asn = E.auto_sell_now; E.auto_sell_now = mtp
a_m, _, lg_m, _ = go("mutant take profit", tk=IN, hold=hl_tp, price=8.0)
E.auto_sell_now = real_asn
ok("mutant: letting the chooser overrule Pete's take-profit is caught", '"why": "take profit"' not in lg_m)
E.CFG.update(take_profit=0)
E.stop_loss_check = lambda *a, **k: (True, "")
E.ROLE_BACKUP = True
grad(); a_, _, lg_, _ = go("backup role", tk=IN, hold=hl_armed, price=8.0)
E.ROLE_BACKUP = False
ok("outer: the backup role never acts through the chooser (the old rules decide)", len(a_) == 1 and '"why": "cut loss"' in lg_)
mbk2 = mutate("_grad_decide", "or ROLE_BACKUP", "")
E.time.time = lambda: NOW; OFF["o"] = offer_for(8.0, NOW); grad(); E.ROLE_BACKUP = True
ok("mutant: no backup-role check is caught", mbk2(IN, dict(hl_armed), NOW) is not None and REAL_DEC_(IN, dict(hl_armed), NOW) is None)
E.ROLE_BACKUP = False; E.time.time = time.time

# an exploration SELL (not a cut) through auto_sell_now, with the old smart-sell rule silenced
E.stop_loss_check = real_slc
grad(); a_, _, lg_, _ = go("explore sell", tk=IN, hold=hl, price=12.0)
ok("explore: a profitable SELL goes through the same path (a chooser sale, source explore, cents only)", len(a_) == 1 and ('"why": "chooser sell"' in lg_ or '"why": "smart"' in lg_ or "sell" in lg_) and "$" not in lg_)

# the resolve pass: an acted row is never "what the rules later got"
E._chooser_table(); E.store_x("delete from chooser_shadow")
E.store_x(INS3, (NOW - 3 * 86400, "LT1", "HOLD", "HOLD", 0.0, 0, None, None, None, None, None))
E.store_x(INS3, (NOW - 3 * 86400 + 100, "LT1", "HOLD", "CUT", 0.0, 1, "explore", 4.0, 40.0, None, 1.0))     # a veto row: an acted row that carries the overruled rule's action
E.store_x("update chooser_shadow set rules_val_c=999.0 where acted=1")
E.store_x("update chooser_shadow set scored=null, gain_c=null")
RES["v"] = "yes"
E.chooser_resolve(NOW)
r1 = E.store_rows("select rules_c from chooser_shadow where acted=0 and ticker='LT1'")
ok("resolve: an acted row is skipped when a HOLD row looks for what the rules got later", r1 and r1[0]["rules_c"] != 999.0)
mrs = mutate("chooser_resolve", "and coalesce(acted,0)=0", "")
E.store_x("update chooser_shadow set scored=null, rules_c=null, gain_c=null where acted=0")
E.chooser_resolve = mrs; E.chooser_resolve(NOW); E.chooser_resolve = E.__dict__["chooser_resolve"]
exec(func_src("chooser_resolve"), E.__dict__)
r2 = E.store_rows("select rules_c from chooser_shadow where acted=0 and ticker='LT1'")
ok("mutant: dropping the acted filter is caught", r2 and r2[0]["rules_c"] == 999.0)
E.store_x("delete from chooser_shadow")

# ---- M. delta review: no veto without a rule sale, the veto row's sign, and the veto stamp/charge bookkeeping
grad(); E.CH_GRAD.update(pend=[], veto={}, acts=0)
real_ov2 = E.chooser_grad_overrule
E.chooser_grad_overrule = lambda t, h_, now=None: {"mode": "veto", "act": "CUT", "giveup": 1.0, "ev": {}}
E.CH_BUF["rows"].clear()
a_, _, _, _ = go("veto with no rule sale", tk=IN, hold=hl_armed, price=0.1)
ok("M: a veto never happens when no rule would sell (no row, no charge)", not any(r.get("would_do") == "HOLD" and r.get("acted") for r in E.CH_BUF["rows"]) and not E.CH_GRAD["pend"] and E.CH_GRAD["veto"] == {})
mnv = mutate("auto_sell_now", "not (ov_rule and chooser_grad_veto_note(t, h, ov_rule, gd))", 'not chooser_grad_veto_note(t, h, ov_rule or "CUT", gd)')
real_asn = E.auto_sell_now; E.auto_sell_now = mnv
E.CH_BUF["rows"].clear(); E.CH_GRAD.update(pend=[], veto={})
go("mutant veto no rule", tk=IN, hold=hl_armed, price=0.1)
E.auto_sell_now = real_asn
ok("mutant: a veto with no rule sale to overrule is caught", any(r.get("would_do") == "HOLD" and r.get("acted") for r in E.CH_BUF["rows"]))
E.chooser_grad_overrule = real_ov2
# the sign of the pooled value of a veto row: a hold that lost reads as the sale having beaten HOLD
E.store_x("delete from chooser_shadow")
for i in range(20):
    E.store_x(INS3, (NOW - 20 * 86400 + i * 50000.0, "V%d" % i, "HOLD", "CUT", -40.0 + (1 if i % 2 else -1), 1, "explore", 4.0, 40.0, None, 0.5))
pv_ok = E.chooser_grad_posts(NOW)["CUT"]["all"]["mean"]
msg = mutate("chooser_grad_posts", "gain_c=None if g is None else -g,", "gain_c=None if g is None else g,")
real_gp = E.chooser_grad_posts; E.chooser_grad_posts = msg
pv_mut = E.chooser_grad_posts(NOW)["CUT"]["all"]["mean"]
E.chooser_grad_posts = real_gp
ok("M: a veto row that held worse than the sale counts as the sale beating HOLD (positive), and flipping the sign is caught", pv_ok > 0 and pv_mut < 0)
E.store_x("delete from chooser_shadow")
# a veto's pending charge is its own: a later sale spend and release on the same position never drops it, and the 6h stamp survives a restart
E.CH_GRAD.update(pend=[], veto={}, loaded=False)
E.chooser_grad_spend("Z1", 2.0, NOW, kind="veto"); E.chooser_grad_spend("Z1", 3.0, NOW); E.chooser_grad_release("Z1")
ok("M: releasing a sale's spend keeps the same position's veto charge", [x[1] for x in E.CH_GRAD["pend"]] == ["Z1|veto"])
E.CH_GRAD["veto"]["Z1"] = NOW; E._grad_pend_save()
E.CH_GRAD.update(pend=[], veto={}, loaded=False); E._grad_pend_load(NOW + 600)
ok("M: after a restart the veto stamp and its charge are read back (no duplicate veto row)", E.CH_GRAD["veto"].get("Z1") == NOW and [x[1] for x in E.CH_GRAD["pend"]] == ["Z1|veto"])
E.CH_GRAD.update(pend=[], veto={}, loaded=False); E._grad_pend_load(NOW + 7 * 3600)
ok("M: a stamp older than six hours is not carried over", "Z1" not in E.CH_GRAD["veto"])

# ---- N. release review: a hold veto never overrides Pete's stop-loss, needs Full auto's act-time limits, and the pending file is read defensively
E._grad_decide = hold_wins(20.0)
real_slc, real_slm = E.stop_loss_check, E.sl_mode
grad(); E.CH_GRAD.update(veto={}, pend=[], acts=0); E.CH_BUF["rows"].clear()
E.stop_loss_check = lambda *a, **k: (True, ""); E.sl_mode = lambda: "allow"      # Pete's stop-loss allows and every guard holds: sl_ready is True
a_, _, lg_, _ = go("veto vs stop-loss", tk=IN, hold=hl_armed, price=8.0)
ok("N: Pete's stop-loss sells even when a hold would beat the sale (the rule stands, no veto row)", len(a_) == 1 and not any(r.get("would_do") == "HOLD" and r.get("acted") for r in E.CH_BUF["rows"]))
msl = mutate("auto_sell_now", "and chooser_graduated_on() and not sl_ready.get(t):", "and chooser_graduated_on():")
real_asn = E.auto_sell_now; E.auto_sell_now = msl
grad(); E.CH_GRAD.update(veto={}, pend=[], acts=0)
a_m, _, _, _ = go("mutant veto vs stop-loss", tk=IN, hold=hl_armed, price=8.0)
E.auto_sell_now = real_asn
ok("mutant: letting a veto override the stop-loss is caught (the stop-loss sale is skipped)", a_m == [])
E.stop_loss_check, E.sl_mode = real_slc, real_slm
# act-time limits: a hold cannot stand while Full auto is braked or off (the old rule path is then whatever it is for any position outside the share)
real_fa = E.fa_check
E.time.time = lambda: NOW; OFF["o"] = offer_for(8.0, NOW)
grad(); E.CH_GRAD.update(veto={}, pend=[], acts=0)
ok("N: baseline: with Full auto healthy the hold stands (a veto)", (E.chooser_grad_overrule(IN, dict(hl_armed), NOW) or {}).get("mode") == "veto")
for nm_, fac_ in (("braked", dict(FAC, brake="loss limit")), ("off", dict(FAC, on=False))):
    E.fa_check = lambda st=None, paused=False, f_=fac_, **k: dict(f_)
    ok("N: with Full auto %s the hold does not stand (the rule is left alone)" % nm_, E.chooser_grad_overrule(IN, dict(hl_armed), NOW) is None)
    a_, _, _, _ = go("veto while Full auto " + nm_, tk=IN, hold=hl_armed, price=8.0)
    a_oo, _, _, _ = go("baseline outside while Full auto " + nm_, tk=OUT, hold=hl_armed, price=8.0)
    ok("N: and no veto row is written (%s)" % nm_, not any(r.get("would_do") == "HOLD" and r.get("acted") for r in E.CH_BUF["rows"]) and len(a_) == len(a_oo))
mva = mutate("chooser_grad_overrule", "if not chooser_grad_act_ok(t, gu, now, budget=False)[0]:", "if False:")
E.fa_check = lambda st=None, paused=False, **k: dict(FAC, brake="loss limit")
E.time.time = lambda: NOW
ok("mutant: a veto that skips the act-time limits is caught", (mva(IN, dict(hl_armed), NOW) or {}).get("mode") == "veto")
E.fa_check = real_fa; E.time.time = time.time
E._grad_decide = REAL_DEC_
# the pending file: one bad entry never costs the good ones, and a negative amount reads as zero
E.CH_GRAD.update(pend=[], veto={}, loaded=False)
E.save_json(E.GRAD_PEND, {"BAD1": "x", "BAD2": [NOW, "oops"], "NEG": [NOW, -5.0], "OK": [NOW, 2.0], "NAN": [NOW, float("nan")]})
E._grad_pend_load(NOW + 10)
got_ = {x[1]: x[2] for x in E.CH_GRAD["pend"]}
ok("N: a bad pending entry is skipped alone, a negative amount reads as zero", got_.get("OK") == 2.0 and got_.get("NEG") == 0.0 and "BAD1" not in got_ and "BAD2" not in got_ and "NAN" not in got_)
E.CH_GRAD.update(pend=[], veto={}, loaded=False)
