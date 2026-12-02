# CHECK: group=page secs=40
"""Issue #791 review fixes: (1) a failed-read copy older than its window is never shown as current, it becomes the fixed error
sentence; (2) while Kalshi fails, looks do not start a new account read more often than the pause."""
import sys, os, time, threading, json
exec(open("test_webapp_pw.py").read().split('sys.argv = ["combo_watcher.py", "--webapp"]')[0])
sys.argv = ["combo_watcher.py", "--webapp"]
import importlib.util
spec = importlib.util.spec_from_file_location("W", "wtest/combo_watcher.py")
W = importlib.util.module_from_spec(spec); spec.loader.exec_module(W)
W.RES_TTL_S = 0
W.RES_FAIL_PAUSE_S = 8
W.RES_STALE_FAIL_S = 12
MODE = {"fail": False, "calls": 0}
real_load = W.load_engine
def load():
    A = real_load()
    def fa(max_age=60, every_league=False):
        MODE["calls"] += 1
        if MODE["fail"]:
            return None, None, "boom SECRETBODY"
        return [], 211.03, "ok"
    A.fetch_account = fa
    A.fetch_results = lambda t: {}
    A.resting_sells = lambda: {}
    A.fetch_markets = lambda *a, **k: []
    return A
W.load_engine = load
threading.Thread(target=W.webapp_main, daemon=True).start(); __import__("upwait").wait_up()
B = "http://127.0.0.1:" + os.environ.get("CW_WEBAPP_PORT", "8766")
from playwright.sync_api import sync_playwright
problems = []
def bad(m): problems.append(m); print("PROBLEM:", m)
with sync_playwright() as pw:
    br = pw.chromium.launch()
    pg = br.new_context().new_page()
    pg.goto(B + "/app"); time.sleep(2.5)
    get = lambda: json.loads(pg.evaluate("fetch('/app/api/results').then(r=>r.text())"))
    if get().get("balance") != 211.03: bad("first answer should be the good copy")
    t_fail = time.time(); MODE["fail"] = True
    g = {}
    while time.time() - t_fail < 10:
        g = get()
        if g.get("failed"): break
        time.sleep(0.2)
    else:
        bad(f"never marked failed: {str(g)[:160]}")
    n0 = MODE["calls"]; t0 = time.time()
    while time.time() - t0 < 1.5:                 # many looks inside the pause
        get(); time.sleep(0.1)
    if MODE["calls"] - n0 > 1: bad(f"{MODE['calls'] - n0} account reads started during the pause (looks must not each start one)")
    wait = 12.5 - (time.time() - t_fail)           # the copy is now older than its 12 s window
    if wait > 0: time.sleep(wait)
    g = get()
    if "error" not in g or "balance" in g or g.get("stale"):
        bad(f"an over-window failed copy must be the error sentence, not a copy: {str(g)[:200]}")
    elif "recent copy" not in g["error"] or "SECRETBODY" in json.dumps(g):
        bad(f"unexpected error wording: {g}")
    br.close()
if problems: print("PROBLEMS:", problems); sys.exit(1)
print("PASS failed copies expire and failed reads are paused")
