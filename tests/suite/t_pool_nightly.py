# CHECK: group=engine
# The nightly pool analysis job (kill switch `pool_analysis_off`, host flag `pool_analysis_host`, default off): runs inside the live engine copy only, once a
# day, in a low-priority separate process, on the ONE install flagged as the analysis host. Fail closed; counts-only log; pooled cells still only ADD skips.
#  A  wiring: defaults, tri-state kill switch, strict host flag, the registrations a switch needs, started in the safe place
#  B  when it is due: once per UTC day, after a jittered start, bounded retries
#  C  the gates: every closed gate runs nothing at all
#  D  a real run end to end (the real tool in its own process): signed pack, state, counts-only log, the engine accepts the pack
#  E  fail closed: no tool, a link, a loose key, no pool, a second copy, a timeout, junk output, a failed run leaves the old pack
#  F  money gate pins: pooled cells only add skips (own entry wins), the job touches no order or ledger code, the verdict code is unchanged
#  G  tools/pool_status.py: read-only, counts only
#  H  mutants: break each guard and watch a check fail
import os, re, sys, json, time, shutil, tempfile, traceback, importlib.util, io, contextlib, subprocess
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
ok = lambda n, c, *why: print(("PASS " if c else "FAIL ") + n + ("" if c or not why else f" {why}"))
REPO = os.environ.get("REPO", ".")
spec = importlib.util.spec_from_file_location("E", "wahome/engine.py"); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
E.store_open(os.path.join(tempfile.mkdtemp(), "h.db"))
ENG = open("wahome/engine.py", encoding="utf-8").read()
WAT = open("wtest/combo_watcher.py", encoding="utf-8").read()
SET = open("wtest/spa/settings.js", encoding="utf-8").read()
sys.path.insert(0, os.path.join(REPO, "tools"))
import pool_analyze as PA
import pool_status as PS
TOOL = os.path.join(REPO, "tools", "pool_analyze.py")
STATUS = os.path.join(REPO, "tools", "pool_status.py")
IDS = ["%016x" % (0xB1B2C3D4E5F60000 + i) for i in range(3)]
REAL_HOME = os.environ.get("HOME", "")


def section(name, fn):
    try:
        fn()
    except Exception:
        print("FAIL " + name + " raised: " + " | ".join(traceback.format_exc().strip().splitlines()[-3:]))


def func_src(name):
    i = ENG.index("\ndef %s(" % name) + 1
    j = ENG.index("\n\n\n", i)
    return ENG[i:j] + "\n"


class Mut:
    """Swap a mutated copy of an engine function in for a block; the original comes back after."""
    def __init__(self, name, old, new):
        self.name, self.real, src = name, getattr(E, name), func_src(name)
        self.good = src.count(old) == 1
        if self.good:
            exec(src.replace(old, new), E.__dict__)
            self.m = getattr(E, name)
        setattr(E, name, self.real)

    def __enter__(self):
        if self.good:
            setattr(E, self.name, self.m)
        return self

    def __exit__(self, *a):
        setattr(E, self.name, self.real)


def fresh(settings=None, host=True, off=False, extra=None):
    """A new engine home folder + settings file + pool conf; returns it."""
    E.HERE = tempfile.mkdtemp()
    s = dict(settings or {})
    if host:
        s["pool_analysis_host"] = True
    if off:
        s["pool_analysis_off"] = True
    p = os.path.join(E.HERE, "saved.json")
    open(p, "w").write(json.dumps(s))
    E.MAIN_SAVED = p
    E.SP_RUN.update(pack=None, pack_at=None)
    conf = dict(extra or {})
    open(os.path.join(E.HERE, "combo_sharedpool.json"), "w").write(json.dumps(conf))
    return E.HERE


def say(fn, *a, **k):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        r = fn(*a, **k)
    return r, buf.getvalue()


class Spy:
    def __init__(self, out="", rc=0, boom=None):
        self.calls, self.out, self.rc, self.boom = [], out, rc, boom

    def __call__(self, argv, timeout):
        self.calls.append((argv, timeout))
        if self.boom:
            raise self.boom
        return self.rc, self.out


GOOD_OUT = "RESULT pool_pack installs=2 cells=3 losing_agreed=1 files_ignored=0 valid_days=10\nRESULT pool_pack written\n"
DAY0 = 1_800_000_000          # 2027-01-15 08:00 UTC
MIDNIGHT = DAY0 - DAY0 % 86400


def due_time(day_start=MIDNIGHT):
    return day_start + 23 * 3600


def setup_tool(home, pubkey=""):
    """A planner-checkout-like folder with the real tool, an analyst key, a pool folder; writes the conf. Returns (pool, key, tool)."""
    pool, d = os.path.join(home, "pool"), os.path.join(home, "co")
    os.makedirs(pool); os.makedirs(d)
    tool = os.path.join(d, "pool_analyze.py"); shutil.copy(TOOL, tool)
    key = os.path.join(home, "analyst.key")
    os.environ["HOME"] = home
    PA.init_key(key)
    pub = PA.ed_pub(PA.load_seed(key)).hex()
    open(os.path.join(home, "combo_sharedpool.json"), "w").write(json.dumps({"dir": pool, "analyst_pubkey": pubkey or pub, "analysis_tool": tool, "analysis_key": key}))
    return pool, key, tool


def upload(pool, pseudo, mean=-0.4, n=60):
    day = time.strftime("%Y-%m-%d", time.gmtime())
    d = os.path.join(pool, "contrib", pseudo); os.makedirs(d, exist_ok=True)
    cell = {"type": "combo", "league": "nba", "n": n, "wins": n // 5, "days": 8, "sum_r": round(n * mean, 4), "sum_r2": round(n * (mean * mean + 0.04), 4)}
    json.dump({"schema": 1, "kind": "cells", "pseudo": pseudo, "day": day, "cells": [cell]}, open(os.path.join(d, day + ".json"), "w"))


def A():
    fresh(host=False)
    ok("A the kill switch defaults on, the host flag defaults off", E.CFG.get("pool_analysis_off") is False and E.CFG.get("pool_analysis_host") is False)
    for body, want, nm in ((None, True, "no file"), ({"pool_analysis_off": False}, True, "false"), ({"pool_analysis_off": True}, False, "true"),
                           ('{"pool_analysis_off": "no"', False, "junk"), ({"pool_analysis_off": 1}, False, "1 is off"), ({"pool_analysis_off": "weird"}, False, "weird string")):
        if body is None:
            os.remove(E.MAIN_SAVED)
        else:
            open(E.MAIN_SAVED, "w").write(body if isinstance(body, str) else json.dumps(body))
        ok("A kill switch tri-state " + nm, E.pa_off_ok() is want, E.pa_off_ok())
    for v, want in ((True, True), (False, False), ("true", False), (1, False), ("yes", False), (None, False), ([True], False)):
        open(E.MAIN_SAVED, "w").write(json.dumps({"pool_analysis_host": v}))
        ok("A host flag %r -> %s" % (v, want), E.pa_is_host() is want)
    open(E.MAIN_SAVED, "w").write("[1]")
    ok("A unreadable settings are not the host", E.pa_is_host() is False)
    os.remove(E.MAIN_SAVED)
    ok("A no settings file: default is not the host (a friend's install)", E.pa_is_host() is False)
    ok("A SHARED_KEYS", "pool_analysis_off" in E.SHARED_KEYS and "pool_analysis_host" in E.SHARED_KEYS)
    ok("A engine WATCHER_SYNCED", re.search(r"WATCHER_SYNCED\s*=\s*\([^)]*pool_analysis_off", ENG, re.S) is not None)
    ok("A watcher SYNCED + phone list", WAT.count('"pool_analysis_off"') >= 2 and WAT.count('"pool_analysis_host"') >= 2)
    ok("A settings page toggles", "tgl('pool_analysis_off'" in SET and "tgl('pool_analysis_host'" in SET)
    ok("A switch() rows", 'switch("pool_analysis_off"' in ENG and 'switch("pool_analysis_host"' in ENG)
    ok("A watcher starts it in the safe place, once, after the pool and before the next job", WAT.count("E.pa_start()") == 1 and WAT.index("E.sp_start()") < WAT.index("E.pa_start()") < WAT.index("E.lte_start()"))
    ok("A never started from the web-app copy", "A.pa_start" not in WAT and "H.pa_start" not in WAT)
    ok("A the hourly sync and the analysis share one pool lock", 'with SP_RUN["lock"]' in func_src("sp_tick") and 'SP_RUN["lock"].acquire' in func_src("pa_run"))
    ok("A the Pi never starts it", E.ROLE_BACKUP is False)
    E.ROLE_BACKUP = True
    ok("A backup role: start refuses and the gate is closed", E.pa_start() is False and E.pa_gate()[0] is False)
    E.ROLE_BACKUP = False


def B():
    ok("B due after the start on a new day", E.pa_due(due_time(), {}) is True)
    ok("B not due before the day's start hour", E.pa_due(MIDNIGHT + 3600, {}) is False)
    day = time.strftime("%Y-%m-%d", time.gmtime(MIDNIGHT))
    ok("B done today = not due again", E.pa_due(due_time(), {"ok_day": day}) is False)
    ok("B done yesterday = due today", E.pa_due(due_time(), {"ok_day": "2000-01-01"}) is True)
    t0 = MIDNIGHT + 12 * 3600
    ok("B a failed try waits for the retry gap", E.pa_due(t0 + 600, {"try_day": day, "tries": 1, "try_at": t0}) is False and E.pa_due(t0 + 4 * 3600, {"try_day": day, "tries": 1, "try_at": t0}) is True)
    ok("B at most max_tries a day", E.pa_due(MIDNIGHT + 23 * 3600 + 3600, {"try_day": day, "tries": E.PA["max_tries"], "try_at": t0}) is False)
    ok("B junk state counts as not due (fail closed)", E.pa_due(due_time(), {"try_day": day, "tries": "x", "try_at": None}) is False)
    starts = set()
    for i in range(40):
        d0 = MIDNIGHT + i * 86400
        lo = d0 + E.PA["hour"] * 3600
        # the first second it is due that day
        t = next((s for s in range(lo - 1, lo + E.PA["jitter"] + 2, 1) if E.pa_due(s, {})), None)
        starts.add(t - lo if t else None)
    ok("B the start is jittered (varies by day) and inside the window", len(starts) > 10 and None not in starts and all(0 <= x < E.PA["jitter"] for x in starts), sorted(starts)[:5])


def C():
    for nm, kw in (("host flag off", dict(host=False)), ("kill switch on", dict(off=True)), ("sharing off", dict(settings={"shared_pool_off": True}))):
        h = fresh(**kw)
        pool, key, tool = setup_tool(h)
        spy = Spy(GOOD_OUT)
        r = E.pa_run(due_time(), runner=spy)
        ok("C %s: nothing runs" % nm, spy.calls == [] and r["ran"] is False and r["ok"] is False, r)
        r2, out = say(E.pa_tick, due_time())
        ok("C %s: the tick does nothing either" % nm, r2["ran"] is False and not spy.calls and not os.path.exists(os.path.join(E.sp_home(), "analysis_state.json")), r2)
    h = fresh()
    pool, key, tool = setup_tool(h)
    spy = Spy(GOOD_OUT)
    E.ROLE_BACKUP = True
    r = E.pa_run(due_time(), runner=spy)
    E.ROLE_BACKUP = False
    ok("C the Pi's copy never runs", spy.calls == [] and r["ran"] is False)
    r = E.pa_run(due_time(), runner=spy)
    ok("C every gate open: the runner is called once with the tool, pool and key (no pack on disk: not counted as done)", len(spy.calls) == 1 and r["ran"] is True and r["ok"] is False and r["why"] == "pack unreadable" and spy.calls[0][0][-4:] == ["--pool", pool, "--key", key], (r, spy.calls))
    ok("C no --push on a plain-folder pool", "--push" not in spy.calls[0][0])


def D():
    h = fresh()
    pool, key, tool = setup_tool(h)
    for i in IDS[:2]:
        upload(pool, i)
    upload(pool, IDS[2], mean=0.3)                                    # a third install that the analyst has NOT approved: ignored
    json.dump(IDS[:2], open(os.path.join(h, "combo_pool_known.json"), "w"))
    before_known = open(os.path.join(h, "combo_pool_known.json")).read()
    r, out = say(E.pa_run, due_time(time.time() - time.time() % 86400))
    ok("D a real run succeeds", r["ok"] is True and r["ran"] is True, (r, out))
    pk = os.path.join(pool, "pack", "analysis_pack.json")
    ok("D the pack is a real file next to nothing odd", os.path.isfile(pk) and not os.path.islink(pk) and not [f for f in os.listdir(os.path.join(pool, "pack")) if f != "analysis_pack.json"])
    raw = json.load(open(pk))
    body, why = E.sp_check_pack(raw, time.time(), PA.ed_pub(PA.load_seed(key)).hex())
    ok("D the engine accepts the signed pack", body is not None and body["installs"] == 2, why)
    ok("D two approved installs agreeing = one agreed-losing cell", len(body["cells"]) == 1 and body["cells"][0]["agree"] is True and E.sp_pooled_verdict(body["cells"][0])[0] is True)
    ok("D the kept pack is the one the engine uses now", os.path.exists(os.path.join(E.sp_home(), "pack.json")))
    st = json.load(open(os.path.join(E.sp_home(), "analysis_state.json")))
    ok("D state: counts, a day and words only", st["installs"] == 2 and st["cells"] == 1 and st["losing_agreed"] == 1 and st["pending"] == 1 and st["ignored"] == 1 and st["ok_day"] and st["pushed"] is True, st)
    ok("D state has only the known keys", set(st) <= {"ok_day", "ok_at", "installs", "cells", "losing_agreed", "ignored", "pending", "pushed", "try_day", "try_at", "tries", "last_why"}, set(st))
    ok("D the log is one line of counts", re.fullmatch(r"pool analysis: ok installs=2 cells=1 losing_agreed=1 ignored=1 pending=1\n", out) is not None, out)
    ok("D the log and state never hold a pseudonym", not any(i in out + json.dumps(st) for i in IDS))
    ok("D the approved list was never touched by the job", open(os.path.join(h, "combo_pool_known.json")).read() == before_known)
    ok("D not due again the same day", E.pa_due(time.time(), st) is False)
    r2 = E.pa_tick(time.time())
    ok("D the tick does nothing after a good run", r2["ran"] is False)
    # a newcomer the analyst has not approved is counted, never named
    upload(pool, "ffffffffffffffff")
    os.remove(os.path.join(E.sp_home(), "analysis_state.json"))
    r, out = say(E.pa_run, time.time())
    st = json.load(open(os.path.join(E.sp_home(), "analysis_state.json")))
    ok("D an unapproved folder shows as a count only", r["ok"] is True and st["pending"] == 2 and "ffffffffffffffff" not in out + json.dumps(st) and IDS[2] not in out, (st, out))
    # a pack folder that is a link is refused by the tool, the run is a plain failure
    shutil.rmtree(os.path.join(pool, "pack"))
    os.symlink(tempfile.mkdtemp(), os.path.join(pool, "pack"))
    os.remove(os.path.join(E.sp_home(), "analysis_state.json"))
    r, out = say(E.pa_run, time.time())
    ok("D a linked pack folder is refused (nothing written through it)", r["ok"] is False and r["why"] == "tool failed" and os.listdir(os.readlink(os.path.join(pool, "pack"))) == [], (r, out))
    os.environ["HOME"] = REAL_HOME


def E_():
    h = fresh()
    pool, key, tool = setup_tool(h)
    for i in IDS[:2]:
        upload(pool, i)
    json.dump(IDS[:2], open(os.path.join(h, "combo_pool_known.json"), "w"))
    conf = json.load(open(os.path.join(h, "combo_sharedpool.json")))

    def case(nm, why, mutate=None, runner=None):
        spy = runner or Spy(GOOD_OUT)
        undo = mutate() if mutate else None
        r, out = say(E.pa_run, due_time(), runner=spy)
        ok("E %s: no result, plain reason" % nm, r["ok"] is False and r["why"] == why, r)
        ok("E %s: the one log line has no path or secret" % nm, out.count("\n") <= 1 and "/" not in out and "key" not in out.lower().replace("no analyst key", ""), out)
        if undo:
            undo()
        return spy
    sv = lambda c: open(os.path.join(h, "combo_sharedpool.json"), "w").write(json.dumps(c))
    sv(dict(conf, analysis_tool="")); spy = case("no tool set", "no analysis tool"); ok("E nothing was started", spy.calls == [])
    sv(dict(conf, analysis_tool="relative/pool_analyze.py")); case("relative tool path", "no analysis tool")
    other = os.path.join(h, "co", "evil.py"); shutil.copy(tool, other)
    sv(dict(conf, analysis_tool=other)); case("a tool that is not named pool_analyze.py", "no analysis tool")
    ln = os.path.join(h, "co", "link", "pool_analyze.py"); os.makedirs(os.path.dirname(ln)); os.symlink(tool, ln)
    sv(dict(conf, analysis_tool=ln)); case("a symlinked tool", "no analysis tool")
    sv(conf)
    os.chmod(key, 0o644); case("a key readable by others", "no analyst key"); os.chmod(key, 0o600)
    sv(dict(conf, analysis_key=os.path.join(h, "missing.key"))); case("no key", "no analyst key")
    sv(dict(conf, dir=os.path.join(h, "nopool"))); case("no pool folder", "no pool")
    sv(conf)
    fd = E._pa_lock()
    spy = case("a second copy is running (lock held)", "already running")
    ok("E the second copy started nothing", spy.calls == [])
    os.close(fd)
    ok("E the lock is free again afterwards", (lambda f: (f is not None) and (os.close(f) or True))(E._pa_lock()))
    E.SP_RUN["lock"].acquire(); E.PA["lock_wait"] = 0.05
    case("the pool is busy with the hourly sync", "pool busy"); E.PA["lock_wait"] = 120; E.SP_RUN["lock"].release()
    case("a run that times out", "timed out", runner=Spy(boom=subprocess.TimeoutExpired("x", 1)))
    case("junk output", "tool failed", runner=Spy("hello\n"))
    case("an error exit", "tool failed", runner=Spy(GOOD_OUT, rc=2))
    case("counts but nothing written", "tool failed", runner=Spy("RESULT pool_pack installs=2 cells=3 losing_agreed=1 files_ignored=0 valid_days=10\n"))
    case("an unexpected exception inside the runner", "error", runner=Spy(boom=ValueError("secret=abc")))
    st = json.load(open(os.path.join(E.sp_home(), "analysis_state.json")))
    ok("E failures never mark the day done", "ok_day" not in st and st.get("tries", 0) >= 1, st)
    # a failed night leaves the earlier pack where it is
    sv(conf)
    r, _ = say(E.pa_run, due_time(time.time() - time.time() % 86400))
    kept = open(os.path.join(E.sp_home(), "pack.json")).read(); good_pack = open(os.path.join(pool, "pack", "analysis_pack.json")).read()
    os.chmod(key, 0o644)
    r2, _ = say(E.pa_run, time.time())
    os.chmod(key, 0o600)
    ok("E a failed night leaves the previous pack in place (it ages out by itself)", r["ok"] and not r2["ok"] and open(os.path.join(E.sp_home(), "pack.json")).read() == kept
       and open(os.path.join(pool, "pack", "analysis_pack.json")).read() == good_pack)
    # a pack signed by some other key is not used by the engine
    sv(dict(conf, analyst_pubkey=PA.ed_pub(bytes(32)).hex()))
    os.remove(os.path.join(E.sp_home(), "pack.json"))
    E.SP_RUN.update(pack=None, pack_at=None)
    r3, _ = say(E.pa_run, time.time())
    ok("E and the run is reported as refused, not done", r3["ok"] is False and r3["why"] == "pack refused" and json.load(open(os.path.join(E.sp_home(), "analysis_state.json")))["last_why"] == "pack refused", r3)
    ok("E a pack signed by another key than the pinned one is not kept", not os.path.exists(os.path.join(E.sp_home(), "pack.json")) and E.sp_skip_cells(time.time()) == {})
    # an exception AFTER the tool ran (here: reading the pack blows up) still counts a try, so pa_due cannot re-run it every tick all day
    sv(conf)
    E.SP_RUN.update(pack=None, pack_at=None)
    sp = os.path.join(E.sp_home(), "analysis_state.json")
    if os.path.exists(sp):
        os.remove(sp)
    real_read = E._sp_read_pack
    def boom_read(*a, **k):
        raise RuntimeError("after the run")
    def after_run_error():
        E._sp_read_pack = boom_read
        try:
            spy = Spy(GOOD_OUT)
            r, _ = say(E.pa_run, due_time(), runner=spy)
        finally:
            E._sp_read_pack = real_read
        stt = json.load(open(sp)) if os.path.exists(sp) else {}
        return r, spy, stt
    r, spy, stt = after_run_error()
    ok("E an exception after the tool ran: not ok, the tool did run, and a try is counted", r["ok"] is False and r["ran"] is True and r["why"] == "error" and len(spy.calls) == 1
       and stt.get("tries") == 1 and stt.get("last_why") == "error" and "ok_day" not in stt, (r, stt))
    ok("E ... so pa_due holds off a re-run for the retry spacing", E.pa_due(due_time() + 60) is False)
    os.remove(sp)
    with Mut("pa_run", 'if res["ran"]:', 'if False:') as m:
        r2, _spy2, stt2 = after_run_error()
        ok("E mutant: without counting the try after the tool ran, nothing is recorded and pa_due would run again at once", m.good and not stt2 and E.pa_due(due_time() + 60) is True, (r2, stt2))
    if os.path.exists(sp):
        os.remove(sp)
    os.environ["HOME"] = REAL_HOME


def F():
    # the pooled merge: own entry wins, only skips are added
    fresh()
    body = {"schema": 1, "kind": "pack", "built": int(time.time()), "valid_until": int(time.time()) + 864000, "pool_hash": "0" * 64, "installs": 2, "coverage": {},
            "cells": [{"type": "combo", "league": "nba", "n": 100, "wins": 20, "days": 8, "installs": 2, "mean": -0.4, "se": 0.02, "agree": True},
                      {"type": "single", "league": "nfl", "n": 100, "wins": 60, "days": 8, "installs": 2, "mean": 0.2, "se": 0.02, "agree": False}]}
    E.SP_RUN.update(pack=body, pack_at=time.time())
    sk = E.sp_skip_cells(time.time())
    ok("F a clearly losing agreed cell is a skip, a good one is not", list(sk) == [("combo", "nba")], sk)
    src = func_src("cell_table")
    ok("F cell_table adds a pooled cell only when the own table has none (`if k not in out`)", re.search(r"for k, v in sp_skip_cells\(now\)\.items\(\):[^\n]*\n\s+if k not in out:\n\s+out\[k\] = v", src) is not None)
    ok("F nothing else reads the pack for a decision (only the merge and the view)", len(re.findall(r"sp_skip_cells\(|sp_pack\(", ENG.replace(func_src("sp_skip_cells"), "").replace(func_src("sp_view"), ""))) <= 3)
    job = "".join(func_src(n) for n in ("pa_off_ok", "pa_is_host", "pa_conf", "_pa_regular", "pa_state", "pa_due", "pa_gate", "_pa_root", "_pa_lock", "_pa_note", "pa_run", "pa_tick", "pa_loop", "pa_start"))
    ok("F the job never touches an order, the ledger, a cell table, a limit or a money lock", not re.search(r"cell_table|CELL\b|ledger|place_order|order|sell|buy|bankroll|balance|stake|full_auto|fa_|store_rows|odds\.lock|file_lock", job), re.findall(r"cell_table|CELL\b|ledger|order|sell|buy|bankroll|balance|stake", job))
    for fn in ("sp_pooled_verdict", "sp_skip_cells", "sp_check_pack"):
        ok("F %s does not mention the analysis job" % fn, not re.search(r"\bpa_|PA\[|pool_analysis", func_src(fn)))
    ok("F cell_table does not mention the analysis job", not re.search(r"\bpa_|PA\[|pool_analysis", src))
    ok("F the verdict still demands 2+ installs, all agreeing, a negative mean and a margin", all(x in func_src("sp_pooled_verdict") for x in ('c["installs"] >= SP["pack_installs"]', 'c["agree"] is True', "mean < 0", 'up < -SP["margin"]')))
    E.SP_RUN.update(pack=None, pack_at=None)


def G():
    h = fresh()
    pool, key, tool = setup_tool(h)
    for i in IDS[:2]:
        upload(pool, i)
    json.dump(IDS[:2], open(os.path.join(h, "combo_pool_known.json"), "w"))
    say(E.pa_run, due_time(time.time() - time.time() % 86400))

    def snap(root):
        o = {}
        for r, ds, fs in os.walk(root):
            for f in fs + ds:
                p = os.path.join(r, f); o[p] = (os.lstat(p).st_mtime_ns, os.lstat(p).st_size)
        return o
    before = snap(h)
    r = subprocess.run([sys.executable, "-I", STATUS, "--home", h], capture_output=True, text=True)
    after = snap(h)
    ok("G the status report writes nothing (every file and folder unchanged)", before == after and r.returncode == 0, r.stderr[-200:])
    ok("G it reports the last run, installs seen, cells produced", re.search(r"RESULT pool_analysis_last ok_at=\S+ installs_seen=2 cells_produced=1 losing_agreed=1 files_ignored=0 pending_approval=0 pushed=True ", r.stdout) is not None, r.stdout)
    ok("G it reports the pack in use", re.search(r"RESULT pool_pack_in_use built=\S+ expires=\S+ expired=False installs=2 cells=1", r.stdout) is not None, r.stdout)
    ok("G no pseudonym, dollar sign or path in the output", not any(i in r.stdout for i in IDS) and "$" not in r.stdout and h not in r.stdout)
    r0 = subprocess.run([sys.executable, "-I", STATUS, "--home", tempfile.mkdtemp()], capture_output=True, text=True)
    ok("G a computer that never ran says so", "never_ran" in r0.stdout and "pool_pack_in_use none" in r0.stdout and r0.returncode == 0, r0.stdout)
    # a state file that is a link, junk, or full of surprises
    d = os.path.join(h, "combo_sharedpool"); sp = os.path.join(d, "analysis_state.json")
    tgt = os.path.join(h, "elsewhere.json"); open(tgt, "w").write(json.dumps({"installs": 99}))
    os.remove(sp); os.symlink(tgt, sp)
    ok("G a linked state file is not followed", "never_ran" in "\n".join(PS.report(h)))
    os.remove(sp); open(sp, "w").write(json.dumps({"installs": "many", "cells": -1, "ok_at": "x", "last_why": "/Users/x/secret", "pushed": "yes"}))
    line = PS.report(h)[0]
    ok("G junk fields print as None / never, a free-text reason is never echoed", "installs_seen=None" in line and "cells_produced=None" in line and "secret" not in line and "last_result=unknown" in line, line)
    open(sp, "w").write("{broken")
    ok("G a broken file is the never-ran line, not a crash", "never_ran" in PS.report(h)[0])
    src = open(STATUS).read()
    ok("G the report opens nothing for writing", not re.search(r"open\([^)]*[\"'][wax]|os\.(remove|rename|replace|mkdir|makedirs|unlink)|shutil|\.write\(|O_WRONLY|O_CREAT", src))
    os.environ["HOME"] = REAL_HOME


def H():
    # each guard is broken in turn; the matching check must then fail
    def run_gate_case(host=True, off=False, sp=True):
        h = fresh(host=host, off=off, settings=None if sp else {"shared_pool_off": True})
        setup_tool(h)
        spy = Spy(GOOD_OUT)
        E.pa_run(due_time(), runner=spy)
        return spy.calls
    with Mut("pa_is_host", '"pool_analysis_host", False)) is True', '"pool_analysis_host", False)) is not None') as m:
        ok("H mutant: a loose host test lets the string 'true' run (the check sees it)", m.good and (lambda: (fresh(host=False), open(E.MAIN_SAVED, "w").write(json.dumps({"pool_analysis_host": "true"})), E.pa_is_host())[2])() is True)
    ok("H real host test refuses 'true'", (lambda: (fresh(host=False), open(E.MAIN_SAVED, "w").write(json.dumps({"pool_analysis_host": "true"})), E.pa_is_host())[2])() is False)
    with Mut("pa_gate", "if not pa_is_host():", "if False:") as m:
        ok("H mutant: no host check -> a friend's install would run", m.good and len(run_gate_case(host=False)) == 1)
    ok("H real: no host -> nothing", run_gate_case(host=False) == [])
    with Mut("pa_gate", "if not pa_off_ok():", "if False:") as m:
        ok("H mutant: no kill switch check -> it runs while switched off", m.good and len(run_gate_case(off=True)) == 1)
    ok("H real: switched off -> nothing", run_gate_case(off=True) == [])
    with Mut("pa_gate", "if not sp_on():", "if False:") as m:
        ok("H mutant: ignoring the sharing switch -> it runs with sharing off", m.good and len(run_gate_case(sp=False)) == 1)
    ok("H real: sharing off -> nothing", run_gate_case(sp=False) == [])
    with Mut("_pa_lock", "fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)", "pass") as m:
        h = fresh(); setup_tool(h)
        a = E._pa_lock()
        b = E._pa_lock()
        ok("H mutant: without the flock a second copy gets in (the lock check sees it)", m.good and a is not None and b is not None)
    for f in (a, b):
        if f is not None:
            os.close(f)
    a = E._pa_lock(); c = E._pa_lock()
    ok("H real lock: a second copy is refused while the first holds it", a is not None and c is None)
    if a is not None:
        os.close(a)
    with Mut("pa_due", 'if st.get("ok_day") == day:', "if False:") as m:
        ok("H mutant: no once-a-day check -> it would run again", m.good and E.pa_due(due_time(), {"ok_day": time.strftime("%Y-%m-%d", time.gmtime(MIDNIGHT))}) is True)
    with Mut("pa_due", "if now < start:", "if False:") as m:
        ok("H mutant: no start hour -> it would run at midnight", m.good and E.pa_due(MIDNIGHT + 60, {}) is True)
    with Mut("pa_due", 'tries >= PA["max_tries"] or ', "") as m:
        ok("H mutant: no try limit -> endless retries", m.good and E.pa_due(MIDNIGHT + 23 * 3600 + 100, {"try_day": time.strftime("%Y-%m-%d", time.gmtime(MIDNIGHT)), "tries": 99, "try_at": MIDNIGHT + 3600}) is True)
    with Mut("_pa_note", '"pool analysis: ok installs=%d cells=%d losing_agreed=%d ignored=%d pending=%d%s" % (counts + (("" if pushed is not False else " (not pushed)"),))',
             '"pool analysis: ok installs=%d cells=%d losing_agreed=%d ignored=%d pending=%d%s" % (counts + ("" if pushed is not False else " (not pushed)",)) + " " + sp_pseudonym()') as m:
        h = fresh(); pool, key, tool = setup_tool(h); upload(pool, IDS[0]); upload(pool, IDS[1]); json.dump(IDS[:2], open(os.path.join(h, "combo_pool_known.json"), "w"))
        with m:
            r, out = say(E.pa_run, time.time())
        ok("H mutant: a log line that names the install pseudonym (the log check sees it)", m.good and re.fullmatch(r"pool analysis: ok installs=\d+ cells=\d+ losing_agreed=\d+ ignored=\d+ pending=\d+\n", out) is None, out)
        os.environ["HOME"] = REAL_HOME
    def tick_waits():
        """Hold the pool lock, start a sync pass with sharing off: a pass that honours the lock must still be waiting."""
        import threading
        fresh(settings={"shared_pool_off": True})
        E.SP_RUN["lock"].acquire()
        t = threading.Thread(target=E.sp_tick, args=(time.time(),), daemon=True); t.start(); t.join(0.4)
        waiting = t.is_alive()
        E.SP_RUN["lock"].release(); t.join(3)
        return waiting and not t.is_alive()
    ok("H real: the hourly sync waits for the pool lock", tick_waits() is True)
    with Mut("sp_tick", 'with SP_RUN["lock"]:', "if True:") as m:
        ok("H mutant: a sync that ignores the pool lock does not wait (the check sees it)", m.good and tick_waits() is False)
    # the real launch: low priority, isolated interpreter, time limit; and the remote transport
    h = fresh(); pool, key, tool = setup_tool(h)
    seen = []
    real_popen = subprocess.Popen
    class FakePopen:
        returncode = 0
        def __init__(self, a, **k):
            self.a, self.k, self.pid = a, k, 0
        def communicate(self, timeout=None):
            seen.append((self.a, timeout, self.k))
            return GOOD_OUT, None
    def launched():
        del seen[:]
        subprocess.Popen = FakePopen
        try:
            say(E.pa_run, due_time())
        finally:
            subprocess.Popen = real_popen
        return seen[0] if seen else (None, None, {})
    a, t, k = launched()
    nice = shutil.which("nice")
    ok("H real launch: nice -n 10, python -I, the tool, 900 s limit, run from the pool home", nice is None or (a[:3] == [nice, "-n", "10"] and a[3:5] == [sys.executable, "-I"] and a[5] == tool and t == 900 and k.get("cwd") == E.sp_home()), (a, t, k))
    ok("H real launch: its own session (so a timeout can kill the whole group)", k.get("start_new_session") is True)
    os.environ["PA_SECRET_TOKEN"] = "x"; os.environ["KALSHI_KEY"] = "y"
    _, _, k = launched()
    env = k.get("env")
    ok("H real launch: a minimal environment (no inherited secrets), PATH and HOME present", isinstance(env, dict) and "PA_SECRET_TOKEN" not in env and "KALSHI_KEY" not in env and "PATH" in env and "HOME" in env and set(env) <= {"PATH", "HOME", "LANG", "GIT_TERMINAL_PROMPT", "SSH_AUTH_SOCK"}, env)
    with Mut("_pa_env", 'env = {"PATH"', 'env = dict(os.environ); _x = {"PATH"') as m:
        _, _, k2 = launched()
        ok("H mutant: passing the whole environment is seen", m.good and "PA_SECRET_TOKEN" in (k2.get("env") or {}))
    del os.environ["PA_SECRET_TOKEN"], os.environ["KALSHI_KEY"]
    with Mut("pa_run", "if nice and runner is None:", "if False:") as m:
        a2, _, _ = launched()
        ok("H mutant: dropping nice is seen (the launch check fails)", m.good and a2 is not None and a2[0] != nice and nice is not None)
    with Mut("_pa_spawn", "proc.communicate(timeout=timeout)", "proc.communicate()") as m:
        _, t2, _ = launched()
        ok("H mutant: dropping the time limit is seen", m.good and t2 is None)
    with Mut("_pa_spawn", "start_new_session=True", "start_new_session=False") as m:
        _, _, k3 = launched()
        ok("H mutant: sharing the engine's process group is seen", m.good and k3.get("start_new_session") is False)
    repo = os.path.join(E.sp_home(), "repo"); os.makedirs(os.path.join(repo, ".git"))
    conf = json.load(open(os.path.join(h, "combo_sharedpool.json"))); conf.pop("dir"); conf["remote"] = "https://github.com/example/pool"
    open(os.path.join(h, "combo_sharedpool.json"), "w").write(json.dumps(conf))
    spy = Spy(GOOD_OUT)
    r, _ = say(E.pa_run, due_time(), runner=spy)
    argv = spy.calls[0][0] if spy.calls else []
    ok("H remote transport: --push, and the pool is this install's own clone", "--push" in argv and argv[argv.index("--pool") + 1] == repo, argv)
    os.environ["HOME"] = REAL_HOME
    with Mut("_pa_regular", "return _stat.S_ISREG(st.st_mode) and not (private and st.st_mode & 0o077)", "return True") as m:
        h = fresh(); pool, key, tool = setup_tool(h)
        os.chmod(key, 0o644); spy = Spy(GOOD_OUT)
        with m:
            r = E.pa_run(due_time(), runner=spy)
        ok("H mutant: a loose key would be used (the key check sees it)", m.good and r["why"] != "no analyst key")
        r = E.pa_run(due_time(), runner=Spy(GOOD_OUT))
        ok("H real: the loose key is refused", r["why"] == "no analyst key")
        os.environ["HOME"] = REAL_HOME


def sec_i():
    # L4: a timeout kills the whole process group, not just the child
    h = fresh(); pf = os.path.join(h, "child.pid"); os.makedirs(E.sp_home(), exist_ok=True)
    script = "sleep 60 >/dev/null 2>&1 & echo $! > '%s'; sleep 60" % pf
    def alive(pid):
        try:
            os.kill(pid, 0)
        except OSError:
            return False
        try:                        # a killed orphan stays listed until init collects it: that one is dead, not running
            with open("/proc/%d/stat" % pid) as f:
                return f.read().rsplit(")", 1)[1].split()[0] != "Z"
        except OSError:
            return sys.platform != "linux"
    def spawn_case():
        try:
            E._pa_spawn(["sh", "-c", script], 1)
            raised = False
        except subprocess.TimeoutExpired:
            raised = True
        time.sleep(0.3)
        pid = int(open(pf).read()); gone = not alive(pid)
        if not gone:
            os.kill(pid, 9)
        return raised, gone
    r, g = spawn_case()
    ok("I L4 a timed-out run: the exception reaches pa_run and the git/child process is gone too", r is True and g is True, (r, g))
    with Mut("_pa_spawn", "os.killpg(proc.pid, signal.SIGKILL)", "proc.kill()") as m:
        r, g = spawn_case()
        ok("I L4 mutant: killing only the child leaves its child running (the check sees it)", m.good and g is False)
    rc, out = E._pa_spawn(["sh", "-c", "echo hello; exit 3"], 5)
    ok("I the spawn helper returns code and text", rc == 3 and out == "hello\n", (rc, out))

    # L2: tool trust
    h = fresh(); pool, key, tool = setup_tool(h)
    spy = Spy(GOOD_OUT)
    def tool_case(nm, setup, undo, want="no analysis tool"):
        setup()
        r, _ = say(E.pa_run, due_time(), runner=spy)
        undo()
        ok("I L2 %s: refused" % nm, r["why"] == want and r["ran"] is False, r)
    d = os.path.dirname(tool)
    tool_case("a tool writable by group", lambda: os.chmod(tool, 0o664), lambda: os.chmod(tool, 0o644))
    tool_case("a tool writable by others", lambda: os.chmod(tool, 0o646), lambda: os.chmod(tool, 0o644))
    tool_case("a tool in a folder writable by group", lambda: os.chmod(d, 0o775), lambda: os.chmod(d, 0o755))
    tool_case("a tool in a folder writable by others", lambda: os.chmod(d, 0o757), lambda: os.chmod(d, 0o755))
    inpool = os.path.join(pool, "pool_analyze.py")
    def put(dst):
        shutil.copy(tool, dst)
        c = json.load(open(os.path.join(h, "combo_sharedpool.json"))); c["analysis_tool"] = dst
        open(os.path.join(h, "combo_sharedpool.json"), "w").write(json.dumps(c))
    def back():
        c = json.load(open(os.path.join(h, "combo_sharedpool.json"))); c["analysis_tool"] = tool
        open(os.path.join(h, "combo_sharedpool.json"), "w").write(json.dumps(c))
    tool_case("a tool inside the pool folder", lambda: put(inpool), back)
    sub = os.path.join(E.sp_home(), "x"); os.makedirs(sub, exist_ok=True)
    tool_case("a tool inside the pool home", lambda: put(os.path.join(sub, "pool_analyze.py")), back)
    real_uid = os.getuid
    tool_case("a tool owned by someone else", lambda: setattr(os, "getuid", lambda: real_uid() + 1), lambda: setattr(os, "getuid", real_uid))
    r, _ = say(E.pa_run, due_time(), runner=spy)
    ok("I L2 the clean tool is accepted", r["ran"] is True, r)
    for nm, old, new, setup, undo in (
        ("group-write check", "st.st_mode & 0o022 or", "False or", lambda: os.chmod(tool, 0o664), lambda: os.chmod(tool, 0o644)),
        ("folder owner/write check", "or ds.st_uid != me or ds.st_mode & 0o022:", ":", lambda: os.chmod(d, 0o775), lambda: os.chmod(d, 0o755)),
        ("owner check", "me = os.getuid()", "me = os.lstat(tool).st_uid", lambda: setattr(os, "getuid", lambda: real_uid() + 1), lambda: setattr(os, "getuid", real_uid)),
        ("outside-the-pool check", "if real == b or real.startswith(b.rstrip(os.sep) + os.sep):", "if False:", lambda: put(inpool), back),
    ):
        with Mut("_pa_tool_ok", old, new) as m:
            setup()
            ok_ = E._pa_tool_ok(E.pa_conf()["tool"], E._pa_root())
            undo()
            ok("I L2 mutant: without the %s a bad tool is accepted (the check sees it)" % nm, m.good and ok_ is True)

    # surviving mutants from the first review: a linked pool folder, a relative tool or key path
    h = fresh(); pool, key, tool = setup_tool(h)
    lnk = os.path.join(h, "poollink"); os.symlink(pool, lnk)
    c = json.load(open(os.path.join(h, "combo_sharedpool.json"))); c["dir"] = lnk
    open(os.path.join(h, "combo_sharedpool.json"), "w").write(json.dumps(c))
    ok("I a pool folder that is a link is not used", E._pa_root() == "")
    with Mut("_pa_root", 'and not os.path.islink(conf["dir"])', "") as m:
        ok("I mutant: a linked pool folder would be used (the check sees it)", m.good and E._pa_root() == lnk)
    c["dir"] = pool; open(os.path.join(h, "combo_sharedpool.json"), "w").write(json.dumps(c))
    cwd0 = os.getcwd()
    try:
        os.chdir(os.path.dirname(tool))
        c["analysis_tool"] = "pool_analyze.py"; open(os.path.join(h, "combo_sharedpool.json"), "w").write(json.dumps(c))
        ok("I a relative tool path that exists from here is still refused", E.pa_conf()["tool"] == "")
        with Mut("pa_conf", "os.path.isabs(v)", "True") as m:
            ok("I mutant: a relative tool path would be taken (the check sees it)", m.good and E.pa_conf()["tool"] == "pool_analyze.py")
        c["analysis_tool"] = tool; c["analysis_key"] = "analyst.key"; open(os.path.join(h, "combo_sharedpool.json"), "w").write(json.dumps(c))
        ok("I a relative key path is refused", E.pa_conf()["key"] == "")
    finally:
        os.chdir(cwd0)

    # L1: a run whose pack the engine does not take is not done
    h = fresh(); pool, key, tool = setup_tool(h)
    for i in IDS[:2]:
        upload(pool, i)
    json.dump(IDS[:2], open(os.path.join(h, "combo_pool_known.json"), "w"))
    noon = time.time() - time.time() % 86400 + 12 * 3600
    r, out = say(E.pa_run, noon, runner=Spy(GOOD_OUT))
    st = json.load(open(os.path.join(E.sp_home(), "analysis_state.json")))
    ok("I L1 no pack to read: not ok, not done, plain reason, retried later", r["ok"] is False and r["why"] == "pack unreadable" and "ok_day" not in st and st["last_why"] == "pack unreadable" and "ok" not in out.split("(")[0].replace("no new result", ""), (r, st, out))
    ok("I L1 and it is still due again after the retry gap", E.pa_due(noon + 4 * 3600, st) is True)
    with Mut("pa_run", 'if pk is None:', "if False:") as m:
        r, _ = say(E.pa_run, due_time(time.time() - time.time() % 86400), runner=Spy(GOOD_OUT))
        ok("I L1 mutant: ignoring a missing pack is seen", m.good and r["why"] != "pack unreadable")
    with Mut("pa_run", 'if not sp_import_pack(None, now, data=pk).get("ok"):', "if False:") as m:
        c = json.load(open(os.path.join(h, "combo_sharedpool.json"))); c["analyst_pubkey"] = PA.ed_pub(bytes(32)).hex()
        open(os.path.join(h, "combo_sharedpool.json"), "w").write(json.dumps(c))
        say(E.pa_run, time.time())      # real run writes a pack signed by our key; the engine pins another key
        os.remove(os.path.join(E.sp_home(), "analysis_state.json")) if os.path.exists(os.path.join(E.sp_home(), "analysis_state.json")) else None
        r, _ = say(E.pa_run, time.time())
        ok("I L1 mutant: ignoring a refused import is seen", m.good and r["ok"] is True)
    c["analyst_pubkey"] = PA.ed_pub(bytes(32)).hex()
    open(os.path.join(h, "combo_sharedpool.json"), "w").write(json.dumps(c))
    r, _ = say(E.pa_run, time.time())
    ok("I L1 a refused pack (wrong pinned key): not ok, plain reason", r["ok"] is False and r["why"] == "pack refused", r)
    os.environ["HOME"] = REAL_HOME


def sec_j():
    # M1: an install's newest cells file older than the cap is ignored whole; the nightly refresh can not renew stale numbers
    ok("J the cap is documented and about two weeks", 7 <= PA.MAX_AGE_DAYS <= 21)
    now = time.time()
    def day(back):
        return time.strftime("%Y-%m-%d", time.localtime(now - back * 86400))
    def pool_with(days_by_id):
        pool = tempfile.mkdtemp()
        for pid, days in days_by_id.items():
            for dd in days:
                d = os.path.join(pool, "contrib", pid); os.makedirs(d, exist_ok=True)
                cell = {"type": "combo", "league": "nba", "n": 60, "wins": 12, "days": 8, "sum_r": -24.0, "sum_r2": 12.0}
                json.dump({"schema": 1, "kind": "cells", "pseudo": pid, "day": dd, "cells": [cell]}, open(os.path.join(d, dd + ".json"), "w"))
        return pool
    def build(mod, pool):
        return mod.build_body(pool, now, IDS)
    pool = pool_with({IDS[0]: [day(2)], IDS[1]: [day(3)], IDS[2]: [day(400), day(300)]})
    body, bad = build(PA, pool)
    ok("J fresh installs count; an install whose newest file is ancient does not (and older files do not stand in)", body["installs"] == 2 and body["cells"][0]["installs"] == 2 and bad >= 2, (body["installs"], bad))
    pool = pool_with({IDS[0]: [day(2)], IDS[1]: [day(PA.MAX_AGE_DAYS - 1)], IDS[2]: [day(PA.MAX_AGE_DAYS + 3)]})
    body, bad = build(PA, pool)
    ok("J just inside the cap counts, just outside does not", body["installs"] == 2, body["installs"])
    pool = pool_with({IDS[0]: [day(2)], IDS[1]: [day(400)]})
    body, _ = build(PA, pool)
    ok("J one fresh install alone is not enough to call anything agreed-losing", body["installs"] == 1 and not [c for c in body["cells"] if c["installs"] >= 2])
    src = open(TOOL, encoding="utf-8").read()
    mut = src.replace(" or t_day < now - MAX_AGE_DAYS * 86400", "")
    ok("J mutant source differs", mut != src)
    mp = os.path.join(tempfile.mkdtemp(), "pool_analyze_mut.py"); open(mp, "w").write(mut)
    sp = importlib.util.spec_from_file_location("pool_analyze_mut", mp); PM = importlib.util.module_from_spec(sp); sp.loader.exec_module(PM)
    pool = pool_with({IDS[0]: [day(2)], IDS[1]: [day(400)]})
    body, _ = build(PM, pool)
    ok("J mutant: without the cap an ancient file is accepted again (the check sees it)", body["installs"] == 2)
    # the engine side: the verdict is pure on the pack's own numbers, and a pack stops counting at its own expiry
    for fn in ("sp_pooled_verdict",):
        ok("J %s reads no dates or files (pure on the pack cell)" % fn, not re.search(r"time\.|open\(|os\.", func_src(fn)))
    seed = bytes(range(9, 41)); pub = PA.ed_pub(seed).hex()
    pool = pool_with({IDS[0]: [day(1)], IDS[1]: [day(1)]})
    b, _ = build(PA, pool)
    raw = {"body": b, "sig": PA.ed_sign(seed, PA.canon(b)).hex()}
    ok("J a built pack is accepted now and refused after its expiry", E.sp_check_pack(json.loads(json.dumps(raw)), now, pub)[0] is not None and E.sp_check_pack(json.loads(json.dumps(raw)), b["valid_until"] + 5, pub)[0] is None)


for n, f in (("A", A), ("B", B), ("C", C), ("D", D), ("E", E_), ("F", F), ("G", G), ("H", H), ("I", sec_i), ("J", sec_j)):
    section(n, f)
