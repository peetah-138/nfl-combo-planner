# CHECK: group=page secs=120
"""Clean sheet moment (issue 176, watcher/spa/clean.js): one toast and pulse when today reaches three wins with no loss, seen live on the
Live page. Silent on a phone's first look and on reload, once per day, works with storage blocked, no dollar amount, still (words only) with
reduced motion, fits 320 px. Scripted answers only. Prints PROBLEMS on any failure."""
import sys, os, time, threading, json, re
exec(open("test_webapp_pw.py").read().split('sys.argv = ["combo_watcher.py", "--webapp"]')[0])
sys.argv = ["combo_watcher.py", "--webapp"]
import importlib.util
spec = importlib.util.spec_from_file_location("W", "wtest/combo_watcher.py")
W = importlib.util.module_from_spec(spec); spec.loader.exec_module(W)
threading.Thread(target=W.webapp_main, daemon=True).start(); __import__("upwait").wait_up()
B = "http://127.0.0.1:" + os.environ.get("CW_WEBAPP_PORT", "8766")
problems = []
DELAY = 6.0   # clean.js waits 5300 ms before its toast
def bad(m): problems.append(m); print("PROBLEMS:", m)
from playwright.sync_api import sync_playwright
now = time.time(); t0 = int(now - 16 * 3600)
P = {"day_today": "2026-12-06", "at": now, "balance": 211.0, "combos": [], "today": {"won": 0, "cashed": 0, "lost": 0, "back": 0, "cost": 0, "pl": 0},
     "singles": [], "auto_sell": True, "riding": 0, "staked": 0, "chance_one": .4, "best": 0, "cash_now": 0, "hold_value": 0, "locked": 0, "week_pl": 0.0,
     "games": [], "risk": None, "todo": [], "pnl": {"pts": [[t0 + i * 6000, v, 14] for i, v in enumerate([0, -.8, .6])], "t0": t0, "rough": None, "end": int(now)},
     "fresh": {"now": now, "built": now - 2, "scores": 3, "fast": True}}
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
def ctx_for(br, w, reduce=False, block_storage=False):
    ctx = br.new_context(viewport={"width": w, "height": 844}, device_scale_factor=2, color_scheme="dark", has_touch=True, is_mobile=True,
                         reduced_motion="reduce" if reduce else "no-preference")
    pg = ctx.new_page(); pg.errs = []; pg.on("pageerror", lambda e: pg.errs.append(str(e).splitlines()[0]))
    pg.add_init_script("try{localStorage.setItem('cw_view','live')}catch(e){}")
    if block_storage:
        # the rest of the app already boots without storage elsewhere; here only this moment's own key is made to throw
        pg.add_init_script("for(const m of ['getItem','setItem','removeItem']){const o=Storage.prototype[m];Storage.prototype[m]=function(k){if(k==='cw_clean')throw new Error('blocked');return o.apply(this,arguments)}}")
    pg.route("**/app/api/live*", lambda r: r.fulfill(status=200, content_type="application/json", body=json.dumps(P)))
    pg.goto(B + "/app")
    pg.wait_for_function("typeof window.load==='function'&&typeof S==='object'", timeout=30000)
    pg.evaluate("go('live')")
    pg.wait_for_selector(".tdy", timeout=20000)
    return ctx, pg
def pend_combo(group):
    won = group == "won"
    leg = lambda i, n: {"ticker": f"KXNFLGAME-26NOV29T{i:02d}-T{i:02d}", "name": n, "opp": "Rival", "chance": .67, "live": 1.0 if won else .7, "res": "yes" if won else None,
                        "state": "final" if won else "live", "phase": "", "note": "", "short": "", "score": "", "sc": None, "src": "", "starts": "Sun 9:30 AM", "sport": "nfl", "side": "yes", "url": ""}
    return {"t": "KXMVECOMBO1", "i": 1, "label": "Chiefs + Bills", "group": group, "kind": "won" if won else "waiting", "sports": ["nfl"], "p": .2, "pays": 8.0, "cost": 5.0,
            "back": 8.0 if won else 0, "live": True, "hold_value": 5.0, "won_some": False, "offer": 4.2, "offer_real": False, "offer_live": 4.2, "fair_value": 5.0,
            "overpay": None, "offer_age": None, "verdict": "hold", "why": "", "threshold": None, "moment": None, "hedge": None, "nudge": None, "self": False, "own": False,
            "legs": [leg(10, "Chiefs"), leg(11, "Bills")]}
def setwl(won, lost=0):
    P["today"] = {"won": won, "cashed": 0, "lost": lost, "back": 0, "cost": 0, "pl": 0}
with sync_playwright() as pw:
    br = pw.chromium.launch()
    for tag, w, reduce, blocked in (("390", 390, False, False), ("320", 320, False, False), ("320_reduced", 320, True, False), ("320_blocked", 320, False, True)):
        # first look (already clean): silent, then a reload: still silent
        setwl(3)
        ctx, pg = ctx_for(br, w, reduce, blocked)
        time.sleep(1.2)
        if "Clean sheet" in toast_text(pg): bad(f"{tag}: first look must be silent")
        pg.evaluate("load('live')"); time.sleep(1.0)
        if "Clean sheet" in toast_text(pg): bad(f"{tag}: a reload on an already clean day must be silent")
        time.sleep(DELAY)
        if "Clean sheet" in toast_text(pg): bad(f"{tag}: a first look must stay silent after the wait too")
        if not blocked:   # that clean day is now remembered: a drop and a climb back on this same day must not celebrate it later
            setwl(1); pg.evaluate("load('live')"); time.sleep(.6); setwl(3); pg.evaluate("load('live')"); time.sleep(DELAY)
            if "Clean sheet" in toast_text(pg): bad(f"{tag}: a day remembered at first look must not celebrate later")
        ctx.close()
        setwl(1); ctx, pg = ctx_for(br, w, reduce, blocked); time.sleep(.8)
        # a fresh look at an unfinished day, then the third win lands while the page is open
        setwl(1); pg.evaluate("load('live')"); time.sleep(.8)
        setwl(3); pg.evaluate("toastHide();load('live')"); time.sleep(1.5)
        if "Clean sheet" in toast_text(pg): bad(f"{tag}: the Clean sheet toast must wait, not land at once")
        pg.evaluate("load('live')")   # a redraw inside the wait must not queue a second one
        if not until(pg, "document.querySelector('#toast.on')&&document.querySelector('#toast').textContent.includes('Clean sheet: 3 wins, no losses today')", 12):
            bad(f"{tag}: the third win with no loss should toast")
        else:
            if re.search(r"\$|\d\.\d\d", toast_text(pg)): bad(f"{tag}: no dollar amount in the toast")
        sw = pg.evaluate("({page:document.documentElement.scrollWidth>window.innerWidth+1})")
        if sw["page"]: bad(f"{tag}: page scrolls sideways")
        mem = pg.evaluate("(()=>{try{return localStorage.getItem('cw_clean')}catch(e){return 'blocked'}})()")
        if not blocked and (not mem or re.search(r"\d\.\d\d", mem)): bad(f"{tag}: only the day is remembered ({mem})")
        pg.evaluate("toastHide()"); setwl(4); pg.evaluate("load('live')"); time.sleep(DELAY)
        if "Clean sheet" in toast_text(pg): bad(f"{tag}: once per day (also not twice from the redraw inside the wait)")
        if pg.errs: bad(f"{tag}: page errors {pg.errs[:2]}")
        ctx.close()
    # a reload inside the wait: the page that reloads is a first look at an already clean day, so it stays silent (and the day was remembered)
    setwl(1); ctx, pg = ctx_for(br, 390); time.sleep(.8)
    setwl(3); pg.evaluate("load('live')"); time.sleep(1.0)
    mem = pg.evaluate("localStorage.getItem('cw_clean')") or ""
    if "2026-12-06" not in mem: bad(f"the day should be remembered when the wait starts ({mem})")
    pg.reload(); pg.wait_for_function("typeof window.load==='function'&&typeof S==='object'", timeout=30000)
    pg.evaluate("go('live')"); pg.wait_for_selector(".tdy", timeout=20000); time.sleep(DELAY + 1)
    if "Clean sheet" in toast_text(pg): bad("a reload inside the wait must not celebrate")
    ctx.close()
    # navigating to another tab during the wait: no toast on the other tab, and none later when coming back (the day stays remembered)
    setwl(1); ctx, pg = ctx_for(br, 390); time.sleep(.8)
    setwl(3); pg.evaluate("toastHide();load('live')"); time.sleep(.8)
    pg.evaluate("go('results')"); time.sleep(DELAY)
    if "Clean sheet" in toast_text(pg): bad("a person who left the Live tab during the wait must not get the Clean sheet toast")
    pg.evaluate("go('live')"); time.sleep(1.0)
    if "Clean sheet" in toast_text(pg): bad("coming back to Live must not replay a skipped Clean sheet toast")
    if "2026-12-06" not in (pg.evaluate("localStorage.getItem('cw_clean')") or ""): bad("the skipped day should stay remembered")
    ctx.close()
    # the real sequence: the third win of the day lands as a bet goes pending -> won; the win toast shows FIRST, Clean sheet follows later
    setwl(2); P["combos"] = [pend_combo("pending")]; ctx, pg = ctx_for(br, 390); time.sleep(.8)
    pg.evaluate("load('live')"); time.sleep(.8)
    setwl(3); P["combos"] = [pend_combo("won")]; pg.evaluate("toastHide();load('live')"); t_win = time.time()
    if not until(pg, "document.querySelector('#toast.on')&&/won \u00b7 \\+\\$/.test(document.querySelector('#toast').textContent)", 4):
        bad(f"the win toast ('won \u00b7 +$') should show first ({toast_text(pg)!r})")
    if "Clean sheet" in toast_text(pg): bad("Clean sheet must not replace the win toast at once")
    if not until(pg, "document.querySelector('#toast.on')&&document.querySelector('#toast').textContent.includes('Clean sheet: 3 wins, no losses today')", 12):
        bad(f"Clean sheet should follow the win toast ({toast_text(pg)!r})")
    elif time.time() - t_win < 4.8: bad(f"Clean sheet came too early ({time.time() - t_win:.1f}s after the win)")
    elif re.search(r"\$|\d\.\d\d", toast_text(pg)): bad("no dollar amount in the Clean sheet toast")
    ctx.close(); P["combos"] = []
    # a loss means no clean sheet
    setwl(1); ctx, pg = ctx_for(br, 320); time.sleep(.8)
    setwl(3, 1); pg.evaluate("load('live')"); time.sleep(DELAY)
    if "Clean sheet" in toast_text(pg): bad("a loss today must not celebrate")
    ctx.close(); br.close()
print("PROBLEMS" if problems else "ALL OK", problems if problems else "")
sys.exit(1 if problems else 0)
