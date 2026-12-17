# CHECK: group=page secs=25
"""The restart gap in a real browser: while the Mac's planner is restarting, an API read the hub cannot pass on is a 503 (JSON saying
"starting", or an HTML page). The Live screen must keep its last good data (with the stale note), and the starting answer must never be
stored in S.live nor in the local cache the page reloads from. Scripted /app/api/live answers; nothing real is touched."""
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

T = "KXMVENFLMULTIGAMEEXTENDED-S2026HEDGE1"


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


def leg(i, res=None):
    return {"ticker": f"KXNFLGAME-26NOV29T{i:02d}-T{i:02d}", "name": f"Team {i}", "opp": f"Rival {i}", "chance": .67,
            "live": None, "res": res, "state": "done" if res else "pre", "phase": "", "note": "", "short": "",
            "score": "", "sc": None, "src": "", "starts": "Sun 9:30 AM", "sport": "nfl", "side": "yes", "url": ""}


def combo(dismissed=False):
    return {"t": T, "i": 3, "label": "Chicago + Las Vegas", "group": "pending", "kind": "waiting", "sports": ["nfl"],
            "p": .4, "pays": 7.45, "cost": 2.0, "back": 0, "live": False, "hold_value": 3.41, "hold_ce": 3.41, "won_some": True,
            "offer": 3.39, "offer_real": False, "offer_live": None, "fair_value": 3.41, "overpay": None, "offer_age": None,
            "verdict": "hold", "why": "", "threshold": 3.46, "moment": None, "nudge": None, "self": False, "own": False,
            "hedge": {"name": "Cleveland", "cost": 7.45, "locked": 3.11, "price": .5, "done": 0}, "hedge_dismissed": dismissed,
            "legs": [leg(0, "yes"), leg(1, "yes"), leg(2)]}


def payload(c):
    return {"at": time.time(), "balance": 211.0, "combos": [c], "today": {}, "singles": [], "auto_sell": True,
            "riding": 1, "staked": 2.0, "chance_one": .4, "best": 7.45, "cash_now": 3.39, "hold_value": 3.41,
            "locked": 0, "week_pl": 0.0, "games": [], "risk": None, "todo": [],
            "fresh": {"now": time.time(), "built": time.time() - 2, "scores": 3, "fast": True}}



fails = []


def check(name, cond):
    print(("PASS " if cond else "FAIL ") + name)
    if not cond:
        fails.append(name)


mode = {"m": "ok"}


def live(route):
    if mode["m"] == "ok":
        route.fulfill(status=200, content_type="application/json", body=json.dumps(payload(combo())))
    elif mode["m"] == "json":
        route.fulfill(status=503, content_type="application/json", body=json.dumps(
            {"ok": False, "starting": True, "msg": "The planner is starting on your Mac.", "error": "The planner is starting on your Mac."}))
    else:
        route.fulfill(status=503, content_type="text/html; charset=utf-8", body="<!doctype html><body>The planner is starting on your Mac.")


with sync_playwright() as pw:
    br = pw.chromium.launch()
    ctx = br.new_context(viewport={"width": 390, "height": 844})
    pg = ctx.new_page(); errs = []
    pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.route("**/app/api/live*", live)
    pg.goto(B + "/app")
    pg.evaluate("go('live')")
    check("the Live screen shows the good data first", until(pg, "!!(S.live&&S.live.combos&&S.live.combos.length===1)&&document.querySelector('main').innerText.includes('Chicago')", 20))
    for m in ("json", "html"):
        mode["m"] = m
        pg.evaluate("load('live',true).catch(()=>{})")
        time.sleep(1.2)
        check(f"{m} 503: S.live is still the last good data", pg.evaluate("!!(S.live&&S.live.combos&&S.live.combos.length===1&&!S.live.starting)"))
        check(f"{m} 503: the local cache never holds the starting answer",
              pg.evaluate("(()=>{const x=localStorage.getItem('cw_c_live')||'';return x.includes('Chicago')&&!x.includes('starting')})()"))
        txt = pg.evaluate("document.querySelector('main').innerText")
        check(f"{m} 503: the screen still shows the combo, with no NaN", "Chicago" in txt and "NaN" not in txt)
        check(f"{m} 503: the page says the data is older", pg.evaluate("!!(S.stale&&S.stale.live)"))
    mode["m"] = "ok"
    pg.evaluate("load('live',true)")
    check("when the planner is back the stale mark clears", until(pg, "!(S.stale&&S.stale.live)", 8))
    check("no page errors", not errs)
    br.close()
if fails:
    sys.exit(1)
