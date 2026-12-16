# CHECK: group=engine
# Soccer forward log (sfw_* in the engine, soccer_fwd_pass / soccer_fwd_loop in the watcher, tools/soccer_fwd_report.py). MEASURE ONLY.
#  A  exact row values, the study's clock buckets, home from the snapshot only (never guessed), frozen at kickoff
#  B  kill switch soccer_fwd_off: default ON, True/junk/unreadable = no rows; spacing; row budget
#  C  the block touches no order, key, balance or other table; registered in all the places
#  D  settled results are marked from Kalshi's own result of the home market
#  E  the watcher pass and loop
#  F  tools/soccer_fwd_report.py: net edge, day-resampled bounds, verdict lines, read-only, fee equals the engine's single_fee
#  G  mutants: deliberately broken copies are caught
import os, re, json, tempfile, sqlite3, importlib.util, traceback, threading, datetime as dt
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
spec = importlib.util.spec_from_file_location("E", "wahome/engine.py"); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
DBP = os.path.join(tempfile.mkdtemp(), "h.db")
E.store_open(DBP); E.HERE = tempfile.mkdtemp()
ok = lambda n, c, *why: print(("PASS " if c else "FAIL ") + n + ("" if c or not why else f" {why}"))
REPO = os.environ.get("REPO") or os.path.abspath("../..")
ENG = open(os.path.join(REPO, "nfl_combo_planner.py")).read()
WAT = open(os.path.join(REPO, "watcher", "combo_watcher.py")).read()
RPT = open(os.path.join(REPO, "tools", "soccer_fwd_report.py")).read()
# 2027-01-15 12:00 UTC is winter: the UK clock equals UTC, so UTC hours read straight as evening / afternoon / early
DAY = dt.datetime(2027, 1, 15, tzinfo=dt.timezone.utc).timestamp()
NOW = DAY + 8 * 3600
EV = "KXEPLGAME-27JAN15ARSCHE"
ARS, CHE = "Arsenal", "Chelsea"
KICK = DAY + 19.5 * 3600


def iso(ts):
    return dt.datetime.fromtimestamp(ts, dt.timezone.utc).isoformat()


def snap(kick=KICK, ha=1, hc=0):
    return {"games": {ARS: [{"start": iso(kick), "home": ha}], CHE: [{"start": iso(kick), "home": hc}]}}


def games(ev=EV, hb=0.24, ha=0.27, ab=0.50, aa=0.53, fair=0.22, src="odds service"):
    return {ev: [
        {"event": ev, "ticker": ev + "-ARS", "p": ha, "bid": hb, "pick": "Arsenal", "book_name": ARS, "fair": fair, "src": src},
        {"event": ev, "ticker": ev + "-CHE", "p": aa, "bid": ab, "pick": "Chelsea", "book_name": CHE, "fair": 0.55, "src": src},
        {"event": ev, "ticker": ev + "-TIE", "p": 0.25, "bid": 0.22, "pick": "Draw", "tie": True}]}


def reset(off=None, kick=KICK):
    E.SFW["last"].clear(); E.SFW["tbl"] = None
    E.store_x("drop table if exists soccer_fwd")
    E.KICKOFF.clear(); E.KICKOFF[EV] = iso(kick)
    p = os.path.join(tempfile.mkdtemp(), "saved.json")
    if off is not None:
        open(p, "w").write(off if isinstance(off, str) else json.dumps({"soccer_fwd_off": off}))
    E.MAIN_SAVED = p
    E.CFG["soccer_fwd_off"] = False


def rows():
    return [dict(r) for r in E.store_rows("select * from soccer_fwd order by id")] if E.store_rows(
        "select name from sqlite_master where name='soccer_fwd'") else []


def section(name, fn):
    try:
        fn()
    except Exception:
        print("FAIL " + name + " raised: " + " | ".join(traceback.format_exc().strip().splitlines()[-3:]))


def a_values():
    reset()
    plan = E.sfw_plan(games(), snap(), NOW)
    ok("A one match planned with the HOME side's ticker", len(plan) == 1 and plan[0]["home_ticker"] == EV + "-ARS", plan)
    ok("A one row written", E.sfw_write(plan, NOW) == 1 and len(rows()) == 1)
    r = rows()[0]
    ok("A cents, bucket, league, fair chance exact",
       (r["h_bid"], r["h_ask"], r["a_bid"], r["a_ask"], r["fair_h"], r["bucket"], r["lg"], r["result"], r["n_obs"]) == (24, 27, 50, 53, 22, "evening", "epl", None, 1), r)
    ok("A the kickoff is stored in UTC seconds, mins to kickoff right", r["kt"] == KICK and abs(r["mins"] - 690.0) < 0.1, r)
    reset()
    ok("A away side flagged home instead: the other ticker is the home one",
       E.sfw_plan(games(), snap(ha=0, hc=1), NOW)[0]["home_ticker"] == EV + "-CHE")
    ok("A home unknown on both sides: never guessed, left out", E.sfw_plan(games(), {"games": {ARS: [{"start": iso(KICK)}], CHE: [{"start": iso(KICK)}]}}, NOW) == [])
    ok("A both flagged home: left out", E.sfw_plan(games(), snap(ha=1, hc=1), NOW) == [])
    ok("A no snapshot: left out", E.sfw_plan(games(), None, NOW) == [])
    ok("A a snapshot game 2 days away does not count", E.sfw_plan(games(), snap(kick=KICK + 2 * 86400), NOW) == [])
    ok("A no sportsbook source: fair chance is None, row still kept", E.sfw_plan(games(src=None), snap(), NOW)[0]["fair_h"] is None)
    ok("A crossed book (bid above ask) left out", E.sfw_plan(games(hb=0.40, ha=0.27), snap(), NOW) == [])
    ok("A started match left out", E.sfw_plan(games(), snap(), KICK + 60) == [])
    ok("A match a week away left out", E.sfw_plan(games(), snap(), KICK - 7 * 86400) == [])
    for hour, want in ((9, "early"), (14.5, "early"), (15, "afternoon"), (18.5, "afternoon"), (19, "evening"), (21, "evening")):
        ok(f"A UK clock {hour} -> {want}", E.sfw_bucket(DAY + hour * 3600)[1] == want)
    summer = dt.datetime(2027, 7, 15, 18, 30, tzinfo=dt.timezone.utc).timestamp()      # 19:30 in London
    ok("A summer: 18:30 UTC is 19:30 in London = evening", E.sfw_bucket(summer)[1] == "evening")
    ok("A a bad time gives (None, None)", E.sfw_bucket("junk") == (None, None))
    reset()
    pl = E.sfw_plan(games(), snap(), NOW)
    E.sfw_write(pl, NOW)
    pl2 = E.sfw_plan(games(hb=0.25, ha=0.28), snap(), NOW + 700)
    E.sfw_write(pl2, NOW + 700)
    r = rows()
    ok("A a refresh updates the same row (one row per match, n_obs 2, new price)", len(r) == 1 and r[0]["n_obs"] == 2 and r[0]["h_bid"] == 25 and r[0]["ts_first"] == NOW, r)
    ok("A at kickoff nothing is written or changed", E.sfw_write(pl2, KICK + 5) == 0 and rows()[0]["h_bid"] == 25)
    E.store_x("update soccer_fwd set result=1")
    E.sfw_write(E.sfw_plan(games(hb=0.30, ha=0.33), snap(), NOW + 1500), NOW + 1500)
    ok("A a price change never touches the settled result", rows()[0]["result"] == 1)


def b_switch_budget():
    reset(off=True)
    ok("B switch True -> off, no rows", not E.sfw_on() and E.sfw_write(E.sfw_plan(games(), snap(), NOW), NOW) == 0 and rows() == [])
    reset(off='{"soccer_fwd_off": "no"}')
    ok("B a junk value reads as off", not E.sfw_on())
    reset(off="not json at all {")
    ok("B an unreadable settings file reads as off", not E.sfw_on())
    reset(off=False)
    ok("B False -> on", E.sfw_on())
    reset()
    ok("B the shipped default is recording ON", E.CFG["soccer_fwd_off"] is False and E.sfw_on())
    reset()
    ok("B spacing: a second plan inside `every` is empty", (E.sfw_write(E.sfw_plan(games(), snap(), NOW), NOW), E.sfw_plan(games(), snap(), NOW + 5))[1] == [])
    big = {}
    for i in range(80):
        ev = f"KXEPLGAME-27JAN15T{i:02d}A"
        big.update(games(ev))
        E.KICKOFF[ev] = iso(KICK + i)
    sn = {"games": {ARS: [{"start": iso(KICK), "home": 1}], CHE: [{"start": iso(KICK), "home": 0}]}}
    ok("B at most pass_rows matches per pass", len(E.sfw_plan(big, sn, NOW)) == E.SFW["pass_rows"])
    reset()
    old = E.dbg_record_ok
    E.dbg_record_ok = lambda: False
    try:
        ok("B the history size guard pauses the writes", E.sfw_write(E.sfw_plan(games(), snap(), NOW), NOW) == 0)
    finally:
        E.dbg_record_ok = old
    reset()
    E.sfw_write(E.sfw_plan(games(), snap(), NOW), NOW)
    old_days = E.SFW["keep_days"]
    E.store_x("update soccer_fwd set ts=?", (NOW - 600 * 86400,))
    E.KICKOFF["KXEPLGAME-27JAN15OTHER"] = iso(KICK)
    E.sfw_write(E.sfw_plan(games("KXEPLGAME-27JAN15OTHER"), snap(), NOW), NOW)
    ok("B rows older than keep_days are pruned", old_days == 540 and all(r["ts"] > NOW - 540 * 86400 for r in rows()))
    ok("B the guard knows the table (trim spec)", any(s[0] == "soccer_fwd" for s in E._dbg_specs()))


def c_isolation():
    a = ENG.index("# ================================================================ Soccer forward log (measure only)")
    b = ENG.index("# ================================================================ Thin-league edge recorder")
    blk = ENG[a:b]
    outside = ENG.replace(blk, "")
    code = "\n".join(l for l in blk.split("\n") if not l.lstrip().startswith("#"))
    outside_code = re.sub(r"[^\n]*soccer_fwd_off[^\n]*", "", outside)
    outside_code = re.sub(r"[^\n]*\"soccer_fwd\"[^\n]*", "", outside_code)
    ok("C nothing outside the block reads the table or calls its functions",
       not re.search(r"\bsoccer_fwd\b|\bsfw_(on|plan|write|resolve|bucket)\b|\bSFW(_BUCKETS|_STUDY)?\b|_sfw_(tables|cents)", outside_code))
    ok("C inside the block only the resolver and the prune's subquery read the table", len(re.findall(r"select[^\"']*from soccer_fwd", code, re.I)) == 2)
    ok("C it never writes another table", not re.search(r"(insert|update|delete)[^\n\"']*(price_path|sig_|live_fairs|closes|bp_|panel|quotes|pm_shadow|thin_edge|xvenue)", code, re.I))
    ok("C no dollar, balance, key, order or POST words in the block", not re.search(r"dollar|usd|balance|\$|wallet|api_key|secret|\.post\(|_signed|kalshi_send|accept_offer|place_order|buy_single", code, re.I))
    ok("C the block makes no request of its own", "requests." not in code)
    sj = open(os.path.join(REPO, "watcher", "spa", "settings.js")).read()
    ok("C registered in CFG, SHARED_KEYS, synced tuple, both watcher lists, settings page, switch() row, settings.js",
       "soccer_fwd_off" in E.CFG and "soccer_fwd_off" in E.SHARED_KEYS and re.search(r"\([^)]*\"xvenue_rec_off\"[^)]*\"soccer_fwd_off\"", ENG, re.S) is not None
       and WAT.count('"soccer_fwd_off"') >= 2 and 'switch("soccer_fwd_off"' in ENG and "tgl('soccer_fwd_off'" in sj)
    loop = WAT[WAT.index("def soccer_fwd_pass"):WAT.index("def xv_window_open")]
    wout = WAT.replace(loop, "")
    wout = re.sub(r"[^\n]*soccer_fwd_loop[^\n]*", "", wout)
    wout = re.sub(r"[^\n]*soccer_fwd_off[^\n]*", "", wout)
    ok("C the watcher outside the pass and loop never mentions the recorder", not re.search(r"soccer_fwd|\bsfw_(on|plan|write|resolve)\b|\bSFW\b", wout))
    ok("C the loop has no order, key or POST calls", not re.search(r"requests\.post|\.post\(|kalshi_send|accept_offer|place_order|buy_single|_signed", loop))
    ok("C the report has no write, network or engine import", not re.search(r"\.post\(|requests|urllib|import nfl_combo", RPT) and "mode=ro" in RPT
       and all(x.lstrip().lower().startswith(("select", "f\"select")) for x in re.findall(r"execute\(([^\n]*)", RPT)))


def d_resolve():
    reset()
    E.sfw_write(E.sfw_plan(games(), snap(), NOW), NOW)
    real = E.fetch_results
    seen = []
    E.fetch_results = lambda tk: (seen.append(sorted(tk)) or {EV + "-ARS": "yes"})
    try:
        too_soon = E.sfw_resolve(KICK + 600)
        n = E.sfw_resolve(KICK + 8 * 3600)
    finally:
        E.fetch_results = real
    ok("D nothing is asked about a match that cannot be over", too_soon == 0 and seen == [[EV + "-ARS"]], seen)
    ok("D home yes -> 1", n == 1 and rows()[0]["result"] == 1)
    reset()
    E.sfw_write(E.sfw_plan(games(), snap(), NOW), NOW)
    E.fetch_results = lambda tk: {EV + "-ARS": "no"}
    try:
        E.sfw_resolve(KICK + 8 * 3600)
    finally:
        E.fetch_results = real
    ok("D home no (a draw or an away win) -> 0", rows()[0]["result"] == 0)
    reset()
    E.sfw_write(E.sfw_plan(games(), snap(), NOW), NOW)
    E.fetch_results = lambda tk: {}
    try:
        E.sfw_resolve(KICK + 4 * 86400)
    finally:
        E.fetch_results = real
    ok("D never settled after 3 days -> -1", rows()[0]["result"] == -1)
    reset(off=True)
    E.fetch_results = lambda tk: (_ for _ in ()).throw(AssertionError("asked"))
    try:
        ok("D off: the resolver asks nothing", E.sfw_resolve(KICK + 8 * 3600) == 0)
    finally:
        E.fetch_results = real


def e_watcher():
    ns = {"time": __import__("time")}
    exec(WAT[WAT.index("def soccer_fwd_pass"):WAT.index("def xv_window_open")].split("def soccer_fwd_loop")[0], ns)
    pas = WAT.split("def soccer_fwd_pass")[1].split("def soccer_fwd_loop")[0]
    ok("E every odds.get is cached=True with a blank key", pas.count('odds.get("soccer", "", cached=True)') == 2 and pas.count("odds.get(") == 2)
    ok("E the Kalshi read holds no lock", pas.index("with odds.lock") < pas.index("markets = [") < pas.rindex("with odds.lock"))
    ok("E the kill switch is checked before any lock", pas.index("sfw_on()") < pas.index("with odds.lock"))
    loop = WAT.split("def soccer_fwd_loop")[1].split("def xv_window_open")[0]
    ok("E the loop swallows errors and backs off on HTTP errors", "except Exception as err" in loop and "pm_backoff_secs(err)" in loop)
    ok("E the loop writes and resolves", "sfw_write(plan)" in loop and "sfw_resolve()" in loop)
    ok("E one thread start", WAT.count("target=soccer_fwd_loop") == 1)
    held = []

    class Odds:
        lock = threading.RLock()

        def __init__(self, kick):
            self.calls, self.kick = [], kick

        def get(self, code, key, cached=False):
            self.calls.append((code, key, cached)); return {"kick": 1}

        def soonest(self, snap_):
            return self.kick

    class H:
        SFW = E.SFW; LEAGUES = {"soccer": {"series": "KXEPLGAME,KXLALIGAGAME"}}
        sfw_on = staticmethod(lambda: True); sfw_write = staticmethod(lambda *a: 0)
        sfw_plan = staticmethod(lambda games, snap_, now: ["plan"])
        week_games = staticmethod(lambda m: ({}, None, None))
        attach_fair = staticmethod(lambda g, b: None); load_book_state = staticmethod(lambda s: {})
        fetch_series_raw = staticmethod(lambda *a, **k: (held.append(("lock_held", Odds.lock._is_owned())) or []))

    o = Odds(NOW + 9 * 86400)
    ok("E no match within a day -> [] and no Kalshi read", ns["soccer_fwd_pass"](o, H, NOW) == [] and held == [], o.calls)
    o = Odds(NOW + 3600)
    ok("E a match soon -> the plan, both series read with NO lock held", ns["soccer_fwd_pass"](o, H, NOW) == ["plan"] and held == [("lock_held", False)] * 2, held)

    class Off(H):
        sfw_on = staticmethod(lambda: False)
    o = Odds(NOW + 3600)
    ok("E killed -> no lock, no read", ns["soccer_fwd_pass"](o, Off, NOW) == [] and o.calls == [])
    ok("E an old engine without the recorder -> []", ns["soccer_fwd_pass"](Odds(NOW + 3600), type("Old", (), {}), NOW) == [])


def mk(day, net_win, lg="epl", bucket="evening", fair=22, hb=24, ha=27, ab=50, aa=53, res=0, kt=None):
    return ((DAY + day * 86400) if kt is None else kt, lg, bucket, hb, ha, ab, aa, fair, res)


def many(n, res=0, days=40, **k):
    return [mk(i % days, 0, res=res, **k) for i in range(n)]


def mix(n, days=40):
    """Home wins on a third of the matches, spread unevenly over days, so the day-resampled bounds have real spread."""
    return [mk((i * 7) % days, 0, res=1 if (i % 3 == 0 or (i * 7) % days < 6) else 0) for i in range(n)]


def load_report(old=None, new=None):
    src = RPT if old is None else RPT.replace(old, new)
    if old is not None and RPT.count(old) != 1:
        return None
    ns = {"__name__": "sr"}
    exec(compile(src, "soccer_fwd_report.py", "exec"), ns)
    return ns


def f_report():
    R = load_report()
    ok("F tool fee equals the engine's single_fee over a grid", all(abs(R["fee"](p / 100) - E.single_fee(p / 100)) < 1e-12 for p in range(1, 100)))
    ok("F fee at 50c is 1.75c", abs(R["fee"](0.5) - 0.0175) < 1e-12)
    ok("F tool constants equal the engine's study leagues", tuple(R["STUDY_LEAGUES"]) == tuple(E.SFW_STUDY) and R["FEE_RATE"] == E.FEE_RATE)
    n = R["net_cents"](24, False)       # pay 76c for NO, win 1: 100*(1 - .76 - fee(.76))
    ok("F buy NO at 1 - bid, home does not win: exact net", abs(n - 100 * (1 - 0.76 - 0.07 * 0.76 * 0.24)) < 1e-9, n)
    ok("F home wins: lose the price plus the fee", abs(R["net_cents"](24, True) - 100 * (-0.76 - 0.07 * 0.76 * 0.24)) < 1e-9)
    ok("F no bid or a 0/100 bid -> None", R["net_cents"](None, True) is None and R["net_cents"](0, True) is None and R["net_cents"](100, True) is None)
    rows_ = many(30) + [mk(3, 0, res=-1), mk(4, 0, res=None), mk(5, 0, hb=None)]
    ok("F unsettled, never-settled and no-price rows are not counted", len(R["prep"](rows_)) == 30)
    ms = R["prep"](many(60, res=0))
    c = R["cell"](ms)
    ok("F n, days, mean net for a cell where the home never wins", c["n"] == 60 and c["days"] == 40 and abs(c["mean"] - R["net_cents"](24, False)) < 1e-9 and c["win"] == 0.0, c)
    ok("F all identical outcomes: lower bound equals the mean", abs(c["lo"] - c["mean"]) < 1e-9 and abs(c["hi"] - c["mean"]) < 1e-9)
    ok("F under MIN_DAYS days: no bounds", R["cell"](R["prep"](many(20, days=3)))["lo"] is None)
    ok("F deterministic with a seed", R["cell"](R["prep"](many(60) + many(20, res=1)))["lo"] == R["cell"](R["prep"](many(60) + many(20, res=1)))["lo"])
    cm = R["cell"](R["prep"](mix(120)))
    ok("F a cell with real losses has lower < mean < upper", cm["lo"] < cm["mean"] < cm["hi"], cm)
    tg = R["prep"]([mk(1, 0), mk(2, 0, lg="mls"), mk(3, 0, fair=40), mk(4, 0, bucket="afternoon"), mk(5, 0, fair=None), mk(6, 0, lg="ligue1", fair=35)])
    ok("F target cell: evening + fair <= 35 + study league only (35 included, MLS / 40 / afternoon / no fair excluded)",
       [m["day"] for m in tg if R["is_target"](m)] == [int((DAY + 1 * 86400) // 86400), int((DAY + 6 * 86400) // 86400)])
    fav = {m["fav"] for m in R["prep"]([mk(1, 0, hb=24, ha=27, ab=50, aa=53), mk(2, 0, hb=60, ha=63, ab=20, aa=23), mk(3, 0, hb=40, ha=43, ab=41, aa=44)])}
    ok("F favourite from the Kalshi mids: away / home / even", fav == {"away favourite", "home favourite", "even"}, fav)
    txt, label = R["report"](many(60))
    ok("F report names the study and the verdict and has no dollar sign", "TARGET CELL" in txt and "VERDICT" in txt and "$" not in txt, txt[:200])
    ok("F small sample says KEEP MEASURING", label == "KEEP MEASURING" and "of 1500" in txt)
    ok("F verdict STOP at 400 with upper bound <= 0 (home keeps winning)", R["verdict"]({"n": 400, "lo": -9.0, "hi": -0.5})[0] == "STOP")
    ok("F verdict at 1500 with lower bound > 0 is KEEP MEASURING, gate met, never a setting change", "gate met" in R["verdict"]({"n": 1500, "lo": 0.4, "hi": 3.0})[1] and "never a setting change" in R["verdict"]({"n": 1500, "lo": 0.4, "hi": 3.0})[1])
    ok("F verdict at 1500 with lower bound <= 0 is STOP", R["verdict"]({"n": 1500, "lo": -0.4, "hi": 3.0})[0] == "STOP")
    ok("F verdict at 399 with upper <= 0 is still KEEP MEASURING", R["verdict"]({"n": 399, "lo": -9.0, "hi": -0.5})[0] == "KEEP MEASURING")
    ok("F verdict with no rows does not raise", R["verdict"](R["cell"]([]))[0] == "KEEP MEASURING")
    ok("F an empty log reports without raising", "n=0" in R["report"]([])[0])
    # end to end through a real file, opened read-only
    p = os.path.join(tempfile.mkdtemp(), "r.db")
    E.store_x("drop table if exists soccer_fwd")
    con = sqlite3.connect(p)
    con.execute("create table soccer_fwd(id integer primary key, ts real, ts_first real, event text, lg text, kt real, lh integer, bucket text, home_ticker text, h_bid integer, h_ask integer, a_bid integer, a_ask integer, fair_h integer, src text, sharp integer, mins real, n_obs integer, result integer)")
    for i, r in enumerate(many(30)):
        con.execute("insert into soccer_fwd(event, kt, lg, bucket, h_bid, h_ask, a_bid, a_ask, fair_h, result) values(?,?,?,?,?,?,?,?,?,?)", (f"e{i}",) + r[:3] + r[3:])
    con.commit(); con.close()
    before = open(p, "rb").read()
    ok("F loads a real file read-only and leaves it byte-identical", len(R["load"](p)) == 30 and open(p, "rb").read() == before)
    ok("F a missing file returns 1 and does not create it", R["main"](["--db", p + ".nope"]) == 1 and not os.path.exists(p + ".nope"))
    # the engine's real table works with the report's column list
    reset()
    E.sfw_write(E.sfw_plan(games(), snap(), NOW), NOW)
    E.store_x("update soccer_fwd set result=0")
    rr = R["load"](E.STORE["path"]) if E.STORE.get("path") else None
    ok("F the report's column list exists in the engine's table", rr is None or (len(rr) == 1 and rr[0][1] == "epl"), rr)


def mutated(name, old, new):
    import inspect
    src = inspect.getsource(getattr(E, name))
    if src.count(old) != 1:
        return None
    ns = dict(vars(E))
    exec(src.replace(old, new), ns)
    return ns[name]


def g_mutants():
    E.fetch_results = lambda tk: {EV + "-ARS": "yes"}          # the mutant copies are built from this: never the real network

    def caught(label, name, old, new, check):
        m = mutated(name, old, new)
        if m is None:
            ok(f"G mutant {label}: anchor text exists exactly once", False)
            return
        real = getattr(E, name)
        setattr(E, name, m)
        try:
            reset()
            res = check()
        except Exception:
            res = True
        finally:
            setattr(E, name, real)
            reset()
        ok(f"G mutant {label} is caught", bool(res))

    caught("kill switch ignored", "sfw_on", 'return kill_allows("soccer_fwd_off") is True', "return True",
           lambda: (reset(off=True), E.sfw_write(E.sfw_plan(games(), snap(), NOW), NOW) > 0)[1])
    caught("junk switch value reads as on", "sfw_on", 'kill_allows("soccer_fwd_off") is True', 'kill_allows("soccer_fwd_off") is not None',
           lambda: (reset(off='{"soccer_fwd_off": "no"}'), E.sfw_on())[1])
    caught("evening starts at 18:00", "sfw_bucket", "h < 19", "h < 18", lambda: E.sfw_bucket(DAY + 18.5 * 3600)[1] == "evening")
    caught("home guessed as the first team when unknown", "sfw_plan", "if not ok or sorted(f for f in flags if f is not None) != [0, 1]:", "if not ok:",
           lambda: len(E.sfw_plan(games(), {"games": {}}, NOW)) > 0)
    caught("started matches accepted", "sfw_plan", "if kt <= now or", "if", lambda: len(E.sfw_plan(games(), snap(), KICK + 60)) > 0)
    caught("spacing ignored", "sfw_plan", 'or now - SFW["last"].get(e, 0) < SFW["every"]', "",
           lambda: (E.sfw_write(E.sfw_plan(games(), snap(), NOW), NOW), len(E.sfw_plan(games(), snap(), NOW + 5)) > 0)[1])
    caught("crossed book accepted", "sfw_plan", "0 < bid <= s[\"p\"] < 1", "0 < bid < 1", lambda: len(E.sfw_plan(games(hb=0.40, ha=0.27), snap(), NOW)) > 0)
    caught("home and away tickers swapped", "sfw_plan", "if flags[0] == 1 else (teams[1], teams[0])", "if flags[0] == 0 else (teams[1], teams[0])",
           lambda: E.sfw_plan(games(), snap(), NOW)[0]["home_ticker"] != EV + "-ARS")
    caught("price changes after kickoff", "sfw_write", "if r.get(\"kt\", 0) > now]", "]",
           lambda: (E.sfw_write(E.sfw_plan(games(), snap(), NOW), NOW), E.sfw_write([dict(E.sfw_plan(games(hb=0.30, ha=0.33), snap(), NOW)[0])], KICK + 5), rows()[0]["h_bid"] != 24)[2])
    caught("resolver maps yes to 0", "sfw_resolve", "1 if out == \"yes\" else 0", "0 if out == \"yes\" else 1",
           lambda: (E.sfw_write(E.sfw_plan(games(), snap(), NOW), NOW), E.sfw_resolve(KICK + 8 * 3600), rows()[0]["result"] == 0)[2])
    # report mutants
    def rcaught(label, old, new, check):
        R = load_report(old, new)
        ok(f"G report mutant {label}: anchor exists once", R is not None)
        ok(f"G report mutant {label} is caught", R is not None and bool(check(R)))
    rcaught("fee dropped", "- fee(p))", "- 0)", lambda R: abs(R["net_cents"](24, False) - R["net_cents"](24, False) - 0) < 1 and R["net_cents"](24, False) > 100 * (1 - 0.76 - 0.07 * 0.76 * 0.24) + 1e-9)
    ref = load_report()
    base = ref["cell"](ref["prep"](mix(120)))
    rcaught("lower bound from the 50th percentile", "means[int(0.05 * boot)]", "means[int(0.5 * boot)]",
            lambda R: R["cell"](R["prep"](mix(120)))["lo"] != base["lo"])
    rcaught("rows resampled instead of days", "a, b = vals[rng.randrange(k)]", "a, b = vals[0]",
            lambda R: R["cell"](R["prep"](mix(120)))["lo"] != base["lo"])
    rcaught("gate lowered to 15", "GATE_N = 1500\nSTOP_N", "GATE_N = 15\nSTOP_N", lambda R: "gate met" in R["verdict"]({"n": 100, "lo": 1.0, "hi": 2.0})[1])
    rcaught("evening bucket ignored in the target", 'return m["bucket"] == "evening" and', 'return True and', lambda R: R["is_target"]({"bucket": "early", "fair": 20, "lg": "epl"}))
    rcaught("MLS counted in the study leagues", 'STUDY_LEAGUES = ("epl",', 'STUDY_LEAGUES = ("mls", "epl",', lambda R: R["is_target"]({"bucket": "evening", "fair": 20, "lg": "mls"}))


REAL_FR = E.fetch_results
for n, f in (("a", a_values), ("b", b_switch_budget), ("c", c_isolation), ("d", d_resolve), ("e", e_watcher), ("f", f_report), ("g", g_mutants)):
    section(n, f)
    E.fetch_results = REAL_FR
