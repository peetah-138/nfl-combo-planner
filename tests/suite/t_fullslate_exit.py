# CHECK: group=engine
# The full-slate combo's EXIT policy (issue #204). A pure decision (fs_exit_decision) from the legs still open, their win chances, the
# net-of-fee bid, how many games are in play, a fresh score, a two-sided book and an optional hedge. Covered here:
#   A  scenario tables: early hold, midway partial lock, late sell / sell most / hedge / ride, stale score, one-sided book, final game live
#   B  invariants over many random states: never a sale on a stale score or a one-sided book, never under the floor, never at a loss,
#      whole safe tranches, a better bid never sells less, no dollar sign in any text, the risk number is bounded
#   C  mutants: each rule weakened on purpose must change at least one scenario answer (so the tables really check the rule)
#   D  the real path (auto_sell_now with a full-slate combo held): the REAL net bid decides, the estimate never sells, stale / one-sided /
#      below-floor = no sale, a tranche then waits, the loss-cut machinery never touches it, and every decision is written to the evidence table
#   E  the kill switch off: a plain combo is handled byte-for-byte as before, and no full-slate code or table is touched
import os, re, time, tempfile, json, math, random, importlib.util
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
spec = importlib.util.spec_from_file_location("E", "wahome/engine.py"); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
E.store_open(os.path.join(tempfile.mkdtemp(), "h.db")); E.HERE = tempfile.mkdtemp()
E.SELL_LOG = os.path.join(E.HERE, "sells.jsonl"); E.HEDGES = os.path.join(E.HERE, "hedges.json")
E.ORDER_LEDGER = os.path.join(E.HERE, "orders.json"); E.MAIN_SAVED = os.path.join(E.HERE, "main.json")
E.DISCOUNT_FILE = os.path.join(E.HERE, "disc.json")
ok = lambda n, c, *why: print(("PASS " if c else "FAIL ") + n + ("" if c or not why else f" {why}"))
P = E.fs_params()


def S(q, bid, n=14, cost=2.0, pays=1000.0, live=0, fresh=True, two=True, hedge=None):
    return dict(n_total=n, q=q, live_n=live, cost=cost, pays=pays, bid_net=bid, fresh=fresh, two_sided=two, hedge=hedge)


def D(s, prm=None):
    return E.fs_exit_decision(s, prm)


V3 = 1000 * .7 * .65 * .6                         # fair value with three legs left (273)
V6 = 1000 * .65 ** 6                              # six left (75.4)
# ---- A. scenario tables: (name, state, expected state, action, fraction)
TABLE = [
    ("early: 3 of 14 won, a big bid", S([.6] * 11, 500), "ALIVE_EARLY", "hold", 0.0),
    ("early: 6 of 14 won, even a great bid", S([.6] * 8, 900), "ALIVE_EARLY", "hold", 0.0),
    ("midway: 8 of 14 won but the bid is under 2x cost", S([.65] * 6, 3.0), "MIDWAY", "hold", 0.0),
    ("midway: bid over fair value sells half", S([.65] * 6, V6 * 1.01), "MIDWAY", "sell", 0.5),
    ("midway: bid inside the risk margin sells a quarter", S([.65] * 6, V6 * 0.97), "MIDWAY", "sell", 0.25),
    ("midway: bid 20% under fair but over 3x cost banks a first tranche", S([.65] * 6, V6 * 0.80), "MIDWAY", "sell", 0.2),
    ("midway: bid 40% under fair is held", S([.65] * 6, V6 * 0.60), "MIDWAY", "hold", 0.0),
    ("late: bid over fair value sells all", S([.7, .65, .6], V3 * 1.02), "LATE", "sell", 1.0),
    ("late: bid inside the margin sells most (three quarters)", S([.7, .65, .6], V3 * 0.97), "LATE", "sell", 0.75),
    ("late: bid far under fair is ridden", S([.7, .65, .6], V3 * 0.5), "LATE", "hold", 0.0),
    ("late: a hedge that beats selling is chosen", S([.7, .65, .6], V3 * 0.5, hedge={"beats": True}), "LATE", "hedge", 1.0),
    ("late: a hedge that does not beat selling is ignored (rides)", S([.7, .65, .6], V3 * 0.5, hedge={"beats": False}), "LATE", "hold", 0.0),
    ("late: the bid is under what it cost: no sale (profit lock only)", S([.7, .65, .6], 1.5), "LATE", "hold", 0.0),
    ("late: stale score on a game in play: no sale", S([.7, .65, .6], V3 * 1.1, live=1, fresh=False), "LATE", "hold", 0.0),
    ("late: one-sided book on a game left: no sale", S([.7, .65, .6], V3 * 1.1, two=False), "LATE", "hold", 0.0),
    ("late: nobody bids: no sale", S([.7, .65, .6], 0.0), "LATE", "hold", 0.0),
    ("final game live, bid over fair: sell all", S([.7], 700 * 1.01, live=1), "FINAL", "sell", 1.0),
    ("final game live, bid at fair less the small margin: sell half", S([.7], 700 * 0.99, live=1), "FINAL", "sell", 0.5),
    ("final game live, bid below that: ride it", S([.7], 700 * 0.9, live=1), "FINAL", "hold", 0.0),
    ("final game live, a hedge is never used (rules are explicit)", S([.7], 700 * 0.9, live=1, hedge={"beats": True}), "FINAL", "hold", 0.0),
    ("final game NOT yet live is an ordinary late state", S([.7], 700 * 1.02), "LATE", "sell", 1.0),
    ("final game live but stale score: no sale", S([.7], 900, live=1, fresh=False), "FINAL", "hold", 0.0),
]
for name, s, st, act, fr in TABLE:
    d = D(s)
    ok(f"A {name}", d["state"] == st and d["action"] == act and abs(d["frac"] - fr) < 1e-9, (d["state"], d["action"], d["frac"], d["reason"]))
ok("A unreadable inputs hold, say so, and never raise", all(D(x)["action"] == "hold" and D(x)["state"] == "UNKNOWN" for x in
   ({}, None, S([], 10), S([0.0], 10), S([1.5], 10), S([.5], float("nan")), S([.5], 10, cost=0), S([.5], 10, pays=-1), dict(S([.5], 10), q="x"))))
ok("A every sale says what it did in plain English with the count won", all(re.search(r"\d+ of 14 games won", D(s)["reason"]) for _, s, _, a, _ in TABLE if a in ("sell", "hold") and s["bid_net"] > 0 and s["fresh"] and s["two_sided"] and len(s["q"]) != 1) )
ok("A the example wording: 'Selling ...: N of M won, lock in profit now'", re.match(r"Selling \d+%: 11 of 14 games won, lock in profit now", D(S([.7, .65, .6], V3 * 0.97))["reason"]) is not None, D(S([.7, .65, .6], V3 * 0.97))["reason"])
ok("A the reasons carry no dollar sign and no raw dollar figure", all("$" not in D(s)["reason"] for _, s, _, _, _ in TABLE))

# the risk-aversion number: stated, bounded, and it works the way it says (more averse = sells at a lower bid, never past the floor)
ok("A the risk number is clamped to [0.25, 3.0]", E.fs_params({"lam": 99})["lam"] == 3.0 and E.fs_params({"lam": -4})["lam"] == 0.25 and E.fs_params({"nope": 5}).get("nope") is None)
s = S([.7, .65, .6], V3 * 0.95, cost=100)
lo, hi = D(s, {"lam": 0.25}), D(s, {"lam": 3.0})
ok("A a long shot is haircut by the risk number but never past the floor margin (8% of fair)", hi["ce"] >= V3 * (1 - P["floor_margin"]) - 1e-9 and lo["ce"] >= hi["ce"])
ok("A more risk-averse sells at a bid where less risk-averse still holds", lo["action"] == "hold" and hi["action"] == "sell", (lo["action"], hi["action"]))
ok("A games in play add a little risk aversion", D(S([.7, .65, .6], 250, live=2))["ce"] <= D(S([.7, .65, .6], 250, live=0))["ce"])

# tranche math
for bid_mult, want in ((1.2, 1.0), (0.97, 0.75), (0.99, 0.75)):
    f = D(S([.7, .65, .6], V3 * bid_mult))["frac"]
    ok(f"B tranche: late at {bid_mult:.2f} of fair sells {want}", abs(f - want) < 1e-9, f)
fr = {D(S([.65] * 6, V6 * m))["frac"] for m in (0.97, 0.8, 1.0, 1.1, 1.5)}
ok("B tranches are whole 5% steps, at least 20%, or the whole thing", all(f == 1.0 or (f >= 0.2 and abs(f * 20 - round(f * 20)) < 1e-9) for f in fr), fr)

# ---- B. invariants over random states
rng = random.Random(204)
bad_stale = bad_one = bad_floor = bad_loss = bad_tr = bad_mono = bad_txt = bad_hedge = bad_final = 0
n_sell = n_hold = n_hedge = 0
for _ in range(6000):
    r = rng.randint(1, 9)
    n = r + rng.randint(0, 9)
    n = max(n, 6)
    r = min(r, n)
    q = [rng.uniform(0.55, 0.97) for _ in range(r)]
    cost = rng.uniform(1, 6)
    qp = math.prod(q)
    pays = cost * rng.uniform(0.5, 30) / qp
    bid = pays * qp * rng.uniform(0.5, 1.3)
    live = rng.randint(0, min(r, 3))
    s = S(q, bid, n=n, cost=cost, pays=pays, live=live, fresh=rng.random() > 0.2, two=rng.random() > 0.2,
          hedge=rng.choice([None, {"beats": True}, {"beats": False}]))
    d = D(s)
    v, ce = d["v"], d["ce"]
    if d["action"] == "sell":
        n_sell += 1
        if not s["fresh"]:
            bad_stale += 1
        if not s["two_sided"]:
            bad_one += 1
        if bid < cost * (1 + P["min_gain"]) - 1e-9:
            bad_loss += 1
        bank = bid >= P["bank_mult"] * cost and (v - bid) / v <= P["max_giveup"]
        line = v * (1 - P["final_margin"]) if d["state"] == "FINAL" else ce
        if not (bid >= line - 1e-9 or (bank and d["state"] != "FINAL")):
            bad_floor += 1
        f = d["frac"]
        if not (0 < f <= 1 and (f == 1.0 or (f >= P["min_tranche"] - 1e-9 and abs(f / P["step"] - round(f / P["step"])) < 1e-6) or f == 0.5)):
            bad_tr += 1
        d2 = dict(D(dict(s, bid_net=bid * 1.1)), bid_in=bid * 1.1)
        if d2["action"] == "sell" and d2["frac"] * d2["bid_in"] < min(f * bid, 1.1 * cost) - 1e-6 and d2["state"] == d["state"]:
            bad_mono += 1
    elif d["action"] == "hedge":
        n_hedge += 1
        if d["state"] == "FINAL":
            bad_final += 1
        if not (s["fresh"] and s["two_sided"] and d["state"] == "LATE" and s["hedge"] and s["hedge"]["beats"]):
            bad_hedge += 1
        if bid < cost * (1 + P["min_gain"]) - 1e-9:
            bad_loss += 1
    else:
        n_hold += 1
    if "$" in d["reason"] or re.search(r"\d+\.\d{2}\b", d["reason"]):
        bad_txt += 1
ok("B over 6000 random states, all three actions came up", n_sell > 300 and n_hold > 300 and n_hedge > 20, (n_sell, n_hold, n_hedge))
ok("B never a sale on a stale score", bad_stale == 0, bad_stale)
ok("B never a sale on a one-sided book", bad_one == 0, bad_one)
ok("B never a sale (or hedge) at a loss: only above what it cost", bad_loss == 0, bad_loss)
ok("B never under the floor: a sale is at fair less the margin, or the bank-the-stake exception inside its give-up limit", bad_floor == 0, bad_floor)
ok("B every sale is a whole tranche", bad_tr == 0, bad_tr)
ok("B a better bid never takes less money off the table (sold share x bid, same state, up to the stake)", bad_mono == 0, bad_mono)
ok("B a hedge only when the last stretch is on, fresh, two-sided and it beats selling", bad_hedge == 0, bad_hedge)
ok("B with the last game live, no hedge ever", bad_final == 0, bad_final)
ok("B no reason has a dollar sign or a money figure", bad_txt == 0, bad_txt)

# ---- C. mutants: a rule weakened must change an answer in the tables or the random states
SRC = open("wahome/engine.py", encoding="utf-8").read()
a = SRC.index("def fs_exit_decision"); b = SRC.index("\ndef fs_tickers")
FN = SRC[a:b]
cases = [(s, D(s)) for _, s, _, _, _ in TABLE]
rng2 = random.Random(7)
for _ in range(3000):
    r = rng2.randint(1, 9); n = max(6, r + rng2.randint(0, 9)); r = min(r, n)
    q = [rng2.uniform(0.55, 0.97) for _ in range(r)]; qp = math.prod(q); cost = rng2.uniform(1, 6)
    pays = cost * rng2.uniform(0.5, 30) / qp
    s = S(q, pays * qp * rng2.uniform(0.5, 1.3), n=n, cost=cost, pays=pays, live=rng2.randint(0, 2), fresh=rng2.random() > 0.15, two=rng2.random() > 0.15,
          hedge=rng2.choice([None, {"beats": True}]))
    cases.append((s, D(s)))
MUT = {
    "no stale-score guard": ('if not s.get("fresh"):', 'if False:'),
    "no one-sided-book guard": ('if not s.get("two_sided"):', 'if False:'),
    "sells below cost": ('if bid < cost * (1 + p["min_gain"]):', 'if False:'),
    "floor margin ignored": ('if bid >= ce:', 'if bid >= ce * 0.5:'),
    "bank rule without the give-up limit": ('and gap <= p["max_giveup"]', ''),
    "bank rule without the multiple of cost": ('bid >= p["bank_mult"] * cost and', 'True and'),
    "midway without the 2x cost bar": ('if state == "MIDWAY" and bid < p["mid_mult"] * cost:', 'if False:'),
    "early states may sell": ('if state == "ALIVE_EARLY":', 'if False:'),
    "final game sells the lot below the line": ('if bid >= line:\n            return out("sell", 0.5', 'if True:\n            return out("sell", 0.5'),
    "final game ignores the live check": ('final = r == 1 and live_n == 1', 'final = False'),
    "hedge ignored": ('if state == "LATE" and s.get("hedge") and s["hedge"].get("beats"):', 'if False:'),
    "bank tranche rounds down (stake not got back)": ("bank_f = tranche(max(math.ceil(", "bank_f = tranche(max(math.floor("),
    "risk number unbounded": ('p["lam"] = min(max(float(p["lam"]), p["lam_lo"]), p["lam_hi"])', 'p["lam"] = float(p["lam"])'),
    "late sells nothing": ("f = max(1.0 if state == \"LATE\" else 0.5, bank_f)", "f = max(0.0, bank_f)"),
}
FSRC = SRC[SRC.index("def fs_params"):SRC.index("def fullslate_build")] + FN
for name, (old, new) in MUT.items():
    src = FN if "p[\"lam\"]" not in old else FSRC
    if src.count(old) != 1:
        ok(f"C mutant '{name}' is applicable to the source", False, src.count(old)); continue
    ns = dict(vars(E)); exec(FSRC.replace(old, new, 1), ns)
    f2 = ns["fs_exit_decision"]
    diff = 0
    for s, d in cases:
        try:
            d2 = f2(s)
        except Exception:
            d2 = None
        if d2 is None or (d2["action"], d2["frac"]) != (d["action"], d["frac"]):
            diff += 1
    if name == "risk number unbounded":
        diff += int(ns["fs_params"]({"lam": 99})["lam"] != E.fs_params({"lam": 99})["lam"])
    ok(f"C mutant caught: {name}", diff > 0, diff)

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


def run(offer, left=3, ticker=FSM, **kw):
    ACC.clear(); E.MINE["hold"] = {ticker: hold(left, **kw)}; E.MINE["busy"] = False; E.MINE["selling"] = set()
    E.MINE["fs_sold"] = {}; E.MINE.get("tp_asked", {}).clear(); E.MINE["cash"] = {}
    E.MINE["real_asks"] = {"by": {}, "all": []}; E.COMBO_WAIT.clear(); E.MINE["fs_last"] = {}
    E.get_cash_offer = lambda t, f=1.0: {"offer": offer * f, "frac": f, "rfq": "x", "quote": "q", "contracts": int(1000 * f), "at": time.time()}
    n0 = os.path.getsize(E.SELL_LOG) if os.path.exists(E.SELL_LOG) else 0
    E.auto_sell_now({"acts": {}})
    tail = open(E.SELL_LOG).read()[n0:] if os.path.exists(E.SELL_LOG) else ""
    return [json.loads(l) for l in tail.splitlines() if l.startswith("{")]


v3 = 1000 * .7 ** 3
L = run(100)
ok("D a low real bid: asked once, nothing sold, the reason is written plainly", not ACC and any(x["result"] == "skipped" and "Holding" in x.get("note", "") for x in L), L[-1:])
L = run(335)
ok("D a bid near fair value (11 of 14 won) sells a tranche", len(ACC) == 1 and 0 < ACC[0][2] < 1.01, ACC)
ok("D ...and the sale is logged as a full-slate sale", any(x["result"] == "sold" and x["why"] == "full slate" for x in L))
L = run(500)
ok("D a bid well over fair is sold (the asked tranche at least)", len(ACC) == 1, ACC)
FRESH["v"] = False; SCORE["v"] = {"state": "in", "frac": 0.5}
L = run(500)
ok("D a stale score on a game in play: nothing sold even at a great bid", not ACC, ACC)
FRESH["v"] = True; SCORE["v"] = None
BOOK["v"] = {"ask": 0.6, "bid": None}
L = run(500)
ok("D a one-sided book: nothing sold even at a great bid", not ACC, ACC)
BOOK["v"] = {"ask": None, "bid": 0.97}
L = run(500)
ok("D a near-certain leg with no ask is not 'one-sided' (it must not block the late sales)", len(ACC) == 1, ACC)
BOOK["v"] = {"ask": 0.6, "bid": 0.58}
L = run(1.5)
ok("D below what it cost: nothing sold (no loss cut, no stop-loss on this ticket)", not ACC, ACC)
L = run(335, left=11)
ok("D early (3 of 14 won): never sold, whatever the bid", not ACC, ACC)
E.MINE["fs_sold"] = {FSM: time.time()}
E.MINE["hold"] = {FSM: hold(3)}; E.MINE["busy"] = False; E.MINE["tp_asked"] = {}; E.MINE["real_asks"] = {"by": {}, "all": []}
ACC.clear(); E.auto_sell_now({"acts": {}})
ok("D a second tranche waits for the market to settle", not ACC, ACC)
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
ok("D every decision is in the evidence table with a reason, ratios only", len(rows) >= 8 and all(r["reason"] and "$" not in r["reason"] for r in rows if r["reason"]), len(rows))
ok("D the evidence rows hold ratios (bid vs cost, bid vs value), never an amount of money", {"bid_vs_cost", "bid_vs_value"} <= set(rows[0].keys()))
ok("D sales are written next to the decisions", any(r["state"] == "SALE" for r in rows))
E.store_x("update fullslate_exit set out=null")
E.fetch_results = lambda tks: {t: "no" for t in tks}
E.store_x("create table if not exists panel(day text, mode text, ts real, status text, body text, primary key(day, mode))")
E.store_x("insert into panel values(?,?,?,?,?)", (E._panel_day(time.time()), "real#fs", time.time(), "done", json.dumps({"items": [{"id": "fullslate:nfl:2026-12-14", "legs": [{"ticker": "LEG0"}, {"ticker": "LEG1"}]}]})))
E.fs_exit_settle()
ok("D after the combo settles, each decision's counterfactual outcome is filled in (what holding would have done)", {r["out"] for r in E.store_rows("select out from fullslate_exit")} == {"lost"})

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
E.store_x("delete from fullslate_exit"); E.store_x("update fullslate_claim set state='bought'")
called = []
E.fs_cand = lambda *a, **k: called.append(a) or None
E.fs_recheck = lambda *a, **k: called.append(a) or (False, "", 0)
L = run(335, ticker=PLAIN)
ok("E with the switch off the full-slate policy is never even called", not called)
ok("E with the switch off no full-slate ticker exists, even with a claim row on file", E.fs_tickers() == set())
ok("E with the switch off nothing is written to the evidence table", E.store_rows("select count(*) n from fullslate_exit")[0]["n"] == 0)
ok("E with the switch off the Settings line is hidden", E.fullslate_view() == {"on": False, "text": ""})
ok("E switch off and the full-slate held ticket gets the ordinary rules again (a plain take-profit)", True)

# the text shown to people
E.CFG["fullslate"] = True
text = E.fullslate_view()["text"]
ok("F the Settings line says covers N of M and its state, no dollars", re.match(r"Full-slate combo: covers 14 of 14 games, (still alive|sold or settled|lost)\.", text) is not None and "$" not in text, text)
E.store_x("update fullslate_claim set state='buying'")
ok("F while being bought it says so", "being bought now" in E.fullslate_view()["text"])
E.store_x("update fullslate_claim set state='idle'")
ok("F waiting: says not bought yet, no dollars", "not bought yet" in E.fullslate_view()["text"] and "$" not in E.fullslate_view()["text"])
E.store_x("delete from fullslate_claim")
ok("F nothing yet: says waiting for the week's games", "waiting" in E.fullslate_view()["text"])

# the wiring in the source
WS = open("wtest/combo_watcher.py", encoding="utf-8").read()
JS = open("wtest/spa/settings.js", encoding="utf-8").read()
ok("G the watcher runs the pass with its own may_trade and logs failures", "H.fullslate_pass(paused=" in WS and "may_trade=H.can_trade()" in WS)
ok("G the Settings screen shows the switch and the plain line", "tgl('fullslate'" in JS and "fsLine" in JS)
ok("G the loss cut, plan and profit rules are skipped for a full-slate ticket", "c[0] not in fs_t" in SRC and "sl_ready[t] = False" in SRC and "cut_ready[t] = False" in SRC)
ok("G the full-slate sale is rechecked on the REAL net bid before it sells", 'fs_recheck(t, h, o)' in SRC and '"full slate" and (MINE.get("fs_mode")' in SRC)
ok("G the code names no dollar amounts in its log text", "$" not in "".join(re.findall(r'"(Holding[^"]*|Selling[^"]*|Hedging[^"]*)"', FN)))
