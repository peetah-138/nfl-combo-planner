# CHECK: group=engine
# The per-combo action chooser, PR A (record only): the pure decision (HOLD / SELL / HEDGE / CUT by value per contract after fees, a margin
# to beat HOLD, ties to HOLD, an unknown is never a zero, anything doubtful holds); the row recorder (once per combo per ten minutes, queued in
# memory, written by the flush, capped, kill switch); the settlement scoring both ways; the gate; and that the live decisions are
# byte-identical with the feature on, off, or raising. Every trading call is faked.
import os, io, json, time, tempfile, importlib.util, contextlib
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
spec = importlib.util.spec_from_file_location("E", "wahome/engine.py"); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
E.store_open(os.path.join(tempfile.mkdtemp(), "h.db")); E.HERE = tempfile.mkdtemp()
E.SMART_FILE = os.path.join(E.HERE, "smart.json"); E.SMART_CACHE["at"] = 0
E.SELL_LOG = os.path.join(E.HERE, "sells.jsonl"); E.PREGAME = os.path.join(E.HERE, "pregame.json")
E.LCS_FILE = os.path.join(E.HERE, "combo_losscut_state.json")
ok = lambda n, c: print(("PASS " if c else "FAIL ") + n)
ENG = open("wahome/engine.py", encoding="utf-8").read()
NOW = time.time()
T = "KXNBAGAME-26NOV19LALBOS-LAL"


def func_src(name):
    i = ENG.index("\ndef %s(" % name) + 1
    j = ENG.index("\n\n\n", i)
    return ENG[i:j] + "\n"


def mutate(name, old, new):
    """Runs one function with one change (which must be there) and returns the changed copy; the real one is put back."""
    real = getattr(E, name)
    src = func_src(name)
    assert src.count(old) == 1, (name, old)
    exec(src.replace(old, new), E.__dict__)
    changed = getattr(E, name)
    setattr(E, name, real)
    return changed


def base(**kw):
    d = {"kind": "combo", "league": "nba", "kinds": ["win"], "q": 0.5, "lam": 0.5, "cost_c": 15.0, "bid_c": None, "slip": None,
         "hedge_c": None, "legs_left": 1, "live": True, "score": "fresh", "score_why": ""}
    d.update(kw)
    return d


D = E.combo_decide
# ---- the pure decision. hold = 100*(0.5 - 0.5*0.5) - 15 = 10 cents per contract
r = D(base())
ok("nothing to compare with: holds, and says so", r["action"] == "HOLD" and r["ev"]["HOLD"] == 10.0 and "no real offer" in r["reason"])
ok("the unavailable actions are None, never 0", r["ev"]["SELL"] is None and r["ev"]["HEDGE"] is None and r["ev"]["CUT"] is None)
r = D(base(bid_c=70.0, slip=1.0))
ok("a good bid beats holding by more than the margin: SELL, with its value", r["action"] == "SELL" and r["ev"]["SELL"] == 55.0)
ok("the reason is plain words with the gap in cents", "selling now" in r["reason"] and "45.0 cents per contract" in r["reason"])
ok("a bid that wins by exactly the margin is a tie: HOLD", D(base(bid_c=30.0, slip=1.0))["action"] == "HOLD")
ok("one hundredth of a cent over the margin sells", D(base(bid_c=30.01, slip=1.0))["action"] == "SELL")
ok("a learned slip under 1 shrinks the bid", D(base(bid_c=40.0, slip=0.5))["ev"]["SELL"] == 5.0 and D(base(bid_c=40.0, slip=0.5))["action"] == "HOLD")
ok("a slip over 1 never raises the bid", D(base(bid_c=70.0, slip=1.7))["ev"]["SELL"] == 55.0)
r = D(base(q=0.05, bid_c=10.0, slip=1.0))
ok("a loss that holding is expected to lose more on: CUT (the bid is under what was paid)", r["action"] == "CUT" and r["ev"]["CUT"] == -5.0 and r["ev"]["SELL"] is None)
r = D(base(bid_c=70.0, slip=1.0, hedge_c=80.0))
ok("a hedge worth more than the sale wins", r["action"] == "HEDGE" and r["ev"]["HEDGE"] == 65.0)
ok("a hedge that ties a sale keeps the first listed (hedge), never both", D(base(bid_c=80.0, slip=1.0, hedge_c=80.0))["action"] == "HEDGE")
ok("a hedge alone, beating hold by the margin, is taken", D(base(hedge_c=70.0))["action"] == "HEDGE")
ok("a custom margin is honoured", D(base(bid_c=30.01, slip=1.0), {"edge_c": 6.0})["action"] == "HOLD")
ok("the margin comes from the constant by default", E.CHOOSER["edge_c"] == 5.0)
dec = D(base(bid_c=70.0, slip=1.0))
ok("the inputs used are returned", dec["inputs"]["q"] == 0.5 and dec["inputs"]["bid_c"] == 70.0 and dec["inputs"]["league"] == "nba")
ok("double down is never an action", all(D(base(bid_c=b, slip=1.0, hedge_c=h))["action"] in ("HOLD", "SELL", "HEDGE", "CUT") for b in (None, 20.0, 90.0) for h in (None, 95.0)))

# fail closed: each doubtful input holds, even with a tempting offer
tempt = dict(bid_c=95.0, slip=1.0, hedge_c=99.0)
for name, kw in (("unknown league", {"league": ""}), ("mixed league", {"league": "mix"}), ("other league", {"league": "other"}),
                 ("league not text", {"league": None}), ("a spread leg", {"kinds": ["win", "spread"]}), ("a total leg", {"kinds": ["total"]}),
                 ("no kinds", {"kinds": []}), ("no fresh score", {"score": "no", "score_why": "no score for a pick still to play"}),
                 ("stale score", {"score": "no", "score_why": "the score feed is stale"}),
                 ("no chance", {"q": None}), ("chance NaN", {"q": float("nan")}), ("chance over 1", {"q": 1.5}), ("chance under 0", {"q": -0.1}),
                 ("chance text", {"q": "0.5"}), ("no risk scale", {"lam": None}), ("negative scale", {"lam": -1.0}),
                 ("no cost", {"cost_c": None}), ("negative cost", {"cost_c": -5.0}), ("cost infinite", {"cost_c": float("inf")})):
    r = D(base(**dict(tempt, **kw)))
    ok("holds on " + name, r["action"] == "HOLD" and r["ev"]["SELL"] is None and r["ev"]["HEDGE"] is None and r["reason"].startswith("holding"))
ok("a bad combo object holds, never raises", D(None)["action"] == "HOLD" and D({})["action"] == "HOLD" and D("x")["action"] == "HOLD")
ok("the stale-score reason says why", "stale" in D(base(score="no", score_why="the score feed is stale"))["reason"])
ok("an unknown offer is not a zero offer: no SELL value at all", D(base(bid_c=None, slip=1.0))["ev"]["SELL"] is None)
ok("an unknown slip is not a slip of 1", D(base(bid_c=70.0, slip=None))["ev"]["SELL"] is None and D(base(bid_c=70.0, slip=None))["action"] == "HOLD")
ok("a zero slip makes no sale value", D(base(bid_c=70.0, slip=0.0))["ev"]["SELL"] is None)
ok("no dollar sign in any reason", all("$" not in D(base(**kw))["reason"] for kw in ({}, {"bid_c": 70.0, "slip": 1.0}, {"hedge_c": 90.0}, {"league": ""}, {"q": None})))
ok("pure: the same input gives the same answer", D(base(bid_c=70.0, slip=1.0)) == D(base(bid_c=70.0, slip=1.0)))
src = dict(base(bid_c=70.0, slip=1.0)); D(src)
ok("pure: the input is not changed", src == base(bid_c=70.0, slip=1.0))

# ---- mutants: each breaks the decision and a check above would notice
def decides(fn, **kw):
    real = E.combo_decide
    E.combo_decide = fn
    try:
        return fn(base(**kw))["action"]
    finally:
        E.combo_decide = real

m = mutate("combo_decide", "ev[a] - ev[\"HOLD\"] > edge", "ev[a] - ev[\"HOLD\"] > -1e9")
ok("mutant: margin removed is caught", decides(m, bid_c=27.0, slip=1.0) != "HOLD" and decides(E.combo_decide, bid_c=27.0, slip=1.0) == "HOLD")
m = mutate("combo_decide", "ev[a] - ev[\"HOLD\"] > edge", "ev[a] - ev[\"HOLD\"] >= edge")
ok("mutant: a tie going to the action is caught", decides(m, bid_c=30.0, slip=1.0) == "SELL" and decides(E.combo_decide, bid_c=30.0, slip=1.0) == "HOLD")
m = mutate("combo_decide", "bid, slip = _chn(inp[\"bid_c\"]), _chn(inp[\"slip\"])", "bid, slip = (_chn(inp[\"bid_c\"]) or 0.0), (_chn(inp[\"slip\"]) or 1.0)")
ok("mutant: an unknown offer read as zero is caught", m(base())["ev"]["CUT"] is not None and D(base())["ev"]["CUT"] is None and m(base())["ev"]["SELL"] is None)
m = mutate("combo_decide", "or any(k != \"win\" for k in kinds)", "or False")
ok("mutant: the spread/total check dropped is caught", m(base(kinds=["spread"], **tempt))["action"] != "HOLD" and D(base(kinds=["spread"], **tempt))["action"] == "HOLD")
m = mutate("combo_decide", "in LCS_NOLG or not isinstance", "in () or not isinstance")
ok("mutant: the unknown-league check dropped is caught", m(base(league="mix", **tempt))["action"] != "HOLD" and D(base(league="mix", **tempt))["action"] == "HOLD")
m = mutate("combo_decide", "if inp[\"score\"] != \"fresh\":", "if False:")
ok("mutant: the fresh-score check dropped is caught", m(base(score="no", **tempt))["action"] != "HOLD")

# ---- the context builder (memory only) on a faked game
SC = {"sc": None}
E.leg_score = lambda l: SC["sc"]
E.SCORES_BY["nba"] = {"at": NOW, "by": {}}
E.leg_start = lambda l, s: E.dt.datetime.fromtimestamp(NOW - 3600, E.dt.timezone.utc)
live = {"state": "in", "frac": 0.4, "detail": "Q3 7:12", "brk": False, "me": 95, "opp": 100, "wp": 0.35}
E.CFG.update(smart_sell=True, ride=2, take_profit=0, lock_trail=False, stop_loss=False, auto_hedge=False, auto_cap=5, loss_cut_default=False,
             chooser_shadow=True)
E.save_json(E.SMART_FILE, {"nba": {"floor": 1.5, "lam": 1.0, "loss": 0.2, "n": 40}}); E.SMART_CACHE["at"] = 0
h = {"label": "Combo 1", "need": [(("yes", T), "Lakers")], "pre_of": {T: 0.6}, "ch_of": {T: 0.15},
     "legs_left": [(0.15, True, 0)], "cost": 10, "p": 0.15, "pays": 20, "won_some": False, "left": 1}
OFFER = {"offer": 2.5, "frac": 1.0, "rfq": "x", "contracts": 20, "at": NOW}
E.fresh_offer = lambda t: OFFER
SC["sc"] = live
inp = E._chooser_inputs("C1", h, NOW)
ok("inputs: league, kind, legs, live", inp["league"] == "nba" and inp["kind"] == "combo" and inp["kinds"] == ["win"] and inp["legs_left"] == 1 and inp["live"] is True)
ok("inputs: what was paid per contract is cost over contracts, in cents", abs(inp["cost_c"] - 50.0) < 1e-9)
ok("inputs: the bid is the net offer per contract in cents", inp["bid_c"] is not None and 0 < inp["bid_c"] <= 12.5 and E.combo_sale_net_info(OFFER)[0] / 20 * 100 == inp["bid_c"])
ok("inputs: a fresh score and a real risk scale", inp["score"] == "fresh" and inp["lam"] is not None and inp["lam"] > 0 and inp["q"] == 0.15)
ok("inputs: the learned slip is read (never above what the code gives)", inp["slip"] == E.knob_auto_slip([T]))
dec = E.combo_decide(inp)
ok("end to end: the decision on real inputs is a valid action with all values after fees", dec["action"] in ("HOLD", "SELL", "HEDGE", "CUT") and dec["ev"]["HOLD"] is not None)
SC["sc"] = None
ok("inputs: no score for the pick: fresh score is no", E._chooser_inputs("C1", h, NOW)["score"] == "no" and E.combo_decide(E._chooser_inputs("C1", h, NOW))["action"] == "HOLD")
SC["sc"] = live
E.SCORES_BY["nba"]["at"] = NOW - 1000
ok("inputs: a stale feed for a live game holds", E._chooser_inputs("C1", h, NOW)["score"] == "no" and E.combo_decide(E._chooser_inputs("C1", h, NOW))["action"] == "HOLD")
E.SCORES_BY["nba"]["at"] = NOW
SP = "KXNBASPREAD-26NOV19LALBOS-LAL5"
hs = dict(h, need=[(("yes", SP), "Lakers")], pre_of={SP: 0.5}, ch_of={SP: 0.15})
ok("inputs: a spread leg holds", E.combo_decide(E._chooser_inputs("C2", hs, NOW))["action"] == "HOLD")
E.OFFER_BAK = OFFER
E.fresh_offer = lambda t: dict(OFFER, rfq="estimate")
ok("inputs: an estimated offer is not a real bid", E._chooser_inputs("C1", h, NOW)["bid_c"] is None)
E.fresh_offer = lambda t: None
ok("inputs: no offer at all is an unknown bid, not zero", E._chooser_inputs("C1", h, NOW)["bid_c"] is None)
E.fresh_offer = lambda t: OFFER
E.CFG["smart_sell"] = False
ok("inputs: smart sell off means no risk scale and a hold", E._chooser_inputs("C1", h, NOW)["lam"] is None and E.combo_decide(E._chooser_inputs("C1", h, NOW))["action"] == "HOLD")
E.CFG["smart_sell"] = True
ok("inputs: a combo with no offer fields at all does not raise", isinstance(E._chooser_inputs("C1", dict(h, pays=None, cost=None), NOW), dict))

# ---- the recorder: once per combo per ten minutes, in memory, switch, caps
E.ROLE_BACKUP = False
E.MINE["hold"] = {"C1": dict(h)}
E.MINE["all_games"] = {"G": [{"ticker": T, "p": 0.12}]}
E.MINE["cash"] = {}


def reset():
    for k in ("rows", "edge", "expo"):
        CH = E.CH_BUF[k]; CH.clear()
    E.CH_BUF["seen"].clear(); E.CH_BUF["xseen"] = 0.0


reset()
calls = {"db": 0}
real_x, real_rows = E.store_x, E.store_rows
E.store_x = lambda *a, **k: (calls.__setitem__("db", calls["db"] + 1), real_x(*a, **k))[1]
E.store_rows = lambda *a, **k: (calls.__setitem__("db", calls["db"] + 1), real_rows(*a, **k))[1]
n = E.chooser_cycle(NOW)
ok("one pass queues one row for the held combo, in memory only (no database call)", n == 1 and len(E.CH_BUF["rows"]) == 1 and calls["db"] == 0)
row = E.CH_BUF["rows"][0]
ok("the row says what the rules did (nothing: HOLD) and what the chooser would do", row["rules_did"] == "HOLD" and row["would_do"] in E.CH_ACTIONS and row["ticker"] == "C1")
ok("the row carries per-contract cents and shares only", abs(row["cost_c"] - 50.0) < 1e-9 and row["legs_left"] == 1 and row["live"] == 1 and row["league"] == "nba")
ok("...no dollar-looking field names", not any(w in c for c in row for w in ("usd", "dollar", "amount", "profit", "pays", "stake")))
ok("the same combo again inside ten minutes: nothing new", E.chooser_cycle(NOW + 599) == 0 and len(E.CH_BUF["rows"]) == 1)
ok("after ten minutes: a new row", E.chooser_cycle(NOW + 601) == 1 and len(E.CH_BUF["rows"]) == 2)
ok("an edge note for the open leg: model chance, board price, fee, edge in cents", len(E.CH_BUF["edge"]) >= 1 and E.CH_BUF["edge"][0]["leg"] == T
   and abs(E.CH_BUF["edge"][0]["ask_c"] - 12.0) < 1e-9 and E.CH_BUF["edge"][0]["edge_c"] < 100 * (0.15 - 0.12))
ok("an exposure snapshot with counts and percents", len(E.CH_BUF["expo"]) >= 1 and E.CH_BUF["expo"][0]["n_open"] == 1 and E.CH_BUF["expo"][0]["top_leg_pct"] == 100.0)
ok("...none of its fields is an amount", not any(w in c for c in E.CH_BUF["expo"][0] for w in ("usd", "dollar", "amount", "cost", "stake")))
reset(); E.CFG["chooser_shadow"] = False
ok("kill switch off: no rows, no edge notes, no exposure", E.chooser_cycle(NOW) == 0 and not E.CH_BUF["rows"] and not E.CH_BUF["edge"] and not E.CH_BUF["expo"])
E.chooser_did_note({"result": "sold", "ticker": "C1", "offer": 2.5})
ok("kill switch off: a sale writes no row either", not E.CH_BUF["rows"])
E.CFG["chooser_shadow"] = True
E.ROLE_BACKUP = True
ok("the backup copy (alerts only) records nothing", E.chooser_cycle(NOW) == 0)
E.ROLE_BACKUP = False
reset()
E.MINE["hold"] = {"C%d" % i: dict(h) for i in range(E.CHOOSER["buf_max"] + 50)}
E.chooser_cycle(NOW)
ok("the in-memory queue is capped", len(E.CH_BUF["rows"]) == E.CHOOSER["buf_max"])
E.MINE["hold"] = {"C1": dict(h)}
reset()

# a bad combo in the book does not stop the rest
E.MINE["hold"] = {"BAD": {"need": "nonsense"}, "C1": dict(h)}
ok("one malformed combo is skipped, the next is still recorded", E.chooser_cycle(NOW) >= 1 and any(r["ticker"] == "C1" for r in E.CH_BUF["rows"]))
E.MINE["hold"] = {"C1": dict(h)}
reset()

# the failure is swallowed
real_cd = E.combo_decide
E.combo_decide = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("boom"))
try:
    with contextlib.redirect_stdout(io.StringIO()):
        got = E.chooser_cycle(NOW)
    ok("a failing decision never escapes the cycle, and nothing is queued", got == 0 and not E.CH_BUF["rows"])
except Exception:
    ok("a failing decision never escapes the cycle, and nothing is queued", False)
E.combo_decide = real_cd
reset()
real_on = E.chooser_on
E.chooser_on = lambda: (_ for _ in ()).throw(RuntimeError("boom"))
try:
    got = E.chooser_cycle(NOW); E.chooser_did_note({"result": "sold", "ticker": "C1"}); E.chooser_cycle_singles(NOW)
    ok("a failing kill-switch read never escapes", got == 0)
except Exception:
    ok("a failing kill-switch read never escapes", False)
E.chooser_on = real_on
ok("the real kill switch reads the setting", (E.CFG.__setitem__("chooser_shadow", False), E.chooser_on())[1] is False and (E.CFG.__setitem__("chooser_shadow", True), E.chooser_on())[1] is True)
mon = mutate("chooser_on", "return bool(shared_flag(\"chooser_shadow\", strict=True))", "return True")
E.CFG["chooser_shadow"] = False
E.chooser_on = mon
ok("mutant: a kill switch that is ignored is caught", E.chooser_cycle(NOW) >= 1 and real_on() is False)
E.chooser_on = real_on
E.CFG["chooser_shadow"] = True
reset()

# ---- what the rules did: the decision log is the one place a sale or hedge is certain
E.fresh_offer = lambda t: OFFER
E.chooser_did_note({"result": "sold", "ticker": "C1", "offer": 2.5, "purpose": "cut a loss"})
ok("a rules cut writes its own row at once, labelled CUT, with the realized value per contract", len(E.CH_BUF["rows"]) == 1
   and E.CH_BUF["rows"][0]["rules_did"] == "CUT" and E.CH_BUF["rows"][0]["rules_val_c"] is not None and 0 < E.CH_BUF["rows"][0]["rules_val_c"] <= 12.5)
E.chooser_did_note({"result": "sold", "ticker": "C1", "offer": 2.5})
ok("...even inside the ten-minute gap (forced), and a plain sale is SELL", len(E.CH_BUF["rows"]) == 2 and E.CH_BUF["rows"][1]["rules_did"] == "SELL")
E.chooser_did_note({"result": "hedged", "ticker": "C1", "locked": 14.0})
ok("a hedge is HEDGE, valued from what it locked per contract", E.CH_BUF["rows"][2]["rules_did"] == "HEDGE" and abs(E.CH_BUF["rows"][2]["rules_val_c"] - 100 * 14.0 / 20 * E.KNOB_HAIRCUT["hedge"]) < 1e-9)
n0 = len(E.CH_BUF["rows"])
E.chooser_did_note({"result": "skipped", "ticker": "C1"}); E.chooser_did_note({"result": "failed", "ticker": "C1"}); E.chooser_did_note({"result": "sold", "ticker": "NOPE"})
ok("a skipped or failed decision, or an unknown bet, writes nothing", len(E.CH_BUF["rows"]) == n0)
E.chooser_did_note({"result": "sold", "ticker": "C1", "offer": 999})
ok("an offer that makes no sense leaves the value unknown, not a guess", E.CH_BUF["rows"][-1]["rules_val_c"] is None)
E.chooser_did_note({"result": "sold", "ticker": "C1", "offer": None})
ok("no offer in the record: unknown, not zero", E.CH_BUF["rows"][-1]["rules_val_c"] is None)

# ---- flush: its own try/except, a table with no dollar columns, age and size caps
reset()
E.chooser_cycle(NOW)
E.chooser_did_note({"result": "sold", "ticker": "C1", "offer": 2.5, "purpose": "cut a loss"})
nrows = len(E.CH_BUF["rows"])
w = E.chooser_flush(NOW)
ok("flush writes the queued rows and empties the queue", w >= nrows and not E.CH_BUF["rows"] and not E.CH_BUF["edge"] and not E.CH_BUF["expo"])
cols = {r[1] for r in E.STORE["db"].execute("pragma table_info(chooser_shadow)").fetchall()}
ok("the table has the feature columns, the values per action, both choices and the outcome fields", {"ts", "ticker", "league", "q", "lam", "cost_c", "ev_hold", "ev_sell", "ev_hedge", "ev_cut", "would_do", "rules_did", "reason", "out", "held_c", "gain_c", "scored"} <= cols)
allc = set()
for tb in ("chooser_shadow", "chooser_edge", "chooser_exposure"):
    allc |= {r[1] for r in E.STORE["db"].execute("pragma table_info(%s)" % tb).fetchall()}
ok("no dollar field in any of the three tables", not any(w_ in c for c in allc for w_ in ("usd", "dollar", "amount", "profit", "pays", "stake", "bankroll")) and "cost" not in allc)
E.CH_BUF["rows"].append({"ts": NOW, "ticker": "X", "would_do": "HOLD", "rules_did": "HOLD"})
real_tab = E._chooser_table
E._chooser_table = lambda: False
ok("flush with no table keeps the rows for the next try and returns 0", E.chooser_flush(NOW) == 0 and len(E.CH_BUF["rows"]) == 1)
E._chooser_table = real_tab
E.store_x = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("db gone"))
try:
    ok("a failing database never escapes the flush", E.chooser_flush(NOW) == 0)
except Exception:
    ok("a failing database never escapes the flush", False)
E.store_x = real_x
E.store_x("delete from chooser_shadow"); reset()
E.store_x("insert into chooser_shadow(ts,ticker) values(?,?)", (NOW - 100 * 86400, "OLD"))
E.CH_BUF["rows"].append({"ts": NOW, "ticker": "NEW", "would_do": "HOLD", "rules_did": "HOLD"})
E.chooser_flush(NOW)
ok("rows older than the age cap are pruned", [r["ticker"] for r in E.store_rows("select ticker from chooser_shadow")] == ["NEW"])
real_max = E.CHOOSER["max_rows"]; E.CHOOSER["max_rows"] = 5
for i in range(12):
    E.CH_BUF["rows"].append({"ts": NOW + i, "ticker": "R%d" % i, "would_do": "HOLD", "rules_did": "HOLD"})
E.chooser_flush(NOW + 20)
ok("the table is held to the row cap, newest kept", E.store_rows("select count(*) n from chooser_shadow")[0]["n"] == 5
   and E.store_rows("select max(ts) m from chooser_shadow")[0]["m"] == NOW + 11)
E.CHOOSER["max_rows"] = real_max
ok("shadow_flush (the other engine copy's flush) writes the chooser rows too", (E.CH_BUF["rows"].append({"ts": NOW, "ticker": "VIA", "would_do": "HOLD", "rules_did": "HOLD"}), E.shadow_flush(NOW + 30))[1] >= 1
   and E.store_rows("select count(*) n from chooser_shadow where ticker='VIA'")[0]["n"] == 1)

# ---- settlement: scored both ways, in cents per contract after fees
E.store_x("delete from chooser_shadow"); E.store_x("delete from chooser_edge"); reset()
T0 = NOW - 5 * 86400
E.store_x("insert into chooser_shadow(ts,ticker,kind,side,league,would_do,rules_did,cost_c,ev_hold,ev_sell,ev_hedge,ev_cut,rules_val_c) values(?,?,?,?,?,?,?,?,?,?,?,?,?)",
          (T0, "W1", "single", "yes", "nba", "SELL", "HOLD", 40.0, 10.0, 30.0, None, None, None))
E.store_x("insert into chooser_shadow(ts,ticker,kind,side,league,would_do,rules_did,cost_c,ev_hold,ev_sell,ev_hedge,ev_cut,rules_val_c) values(?,?,?,?,?,?,?,?,?,?,?,?,?)",
          (T0, "W2", "single", "yes", "nba", "HOLD", "CUT", 40.0, 10.0, None, None, -20.0, 18.0))
E.store_x("insert into chooser_shadow(ts,ticker,kind,side,league,would_do,rules_did,cost_c,ev_hold,ev_sell,ev_hedge,ev_cut,rules_val_c) values(?,?,?,?,?,?,?,?,?,?,?,?,?)",
          (T0, "W3", "single", "yes", "nba", "SELL", "HOLD", 40.0, 10.0, None, None, None, None))
E.store_x("insert into chooser_shadow(ts,ticker,kind,side,league,would_do,rules_did,cost_c,ev_hold,ev_sell,ev_hedge,ev_cut,rules_val_c) values(?,?,?,?,?,?,?,?,?,?,?,?,?)",
          (T0, "W4", "single", "yes", "nba", "SELL", "HOLD", 40.0, 10.0, 30.0, None, None, None))
INS = "insert into chooser_shadow(ts,ticker,kind,side,league,would_do,rules_did,cost_c,ev_hold,ev_sell,ev_hedge,ev_cut,rules_val_c) values(?,?,?,?,?,?,?,?,?,?,?,?,?)"
E.store_x(INS, (T0, "W5", "single", "yes", "nba", "SELL", "HOLD", 40.0, 10.0, 30.0, None, None, None))
E.store_x(INS, (T0 + 100, "W5", "single", "yes", "nba", "HOLD", "CUT", 40.0, 10.0, None, None, -20.0, 18.0))
E.store_x(INS, (T0, "W6", "single", "yes", "nba", "SELL", "HOLD", 40.0, 10.0, 30.0, None, None, None))
E.store_x(INS, (T0 + 100, "W6", "single", "yes", "nba", "HOLD", "SELL", 40.0, 10.0, None, None, None, None))
E.store_x("insert into chooser_edge(ts,ticker,leg,side,kind,league,q,ask_c,fee_c,edge_c) values(?,?,?,?,?,?,?,?,?,?)", (T0, "W1", "W1", "yes", "single", "nba", 0.6, 50.0, 1.7, 8.3))
E.CH_BUF["ddl"] = None
E._market_results = lambda tks, failed=None: {"W1": "no", "W2": "yes", "W3": "yes", "W4": "void", "W5": "no", "W6": "no"}
with contextlib.redirect_stdout(io.StringIO()):
    nres = E.chooser_resolve(NOW)
rows = {r["ticker"]: r for r in E.store_rows("select * from chooser_shadow")}
ok("resolve scores the rows", nres >= 4 and all(r["scored"] == 1 for r in rows.values()))
ok("sold when the pick then lost: the chooser (SELL, 70 after fees) beat the rules (hold, 0) by 70 cents", rows["W1"]["out"] == 0 and rows["W1"]["held_c"] == 0.0 and abs(rows["W1"]["gain_c"] - 70.0) < 1e-9)
ok("cut when the pick then won: the chooser (hold, 100) beat the rules' realized 18 by 82 cents", rows["W2"]["out"] == 1 and abs(rows["W2"]["gain_c"] - 82.0) < 1e-9)
ok("a value that was never known is left unscored, not zero", rows["W3"]["gain_c"] is None and rows["W3"]["chooser_c"] is None)
ok("a void result is not scored", rows["W4"]["out"] == -1 and rows["W4"]["gain_c"] is None)
first5 = E.store_rows("select * from chooser_shadow where ticker='W5' order by ts")[0]
ok("a hold row is scored by what the rules later got when they sold, not by the settled result", abs(first5["rules_c"] - 18.0) < 1e-9 and abs(first5["gain_c"] - 52.0) < 1e-9)
ok("...and when that later sale's value is unknown the row stays unscored (not 0)", E.store_rows("select gain_c, rules_c from chooser_shadow where ticker='W6' order by ts")[0]["gain_c"] is None)
ed = E.store_rows("select * from chooser_edge")[0]
ok("the edge note gets its outcome: the pick lost, so buying at the ask lost the price and fee", ed["out"] == 0 and abs(ed["gain_c"] - (-51.7)) < 1e-9)
n_again = E.chooser_resolve(NOW)
ok("resolving again finds nothing more to do", n_again == 0)
E.store_x("insert into chooser_shadow(ts,ticker,kind,side,league,would_do,rules_did,cost_c,ev_hold) values(?,?,?,?,?,?,?,?,?)", (NOW - 3600, "OPEN1", "single", "yes", "nba", "HOLD", "HOLD", 40.0, 10.0))
E._market_results = lambda tks, failed=None: {}
E.chooser_resolve(NOW)
ok("a bet with no result yet stays open", E.store_rows("select scored from chooser_shadow where ticker='OPEN1'")[0]["scored"] is None)
E._market_results = lambda tks, failed=None: (_ for _ in ()).throw(RuntimeError("network down"))
ok("a network failure never escapes", E.chooser_resolve(NOW) == 0)
ok("the sale follow-up pass's tick never raises and adds nothing to the count", E.chooser_tick(NOW) is None)

# ---- (graduated PR 1, record only) the late-game scoring next to the 0/1 settlement gain, and the acted-row bias
E.store_x("delete from chooser_shadow"); reset()
INSG = ("insert into chooser_shadow(ts,ticker,kind,side,league,would_do,rules_did,cost_c,ev_hold,ev_sell,rules_val_c,acted) "
        "values(?,?,?,?,?,?,?,?,?,?,?,?)")
E.store_x(INSG, (T0, "L1", "combo", "yes", "nfl", "SELL", "HOLD", 40.0, 10.0, 30.0, None, None))        # chooser: sell for 70 gross; the combo ends lost, late value 30
E.store_x(INSG, (T0, "L2", "single", "yes", "nfl", "SELL", "HOLD", 40.0, 10.0, 30.0, None, None))       # a single has no late value
E.store_x(INSG, (T0, "L3", "combo", "yes", "nfl", "SELL", "HOLD", 40.0, 10.0, 30.0, 60.0, 1))           # the chooser REALLY sold (60 net) ...
E.store_x(INSG, (T0 + 600, "L3", "combo", "yes", "nfl", "HOLD", "SELL", 40.0, 10.0, None, 20.0, None))   # ... but the rules sold the same bet LATER for 20
E.store_x(INSG, (T0, "L4", "combo", "yes", "nfl", "SELL", "HOLD", 40.0, 10.0, 30.0, 60.0, 1))           # a real sale and no later rule sale: the rules held, so their side is the late value
E.store_x(INSG, (T0, "L5", "combo", "yes", "nfl", "SELL", "HOLD", 40.0, 10.0, None, None, None))        # chooser value unknown: stays unscored in BOTH gains
E.CH_BUF["ddl"] = None
E._market_results = lambda tks, failed=None: {"L1": "no", "L2": "no", "L3": "no", "L4": "no", "L5": "no"}
real_late = E._lcs_held_late_combo
E._lcs_held_late_combo = lambda r, out, disc=None: 0.30
with contextlib.redirect_stdout(io.StringIO()):
    E.chooser_resolve(NOW)
E._lcs_held_late_combo = real_late
lr = {}
for r_ in E.store_rows("select * from chooser_shadow order by ts"):
    lr.setdefault(r_["ticker"], r_)
ok("L1 a combo records its late-game value next to the old gain: late_c 30 cents and the gain with holding valued there (70 - 30 = 40, not the 0/1 70)",
   abs(lr["L1"]["late_c"] - 30.0) < 1e-9 and abs(lr["L1"]["gain_late_c"] - 40.0) < 1e-9)
ok("L2 the old gain_c is untouched by the new fields (live gates read it)", abs(lr["L1"]["gain_c"] - 40.0) < 1e-9 and lr["L2"]["gain_c"] is not None and abs(lr["L2"]["gain_c"] - 70.0) < 1e-9)
ok("L3 a single has no late value: both new fields empty, never 0", lr["L2"]["late_c"] is None and lr["L2"]["gain_late_c"] is None)
ok("L4 the acted row: the rules' side is their LATER sale (20), so the gain is 60 - 20 = 40 (the old gain_c keeps 60 - 30 = 30)",
   abs(lr["L3"]["gain_late_c"] - 40.0) < 1e-9 and abs(lr["L3"]["gain_c"] - 30.0) < 1e-9)
ok("L5 an acted row with no later rule sale: the rules held, so the gain is 60 - 30 = 30", abs(lr["L4"]["gain_late_c"] - 30.0) < 1e-9)
ok("L6 an unknown chooser value leaves gain_late_c empty (never 0)", lr["L5"]["gain_late_c"] is None and lr["L5"]["late_c"] is not None)
ok("L7 no new field is a dollar field", not any(w_ in c for c in ("late_c", "gain_late_c") for w_ in ("usd", "dollar", "amount", "profit", "stake")))


def late_case(fn_name, old, new, tk, want_bad):
    """Runs the L1-style / L3-style fixture with one mutated function; True when the mutant is caught (the answer is no longer the right one)."""
    real_fn = getattr(E, fn_name)
    setattr(E, fn_name, mutate(fn_name, old, new))
    try:
        E.store_x("delete from chooser_shadow"); E.CH_BUF["ddl"] = None
        E.store_x(INSG, (T0, "L1", "combo", "yes", "nfl", "SELL", "HOLD", 40.0, 10.0, 30.0, None, None))
        E.store_x(INSG, (T0, "L3", "combo", "yes", "nfl", "SELL", "HOLD", 40.0, 10.0, 30.0, 60.0, 1))
        E.store_x(INSG, (T0 + 600, "L3", "combo", "yes", "nfl", "HOLD", "SELL", 40.0, 10.0, None, 20.0, None))
        E._market_results = lambda tks, failed=None: {"L1": "no", "L3": "no"}
        E._lcs_held_late_combo = lambda r, out, disc=None: 0.30
        with contextlib.redirect_stdout(io.StringIO()):
            E.chooser_resolve(NOW)
        v = E.store_rows("select gain_late_c from chooser_shadow where ticker=? order by ts limit 1", (tk,))[0]["gain_late_c"]
        return v is None or abs(v - want_bad) > 1e-9
    finally:
        E._lcs_held_late_combo = real_late
        setattr(E, fn_name, real_fn)


ok("L8 mutant: the late value left out (holding valued at the 0/1 result) is caught", late_case("chooser_gain_late", "hold = _chn(late_c)", "hold = 100.0 * o", "L1", 40.0))
ok("L9 mutant: the acted row's later rule sale ignored (rules assumed to hold) is caught",
   late_case("chooser_gain_late", "        if nxt:\n            rules_c = nxt[0][\"rules_val_c\"]\n", "        if False:\n            rules_c = None\n", "L3", 40.0))
real_res = E.chooser_resolve
E.chooser_resolve = mutate("chooser_resolve", '(o, held, rules_c, chooser_c, gain, late_c, gain_late, r["id"])', '(o, held, rules_c, chooser_c, gain_late, late_c, gain_late, r["id"])')
try:
    E.store_x("delete from chooser_shadow"); E.CH_BUF["ddl"] = None
    E.store_x(INSG, (T0, "L3", "combo", "yes", "nfl", "SELL", "HOLD", 40.0, 10.0, 30.0, 60.0, 1))
    E.store_x(INSG, (T0 + 600, "L3", "combo", "yes", "nfl", "HOLD", "SELL", 40.0, 10.0, None, 20.0, None))
    E._market_results = lambda tks, failed=None: {"L3": "no"}
    E._lcs_held_late_combo = lambda r, out, disc=None: 0.30
    with contextlib.redirect_stdout(io.StringIO()):
        E.chooser_resolve(NOW)
    mut_gain = E.store_rows("select gain_c from chooser_shadow where ticker='L3' order by ts limit 1")[0]["gain_c"]
finally:
    E._lcs_held_late_combo = real_late
    E.chooser_resolve = real_res
ok("L10 mutant: the late gain written over the old gain_c changes it (30 becomes 40), so the real run's 30 above is the check", abs(mut_gain - 40.0) < 1e-9)
# the migration is idempotent and keeps the rows
E.store_x("drop table chooser_shadow")
E.store_x("create table chooser_shadow(id integer primary key autoincrement, ts real, ticker text, kind text, side text, league text, would_do text, rules_did text, "
          "reason text, q real, lam real, cost_c real, bid_c real, slip real, hedge_c real, legs_left integer, live integer, ev_hold real, ev_sell real, "
          "ev_hedge real, ev_cut real, rules_val_c real, out integer, held_c real, rules_c real, chooser_c real, gain_c real, scored integer)")
E.store_x("insert into chooser_shadow(ts,ticker) values(1,'OLDROW')")
E.CH_BUF["ddl"] = None
t1 = E._chooser_table(); E.CH_BUF["ddl"] = None; t2 = E._chooser_table()
names = [r_["name"] for r_ in E.store_rows("pragma table_info(chooser_shadow)")]
ok("L11 an older table gets both columns once, twice over is harmless, and the old row stays", t1 and t2 and names.count("late_c") == 1 and names.count("gain_late_c") == 1
   and E.store_rows("select ticker from chooser_shadow")[0]["ticker"] == "OLDROW")
E.store_x("delete from chooser_shadow"); reset()

# ---- the gate (pure)
G = E.chooser_gate_rows


def grow(i, gain, did="HOLD", wd="SELL", lg="nba", tk=None):
    return {"ts": 1000.0 + i * 40000.0, "ticker": tk or "T%d" % i, "league": lg, "would_do": wd, "rules_did": did, "gain_c": gain}


good = [grow(i, 10.0 + (1.0 if i % 2 else -1.0)) for i in range(30)]
g = G(good)
ok("a clear, steady gain qualifies", g["verdict"] == "QUALIFIES" and g["n"] == 30 and g["boot_low"] > 0)
ok("thin data is collecting", G(good[:8])["verdict"] == "COLLECTING" and G([])["verdict"] == "COLLECTING")
ok("a newest 30% that loses does not qualify", G([grow(i, 10.0 + (1.0 if i % 2 else -1.0)) for i in range(21)] + [grow(100 + i, -5.0) for i in range(9)])["verdict"] == "FAILS")
ok("noise with a bootstrap low end under 0 does not qualify", G([grow(i, 6.0 if i % 2 else -5.0) for i in range(30)])["verdict"] == "FAILS")
ok("rows where the chooser and the rules agree are left out of the gate", G(good + [grow(200 + i, 99.0, did="SELL", wd="SELL") for i in range(40)])["n"] == 30
   and G(good + [grow(200 + i, 99.0, did="SELL", wd="SELL") for i in range(40)])["agree"] == 40)
ok("an unscored row (None) is dropped, never counted as zero", G(good + [grow(300 + i, None) for i in range(20)])["n"] == 30)
ok("NaN and text gains are dropped too", G(good + [grow(400, float("nan")), grow(401, "x"), grow(402, True)])["n"] == 30)
dup = [grow(i, 10.0 + (1.0 if i % 2 else -1.0), tk="T%d" % (i // 3)) for i in range(60)]
ok("one bet is one episode: its ten-minute copies count once", G(dup)["n"] == 20)
ok("bad rows (not dicts, no action) never raise and never count", G(good + ["x", None, {"gain_c": 5.0}, grow(500, 5.0, wd="DOUBLE")])["n"] == 30)
ok("a league filter limits the gate", G(good + [grow(600 + i, -9.0, lg="nfl") for i in range(30)], group="nba")["n"] == 30)
ok("the since filter limits the gate", G(good, since=1000.0 + 20 * 40000.0)["n"] == 10)
real_cut = E.CHOOSER["min_n"]
ok("garbage rows fail closed to collecting", G(None)["verdict"] == "COLLECTING" and G([1, 2, 3])["verdict"] == "COLLECTING")
m = mutate("chooser_gate_rows", "first.setdefault(r.get(\"ticker\"), (ts, g))", "first[(r.get(\"ticker\"), ts)] = (ts, g)")
ok("mutant: the episode dedupe removed is caught", m(dup)["n"] == 60 and G(dup)["n"] == 20)
m = mutate("chooser_gate_rows", "g, ts = _chn(r.get(\"gain_c\")), _chn(r.get(\"ts\"))", "g, ts = (_chn(r.get(\"gain_c\")) or 0.0), _chn(r.get(\"ts\"))")
ok("mutant: an unscored row counted as zero is caught", m([grow(i, None) for i in range(5)])["n"] == 5 and G([grow(i, None) for i in range(5)])["n"] == 0)

# ---- the report tool: same gate, read only, no dollars
spec = importlib.util.spec_from_file_location("R", os.path.join(os.environ["REPO"], "tools", "chooser_report.py"))
R = importlib.util.module_from_spec(spec); spec.loader.exec_module(R)
for name, rows_ in (("good", good), ("noise", [grow(i, 6.0 if i % 2 else -5.0) for i in range(30)]), ("thin", good[:8]), ("dup", dup),
                    ("mixed", good + [grow(200 + i, 99.0, did="SELL", wd="SELL") for i in range(5)] + [grow(300, None)])):
    a, b = G(rows_), R.gate(rows_)
    ok("report gate matches the engine's: " + name, a["verdict"] == b["verdict"] and a["n"] == b["n"] and a["agree"] == b["agree"]
       and (a["mean"] is None) == (b["mean"] is None) and (a["mean"] is None or abs(a["mean"] - b["mean"]) < 1e-9)
       and (a["boot_low"] == b["boot_low"] or abs(a["boot_low"] - b["boot_low"]) < 1e-9))

# ---- singles: win picks only, from the in-memory book copy
E.chooser_on = real_on; E.CFG["chooser_shadow"] = True; reset()
xs = {"t": T, "ticker": T, "kind": "win", "sport": "nba", "side": "yes", "label": "Lakers", "n": 10.0, "cost": 4.0, "chance": 0.30, "state": "live", "res": None}
E.SINGLES.update({"at": NOW, "items": [xs], "mk": {T: {"yes_bid_dollars": "0.45", "yes_ask_dollars": "0.47"}}})
SC["sc"] = live; E.SCORES_BY["nba"]["at"] = NOW
E.hands_off = lambda t: False
si = E._chooser_inputs_single(xs, NOW)
ok("single inputs: cost and bid per contract in cents, bid net of the selling fee", abs(si["cost_c"] - 40.0) < 1e-9 and 0 < si["bid_c"] < 45.0 and si["slip"] == 1.0 and si["kind"] == "single")
ok("single inputs: a risk scale and a fresh score", si["lam"] is not None and si["score"] == "fresh" and si["league"] == "nba")
ok("single cycle: one row, one edge note against the ask", E.chooser_cycle_singles(NOW) == 1 and len(E.CH_BUF["rows"]) == 1
   and abs(E.CH_BUF["edge"][0]["ask_c"] - 47.0) < 1e-9 and E.CH_BUF["edge"][0]["kind"] == "single")
ok("single cycle: not again inside ten minutes", E.chooser_cycle_singles(NOW + 100) == 0)
E.SINGLES["mk"] = {T: {}}
reset()
ok("single with no book: a row, no bid (unknown, not zero), no edge note", E.chooser_cycle_singles(NOW) == 1 and E.CH_BUF["rows"][0]["bid_c"] is None and not E.CH_BUF["edge"])
reset()
E.SINGLES["at"] = NOW - 10000
ok("old Live data: singles are not recorded", E.chooser_cycle_singles(NOW) == 0)
E.SINGLES.update({"at": NOW, "items": [dict(xs, t="KXNBASPREAD-26NOV19LALBOS-LAL5", kind="spread")]})
reset()
E.chooser_cycle_singles(NOW)
ok("a spread single holds", all(r["would_do"] == "HOLD" for r in E.CH_BUF["rows"]))
E.SINGLES.update({"items": []}); reset()

# ---- the live path is byte-identical: auto_sell_now with the chooser on, off and raising (every trading call faked)
E.save_json(E.SMART_FILE, {"nba": {"floor": 1.5, "lam": 1.0, "loss": 0.2, "n": 40}}); E.SMART_CACHE["at"] = 0
calls, logs = [], []
real_time_time = time.time
E.can_trade = lambda: True
E.get_cash_offer = lambda t, f=1.0: (calls.append(("offer", t, f)), {"offer": 2.5, "frac": 1.0, "rfq": "x", "contracts": 20, "at": E.time.time()})[1]
FRESH = {"o": None}
E.fresh_offer = lambda t: FRESH["o"]         # (#173) None by default; the "fresh" and "hedge" variants below give it a real offer
E.fetch_account = lambda **k: ([{"ticker": "C1", "status": "pending", "pays": 20}], None)
E.sold_today = lambda: 0
E.smart_sell_singles = lambda: []
E.accept_cash = lambda t, floor=None: (calls.append(("accept", t, floor)), "✅ sold")[1]
E.place_hedge = lambda *a, **k: (calls.append(("hedge",) + a), (False, "faked"))[1]
E.kalshi_send = lambda *a, **k: (calls.append(("send",) + tuple(str(x) for x in a)), {})[1]
E.MINE["busy"] = False; E.MINE.setdefault("selling", set())
E.CFG["auto_sell"] = True
E.save_json(E.LCS_FILE, {"v": {}})
RUN = {"n": 0}
plan = {"acts": {}}


def rel(v, t0):
    """The same run at a different clock: every clock-sized number is shown as seconds from the run's start."""
    if isinstance(v, dict):
        return {k: rel(x, t0) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [rel(x, t0) for x in v]
    if isinstance(v, float) and v > 1e9:
        return round(v - t0, 6)
    if isinstance(v, int) and not isinstance(v, bool) and v > 1e9:
        return v - int(t0)
    return v


def scenario(chooser_mode):
    """Five passes over one losing combo; returns everything the live side did, as text."""
    calls.clear(); E.COMBO_WAIT.clear()
    RUN["n"] += 1
    t0 = NOW + 20000 * RUN["n"]
    for k_ in ("peak", "tp_asked", "sl_streak", "cut_told", "sl_ready", "combo_fail_told"):
        E.MINE[k_] = {}
    if os.path.exists(E.SELL_LOG):
        os.remove(E.SELL_LOG)
    E.MINE["cash"] = {"C1": {"offer": 2.5, "frac": 1.0, "rfq": "x", "contracts": 20, "at": t0}}
    reset()
    E.CFG["chooser_shadow"] = chooser_mode != "off"
    real_cc, real_cs, real_dn = E.chooser_cycle, E.chooser_cycle_singles, E.chooser_did_note
    if chooser_mode == "raising":
        boom = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("boom"))
        E.chooser_cycle, E.chooser_cycle_singles, E.chooser_did_note = boom, boom, boom
    if chooser_mode == "leaky":      # a recorder that touched live state: the comparison must notice
        E.chooser_cycle = lambda *a, **k: E.MINE.setdefault("peak", {}).__setitem__("leak", 1)
    outs = []
    try:
        for k in range(5):
            SC["sc"] = live
            E.time.time = lambda k=k: t0 + k * 100
            E.SCORES_BY["nba"]["at"] = t0 + k * 100
            E.MINE["hold"] = {"C1": dict(h)}
            with contextlib.redirect_stdout(io.StringIO()):
                outs.append(E.auto_sell_now(plan))
    finally:
        E.time.time = real_time_time
        E.chooser_cycle, E.chooser_cycle_singles, E.chooser_did_note = real_cc, real_cs, real_dn
    logtxt = ""
    if os.path.exists(E.SELL_LOG):
        recs = [json.loads(x) for x in open(E.SELL_LOG, encoding="utf-8")]
        for rc in recs:
            rc.pop("when", None)
        logtxt = json.dumps(rel(recs, t0), sort_keys=True)
    gl = {n_: rel(json.loads(json.dumps(getattr(E, n_), sort_keys=True, default=str)), t0)    # (#173) the other module state the live path could touch
          for n_ in ("COMBO_WAIT", "HEDGE_SEEN", "HEDGE_BOOK", "HEDGE_DDL")}
    gl["SINGLES"] = {k_: E.SINGLES.get(k_) for k_ in ("items", "mk")}   # (its `at` is a clock that differs by run)
    gl["CFG"] = {k_: v_ for k_, v_ in E.CFG.items() if k_ != "chooser_shadow"}   # the switch itself differs by mode
    return json.dumps({"outs": outs, "calls": calls, "log": logtxt, "mine": rel(json.loads(json.dumps(E.MINE, sort_keys=True, default=str)), t0),
                       "globals": gl}, sort_keys=True, default=str)


on_run = scenario("on"); rows_on = len(E.CH_BUF["rows"]); acts_on = [r["rules_did"] for r in E.CH_BUF["rows"]]
off_run = scenario("off"); rows_off = len(E.CH_BUF["rows"])
raise_run = scenario("raising")
leaky_run = scenario("leaky")
ok("mutant: a recorder that changes live state makes the on/off comparison differ", leaky_run != on_run)
ok("the combo was actually sold in the scenario (so the comparison covers a real sale)", any(c[0] == "accept" for c in json.loads(on_run)["calls"]))
ok("live behaviour is byte-identical with the chooser on and off", on_run == off_run)
ok("...and with every chooser call raising", on_run == raise_run)
ok("with it on, rows were recorded (so the on-run really ran the recorder); with it off, none", rows_on >= 1 and rows_off == 0)
# (#173) the same comparison with a REAL fresh offer (the recorder's fresh_offer path) and with a hedge available (its hedge_for path)
FRESH["o"] = {"offer": 2.5, "frac": 1.0, "rfq": "x", "contracts": 20, "at": NOW}
fr_on = scenario("on"); fr_rows = len(E.CH_BUF["rows"]); fr_off = scenario("off"); fr_boom = scenario("raising")
ok("a real fresh offer: byte-identical with the chooser on, off and raising", fr_on == fr_off == fr_boom)
ok("a real fresh offer: the recorder read it (rows recorded)", fr_rows >= 1)
real_hf, real_ah = E.hedge_for, E.CFG.get("auto_hedge")
E.CFG["auto_hedge"] = True
E.hedge_for = lambda t, price=None: {"n": 20, "locked": 14.0, "cost": 6.0, "price": 0.3, "ticker": T, "side": "no", "need": []}
real_ph = E.place_hedge; E.place_hedge = lambda *a, **k: (calls.append(("hedge",) + tuple(str(x) for x in a)), "❌ faked")[1]
real_bd = E.book_depth; E.book_depth = lambda tk, max_age=60: {"bid": 0.29, "ask": 0.3, "spread": 0.01}
hg_on = scenario("on"); hg_rows = list(E.CH_BUF["rows"]); hg_off = scenario("off"); hg_boom = scenario("raising")
E.hedge_for, E.CFG["auto_hedge"], E.book_depth, E.place_hedge = real_hf, real_ah, real_bd, real_ph
FRESH["o"] = None
ok("a hedge available: byte-identical with the chooser on, off and raising", hg_on == hg_off == hg_boom)
ok("a hedge available: the recorder priced the hedge", any(r.get("hedge_c") is not None for r in hg_rows))

ok("the rules' sale shows as what the rules did", "SELL" in acts_on or "CUT" in acts_on)
ok("the recorder made no trading call of its own", all(c[0] in ("offer", "accept") for c in json.loads(on_run)["calls"]))

# the real chooser_flush + the follow-up pass: no network on the sell path
src_cycle = func_src("chooser_cycle") + func_src("chooser_cycle_singles") + func_src("chooser_did_note") + func_src("_chooser_inputs") + func_src("_chooser_inputs_single") + func_src("_chooser_row") + func_src("_chooser_put")
ok("the sell-path recorder has no network, database or sleep call in its source", not any(w_ in src_cycle for w_ in ("requests.", "store_x", "store_rows", "time.sleep", "get_cash_offer", "fetch_account", "stop_loss_check", "hedge_guard", "hedge_fresh", "log_decision(", "fresh_live_score", "real_ask_gate")))
ok("the sale follow-up pass calls the chooser's tick and the watcher copy's flush does too", "chooser_tick(now)" in func_src("sale_outcomes") and "chooser_flush(now)" in func_src("shadow_flush"))
ok("the kill switch is registered in the settings defaults and the shared lists", "chooser_shadow" in E.CFG and "chooser_shadow" in E.SHARED_KEYS)

# (#173) the single-bet cycle reads the "I'll sell it" file once per cycle, not once per single
_reads = []
_real_sss, _real_items, _real_at = E.self_sell_set, E.SINGLES["items"], E.SINGLES["at"]
E.self_sell_set = lambda: (_reads.append(1), {"KXNBAGAME-26NOV19LALBOS-BOS"})[1]
E.SINGLES["items"] = [{"t": "KXNBAGAME-26NOV19LALBOS-%s" % k_, "side": "yes", "state": "pre", "chance": 0.5, "n": 5, "cost": 1.0}
                      for k_ in ("LAL", "BOS", "X1", "X2")]
E.SINGLES["at"] = real_time_time()
E.CFG["chooser_shadow"] = True
E.chooser_cycle_singles()
E.self_sell_set, E.SINGLES["items"], E.SINGLES["at"] = _real_sss, _real_items, _real_at
ok("the single-bet cycle reads the self-sell file once per cycle (not once per single)", len(_reads) == 1)
