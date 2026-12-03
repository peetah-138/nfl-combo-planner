# CHECK: group=page secs=90
"""Cheers (motion polish 4, watcher/spa/cheer.js + cheer.css): celebrations only for a REAL change since this phone last looked, remembered in
localStorage so a reload never replays one. Real path: the page loads a scripted Live answer, the test changes the answer and reloads the
page (a new visit). Covers: the first look ever only seeds (no cheer); a leg that landed while away; a combo that won while away (ring + sparks +
one toast, first win worded "on this phone", not repeated); a reload does not replay; a loss never cheers; today's profit passing a step (toast +
hero glow, once); a stale picture never cheers and is not consumed; reduced motion gets the words but no ring or sparks. Scripted answers only:
nothing is priced or bought. No dollar balances. SHOTS dir (if set) gets screenshots. Prints PROBLEMS on any failure."""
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


def leg(i, name, res=None):
    return {"ticker": f"KXNFLGAME-26NOV29T{i:02d}-T{i:02d}", "name": name, "opp": "Rival", "chance": .67, "live": .7, "res": res, "state": "won" if res == "yes" else "live",
            "phase": "", "note": "", "short": "", "score": "", "sc": None, "src": "", "starts": "Sun 9:30 AM", "sport": "nfl", "side": "yes", "url": ""}
def combo(i, names, cost, pays, group="pending", res=None):
    return {"t": f"KXMVECOMBO{i}", "i": i, "label": " + ".join(names), "group": group, "kind": "waiting", "sports": ["nfl"], "p": .2, "pays": pays,
            "cost": cost, "back": pays if group == "won" else 0, "live": group == "pending", "hold_value": cost, "won_some": False, "offer": 4.2, "offer_real": False,
            "offer_live": 4.2, "fair_value": cost, "overpay": None, "offer_age": None, "verdict": "hold", "why": "", "threshold": None, "moment": None, "hedge": None,
            "nudge": None, "self": False, "own": False, "legs": [leg(i * 10 + k, n, res) for k, n in enumerate(names)]}
def payload(combos, pl=0.0, week=0.0, built_ago=2):
    now = time.time(); t0 = int(now - 16 * 3600)
    return {"at": now, "balance": 211.0, "combos": combos, "today": {"won": 0, "cashed": 0, "lost": 0, "back": 0, "cost": 0, "pl": pl},
            "singles": [], "auto_sell": True, "riding": 1, "staked": 5.0, "chance_one": .4, "best": 40.0, "cash_now": 4.2, "hold_value": 5.0, "locked": 0, "week_pl": week,
            "games": [], "risk": None, "todo": [], "pnl": {"pts": [[t0 + i * 6000, v, 14] for i, v in enumerate([0, -.8, -1.9, -1.2, .6])], "t0": t0, "rough": None, "end": int(now)},
            "fresh": {"now": now, "built": now - built_ago, "scores": 3, "fast": True}}
P = {"v": payload([combo(1, ["Chiefs", "Bills"], 5.0, 40.0)])}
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
def new_ctx(br, reduce=False, w=390, h=844):
    ctx = br.new_context(viewport={"width": w, "height": h}, device_scale_factor=2, color_scheme="dark", has_touch=w < 600, is_mobile=w < 600,
                         reduced_motion="reduce" if reduce else "no-preference")
    pg = ctx.new_page(); pg.errs = []; pg.on("pageerror", lambda e: pg.errs.append(str(e)))
    pg.add_init_script("try{localStorage.setItem('cw_view','live')}catch(e){}")
    pg.route("**/app/api/live*", lambda r: r.fulfill(status=200, content_type="application/json", body=json.dumps(P["v"])))
    return ctx, pg
def visit(pg, first=False):
    if first: pg.goto(B + "/app")
    else: pg.reload()
    pg.wait_for_function("typeof window.load==='function'&&typeof S==='object'", timeout=30000)
    pg.evaluate("go('live')"); pg.wait_for_function("!!S.liveNet", timeout=20000)
    time.sleep(.3)
TOAST = "document.querySelector('#toast.on')?document.querySelector('#toast').textContent:''"
def toast(pg): return pg.evaluate(TOAST) or ""
def calm(pg, secs=2.2):
    """None when there is no toast and no cheer effect for a while, else what showed"""
    end = time.time() + secs
    while time.time() < end:
        st = pg.evaluate("({t:%s,w:!!document.querySelector('.chw,.chl,.chm,.chf'),s:!!document.querySelector('.m4sp')})" % TOAST)
        if st["t"] or st["w"] or st["s"]: return st
        time.sleep(.2)
    return None

with sync_playwright() as pw:
    br = pw.chromium.launch()
    ctx, pg = new_ctx(br)

    # ---- the first look ever only seeds the memory
    visit(pg, True)
    st = calm(pg)
    if st: bad(f"the very first look must not celebrate: {st}")
    if not pg.evaluate("!!localStorage.getItem('cw_cheer')"): bad("the first look should be remembered")
    # (r160) no money figures are kept on the phone, and an old stored profit is dropped on the next look
    if pg.evaluate("/dpl|wpl/.test(localStorage.getItem('cw_cheer')||'')"): bad("the cheer memory must not keep today's or the week's profit")
    pg.evaluate("(()=>{const o=JSON.parse(localStorage.getItem('cw_cheer'));o.base.dpl=12.5;o.base.wpl=99;localStorage.setItem('cw_cheer',JSON.stringify(o));})()")
    visit(pg)
    if pg.evaluate("/dpl|wpl/.test(localStorage.getItem('cw_cheer')||'')"): bad("an old stored profit should be gone after the next look")

    # ---- a leg lands while the page is closed: a pop on that leg and one honest toast
    P["v"] = payload([combo(1, ["Chiefs", "Bills"], 5.0, 40.0)]); visit(pg)
    P["v"] = payload([combo(1, ["Chiefs", "Bills"], 5.0, 40.0)])
    P["v"]["combos"][0]["legs"][0]["res"] = "yes"; P["v"]["combos"][0]["legs"][0]["state"] = "won"
    visit(pg)
    if not until(pg, "document.querySelector('#toast').textContent.includes('leg landed')", 4): bad("a leg that landed while away should say so: " + toast(pg))
    if not until(pg, "!!document.querySelector('.leg.chl')", 4): bad("the landed leg should pop")
    if not until(pg, "!!document.querySelector('.m4sp')", 3): bad("the landed leg should sparkle")
    ov = pg.evaluate("(()=>{const e=document.querySelector('.leg.chl');if(!e)return null;const a=getComputedStyle(e,'::after');return {pe:a.pointerEvents,anim:a.animationName,own:e.dataset.mown}})()")
    if not ov or ov["pe"] != "none" or ov["anim"] != "chring" or ov["own"] != "cheer": bad(f"the leg cheer should be a see-through claimed overlay: {ov}")
    shot(pg, "cheer_leg_phone.png")
    time.sleep(2)
    visit(pg)
    if calm(pg): bad("a reload must not replay the leg cheer")

    # ---- a combo wins while away: ring + sparks + one toast; the very first win is worded honestly
    P["v"] = payload([combo(1, ["Chiefs", "Bills"], 5.0, 40.0, "won", "yes")]); visit(pg)
    if not until(pg, "document.querySelector('#toast').textContent.includes('First win on this phone')", 4): bad("the first win should say so: " + toast(pg))
    if not until(pg, "!!document.querySelector('.chw')", 4): bad("a combo that won should get a ring")
    if not until(pg, "!!document.querySelector('.m4sp')", 3): bad("a combo that won should sparkle")
    if pg.evaluate("document.querySelectorAll('.bigwin').length") != 0: bad("a catch-up win must not stack a big-hit sheet on top of the page load")
    shot(pg, "cheer_win_phone.png")
    time.sleep(2.2)
    visit(pg)
    if calm(pg): bad("a reload must not replay the win")

    # ---- a second win is plain (the first-of-a-kind is spent) and still only one toast
    P["v"] = payload([combo(2, ["Lions", "Jets"], 5.0, 12.0)]); visit(pg)
    P["v"] = payload([combo(2, ["Lions", "Jets"], 5.0, 12.0, "won", "yes")]); visit(pg)
    if not until(pg, "document.querySelector('#toast').textContent.includes(' won')", 4): bad("a later win should say it won: " + toast(pg))
    if "First win" in toast(pg): bad("the first-win wording must only be used once")

    # ---- a loss never cheers
    P["v"] = payload([combo(3, ["Packers", "Bears"], 5.0, 30.0)]); visit(pg)
    P["v"] = payload([combo(3, ["Packers", "Bears"], 5.0, 30.0, "lost", None)]); visit(pg)
    st = calm(pg)
    if st: bad(f"a loss must never be celebrated: {st}")

    # ---- today's profit passes a step: one toast + a glow on the hero, once
    P["v"] = payload([], pl=2.0, week=2.0); visit(pg)
    P["v"] = payload([], pl=30.0, week=30.0); visit(pg)
    if not until(pg, "document.querySelector('#toast').textContent.includes('Today passed +$25')", 4): bad("today passing a step should say so: " + toast(pg))
    if not until(pg, "!!document.querySelector('.kpis.hero.chm')", 4): bad("the hero should glow for a milestone")
    shot(pg, "cheer_milestone_phone.png")
    time.sleep(2.2)
    visit(pg)
    if calm(pg): bad("a reload must not replay the milestone")

    # ---- a stale picture never cheers and is not consumed
    P["v"] = payload([combo(4, ["Eagles", "Cowboys"], 5.0, 20.0)]); visit(pg)
    P["v"] = payload([combo(4, ["Eagles", "Cowboys"], 5.0, 20.0, "won", "yes")], built_ago=7200); visit(pg)
    st = calm(pg, 1.8)
    if st: bad(f"an old picture must not cheer: {st}")
    P["v"] = payload([combo(4, ["Eagles", "Cowboys"], 5.0, 20.0, "won", "yes")]); visit(pg)
    if not until(pg, "document.querySelector('#toast').textContent.includes(' won')", 4): bad("the win skipped on a stale picture should still cheer once the picture is fresh: " + toast(pg))
    if pg.errs: bad("page errors: " + "; ".join(pg.errs[:3]))
    ctx.close()

    # ---- reduced motion: the words, never the motion
    ctx, pg = new_ctx(br, reduce=True)
    P["v"] = payload([combo(5, ["Giants", "Saints"], 5.0, 20.0)]); visit(pg, True)
    P["v"] = payload([combo(5, ["Giants", "Saints"], 5.0, 20.0, "won", "yes")]); visit(pg)
    if not until(pg, "document.querySelector('#toast').textContent.includes('irst win')", 4): bad("reduced motion still gets the words: " + toast(pg))
    time.sleep(1.5)
    if pg.evaluate("!!document.querySelector('.chw,.chl,.chm,.m4sp,.confetti')"): bad("reduced motion must get no ring, sparks or confetti")
    ctx.close()

    # ---- desktop width
    ctx, pg = new_ctx(br, w=1280, h=800)
    P["v"] = payload([combo(6, ["Chargers", "Raiders"], 5.0, 20.0)], pl=1.0); visit(pg, True)
    P["v"] = payload([combo(6, ["Chargers", "Raiders"], 5.0, 20.0, "won", "yes")], pl=60.0, week=60.0); visit(pg)
    if not until(pg, "!!document.querySelector('.chw')", 5): bad("desktop: the win should get a ring")
    shot(pg, "cheer_win_desktop.png")
    ctx.close()
    br.close()

print("PROBLEMS" if problems else "ALL OK")
sys.exit(1 if problems else 0)
