# CHECK: group=page secs=40
"""Issue #791: when the Kalshi account read fails, Results keeps the last good copy flagged stale (moved + failed, so the page says
the balance and profit may have changed), never builds an empty copy over it, and never puts raw exception text on the screen."""
import sys, os, time, threading, json
exec(open("test_webapp_pw.py").read().split('sys.argv = ["combo_watcher.py", "--webapp"]')[0])
sys.argv = ["combo_watcher.py", "--webapp"]
import importlib.util
spec = importlib.util.spec_from_file_location("W", "wtest/combo_watcher.py")
W = importlib.util.module_from_spec(spec); spec.loader.exec_module(W)
W.RES_FAIL_PAUSE_S = 1                            # (the pause between failed rebuilds is tested in test_results_fail_pause_791)
W.RES_TTL_S = 0                                   # every look asks for a rebuild, so the test needs no waiting for a copy to age
MODE = {"fail": False}
SECRET = "boom SECRETBODY key=abc123"
real_load = W.load_engine
def load():
    A = real_load()
    def fa(max_age=60, every_league=False):
        if MODE["fail"]:
            return None, None, SECRET                 # how _fetch_account reports a failed read (its note is not for the screen)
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
src = open("wtest/combo_watcher.py").read()
if "ResultsReadFailed(note)" not in src: bad("api_results_work must refuse to build an empty Results from a failed account read")
if 'c["err"] = f"{type(err).__name__}: {err}"' in src: bad("raw exception text must not be kept for the screen")

with sync_playwright() as pw:
    br = pw.chromium.launch()
    ctx = br.new_context(viewport={"width": 390, "height": 844}, has_touch=True)
    pg = ctx.new_page(); errs = []; pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.goto(B + "/app"); time.sleep(2.5)
    get = lambda: pg.evaluate("fetch('/app/api/results').then(r=>r.text())")
    good = json.loads(get())
    if good.get("balance") != 211.03: bad(f"first answer should be the good copy: {str(good)[:200]}")
    MODE["fail"] = True
    got = {}; raw = ""
    end = time.time() + 20
    while time.time() < end:                      # the first look after the failure serves the old copy at once; the failed rebuild then marks it
        raw = get()
        got = json.loads(raw)
        if got.get("failed"): break
        time.sleep(0.4)
    else:
        bad(f"a failed account read never marked the copy failed: {str(got)[:200]}")
    if got.get("failed"):
        if got.get("balance") != 211.03: bad(f"the last good copy should still be served, not an empty one: {str(got)[:200]}")
        if not got.get("stale"): bad("the copy served after a failed read must be flagged stale")
        if not got.get("moved"): bad("after a failed read it cannot be known that nothing moved: moved must be true")
        if "error" in got: bad(f"no error answer while a copy exists: {got}")
        for k in ("SECRETBODY", "boom", "abc123"):
            if k in raw: bad(f"raw failure text reached the screen answer: {k}")
    # still true on later looks (the rebuild keeps failing)
    for i in range(3):
        raw = get(); g = json.loads(raw)
        if g.get("balance") != 211.03 or not g.get("stale"): bad(f"look {i}: still the last good copy, flagged stale: {raw[:160]}")
        time.sleep(0.3)
    # the page says so, even for a young copy
    pg.route("**/app/api/results", lambda r: r.fulfill(status=200, content_type="application/json", body=json.dumps(
        {"pl": -45, "roi": -.76, "settled": 3, "won": 1, "cashed": 0, "best": 9, "history": [], "weeks": [], "board": {"n": 0},
         "stale": True, "age": 20, "moved": True, "failed": True})))
    pg.evaluate("S.res=null;S.resAt=0;S.an=S.pr=null;S.anAt=S.prAt=0;S.stale={};S.lerr={};S.resTries=0;S.actAt=0;S.staleShown=false;localStorage.clear();S.view='live';go('results')")
    try:
        pg.wait_for_function("!!document.querySelector('#stalenote')", timeout=10000)
        txt = pg.inner_text("#stalenote")
        if "reach Kalshi" not in txt or "may have changed" not in txt: bad(f"the note should say Kalshi could not be reached and money may have changed: {txt}")
    except Exception:
        bad("a failed-read copy (even a young one) showed no note")
    pg.unroute("**/app/api/results")
    # recovery: the next good read replaces it
    MODE["fail"] = False
    end = time.time() + 20; g = {}
    while time.time() < end:
        g = json.loads(get())
        if not g.get("failed") and not g.get("moved") and g.get("balance") == 211.03: break   # TTL is 0 here, so a good copy is always one look old (stale) but no longer failed or moved
        time.sleep(0.4)
    else:
        bad(f"Results never recovered to a fresh copy after Kalshi came back: {str(g)[:160]}")
    if errs: bad(f"page errors: {errs[:3]}")
    br.close()
if problems: print("PROBLEMS:", problems); sys.exit(1)
print("PASS results keep the last good copy when the Kalshi read fails")
