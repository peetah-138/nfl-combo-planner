# CHECK: group=engine
# The state-aware loss cut (phase 1): a TIGHTEN-ONLY veto beside the learned loss cut. When every existing guard has passed, it
# also asks whether a comeback is still realistic (the live model on margin and time left, ESPN's win chance, the comeback
# table) and, only in a league whose own record has passed the evidence gate, holds the cut instead. It can never cause or speed
# a cut; missing data or an error means no veto; no evidence means no veto; the kill switch stops rows and veto. Shadow rows
# carry no dollars. No real orders: every trading call is faked here.
import os, time, tempfile, importlib.util
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
spec = importlib.util.spec_from_file_location("E", "wahome/engine.py"); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
_bd0 = E.book_depth; E.book_depth = lambda tk, max_age=60, _r=_bd0: None if max_age == 0 else _r(tk, max_age)   # (fresh sell) the automatic single sale's fresh book read: unreadable here = the saved price, as before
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
ok("a high comeback rate (with the model at least at Kalshi's) is enough", J([{"q": 0.15, "model": 0.16, "cb": 0.6}])[0] is True)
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
def rev(guard_ok=True, hh=None, sc=live, kind="single"):
    SC["sc"] = sc
    hh = hh or h
    return E.lcs_review("C1" if kind == "combo" else T, "Combo 1", [(s_, tk) for (s_, tk), _ in hh["need"]], hh["pre_of"], hh["ch_of"], hh["p"], guard_ok,
                        "" if guard_ok else "too early in the game", kind=kind)
E.save_json(E.LCS_FILE, {"v": {"nba": 1}})
blk, say = rev()
ok("league on (the single pool only), a COMBO review: never blocks (a combo needs its own pool's evidence, #191)", rev(kind="combo")[0] is False)
ok("league on, a single review: blocks", blk is True)
ok("gate on, guards passed, model says comeback: blocks, with the plain-English line", blk is True and say.startswith("Loss cut held back: model still gives ") and say.endswith("% to win") and "Combo" not in say)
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
E.MINE["cash"] = {"C1": {"offer": 2.5, "frac": 1.0, "rfq": "x", "contracts": 20, "at": now}}
ok("no evidence yet: the cut sells exactly as today", run(now, live) == ["C1"])
E.lcs_flush(now + 1000)
rows = E.store_rows("select * from loss_cut_state")
fired = [r for r in rows if r["guard"] == "ok"]
ok("a shadow row was written for the cut that fired, once (not once per tick)", len(fired) == 1 and fired[0]["would_veto"] == 1 and fired[0]["acted"] == 0)
ok("...with what cutting would have paid per contract, from the combo's offer already in hand (a fraction, not dollars)", fired[0]["cutval"] is not None and abs(fired[0]["cutval"] - 0.125) < 1e-9)
ok("...with the league, the model and Kalshi chances, the margin and time left", fired[0]["league"] == "nba" and abs(fired[0]["kq"] - 0.15) < 1e-9
   and fired[0]["mq"] > 0.23 and fired[0]["margin"] == -5 and fired[0]["frac"] == 0.4 and fired[0]["period"] == 3 and fired[0]["wp"] == 0.35)
held = [r for r in rows if r["guard"] != "ok"]
ok("guard-held candidates are recorded too (early in the game, before the cut)", len(held) >= 1 and all(r["would_veto"] in (0, 1) and r["acted"] == 0 for r in held))
cols = {r[1] for r in E.STORE["db"].execute("pragma table_info(loss_cut_state)").fetchall()}
ok("no dollar field in the shadow table", not any(w in c for c in cols for w in ("offer", "cost", "pays", "dollar", "usd", "amount", "est", "bar", "net", "profit")))

E.save_json(E.LCS_FILE, {"v": {"nba": 1}})
got = run(now + 20000, live)
ok("evidence passed for nba singles: a COMBO's cut still goes ahead (the combo pool has earned nothing, #191)", got == ["C1"])
ok("...and no 'held back' line is logged for it", not [r for r in logs if r.get("guard") == E.LCS_GUARD])
# the COMBO pool on (its own evidence, #191): the real auto_sell_now holds a would-veto combo, and only holds
E.save_json(E.LCS_FILE, {"v": {"nba|combo": 1}})
got = run(now + 21000, live)
ok("combo pool on: a would-veto combo cut mid-game is NOT sold (end to end through auto_sell_now)", got == [])
ok("...and the 'held back' line is logged for it", [r for r in logs if r.get("guard") == E.LCS_GUARD] != [])
late_ = dict(live, frac=0.08, detail="Q4 0:58")
ok("combo pool on: at 90% played or more the veto stands down and the cut IS sold", run(now + 22000, late_) == ["C1"])
ok("combo pool on, guards failing (early in the game): no cut, exactly as with the pool off (the veto creates nothing)",
   run(now + 23000, dict(live, frac=0.75, detail="Q2 12:00")) == [])
E.save_json(E.LCS_FILE, {"v": {"nba|combo": 1}, "cautious": True})
ok("combo pool on + a cautious brake: the cut IS sold", run(now + 24000, live) == ["C1"])
open(E.LCS_FILE, "w").write("[1,2")
ok("combo pool on + an unreadable state file: the cut IS sold", run(now + 25000, live) == ["C1"])
E.save_json(E.LCS_FILE, {"v": {"nba|combo": 1}, "frozen": {E.LCS_ALL: True}})
ok("combo pool on + Freeze: the cut IS sold", run(now + 26000, live) == ["C1"])
E.save_json(E.LCS_FILE, {"v": {"nba|combo": 1}, "frozen": {"nba": True}})
ok("combo pool on + the league frozen: the cut IS sold", run(now + 26500, live) == ["C1"])
E.save_json(E.LCS_FILE, {"v": {"nba|combo": 1}})
E.CFG["loss_cut_state"] = False
ok("combo pool on + the kill switch off: the cut IS sold", run(now + 27000, live) == ["C1"])
E.CFG["loss_cut_state"] = True
E.save_json(E.LCS_FILE, {"v": {"nba": 1}})
ok("only the single pool on: the combo cut IS sold", run(now + 28000, live) == ["C1"])
E.save_json(E.LCS_FILE, {"v": {"nba": 1}})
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
e2e = E._lcs_rows(now + 200000)
ok("end to end: shadow cuts of COMBOS that sold and settled are never counted (no recorded price after the sale to judge the late stretch)", e2e == []
   and E.store_rows("select count(*) n from loss_cut_state where out is not null")[0]["n"] >= 1)
ok("outcomes are filled from the market results, never dollars", E.store_rows("select count(*) n from loss_cut_state where out=1")[0]["n"] >= 1)
# build evidence: 30 games where holding won 80% against a 15% chance
E.store_x("delete from loss_cut_state")
for i in range(30):
    E.store_x("insert into loss_cut_state(ts, ticker, kind, side, league, game, guard, p, would_veto, acted, out, cutval) values(?,?,?,?,?,?,?,?,?,?,?,?)",
              (now - 86400 * 30 + i * 3600, "X%d" % i, "single", "yes", "nba", "G%d" % i, "ok", 0.15, 1, 1, 1 if i % 5 else 0, 0.15))
E.store_x("update loss_cut_state set frac = 0.5 where frac is null")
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
    E.store_x("insert into loss_cut_state(ts, ticker, kind, side, league, game, guard, p, would_veto, acted, out, cutval) values(?,?,?,?,?,?,?,?,?,?,?,?)",
              (now - 3600 * (10 - i), "Y%d" % i, "single", "yes", "nba", "H%d" % i, "ok", 0.3, 1, 1, 0, 0.3))
E.store_x("update loss_cut_state set frac = 0.5 where frac is null")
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


# =====================================================================================================================
# Review round: every rule that decides alone is pinned by its own test (each was shown to fail when the rule is removed).
# =====================================================================================================================
E.smart_sell_singles = real_sss
# -- fix 1: a trouble leg that is not in play means no veto
TA, TB = "KXNBAGAME-26NOV19AAABBB-AAA", "KXNBAGAME-26NOV19CCCDDD-CCC"
_fls = E.fresh_live_score
E.fresh_live_score = lambda tk, side, now_, loose=False: ((live, "") if tk == TB else (None, "game not under way" if tk == TA else "no"))
lg2, why2 = E.lcs_collect([("yes", TA), ("yes", TB)], {TA: 0.6, TB: 0.6}, {TA: 0.02, TB: 0.15}, now)
ok("a trouble leg whose game is not in play (final or not started) + a live realistic leg: no veto (fails open)", lg2 is None)
E.fresh_live_score = lambda tk, side, now_, loose=False: (live, "")
lg2, why2 = E.lcs_collect([("yes", TA), ("yes", TB)], {TA: 0.6, TB: 0.6}, {TA: 0.02, TB: 0.15}, now)
ok("(control) both trouble legs live: judged as usual", lg2 is not None and len(lg2) == 2)
E.fresh_live_score = lambda tk, side, now_, loose=False: (live, "")
lg2, why2 = E.lcs_collect([("yes", TA), ("yes", TB)], {TA: 0.6, TB: 0.6}, {TB: 0.15}, now)
ok("a trouble leg with no current price (dead or finished-lost) + a live realistic leg: no veto", lg2 is None and "no price" in why2)
E.fresh_live_score = _fls
# -- fix 2: the recovery rate never overrides a model below Kalshi; the line is the model's chance
ok("recovery rate high but model below Kalshi: no veto", J([{"q": 0.15, "model": 0.05, "cb": 0.55}])[0] is False)
ok("recovery rate high, model at least Kalshi: veto says the model's chance, not the rate", J([{"q": 0.15, "model": 0.16, "cb": 0.6}]) == (True, 16))
# -- fix 3: the brake is read live, not from the last daily pass
E.save_json(E.LCS_FILE, {"v": {"nba": 1}, "cautious": False})
_abc = E.ap_brake_cautious
ok("(control) calm brake: acts", E.lcs_acts("nba") is True)
E.ap_brake_cautious = lambda *a, **k: True
ok("a brake that turned cautious since the last daily pass stops the veto at once", E.lcs_acts("nba") is False)
E.ap_brake_cautious = _abc
_raf = E._ap_raw_fa
E._ap_raw_fa = lambda *a, **k: (None, "unreadable")
ok("an unreadable brake counts as cautious: no veto", E.lcs_acts("nba") is False)
E._ap_raw_fa = _raf
ok("a damaged file does not sleep in the sell loop", (lambda t0: (open(E.LCS_FILE, "w").write("[1,"), E.lcs_acts("nba"), time.time() - t0)[2] < 0.04)(time.time()))
E.save_json(E.LCS_FILE, {"v": {}})


# -- scoring helpers
def seed(n, prefix, out=1, cut=0.15, guard="ok", lg="nba", t0=None, dup=1, ts_gap=3600, acted=1, kind="single"):
    t0 = t0 if t0 is not None else now - 86400 * 30
    for i in range(n):
        E.store_x("insert into loss_cut_state(ts, ticker, kind, side, league, game, guard, p, would_veto, acted, out, cutval) "
                  "values(?,?,?,?,?,?,?,?,?,?,?,?)",
                  (t0 + i * ts_gap, "%s%d" % (prefix, i), "single" if acted and kind == "single" else "combo", "yes", lg, "%sG%d" % (prefix, i // dup), guard, 0.15, 1, acted,
                   out(i) if callable(out) else out, cut))
    E.store_x("update loss_cut_state set frac = 0.5 where frac is null")
    if not acted and kind == "single":               # a cut that was made is rescored on the single's own later prices: here it is decided (won) mid-game
        E.store_x("update loss_cut_state set kind='single', leg=ticker, leg_side='yes' where leg is null")
        for i in range(n):
            E.store_x("insert into price_path(ts, ticker, bid, ask, mid, depth, score, frac) values(?,?,?,?,?,?,?,?)",
                      (t0 + i * ts_gap + 120, "%s%d" % (prefix, i), 0.98, 0.99, 0.985, 10, "1-0 Q3", 0.5))


def fresh(st=None):
    E.save_json(E.LCS_FILE, st if st is not None else {"v": {}, "next": 0})
    E.store_x("delete from loss_cut_state")
    E.store_x("delete from sell_log")


win80 = lambda i: 1 if i % 5 else 0
fresh(); seed(30, "A", win80)
E.lcs_tick(now)
ok("(control) 30 distinct strong games step the veto on", E.lcs_acts("nba") is True)
# one row per game: the same evidence spread over only 5 games must not count 30 times
fresh(); seed(30, "B", win80, dup=6)
E.lcs_tick(now)
ok("many bets on few games count once per game: 5 games are not enough", E.lcs_acts("nba") is False)
# bootstrap low end above zero
fresh(); seed(30, "C", win80)
_gb = E._guard_bootstrap
E._guard_bootstrap = lambda *a, **k: -0.05
E.lcs_tick(now)
E._guard_bootstrap = _gb
ok("a bootstrap low end at or below zero: no step", E.lcs_acts("nba") is False)
# one step a week
fresh({"v": {}, "next": 0, "step_at": {"nba": now - 86400 * 8}, "last": {}}); seed(30, "D0", win80, t0=now - 86400 * 8 + 600, ts_gap=3600)
E.lcs_tick(now)
ok("(control) stepped 8 days ago, strong evidence since: steps", E.lcs_acts("nba") is True)
fresh({"v": {}, "next": 0, "step_at": {"nba": now - 86400 * 3}, "last": {}}); seed(30, "D", win80, t0=now - 86400 * 3 + 600, ts_gap=3600)
E.lcs_tick(now)
ok("stepped 3 days ago, strong evidence since: no second step this week", E.lcs_acts("nba") is False)
# a cautious brake blocks the ON step
fresh(); seed(30, "E", win80)
E.ap_brake_cautious = lambda *a, **k: True
E.lcs_tick(now)
E.ap_brake_cautious = _abc
ok("the daily tick does not step ON while the brake is cautious", E._lcs_state()["v"].get("nba") != 1)
# guard-held rows never count
fresh(); seed(30, "F", win80, guard="too early in the game")
E.lcs_tick(now)
ok("candidates the old guards held are never scored", E.lcs_acts("nba") is False)
# minimum sample of 20 games
fresh(); seed(15, "G", win80, cut=0.15)
_kn = E.KNOB_EVIDENCE["new"]; E.KNOB_EVIDENCE["new"] = 5      # the shared bar's own count is loosened so only OUR minimum can stop it
E.lcs_tick(now)
E.KNOB_EVIDENCE["new"] = _kn
ok("15 strong games: under the loss-cut minimum sample of 20, no step", E.lcs_acts("nba") is False)
# the Pi never steps
fresh(); seed(30, "H", win80)
E.ROLE_BACKUP = True
E.lcs_tick(now)
E.ROLE_BACKUP = False
ok("the Pi never steps the gate", E._lcs_state()["v"].get("nba") != 1)
# put-back needs KNOB_HOLD_MIN rows since the step
fresh({"v": {"nba": 1}, "step_at": {"nba": now - 86400 * 2}, "next": 0}); seed(E.KNOB_HOLD_MIN - 1, "I", 0, cut=0.3, t0=now - 7200, ts_gap=600)
E.lcs_tick(now)
ok("only %d bad holds since the step: not enough to put it back" % (E.KNOB_HOLD_MIN - 1), E._lcs_state()["v"].get("nba") == 1)
fresh({"v": {"nba": 1}, "step_at": {"nba": now - 86400 * 2}, "next": 0}); seed(E.KNOB_HOLD_MIN, "J", 0, cut=0.3, t0=now - 7200, ts_gap=600)
E.lcs_tick(now)
ok("%d bad holds since the step: put back off" % E.KNOB_HOLD_MIN, E._lcs_state()["v"].get("nba") == 0)

# -- fix 4: scored on what really happened (the real offer after fees), uncounted rows
fresh(); seed(30, "K", 1, cut=0.15); E.store_x("update loss_cut_state set cutval=NULL")
ok("rows with no logged offer are NOT counted", E._lcs_rows(now) == [])
E.lcs_tick(now)
ok("...so they can never turn the veto on", E.lcs_acts("nba") is False)
fresh(); seed(4, "KXNBAGAME-26NOV20DALNYG-L", 1, cut=0.9)
rs = E._lcs_rows(now)
ok("a row is scored as what holding paid minus the real offer after fees (here 1 - 0.9)", len(rs) == 4 and all(abs(r["d"] - 0.1) < 1e-9 for r in rs))
fresh(); seed(4, "M", 0, cut=0.9)
ok("holding that lost is worse than a 0.9 offer (0 - 0.9)", all(abs(r["d"] + 0.9) < 1e-9 for r in E._lcs_rows(now)))
# late-game history: rows recorded in the last 10% of the game (the veto now stands down there) are not scored
E.store_x("update loss_cut_state set frac = 0.5"); ok("scoring: rows with the game mostly left are counted", len(E._lcs_rows(now)) == 4)
E.store_x("update loss_cut_state set frac = 0.10"); ok("scoring: a row at exactly the late cutoff is not counted", E._lcs_rows(now) == [])
E.store_x("update loss_cut_state set frac = 0.03"); ok("scoring: a late-game row is not counted", E._lcs_rows(now) == [])
E.store_x("update loss_cut_state set frac = 0.11"); ok("scoring: a row just before the cutoff is counted", len(E._lcs_rows(now)) == 4)
E.store_x("update loss_cut_state set frac = NULL"); ok("scoring: a row with no clock recorded (unknown clock = late) is not counted", E._lcs_rows(now) == [])
def sale(tk, ts, offer, pays=10):
    E.store_x("insert into sell_log(ts, ticker, result, why, kind, offer, cost, pays, frac, chance) values(?,?,?,?,?,?,?,?,?,?)",
              (ts, tk, "sold", "cut loss", "win", offer, 5.0, pays, 1.0, 0.1))
    return E._lcs_sale_per({"ts": ts, "ticker": tk, "kind": "win", "offer": offer, "cost": 5.0, "pays": pays, "frac": 1.0, "chance": 0.1})


# the cut really happened (acted=0): scored on the logged sale after fees against how holding ended
fresh(); seed(1, "P", 1, cut=0.9, acted=0)
sp = sale("P0", now - 86400 * 30 + 60, 1.0)
rs = E._lcs_rows(now)
ok("a cut that really happened: held path (1) minus its own sale after fees, NOT the cached offer", len(rs) == 1 and sp is not None and abs(rs[0]["d"] - (1 - sp)) < 1e-9)
# a combo row (cut or held) is skipped BEFORE the one-per-game dedupe, so it never uses up a game's evidence slot
fresh(); seed(1, "KXNBAGAME-26NOV20DALNYG-X", 1, cut=0.9, acted=1)
E.store_x("insert into loss_cut_state(ts, ticker, kind, side, league, game, guard, p, would_veto, acted, out, cutval, frac) values(?,?,?,?,?,?,?,?,?,?,?,?,?)",
          (now - 86400 * 30 - 600, "COMBOX", "combo", "yes", "nba", "KXNBAGAME-26NOV20DALNYG-XG0", "ok", 0.15, 1, 0, 1, 0.5, 0.5))
rs = E._lcs_rows(now)
ok("a combo cut row earlier in the same game does not take the game's evidence slot: the single is still counted", len(rs) == 1 and abs(rs[0]["d"] - 0.1) < 1e-9)
# -- a cut that was made, scored against holding UNDER TODAY'S RULE: the veto stands down at the late mark, so "held" ends at the late sale
# (singles only: a cut combo's prices stop at its sale, so it has no honest late value and is never counted)
SK = "KXNBAGAME-26NOV20DALNYG-"
T0 = now - 86400 * 30


def pp(tk, ts, bid, mid, frac):
    E.store_x("insert into price_path(ts, ticker, bid, ask, mid, depth, score, frac) values(?,?,?,?,?,?,?,?)", (ts, tk, bid, None if bid is None else bid + 0.01, mid, 10, "1-0", frac))


def one(name, rows, out=1, side="yes", kind="single"):
    """a single's cut row at T0 (scored on its logged sale), then the given recorded prices (ts offset, bid, mid, frac)"""
    fresh(); seed(1, SK + name, out, cut=0.9, acted=0)
    E.store_x("delete from price_path"); tk = SK + name + "0"
    E.store_x("update loss_cut_state set leg_side=?, kind=?", (side, kind))
    sp = sale(tk, T0 + 60, 1.0)
    for dt, bid, mid, fr in rows:
        pp(tk, T0 + dt, bid, mid, fr)
    return tk, sp, E._lcs_rows(now)


tk, sp, rs = one("L", [(120, 0.1, 0.1, 0.5), (900, 0.12, 0.12, 0.05), (1000, 0.99, 0.99, 0.0)])
hv = round(0.12 - E.single_fee(0.12), 4)
ok("still trailing at the late mark and it WON in the end: held is the late sale value (bid less the fee), not the win",
   len(rs) == 1 and abs(rs[0]["d"] - (hv - sp)) < 1e-9 and abs(rs[0]["d"] - (1 - sp)) > 0.1 and hv < 0.12)
tk, sp, rs = one("M", [(120, 0.1, 0.1, 0.5), (900, 0.6, 0.6, 0.05)])
ok("recovered above the line when the game was late: held keeps how it ended", len(rs) == 1 and abs(rs[0]["d"] - (1 - sp)) < 1e-9)
tk, sp, rs = one("M2", [(120, 0.1, 0.1, 0.5), (900, 0.6, 0.6, 0.05), (1000, 0.1, 0.1, 0.03)], out=0)
ok("a dip AFTER the late mark is still a late sale (live would cut there)", len(rs) == 1 and abs(rs[0]["d"] - (round(0.1 - E.single_fee(0.1), 4) - sp)) < 1e-9)
tk, sp, rs = one("D", [(120, 0.98, 0.985, 0.5)])
ok("decided (won) before the late stretch and never late: held keeps how it ended", len(rs) == 1 and abs(rs[0]["d"] - (1 - sp)) < 1e-9)
tk, sp, rs = one("U", [(120, 0.1, 0.1, 0.5)])
ok("record ends mid-game with the pick still under the line: unknown, excluded", rs == [])
tk, sp, rs = one("AG", [(120, 0.1, 0.1, 0.5), (5000, 0.995, 0.995, None)])
ok("a decided price recorded AFTER the game (no clock), with no late in-play price: excluded", rs == [])
tk, sp, rs = one("S2", [(120, 0.9, 0.9, 0.5)])
ok("the last in-game price is high but NOT decided (90%), and no late price: excluded", rs == [])
tk, sp, rs = one("S3", [(120, 0.98, 0.985, 0.5), (5000, 0.1, 0.1, None)])
ok("decided before the late stretch, the after-game rows are ignored: held keeps how it ended", len(rs) == 1 and abs(rs[0]["d"] - (1 - sp)) < 1e-9)
tk, sp, rs = one("N", [])
ok("no recorded prices after the row: the row is excluded (never scored on how it ended)", rs == [])
tk, sp, rs = one("N3", [(-500, 0.1, 0.1, 0.05)])
ok("prices recorded only BEFORE the row do not count", rs == [])
tk, sp, rs = one("N4", [(900, 0.1, 0.1, None)])
ok("no readable clock on the recorded prices: excluded", rs == [])
tk, sp, rs = one("NO", [(120, 0.1, 0.1, 0.5), (900, 0.12, 0.12, 0.05)], side="no")
ok("a no-side single is not rescored (its price side is not recorded): excluded", rs == [])
tk, sp, rs = one("W", [(900, None, 0.1, 0.05)])
ok("a late moment with no recorded bid at all: excluded", rs == [])
tk, sp, rs = one("W2", [(900 - 100, 0.12, 0.12, 0.5), (900, None, 0.1, 0.05)])
ok("a late moment with no bid of its own uses the latest bid inside SINGLES_SELL_AGE", len(rs) == 1 and abs(rs[0]["d"] - (hv - sp)) < 1e-9)
tk, sp, rs = one("W3", [(900 - E.SINGLES_SELL_AGE - 60, 0.12, 0.12, 0.5), (900, None, 0.1, 0.05)])
ok("...but not a bid older than SINGLES_SELL_AGE: excluded", rs == [])
tk, sp, rs = one("C", [(120, 0.1, 0.1, 0.5), (900, 0.12, 0.12, 0.05)], kind="combo")
E.store_x("insert into offers values(?,?,?,?,?,?,?,?)", (T0 + 890, SK + "C0", 0.1, 10.0, 0, 2.0, 1, "x"))
ok("a cut COMBO with no post-sale record is never counted (no honest late value; #191 records them, t_post_sale_evidence)", E._lcs_rows(now) == [])
fresh(); seed(1, "Q", 1, cut=0.9, acted=0)
ok("a cut with no logged sale (and so no cut path) is not counted", E._lcs_rows(now) == [])
# the veto really held it (acted=1) and it was sold anyway: the realized held path is that later sale
fresh(); seed(1, "R", 1, cut=0.5, acted=1)
sp = sale("R0", now - 86400 * 30 + 600, 0.2)
rs = E._lcs_rows(now)
ok("a held bet that was cut later at a worse price is scored on that later sale (not dropped, not the settled result)", len(rs) == 1 and abs(rs[0]["d"] - (sp - 0.5)) < 1e-9 and rs[0]["d"] < 0)
_hf = E.LCS_COMBO_HELD_FROM; E.LCS_COMBO_HELD_FROM = 0     # these seeds are 30 days old: pretend the combo veto already existed
fresh(); seed(1, "HC", 1, cut=0.5, acted=1, kind="combo")
rs = E._lcs_rows(now); E.LCS_COMBO_HELD_FROM = _hf   # (#191) a held combo is evidence in the COMBO pool only: never in the single's pool, and nothing acts on it without the gate
ok("a held-combo row (acted=1, kind combo) is evidence only in its own 'nba|combo' pool, never the single pool",
   len(rs) == 1 and rs[0]["lg"] == "nba|combo" and abs(rs[0]["d"] - 0.5) < 1e-9)
fresh(); seed(1, "R2", 1, cut=None, acted=1)
ok("a held bet with no logged offer at the time is not counted", E._lcs_rows(now) == [])
fresh(); seed(2, "O", -1, cut=0.15)
E.store_x("update loss_cut_state set out=-1")
ok("void and unsettled ends are not counted", E._lcs_rows(now) == [])
# the cut value is recorded at review time from the real offer (single: the bid less its fee; combo: the fresh cached offer)
E.LCS_BUF["rows"].clear(); E.LCS_BUF["seen"].clear()
E.MINE["cash"] = {"C9": {"offer": 3.0, "contracts": 10, "at": now}}
ok("a combo's cut value comes from its fresh cached offer, per contract", abs(E._lcs_offer_frac("C9", "combo", None, now) - 0.3) < 1e-9)
ok("a stale or missing combo offer gives no cut value", E._lcs_offer_frac("C9", "combo", None, now + 3600) is None and E._lcs_offer_frac("zz", "combo", None, now) is None)
ok("a single's cut value is its bid less the fee", abs(E._lcs_offer_frac("S", "single", 0.11, now) - round(0.11 - E.single_fee(0.11), 4)) < 1e-9)

# -- surviving mutants: each rule below fails a test when removed
# (a) a row the veto would NOT have vetoed is never scored
fresh(); seed(3, "WV", 1, cut=0.9); E.store_x("update loss_cut_state set would_veto=0")
ok("rows that were not would_veto are not scored", E._lcs_rows(now) == [])
# (b) a sale logged BEFORE the row is not that row's cut
fresh(); seed(1, "SB", 1, cut=0.9, acted=0)
sale("SB0", now - 86400 * 30 - 600, 1.0)
ok("a sale logged before the row is not its cut path (not counted)", E._lcs_rows(now) == [])
fresh(); seed(1, "SC", 1, cut=0.5, acted=1)
sale("SC0", now - 86400 * 30 - 600, 0.2)
rs = E._lcs_rows(now)
ok("a held bet's earlier sale is ignored: scored on how it ended against the logged offer", len(rs) == 1 and abs(rs[0]["d"] - 0.5) < 1e-9)
# (c) a single's sale is scored after its fee, not at the gross offer
fresh(); seed(1, "SG", 1, cut=0.9, acted=0)
sale("SG0", now - 86400 * 30 + 60, 2.0, pays=10)
net = (2.0 - E.single_fee(0.2) * 10) / 10
rs = E._lcs_rows(now)
ok("a single's logged sale is scored net of its fee (not the gross 0.2)", len(rs) == 1 and E.single_fee(0.2) > 0 and abs(rs[0]["d"] - (1 - net)) < 1e-9 and abs(rs[0]["d"] - 0.8) > 1e-6)
ok("a sale is capped at the cut value's ceiling", E._lcs_sale_per({"ts": 1, "ticker": "X", "kind": "win", "offer": 50.0, "pays": 10, "frac": 1.0, "chance": 0.1}) in (None, 1.0))
# (d) a table made before the offer column existed gets it added
E.store_x("drop table loss_cut_state")
E.store_x("create table loss_cut_state(id integer primary key autoincrement, ts real, ticker text, kind text, side text, league text, "
          "game text, leg text, leg_side text, guard text, kq real, mq real, wp real, cb real, margin real, mins real, frac real, "
          "period integer, poss text, p real, would_veto integer, acted integer, why text, out integer, leg_out integer)")
E.LCS_BUF["ddl"] = None
ok("(d) an older table is migrated", E._lcs_table() is True and any(c.get("name") == "cutval" for c in E.store_rows("pragma table_info(loss_cut_state)")))
fresh()

# -- lcs_resolve: void / unsettled are never wins
fresh()
E.store_x("insert into loss_cut_state(ts, ticker, kind, side, league, game, guard, p, would_veto, acted, cutval) values(?,?,?,?,?,?,?,?,?,?,?)",
          (now - 86400 * 7, "V1", "combo", "yes", "nba", "VG1", "ok", 0.1, 1, 0, 0.1))
E.store_x("insert into loss_cut_state(ts, ticker, kind, side, league, game, guard, p, would_veto, acted, cutval) values(?,?,?,?,?,?,?,?,?,?,?)",
          (now - 86400 * 7, "V2", "combo", "yes", "nba", "VG2", "ok", 0.1, 1, 0, 0.1))
E._market_results = lambda tks, failed=None: {"V1": "void"}
E.lcs_resolve(now)
o = {r["ticker"]: r["out"] for r in E.store_rows("select ticker, out from loss_cut_state")}
ok("a void market is recorded as -1, never a win; a never-settled old one is -1 too", o["V1"] == -1 and o["V2"] == -1)

# -- singles: an exception inside the hook can never stop the sell
fresh({"v": {"nba": 1}})
E.SMART_CACHE["at"] = 0
E.lcs_review = _boom
ok("single: lcs_review blowing up: the cut still sells and nothing crashes", singles(now + 500000, live) == [S1])
E.lcs_review = _rv
