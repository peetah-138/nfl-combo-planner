# CHECK: group=engine
# Pete's "Add anyway" on a panel extra (issue #374) is saved with that bet as over_ok: what was open on the game at the tap,
# plus the panel bets waiting on it then. Release-213 review follow-ups (#1404): (A) a LATER add with no tap on the same game
# (full auto, another view, a different bet type) must never widen that earlier allowance (one tap, never three bets);
# (B) the saved baseline is never above the tap-time figures the page sent (`KEY~n~risk`), only the server's fresh read at most.
# Fakes only: no network. Mutants (each must be caught) at the end.
import os, time, tempfile, importlib.util
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
ok = lambda n, c: print(("PASS " if c else "FAIL ") + n)
SRC = open("wahome/engine.py", encoding="utf-8").read()
now = time.time()
GA = "KXNBAGAME-26NOV23AAABBB"


def build(src, name):
    d = tempfile.mkdtemp(); p = os.path.join(d, name + ".py"); open(p, "w", encoding="utf-8").write(src)
    spec = importlib.util.spec_from_file_location(name, p); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
    E.injury_note = lambda code, *teams, hours=48: ([], False)
    import datetime as _dt; _u = _dt.datetime.now(_dt.timezone.utc); E.PACIFIC = _dt.timezone(_dt.timedelta(hours=round(12 - _u.hour - _u.minute / 60)))
    E.store_open(os.path.join(tempfile.mkdtemp(), "h.db")); E.HERE = tempfile.mkdtemp()
    E.MAIN_SAVED = os.path.join(E.HERE, "no_shared_settings.json")
    E.SIZING_FILE = os.path.join(E.HERE, "s.json"); E.CUTOFF_FILE = os.path.join(E.HERE, "c.json")
    E.REBUILD_FLAG = os.path.join(E.HERE, "panel_rebuild.flag"); E.REBUILD_STATE = os.path.join(E.HERE, "combo_rebuild.json")
    E.BUY_FLAG = os.path.join(E.HERE, "panel_buy.flag")
    E.account_events = lambda *a, **k: set()
    E.kalshi_send = lambda *a, **k: {}
    E.book_depth = lambda t, max_age=60: {"ask": 0.50, "bid": 0.49}
    E.BOUGHT = []
    E.buy_single = lambda t, n, px: (E.BOUGHT.append((t, n, px)) or (n, None))
    E.CFG.update(overlap_guard=True, overlap_n=2, overlap_pct=8)
    E.store_x("create table if not exists killer(ts real, kind text, legs text, picks text, mode text, status text, "
              "stake real, pays real, pct real, why text, outcome text)")
    E.store_x("create table if not exists maker(ts real, ticker text, pick text, mode text, price real, n int, fair real, "
              "status text, order_id text, filled real, outcome text, updated real, kick real, why text)")
    E.ACCT = {"bets": []}
    E.cap_bets = lambda now=None: list(E.ACCT["bets"])
    E._positions_strict = lambda: []
    return E


def combo(tickers, cost):
    return {"status": "pending", "cost": cost, "legs": [{"ticker": t, "event": t.rsplit("-", 1)[0]} for t in tickers]}


def scenarios(E):
    r = {}
    key = E.overlap_key(GA)

    def mk(t, ev, pid=None):
        l = {"ticker": t, "event": ev, "pick": t, "p": 0.50, "fair": 0.60}
        E.KICKOFF[ev] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now + 9 * 3600))
        c = E._cand("single", "nba", [l], 0.60, 0.1, "w", price=0.50)
        if pid:
            c["id"] = pid
        return c

    def setup(cands, bets):
        E.ACCT["bets"] = list(bets)
        E.ACCT_CACHE.update(at=time.time(), value=(list(bets), 500.0, "test"))
        E.store_x("delete from panel", ())
        E.PANEL_POOL.clear(); E.PANEL_POOL["nba"] = (time.time(), [])
        E.BOUGHT.clear()
        p = E.build_panel(); E.panel_save_draft(p, "real"); E.panel_approve(None, "all", at=p["at"])
        E.PANEL_POOL["nba"] = (time.time(), cands)
        E.panel_save_draft(dict(E.panel_get("real"), items=[dict(c, stake=5.0) for c in cands]), "extra")

    items = lambda: {c["id"]: c for c in E.panel_get("real")["items"]}
    A = mk(GA + "-AAA", GA)
    T = mk(GA.replace("GAME", "TOTAL") + "-200", GA.replace("GAME", "TOTAL"), "single:total")
    E.KICKOFF[T["legs"][0]["event"]] = E.KICKOFF[GA]
    # (A) one open bet, the line is 2: tap on A, then a later add of T with no tap
    setup([A, T], [combo([GA + "-CCC"], 4.0)])
    E.panel_add([A["id"]], "extra", allow=[key])
    E._set_items(E._panel_day(), "real", {A["id"]: {"buy_at": now + 999}})        # A keeps waiting
    E.panel_add([T["id"]], "extra")                                                # later plain add (no tap)
    ov = (items()[A["id"]].get("over_ok") or {}).get(key)
    r["A_list_not_widened"] = bool(ov) and ov[2] == []
    E.panel_exec()
    E._set_items(E._panel_day(), "real", {A["id"]: {"buy_at": 0}})
    E.panel_exec()
    r["A_one_tap_never_three"] = len(E.BOUGHT) == 1 and items()[A["id"]]["state"] == "skipped"
    # (B) two open bets (at the line now), the page's tap-time figures say only one was open
    held = [combo([GA + "-CCC"], 4.0), combo([GA + "-DDD"], 3.0)]
    setup([A], held)
    E.panel_add([A["id"]], "extra", allow=[key + "~1~4.0"]); E.panel_exec()
    r["B_clamped_to_tap_time"] = not E.BOUGHT and items()[A["id"]]["state"] == "skipped"
    setup([A], held)
    E.panel_add([A["id"]], "extra", allow=[key + "~2~7.0"]); E.panel_exec()
    r["B_tap_matches_now_buys"] = len(E.BOUGHT) == 1
    setup([A], held)
    E.panel_add([A["id"]], "extra", allow=[key]); E.panel_exec()
    r["B_no_figures_as_before"] = len(E.BOUGHT) == 1
    return r


res = scenarios(build(SRC, "real"))
for k in sorted(res):
    ok(k, res[k])


def mutant(label, old, new, catches):
    assert SRC.count(old) == 1, label
    got = scenarios(build(SRC.replace(old, new), "m_" + label.replace(" ", "_")))
    ok("MUT " + label + " is caught", any(not got[c] for c in catches))


mutant("later untapped add widens the list", "                if k not in allowed or k not in added_games:   # #1404", "                if False:                                 # #1404", ("A_list_not_widened", "A_one_tap_never_three"))
mutant("baseline ignores the tap-time figures", "                if tap:\n", "                if False:\n", ("B_clamped_to_tap_time",))
