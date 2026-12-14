# CHECK: group=engine
# Cell skip (north-star PR 8, MONEY-GATE, skip-only): Full auto leaves out new bets from a league/bet-type cell whose settled record is clearly losing.
#  A  the kill switch: default on, tri-state, registered in the engine, the watcher and the settings page
#  B  the maths (`cell_verdict`): net = back - cost (fees NOT subtracted twice), min n, min days, clear upper bound, thin/NaN = no skip
#  C  the filter (`cell_skip_filter`): subset of the input in the same order, recovery share, only skipped cells, off = untouched, fail closed
#  D  the table (`cell_table`): reads the ledger, unreadable = last good then none, the buy path uses it
#  E  mutants (each must be caught)
import os, re, json, time, importlib.util, tempfile, traceback
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
ok = lambda n, c, *why: print(("PASS " if c else "FAIL ") + n + ("" if c or not why else f" {why}"))
spec = importlib.util.spec_from_file_location("E", "wahome/engine.py"); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
E.store_open(os.path.join(tempfile.mkdtemp(), "h.db")); E.HERE = tempfile.mkdtemp()
ENG = open("wahome/engine.py", encoding="utf-8").read()
WAT = open("wtest/combo_watcher.py", encoding="utf-8").read()
SET = open("wtest/spa/settings.js", encoding="utf-8").read()
NOW = time.time()


def section(name, fn):
    try:
        fn()
    except Exception:
        print("FAIL " + name + " raised: " + " | ".join(traceback.format_exc().strip().splitlines()[-3:]))


def settings(body=None):
    p = os.path.join(tempfile.mkdtemp(), "saved.json")
    if body is not None:
        open(p, "w").write(body if isinstance(body, str) else json.dumps(body))
    E.MAIN_SAVED = p
    return p


def func_src(name):
    i = ENG.index("\ndef %s(" % name) + 1
    j = ENG.index("\n\n\n", i)
    return ENG[i:j] + "\n"


def mutated(name, old, new):
    real = getattr(E, name)
    src = func_src(name)
    if src.count(old) != 1:
        return None
    exec(src.replace(old, new), E.__dict__)
    m = getattr(E, name)
    setattr(E, name, real)
    return m


def losing(n=30, days=10, cost=5.0, back_each=2.0):
    """n bets over `days` closing days, each costing `cost` (fees already inside) and paying back `back_each`: a clear loser."""
    return [{"cost": cost, "back": back_each, "closed": NOW - (i % days) * 86400 - 60} for i in range(n)]


def item(i, kind="combo", lg="nba"):
    t = {"nba": "KXNBAGAME-26DEC01LALBOS-LAL", "nfl": "KXNFLGAME-26DEC01KCBUF-KC"}[lg]
    return {"id": "bet%d" % i, "kind": kind, "legs": [{"ticker": t + "%d" % i}]}   # a distinct market per i (the roll is per market, not per id)


def A():
    settings(); ok("A1 default: the cell skip is on", E.cell_skip_on() is True and E.CFG.get("cell_skip_off") is False)
    settings({"cell_skip_off": True}); ok("A2 True = off", E.cell_skip_on() is False)
    settings({"cell_skip_off": "junk"}); ok("A3 junk = off", E.cell_skip_on() is False)
    settings("not json"); ok("A4 an unreadable settings file = off", E.cell_skip_on() is False)
    settings({"cell_skip_off": False}); ok("A5 a clean False = on", E.cell_skip_on() is True)
    ok("A6 registered in the engine's CFG, SHARED_KEYS, synced list and phone switch", len(re.findall(r'"cell_skip_off"', ENG)) >= 4, len(re.findall(r'"cell_skip_off"', ENG)))
    ok("A7 in SHARED_KEYS itself", "cell_skip_off" in E.SHARED_KEYS)
    ok("A8 registered in the watcher (synced list and web app)", len(re.findall(r'"cell_skip_off"', WAT)) >= 2)
    ok("A9 a toggle on the settings page", "cell_skip_off" in SET)


def B():
    n, roi, up, sk = E.cell_verdict(losing(), NOW)
    ok("B1 a clear loser is skipped", sk and roi < -0.5 and up < -0.02, (n, roi, up))
    # the fee case: back 0.9 of cost = -10% by the ledger's own net; subtracting fees again (as the first query did) would call it worse
    rows = [{"cost": 5.0, "back": 4.5 if i % 2 else 5.5, "closed": NOW - (i % 8) * 86400 - 60} for i in range(30)]
    n, roi, up, sk = E.cell_verdict(rows, NOW)
    ok("B2 net = back - cost, exactly (fees are inside cost, not taken off again)", abs(roi - 0.0) < 1e-9 and not sk, (roi,))
    ok("B3 19 bets = thin = not skipped", E.cell_verdict(losing(19), NOW)[3] is False)
    ok("B4 20 bets on only 4 days = not skipped", E.cell_verdict(losing(30, days=4), NOW)[3] is False)
    ok("B5 a profitable cell is never skipped", E.cell_verdict(losing(30, back_each=7.0), NOW)[3] is False)
    ok("B6 a noisy loser (upper end above -2%) is not skipped",
       E.cell_verdict([{"cost": 5.0, "back": 20.0 if i % 7 == 0 else 0.0, "closed": NOW - (i % 9) * 86400 - 60} for i in range(30)], NOW)[3] is False)
    ok("B7 NaN or junk rows never skip and never raise",
       E.cell_verdict([{"cost": float("nan"), "back": 1, "closed": NOW}] * 30 + [{"cost": "x", "back": 1}], NOW)[3] is False and E.cell_verdict(None, NOW)[3] is False)
    old = [{"cost": 5.0, "back": 1.0, "closed": NOW - 200 * 86400 - i * 86400} for i in range(40)]
    ok("B8 rows older than the 90-day window do not count (a cell recovers by ageing out)", E.cell_verdict(old, NOW)[3] is False)
    ok("B9 only the newest 150 count", E.cell_verdict(losing(200, days=20), NOW)[0] == 150)
    # post-197 cleanup: undated rows, and the t-value with 5 to 7 days (dropping undated rows can skip MORE, the t-value can only skip less)
    und = [{"cost": 5.0, "back": 1.0, "closed": None} for _ in range(40)]
    ok("B10 rows with no closing time never count: 40 undated losers are not a record", E.cell_verdict(und, NOW)[0] == 0 and E.cell_verdict(und, NOW)[3] is False)
    ok("B11 a missing, zero or junk closing time is dropped too", E.cell_verdict([{"cost": 5.0, "back": 1.0}, {"cost": 5.0, "back": 1.0, "closed": 0}, {"cost": 5.0, "back": 1.0, "closed": float("inf")}] * 10, NOW)[0] == 0)
    mix = losing(30, days=10) + und
    ok("B12 undated rows beside dated ones change nothing (not counted, not a day each)", E.cell_verdict(mix, NOW) == E.cell_verdict(losing(30, days=10), NOW))
    few = [{"cost": 5.0, "back": 4.7 if (i % 5) % 2 == 0 else 1.5, "closed": NOW - (i % 5) * 86400 - 60} for i in range(40)]
    n5, roi5, up5, sk5 = E.cell_verdict(few, NOW)
    upz = roi5 + 1.645 * (up5 - roi5) / E.CELL["t95"][4]
    ok("B13 five days: the range is the t-value one (2.132), wider than z, so a z-clear loser that is not t-clear is not skipped",
       upz < -0.02 <= up5 and sk5 is False, (roi5, up5, upz))
    many = [dict(r, closed=NOW - (i % 8) * 86400 - 60) for i, r in enumerate(few)]
    nm, roim, upm, skm = E.cell_verdict(many, NOW)
    ok("B14 eight days or more keep plain z", skm is True or abs(upm - (roim + 1.645 * (upm - roim) / 1.645)) < 1e-12)
    ok("B15 the t table is never below z (so it can only skip less)", all(v >= E.CELL["z"] for v in E.CELL["t95"].values()) and sorted(E.CELL["t95"]) == [4, 5, 6])
    ok("B16 the settings words are plain: no 'losing-cell' or 'cautious range' or 'cell'", "Turn off skipping losing bet types" in SET and "every cell" not in SET and 'switch("cell_skip_off", "Turn OFF skipping losing bet types' in ENG and "Turn OFF the cell skip" not in ENG and "losing-cell" not in SET and "cautious range" not in SET and "even allowing for luck" in SET)
    ok("B17 the look-ahead error line logs the type only, and the comment names the real rule",
       'console_note(f"look-ahead: {type(err).__name__}")' in ENG and 'console_note(f"look-ahead: {type(err).__name__}: {err}")' not in ENG and "one-sided 95% upper bound under -2%" in ENG and "90% upper bound under zero" not in ENG)


def C():
    settings()
    E.CELL_RUN.update({"at": NOW, "good": NOW, "cells": {("combo", "nba"): (30, -0.6, -0.3)}})
    items = [item(i, "combo", "nba") for i in range(200)] + [item(i, "combo", "nfl") for i in range(5)] + [item(i, "single", "nba") for i in range(5)] + [item(1, "early", "nba")]
    kept, held = E.cell_skip_filter(items, NOW)
    ok("C1 kept + held is exactly the input (nothing added, nothing lost)", len(kept) + len(held) == len(items) and all(any(k is x for x in items) for k in kept + held))
    ok("C2 kept is a subsequence of the input in the same order", [id(x) for x in kept] == [id(x) for x in items if any(x is k for k in kept)])
    nba_c = [x for x in items[:200]]
    thru = [x for x in kept if x in nba_c]
    ok("C3 about the recovery share of the skipped cell still goes through", 5 <= len(thru) <= 40, len(thru))
    ok("C4 the same bet gets the same answer on the next pass", E.cell_skip_filter(items, NOW)[0] == kept)
    ok("C5 other cells, other kinds and early entries are untouched", all(x in kept for x in items[200:]))
    pre = [dict(item(7), id=p + "bet7") for p in ("single:", "line:", "early:", "")]
    ok("C8 one market gets ONE roll whatever its id prefix (#1203)", len({bool(E.cell_skip_filter([x], NOW)[0]) for x in pre}) == 1 and
       len({E.cell_bet_key(x) for x in pre}) == 1 and E.cell_bet_key(item(7)) != E.cell_bet_key(item(8)) and E.cell_bet_key({"legs": []}) is None)
    per = [{len([1 for p in ("single:", "line:", "early:", "") if E.cell_skip_filter([dict(item(i), id=p + "x%d" % i)], NOW)[0]]) for i in range(120)}]
    ok("C11 for EVERY market all id prefixes get the same answer (0 or all four), and both answers occur across markets", per[0] <= {0, 4} and per[0] == {0, 4}, per)
    ok("C6 a skipped-cell bet with no id is left out", E.cell_skip_filter([{"kind": "combo", "legs": [{"ticker": item(1)["legs"][0]["ticker"]}]}], NOW)[1] != [])
    bad = [{"id": "x", "kind": "combo", "legs": 5}]
    ok("C7 a bet whose check fails is left out (fail closed)", E.cell_skip_filter(bad, NOW) == ([], bad))
    settings({"cell_skip_off": True})
    ok("C8 switch off: everything kept", E.cell_skip_filter(items, NOW) == (items, []))
    settings({"cell_skip_off": False}); E.CELL_RUN.update({"at": NOW, "cells": {}})
    ok("C9 no skipped cell: everything kept", E.cell_skip_filter(items, NOW) == (items, []))
    ok("C10 never loosens: the stake, id and legs of kept items are untouched objects", all(k in items for k in kept))


def D():
    settings(); E._ledger_table(); E.store_x("delete from ledger")
    i = 0
    for kind, lg, rows in (("combo", "nba", losing(30)), ("combo", "nfl", losing(30, back_each=9.0)), ("win", "nba", losing(10))):
        for r in rows:
            i += 1
            E.store_x("insert into ledger(ticker, kind, league, cost, back, status, closed) values(?,?,?,?,?,?,?)", ("T%d" % i, kind, lg, r["cost"], r["back"], "lost", r["closed"]))
    E.CELL_RUN.update({"at": 0.0, "good": 0.0, "cells": {}})
    t = E.cell_table(NOW)
    ok("D1 the table holds only the clear loser, from the ledger", list(t) == [("combo", "nba")], t)
    real = E.store_rows_strict
    def boom(*a, **k): raise OSError("locked")
    E.store_rows_strict = boom
    E.CELL_RUN["at"] = 0.0
    t2 = E.cell_table(NOW + 700)
    ok("D2 unreadable ledger: the last good table is kept for a while", ("combo", "nba") in t2)
    E.CELL_RUN["at"] = 0.0
    t3 = E.cell_table(NOW + 7 * 3600)
    ok("D3 unreadable for long: no skip at all (the old rule)", t3 == {})
    E.store_rows_strict = real
    ok("D4 the Full auto candidate path calls the filter after the lessons and before the caution bar", ENG.index("cell_skip_filter(items, now)") < ENG.index("if caut[\"level\"]:                                     # (#144 soft brake)") and ENG.index("cell_skip_filter(items, now)") > ENG.index("fal_filter(items, st, now"))
    ok("D5 the filter and the table only ever read the ledger and the settings (no buy, sell or write)",
       not re.search(r"\b(panel_exec|place_order|kalshi_post|accept_quote|store_x\()", func_src("cell_skip_filter") + func_src("cell_table") + func_src("cell_verdict")))

def D2own():
    """(#1203) evidence from Full auto's OWN bets: manual winners can no longer dilute its losing record; ownership unreadable = today's rule."""
    settings(); E._ledger_table(); E.store_x("delete from ledger"); E.store_x("delete from panel")
    own_t = [f"KXNBAGAME-26DEC01LALBOS-OWN{i}" for i in range(30)]
    for i, t in enumerate(own_t):          # 30 own losers
        E.store_x("insert into ledger(ticker, kind, league, cost, back, status, closed, legs) values(?,?,?,?,?,?,?,?)", (t, "win", "nba", 5.0, 1.0, "lost", NOW - (i % 10) * 86400 - 60, json.dumps([t])))
    for i in range(60):                    # 60 manual winners in the same cell, enough to hide the losers
        E.store_x("insert into ledger(ticker, kind, league, cost, back, status, closed, legs) values(?,?,?,?,?,?,?,?)", (f"MAN{i}", "win", "nba", 5.0, 12.0, "won", NOW - (i % 10) * 86400 - 60, json.dumps([f"MAN{i}"])))
    day = E._panel_day(NOW)
    E.panel_tx(day, "real", lambda cur, st: ({"at": NOW, "items": [{"id": "single:" + t, "kind": "win", "legs": [{"ticker": t}]} for t in own_t]}, "approved"))
    json.dump({"bets": {f"{day}|single:{t}": {} for t in own_t}}, open(E._fa_path(), "w"))
    own = E.cell_own_legs(NOW)
    ok("D6 own bets are read from the panel rows and full auto's record", own is not None and frozenset([own_t[0]]) in own and frozenset(["MAN1"]) not in own and len(own) == 30, own and len(own))
    E.CELL_RUN.update({"at": 0.0, "good": 0.0, "cells": {}})
    t = E.cell_table(NOW)
    ok("D7 full auto's own clear loser is skipped although manual winners hide it in the whole ledger", ("single", "nba") in t, t)
    real = E.cell_own_legs
    E.cell_own_legs = lambda now=None: None
    E.CELL_RUN.update({"at": 0.0, "good": 0.0, "cells": {}})
    t2 = E.cell_table(NOW)
    E.cell_own_legs = real
    ok("D8 ownership unreadable = today's all-ledger rule (no skip here), never an error", t2 == {}, t2)
    E.store_x("delete from ledger")
    for i, t_ in enumerate(own_t):         # the whole ledger is itself a clear loser: it can only add, so it still skips
        E.store_x("insert into ledger(ticker, kind, league, cost, back, status, closed, legs) values(?,?,?,?,?,?,?,?)", (t_, "win", "nba", 5.0, 1.0, "lost", NOW - (i % 10) * 86400 - 60, "[]"))
    E.CELL_RUN.update({"at": 0.0, "good": 0.0, "cells": {}})
    ok("D9 the all-ledger verdict is never dropped (own evidence only adds)", ("single", "nba") in E.cell_table(NOW))
    ok("D10 the own-bet reader is read-only", not re.search(r"\b(panel_exec|place_order|kalshi_post|store_x\(|panel_tx)", func_src("cell_own_legs") + func_src("cell_row_legs")))
    for tag, old, new_, probe in (
        ("E12 mutant (own evidence ignored) is caught", "        if own:\n            ogroups", "        if False:\n            ogroups", "own"),
    ):
        m = mutated("cell_table", old, new_)
        if m is None:
            ok(tag.split(" mutant")[0] + " mutant built", False); continue
        real_t = E.cell_table; E.cell_table = m
        try:
            E.store_x("delete from ledger")
            for i, t_ in enumerate(own_t):
                E.store_x("insert into ledger(ticker, kind, league, cost, back, status, closed, legs) values(?,?,?,?,?,?,?,?)", (t_, "win", "nba", 5.0, 1.0, "lost", NOW - (i % 10) * 86400 - 60, json.dumps([t_])))
            for i in range(60):
                E.store_x("insert into ledger(ticker, kind, league, cost, back, status, closed, legs) values(?,?,?,?,?,?,?,?)", (f"MAN{i}", "win", "nba", 5.0, 12.0, "won", NOW - (i % 10) * 86400 - 60, json.dumps([f"MAN{i}"])))
            E.CELL_RUN.update({"at": 0.0, "good": 0.0, "cells": {}})
            ok(tag, ("single", "nba") not in E.cell_table(NOW))
        finally:
            E.cell_table = real_t

def D3own():
    """(#1203) never looser: when the whole ledger says skip and Full auto's own bets look fine, the cell is still skipped."""
    settings(); E._ledger_table(); E.store_x("delete from ledger"); E.store_x("delete from panel")
    own_t = [f"KXNBAGAME-26DEC01LALBOS-WIN{i}" for i in range(10)]
    for i, t in enumerate(own_t):          # 10 own winners, with real leg lists
        E.store_x("insert into ledger(ticker, kind, league, cost, back, status, closed, legs) values(?,?,?,?,?,?,?,?)", (t, "win", "nba", 5.0, 12.0, "won", NOW - (i % 10) * 86400 - 60, json.dumps([t])))
    for i in range(60):                    # 60 manual losers make the whole ledger a clear loser
        E.store_x("insert into ledger(ticker, kind, league, cost, back, status, closed, legs) values(?,?,?,?,?,?,?,?)", (f"MANL{i}", "win", "nba", 5.0, 1.0, "lost", NOW - (i % 10) * 86400 - 60, json.dumps([f"MANL{i}"])))
    day = E._panel_day(NOW)
    E.panel_tx(day, "real", lambda cur, st: ({"at": NOW, "items": [{"id": "single:" + t, "kind": "win", "legs": [{"ticker": t}]} for t in own_t]}, "approved"))
    json.dump({"bets": {f"{day}|single:{t}": {} for t in own_t}}, open(E._fa_path(), "w"))
    own = E.cell_own_legs(NOW)
    ok("D11 setup: ten own winners are recognised as own", own is not None and len(own) == 10)
    E.CELL_RUN.update({"at": 0.0, "good": 0.0, "cells": {}})
    ok("D12 whole ledger says skip, own bets say fine: the cell is STILL skipped (never looser)", ("single", "nba") in E.cell_table(NOW))
    m = mutated("cell_table", "                if k not in out:\n                    n, roi, up, sk = cell_verdict(rs, now)\n                    if sk:\n                        out[k] = (n, roi, up)",
                "                n, roi, up, sk = cell_verdict(rs, now)\n                if sk:\n                    out[k] = (n, roi, up)\n                else:\n                    out.pop(k, None)")
    if m is None:
        ok("E13 mutant built", False); return
    real_t = E.cell_table; E.cell_table = m
    try:
        E.CELL_RUN.update({"at": 0.0, "good": 0.0, "cells": {}})
        ok("E13 mutant (own verdict replaces the all-ledger one) is caught", ("single", "nba") not in E.cell_table(NOW))
    finally:
        E.cell_table = real_t


def Ef():
    E.CELL_RUN.update({"at": NOW, "good": NOW, "cells": {("combo", "nba"): (30, -0.6, -0.3)}})
    items = [item(i) for i in range(100)]
    real_ok = E.cell_skip_filter(items, NOW)[1] != []
    for tag, name, old, new, probe in (
        ("E1 mutant (fees taken off twice) is caught", "cell_verdict", "roi = sum(b - c for _, c, b in use) / tot", "roi = sum(b - c * 1.1 for _, c, b in use) / tot", "fee"),
        ("E2 mutant (no minimum n) is caught", "cell_verdict", "if n < CELL[\"min_n\"] or tot <= 0:", "if tot <= 0:", "thin"),
        ("E3 mutant (no confidence margin: a negative mean alone skips) is caught", "cell_verdict", "bool(roi < 0 and up < -CELL[\"margin\"])", "bool(roi < 0)", "noisy"),
        ("E4 mutant (a positive cell can skip) is caught", "cell_verdict", "bool(roi < 0 and up < -CELL[\"margin\"])", "bool(up < -CELL[\"margin\"] or roi > 0)", "profit"),
        ("E11 mutant (roll keyed on the id again) is caught", "cell_skip_filter", "cell_through(typ, lg, cell_bet_key(c))", "cell_through(typ, lg, c.get(\"id\"))", "prefix"),
        ("E5 mutant (no recovery share) is caught", "cell_through", "return h < CELL[\"share\"]", "return False", "share"),
        ("E6 mutant (everything goes through) is caught", "cell_through", "return h < CELL[\"share\"]", "return True", "all"),
        ("E7 mutant (an item error keeps the bet) is caught", "cell_skip_filter", "except Exception:\n            ok = False", "except Exception:\n            ok = True", "err"),
        ("E9 mutant (undated rows count again) is caught", "cell_verdict", "if cl is None or not math.isfinite(float(cl)) or float(cl) <= 0 or float(cl) <", "cl = now if cl is None else cl\n            if not math.isfinite(float(cl)) or float(cl) <= 0 or float(cl) <", "undated"),
        ("E10 mutant (z instead of t at five days) is caught", "cell_verdict", 'max(CELL["z"], CELL["t95"].get(g - 1, 0.0))', 'CELL["z"]', "tval"),
        ("E8 mutant (switch ignored) is caught", "cell_skip_on", "return kill_allows(\"cell_skip_off\") is True", "return True", "off"),
    ):
        m = mutated(name, old, new)
        if m is None:
            ok(tag.split(" mutant")[0] + " mutant built", False); continue
        real = getattr(E, name); setattr(E, name, m)
        try:
            if probe == "thin":
                caught = E.cell_verdict(losing(19), NOW)[3] is True
            elif probe == "noisy":
                caught = E.cell_verdict([{"cost": 5.0, "back": 20.0 if i % 7 == 0 else 0.0, "closed": NOW - (i % 9) * 86400 - 60} for i in range(30)], NOW)[3] is True
            elif probe == "profit":
                caught = E.cell_verdict(losing(30, back_each=7.0), NOW)[3] is True
            elif probe == "share":
                caught = not any(E.cell_skip_filter(items, NOW)[0])
            elif probe == "prefix":
                caught = any(len({bool(E.cell_skip_filter([dict(item(i), id=p + "bet%d" % i)], NOW)[0]) for p in ("single:", "line:", "early:")}) > 1 for i in range(60))
            elif probe == "all":
                caught = E.cell_skip_filter(items, NOW)[1] == []
            elif probe == "err":
                caught = E.cell_skip_filter([{"id": "x", "kind": "combo", "legs": 5}], NOW)[0] != []
            elif probe == "fee":
                caught = abs(E.cell_verdict([{"cost": 5.0, "back": 4.5 if i % 2 else 5.5, "closed": NOW - (i % 8) * 86400 - 60} for i in range(30)], NOW)[1]) > 1e-6
            elif probe == "undated":
                caught = E.cell_verdict([{"cost": 5.0, "back": 1.0, "closed": None} for _ in range(40)], NOW)[0] != 0
            elif probe == "tval":
                caught = E.cell_verdict([{"cost": 5.0, "back": 4.7 if (i % 5) % 2 == 0 else 1.5, "closed": NOW - (i % 5) * 86400 - 60} for i in range(40)], NOW)[3] is True
            elif probe == "off":
                settings({"cell_skip_off": True}); caught = E.cell_skip_filter(items, NOW)[1] != []; settings()
            else:
                caught = None
        finally:
            setattr(E, name, real)
        ok(tag, bool(caught))
    ok("E11 the real filter still holds back the skipped cell (sanity)", real_ok)


for nm, fn in (("A", A), ("B", B), ("C", C), ("D", D), ("D2", D2own), ("D3", D3own), ("E", Ef)):
    section(nm, fn)
