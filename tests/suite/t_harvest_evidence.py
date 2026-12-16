# CHECK: group=engine
# The #1319 ramp follow-up (MONEY, profit side; #1266's margin brake already exists, t_spring_brake). The harvest margin and the profit-line ramp read the SELL
# record instead of the loss-cut record, once the league's SELL record has 20 episodes. Kill switch `harvest_evidence_off` (default False = on). All faked; no balances.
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
frac = {"v": 1.0}          # the SELL share (chooser_live_fraction for SELL)
lvev = {"v": 1.0}          # what the old loss-cut record says (lv_evidence)
bucket = {"v": 0.30}
tbl = {"v": None}          # the spring brake table
BID, ASK = 0.50, 0.53
X = {"t": T, "kind": "win", "side": "yes", "n": 10.0, "cost": 4.2, "chance": 0.60, "state": "live", "sport": "nba", "label": "x"}   # the sale nets about 4.88
LG = "nba"


def table(n=30, hat=-0.4):
    return {"pool": {"n": n, "mean": hat, "hat": hat}, "leagues": {LG: {"n": n, "hat": hat, "extra": 0.0, "state": "steady"}}}


def setup(M, floor=1.5):
    M.kill_allows = lambda k: flags.get(k, True); M.LV_FLAGS.clear(); M.LVP_CACHE.clear(); M.LVC_HIT.clear()
    M.BOOK_DEPTH.clear(); M.BOOK_DEPTH[T] = (time.time(), {"bid": BID, "ask": ASK, "spread": ASK - BID})
    M._ecs_model = lambda t, pre, sc: model["v"]
    M.chooser_live_fraction = lambda lg, act, n=None: frac["v"]
    M.chooser_grad_act_ok = lambda *a, **k: (True, "")
    M.chooser_grad_member = lambda *a, **k: frac["v"] > 0
    M.chooser_grad_bucket = lambda t: bucket["v"]
    M.lv_evidence = lambda lg, now=None: lvev["v"]
    M.chooser_graduated_on = lambda: True; M.pooled_on = lambda: False
    M.CH_GRAD.update(at=time.time(), fr={"SELL": {LG: {"frac": frac["v"], "n": 0}}, "CUT": {}, "HEDGE": {}}, frp={})
    M.spring_brake_table = lambda now=None: tbl["v"]
    M.fresh_live_score = lambda tk, sd, nw=None, loose=False: (SC, "") if SC else (None, "no score feed")
    M.leg_score = lambda l: SC
    M.single_pre = lambda x: 0.55
    M.at_break = lambda sc: False
    M.CFG.update(take_profit=0, lock_trail=False, smart_sell=True, loss_cut_default=False)
    M.knob_exit_prm = lambda tks: {}
    M.smart_params = lambda tks, single=False: {"floor": floor, "lam": 0.5, "loss": None}
    M.ride_lam = lambda tks, single=False: 1.0; M.swing_lambda = lambda h: (1.0, "")
    M._score_leg = lambda t, kind, side, code: {"ticker": t, "side": side}
    M._knob_bet_chain = lambda tks: [LG]
    M.MINE["peak"] = {}; M.SPRING_HIT.clear()


def reset(M=E, floor=1.5):
    flags.clear(); model["v"] = 0.10; frac["v"] = 1.0; lvev["v"] = 1.0; bucket["v"] = 0.30; tbl["v"] = None
    SC.update(state="in", frac=0.6, me=3, opp=10, brk=False)
    setup(M, floor)


def sell(M=E, x=None, bid=BID, ask=ASK, **kw):
    M.LVP_CACHE.clear(); M.LVC_HIT.clear(); M.MINE["peak"] = {}
    return M.single_sell_reason(dict(x or X), bid, ask, **kw)


def off(M=E):
    flags["harvest_evidence_off"] = False; M.LV_FLAGS.clear()


def sell_rec(M, n, f):          # the league's SELL record: n episodes, share f
    frac["v"] = f; M.CH_GRAD["fr"]["SELL"][LG] = {"frac": f, "n": n}


# ---------------------------------------------------------------- switch (A)
reset()
ok("A1 the switch defaults to False (on)", E.CFG.get("harvest_evidence_off") is False)
w = open("wtest/combo_watcher.py").read()
ok("A2 six places: defaults, SHARED_KEYS, WATCHER_SYNCED, watcher SYNCED, SET_KEYS, settings page + phone switch",
   "harvest_evidence_off" in E.SHARED_KEYS and "harvest_evidence_off" in E.WATCHER_SYNCED and re.search(r'^SYNCED = \((?:(?!^\)).)*?"harvest_evidence_off"', w, re.S | re.M) is not None
   and re.search(r'SET_KEYS = \((?:(?!^\)).)*?"harvest_evidence_off"', w, re.S) is not None
   and 'switch("harvest_evidence_off"' in SRC and "'harvest_evidence_off'" in open("wtest/spa/settings.js").read())
ok("A3 clean: on", E.harvest_evid_on() is True)
off(); ok("A4 killed: off", E.harvest_evid_on() is False)
reset(); flags["bars_spring_off"] = False; E.LV_FLAGS.clear()
ok("A5 the parent bars spring killed: off with it", E.harvest_evid_on() is False)
reset(); E.kill_allows = lambda k: None; E.LV_FLAGS.clear()
ok("A6 unreadable settings: off", E.harvest_evid_on() is False)
reset(); E.kill_allows = lambda k: 1 / 0; E.LV_FLAGS.clear()
ok("A7 a crashing read: off, never raises", E.harvest_evid_on() is False)
Er = load(SRC, "Er")


def real(val, backup=False, missing=False):
    p = os.path.join(tempfile.mkdtemp(), "s.json")
    if val == "junk": open(p, "w").write("{not json")
    elif not missing: json.dump({"harvest_evidence_off": val}, open(p, "w"))
    else: json.dump({}, open(p, "w"))
    Er.MAIN_SAVED = p; Er.LV_FLAGS.clear(); Er.ROLE_BACKUP = backup
    return Er.harvest_evid_on()


ok("A8 the real settings reader: missing and False = on; True, 1, junk = off; the backup copy never runs it",
   real(None, missing=True) is True and real(False) is True and real(True) is False and real(1) is False and real("junk") is False and real(False, backup=True) is False)
reset()

# ---------------------------------------------------------------- (b) the SELL evidence (D)
S = E.sell_evidence
reset(); lvev["v"] = 0.77
sell_rec(E, 30, E.GRAD["start"]); ok("D1 a thick SELL record at the day-one share: 0 (not the loss-cut record)", abs(S(LG) - 0.0) < 1e-9)
sell_rec(E, 30, 0.30); ok("D2 half way up the slice: 0.5", abs(S(LG) - 0.5) < 1e-9)
sell_rec(E, 30, 0.50); ok("D3 the slice cap: 1", abs(S(LG) - 1.0) < 1e-9)
sell_rec(E, 30, 1.0); ok("D4 a strict gate: 1", S(LG) == 1.0)
sell_rec(E, 19, 0.30); ok("D5 a thin SELL record (19 episodes): the loss-cut record, as before", S(LG) == 0.77)
sell_rec(E, 30, 0.30); E.CH_GRAD["at"] = time.time() - E.GRAD["ttl"] - 5; ok("D6 a stale read: the loss-cut record", S(LG) == 0.77)
E.CH_GRAD["at"] = time.time(); E.CH_GRAD["fr"]["SELL"].clear(); ok("D7 no entry for the league: the loss-cut record", S(LG) == 0.77)
sell_rec(E, 30, 0.30); off(); ok("D8 switch off: the loss-cut record", S(LG) == 0.77)
reset(); lvev["v"] = 0.77; sell_rec(E, 30, 0.30); E.chooser_graduated_on = lambda: False; ok("D9 chooser share switch off: the loss-cut record", S(LG) == 0.77)
reset(); lvev["v"] = 0.77; sell_rec(E, 30, 0.30); E.chooser_live_fraction = lambda *a, **k: 1 / 0; ok("D10 a crashing read: the loss-cut record, never raises", S(LG) == 0.77)
reset(); lvev["v"] = 0.77; sell_rec(E, 30, 0.0); ok("D11 a zero SELL share: the loss-cut record (nothing to read)", S(LG) == 0.77)
reset(); lvev["v"] = 0.77; sell_rec(E, 30, float("nan")); ok("D12 junk share: the loss-cut record", S(LG) == 0.77)
reset()

# ---------------------------------------------------------------- end to end (E)   net 4.88; cost 4.20: 1.0x = 4.20 sells; 1.25x = 5.25 holds
reset(); lvev["v"] = 1.0; sell_rec(E, 30, E.GRAD["start"])
ok("E1 the SELL record is at day one though the loss-cut record is full: the ramp reads the SELL record (1.25 x 4.20 = 5.25), this 4.88 sale holds", sell(E)[0] is None)
off(); ok("E2 switch off: the old evidence (full, 1.0 x 4.20), it sells", sell(E)[0] == "smart")
reset(); lvev["v"] = 0.0; sell_rec(E, 30, 0.50)
ok("E3 the SELL record is full though the loss-cut record is empty: the ramp reads it and the sale is taken", sell(E)[0] == "smart" and E.SPRING_HIT.get(T) is not None)
reset(); lvev["v"] = 1.0; sell_rec(E, 5, E.GRAD["start"])
ok("E4 a thin SELL record: exactly the old answer (loss-cut record full, sells)", sell(E)[0] == "smart")
reset(); sell_rec(E, 30, 0.50); ok("E9 COST FLOOR: a sale under cost never sells whatever the evidence (cost 5.00 vs net 4.88)", sell(E, x=dict(X, cost=5.0))[0] is None)
reset(); sell_rec(E, 30, 0.50); model["v"] = 0.70; ok("E10 the posterior must still approve (a good chance holds)", sell(E)[0] is None)
reset(); sell_rec(E, 30, 0.50); frac["v"] = 0.0; ok("E11 not in any SELL share: never", sell(E)[0] is None)
reset(); sell_rec(E, 30, 0.50); E.chooser_grad_act_ok = lambda *a, **k: (False, "paused"); ok("E12 Pause / daily cap / outer limits: never", sell(E)[0] is None)
reset(); sell_rec(E, 30, 0.50); E.fresh_live_score = lambda tk, sd, nw=None, loose=False: (None, "stale"); ok("E13 no fresh score: never", sell(E)[0] is None)
reset(); sell_rec(E, 30, 0.50); E.BOOK_DEPTH[T] = (time.time(), {"bid": BID, "ask": None}); ok("E14 a one-sided book: never", sell(E)[0] is None)
reset(); sell_rec(E, 30, 0.50); E.sell_evidence = lambda *a, **k: 1 / 0; r15 = sell(E); ok("E15 a crashing evidence read: never raises and never sells (the old answer, hold)", r15[0] is None, r15)

# random: with the switch on a sale is never under cost, and with the SELL record equal to the loss-cut one on equals off
E5 = load(SRC, "E5"); rng = random.Random(1266); under = diff = 0
for _ in range(400):
    reset(E5, floor=rng.choice([1.2, 1.5, 2.0]))
    xs = dict(X, cost=round(rng.uniform(1.5, 8.0), 2), chance=round(rng.uniform(0.15, 0.95), 2), n=float(rng.choice([5, 10, 20])))
    b = round(rng.uniform(0.2, 0.85), 2); a = min(0.99, round(b + rng.choice([0.01, 0.02, 0.03]), 2))
    E5.BOOK_DEPTH[T] = (time.time(), {"bid": b, "ask": a, "spread": a - b})
    model["v"] = rng.choice([0.05, 0.1, 0.3, 0.6]); lvev["v"] = rng.random()
    sell_rec(E5, 30, rng.choice([E5.GRAD["start"], 0.3, 0.5, 1.0]))
    on_ = sell(E5, x=xs, bid=b, ask=a)[0]
    if on_ and xs["n"] * (b - E5.single_fee(b, int(xs["n"]))) < xs["cost"] - 1e-9: under += 1
    lvev["v"] = E5.sell_evidence(LG); on2 = sell(E5, x=xs, bid=b, ask=a)[0]
    off(E5); off2 = sell(E5, x=xs, bid=b, ask=a)[0]
    if on2 != off2: diff += 1
ok("E16 400 random states: never a sale under cost; same evidence on or off gives the same answer", under == 0 and diff == 0, (under, diff))
reset()

# ---------------------------------------------------------------- untouched things (F)
ok("F1 the shared constants are unchanged", (E.EXIT_Q_MIN, E.TP_MIN_GAIN, E.TRAIL_FLOOR, E.LOSS_CUT_DEFAULT, E.PL["lo"], E.PL["w0"], E.SB["max_tight"]) == (0.5, 1.25, 1.1, 0.125, 1.0, 0.5, 0.06))
ok("F2 the live cut and the posterior keep reading the loss-cut record", "evid = lv_evidence(league, now)" in SRC and "live_cut_cond(post[\"p\"], post[\"bid\"], post[\"evid\"])" in SRC)
ok("F3 the minimum SELL episodes is inside what was designed", E.HV["min_n"] >= 20)


# ---------------------------------------------------------------- break-and-run mutants (G)
def battery(M):
    res = []
    reset(M); lvev["v"] = 0.77; sell_rec(M, 30, 0.30); res.append(abs(M.sell_evidence(LG) - 0.5) < 1e-9)                  # 7 reads the SELL record
    sell_rec(M, 19, 0.30); res.append(M.sell_evidence(LG) == 0.77)                                                        # 8 thin falls back
    sell_rec(M, 30, 0.30); off(M); res.append(M.sell_evidence(LG) == 0.77)                                                # 9 kill switch (evidence)
    reset(M); sell_rec(M, 30, M.GRAD["start"]); lvev["v"] = 1.0; res.append(sell(M)[0] is None)                           # 10 ramp uses the SELL record end to end
    reset(M); sell_rec(M, 30, 0.30); M.chooser_live_fraction = lambda lg, act, n=None: 0.30 if act == "SELL" else 0.50; res.append(abs(M.sell_evidence(LG) - 0.5) < 1e-9)   # reads SELL, not CUT
    reset(M); sell_rec(M, 30, 0.80); res.append(0.0 <= M.sell_evidence(LG) <= 1.0)                                        # bounded
    reset(M); sell_rec(M, 30, 0.5); res.append(sell(M, x=dict(X, cost=5.0))[0] is None)                                   # 13 cost floor                                   # 13 cost floor
    return res


good = battery(load(SRC, "G"))
ok("G0 the battery passes on the real engine", all(good), good)
MUT = {
    "harvest never reads the SELL evidence": ('        post = dict(post, evid=sell_evidence(post["league"], now))', '        post = dict(post)'),
    "SELL evidence with no minimum count": ('and int(_chn(e.get("n")) or 0) >= HV["min_n"]:', ':'),
    "SELL evidence ignores the kill switch": ('        if harvest_evid_on():\n            now = now or time.time()\n            tbl =', '        if True:\n            now = now or time.time()\n            tbl ='),
    "SELL evidence reads the CUT share": ('f = float(chooser_live_fraction(league, "SELL", now))\n                if math.isfinite(f) and f > 0:', 'f = float(chooser_live_fraction(league, "CUT", now))\n                if math.isfinite(f) and f > 0:'),
    "SELL evidence unbounded": ('else max(0.0, min(1.0, (f - GRAD["start"]) / max(GRAD["cap_pre"] - GRAD["start"], 1e-9)))\n    except', 'else (f - GRAD["start"]) / max(GRAD["cap_pre"] - GRAD["start"], 1e-9)\n    except'),
    "kill switch ignored": ('    return lv_flag("harvest_evidence_off") and bars_spring_on()', '    return bars_spring_on()'),
}
for i, (name, (a, b)) in enumerate(MUT.items()):
    if SRC.count(a) != 1:
        ok(f"G mutant text found once: {name}", False, SRC.count(a)); continue
    try:
        M = load(SRC.replace(a, b), "M%d" % i)
        caught = not all(battery(M))
    except Exception:
        caught = True
    ok(f"G mutant caught: {name}", caught)
