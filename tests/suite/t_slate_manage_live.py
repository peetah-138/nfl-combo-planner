# CHECK: group=engine
# Slate PR 4b: `slate_manage_live`, the conservative live reading of slate-aware managing. It can only HOLD BACK a chooser action on a held slate piece.
#  A  switch off (default) = every answer True, `_chooser_allowed` byte-identical to before
#  B  switch on: a non-slate bet is untouched; a slate piece needs the slate record to read QUALIFIES for that league AND action
#  C  fail closed: stale refresh, busy allocator lock, unreadable switch, junk verdicts all hold the piece back
#  D  it never adds an action: with the chooser's own gate failing, a QUALIFIES slate record changes nothing
#  E  refresh copies verdicts from `slate_manage_gate_all` and fails stale; switch off = no read
#  F  the two double-down paths and `_chooser_allowed` call it; default and registration
import os, importlib.util, tempfile, traceback
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
ok = lambda n, c, *why: print(("PASS " if c else "FAIL ") + n + ("" if c or not why else f" {why}"))


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    m.store_open(os.path.join(tempfile.mkdtemp(), "h.db")); m.HERE = tempfile.mkdtemp()
    return m


E = load("wahome/engine.py", "E")
ENG = open("wahome/engine.py", encoding="utf-8").read()
NOW = 1_800_000_000.0


def section(name, fn):
    try:
        fn()
    except Exception:
        print("FAIL " + name + " raised: " + traceback.format_exc().strip().splitlines()[-1])


def reset(on=True):
    E.CFG.update(slate_manage_live_off=not on)
    E.MAIN_SAVED = os.path.join(tempfile.mkdtemp(), "none.json")      # no settings file: the CFG value decides
    E.SML.update(memo={}, at=NOW, v={("nfl", "SELL"): "QUALIFIES", ("nfl", "CUT"): "COLLECTING"}, held={}, noted=0.0,
                 h={("nfl", "CUT"): 1.0, ("*", "SELL"): 1.0, ("*", "CUT"): 1.0, ("*", "HEDGE"): 1.0, ("*", "DOUBLE_DOWN"): 1.0})   # 1.0 = hold the whole share back, deterministic here
    E.SALLOC["buf"].clear()
    E.MINE["hold"] = {"CT1": {"need": [(("yes", "LEG1"), ""), (("yes", "LEG2"), "")]}}
    E.SALLOC["buf"][("w", "nfl", "k1")] = {"league": "nfl", "bet_type": "small", "tickers": "LEG2 LEG1", "bought": 1, "ts": NOW}


def A():
    reset(False)
    ok("A1 kill switch default is False (evidence-driven)", load("wahome/engine.py", "E2").CFG.get("slate_manage_live_off") is False)
    ok("A2 killed: a slate piece and an unqualified action are both allowed", E.sml_ok("CT1", "nfl", "CUT", NOW) is True and E.sml_ok("CT1", "nfl", "HEDGE", NOW) is True)
    ok("A3 killed: nothing is counted", E.SML["held"] == {})


def B():
    reset()
    ok("B1 non-slate bet allowed", E.sml_ok("OTHER", "nfl", "CUT", NOW) is True)
    ok("B2 slate piece, QUALIFIES for SELL: allowed", E.sml_ok("CT1", "nfl", "SELL", NOW) is True)
    ok("B3 slate piece, COLLECTING for CUT: held back", E.sml_ok("CT1", "nfl", "CUT", NOW) is False)
    ok("B4 slate piece, no verdict for HEDGE/DOUBLE_DOWN, share 100%: held back", E.sml_ok("CT1", "nfl", "HEDGE", NOW) is False and E.sml_ok("CT1", "nfl", "DOUBLE_DOWN", NOW) is False)
    ok("B5 another league is not borrowed", E.sml_ok("CT1", "nba", "SELL", NOW) is False)
    ok("B6 held-back counts are kept by action", E.SML["held"].get("CUT") == 1 and E.SML["held"].get("HEDGE") == 1)
    E.SALLOC["buf"][("w", "nfl", "k1")]["bought"] = 0; E.SML["memo"].clear()
    ok("B7 a piece that is not bought is not a slate piece here", E.sml_ok("CT1", "nfl", "CUT", NOW) is True)


def C():
    reset()
    E.SML["at"] = NOW - 7 * 3600
    ok("C1 stale refresh holds a slate piece back", E.sml_ok("CT1", "nfl", "SELL", NOW) is False)
    ok("C2 a stale refresh does not touch a non-slate bet", E.sml_ok("OTHER", "nfl", "SELL", NOW) is True)
    reset(); E.SML["v"] = {("nfl", "SELL"): "qualifies"}
    ok("C3 a junk verdict holds back", E.sml_ok("CT1", "nfl", "SELL", NOW) is False)
    reset(); E._SALLOCK.acquire()
    try:
        ok("C4 busy allocator lock holds back (never waits)", E.sml_ok("CT1", "nfl", "SELL", NOW) is False)
        ok("C4b busy lock holds back even a non-slate bet this once (cannot tell)", E.sml_ok("OTHER", "nfl", "SELL", NOW) is False)
    finally:
        E._SALLOCK.release()
    reset(); bad = os.path.join(tempfile.mkdtemp(), "s.json"); open(bad, "w").write("[1, 2]"); E.MAIN_SAVED = bad
    ok("C5 unreadable settings hold back", E.sml_ok("CT1", "nfl", "SELL", NOW) is False)
    reset(); E.SML["v"] = None
    ok("C6 a broken verdict table holds back, never raises", E.sml_ok("CT1", "nfl", "SELL", NOW) is False)
    reset()
    ok("C7 a non-string league holds back", E.sml_ok("CT1", None, "SELL", NOW) is False)


def D():
    reset()
    E.chooser_live_gate = lambda *a, **k: (False, "still learning")
    E.chooser_graduated_on = lambda: False
    ok("D1 chooser gate failing + slate QUALIFIES: still not allowed", E._chooser_allowed("CT1", "nfl", NOW, "SELL") == (False, ""))
    E.chooser_live_gate = lambda *a, **k: (True, "passed")
    ok("D2 both pass: allowed", E._chooser_allowed("CT1", "nfl", NOW, "SELL") == (True, "gate"))
    ok("D3 slate says no: held back even when the chooser gate passes", E._chooser_allowed("CT1", "nfl", NOW, "CUT") == (False, ""))
    reset(False)
    ok("D4 switch off: the chooser gate alone decides", E._chooser_allowed("CT1", "nfl", NOW, "CUT") == (True, "gate"))


def Ee():
    reset(); E.SML.update(at=0.0, v={})
    E.slate_manage_gate_all = lambda now=None: {("nfl", "SELL"): {"verdict": "QUALIFIES"}, ("nfl", "CUT"): {"verdict": "FAILS"}}
    E.console_note = lambda *a, **k: None
    E.sml_refresh(NOW)
    ok("E1 refresh copies verdicts", E.SML["v"] == {("nfl", "SELL"): "QUALIFIES", ("nfl", "CUT"): "FAILS"} and E.SML["at"] == NOW)
    E.slate_manage_gate_all = lambda now=None: 1 / 0
    E.sml_refresh(NOW + 700)
    ok("E2 a failing read raises nothing and leaves the copy to go stale", E.SML["at"] == NOW)
    reset(False); E.SML.update(at=0.0, v={}); E.slate_manage_gate_all = lambda now=None: (_ for _ in ()).throw(AssertionError("read"))
    E.sml_refresh(NOW)
    ok("E3 switch off: no read, nothing copied", E.SML["at"] == 0.0)
    reset(); E.SML["at"] = NOW; E.slate_manage_gate_all = lambda now=None: (_ for _ in ()).throw(AssertionError("read"))
    E.sml_refresh(NOW + 60)
    ok("E4 refresh is throttled to every 10 minutes", E.SML["at"] == NOW)


def F():
    for fn, n in (("_chooser_allowed", 1), ("chooser_dd_pick", 1), ("chooser_dd_act", 1)):
        i = ENG.find("\ndef %s(" % fn); j = ENG.find("\n\n\n", i) if i >= 0 else -1
        ok("F %s calls sml_ok" % fn, i >= 0 and ENG[i:j].count("sml_ok(") == n)
    ok("F4 registered in the shared keys and the watcher's lists", ENG.count('"hold_veto_live", "slate_manage_live"') == 2)
    w = open(os.path.join(os.environ.get("REPO") or os.path.abspath("../.."), "watcher", "combo_watcher.py"), encoding="utf-8").read()
    ok("F5 watcher lists carry the key", w.count('"hold_veto_live", "slate_manage_live"') == 2)
    i = ENG.index("# ---- slate PR 4b"); j = ENG.index("# ---- hold-veto PR 1")
    blk = ENG[i:j]
    ok("F6 the block has no database, network, sleep or table name", all(w_ not in blk for w_ in ("store_x", "store_rows", "requests.", "urllib", "sleep(", "slate_manage_shadow", "kalshi_req")))
    ok("F7 the block can only return False more often: no order, no size, no buy", all(w_ not in blk for w_ in ("place_order", "create_order", "buy_", "sell_", "rfq")))


def G():
    reset()
    first = E.sml_ok("CT1", "nfl", "SELL", NOW)
    E._SALLOCK.acquire()
    try:
        second = E.sml_ok("CT1", "nfl", "SELL", NOW + 1)
    finally:
        E._SALLOCK.release()
    ok("G1 regression: the allocator lock busy at the second call (same pass) cannot flip an allowed answer, so a silenced rule is never left without a seller", first is True and second is True, first, second)
    reset(); E._SALLOCK.acquire()
    try:
        ok("G2 a busy first call is still held back and is not remembered", E.sml_ok("CT1", "nfl", "SELL", NOW) is False and ("CT1", "nfl", "SELL") not in E.SML["memo"])
    finally:
        E._SALLOCK.release()
    ok("G3 once the lock is free the answer is computed again", E.sml_ok("CT1", "nfl", "SELL", NOW + 1) is True)
    reset(); a = E.sml_ok("CT1", "nfl", "CUT", NOW)
    ok("G4 a held-back answer is also consistent within the pass, and expires", a is False and E.sml_ok("CT1", "nfl", "CUT", NOW + 5) is False)
    E.SML["v"][("nfl", "CUT")] = "QUALIFIES"
    ok("G5 after the memo window the new verdict is read", E.sml_ok("CT1", "nfl", "CUT", NOW + 40) is True)

    # H the memo does not outlive the switch
    reset(); E.sml_ok("CT1", "nfl", "CUT", NOW)
    ok("H1 on: a held-back answer is remembered", ("CT1", "nfl", "CUT") in E.SML["memo"] and E.SML["memo"][("CT1", "nfl", "CUT")][1] is False)
    E.CFG.update(slate_manage_live_off=True)
    ok("H2 killed: answers True at once and the memo is cleared", E.sml_ok("CT1", "nfl", "CUT", NOW + 1) is True and E.SML["memo"] == {})
    E.CFG.update(slate_manage_live_off=False)
    ok("H3 switched back on: the stale 'held back' is not replayed, the verdict is read afresh", (E.SML["v"].update({("nfl", "CUT"): "QUALIFIES"}) or True) and E.sml_ok("CT1", "nfl", "CUT", NOW + 2) is True)


for n, f in (("G", G), ("A", A), ("B", B), ("C", C), ("D", D), ("E", Ee), ("F", F)):
    section(n, f)
