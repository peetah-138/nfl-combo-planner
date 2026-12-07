# CHECK: group=page secs=45
"""(#192) The winning-day toast and the one toast slot: with a win / streak / Clean sheet toast holding the slot (celebHold) the winning-day toast waits
and shows afterwards, never replacing it; a win that came with the same fetch makes it wait too; with nothing holding it shows straight away; a hold
taken after it was queued still makes it wait. Static text, no count-up; reduced motion keeps the words (#194). Scripted answers only."""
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
now = time.time()
P = {"at": now, "balance": 211.0, "combos": [], "today": {"won": 0, "cashed": 0, "lost": 0, "back": 0, "cost": 0, "pl": 0}, "singles": [], "auto_sell": True,
     "riding": 0, "staked": 0, "chance_one": 0, "best": 0, "cash_now": 0, "hold_value": 0, "locked": 0, "week_pl": 0.0, "games": [], "risk": None, "todo": [],
     "pnl": {"pts": [], "t0": int(now - 3600), "rough": None, "end": int(now)}, "fresh": {"now": now, "built": now - 2, "scores": 3, "fast": True}}
TXT = "document.querySelector('#toast.on')?document.querySelector('#toast').textContent:''"
def until(pg, js, secs=8):
    for _ in range(int(secs / .1)):
        try:
            if pg.evaluate(js): return True
        except Exception:
            pass
        time.sleep(.1)
    return False
def page(br, reduce=False):
    ctx = br.new_context(viewport={"width": 390, "height": 844}, color_scheme="dark", reduced_motion="reduce" if reduce else "no-preference")
    pg = ctx.new_page(); pg.errs = []; pg.on("pageerror", lambda e: pg.errs.append(str(e)))
    pg.add_init_script("try{localStorage.setItem('cw_view','live')}catch(e){}")
    pg.route("**/app/api/live*", lambda r: r.fulfill(status=200, content_type="application/json", body=json.dumps(P)))
    pg.goto(B + "/app"); pg.wait_for_function("typeof window.load==='function'&&typeof S==='object'&&typeof Delight==='object'", timeout=30000)
    pg.evaluate("go('live')"); time.sleep(.8)
    pg.evaluate("localStorage.removeItem('cw_dayup');toastHide();S.celebUntil=0;S.dayUntil=0")
    return ctx, pg
# a crossing from flat to profit between two consecutive pictures, as dayMoment sees it
CROSS = "(()=>{Delight.dayMoment({today:{pl:0}},{today:{pl:0,won:0,cashed:0,lost:0}},0);Delight.dayMoment({today:{pl:0,won:0}},{today:{pl:2.5,won:1,cashed:0,lost:0}},%s);})()"

with sync_playwright() as pw:
    br = pw.chromium.launch()
    # nothing holding the slot: it shows straight away, and holds the slot for a later score toast
    ctx, pg = page(br)
    pg.evaluate(CROSS % "0")
    if "Day in the green" not in (pg.evaluate(TXT) or ""): bad("with the slot free the winning-day toast shows straight away")
    if not 3000 < pg.evaluate("celebWait()") <= 5000: bad("the winning-day toast should hold the slot for its showing")
    ctx.close()
    # a streak / Clean sheet toast is holding the slot: the day toast waits, the first one stays on screen, then the day toast shows
    ctx, pg = page(br)
    pg.evaluate("celebHold(2500);toast('Streak toast',2500,'good')")
    pg.evaluate(CROSS % "0")
    time.sleep(1.2)
    if "Streak toast" not in (pg.evaluate(TXT) or ""): bad("the winning-day toast must not swallow the toast that holds the slot")
    if not until(pg, "document.querySelector('#toast.on')&&document.querySelector('#toast').textContent.includes('Day in the green')", 5): bad("the winning-day toast should show once the hold is over")
    ctx.close()
    # a win that came with this same fetch (a new w: key in momSeen): wait about one toast
    ctx, pg = page(br)
    pg.evaluate("toast('Chiefs + Bills won',5000,'good');S.momSeen=S.momSeen||{};Delight.dayMoment({today:{pl:0}},{today:{pl:0}},0);S.momSeen['w:KX1']=1;Delight.dayMoment({today:{pl:0,won:0}},{today:{pl:2.5,won:1,cashed:0,lost:0}},0)")
    time.sleep(1.5)
    if "won" not in (pg.evaluate(TXT) or ""): bad("a win toast from the same fetch must not be replaced by the winning-day toast")
    if not until(pg, "document.querySelector('#toast.on')&&document.querySelector('#toast').textContent.includes('Day in the green')", 8): bad("the winning-day toast should follow the win toast")
    ctx.close()
    # a hold taken after it was queued (a toast not yet shown) still makes it wait
    ctx, pg = page(br)
    pg.evaluate("celebHold(1500)")
    pg.evaluate(CROSS % "0")
    pg.evaluate("setTimeout(()=>{celebHold(8000);},700)")
    time.sleep(2.6)
    if "Day in the green" in (pg.evaluate(TXT) or ""): bad("a later hold should push the winning-day toast back again")
    if not until(pg, "document.querySelector('#toast.on')&&document.querySelector('#toast').textContent.includes('Day in the green')", 12): bad("the winning-day toast should still arrive")
    if not (pg.evaluate(TXT) or "").endswith("+$2.50 today"): bad("the words are fixed text, no counting")
    ctx.close()
    # (#192) a combo settles as a win over the live feed while the page is open: its first-win toast must survive the generic "X won" text and the winning-day
    # toast that the refetch triggers (they wait behind it), and the plain text must never replace it
    import copy
    pend = {"t": "KXT1", "label": "Chiefs + Bills", "group": "pending", "legs": [], "cost": 2.0, "pays": 4.5, "back": 0, "status": "pending"}
    P0 = copy.deepcopy(P); P0["combos"] = [pend]
    won = dict(pend, group="won", status="won")
    P1 = copy.deepcopy(P); P1["combos"] = [won]; P1["today"] = {"won": 1, "cashed": 0, "lost": 0, "back": 4.5, "cost": 2.0, "pl": 2.5}
    cur = {"p": P0}
    ctx, pg = page(br)
    pg.unroute("**/app/api/live*")
    pg.route("**/app/api/live*", lambda r: r.fulfill(status=200, content_type="application/json", body=json.dumps(cur["p"])))
    pg.evaluate("S.fwDay='';localStorage.removeItem('cw_dayup');load('live')"); time.sleep(1.0)
    if not pg.evaluate("(S.live&&S.live.combos||[]).some(c=>c.t==='KXT1')"): bad("scripted live picture should hold the pending combo")
    cur["p"] = P1
    pg.evaluate("toastHide();S.celebUntil=0;S.dayUntil=0;S.seen={};S.es.onmessage({data:JSON.stringify({kind:'settled',text:'Chiefs + Bills won',combo:'KXT1'})})")
    if "first win today" not in (pg.evaluate(TXT) or ""): bad("the first-win toast should show when the combo settles: " + (pg.evaluate(TXT) or ""))
    time.sleep(1.5)
    t = pg.evaluate(TXT) or ""
    if "first win today" not in t: bad("the first-win toast must survive 1.5 s, not be replaced by the plain text or Day in the green: " + t)
    if not until(pg, "document.querySelector('#toast.on')&&document.querySelector('#toast').textContent.includes('Day in the green')", 9): bad("the winning-day toast should still follow the win toast")
    if pg.errs: bad("page errors: " + str(pg.errs))
    ctx.close()
    # reduced motion (#194): the words stay, only the motion (confetti, glow) goes
    ctx, pg = page(br, reduce=True)
    pg.evaluate(CROSS % "0"); time.sleep(.8)
    if "Day in the green" not in (pg.evaluate(TXT) or ""): bad("reduced motion keeps the winning-day words")
    ctx.close()
    br.close()
print("PROBLEMS" if problems else "ALL OK")
sys.exit(1 if problems else 0)
