# CHECK: group=page secs=60
"""Delight pass (watcher/spa/delight.js, delight.css, #195 #213 #246 #456): the no-motion test mode (?nomo=1), tab switches under 150 ms with a
skeleton instead of a blank screen, the winning-day moment (once, only between two consecutive real fetches), the new-autopilot-lesson toast
(silent on first sight), the hero count-up (once per figure per page load, never on a refresh), a visible pressed state on every tap target,
and a button that keeps its width while it works. Scripted answers only: nothing is priced or bought. SHOTS dir (if set) gets phone
screenshots. Prints PROBLEMS on any failure."""
import sys, os, time, threading, json
exec(open("test_webapp_pw.py").read().split('sys.argv = ["combo_watcher.py", "--webapp"]')[0])
sys.argv = ["combo_watcher.py", "--webapp"]
import importlib.util
spec = importlib.util.spec_from_file_location("W", "wtest/combo_watcher.py")
W = importlib.util.module_from_spec(spec); spec.loader.exec_module(W)
threading.Thread(target=W.webapp_main, daemon=True).start(); __import__("upwait").wait_up()
B = "http://127.0.0.1:" + os.environ.get("CW_WEBAPP_PORT", "8766")
SHOTS = os.environ.get("SHOTS") or ""
problems = []
def bad(m): problems.append(m); print("PROBLEMS:", m)
from playwright.sync_api import sync_playwright
def leg(i, name):
    return {"ticker": f"KXNFLGAME-26NOV29T{i:02d}-T{i:02d}", "name": name, "opp": "Rival", "chance": .67, "live": .7, "res": None, "state": "live",
            "phase": "", "note": "", "short": "", "score": "", "sc": None, "src": "", "starts": "Sun 9:30 AM", "sport": "nfl", "side": "yes", "url": ""}
def combo(i, names, cost, pays, offer):
    return {"t": f"KXMVECOMBO{i}", "i": i, "label": " + ".join(names), "group": "pending", "kind": "waiting", "sports": ["nfl"], "p": .2, "pays": pays,
            "cost": cost, "back": 0, "live": True, "hold_value": cost, "won_some": False, "offer": offer, "offer_real": i % 2 == 0, "offer_live": offer,
            "fair_value": cost, "overpay": None, "offer_age": None, "verdict": "hold", "why": "", "threshold": None, "moment": None, "hedge": None,
            "nudge": None, "self": False, "own": False, "legs": [leg(i * 10 + k, n) for k, n in enumerate(names)]}
now = time.time(); t0 = int(now - 16 * 3600)
P = {"at": now, "balance": 211.0, "combos": [combo(1, ["Chiefs", "Bills"], 5.0, 40.0, 4.2)], "today": {"won": 0, "cashed": 0, "lost": 0, "back": 0, "cost": 0, "pl": 0},
     "singles": [], "auto_sell": True, "riding": 1, "staked": 5.0, "chance_one": .4, "best": 40.0, "cash_now": 4.2, "hold_value": 5.0, "locked": 0, "week_pl": 0.0,
     "games": [], "risk": None, "todo": [], "pnl": {"pts": [[t0 + i * 6000, v, 14] for i, v in enumerate([0, -.8, -1.9, -1.2, .6])], "t0": t0, "rough": None, "end": int(now)},
     "fresh": {"now": now, "built": now - 2, "scores": 3, "fast": True}}

def until(pg, js, secs=8):
    for _ in range(int(secs / .2)):
        try:
            if pg.evaluate(js): return True
        except Exception:
            pass
        time.sleep(.2)
    return False
def shot(pg, name):
    if SHOTS: pg.screenshot(path=os.path.join(SHOTS, name))
def fresh_ctx(br, url_q="", reduce=False):
    ctx = br.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, color_scheme="dark", has_touch=True, is_mobile=True,
                         reduced_motion="reduce" if reduce else "no-preference")
    pg = ctx.new_page(); pg.errs = []; pg.on("pageerror", lambda e: pg.errs.append(str(e)))
    pg.add_init_script("try{localStorage.setItem('cw_view','live')}catch(e){}")
    pg.route("**/app/api/live*", lambda r: r.fulfill(status=200, content_type="application/json", body=json.dumps(P)))
    pg.goto(B + "/app" + url_q); pg.wait_for_function("typeof window.load==='function'&&typeof S==='object'", timeout=30000)
    pg.evaluate("go('live')"); pg.wait_for_selector(".trow", timeout=20000)
    return ctx, pg

with sync_playwright() as pw:
    br = pw.chromium.launch()

    # ---- no-motion test mode
    ctx, pg = fresh_ctx(br, "?nomo=1")
    st = pg.evaluate("({c:document.documentElement.classList.contains('nomo'),m:matchMedia('(prefers-reduced-motion: reduce)').matches,a:getComputedStyle(document.querySelector('.trow')).animationName,t:getComputedStyle(document.querySelector('.trow')).transitionDuration})")
    if not (st["c"] and st["m"] and st["a"] == "none" and st["t"] in ("0s", "0s, 0s")): bad(f"?nomo=1 should still every animation: {st}")
    ctx.close()

    # ---- tab switch: under 150 ms, and a skeleton rather than a blank screen while a slow tab loads
    ctx, pg = fresh_ctx(br)
    d = pg.evaluate("({old:getComputedStyle(document.documentElement,'::view-transition-old(root)').animationDuration,nw:getComputedStyle(document.documentElement,'::view-transition-new(root)').animationDuration})")
    print("view transition:", d)
    for sel in ("main.enter", "main.sw-l", "main.sw-r"):
        ms = pg.evaluate("(s=>{const m=document.querySelector('main');m.classList.add(s.split('.')[1]);const v=getComputedStyle(m).animationDuration;m.classList.remove(s.split('.')[1]);return parseFloat(v)*(v.endsWith('ms')?1:1000)})(%r)" % sel)
        if ms > 150: bad(f"{sel} should be 150 ms or less, got {ms}")
    pg.route("**/app/api/results*", lambda r: (time.sleep(1.2), r.fulfill(status=200, content_type="application/json", body="{}")))
    t = time.time(); pg.evaluate("go('results')")
    got = until(pg, "document.querySelector('main').innerHTML.length>40", 1)
    print("results tab first paint:", round((time.time() - t) * 1000), "ms", got)
    if not got: bad("a slow tab should show a skeleton straight away, not a blank screen")
    shot(pg, "delight_tab_skeleton.png")
    pg.unroute("**/app/api/results*")
    pg.evaluate("go('live')"); until(pg, "!!document.querySelector('.trow')", 10)

    # ---- winning day: a second real fetch that crosses into profit, once
    pg.evaluate("localStorage.removeItem('cw_dayup')")
    pg.evaluate("S.live.today=Object.assign({},S.live.today,{won:0,cashed:0,lost:0,pl:0});load('live')"); time.sleep(.8)
    if "Day in the green" in (pg.evaluate("document.querySelector('#toast.on')?document.querySelector('#toast').textContent:''") or ""): bad("no moment without a crossing")
    P["today"] = {"won": 1, "cashed": 1, "lost": 0, "back": 9.0, "cost": 6.5, "pl": 2.5}
    pg.evaluate("load('live')")
    if not until(pg, "document.querySelector('#toast').textContent.includes('Day in the green')", 6): bad("a winning day should say so")
    else: print("day toast:", pg.evaluate("document.querySelector('#toast').textContent"))
    glow = until(pg, "!!document.querySelector('.kpis.hero.dlglow')", 3)
    if not glow: bad("the hero should glow for a winning day")
    shot(pg, "delight_day_in_the_green.png")
    pg.evaluate("toastHide()"); time.sleep(.4)
    P["today"]["pl"] = -1.0; pg.evaluate("load('live')"); time.sleep(.6)
    P["today"]["pl"] = 3.0; pg.evaluate("load('live')"); time.sleep(.8)
    if "Day in the green" in (pg.evaluate("document.querySelector('#toast.on')?document.querySelector('#toast').textContent:''") or ""): bad("a winning day should say so only once a day")
    if pg.evaluate("localStorage.getItem('cw_dayup')") is None: bad("the day should be remembered")

    # ---- new autopilot lesson: silent first, then one toast with the dollars behind it
    pg.evaluate("localStorage.removeItem('cw_fa_seen');toastHide()"); time.sleep(.4)
    pg.evaluate("faCard({on:false,lessons:{log:['Skip late NBA totals'],log_notes:['It saved $3.20 last week.']}},false)"); time.sleep(.5)
    if "learned" in (pg.evaluate("document.querySelector('#toast.on')?document.querySelector('#toast').textContent:''") or ""): bad("first sight of the lessons must be silent")
    pg.evaluate("faCard({on:false,lessons:{log:['Trim stakes on back-to-backs','Skip late NBA totals'],log_notes:['It saved $4.10 over 9 bets.','It saved $3.20 last week.']}},false)")
    if not until(pg, "document.querySelector('#toast').textContent.includes('Full auto learned something: Trim stakes on back-to-backs — It saved $4.10')", 3): bad("a new lesson should toast with its dollars")
    shot(pg, "delight_lesson_toast.png")
    pg.evaluate("toastHide()"); time.sleep(.4)
    pg.evaluate("faCard({on:false,lessons:{log:['Trim stakes on back-to-backs','Skip late NBA totals'],log_notes:[]}},false)"); time.sleep(.5)
    if "learned" in (pg.evaluate("document.querySelector('#toast.on')?document.querySelector('#toast').textContent:''") or ""): bad("a lesson should toast once")

    # ---- (#795) plain words on the full-auto card, the health "(and N more)" back on screen, and "Pause this" matching the rest
    h = pg.evaluate("""(()=>{const v={on:true,ok:true,open:0,max_open:5,spent:0,cap:20,free:50,bank:100,loss_today:0,day_loss:10,streak:0,streak_limit:3,blockers:[],gate_ready:false,limits:{cap:20,max_open:5,streak:3,day_loss:10},
      learning:{ok:false,n:3,line:'Exit tuner has not written. (and 2 more)',issues:['Exit tuner has not written.','Kalshi read failing.','No settled bets.']},
      lessons:{switch:true,log:[],recs:[{rec:'bar',name:'Combo bars',state:'on',n:5,min:30}],frozen:['bar'],clv:{text:'Price check: NFL +1.0% on 40 buys.',lines:[]},timing:{text:'Timing note.'}}};
      const d=document.createElement('div');d.innerHTML=faCard(v,true);return {t:d.textContent,hl:(d.querySelector('#fa_health_line')||{}).textContent||'',more:!!d.querySelector('#fa_health_more'),
        moreDet:[...d.querySelectorAll('details.fafmore')].map(x=>x.open),clvIn:[...d.querySelectorAll('details.fafmore')].some(x=>x.textContent.includes('Price check')),btn:(d.querySelector('button[data-rec]')||{}).textContent}})()""")
    for bad_word in ("CLV", "paper test", "paper gate", "Closing-line", "Learning health", "freeze", "frozen"):
        if bad_word in h["t"]: bad(f"the full-auto card still says {bad_word!r}")
    if h["hl"].count("(and 2 more)") != 1: bad("the health line should show '(and 2 more)' once: " + h["hl"])
    if not h["more"]: bad("the health row should let the other problems be opened")
    if not h["clvIn"] or any(h["moreDet"]): bad("the price check and timing notes belong behind a closed 'More detail' expander")
    if h["btn"] != "Resume this": bad("a paused setting's button should say 'Resume this': " + str(h["btn"]))

    # ---- pressed state: every tap target changes visibly while a finger is down, and springs back
    res = pg.evaluate("""(()=>{const out=[];document.querySelectorAll('main button,main .trow,main .chip,.tabbar button').forEach((e,i)=>{if(i>40||!e.getBoundingClientRect().width)return;
      const t=tapEl(e);if(!t)return;e.dispatchEvent(new PointerEvent('pointerdown',{bubbles:true,button:0,pointerType:'touch'}));
      const tr=getComputedStyle(t).transform;if(!t.classList.contains('prs')||tr==='none')out.push(t.tagName+'.'+t.className+':'+tr);e.dispatchEvent(new PointerEvent('pointercancel',{bubbles:true}));});return out;})()""")
    if res: bad(f"these tap targets show no pressed state: {res[:5]}")
    pg.evaluate("document.querySelector('main .trow').dispatchEvent(new PointerEvent('pointerdown',{bubbles:true,button:0,pointerType:'touch'}))"); time.sleep(.2)
    shot(pg, "delight_pressed_row.png")
    pg.evaluate("document.querySelector('main .trow').dispatchEvent(new PointerEvent('pointercancel',{bubbles:true}))")
    P0 = dict(P); P["combos"] = []; P["riding"] = 0; P["staked"] = 0.0
    pg.evaluate("load('live')"); until(pg, "!!document.querySelector('main .empty')", 6); time.sleep(.5)
    shot(pg, "delight_empty_state.png")
    P.update(P0)
    ctx.close()

    # ---- hero count-up: only on the first fresh paint, never on a refresh, never in reduced motion
    ctx, pg = fresh_ctx(br)
    n0 = pg.evaluate("document.querySelector('.hv .big').dataset.v")
    pg.evaluate("load('live')"); time.sleep(.2)
    mid = pg.evaluate("document.querySelector('.hv .big').textContent")
    fin = pg.evaluate("'$'+(+document.querySelector('.hv .big').dataset.v).toFixed(2)")
    print("after refresh:", mid, "expected", fin)
    if mid.replace(',', '') != fin: bad("a refresh must not re-roll the hero: " + mid)
    shot(pg, "delight_hero.png")
    ctx.close()
    ctx, pg = fresh_ctx(br, reduce=True)
    if pg.evaluate("document.querySelector('.hv .big').textContent.replace(/,/g,'')") != "$" + format(float(pg.evaluate("document.querySelector('.hv .big').dataset.v")), ".2f"): bad("reduced motion shows the final figure straight away")
    ctx.close()

    # ---- #456: a working button keeps its width
    ctx, pg = fresh_ctx(br)
    w = pg.evaluate("""(()=>{const b=document.createElement('button');b.className='btn';b.textContent='Approve';document.querySelector('main').appendChild(b);
      const w0=b.getBoundingClientRect().width;if(typeof fbPend==='function'){fbPend(b);}const w1=b.getBoundingClientRect().width;if(typeof fbIdle==='function')fbIdle(b);return [w0,w1];})()""")
    print("button width idle/working:", w)
    if abs(w[0] - w[1]) > 0.6: bad(f"a working button should keep its width: {w}")
    ctx.close()
    br.close()

print("PROBLEMS" if problems else "ALL OK")
sys.exit(1 if problems else 0)
