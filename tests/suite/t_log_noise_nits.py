# CHECK: group=engine
# Log-noise and review-nit cleanup (docs/changes/log-noise-and-nits.md). No buy, sell, sizing or limit change.
#  A  the `cell skip: left out N bets` console line prints on a change, else at most once per CELL_LOG["every"] seconds, and prints again after a clear pass
#  B  the 208 extreme-price read streams and keeps only the first row per (market, side, band): same cells as the full read, fewer rows held
#  C  sp_transport(write=False) (the Settings card's read) never creates or rewrites known_hosts; the sync path still does
#  D  _pp_write_conf takes the shared-pool save lock (refuses while the invite save holds it) and still keeps other fields
#  E  the combo shadow's live-posterior read never writes or clears the shared LVP_CACHE; the money path still does
import os, json, time, sqlite3, tempfile, importlib.util, traceback, threading
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
ok = lambda n, c, *why: print(("PASS " if c else "FAIL ") + n + ("" if c or not why else f" {why}"))
spec = importlib.util.spec_from_file_location("E", "wahome/engine.py"); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
E.store_open(os.path.join(tempfile.mkdtemp(), "h.db"))
NOW = 1_800_000_000.0


def section(name, fn):
    try:
        fn()
    except Exception:
        print("FAIL " + name + " raised: " + " | ".join(traceback.format_exc().strip().splitlines()[-3:]))


def a_cell_log():
    E.CELL_LOG.update(n=0, at=0.0)
    d = E.cell_log_due
    ok("A the first skip prints", d(2, NOW) is True)
    ok("A the same count two minutes later is quiet", d(2, NOW + 120) is False and d(2, NOW + 600) is False)
    ok("A a changed count prints at once", d(3, NOW + 700) is True)
    ok("A the same count again inside the window is quiet, after the window it prints once", d(3, NOW + 800) is False and d(3, NOW + 700 + E.CELL_LOG["every"] + 1) is True)
    ok("A a pass that leaves nothing out is silent and resets, so the next skip prints", d(0, NOW + 9000) is False and d(3, NOW + 9060) is True)
    E.CELL_LOG.update(n=0, at=0.0)
    ok("A a clock that went backwards prints (never stuck quiet)", d(1, NOW) is True and d(1, NOW - 5000) is True)
    # through the real pass: the filter's answer is the same either way, only the log line is thinned
    E.CELL_LOG.update(n=0, at=0.0)
    E.cell_skip_filter = lambda items, now: ([], list(items))
    lines = []
    real = {"status": "draft", "items": [{"id": "a", "state": "draft", "legs": []}]}
    E.fal_on = lambda st: False
    E.look_ahead_on = lambda: True
    outs = [E._fa_candidates({}, real, NOW + i * 120, {"level": 0}, lambda *a: lines.append(a)) for i in range(5)]
    cs = [l for l in lines if "cell skip" in str(l[0])]
    ok("A five passes two minutes apart log the line once and every pass still leaves the bet out", len(cs) == 1 and all(o == [] for o in outs), (cs, outs))
    lines.clear()
    E._fa_candidates({}, real, NOW + 5000, {"level": 0}, lambda *a: lines.append(a), quiet=True)
    ok("A a quiet (evidence-only) pass never logs it", not lines)


def b_xhold():
    D = 86400
    d = tempfile.mkdtemp()
    inwin = int(NOW - 3 * D)
    p = os.path.join(d, "h.db")
    db = sqlite3.connect(p)
    db.executescript("create table bp_mkt(id integer primary key, ticker text, ev text, sp text, kind text, result integer, rs integer, first integer);"
                     "create table bp_path(m integer, ts integer, bid integer, ask integer);"
                     "create table ledger(ticker text, legs text);")
    rowsq = [(1, "KXNBAGAME-26DEC02AAABBB-AAA", "KXNBAGAME-26DEC02AAABBB", "nba", "game", 1, 1, inwin)]
    db.executemany("insert into bp_mkt values(?,?,?,?,?,?,?,?)", rowsq)
    # market 1: YES 92c (fav yes) then 94, 95 (same keys: dropped), then a 4c YES-long book at 30/40 (new keys), then 30/40 again
    paths = [(inwin + 1, 910, 920), (inwin + 2, 930, 940), (inwin + 3, 940, 950), (inwin + 4, 30, 40), (inwin + 5, 30, 40)]
    db.executemany("insert into bp_path values(1,?,?,?)", paths)
    db.commit(); db.close()
    full = []
    import contextlib, io
    with contextlib.redirect_stdout(io.StringIO()):
        full = E.recorder_extreme_rows(NOW, p, 300000, E.sp_xh_held_events)
        kept = E.sp_xh_read_rows(NOW, p)
    ok("B the plain read still returns every in-band row", len(full) == 5, len(full))
    ok("B the streamed read keeps fewer rows (first per side and band)", 0 < len(kept) < len(full), len(kept))
    a = E.sp_xh_cells_from_rows(full, NOW, 1, 1)
    b = E.sp_xh_cells_from_rows(kept, NOW, 1, 1)
    ok("B the cells are identical either way", a == b and len(a) > 0, (a, b))
    ok("B sp_xh_entries: a crossed, empty or 100c book makes nothing", E.sp_xh_entries(0, 920) == [] and E.sp_xh_entries(930, 920) == [] and E.sp_xh_entries(990, 1000) == [])


def c_transport():
    h = tempfile.mkdtemp()
    E.HERE = h
    kp = os.path.join(h, E.SP_KEY_FILE)
    open(kp, "w").write(E.SP_KEY_HEAD + "\nx\n" + E.SP_KEY_FOOT + "\n")
    E.sp_key_state = lambda: "ok"
    E.sp_key_path = lambda: kp
    conf = {"remote": "git@github.com:peetah-138/combo-shared-pool.git", "dir": "", "analyst_pubkey": ""}
    kh = os.path.join(E.sp_home(), "known_hosts")
    okk, tx = E.sp_transport(conf, write=False)
    ok("C a read-path call says yes but writes no known_hosts", okk and not os.path.exists(kh) and not os.path.exists(kh + ".new"))
    os.makedirs(E.sp_home(), exist_ok=True)
    open(kh, "w").write("tampered")
    E.sp_transport(conf, write=False)
    ok("C a read-path call leaves a stale file alone", open(kh).read() == "tampered")
    okk, tx = E.sp_transport(conf)
    ok("C the sync path still pins it", okk and tx.get("env") and open(kh).read() == E.SP_GH_HOST)
    E.sp_conf = lambda: conf
    E.sp_on = lambda: True
    os.remove(kh)
    E.sp_view(NOW)
    ok("C sp_view (the Settings card) does not write it", not os.path.exists(kh))


def d_pp_lock():
    h = tempfile.mkdtemp()
    E.HERE = h
    path = os.path.join(h, "combo_sharedpool.json")
    json.dump({"remote": "git@github.com:a/b.git", "other": 1}, open(path, "w"))
    E.pa_conf = lambda: {"tool": ""}
    E._pa_tool_ok = lambda t, r: False
    r = E._pp_write_conf("ab" * 32, "/t/pool_analyze.py")
    d = json.load(open(path))
    ok("D it still saves and keeps other fields", r is True and d["analyst_pubkey"] == "ab" * 32 and d["other"] == 1 and d["remote"].startswith("git@"), d)
    ok("D and it gives the lock back", E.SP_INVITE_LOCK.acquire(blocking=False) and not E.SP_INVITE_LOCK.release())
    fd, why = E._sp_save_take()
    ok("D the lock can be taken", why == "")
    t0 = time.time()
    real_take = E._sp_save_take
    E._sp_save_take = lambda wait=0.0: real_take(wait=0.2)
    try:
        E._pp_write_conf("cd" * 32, "/t/x.py"); raised = False
    except OSError:
        raised = True
    finally:
        E._sp_save_take = real_take
    ok("D while an invite save holds the lock it refuses (raises) and changes nothing", raised and json.load(open(path))["analyst_pubkey"] == "ab" * 32 and time.time() - t0 < 5)
    E._sp_save_drop(fd)
    fd2, why2 = E._sp_save_take()
    okk, msg = E.sp_invite_apply("COMBOPOOL1.x")
    ok("D sp_invite_apply is refused as busy while the lock is held", not okk and msg == E.SP_BUSY_MSG, msg)
    E._sp_save_drop(fd2)
    # waiting works: released by another thread
    fd3, _ = E._sp_save_take()
    threading.Timer(0.3, lambda: E._sp_save_drop(fd3)).start()
    fd4, why4 = E._sp_save_take(wait=3.0)
    ok("D a waiting save gets the lock once it is free", why4 == "")
    E._sp_save_drop(fd4)


def e_cache():
    E.LVP_CACHE.clear()
    E.live_post_on = lambda: True
    E.live_post_book = lambda tk, side, now: (0.50, 0.54, 0.52)
    E._ecs_model = lambda t, pre, sc: 0.6
    E.lv_evidence = lambda lg, now: 0.0
    E._knob_bet_chain = lambda tks: ["nba"]
    sc = {"state": "in", "frac": 0.5}
    r = E.live_posterior("KXNBAGAME-26NOV23LALBOS-LAL", "yes", 0.5, sc, NOW, store=False)
    ok("E store=False answers but writes nothing", r and r.get("p") and not E.LVP_CACHE, r)
    E.LVP_CACHE.update({("a", "yes"): (NOW, {"p": 0.1})})
    for i in range(3100):
        E.LVP_CACHE[("x%d" % i, "yes")] = (NOW, {})
    n = len(E.LVP_CACHE)
    E.live_posterior("KXNBAGAME-26NOV23LALBOS-LAL", "yes", 0.5, sc, NOW, store=False)
    ok("E store=False never clears a full shared cache", len(E.LVP_CACHE) == n)
    E.LVP_CACHE.clear()
    E.live_posterior("KXNBAGAME-26NOV23LALBOS-LAL", "yes", 0.5, sc, NOW)
    ok("E the money path still stores", len(E.LVP_CACHE) == 1)
    r2 = E.live_posterior("KXNBAGAME-26NOV23LALBOS-LAL", "yes", 0.5, sc, NOW, store=False)
    ok("E store=False still reads a fresh cached answer", r2 is E.LVP_CACHE[("KXNBAGAME-26NOV23LALBOS-LAL", "yes")][1])
    # the shadow's own caller
    E.LVP_CACHE.clear()
    E.leg_score = lambda l: dict(sc)
    E.score_age = lambda sport, now=None: 10
    E.ticker_sport = lambda tk: "nba"
    E.at_break = lambda s: False
    h = {"need": [(("yes", "KXNBAGAME-26NOV23LALBOS-LAL"), 1)], "ch_of": {"KXNBAGAME-26NOV23LALBOS-LAL": 0.52}, "pre_of": {"KXNBAGAME-26NOV23LALBOS-LAL": 0.5}}
    out = E.cps_legs(h, NOW)
    ok("E cps_legs gets a posterior and leaves the shared cache empty", out and out[0][1] is not None and not E.LVP_CACHE, (out, dict(E.LVP_CACHE)))
    src = open("wahome/engine.py", encoding="utf-8").read()
    a = src.index("def cps_legs(")
    ok("E the shadow call site passes store=False", "store=False" in src[a:a + 1600])


for n, f in (("A", a_cell_log), ("B", b_xhold), ("C", c_transport), ("D", d_pp_lock), ("E", e_cache)):
    section(n, f)
