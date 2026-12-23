# CHECK: group=engine
"""(#1165) Off-machine alert for the Air: tools/check_air_reachable.py `step` (alert once on down after N misses, once on back, never
every run), the state file, notify never raising, and the watcher's heartbeat telling the phone only about a sleep gap."""
import os, io, sys, tempfile, importlib.util, contextlib
REPO = os.environ.get("REPO") or os.path.abspath("../..")
spec = importlib.util.spec_from_file_location("C", os.path.join(REPO, "tools", "check_air_reachable.py"))
C = importlib.util.module_from_spec(spec); spec.loader.exec_module(C)
ok = lambda n, c: print(("PASS " if c else "FAIL ") + n)

st, m = {}, None
st, m = C.step(st, False, 1000.0, 3); ok("miss 1 is silent", m is None and st["misses"] == 1)
st, m = C.step(st, False, 1060.0, 3); ok("miss 2 is silent", m is None)
st, m = C.step(st, False, 1120.0, 3); ok("miss 3 alerts once", m and "not answering" in m and "AIR_RUNBOOK" in m)
st, m = C.step(st, False, 1180.0, 3); ok("miss 4 does not alert again", m is None)
st, m = C.step(st, True, 1120.0 + 600, 3); ok("back alerts once with minutes", m and "back after about 10 min" in m)
st, m = C.step(st, True, 2000.0, 3); ok("staying up is silent", m is None and st["misses"] == 0)
st, m = C.step({}, False, 1.0, 3); st, m = C.step(st, True, 2.0, 3)
ok("a blip under the threshold never alerts", m is None)

d = tempfile.mkdtemp(); p = os.path.join(d, "s.json")
ok("missing state file reads as empty", C.load_state(p) == {})
C.save_state(p, {"misses": 2}); ok("state round-trips", C.load_state(p) == {"misses": 2})
open(p, "w").write("not json"); ok("bad state file reads as empty", C.load_state(p) == {})

os.environ.pop("NOPE_TOPIC", None)
try:
    C.notify("x", macos=False, ntfy_env="NOPE_TOPIC"); good = True
except Exception:
    good = False
ok("notify with no topic set does nothing and never raises", good)

src = open(os.path.join(REPO, "tools", "check_air_reachable.py"), encoding="utf-8").read()
ok("the topic is read from the environment, never an argument value", "--ntfy-env" in src and "--ntfy-topic" not in src)

w = open(os.path.join(REPO, "watcher", "combo_watcher.py"), encoding="utf-8").read()
hb = w[w.index("def heartbeat_loop"):w.index("def start_hub")]
ok("heartbeat tells the phone only on a sleep gap, and a failing push cannot stop the loop",
   '"asleep or paused" in msg' in hb and "except Exception:" in hb)
ok("the heartbeat thread passes a low-priority existing push", 'title="Mac was away", priority="low"' in w)
