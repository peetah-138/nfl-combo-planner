# CHECK: group=engine
# Slate PR 4c (RECORD ONLY): the slate's own chance drift (plan chance/price vs live) copied onto `slate_manage_shadow` rows.
#  A  `slate_reprice_drift`: planned vs live numbers, junk / missing / out-of-range stay None, never raises
#  B  the recorder carries the drift onto a held slate piece's row; the chooser's own row is unchanged; a failing drift never loses the row
#  C  the table gets the new columns (fresh and older table), flush writes them, report prints counts/averages only with RESULT line
#  D  source scan: nothing that buys, sells, sizes or re-prices reads the drift columns
import os, tempfile, importlib.util, copy, traceback, re, sys
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
REPO = os.environ.get("REPO") or os.path.abspath("../..")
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


def reset():
    E.CFG.update(slate_manage=True, chooser_shadow=True)
    E.shared_flag = lambda key, default=True, strict=False: bool(E.CFG.get(key, default))
    E.ROLE_BACKUP = False
    E.SM_BUF["rows"].clear(); E.SM_BUF["ddl"] = None
    E.CH_BUF["rows"].clear(); E.CH_BUF["seen"].clear(); E.CH_BUF["ddl"] = None
    E.SALLOC["buf"].clear()
    E.MINE["hold"] = {"CT1": {"need": [(("yes", "LEG1"), "")]}}
    E.SALLOC["buf"][("2026-12-03", "nfl", "k1")] = {"wk": "2026-12-03", "league": "nfl", "key": "k1", "bet_type": "small", "tickers": "LEG1",
        "games": "EV1", "bought": 1, "picked": 1, "rank": 2, "share_pct": 8.5, "games_n": 14, "covered_n": 9, "picks_n": 5, "ts": NOW,
        "chance": 0.30, "cost": 0.25}
    for tb in ("slate_manage_shadow", "chooser_shadow"):
        E.store_x("drop table if exists " + tb)


def crow(**kw):
    r = {"ts": NOW, "ticker": "CT1", "kind": "combo", "side": "yes", "league": "nfl", "would_do": "SELL", "rules_did": "HOLD", "reason": "x", "q": 0.4,
         "cost_c": 20.0, "bid_c": 60.0, "ev_hold": 20.0, "ev_sell": 40.0, "ev_hedge": None, "ev_cut": None, "live": 1, "rule_v": None, "acted": 0}
    r.update(kw)
    return r


def A():
    d = E.slate_reprice_drift({"chance": 0.30, "cost": 0.25}, {"q": 0.40, "cost_c": 20.0})
    ok("A1 drift_q is live minus planned chance, slip_c is paid minus planned price", d == {"plan_q": 0.30, "plan_cost_c": 25.0, "drift_q": 0.1, "slip_c": -5.0}, d)
    for name, sal, row in (("missing", {}, {}), ("junk", {"chance": "x", "cost": None}, {"q": "y", "cost_c": object()}),
                           ("nan", {"chance": float("nan"), "cost": float("inf")}, {"q": float("nan"), "cost_c": float("inf")}),
                           ("range", {"chance": 2, "cost": 5}, {"q": -1, "cost_c": 500})):
        d = E.slate_reprice_drift(sal, row)
        ok("A2 %s stays None" % name, all(v is None for v in d.values()), d)
    ok("A3 half known: only the known side", E.slate_reprice_drift({"chance": 0.3}, {"q": 0.5})["drift_q"] == 0.2
       and E.slate_reprice_drift({"chance": 0.3}, {"q": 0.5})["slip_c"] is None)
    ok("A4 never raises on non-dicts", E.slate_reprice_drift(None, None)["drift_q"] is None)


def B():
    reset()
    row = crow(); before = copy.deepcopy(row)
    E._chooser_put("rows", row, ("r", "CT1"), NOW)
    r = (E.SM_BUF["rows"] or [{}])[0]
    ok("B1 held slate piece row carries the drift", r.get("plan_q") == 0.30 and r.get("drift_q") == 0.1 and r.get("slip_c") == -5.0, r)
    ok("B2 chooser row unchanged", row == before)
    reset()
    real = E.slate_reprice_drift
    E.slate_reprice_drift = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("boom"))
    try:
        E._chooser_put("rows", crow(), ("r", "CT1"), NOW)
        ok("B3 a failing drift never changes the chooser row (slate row may be skipped)", len(E.CH_BUF["rows"]) == 1)
    finally:
        E.slate_reprice_drift = real


def C():
    reset()
    E._chooser_put("rows", crow(), ("r", "CT1"), NOW)
    ok("C1 flush writes", E.slate_manage_flush(NOW) == 1)
    rows = E.store_rows("select plan_q, plan_cost_c, drift_q, slip_c from slate_manage_shadow")
    ok("C2 columns hold the drift", len(rows) == 1 and rows[0]["drift_q"] == 0.1 and rows[0]["plan_cost_c"] == 25.0, rows)
    reset()
    E.store_x("create table slate_manage_shadow(id integer primary key autoincrement, ts real, ticker text, kind text, wk text, slate_lg text, league text, key text, bet_type text, games text, would_do text, q real, cost_c real, bid_c real, ev_hold real, ev_sell real, ev_hedge real, ev_cut real, live integer, rule_v integer, picked integer, rank integer, share_pct real, games_n integer, covered_n integer, picks_n integer, out integer, held_c real, chooser_c real, gain_c real, scored integer)")
    ok("C3 older table gets the columns", E._sm_table() and {"plan_q", "plan_cost_c", "drift_q", "slip_c"} <= {c["name"] for c in E.store_rows("pragma table_info(slate_manage_shadow)")})
    sys.path.insert(0, os.path.join(REPO, "tools"))
    import slate_manage_report as R
    rows = [{"ts": NOW, "slate_lg": "nfl", "league": "nfl", "would_do": "SELL", "live": 1, "drift_q": 0.1, "slip_c": -5.0, "scored": 1, "gain_c": 3.0, "games": "EV1"},
            {"ts": NOW, "slate_lg": "nfl", "league": "nfl", "would_do": "HOLD", "live": 1, "drift_q": None, "slip_c": 4.0, "scored": 0}]
    out = R.render(E, rows, set())
    ok("C4 report has the drift section and RESULT line", "fill slippage" in out and "RESULT slate_reprice_counts rows=2 with_chance_drift=1 with_fill_slip=2" in out, out[-400:])
    ok("C5 report shows no dollars", "$" not in out.split("fill slippage")[1])


def D():
    cols = ("plan_q", "plan_cost_c", "drift_q", "slip_c")
    bad = [m.start() for c in ("plan_q", "plan_cost_c") for m in re.finditer(r"\b%s\b" % c, ENG)]
    ok_fns = ("slate_reprice_drift", "_sm_table", "slate_manage_flush", "slate_manage_note")
    def fn_at(p):
        k = ENG.rfind("\ndef ", 0, p)
        return ENG[k + 5:ENG.index("(", k)] if k >= 0 else ""
    stray = sorted({fn_at(p) for p in bad if not (ENG.index("SM_PLAN = ") <= p < ENG.index("def slate_reprice_drift")) and fn_at(p) not in ok_fns})
    ok("D1 drift column names appear only in the recorder, table and flush", not stray, stray)
    for fn in ("_chooser_allowed", "combo_decide", "chooser_dd_pick", "chooser_dd_act", "salloc_pick", "sml_ok"):
        i = ENG.find("def %s(" % fn)
        j = ENG.find("\ndef ", i + 5)
        ok("D2 %s does not read the drift" % fn, i < 0 or not any(c in ENG[i:j] for c in cols + ("slate_reprice_drift",)))


for n, f in (("A", A), ("B", B), ("C", C), ("D", D)):
    section(n, f)
