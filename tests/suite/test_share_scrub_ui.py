# CHECK: group=page secs=45
"""Result share card and combo chart scrub (GitHub #1178, display only). The Sold sheet and a closed winning bet offer a share card: a 3x canvas PNG
with the percent return and the legs, never a balance or account amount; the stake line is off by default and only the stake can be added.
A loss or a flat close offers no card. The combo page's value chart can be scrubbed with a finger: the readout follows, one haptic tick per new point,
reduced motion leaves nothing animating. Phone size, dark and light; set CW_SHOTS to save screenshots."""

import sys, os, time, threading, json
exec(open("test_webapp_pw.py").read().split('sys.argv = ["combo_watcher.py", "--webapp"]')[0])
sys.argv = ["combo_watcher.py", "--webapp"]
import importlib.util
spec = importlib.util.spec_from_file_location("W", "wtest/combo_watcher.py")
W = importlib.util.module_from_spec(spec); spec.loader.exec_module(W)
threading.Thread(target=W.webapp_main, daemon=True).start(); __import__("upwait").wait_up()
B = "http://127.0.0.1:" + os.environ.get("CW_WEBAPP_PORT", "8766")
SHOTS = os.environ.get("CW_SHOTS", "")
from playwright.sync_api import sync_playwright

TC, TS = "KXMVENFLMULTIGAMEEXTENDED-S2026CLOSED1", "KXNCAAMBTOTAL-26NOV21DUKEUNC-157"
CLOSED = {
    TC: {"found": True, "t": TC, "kind": "combo", "label": "Combo 5", "status": "cashed", "cost": 2.19, "back": 3.61, "pl": 1.42, "pl_pct": 64.84, "stamp": "SOLD EARLY", "sports": ["nba"], "chance": 0.72, "pays": 40.0,
         "closed": "Sun Nov 22, 3:12 PM", "why": "Cashed out automatically: took the profit",
         "picks": [{"name": "Lakers", "res": "yes", "t": "a"}, {"name": "not Celtics", "res": None, "t": "b"}],
         "attempts": [{"when": "2026-11-22 15:11", "result": "held", "why": "smart", "note": "Buyer backed out", "offer": 3.5,
                       "tries": [{"offer": 3.5, "quote": "cancelled", "error": "buyer backed out"}]},
                      {"when": "2026-11-22 15:12", "result": "sold", "why": "smart", "note": "✅ Combo 5 cashed out for about $3.61: +$1.42 profit (paid $2.19).", "offer": 3.61, "tries": []},
                      {"when": "2026-11-22 15:13", "result": "double failed", "why": "chooser double down", "note": "refused", "tries": []},
                      {"when": "2026-11-22 15:14", "result": "skipped", "why": "chooser cut", "note": "no offer", "tries": []}],
         "chart": {"offers": [{"ts": 1 + i * 600, "p": .3, "hold": 2.0 + i * .1, "offer": 2.0 + i * .12, "real_offer": None, "verdict": "hold"} for i in range(8)], "ticks": {}}},
    TS: {"found": True, "t": TS, "kind": "single", "label": "Over 157.5 points", "game": "Duke at North Carolina: Total Points", "status": "lost",
         "cost": 9.6, "back": 0.0, "pl": -9.6, "pl_pct": -100.0, "stamp": "LOST", "sports": ["ncaamb"], "pays": 16, "closed": "", "why": "Settled: a pick lost", "picks": [{"name": "Over 157.5 points", "res": "no", "t": TS}],
         "attempts": [], "chart": {"offers": [], "ticks": {}}}}
LIVE = {"at": time.time(), "balance": 211.0, "combos": [], "today": {}, "singles": [], "auto_sell": True, "riding": 0, "staked": 0,
        "chance_one": 0, "best": 0, "cash_now": 0, "hold_value": 0, "locked": 0, "week_pl": 0.0, "games": [], "risk": None, "todo": [],
        "fresh": {"now": time.time(), "built": time.time() - 2, "scores": 3, "fast": True}}
RES = {"balance": 211.0, "settled": 1, "won": 0, "cashed": 1, "staked": 2.19, "returned": 3.61, "pl": 1.42, "roi": .6, "best": 1.42, "weeks": [],
       "history": [{"t": TC, "status": "cashed", "cost": 2.19, "back": 3.61, "pl": 1.42, "pays": 40.0, "week": "2026-W47", "day": "2026-11-22",
                    "bought": "2026-11-21", "cashed": "2026-11-22", "picks": ["Lakers", "not Celtics"], "sports": ["nba"]}]}
LIVEC = {"combo": {"t": "KXLIVE-1", "label": "Lakers + Celtics", "group": "pending", "status": "open", "cost": 3.0, "pays": 10.0, "p": .4, "offer": 3.5, "offer_real": True,
                   "sports": ["nba"], "legs": [{"name": "Lakers to win", "res": None, "state": "pre", "starts": "7pm"}], "when": "Tonight", "why": "", "preview": ""},
         "history": {"offers": [{"ts": 1000 + i * 600, "hold": 2.0 + i * .2, "offer": 1.8 + i * .22, "real_offer": None} for i in range(12)], "ticks": {}}}
LIVE["combos"] = [LIVEC["combo"]]          # the link opens a combo only when Live lists it
fails = []


def check(name, cond):
    print(("PASS " if cond else "FAIL ") + name)
    if SHOTS:
        open(os.path.join(SHOTS, "share_scrub_log.txt"), "a").write(("PASS " if cond else "FAIL ") + name + "\n")
    if not cond:
        fails.append(name)


def until(pg, js, secs=12):
    end = time.time() + secs
    while time.time() < end:
        try:
            if pg.evaluate(js):
                return True
        except Exception:
            pass
        time.sleep(.15)
    return False


def closed_route(r):
    t = r.request.url.split("t=")[-1].split("&")[0]
    from urllib.parse import unquote
    d = CLOSED.get(unquote(t))
    if d:
        r.fulfill(status=200, content_type="application/json", body=json.dumps(d))
    else:
        r.continue_()          # the real server: an id found nowhere answers found:false


def page(br, scheme="dark"):
    p = br.new_page(viewport={"width": 390, "height": 844}, device_scale_factor=2, color_scheme=scheme)
    errs = []
    p.on("pageerror", lambda e: errs.append(str(e)))
    p.route("**/app/api/live*", lambda r: r.fulfill(status=200, content_type="application/json", body=json.dumps(LIVE)))
    p.route("**/app/api/results*", lambda r: r.fulfill(status=200, content_type="application/json", body=json.dumps(RES)))
    p.route("**/app/api/closed*", closed_route)
    p.route("**/app/api/combo*", lambda r: r.fulfill(status=200, content_type="application/json", body=json.dumps(LIVEC)))
    return p, errs


SHEET = "document.querySelector('#sheet').innerText"
SPY = """window.__fill=[];window.__vib=[];navigator.vibrate=p=>{window.__vib.push(JSON.stringify(p));return true;};
(()=>{const f=CanvasRenderingContext2D.prototype.fillText;CanvasRenderingContext2D.prototype.fillText=function(t){window.__fill.push(String(t));return f.apply(this,arguments);};})();"""
OFF = [{"ts": 1000 + i * 600, "hold": 2.0 + i * .2, "offer": 1.8 + i * .22, "real_offer": None} for i in range(12)]
with sync_playwright() as pw:
    br = pw.chromium.launch()
    for scheme in ("dark", "light"):
        p, errs = page(br, scheme)
        p.add_init_script(SPY)
        p.goto(B + "/app"); until(p, "typeof soldSheet==='function'&&typeof shcOpen==='function'", 20)
        # a profit sale offers the card; a loss or a flat close does not
        p.evaluate("soldSheet({label:'Chiefs + Bills',back:3.61,cost:2.19,legs:['Chiefs to win','Bills to win','Over 45.5 points']})")
        check(f"{scheme}: a profitable sale offers Share this", until(p, "!!document.querySelector('#sheet .sharebtn')", 5))
        check(f"{scheme}: Share this and Nice are both there, Nice first", p.evaluate("(()=>{const b=[...document.querySelectorAll('#sheet button')].map(x=>x.textContent.trim());return b.indexOf('Nice')>=0&&b.indexOf('Share this')>b.indexOf('Nice')})()"))
        if SHOTS:
            p.wait_for_timeout(1500); p.screenshot(path=os.path.join(SHOTS, f"after_sold_{scheme}.png"))
        p.evaluate("document.querySelector('#sheet .sharebtn').click()")
        check(f"{scheme}: the share sheet shows a PNG preview", until(p, "(document.querySelector('#shcimg')||{}).src&&document.querySelector('#shcimg').src.startsWith('data:image/png')", 5))
        check(f"{scheme}: the card is drawn at 3x (1080x1440)", p.evaluate("S.shc.cv.width===1080&&S.shc.cv.height===1440"))
        check(f"{scheme}: the stake switch is off by default", p.evaluate("document.querySelector('#shcstake').checked===false"))
        txt = p.evaluate("__fill.join('|')")
        check(f"{scheme}: the card shows the percent and the legs", "+65%" in txt and "Chiefs to win" in txt and "Over 45.5 points" in txt and "WON" not in txt.split("|")[0] and "SOLD" in txt)
        check(f"{scheme}: no dollar amount is on the card while the stake is off", "$" not in txt and "3.61" not in txt and "211" not in txt)
        before = p.evaluate("document.querySelector('#shcimg').src.length")
        p.evaluate("S.shc.stake=false;__fill.length=0;document.querySelector('#shcstake').click()")
        until(p, "S.shc.stake===true", 3); p.wait_for_timeout(200)
        txt2 = p.evaluate("__fill.join('|')")
        check(f"{scheme}: turning the stake on adds only 'Staked $2.19'", [t for t in txt2.split("|") if "$" in t] == ["Staked $2.19"] and "3.61" not in txt2)
        check(f"{scheme}: no sideways scroll on the share sheet", not p.evaluate("document.documentElement.scrollWidth>innerWidth+1"))
        if SHOTS:
            p.wait_for_timeout(600); p.screenshot(path=os.path.join(SHOTS, f"share_sheet_{scheme}.png"))
            p.evaluate("(()=>{const a=document.createElement('a');a.id='dl';a.href=S.shc.cv.toDataURL('image/png');})()")
            import base64
            open(os.path.join(SHOTS, f"share_card_{scheme}.png"), "wb").write(base64.b64decode(p.evaluate("S.shc.cv.toDataURL('image/png')").split(",", 1)[1]))
        check(f"{scheme}: no JS errors (share)", not errs)
        # not a brag card: loss and flat
        p.evaluate("closeModal()")
        p.evaluate("soldSheet({label:'Chiefs',back:1.5,cost:2.19})"); p.wait_for_timeout(200)
        check(f"{scheme}: a loss offers no share card", not p.evaluate("!!document.querySelector('#sheet .sharebtn')"))
        check(f"{scheme}: marks skip not/over words; a Combo N label alone offers no card", p.evaluate("shcMark('not Celtics').txt==='CEL'&&shcMark('Over 45.5 points').txt==='O/U'&&shcMark('Chiefs to win').txt==='CHI'&&shcModel({label:'Combo 5',back:3,cost:2})===null"))
        check(f"{scheme}: the model refuses loss, flat and unknown stake", p.evaluate("shcModel({back:1,cost:2})===null&&shcModel({back:2,cost:2})===null&&shcModel({back:3,cost:0})===null&&shcModel({back:3})===null"))
        p.close()
        # a closed winning bet
        p, errs = page(br, scheme)
        p.add_init_script(SPY)
        p.goto(B + "/app#c=" + TC)
        check(f"{scheme}: a closed win offers Share this result", until(p, f"document.querySelector('#modal.on')&&{SHEET}.includes('Share this result')", 15))
        if SHOTS:
            p.wait_for_timeout(1000); p.screenshot(path=os.path.join(SHOTS, f"after_closed_{scheme}.png"))
        # share, then Done: the saved page is only HTML, so the chart scrub, the page id and the push layout must be put back
        until(p, "document.querySelector('#sheet .scrub.vcs')", 8)
        check(f"{scheme}: the closed bet's value chart is scrubbable", p.evaluate("!!document.querySelector('#sheet .scrub.vcs')"))
        p.evaluate("shcOpen()"); until(p, "document.querySelector('#shcimg')", 5)
        p.evaluate("shcDone()"); until(p, "document.querySelector('#sheet .scrub.vcs')", 5)
        check(f"{scheme}: Done puts back the page id and the push layout", p.evaluate(f"S.comboOpen==={json.dumps(TC)}&&document.querySelector('#modal').classList.contains('push')&&document.body.classList.contains('pushed')"))
        p.evaluate("(()=>{const e=document.querySelector('#sheet .scrub.vcs'),r=e.getBoundingClientRect();e.dispatchEvent(new PointerEvent('pointerdown',{bubbles:true,clientX:r.left+r.width*.5,clientY:r.top+20,pointerId:9,pointerType:'touch',button:0}));})()")
        check(f"{scheme}: after Done the closed bet's chart can be dragged again", "Worth holding" in p.evaluate("document.querySelector('#sheet .vcread').textContent"))
        p.evaluate("document.querySelector('#sheet .scrub.vcs').dispatchEvent(new PointerEvent('pointerup',{bubbles:true,pointerId:9,pointerType:'touch',button:0}))")
        p.evaluate("(()=>{const e=document.querySelector('#sheet .scrub.vcs');e.dispatchEvent(new KeyboardEvent('keydown',{key:'ArrowLeft',bubbles:true}));})()")
        check(f"{scheme}: after Done the arrow keys read a point", "Worth holding" in p.evaluate("document.querySelector('#sheet .vcread').textContent"))
        p.close()
        # the real path: a live combo opened by link draws the chart with the scrub wired
        p, errs = page(br, scheme)
        p.goto(B + "/app#c=KXLIVE-1")
        ok = until(p, "document.querySelector('#sheet .scrub.vcs')", 15)
        check(f"{scheme}: a live combo page has the scrubbable chart", ok)
        if ok:
            p.evaluate("(()=>{const e=document.querySelector('#sheet .scrub.vcs'),r=e.getBoundingClientRect();e.dispatchEvent(new PointerEvent('pointerdown',{bubbles:true,clientX:r.left+r.width*.6,clientY:r.top+20,pointerId:5,pointerType:'touch',button:0}));})()")
            check(f"{scheme}: touching the live combo chart fills the readout", "Worth holding" in p.evaluate("document.querySelector('#sheet .vcread').textContent"))
            p.evaluate("document.querySelector('#sheet .scrub.vcs').dispatchEvent(new PointerEvent('pointerup',{bubbles:true,pointerId:5,pointerType:'touch',button:0}))")
        check(f"{scheme}: no JS errors (live combo)", not errs)
        p.close()
        # the chart scrub
        p, errs = page(br, scheme)
        p.add_init_script(SPY)
        p.goto(B + "/app"); until(p, "typeof valueChart==='function'", 20)
        p.evaluate("modal('<div class=\"chartbox\">'+valueChart(" + json.dumps(OFF) + ",3,10)+'</div>');wireScrubs($('#sheet'))")
        idle = p.evaluate("document.querySelector('.vcread').textContent")
        check(f"{scheme}: the readout says how to scrub when idle", "Drag" in idle)
        box = p.evaluate("(()=>{const r=document.querySelector('.scrub.vcs').getBoundingClientRect();return [r.left,r.top,r.width,r.height]})()")
        def at(f): return box[0] + box[2] * f
        ev = lambda t, x: p.evaluate("(([t,x,y])=>document.querySelector('.scrub.vcs').dispatchEvent(new PointerEvent(t,{bubbles:true,clientX:x,clientY:y,pointerId:7,pointerType:'touch',button:0})))(%s)" % json.dumps([t, x, box[1] + 40]))
        p.evaluate("__vib.length=0;S.hapAt=0")
        ev("pointerdown", at(.3)); r1 = p.evaluate("document.querySelector('.vcread').textContent")
        check(f"{scheme}: touching the chart reads that point", "Worth holding" in r1 and "Offer" in r1 and p.evaluate("document.querySelector('.scrub.vcs').classList.contains('on')&&S.scrub===true"))
        p.evaluate("S.hapAt=0"); ev("pointermove", at(.8)); r2 = p.evaluate("document.querySelector('.vcread').textContent")
        check(f"{scheme}: the readout follows the finger", r1 != r2)
        check(f"{scheme}: each new point ticks a haptic", p.evaluate("__vib.length")>=2)
        if SHOTS:
            p.wait_for_timeout(300); p.screenshot(path=os.path.join(SHOTS, f"scrub_{scheme}.png"))
        ev("pointerup", at(.8))
        check(f"{scheme}: lifting the finger puts the idle line back and releases the page", p.evaluate("document.querySelector('.vcread').textContent")==idle and p.evaluate("S.scrub===false"))
        check(f"{scheme}: the reading box is silent for a finger", p.evaluate("document.querySelector('.vcread').getAttribute('aria-live')")=="off")
        p.evaluate("vcLive=vcLive;document.querySelector('.scrub.vcs').matches=function(q){return q===':focus-visible'||Element.prototype.matches.call(this,q);};vcLive(document.querySelector('.scrub.vcs'),true)")
        check(f"{scheme}: keyboard focus makes the reading box polite", p.evaluate("document.querySelector('.vcread').getAttribute('aria-live')")=="polite")
        p.evaluate("vcLive(document.querySelector('.scrub.vcs'),false)")
        check(f"{scheme}: leaving the chart makes it silent again", p.evaluate("document.querySelector('.vcread').getAttribute('aria-live')")=="off")
        check(f"{scheme}: no JS errors (scrub)", not errs)
        p.close()
    # reduced motion: nothing animates on the scrub or the share sheet
    ctx = br.new_context(viewport={"width": 390, "height": 844}, has_touch=True, reduced_motion="reduce")
    p = ctx.new_page(); errs = []; p.on("pageerror", lambda e: errs.append(str(e)))
    p.route("**/app/api/live*", lambda r: r.fulfill(status=200, content_type="application/json", body=json.dumps(LIVE)))
    p.goto(B + "/app"); until(p, "typeof shcOpen==='function'", 20)
    p.evaluate("modal('<div class=\"chartbox\">'+valueChart(" + json.dumps(OFF) + ",3,10)+'</div>');wireScrubs($('#sheet'))")
    p.evaluate("document.querySelector('.scrub.vcs').dispatchEvent(new PointerEvent('pointerdown',{bubbles:true,clientX:200,clientY:300,pointerId:3,pointerType:'touch',button:0}))")
    p.wait_for_timeout(300)
    check("reduced motion: nothing animates on the scrub", not p.evaluate("document.getAnimations().filter(a=>a.playState==='running'&&a.effect&&a.effect.target&&a.effect.target.closest&&a.effect.target.closest('.scrub')).length"))
    p.evaluate("S.shcSrc={kind:'won',label:'A + B',back:3,cost:2};shcOpen()"); p.wait_for_timeout(300)
    check("reduced motion: the share preview does not animate", not p.evaluate("document.getAnimations().filter(a=>a.playState==='running'&&a.effect&&a.effect.target&&a.effect.target.closest&&a.effect.target.closest('.shc')).length"))
    check("reduced motion: no JS errors", not errs)
    ctx.close()
    br.close()
print("PROBLEMS" if fails else "ALL OK", len(fails))
sys.exit(1 if fails else 0)
