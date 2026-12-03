# CHECK: group=engine
# CLV veto for full auto: VETO ONLY, ON by default, fail closed. A buy window is skipped only when full auto's real settled bets there
# lost to the closing line (older 70% AND newest 30%) and lost net dollars after fees, on the shared evidence bar (42 days, 40 bets,
# 70/30, bootstrap). It only removes chosen bets (never adds, never changes a stake), "live" is never vetoed, unreadable or thin data
# means no veto, the switch and Freeze turn it off, and the plain-English log carries no balance figures. Kalshi is fake.
# CHECK_PORT_BASE for ad-hoc runs: 59710
import os, time, tempfile, importlib.util, datetime as dt, types as _types
_real_time = time.time                                      # pin the clock to noon Pacific 2026-11-24 (time still moves), like t_review
_OFF = dt.datetime(2026, 11, 24, 20, 0, tzinfo=dt.timezone.utc).timestamp() - _real_time()
time.time = lambda: _real_time() + _OFF


class _FDT(dt.datetime):
    @classmethod
    def now(cls, tz=None):
        return dt.datetime.fromtimestamp(time.time(), tz)


os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
spec = importlib.util.spec_from_file_location("E", "wahome/engine.py"); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
E.dt = _types.SimpleNamespace(**{k: getattr(dt, k) for k in dir(dt) if not k.startswith("__")}); E.dt.datetime = _FDT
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
def bad(*a, **k):
    raise RuntimeError("no write")
real_many = E.timing_skip_record_many
E.timing_skip_record_many = bad
own6 = {"x1": 3.0}
ok("failed write: ids and own sizes untouched", E.fa_clv_veto(E.fa_state(), items, list(ids0), own6, NOW, note, "d6") == ids0 and own6 == {"x1": 3.0})
E.timing_skip_record_many = real_many

# 5b. ANY exception in the decision loop fails closed (no veto)
fresh()
real_tb = E.timing_bucket
E.timing_bucket = bad
ok("exception in the loop: ids unchanged", E.fa_clv_veto(E.fa_state(), items, list(ids0), {}, NOW, note, "d7") == ids0)
E.timing_bucket = real_tb
ok("a bet with a junk own size: no veto, no crash", E.fa_clv_veto(E.fa_state(), items, list(ids0), {"x1": "junk"}, NOW, note, "d7") == ids0)
ok("a bet id nobody knows does not crash", isinstance(E.fa_clv_veto(E.fa_state(), items, ["zz", "x2"], {}, NOW, note, "d7"), list))
# partial write: the 2nd row fails -> the whole transaction rolls back, nothing is written
E.store_x("delete from timing_skips", ())
rows2 = [E._tskip_row(items[0], "lt1h", 5.0, "d8", NOW, "clv"), E._tskip_row(items[2], "lt1h", 5.0, "d8", NOW, "clv")[:5]]
try:
    E.timing_skip_record_many(rows2)
    raised = False
except Exception:
    raised = True
ok("a partial write raises and leaves no row", raised and E.timing_skip_ids("d8") == set(), E.timing_skip_ids("d8"))
E.timing_skip_record_many(rows2[:1])
ok("the table still works after a rollback", E.timing_skip_ids("d8") == {"x1"})

# 5c. stale evidence: no new bets in the window for 21+ days -> not vetoed (it trades again and re-samples)
fill(-2.0, -0.10); fresh()
ok("fresh data is vetoed", E.clv_veto_windows(E.fa_state(), NOW) == {"lt1h"})
fresh()
ok("no new rows for 22 days: no longer vetoed", E.clv_veto_windows(E.fa_state(), NOW + 22 * DAY) == set())
# aging out: rows older than 120 days leave the window
fill(-2.0, -0.10, span=50); fresh()
E.store_x("update timing_log set ts = ts - ?", (100 * DAY,))
ok("evidence aged past 120 days is gone: no veto", E.clv_veto_windows(E.fa_state(), NOW) == set())
# recovery on the REAL path: lifted by staleness, then new rows settle (no rewriting of old rows)
def lifted(n_new, good, k=0, clv_bad=None, net_good=None):
    fill(-2.0, -0.10); fresh()
    later = NOW + 23 * DAY                               # no new lt1h bets for 23 days: lifted
    assert E.clv_veto_windows(E.fa_state(), NOW + 22 * DAY) == set()
    for i in range(n_new):
        E.store_x(f"insert into timing_log({cols}) values (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                  (f"r{k}_{i}", NOW + 22 * DAY + 3600 * (i + 1), NOW, "real", "d", 1, "NBA", "single", 0, "lt1h", 5.0,
                   (0.10 if good else -0.10) if clv_bad is None else (-0.10 if clv_bad else 0.10),
                   "won" if (good if net_good is None else net_good) else "lost", None, 2.0 if (good if net_good is None else net_good) else -2.0))
    E.CLV_RUN.update(at=0.0, key=None, val=set())
    return E.clv_veto_windows(E.fa_state(), later)
ok("lifted, 15 good new bets: still no veto", lifted(15, True, 1) == set())
ok("lifted, 15 bad new bets: the veto returns", lifted(15, False, 2) == {"lt1h"})
ok("lifted, only 11 bad new bets: not enough, no veto", lifted(11, False, 3) == set())
ok("lifted, exactly 12 bad new bets: judged, veto returns", lifted(12, False, 4) == {"lt1h"})
ok("lifted, 15 new bets lose to the close but win money: no veto", lifted(15, True, 6, clv_bad=True, net_good=True) == set())
ok("lifted, 1 new bet: no veto (the old bug)", lifted(1, False, 5) == set())
# the gap only moves the "new" slice LATER, never earlier than the plain newest 30%; and the LAST of several gaps is the one that counts
CLV_FRESH = E.CLV_VETO["fresh_days"]
def rows_of(spec):                                       # spec: [(age_days, clv, net)], lt1h only, oldest first
    E.store_x("delete from timing_log", ())
    for n, (age, clv, net) in enumerate(spec):
        put(f"g{n}", "lt1h", net, clv, age)
    fresh()
    return E.clv_veto_windows(E.fa_state(), NOW)
def block(a0, a1, n, clv, net):                          # n bets spread from age a0 down to a1, tiny alternation like fill()
    return [(a0 - (a0 - a1) * i / max(1, n - 1), clv + (0.003 if i % 2 else -0.003), net + (0.3 if i % 2 else -0.3)) for i in range(n)]
def early(gap):                                          # 5 old rows, then 55: first 36 lose to the close, newest 19 beat it, money still losing
    old = block(70 if gap else 52, 66 if gap else 48, 5, -0.10, -2.0)     # old rows end at age 66; the gap run starts at age 40 = a 26-day gap
    return old + block(40 if gap else 47, 14, 36, -0.10, -2.0) + block(12, 0, 19, 0.10, -2.0)
def max_gap_days(spec):
    ages = sorted((a for a, _, _ in spec), reverse=True)
    return max(x - y for x, y in zip(ages, ages[1:]))
ok("(setup) the early-gap data really has a gap over 21 days", max_gap_days(early(True)) > CLV_FRESH)
ok("(setup) the no-gap control has no gap over 21 days", max_gap_days(early(False)) <= CLV_FRESH)
ok("early gap, newest 30% beats the close, net losing: no veto (old code vetoed lt1h)", rows_of(early(True)) == set())
ok("the same rows with no gap: not vetoed either (consistent)", rows_of(early(False)) == set())
two = block(100, 60, 50, -0.10, -2.0) + block(38, 28, 15, -0.10, -2.0)       # lifted once, 15 bad bets after it
ok("two lifts, one bad bet after the second: no veto", rows_of(two + [(2, -0.10, -2.0)]) == set())
ok("two lifts, 11 bad bets after the second: no veto", rows_of(two + block(5, 2, 11, -0.10, -2.0)) == set())
ok("two lifts, 12 bad bets after the second: the veto is back", rows_of(two + block(5, 2, 12, -0.10, -2.0)) == {"lt1h"})
ok("one lift, 15 bad bets after it: vetoed (control for the data shape)", rows_of(block(100, 60, 50, -0.10, -2.0) + block(35, 0, 15, -0.10, -2.0)) == {"lt1h"})
# per-bucket 42-day span (not the global first bet)
fill(-2.0, -0.10); fresh()
E.store_x("delete from timing_log where bucket='lt1h' and ts < ?", (NOW - 30 * DAY,))
E.store_x("insert into timing_log(key,ts,upd,mode,day,auto,league,kind,live,bucket,stake,clv_buy,result,pl_real) values ('old1',?,?,'real','d',1,'NBA','single',0,'1-6h',5,0.0,'won',1)", (NOW - 49 * DAY, NOW))
ok("a window whose own data spans under 42 days: no veto, even if another window is older", E.clv_veto_windows(E.fa_state(), NOW) == set())

# 5d. the hourly cache: serves a stale set inside the hour, refreshes after it; "noted" resets with the panel day
fill(-2.0, -0.10); fresh()
ok("(setup) vetoed", E.clv_veto_windows(E.fa_state(), NOW) == {"lt1h"})
E.store_x("delete from timing_log", ())
ok("inside the hour the cached set is served", E.clv_veto_windows(E.fa_state(), NOW + 1800) == {"lt1h"})
ok("after the hour it is recomputed (no data: no veto)", E.clv_veto_windows(E.fa_state(), NOW + 3700) == set())
fill(-2.0, -0.10); fresh()
nlog = lambda: sum(1 for e in (E.fa_state().get("lessons") or {}).get("log", []) if e.get("kind") == "clv")
E.fa_clv_veto(E.fa_state(), items, list(ids0), {}, NOW, note, "dA")
ok("the autopilot-log line is written once per window per day", nlog() == 1)
E.fa_clv_veto(E.fa_state(), items, list(ids0), {}, NOW + 60, note, "dA")
ok("a second pass the same day adds no second line", nlog() == 1)
E.fa_clv_veto(E.fa_state(), items, list(ids0), {}, NOW + 120, note, "dB")
ok("a new panel day notes it again", nlog() == 2)

# 5e. a CLV veto leaks into step 8's evidence (it does count in the skip share, r160), and still blocks the bet for the day
fill(-2.0, -0.10); fresh()
E.store_x("delete from timing_skips", ())
share0 = E.timing_skip_share(NOW)
ev0, _ = E._timing_load(NOW)
E.fa_clv_veto(E.fa_state(), items, list(ids0), {}, NOW, note, "dC")
for r in E.store_rows("select key from timing_skips"):
    E.store_x("update timing_skips set outcome='lost', pnl=-5.0 where key=?", (r["key"],))
ok("the veto rows are tagged clv", {r["src"] for r in E.store_rows("select src from timing_skips")} == {"clv"})
ok("vetoed bets stay blocked for the day", {"x1", "x3"} <= E.timing_skip_ids("dC"))
ok("a CLV veto counts in the skip share (r160)", E.timing_skip_share(NOW)["skipped"] == share0["skipped"] + 2, (share0, E.timing_skip_share(NOW)))
ev1, _ = E._timing_load(NOW)
ok("step 8's evidence unchanged by a CLV veto", ev1 == ev0)
E.timing_skip_record(items[0], "lt1h", 5.0, "dD", NOW)
ok("a step 8 skip is tagged timing", E.store_rows("select src from timing_skips where key='dD|x1'")[0]["src"] == "timing")

# 5f. freeze text
E.ap_freeze("clv", True)
ok("unfreeze text reads like the veto", E.ap_freeze("clv", False)[1] == "The CLV veto can skip bets again.")

# 6. wired into the buy path right after the timing skip, with the Pacific clock
src = open("wahome/engine.py").read()
ok("hooked after fa_timing_skip", src.index("fa_clv_veto(st, items, ids, own, now, log, day)") > src.index("ids = fa_timing_skip(st, items, ids"))
ok("the veto is also filtered out of the slot skips", 'cv = CLV_RUN.get("used") or set()' in src)
ok("the pinned clock gives the Pacific panel day", E._panel_day() == (E.dt.datetime.now(E.PACIFIC) - dt.timedelta(hours=4)).date().isoformat())

# 7. the slot-skip filter uses the windows fa_clv_veto really used: empty after a failed write
fill(-2.0, -0.10); fresh()
E.timing_skip_record_many = bad
E.fa_clv_veto(E.fa_state(), items, list(ids0), {}, NOW, note, "dE")
E.timing_skip_record_many = real_many
ok("failed veto: no windows recorded as used", E.CLV_RUN["used"] == set())
E.fa_clv_veto(E.fa_state(), items, list(ids0), {}, NOW, note, "dF")
E.fa_clv_veto(E.fa_state(), items, ["x2"], {}, NOW, note, "dH")
ok("veto active but no chosen bet in it: the window still counts as used", E.CLV_RUN["used"] == {"lt1h"}, E.CLV_RUN["used"])
ok("successful veto: the windows are recorded", E.CLV_RUN["used"] == {"lt1h"}, E.CLV_RUN["used"])

# 8. a pre-PR 10-column timing_skips table is migrated; step 8 still works; the share counts it
def old_table():
    E.store_x("drop table if exists timing_skips", ())
    E.store_x("create table timing_skips(key text primary key, ts real, day text, bucket text, kind text, stake real, "
              "pays real, tickers text, outcome text, pnl real)")
    E.store_x("insert into timing_skips(key,ts,day,bucket,kind,stake,pays,tickers,outcome,pnl) values ('dOld|o1',?,'dOld','lt1h','single',5.0,null,null,null,null)", (NOW - 3600,))
    E.STORE.pop("tskip_src", None)
old_table()
E._tskip_table()
cols_now = [r["name"] for r in E.store_rows("pragma table_info(timing_skips)")]
ok("old table gains src", "src" in cols_now, cols_now)
ok("old row reads as src timing", E.store_rows("select coalesce(src,'timing') s from timing_skips where key='dOld|o1'")[0]["s"] == "timing")
E.timing_skip_record(items[0], "lt1h", 5.0, "dNew", NOW)
ok("step 8 insert works on the migrated table", E.store_rows("select src from timing_skips where key='dNew|x1'")[0]["src"] == "timing")
sh = E.timing_skip_share(NOW)
ok("the share counts the old row and the new one", sh is not None and sh["skipped"] == 2, sh)

# 9. alter fails: step 8 buys nothing (raises), share is None, and the next call retries
old_table()
real_add = E._add_column
E._add_column = lambda *a, **k: None
try:
    E.timing_skip_record(items[0], "lt1h", 5.0, "dG", NOW)
    raised = False
except Exception:
    raised = True
ok("alter failed: the skip write raises (step 8 fails closed)", raised)
ok("alter failed: share is None, never a made-up number", E.timing_skip_share(NOW) is None)
E._add_column = real_add
E.timing_skip_record(items[0], "lt1h", 5.0, "dG", NOW)
ok("next call retries the alter and works", E.store_rows("select src from timing_skips where key='dG|x1'")[0]["src"] == "timing")
sh = E.timing_skip_share(NOW)
ok("share is readable again", sh is not None and sh["skipped"] == 2, sh)
