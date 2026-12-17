# CHECK: group=engine
# Hedge budget hardening (MONEY-GATE follow-ups to release 189/190), each fail-safe and each killed by a mutant of the engine source:
#   1. the old auto-hedge (Pete's `auto_hedge`) only buys what fits Full auto's room while Full auto is ON (off: unchanged; hand-placed combos: unchanged)
#   2. a hedge row whose "at" is missing or not a number is skipped by the day filter but COUNTED as today's, never sending the whole read to the fallback
#   3. the sale-log trim never drops a line that could be today's hedge spend (a hedge row cut off before its "result"), yet an old cut line still trims
#      (it must not freeze Full auto); and the room is re-checked on the FRESH hedge price, which can be higher than the board's
#   4. `_fa_hedge_scan` is handed the hedge cap the caller already read
# A battery runs on the real engine (all PASS) and again on copies with one guard removed (the matching case must FAIL). Nothing is sent; no dollar text.
import os, io, json, time, tempfile, contextlib, importlib.util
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
    """{case name: passed} on engine E."""
    R = {}
    day = E._panel_day(NOW)

    def reset(cap=100, on=True):
        for p in (E._fa_path(), E.SELL_LOG):
            try:
                os.remove(p)
            except OSError:
                pass
        E._FA_HEDGE_SPEND.update(key=None, val=0.0, bad=False)
        E.panel_record = lambda: {"paper": {"ready": True, "bets": 60, "pl": 40.0, "days": 20, "days_up": 14, "clv": 0.01}, "real": {}}
        E.fa_set(on, limits={"cap": cap, "max_open": 30, "day_loss": 100})

    def raw(lines):
        with open(E.SELL_LOG, "w", encoding="utf-8") as f:
            f.write("".join(lines))

    def row(**kw):
        return json.dumps(dict({"at": int(NOW)}, **kw)) + "\n"

    # ---- 1. the old auto-hedge against Full auto's room
    reset()
    R["1 room: a hedge that fits is allowed"] = E.old_hedge_room_ok(20.0)[0] is True
    R["1 room: a hedge over the room is held back"] = E.old_hedge_room_ok(150.0)[0] is False
    raw([row(ticker="T1", result="hedged", hedge_cost=95.0)])
    R["1 room: today's hedge spend counts against it"] = E.old_hedge_room_ok(10.0)[0] is False and E.old_hedge_room_ok(4.0)[0] is True
    raw(["{not json at all\n"])
    E._FA_HEDGE_SPEND.update(key=None)
    R["1 room: an unreadable hedge record leaves no room"] = E.old_hedge_room_ok(1.0)[0] is False
    reset(on=False)
    R["1 room: Full auto off, no cap to check (unchanged)"] = E.old_hedge_room_ok(5000.0)[0] is True
    reset()
    ok_ = E.old_hedge_room_ok(20.0, fresh=lambda *a, **k: (_ for _ in ()).throw(RuntimeError("x")))
    R["1 room: Full auto's limits unreadable: held back"] = ok_[0] is False
    R["1 room: a room that is not a number: held back"] = E.old_hedge_room_ok(20.0, fresh=lambda *a, **k: {"room": float("nan")})[0] is False
    R["1 room: no room key: held back"] = E.old_hedge_room_ok(20.0, fresh=lambda *a, **k: {})[0] is False
    # through the real auto_sell_now: a hedge that would otherwise go through
    T, T2 = "KXNBAGAME-26NOV19LALBOS-LAL", "KXNBAGAME-26NOV19LALBOS-BOS"
    E.CFG.update(auto_sell=True, auto_hedge=True, prefer_hedge=True, hedge_cap=100, stop_loss=False, smart_sell=True, ride=2, take_profit=0, lock_trail=False, auto_cap=5)
    E.MINE["all_games"] = {"g": [{"ticker": T, "pick": "Lakers", "p": 0.7}, {"ticker": T2, "pick": "Celtics", "p": 0.3}]}
    h = {"label": "Combo 1", "need": [(("yes", T), "Lakers")], "pre_of": {T: 0.6}, "ch_of": {T: 0.7}, "legs_left": [(0.7, True, 0)], "cost": 10, "p": 0.7, "pays": 20, "won_some": True, "left": 1}
    live = {"state": "in", "frac": 0.3, "detail": "Q4 6:00", "brk": False}
    sent, sold, logs = [], [], []
    E.leg_score = lambda l: live
    E.SCORES_BY["nba"] = {"at": NOW, "by": {}}
    E.book_depth = lambda tk, max_age=60: {"bid": 0.29, "ask": 0.3, "spread": 0.01}
    E.kalshi_send = lambda m, p, b=None, params=None: (sent.append((p, b)), {"fill_count": b["count"]})[1]
    E.take_profit_reason = lambda t, h, cut_ok=False: ("smart", 5.0)
    E.get_cash_offer = lambda t, f=1.0: {"offer": 13.0, "frac": 1.0, "rfq": "x", "contracts": 20, "at": E.time.time()}
    E.fetch_account = lambda **k: ([{"ticker": "C1", "status": "pending", "pays": 20}], None)
    E.sold_today = lambda: 0
    E.smart_sell_singles = lambda: []
    E.accept_cash = lambda t, floor=None: (sold.append(t), "sold")[1]
    E.drop_cash = lambda t: E.MINE["cash"].pop(t, None)
    E.haptic = lambda *a: None
    E.log_decision = lambda rec: logs.append(rec)
    E.MINE["busy"] = False; E.MINE.setdefault("selling", set()); E.MINE["cash"] = {}
    real_time = E.time.time

    def sell_rounds(n=4):
        sent.clear(); sold.clear(); logs.clear()
        E.MINE["sl_streak"] = {}; E.MINE["cut_told"] = {}
        E.save_json(E.HEDGES, {}) if hasattr(E, "HEDGES") else None
        E.HEDGES = os.path.join(E.HERE, "hedges.json")
        for k in range(n):
            E.time.time = lambda k=k: NOW + k * 100
            E.SCORES_BY["nba"]["at"] = NOW + k * 100
            E.MINE["hold"] = {"C1": dict(h)}
            E.MINE["tp_asked"] = {}; E.MINE.pop("real_asks", None); E.MINE["cash"] = {}
            E.auto_sell_now({"acts": {}})
        E.time.time = real_time

    with contextlib.redirect_stdout(io.StringIO()):
        reset(cap=100)
        sell_rounds()
        R["1 flow: with room, the old auto-hedge still hedges"] = len(sent) == 1
        reset(cap=100)
        raw([row(ticker="TX", result="hedged", hedge_cost=98.0)])
        sell_rounds()
        R["1 flow: over Full auto's room, no hedge goes out"] = not sent
        R["1 flow: ...it says why in the log"] = any("held back: Full auto" in str(r.get("hedge_skipped", "")) for r in logs)
        R["1 flow: ...and the reason is not chained ('held back by the guards: held back: ...')"] = not any("held back by the guards: held back" in str(r.get("hedge_skipped", "")) for r in logs)
        sell_rounds(1)
        R["1 flow: over the room the cash-out is not kept waiting on a hedge that cannot happen"] = sold == ["C1"] and not sent
        reset(cap=100, on=False)
        raw([row(ticker="TX", result="hedged", hedge_cost=98.0)])
        sell_rounds()
        R["1 flow: Full auto off, the old auto-hedge is unchanged (hedges)"] = len(sent) == 1
        # the board's ask fits the room, the fresh order-book ask does not: nothing may be sent
        E.get_cash_offer = lambda t, f=1.0: {"offer": 11.0, "frac": 1.0, "rfq": "x", "contracts": 20, "at": E.time.time()}
        E.book_depth = lambda tk, max_age=60: {"bid": 0.29, "ask": 0.3, "spread": 0.01} if max_age else {"bid": 0.39, "ask": 0.4, "spread": 0.01}
        reset(cap=100)
        raw([row(ticker="TX", result="hedged", hedge_cost=92.5)])
        E._FA_HEDGE_SPEND.update(key=None)
        R["1 fresh: the board price fits the room (setup check)"] = 6.3 <= E.fa_check(now=NOW)["room"] < 8.0
        sell_rounds()
        R["1 fresh: a fresh price over the room sends no hedge"] = not sent and any("held back" in str(r.get("hedge_skipped", "")) for r in logs)
        reset(cap=100)
        raw([row(ticker="TX", result="hedged", hedge_cost=80.0)])
        sell_rounds()
        R["1 fresh: the same flow with room for the fresh price hedges"] = len(sent) == 1
        E.get_cash_offer = lambda t, f=1.0: {"offer": 13.0, "frac": 1.0, "rfq": "x", "contracts": 20, "at": E.time.time()}
        E.book_depth = lambda tk, max_age=60: {"bid": 0.29, "ask": 0.3, "spread": 0.01}

    # ---- 2. a non-numeric "at" on a hedge row
    reset()
    good = row(ticker="T1", result="hedged", hedge_cost=10.0)
    E._FA_HEDGE_SPEND.update(key=None)
    raw([good, '{"at": "abc", "ticker": "T2", "result": "hedged", "hedge_cost": 7.0}\n'])
    v = E._fa_hedge_spend_read3(day, 100.0)
    R["2 at: a text stamp on a hedge row counts as today's, the read stays good"] = v[1] is False and v[0] == 17.0
    raw([good, '{"ticker": "T2", "result": "hedge check", "hedge_cost": 7.0}\n'])
    R["2 at: a missing stamp on a hedge row counts as today's"] = E._fa_hedge_spend_read3(day, 100.0)[:2] == (17.0, False)
    raw([good, '{"at": null, "ticker": "T2", "result": "hedged", "hedge_cost": 7.0}\n', '{"at": NaN, "ticker": "T3", "result": "hedged", "hedge_cost": 3.0}\n',
         '{"at": Infinity, "ticker": "T4", "result": "hedged", "hedge_cost": 2.0}\n', '{"at": true, "ticker": "T5", "result": "hedged", "hedge_cost": 1.0}\n', '{"at": 1e300, "ticker": "T6", "result": "hedged", "hedge_cost": 3.0}\n'])
    R["2 at: null, NaN, infinite, huge and boolean stamps count too"] = E._fa_hedge_spend_read3(day, 100.0)[:2] == (26.0, False)
    raw([good, '{"at": "abc", "ticker": "T2", "result": "hedged"}\n'])
    R["2 at: a bad stamp with no cost counts at the hedge cap"] = E._fa_hedge_spend_read3(day, 100.0)[:2] == (10.0 + E.hedge_cap_now(), False)
    raw([good, '{"at": "abc", "ticker": "T2", "result": "skipped"}\n', '{"at": [1], "result": "sold"}\n'])
    R["2 at: a bad stamp on a row that is no hedge is skipped, not counted"] = E._fa_hedge_spend_read3(day, 100.0)[:2] == (10.0, False)
    raw([good, row(ticker="T9", result="hedged", hedge_cost=50.0, at=NOW - 3 * 86400)])
    R["2 at: a real earlier-day hedge is still not counted"] = E._fa_hedge_spend_read3(day, 100.0)[:2] == (10.0, False)

    # ---- 3. the trim keeps what could be today's hedge spend
    reset()
    E.SELL_KEEP = 5
    cut = '{"combo": "Combo A", "ticker": "T7", "offer": 1.5, "at": %d, "wh' % int(NOW)
    old_cut = '{"combo": "Old", "ticker": "T8", "offer": 1.5, "at": %d, "wh' % int(NOW - 5 * 86400)
    odd = '{"at": "abc", "ticker": "T6", "result": "hedge check", "hedge_cost": 3.0}'
    lines = [old_cut + "\n", cut + "\n", odd + "\n", good] + [row(ticker="S%d" % i, result="skipped", why="below what you paid") for i in range(40)]
    raw(lines)
    E._trim_sell_log()
    kept = open(E.SELL_LOG, encoding="utf-8").read()
    R["3 trim: today's cut-off hedge line survives 40 later skip rows"] = cut in kept
    R["3 trim: a hedge row with a bad stamp survives"] = odd in kept
    R["3 trim: a cut line provably from an earlier day is still trimmed (the log can shrink)"] = old_cut not in kept
    R["3 trim: ordinary skip rows are still trimmed to the keep count"] = kept.count('"result": "skipped"') <= 5
    E._FA_HEDGE_SPEND.update(key=None)
    R["3 trim: after the trim the read still fails closed (no room)"] = E._fa_hedge_spend_read3(day, 100.0)[1] is True
    reset()
    raw([row(ticker="S%d" % i, result="skipped") for i in range(10)] + [cut + "\n"])
    E._trim_sell_log()
    R["3 trim: a protected line does not use up the keep count of ordinary rows"] = open(E.SELL_LOG, encoding="utf-8").read().count('"result": "skipped"') == 5
    # an old line cut before its stamp, then old rows, then only today's rows: the trim must not freeze Full auto
    reset()
    nostamp = '{"combo": "Z", "ticker": "T3", "wh'
    raw([nostamp + "\n"] + [row(ticker="O%d" % i, result="skipped", at=NOW - 3 * 86400) for i in range(40)] + [row(ticker="N%d" % i, result="skipped") for i in range(8)])
    E._trim_sell_log()
    E._FA_HEDGE_SPEND.update(key=None)
    R["3 trim: an old unstamped cut line (an earlier day's row follows) is trimmed, so it cannot freeze the day"] = nostamp not in open(E.SELL_LOG, encoding="utf-8").read() and E._fa_hedge_spend_read3(day, 100.0)[1] is False
    reset()
    raw([row(ticker="O1", result="skipped", at=NOW - 3 * 86400), nostamp + "\n"] + [row(ticker="N%d" % i, result="skipped") for i in range(40)])
    E._trim_sell_log()
    E._FA_HEDGE_SPEND.update(key=None)
    R["3 trim: an unstamped cut line followed by today's rows could be today's: kept, and the read fails closed"] = nostamp in open(E.SELL_LOG, encoding="utf-8").read() and E._fa_hedge_spend_read3(day, 100.0)[1] is True
    E.SELL_KEEP = 3000

    # ---- 4. the hedge cap read once is the one passed down
    reset()
    calls = []
    real_cap = E.hedge_cap_now
    E.hedge_cap_now = lambda: (calls.append(1), 100.0)[1]
    raw([row(ticker="T1", result="hedged")])
    E._FA_HEDGE_SPEND.update(key=None)
    v = E._fa_hedge_spend_read3(day, 500.0)
    R["4 cap: one read of the hedge cap serves the key and the scan"] = len(calls) == 1 and v[:2] == (100.0, False)
    calls.clear()
    R["4 cap: the scan uses the cap it is handed"] = E._fa_hedge_scan(day, 500.0, 37.0)[0] == 37.0 and not calls
    R["4 cap: called with no cap it reads it itself"] = E._fa_hedge_scan(day, 500.0)[0] == 100.0 and len(calls) == 1
    E.hedge_cap_now = real_cap
    return R


def mutate(a, b, tag):
    assert SRC.count(a) == 1, tag
    return load(SRC.replace(a, b), tag)


base = battery(load(SRC, "base"))
for name, passed in base.items():
    print(("PASS " if passed else "FAIL ") + name)

MUTANTS = [
    ("m1 no room check in auto_sell_now", '_rm_ok, _rm_why = old_hedge_room_ok(hg["cost"], ticker=t)\n                if not _rm_ok:                            # (hedge budget)', '_rm_ok, _rm_why = True, ""\n                if not _rm_ok:                            # (hedge budget)', "1 flow: over the room the cash-out is not kept waiting on a hedge that cannot happen"),
    ("m1 room check ignores the room", 'float(room) + 1e-9 < c:', 'False:', "1 room: a hedge over the room is held back"),
    ("m1 unreadable limits allow it", 'return False, "held back: Full auto\'s daily cap could not be read"', 'return True, ""', "1 room: Full auto's limits unreadable: held back"),
    ("m1 Full auto off still checked", 'if not st.get("on"):\n            return True, ""', 'if False:\n            return True, ""', "1 room: Full auto off, no cap to check (unchanged)"),
    ("m2 bad stamp sends the read to the fallback", 'rday = _fa_at_day(r)', 'rday = E_RAISE(r)', "2 at: a text stamp on a hedge row counts as today's, the read stays good"),
    ("m2 bad stamp is skipped (undercount)", 'if rday is not None and rday != day:', 'if rday != day:', "2 at: a text stamp on a hedge row counts as today's, the read stays good"),
    ("m2 missing stamp counts as day 0", 'a = r.get("at")\n', 'a = r.get("at") or 0\n', "2 at: a missing stamp on a hedge row counts as today's"),
    ("m2 an overflowing stamp is not caught", 'except (TypeError, ValueError, OverflowError, OSError):\n        return None', 'except (TypeError, ValueError):\n        return None', "2 at: null, NaN, infinite, huge and boolean stamps count too"),
    ("m2 bad stamp on a non-hedge row counts", 'if r.get("result") not in ("hedged", "hedge check"):\n                    continue\n                rday', 'if r.get("result") not in ("hedged", "hedge check", "skipped", "sold"):\n                    continue\n                rday', "2 at: a bad stamp on a row that is no hedge is skipped, not counted"),
    ("m3 trim drops every cut line", 'prot = bad and ((d >= today) if d is not None else (nxt is None or nxt >= today))', 'prot = False', "3 trim: today's cut-off hedge line survives 40 later skip rows"),
    ("m3 trim keeps an unstamped line whatever follows", 'else (nxt is None or nxt >= today))', 'else True)', "3 trim: an old unstamped cut line (an earlier day's row follows) is trimmed, so it cannot freeze the day"),
    ("m3 trim never keeps an unstamped line", 'else (nxt is None or nxt >= today))', 'else False)', "3 trim: an unstamped cut line followed by today's rows could be today's: kept, and the read fails closed"),
    ("m3 trim keeps every old cut line too", '((d >= today) if d is not None else', '(True if d is not None else', "3 trim: a cut line provably from an earlier day is still trimmed (the log can shrink)"),
    ("m3 protection counts against the keep budget", 'other += not (sale or prot)', 'other += not sale', "3 trim: a protected line does not use up the keep count of ordinary rows"),
    ("m1 no second room check on the fresh price", 'if ready:                             # the fresh price can cost more', 'if False:                             # the fresh price can cost more', "1 fresh: a fresh price over the room sends no hedge"),
    ("m4 scan reads the cap itself", 'cost = cap_now if cost is None else cost', 'cost = hedge_cap_now() if cost is None else cost', "4 cap: the scan uses the cap it is handed"),
    ("m4 read3 does not pass the cap", '_fa_hedge_scan(day, fallback, cap_now)', '_fa_hedge_scan(day, fallback)', "4 cap: one read of the hedge cap serves the key and the scan"),
]
for tag, a, b, case in MUTANTS:
    src = SRC.replace("E_RAISE(r)", "E_RAISE(r)")
    if "E_RAISE" in b:
        b = '(_ for _ in ()).throw(ValueError("x"))'
    assert SRC.count(a) == 1, tag
    res = battery(load(SRC.replace(a, b), "m"))
    ok_ = case in res and res[case] is False and base.get(case) is True
    print(("PASS " if ok_ else "FAIL ") + "mutant killed: " + tag)
