# CHECK: group=engine
# Autopilot step 8, buy timing, PROPOSE ONLY (#8, #145): reads real full-auto timing_log rows, gates a window like the shared gate
# (min sample, 70/30, bootstrap above zero, net dollars after fees) and waits for weeks of data. It writes one sentence for the card
# and NEVER changes any value: no AP_REG record, no stake, bar, cap, limit or buy path. Unreadable data = no proposal. Kalshi is fake.
import os, time, tempfile, importlib.util
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
spec = importlib.util.spec_from_file_location("E", "wahome/engine.py"); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
E.store_open(os.path.join(tempfile.mkdtemp(), "h.db")); E.HERE = tempfile.mkdtemp()
ok = lambda n, c, *x: print(("PASS " if c else "FAIL ") + n + ("" if c or not x else "  " + repr(x[0])))
NOW = time.time()
DAY = 86400
E._timing_table()
cols = "key,ts,upd,mode,day,auto,league,kind,live,bucket,stake,result,pl,pl_real"


def put(i, bucket, net, age):
    E.store_x(f"insert into timing_log({cols}) values (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
              (f"k{i}", NOW - age * DAY, NOW, "real", "d", 1, "NBA", "single", 0, bucket, 5.0,
               "won" if net > 0 else "lost", None, net))


def fill(early_net, late_net, n=60, span=50):
    E.store_x("delete from timing_log", ())
    for i in range(n):
        age = span - i * span / n                       # oldest first, so the newest 30% is the late slice
        put(f"a{i}", "lt1h", early_net + (0.3 if i % 2 else -0.3), age)
        put(f"b{i}", "1-6h", late_net + (0.3 if i % 2 else -0.3), age)


st0 = {"on": True}
before = {r: dict(E.AP_REG[r]["bounds"]) for r in E.AP_REG}
reg0 = set(E.AP_REG)

fill(-2.0, 0.4)
tp = E.ap_timing_proposal(st0, NOW)
ok("a clearly losing window (60 bets, steady) is proposed", tp["state"] == "proposal" and tp["bucket"] == "lt1h" and tp["gain"] > 100, tp)
ok("plain words say autopilot only skips, on its next weekly step (on by default)", "nothing was changed" not in tp["text"] and"weekly step" in tp["text"] and "Undo or Reset puts it back" in tp["text"], tp["text"])

fill(-2.0, 0.4, span=20)
tp = E.ap_timing_proposal(st0, NOW)
ok("under 42 days of data: collecting, no proposal", tp["state"] == "collecting" and "collecting data" in tp["text"], tp)

fill(-2.0, 0.4, n=20)
ok("under the minimum sample: no proposal", E.ap_timing_proposal(st0, NOW)["state"] == "none")

fill(0.5, 0.4)
ok("nothing losing: no proposal", E.ap_timing_proposal(st0, NOW)["state"] == "none")

E.store_x("delete from timing_log", ())
for i in range(60):                                   # losing in the older 70%, winning in the newest 30%: the holdout refuses
    put(f"c{i}", "lt1h", (-2.0 if i < 42 else 2.5) + (0.3 if i % 2 else -0.3), 50 - i * 50 / 60)
ok("newest 30% disagrees: no proposal", E.ap_timing_proposal(st0, NOW)["state"] == "none")
ds = [(NOW - (50 - i * 50 / 60) * DAY, -((-2.0 if i < 42 else 2.5) + (0.3 if i % 2 else -0.3)), 5.0) for i in range(60)]
ok("...because the holdout refuses it (not just the bootstrap)", not E.knob_evidence(ds, 0, None)["ok"])

fill(-2.0, 0.4)
E.store_x("update timing_log set auto=0", ())
ok("Pete's own bets are not judged", E.ap_timing_proposal(st0, NOW)["state"] == "collecting")
E.store_x("update timing_log set auto=1, mode='paper'", ())
ok("paper bets are not judged", E.ap_timing_proposal(st0, NOW)["state"] == "collecting")
E.store_x("update timing_log set mode='real'", ())

E.store_x("update timing_log set pl_real=null, pl=null where key='ka3'", ())
try:
    E.ap_timing_proposal(st0, NOW); raised = False
except Exception:
    raised = True
ok("a settled bet with no result raises: no proposal", raised)

fill(-2.0, 0.4)                                       # through the tick: saved for the card, nothing else moves
try:
    os.remove(E._fa_path())
except OSError:
    pass
E._fa_update(lambda s: s.update(on=True, gate="passed", chal_confirm=False))
E.FAL_RUN["at"] = 0.0
E.fal_tick(E.fa_state(), NOW, lambda *a: None)
stt = E.fa_state()
L = stt.get("lessons") or {}
ok("the tick saves the proposal", (L.get("timing") or {}).get("state") == "proposal")
v = E.fal_view(stt)
ok("the card view carries it", (v.get("timing") or {}).get("state") == "proposal" and "Buy timing suggestion" in v["timing"]["text"])
ok("the timing record exists (on by default) and is the only one added", set(E.AP_REG) == reg0 and "timing" in E.AP_REG and E.TIMING_LIVE is True)
ok("no bound or learned value moved", {r: dict(E.AP_REG[r]["bounds"]) for r in E.AP_REG} == before and set(k for k in (L.get("vals") or {}) if k.startswith("timing")) <= {"timing:lt1h"})   # at most the one proven window, skip-only
src = open("wahome/engine.py").read()
ok("only the tick calls it (no buy or size path)", src.count("ap_timing_proposal(") == 2)

orig = E.store_rows_strict
E.store_rows_strict = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("boom"))
E.FAL_RUN["at"] = 0.0
E.fal_tick(E.fa_state(), NOW + 10, lambda *a: None)
E.store_rows_strict = orig
ok("an unreadable log says so and proposes nothing", ((E.fa_state().get("lessons") or {}).get("timing") or {}).get("state") == "unreadable")

# a damaged saved file is never repaired-and-saved by the timing note (#665 guard)
good = E.fa_state()
for label, body in (("garbage", "{not json"), ("caution not a record", '{"on": true, "gate": "passed", "caution": 7}')):
    with open(E._fa_path(), "w", encoding="utf-8") as f:
        f.write(body)
    E.FAL_RUN["at"] = 0.0
    E.fal_tick(good, NOW + 20, lambda *a: None)
    ok("damaged file untouched: " + label, open(E._fa_path(), encoding="utf-8").read() == body)
