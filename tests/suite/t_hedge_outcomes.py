# CHECK: group=engine
# Issue #172 (PR 1, measure only): every weighed hedge leaves a full row in hedge_seen (pick, contracts, payout, hedge ask, book spread,
# why it was blocked), the pick's result is filled in later from Kalshi's public result, and a pure read-only gate (hedge_gate_rows)
# compares hedging with selling net of fees. Nothing here may change a sale or a hedge: the live decisions are identical with the
# `hedge_shadow` switch on or off. No real orders: every trading call is faked.
import os, time, json, tempfile, importlib.util
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
spec = importlib.util.spec_from_file_location("E", "wahome/engine.py"); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
E.store_open(os.path.join(tempfile.mkdtemp(), "h.db")); E.HERE = tempfile.mkdtemp()
E.SMART_FILE = os.path.join(E.HERE, "smart.json"); E.SMART_CACHE["at"] = 0
E.SELL_LOG = os.path.join(E.HERE, "sells.jsonl"); E.HEDGES = os.path.join(E.HERE, "hedges.json")
ok = lambda n, c: print(("PASS " if c else "FAIL ") + n)
now = time.time()
T = "KXNBAGAME-26NOV19LALBOS-LAL"
T2 = "KXNBAGAME-26NOV19LALBOS-BOS"
E.CFG.update(auto_sell=True, auto_hedge=True, prefer_hedge=True, hedge_cap=100, stop_loss=False, smart_sell=True,
             ride=2, take_profit=0, lock_trail=False, auto_cap=5)
E.MINE["all_games"] = {"g": [{"ticker": T, "pick": "Lakers", "p": 0.7}, {"ticker": T2, "pick": "Celtics", "p": 0.3}]}
h = {"label": "Combo 1", "need": [(("yes", T), "Lakers")], "pre_of": {T: 0.6}, "ch_of": {T: 0.7},
     "legs_left": [(0.7, True, 0)], "cost": 10, "p": 0.7, "pays": 20, "won_some": True, "left": 1}
SC = {"sc": None}
E.leg_score = lambda l: SC["sc"]
E.SCORES_BY["nba"] = {"at": now, "by": {}}
live = {"state": "in", "frac": 0.3, "detail": "Q4 6:00", "brk": False}
BOOK = {"b": {"bid": 0.29, "ask": 0.3, "spread": 0.01}}
E.book_depth = lambda tk, max_age=60: BOOK["b"]
sent, sold, logs = [], [], []
E.kalshi_send = lambda m, p, b=None, params=None: (sent.append((p, b)), {"fill_count": b["count"]})[1]
E.can_trade = lambda: True
E.take_profit_reason = lambda t, h, cut_ok=False: ("smart", 5.0)
E.get_cash_offer = lambda t, f=1.0: {"offer": 13.0, "frac": 1.0, "rfq": "x", "contracts": 20, "at": E.time.time()}
E.fetch_account = lambda **k: ([{"ticker": "C1", "status": "pending", "pays": 20}], None)
E.sold_today = lambda: 0
E.smart_sell_singles = lambda: []
E.accept_cash = lambda t, floor=None: (sold.append(t), "✅ sold")[1]
E.drop_cash = lambda t: E.MINE["cash"].pop(t, None)
E.haptic = lambda *a: None
real_log = E.log_decision
E.log_decision = lambda rec: (logs.append(rec), real_log(rec))
E.MINE["busy"] = False; E.MINE.setdefault("selling", set()); E.MINE["cash"] = {}
plan = {"acts": {}}


def tick(dt_, sc, **hx):
    SC["sc"] = sc
    E.time.time = lambda: now + dt_
    E.SCORES_BY["nba"]["at"] = now + dt_
    E.MINE["hold"] = {"C1": dict(h, **hx)}
    E.MINE["tp_asked"] = {}; E.MINE.pop("real_asks", None); E.MINE["cash"] = {}
    return E.auto_sell_now(plan)


def reset():
    sent.clear(); sold.clear(); logs.clear()
    E.MINE["sl_streak"] = {}; E.MINE["cut_told"] = {}
    E.save_json(E.HEDGES, {})
    E.HEDGE_SEEN.clear(); E.HEDGE_BOOK.clear(); E.HEDGE_BUF["ops"].clear()
    E._hedge_table()
    E.store_x("delete from hedge_seen")
    BOOK["b"] = {"bid": 0.29, "ask": 0.3, "spread": 0.01}


def rows():
    E.hedge_flush()                       # (#173) the note/tag only queue; the flush writes them off the sale path
    return E.store_rows("select * from hedge_seen order by ts")


# ---- (1) the row's contents, and the migration of an older table
ok("the shadow is on by default", E.CFG.get("hedge_shadow", True) is True)
reset()
tick(0, live)
r = rows()
ok("a weighed hedge writes exactly one row", len(r) == 1)
r = r[0] if r else {}
ok("row: the pick's ticker and side", r.get("leg") == T and r.get("leg_side") == "yes")
ok("row: hedge contracts, the combo's payout and the hedge's ask", r.get("hn") == 20 and r.get("payout") == 20 and abs((r.get("hask") or 0) - 0.3) < 1e-9)
ok("row: the old columns are unchanged (whole, locked, hcost, cost, ok)", r.get("whole") == 13.0 and abs(r.get("locked", 0) - 13.7) < 1e-9
   and abs(r.get("hcost", 0) - 6.3) < 1e-9 and r.get("cost") == 10 and r.get("ok") == 1)
ok("row: the result is empty until the pick settles", r.get("leg_out") is None)
tick(0, live)
ok("one row per combo per 10 minutes", len(rows()) == 1)

# ---- (2) blocked hedges are written too, tagged with why
def why_of(sc, **hx):
    reset()
    tick(0, sc, **hx)
    rr = rows()
    return rr[0]["blocked_by"] if len(rr) == 1 else "rows=%d" % len(rr)
ok("waiting to confirm: tagged confirm", why_of(live) == "confirm")
ok("halftime: tagged break", why_of(dict(live, detail="Half", brk=True)) == "break")
ok("game over: tagged guard", why_of(dict(live, state="post", detail="Final")) == "guard")
E.CFG["hedge_cap"] = 5
ok("over the cap: tagged cap", why_of(live) == "cap")
E.CFG["hedge_cap"] = 100
reset()
SC["sc"] = live; E.time.time = lambda: now + 500; E.SCORES_BY["nba"]["at"] = now + 300
E.MINE["hold"] = {"C1": dict(h)}; E.MINE["tp_asked"] = {}; E.MINE.pop("real_asks", None)
E.auto_sell_now(plan)
rr = rows()
ok("a stale score: tagged stale", len(rr) == 1 and rr[0]["blocked_by"] == "stale")
E.get_cash_offer = lambda t, f=1.0: {"offer": 19.0, "frac": 1.0, "rfq": "x", "contracts": 20, "at": E.time.time()}
ok("a hedge that is worse than the cash-out: tagged worse", why_of(live) == "worse")
E.get_cash_offer = lambda t, f=1.0: {"offer": 13.0, "frac": 1.0, "rfq": "x", "contracts": 20, "at": E.time.time()}
reset()
BOOK["b"] = {"bid": 0.20, "ask": 0.30, "spread": 0.10}
tick(0, live); tick(100, live); tick(200, live)
E.HEDGE_SEEN.clear()
tick(400, live)
rr = rows()
ok("a thin hedge book at the fresh re-read: tagged stale, with the spread saved", rr and rr[-1]["blocked_by"] == "stale" and abs((rr[-1]["hspread"] or 0) - 0.10) < 1e-9)
reset()
E.HEDGE_SEEN.clear()
tick(0, live); E.HEDGE_SEEN.clear(); tick(100, live); E.HEDGE_SEEN.clear(); tick(200, live)
rr = rows()
ok("a hedge that goes through: tagged none, with the fresh ask and spread", sent and rr and rr[-1]["blocked_by"] == "none" and rr[-1]["hspread"] == 0.01)

# ---- (3) migration of an older table, idempotent
db2 = os.path.join(tempfile.mkdtemp(), "old.db")
real_db = E.STORE["db"]
E.STORE["db"] = None; E.store_open(db2)
E.store_x("create table hedge_seen(ts real, ticker text, league text, whole real, locked real, hcost real, cost real, cap real, prefer int, ok int)")
E.store_x("insert into hedge_seen values(1,'OLD','nba',13,13.7,6.3,10,100,1,1)")
E.HEDGE_DDL.update(db=None, new=False)
ok("an old table is migrated", E._hedge_table() and E.HEDGE_DDL["new"])
cols = [c["name"] for c in E.store_rows("pragma table_info(hedge_seen)")]
ok("the new columns are there", all(n in cols for n, _ in E.HEDGE_NEW_COLS))
E.HEDGE_DDL.update(db=None, new=False)
ok("running it again changes nothing", E._hedge_table() and [c["name"] for c in E.store_rows("pragma table_info(hedge_seen)")] == cols)
ok("the old row survives", len(E.store_rows("select * from hedge_seen where ticker='OLD'")) == 1)
E.HEDGE_SEEN.clear(); E.HEDGE_DDL.update(db=None, new=False)
E.hedge_seen_note("C1", h, {"locked": 13.7, "cost": 6.3, "n": 20, "price": 0.3}, 13.0)
ok("(#173) the note only queues: no row until the flush", not E.store_rows("select * from hedge_seen where ticker='C1'"))
E.hedge_flush()
ok("a new row still lands on the migrated table", E.store_rows("select * from hedge_seen where ticker='C1'")[0]["leg"] == T)
# (#173) an ALTER that failed is NOT cached as ready: the next try (after the 5-minute gap) adds the columns
E.STORE["db"] = None; E.store_open(db2 + "b")
E.store_x("create table hedge_seen(ts real, ticker text, league text, whole real, locked real, hcost real, cost real, cap real, prefer int, ok int)")
E.HEDGE_DDL.clear(); E.HEDGE_DDL.update(db=None, new=False)
real_add = E._add_column
E._add_column = lambda *a, **k: None
ok("a failed ALTER still leaves the thin table usable", E._hedge_table() and not E.HEDGE_DDL["new"])
ok("a failed ALTER is not cached as ready", E.HEDGE_DDL["db"] is None)
E._add_column = real_add
E.HEDGE_DDL["try_at"] = 0
ok("the ALTER is retried and then sticks", E._hedge_table() and E.HEDGE_DDL["new"] and E.HEDGE_DDL["db"] is E.STORE["db"])
E.STORE["db"] = real_db; E.HEDGE_DDL.clear(); E.HEDGE_DDL.update(db=None, new=False)

# ---- (4) the result resolver
E.store_x("create table if not exists hedge_seen(ts real, ticker text, league text, whole real, locked real, hcost real, cost real, cap real, prefer int, ok int)")
E._hedge_table()
def ins(ts, tk, leg, side):
    E.store_x("insert into hedge_seen(ts,ticker,league,whole,locked,hcost,cost,cap,prefer,ok,leg,leg_side,hn,payout,hask,blocked_by) "
              "values(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", (ts, tk, "nba", 13, 13.7, 6.3, 10, 100, 1, 1, leg, side, 20, 20, 0.3, "none"))
real_mr = E._market_results
res = {"A": "yes", "B": "no", "C": "void"}
E._market_results = lambda tks, failed=None: {k: v for k, v in res.items() if k in tks}
old = time.time() - 7200
ins(old, "r1", "A", "yes"); ins(old, "r2", "A", "no"); ins(old, "r3", "B", "yes"); ins(old, "r4", "C", "yes")
ins(old, "r5", "Z", "yes"); ins(time.time() - 60, "r6", "A", "yes"); ins(time.time() - 86400 * 9, "r7", "Z", "yes")
n = E.hedge_tick(time.time())
lo = {x["ticker"]: x["leg_out"] for x in E.store_rows("select ticker, leg_out from hedge_seen")}
ok("a pick that won is 1 and one that lost is 0", lo["r1"] == 1 and lo["r2"] == 0 and lo["r3"] == 0)
ok("a void market is -1", lo["r4"] == -1)
ok("an unsettled recent pick waits (empty)", lo["r5"] is None)
ok("a row under 10 minutes old waits", lo["r6"] is None)
ok("a pick never settled after 5 days is -1", lo["r7"] == -1)
ok("the resolver runs again without changing a settled row", E.hedge_tick(time.time()) == 0 and E.store_rows("select leg_out from hedge_seen where ticker='r1'")[0]["leg_out"] == 1)
E._market_results = lambda tks, failed=None: (_ for _ in ()).throw(OSError("net"))
ins(old, "r8", "A", "yes")
ok("a broken read leaves the row empty and never raises", E.hedge_tick(time.time()) == 0 and
   E.store_rows("select leg_out from hedge_seen where ticker='r8'")[0]["leg_out"] is None)
E._market_results = real_mr
E.CFG["hedge_shadow"] = False
ok("switched off, the resolver does nothing", E.hedge_tick(time.time()) == 0)
E.CFG["hedge_shadow"] = True

# ---- (5) the gate
def mk(i, out, whole=13.0, cost=10.0, payout=20.0, hcost=6.3, hn=20.0, league="nba", ts=None):
    return {"ts": (ts if ts is not None else 1000.0 + i), "ticker": "K%d" % i, "league": league, "whole": whole, "cost": cost, "payout": payout,
            "hcost": hcost, "hn": hn, "leg_out": out, "blocked_by": "none"}
g1 = E._hedge_gain(mk(0, 1))
ok("hedge arm, pick wins: payout - cost - hedge cost, less the sale's net", abs(g1 - ((20 - 10 - 6.3) - (13.0 - 20 * E.single_fee(0.65, 20) - 10))) < 1e-9)
g0 = E._hedge_gain(mk(0, 0))
g0b = E._hedge_gain(mk(0, 0, hn=10.0))
ok("hedge arm, pick loses: only the hedge's contracts at $1 pay", abs(g0b - ((10 - 10 - 6.3) - (13.0 - 20 * E.single_fee(0.65, 20) - 10))) < 1e-9)
ok("pick wins and loses give the same hedge pay when the hedge covers the payout", abs(g0 - g1) < 1e-9)
ok("junk gains are None", all(E._hedge_gain(x) is None for x in (mk(0, None), mk(0, -1), mk(0, 2), mk(0, True), mk(0, 1, whole=float("nan")),
   mk(0, 1, cost=0), mk(0, 1, payout=-3), mk(0, 1, hn=0), mk(0, 1, hcost="x"), {}, {"leg_out": 1})))
# hedging clearly better: a cheap hedge locks in much more than the offer, every time
good = [mk(i, i % 2, whole=8.0, hcost=5.0) for i in range(40)]
bad = [mk(i, i % 2, whole=19.0, hcost=9.0) for i in range(40)]
ok("40 settled spots where hedging wins by a lot: QUALIFIES", E.hedge_gate_rows(good)["verdict"] == "QUALIFIES")
ok("40 settled spots where selling wins: does not qualify", E.hedge_gate_rows(bad)["verdict"] == "FAILS")
ok("too few settled spots: COLLECTING", E.hedge_gate_rows(good[:5])["verdict"] == "COLLECTING")
ok("no rows, junk rows and a non-list are COLLECTING", all(E.hedge_gate_rows(x)["verdict"] == "COLLECTING" for x in ([], [None, 3, "x", {}], None, "rows", 5)))
ok("rows without a result are not counted", E.hedge_gate_rows([mk(i, None, whole=8.0, hcost=5.0) for i in range(40)])["verdict"] == "COLLECTING"
   and E.hedge_gate_rows([mk(i, -1, whole=8.0, hcost=5.0) for i in range(40)])["n"] == 0)
nan = [dict(x, whole=float("nan")) for x in good]
ok("NaN rows are COLLECTING", E.hedge_gate_rows(nan)["verdict"] == "COLLECTING")
ok("one combo weighed many times counts once", E.hedge_gate_rows([dict(mk(0, 1, whole=8.0, hcost=5.0), ts=1000.0 + k) for k in range(40)])["n"] == 1)
old_good_new_bad = [mk(i, i % 2, whole=8.0, hcost=5.0) for i in range(40)] + [mk(100 + i, i % 2, whole=19.0, hcost=9.0) for i in range(30)]
ok("old picks that win but the newest 30% disagree: does not qualify", E.hedge_gate_rows(old_good_new_bad)["verdict"] == "FAILS")
ok("a league filter and a since filter narrow the rows", E.hedge_gate_rows(good, group="nfl")["n"] == 0 and E.hedge_gate_rows(good, since=1020.0)["n"] == 20)
ok("the strict bar asks for more settled spots", E.hedge_gate_rows(good, strict=True)["need"] == E.ECG["strict_min_n"])
ok("the gate never writes: the rows it was handed are unchanged", good == [mk(i, i % 2, whole=8.0, hcost=5.0) for i in range(40)])

# a record whose mean is positive but whose spread is wide: only the t bar can stop it
import random
G0 = E._hedge_gain(mk(0, 1))
def with_gain(i, g):
    return mk(i, i % 2, hcost=6.3 - (g - G0))
thin = None
for seed in range(400):
    rg = random.Random(seed)
    cand = [with_gain(i, rg.gauss(0.45, 1.0)) for i in range(40)]
    v = E.hedge_gate_rows(cand)
    if v["verdict"] == "FAILS" and v["train_mean"] > 0 and v["hold_mean"] > 0 and v["boot_low"] > 0 and v["t"] < E.ECG["t_bar"]:
        thin = cand
        break
ok("setup: a thin record exists where only the t bar says no", thin is not None)

# ---- (6) the status line: plain words, no dollars; fails closed
E.HEDGE_GATE_CACHE.update(at=0.0, v=None)
real_load = E.hedge_load_rows
E.hedge_load_rows = lambda: (_ for _ in ()).throw(OSError("unreadable"))
s = E._aps_hedge(now)
ok("an unreadable table says so and stays collecting", s["verdict"] == "COLLECTING" and "can't read" in s["text"])
E.HEDGE_GATE_CACHE.update(at=0.0, v=None)
E.hedge_load_rows = lambda: good
s = E._aps_hedge(now)
ok("a qualifying record is said plainly", s["verdict"] == "QUALIFIES" and "beat selling" in s["text"] and "nothing changes by itself" in s["text"])
E.HEDGE_GATE_CACHE.update(at=0.0, v=None)
E.hedge_load_rows = lambda: bad
ok("a losing record is said plainly", "did not clearly beat selling" in E._aps_hedge(now)["text"])
E.HEDGE_GATE_CACHE.update(at=0.0, v=None)
E.hedge_load_rows = lambda: good[:3]
t_ = E._aps_hedge(now)["text"]
ok("collecting shows counts only", "3 of the 20" in t_ and "$" not in t_)
ok("no verdict line ever has a dollar sign", all("$" not in E._aps_hedge(now)["text"] for _ in (0,)))
E.hedge_load_rows = real_load
E.CFG["hedge_shadow"] = False
ok("switched off, the line says it is off", E._aps_hedge(now)["state"] == "off")
E.CFG["hedge_shadow"] = True
ok("the verdict reaches the status lines", any(l.startswith("[Hedge check]") for l in E.ap_status_lines({"headline": "h", "brake": "b", "rows": [],
   "ride": {"text": ""}, "losscut": {"text": "", "leagues": []}, "lossguards": {}, "hedge": {"text": "x"}})))

# ---- (7) the live decisions are identical with the shadow on and off
def drive():
    reset()
    out = []
    for dt_, sc in ((0, live), (100, live), (200, live), (260, dict(live, detail="Half", brk=True)), (300, live)):
        E.HEDGE_SEEN.clear()
        tick(dt_, sc)
        out.append(([(p_, {k: v for k, v in (b_ or {}).items() if k != "client_order_id"}) for p_, b_ in sent], list(sold), json.dumps([{k: v for k, v in x.items() if k not in ("ts", "at", "time")} for x in logs], sort_keys=True, default=str),
                    json.dumps(E.MINE.get("sl_streak"), sort_keys=True, default=str)))
    return out
E.CFG["hedge_shadow"] = True
on = drive()
E.CFG["hedge_shadow"] = False
off = drive()
E.CFG["hedge_shadow"] = True
ok("live decisions are identical with the shadow on and off", on == off and any(x[0] for x in on))
E.CFG["hedge_shadow"] = False
reset(); tick(0, live)
ok("switched off, the old thin row is written exactly as before", len(rows()) == 1 and rows()[0]["leg"] is None and rows()[0]["blocked_by"] is None)
E.CFG["hedge_shadow"] = True
# a failing store never touches a sale
real_sx = E.store_x
E.store_x = lambda *a, **k: (_ for _ in ()).throw(OSError("disk"))
reset.__globals__["E"] = E
sent.clear(); sold.clear(); E.HEDGE_SEEN.clear(); E.HEDGE_DDL.update(db=None, new=False)
E.MINE["sl_streak"] = {}
try:
    tick(0, live); raised = False
except Exception:
    raised = True
E.store_x = real_sx
ok("a broken history database never breaks the sale path", not raised)

# ---- (8) mutants: each wrong rule must change an answer these checks look at
def probe():
    return (E.hedge_gate_rows(good)["verdict"], E.hedge_gate_rows(bad)["verdict"], E.hedge_gate_rows(old_good_new_bad)["verdict"],
            round(E._hedge_gain(mk(0, 1)), 6), round(E._hedge_gain(mk(0, 0, hn=10.0)), 6), E.hedge_gate_rows(good[:5])["verdict"],
            E.hedge_gate_rows(thin)["verdict"] if thin else None, E.hedge_block_reason("waiting to confirm"), E.hedge_block_reason("halftime or a break"), E.hedge_block_reason("score feed stale"))
base = probe()
ok("probe baseline", base[:3] == ("QUALIFIES", "FAILS", "FAILS"))
real_gain, real_ecg = E._hedge_gain, dict(E.ECG)
def mut(name, f, undo):
    f()
    try:
        ok("mutant caught: " + name, probe() != base)
    finally:
        undo()
mut("hedge and sale arms swapped", lambda: setattr(E, "_hedge_gain", lambda r: (lambda g: None if g is None else -g)(real_gain(r))), lambda: setattr(E, "_hedge_gain", real_gain))
mut("the loss-side payout ignored", lambda: setattr(E, "_hedge_gain", lambda r: real_gain(dict(r, hn=r.get("payout")))), lambda: setattr(E, "_hedge_gain", real_gain))
mut("the hedge's cost left out", lambda: setattr(E, "_hedge_gain", lambda r: real_gain(dict(r, hcost=0.0))), lambda: setattr(E, "_hedge_gain", real_gain))
mut("the holdout dropped", lambda: E.ECG.update(holdout=0.0), lambda: E.ECG.update(holdout=real_ecg["holdout"]))
mut("the minimum count dropped", lambda: E.ECG.update(min_n=1, train_min=1, hold_min=1), lambda: E.ECG.update(min_n=real_ecg["min_n"], train_min=real_ecg["train_min"], hold_min=real_ecg["hold_min"]))
mut("the t bar removed", lambda: E.ECG.update(t_bar=-1e9), lambda: E.ECG.update(t_bar=real_ecg["t_bar"]))
real_brk = E.hedge_block_reason
mut("block reasons all 'guard'", lambda: setattr(E, "hedge_block_reason", lambda w: "guard"), lambda: setattr(E, "hedge_block_reason", real_brk))
ok("probe restored", probe() == base)
