# CHECK: group=engine
# The state-aware loss cut (phase 1): a TIGHTEN-ONLY veto beside the learned loss cut. When every existing guard has passed, it
# also asks whether a comeback is still realistic (the live model on margin and time left, ESPN's win chance, the comeback
# table) and, only in a league whose own record has passed the evidence gate, holds the cut instead. It can never cause or speed
# a cut; missing data or an error means no veto; no evidence means no veto; the kill switch stops rows and veto. Shadow rows
# carry no dollars. No real orders: every trading call is faked here.
import os, time, tempfile, importlib.util
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
spec = importlib.util.spec_from_file_location("E", "wahome/engine.py"); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
E.store_open(os.path.join(tempfile.mkdtemp(), "h.db")); E.HERE = tempfile.mkdtemp()
E.SMART_FILE = os.path.join(E.HERE, "smart.json"); E.SMART_CACHE["at"] = 0
E.SELL_LOG = os.path.join(E.HERE, "sells.jsonl"); E.PREGAME = os.path.join(E.HERE, "pregame.json")
E.LCS_FILE = os.path.join(E.HERE, "combo_losscut_state.json")
ok = lambda n, c: print(("PASS " if c else "FAIL ") + n)
_real_time = time.time
now = time.time()
T = "KXNBAGAME-26NOV19LALBOS-LAL"
E.CFG.update(smart_sell=True, ride=2, take_profit=0, lock_trail=False, stop_loss=False, auto_hedge=False, auto_cap=5,
             loss_cut_default=False)
E.CFG.pop("loss_cut_state", None)

# ---- the pure decision
J = E.lcs_judge
ok("model well above Kalshi: would veto", J([{"q": 0.15, "model": 0.30, "cb": None}])[0] is True)
ok("...and says the model's chance", J([{"q": 0.15, "model": 0.30, "cb": None}])[1] == 30)
ok("model only a little above Kalshi: no veto", J([{"q": 0.15, "model": 0.20, "cb": None}])[0] is False)
ok("model BELOW Kalshi: no veto", J([{"q": 0.15, "model": 0.05, "cb": None}])[0] is False)
ok("a high comeback rate alone is enough", J([{"q": 0.15, "model": 0.16, "cb": 0.6}]) == (True, 60))
ok("a low comeback rate is not", J([{"q": 0.15, "model": 0.16, "cb": 0.3}])[0] is False)
ok("no model data: no veto (even with a high rate)", J([{"q": 0.15, "model": None, "cb": 0.9}])[0] is False)
ok("every trouble leg must be realistic", J([{"q": 0.15, "model": 0.30, "cb": None}, {"q": 0.2, "model": 0.21, "cb": None}])[0] is False)
ok("no trouble leg: no veto", J([]) == (False, None))

# ---- a faked game: down 5 with 40% left, the pick was 60% before the game
SC = {"sc": None}
E.leg_score = lambda l: SC["sc"]
E.SCORES_BY["nba"] = {"at": now, "by": {}}
E.leg_start = lambda l, s: E.dt.datetime.fromtimestamp(now - 3600, E.dt.timezone.utc)
live = {"state": "in", "frac": 0.4, "detail": "Q3 7:12", "brk": False, "me": 95, "opp": 100, "wp": 0.35}
blowout = dict(live, me=70, opp=110, wp=0.02, frac=0.1, detail="Q4 2:00")
h = {"label": "Combo 1", "need": [(("yes", T), "Lakers")], "pre_of": {T: 0.6}, "ch_of": {T: 0.15},
     "legs_left": [(0.15, True, 0)], "cost": 10, "p": 0.15, "pays": 20, "won_some": False, "left": 1}
need = [("yes", T)]
SC["sc"] = live
legs, why = E.lcs_collect(need, h["pre_of"], h["ch_of"], now)
ok("collect: the trouble leg's model chance is above Kalshi's 15%", legs and legs[0]["model"] > 0.23 and legs[0]["margin"] == -5)
SC["sc"] = blowout
legs, why = E.lcs_collect(need, h["pre_of"], h["ch_of"], now)
ok("collect: a blowout's model chance is tiny (no veto)", legs and E.lcs_judge(legs)[0] is False)
SC["sc"] = live
ok("collect: no score at all fails open", (SC.__setitem__("sc", None), E.lcs_collect(need, h["pre_of"], h["ch_of"], now)[0])[1] is None)
SC["sc"] = live
E.SCORES_BY["nba"]["at"] = now - 1000
ok("collect: a stale score fails open", E.lcs_collect(need, h["pre_of"], h["ch_of"], now)[0] is None)
E.SCORES_BY["nba"]["at"] = now
ok("collect: no pregame chance fails open", E.lcs_collect(need, {}, h["ch_of"], now)[0] is None)
SPREAD = "KXNBASPREAD-26NOV19LALBOS-LAL5"
ok("collect: a spread leg has no model: fails open", E.lcs_collect([("yes", SPREAD)], {SPREAD: 0.5}, {SPREAD: 0.15}, now)[0] is None)
# a "no" leg: leg_score and the pregame chance are both from the pick's own side, so a hopeless "no" is not vetoed
legsn, _ = E.lcs_collect([("no", T)], {T: 0.4}, {T: 0.15}, now)
ok("a 'no' leg is judged from the pick's own side (same frame as its chance)", legsn and abs(legsn[0]["model"] - E.lcs_collect(need, {T: 0.4}, {T: 0.15}, now)[0][0]["model"]) < 1e-9)

# ---- the gate: nothing acts without evidence; then only the league that earned it
ok("no state file: the veto does not act", E.lcs_acts("nba") is False)
E.save_json(E.LCS_FILE, {"v": {"nba": 1}})
ok("evidence passed for nba: acts in nba", E.lcs_acts("nba") is True)
ok("...but not in another league", E.lcs_acts("nfl") is False and E.lcs_acts("mix") is False)
E.save_json(E.LCS_FILE, {"v": {"nba": 1}, "frozen": {"nba": True}})
ok("frozen league: does not act", E.lcs_acts("nba") is False)
E.save_json(E.LCS_FILE, {"v": {"nba": 1}, "cautious": True})
ok("a cautious full-auto brake: does not act", E.lcs_acts("nba") is False)
open(E.LCS_FILE, "w").write("[1,2")
ok("a damaged state file: does not act", E.lcs_acts("nba") is False)
E.save_json(E.LCS_FILE, {"v": {"nba": 1}})
E.CFG["loss_cut_state"] = False
ok("kill switch off: does not act", E.lcs_acts("nba") is False)
E.CFG["loss_cut_state"] = True

# ---- the review: guards passed + model says comeback + gate on = block; every other combination = no block
def rev(guard_ok=True, hh=None, sc=live, kind="combo"):
    SC["sc"] = sc
    hh = hh or h
    return E.lcs_review("C1", "Combo 1", [(s_, tk) for (s_, tk), _ in hh["need"]], hh["pre_of"], hh["ch_of"], hh["p"], guard_ok,
                        "" if guard_ok else "too early in the game")
E.save_json(E.LCS_FILE, {"v": {"nba": 1}})
blk, say = rev()
ok("gate on, guards passed, model says comeback: blocks, with the plain-English line", blk is True and say.startswith("Loss cut held back: model still gives ") and say.endswith("% comeback") and "Combo" not in say)
ok("the guards did NOT pass: the veto never creates a cut (no block)", rev(guard_ok=False)[0] is False)
ok("a blowout: no block (the cut goes ahead)", rev(sc=blowout)[0] is False)
E.save_json(E.LCS_FILE, {"v": {}})
ok("no evidence: logs would-veto only, never blocks", rev()[0] is False)
E.save_json(E.LCS_FILE, {"v": {"nfl": 1}})
ok("evidence for another league only: no block", rev()[0] is False)
E.save_json(E.LCS_FILE, {"v": {"nba": 1}})
E.CFG["loss_cut_state"] = False
ok("kill switch off: no block", rev()[0] is False)
E.CFG["loss_cut_state"] = True

# ---- fails open on any exception: the sell path is never touched
real_collect = E.lcs_collect
E.lcs_collect = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("boom"))
ok("an exception inside the review: no block, no crash", rev() == (False, ""))
E.lcs_collect = real_collect
real_acts = E.lcs_acts
E.lcs_acts = lambda lg: (_ for _ in ()).throw(ValueError("boom"))
ok("an exception in the gate reader: no block, no crash", rev() == (False, ""))
E.lcs_acts = real_acts
E.ROLE_BACKUP = True
ok("the Pi (backup role) never blocks", E.lcs_acts("nba") is False)
E.ROLE_BACKUP = False

# ---- end to end, the real auto_sell_now: the learned cut, with and without the veto
E.save_json(E.SMART_FILE, {"nba": {"floor": 1.5, "lam": 1.0, "loss": 0.2, "n": 40}}); E.SMART_CACHE["at"] = 0
sold, logs = [], []
E.can_trade = lambda: True
E.get_cash_offer = lambda t, f=1.0: {"offer": 2.5, "frac": 1.0, "rfq": "x", "contracts": 20, "at": E.time.time()}
E.fresh_offer = lambda t: None
E.fetch_account = lambda **k: ([{"ticker": "C1", "status": "pending", "pays": 20}], None)
E.sold_today = lambda: 0
real_sss = E.smart_sell_singles
E.smart_sell_singles = lambda: []
E.accept_cash = lambda t, floor=None: (sold.append(t), "✅ sold")[1]
real_log = E.log_decision
E.log_decision = lambda rec: (logs.append(rec), real_log(rec))
E.MINE["busy"] = False; E.MINE.setdefault("selling", set()); E.MINE["cash"] = {}
E.CFG["auto_sell"] = True
plan = {"acts": {}}


def tick(dt_, sc, base):
    SC["sc"] = sc
    E.time.time = lambda: base + dt_
    E.SCORES_BY["nba"]["at"] = base + dt_
    E.MINE["hold"] = {"C1": dict(h)}
    return E.auto_sell_now(plan)


def run(base, sc):
    E.MINE["sl_streak"] = {}; E.MINE["cut_told"] = {}; sold.clear(); logs.clear(); E.COMBO_WAIT.clear()
    for k in range(5):
        tick(k * 100, sc, base)
    return sorted(set(sold))


E.save_json(E.LCS_FILE, {"v": {}})
E.LCS_BUF["rows"].clear(); E.LCS_BUF["seen"].clear()
ok("no evidence yet: the cut sells exactly as today", run(now, live) == ["C1"])
E.lcs_flush(now + 1000)
rows = E.store_rows("select * from loss_cut_state")
fired = [r for r in rows if r["guard"] == "ok"]
ok("a shadow row was written for the cut that fired, once (not once per tick)", len(fired) == 1 and fired[0]["would_veto"] == 1 and fired[0]["acted"] == 0)
ok("...with the league, the model and Kalshi chances, the margin and time left", fired[0]["league"] == "nba" and abs(fired[0]["kq"] - 0.15) < 1e-9
   and fired[0]["mq"] > 0.23 and fired[0]["margin"] == -5 and fired[0]["frac"] == 0.4 and fired[0]["period"] == 3 and fired[0]["wp"] == 0.35)
held = [r for r in rows if r["guard"] != "ok"]
ok("guard-held candidates are recorded too (early in the game, before the cut)", len(held) >= 1 and all(r["would_veto"] in (0, 1) and r["acted"] == 0 for r in held))
cols = {r[1] for r in E.STORE["db"].execute("pragma table_info(loss_cut_state)").fetchall()}
ok("no dollar field in the shadow table", not any(w in c for c in cols for w in ("offer", "cost", "pays", "dollar", "usd", "amount", "est", "bar", "net", "profit")))

E.save_json(E.LCS_FILE, {"v": {"nba": 1}})
got = run(now + 20000, live)
ok("evidence passed for nba: the same cut is HELD (nothing sold)", got == [])
vl = [r for r in logs if r.get("guard") == E.LCS_GUARD]
ok("...the line is logged once, in plain English, with no combo number of its own", len(vl) == 1 and vl[0]["note"].startswith("Loss cut held back: model still gives ")
   and "Combo" not in vl[0]["note"])
got = run(now + 40000, blowout)
ok("evidence on, but a blowout: the cut still goes ahead (the veto only holds a realistic comeback)", got == ["C1"])
E.CFG["loss_cut_state"] = False
E.lcs_flush(now + 50000)
n0 = E.store_rows("select count(*) n from loss_cut_state")[0]["n"]
got = run(now + 60000, live)
E.lcs_flush(now + 90000)
ok("kill switch off: the cut sells as today and no new rows", got == ["C1"] and E.store_rows("select count(*) n from loss_cut_state")[0]["n"] == n0)
E.CFG["loss_cut_state"] = True
_rv = E.lcs_review
def _boom(*a, **k):
    raise RuntimeError("boom")
E.lcs_review = _boom
got = run(now + 70000, live)
ok("lcs_review blowing up inside the sell loop: the cut still sells and nothing crashes", got == ["C1"])
E.lcs_review = _rv
E.note_cut_held_real = E.note_cut_held
E.lcs_review = lambda *a, **k: (True, "x")
_nch = E.note_cut_held
def _nch_boom(*a, **k):
    if k.get("note"):
        raise RuntimeError("boom")
    return _nch(*a, **k)
E.note_cut_held = _nch_boom
got = run(now + 80000, live)
ok("a failure while recording the hold never crashes the sell pass", isinstance(got, list))
E.note_cut_held = _nch
E.lcs_review = _rv

# ---- the veto only ever blocks: with the guards held it cannot make one sell
E.save_json(E.LCS_FILE, {"v": {"nba": 1}})
ok("guards held (early in the game) with the veto on: still nothing sells", run(now + 80000, dict(live, frac=0.75, detail="Q2 12:00")) == [])

# ---- a single (kind="single") goes through the same review
S1 = "KXNBAGAME-26NOV19NYKMIA-NYK"
sb = E.lcs_review(S1, "Knicks to win", [("yes", S1)], {S1: 0.6}, {S1: 0.12}, 0.12, True, "", kind="single", side="yes")
SC["sc"] = live
sb = E.lcs_review(S1, "Knicks to win", [("yes", S1)], {S1: 0.6}, {S1: 0.12}, 0.12, True, "", kind="single", side="yes")
ok("a single: reviewed, blocked when the gate is on", sb[0] is True)
E.save_json(E.LCS_FILE, {"v": {}})
ok("a single: no evidence, no block", E.lcs_review(S1, "Knicks to win", [("yes", S1)], {S1: 0.6}, {S1: 0.12}, 0.12, True, "", kind="single", side="yes")[0] is False)

# ---- the results come back, and the gate steps on only with evidence
E.lcs_flush(now + 100000)
db = E.STORE["db"]
n_old = len(E.store_rows("select id from loss_cut_state"))
res_map = {"C1": "yes", T: "yes"}
E._market_results = lambda tks, failed=None: {t: res_map[t] for t in tks if t in res_map}
E.lcs_resolve(now + 200000)
ok("outcomes are filled from the market results, never dollars", E.store_rows("select count(*) n from loss_cut_state where out=1")[0]["n"] >= 1)
# build evidence: 30 games where holding won 80% against a 15% chance
E.store_x("delete from loss_cut_state")
for i in range(30):
    E.store_x("insert into loss_cut_state(ts, ticker, kind, side, league, game, guard, p, would_veto, acted, out) values(?,?,?,?,?,?,?,?,?,?,?)",
              (now - 86400 * 30 + i * 3600, "X%d" % i, "combo", "yes", "nba", "G%d" % i, "ok", 0.15, 1, 0, 1 if i % 5 else 0))
E.save_json(E.LCS_FILE, {"v": {}})
E.STORE["db"] = E.STORE["db"]
lines = E.lcs_tick(now)
ok("strong evidence (holding won far more than the chance said): the league's veto steps on", E.lcs_acts("nba") is True and lines)
E.save_json(E.LCS_FILE, {"v": {}, "next": 0})
E.store_x("update loss_cut_state set out=0")
E.lcs_tick(now)
ok("holding lost every time: no step", E.lcs_acts("nba") is False)
E.store_x("update loss_cut_state set out=1 where id % 5 != 0")
E.save_json(E.LCS_FILE, {"v": {}, "next": 0})
E.store_x("delete from loss_cut_state where id > 10")
E.lcs_tick(now)
ok("too few games: no step", E.lcs_acts("nba") is False)

# ---- a put-back: once on, cuts it held that then lost-less (held lost money) turn it off again
E.store_x("delete from loss_cut_state")
for i in range(5):
    E.store_x("insert into loss_cut_state(ts, ticker, kind, side, league, game, guard, p, would_veto, acted, out) values(?,?,?,?,?,?,?,?,?,?,?)",
              (now - 3600 * (10 - i), "Y%d" % i, "combo", "yes", "nba", "H%d" % i, "ok", 0.3, 1, 1, 0))
E.save_json(E.LCS_FILE, {"v": {"nba": 1}, "step_at": {"nba": now - 86400 * 2}, "next": 0})
E.lcs_tick(now)
ok("holding the cuts did worse than selling: the league's veto is put back OFF", E.lcs_acts("nba") is False)
E.save_json(E.LCS_FILE, {"v": {"nba": 1}, "step_at": {"nba": now - 86400 * 2}, "next": 0, "cautious": False})
ok("undo puts it off and holds it for two weeks", E.lcs_undo("nba", now) == 0 and E.lcs_acts("nba") is False and E._lcs_state()["holds"]["nba"] > now + 13 * 86400)
E.lcs_freeze("nba", True)
ok("freeze is recorded", E._lcs_state()["frozen"]["nba"] is True)
E.lcs_freeze("nba", False)

# ---- singles end to end (the real smart_sell_singles)
S1 = "KXNBAGAME-26NOV19NYKMIA-NYK"
E.smart_sell_singles = real_sss
ssold = []
E.sell_single_now = lambda t, side, n, price: (ssold.append(t), (n, None))[1]
E.resting_single_sells = lambda: set()
x = {"t": S1, "kind": "win", "sport": "nba", "side": "yes", "n": 10, "cost": 5.0, "chance": 0.12, "state": "live", "label": "Knicks to win"}
E.MINE["pre_single"] = {S1: 0.6}
E.SINGLES.update(items=[x], mk={S1: {"yes_bid_dollars": "0.11", "yes_ask_dollars": "0.13"}})


def singles(base, sc):
    ssold.clear(); E.MINE["sl_streak"] = {}; E.MINE["cut_told"] = {}
    SC["sc"] = sc
    outs = []
    for k in range(4):
        E.time.time = lambda k=k: base + k * 100
        E.SINGLES["at"] = base + k * 100; E.SCORES_BY["nba"]["at"] = base + k * 100
        outs += E.smart_sell_singles()
    E.time.time = _real_time
    return sorted(set(ssold))


E.save_json(E.SMART_FILE, {"nba": {"floor": 1.5, "lam": 1.0, "loss": 0.2, "n": 40}}); E.SMART_CACHE["at"] = 0
E.save_json(E.LCS_FILE, {"v": {}})
ok("single, no evidence: the learned cut sells as today", singles(now + 300000, live) == [S1])
E.save_json(E.LCS_FILE, {"v": {"nba": 1}})
ok("single, evidence passed for the league: a realistic comeback holds the cut", singles(now + 320000, live) == [])
ok("single, evidence passed: a blowout is still cut", singles(now + 340000, blowout) == [S1])
E.CFG["loss_cut_state"] = False
ok("single, kill switch off: the cut sells as today", singles(now + 360000, live) == [S1])
E.CFG["loss_cut_state"] = True
