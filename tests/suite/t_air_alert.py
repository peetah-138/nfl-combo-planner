# CHECK: group=engine
"""(#1165) Off-machine alert for the Air: tools/check_air_reachable.py `step` (alert once on down after N misses, once on back, never
every run), the state file, notify never raising, and the watcher's heartbeat telling the phone only about a sleep gap."""
import os, io, sys, tempfile, contextlib, importlib.util
import requests
REPO = os.environ.get("REPO") or os.path.abspath("../..")
spec = importlib.util.spec_from_file_location("C", os.path.join(REPO, "tools", "check_air_reachable.py"))
C = importlib.util.module_from_spec(spec); spec.loader.exec_module(C)
ok = lambda n, c: print(("PASS " if c else "FAIL ") + n)

st, m = {}, None
st, m = C.step(st, False, 1000.0, 3); ok("miss 1 is silent", m is None and st["misses"] == 1)
st, m = C.step(st, False, 1060.0, 3); ok("miss 2 is silent", m is None)
st, m = C.step(st, False, 1120.0, 3); ok("miss 3 alerts once", m and "not answering" in m and "AIR_RUNBOOK" in m)
st, m = C.step(st, False, 1180.0, 3); ok("miss 4 does not alert again", m is None)
st, m = C.step(st, True, 1000.0 + 600, 3); ok("back alerts once with minutes", m and "back after about 10 min" in m)
st, m = C.step(st, True, 2000.0, 3); ok("staying up is silent", m is None and st["misses"] == 0)
st, m = C.step({}, False, 1.0, 3); st, m = C.step(st, True, 2.0, 3)
ok("a blip under the threshold never alerts", m is None)

d = tempfile.mkdtemp(); p = os.path.join(d, "s.json")
ok("missing state file reads as empty", C.load_state(p) == {})
C.save_state(p, {"misses": 2}); ok("state round-trips", C.load_state(p) == {"misses": 2})
open(p, "w").write("not json"); ok("bad state file reads as empty", C.load_state(p) == {})
import subprocess
hd = tempfile.mkdtemp()      # launchd leaves "~" literal: --state ~/x must land in HOME, not in a folder named "~"
r = subprocess.run([sys.executable, os.path.join(REPO, "tools", "check_air_reachable.py"), "http://127.0.0.1:1", "--state", "~/air_state.json"],
                   env=dict(os.environ, HOME=hd), cwd=hd, capture_output=True, text=True, timeout=60)
ok("--state with a ~ path is expanded and saved under HOME", os.path.exists(os.path.join(hd, "air_state.json")) and not os.path.exists(os.path.join(hd, "~")))
eb = io.StringIO()
with contextlib.redirect_stderr(eb):
    C.save_state(os.path.join(hd, "no", "such", "dir", "s.json"), {"misses": 1})
ok("a failed state save is said on stderr, type only", "FileNotFoundError" in eb.getvalue() and hd not in eb.getvalue())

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

# ---- (#1408 follow-ups) heartbeat push gap and push-log redaction, on a fake clock; synthetic only
os.environ.setdefault("COMBOWATCH_HOME", os.path.abspath("wahome"))
sys.argv = ["combo_watcher.py", "--webapp"]
spec = importlib.util.spec_from_file_location("WH", "wtest/combo_watcher.py"); W = importlib.util.module_from_spec(spec)
with contextlib.redirect_stdout(io.StringIO()):
    spec.loader.exec_module(W)


def run(offsets, tell_phone):
    """Run heartbeat_loop for len(offsets) beats; offsets[i] is how many seconds the clock moves during beat i."""
    clock = {"t": 1_000_000.0}; it = iter(offsets)
    real_time, real_sleep = W.time.time, W.time.sleep
    W.time.time = lambda: clock["t"]
    W.time.sleep = lambda s: clock.__setitem__("t", clock["t"] + next(it))
    buf = io.StringIO()
    try:
        with contextlib.redirect_stdout(buf):
            W.heartbeat_loop(tell_phone, max_loops=len(offsets))
    finally:
        W.time.time, W.time.sleep = real_time, real_sleep
    return buf.getvalue()


E_ = W.HEARTBEAT_EVERY
calls = []
out = run([E_] * 12, calls.append)      # 12 on-time beats: crosses the 10-minute "watcher running" line
ok("a normal run logs 'watcher running' but never tells the phone", "watcher running" in out and calls == [])

calls = []
run([E_, E_ + 3600, E_], calls.append)
ok("the phone body starts with a capital: The Mac was asleep or paused", calls and calls[0].startswith("The Mac was asleep or paused for about"))
ok("one sleep gap tells the phone exactly once", len(calls) == 1 and "asleep or paused" in calls[0] and "heartbeat:" not in calls[0])

def boom(m):
    boom.n += 1; raise RuntimeError("push down")
boom.n = 0
out = run([E_ + 3600, E_, E_ + 3600 * 2, E_], boom)
ok("a raising tell_phone does not stop the loop", boom.n >= 1 and out.count("asleep or paused") == 2)

calls = []
run([E_ + 600, E_ + 600, E_ + 600], calls.append)       # three gaps ~10 min apart: only the first reaches the phone
ok("gaps inside 30 minutes are logged but not re-sent to the phone", len(calls) == 1)
calls = []
run([E_ + 600, E_ + 2000, E_ + 600], calls.append)      # second gap is more than 30 min after the first push
ok("a gap after the 30-minute window is sent again", len(calls) == 2)

# a failing push must not leak the URL or the topic
TOPIC = "secret-topic-abc123"
def fail_post(url, **kw):
    raise requests.ConnectionError(f"HTTPSConnectionPool: Max retries exceeded with url: {url}")
real_post = W.requests.post; W.requests.post = fail_post
buf = io.StringIO()
try:
    with contextlib.redirect_stdout(buf):
        W.push({"topic": TOPIC}, "hello", web=False)
finally:
    W.requests.post = real_post
logged = buf.getvalue(); rec = repr(W.PUSHLOG)
ok("a failing push is logged by error type only", "push failed:" in logged and "ConnectionError" in logged)
ok("the log carries neither the topic nor the URL", TOPIC not in logged and "ntfy" not in logged and "http" not in logged)
ok("the saved last-push record carries neither the topic nor the URL", TOPIC not in rec and "http" not in rec and W.PUSHLOG["ok"] is False)
