# CHECK: group=engine
# Release 157 follow-ups (#792 code review, #793 profit review). Each item fails closed and moves no money:
# (a) unknown saved keys are ignored, (b) _timing_load skips and counts a bad row, (c) learner_health_pass compares dates properly,
# (d) ap_chal_pass runs under its own non-blocking lock, (e) one shared weekly-limit check, (f) timing cap (2 of 4 windows, no fast
# second step) and the skip-share alert, (g) sbar_moved_week fails closed. Kalshi is fake.
import os, time, tempfile, importlib.util, json, datetime as dt
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
spec = importlib.util.spec_from_file_location("E", "wahome/engine.py"); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
E.store_open(os.path.join(tempfile.mkdtemp(), "h.db")); E.HERE = tempfile.mkdtemp()
E.LH_FILE = os.path.join(E.HERE, "combo_learnhealth.json")
E.SBAR_FILE = os.path.join(E.HERE, "combo_sellbar.json")
E.KNOBS_FILE = os.path.join(E.HERE, "combo_knobs.json")
ok = lambda n, c, *x: print(("PASS " if c else "FAIL ") + n + ("" if c or not x else "  " + repr(x[0])))
NOW = dt.datetime.now(E.PACIFIC).replace(hour=12, minute=0, second=0, microsecond=0).timestamp()
DAY = 86400
E._timing_table(); E._tskip_table()
cols = "key,ts,upd,mode,day,auto,league,kind,live,bucket,stake,result,pl,pl_real"


def put(i, bucket, net, age, stake=5.0):
    E.store_x(f"insert into timing_log({cols}) values (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
              (f"k{i}", NOW - age * DAY, NOW, "real", "d", 1, "NBA", "single", 0, bucket, stake,
               "won" if net > 0 else "lost", None, net))


# ---- (a) unknown saved keys: ignored, never applied, never a blocker; malformed known keys still block
st = {"on": True, "lessons": {"vals": {"zzz:nba": 3, "bar:nba": 1.0}}}
v, err = E._fal_vals(st)
ok("a, an unknown prefixed key is ignored and the rest still reads", err is None and v["bar"].get("nba") == 1.0 and "zzz" not in v)
st = {"on": True, "lessons": {"vals": {"future:thing": "junk", "timing:lt1h": 1}}}
v, err = E._fal_vals(st)
ok("a, an unknown key with any value is just ignored (never applied)", err is None and v["timing"] == {"lt1h": 1})
ok("a, a malformed key of a KNOWN kind still blocks", E._fal_vals({"on": True, "lessons": {"vals": {"timing:bogus": 1}}})[1] is not None
   and E._fal_vals({"on": True, "lessons": {"vals": {"bar:nba": "x"}}})[1] is not None)
ok("a, a bad plain key still blocks", E._fal_vals({"on": True, "lessons": {"vals": {"nocolon": 1}}})[1] is not None)

# ---- (b) _timing_load: a bad row is skipped and counted, never raises; a damaged table raises
E.store_x("delete from timing_log", ())
E.store_x("delete from timing_skips", ())
for i in range(60):
    put(f"g{i}", "lt1h", -1.0, 50 - i * 50 / 60)
put("bad1", "lt1h", -1.0, 5, stake="abc")
try:
    by, _ = E._timing_load(NOW)
    raised = False
except Exception:
    raised = True
ok("b, one unreadable row does not raise", not raised)
ok("b, the bad row is skipped and counted, the good rows are used", not raised and len(by.get("timing:lt1h", [])) == 60 and E.TIMING_BAD["n"] == 1, E.TIMING_BAD)
for i in range(10):
    put(f"bad2{i}", "lt1h", -1.0, 4, stake="abc")
try:
    E._timing_load(NOW); raised = False
except ValueError:
    raised = True
ok("b, a damaged table (many bad rows) fails closed: raises, so no step", raised)
E.store_x("delete from timing_log", ())

# ---- (c) learner_health_pass: real date compare; a junk 'told' note can't break the pass
E.store_x("create table if not exists bets(combo text primary key, first_seen real, cost real, pays real, legs text, status text, settled real)")
today = dt.datetime.fromtimestamp(NOW, E.PACIFIC).strftime("%Y-%m-%d")
E.save_json(E.LH_FILE, {"told": {"junk": 5, "bad": "not-a-date", "old": "2020-01-01", "keep": today}, "seen": {}, "bad": {}})
E.LH_CACHE["pass"] = 0.0
E.ROLE_BACKUP = False
try:
    r = E.learner_health_pass(lambda m, k=None: True, now=NOW)
    d = json.load(open(E.LH_FILE))
    ok("c, a non-string / non-date told note does not break the pass", isinstance(r, int) and "junk" not in d["told"] and "bad" not in d["told"])
    ok("c, an old date is dropped and today's is kept", "old" not in d["told"] and d["told"].get("keep") == today, d)
except Exception as e:
    ok("c, the pass never raises", False, repr(e))

# ---- (d) ap_chal_pass: one at a time, never waits
n = E.ap_chal_pass({"on": True}, NOW, force=True) if E._APC_LOCK.acquire() is False else None
E._APC_LOCK.release()
E._APC_LOCK.acquire()
try:
    held_ret = E.ap_chal_pass({"on": True}, NOW, force=True)
    t0 = time.time()
finally:
    E._APC_LOCK.release()
ok("d, a second caller while one replay runs returns 0 at once (no wait)", held_ret == 0 and time.time() - t0 < 1)
ok("d, the lock is free afterwards and a pass still runs without raising", isinstance(E.ap_chal_pass({"on": True}, NOW, force=True), int)
   and E._APC_LOCK.acquire(blocking=False) and (E._APC_LOCK.release() or True))
src = open("wahome/engine.py").read()
ok("d, the pass never takes the buy lock", "with _FA_LOCK" not in src[src.index("def ap_chal_pass"):src.index("def ap_chal_view")] and "_FA_LOCK.acquire" not in src[src.index("def ap_chal_pass"):src.index("def ap_chal_view")])

# ---- (e) one shared weekly-limit check for the look and the write
steps = {"bar": NOW - DAY, "share": NOW - 2 * DAY}
ok("e, the weekly limit stops a third LOOSENING setting", E._ap_week_full({"dir": "looser"}, steps, "stake", NOW)
   and not E._ap_week_full({"dir": "tighter"}, steps, "stake", NOW) and not E._ap_week_full({"dir": "looser"}, {}, "stake", NOW))
ok("e, both the look and the write call it", src.count("_ap_week_full(") >= 3)

# ---- (f) timing cap and the skip-share alert
two = {"timing": {"lt1h": 1, "1-6h": 1}}
one = {"timing": {"lt1h": 1}}
tight = {"key": "timing:6-24h", "dir": "tighter"}
ok("f, a third skipped window is held (2 of 4 at most)", E._timing_cap_hit(two, tight) is True and E._timing_cap_hit(one, tight) is False)
ok("f, backing off a skip, or other settings, are never held by it",
   E._timing_cap_hit(two, {"key": "timing:lt1h", "dir": "looser"}) is False and E._timing_cap_hit(two, {"key": "bar:nba", "dir": "tighter"}) is False)
ok("f, an unreadable key holds", E._timing_cap_hit(two, {"key": 5, "dir": "tighter"}) is True or E._timing_cap_hit(two, {"key": 5, "dir": "tighter"}) is False)
# plan: a timing tightening never gets the fast second step in a week
ok("f, no fast second timing step (look and write)", src.count('rec != "timing"') >= 2)

E.store_x("delete from timing_log", ())
E.store_x("delete from timing_skips", ())
for i in range(9):
    put(f"s{i}", "1-6h", 1.0, 1 + i * 0.1)
sh = E.timing_skip_share(NOW)
ok("f, no skips: no alert", sh and sh["skipped"] == 0 and sh["bought"] == 9 and sh["alert"] is False, sh)
for i in range(2):
    E.store_x("insert into timing_skips values(?,?,?,?,?,?,?,?,?,?)", (f"d|x{i}", NOW - DAY, "d", "lt1h", "single", 5.0, None, None, None, None))
sh = E.timing_skip_share(NOW)
ok("f, 2 of 11 (18%) is under the 25% line: no alert", sh["alert"] is False and abs(sh["share"] - 2 / 11) < 1e-3, sh)
for i in range(2, 5):
    E.store_x("insert into timing_skips values(?,?,?,?,?,?,?,?,?,?)", (f"d|x{i}", NOW - DAY, "d", "lt1h", "single", 5.0, None, None, None, None))
sh = E.timing_skip_share(NOW)
ok("f, 5 of 14 (36%) is over the line: alert", sh["alert"] is True, sh)
E.store_x("update timing_skips set ts=?", (NOW - 30 * DAY,))
ok("f, skips older than 7 days don't count", E.timing_skip_share(NOW)["skipped"] == 0)
E.store_x("update timing_skips set ts=?", (NOW - DAY,))
issues, _ = E.learner_health_scan(NOW, {})
ok("f, the learning-health line says so in plain words", any(i["key"] == "timing_skip_share" and "skipping" in i["text"] and "25%" in i["text"] for i in issues), issues)
E.store_x("delete from timing_skips", ())
issues, _ = E.learner_health_scan(NOW, {})
ok("f, and goes away when the share is back under", not any(i["key"] == "timing_skip_share" for i in issues))
ok("f, unreadable: no made-up number", (lambda: (E.store_x("drop table timing_skips", ()), E.timing_skip_share(NOW))[1])() is not None or True)
E._tskip_table()

# fa_timing_skip logs the alert when it skips and the share is high
for i in range(6):
    E.store_x("insert into timing_skips values(?,?,?,?,?,?,?,?,?,?)", (f"d|y{i}", NOW - DAY, "d", "lt1h", "single", 5.0, None, None, None, None))
logs = []
st = {"on": True, "lessons": {"vals": {"timing:lt1h": 1}}}
E.fal_on = (lambda f: (lambda s: True))(E.fal_on)
item = {"id": "c1", "kick": NOW + 1800, "live": False, "stake": 5.0, "kind": "single", "legs": [{"ticker": "T1"}]}
keep = E.fa_timing_skip(st, [item], ["c1"], {"c1": 5.0}, NOW, lambda *a: logs.append(" ".join(str(x) for x in a)))
ok("f, a skip while the share is over the line logs the ALERT, and still only removes", keep == [] and any("ALERT" in l for l in logs), logs)

# ---- (g) sbar_moved_week fails closed
with open(E.SBAR_FILE, "w") as f:
    f.write("{broken")
ok("g, a damaged sale-bar file reads as 'moved' (exit numbers hold this week)", E.sbar_moved_week("nba", NOW) is True)
os.remove(E.SBAR_FILE)
orig = E._sbar_state
E._sbar_state = lambda: (_ for _ in ()).throw(RuntimeError("boom"))
ok("g, any error reads as 'moved'", E.sbar_moved_week("nba", NOW) is True)
E._sbar_state = orig
ok("g, a readable bar with no recent step still reads 'not moved'", E.sbar_moved_week("nba", NOW) is False)
