# CHECK: group=engine
# (#1345) Hourly health digest. MEASURE ONLY: one counters-only row an hour in the history file, kept 14 days, pruned by the size guard,
# read back with tools/read_prod_logs.py --digest. No money path is touched.
#  A  kill switch health_digest_off: default ON, True / junk / unreadable settings = no row
#  B  counters: balance requests by caller survive the hourly reset; sizing blocks; errors (console notes, uncaught thread errors); sales and cuts
#  C  rows: a 'start' row, then one 'hour' row an hour with deltas, a restart is a second start row; retention; only counts (and one disk label)
#  D  size guard: the table is in `_dbg_specs` and is pruned harder at the tight level
#  E  six-place switch registration; the watcher calls the tick
#  F  the dev Mac's reader: parsing, totals, wording, read-only SQL, and the watcher's scrubber leaves the counts alone
#  H  TWO engine copies like the watcher (trading copy E + the hub's private copy): only the trading copy writes, its counters land in the row,
#     error lines from BOTH copies' log overrides are counted, and a second copy never chains a second excepthook
#  G  mutants: each deliberately broken copy is caught
import os, re, json, sqlite3, tempfile, importlib.util, traceback, threading, io, contextlib, sys
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
spec = importlib.util.spec_from_file_location("E", "wahome/engine.py"); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
DBP = os.path.join(tempfile.mkdtemp(), "h.db")
E.store_open(DBP); E.HERE = tempfile.mkdtemp()
ok = lambda n, c, *why: print(("PASS " if c else "FAIL ") + n + ("" if c or not why else f" {why}"))
REPO = os.environ.get("REPO") or os.path.abspath("../..")
ENG = open(os.path.join(REPO, "nfl_combo_planner.py")).read()
WAT = open(os.path.join(REPO, "watcher", "combo_watcher.py")).read()
SPA = open(os.path.join(REPO, "watcher", "spa", "settings.js"), encoding="utf-8").read()
tspec = importlib.util.spec_from_file_location("T", os.path.join(REPO, "tools", "read_prod_logs.py")); T = importlib.util.module_from_spec(tspec); tspec.loader.exec_module(T)
ORIG_HOOKS = (sys.excepthook, threading.excepthook)   # before any tick chains its own
NOW = 1_800_000_000.0
HOUR = 3600.0
KEYS_OK = {"bal_sizing_sent", "bal_sizing_429", "bal_full_sent", "bal_full_429", "bal_other_sent", "bal_other_429", "share_guard", "share_since", "share_bg",
           "share_borrow", "share_overlap_fb", "share_overlap_none", "share_merged", "acct_sent", "acct_cache", "acct_waited", "acct_guard",
           "sizing_blocked", "errors", "sells", "cuts", "guard_level", "disk", "samples"}


def saved(body):
    if os.path.exists(E.MAIN_SAVED):
        os.remove(E.MAIN_SAVED)
    if body is not None:
        open(E.MAIN_SAVED, "w").write(body if isinstance(body, str) else json.dumps(body))


def reset(off=False):
    saved(None)
    E.CFG["health_digest_off"] = off
    E.store_x("drop table if exists health_digest")
    E.store_x("drop table if exists sell_log")
    for v in E.BAL_REQ.values():
        v[:] = [0, 0]
    for k in E.BAL_SHARE_STATS:
        E.BAL_SHARE_STATS[k] = 0
    E.ACCT_STATS.update(sent=0, cache=0, waited=0, guard=0, told=0.0)
    E.HD.update(acc={}, base={}, cnt={"errors": 0, "sizing_blocked": 0}, since=0.0, last_at=0.0, started=False, rows=0, errs=0, boot=NOW)
    E.DBG.update(level=0, free=None)


def rows():
    return [dict(zip(("ts", "kind", "boot", "span", "data"), r[:4] + (json.loads(r[4]),))) for r in
            E.STORE["db"].execute("select ts, kind, boot, span, data from health_digest order by ts").fetchall()]


def sale(ts, why, result="sold", tk="KXA-1"):
    E.store_x("create table if not exists sell_log(ts real, ticker text, result text, why text, primary key(ts, ticker, result))")
    E.store_x("insert into sell_log(ts, ticker, result, why) values(?,?,?,?)", (ts, tk, result, why))


_W = []


def load_watcher():
    if not _W:
        wspec = importlib.util.spec_from_file_location("W", os.path.join(REPO, "watcher", "combo_watcher.py"))
        sys.path.insert(0, os.path.abspath("stub"))
        mod = importlib.util.module_from_spec(wspec); wspec.loader.exec_module(mod)
        _W.append(mod)
    return _W[0]


def load_copy():
    sp = importlib.util.spec_from_file_location("E", "wahome/engine.py"); m = importlib.util.module_from_spec(sp); sp.loader.exec_module(m)
    return m


def h_two_copies():
    """The watcher loads the engine twice: the trading copy `E` (counters that matter) and the hub's private copy. Only E writes the row."""
    W = load_watcher()
    saved(None)
    sys.excepthook, threading.excepthook = ORIG_HOOKS
    tdb = os.path.join(tempfile.mkdtemp(), "two.db")
    T, H2 = load_copy(), load_copy()
    for m in (T, H2):
        m.store_open(tdb); m.HERE = tempfile.mkdtemp(); m.CFG["health_digest_off"] = False
        m.HD["boot"] = NOW
    W.HD_TRADER["eng"] = T
    T.console_note = lambda msg: (W.hd_count_error(msg), None)        # the watcher's overrides, on both copies
    H2.console_note = lambda msg: (W.hd_count_error(msg), None)

    class FakeOdds:
        def engine(self):
            return H2
    calls = {"n": 0}
    real_sleep = W.time.sleep

    def fake_sleep(sec):
        calls["n"] += 1
        if calls["n"] == 2:                                    # between the first pass and the second: the trading copy's counters move
            T.BAL_REQ["sizing"][:] = [5, 2]
            T.BAL_SHARE_STATS["borrow"] = 3
            T.hd_count("sizing_blocked", 2)
            T.HD["every"] = 0.0
            T.console_note("scores: KeyError: 'x'")
            H2.console_note("hub: ValueError: bad")            # an error line from the hub's copy lands in the trading copy's row
            H2.BAL_REQ["sizing"][:] = [9, 9]                   # the hub copy's own counters are NOT the row (and it writes none)
        if calls["n"] >= 3:
            raise RuntimeError("stop")
    W.time.sleep = fake_sleep
    try:
        try:
            W.db_guard_loop(FakeOdds(), 60)
        except RuntimeError:
            pass
    finally:
        W.time.sleep = real_sleep
    con = sqlite3.connect(tdb)
    got = [(k, json.loads(d)) for k, d in con.execute("select kind, data from health_digest order by ts, id")]
    con.close()
    ok("H the guard thread wrote exactly one start row and one hour row (no double rows)", [k for k, _ in got] == ["start", "hour"], got)
    hour = got[1][1] if len(got) > 1 else {}
    ok("H the trading copy's counters (balance requests, shared reads, sizing blocks) are in the written row",
       hour.get("bal_sizing_sent") == 5 and hour.get("bal_sizing_429") == 2 and hour.get("share_borrow") == 3 and hour.get("sizing_blocked") == 2, hour)
    ok("H error lines from both copies' log overrides are counted", hour.get("errors") == 2, hour)
    ok("H the hub copy wrote nothing and never started its digest", H2.HD["started"] is False and H2.HD["rows"] == 0 and T.HD["rows"] == 2)
    hook = sys.excepthook
    H2.hd_install(); T.HD["hooked"] = False; T.hd_install(); load_copy().hd_install()
    ok("H a second or reloaded copy chains no extra excepthook", sys.excepthook is hook and getattr(hook, "_hd_hook", False) is True)
    sys.excepthook, threading.excepthook = ORIG_HOOKS
    T.HD["hooked"] = False
    saved(None)


def a_switch():
    reset()
    ok("A default is ON (CFG False, no file)", E.CFG["health_digest_off"] is False and E.hd_on() is True)
    for body, want, nm in ((False, True, "false"), (True, False, "true"), ("{junk", False, "unreadable"), ('{"health_digest_off": "no"}', False, "junk value"),
                           (0, True, "0 (a number zero reads as false, like kill_allows: allowed)"), (1, False, "1")):
        saved(body if isinstance(body, str) else {"health_digest_off": body})
        ok(f"A switch {nm}: allowed={want}", E.hd_on() is want)
    saved({"health_digest_off": True})
    ok("A switch on writes nothing", E.hd_tick(NOW) is None and E.STORE["db"].execute("select count(*) from sqlite_master where name='health_digest'").fetchone()[0] == 0)
    saved(None)


def b_counters():
    reset()
    E.BAL_REQ["sizing"][:] = [5, 2]
    E.BAL_REQ["full"][:] = [3, 0]
    E.BAL_SHARE_STATS["borrow"] = 4
    E.ACCT_STATS.update(sent=7, told=1.0)
    with contextlib.redirect_stdout(io.StringIO()) as out:
        E.acct_stats_note("cache", now=NOW + 7200)        # the hourly line: prints, then resets every live counter
    ok("B the hourly line still resets the live counters", E.BAL_REQ["sizing"] == [0, 0] and E.BAL_SHARE_STATS["borrow"] == 0 and "balance requests this hour" in out.getvalue())
    E.BAL_REQ["sizing"][:] = [1, 1]
    t = E.hd_totals()
    ok("B the banked hour plus the live counters add up", t["bal_sizing_sent"] == 6 and t["bal_sizing_429"] == 3 and t["bal_full_sent"] == 3 and t["share_borrow"] == 4 and t["acct_sent"] == 7, t)
    reset()
    E.hd_note_error("history: OperationalError: database is locked")
    E.hd_note_error("cash-out ok")
    E.console_note("scores: KeyError: 'x'")
    E.console_note("a plain line")
    E.console_note("Traceback (most recent call last):")
    ok("B console lines that name an exception or a Traceback are counted, plain lines are not", E.HD["cnt"]["errors"] == 3, E.HD["cnt"])
    sys.excepthook, threading.excepthook = ORIG_HOOKS
    old_sys, old_thr = ORIG_HOOKS
    E.HD["hooked"] = False
    try:
        E.hd_install()
        with contextlib.redirect_stderr(io.StringIO()):
            th = threading.Thread(target=lambda: 1 / 0); th.start(); th.join()
        ok("B an uncaught error in a thread is counted (and the old hook still ran)", E.HD["cnt"]["errors"] == 4, E.HD["cnt"])
    finally:
        sys.excepthook, threading.excepthook = old_sys, old_thr
        E.HD["hooked"] = False
    reset()
    real = E.fetch_account
    E.fetch_account = lambda *a, **k: (None, None, "slow")
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            r = E.sizing_base(balance=None, save=False)
        ok("B a panel that cannot be sized is counted and still gets no base", r[0] is None and E.HD["cnt"]["sizing_blocked"] == 1, E.HD["cnt"])
    finally:
        E.fetch_account = real


def i_samples():
    """(#1377) the per-hour error sample: type name + function name only, up to 3 distinct, display-only, off with the kill switch."""
    reset()
    E.HD["samp"] = []
    E.HD["cnt"]["errors"] = 0
    def noisy_fn():
        E.console_note("history: OperationalError: database is locked for key KXABC-123 balance $45.67")
    noisy_fn(); noisy_fn()
    E.console_note("scores: KeyError: 'x'")
    E.console_note("ValueError one"); E.console_note("TypeError two")
    ok("I distinct labels only, capped at 3, type + function", E.HD["samp"] == ["OperationalError@noisy_fn", "KeyError@i_samples", "ValueError@i_samples"], E.HD["samp"])
    ok("I the errors count is still exact", E.HD["cnt"]["errors"] == 5, E.HD["cnt"])
    sys.excepthook, threading.excepthook = ORIG_HOOKS
    E.HD["hooked"] = False
    try:
        E.hd_install()
        E.HD["samp"] = []
        def boom():
            return 1 / 0
        with contextlib.redirect_stderr(io.StringIO()):
            th = threading.Thread(target=boom); th.start(); th.join()
        ok("I an uncaught thread error is sampled as type@innermost function", E.HD["samp"] == ["ZeroDivisionError@boom"], E.HD["samp"])
    finally:
        sys.excepthook, threading.excepthook = ORIG_HOOKS
        E.HD["hooked"] = False
    E.hd_sample("Bad Type: $9.99 \n", "fn(key=abc)")
    ok("I a label is cut to identifier characters only", all(re.fullmatch(r"[A-Za-z0-9_]{1,40}@[A-Za-z0-9_<>]{1,40}", x) for x in E.HD["samp"]), E.HD["samp"])
    reset()
    E.HD["samp"] = []
    E.hd_tick(NOW)
    E.hd_sample("KeyError", "f1")
    d = E.hd_tick(NOW + HOUR + 5)
    ok("I the hour row carries the sample and the next row starts empty", d.get("samples") == ["KeyError@f1"] and E.HD["samp"] == [], d)
    d2 = E.hd_tick(NOW + 2 * HOUR + 10)
    ok("I a quiet hour has no samples key", "samples" not in d2, d2)
    saved({"health_digest_off": True})
    E.HD["samp"] = []
    ok("I kill switch on: no row is written (so no sample is kept)", E.hd_tick(NOW + 5 * HOUR) is None)
    saved(None)
    # guard: nothing outside the digest block reads the sample
    lo, hi = ENG.index("HD = {"), ENG.index("def _hours_to(")
    body, outside = ENG[lo:hi], ENG[:lo] + ENG[hi:]
    ok("I record-only guard: no code outside the digest block touches the sample",
       'HD["samp"]' not in outside and "hd_sample(" not in outside and "HD_SAMP_MAX" not in outside, re.findall(r".{30}(?:HD\[.samp.\]|hd_sample\(|HD_SAMP_MAX).{10}", outside))
    ok("I the sample code makes no order, balance, key or account call", not re.search(r"kalshi_send|fetch_account|requests\.|place_order|sell_single", body))


def c_rows():
    reset()
    E.BAL_REQ["sizing"][:] = [2, 1]
    d0 = E.hd_tick(NOW + 150)
    rs = rows()
    ok("C the first call writes a start row with no counts", d0 == {"guard_level": 0} and len(rs) == 1 and rs[0]["kind"] == "start" and rs[0]["span"] == 0, rs)
    ok("C nothing more inside the hour", E.hd_tick(NOW + 150 + 600) is None and len(rows()) == 1)
    sale(NOW + 100, "smart"); sale(NOW + 200, "a waiting take-profit sell filled on Kalshi", tk="KXA-2"); sale(NOW + 300, "cut loss", tk="KXA-3")
    sale(NOW + 400, "smart", result="failed", tk="KXA-4"); sale(NOW + 400, "lock in", result="hedged", tk="KXA-5")
    E.BAL_REQ["sizing"][:] = [5, 3]
    E.hd_count("sizing_blocked", 2)
    E.DBG.update(level=1, free=1800.0)
    d = E.hd_tick(NOW + HOUR + 200)
    ok("C an hour later: one hour row with the counts since the start", d is not None and len(rows()) == 2 and rows()[1]["kind"] == "hour", rows())
    ok("C balance sent/429 by caller", d["bal_sizing_sent"] == 5 and d["bal_sizing_429"] == 3 and d["bal_full_sent"] == 0, d)
    sale(NOW + 450, "chooser cut: the game turned", tk="KXA-7")
    E.BAL_REQ["sizing"][:] = [5, 3]
    ok("C a chooser cut counts as a cut", E.hd_fills(NOW + 440, NOW + 460) == (0, 1))
    ok("C sizing blocks, sales (cuts counted apart; failed and hedged rows are not fills), guard level, free disk label",
       d["sizing_blocked"] == 2 and d["sells"] == 2 and d["cuts"] == 1 and d["guard_level"] == 1 and d["disk"] == "1.2-2.5GB", d)
    ok("C the row keeps only whitelisted names; every value is a whole number except the disk label",
       set(d) <= KEYS_OK and all(isinstance(v, int) for k, v in d.items() if k != "disk"), set(d) - KEYS_OK)
    sale(NOW + HOUR + 500, "smart", tk="KXA-6")
    E.BAL_REQ["sizing"][:] = [6, 3]
    d2 = E.hd_tick(NOW + 2 * HOUR + 300)
    ok("C the next hour counts only what is new (deltas, no double count)", d2["bal_sizing_sent"] == 1 and d2["bal_sizing_429"] == 0 and d2["sells"] == 1 and d2["sizing_blocked"] == 0, d2)
    ok("C free-disk label buckets", [E.hd_disk_bucket(x) for x in (None, 100, 1500, 3000, 9000, 50000)] == ["unknown", "<1.2GB", "1.2-2.5GB", "2.5-5GB", "5-20GB", "20GB+"])
    E.store_x("insert into health_digest(ts, kind, boot, span, data) values(?,?,?,?,?)", (NOW - 20 * 86400, "hour", 0, 3600, "{}"))
    E.hd_tick(NOW + 3 * HOUR + 400)
    ok("C rows older than 14 days are removed", all(r["ts"] > NOW + 3 * HOUR - 14 * 86400 for r in rows()), [r["ts"] for r in rows()][:2])
    E.HD.update(started=False, boot=NOW + 5 * HOUR)
    E.hd_tick(NOW + 5 * HOUR + 150)
    ok("C a restart is a second start row with its own boot time", [r["kind"] for r in rows()].count("start") == 2 and len({r["boot"] for r in rows() if r["kind"] == "start"}) == 2)
    E.store_x("drop table health_digest")
    E.HD.update(started=True, last_at=0.0)
    ok("C a failed write never raises (no table to write to still re-creates it)", E.hd_tick(NOW + 9 * HOUR) is not None)
    saved({"health_digest_off": True})
    E.HD.update(last_at=0.0)
    n = len(rows())
    E.hd_tick(NOW + 20 * HOUR)
    ok("C kill switch: no new row", len(rows()) == n)
    saved(None)


def d_guard():
    reset()
    ok("D the table is one of the size guard's pruned tables", "health_digest" in [t for t, *_ in E._dbg_specs()])
    E.hd_table()
    for i in range(30):
        E.store_x("insert into health_digest(ts, kind, boot, span, data) values(?,?,?,?,?)", (NOW - i * 86400, "hour", 0, 3600, "{}"))
    E.dbg_trim(1, NOW)
    left = [r["ts"] for r in rows()]
    ok("D tight level keeps only half the days (7)", left and min(left) >= NOW - 7 * 86400 - 1 and len(left) == 8, len(left))
    E.dbg_trim(2, NOW)
    ok("D paused level keeps a quarter of the days but never under 2", min(r["ts"] for r in rows()) >= NOW - 3.5 * 86400 - 1 and len(rows()) >= 3)
    E.DBG["level"] = 2
    ok("D the digest still writes while the recorders are paused (tiny, and it is what shows the pause)", E.hd_tick(NOW + 100) is not None)
    E.DBG["level"] = 0


def e_surface():
    ok("E six places: CFG default False", E.CFG.get("health_digest_off") is False)
    ok("E six places: SHARED_KEYS", "health_digest_off" in E.SHARED_KEYS)
    ok("E six places: engine WATCHER_SYNCED tuple", re.search(r"WATCHER_SYNCED\s*=\s*\([^)]*health_digest_off", ENG, re.S) is not None)
    ok("E six places: watcher SYNCED", re.search(r"\nSYNCED\s*=\s*\([^)]*health_digest_off", WAT, re.S) is not None)
    ok("E six places: watcher SET_KEYS", re.search(r"SET_KEYS\s*=\s*\([^)]*health_digest_off", WAT, re.S) is not None)
    ok("E six places: engine settings page switch", 'switch("health_digest_off"' in ENG)
    ok("E six places: Settings page toggle", "tgl('health_digest_off'" in SPA)
    m = re.search(r"def db_guard_loop.*?\n\n\n", WAT, re.S)
    ok("E the guard's thread ticks the TRADING copy, inside its try", m is not None and "T.hd_tick(" in m.group(0) and "H.hd_tick(" not in m.group(0) and m.group(0).index("T.hd_tick(") < m.group(0).index("except Exception"))
    ok("E both watcher copies' log overrides count error lines, and main registers E as the digest's copy",
       WAT.count("lambda msg: (hd_count_error(msg), log(msg))") == 2 and 'HD_TRADER["eng"] = E' in WAT)
    body = "".join(re.findall(r"def (?:hd_\w+|_hd_live)\(.*?(?=\n\ndef |\n\n\n)", ENG, re.S))
    ok("E no order, balance read, key or account call anywhere in the digest block",
       body and not re.search(r"kalshi_send|fetch_account|requests\.|account_get|place_order|sell_single|rts_|log_decision|CFG\[[^]]*\]\s*=", body), re.findall(r"kalshi_send|fetch_account|requests\.", body))
    ok("E the only table it writes is health_digest", set(re.findall(r"(?:insert into|delete from|create table if not exists|drop table)\s+(\w+)", body)) == {"health_digest"})


def T_sample_txt():
    ans = {"columns": ["ts", "kind", "boot", "span", "data"], "rows": [[1_800_100_000.0, "hour", 1_800_100_000.0, 3600,
           json.dumps({"errors": 2, "samples": ["KeyError@f", "ValueError@g"], "disk": "5-20GB"})]]}
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        T.show_digest(ans, False)
    return buf.getvalue()


def f_reader():
    now = 1_800_100_000.0
    sample = [
        {"ts": now, "kind": "start", "boot": now, "span": 0, "data": json.dumps({"guard_level": 0})},
        {"ts": now + 3600, "kind": "hour", "boot": now, "span": 3600, "data": json.dumps({"bal_sizing_sent": 5, "bal_sizing_429": 2, "bal_full_sent": 3, "bal_full_429": 0, "share_borrow": 4,
                                                                                 "sizing_blocked": 1, "errors": 2, "sells": 3, "cuts": 1, "guard_level": 1, "disk": "5-20GB"})},
        {"ts": now + 7200, "kind": "hour", "boot": now, "span": 3600, "data": json.dumps({"bal_sizing_sent": 1, "bal_sizing_429": 1, "errors": 1, "guard_level": 2, "disk": "2.5-5GB"})},
        {"ts": now + 9000, "kind": "start", "boot": now + 9000, "span": 0, "data": "{not json"}]
    ans = {"columns": ["ts", "kind", "boot", "span", "data"], "rows": [[r["ts"], r["kind"], r["boot"], r["span"], r["data"]] for r in sample]}
    rs = T.digest_rows(ans)
    ok("F rows parse, a broken data cell becomes an empty one", len(rs) == 4 and rs[3]["data"] == {} and rs[1]["data"]["bal_full_sent"] == 3)
    t = T.digest_summary(rs)
    ok("F totals: counts add, restarts = start rows, highest guard level, latest disk", t["bal_sizing_sent"] == 6 and t["bal_sizing_429"] == 3 and t["errors"] == 3 and t["restarts"] == 2
       and t["hours"] == 2 and t["guard_level_max"] == 2 and t["disk"] == "2.5-5GB" and t["sells"] == 3, t)
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        T.show_digest(ans, False)
    txt = buf.getvalue()
    ok("F text: one line per row and a total", "START (restart)" in txt and "sizing 5/2" in txt and "balance requests 9 sent, 3 answered 429" in txt and "restarts 2" in txt, txt)
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        T.show_digest({"columns": [], "rows": []}, False)
    ok("F the reader shows the hour's error sample", "error sample: KeyError@f" in T_sample_txt(), None)
    ok("F empty answer says why", "No digest rows" in buf.getvalue())
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        T.show_digest(ans, True)
    ok("F --json: one object per row", len(buf.getvalue().strip().splitlines()) == 4 and json.loads(buf.getvalue().splitlines()[1])["data"]["errors"] == 2)
    sql = T.DIGEST_SQL.format(since=1_700_000_000.4)
    ok("F the question is one plain SELECT on the one table", sql.lower().startswith("select ") and ";" not in sql and "health_digest" in sql and not re.search(r"insert|update|delete|drop|attach", sql, re.I), sql)
    ok("F the reader sends only that SELECT and never writes", "fetch_db(url, tok, None, DIGEST_SQL" in open(os.path.join(REPO, "tools", "read_prod_logs.py")).read())
    # the Mac's own scrubber (read-only connection, SELECT only) must leave the counts alone
    try:
        W = load_watcher()
    except Exception as err:
        ok("F watcher module loads for the scrubber check", False, repr(err)); return
    reset()
    E.BAL_REQ["sizing"][:] = [5, 2]
    E.hd_count("errors", 2)
    E.hd_tick(NOW)
    E.hd_tick(NOW + HOUR + 1)
    home = tempfile.mkdtemp()
    con = sqlite3.connect(os.path.join(home, W.LOG_DB_FILE)); con.execute("pragma journal_mode=wal")
    con.execute("create table health_digest(id integer primary key autoincrement, ts real, kind text, boot real, span real, data text)")
    for r in rows():
        con.execute("insert into health_digest(ts, kind, boot, span, data) values(?,?,?,?,?)", (r["ts"], r["kind"], r["boot"], r["span"], json.dumps(r["data"], sort_keys=True)))
    con.commit(); con.close()
    try:
        out = json.loads(W.log_db_answer({}, E, {"sql": sql.replace("1700000000", "0")}, home=home))
        back = T.digest_rows(out)
        ok("F through the Mac's read-only scrubber the rows come back unchanged", len(back) == 2 and back[1]["data"]["bal_sizing_sent"] == 5 and back[1]["data"]["errors"] == 2 and back[1]["data"]["disk"] in KEYS_OK | {"unknown", "20GB+", "5-20GB"}, out)
    except Exception as err:
        ok("F through the Mac's read-only scrubber the rows come back unchanged", False, repr(err))


def g_mutants():
    src = ENG

    def caught(name, old, new, check):
        if src.count(old) < 1:
            ok(f"G mutant '{name}' applies", False, "anchor not found"); return
        mod = src.replace(old, new, 1)
        try:
            ok(f"G mutant caught: {name}", check(mod) is False)
        except Exception:
            ok(f"G mutant caught: {name}", True)

    def run_with(mod, fn):
        p = os.path.join(tempfile.mkdtemp(), "mut.py")
        open(p, "w").write(mod)
        sp = importlib.util.spec_from_file_location("MUT", p); M = importlib.util.module_from_spec(sp)
        os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
        sp.loader.exec_module(M)
        M.store_open(os.path.join(tempfile.mkdtemp(), "m.db"))
        return fn(M)

    def kill_switch(M):
        saved({"health_digest_off": True})
        try:
            return M.hd_tick(NOW + 1) is None
        finally:
            saved(None)

    def banked(M):
        M.BAL_REQ["sizing"][:] = [4, 1]
        M.ACCT_STATS.update(told=1.0)
        with contextlib.redirect_stdout(io.StringIO()):
            M.acct_stats_note("cache", now=NOW + 7200)
        return M.hd_totals().get("bal_sizing_sent") == 4

    def deltas(M):
        M.hd_tick(NOW + 1)
        M.BAL_REQ["sizing"][:] = [3, 0]
        M.hd_tick(NOW + HOUR + 5)
        M.hd_tick(NOW + 2 * HOUR + 10)
        return json.loads(M.STORE["db"].execute("select data from health_digest order by ts desc limit 1").fetchone()[0]).get("bal_sizing_sent") == 0

    def cuts(M):
        M.store_x("create table if not exists sell_log(ts real, ticker text, result text, why text)")
        M.store_x("insert into sell_log values(?,?,?,?)", (NOW + 5, "T", "sold", "cut loss"))
        return M.hd_fills(NOW, NOW + 10) == (0, 1)

    caught("kill switch ignored", 'return kill_allows("health_digest_off") is True', "return True", lambda m: run_with(m, kill_switch))
    caught("hourly reset no longer banks the counts", "            hd_bank()  ", "            pass  ", lambda m: run_with(m, banked))
    caught("rows are totals, not deltas", "d = {k: max(0, v - base.get(k, 0)) for k, v in tot.items()", "d = {k: max(0, v) for k, v in tot.items()", lambda m: run_with(m, deltas))
    caught("cut loss counted as a plain sale", 'startswith("cut")', 'startswith("zzz")', lambda m: run_with(m, cuts))


for name, fn in (("a", a_switch), ("b", b_counters), ("i", i_samples), ("c", c_rows), ("d", d_guard), ("e", e_surface), ("f", f_reader), ("h", h_two_copies), ("g", g_mutants)):
    try:
        fn()
    except Exception:
        print("FAIL " + name + " raised: " + traceback.format_exc().strip().splitlines()[-1])
        traceback.print_exc()
    finally:
        saved(None)
