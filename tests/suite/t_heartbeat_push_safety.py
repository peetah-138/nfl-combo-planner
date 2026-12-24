# CHECK: group=engine
"""Heartbeat "Mac was away" push safety and push-log redaction. Synthetic only.
Proves: heartbeat_loop on a fake clock calls tell_phone once on a sleep gap, never for "watcher running", survives a raising
tell_phone, and keeps a 30-minute minimum gap between phone pushes; a failing ntfy push logs and records no URL or topic."""
import os, io, sys, contextlib, importlib.util
import requests
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
ok = lambda n, c: print(("PASS " if c else "FAIL ") + n)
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
