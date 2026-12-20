# CHECK: group=page secs=40
"""Results tab review fixes (perf PR): an older Results copy is never shown as if it were fresh (the page says how old it is and
keeps saying so until a fresh answer lands); a tap that is still running when a Results read lands does not let the 20 s
no-re-ask skip hide it (the stamp is also set when the tap ends); and the Mac's background Results rebuild stands aside while
a tap is waiting for the account lock."""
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

# 3. the warm loop's decision: never while a tap waits, otherwise as before
RS = {"asked": 1000.0, "at": 1000.0, "bgen": 1, "gen": 1}
if not W.res_warm_due(1030.0, RS, 0): bad("an old copy that was asked about lately should be rebuilt")
if not W.res_warm_due(1013.0, RS, 0): bad("a copy older than ~12 s should be rebuilt early, so a visit rarely meets one past 25 s")
if W.res_warm_due(1011.0, RS, 0): bad("a copy under ~12 s old should not be rebuilt yet")
if not (W.RES_WARM_S < W.RES_TTL_S - 10): bad("the warm threshold should leave real headroom under the 25 s freshness window")
if W.res_warm_due(1030.0, RS, 1): bad("the Results rebuild must stand aside while a tap is waiting")
if W.res_warm_due(1010.0, RS, 0): bad("a fresh copy should not be rebuilt")
if not W.res_warm_due(1010.0, dict(RS, bgen=0), 0): bad("a tap or settings change (new generation) should rebuild")
if W.res_warm_due(1010.0, dict(RS, bgen=0), 2): bad("a changed copy still waits for the waiting tap")
if W.res_warm_due(1500.0, dict(RS, asked=0.0), 0): bad("nobody asked for a while but the copy is under 10 minutes old: no rebuild")
if not W.res_warm_due(3000.0, dict(RS, asked=0.0), 0): bad("nobody looking: the copy is still refreshed about every 10 minutes so a first look never meets a cold build")
if W.res_warm_due(3000.0, dict(RS, asked=0.0, failat=2900.0), 0): bad("an idle refresh that just failed waits the full idle gap before trying again (bounded Kalshi load)")
if W.res_warm_due(3000.0, dict(RS, asked=0.0), 1): bad("the idle refresh also stands aside for a waiting tap")
src = open("wtest/combo_watcher.py").read()
if src.count("RES_OLD_MAX") < 2: bad("api_results must serve a copy older than 15 min (labelled) while its rebuild runs")
if '"warming": True' not in src: bad("the no-copy-yet answer should say it is warming")
if "moved=c[\"money\"] != m" not in src: bad("api_results must mark a stale answer moved when the money stamp changed")
if "res_warm_due(time.time(), RES, ACT.waiting)" not in src: bad("res_warm_loop must pass ACT.waiting to res_warm_due")

RES = {"pl": -45, "roi": -.7627, "settled": 3, "won": 1, "cashed": 0, "best": 9, "history": [], "weeks": [], "board": {"n": 0}}
with sync_playwright() as pw:
    br = pw.chromium.launch()
    ctx = br.new_context(viewport={"width": 390, "height": 844}, has_touch=True)
    pg = ctx.new_page(); errs = []; pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.goto(B + "/app"); time.sleep(2.5)

    # 1. a genuinely old copy (over a minute) says so, and keeps saying so until a fresh one arrives
    mode = {"stale": True, "age": 90}
    def answer(route):
        body = dict(RES, stale=True, age=mode["age"]) if mode["stale"] else dict(RES)
        route.fulfill(status=200, content_type="application/json", body=json.dumps(body))
    pg.route("**/app/api/results", answer)
    reset = "S.res=null;S.resAt=0;S.an=S.pr=null;S.anAt=S.prAt=0;S.stale={};S.lerr={};S.resTries=0;S.actAt=0;S.staleShown=false;localStorage.clear();S.view='live';go('results')"
    pg.evaluate(reset)
    try:
        pg.wait_for_function("!!document.querySelector('#stalenote')", timeout=10000)
        txt = pg.inner_text("#stalenote")
        if "seconds" not in txt and "minute" not in txt: bad(f"the stale note should say how old the answer is: {txt}")
        if "90" not in txt and "91" not in txt and "1 minute" not in txt: bad(f"the stale note should carry the age (about 90 s): {txt}")
        if "1 seconds" in txt: bad(f"pluralise: {txt}")
    except Exception:
        bad("a genuinely old Results copy was shown with no note saying so")
    pg.evaluate("render()")
    if not pg.evaluate("!!document.querySelector('#stalenote')"): bad("a redraw dropped the stale note while the copy is still old")
    # a redraw must not make a screen reader say it again: only the first insert is role=status
    if pg.evaluate("document.querySelector('#stalenote').getAttribute('role')"): bad("a redrawn stale note should not carry role=status again")
    # the analytics/promote reads landing (and taps on the screen) redraw Results directly, not through render(): the note must survive
    # that too. Called straight, so there is no race with the real reads (which made this test fail now and then on a slow runner).
    pg.evaluate("renderResults()")
    if not pg.evaluate("!!document.querySelector('#stalenote')"): bad("a direct Results redraw (analytics landing, a tap) dropped the stale note while the copy is still old")
    mode["stale"] = False
    pg.evaluate("S.resTries=0;load('results')")
    try:
        pg.wait_for_function("!S.res.stale&&S.res&&!document.querySelector('#stalenote:not(.out)')", timeout=10000)
    except Exception:
        bad("the stale note stayed after a fresh answer arrived")
    # the retry limit stops promising 'on its way' and offers a tap
    mode.update(stale=True, age=90)
    pg.evaluate("S.resTries=10;load('results')")
    try:
        pg.wait_for_function("(document.querySelector('#stalenote')||{}).textContent&&document.querySelector('#stalenote').textContent.includes('tap to try again')", timeout=10000)
        if "on its way" in pg.inner_text("#stalenote"): bad("after the retries ran out the note still promised a fresh answer")
        mode["stale"] = False
        pg.click("#stalenote")
        pg.wait_for_function("S.res&&!S.res.stale&&S.resTries===0", timeout=10000)
    except Exception:
        bad("the give-up note should offer a tap that retries")

    # 1b. a copy that is only a little old (27 s) with no tap since shows nothing at all: no note, no page jump
    mode.update(stale=True, age=27)
    pg.evaluate(reset)
    pg.wait_for_function("S.res&&S.res.stale&&S.resAt>0", timeout=10000)
    pg.wait_for_timeout(300)
    if pg.evaluate("!!document.querySelector('#stalenote')"): bad("a 27-second-old copy with no tap since should show no note")
    # ...but the same copy after a tap does say so (the user changed something the copy does not know about)
    pg.evaluate("S.actAt=Date.now()+50;render()")
    if not pg.evaluate("!!document.querySelector('#stalenote')"): bad("a young copy older than the user's last tap should show the note")
    # 1 second old, after a tap: 'second', never '1 seconds'
    mode.update(stale=True, age=0)
    pg.evaluate(reset); pg.wait_for_function("S.res&&S.res.stale", timeout=10000)
    pg.evaluate("S.actAt=Date.now()+50;S.res.age=0;S.resAt=Date.now();render()")
    t1 = pg.evaluate("(document.querySelector('#stalenote')||{}).textContent||''")
    if "1 seconds" in t1: bad(f"pluralise: {t1}")
    # 1c. money moved (a sale/fill/settlement): even a young copy says so at once, with no tap needed
    mode.update(stale=True, age=8)
    moved = {"on": True}
    def answer2(route):
        route.fulfill(status=200, content_type="application/json", body=json.dumps(dict(RES, stale=True, age=8, moved=moved["on"])))
    pg.unroute("**/app/api/results"); pg.route("**/app/api/results", answer2)
    pg.evaluate(reset)
    try:
        pg.wait_for_function("!!document.querySelector('#stalenote')", timeout=10000)
    except Exception:
        bad("a young copy marked moved (money changed since) showed no note")
    else:
        if "money moved" not in pg.inner_text("#stalenote").lower(): bad("the stale note on a copy where money moved should say that money moved: " + pg.inner_text("#stalenote"))
    # (#795) the other tabs redraw directly too (a poll, a tap): their note must survive that, not only Results'
    for fn, view in (("renderGames", "games"), ("renderBuild", "build"), ("renderSettings", "settings"), ("renderLive", "live")):
        pg.evaluate(f"S.view='{view}';S.stale={{{view}:Date.now()}};S.staleShown=null;{fn}()")
        if not pg.evaluate("!!document.querySelector('#main #stalenote')"): bad(f"a direct {fn}() redraw dropped the stale note")
        pg.evaluate(f"{fn}()")
        if pg.evaluate("document.querySelectorAll('#stalenote').length") != 1: bad(f"{fn}() twice left more than one stale note")
    pg.evaluate("S.view='results'")
    # 1d. leaving Results while its note shows, with Live ALREADY stale (its own note): Live gets no note-sized placeholder
    # and its first note is announced (role=status)
    pg.evaluate("window.__load=load;load=v=>v==='live'?Promise.resolve():window.__load(v)")   # Live's own read is held back so its stale mark stays (as after a failed read)
    pg.evaluate("S.staleShown=null;S.stale={results:Date.now(),live:Date.now()};render()")
    if not pg.evaluate("!!document.querySelector('#stalenote')"): bad("the Results note should be showing before leaving")
    pg.evaluate("window.__seen=[];new MutationObserver(ms=>ms.forEach(m=>m.addedNodes.forEach(n=>{if(n.id==='stalenote')window.__seen.push([n.className,n.getAttribute('role'),S.view]);}))).observe(document.body,{childList:true,subtree:true})")
    pg.evaluate("go('live')")
    pg.wait_for_function("S.view==='live'", timeout=5000)
    pg.wait_for_timeout(300)
    pg.evaluate("load=window.__load")
    # only notes drawn once the view is Live count: a background Results redraw landing before go('live') adds a 'still' Results note
    seen = [[c, r] for c, r, v in pg.evaluate("window.__seen") if v == "live"]
    if not seen: bad("Live's own stale note never appeared")
    if any("out" in c.split() for c, r in seen): bad(f"a fade-out placeholder landed on Live: {seen}")
    if seen and seen[0][1] != "status": bad(f"Live's first stale note should be announced (role=status): {seen}")
    if any(r == "status" for c, r in seen[1:]): bad(f"a redraw announced Live's note again: {seen}")
    # 90 s reads '1 minute', not '2 minutes'
    pg.route("**/app/api/results", lambda r: r.fulfill(status=200, content_type="application/json", body=json.dumps(dict(RES, stale=True, age=90))))
    pg.evaluate(reset)
    try:
        pg.wait_for_function("!!document.querySelector('#stalenote')", timeout=10000)
        if "1 minute" not in pg.inner_text("#stalenote") or "2 minutes" in pg.inner_text("#stalenote"): bad("90 s should read 1 minute")
    except Exception:
        bad("the 90 s note never showed")
    pg.unroute("**/app/api/results")

    # 2. a tap still running when a Results read lands: coming back to Results must ask again
    n = {"res": 0}
    held = {"r": None}
    def count(route):
        n["res"] += 1
        route.fulfill(status=200, content_type="application/json", body=json.dumps(RES))
    pg.route("**/app/api/results", count)
    pg.route("**/app/api/act", lambda r: held.__setitem__("r", r))
    pg.evaluate("S.res=null;S.resAt=0;S.an=S.pr=null;S.anAt=S.prAt=0;S.stale={};S.lerr={};S.view='live';go('results')")
    pg.wait_for_function("S.res&&S.resAt>0", timeout=10000)
    pg.evaluate("(()=>{window.__tap=api('/app/api/act',{a:'keep',t:'x'}).catch(()=>0);})()")      # the tap starts (stamp set) and stays in flight
    t0 = time.time()
    while held["r"] is None and time.time() - t0 < 5: pg.wait_for_timeout(50)
    pg.wait_for_timeout(300)
    pg.evaluate("S.resAt=Date.now()")                                                   # a Results read lands while the tap runs: newer than the start stamp
    pg.wait_for_timeout(200)
    held["r"].fulfill(status=200, content_type="application/json", body=json.dumps({"ok": True}))
    pg.evaluate("window.__tap")                                                         # now it resolves: wait for the tap to finish
    pg.wait_for_timeout(300)
    pg.evaluate("go('live')"); pg.wait_for_timeout(200)
    before = n["res"]
    pg.evaluate("go('results')")
    pg.wait_for_timeout(1500)
    if n["res"] <= before: bad("Results was not asked again after a tap that was still running when the last read landed")
    # and a quiet return still skips (the speed-up stays)
    pg.evaluate("go('live')"); pg.wait_for_timeout(200)
    before = n["res"]
    pg.evaluate("go('results')"); pg.wait_for_timeout(1000)
    if n["res"] != before: bad("a quiet return to Results within 20 s should not re-ask")
    if errs: bad(f"page errors: {errs[:3]}")
    br.close()
if problems: print("PROBLEMS:", problems); sys.exit(1)
print("PASS results stale, tap stamp and warm yield")

