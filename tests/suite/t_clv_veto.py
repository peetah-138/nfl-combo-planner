# CHECK: group=engine
# CLV veto for full auto: VETO ONLY, ON by default, fail closed. A buy window is skipped only when full auto's real settled bets there
# lost to the closing line (older 70% AND newest 30%) and lost net dollars after fees, on the shared evidence bar (42 days, 40 bets,
# 70/30, bootstrap). It only removes chosen bets (never adds, never changes a stake), "live" is never vetoed, unreadable or thin data
# means no veto, the switch and Freeze turn it off, and the plain-English log carries no balance figures. Kalshi is fake.
# CHECK_PORT_BASE for ad-hoc runs: 59500
import os, time, tempfile, importlib.util, datetime as dt
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
spec = importlib.util.spec_from_file_location("E", "wahome/engine.py"); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
E.store_open(os.path.join(tempfile.mkdtemp(), "h.db")); E.HERE = tempfile.mkdtemp()
ok = lambda n, c, *x: print(("PASS " if c else "FAIL ") + n + ("" if c or not x else "  " + repr(x[0])))
NOW = time.time()
DAY = 86400
E._timing_table()
logs = []
note = lambda *a: logs.append(" ".join(str(x) for x in a))
cols = "key,ts,upd,mode,day,auto,league,kind,live,bucket,stake,clv_buy,result,pl,pl_real"


def put(i, bucket, net, clv, age, auto=1):
    E.store_x(f"insert into timing_log({cols}) values (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
              (f"k{i}", NOW - age * DAY, NOW, "real", "d", auto, "NBA", "single", 0, bucket, 5.0, clv,
               "won" if net > 0 else "lost", None, net))


def fill(early_net, early_clv, late_net=1.0, late_clv=0.05, n=60, span=50):
    E.store_x("delete from timing_log", ())
    for i in range(n):
        age = span - i * span / n
        j = 0.3 if i % 2 else -0.3
        put(f"a{i}", "lt1h", early_net + j, early_clv - j / 30, age)
        put(f"b{i}", "1-6h", late_net + j, late_clv + j / 30, age)


def fresh(**extra):
    try:
        os.remove(E._fa_path())
    except OSError:
        pass
    E.CLV_RUN.update(at=0.0, key=None, val=set(), noted=set())
    E._fa_update(lambda s: s.update(on=True, gate="passed", lessons={"cq": {"first": NOW - 40 * DAY, "last": 0}}, **extra))


def mk(i, hours):
    return {"id": i, "kind": "single", "stake": 5.0, "kick": NOW + hours * 3600, "legs": [{"ticker": f"T{i}", "p": 0.5}]}


items = [mk("x1", 0.5), mk("x2", 3), mk("x3", 0.4)]
dump = lambda: " ".join(logs)

# 1. real evidence: lt1h lost to the close and lost dollars -> vetoed; 1-6h is fine -> kept
fill(-2.0, -0.10)
fresh()
st = E.fa_state()
ok("evidence vetoes only the losing window", E.clv_veto_windows(st, NOW) == {"lt1h"}, E.clv_veto_windows(st, NOW))
own = {"x1": 3.0}
out = E.fa_clv_veto(st, items, ["x1", "x2", "x3"], own, NOW, note, "d1")
ok("only the window's bets are removed, order kept", out == ["x2"], out)
ok("remove-only: nothing added", set(out) <= {"x1", "x2", "x3"})
ok("a vetoed bet's own size is dropped with it", "x1" not in own)
ok("plain-English log lines, one per skipped bet", len(logs) == 2 and "closing price" in logs[0], logs)
ok("no dollar figures in the log", "$" not in dump(), logs)
ok("the veto is written to the autopilot log", any(e.get("kind") == "clv" for e in (E.fa_state().get("lessons") or {}).get("log", [])))
ok("a vetoed bet is remembered for the day (not bought later)", {"x1", "x3"} <= E.timing_skip_ids("d1"))

# 2. thin / one-sided / wrong-sign evidence: no veto
fill(-2.0, +0.10); fresh()
ok("losing dollars but beating the close: no veto", E.clv_veto_windows(E.fa_state(), NOW) == set())
fill(+2.0, -0.10); fresh()
ok("losing to the close but making dollars: no veto", E.clv_veto_windows(E.fa_state(), NOW) == set())
fill(-2.0, -0.10, n=15); fresh()
ok("too few bets: no veto", E.clv_veto_windows(E.fa_state(), NOW) == set())
fill(-2.0, -0.10, span=20); fresh()
ok("under 42 days of data: no veto", E.clv_veto_windows(E.fa_state(), NOW) == set())
# newest 30% disagree (older slice lost to the close, newest beat it)
E.store_x("delete from timing_log", ())
for i in range(60):
    age = 50 - i * 50 / 60
    put(f"n{i}", "lt1h", -2.0 + (0.3 if i % 2 else -0.3), -0.1 if i < 40 else 0.1, age)
fresh()
ok("the newest slice must agree: no veto", E.clv_veto_windows(E.fa_state(), NOW) == set())
fill(-2.0, -0.10)
E.store_x("update timing_log set clv_buy=NULL", ())
fresh()
ok("no closing-line data: no veto", E.clv_veto_windows(E.fa_state(), NOW) == set())
fill(-2.0, -0.10)
E.store_x("update timing_log set bucket='live'", ())
fresh()
ok("'live' is never vetoed", E.clv_veto_windows(E.fa_state(), NOW) == set())

# 3. fail closed on unreadable data
fill(-2.0, -0.10); fresh()
real = E.store_rows_strict
def boom(*a, **k):
    raise RuntimeError("db gone")
E.store_rows_strict = boom
ids0 = ["x1", "x2", "x3"]
ok("unreadable data: ids exactly as given", E.fa_clv_veto(E.fa_state(), items, list(ids0), {}, NOW, note, "d2") == ids0)
E.store_rows_strict = real
fresh()
E.store_x("update timing_log set clv_buy='junk' where key like 'ka%'", ())
ok("a damaged table is no evidence: no veto", E.clv_veto_windows(E.fa_state(), NOW) == set())

# 4. switches: off, Freeze, full auto off, Pause-equivalent (fal_on false)
fill(-2.0, -0.10)
fresh(clv_veto=False)
ok("switch off: no veto", E.fa_clv_veto(E.fa_state(), items, list(ids0), {}, NOW, note, "d3") == ids0)
fresh()
E.ap_freeze("clv", True)
ok("frozen: no veto", E.fa_clv_veto(E.fa_state(), items, list(ids0), {}, NOW, note, "d4") == ids0)
E.ap_freeze("clv", False)
ok("unfrozen: veto is back", E.fa_clv_veto(E.fa_state(), items, list(ids0), {}, NOW, note, "d4") == ["x2"])
fresh()
E._fa_update(lambda s: s.update(on=False))
ok("full auto off: no veto", E.fa_clv_veto(E.fa_state(), items, list(ids0), {}, NOW, note, "d5") == ids0)

# 5. writing the skip failed: leave ids untouched (today's behaviour)
fresh()
real_rec = E.timing_skip_record
def bad(*a, **k):
    raise RuntimeError("no write")
E.timing_skip_record = bad
ok("can't record a skip: nothing vetoed", E.fa_clv_veto(E.fa_state(), items, list(ids0), {}, NOW, note, "d6") == ids0)
E.timing_skip_record = real_rec

# 6. wired into the buy path right after the timing skip, with the Pacific clock
src = open("wahome/engine.py").read()
ok("hooked after fa_timing_skip", src.index("fa_clv_veto(st, items, ids, own, now, log, day)") > src.index("ids = fa_timing_skip(st, items, ids"))
ok("pacific clock available", isinstance(dt.datetime.now(E.PACIFIC), dt.datetime))
