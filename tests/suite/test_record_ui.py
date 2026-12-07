# CHECK: group=page secs=150
"""Best day lately + first win of the day on the Live page (watcher/spa/record.js, moments.js): the "Best in 7 days" tag on the Today strip,
the once-a-day toast (silent on first look and reload, waits behind the win toast through the single toast slot), the "first win today" words
in the win toast, still (words only) with reduced motion, fits 320 px, no dollar amount in the best-day words. Scripted answers only."""
import sys, os, time, threading, json, re
exec(open("test_webapp_pw.py").read().split('sys.argv = ["combo_watcher.py", "--webapp"]')[0])
sys.argv = ["combo_watcher.py", "--webapp"]
import importlib.util
spec = importlib.util.spec_from_file_location("W", "wtest/combo_watcher.py")
W = importlib.util.module_from_spec(spec); spec.loader.exec_module(W)
threading.Thread(target=W.webapp_main, daemon=True).start(); __import__("upwait").wait_up()
B = "http://127.0.0.1:" + os.environ.get("CW_WEBAPP_PORT", "8766")
problems = []
DELAY = 17.0   # record.js waits 15900 ms before its toast
def bad(m): problems.append(m); print("PROBLEMS:", m)
from playwright.sync_api import sync_playwright
now = time.time(); t0 = int(now - 16 * 3600)
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
TODAY = datetime.now(ZoneInfo("America/Los_Angeles")).date()   # the page reads the real Pacific day (today.js pacToday), so the scripted days follow it
D = lambda n: (TODAY - timedelta(days=n)).isoformat()
P = {"day_today": D(0), "at": now, "balance": 211.0, "combos": [], "today": {"won": 0, "cashed": 0, "lost": 0, "back": 0, "cost": 0, "pl": 0},
     "singles": [], "auto_sell": True, "riding": 0, "staked": 0, "chance_one": .4, "best": 0, "cash_now": 0, "hold_value": 0, "locked": 0, "week_pl": 0.0,
     "games": [], "risk": None, "todo": [], "pnl": {"pts": [[t0 + i * 6000, v, 14] for i, v in enumerate([0, -.8, .6])], "t0": t0, "rough": None, "end": int(now)},
     "fresh": {"now": now, "built": now - 2, "scores": 3, "fast": True}}
RES = {"day_today": D(0), "days": [{"day": D(1), "pl": 2.0, "n": 2, "won": 2, "cashed": 0, "lost": 0},
                                           {"day": D(2), "pl": 1.0, "n": 1, "won": 1, "cashed": 0, "lost": 0},
                                           {"day": D(3), "pl": -1.0, "n": 1, "won": 0, "cashed": 0, "lost": 1}]}
def until(pg, js, secs=8):
    for _ in range(int(secs / .2)):
        try:
            if pg.evaluate(js): return True
        except Exception:
            pass
        time.sleep(.2)
    return False
def toast_text(pg):
    return pg.evaluate("document.querySelector('#toast.on')?document.querySelector('#toast').textContent:''") or ""
def ctx_for(br, w, reduce=False):
    ctx = br.new_context(viewport={"width": w, "height": 844}, device_scale_factor=2, color_scheme="dark", has_touch=True, is_mobile=True,
                         reduced_motion="reduce" if reduce else "no-preference")
    pg = ctx.new_page(); pg.errs = []; pg.on("pageerror", lambda e: pg.errs.append(str(e).splitlines()[0]))
    pg.add_init_script("try{localStorage.setItem('cw_view','live')}catch(e){}")
    pg.route("**/app/api/live*", lambda r: r.fulfill(status=200, content_type="application/json", body=json.dumps(P)))
    pg.goto(B + "/app")
    pg.wait_for_function("typeof window.load==='function'&&typeof S==='object'", timeout=30000)
    pg.evaluate("S.res=%s" % json.dumps(RES))
    pg.evaluate("go('live')")
    pg.wait_for_selector(".tdy", timeout=20000)
    return ctx, pg
def setday(pl, won=1, lost=0):
    P["today"] = {"won": won, "cashed": 0, "lost": lost, "back": 0, "cost": 0, "pl": pl}
def tag(pg):
    return pg.evaluate("(()=>{const t=document.querySelector('.tdy .tdb');return t?t.textContent.trim():''})()")
def win_combo(won=True):
    leg = lambda i, n: {"ticker": f"KXNFLGAME-26NOV29T{i:02d}-T{i:02d}", "name": n, "opp": "Rival", "chance": .67, "live": 1.0 if won else .7, "res": "yes" if won else None,
                        "state": "final" if won else "live", "phase": "", "note": "", "short": "", "score": "", "sc": None, "src": "", "starts": "Sun 9:30 AM", "sport": "nfl", "side": "yes", "url": ""}
    return {"t": "KXMVECOMBO1", "i": 1, "label": "Chiefs + Bills", "group": "won" if won else "pending", "kind": "won" if won else "waiting", "sports": ["nfl"], "p": .2, "pays": 8.0, "cost": 5.0,
            "back": 8.0 if won else 0, "live": True, "hold_value": 5.0, "won_some": False, "offer": 4.2, "offer_real": False, "offer_live": 4.2, "fair_value": 5.0,
            "overpay": None, "offer_age": None, "verdict": "hold", "why": "", "threshold": None, "moment": None, "hedge": None, "nudge": None, "self": False, "own": False,
            "legs": [leg(10, "Chiefs"), leg(11, "Bills")]}
with sync_playwright() as pw:
    br = pw.chromium.launch()
    for tg, w, reduce in (("390", 390, False), ("320", 320, False), ("320_reduced", 320, True)):
        # first look on a day that is already the best: the tag shows, no toast, a reload stays silent
        setday(3.0)
        ctx, pg = ctx_for(br, w, reduce); time.sleep(1.2)
        if "Best in 7 days" not in tag(pg): bad(f"{tg}: the tag should show on a best day")
        if re.search(r"\$|\d\.\d\d", tag(pg)): bad(f"{tg}: no dollar amount in the tag ({tag(pg)!r})")
        if "best day" in toast_text(pg): bad(f"{tg}: first look must be silent")
        time.sleep(DELAY)
        if "best day" in toast_text(pg): bad(f"{tg}: first look must stay silent after the wait")
        if pg.evaluate("document.documentElement.scrollWidth>window.innerWidth+1"): bad(f"{tg}: page scrolls sideways")
        ctx.close()
        # not the best yet, then it climbs past every recent day while the page is open
        setday(1.0)
        ctx, pg = ctx_for(br, w, reduce); time.sleep(.8)
        if tag(pg): bad(f"{tg}: no tag while today is not the best")
        setday(2.0); pg.evaluate("load('live')"); time.sleep(1.0)
        if tag(pg): bad(f"{tg}: a day that only ties the best is not a record")
        setday(3.0); pg.evaluate("toastHide();load('live')"); time.sleep(1.5)
        if "best day" in toast_text(pg): bad(f"{tg}: the toast must wait behind the others, not land at once")
        if "Best in 7 days" not in tag(pg): bad(f"{tg}: the tag should show once today is the best")
        pg.evaluate("load('live')")   # a redraw inside the wait must not queue a second one
        if not until(pg, "document.querySelector('#toast.on')&&document.querySelector('#toast').textContent.includes('Your best day in a week so far')", 20):
            bad(f"{tg}: the climb into the best spot should toast")
        elif re.search(r"\$|\d\.\d\d", toast_text(pg)): bad(f"{tg}: no dollar amount in the toast")
        mem = pg.evaluate("localStorage.getItem('cw_best')") or ""
        if D(0) not in mem or re.search(r"\d\.\d\d", mem): bad(f"{tg}: only the day is remembered ({mem})")
        pg.evaluate("toastHide()"); setday(4.0); pg.evaluate("load('live')"); time.sleep(DELAY)
        if "best day" in toast_text(pg): bad(f"{tg}: once per day")
        if pg.errs: bad(f"{tg}: page errors {pg.errs[:2]}")
        ctx.close()
    # the first win of the day (profit stays flat so the winning-day toast does not take the toast slot): its toast says so; a second win does not; a day that already had a win does not
    for first, expect in ((0, True), (1, False)):
        setday(0.0, won=first); P["combos"] = []
        P["combos"] = [win_combo(False)]
        ctx, pg = ctx_for(br, 390); time.sleep(.8)
        pg.evaluate("load('live')"); time.sleep(.8)
        P["combos"] = [win_combo()]; setday(0.0, won=first + 1); pg.evaluate("toastHide();load('live')")
        if not until(pg, "document.querySelector('#toast.on')&&/won · \\+\\$/.test(document.querySelector('#toast').textContent)", 5):
            bad(f"first={first}: the win toast should show ({toast_text(pg)!r}) {pg.evaluate('JSON.stringify([S.momSeen,(S.live.combos||[]).map(c=>c.group),S.view])')}")
        elif ("first win today" in toast_text(pg)) != expect:
            bad(f"first={first}: 'first win today' should be {expect} ({toast_text(pg)!r})")
        ctx.close(); P["combos"] = []
    br.close()
print("PROBLEMS" if problems else "ALL OK", problems if problems else "")
sys.exit(1 if problems else 0)
