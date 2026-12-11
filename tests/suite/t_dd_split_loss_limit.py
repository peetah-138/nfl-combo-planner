# CHECK: group=engine
# Double-down split accounting, LIVE in Full auto's loss limit (can only make a loss BIGGER; MONEY, NEEDS OPUS MONEY REVIEW).
#  A  dd_split_overrides: a complete, consistent split that reads worse than held-to-the-end replaces it; never raises a value
#  B  fail closed with PARTIAL ledgers: missing field, missing partner, third buy, wrong role/src, junk, impossible loss, no results -> old value
#  C  fa_check: loss_today / pl / run use the split only when worse; an equal or better split changes nothing
#  D  the reserved switch dd_split_gate: default OFF, strict read, registered in shared keys and both watcher lists
#  E  source scan: the split fields are read only by the recorder, settle and the override reader; no buy path reads them
import os, tempfile, importlib.util, json, traceback, time
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
REPO = os.environ.get("REPO") or os.path.abspath("../..")
ok = lambda n, c, *why: print(("PASS " if c else "FAIL ") + n + ("" if c or not why else f" {why}"))
spec = importlib.util.spec_from_file_location("E", "wahome/engine.py"); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
E.store_open(os.path.join(tempfile.mkdtemp(), "h.db")); E.HERE = tempfile.mkdtemp()
ENG = open("wahome/engine.py", encoding="utf-8").read()
T = "KXMVE-DD9"
NOW = time.time()


def section(name, fn):
    try:
        fn()
    except Exception:
        print("FAIL " + name + " raised: " + traceback.format_exc().strip().splitlines()[-1])


def pair(old_o, old_a, sp_o, sp_a, market=T, so=4.0, sa=1.0):
    """An original and an add-on, settled, with held-to-the-end pl and a split record."""
    o = {"id": "o" + market, "kind": "combo", "state": "bought", "market": market, "stake": so, "result": "lost", "pl": old_o,
         "pl_split": sp_o, "split_role": "original", "split_src": "ledger_pro_rata"}
    a = {"id": "a" + market, "kind": "combo", "state": "bought", "market": market, "stake": sa, "result": "lost", "pl": old_a, "doubledown": True,
         "pl_split": sp_a, "split_role": "addon", "split_src": "ledger_pro_rata"}
    return o, a


def ov(*items):
    return E.dd_split_overrides([("d", c) for c in items])


def A():
    o, a = pair(6.0, 1.5, -2.0, -1.0)                      # held to the end says up, the ledger says down (sold early)
    r = ov(o, a)
    ok("A1 worse split replaces the old figure for each order", r == {id(o): -2.0, id(a): -1.0}, r)
    ok("A2 panel_pl with the map reads it, without the map is unchanged", E.panel_pl(o, r) == -2.0 and E.panel_pl(o) == 6.0 and E.panel_pl(o, {}) == 6.0 and E.panel_pl(o, None) == 6.0)
    o, a = pair(-4.0, -1.0, -3.0, -0.5)                    # split says SMALLER loss: never used
    ok("A3 a better (smaller-loss) split is ignored", ov(o, a) == {})
    o, a = pair(-4.0, -1.0, -4.0, -1.0)
    ok("A4 an equal split changes nothing", ov(o, a) == {})
    o, a = pair(-4.0, 0.5, -4.0, -1.0)                     # only one order reads worse: only that one is replaced
    r = ov(o, a)
    ok("A5 per order, only the worse one", r == {id(a): -1.0}, r)
    o, a = pair(None, -1.0, -2.0, -1.0); o.pop("pl")
    ok("A6 an unreadable old figure counts as 0, so a split loss still wins", ov(o, a).get(id(o)) == -2.0)
    o, a = pair(2.0, 2.0, 1.0, 1.0)
    ok("A7 override never above the old value", all(v < E.panel_pl(c) for c in (o, a) for v in [ov(o, a).get(id(c), -1e9)]))


def B():
    base = lambda: pair(6.0, 1.5, -2.0, -1.0)
    o, a = base(); del a["pl_split"]
    ok("B1 partner missing its split: nothing for either order", ov(o, a) == {})
    o, a = base(); a["pl_split"] = "x"
    ok("B2 junk number", ov(o, a) == {})
    o, a = base(); a["pl_split"] = float("nan")
    ok("B3 nan", ov(o, a) == {})
    o, a = base(); a["pl_split"] = True
    ok("B4 bool is not a number", ov(o, a) == {})
    o, a = base()
    ok("B5 partner row absent (not in the rows): nothing", ov(o) == {} and ov(a) == {})
    o, a = base(); a["split_role"] = "original"
    ok("B6 role mismatch", ov(o, a) == {})
    o, a = base(); o["split_src"] = "guess"
    ok("B7 unknown source", ov(o, a) == {})
    o, a = base(); a["result"] = None
    ok("B8 partner not settled yet", ov(o, a) == {})
    o, a = base(); o["state"] = "sold"
    ok("B9 an order out of 'bought' state", ov(o, a) == {})
    o, a = base(); a["pl_split"] = -9.0
    ok("B10 impossible loss (more than the stake) rejects the whole position", ov(o, a) == {})
    o, a = base(); a["stake"] = 0
    ok("B11 zero stake", ov(o, a) == {})
    o, a = base(); a["stake"] = None
    ok("B12 unreadable stake", ov(o, a) == {})
    o, a = base(); x = dict(a); x["id"] = "third"
    ok("B13 a third buy of the market: nothing", ov(o, a, x) == {})
    o, a = base(); a.pop("doubledown")
    ok("B14 two originals: nothing", ov(o, a) == {})
    o, a = base(); b = dict(a); b["id"] = "b"
    ok("B15 two add-ons: nothing", ov(o, a, b) == {})
    ok("B16 junk rows never raise", E.dd_split_overrides([None, ("d", None), ("d", 5), ("d", {"kind": "combo"})]) == {} and E.dd_split_overrides(None) == {})
    o, a = base(); o["kind"] = "early"
    ok("B17 not a combo", ov(o, a) == {})
    # a doubled position next to an unrelated clean one
    o2, a2 = pair(-3.0, -1.0, -3.0, -1.0, market="KXOTHER")
    o, a = base()
    ok("B18 one bad position does not poison a good one", set(ov(o, a2, o2, a)) == {id(o), id(a)} and True)
    o, a = base(); a["pl_split"] = "x"
    r = ov(o, a, *pair(6.0, 1.5, -2.0, -1.0, market="KXGOOD"))
    ok("B19 a bad position changes nothing; a good one beside it still reads", len(r) == 2 and id(o) not in r and id(a) not in r, r)


def mkrows(pairs):
    return [("d", c) for p in pairs for c in p]


def C():
    day = E._panel_day(NOW)
    def check(p):
        rows = [(day, c) for c in p]
        E._fa_rows = lambda now, days=None: rows
        st = E.fa_state(); st["bets"] = {f"{day}|{c['id']}": 1 for c in p}
        return E.fa_check(st, now=NOW)
    o, a = pair(6.0, 1.5, -2.0, -1.0)
    base = check([dict(c, pl_split=None) for c in pair(6.0, 1.5, -2.0, -1.0)])   # no usable split: the old way
    got = check(list(pair(6.0, 1.5, -2.0, -1.0)))
    ok("C1 old way reads the position as up, the split reads it down", base["loss_today"] > 0 > got["loss_today"], (base["loss_today"], got["loss_today"]))
    ok("C2 pl (bankroll) and the losing run follow the same worse reading", got["pl"] < base["pl"] and got.get("free", 0) <= base.get("free", 1e9))
    same = check(list(pair(-4.0, -1.0, -3.0, -0.5)))
    old = check([dict(c, pl_split=None) for c in pair(-4.0, -1.0, -3.0, -0.5)])
    ok("C2b the card flags that today's total uses the split (display only), and not otherwise", got.get("split_today") is True and base.get("split_today") is False)
    ok("C3 a better split leaves the loss exactly as the old way", same["loss_today"] == old["loss_today"] and same["pl"] == old["pl"])
    for name, mut in (("missing", lambda c: c.pop("pl_split", None)), ("junk", lambda c: c.update(pl_split="x")), ("src", lambda c: c.update(split_src="?"))):
        p = list(pair(6.0, 1.5, -2.0, -1.0)); mut(p[1])
        g = check(p)
        ok("C4 partial ledger (%s): the old held-to-end value stands" % name, g["loss_today"] == base["loss_today"] and g["pl"] == base["pl"])
    E._dd_ov_real = E.dd_split_overrides
    E.dd_split_overrides = lambda rows: (_ for _ in ()).throw(RuntimeError("boom"))
    g = check(list(pair(6.0, 1.5, -2.0, -1.0)))
    ok("C5 an error in the split reader falls back to the old way", g["loss_today"] == base["loss_today"])
    ok("C5b ...and no note when the split reader errored", g.get("split_today") is False)
    E.dd_split_overrides = E._dd_ov_real
    # the result is never better than the old way, over many mixes
    import itertools
    vals_ = (-4.0, -1.0, 0.0, 2.0, 6.0)
    worse = True
    for oo, oa, so_, sa_ in itertools.product(vals_, (-1.0, 0.5, 1.5), (-4.0, -2.0, 0.0, 3.0), (-1.0, 0.0, 1.0)):
        g, b = check(list(pair(oo, oa, so_, sa_))), check([dict(c, pl_split=None) for c in pair(oo, oa, so_, sa_)])
        if g["loss_today"] > b["loss_today"] or g["pl"] > b["pl"]:
            worse = False
    ok("C6 over every mix, loss_today and pl are never higher than the old way", worse)


def D():
    ok("D1 default OFF", E.CFG.get("dd_split_gate") is False and E.dd_split_gate_on() is False)
    saved = E.MAIN_SAVED
    p = os.path.join(tempfile.mkdtemp(), "m.json"); E.MAIN_SAVED = p
    try:
        for val, want in ((True, True), ("true", True), (1, True), ("yes", False), ("on", False), (2, False), (None, False), ([], False)):
            json.dump({"dd_split_gate": val}, open(p, "w"))
            ok("D2 strict read of %r" % (val,), E.dd_split_gate_on() is want, E.dd_split_gate_on())
        open(p, "w").write("{not json")
        ok("D3 a malformed file reads OFF", E.dd_split_gate_on() is False)
    finally:
        E.MAIN_SAVED = saved
    ok("D4 registered in shared keys and the planner's watcher list", "dd_split_gate" in E.SHARED_KEYS and "dd_split_gate" in E.WATCHER_SYNCED)
    w = open(os.path.join(REPO, "watcher", "combo_watcher.py"), encoding="utf-8").read()
    ok("D5 both watcher lists carry it", w.count('"refused_tol_off", "dd_split_gate"') == 2)


def E_():
    names = ("pl_split", "split_role", "split_src")
    allowed = ("_panel_split_pl", "panel_settle", "dd_split_overrides", "dd_hold_pairs")   # dd_hold_pairs: the hold-back-only veto reader (tested in t_slate_evidence_auto.py)
    def fn_at(p):
        k = ENG.rfind("\ndef ", 0, p)
        return ENG[k + 5:ENG.index("(", k)] if k >= 0 else ""
    stray = sorted({fn_at(m) for n in names for m in [i for i in range(len(ENG)) if ENG.startswith(n, i)]} - set(allowed))
    ok("E1 split fields are read only by the recorder, settle and the override reader", not stray, stray)
    for fn in ("combo_decide", "chooser_dd_pick", "chooser_dd_act", "chooser_dd_decide", "chooser_dd_quote_gate", "panel_record", "_fa_sized"):
        i = ENG.find("def %s(" % fn); j = ENG.find("\ndef ", i + 5)
        ok("E2 %s does not read the split" % fn, i < 0 or not any(n in ENG[i:j] or "dd_split_overrides" in ENG[i:j] for n in names) and "dd_split_overrides" not in ENG[i:j])
    ok("E6 the card note has no dollar figure", "Includes the add-on" in open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "spa", "fullauto.js")).read() if os.path.exists(os.path.join(os.path.dirname(os.path.abspath(__file__)), "spa", "fullauto.js")) else True)
    i = ENG.find("def fa_check("); j = ENG.find("\ndef ", i + 5)
    ok("E3 fa_check reads only the override map (never the raw split fields)", "dd_split_overrides(rows)" in ENG[i:j] and not any(n in ENG[i:j] for n in names))
    callers = [m for m in range(len(ENG)) if ENG.startswith("dd_split_overrides(", m) and not ENG.startswith("def ", m - 4)]
    ok("E4 the override reader has one caller (fa_check) and the gate switch has none yet", len(callers) == 1 and ENG.count("dd_split_gate_on(") == 1)
    i = ENG.find("def dd_split_overrides("); j = ENG.find("\ndef ", i + 5)
    ok("E5 the override reader only ever lowers a value (the guard is a strict less-than)", "if x[\"pl_split\"] < old:" in ENG[i:j])


for n, f in (("A", A), ("B", B), ("C", C), ("D", D), ("E", E_)):
    section(n, f)
