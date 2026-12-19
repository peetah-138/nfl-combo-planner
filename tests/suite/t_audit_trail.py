# CHECK: group=engine
# Per-bet audit trail (RECORD ONLY): one flat row per bought panel bet (why, prices, book, model vs books vs Kalshi, which checks it passed,
# the exploration share, the exit and the stop regret), written by the watcher after the panel pass. Held here:
#  A  the kill switch `audit_trail_off`: default on, tri-state, registered in all six places
#  B  the pure parts: kind, price paid, the exit (settle / sold / stop / hedged / open) and the stop regret
#  C  the row: book peek (stale or absent = empty), model vs books vs Kalshi, the filters and the exploration flag, no dollar column
#  D  the pass: writes once, refreshes only the outcome, batch cap, pruning, off = nothing written, broken store = no raise
#  E  guard: nothing outside the recorder reads the table, no decision function calls the recorder, the watcher call is wrapped
#  G  post-211 nits: the audit's brake is the live one, a sale belongs to its own real bet, the size guard, the seed keeps the tally's win share
#  F  mutants (each probe must hold on the real code and fail on the mutant; a probe that raises is a failure)
import os, re, json, time, importlib.util, tempfile, traceback
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
ok = lambda n, c, *why: print(("PASS " if c else "FAIL ") + n + ("" if c or not why else f" {why}"))
spec = importlib.util.spec_from_file_location("E", "wahome/engine.py"); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
E.store_open(os.path.join(tempfile.mkdtemp(), "h.db")); E.HERE = tempfile.mkdtemp()
ENG = open("wahome/engine.py", encoding="utf-8").read()
WAT = open("wtest/combo_watcher.py", encoding="utf-8").read()
SET = open("wtest/spa/settings.js", encoding="utf-8").read()
NOW = time.time()
E.CEDGE["share"] = 0.0; E.CEDGE["ls_share"] = 0.0
LO, HI = ENG.index("# ---- (audit trail)"), ENG.index("# ---- end (audit trail)")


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


def inject(allow=None, cal=1.0, floor=0.10):
    E.CEDGE_RUN.update(at=NOW, good=NOW, db=id(E.STORE.get("db")), val={"allow": allow or {"2": 0.02, "3+": 0.02}, "cal": cal, "floor": floor})


def combo(i=0, chance=0.20, pct=1.10, legs=2, hours=2.0, **kw):
    c = {"id": "combo:c%d" % i, "kind": "combo", "chance": chance, "pct": pct, "kick": NOW + hours * 3600, "state": "bought", "market": "KXMVE-C%d" % i,
         "legs": [{"ticker": "KXNBAGAME-26DEC01LALBOS-LAL%d_%d" % (i, k), "p": 0.5, "fair": 0.52, "fair_book": 0.55} for k in range(legs)],
         "stake": 5.0, "pays": 25.0, "bought_at": NOW - 120, "why": "good value", "league": "NBA", "origin": "added"}
    c.update(kw)
    return c


def single(i=0, **kw):
    c = {"id": "single:s%d" % i, "kind": "single", "chance": 0.6, "state": "bought", "paid": 0.55, "bought_at": NOW - 120, "why": ["a", "b"], "league": "NBA",
         "legs": [{"ticker": "KXNBAGAME-26DEC01LALBOS-S%d" % i, "p": 0.55, "fair": 0.6, "fair_book": 0.62}]}
    c.update(kw)
    return c


def sale(result="sold", why="smart sell", offer=3.0, pays=10.0, frac=1.0, held=None):
    return {"result": result, "why": why, "offer": offer, "pays": pays, "frac": frac, "held": held}


def A():
    settings(); ok("A1 default: the audit trail is on", E.audit_trail_on() is True and E.CFG.get("audit_trail_off") is False)
    settings({"audit_trail_off": True}); ok("A2 True = off", E.audit_trail_on() is False)
    settings({"audit_trail_off": "junk"}); ok("A3 junk = off", E.audit_trail_on() is False)
    settings("not json"); ok("A4 an unreadable settings file = off", E.audit_trail_on() is False)
    settings({"audit_trail_off": False}); ok("A5 a clean False = on", E.audit_trail_on() is True)
    ok("A6 in CFG and SHARED_KEYS", "audit_trail_off" in E.CFG and "audit_trail_off" in E.SHARED_KEYS)
    ok("A7 in the engine's WATCHER_SYNCED", re.search(r"WATCHER_SYNCED\s*=\s*\([^)]*audit_trail_off", ENG, re.S) is not None)
    ok("A8 in both watcher lists (synced and set keys)", WAT.count('"audit_trail_off"') >= 2)
    ok("A9 a toggle on the settings page and a switch() row in the engine", "tgl('audit_trail_off'" in SET and 'switch("audit_trail_off"' in ENG)
    ok("A10 the settings words are plain: no table name, no dollars", all(w not in SET.split("tgl('audit_trail_off'")[1].split("\n")[0] for w in ("audit_trail,", "$", "SQL")))
    settings()


def B():
    ok("B1 kinds from the panel mode", [E._audit_kind(m, {"kind": "combo"}) for m in ("real", "real#fs", "real#dd", "real#lt")] == ["combo", "fullslate", "doubledown", "live_entry"])
    ok("B2 a single is a single; origin marks win over a plain mode", E._audit_kind("paper", {"kind": "single"}) == "single" and E._audit_kind("lab", {"kind": "combo", "origin": "fullslate"}) == "fullslate")
    ok("B3 price paid in cents: combo stake over pays, single its price", E._audit_paid_c(combo()) == 20.0 and E._audit_paid_c(single()) == 55.0)
    ok("B4 an unreadable price is empty, never a guess", E._audit_paid_c({"kind": "combo", "stake": "x", "pays": 0}) is None and E._audit_paid_c({"kind": "single"}) is None)
    ex = E._audit_exit({"result": "won"}, None, 20.0)
    ok("B5 held to the end and won: settle, net = 100 - paid", ex[0] == "settle" and ex[5] == 80.0 and ex[4] == "won")
    ok("B6 held to the end and lost: net = -paid", E._audit_exit({"result": "lost"}, None, 20.0)[5] == -20.0)
    ok("B7 no result and no sale: open, no net", E._audit_exit({}, None, 20.0) == ("open", None, None, None, None, None))
    s = E._audit_exit({"result": "lost"}, sale(offer=3.0, pays=10.0, held=10.0), 20.0)
    ok("B8 a smart sale: sold at 30 cents, holding would have paid 100, regret +70, net +10", s[:4] == ("sold", 30.0, 100.0, 70.0) and s[5] == 10.0)
    st = E._audit_exit({}, sale(why="cut loss", offer=1.0, pays=10.0, held=0.0), 20.0)
    ok("B9 a loss cut is a stop; holding would have paid 0, regret -10 (the stop saved us)", st[0] == "stop" and st[3] == -10.0 and st[5] == -10.0)
    ok("B10 a stop whose hold result is not known yet has no regret", E._audit_exit({}, sale(why="chooser cut", held=None), 20.0)[3] is None)
    ok("B11 a hedge is its own exit", E._audit_exit({}, sale(result="hedged"), 20.0)[0] == "hedged")
    part = E._audit_exit({}, sale(offer=1.5, pays=10.0, frac=0.5, held=5.0), 20.0)
    ok("B12 a part sale is per contract sold (offer and held are for the part)", part[1] == 30.0 and part[2] == 100.0)


def C():
    E.BOOK_DEPTH.clear()
    s = single(1)
    tk = s["legs"][0]["ticker"]
    E.BOOK_DEPTH[tk] = (s["bought_at"] + 30, {"bid": 0.53, "ask": 0.57, "spread": 0.04})
    b = E._audit_book(s, s["bought_at"])
    ok("C1 a single's book: bid, ask, spread, mid and how far from the buy it was read", b == (0.53, 0.57, 0.04, 0.55, 30.0))
    E.BOOK_DEPTH[tk] = (s["bought_at"] + 3000, {"bid": 0.53, "ask": 0.57, "spread": 0.04})
    ok("C2 a book read long after the buy is not used", E._audit_book(s, s["bought_at"]) == (None,) * 5)
    E.BOOK_DEPTH.clear()
    ok("C3 no cached book = empty, no request", E._audit_book(s, s["bought_at"]) == (None,) * 5)
    c = combo(2)
    for l in c["legs"]:
        E.BOOK_DEPTH[l["ticker"]] = (c["bought_at"], {"bid": 0.4, "ask": 0.5, "spread": 0.10})
    bb = E._audit_book(c, c["bought_at"])
    ok("C4 a combo: widest leg spread and the legs' mids multiplied, bid and ask empty", bb[0] is None and bb[1] is None and bb[2] == 0.10 and abs(bb[3] - 0.45 ** 2) < 1e-9)
    E.BOOK_DEPTH.pop(c["legs"][0]["ticker"])
    ok("C5 one leg without a book = no combo book", E._audit_book(c, c["bought_at"]) == (None,) * 5)
    E.BOOK_DEPTH.clear()
    inject()
    r = E.audit_row("real", "2026-12-01", combo(3), None, NOW)
    ok("C6 combo row: kind, legs, price, model, books, Kalshi", r["kind"] == "combo" and r["legs_n"] == 2 and r["paid_c"] == 20.0 and r["p_model"] == 0.20
       and abs(r["p_consensus"] - 0.55 ** 2) < 1e-9 and abs(r["p_kalshi"] - 0.25) < 1e-9 and r["why"] == "good value" and r["mode"] == "real")
    ok("C7 a single's list of reasons is joined", E.audit_row("real", "d", single(4), None, NOW)["why"] == "a | b")
    ok("C8 a leg without the books' chance gives no consensus (never a guess)", E.audit_row("real", "d", combo(5, legs=1) | {"legs": [{"ticker": "KXNBAGAME-X", "p": 0.5}]}, None, NOW)["p_consensus"] is None)
    ok("C9 an item that was not bought gives no row", E.audit_row("real", "d", combo(6, state="open"), None, NOW) is None and E.audit_row("real", "d", None, None, NOW) is None)
    ok("C10 the row has no dollar, balance, key or identity column", all(not re.search(r"usd|dollar|balance|stake|key_id|account|email|name", k) for k in E.AUDIT_COLS if k != "key"))
    r = E.audit_row("real", "d", combo(7, chance=0.20, pct=1.10), None, NOW)
    ok("C11 a combo that clears the bar: edge 'pass', not exploration", r["f_edge"] == "pass" and r["explore"] == 0)
    r = E.audit_row("real", "d", combo(8, chance=0.20, pct=0.90), None, NOW)
    ok("C12 below the bar and outside the share: 'held-bar' (it would have been left out)", r["f_edge"] == "held-bar" and r["explore"] == 0)
    E.CEDGE["share"] = 1.0
    r = E.audit_row("real", "d", combo(9, chance=0.20, pct=0.90), None, NOW)
    ok("C13 below the bar but in the exploration share: 'through-bar', explore = 1", r["f_edge"] == "through-bar" and r["explore"] == 1)
    E.CEDGE["share"] = 0.0; E.CEDGE["ls_share"] = 1.0
    r = E.audit_row("real", "d", combo(10, chance=0.05, pct=1.10), None, NOW)
    ok("C14 a longshot in the share: 'through-longshot', explore = 1", r["f_edge"] == "through-longshot" and r["explore"] == 1)
    E.CEDGE["ls_share"] = 0.0
    ok("C15 full-slate and live combos are exempt from the combo edge", E._audit_edge(combo(11, fullslate=True), NOW)[0] == "exempt" and E._audit_edge(combo(12, live=True), NOW)[0] == "exempt")
    settings({"combo_edge_off": True})
    ok("C16 combo edge switched off: 'off', no exploration", E._audit_edge(combo(13, pct=0.9), NOW) == ("off", 0))
    settings()
    real_ct = E.cell_table
    E.cell_table = lambda now=None: {("combo", "nba")}
    E.CELL["share"] = 1.0
    ok("C17 a skipped cell's share that goes through is exploration", E._audit_cell(combo(14)) == ("through", 1))
    E.CELL["share"] = 0.0
    ok("C18 a skipped cell and outside the share: 'held'", E._audit_cell(combo(15)) == ("held", 0))
    E.cell_table = lambda now=None: set()
    ok("C19 no skipped cell: 'clear'", E._audit_cell(combo(16)) == ("clear", 0))
    E.cell_table = real_ct
    E.CELL["share"] = 0.10
    E.CLV_RUN["val"] = {"1-6h"}
    ok("C20 CLV veto: a buy in a vetoed window is flagged, from the cache only", E._audit_clv(combo(17, hours=3.0, bought_at=NOW), NOW) == "vetoed-window")
    E.CLV_RUN["val"] = set()
    ok("C21 no vetoed window: 'clear'", E._audit_clv(combo(18), NOW) == "clear")
    real_ll = E.ltt_load
    E.ltt_load = lambda: {"tally": {"nba|E2_drift": {"n": 2 * E.LTT["back_n"], "net_c": -5.0}}}
    lt = {"league": "NBA", "why": E.ltt_item_why("E2_drift")}
    ok("C22 live-entry brake state from the live tally: halvings and closed trades", E._audit_ltt(lt) == "k=3.00 n=%d" % (2 * E.LTT["back_n"]))
    E.ltt_load = lambda: (_ for _ in ()).throw(RuntimeError("unreadable"))
    ok("C23 an unreadable live state = empty, never a raise", E._audit_ltt(lt) is None)
    E.ltt_load = real_ll


def put(mode, day, items):
    E._panel_table()
    E.store_x("insert or replace into panel(day, mode, ts, status, body) values(?,?,?,?,?)", (day, mode, NOW, "ok", json.dumps({"items": items})))


def D():
    E.store_x("drop table if exists audit_trail"); E.AUDIT_RUN["trim"] = 0.0
    E.store_x("delete from panel"); E.BOOK_DEPTH.clear()
    day = E._panel_day()
    inject()
    s = single(20)
    put("real", day, [combo(21), s, combo(22, state="open")])
    put("real#fs", day, [combo(23)])
    put("paper", day, [single(24, state="paper")])
    n = E.audit_trail_pass(NOW)
    rows = {r["key"]: r for r in E.store_rows("select * from audit_trail")}
    ok("D1 one row per bought bet (the open one is skipped), keyed mode|day|id", n == 4 and len(rows) == 4 and "real|%s|combo:c21" % day in rows)
    ok("D2 the full-slate bet is kind fullslate, the paper bet is mode paper", rows["real#fs|%s|combo:c23" % day]["kind"] == "fullslate" and rows["paper|%s|single:s24" % day]["mode"] == "paper")
    ok("D3 a second pass changes nothing and writes nothing", E.audit_trail_pass(NOW + 60) == 0 and E.store_rows("select count(*) n from audit_trail")[0]["n"] == 4)
    first = dict(rows["real|%s|combo:c21" % day])
    put("real", day, [combo(21, result="won"), s, combo(22, state="open")])
    ok("D4 a result refreshes the outcome columns", E.audit_trail_pass(NOW + 120) == 1)
    after = E.store_rows("select * from audit_trail where key=?", ("real|%s|combo:c21" % day,))[0]
    ok("D5 only the outcome moved: exit settle, net 80, upd later; the filters and prices stay as first seen",
       after["exit"] == "settle" and after["net_c"] == 80.0 and after["upd"] > first["upd"] and all(after[k] == first[k] for k in ("ts", "paid_c", "p_model", "f_edge", "why", "explore")))
    E.store_x("create table if not exists sell_log(ts real, ticker text, result text, why text, offer real, cost real, pays real, frac real, held real)")
    E.store_x("insert into sell_log(ts, ticker, result, why, offer, pays, frac, held) values(?,?,?,?,?,?,?,?)", (NOW, "KXMVE-C21", "sold", "cut loss", 4.0, 25.0, 1.0, 25.0))
    put("real", day, [combo(21), s])
    E.audit_trail_pass(NOW + 180)
    st = E.store_rows("select * from audit_trail where key=?", ("real|%s|combo:c21" % day,))[0]
    ok("D6 a stop picked up from the sale record, with the hold result as regret (held 100c vs sold 16c)", st["exit"] == "stop" and st["exit_c"] == 16.0 and st["regret_c"] == 84.0)
    settings({"audit_trail_off": True})
    E.store_x("drop table audit_trail")
    ok("D7 switched off: nothing written and no table created", E.audit_trail_pass(NOW) == 0 and not E.store_rows("select name from sqlite_master where name='audit_trail'"))
    settings()
    put("real", day, [combo(30 + i) for i in range(10)])
    E.AUDIT["batch"] = 3
    got = E.audit_trail_pass(NOW)
    E.AUDIT["batch"] = 150
    ok("D8 new rows per pass are capped by the batch", got == 3 and E.store_rows("select count(*) n from audit_trail")[0]["n"] == 3)
    E.store_x("update audit_trail set ts=?", (NOW - 400 * 86400,)); E.AUDIT_RUN["trim"] = 0.0
    E._audit_trim(NOW)
    ok("D9 rows past the keep window are pruned", E.store_rows("select count(*) n from audit_trail")[0]["n"] == 0)
    E.store_x("delete from panel"); put("real", day, [combo(50 + i) for i in range(6)])
    E.AUDIT["max_rows"] = 4; E.AUDIT_RUN["trim"] = 0.0
    E.audit_trail_pass(NOW)
    E.AUDIT["max_rows"] = 20000
    ok("D10 the table is held to max_rows", E.store_rows("select count(*) n from audit_trail")[0]["n"] == 4)
    real_rows = E.store_rows
    E.store_rows = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("db gone"))
    lines = []
    try:
        res = E.audit_trail_pass(NOW, log=lines.append)
    finally:
        E.store_rows = real_rows
    ok("D11 a broken history file never raises and is noted once", res == 0 and len(lines) == 1)
    real_db = E.STORE["db"]; E.STORE["db"] = None
    ok("D12 no history file = 0", E.audit_trail_pass(NOW) == 0)
    E.STORE["db"] = real_db


def Eg():
    blk = ENG[LO:HI]
    out = ENG[:LO] + ENG[HI:]
    ok("E1 the block is found and holds the table", "create table if not exists audit_trail" in blk and len(blk) > 3000)
    ok("E2 nothing outside the recorder reads or writes the table", not re.search(r"(from|join|into|update|table|index)\s+audit_trail\b", out))
    ok("E3 no engine function outside the recorder calls its functions", not re.search(r"\b(audit_trail_pass|audit_row|audit_trail_on|_audit_[a-z]+)\(", out))
    ok("E5 no write to the sale or panel tables from the recorder", not re.search(r"(insert|update|delete)[^\n]*\b(panel|sell_log|ledger|bets)\b", blk))
    ok("E6 the recorder block never names forbidden learning sources", all(w not in blk for w in ("skip_" + "learn", "SKIP" + "L", "bf_" + "at")))
    calls = [m.start() for m in re.finditer(r"H\.audit_trail_pass\(\)", WAT)]
    ok("E7 the watcher calls it once, after the timing log and inside its own try", len(calls) == 1 and WAT.index("H.timing_log_pass()") < calls[0]
       and WAT[:calls[0]].rstrip().endswith("try:") and WAT[calls[0]:calls[0] + 200].count("except Exception") == 1)
    ok("E8 the watcher call sits outside the odds lock", WAT.rfind("with odds.lock:", 0, calls[0]) < WAT.index("n_lab = H.lab_pass()"))
    ok("E9 the audit pass makes no network request", not re.search(r"requests\.|book_depth\(|fetch_|kalshi_send", blk))


def G():
    now = time.time()
    real_ll = E.ltt_load
    lt = {"league": "NBA", "why": E.ltt_item_why("E2_drift")}
    rec = [[now - 10 * i, 1.0 if i in (1, 4, 7) else -5.0] for i in range(9)]        # 3 wins, 6 losses, net below zero: live brake (6-3)/3 = 1.0
    E.ltt_load = lambda: {"tally": {"nba|E2_drift": {"n": 60, "wins": 3, "net_c": -33.0, "recent": rec}}}
    ok("G1 the audit records the brake actually applied (1.00), not the old halving (60 // 30 = 2)", E._audit_ltt(lt) == "k=1.00 n=60")
    E.ltt_load = real_ll
    rows = [{"ts": NOW, "x": 1}]
    ok("G2 a paper or lab bet never gets a real sale", E._audit_pick_sale("paper", "2026-12-01", rows, {"2026-12-01"}) is None and E._audit_pick_sale("lab", "2026-12-01", rows, None) is None)
    d0, d1 = E._panel_day(NOW - 3 * 86400), E._panel_day(NOW)
    ok("G3 a sale before the bet's own day is not its sale", E._audit_pick_sale("real", d1, [{"ts": NOW - 3 * 86400}], {d1}) is None)
    ok("G4 a sale after the same ticker was bought again on a later day belongs to that later bet",
       E._audit_pick_sale("real", d0, rows, {d0, d1}) is None and E._audit_pick_sale("real", d1, rows, {d0, d1}) is not None)
    ok("G5 a real bet takes the latest sale in its window", E._audit_pick_sale("real", d1, [{"ts": NOW - 60, "n": 1}, {"ts": NOW, "n": 2}], {d1})["n"] == 2)
    E.store_x("drop table if exists audit_trail"); E.store_x("delete from panel"); E.store_x("delete from sell_log")
    day = E._panel_day(); inject()
    r, pp = combo(95), combo(95, state="paper")
    put("real", day, [r]); put("paper", day, [pp])
    E.store_x("insert into sell_log(ts, ticker, result, why, offer, pays, frac, held) values(?,?,?,?,?,?,?,?)", (NOW, r["market"], "sold", "smart sell", 4.0, 25.0, 1.0, 25.0))
    E.audit_trail_pass(NOW + 5)
    ex = {x["mode"]: x["exit"] for x in E.store_rows("select mode, exit from audit_trail")}
    ok("G6 pass: the real bet shows the sale, the paper bet on the same ticker stays open", ex.get("real") == "sold" and ex.get("paper") == "open", ex)
    E.store_x("drop table if exists audit_trail")
    real_ok = E.dbg_record_ok
    E.dbg_record_ok = lambda: False
    try:
        got = E.audit_trail_pass(NOW)
    finally:
        E.dbg_record_ok = real_ok
    ok("G7 the size guard paused the recorders: nothing written and no table", got == 0 and not E.store_rows("select name from sqlite_master where name='audit_trail'"))
    seed = E._ltt_seed({"n": 31, "wins": 15, "net_c": -1.0}, NOW)
    nw = sum(1 for _t, c in seed if c > 0)
    ok("G8 the seed keeps the tally's win share (31 trades, 15 wins: 6 of 12 are wins)", len(seed) == 12 and nw == 6, nw)
    pos = [i for i, (_t, c) in enumerate(seed) if c > 0]
    ok("G9 and the wins are spread through the list, not bunched", bool(pos) and pos[0] < 3 and pos[-1] > 8)
    ok("G10 a barely-negative old tally no longer reads as straight losses (brake 0, was 3)", E.ltt_brake_k({"n": 31, "wins": 15, "net_c": -1.0}, NOW) == 0.0)
    ok("G11 a really losing old tally still brakes, floor and clamp kept (all losses: 3.0 max; 10 of 31 wins: 1.33)",
       E.ltt_brake_k({"n": 60, "wins": 0, "net_c": -90.0}, NOW) == E.LTT["brake_max"] and abs(E.ltt_brake_k({"n": 31, "wins": 10, "net_c": -50.0}, NOW) - 4 / 3.0) < 1e-6)
    ok("G12 a winning or empty old tally seeds nothing", E._ltt_seed({"n": 31, "wins": 20, "net_c": 5.0}, NOW) == [] and E._ltt_seed({}, NOW) == [])


def F():
    def mut(label, name, old, new, probe):
        m = mutated(name, old, new)
        if m is None:
            ok("F %s: mutation applies" % label, False, "(source changed)")
            return
        real = getattr(E, name)
        try:
            good = bool(probe())
        except Exception:
            good = False
        setattr(E, name, m)
        try:
            bad = bool(probe())
        except Exception:
            bad = False                      # a probe that raises on the mutant is not a catch
            ok("F %s: probe raised on the mutant (not counted as caught)" % label, False)
            setattr(E, name, real)
            return
        setattr(E, name, real)
        ok("F %s: holds on the real code, fails on the mutant" % label, good and not bad)

    inject()
    settings({"audit_trail_off": "junk"})
    mut("junk switch counts as on", "audit_trail_on", "is True", "is not None", lambda: E.audit_trail_on() is False)
    settings()
    mut("a loss cut is not a stop", "_audit_exit", '("cut loss", "chooser cut")', '("never",)', lambda: E._audit_exit({}, sale(why="cut loss"), 20.0)[0] == "stop")
    mut("regret sign", "_audit_exit", "round(held_c - ex_c, 3)", "round(ex_c - held_c, 3)", lambda: E._audit_exit({}, sale(offer=3.0, held=10.0), 20.0)[3] == 70.0)
    mut("net of a sale", "_audit_exit", "round(ex_c - paid_c, 3)", "round(paid_c - ex_c, 3)", lambda: E._audit_exit({}, sale(offer=3.0, held=10.0), 20.0)[5] == 10.0)
    mut("combo price inverted", "_audit_paid_c", "stake / pays", "pays / stake", lambda: E._audit_paid_c(combo()) == 20.0)
    mut("live entry mode", "_audit_kind", 'm.endswith("#lt")', 'm.endswith("#xx")', lambda: E._audit_kind("real#lt", {"kind": "single"}) == "live_entry")

    def stale():
        E.BOOK_DEPTH.clear(); s = single(60); E.BOOK_DEPTH[s["legs"][0]["ticker"]] = (s["bought_at"] + 5000, {"bid": .5, "ask": .6, "spread": .1})
        return E._audit_book(s, s["bought_at"])[0] is None
    mut("a stale book is used", "_audit_book", 'abs(hit[0] - bt) > AUDIT["book_age"]', "False", stale)
    E.CEDGE["share"] = 1.0
    mut("exploration flag", "_audit_edge", '("through-bar", 1)', '("through-bar", 0)', lambda: E._audit_edge(combo(61, pct=0.9), NOW) == ("through-bar", 1))
    E.CEDGE["share"] = 0.0

    def cap():
        E.store_x("drop table if exists audit_trail"); E.store_x("delete from panel"); put("real", E._panel_day(), [combo(70 + i) for i in range(5)])
        E.AUDIT["batch"] = 2
        try:
            return E.audit_trail_pass(NOW) == 2
        finally:
            E.AUDIT["batch"] = 150
    mut("batch cap", "audit_trail_pass", 'if new >= AUDIT["batch"]:', "if False:", cap)

    def off():
        settings({"audit_trail_off": True}); E.store_x("drop table if exists audit_trail")
        try:
            return E.audit_trail_pass(NOW) == 0
        finally:
            settings()
    mut("kill switch ignored", "audit_trail_pass", " or not audit_trail_on() or", " or", off)

    def refresh():
        E.store_x("drop table if exists audit_trail"); E.store_x("delete from panel"); d = E._panel_day()
        put("real", d, [combo(80)]); E.audit_trail_pass(NOW)
        put("real", d, [combo(80, result="won")])
        return E.audit_trail_pass(NOW + 10) == 1 and E.store_rows("select exit from audit_trail")[0]["exit"] == "settle"
    mut("outcome never refreshed", "audit_trail_pass", "if out == have[key] or", "if True or", refresh)
    def trimmed():
        E.store_x("drop table if exists audit_trail"); E.store_x("delete from panel"); put("real", E._panel_day(), [combo(90 + i) for i in range(3)])
        E.audit_trail_pass(NOW)
        E.store_x("update audit_trail set ts=?", (NOW - 400 * 86400,)); E.AUDIT_RUN["trim"] = 0.0
        E._audit_trim(NOW)
        return E.store_rows("select count(*) n from audit_trail")[0]["n"] == 0
    mut("trim keeps everything", "_audit_trim", "delete from audit_trail where ts < ?", "delete from audit_trail where ts < 0 and ?", trimmed)

    E.store_x("create table if not exists sell_log(ts real, ticker text, result text, why text, offer real, cost real, pays real, frac real, held real)")
    lt = {"league": "NBA", "why": E.ltt_item_why("E2_drift")}
    rec = [[time.time() - 10 * i, 1.0 if i in (1, 4, 7) else -5.0] for i in range(9)]
    real_ll = E.ltt_load
    E.ltt_load = lambda: {"tally": {"nba|E2_drift": {"n": 60, "wins": 3, "net_c": -33.0, "recent": rec}}}
    mut("audit brake is the old halving", "_audit_ltt", 'k = ltt_brake_k(t, time.time(), ltt_pool_tally({"tally": tally}, strat))', 'k = min(3, tn // LTT["back_n"])', lambda: E._audit_ltt(lt) == "k=1.00 n=60")
    E.ltt_load = real_ll
    d1 = E._panel_day(NOW)
    rw = [{"ts": NOW}]
    mut("paper bet takes a real sale", "_audit_pick_sale", 'not str(mode).startswith("real") or ', "", lambda: E._audit_pick_sale("paper", d1, rw, {d1}) is None)
    mut("sale from before the bet's day", "_audit_pick_sale", "sd >= day and", "True and", lambda: E._audit_pick_sale("real", d1, [{"ts": NOW - 3 * 86400}], {d1}) is None)
    mut("sale after a later re-buy", "_audit_pick_sale", "(hi is None or sd < hi)", "True", lambda: E._audit_pick_sale("real", E._panel_day(NOW - 3 * 86400), rw, {E._panel_day(NOW - 3 * 86400), d1}) is None)

    def guard():
        E.store_x("drop table if exists audit_trail"); E.store_x("delete from panel"); put("real", E._panel_day(), [combo(96)])
        real_ok = E.dbg_record_ok; E.dbg_record_ok = lambda: False
        try:
            return E.audit_trail_pass(NOW) == 0
        finally:
            E.dbg_record_ok = real_ok
    mut("size guard ignored", "audit_trail_pass", " or not dbg_record_ok():", ":", guard)
    seed_t = {"n": 31, "wins": 15, "net_c": -1.0}
    mut("seed loses the win share", "_ltt_seed", "wm = int(round(w * m / float(n)))", "wm = 0", lambda: E.ltt_brake_k(seed_t, NOW) == 0.0)
    mut("seed bunches the wins first", "_ltt_seed", "if acc >= 1.0 - 1e-9:", "if _i < wm:", lambda: sum(1 for _t, c in E._ltt_seed(seed_t, NOW)[-3:] if c > 0) >= 1 and E.ltt_brake_k(seed_t, NOW) == 0.0)


for nm, fn in (("A", A), ("B", B), ("C", C), ("D", D), ("E", Eg), ("G", G), ("F", F)):
    section(nm, fn)
