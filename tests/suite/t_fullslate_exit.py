# CHECK: group=engine
# The full-slate combo's EXIT policy (issue #210). A pure decision (fs_exit_decision) from the legs still open, their win chances, the
# net-of-fee bid, how many games are in play, a fresh score and a two-sided book. ONE rule, measured by tools/fullslate_exit_sim.py: sell
# the whole thing only when the net bid is above what holding is worth by the model-error margin AND above what it cost. Covered here:
#   A  scenario tables (early hold, midway, late, final game live, stale score, one-sided book, nobody bids, under cost)
#   B  invariants over many random states: never a sale on a stale score or a one-sided book, never at a loss, never under the margin,
#      always the whole position, a better bid never turns a sale into a hold, no hedge action, no dollar sign in any text
#   C  mutants: each rule weakened on purpose must change at least one answer (so the tables really check the rule)
#   D  the real path (auto_sell_now with a full-slate combo held): the REAL net bid decides, the estimate never sells, stale / one-sided /
#      below-floor = no sale, a sale then waits (kept in the database), the loss-cut machinery and the hedge never touch it, one try only
#      on the offer that was approved (no retries, no Flexible price), the line is grossed up by the fee
#   E  the kill switch off: a held full-slate ticket is STILL recognised and never dumped by the ordinary rules; a plain combo is unchanged
import os, re, time, tempfile, json, math, random, importlib.util
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
spec = importlib.util.spec_from_file_location("E", "wahome/engine.py"); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
E.store_open(os.path.join(tempfile.mkdtemp(), "h.db")); E.HERE = tempfile.mkdtemp()
E.SELL_LOG = os.path.join(E.HERE, "sells.jsonl"); E.HEDGES = os.path.join(E.HERE, "hedges.json")
E.ORDER_LEDGER = os.path.join(E.HERE, "orders.json"); E.MAIN_SAVED = os.path.join(E.HERE, "main.json")
E.DISCOUNT_FILE = os.path.join(E.HERE, "disc.json")
ok = lambda n, c, *why: print(("PASS " if c else "FAIL ") + n + ("" if c or not why else f" {why}"))
P = E.fs_params()


def S(q, bid, n=14, cost=2.0, pays=1000.0, live=0, fresh=True, two=True):
    return dict(n_total=n, q=q, live_n=live, cost=cost, pays=pays, bid_net=bid, fresh=fresh, two_sided=two)


def D(s, prm=None):
    return E.fs_exit_decision(s, prm)


V3 = 1000 * .7 * .65 * .6                         # fair value with three legs left (273); margin 3%
V6 = 1000 * .65 ** 6                              # six left (75.4); margin 6%
# ---- A. scenario tables: (name, state, expected state, action)
TABLE = [
    ("early: 3 of 14 won, a big bid", S([.6] * 11, 500), "ALIVE_EARLY", "hold"),
    ("early: 6 of 14 won, even a great bid", S([.6] * 8, 900), "ALIVE_EARLY", "hold"),
    ("midway: 8 of 14 won but the bid is under what holding is worth", S([.65] * 6, V6 * 0.9), "MIDWAY", "hold"),
    ("midway: bid just over fair value but inside the margin is held", S([.65] * 6, V6 * 1.02), "MIDWAY", "hold"),
    ("midway: bid over fair value plus the margin sells it all", S([.65] * 6, V6 * 1.10), "MIDWAY", "sell"),
    ("midway: over the margin but under what it cost: held (profit lock only)", S([.65] * 6, V6 * 1.2, cost=V6 * 1.5), "MIDWAY", "hold"),
    ("midway: bid 40% under fair is held", S([.65] * 6, V6 * 0.60), "MIDWAY", "hold"),
    ("late: bid over fair value plus the margin sells all", S([.7, .65, .6], V3 * 1.04), "LATE", "sell"),
    ("late: bid inside the margin is held", S([.7, .65, .6], V3 * 1.02), "LATE", "hold"),
    ("late: bid just under fair value is held (selling would give money up)", S([.7, .65, .6], V3 * 0.97), "LATE", "hold"),
    ("late: bid far under fair is ridden", S([.7, .65, .6], V3 * 0.5), "LATE", "hold"),
    ("late: the bid is under what it cost: no sale (profit lock only)", S([.7, .65, .6], V3 * 1.1, cost=400), "LATE", "hold"),
    ("late: stale score on a game in play: no sale", S([.7, .65, .6], V3 * 1.2, live=1, fresh=False), "LATE", "hold"),
    ("late: one-sided book on a game left: no sale", S([.7, .65, .6], V3 * 1.2, two=False), "LATE", "hold"),
    ("late: nobody bids: no sale", S([.7, .65, .6], 0.0), "LATE", "hold"),
    ("final game live, bid over fair plus the margin: sell all", S([.7], 700 * 1.04, live=1), "FINAL", "sell"),
    ("final game live, bid at fair: ride it", S([.7], 700 * 1.0, live=1), "FINAL", "hold"),
    ("final game live, bid under fair: ride it", S([.7], 700 * 0.9, live=1), "FINAL", "hold"),
    ("final game NOT yet live is an ordinary late state", S([.7], 700 * 1.04), "LATE", "sell"),
    ("final game live but stale score: no sale", S([.7], 900, live=1, fresh=False), "FINAL", "hold"),
]
for name, s, st, act in TABLE:
    d = D(s)
    ok(f"A {name}", d["state"] == st and d["action"] == act and d["frac"] == (1.0 if act == "sell" else 0.0), (d["state"], d["action"], d["frac"], d["reason"]))
ok("A unreadable inputs hold, say so, and never raise", all(D(x)["action"] == "hold" and D(x)["state"] == "UNKNOWN" for x in
   ({}, None, S([], 10), S([0.0], 10), S([1.5], 10), S([.5], float("nan")), S([.5], 10, cost=0), S([.5], 10, pays=-1), dict(S([.5], 10), q="x"))))
ok("A every decision says what it did in plain English with the count won", all(re.search(r"\d+ of 14 games won", D(s)["reason"]) for _, s, _, a in TABLE if s["bid_net"] > 0 and s["fresh"] and s["two_sided"] and D(s)["state"] != "ALIVE_EARLY"))
ok("A the sale wording says how far over holding it is and that it locks in a profit", re.match(r"Selling all: 11 of 14 games won, and the bid is \d+% over what holding is worth", D(S([.7, .65, .6], V3 * 1.06))["reason"]) is not None, D(S([.7, .65, .6], V3 * 1.06))["reason"])
ok("A the reasons carry no dollar sign", all("$" not in D(s)["reason"] for _, s, _, _ in TABLE))
ok("A the decision never offers a hedge or a part-sale (no such action exists any more)", all(D(s)["action"] in ("hold", "sell") for _, s, _, _ in TABLE))

# the model-error margin: stated, bounded, grows with the games left and the games in play, never under the buy gate's own edge
ok("A the error number is clamped to its bounds", E.fs_params({"err_leg": 99})["err_leg"] == P["err_hi"] and E.fs_params({"err_leg": -4})["err_leg"] == P["err_lo"] and E.fs_params({"nope": 5}).get("nope") is None)
ok("A the least margin is never under the buy gate's own edge", E.fs_params({"min_margin": 0.0})["min_margin"] >= E.FS["min_edge"] and P["min_margin"] > 0.02)
m = lambda r, live=0: D(S([.9] * r, 1.0, live=live))["margin"]
ok("A more games left = a wider margin (error compounds over the legs)", m(1) <= m(3) <= m(6) <= m(10), (m(1), m(3), m(6), m(10)))
ok("A games in play widen it, and it never passes its ceiling", m(6, 3) >= m(6, 0) and max(m(r, r) for r in range(1, 15)) <= P["max_margin"] + 1e-12)
ok("A the margin is at least its floor", min(m(r) for r in range(1, 15)) >= P["min_margin"] - 1e-12)
ok("A the decision reports the fair value and the line it would sell at", D(S([.7, .65, .6], 10))["v"] is not None and D(S([.7, .65, .6], 10))["min_bid"] >= V3 * 1.03 - 1e-9)

# ---- B. invariants over random states
rng = random.Random(204)
bad_stale = bad_one = bad_loss = bad_marg = bad_whole = bad_mono = bad_txt = bad_act = 0
n_sell = n_hold = 0
for _ in range(6000):
    r = rng.randint(1, 9)
    n = max(r + rng.randint(0, 9), 6)
    r = min(r, n)
    q = [rng.uniform(0.55, 0.97) for _ in range(r)]
    cost = rng.uniform(1, 6)
    qp = math.prod(q)
    pays = cost * rng.uniform(0.5, 30) / qp
    bid = pays * qp * rng.uniform(0.5, 1.3)
    live = rng.randint(0, min(r, 3))
    s = S(q, bid, n=n, cost=cost, pays=pays, live=live, fresh=rng.random() > 0.2, two=rng.random() > 0.2)
    d = D(s)
    if d["action"] not in ("hold", "sell"):
        bad_act += 1
    if d["action"] == "sell":
        n_sell += 1
        if not s["fresh"]:
            bad_stale += 1
        if not s["two_sided"]:
            bad_one += 1
        if bid < cost * (1 + P["min_gain"]) - 1e-9:
            bad_loss += 1
        if bid < d["v"] * (1 + max(d["margin"], P["min_margin"])) - 1e-9:
            bad_marg += 1
        if d["frac"] != 1.0:
            bad_whole += 1
        if D(dict(s, bid_net=bid * 1.1))["action"] != "sell":
            bad_mono += 1
    else:
        n_hold += 1
    if "$" in d["reason"] or re.search(r"\d+\.\d{2}\b", d["reason"]):
        bad_txt += 1
ok("B over 6000 random states, both actions came up", n_sell > 100 and n_hold > 300, (n_sell, n_hold))
ok("B never a sale on a stale score", bad_stale == 0, bad_stale)
ok("B never a sale on a one-sided book", bad_one == 0, bad_one)
ok("B never a sale at a loss: only above what it cost", bad_loss == 0, bad_loss)
ok("B never a sale under fair value plus the margin (net of fee, so selling beats holding by more than the model could be wrong)", bad_marg == 0, bad_marg)
ok("B a sale is always the whole position", bad_whole == 0, bad_whole)
ok("B a better bid never turns a sale into a hold", bad_mono == 0, bad_mono)
ok("B no action but hold or sell", bad_act == 0, bad_act)
ok("B no reason has a dollar sign or a money figure", bad_txt == 0, bad_txt)

# ---- C. mutants: a rule weakened must change an answer in the tables or the random states
SRC = open("wahome/engine.py", encoding="utf-8").read()
a = SRC.index("def fs_exit_decision"); b = SRC.index("\ndef fs_identity")
FN = SRC[a:b]
FSRC = SRC[SRC.index("def fs_params"):SRC.index("def fullslate_make")] + FN
cases = [(s, D(s)) for _, s, _, _ in TABLE]
rng2 = random.Random(7)
for _ in range(3000):
    r = rng2.randint(1, 9); n = max(6, r + rng2.randint(0, 9)); r = min(r, n)
    q = [rng2.uniform(0.55, 0.97) for _ in range(r)]; qp = math.prod(q); cost = rng2.uniform(1, 6)
    pays = cost * rng2.uniform(0.5, 30) / qp
    s = S(q, pays * qp * rng2.uniform(0.5, 1.3), n=n, cost=cost, pays=pays, live=rng2.randint(0, 2), fresh=rng2.random() > 0.15, two=rng2.random() > 0.15)
    cases.append((s, D(s)))
MUT = {
    "no stale-score guard": ('if not s.get("fresh"):', 'if False:'),
    "no one-sided-book guard": ('if not s.get("two_sided"):', 'if False:'),
    "sells below cost": ('floor = cost * (1 + p["min_gain"])', 'floor = 0.0'),
    "no model-error margin": ('margin = min(p["max_margin"], max(p["min_margin"], p["err_leg"] * r * (1 + p["live_load"] * live_n)))', 'margin = 0.0'),
    "margin ignores how many games are left": ('p["err_leg"] * r *', 'p["err_leg"] *'),
    "margin ignores games in play": ('(1 + p["live_load"] * live_n)', '1'),
    "early states may sell": ('if state == "ALIVE_EARLY":', 'if False:'),
    "final game state ignores the live check": ('final = r == 1 and live_n == 1', 'final = False'),
    "a sale takes only half": ('return out("sell", 1.0,', 'return out("sell", 0.5,'),
}
for name, (old, new) in MUT.items():
    if FSRC.count(old) != 1:
        ok(f"C mutant '{name}' is applicable to the source", False, FSRC.count(old)); continue
    ns = dict(vars(E)); exec(FSRC.replace(old, new, 1), ns)
    f2 = ns["fs_exit_decision"]
    diff = 0
    for s, d in cases:
        try:
            d2 = f2(s)
        except Exception:
            d2 = None
        if d2 is None or (d2["action"], d2["frac"], d2["state"]) != (d["action"], d["frac"], d["state"]) or abs((d2["margin"] or 0) - (d["margin"] or 0)) > 1e-12:
            diff += 1
    ok(f"C mutant caught: {name}", diff > 0, diff)
for name, old, new, chk in (("error number unbounded", 'p["err_leg"] = min(max(float(p["err_leg"]), p["err_lo"]), p["err_hi"])', 'p["err_leg"] = float(p["err_leg"])', lambda f: f({"err_leg": 99})["err_leg"] != E.fs_params({"err_leg": 99})["err_leg"]),
                            ("least margin may go under the buy edge", 'p["min_margin"] = max(float(p["min_margin"]), FS["min_edge"])', 'p["min_margin"] = float(p["min_margin"])', lambda f: f({"min_margin": 0.0})["min_margin"] != E.fs_params({"min_margin": 0.0})["min_margin"])):
    ns = dict(vars(E)); exec(FSRC.replace(old, new, 1), ns)
    ok(f"C mutant caught: {name}", FSRC.count(old) == 1 and chk(ns["fs_params"]))

# ---- D. the real path
E.can_trade = lambda: True
E.haptic = E.loading = lambda *a: None
E.resting_sells = lambda: {}
E.drop_cash = lambda t: E.MINE["cash"].pop(t, None)
E._cash_pause = lambda s: None
ACC = []
E.accept_once = lambda o, t=None: (ACC.append((t, o.get("offer"), o.get("frac"))), "executed")[1]
E.TRADING_PAUSED = lambda: False
E.CFG.update(auto_sell=True, auto_hedge=False, smart_sell=True, auto_cap=99, fullslate=True)
BOOK = {"v": {"ask": 0.60, "bid": 0.58}}
RS = E.store_rows_strict
E.book_depth = lambda t, max_age=60: BOOK["v"]
SCORE = {"v": None}
E.leg_score = lambda l: SCORE["v"]
FRESH = {"v": True}
E.fresh_live_score = lambda tk, side, now=None, loose=False: ({"state": "in"} if FRESH["v"] else None, "" if FRESH["v"] else "score feed stale")
E._fs_tables()
FSM, PLAIN = "KXMVE-FS1", "KXMVE-PLAIN"
E.store_x("insert into fullslate_claim values(?,?,?,?,?,?,?,?,?,?)", (E.fs_week_key(), E.FS["code"], "bought", "fullslate:nfl:2026-12-14", 1, 0, time.time(), FSM, 14, 14))


def hold(left, cost=2.0, pays=1000, q=0.7):
    return {"label": "Full-slate combo", "cost": cost, "p": q ** left, "pays": pays, "left": left, "legs_left": [(q, False, 0)] * left,
            "need": [(("yes", f"LEG{i}"), None) for i in range(left)], "won_some": True}


E.fetch_account = lambda **k: ([{"ticker": FSM, "status": "pending", "pays": 1000}, {"ticker": PLAIN, "status": "pending", "pays": 1000}], 300.0, None)


def run(offer, left=3, ticker=FSM, keep_sale=False, **kw):
    ACC.clear(); E.MINE["hold"] = {ticker: hold(left, **kw)}; E.MINE["busy"] = False; E.MINE["selling"] = set()
    E.MINE["fs_ask"] = {}; E.MINE.get("tp_asked", {}).clear(); E.MINE["cash"] = {}
    E.MINE["real_asks"] = {"by": {}, "all": []}; E.COMBO_WAIT.clear()
    if not keep_sale:
        E.store_x("delete from fullslate_exit where state='SALE'")
    E.get_cash_offer = lambda t, f=1.0: {"offer": offer * f, "frac": f, "rfq": "x", "quote": "q", "contracts": int(1000 * f), "at": time.time()}
    n0 = os.path.getsize(E.SELL_LOG) if os.path.exists(E.SELL_LOG) else 0
    E.auto_sell_now({"acts": {}})
    tail = open(E.SELL_LOG).read()[n0:] if os.path.exists(E.SELL_LOG) else ""
    return [json.loads(l) for l in tail.splitlines() if l.startswith("{")]


v3 = 1000 * .7 ** 3
L = run(100)
ok("D a low real bid: asked once, nothing sold, nothing taken from the position", not ACC and any(x["result"] == "asked" for x in L) and not any(x["result"] == "sold" for x in L), L[-1:])
ok("D ...and the plain-English reason is kept for the screen, with no dollars", re.search(r"\d+ of 14 games won", (E.MINE.get("fs_why") or {}).get(FSM, "")) and "$" not in E.MINE["fs_why"][FSM], (E.MINE.get("fs_why") or {}).get(FSM))
L = run(335)
ok("D a real bid just under fair value (11 of 14 won) is NOT sold: selling would give money up", not ACC, ACC)
L = run(352)
ok("D a real bid over fair value but inside the margin is NOT sold", not ACC, ACC)
L = run(400)
ok("D a real bid over fair value plus the margin sells the whole position", len(ACC) == 1 and ACC[0][2] == 1.0, ACC)
ok("D ...and the sale is logged as a full-slate sale", any(x["result"] == "sold" and x["why"] == "full slate" for x in L))
SALES = E.store_rows("select count(*) n from fullslate_exit where state='SALE'")[0]["n"]
ok("D ...and written next to the decisions in the evidence table", SALES >= 1, SALES)
L = run(500)
ok("D a bid well over fair is sold whole", len(ACC) == 1 and ACC[0][2] == 1.0, ACC)
FRESH["v"] = False; SCORE["v"] = {"state": "in", "frac": 0.5}
L = run(500)
ok("D a stale score on a game in play: nothing sold even at a great bid", not ACC, ACC)
FRESH["v"] = True; SCORE["v"] = None
for bk, name in (({"ask": 0.6, "bid": None}, "no bid"), ({"ask": 0.6, "bid": 0.0}, "a bid of zero"), ({"ask": 1.0, "bid": 0.5}, "an ask of 100c"), ({"ask": None, "bid": 0.5}, "no ask on a leg that is not near-certain")):
    BOOK["v"] = bk
    L = run(500)
    ok(f"D a one-sided book ({name}): nothing sold even at a great bid", not ACC, ACC)
BOOK["v"] = {"ask": None, "bid": 0.97}
L = run(500)
ok("D a near-certain leg with no ask is not 'one-sided' (it must not block the late sales)", len(ACC) == 1, ACC)
BOOK["v"] = {"ask": 0.6, "bid": 0.58}
L = run(1.5)
ok("D below what it cost: nothing sold (no loss cut, no stop-loss on this ticket)", not ACC, ACC)
L = run(400, cost=500.0)
ok("D a bid over fair value but under what it cost: nothing sold (profit lock only)", not ACC, ACC)
L = run(335, left=11)
ok("D early (3 of 14 won): never sold, whatever the bid", not ACC, ACC)
L = run(400)
ACC.clear(); E.MINE["fs_ask"] = {}                       # a restart forgets memory, not the database
E.MINE["hold"] = {FSM: hold(3)}; E.MINE["busy"] = False; E.MINE["tp_asked"] = {}; E.MINE["real_asks"] = {"by": {}, "all": []}
E.auto_sell_now({"acts": {}})
ok("D after a sale the next try waits for the market to settle, remembered in the database (a restart does not reset it)", not ACC and E.fs_last_sale(FSM) > time.time() - 60, ACC)
E.store_x("update fullslate_exit set ts=ts-1000 where state='SALE'")
ok("D ...and after the gap it may try again", time.time() - E.fs_last_sale(FSM) > E.FSX["gap"])
ok("D an unreadable sale history fails closed (it reads as 'just now')", (lambda f: (setattr(E, "store_rows_strict", lambda *a, **k: 1 / 0), f())[1])(lambda: time.time() - E.fs_last_sale(FSM) < 5))
E.store_rows_strict = RS
E.TRADING_PAUSED = lambda: True
L = run(500)
ok("D Pause: nothing sold", not ACC)
E.TRADING_PAUSED = lambda: False
E.can_trade = lambda: False
L = run(500)
ok("D the Pi (cannot trade): nothing sold", not ACC)
E.can_trade = lambda: True
E.CFG["auto_sell"] = False
L = run(500)
ok("D Auto cash-out off: nothing sold", not ACC)
E.CFG["auto_sell"] = True
rows = E.store_rows("select * from fullslate_exit")
ok("D every decision is in the evidence table with a reason, ratios only", len(rows) >= 3 and all(r["reason"] and "$" not in r["reason"] for r in rows if r["reason"]), len(rows))
ok("D the evidence rows hold ratios (bid vs cost, bid vs value), never an amount of money", {"bid_vs_cost", "bid_vs_value"} <= set(rows[0].keys()))
n0 = E.store_rows("select count(*) n from fullslate_exit")[0]["n"]
run(100); run(100)
ok("D the same decision is not written twice in a row (checked in the database, so a restart repeats nothing)", E.store_rows("select count(*) n from fullslate_exit")[0]["n"] - n0 <= 1)
E.store_x("update fullslate_exit set out=null")
E.fetch_results = lambda tks: {t: "no" for t in tks}
E.store_x("create table if not exists panel(day text, mode text, ts real, status text, body text, primary key(day, mode))")
E.store_x("insert into panel values(?,?,?,?,?)", (E._panel_day(time.time()), "real#fs", time.time(), "done", json.dumps({"items": [{"id": "fullslate:nfl:2026-12-14", "legs": [{"ticker": "LEG0"}, {"ticker": "LEG1"}]}]})))
E.fs_exit_settle()
ok("D after the combo settles, each decision's counterfactual outcome is filled in (what holding would have done)", {r["out"] for r in E.store_rows("select out from fullslate_exit")} == {"lost"})

# no hedge, ever: not the policy, not the generic auto-hedge block, not a new buy of any kind on this ticket
HG = []
E.CFG["auto_hedge"] = True
import traceback
E.hedge_for = lambda t, *a, **k: (HG.append(t) if not any(f.name in ("chooser_cycle", "_chooser_inputs") for f in traceback.extract_stack()) else None, None)[1]   # the record-only chooser may look; nothing may act
E.place_hedge = lambda *a, **k: HG.append(("placed",) + a) or "no"
L = run(100)
L = run(400)
ok("D auto-hedge is on, yet a full-slate ticket is never even looked at for a hedge, and nothing new is bought", FSM not in HG and not any(isinstance(x, tuple) for x in HG), HG)
ok("D both hedge sites in auto_sell_now skip a full-slate ticket (source)", SRC.count("and t not in fs_ice") >= 2 and "waiting for the hedge" not in SRC)
E.CFG["auto_hedge"] = False

# one try on the approved offer: no retries, no Flexible sell price, the line is grossed up by the fee
CTX = []
real_accept_cash = E.accept_cash
E.accept_cash = lambda t: (CTX.append((E._CASH_CTX.fs, E._CASH_CTX.line, E._CASH_CTX.auto)), "\u2705 sold")[1]
L = run(400)
ok("D the sale marks itself full-slate for the accept path", CTX and CTX[0][0] is True and CTX[0][2] is True, CTX)
net_line = 353.0
ok("D the retry line is the policy's NET line grossed up by the fee (a gross offer, never under it)", CTX and CTX[0][1] is not None and CTX[0][1] >= net_line - 1e-6 and CTX[0][1] < net_line * 1.2, CTX)
ok("D ...and the marker is cleared afterwards", E._CASH_CTX.fs is False)
E.accept_cash = real_accept_cash
ok("D gross line: nets the wanted amount after the fee", abs((lambda g: g - 1000 * E.single_fee(min(g / 1000, 1.0), 1000))(E.fs_gross_line(300.0, 1000)) - 300.0) < 0.05)
ok("D gross line: unreadable inputs give no line, never a crash", all(E.fs_gross_line(*a) is None for a in ((0, 10), (10, 0), (None, 5), (float("nan"), 3))))
SRC2 = SRC
ok("D retries are zero and the Flexible price is off for a full-slate sale (source)", "retries = 0 if one else AUTO_CASH_RETRIES" in SRC2 and "if flex_on() and not one else None" in SRC2
   and '_CASH_CTX.one = why in ("full slate", "chooser sell", "chooser cut")' in SRC2)

# the loss cut / stop-loss never touch a full-slate ticket: a deep drop in its chance still sells nothing
E.CFG["loss_cut_default"] = True
L = run(0.5, left=3, q=0.2)
ok("D a collapsing combo is held, not cut (profit-lock only)", not ACC, ACC)

# the plain combo is untouched
SENT_SELL = []
E.take_profit_reason = lambda t, h, cut_ok=False: ("smart", 12.0)
L = run(335, ticker=PLAIN)
plain_on = list(ACC)
E.CFG["fullslate"] = False
L = run(335, ticker=PLAIN)
plain_off = list(ACC)
ok("E a plain combo sells the same with the switch on and off", plain_on == plain_off and len(plain_on) == 1, (plain_on, plain_off))
# switch OFF, and a bought full-slate ticket is still recognised: no loss cut, stop-loss, plan or smart sale on it, and nothing of its policy runs
E.store_x("delete from fullslate_exit"); E.store_x("update fullslate_claim set state='bought'")
called = []
E.fs_cand = lambda *a, **k: called.append(a) or None
E.fs_recheck = lambda *a, **k: called.append(a) or (False, "", 0)
L = run(335, ticker=PLAIN)
ok("E with the switch off the full-slate policy is never even called for an ordinary combo", not called)
ok("E with the switch off the held full-slate ticket is STILL recognised (a switch must not turn it into a long shot to dump)", E.fs_tickers() == {FSM}, E.fs_tickers())
L = run(335, ticker=FSM)
ok("E with the switch off the full-slate ticket is never sold by the ordinary profit rules either", not ACC, ACC)
L = run(0.5, ticker=FSM, q=0.2)
ok("E ...nor cut at a loss", not ACC, ACC)
ok("E with the switch off nothing is written to the evidence table", E.store_rows("select count(*) n from fullslate_exit")[0]["n"] == 0)
ok("E with the switch off the Settings line is hidden", E.fullslate_view() == {"on": False, "text": ""})
ok("E switch off: a bought plain combo (not in any claim) is still sold by the ordinary rules", len(plain_off) == 1)

# identity failures fail closed
E.CFG["fullslate"] = True
E.fs_cand = lambda t, h, cut_ok=False: None
E.store_x("update fullslate_claim set market=NULL")
E.store_x("delete from panel")
L = run(335, ticker=FSM, left=11)
known, unknown = E.fs_identity({FSM: hold(11)})
ok("E a claim with no market on file (the Mac stopped mid-buy) and no way to match it: identity is unknown, not 'ordinary'", FSM not in known and unknown)
ok("E ...so a long shot is frozen: the ordinary rules do not sell it", not ACC, ACC)
t_fz, ice = E.fs_frozen({FSM: hold(3, q=0.2), PLAIN: dict(hold(3), p=0.9)})
ok("E ...only long shots are frozen, not a combo with a good chance", FSM in ice and PLAIN not in ice, (t_fz, ice))
E.store_x("insert into panel values(?,?,?,?,?)", (E._panel_day(time.time()), "real#fs", time.time(), "done", json.dumps({"items": [{"id": "fullslate:nfl:2026-12-14", "legs": [{"ticker": f"LEG{i}"} for i in range(3)]}]})))
known, unknown = E.fs_identity({FSM: hold(3)})
ok("E a claim with no market is still matched by the panel item's own legs against what is held", known == {FSM} and not unknown, (known, unknown))
real_rows = E.store_rows_strict
E.store_rows_strict = lambda *a, **k: 1 / 0
known, unknown = E.fs_identity({FSM: hold(3)})
ok("E a database error: nothing known, identity unknown (fail closed), no crash", not known and unknown)
t_fz, ice = E.fs_frozen({FSM: hold(3, q=0.2)})
ok("E ...and the long shot is frozen", FSM in ice)
_h8 = hold(3, q=0.43)                                       # a ticket priced about 8%
ok("E the test ticket is priced about 8%", 0.06 < _h8["p"] < 0.10, _h8["p"])
t_fz, ice = E.fs_frozen({FSM: _h8, PLAIN: dict(hold(3), p=0.9)})
ok("E a DB error freezes a ticket priced about 8% (over the long-shot line, under the loss-cut line)", FSM in ice and PLAIN not in ice, ice)
ok("E ...and any held combo with the full-slate's leg count while identity is unknown", E.fs_frozen({FSM: dict(hold(7), p=0.5)})[1] == {FSM})
HEDGED = []
_ph = E.place_hedge; E.place_hedge = lambda *a, **k: HEDGED.append(a) or {}
L = run(0.5, ticker=FSM, q=0.43)
ok("E with identity unknown, an ~8% ticket is not cut by the ordinary loss cut", not ACC, ACC)
ok("E ...and no auto-hedge buy is placed for it", not HEDGED, HEDGED)
E.place_hedge = _ph
_db = E.STORE["db"]; E.STORE["db"] = None
known, unknown = E.fs_identity({FSM: _h8})
ok("E no history database at all: identity is unknown (fail closed), not 'nothing was ever bought'", not known and unknown)
ok("E ...so the ~8% ticket is frozen then too", FSM in E.fs_frozen({FSM: _h8})[1])
E.STORE["db"] = _db
E.store_rows_strict = real_rows
E.store_x("update fullslate_claim set market=?", (FSM,))
known, unknown = E.fs_identity({FSM: hold(3)})
ok("E the market on the claim row settles it with no doubt", known == {FSM} and not unknown)
E.CFG["fullslate"] = False
known, unknown = E.fs_identity({FSM: hold(3)})
ok("E ...whatever the switch says", known == {FSM} and not unknown)
E.CFG["fullslate"] = True
# (#173) control: the SAME ~8% ticket, identity known (not a full-slate combo), IS cut or hedged by the ordinary rules; so the freeze above is what held it
ACC.clear(); HEDGED.clear()
_ph = E.place_hedge; E.place_hedge = lambda *a, **k: HEDGED.append(a) or {}
L = run(335, ticker=PLAIN, q=0.43)
E.place_hedge = _ph
ok("E control: with identity known the same ~8% ticket (an ordinary combo) is cut or hedged", bool(ACC) or bool(HEDGED), (ACC, HEDGED))
# (#173) a market-less buying/check claim from long ago stops freezing once the week is over; a fresh one still does (fail closed)
E.store_x("update fullslate_claim set market=NULL, state='check'")
E.store_x("delete from panel")
known, unknown = E.fs_identity({FSM: hold(11)})
ok("E a fresh market-less claim still fails closed", unknown)
E.store_x("update fullslate_claim set week='2000-01-04'")
known, unknown = E.fs_identity({FSM: hold(11)})
ok("E a market-less claim older than the week's games no longer freezes (state: %s)" % [r["state"] for r in E.store_rows("select state from fullslate_claim")], not unknown, (known, unknown))
E.store_x("update fullslate_claim set market=?, state='bought', week=?", (FSM, E.fs_week_key()))
# (#173) the once-an-hour line when the history file is missing or erroring: no amounts, once per hour
import io as _io, contextlib as _cl
E.MINE.pop("fs_unk_db_told", None)
_here0 = E.HERE; E.HERE = tempfile.mkdtemp()             # the hour's stamp file lives in HERE: keep this test's out of the shared one
_db = E.STORE["db"]; E.STORE["db"] = None
_buf = _io.StringIO()
with _cl.redirect_stdout(_buf):
    E.fs_identity({FSM: _h8}); E.fs_identity({FSM: _h8})
E.STORE["db"] = _db
_lines = [l for l in _buf.getvalue().splitlines() if "can't tell which of your bets belong to the full-slate" in l]
ok("E a missing history file logs one line an hour, no amounts", len(_lines) == 1 and "$" not in _lines[0], _lines)
E.HERE = _here0
E.CFG["fullslate"] = True

# (#173) the standing-sell paths (dead while RESTING_SELLS_OK is False) skip an iced ticket too
_rs, _asl, _posts, _tpl = E.RESTING_SELLS_OK, E.AUTOSELL, [], E.tp_ladder
E.RESTING_SELLS_OK = True; E.AUTOSELL = True; E.post_sell = lambda *a, **k: _posts.append(a) or None
E.tp_ladder = lambda *a, **k: ([(3, 900.0)], "")
E.MINE["hold"] = {FSM: hold(3)}
E.CFG["fullslate"] = True
msg = E.place_take_profit(FSM, 10, 4.0)
ok("H a full-slate ticket is given no standing sell", not _posts and "full-slate" in msg and "$" not in msg, (msg, _posts))
E.cancel_take_profit = lambda *a, **k: None
ok("H a full-slate ticket's resting ladder is not moved", E.retarget_one(FSM, [{"order_id": "o1", "remaining_count_fp": "10.00", "yes_price_dollars": "0.9"}], 4.0, 10.0) is None and not _posts)
E.MINE["hold"] = {PLAIN: dict(hold(3), p=0.9)}
ok("H an ordinary combo is not iced", E.fs_iced(PLAIN) is False)
E.RESTING_SELLS_OK, E.AUTOSELL, E.tp_ladder = _rs, _asl, _tpl

# (#173) the Live screen still tracks the run-up high of a frozen ticket, and shows the policy reason once
E.MINE["peak"] = {}; E.MINE["hold"] = {FSM: hold(3)}
E.peak_note(FSM, E.MINE["hold"][FSM])
ok("H peak_note records the run-up high with no text", E.MINE["peak"].get(FSM, 0) > 0)
_v = [{"t": FSM, "group": "pending", "live": False, "p": 0.3, "pays": 1000}]
E.MINE["peak"] = {}; E.MINE["cash"] = {}; E.MINE["hold"] = {FSM: dict(hold(3), hold=10.0)}
try:
    E.live_view({}, _v, {"acts": {}}, None, 0)
except Exception as _e:
    _lv_err = repr(_e)
ok("H live_view of a frozen ticket updates MINE['peak']", E.MINE["peak"].get(FSM, 0) > 0, (E.MINE["peak"], E.fs_frozen(E.MINE["hold"]), E.store_rows("select market,state,week from fullslate_claim"), globals().get('_lv_err')))
_LJ = open(os.path.join(os.path.abspath("wtest"), "spa", "live.js"), encoding="utf-8").read()
ok("H the full-slate policy reason is not shown twice on the Live card", "c.why!==whyShown(c)" in _LJ)
ok("H the skip reason has no raw exception text", "failed before any order (" not in SRC)

# the text shown to people
E.CFG["fullslate"] = True
text = E.fullslate_view()["text"]
ok("F the Settings line says covers N of M and its state, no dollars", re.match(r"Full-slate combo: covers 14 of 14 games, (still alive|sold or settled|lost)\.", text) is not None and "$" not in text, text)
E.store_x("update fullslate_claim set state='buying'")
ok("F while being bought it says so", "being bought now" in E.fullslate_view()["text"])
_fa = E.fa_state; E.fa_state = lambda *a, **k: {"on": True}
E.store_x("update fullslate_claim set state='idle'")
ok("F waiting: says not bought yet, no dollars", "not bought yet" in E.fullslate_view()["text"] and "$" not in E.fullslate_view()["text"])
E.store_x("delete from fullslate_claim")
ok("F nothing yet: says waiting for the week's games", "waiting" in E.fullslate_view()["text"])

# ---- G. the Settings line tells the truth in every state (no dollars anywhere)
_wk = E.fs_week_key(); _now = time.time()
def _claim(state, tries=1, market=None, ts=None, week=None):
    E.store_x("delete from fullslate_claim")
    E.store_x("insert into fullslate_claim values(?,?,?,?,?,?,?,?,?,?)", (week or _wk, "nfl", state, "fullslate:nfl:x", tries, 0, ts or _now, market, 12, 14))
def _txt(): return E.fullslate_view()["text"]
E.fa_state = lambda *a, **k: {"on": False}
E.store_x("delete from fullslate_claim")
ok("G full auto off: says it won't buy, not 'waiting to price'", "Full auto is off, so it won't buy this week" in _txt() and "waiting" not in _txt(), _txt())
E.fa_state = lambda *a, **k: {"on": True}
_claim("check")
ok("G unknown outcome: not sure it was bought, check Kalshi (never 'still alive')", "not sure it was bought, check Kalshi" in _txt() and "alive" not in _txt(), _txt())
_claim("buying", ts=_now - 1000)
ok("G a purchase stuck 'being bought' after a restart says not sure", "not sure it was bought" in _txt(), _txt())
_claim("idle", tries=E.FS["tries"])
E.store_x("insert into fullslate_rec values(?,?,?,?,?,?,?,?,?,?,?)", (_now, _wk, "nfl", "skipped", 12, 14, 0, .01, .9, -.1, "Kalshi offered 90% of fair for all 12 games, so it isn't worth buying"))
ok("G tries used up: a final 'No full slate this week: <reason>'", _txt().startswith("No full slate this week: Kalshi offered 90% of fair") and "waiting" not in _txt(), _txt())
E.store_x("delete from fullslate_claim")
E.store_x("update fullslate_rec set why='a game is about to start or has started, so nothing was bought'")
E.FS_POOL["nfl"] = (time.time(), {"legs": []})            # (#173) plenty of games still ahead: it is NOT final, it says not bought yet and why
ok("G a game about to start but 6+ games still ahead: 'not bought yet (reason)', not 'No full slate'", _txt().startswith("Full-slate combo: not bought yet (a game is about to start") and "No full slate" not in _txt(), _txt())
E.FS_POOL["nfl"] = (time.time(), None)                   # fewer than 6 games left ahead: final
ok("G games kicked off, no claim: fewer than 6 ahead: final no-full-slate state", _txt().startswith("No full slate this week: a game is about to start"), _txt())
E.store_x("delete from fullslate_rec")
ok("G fewer than 6 usable games / no room: says that, not 'waiting to price'", "fewer than 6 games" in _txt() and "waiting" not in _txt(), _txt())
E.FS_POOL.pop("nfl", None)
_claim("bought", market="KXWIN")
E.store_x("insert into fullslate_exit values(?,?,?,?,?,?,?,?,?,?,?,?,?)", (_now, _wk, "KXWIN", "HOLD", "hold", 0, 14, 14, 0, 0, 0, "", "won"))
E.MINE["hold"] = {}
ok("G a winning ticket says won all N", _txt() == "Full-slate combo: won all 12!", _txt())
E.store_x("update fullslate_exit set out='lost'")
ok("G a losing ticket says lost", "lost" in _txt() and "won" not in _txt(), _txt())
E.store_x("update fullslate_exit set out=null")
ok("G sold or settled otherwise", "sold or settled" in _txt(), _txt())
_claim("bought", market="KXWIN", week="2000-01-04")
E.MINE["hold"] = {"KXWIN": {"need": []}}
ok("G a held ticket stays shown past the Tuesday roll", "still alive" in _txt(), _txt())
E.MINE["hold"] = {}
E.fa_state = _fa
E.store_x("delete from fullslate_exit")

# ---- I. the Live card for a full-slate ticket shows the policy, never take-profit / nudge / hedge
def _lv(fs_known, fs_froz):
    t = "KXMVE-FSLIVE"
    legs = [{"res": None, "live": .6, "ticker": "KXNFLGAME-%d-X" % i, "side": "yes", "name": "A", "opp": "B", "sport": "nfl", "state": "live",
             "score": "", "sc": None, "starts": "", "phase": "", "note": "", "short": "", "chance": .6} for i in range(15)]
    E.MINE["hold"] = {t: {"label": "Full-slate", "p": .004, "pays": 1000.0, "cost": 4.0, "hold": 4.0, "left": 15, "won_some": True}}
    E.MINE["cash"] = {}; E.MINE["locked"] = 0
    E.MINE["fs_why"] = {t: "Holding: 9 of 14 games won, and the bid is under what holding is worth plus a 6% safety margin."}
    old = E.fs_frozen; E.fs_frozen = lambda h=None: (fs_known, fs_froz)
    try:
        v = {"t": t, "group": "pending", "p": .004, "pays": 1000.0, "cost": 4.0, "live": True, "legs": legs}
        E.live_view([], [v], {"acts": {t: 1}}, .004, 100.0)
    finally:
        E.fs_frozen = old
    return v, t
v, t = _lv({"KXMVE-FSLIVE"}, {"KXMVE-FSLIVE"})
ok("I full-slate card: flagged, held, shows the policy's own reason", v.get("fullslate") is True and v["verdict"] == "hold" and v["why"].startswith("Holding: 9 of 14"), v.get("why"))
ok("I ...no take-profit line, smart text, moment, nudge or hedge", not v["threshold"] and not v["smart_txt"] and not v["moment"] and not v["nudge"] and not v["hedge"] and not v["smart_at"] and not v["lock_at"])
ok("I ...no dollar sign in the reason", "$" not in v["why"])
v, t = _lv(set(), {"KXMVE-FSLIVE"})
ok("I a frozen (identity unknown) ticket is treated the same but not badged", v.get("fullslate") is False and v["verdict"] == "hold" and not v["hedge"], v.get("why"))
E.MINE["fs_why"] = {}
ok("I an unknown-identity ticket's reason says so, no dollars", "isn't certain" in E.fs_live_why("x", False) and "$" not in E.fs_live_why("x", False))
v, t = _lv(set(), set())
ok("I an ordinary combo still gets the ordinary fields", "fullslate" not in v and "smart_txt" in v)
_LJ = open("wtest/spa/live.js", encoding="utf-8").read()
_SJ = open("wtest/spa/settings.js", encoding="utf-8").read()
_BJ = open("wtest/spa/build.js", encoding="utf-8").read()
_CSS = open("wtest/spa/spectacular.css", encoding="utf-8").read()
ok("I the Live row carries a Full-slate combo badge and the policy reason", "Full-slate combo</span>" in _LJ and "c.fullslate!==undefined&&c.why" in _LJ)
ok("I 16 legs fit a phone: the leg strip segments can shrink", "min-width:0" in _CSS.split(".spx-prog .s")[1].split("}")[0])
ok("I the switch label and help are unified and honest", "Full-slate NFL combo (one small long-shot bet across the week" in _SJ and "only when Full auto is on" in _SJ and "1 week in 300" in _SJ and "pieces" not in _SJ.split("tgl('fullslate'")[1].split("\n")[0] and "once a week per league" not in _SJ)
ok("I a full-slate build item hides '% expected before fees'", ("c.fullslate?''" in _BJ or "c.fullslate||" in _BJ))

# ---- H. the identity freeze ends with its own week when no market was ever saved
E.store_x("delete from fullslate_claim")
E.store_x("insert into fullslate_claim values(?,?,?,?,?,?,?,?,?,?)", ("2026-12-14", "nfl", "check", "fullslate:nfl:2026-12-14", 1, 0, _now, None, 12, 14))
ok("H week_over: false before Tuesday", not E.fs_claim_week_over("2026-12-14", now=E.dt.datetime(2026, 12, 14, 20, tzinfo=E.PACIFIC).timestamp()))
ok("H week_over: true after the week ends", E.fs_claim_week_over("2026-12-14", now=E.dt.datetime(2026, 12, 16, 1, tzinfo=E.PACIFIC).timestamp()))
ok("H week_over: an unreadable week key is NOT over (fail closed)", not E.fs_claim_week_over("garbage"))
_real_wo = E.fs_claim_week_over
E.fs_claim_week_over = lambda w, now=None: False
ok("H a market-less check claim inside its week: unknown", E.fs_identity({})[1])
ok("H ...and the view says automatic selling is paused", "paused" in _txt())
E.fs_claim_week_over = lambda w, now=None: True
ok("H the same claim after its week: no longer unknown", not E.fs_identity({})[1])
E.store_x("update fullslate_claim set market='KXM'")
ok("H a claim WITH a market keeps the full window (known, not dropped)", "KXM" in E.fs_identity({})[0])
E.fs_claim_week_over = _real_wo
E.store_x("update fullslate_claim set market=null, ts=?", (_now,))
_h = {"KXPLAIN": {"need": [((None, "t%d" % i), 0) for i in range(8)], "p": .01}}
E.fs_claim_week_over = lambda w, now=None: True
ok("H an ordinary many-leg combo is not frozen once the week is over", "KXPLAIN" not in E.fs_frozen(_h)[1])
E.fs_claim_week_over = _real_wo
E.store_x("delete from fullslate_claim")

# ---- J. a purchase in progress (market-less 'buying', only seconds old) is not a lost one
_t0 = time.time()
E.store_x("delete from panel")
_claim("buying", market=None, ts=_t0 - 30)
ok("J a market-less buying claim 30 s old (the buy in progress): not unknown", not E.fs_identity({})[1])
_claim("buying", market=None, ts=_t0 - 200)
ok("J ...the same claim 200 s old (past the grace, before the 300 s check): unknown (fail closed)", E.fs_identity({})[1])
_claim("buying", market=None, ts=_t0 + 600)
ok("J ...a claim stamped in the future (clock trouble): unknown (fail closed)", E.fs_identity({})[1])
_claim("check", market=None, ts=_t0 - 30)
ok("J a market-less CHECK claim, even 30 s old, inside its week: unknown", E.fs_identity({})[1])
_claim("bought", market=None, ts=_t0 - 30)
ok("J a market-less BOUGHT claim 30 s old: unknown", E.fs_identity({})[1])
_claim("buying", market=FSM, ts=_t0 - 30)
_k, _u = E.fs_identity({FSM: hold(3)})
ok("J a buying claim WITH a market: known and still frozen, as before", _k == {FSM} and not _u and FSM in E.fs_frozen({FSM: hold(3, q=0.2)})[1])
_claim("buying", market=None, ts=_t0 - 30)
ok("J no freeze for a young market-less buying claim: a long shot is not frozen", FSM not in E.fs_frozen({FSM: hold(3, q=0.2)})[1])
_real_rows = E.store_rows_strict
E.store_rows_strict = lambda *a, **k: 1 / 0
ok("J a database error still fails closed", E.fs_identity({FSM: hold(3)})[1])
E.store_rows_strict = _real_rows
_db = E.STORE["db"]; E.STORE["db"] = None
ok("J no history file still fails closed", E.fs_identity({FSM: hold(3)})[1])
E.STORE["db"] = _db
# the 'unknown' line: at most once an hour, from any number of calls
_real_here = E.HERE
E.HERE = tempfile.mkdtemp()
E.MINE.pop("fs_unk_told", None)
_claim("check", market=None, ts=_t0 - 30)
_buf = _io.StringIO()
with _cl.redirect_stdout(_buf):
    for _ in range(5):
        E.fs_identity({})
_lines = [l for l in _buf.getvalue().splitlines() if "market is unknown" in l]
ok("J the unknown line prints once for five calls, no amounts", len(_lines) == 1 and "$" not in _lines[0], _lines)
E.MINE.pop("fs_unk_told", None)                         # a second process has its own MINE: the stamp file still holds the hour
_buf = _io.StringIO()
with _cl.redirect_stdout(_buf):
    E.fs_identity({})
ok("J ...and a fresh in-memory state (another process) does not print it again within the hour", "market is unknown" not in _buf.getvalue())
for _f in os.listdir(E.HERE):
    os.utime(os.path.join(E.HERE, _f), (_t0 - 7200, _t0 - 7200))
E.MINE.pop("fs_unk_told", None)
_buf = _io.StringIO()
with _cl.redirect_stdout(_buf):
    E.fs_identity({})
ok("J ...but it prints again after an hour", "market is unknown" in _buf.getvalue())
E.HERE = _real_here
E.store_x("delete from fullslate_claim")

# the wiring in the source
WS = open("wtest/combo_watcher.py", encoding="utf-8").read()
JS = open("wtest/spa/settings.js", encoding="utf-8").read()
ok("G the watcher rebuilds the plan from fresh prices when it is due, before the pass", "H.fs_refresh_due()" in WS and WS.index("H.fs_refresh_due()") < WS.index("H.fullslate_pass("))
ok("G the watcher runs the pass with its own may_trade and logs failures", "H.fullslate_pass(paused=" in WS and "may_trade=H.can_trade()" in WS)
ok("G the Settings screen shows the switch and the plain line", "tgl('fullslate'" in JS and "fsLine" in JS)
ok("G the loss cut, plan and profit rules are skipped for a full-slate ticket", "c[0] not in fs_ice" in SRC and "sl_ready[t] = False" in SRC and "cut_ready[t] = False" in SRC)
ok("G the full-slate sale is rechecked on the REAL net bid before it sells", 'fs_recheck(t, h, o)' in SRC and 'if why == "full slate":' in SRC and 'fs_mode") or {}).get(t) == "sell"' not in SRC)
ok("G the code names no dollar amounts in its log text", "$" not in "".join(re.findall(r'"(Holding[^"]*|Selling[^"]*|Hedging[^"]*)"', FN)))
ok("G the exit policy has no hedge in it at all", "hedge" not in FN.lower())
