# CHECK: group=page secs=60
"""Spectacular pass (issue 172; watcher/spa/spectacular.js and .css, display only): the leg-progress strip on a many-leg combo (drawn from the
legs already on screen, moves nothing, ticks in on first sight, a segment springs when a leg lands, none for a two-leg combo), the live-score
pulse, the Sold sheet's lock-in rings and halo (a profit only, never a loss), tappable-card hover lift on a mouse, the vector app icon, and the
reduced-motion path (strip drawn, nothing animates). Dollar amounts never count up. Scripted answers only; nothing is priced or bought.
SHOTS dir (if set) gets phone screenshots. Prints PROBLEMS on any failure."""
import sys, os, time, threading, json, re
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
def leg(i, name, res=None, score=None):
    sc = {"me": score[0], "opp": score[1]} if score else None
    return {"ticker": f"KXNFLGAME-26NOV29T{i:03d}-T{i:03d}", "name": name, "opp": "Rival", "chance": .67, "live": .7, "res": res, "state": "live",
            "phase": "", "note": "", "short": "", "score": f"{score[0]}-{score[1]}" if score else "", "sc": sc, "src": "", "starts": "Sun 9:30 AM", "sport": "nfl",
            "side": "yes", "url": ""}
def combo(i, names, cost, pays, offer, wins=(), scores=None):
    legs = [leg(i * 100 + k, n, "yes" if k in wins else None, (scores or {}).get(k)) for k, n in enumerate(names)]
    return {"t": f"KXMVECOMBO{i}", "i": i, "label": " + ".join(names[:3]), "group": "pending", "kind": "waiting", "sports": ["nfl"], "p": .2, "pays": pays,
            "cost": cost, "back": 0, "live": True, "hold_value": cost, "won_some": bool(wins), "offer": offer, "offer_real": True, "offer_live": offer,
            "fair_value": cost, "overpay": None, "offer_age": None, "verdict": "hold", "why": "", "threshold": None, "moment": None, "hedge": None,
            "nudge": None, "self": False, "own": False, "legs": legs}
TEAMS = ["Chiefs", "Bills", "Eagles", "Lions", "Ravens", "Bengals", "Packers", "Texans", "Rams"]
now = time.time(); t0 = int(now - 16 * 3600)
def pic(wins=(), scores=None):
    return {"day_today": "2026-12-06", "at": time.time(), "balance": 0, "combos": [combo(1, TEAMS, 5.0, 400.0, 4.2, wins, scores), combo(2, ["Jets", "Giants"], 5.0, 20.0, 4.0)],
            "today": {"won": 0, "cashed": 0, "lost": 0, "back": 0, "cost": 0, "pl": 0}, "singles": [], "auto_sell": True, "riding": 2, "staked": 10.0,
            "chance_one": .4, "best": 400.0, "cash_now": 8.2, "hold_value": 10.0, "locked": 0, "week_pl": 0.0, "games": [], "risk": None, "todo": [],
            "pnl": {"pts": [[t0 + i * 6000, v, 14] for i, v in enumerate([0, -.8, -1.9, -1.2, .6])], "t0": t0, "rough": None, "end": int(time.time())},
            "fresh": {"now": time.time(), "built": time.time() - 2, "scores": 3, "fast": True}}
CUR = {"p": pic()}

def until(pg, js, secs=8):
    for _ in range(int(secs / .2)):
        try:
            if pg.evaluate(js): return True
        except Exception:
            pass
        time.sleep(.2)
    return False
def shot(pg, name):
    if SHOTS:
        pg.evaluate("(()=>{const r=document.querySelector('.trow[data-key^=\"c:\"]');if(r)r.scrollIntoView({block:'center'})})()"); time.sleep(.15)
        pg.screenshot(path=os.path.join(SHOTS, name))
def fresh_ctx(br, reduce=False, desktop=False):
    kw = dict(viewport={"width": 1100, "height": 800} if desktop else {"width": 390, "height": 844}, color_scheme="dark",
              reduced_motion="reduce" if reduce else "no-preference")
    if not desktop: kw.update(device_scale_factor=2, has_touch=True, is_mobile=True)
    ctx = br.new_context(**kw)
    pg = ctx.new_page(); pg.errs = []; pg.on("pageerror", lambda e: pg.errs.append(str(e).splitlines()[0]))
    pg.add_init_script("try{localStorage.setItem('cw_view','live')}catch(e){}")
    pg.route("**/app/api/live*", lambda r: r.fulfill(status=200, content_type="application/json", body=json.dumps(dict(CUR["p"], at=time.time(), fresh={"now": time.time(), "built": time.time() - 2, "scores": 3, "fast": True}))))
    pg.goto(B + "/app"); pg.wait_for_function("typeof window.load==='function'&&typeof S==='object'", timeout=30000)
    pg.evaluate("go('live')"); pg.wait_for_selector(".trow", timeout=20000)
    return ctx, pg
PROBE = """(()=>{const rows=[...document.querySelectorAll('.trow[data-key^="c:"]')];
 const info=r=>{const p=r.querySelector(':scope>.spx-prog');return {n:p?p.children.length:0,won:p?p.querySelectorAll('.s.won').length:0,rev:!!(p&&p.classList.contains('rev')),
   hit:p?p.querySelectorAll('.s.hit').length:0,pos:p?getComputedStyle(p).position:'',h:Math.round(r.getBoundingClientRect().height),
   pe:p?getComputedStyle(p).pointerEvents:'',aria:p?p.getAttribute('aria-hidden'):'',pulse:r.querySelectorAll('.leg.spxp').length}};
 return rows.map(info);})()"""

with sync_playwright() as pw:
    br = pw.chromium.launch()
    # ---- motion allowed: the strip ticks in on first sight, a landed leg springs, a changed score pulses ----
    CUR["p"] = pic(scores={0: (10, 7)})
    ctx, pg = fresh_ctx(br)
    if not until(pg, "document.querySelectorAll('.spx-prog.rev').length>0", 8): bad("the many-leg combo should get a progress strip that ticks in")
    a = pg.evaluate(PROBE)
    big, small = a[0], a[1]
    if big["n"] != 9: bad(f"one segment per leg for the nine-leg combo ({big})")
    if small["n"] != 0: bad(f"no strip for a two-leg combo ({small})")
    if not big["rev"]: bad(f"first sight should tick the segments in ({big})")
    if big["pos"] != "absolute" or big["pe"] != "none" or big["aria"] != "true": bad(f"the strip must be absolute, inert and hidden from readers ({big})")
    # it moves nothing: the row is the same height with the strip taken out
    h_with = pg.evaluate("document.querySelector('.trow[data-key^=\"c:\"]').getBoundingClientRect().height")
    h_without = pg.evaluate("(()=>{const r=document.querySelector('.trow[data-key^=\"c:\"]'),p=r.querySelector(':scope>.spx-prog');p.style.display='none';const h=r.getBoundingClientRect().height;p.style.display='';return h})()")
    if abs(h_with - h_without) > .5: bad(f"the strip must not change the row height ({h_with} vs {h_without})")
    shot(pg, "spectacular_strip_390.png")
    # a leg lands (state change) and a score moves: one segment springs and the chip pulses; the strip does not tick in again
    time.sleep(1.6)   # let the tick-in finish
    CUR["p"] = pic(wins=(0, 1), scores={2: (14, 7)})
    pg.evaluate("load('live')")
    if not until(pg, "document.querySelectorAll('.spx-prog .s.hit').length===2", 6): bad("two landed legs should spring two segments")
    b = pg.evaluate(PROBE)[0]
    if b["won"] != 2 or b["n"] != 9: bad(f"two of nine segments should read won ({b})")
    if b["rev"]: bad("a refresh must not tick the strip in again")
    shot(pg, "spectacular_hit_390.png")
    CUR["p"] = pic(wins=(0, 1), scores={2: (21, 7)})
    pg.evaluate("load('live')")
    if not until(pg, "document.querySelectorAll('.leg.spxp').length>=1", 6): bad("a changed score should pulse its chip once")
    time.sleep(1.2)
    if pg.evaluate("document.querySelectorAll('.leg.spxp').length") != 0: bad("the score pulse should clear itself")
    # the pulse is a ring: transform and opacity only
    kf = pg.evaluate("""(()=>{const out=[];for(const s of document.styleSheets){let rs;try{rs=s.cssRules}catch(e){continue}for(const r of rs){if(r.type===7&&/^spx/.test(r.name)){for(const k of r.cssRules){for(const p of k.style){out.push(r.name+':'+p)}}}}}return out})()""")
    if not kf or any(not re.search(r":(transform|opacity)$", x) for x in kf): bad(f"spectacular keyframes may animate transform and opacity only ({kf})")
    # no dollar count-up anywhere on the page from these effects
    if pg.evaluate("document.querySelectorAll('.mcnt').length") != 0: bad("no dollar amount may count up")
    if pg.errs: bad(f"page errors: {pg.errs[:2]}")
    # ---- the Sold sheet: a profit gets the rings and halo, a loss and a flat close get none ----
    pg.evaluate("soldSheet({label:'Chiefs + Bills',back:9.0,cost:5.0})")
    time.sleep(.3)
    s = pg.evaluate("""(()=>{const c=document.querySelector('#sheet .okcard.sold');if(!c)return null;const a=getComputedStyle(c,'::after'),b=getComputedStyle(c,'::before');
      return {ring:a.animationName,halo:b.animationName,amt:document.querySelector('#sheet .amt').textContent,cnt:document.querySelectorAll('#sheet .mcnt').length}})()""")
    if not s or "spxring" not in s["ring"] or "spxhalo" not in s["halo"]: bad(f"a profitable sale should send rings and a halo ({s})")
    if s and (s["cnt"] != 0 or not re.match(r"^\+?\$9", s["amt"])): bad(f"the sold amount shows exactly from the first frame, no count-up ({s})")
    shot(pg, "spectacular_sold_390.png")
    pg.evaluate("closeModal()"); time.sleep(.4)
    pg.evaluate("soldSheet({label:'Chiefs + Bills',back:2.0,cost:5.0})"); time.sleep(.3)
    l = pg.evaluate("""(()=>{const c=document.querySelector('#sheet .okcard.sold');const a=getComputedStyle(c,'::after'),b=getComputedStyle(c,'::before');return {ring:a.animationName,halo:b.animationName}})()""")
    if "spxring" in l["ring"] or "spxhalo" in l["halo"]: bad(f"a losing sale stays sober, no rings or halo ({l})")
    ctx.close()
    # ---- reduced motion: the strip is drawn with its real states, nothing animates ----
    CUR["p"] = pic(wins=(0, 1, 2))
    ctx, pg = fresh_ctx(br, reduce=True)
    if not until(pg, "document.querySelectorAll('.spx-prog').length>0", 8): bad("reduced motion still draws the strip")
    r0 = pg.evaluate(PROBE)[0]
    if r0["n"] != 9 or r0["won"] != 3: bad(f"reduced motion shows the real states ({r0})")
    if r0["rev"] or r0["hit"]: bad(f"reduced motion must not tick or spring ({r0})")
    CUR["p"] = pic(wins=(0, 1, 2, 3), scores={5: (3, 0)}); pg.evaluate("load('live')")
    time.sleep(.8)
    r1 = pg.evaluate(PROBE)[0]
    if r1["won"] != 4 or r1["hit"] or r1["pulse"]: bad(f"reduced motion: the new state shows, no spring, no pulse ({r1})")
    CUR["p"] = pic(wins=(0, 1, 2, 3), scores={5: (10, 0)}); pg.evaluate("load('live')"); time.sleep(.8)
    if pg.evaluate(PROBE)[0]["pulse"]: bad("reduced motion: no score pulse")
    pg.evaluate("soldSheet({label:'Chiefs + Bills',back:9.0,cost:5.0})"); time.sleep(.3)
    q = pg.evaluate("""(()=>{const c=document.querySelector('#sheet .okcard.sold');const a=getComputedStyle(c,'::after'),b=getComputedStyle(c,'::before');return {ring:a.animationName,halo:b.animationName,ro:a.display,ho:b.opacity}})()""")
    if q["ring"] != "none" or q["halo"] != "none": bad(f"reduced motion: no rings or halo on the sold sheet ({q})")
    shot(pg, "spectacular_reduced_390.png")
    if pg.errs: bad(f"page errors (reduced): {pg.errs[:2]}")
    ctx.close()
    # ---- a mouse: tappable cards lift a little on hover and settle back; reduced motion keeps them still ----
    for reduce in (False, True):
        ctx, pg = fresh_ctx(br, reduce=reduce, desktop=True)
        pg.evaluate("document.getElementById('main').insertAdjacentHTML('afterbegin','<div class=\"gt\" id=\"spxg\" style=\"margin:20px\">Game</div>')")
        pg.hover("#spxg"); time.sleep(.5)
        tr = pg.evaluate("getComputedStyle(document.getElementById('spxg')).translate")
        if reduce and tr not in ("none", "0px"): bad(f"reduced motion: a hovered card must not move ({tr})")
        if not reduce and "-2px" not in tr: bad(f"a hovered card lifts 2px ({tr})")
        pg.mouse.move(5, 5); time.sleep(.5)
        tr2 = pg.evaluate("getComputedStyle(document.getElementById('spxg')).translate")
        if tr2 not in ("none", "0px"): bad(f"a card settles back when the mouse leaves ({tr2})")
        ctx.close()
    br.close()

print("PROBLEMS" if problems else "ALL OK")
sys.exit(1 if problems else 0)
