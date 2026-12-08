# CHECK: group=page secs=60
"""(#201) Toast coordination, page side (watcher/spa/moments.js, record.js, delight.js). Scripted answers only, fake round numbers:
1 the intent registry (intentReg / intentHas / intentDone) holds an intent until it is cleared or its time is up, and never longer.
2 Record.willToast reflects what is really coming: a best-day toast that is already scheduled counts (even though the step it was
  scheduled on is no longer "not best -> best"); one that would be dropped at its turn (the page is not on Live) does not.
3 end to end: the best-day toast registers its intent when scheduled, shows once, and clears the intent; the winning-day words that
  arrive after it was scheduled are skipped; and a best-day toast that is dropped (left Live) clears its intent and shows nothing."""
import sys, os, time, threading, json
exec(open("test_webapp_pw.py").read().split('sys.argv = ["combo_watcher.py", "--webapp"]')[0])
sys.argv = ["combo_watcher.py", "--webapp"]
import importlib.util
spec = importlib.util.spec_from_file_location("W", "wtest/combo_watcher.py")
W = importlib.util.module_from_spec(spec); spec.loader.exec_module(W)
threading.Thread(target=W.webapp_main, daemon=True).start(); __import__("upwait").wait_up()
B = "http://127.0.0.1:" + os.environ.get("CW_WEBAPP_PORT", "8766")
problems = []
def bad(m): problems.append(m); print("PROBLEMS:", m)
from playwright.sync_api import sync_playwright
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
now = time.time()
TODAY = datetime.now(ZoneInfo("America/Los_Angeles")).date()
D = lambda n: (TODAY - timedelta(days=n)).isoformat()
P = {"day_today": D(0), "at": now, "balance": 200.0, "combos": [], "today": {"won": 0, "cashed": 0, "lost": 0, "back": 0, "cost": 0, "pl": 0}, "singles": [],
     "auto_sell": True, "riding": 0, "staked": 0, "chance_one": 0, "best": 0, "cash_now": 0, "hold_value": 0, "locked": 0, "week_pl": 0.0, "games": [], "risk": None,
     "todo": [], "pnl": {"pts": [], "t0": int(now - 3600), "rough": None, "end": int(now)}, "fresh": {"now": now, "built": now - 2, "scores": 3, "fast": True}}
RES = {"day_today": D(0), "days": [{"day": D(1), "pl": 2.0, "n": 2, "won": 2, "cashed": 0, "lost": 0}, {"day": D(2), "pl": 1.0, "n": 1, "won": 1, "cashed": 0, "lost": 0},
                                   {"day": D(3), "pl": -1.0, "n": 1, "won": 0, "cashed": 0, "lost": 1}]}
TXT = "document.querySelector('#toast.on')?document.querySelector('#toast').textContent:''"
def until(pg, js, secs=8):
    for _ in range(int(secs / .1)):
        try:
            if pg.evaluate(js): return True
        except Exception:
            pass
        time.sleep(.1)
    return False
def page(br, scheme="dark", res=False):
    ctx = br.new_context(viewport={"width": 390, "height": 844}, color_scheme=scheme)
    pg = ctx.new_page(); pg.errs = []; pg.on("pageerror", lambda e: pg.errs.append(str(e)))
    pg.add_init_script("try{localStorage.setItem('cw_view','live')}catch(e){}")
    pg.route("**/app/api/live*", lambda r: r.fulfill(status=200, content_type="application/json", body=json.dumps(P)))
    pg.goto(B + "/app"); pg.wait_for_function("typeof window.load==='function'&&typeof S==='object'&&typeof Delight==='object'", timeout=30000)
    if res: pg.evaluate("S.res=%s" % json.dumps(RES))
    pg.evaluate("go('live')"); time.sleep(.8)
    pg.evaluate("localStorage.clear();toastHide();S.celebUntil=0;S.dayUntil=0")
    return ctx, pg
def event(pg, kind, text, **kw):
    pg.evaluate("(e)=>{S.es.onmessage({data:JSON.stringify(e)})}", dict(kind=kind, text=text, **kw))
CROSS = "(()=>{Delight.dayMoment({today:{pl:0}},{today:{pl:0,won:0,cashed:0,lost:0}},0);Delight.dayMoment({today:{pl:0,won:0}},{today:{pl:2.5,won:1,cashed:0,lost:0}},0);})()"
ZERO = {"won": 0, "cashed": 0, "lost": 0, "back": 0, "cost": 0, "pl": 0}
BEST = {"won": 1, "cashed": 0, "lost": 0, "back": 8, "cost": 5, "pl": 3.0}   # beats yesterday's 2.0 and the days before

with sync_playwright() as pw:
    br = pw.chromium.launch()
    # ---- 1 the registry
    ctx, pg = page(br)
    if pg.evaluate("intentHas('x')"): bad("nothing is registered yet")
    pg.evaluate("intentReg('x',5000)")
    if not pg.evaluate("intentHas('x')"): bad("a registered intent should be there")
    pg.evaluate("intentDone('x')")
    if pg.evaluate("intentHas('x')"): bad("a cleared intent should be gone")
    pg.evaluate("intentReg('y',300)"); time.sleep(.6)
    if pg.evaluate("intentHas('y')"): bad("an intent expires by itself, so a toast that never fires cannot hold the answer for ever")
    pg.evaluate("intentReg('z',5000);intentReg('z',0)")
    if pg.evaluate("intentHas('z')"): bad("registering again resets the time")
    ctx.close()
    # ---- 2 willToast reads the registry and the page
    ctx, pg = page(br, res=True)
    P["today"] = dict(ZERO); pg.evaluate("load('live')"); time.sleep(1.0)   # a first look: not best yet (this is the "not best" step)
    P["today"] = dict(BEST); P["day_today"] = D(0)
    pg.evaluate("S.live=Object.assign({},%s)" % json.dumps(P))              # today is best now, load() not run yet
    if not pg.evaluate("Record.willToast(S.live)"): bad("not best -> best on Live: the best-day toast is coming")
    pg.evaluate("S.view='results'")
    if pg.evaluate("Record.willToast(S.live)"): bad("off Live the toast would be dropped, so it is not coming")
    pg.evaluate("S.view='live'")
    # a step already taken (prev.on is now true) with the toast scheduled: only the registry knows
    pg.evaluate("load('live')"); time.sleep(1.2)
    if not pg.evaluate("intentHas('best')"): bad("check() should register the best-day intent when it schedules the toast")
    if not pg.evaluate("Record.willToast(S.live)"): bad("a scheduled best-day toast counts as coming even after the step was taken")
    pg.evaluate("intentDone('best')")
    if pg.evaluate("Record.willToast(S.live)"): bad("with no intent and no step left to take it is not coming")
    ctx.close()
    # ---- 3 end to end: one page shows the toast, one is taken off Live and drops it
    P["today"] = dict(ZERO)
    ctxA, pgA = page(br, res=True); ctxB, pgB = page(br, res=True)
    pgA.evaluate("load('live')"); pgB.evaluate("load('live')"); time.sleep(1.0)
    P["today"] = dict(BEST)
    pgA.evaluate("load('live')"); pgB.evaluate("load('live')"); time.sleep(1.2)
    if not (pgA.evaluate("intentHas('best')") and pgB.evaluate("intentHas('best')")): bad("both pages should have the best-day toast registered")
    pgA.evaluate(CROSS); time.sleep(.5)
    if "Day in the green" in (pgA.evaluate(TXT) or ""): bad("the winning-day words are skipped while the best-day toast is registered")
    pgB.evaluate("S.view='results'")
    seenA, seenB = set(), set(); t0 = time.time()
    while time.time() - t0 < 19:
        a, b = pgA.evaluate(TXT) or "", pgB.evaluate(TXT) or ""
        if a: seenA.add(a)
        if b: seenB.add(b)
        if any("best day" in x for x in seenA) and time.time() - t0 > 17.5: break
        time.sleep(.2)
    if not any("best day" in x for x in seenA): bad("the best-day toast should show on the page still on Live: " + repr(seenA))
    if any("Day in the green" in x for x in seenA): bad("no winning-day words next to the best-day toast: " + repr(seenA))
    if pgA.evaluate("intentHas('best')"): bad("the intent is cleared once the toast has shown")
    if any("best day" in x for x in seenB): bad("the toast must be dropped on a page that left Live: " + repr(seenB))
    if pgB.evaluate("intentHas('best')"): bad("the intent is cleared when the toast is dropped")
    for pg in (pgA, pgB):
        if pg.errs: bad("page errors: " + repr(pg.errs))
    ctxA.close(); ctxB.close()
    br.close()
print("PROBLEMS" if problems else "ALL OK")
sys.exit(1 if problems else 0)
