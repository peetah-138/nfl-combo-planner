# CHECK: group=page secs=60
"""Check Kalshi lock (#695 item 4, press.js): after Cash out or Place hedge ends on "Check Kalshi" (lost reply, may-or-may-not,
non-JSON/no check mark) that ticker cannot be sent again for 90 s, or until a fresh Live read shows the position changed.
A confirmed success or a plain refusal never starts the lock; another ticker is never locked; the request bodies stay
exactly {a:'go',t} / {a:'hedgego',t}. Also: the Sold label shows cents. Requests are held at the page's request layer."""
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
    return A
W.load_engine = load
threading.Thread(target=W.webapp_main, daemon=True).start(); __import__("upwait").wait_up()
B = "http://127.0.0.1:" + os.environ.get("CW_WEBAPP_PORT", "8766")
SHOTS = os.environ.get("SHOTS") or ""
from playwright.sync_api import sync_playwright
problems = []
def bad(m): problems.append(m); print("PROBLEM:", m)
def wait(pg, js, secs=8):
    for _ in range(int(secs / .1)):
        try:
            if pg.evaluate(js): return True
        except Exception:
            pass
        time.sleep(.1)
    return False
def shot(pg, name):
    if SHOTS: pg.screenshot(path=os.path.join(SHOTS, name))

WATCH = ("go", "hedgego", "singlebuy", "singlesell", "pot_move", "panel_restart", "panel_cancel", "ask", "buy")
HELD, SENT = [], []
def act(route):
    try: body = json.loads(route.request.post_data or "{}")
    except ValueError: body = {}
    if body.get("a") in WATCH:
        SENT.append(body); HELD.append(route); return        # held until this test answers it
    route.continue_()
def answer(obj=None, abort=False):
    if not wait_held(): bad("a request should have been sent"); return
    r = HELD.pop(0)
    if abort: r.abort()
    else: r.fulfill(status=200, content_type="application/json", body=json.dumps(obj))
PG = [None]
def nap(ms): PG[0].wait_for_timeout(ms)      # sync Playwright only runs route handlers while a Playwright call is in flight
def wait_held(n=1):
    for _ in range(100):
        if len(HELD) >= n: return True
        nap(100)
    return False
def hold_still(pg, n):
    """a second tap (or a third) while one is pending must send nothing more"""
    nap(500)
    if len(SENT) != n: bad(f"a tap while pending sent another request: {len(SENT)} sent, want {n}: {SENT}")
def ev(pg, js): return pg.evaluate(js)
def SHEETTAIL(): return PG[0].evaluate("document.querySelector('#sheet').outerHTML").split('class="row"')[-1]
def SR(): return PG[0].evaluate("document.getElementById('fbsr').textContent")
def modal_txt(pg): return ev(pg, "document.querySelector('#modal.on')?document.querySelector('#sheet').innerText:''")
def state(pg, sel):
    return ev(pg, f"""(()=>{{const b=document.querySelector({json.dumps(sel)});if(!b)return null;return {{txt:b.innerText.trim(),cls:b.className,dis:b.disabled,busy:b.getAttribute('aria-busy'),w:b.style.minWidth,ow:b.offsetWidth}};}})()""")


LIVE = "S.live={combos:[{t:'T1',label:'Test combo',offer:12.5,cost:10,p:.5,pays:20,group:'pending',offer_real:true,legs:[],sports:['nfl'],hedge:{name:'Colts',cost:3,locked:10,done:false}},{t:'T2',label:'Other combo',offer:5,cost:4,p:.5,pays:9,group:'pending',offer_real:true,legs:[],sports:['nfl'],hedge:{name:'Jets',cost:2,locked:6,done:false}}],singles:[]};"
def reset(pg):
    SENT.clear(); HELD.clear()
    ev(pg, "closeModal();S.fbChk={};S.fbFly={};1"); nap(300)
UNKNOWN = ({"ok": True, "msg": "⚠️ Test combo: Kalshi didn't answer clearly, so this may or may not have gone through."}, False)
with sync_playwright() as pw:
    br = pw.chromium.launch()
    ctx = br.new_context(viewport={"width": 390, "height": 844}, has_touch=True)
    pg = ctx.new_page(); PG[0] = pg; errs = []; pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.add_init_script("localStorage.clear();localStorage.setItem('cw_view','live')")
    pg.route("**/app/api/act", act)
    pg.goto(B + "/app")
    if not wait(pg, "typeof fbPend==='function'&&typeof fbChkOn==='function'&&!!S.live", 15): bad("the page didn't load"); sys.exit(1)
    ev(pg, "S.autoLoad=false;clearInterval(S.qT);1")
    HB = "#sheet button[onclick^='fbHedge']"
    SELL = ("Cash out", "sell('T1')", "sell('T2')", "#sellgo", "doSell('T1')", {"a": "go", "t": "T1"})
    HEDGE = ("Place hedge", "hedge('T1')", "hedge('T2')", HB, f"fbHedge(document.querySelector({json.dumps(HB)}))", {"a": "hedgego", "t": "T1"})
    def opened(sel): return wait(pg, f"!!document.querySelector({json.dumps(sel)})")
    def locked(): return ev(pg, "fbChkOn('T1')")
    for kind, open1, open2, sel, call, body in (SELL, HEDGE):
        for what, reply, abort in (("a may-or-may-not answer", UNKNOWN[0], False), ("a lost reply", None, True), ("a non-JSON/no-check-mark answer", {"ok": True, "msg": "Done."}, False), ("a That-didn't-work error", {"ok": False, "msg": "That didn't work: TimeoutError: slow"}, False)):
            reset(pg); ev(pg, LIVE + open1 + ";1")
            if not opened(sel): bad(f"{kind}/{what}: sheet didn't open"); continue
            ev(pg, call + ";1"); wait_held(1); answer(reply, abort)
            if not wait(pg, "/Check Kalshi/.test(document.querySelector('#sheet')?document.querySelector('#sheet').innerText:'')", 6): bad(f"{kind}/{what}: should end on Check Kalshi")
            if SENT != [body]: bad(f"{kind}/{what}: body changed: {SENT}")
            if not locked(): bad(f"{kind}/{what}: the ticker should be locked after Check Kalshi")
            ev(pg, "closeModal();1"); nap(300)
            # the lock blocks both Cash out and Place hedge for T1 (either request could double-submit), sends nothing, and says why
            for o in ("sell('T1')", "hedge('T1')"):
                ev(pg, LIVE + o + ";1"); nap(400)
                if "Check Kalshi" not in modal_txt(pg) or ev(pg, "!!document.querySelector('#sellgo')||!!document.querySelector(%s)" % json.dumps(HB)): bad(f"{kind}/{what}: {o} must show the Check Kalshi state, not a sheet: {modal_txt(pg)!r}")
                ev(pg, "closeModal();1"); nap(250)
            ev(pg, "fbSell('T1');fbHedge({dataset:{t:'T1'}});1"); hold_still(pg, 1)
            # never another ticker
            ev(pg, LIVE + open2 + ";1")
            if not opened(sel.replace("T1", "T2")): bad(f"{kind}/{what}: T2 must stay open for business: {modal_txt(pg)!r}")
            ev(pg, "closeModal();1"); nap(250)
        # unlock by time: 90 s
        reset(pg); ev(pg, LIVE + open1 + ";1"); opened(sel); ev(pg, call + ";1"); wait_held(1); answer(*UNKNOWN)
        wait(pg, "fbChkOn('T1')", 6); nap(700); ev(pg, "closeModal();1")
        ev(pg, "S.fbChk.T1.at=Date.now()-89000;1")
        if not locked(): bad(f"{kind}: still locked at 89 s")
        ev(pg, "S.fbChk.T1.at=Date.now()-90001;1")
        if locked(): bad(f"{kind}: should unlock after 90 s")
        ev(pg, LIVE + open1 + ";1")
        if not opened(sel): bad(f"{kind}: sheet should open again after 90 s")
        # unlock by a fresh read that shows the position changed; a non-fresh or unchanged read keeps it
        reset(pg); ev(pg, LIVE + open1 + ";1"); opened(sel); ev(pg, call + ";1"); wait_held(1); answer(*UNKNOWN)
        wait(pg, "fbChkOn('T1')", 6); nap(700); ev(pg, "closeModal();1")
        ev(pg, LIVE + "fbChkSweep();1")
        if not locked(): bad(f"{kind}: an unchanged position must stay locked")
        ev(pg, LIVE + "S.live.combos[0].hedge.done=true;S.live.combos[0].cost=13;fbChkSweep();1")
        if locked(): bad(f"{kind}: a changed position should unlock")
        reset(pg); ev(pg, LIVE + open1 + ";1"); opened(sel); ev(pg, call + ";1"); wait_held(1); answer(*UNKNOWN)
        wait(pg, "fbChkOn('T1')", 6); nap(600); ev(pg, LIVE + "closeModal();S.live.combos=S.live.combos.filter(c=>c.t!=='T1');fbChkSweep();1")
        if not locked(): bad(f"{kind}: a combo missing from a read must NOT unlock (fail closed)")
        ev(pg, "S.fbChk.T1.at=Date.now()-90001;1")
        if locked(): bad(f"{kind}: a gone position still expires at 90 s")
        # a confirmed success and a plain refusal never start the lock
        for what, reply in (("a confirmed success", {"ok": True, "msg": "✅ Done Test combo for $12.50.", "offer": 12.5}), ("a refusal", {"ok": True, "msg": "Test combo: that offer expired."}), ("a busy/restarting refusal", {"ok": False, "busy": True, "msg": "The Mac is restarting. Nothing was done; try again in a moment."}), ("an updating refusal", {"ok": False, "busy": True, "msg": "The app is busy updating. Nothing was done; try again in a moment."}), ("nothing to hedge", {"ok": True, "msg": "Nothing to hedge on this combo now."})):
            reset(pg); ev(pg, LIVE + open1 + ";1"); opened(sel); ev(pg, call + ";1"); wait_held(1); answer(reply); nap(900)
            if locked(): bad(f"{kind}: {what} must not start the lock")
    # the load('live', true) wiring in common.js unlocks on a changed position (not just a direct fbChkSweep call), and a non-fresh load never does
    def live_body(cost):
        c = {"t": "T1", "label": "Test combo", "offer": 12.5, "cost": cost, "p": .5, "pays": 20, "group": "pending", "legs": [], "sports": ["nfl"], "hedge": {"name": "Colts", "cost": 3, "locked": 10, "done": False}}
        return json.dumps({"combos": [c], "singles": [], "fresh": {}})
    NEW = [live_body(10)]
    pg.route("**/app/api/live*", lambda r: r.fulfill(status=200, content_type="application/json", body=NEW[0]))
    reset(pg); ev(pg, LIVE + "sell('T1');1"); opened("#sellgo"); ev(pg, "doSell('T1');1"); wait_held(1); answer(*UNKNOWN)
    wait(pg, "fbChkOn('T1')", 6); nap(900)
    if not locked(): bad("a fresh Live read of an unchanged position must keep the lock")
    NEW[0] = live_body(13)
    ev(pg, "load('live',false);1"); nap(900)
    if not locked(): bad("a NON-fresh Live load must not unlock")
    ev(pg, "load('live',true);1")
    if not wait(pg, "!fbChkOn('T1')", 6): bad("load('live', true) showing a changed position should unlock the ticker")
    # Sold label shows cents
    reset(pg); ev(pg, LIVE + "sell('T1');1"); opened("#sellgo"); ev(pg, "doSell('T1');1"); wait_held(1)
    answer({"ok": True, "msg": "✅ Cashed out Test combo for $12.50.", "offer": 12.5})
    if not wait(pg, "document.getElementById('fbsr').textContent.indexOf('Sold · $12.50')===0", 6): bad(f"Sold label should show cents: {SR()!r}")
    reset(pg); ev(pg, LIVE + "S.live.combos[0].offer=40;sell('T1');1"); opened("#sellgo"); ev(pg, "doSell('T1');1"); wait_held(1)
    answer({"ok": True, "msg": "✅ Cashed out.", "offer": 40})
    if not wait(pg, "document.getElementById('fbsr').textContent.indexOf('Sold · $40.00')===0", 6): bad(f"Sold label should show cents for whole dollars too: {SR()!r}")
    if errs: bad(f"JS errors: {errs}")
    ctx.close(); br.close()
if problems:
    print("PROBLEMS:", "; ".join(problems))
else:
    print("all good")
