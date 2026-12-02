# CHECK: group=page secs=25
"""The "Auto" chip on bets full auto bought: shown on Live rows, the combo page and Results history rows only for markets the
Mac lists in `fa`, absent otherwise, no sideways scroll at 390px, dark and light. Scripted /app/api answers; nothing real is
touched."""
import sys, os, time, threading, json
exec(open("test_webapp_pw.py").read().split('sys.argv = ["combo_watcher.py", "--webapp"]')[0])
sys.argv = ["combo_watcher.py", "--webapp"]
import importlib.util
spec = importlib.util.spec_from_file_location("W", "wtest/combo_watcher.py")
W = importlib.util.module_from_spec(spec); spec.loader.exec_module(W)
threading.Thread(target=W.webapp_main, daemon=True).start(); __import__("upwait").wait_up()
B = "http://127.0.0.1:" + os.environ.get("CW_WEBAPP_PORT", "8766")
from playwright.sync_api import sync_playwright

TA = "KXMVENFLMULTIGAMEEXTENDED-S2026COMBO24"
TB = "KXMVENFLMULTIGAMEEXTENDED-S2026COMBO25"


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


def leg(i):
    return {"ticker": f"KXNFLGAME-26NOV29T{i:02d}-T{i:02d}", "name": f"Team {i}", "opp": f"Rival {i}", "chance": .67, "live": None,
            "res": None, "state": "pre", "phase": "", "note": "", "short": "", "score": "", "sc": None, "src": "",
            "starts": "Sun 9:30 AM", "sport": "nfl", "side": "yes", "url": ""}


def combo(t, i):
    return {"t": t, "i": i, "label": f"Combo {i}", "group": "pending", "kind": "waiting", "sports": ["nfl"], "p": .2, "pays": 30.0,
            "cost": 5.0, "back": 0, "live": False, "hold_value": 4.85, "offer": 4.1, "offer_real": False, "offer_live": None,
            "verdict": "hold", "why": "", "threshold": None, "moment": None, "hedge": None, "nudge": None, "self": False,
            "own": False, "legs": [leg(i), leg(i + 1)]}


def live(fa):
    return {"at": time.time(), "balance": 211.0, "combos": [combo(TA, 24), combo(TB, 25)], "today": {}, "singles": [],
            "auto_sell": True, "riding": 2, "staked": 10.0, "chance_one": .2, "best": 60.0, "cash_now": 8.0, "hold_value": 9.7,
            "locked": 0, "week_pl": 0.0, "games": [], "risk": None, "todo": [], "fa": fa,
            "fresh": {"now": time.time(), "built": time.time() - 2, "scores": 3, "fast": True}}


def hist(t):
    return {"t": t, "status": "won", "cost": 5.0, "back": 30.0, "pl": 25.0, "pays": 30.0, "week": "2026-W47", "day": "2026-11-23",
            "bought": "2026-11-22", "cashed": "2026-11-23", "picks": ["Team 1", "Team 2"], "sports": ["nfl"]}


state = {"fa": [TA]}
fails = []


def check(name, cond):
    print(("PASS " if cond else "FAIL ") + name)
    if not cond:
        fails.append(name)


CHIP = "document.querySelectorAll('.trow .fachip').length"
with sync_playwright() as pw:
    br = pw.chromium.launch()
    for scheme in ("dark", "light"):
        state["fa"] = [TA]
        pg = br.new_page(viewport={"width": 390, "height": 844}, color_scheme=scheme)
        errs = []
        pg.on("pageerror", lambda e: errs.append(str(e)))
        pg.route("**/app/api/live*", lambda r: r.fulfill(status=200, content_type="application/json", body=json.dumps(live(state["fa"]))))
        pg.route("**/app/api/combo*", lambda r: r.fulfill(status=200, content_type="application/json", body=json.dumps(
            {"combo": combo(TA, 24), "history": {"offers": [], "ticks": {}}})))
        pg.route("**/app/api/results*", lambda r: r.fulfill(status=200, content_type="application/json", body=json.dumps(
            {"balance": 211.0, "settled": 2, "won": 2, "cashed": 0, "staked": 10.0, "returned": 60.0, "pl": 50.0, "roi": 5.0,
             "best": 25.0, "weeks": [], "history": [hist(TA), hist(TB)], "fa": list(state["fa"])})))
        pg.goto(B + "/app")
        pg.evaluate("go('live')")
        until(pg, "document.querySelectorAll('.trow').length>=2", 20)
        check(f"{scheme}: the full-auto combo has the chip, the other does not", pg.evaluate(CHIP) == 1 and pg.evaluate(
            "!!document.querySelector('.trow[data-t=\"%s\"] .fachip')&&!document.querySelector('.trow[data-t=\"%s\"] .fachip')" % (TA, TB)))
        check(f"{scheme}: the chip says Auto and explains itself", pg.evaluate(
            "(()=>{const e=document.querySelector('.trow .fachip');return e.textContent.includes('Auto')&&e.textContent.includes('bought by full auto')&&e.querySelector('[aria-hidden=true]')&&e.title==='Bought by full auto'})()"))
        check(f"{scheme}: no sideways scroll", not pg.evaluate("document.documentElement.scrollWidth>innerWidth+1"))
        pg.evaluate("openCombo(%s)" % json.dumps(TA))
        until(pg, "!!document.querySelector('#sheet .fachip')", 8)
        check(f"{scheme}: the combo page shows it", pg.evaluate("!!document.querySelector('#sheet .fachip')"))
        pg.evaluate("closeModal()")
        pg.evaluate("go('results')")
        until(pg, "!!document.querySelector('.hrow2')", 15)
        check(f"{scheme}: Results history marks only the full-auto bet", pg.evaluate(
            "document.querySelectorAll('.hrow2').length>=2&&document.querySelectorAll('.hrow2 .fachip').length===1"))
        check(f"{scheme}: no sideways scroll on Results", not pg.evaluate("document.documentElement.scrollWidth>innerWidth+1"))
        # regression: the chip's styles must never leak onto the Full auto card (class "fa") on Results or Settings
        chip_css = pg.evaluate("(()=>{const e=document.querySelector('.hrow2 .fachip');const c=getComputedStyle(e);"
                               "return {r:c.borderRadius,bg:c.backgroundColor,ws:c.whiteSpace}})()")
        # (#756) the card is drawn by the real Results and Settings screens (not dropped on the bare page)
        FA = ("{ok:true,on:true,gate_ready:true,blockers:[],free:50,bank:211,spent:5,open:1,max_open:6,streak:0,streak_limit:3,loss_today:0,day_loss:25,cap:50,"
              "limits:{cap:50,max_open:6,streak:3,day_loss:25},lessons:{switch:true,week:%s,%slog:[],learned:[],frozen:['r1'],"
              "recs:[{rec:'r1',name:'Spend',state:'ok'},{rec:'r2',name:'Bar',state:'ok'}]}}")
        for where, full, view, setter in (("Results", False, "results", "S.res.full_auto"), ("Settings", True, "settings", "S.set.full_auto")):
            pg.evaluate("go('%s')" % view)
            until(pg, "!!(S.%s)&&S.view==='%s'" % ("res" if view == "results" else "set", view), 15)
            for label, week, flag, bold in (("flag says quiet", "'This week I made no changes.'", "week_quiet:true,", False),
                                            ("flag says changes", "'This week I made 2 changes.'", "week_quiet:false,", True),
                                            ("no flag, old text match", "'This week I made no changes.'", "", False)):
                card = pg.evaluate("""(a)=>{%s=eval('('+a+')');render();
                  const e=document.querySelector('#main .card.fa');if(!e)return null;const c=getComputedStyle(e);
                  const b=getComputedStyle(e.querySelector('.m'));const btn=[...e.querySelectorAll('button[data-rec]')].map(x=>x.textContent.trim()+'|'+x.getAttribute('aria-label'));
                  return {cls:e.className,r:c.borderRadius,bg:c.backgroundColor,ws:c.whiteSpace,fw:c.fontWeight,
                          before:getComputedStyle(e,'::before').content,wide:e.scrollWidth>e.clientWidth+1,page:document.documentElement.scrollWidth>innerWidth+1,
                          bws:b.whiteSpace,weekbold:!!e.querySelector('.fawk b'),btn:btn,inMain:!!document.querySelector('#main .card.fa')}}""" % setter,
                                  FA % (week, flag))
                check(f"{scheme}: Full auto card is drawn by the real {where} screen ({label})", bool(card) and card["inMain"])
                if not card:
                    continue
                check(f"{scheme}: Full auto card on {where} does not get the Auto chip's styles ({label})",
                      card["r"] != chip_css["r"] and card["bg"] != chip_css["bg"] and card["ws"] != "nowrap" and card["before"] in ("none", "normal")
                      and card["fw"] != "700")
                check(f"{scheme}: Full auto card on {where} wraps, no sideways scroll at 390px ({label})", not card["wide"] and not card["page"] and card["bws"] != "nowrap")
                check(f"{scheme}: weekly line on {where} bold={bold} ({label})", card["weekbold"] == bold)
            if full:
                check(f"{scheme}: Settings uses Pause/Resume, never Freeze/Unfreeze", card["btn"] == ["Resume this|Resume Spend", "Pause this|Pause Bar"])
        # (#755) a failed refresh keeps the drawing and says so quietly; the next good refresh clears it
        pg.evaluate("go('live')")
        until(pg, "document.querySelectorAll('.trow').length>=2", 15)
        pg.route("**/app/api/live*", lambda r: r.fulfill(status=500, body="no"))
        pg.evaluate("load('live')")
        check(f"{scheme}: failed refresh keeps the rows and shows the quiet stale note", until(pg, "!!document.querySelector('#stalenote')&&document.querySelectorAll('.trow').length>=2", 8)
              and "last update" in pg.inner_text("#stalenote").lower())
        pg.route("**/app/api/live*", lambda r: r.fulfill(status=200, content_type="application/json", body=json.dumps(live(state["fa"]))))
        pg.evaluate("load('live')")
        check(f"{scheme}: the stale note goes away after a good refresh", until(pg, "!document.querySelector('#stalenote')", 8))
        pg.evaluate("go('results')")
        until(pg, "!!document.querySelector('.hrow2')", 15)
        # Results paints its cached copy first, so a refetch can still be in flight here and would put the old fa back after
        # the clear below; make every later scripted answer say "none" too, so the order of arrival cannot matter
        state["fa"] = []
        pg.evaluate("S.live.fa=[];S.res.fa=[]")
        time.sleep(.5)
        pg.evaluate("S.live.fa=[];S.res.fa=[]")
        check(f"{scheme}: no chip when the Mac proves none", pg.evaluate("faChip(%s)===''" % json.dumps(TA)))
        check(f"{scheme}: no JS errors", not errs)
        if errs:
            print(errs)
        pg.close()
    br.close()

if fails:
    print("PROBLEMS:", "; ".join(fails))
else:
    print("PASS full-auto chip on bets")
