# CHECK: group=engine
# Retire the fixed 95%-of-cash-out hedge bar (HEDGE_LOCK_SHARE) from the per-game chooser's inputs (MONEY-GATE; north-star PR 11). Before: the chooser
# was only shown a hedge when it already locked in 95% of the real cash-out offer (`hedge_beats`), so a fixed bar decided what the chooser could weigh.
# Now (kill switch `hedge_share_off`, default False = on): with a fresh score, the bet's chance, its risk scale, what was paid, a real offer and the
# slip all known, the chooser sees the hedge and `combo_decide` weighs hedge against sell against hold in cents per contract for THAT bet. Anything
# missing or the switch off = the old bar, byte for byte. The hedge floor (locks in what was paid), the hedge cap and the cover-the-whole-position
# check are untouched, and the live action still needs its own evidence gate or graduated slice.
#  A  the kill switch: default, tri-state, unreadable = old bar, registered everywhere the other kill switches are
#  B  hedge_share_retired: needs every number; switch off or junk = False
#  C  _chooser_inputs: bar passes (same both ways), bar fails (hedge shown only when on and evidence is whole), no offer (unchanged)
#  D  switch off = the original expression on a grid (differential)
#  E  the decision: hedge when it beats the sale and holding; sell when the sale is better; floors still stop a hedge under the cost or over the cap
#  F  mutants (each must be caught)
import os, re, json, time, importlib.util, tempfile, traceback
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
ok = lambda n, c, *why: print(("PASS " if c else "FAIL ") + n + ("" if c or not why else f" {why}"))
spec = importlib.util.spec_from_file_location("E", "wahome/engine.py"); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
E.injury_note = lambda code, *teams, hours=48: ([], False)
E.store_open(os.path.join(tempfile.mkdtemp(), "h.db")); E.HERE = tempfile.mkdtemp()
ENG = open("wahome/engine.py", encoding="utf-8").read()
NOW = time.time()
K = "hedge_share_off"
T = "KXNBAGAME-26NOV19LALBOS-LAL"


def section(name, fn):
    try:
        fn()
    except Exception:
        print("FAIL " + name + " raised: " + " | ".join(traceback.format_exc().strip().splitlines()[-3:]))


def func_src(name):
    i = ENG.index("\ndef %s(" % name) + 1
    j = ENG.index("\n\n\n", i)
    return ENG[i:j] + "\n"


def mutated(name, old, new):
    """The function with one change compiled into the engine; returns it and puts the real one back."""
    real = getattr(E, name)
    src = func_src(name)
    if src.count(old) != 1:
        return None
    exec(src.replace(old, new), E.__dict__)
    m = getattr(E, name)
    setattr(E, name, real)
    return m


def settings(body=None):
    p = os.path.join(tempfile.mkdtemp(), "saved.json")
    if body is not None:
        open(p, "w").write(body if isinstance(body, str) else json.dumps(body))
    E.MAIN_SAVED = p
    return p


SC = {"sc": {"state": "in", "frac": 0.4, "detail": "Q3 7:12", "brk": False, "me": 95, "opp": 100, "wp": 0.5}}
E.leg_score = lambda l: SC["sc"]
E.SCORES_BY["nba"] = {"at": NOW, "by": {}}
E.CFG.update(smart_sell=True, ride=2, auto_hedge=True, prefer_hedge=True)
E.SMART_FILE = os.path.join(E.HERE, "smart.json"); E.SMART_CACHE["at"] = 0
E.save_json(E.SMART_FILE, {"nba": {"floor": 1.5, "lam": 1.0, "loss": 0.2, "n": 40}}); E.SMART_CACHE["at"] = 0
E.restriction_holding = lambda *a, **k: False
HG = {"hg": {"ticker": "HT", "n": 20, "locked": 14.0, "cost": 2.0, "done": 0}}
E.hedge_for = lambda t, price=None: dict(HG["hg"]) if HG["hg"] else None
CAP = {"v": 5.0}
E.hedge_cap_now = lambda: CAP["v"]
OFF = {"o": None}
E.fresh_offer = lambda t: OFF["o"]
SLIP = {"v": 0.80}
E.knob_auto_slip = lambda tks: SLIP["v"]
E._knob_nums = lambda keys, defaults, tickers=None: tuple(defaults)       # the 95% constant, no self-tuned value
H = {"label": "Combo 1", "need": [(("yes", T), "Lakers")], "pre_of": {T: 0.6}, "ch_of": {T: 0.5},
     "legs_left": [(0.3, True, 0)], "cost": 10, "p": 0.3, "pays": 20, "won_some": False, "left": 1}


def offer(x):
    return {"offer": x, "frac": 1.0, "rfq": "x", "contracts": 20, "at": NOW}


RH = {"v": True}


def inputs(whole, locked=14.0, h=None):
    OFF["o"] = offer(whole) if whole is not None else None
    HG["hg"] = dict(HG["hg"], locked=locked)
    return E._chooser_inputs_x(T, dict(h or H), NOW, False, RH["v"])


def sec_a():
    settings()
    E.CFG.pop(K, None)
    ok("A default is ON (switch False)", E.DEFAULTS.get(K) is False and E.hedge_share_on() is True)
    settings({K: True}); ok("A switch True = off", E.hedge_share_on() is False)
    settings({K: "true"}); ok("A switch 'true' = off", E.hedge_share_on() is False)
    settings({K: "false"}); ok("A switch 'false' = on", E.hedge_share_on() is True)
    settings({K: "garbage"}); ok("A junk value = off (old bar)", E.hedge_share_on() is False)
    settings("{not json"); ok("A unreadable settings = off (old bar)", E.hedge_share_on() is False and E.kill_allows(K) is None)
    settings("[1,2]"); ok("A settings that is not an object = off", E.hedge_share_on() is False)
    settings()
    ok("A in SHARED_KEYS", K in E.SHARED_KEYS)
    ok("A in the engine WATCHER_SYNCED", '"%s"' % K in ENG.split("WATCHER_SYNCED", 1)[1][:4000] or '"%s"' % K in ENG.split("WATCHER_SYNCED", 2)[2][:4000])
    W = open("wtest/combo_watcher.py", encoding="utf-8").read()
    ok("A in the watcher lists (SYNCED and the second list)", W.count('"%s"' % K) >= 2)
    js = open("wtest/spa/settings.js", encoding="utf-8").read()
    m = re.search(r"tgl\('%s'.*" % K, js)
    ok("A settings row exists, plain words, no dollar sign", m is not None and "$" not in m.group(0))
    ok("A the Settings page has the switch", 'switch("%s"' % K in ENG)
    ok("A the reader is the strict tri-state", 'kill_allows("%s") is True' % K in func_src("hedge_share_on"))


FULL = {"score": "fresh", "q": 0.3, "lam": 0.5, "cost_c": 50.0, "bid_c": 70.0, "slip": 0.8}


class Boom(dict):
    def get(self, *a):
        raise RuntimeError("x")


def sec_b():
    settings()
    ok("B all known + on = retired", E.hedge_share_retired(dict(FULL)) is True)
    for k in ("q", "lam", "cost_c", "bid_c", "slip"):
        ok("B %s missing = old bar" % k, E.hedge_share_retired(dict(FULL, **{k: None})) is False)
        ok("B %s junk = old bar" % k, E.hedge_share_retired(dict(FULL, **{k: float("nan")})) is False)
    ok("B stale or no score = old bar", E.hedge_share_retired(dict(FULL, score="no")) is False)
    ok("B not a dict = old bar", E.hedge_share_retired(None) is False and E.hedge_share_retired("x") is False)
    settings({K: True}); ok("B switch off = old bar", E.hedge_share_retired(dict(FULL)) is False)
    settings("{bad"); ok("B unreadable settings = old bar", E.hedge_share_retired(dict(FULL)) is False)
    settings()
    ok("B a practice (probe) price is not a real offer = old bar", E.hedge_share_retired(dict(FULL, bid_src="probe")) is False)

    ok("B an unexpected error = old bar (never raises)", E.hedge_share_retired(Boom(FULL)) is False)
    settings()


def sec_c():
    settings()
    # bar passes (locked 14 >= 95% of 14.5): the hedge is shown either way
    ok("C bar passes: shown with the switch on", inputs(14.5)["hedge_c"] is not None)
    settings({K: True}); ok("C bar passes: shown with the switch off", inputs(14.5)["hedge_c"] is not None)
    # bar fails (14 < 95% of 16)
    settings(); on = inputs(16.0)
    ok("C bar fails, evidence whole, on: the chooser is shown the hedge", on["hedge_c"] is not None and on["bid_c"] is not None)
    RH["v"] = False
    ok("C bar fails, ordinary caller (no retired_hedge): old bar, no hedge shown", inputs(16.0)["hedge_c"] is None)
    RH["v"] = True
    settings({K: True}); off = inputs(16.0)
    ok("C bar fails, switch off: no hedge shown (old bar)", off["hedge_c"] is None)
    settings(); SLIP["v"] = None
    ok("C bar fails, slip unknown: old bar keeps it out", inputs(16.0)["hedge_c"] is None)
    SLIP["v"] = 0.8
    ok("C bar fails, no chance known: old bar keeps it out", inputs(16.0, h=dict(H, p=None))["hedge_c"] is None)
    SC["sc"] = None
    ok("C bar fails, no fresh score: old bar keeps it out", inputs(16.0)["hedge_c"] is None)
    SC["sc"] = {"state": "in", "frac": 0.4, "detail": "Q3 7:12", "brk": False, "me": 95, "opp": 100, "wp": 0.5}
    ok("C no real offer: unchanged (shown both ways)", inputs(None)["hedge_c"] is not None)
    settings({K: True}); ok("C no real offer, switch off: unchanged", inputs(None)["hedge_c"] is not None)
    settings()
    # the floors are untouched by the switch
    ok("C hedge under what was paid stays out even when retired", inputs(16.0, locked=9.0)["hedge_c"] is None)
    CAP["v"] = 1.0
    ok("C hedge over the cap stays out even when retired", inputs(16.0, locked=14.0)["hedge_c"] is None)
    CAP["v"] = 5.0
    ok("C a hedge not covering the whole position stays out", (HG.__setitem__("hg", dict(HG["hg"], n=7)) or inputs(16.0)["hedge_c"] is None))
    HG["hg"] = dict(HG["hg"], n=20)
    E.CFG["auto_hedge"] = False
    ok("C auto-hedge setting off stays off even when retired", inputs(16.0)["hedge_c"] is None)
    E.CFG["auto_hedge"] = True


RET_TAIL = " or (retired_hedge and hedge_share_retired(inp)))"


def old_inputs():
    """_chooser_inputs exactly as it was before this change: the retire hook removed from the bar expression."""
    src = func_src("_chooser_inputs_x")
    assert src.count(RET_TAIL) == 1
    exec(src.replace(RET_TAIL, ")"), E.__dict__)
    return E._chooser_inputs_x


def sec_d():
    real = E._chooser_inputs_x
    old = old_inputs()
    E._chooser_inputs_x = real
    settings({K: True})
    n, same = 0, True
    for whole in (None, 5.0, 10.0, 14.0, 14.5, 14.7, 15.0, 16.0, 20.0):
        for locked in (6.0, 10.0, 11.0, 14.0, 20.0):
            for q in (None, 0.1, 0.3, 0.6):
                for slip in (None, 0.8):
                    SLIP["v"] = slip
                    h = dict(H, p=q)
                    OFF["o"] = offer(whole) if whole is not None else None
                    HG["hg"] = dict(HG["hg"], locked=locked)
                    a = real(T, dict(h), NOW)
                    b = old(T, dict(h), NOW)
                    n += 1
                    if a != b:
                        same = False
    SLIP["v"] = 0.8
    ok("D switch off: %d grid points identical to the original expression" % n, same and n > 100)
    # (review: structural) every caller except the hedge pick keeps the default: even with the switch ON the inputs equal the original, so a hedge that
    # cannot be placed can never make SELL, CUT or the live pick stand down
    settings()
    n2, same2 = 0, True
    for whole in (None, 5.0, 14.0, 14.5, 15.0, 16.0, 20.0):
        for locked in (6.0, 10.0, 14.0, 20.0):
            for q in (None, 0.1, 0.3, 0.6):
                for slip in (None, 0.8):
                    SLIP["v"] = slip
                    h = dict(H, p=q)
                    OFF["o"] = offer(whole) if whole is not None else None
                    HG["hg"] = dict(HG["hg"], locked=locked)
                    n2 += 1
                    if real(T, dict(h), NOW) != old(T, dict(h), NOW) or E._chooser_inputs(T, dict(h), NOW) != old(T, dict(h), NOW):
                        same2 = False
    SLIP["v"] = 0.8
    ok("D switch ON, default callers: %d grid points identical to the original (hedge cannot starve a sale)" % n2, same2 and n2 > 100)
    # the wrapper every other caller uses must pass retired_hedge=False: flipping it must fail here
    wm = mutated("_chooser_inputs", "return _chooser_inputs_x(t, h, now, probe_ok, False)", "return _chooser_inputs_x(t, h, now, probe_ok, True)")
    OFF["o"] = offer(16.0); HG["hg"] = dict(HG["hg"], locked=14.0)
    ok("D mutant: the wrapper passes retired_hedge=True -> caught", wm is not None and wm(T, dict(H), NOW)["hedge_c"] is not None and E._chooser_inputs(T, dict(H), NOW)["hedge_c"] is None)
    ok("D only the hedge pick asks for the retired hedge (one call site)", ENG.count("now, False, True)") == 1 and "_chooser_inputs_x(t, hh, now, False, True)" in func_src("chooser_hedge_pick"))
    settings()


def sec_e():
    settings()
    E.CHOOSER["edge_c"] = 5.0
    # hedge worth more than the (slip-haircut) sale and than holding: HEDGE
    SLIP["v"] = 0.70
    i = inputs(16.0, locked=14.0)
    d = E.combo_decide(i, {"edge_c": 5.0})
    ok("E hedge beats the sale and holding -> HEDGE", d["action"] == "HEDGE" and d["ev"]["HEDGE"] > d["ev"]["SELL"] and d["ev"]["HEDGE"] - d["ev"]["HOLD"] > 5.0, d)
    settings({K: True})
    i2 = inputs(16.0, locked=14.0)
    d2 = E.combo_decide(i2, {"edge_c": 5.0})
    ok("E same state with the switch off -> the old bar hides the hedge, it sells", d2["action"] != "HEDGE" and d2["ev"]["HEDGE"] is None, d2)
    settings()
    # a better sale still wins
    SLIP["v"] = 1.0
    i3 = inputs(16.0, locked=14.0)
    d3 = E.combo_decide(i3, {"edge_c": 5.0})
    ok("E sale better than the hedge -> SELL, not HEDGE", d3["action"] == "SELL", d3)
    # holding better than both: a likely winner is held
    SLIP["v"] = 0.70
    i4 = inputs(16.0, locked=14.0, h=dict(H, p=0.9))
    d4 = E.combo_decide(i4, {"edge_c": 5.0})
    ok("E a bet likely to win is held", d4["action"] == "HOLD", d4)
    SLIP["v"] = 0.8
    settings()


def sec_f():
    settings()
    m = mutated("hedge_share_on", 'return kill_allows("%s") is True' % K, "return True")
    settings({K: True})
    ok("F mutant: switch ignored -> caught", m is not None and m() is True and E.hedge_share_on() is False)
    m = mutated("hedge_share_on", 'return kill_allows("%s") is True' % K, 'return kill_allows("%s") is not False' % K)
    settings("{bad")
    ok("F mutant: unreadable treated as on -> caught", m is not None and m() is True and E.hedge_share_on() is False)
    settings()
    for k in ("q", "lam", "cost_c", "bid_c", "slip"):
        pass
    m = mutated("hedge_share_retired", 'for k in ("q", "lam", "cost_c", "bid_c", "slip"):', 'for k in ("q", "lam", "cost_c", "bid_c"):')
    ok("F mutant: slip not required -> caught", m is not None and m(dict(FULL, slip=None)) is True and E.hedge_share_retired(dict(FULL, slip=None)) is False)
    m = mutated("hedge_share_retired", 'inp.get("score") != "fresh"', 'False')
    ok("F mutant: score freshness not required -> caught", m is not None and m(dict(FULL, score="no")) is True and E.hedge_share_retired(dict(FULL, score="no")) is False)
    m = mutated("hedge_share_retired", "return hedge_share_on()", "return True")
    settings({K: True})
    ok("F mutant: retired ignores the switch -> caught", m is not None and m(dict(FULL)) is True and E.hedge_share_retired(dict(FULL)) is False)
    settings()
    m = mutated("hedge_share_retired", 'or inp.get("bid_src") == "probe"', "")
    ok("F mutant: probe price accepted -> caught", m is not None and m(dict(FULL, bid_src="probe")) is True and E.hedge_share_retired(dict(FULL, bid_src="probe")) is False)
    m = mutated("hedge_share_retired", "    except Exception:\n        return False", "    except Exception:\n        return True")
    ok("F mutant: error handler returns True -> caught", m is not None and m(Boom(FULL)) is True and E.hedge_share_retired(Boom(FULL)) is False)
    # the prefilter dropped unconditionally in _chooser_inputs
    real = E._chooser_inputs_x
    src = func_src("_chooser_inputs_x")
    old = "(whole is None or hedge_beats(hg, whole, tks)" + RET_TAIL
    assert src.count(old) == 1
    exec(src.replace(old, "True"), E.__dict__)
    mm = E._chooser_inputs_x
    E._chooser_inputs_x = real
    settings({K: True}); OFF["o"] = offer(16.0); HG["hg"] = dict(HG["hg"], locked=14.0)
    ok("F mutant: bar dropped for everyone -> caught (off must keep the bar)", mm(T, dict(H), NOW, False, True)["hedge_c"] is not None and real(T, dict(H), NOW, False, True)["hedge_c"] is None)
    exec(src.replace(old, "(whole is None or hedge_beats(hg, whole, tks))"), E.__dict__)
    mm = E._chooser_inputs_x
    E._chooser_inputs_x = real
    settings()
    ok("F mutant: retirement removed -> caught (on must show the hedge)", mm(T, dict(H), NOW, False, True)["hedge_c"] is None and real(T, dict(H), NOW, False, True)["hedge_c"] is not None)
    # (structural) a hedge offered to ordinary callers would let an unplaceable hedge stand a sale down
    settings(); OFF["o"] = offer(16.0); HG["hg"] = dict(HG["hg"], locked=14.0)
    exec(src.replace("(retired_hedge and hedge_share_retired(inp))", "hedge_share_retired(inp)"), E.__dict__)
    mm = E._chooser_inputs_x
    E._chooser_inputs_x = real
    ok("F mutant: retired hedge offered to every caller -> caught", mm(T, dict(H), NOW)["hedge_c"] is not None and real(T, dict(H), NOW)["hedge_c"] is None)
    exec(src.replace("retired_hedge=False):", "retired_hedge=True):"), E.__dict__)
    mm = E._chooser_inputs_x
    E._chooser_inputs_x = real
    ok("F mutant: retired_hedge defaults on -> caught", mm(T, dict(H), NOW)["hedge_c"] is not None and real(T, dict(H), NOW)["hedge_c"] is None)
    # the floor mutant: the cap check removed shows the floor test would catch it
    exec(src.replace("and hg[\"cost\"] <= hedge_cap_now()", ""), E.__dict__)
    mm = E._chooser_inputs_x
    E._chooser_inputs_x = real
    CAP["v"] = 1.0
    ok("F mutant: hedge cap dropped -> caught", mm(T, dict(H), NOW, False, True)["hedge_c"] is not None and real(T, dict(H), NOW, False, True)["hedge_c"] is None)
    CAP["v"] = 5.0
    settings()


for nm, fn in (("A", sec_a), ("B", sec_b), ("C", sec_c), ("D", sec_d), ("E", sec_e), ("F", sec_f)):
    section(nm, fn)
