# CHECK: group=engine
# Double-down split accounting (RECORD ONLY): a doubled position's original order and add-on order each get their own `pl_split`.
#  A  `_panel_split_pl`: shares the ledger row's payout by contracts and its cost by stake; the two add up to the row's real profit; sold rows too
#  B  fail closed: unfinished / mismatched ledger, a second add-on, no add-on, junk numbers, a single order all return None; never raises
#  C  `panel_settle` writes only the new fields: pl, pl_real, pl_src are untouched by the split
#  D  report tool: counts and percentages only, no dollars, unreadable history says so
#  E  source scan: nothing that buys, sells, sizes, ranks or gates reads the split fields
import os, tempfile, importlib.util, json, traceback, time
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
REPO = os.environ.get("REPO") or os.path.abspath("../..")
ok = lambda n, c, *why: print(("PASS " if c else "FAIL ") + n + ("" if c or not why else f" {why}"))


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    m.store_open(os.path.join(tempfile.mkdtemp(), "h.db")); m.HERE = tempfile.mkdtemp()
    return m


E = load("wahome/engine.py", "E")
ENG = open("wahome/engine.py", encoding="utf-8").read()
T = "KXMVE-DD1"


def section(name, fn):
    try:
        fn()
    except Exception:
        print("FAIL " + name + " raised: " + traceback.format_exc().strip().splitlines()[-1])


def ledger(cost, back, status="won", sell_fees=0.0):
    E._ledger_table()
    E.store_x("delete from ledger where ticker=?", (T,))
    E.store_x("insert into ledger(ticker, cost, back, sell_fees, status) values(?,?,?,?,?)", (T, cost, back, sell_fees, status))


def item(id_, stake, pays, dd=False, **kw):
    c = {"id": id_, "kind": "combo", "state": "bought", "market": T, "stake": stake, "pays": pays, "result": "won", "pl": 1.0}
    if dd:
        c["doubledown"] = True
    c.update(kw)
    return c


def A():
    orig, add = item("o", 4.0, 10.0), item("d", 1.0, 2.5, dd=True)
    g = {T: [orig, add]}
    ledger(5.0, 12.5)                                                   # won: 12.5 back on 12.5 contracts, 5.0 cost
    o, a = E._panel_split_pl(orig, g), E._panel_split_pl(add, g)
    ok("A1 original share", o == {"pl_split": 6.0, "split_role": "original", "split_src": "ledger_pro_rata"}, o)
    ok("A2 add-on share", a == {"pl_split": 1.5, "split_role": "addon", "split_src": "ledger_pro_rata"}, a)
    ok("A3 the two add up to the row's real profit", abs(o["pl_split"] + a["pl_split"] - 7.5) < 0.011)
    ledger(5.0, 0.0, "lost")
    o, a = E._panel_split_pl(orig, g), E._panel_split_pl(add, g)
    ok("A4 lost: each loses its own stake", o["pl_split"] == -4.0 and a["pl_split"] == -1.0, (o, a))
    ledger(5.1, 6.0, "sold", sell_fees=0.1)                              # sold early: opening cost 5.0, fee 0.1 in the cost
    o, a = E._panel_split_pl(orig, g), E._panel_split_pl(add, g)
    ok("A5 sold early: sale shared by contracts, cost by stake, sums to row profit", abs(o["pl_split"] + a["pl_split"] - 0.9) < 0.011 and a["split_role"] == "addon", (o, a))


def B():
    orig, add = item("o", 4.0, 10.0), item("d", 1.0, 2.5, dd=True)
    g = {T: [orig, add]}
    ledger(5.0, 12.5)
    S = E._panel_split_pl
    ok("B1 no result yet -> None", S(dict(orig, result=None), g) is None)
    ok("B2 not bought -> None", S(dict(orig, state="skipped"), g) is None)
    ok("B3 single order (no add-on) -> None", S(orig, {T: [orig]}) is None and S(orig, {}) is None and S(orig, None) is None)
    ok("B4 two add-ons -> None", S(orig, {T: [orig, add, dict(add, id="d2")]}) is None)
    ok("B5 two originals -> None", S(orig, {T: [orig, dict(orig, id="o2"), add]}) is None)
    ok("B6 item not in the group -> None", S(item("zz", 4.0, 10.0), g) is None)
    ledger(5.0, 12.5, "pending")
    ok("B7 unfinished ledger row -> None", S(orig, g) is None)
    ledger(9.0, 12.5)
    ok("B8 ledger cost does not match the two stakes (another buy shares the row) -> None", S(orig, g) is None)
    E.store_x("delete from ledger where ticker=?", (T,))
    ok("B9 no ledger row -> None", S(orig, g) is None)
    ledger(5.0, 12.5)
    for bad in (dict(stake="x"), dict(stake=0), dict(pays=None), dict(pays=float("nan")), dict(stake=float("inf"))):
        ok("B10 junk %s -> None" % list(bad)[0], S(orig, {T: [dict(orig, **bad), add]}) is None)
    ok("B11 never raises on junk", S(None, g) is None and S({}, None) is None and S("x", 3) is None)


def C():
    day = E._panel_day(time.time())
    orig = item("o", 4.0, 10.0, result=None, pl=None)
    add = item("d", 1.0, 2.5, dd=True, result=None, pl=None)
    ledger(5.0, 12.5)
    E._panel_table()
    for mode, c in (("real", orig), ("real#dd", add)):
        E.store_x("insert or replace into panel(day, mode, ts, status, body) values(?,?,?,?,?)",
                  (day, mode, time.time(), "approved", json.dumps({"at": time.time(), "items": [dict(c, result="won", pl=2.0, pl_src="fills", pl_real=2.0)]})))
    E.fetch_results = lambda tickers: {}
    E.can_trade = lambda: False
    E.panel_settle()
    rows = {r["mode"]: json.loads(r["body"])["items"][0] for r in E.store_rows("select mode, body from panel where day=?", (day,))}
    ok("C1 both orders carry their own split", rows["real"].get("pl_split") == 6.0 and rows["real#dd"].get("pl_split") == 1.5, rows)
    ok("C2 pl, pl_real and pl_src are untouched", all(r["pl"] == 2.0 and r["pl_real"] == 2.0 and r["pl_src"] == "fills" for r in rows.values()), rows)
    ok("C3 roles", rows["real"]["split_role"] == "original" and rows["real#dd"]["split_role"] == "addon")


def D():
    spec = importlib.util.spec_from_file_location("R", os.path.join(REPO, "tools", "dd_split_report.py"))
    R = importlib.util.module_from_spec(spec); spec.loader.exec_module(R)
    s = R.summarize([{"items": [{"split_role": "original", "pl_split": 6.0, "stake": 4.0}, {"split_role": "addon", "pl_split": -1.0, "stake": 1.0},
                                {"split_role": "addon", "pl_split": "x", "stake": 1.0}, {"split_role": "other", "pl_split": 1, "stake": 1}, {"pl_split": 1}]}, None])
    ok("D1 summary", s["original"] == {"n": 1, "wins": 1, "ret_pct": 150.0} and s["addon"] == {"n": 1, "wins": 0, "ret_pct": -100.0}, s)
    import io, contextlib
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        R.main(["--db", "/nonexistent/x.db"])
    ok("D2 unreadable history says so and prints no dollars", "RESULT dd_split_counts unreadable" in buf.getvalue() and "$" not in buf.getvalue())
    src = open(os.path.join(REPO, "tools", "dd_split_report.py"), encoding="utf-8").read()
    ok("D3 report opens history read-only", "mode=ro" in src)


def E_():
    names = ("pl_split", "split_role", "split_src")
    allowed = ("_panel_split_pl", "panel_settle", "dd_split_overrides", "dd_hold_pairs")   # the loss-limit reader (t_dd_split_loss_limit.py) may read it too
    def fn_at(p):
        k = ENG.rfind("\ndef ", 0, p)
        return ENG[k + 5:ENG.index("(", k)] if k >= 0 else ""
    stray = sorted({fn_at(m) for n in names for m in [i for i in range(len(ENG)) if ENG.startswith(n, i)]} - set(allowed))
    ok("E1 split fields are read only by the recorder and settle", not stray, stray)
    for fn in ("combo_decide", "chooser_dd_pick", "chooser_dd_act", "chooser_dd_decide", "chooser_dd_quote_gate", "panel_pl", "panel_record", "_fa_sized"):
        i = ENG.find("def %s(" % fn)
        j = ENG.find("\ndef ", i + 5)
        ok("E2 %s does not read the split" % fn, i < 0 or not any(n in ENG[i:j] for n in names))


for n, f in (("A", A), ("B", B), ("C", C), ("D", D), ("E", E_)):
    section(n, f)
