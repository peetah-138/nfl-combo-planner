# CHECK: group=engine
# Profit line (#1306; Pete: global fixed bars are timid, decide per game). The profit multiple (smart sell's `floor` x cost, 1.5x start) for a LIVE single the
# profit harvest already approves moves toward the cost floor by a share of pooled evidence; the spring self-brake shrinks the move; never below cost.
# Kill switch `profit_line_off` (default False = on). Everything Kalshi / score / settings is faked; no balances.
import os, re, time, tempfile, importlib.util, random, json
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
SRC = open("wahome/engine.py").read()


def load(src, name):
    d = tempfile.mkdtemp()
    p = os.path.join(d, name + ".py"); open(p, "w").write(src)
    spec = importlib.util.spec_from_file_location(name, p); M = importlib.util.module_from_spec(spec); spec.loader.exec_module(M)
    M.store_open(os.path.join(tempfile.mkdtemp(), "h.db")); M.HERE = tempfile.mkdtemp(); M.console_note = lambda *a, **k: None
    return M


ok = lambda n, c, *why: print(("PASS " if c else "FAIL ") + n + ("" if c or not why else f" {why}"))
T = "KXNBAGAME-26NOV19LALBOS-LAL"
E = load(SRC, "E")
flags = {}
SC = {"state": "in", "frac": 0.6, "me": 3, "opp": 10, "brk": False}
model = {"v": 0.10}
frac = {"v": 1.0}
brake = {"v": 0.0}
BID, ASK = 0.50, 0.53
X = {"t": T, "kind": "win", "side": "yes", "n": 10.0, "cost": 3.8, "chance": 0.60, "state": "live", "sport": "nba", "label": "x"}   # $0.38 a contract; the sale nets about 4.88
# net 4.88: the old 1.5 x 3.8 = 5.70 holds; day one 1.25 x 3.8 = 4.75 sells; full evidence 1.0 x 3.8 = 3.80 sells; braked full 1.375 x 3.8 = 5.23 holds


def setup(M, floor=1.5):
    M.kill_allows = lambda k: flags.get(k, True); M.LV_FLAGS.clear(); M.LVP_CACHE.clear(); M.LVC_HIT.clear()
    M.BOOK_DEPTH.clear(); M.BOOK_DEPTH[T] = (time.time(), {"bid": BID, "ask": ASK, "spread": ASK - BID})
    M._ecs_model = lambda t, pre, sc: model["v"]
    M.chooser_live_fraction = lambda lg, act, n=None: frac["v"]
    M.chooser_grad_act_ok = lambda *a, **k: (True, "")
    M.chooser_grad_member = lambda *a, **k: frac["v"] > 0          # the stable slice is stubbed: in whenever the share is above zero
    M.fresh_live_score = lambda tk, sd, nw=None, loose=False: (SC, "") if SC else (None, "no score feed")
    M.leg_score = lambda l: SC
    M.single_pre = lambda x: 0.55
    M.at_break = lambda sc: False
    M.CFG.update(take_profit=0, lock_trail=False, smart_sell=True, loss_cut_default=False)
    M.knob_exit_prm = lambda tks: {}
    M.smart_params = lambda tks, single=False: {"floor": floor, "lam": 0.5, "loss": None}
    M.ride_lam = lambda tks, single=False: 1.0; M.swing_lambda = lambda h: (1.0, "")
    M._score_leg = lambda t, kind, side, code: {"ticker": t, "side": side}
    M.spring_brake_extra = lambda lg, now=None: brake["v"]
    M.MINE["peak"] = {}; M.SPRING_HIT.clear()


def reset(M=E, floor=1.5):
    flags.clear(); model["v"] = 0.10; frac["v"] = 1.0; brake["v"] = 0.0; SC.update(state="in", frac=0.6, me=3, opp=10, brk=False)
    setup(M, floor)


def sell(M=E, x=None, bid=BID, ask=ASK, **kw):
    M.LVP_CACHE.clear(); M.LVC_HIT.clear(); M.MINE["peak"] = {}
    return M.single_sell_reason(dict(x or X), bid, ask, **kw)


def off(M=E):
    flags["profit_line_off"] = False; M.LV_FLAGS.clear()


# ---------------------------------------------------------------- switch (A)
reset()
ok("A1 the switch defaults to False (on)", E.CFG.get("profit_line_off") is False)
ok("A2 a shared setting, synced by the watcher, on the settings page and the phone", "profit_line_off" in E.SHARED_KEYS and "profit_line_off" in E.WATCHER_SYNCED
   and open("wtest/combo_watcher.py").read().count('"profit_line_off"') >= 2 and 'switch("profit_line_off"' in SRC
   and "'profit_line_off'" in open("wtest/spa/settings.js").read())
ok("A3 clean: on", E.profit_line_on() is True)
off(); ok("A4 killed: off", E.profit_line_on() is False)
reset(); flags["bars_spring_off"] = False; E.LV_FLAGS.clear()
ok("A5 the parent bars spring killed: the profit line is off with it", E.profit_line_on() is False)
reset(); E.kill_allows = lambda k: None; E.LV_FLAGS.clear()
ok("A6 unreadable settings: off", E.profit_line_on() is False)
reset(); E.kill_allows = lambda k: 1 / 0; E.LV_FLAGS.clear()
ok("A7 a crashing read: off, never raises", E.profit_line_on() is False)
Er = load(SRC, "Er")


def real(val, backup=False, missing=False):
    p = os.path.join(tempfile.mkdtemp(), "s.json")
    if val == "junk": open(p, "w").write("{not json")
    elif not missing: json.dump({"profit_line_off": val}, open(p, "w"))
    else: json.dump({}, open(p, "w"))
    Er.MAIN_SAVED = p; Er.LV_FLAGS.clear(); Er.ROLE_BACKUP = backup
    return Er.profit_line_on()


ok("A8 the real settings reader: missing and False = on; True, 1, junk = off; the backup copy never runs it",
   real(None, missing=True) is True and real(False) is True and real(True) is False and real(1) is False and real("junk") is False and real(False, backup=True) is False)
reset()

# ---------------------------------------------------------------- the pure multiple (B)
PF = E.profit_line_floor
ok("B1 day one (no evidence): half way to the cost floor", abs(PF(1.5, 0.0) - 1.25) < 1e-9)
ok("B2 full evidence: the cost floor itself", abs(PF(1.5, 1.0) - 1.0) < 1e-9)
ok("B3 monotone: more evidence never raises it", all(PF(1.5, a / 10) >= PF(1.5, (a + 1) / 10) - 1e-12 for a in range(10)))
ok("B4 bounded: always between the cost floor and the league's own multiple",
   all(1.0 - 1e-12 <= PF(f, ev, ex) <= f + 1e-12 for f in (1.05, 1.2, 1.5, 2.0) for ev in (-1, 0, .3, 1, 5) for ex in (-1, 0, .01, .06, 1)))
ok("B5 the brake shrinks the move but never switches it off: at full tightening a quarter of it is kept",
   abs(PF(1.5, 1.0, E.SB["max_tight"]) - (1.5 - 0.25 * 0.5)) < 1e-9 and PF(1.5, 1.0, E.SB["max_tight"]) < 1.5 and PF(1.5, 1.0, 0.03) < PF(1.5, 1.0, E.SB["max_tight"]) and PF(1.5, 1.0, 0.03) > PF(1.5, 1.0, 0.0))
ok("B6 a looser (negative) brake never moves it further than the evidence does", PF(1.5, 0.4, -0.01) == PF(1.5, 0.4, 0.0))
ok("B7 a multiple at or under the cost floor, or junk, comes back as it was", PF(1.0, 0.5) == 1.0 and PF(0.9, 0.5) == 0.9 and PF(None, 0.5) is None and PF("x", 0.5) == "x")
ok("B8 junk evidence or brake = day-one / no brake, never raises", abs(PF(1.5, None) - 1.25) < 1e-9 and abs(PF(1.5, "x", "y") - 1.25) < 1e-9 and 1.0 <= PF(1.5, float("nan")) <= 1.5)
ok("B9 the constants are inside what was designed", E.PL["lo"] == 1.0 and 0 < E.PL["w0"] < 1 and 0 < E.PL["brake_keep"] < 1)

# ---------------------------------------------------------------- single_sell_reason end to end (C)
reset(); off()
ok("C0 switch off, the old 1.5 x cost = 5.70 is above this sale (4.88): holds", sell(E)[0] is None)
reset()
ok("C1 on, full evidence: the posterior approves, the multiple drops to the cost floor, smart sell takes the profit", sell(E)[0] == "smart")
ok("C2 the sale carries the spring tag so the self-brake can judge it", E.SPRING_HIT.get(T) is not None)
reset(); frac["v"] = E.GRAD["start"]
ok("C3 day one (half way: 1.25 x 3.80 = 4.75): this 4.88 sale sells, and is tagged", sell(E)[0] == "smart" and E.SPRING_HIT.get(T) is not None)
reset(); frac["v"] = E.GRAD["start"]
ok("C4 day one, a dearer position (1.25 x 4.20 = 5.25) holds: the move is a share, not all of it", sell(E, x=dict(X, cost=4.2))[0] is None)
reset(frac["v"] if False else E, 1.5)
ok("C4b ...and full evidence on that same position sells (1.0 x 4.20 = 4.20)", sell(E, x=dict(X, cost=4.2))[0] == "smart")
reset(); brake["v"] = E.SB["max_tight"]
ok("C5 the brake at full tightening pulls the line back up to 1.375 x cost (5.23): this 4.88 sale holds", sell(E)[0] is None)
reset(); E.SPRING_HIT.clear()
ok("C6 a sale the old multiple would ALSO have made is not tagged (the brake judges only what the line changed)",
   sell(E, x=dict(X, cost=2.5))[0] == "smart" and E.SPRING_HIT.get(T) is None)
reset()
ok("C7 the display (track=False) and the manual-Sell warning are untouched", sell(E, track=False)[0] is None)
ok("C8 smart sell more and paper cap calls never get it", sell(E, more="A")[0] is None and sell(E, cap=5.0)[0] is None)
ok("C9 not live (pregame): never", sell(E, x=dict(X, state="pre"))[0] is None)
ok("C10 COST FLOOR: a sale netting under what was paid never sells (cost 5.00 vs net 4.88)", sell(E, x=dict(X, cost=5.0))[0] is None)
model["v"] = 0.70
ok("C11 the model sees a good chance (waiting is worth more than the sale): holds", sell(E)[0] is None)
model["v"] = None
ok("C12 no model (the mid alone never says sell): holds", sell(E)[0] is None)
model["v"] = 0.10
E.BOOK_DEPTH[T] = (time.time() - 500, {"bid": BID, "ask": ASK}); ok("C13 a stale book: the old multiple", sell(E)[0] is None)
E.BOOK_DEPTH[T] = (time.time(), {"bid": BID, "ask": None}); ok("C14 a one-sided book: the old multiple", sell(E)[0] is None)
E.BOOK_DEPTH[T] = (time.time(), {"bid": BID, "ask": 0.75, "spread": 0.25}); ok("C15 a wide book: the old multiple", sell(E)[0] is None)
E.BOOK_DEPTH[T] = (time.time(), {"bid": BID, "ask": ASK, "spread": ASK - BID})
E.fresh_live_score = lambda tk, sd, nw=None, loose=False: (None, "score feed stale")
ok("C16 no fresh score: the old multiple", sell(E)[0] is None)
E.fresh_live_score = lambda tk, sd, nw=None, loose=False: (dict(SC, state="pre"), ""); ok("C17 a game not in play: the old multiple", sell(E)[0] is None)
E.fresh_live_score = lambda tk, sd, nw=None, loose=False: (SC, "")
E.at_break = lambda sc: True; ok("C18 at a break: the old multiple", sell(E)[0] is None); E.at_break = lambda sc: False
frac["v"] = 0.0
ok("C19 not in the graduated SELL share: the old multiple", sell(E)[0] is None)
frac["v"] = 1.0
E.chooser_grad_act_ok = lambda *a, **k: (False, "paused")
ok("C20 Pause / daily cap / Full auto off or braked: the old multiple", sell(E)[0] is None)
E.chooser_grad_act_ok = lambda *a, **k: (True, "")
ok("C21 not a game-winner bet: the old multiple", sell(E, x=dict(X, kind="spread"))[0] is None)
E._ecs_model = lambda t, pre, sc: 1 / 0
ok("C22 a crashing model read: the old multiple, never raises", sell(E)[0] is None)
reset()
E.harvest_post = lambda x, bid, now=None: 1 / 0
ok("C23 a crashing harvest check: the old multiple, never raises", sell(E)[0] is None)
reset(load(SRC, "E2")) if False else None
E2 = load(SRC, "E2"); reset(E2)
E2.profit_line_floor = lambda *a, **k: 1 / 0
ok("C24 a crashing multiple: the old multiple, never raises", sell(E2)[0] is None)
E3 = load(SRC, "E3"); reset(E3); off(E3)
ok("C25 switch off: exactly the old answer, no tag", sell(E3)[0] is None and E3.SPRING_HIT.get(T) is None)
E4 = load(SRC, "E4"); reset(E4, floor=1.0)
ok("C26 a league already at the cost floor: nothing to move, the old answer (sells, untagged)", sell(E4)[0] == "smart" and E4.SPRING_HIT.get(T) is None)

# on == off wherever the posterior does not approve; and on only ever ADDS sales, never one under cost, across random states
E5 = load(SRC, "E5")
rng = random.Random(1306); bad = 0
for _ in range(300):
    reset(E5, floor=rng.choice([1.2, 1.5, 2.0]))
    xs = dict(X, cost=round(rng.uniform(1.5, 8.0), 2), chance=round(rng.uniform(0.15, 0.95), 2), n=float(rng.choice([5, 10, 20])))
    b = round(rng.uniform(0.2, 0.85), 2); a = min(0.99, round(b + rng.choice([0.01, 0.02, 0.03]), 2))
    model["v"] = min(0.99, b + rng.choice([0.05, 0.1, 0.2]))      # the model agrees with, or beats, the market: the harvest never approves
    E5.BOOK_DEPTH[T] = (time.time(), {"bid": b, "ask": a, "spread": a - b})
    on_ = sell(E5, x=xs, bid=b, ask=a); tag = E5.SPRING_HIT.get(T)
    off(E5); off_ = sell(E5, x=xs, bid=b, ask=a)
    if on_ != off_ or tag is not None: bad += 1
ok("C27 when the model agrees with the market, on equals off on 300 random states", bad == 0, bad)
rng = random.Random(77); added = lost = under = 0
for _ in range(300):
    reset(E5, floor=rng.choice([1.2, 1.5, 2.0])); frac["v"] = rng.choice([E5.GRAD["start"], 1.0]); brake["v"] = rng.choice([0, 0.03, 0.06])
    xs = dict(X, cost=round(rng.uniform(1.5, 8.0), 2), chance=round(rng.uniform(0.5, 0.95), 2), n=float(rng.choice([5, 10, 20])))
    b = round(rng.uniform(0.2, 0.9), 2); a = min(0.99, round(b + rng.choice([0.01, 0.02, 0.03]), 2))
    E5.BOOK_DEPTH[T] = (time.time(), {"bid": b, "ask": a, "spread": a - b})
    on_ = sell(E5, x=xs, bid=b, ask=a)[0]
    off(E5); off_ = sell(E5, x=xs, bid=b, ask=a)[0]
    if off_ and not on_: lost += 1
    if on_ and not off_:
        added += 1
        if xs["n"] * (b - E5.single_fee(b)) < xs["cost"] - 1e-9: under += 1
ok("C28 on random states it only ever ADDS sales, never loses one, and never sells under cost", lost == 0 and under == 0 and added > 0, (lost, under, added))
reset()

# ---------------------------------------------------------------- exit_policy untouched, constants kept (D)
m = re.search(r"def exit_policy\(s, prm\):.*?\n\n\n", SRC, re.S)
ok("D1 exit_policy itself is not edited by the profit line (pure, shared with Smart Buy's simulator)", bool(m) and "floor_old" not in m.group(0) and "profit_line" not in m.group(0))
ok("D2 the kept constants are unchanged", (E.EXIT_Q_MIN, E.TP_MIN_GAIN, E.TRAIL_FLOOR, E.LOSS_CUT_DEFAULT, E.MORE_FLOOR, E.MORE_LOSS) == (0.5, 1.25, 1.1, 0.125, 1.35, 0.15))
ok("D3 only the live seller asks: the hook requires track, a live single, smart sell, not more, no cap",
   'if track and x.get("state") == "live" and prm.get("smart") and not more and cap is None and profit_line_on()' in SRC)

# ---------------------------------------------------------------- display (E)
reset()
v = E.spring_brake_view()
ok("E1 the board view carries the plain line, and says it is on", "line" in v and "1.5 times" in v["line"] and v["line_off"] is False)
off(); ok("E2 ...and says so when its own switch is off", "switched off" in E.spring_brake_view()["line"] and E.spring_brake_view()["line_off"] is True)
reset(); flags["bars_spring_off"] = False; E.LV_FLAGS.clear()
ok("E3 the parent switch off: no line to show (the harvest line already says so)", E.spring_brake_view()["line"] == "")
reset()
ok("E4 the words carry no dollar sign", "$" not in E.profit_line_words())
ok("E5 the scoreboard shows the line", "m.line" in open("wtest/spa/scoreboard.js").read())

# ---------------------------------------------------------------- break-and-run mutants (F): each broken engine must FAIL the same battery
def battery(M):
    res = []
    reset(M); res.append(sell(M)[0] == "smart")                                                         # 1 fires when it should
    res.append(M.SPRING_HIT.get(T) is not None)                                                         # 2 tagged
    reset(M); res.append(sell(M, x=dict(X, cost=5.0))[0] is None)                                       # 3 never under cost
    reset(M); frac["v"] = M.GRAD["start"]; res.append(sell(M, x=dict(X, cost=4.2))[0] is None)          # 4 a share, not all of it
    reset(M); brake["v"] = M.SB["max_tight"]; res.append(sell(M)[0] is None)                            # 5 the brake pulls it back
    reset(M); off(M); res.append(sell(M)[0] is None)                                                    # 6 kill switch
    reset(M); res.append(sell(M, track=False)[0] is None and sell(M, more="A")[0] is None)              # 7 live seller only
    reset(M); model["v"] = 0.70; res.append(sell(M)[0] is None)                                         # 8 needs the posterior to approve
    reset(M); frac["v"] = 0.0; res.append(sell(M)[0] is None)                                           # 9 graduated share
    reset(M); res.append(sell(M, x=dict(X, cost=2.5))[0] == "smart" and M.SPRING_HIT.get(T) is None)    # 10 tag only what it changed
    res.append(M.profit_line_floor(1.5, 1.0) >= 1.0 and M.profit_line_floor(1.5, 0.0) > M.profit_line_floor(1.5, 1.0) and M.profit_line_floor(1.5, 0.0) <= 1.5)   # 11 bounded, evidence-driven
    reset(M); brake["v"] = M.SB["max_tight"]; res.append(sell(M, x=dict(X, cost=3.3))[0] == "smart")        # 12 the brake adjusts, it never switches the move off
    sb = M.SB
    try:
        M.SB = dict(sb, max_tight=0)
        res.append(M.profit_line_floor(1.5, 1.0, 0.03) == 1.5)                                               # 13 an error in the multiple = the old multiple
    finally:
        M.SB = sb
    return res


good = battery(load(SRC, "G"))
ok("F0 the battery passes on the real engine", all(good), good)
MUT = {
    "no cost floor in the multiple (lo 0.2)": ('PL = {"lo": 1.0,', 'PL = {"lo": 0.2,'),
    "moves all the way on day one (w0 1)": ('"w0": 0.5,', '"w0": 1.0,'),
    "no evidence shrinkage (w always w0)": ('w = PL["w0"] + (1.0 - PL["w0"]) * ev', 'w = PL["w0"]'),
    "brake ignored": ('        if ex > 0:\n            w *= 1.0 - (1.0 - PL["brake_keep"]) * min(1.0, ex / SB["max_tight"])', '        if False:\n            pass'),
    "brake switches the move off": ('"brake_keep": 0.25', '"brake_keep": 0.0'),
    "kill switch ignored": ('    return lv_flag("profit_line_off") and bars_spring_on()', '    return bars_spring_on()'),
    "applies without the posterior approving": ('            if _pp is not None:\n                _f = profit_line_floor', '            if True:\n                _pp = _pp or {"evid": 1.0, "league": ""}\n                _f = profit_line_floor'),
    "applies to the display too (track not required)": ('    if track and x.get("state") == "live" and prm.get("smart") and not more and cap is None and profit_line_on()', '    if x.get("state") == "live" and prm.get("smart") and not more and cap is None and profit_line_on()'),
    "applies to sell-more calls": ('and prm.get("smart") and not more and cap is None and profit_line_on()', 'and prm.get("smart") and cap is None and profit_line_on()'),
    "no tag for what it changed": ('                SPRING_HIT[t] = time.time()\n        except Exception:\n            pass\n    if track and not more', '                pass\n        except Exception:\n            pass\n    if track and not more'),
    "tags every sale (even ones the old multiple made)": ('                               dict(prm, floor=prm["floor_old"]))["sell"]:', '                               dict(prm, floor=0.0))["sell"] or True:'),
    "moves the multiple UP (wrong direction)": ('return min(float(flr), max(PL["lo"], float(flr) - w * (float(flr) - PL["lo"])))', 'return float(flr) + w * (float(flr) - PL["lo"])'),
    "an error gives a zero multiple": ('        return flr\n\n\ndef profit_line_words', '        return 0.0\n\n\ndef profit_line_words'),
}
for i, (name, (a, b)) in enumerate(MUT.items()):
    if SRC.count(a) != 1:
        ok(f"F mutant text found once: {name}", False, SRC.count(a)); continue
    try:
        M = load(SRC.replace(a, b), "M%d" % i)
        caught = not all(battery(M))
    except Exception:
        caught = True
    ok(f"F mutant caught: {name}", caught)
