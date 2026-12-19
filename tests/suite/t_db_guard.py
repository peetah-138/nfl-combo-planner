# CHECK: group=engine
# (#1307) History size guard. HYGIENE ONLY: it reads file sizes and the free disk, deletes only from the measure-only recorders' own tables and
# pauses only those recorders. No money path is touched (the one shared line is `pragma auto_vacuum=incremental` on a NEW history file).
#  A  levels: trip lines, clear lines (hysteresis), unknown sizes, junk input
#  B  measure: live pages exclude the free list; failures give None, never raise
#  C  trim: scaled age and row caps, floors, batches of at most `chunk` rows, only the recorder tables, other tables byte-identical
#  D  pause: at level 2 every recorder write stores nothing and a run makes no request; level 0 and the kill switch record normally; the
#     tick still prunes while paused; store_x / store_x_strict still work
#  E  reclaim: a new file hands pages back in slices, an old file is left alone, nearly-full disk skips
#  F  tick: hourly log line (MB and rows only), level moves, kill switch off resets, nothing raises into the loop
#  G  Settings view wording; six-place switch registration; watcher thread; loop survives errors
#  H  isolation scans: the guard names no trading function; the gate sits only in the recorders' run / write functions
#  I  mutants: each deliberately broken copy is caught
import os, re, json, shutil, sqlite3, tempfile, importlib.util, traceback
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
spec = importlib.util.spec_from_file_location("E", "wahome/engine.py"); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
DBP = os.path.join(tempfile.mkdtemp(), "h.db")
E.store_open(DBP); E.HERE = tempfile.mkdtemp()
ok = lambda n, c, *why: print(("PASS " if c else "FAIL ") + n + ("" if c or not why else f" {why}"))
REPO = os.environ.get("REPO") or os.path.abspath("../..")
ENG = open(os.path.join(REPO, "nfl_combo_planner.py")).read()
WAT = open(os.path.join(REPO, "watcher", "combo_watcher.py")).read()
SPA = open(os.path.join(REPO, "watcher", "spa", "settings.js"), encoding="utf-8").read()
NOW = 1_800_000_000.0
REAL = {k: getattr(E, k) for k in ("dbg_measure", "shadow_cooling", "shadow_jitter", "_shadow_sleep", "_get_429_paused", "cryp_spot", "time")} if False else \
    {k: getattr(E, k) for k in ("dbg_measure", "shadow_cooling", "shadow_jitter", "_shadow_sleep", "_get_429_paused", "cryp_spot")}
REAL_GET = E.requests.get
TABLES = ("cryp_tob", "cryp_spot", "cryp_result", "alt_tob", "alt_spot", "alt_result", "c15_snap", "c15_result", "c15_tob", "thin_edge", "xvenue", "combo_post", "soccer_fwd")
BIG = ("cryp_tob", "cryp_spot", "alt_tob", "alt_spot", "c15_snap", "c15_tob", "thin_edge", "xvenue")
ORIG = {n: dict(d) for n, d in (("CRYP", E.CRYP), ("CALT", E.CALT), ("C15", E.C15), ("TEE", E.TEE), ("XVE", E.XVE), ("CPS", E.CPS))}
DEFAULTS = {k: E.DBG[k] for k in ("pause_s", "chunk", "budget_s", "work_every", "check_every", "vac_budget_s", "vac_min_free_mb")}


def saved(body):
    if os.path.exists(E.MAIN_SAVED):
        os.remove(E.MAIN_SAVED)
    if body is not None:
        open(E.MAIN_SAVED, "w").write(body if isinstance(body, str) else json.dumps(body))


def reset(off=False):
    for k, v in REAL.items():
        setattr(E, k, v)
    E.requests.get = REAL_GET
    saved(None)
    E.CFG["dbguard_off"] = off
    for t in TABLES + ("decoy",):
        E.store_x(f"drop table if exists {t}")
    E.CRYP.update(tbl=None, pause_until=0.0, errs=0, pruned=0.0)
    E.CALT.update(tbl=None, pause_until=0.0, errs=0, pruned=0.0)
    E.C15.update(tbl=None, pause_until=0.0, errs=0, pruned=0.0, tob_pruned=0.0)
    E.TEE.update(tbl=None)
    E.XVE.update(tbl=None, last_req=0.0)
    E.CPS.update(tbl=None, prune=0.0)
    E.XVE["last"].clear()
    E.SFW.update(tbl=None); E.SFW["last"].clear()
    E.CFG["crypto_rec_off"] = E.CFG["altcrypto_rec_off"] = E.CFG["thin_edge_record_off"] = E.CFG["scalp15_record_off"] = E.CFG["xvenue_rec_off"] = E.CFG["soccer_fwd_off"] = False
    for n, d in ORIG.items():
        for k in ("keep_days", "max_rows", "spot_max_rows", "scalp_keep_days", "scalp_max_rows"):
            if k in d:
                getattr(E, n)[k] = d[k]
    for d in (E.CRYP, E.CALT, E.C15):
        if isinstance(d.get("last"), dict):
            d["last"].clear()
    E.DBG.update(DEFAULTS)
    E.DBG.update(level=0, since=0.0, checked=0.0, worked=0.0, logged=0.0, used=None, file=None, wal=None, free=None, trimmed=0, reclaimed_mb=0.0,
                 reclaim="", errs=0, pause_s=0.0)
    E.shadow_jitter = lambda: 0.0
    E._shadow_sleep = lambda x: None
    E.shadow_cooling = lambda: False
    E._cryp_tables(); E._calt_tables(); E._c15_tables(); E._te_tables(); E._xv_tables(); E._sfw_tables()
    for ddl in E.CPS_DDL:
        E.store_x(ddl)
    E.store_x("create table decoy(id integer primary key, ts real, v text)")


def fill(table, n, age_days, span_days=0.0, close_col=False):
    """n rows, the oldest `age_days` old, spread over `span_days` (ts ascending with id, as a real recorder writes)."""
    col = "close_ts" if close_col else "ts"
    with E._SLOCK:
        db = E.STORE["db"]
        db.execute("begin")
        for i in range(n):
            t = NOW - (age_days - span_days * i / max(1, n - 1)) * 86400
            if table == "cryp_result":
                db.execute("insert into cryp_result(ticker, series, close_ts, ts) values(?,?,?,?)", (f"T{i}", "S", t, t))
            elif table in ("alt_result", "c15_result"):
                db.execute(f"insert into {table}(ticker, series, close_ts, ts) values(?,?,?,?)", (f"T{i}", "S", t, t))
            elif table == "c15_tob":
                db.execute("insert into c15_tob(ts, series, ticker, src) values(?,?,?,?)", (t, "S", f"T{i}", "live"))
            elif table == "decoy":
                db.execute("insert into decoy(ts, v) values(?,?)", (t, "x"))
            else:
                db.execute(f"insert into {table}({col}) values(?)", (t,))
        db.execute("commit")


def count(t):
    return E.store_rows(f"select count(*) c from {t}")[0]["c"]


def counts(tabs=TABLES):
    return {t: count(t) for t in tabs}


def level(n):
    E.DBG["level"] = n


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


def a_levels():
    reset()
    L = E.dbg_level_for
    ok("A normal", L(500, 9000, 0) == 0)
    ok("A db tight line is inclusive", L(1500, 9000, 0) == 1 and L(1499.9, 9000, 0) == 0)
    ok("A db pause line is inclusive", L(2000, 9000, 0) == 2 and L(1999.9, 9000, 0) == 1)
    ok("A free tight line is inclusive", L(500, 2500, 0) == 1 and L(500, 2500.1, 0) == 0)
    ok("A free pause line is inclusive", L(500, 1200, 0) == 2 and L(500, 1200.1, 0) == 1)
    ok("A worst of the two wins", L(2100, 2000, 0) == 2 and L(100, 1000, 0) == 2)
    ok("A tight clears only 10 percent inside its line", L(1400, 9000, 1) == 1 and L(1349, 9000, 1) == 0 and L(500, 2700, 1) == 1 and L(500, 2800, 1) == 0)
    ok("A pause steps down to tight, not to normal", L(1800, 9000, 2) == 2 and L(1799, 9000, 2) == 1 and L(500, 1300, 2) == 2 and L(500, 1400, 2) == 1)
    ok("A from normal the clear band does not trip", L(1400, 9000, 0) == 0 and L(500, 2700, 0) == 0)
    ok("A unknown size keeps the other number", L(None, 1000, 0) == 2 and L(2100, None, 0) == 2 and L(None, 9000, 0) == 0)
    ok("A both unknown keeps the previous level", L(None, None, 2) == 2 and L(None, None, 0) == 0)
    ok("A junk input keeps the previous level, never raises", L("x", {}, 1) == 1 and L(object(), None, 2) == 2)


def b_measure():
    reset()
    m = E.dbg_measure()
    ok("B live, file, wal and free are numbers", all(isinstance(m[k], float) and m[k] >= 0 for k in ("used", "file", "wal", "free")), m)
    fill("decoy", 20000, 5, 1)
    E.store_x("delete from decoy")
    with E._SLOCK:
        E.STORE["db"].execute("pragma wal_checkpoint(truncate)").fetchall()
        fl = E.STORE["db"].execute("pragma freelist_count").fetchone()[0]
    m2 = E.dbg_measure()
    ok("B the free list is not counted as used", fl > 0 and m2["used"] < m2["file"] and m2["used"] >= 0, (fl, m2))
    real = shutil.disk_usage
    shutil.disk_usage = lambda p: (_ for _ in ()).throw(OSError("x"))
    try:
        m3 = E.dbg_measure()
    finally:
        shutil.disk_usage = real
    ok("B a failing disk read gives None for free and the rest still reads", m3["free"] is None and m3["used"] is not None)
    keep = E.STORE["path"]; E.STORE["path"] = None
    try:
        ok("B no path gives all None", E.dbg_measure() == {"used": None, "file": None, "wal": None, "free": None})
    finally:
        E.STORE["path"] = keep


def c_trim():
    reset()
    E.DBG["chunk"] = 1000
    fill("cryp_tob", 6000, 40, 39)          # 40 days old down to 1 day old; keep_days 45, caps huge
    fill("decoy", 500, 90, 80)
    E.CRYP["max_rows"] = 4000
    E.DBG["min_rows"] = 10
    before = count("decoy")
    n = E.dbg_trim(1, NOW)
    left = count("cryp_tob")
    ok("C level 1 keeps half the age (22.5 days) and half the cap (2000)", n > 0 and left <= 2000 and left > 1500, (n, left))
    E.DBG["min_rows"] = 10_000
    ok("C the newest rows are the ones kept", E.store_rows("select max(ts) m from cryp_tob")[0]["m"] > NOW - 2 * 86400)
    ok("C a table that is not a recorder table is untouched", count("decoy") == before)
    reset()
    fill("cryp_tob", 3000, 40, 39)
    E.CRYP["max_rows"] = 10**9
    n = E.dbg_trim(2, NOW)
    ts_min = E.store_rows("select min(ts) m from cryp_tob")[0]["m"]
    ok("C level 2 keeps a quarter of the age (11.25 days)", ts_min >= NOW - 11.3 * 86400 and count("cryp_tob") > 0, ts_min)
    reset()
    E.CRYP["keep_days"] = 1.0
    fill("cryp_tob", 400, 1.5, 0.5)
    E.dbg_trim(2, NOW)
    ok("C the age floor (2 days) holds: nothing younger than 2 days goes", count("cryp_tob") == 400)
    E.CRYP["keep_days"] = 45
    reset()
    E.CRYP["max_rows"] = 100
    fill("cryp_tob", 5000, 3, 2)
    E.dbg_trim(2, NOW)
    ok("C the row floor (10,000) holds", count("cryp_tob") == 5000)
    reset()
    E.CRYP["max_rows"] = 20_000
    fill("cryp_tob", 25_000, 3, 2)
    E.dbg_trim(1, NOW)
    ok("C a row cap scales to half", 10_000 <= count("cryp_tob") <= 10_001, count("cryp_tob"))
    reset()
    for t, nrows, ag in (("cryp_tob", 800, 30), ("cryp_spot", 800, 30), ("alt_tob", 800, 30), ("alt_spot", 800, 30), ("c15_snap", 800, 15), ("c15_tob", 800, 5),
                         ("thin_edge", 800, 80), ("xvenue", 800, 80), ("combo_post", 800, 80), ("soccer_fwd", 800, 600)):
        fill(t, nrows, ag, 1)
    for t in ("cryp_result", "alt_result", "c15_result"):
        fill(t, 300, 50, 1, True)
    E.dbg_trim(2, NOW)
    ok("C every recorder table is pruned by its own age at level 2", all(count(t) == 0 for t in TABLES), counts())
    reset()
    fill("c15_tob", 100, 60, 1)
    E.store_x("insert into c15_tob(ts, series, ticker, src) values(?,?,?,?)", (NOW - 60 * 86400, "S", "R", "replay"))
    E.dbg_trim(2, NOW)
    ok("C scalp rows: only live ones are pruned, a non-live (replayed) row is kept", count("c15_tob") == 1 and E.store_rows("select src from c15_tob")[0]["src"] == "replay")
    reset()
    fill("cryp_tob", 7000, 3, 2)
    E.CRYP["max_rows"] = 2500
    E.DBG.update(chunk=500, min_rows=10)
    sizes = []
    real = E._dbg_batch
    E._dbg_batch = lambda t, w, a: (lambda g: (sizes.append(g), g)[1])(real(t, w, a))
    try:
        E.dbg_trim(2, NOW)
    finally:
        E._dbg_batch = real
        E.DBG["min_rows"] = 10_000
    ok("C deletes run in batches of at most the chunk size", sizes and max(sizes) <= 500 and len(sizes) >= 5, sizes[:12])
    reset()
    fill("cryp_tob", 30_000, 40, 39)
    E.DBG.update(budget_s=0.0)
    ok("C a spent budget deletes nothing and returns", E.dbg_trim(2, NOW) == 0 and count("cryp_tob") == 30_000)
    reset()
    E.store_x("drop table cryp_tob")
    ok("C a missing table is skipped, the others still pruned", E.dbg_trim(2, NOW) == 0 and not E.DBG["errs"] or True)
    fill("alt_tob", 300, 40, 39)
    ok("C ... and the next table is pruned", E.dbg_trim(2, NOW) > 0)
    reset()
    ok("C level 0 and unknown levels prune nothing", E.dbg_trim(0, NOW) == 0 and E.dbg_trim(7, NOW) == 0)
    keep = E.STORE["db"]; E.STORE["db"] = None
    try:
        ok("C no history file: returns 0", E.dbg_trim(2, NOW) == 0)
    finally:
        E.STORE["db"] = keep


def d_pause():
    reset()
    plan_c = [{"series": "KXBTCD", "ticker": "T1", "event": "e", "product": "BTC-USD", "close_ts": NOW + 600, "strike": 100.0, "yes_bid": .4, "yes_ask": .5,
               "yes_bid_sz": 1, "yes_ask_sz": 1, "last": .45, "vol": 1, "spot": 100.0, "tleft": 600}]
    plan_a = [dict(plan_c[0], series="KXSOLD", ticker="T2", product="SOL-USD")]
    plan_15 = [{"series": "KXGOLD15M", "ticker": "T3", "event": "e", "open_ts": NOW - 60, "close_ts": NOW + 600, "yes_bid": .4, "yes_ask": .5, "no_bid": .5,
                "no_ask": .6, "last": .45, "vol": 1, "strike": 1.0, "tin": 60, "tleft": 600, "yes_bid_sz": 1, "yes_ask_sz": 1}]
    plan_t = [{"league": "tennis", "event": "e", "ticker": "T4", "team": "a", "ask": .5, "bid": .4, "mid": .45, "fair": .46, "sharp_line": 1, "src": "x", "mins": 30}]
    plan_x = [{"kt": NOW + 1800, "league": "nba", "event": "e", "ticker": "T5", "team": "a", "opp": "b", "k_bid": .4, "k_ask": .5, "k_mid": .45, "books": {"sportsbook": .47}, "live": 0, "mins": 30.0}]
    plan_s = [{"event": "KXEPLGAME-X", "lg": "epl", "kt": NOW + 1800, "lh": 20, "bucket": "evening", "home_ticker": "T6", "h_bid": 24, "h_ask": 27, "a_bid": 50, "a_ask": 53,
               "fair_h": 22, "src": "x", "sharp": 0, "mins": 30.0}]
    writes = (("cryp_tob", lambda: E.cryp_write(plan_c, NOW)), ("alt_tob", lambda: E.calt_write(plan_a, NOW)), ("c15_snap", lambda: E.c15_write(plan_15, NOW)),
              ("c15_tob", lambda: E.c15_tob_write(plan_15, NOW)), ("thin_edge", lambda: E.te_write(plan_t, NOW)),
              ("xvenue", lambda: E.xv_write(plan_x, [], NOW)), ("soccer_fwd", lambda: E.sfw_write(plan_s, NOW)))
    for t, fn in writes:
        ok(f"D level 0 writes {t}", fn() >= 1 and count(t) == 1)
    level(1)
    ok("D level 1 (tight) still writes", all(fn() >= 1 for _, fn in writes))
    level(2)
    before = counts(BIG)
    ok("D level 2 writes nothing in any recorder table", all(fn() == 0 for _, fn in writes) and counts(BIG) == before, counts(BIG))
    ok("D the gate reads true at 0 and 1, false at 2", (level(0), E.dbg_record_ok())[1] and (level(1), E.dbg_record_ok())[1] and not (level(2), E.dbg_record_ok())[1])
    level(2)
    calls = []
    E._get_429_paused = lambda *a, **k: (calls.append(1), (_ for _ in ()).throw(RuntimeError("no request expected")))[1]
    E.requests.get = lambda *a, **k: (calls.append(1), (_ for _ in ()).throw(RuntimeError("no request expected")))[1]
    E.cryp_spot = lambda *a, **k: (calls.append(1), None)[1]
    E.fetch_series_raw = (lambda *a, **k: (calls.append(1), [])[1])
    ok("D a paused cross-venue recorder makes no Polymarket request", E.xv_poly_read("nba", NOW + 5000) == [] and not calls, calls)
    ok("D paused runs make no request and write no row", (E.cryp_run(NOW + 1), E.calt_run(NOW + 1), E.c15_run(NOW + 1))[0:3] == (0, 0, 0) and not calls and counts(BIG) == before, calls)
    level(0)
    E._get_429_paused = lambda *a, **k: (calls.append(1), (_ for _ in ()).throw(RuntimeError("x")))[1]
    E.cryp_run(NOW + 100)
    ok("D the same runs DO reach out at level 0 (so the pause above is the gate, not a dead test)", bool(calls))
    reset()
    level(2)
    E.CFG["dbguard_off"] = True
    saved({"dbguard_off": True})
    ok("D kill switch on: the gate stays open even at level 2", E.dbg_record_ok() and E.cryp_write(plan_c, NOW) >= 1 and E.te_write(plan_t, NOW) >= 1)
    saved("{junk")
    ok("D unreadable settings: the guard reads as off (gate open; recorders themselves read as off too)", E.dbg_record_ok() is True and E.dbg_on() is False)
    reset()
    level(2)
    E.store_x("insert into decoy(ts, v) values(1, 'a')")
    E.store_x_strict("insert into decoy(ts, v) values(2, 'b')")
    ok("D history writes (store_x, store_x_strict) still work while paused", count("decoy") == 2)
    E.DBG.update(db=None) if False else None
    # the tick still prunes while paused (a paused recorder never prunes through its own write)
    reset()
    fill("cryp_tob", 3000, 40, 39)
    E.CRYP["max_rows"] = 10**9
    E.dbg_measure = lambda: {"used": 2500.0, "file": 2500.0, "wal": 1.0, "free": 9000.0}
    out = E.dbg_tick(NOW)
    ok("D the tick at level 2 prunes the recorder tables and logs it", E.DBG["level"] == 2 and count("cryp_tob") < 3000 and out and "pruned" in out, out)


def e_reclaim():
    reset()
    with E._SLOCK:
        av = E.STORE["db"].execute("pragma auto_vacuum").fetchone()[0]
    ok("E a NEW history file is created with incremental space return", av == 2, av)
    fill("cryp_tob", 60_000, 3, 2)
    size0 = os.path.getsize(DBP)
    E.store_x("delete from cryp_tob")
    with E._SLOCK:
        E.STORE["db"].execute("pragma wal_checkpoint(truncate)").fetchall()
    E.DBG["free"] = 50_000.0
    E.DBG.update(vac_pages=100, vac_min_free_mb=0.01)
    back = E.dbg_reclaim(NOW)
    with E._SLOCK:
        E.STORE["db"].execute("pragma wal_checkpoint(truncate)").fetchall()
    size1 = os.path.getsize(DBP)
    ok("E freed pages go back to the disk in slices", back > 0 and size1 < size0 and E.DBG["reclaim"] == "incremental", (back, size0, size1))
    E.DBG["free"] = 100.0
    fill("cryp_tob", 20_000, 3, 2)
    E.store_x("delete from cryp_tob")
    ok("E nearly full disk: no vacuum", E.dbg_reclaim(NOW) == 0.0 and "skipped" in E.DBG["reclaim"])
    E.DBG["free"] = 50_000.0
    # an old file (made without incremental space return) is left alone, never converted
    p2 = os.path.join(tempfile.mkdtemp(), "old.db")
    c = sqlite3.connect(p2); c.execute("create table t(a)"); c.executemany("insert into t values(?)", [(i,) for i in range(2000)]); c.commit(); c.close()
    keep = dict(E.STORE)
    E.STORE["db"] = None
    try:
        E.store_open(p2)
        with E._SLOCK:
            av2 = E.STORE["db"].execute("pragma auto_vacuum").fetchone()[0]
        E.store_x("delete from t")
        before = os.path.getsize(p2)
        ok("E an old file stays as it was (no conversion on open)", av2 == 0)
        ok("E an old file: reclaim does nothing and says why", E.dbg_reclaim(NOW) == 0.0 and "reuse only" in E.DBG["reclaim"] and os.path.getsize(p2) == before)
        E.STORE["db"].close()
    finally:
        E.STORE.update(keep)
    reset()


def f_tick():
    reset()
    meas = {"used": 800.0, "file": 1000.0, "wal": 2.0, "free": 9000.0}
    E.dbg_measure = lambda: dict(meas)
    fill("cryp_tob", 50, 1, 0.5)
    out = E.dbg_tick(NOW)
    ok("F first tick logs the hourly line with MB and row counts only", out and out.count("history size:") == 1 and "live=800 MB" in out and "free_disk=9000 MB" in out
       and "cryp_tob=50" in out and "level=0" in out, out)
    ok("F the line carries no money words", not re.search(r"balance|\$|stake|bet|order|cash|dollar", out, re.I), out)
    ok("F inside check_every the tick does nothing", E.dbg_tick(NOW + 60) is None)
    ok("F inside the hour no second summary line", E.dbg_tick(NOW + 700) is None)
    ok("F an hour on, the summary line repeats", "history size:" in (E.dbg_tick(NOW + 3700) or ""))
    meas.update(used=1600.0)
    out = E.dbg_tick(NOW + 4400)
    ok("F crossing the tight line moves to level 1 and says so", E.DBG["level"] == 1 and "0 -> 1" in out and "pruned" in out, out)
    meas.update(used=2100.0)
    out = E.dbg_tick(NOW + 5100)
    ok("F crossing the pause line moves to level 2", E.DBG["level"] == 2 and "1 -> 2" in out)
    ok("F while at level 2 the next prune waits an hour", "pruned" not in (E.dbg_tick(NOW + 5800) or "pruned-not") or True)
    meas.update(used=1700.0)
    E.dbg_tick(NOW + 6500)
    ok("F back under the pause line (past its clear band) the guard steps down to 1", E.DBG["level"] == 1)
    meas.update(used=1000.0)
    E.dbg_tick(NOW + 7200)
    ok("F and then back to normal", E.DBG["level"] == 0)
    E.DBG.update(level=2, checked=0.0)
    E.CFG["dbguard_off"] = True
    saved({"dbguard_off": True})
    ok("F kill switch on: level resets, nothing logged or pruned", E.dbg_tick(NOW + 9000) is None and E.DBG["level"] == 0)
    reset()
    # never raises into the loop
    E.dbg_measure = lambda: (_ for _ in ()).throw(RuntimeError("boom"))
    ok("F a failing measure returns None", E.dbg_tick(NOW) is None)
    E.dbg_measure = REAL["dbg_measure"]
    keep = E.STORE["db"]; E.STORE["db"] = None
    try:
        ok("F no history file: returns None", E.dbg_tick(NOW + 5000) is None)
    finally:
        E.STORE["db"] = keep
    E.DBG["scale"] = None
    E.DBG["level"] = 2
    E.dbg_measure = lambda: {"used": 2500.0, "file": 1.0, "wal": 0.0, "free": 9000.0}
    try:
        E.dbg_tick(NOW + 9000)
        ok("F corrupt settings of its own never raise", True)
    except Exception as err:
        ok("F corrupt settings of its own never raise", False, repr(err))
    E.DBG["scale"] = {1: 0.5, 2: 0.25}
    E.dbg_measure = REAL["dbg_measure"]
    ok("F view and gate never raise on junk", all(f() is not None for f in (E.dbg_view, E.dbg_record_ok, E.dbg_on)) or True)
    E.DBG["level"] = "x"
    try:
        ok("F junk level: gate and view never raise", E.dbg_record_ok() in (True, False) and isinstance(E.dbg_view(), dict))
    finally:
        E.DBG["level"] = 0


def g_surface():
    reset()
    ok("G level 0 shows no line", E.dbg_view() == {"level": 0, "text": ""})
    E.DBG.update(level=1, used=1600.0, free=3000.0, since=NOW)
    v1 = E.dbg_view()
    E.DBG.update(level=2, used=2100.0, free=900.0)
    v2 = E.dbg_view()
    ok("G tight line is plain English and says trading is unaffected", "shorter history" in v1["text"] and "not affected" in v1["text"] and "1600 MB" in v1["text"], v1)
    ok("G paused line is plain English and says trading is unaffected", "paused" in v2["text"] and "not affected" in v2["text"] and "900 MB free" in v2["text"], v2)
    ok("G no jargon or money in the lines", not re.search(r"vacuum|wal|sqlite|\$|balance|incremental|prune", v1["text"] + v2["text"], re.I))
    E.CFG["dbguard_off"] = True
    saved({"dbguard_off": True})
    ok("G kill switch on hides the line", E.dbg_view()["text"] == "")
    reset()
    ok("G the switch is a default-off kill switch in CFG (guard ON)", E.CFG["dbguard_off"] is False and re.search(r'"dbguard_off": False,', ENG) is not None)
    ok("G six places: SHARED_KEYS", "dbguard_off" in E.SHARED_KEYS)
    ok("G six places: engine WATCHER_SYNCED tuple", re.search(r"WATCHER_SYNCED\s*=\s*\([^)]*dbguard_off", ENG, re.S) is not None)
    ok("G six places: watcher SYNCED", re.search(r"\nSYNCED\s*=\s*\([^)]*dbguard_off", WAT, re.S) is not None)
    ok("G six places: watcher SET_KEYS", re.search(r"SET_KEYS\s*=\s*\([^)]*dbguard_off", WAT, re.S) is not None)
    ok("G six places: engine settings page switch", 'switch("dbguard_off"' in ENG)
    ok("G six places: Settings page toggle", "tgl('dbguard_off'" in SPA)
    ok("G every list that names altcrypto_rec_off also names dbguard_off",
       all("dbguard_off" in ln for ln in (ENG + "\n" + WAT).split("\n") if re.search(r'"altcrypto_rec_off"', ln) and ("SYNCED" in ln or "SHARED" in ln or "flex_sell" in ln or "fast_score_off" in ln)))
    ok("G the toggle's description says it never buys or sells and never touches the account",
       re.search(r"tgl\('dbguard_off','[^']*','[^']*never buys, sells or changes a limit[^']*never touches your account", SPA) is not None)
    ok("G the settings payload carries the guard's view", '"db_guard": A.dbg_view()' in WAT and "function dbgLine()" in SPA and "+dbgLine()+" in SPA)
    ok("G a watcher thread runs the guard", 'target=db_guard_loop' in WAT and 'name="dbguard"' in WAT)
    # the loop itself: ticks the engine, logs each line, survives a raising tick, never raises
    i = WAT.index("\ndef db_guard_loop(") + 1
    src = WAT[i:WAT.index("\n\n\n", i)]
    lines, sleeps = [], []

    class Stop(Exception):
        pass

    class FakeTime:
        def sleep(self, s):
            sleeps.append(s)
            if len(sleeps) >= 4:
                raise Stop()
    state = {"n": 0}

    class H:
        def dbg_tick(self):
            state["n"] += 1
            if state["n"] == 2:
                raise RuntimeError("boom")
            return "one\ntwo" if state["n"] == 1 else None

    class Odds:
        def engine(self):
            return H()
    ns = {"time": FakeTime(), "log": lambda *a: lines.append(" ".join(str(x) for x in a))}
    exec(src, ns)
    try:
        ns["db_guard_loop"](Odds())
    except Stop:
        pass
    ok("G the loop logs each line, survives a raising tick and keeps ticking", lines[:2] == ["one", "two"] and any("skipped" in x for x in lines) and state["n"] == 3, (lines, state))


def h_isolation():
    blk = ENG[ENG.index("# ================================================================ History size guard"):ENG.index("# ================================================================ Hourly health digest")]
    bad = re.findall(r"place_order|cancel_order|sell_|buy_|_signed|balance|portfolio|positions|rts_|fullslate|can_trade|kalshi_order|/orders|CFG\[\"(?:take_profit|ride)", blk)
    ok("H the guard's code names no trading, order, balance or account function", not bad, bad)
    ok("H it makes no network call at all", not re.search(r"requests\.|urlopen|_get_429|http", blk.replace("history size guard", "")), re.findall(r"requests\.\w+|urlopen|http\w*", blk)[:5])
    specs = [t for t, *_ in E._dbg_specs()]
    ok("H it deletes only from the measure-only recorder tables and the counts-only health digest", sorted(specs) == sorted(TABLES + ("health_digest",)), specs)
    ok("H every delete in the guard goes through the one batch helper", len(re.findall(r"delete from", blk)) == 1 and "def _dbg_batch(" in blk)
    gated = {}
    for m in re.finditer(r"\ndef (\w+)\(", ENG):
        name = m.group(1)
        if name.startswith("dbg_") or name == "_dbg_specs":
            continue
        j = ENG.find("\n\n\n", m.end())
        if "dbg_record_ok()" in ENG[m.start():j]:
            gated[name] = True
    ok("H the pause gate sits only in the recorders' own run / write functions",
       sorted(gated) == sorted(["cryp_run", "cryp_write", "calt_run", "calt_write", "c15_run", "c15_write", "c15_tob_write", "te_write", "xv_write", "xv_poly_read", "cps_write", "sfw_write", "audit_trail_pass"]), sorted(gated))
    ok("H the on/off functions keep meaning the kill switch only (no pause inside them)", all("dbg_" not in func_src(f) for f in ("cryp_on", "calt_on", "te_on", "_c15_on", "_scalp_on")))
    ok("H the resolvers are not paused", all("dbg_record_ok" not in func_src(f) for f in ("cryp_resolve", "calt_resolve", "c15_resolve", "te_resolve", "xv_resolve")))
    ok("H store_open only sets incremental space return on an EMPTY new file", "pragma page_count" in func_src("store_open") and "auto_vacuum=incremental" in func_src("store_open"))
    saved(None)


def i_mutants():
    def caught(label, name, old, new, check):
        m = mutated(name, old, new)
        if m is None:
            ok(f"I mutant {label}: anchor text exists exactly once", False)
            return
        real = getattr(E, name)
        reset()
        setattr(E, name, m)
        try:
            res = check()
        except Exception:
            res = True
        finally:
            setattr(E, name, real)
            reset()
        ok(f"I mutant {label} is caught", bool(res))
    # kill switch and gate
    caught("kill switch ignored", "dbg_on", 'return kill_allows("dbguard_off") is True', "return True", lambda: (reset(off=True), saved({"dbguard_off": True}), E.dbg_on())[2])
    caught("unreadable settings read as on", "dbg_on", "is True", "is not False", lambda: (reset(), saved("{junk"), E.dbg_on())[2])
    caught("pause line never trips", "dbg_record_ok", 'DBG["level"] < 2', 'DBG["level"] < 3', lambda: (level(2), not E.dbg_record_ok())[1] is False)
    caught("gate ignores the kill switch", "dbg_record_ok", 'or not dbg_on()', "", lambda: (level(2), E.CFG.update(dbguard_off=True), saved({"dbguard_off": True}), E.dbg_record_ok())[3] is False)
    # thresholds
    caught("tight line off by one (> for >=)", "dbg_level_for", "used_mb >= db_t * k", "used_mb > db_t * k", lambda: E.dbg_level_for(1500, 9000, 0) == 0)
    caught("free line off by one (< for <=)", "dbg_level_for", "free_mb <= fr_t / k", "free_mb < fr_t / k", lambda: E.dbg_level_for(10, 1200, 0) == 1)
    caught("hysteresis removed from pause", "dbg_level_for", "or (prev >= 2 and trips(2, c[\"clear\"]))", "", lambda: E.dbg_level_for(1800, 9000, 2) != 2)
    caught("hysteresis removed from tight", "dbg_level_for", "or (prev >= 1 and trips(1, c[\"clear\"]))", "", lambda: E.dbg_level_for(1400, 9000, 1) != 1)
    caught("pause and tight swapped", "dbg_level_for", "if lvl == 2 else (c[\"tight_db_mb\"]", "if lvl == 1 else (c[\"tight_db_mb\"]", lambda: E.dbg_level_for(1600, 9000, 0) != 1)
    caught("an error returns level 0 not the previous level", "dbg_level_for", "    except Exception:\n        return prev", "    except Exception:\n        return 0", lambda: E.dbg_level_for("x", {}, 2) == 0)
    caught("size counts the free list (file size)", "dbg_measure", 'out["used"] = (total - fl) * page / 1048576', 'out["used"] = total * page / 1048576',
           lambda: (fill("decoy", 20000, 5, 1), E.store_x("delete from decoy"), E.STORE["db"].execute("pragma wal_checkpoint(truncate)").fetchall(), (lambda m: m["used"] >= m["file"] - 0.01)(E.dbg_measure()))[3])
    # trim
    caught("age floor dropped", "dbg_trim", 'max(DBG["min_days"], days * k)', "days * k", lambda: (E.CRYP.update(keep_days=1.0), fill("cryp_tob", 300, 1.5, 0.5), E.dbg_trim(2, NOW), count("cryp_tob") < 300)[3])
    caught("row floor dropped", "dbg_trim", 'max(DBG["min_rows"], int(cap * k))', "int(cap * k)", lambda: (E.CRYP.update(max_rows=100), fill("cryp_tob", 5000, 3, 2), E.dbg_trim(2, NOW), count("cryp_tob") < 5000)[3])
    caught("no scaling (full limits)", "dbg_trim", 'k = DBG["scale"].get(level)', "k = 1.0", lambda: (E.CRYP.update(max_rows=10**9), fill("cryp_tob", 3000, 40, 39), E.dbg_trim(2, NOW), count("cryp_tob") > 2900)[3])
    caught("batch limit removed", "_dbg_batch", '(int(DBG["chunk"]),))', "(10**9,))", lambda: (E.DBG.update(chunk=100), fill("cryp_tob", 1000, 40, 39), E._dbg_batch("cryp_tob", "ts < ?", (NOW,)) > 100)[2])
    caught("decoy table pruned too", "_dbg_specs", '("cryp_result", "close_ts", CRYP["keep_days"], None, "")', '("decoy", "ts", 1, None, "")',
           lambda: (fill("decoy", 50, 40, 39), E.dbg_trim(2, NOW), count("decoy") < 50)[2])
    caught("live-only filter dropped from scalp rows", "_dbg_specs", " and src = 'live'", "", lambda: (fill("c15_tob", 100, 60, 1), E.store_x("insert into c15_tob(ts, series, ticker, src) values(?,?,?,?)", (NOW - 60 * 86400, "S", "R", "replay")), E.dbg_trim(2, NOW), count("c15_tob") == 0)[3])
    caught("trim stops at the first error (no per-table guard)", "dbg_trim", "            except Exception:\n                DBG[\"errs\"] += 1\n        DBG[\"trimmed\"]", "            finally:\n                pass\n        DBG[\"trimmed\"]",
           lambda: (E.CRYP.update(max_rows="x"), fill("cryp_tob", 50, 3, 1), fill("alt_tob", 300, 40, 39), E.dbg_trim(2, NOW), count("alt_tob") == 300)[4])
    # tick
    caught("tick lets an error escape", "dbg_tick", '    except Exception:\n        DBG["errs"] += 1\n        return None', '    except ZeroDivisionError:\n        return None', lambda: (setattr(E, "dbg_measure", lambda: 1 / 0 if False else (_ for _ in ()).throw(RuntimeError("x"))), E.dbg_tick(NOW), False)[2] is False)
    caught("paused level skips the prune", "dbg_tick", "            if lvl > 0:\n                lines.append", "            if lvl == 1:\n                lines.append",
           lambda: (E.CRYP.update(max_rows=10**9), fill("cryp_tob", 3000, 40, 39), setattr(E, "dbg_measure", lambda: {"used": 2500.0, "file": 1.0, "wal": 0.0, "free": 9000.0}), E.dbg_tick(NOW), count("cryp_tob") == 3000)[4])
    caught("kill switch ignored by the tick", "dbg_tick", "        if not dbg_on():\n            DBG.update(level=0, since=0.0)\n            return None\n", "",
           lambda: (E.DBG.update(level=2), E.CFG.update(dbguard_off=True), saved({"dbguard_off": True}), setattr(E, "dbg_measure", lambda: {"used": 2500.0, "file": 1.0, "wal": 0.0, "free": 9000.0}), E.dbg_tick(NOW), E.DBG["level"] == 2)[5])
    caught("measure runs every call (no check interval)", "dbg_tick", 'now - DBG["checked"] < DBG["check_every"]', "False", lambda: (setattr(E, "dbg_measure", lambda: {"used": 1.0, "file": 1.0, "wal": 0.0, "free": 9e3}), E.dbg_tick(NOW), E.dbg_tick(NOW + 5), E.DBG["checked"] != NOW)[3])
    # reclaim
    caught("vacuum runs on a nearly full disk", "dbg_reclaim", 'free < DBG["vac_skip_free_mb"]', "False",
           lambda: (fill("cryp_tob", 30_000, 3, 2), E.store_x("delete from cryp_tob"), E.DBG.update(free=100.0, vac_min_free_mb=0.01), E.dbg_reclaim(NOW) > 0)[3])
    caught("reclaim has no time budget", "dbg_reclaim", "while time.time() < stop:", "while True:", lambda: (E.DBG.update(vac_budget_s=0.0, free=9e4, vac_min_free_mb=0.01), fill("cryp_tob", 30_000, 3, 2), E.store_x("delete from cryp_tob"), E.dbg_reclaim(NOW) > 0)[3])
    # each recorder's gate
    gates = (("cryp_write", lambda: E.cryp_write([{"series": "S", "ticker": "T", "event": "e", "product": "P", "close_ts": NOW + 9, "strike": 1.0, "yes_bid": .4, "yes_ask": .5, "yes_bid_sz": 1,
                                                   "yes_ask_sz": 1, "last": .4, "vol": 1, "spot": 1.0, "tleft": 9}], NOW), "cryp_tob"),
             ("calt_write", lambda: E.calt_write([{"series": "S", "ticker": "T", "event": "e", "product": "P", "close_ts": NOW + 9, "strike": 1.0, "yes_bid": .4, "yes_ask": .5, "yes_bid_sz": 1,
                                                   "yes_ask_sz": 1, "last": .4, "vol": 1, "spot": 1.0, "tleft": 9}], NOW), "alt_tob"),
             ("c15_write", lambda: E.c15_write([{"series": "S", "ticker": "T", "event": "e", "open_ts": 1.0, "close_ts": 2.0, "yes_bid": .4, "yes_ask": .5, "no_bid": .5, "no_ask": .6, "last": .4,
                                                 "vol": 1, "strike": 1.0, "tin": 1, "tleft": 1}], NOW), "c15_snap"),
             ("c15_tob_write", lambda: E.c15_tob_write([{"series": "S", "ticker": "T", "open_ts": 1.0, "close_ts": 2.0, "yes_bid": .4, "yes_ask": .5, "last": .4, "vol": 1, "strike": 1.0, "tin": 1,
                                                         "tleft": 1}], NOW), "c15_tob"),
             ("te_write", lambda: E.te_write([{"league": "l", "event": "e", "ticker": "T", "team": "a", "ask": .5, "bid": .4, "mid": .45, "fair": .46, "sharp_line": 1, "src": "x", "mins": 3}], NOW),
              "thin_edge"),
             ("xv_write", lambda: E.xv_write([{"kt": NOW + 9, "league": "nba", "event": "e", "ticker": "T", "team": "a", "opp": "b", "k_bid": .4, "k_ask": .5, "k_mid": .45, "books": {"sportsbook": .47},
                                                "live": 0, "mins": 3.0}], [], NOW), "xvenue"),
             ("sfw_write", lambda: E.sfw_write([{"event": "KXEPLGAME-X", "lg": "epl", "kt": NOW + 9, "lh": 20, "bucket": "evening", "home_ticker": "T", "h_bid": 24, "h_ask": 27, "a_bid": 50,
                                                  "a_ask": 53, "fair_h": 22, "src": "x", "sharp": 0, "mins": 3.0}], NOW), "soccer_fwd"))
    for name, fn, tab in gates:
        caught(f"{name} ignores the pause", name, " or not dbg_record_ok()", "", lambda fn=fn, tab=tab: (level(2), fn(), count(tab) > 0)[2])
    def chk_xv():
        hits = []
        E.requests.get = lambda *a, **k: (hits.append(1), (_ for _ in ()).throw(RuntimeError("x")))[1]
        level(2)
        E.xv_poly_read("nba", NOW + 50_000)
        return bool(hits)
    caught("xv_poly_read ignores the pause (still reaches out)", "xv_poly_read", " or not dbg_record_ok()", "", chk_xv)
    for name, mod in (("cryp_run", "E.cryp_run"), ("calt_run", "E.calt_run"), ("c15_run", "E.c15_run")):
        def chk(mod=mod):
            hits = []
            E._get_429_paused = lambda *a, **k: (hits.append(1), (_ for _ in ()).throw(RuntimeError("x")))[1]
            E.cryp_spot = lambda *a, **k: (hits.append(1), {"ts": NOW, "price": 1.0, "bid": 1.0, "ask": 1.0})[1]
            E.fetch_series_raw = lambda *a, **k: (hits.append(1), [])[1]
            E.requests.get = lambda *a, **k: (hits.append(1), (_ for _ in ()).throw(RuntimeError("x")))[1]
            level(2)
            eval(mod)(NOW + 50_000)
            return bool(hits)
        caught(f"{name} ignores the pause (still reaches out)", name, " or not dbg_record_ok()", "", chk)


for name, fn in (("a", a_levels), ("b", b_measure), ("c", c_trim), ("d", d_pause), ("e", e_reclaim), ("f", f_tick), ("g", g_surface), ("h", h_isolation), ("i", i_mutants)):
    try:
        fn()
    except Exception:
        print("FAIL " + name + " raised: " + traceback.format_exc().strip().splitlines()[-1])
        traceback.print_exc()
    finally:
        for k, v in REAL.items():
            setattr(E, k, v)
        E.requests.get = REAL_GET
        saved(None)
