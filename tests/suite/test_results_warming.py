# CHECK: group=page secs=40
"""Results first-build and old-copy screens (resfix): with no copy yet the page shows a friendly loading note (not the red error card)
and asks again by itself; a copy older than 15 minutes is shown with an Updating note and its age. Reads only, no timers on POSTs."""
import sys, os, time, threading, json
exec(open("test_webapp_pw.py").read().split('sys.argv = ["combo_watcher.py", "--webapp"]')[0])
sys.argv = ["combo_watcher.py", "--webapp"]
import importlib.util
spec = importlib.util.spec_from_file_location("W", "wtest/combo_watcher.py")
W = importlib.util.module_from_spec(spec); spec.loader.exec_module(W)
real_load = W.load_engine
def load():
    A = real_load()
    A.fetch_account = lambda max_age=60, every_league=False: ([], 211.03, "test")
    A.fetch_results = lambda t: {}
    A.resting_sells = lambda: {}
    A.fetch_markets = lambda *a, **k: []          # the Live page's own read: no network, no traceback
    return A
W.load_engine = load
threading.Thread(target=W.webapp_main, daemon=True).start(); __import__("upwait").wait_up()
B = "http://127.0.0.1:" + os.environ.get("CW_WEBAPP_PORT", "8766")
from playwright.sync_api import sync_playwright
problems = []
def bad(m): problems.append(m); print("PROBLEM:", m)

RES = {"pl": -45, "roi": -.7627, "settled": 3, "won": 1, "cashed": 0, "best": 9, "history": [], "weeks": [], "board": {"n": 0}}
src = open("wtest/combo_watcher.py").read()
if src.count("RES_OLD_MAX") < 2: bad("api_results must serve a copy older than 15 min (labelled) while its rebuild runs")
if '"warming": True' not in src: bad("the no-copy-yet answer should say it is warming")
with sync_playwright() as pw:
    br = pw.chromium.launch()
    ctx = br.new_context(viewport={"width": 390, "height": 844}, has_touch=True)
    pg = ctx.new_page()
    pg.goto(B + "/app"); time.sleep(2.5)
    calls = {"n": 0}
    def warm(route):
        calls["n"] += 1
        body = {"error": "Results are still being worked out. Try again in a moment.", "building": True, "warming": True} if calls["n"] < 3 else dict(RES)
        route.fulfill(status=200, content_type="application/json", body=json.dumps(body))
    pg.route("**/app/api/results", warm)
    pg.evaluate("S.res=null;S.resAt=0;S.stale={};S.lerr={};S.resTries=0;S.resWarmN=0;S.resWarm=false;localStorage.clear();S.view='live';go('results')")
    try:
        pg.wait_for_function("!!document.querySelector('#warmnote')", timeout=10000)
    except Exception:
        bad("with no copy yet and the server still building, no friendly loading note showed")
    else:
        if pg.evaluate("!!document.querySelector('#main .card.err')"): bad("the first-ever build showed the red error card")
    try:
        pg.wait_for_function("S.res&&!S.res.stale&&!document.querySelector('#warmnote')", timeout=20000)
    except Exception:
        bad("the page did not ask again by itself and fill in")
    pg.close(); pg = ctx.new_page(); pg.goto(B + "/app"); time.sleep(2.5)
    pg.route("**/app/api/results", lambda r: r.fulfill(status=200, content_type="application/json", body=json.dumps(dict(RES, stale=True, age=3000))))
    pg.evaluate("S.res=null;S.resAt=0;S.an=S.pr=null;S.anAt=S.prAt=0;S.stale={};S.lerr={};S.resTries=0;S.resWarm=false;S.actAt=0;S.staleShown=false;localStorage.clear();S.view='live';go('results')")
    try:
        pg.wait_for_function("S.res&&S.res.stale", timeout=10000)
        pg.wait_for_function("!!document.querySelector('#stalenote')", timeout=10000)
        t = pg.inner_text("#stalenote")
        if "Updating" not in t or "50 minutes ago" not in t: bad("an old copy should say it is updating and how old it is: " + t)
    except Exception:
        bad("an over-15-minute copy showed no updating note: " + str(pg.evaluate("[S.view,!!S.res,S.res&&S.res.age,JSON.stringify(S.stale),S.resTries,JSON.stringify(S.lerr),S.resWarm,S.resWarmN,S.gets&&S.gets.results&&S.gets.results.size,document.querySelector('#main').innerText.slice(0,80)]")))
    if pg.evaluate("!!document.querySelector('#main .card.err')"): bad("an old copy showed the error card")
    br.close()
if problems: print("PROBLEMS:", problems); sys.exit(1)
print("PASS results warming and old copy")
