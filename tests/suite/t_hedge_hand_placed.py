# CHECK: group=engine
# Hand-placed combos and the old auto-hedge's Full auto room (#1146 note). While Full auto is ON the old auto-hedge must fit Full auto's room, EXCEPT on a combo
# PROVABLY hand-placed (a real panel bet, no Full auto bet or swap on its market, a readable non-empty Full auto ledger). Everything else still has to fit (fail closed).
# Run on the real engine (all PASS) and on copies with one guard removed (the matching case must FAIL). Nothing is sent; no dollar text.
import os, json, time, tempfile, importlib.util
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
NOW = time.time()
SRC = open("wahome/engine.py", encoding="utf-8").read()


def load(src, tag):
    path = os.path.join(tempfile.mkdtemp(), "engine_%s.py" % tag)
    open(path, "w", encoding="utf-8").write(src)
    spec = importlib.util.spec_from_file_location("E_" + tag, path); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
    E.store_open(os.path.join(tempfile.mkdtemp(), "h.db")); E.HERE = tempfile.mkdtemp()
    E.SELL_LOG = os.path.join(E.HERE, "sells.jsonl")
    E.fetch_account = lambda **k: ([], 300.0, None)
    E.can_trade = lambda: True
    E.TRADING_PAUSED = None
    return E


def battery(E):
    R = {}
    day = E._panel_day(NOW)
    E._panel_table()

    def combo(i, m, **kw):
        return dict({"id": i, "kind": "combo", "state": "bought", "market": m, "legs": [{"ticker": "X"}], "bought_at": NOW}, **kw)

    def seed(items, ledger, on=True, cap=100):
        E.store_x("delete from panel", ())
        E.store_x("insert into panel(day, mode, ts, status, body) values(?,?,?,?,?)", (day, "real", NOW, "approved", json.dumps({"at": NOW, "items": items})))
        for p in (E._fa_path(), E.SELL_LOG):
            try:
                os.remove(p)
            except OSError:
                pass
        E._FA_HEDGE_SPEND.update(key=None, val=0.0, bad=False)
        E.panel_record = lambda: {"paper": {"ready": True, "bets": 60, "pl": 40.0, "days": 20, "days_up": 14, "clv": 0.01}, "real": {}}
        E.fa_set(on, limits={"cap": cap, "max_open": 30, "day_loss": 100})
        if ledger is not None:
            st = json.load(open(E._fa_path()))
            st["bets"] = {f"{day}|{k}": {"at": NOW} for k in ledger}
            open(E._fa_path(), "w").write(json.dumps(st))

    HAND, FA = "KXMVE-HAND", "KXMVE-FA"
    two = [combo("h", HAND), combo("f", FA)]
    seed(two, ["f"])
    R["room: over the room, a hand-placed combo is allowed"] = E.old_hedge_room_ok(150.0, ticker=HAND)[0] is True
    R["room: over the room, a Full auto combo is held back"] = E.old_hedge_room_ok(150.0, ticker=FA)[0] is False
    R["room: no ticker given: held back (as before)"] = E.old_hedge_room_ok(150.0)[0] is False
    R["room: an unknown ticker (no panel bet): held back"] = E.old_hedge_room_ok(150.0, ticker="KXMVE-NOPE")[0] is False
    R["room: a hedge that fits is still allowed for a Full auto combo"] = E.old_hedge_room_ok(20.0, ticker=FA)[0] is True
    seed([combo("f", FA), combo("s", "KXMVE-SW", swap_of="f")], ["f"])
    R["room: a swap of a Full auto bet is Full auto's: held back"] = E.old_hedge_room_ok(150.0, ticker="KXMVE-SW")[0] is False
    seed([combo("f", FA), combo("h", FA)], ["f"])
    R["room: a market bought both ways is Full auto's: held back"] = E.old_hedge_room_ok(150.0, ticker=FA)[0] is False
    seed(two, None)
    R["room: no Full auto ledger: nothing can be told apart, held back"] = E.old_hedge_room_ok(150.0, ticker=HAND)[0] is False
    seed(two, [])
    R["room: an empty Full auto ledger: held back"] = E.old_hedge_room_ok(150.0, ticker=HAND)[0] is False
    seed(two, ["f"])
    real = E._ap_fa_tickers
    E._ap_fa_tickers = lambda now: None
    R["room: Full auto's bets unreadable: held back"] = E.old_hedge_room_ok(150.0, ticker=HAND)[0] is False
    E._ap_fa_tickers = real
    real_rows = E._fa_rows
    n_ = [0]

    def flaky(*a, **k):                                  # the Full auto read works, the second panel read fails
        n_[0] += 1
        if n_[0] > 1:
            raise RuntimeError("x")
        return real_rows(*a, **k)
    E._fa_rows = flaky
    R["room: the panel unreadable: held back"] = E.old_hedge_room_ok(150.0, ticker=HAND)[0] is False
    E._fa_rows = real_rows
    seed(two, ["f"], on=False)
    R["room: Full auto off: unchanged, allowed"] = E.old_hedge_room_ok(150.0, ticker=FA)[0] is True
    # the hand-placed exemption never lifts the hedge cap: the cap check in auto_sell_now stays (source still holds it before the room check)
    i_cap, i_room = SRC.find('if hg["cost"] > cap_:'), SRC.find('old_hedge_room_ok(hg["cost"], ticker=t)')
    R["cap: the hedge cap is still checked before the room"] = 0 < i_cap < i_room
    return R


base = battery(load(SRC, "base"))
for name, passed in base.items():
    print(("PASS " if passed else "FAIL ") + name)

MUTANTS = [
    ("exempts every combo", 'if ticker and _hedge_hand_placed(ticker):', 'if True:', "room: over the room, a Full auto combo is held back"),
    ("never exempts", 'if ticker and _hedge_hand_placed(ticker):', 'if False:', "room: over the room, a hand-placed combo is allowed"),
    ("ignores the ledger being empty", 'if not fa_state().get("bets"):', 'if False:', "room: an empty Full auto ledger: held back"),
    ("unreadable Full auto bets exempt", 'if not isinstance(mine, set) or ticker in mine:', 'if ticker in (mine or ()):', "room: Full auto's bets unreadable: held back"),
    ("a Full auto ticker is exempt", 'or ticker in mine:', 'or False:', "room: over the room, a Full auto combo is held back"),
    ("unknown ticker exempt", 'return ticker in {_panel_ticker(c) for _, c in _fa_rows(now)}', 'return True', "room: an unknown ticker (no panel bet): held back"),
    ("a read error exempts", 'except Exception:\n        return False\n\n\ndef old_hedge_room_ok', 'except Exception:\n        return True\n\n\ndef old_hedge_room_ok', "room: the panel unreadable: held back"),
    ("auto_sell_now does not pass the ticker", 'old_hedge_room_ok(hg["cost"], ticker=t)\n                if not _rm_ok:                            # (hedge budget)', 'old_hedge_room_ok(hg["cost"])\n                if not _rm_ok:                            # (hedge budget)', None),
]
for tag, a, b, case in MUTANTS:
    assert SRC.count(a) == 1, tag
    if case is None:
        print(("PASS " if SRC.replace(a, b) != SRC else "FAIL ") + "mutant applies: " + tag)
        continue
    res = battery(load(SRC.replace(a, b), "m"))
    ok_ = case in res and res[case] is False and base.get(case) is True
    print(("PASS " if ok_ else "FAIL ") + "mutant killed: " + tag)
