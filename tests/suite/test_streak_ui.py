# CHECK: group=page secs=150
"""Winning-day streak (watcher/spa/streak.js, today.js, today.css): the "N days up" chip in the Today strip (from two days on, nothing
below it moves, fits a 360 px phone), the once-per-streak milestone toast (silent on a phone's first look, never replayed), no motion
with reduced motion, and the pressed state on the day controls. Scripted answers only: nothing is priced or bought; no money is stored by
the streak. SHOTS dir (if set) gets phone screenshots. Prints PROBLEMS on any failure."""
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
def leg(i, name):
    return {"ticker": f"KXNFLGAME-26NOV29T{i:02d}-T{i:02d}", "name": name, "opp": "Rival", "chance": .67, "live": .7, "res": None, "state": "live",
            "phase": "", "note": "", "short": "", "score": "", "sc": None, "src": "", "starts": "Sun 9:30 AM", "sport": "nfl", "side": "yes", "url": ""}
def combo(i, names, cost, pays, offer):
    return {"t": f"KXMVECOMBO{i}", "i": i, "label": " + ".join(names), "group": "pending", "kind": "waiting", "sports": ["nfl"], "p": .2, "pays": pays,
            "cost": cost, "back": 0, "live": True, "hold_value": cost, "won_some": False, "offer": offer, "offer_real": i % 2 == 0, "offer_live": offer,
            "fair_value": cost, "overpay": None, "offer_age": None, "verdict": "hold", "why": "", "threshold": None, "moment": None, "hedge": None,
            "nudge": None, "self": False, "own": False, "legs": [leg(i * 10 + k, n) for k, n in enumerate(names)]}
now = time.time(); t0 = int(now - 16 * 3600)
P = {"day_today": "2026-12-06", "at": now, "balance": 211.0, "combos": [combo(1, ["Chiefs", "Bills"], 5.0, 40.0, 4.2)], "today": {"won": 0, "cashed": 0, "lost": 0, "back": 0, "cost": 0, "pl": 0},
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
    pg = ctx.new_page(); pg.errs = []; pg.on("pageerror", lambda e: pg.errs.append(str(e).splitlines()[0]))
    pg.add_init_script("try{localStorage.setItem('cw_view','live')}catch(e){}")
    pg.route("**/app/api/live*", lambda r: r.fulfill(status=200, content_type="application/json", body=json.dumps(P)))
    pg.goto(B + "/app" + url_q); pg.wait_for_function("typeof window.load==='function'&&typeof S==='object'", timeout=30000)
    pg.evaluate("go('live')"); pg.wait_for_selector(".trow", timeout=20000)
    return ctx, pg


def days_res(pls):
    return {"day_today": "2026-12-06", "days": [{"day": f"2026-12-{5 - i:02d}", "pl": v, "n": 1, "won": 1 if v > 0 else 0, "cashed": 0, "lost": 0 if v > 0 else 1} for i, v in enumerate(pls)]}
def toast_text(pg):
    return pg.evaluate("document.querySelector('#toast.on')?document.querySelector('#toast').textContent:''") or ""
def probe(pg):
    return pg.evaluate("""(()=>{const t=document.querySelector('.tdy'),k=document.querySelector('.tdy .tdk'),h=document.querySelector('.tdy .tdh');
      return {h:t?Math.round(t.getBoundingClientRect().height):-1,top:t?Math.round(t.getBoundingClientRect().top):-1,chip:k?k.textContent.trim():'',
              inHead:!!(k&&h&&h.contains(k)),over:t?t.scrollWidth>t.clientWidth+1:false,wrap:k?k.getBoundingClientRect().height<30:true,
              aria:k?k.getAttribute('aria-label'):''}})()""")

with sync_playwright() as pw:
    br = pw.chromium.launch()
    for W_, reduce in ((390, False), (360, True), (320, False)):
        ctx, pg = fresh_ctx(br, reduce=reduce)
        pg.set_viewport_size({"width": W_, "height": 844})
        tag = f"{W_}{'_reduced' if reduce else ''}"
        P["today"] = {"won": 0, "cashed": 0, "lost": 0, "back": 0, "cost": 0, "pl": 0}
        pg.evaluate("localStorage.removeItem('cw_streak');localStorage.removeItem('cw_dayup')")
        # four winning days before today, today still empty: a 4-day streak; with no Results data there is no chip at all
        pg.evaluate("S.res=null;load('live')"); time.sleep(.6)
        a = probe(pg)
        if a["chip"]: bad(f"{tag}: no chip without the day rows ({a})")
        # first, the same four wins with NO older losing day loaded: the streak runs to the oldest loaded day, so it is a lower bound ("4+"), silent
        pg.evaluate("S.res=%s;load('live')" % json.dumps(days_res([2.0, 1.5, 3.0, .5])))
        if not until(pg, "!!document.querySelector('.tdy .tdk')", 5): bad(f"{tag}: the edge chip should show")
        e = probe(pg)
        if "4+ days up" not in e["chip"] or e["aria"] != "at least 4 winning days in a row": bad(f"{tag}: an edge streak should read 4+ ({e})")
        es = pg.evaluate("localStorage.getItem('cw_streak')") or ""
        if "edge:3" not in es or re.search(r"\d{4}-\d\d-\d\d|\d\.\d\d", es): bad(f"{tag}: an edge streak remembers only start-free keys, no money ({es})")
        if "winning days" in toast_text(pg): bad(f"{tag}: the first look of an all-winning history must be silent")
        # narrow phones: the chip is never cut off and the page never scrolls sideways
        nz = pg.evaluate("""(()=>{const k=document.querySelector('.tdy .tdk');return {cut:k?k.scrollWidth>k.clientWidth+1:true,w:k?Math.round(k.getBoundingClientRect().width):0,
          page:document.documentElement.scrollWidth>window.innerWidth+1,sw:window.innerWidth}})()""")
        print(tag, "edge chip fit:", nz)
        if nz["cut"] or nz["page"]: bad(f"{tag}: the chip must not truncate and the page must not scroll sideways ({nz})")
        # a brand-new account (only winning days, earlier phone look already seeded with nothing): the 3-day celebration fires once, not again on reload
        pg.evaluate("localStorage.setItem('cw_streak','[]');toastHide();load('live')")
        if not until(pg, "document.querySelector('#toast.on')&&document.querySelector('#toast').textContent.includes('3 winning days in a row')", 16): bad(f"{tag}: an all-winning history should toast its 3-day milestone")
        else:
            if re.search(r"\$|\d\.\d\d", toast_text(pg)): bad(f"{tag}: the toast must show no dollar amount ({toast_text(pg)})")
            shot(pg, f"streak_edge_toast_{tag}.png")
        pg.evaluate("toastHide()"); time.sleep(.4)
        pg.evaluate("load('live')"); time.sleep(11.5)
        if "winning days" in toast_text(pg): bad(f"{tag}: the edge milestone must not toast twice")
        # the same streak turns from "at least 4" to a known start (an older losing day loads): the 3-day step was already celebrated under 'edge:3', so no second toast
        pg.evaluate("toastHide();S.res=%s;load('live')" % json.dumps(days_res([2.0, 1.5, 3.0, .5, -1.0])))
        time.sleep(11.5)
        if "winning days" in toast_text(pg): bad(f"{tag}: a streak flipping from at-least-N to a known start must not toast a step twice")
        # navigating to another tab during the wait: no toast (the milestone stays remembered, so none replays on return)
        pg.evaluate("localStorage.setItem('cw_streak','[]');toastHide();load('live')"); time.sleep(.8)
        pg.evaluate("go('results')"); time.sleep(11.5)
        if "winning days" in toast_text(pg): bad(f"{tag}: a person who left Live during the wait must not get the streak toast")
        pg.evaluate("go('live')"); time.sleep(1.0)
        if "winning days" in toast_text(pg): bad(f"{tag}: coming back to Live must not replay a skipped streak toast")
        pg.evaluate("localStorage.removeItem('cw_streak')")
        pg.evaluate("S.res=%s;load('live')" % json.dumps(days_res([2.0, 1.5, 3.0, .5, -1.0])))
        if not until(pg, "!!document.querySelector('.tdy .tdk')", 5): bad(f"{tag}: the chip should show for a 4-day streak")
        b = probe(pg); print(tag, "chip:", b)
        if "4 days up" not in b["chip"] or not b["inHead"] or b["aria"] != "4 winning days in a row": bad(f"{tag}: chip words/place wrong {b}")
        if b["h"] != a["h"] or b["top"] != a["top"]: bad(f"{tag}: the chip must not move or grow the strip ({a} vs {b})")
        if b["over"] or not b["wrap"]: bad(f"{tag}: the chip must fit on one line at {W_} px ({b})")
        seed = pg.evaluate("localStorage.getItem('cw_streak')")
        if not seed or "2026-12-02:3" not in seed: bad(f"{tag}: the first look should be remembered (keys only): {seed}")
        if "winning days" in toast_text(pg): bad(f"{tag}: the first look must be silent")
        if re.search(r"\d\.\d\d", seed or ""): bad(f"{tag}: no money in the streak memory: {seed}")
        shot(pg, f"streak_chip_{tag}.png")
        # today turns green: 5 in a row, one toast, no second one for the same streak
        pg.evaluate("toastHide()")
        P["today"] = {"won": 1, "cashed": 0, "lost": 0, "back": 9.0, "cost": 6.5, "pl": 2.5}
        pg.evaluate("load('live')")
        if not until(pg, "(document.querySelector('.tdy .tdk')||{}).textContent==='\uD83D\uDD25 5 days up'", 5): bad(f"{tag}: the chip should grow to 5")
        if not until(pg, "document.querySelector('#toast.on')&&document.querySelector('#toast').textContent.includes('5 winning days in a row')", 16): bad(f"{tag}: a new milestone should toast once")
        else: shot(pg, f"streak_toast_{tag}.png")
        pg.evaluate("toastHide()"); time.sleep(.4)
        pg.evaluate("load('live')"); time.sleep(11.5)
        if "winning days" in toast_text(pg): bad(f"{tag}: the same streak must not toast twice")
        # a loss today ends it and the chip goes away without moving anything
        P["today"]["pl"] = -1.0; pg.evaluate("load('live')"); time.sleep(.6)
        c = probe(pg)
        if c["chip"]: bad(f"{tag}: a losing day shows no streak ({c})")
        # pressed state on the day controls, off with reduced motion
        pg.evaluate("S.rv='day';go('results')"); time.sleep(.8)
        st = pg.evaluate("""(()=>{const e=document.querySelector('.tdc')||document.querySelector('.tdsw button');if(!e)return null;
          const cs=getComputedStyle(e);return {t:cs.transitionDuration,tag:e.className}})()""")
        if st is None: print(tag, "no day controls drawn (Results has no data here); skipped")
        elif reduce and st["t"] not in ("0s", "0s, 0s"): bad(f"{tag}: reduced motion should stop the press animation ({st})")
        elif not reduce and st["t"] in ("0s", "0s, 0s"): bad(f"{tag}: the day controls should animate their press ({st})")
        if pg.errs: bad(f"{tag}: page errors {pg.errs[:2]}")
        ctx.close()
    br.close()
print("PROBLEMS" if problems else "ALL OK", problems if problems else "")
sys.exit(1 if problems else 0)
