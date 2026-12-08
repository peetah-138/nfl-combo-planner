# CHECK: group=page secs=25
"""(#222) The Live card only says the app will or may sell when it really can: `auto_sells` (Auto cash-out on, bet not set to "I'll sell it",
not paused) and not a full-slate ticket. Otherwise the sell line is shown as plain information. Display only; nothing is sold or changed."""
import sys, os, time, threading, json
exec(open("test_webapp_pw.py").read().split('sys.argv = ["combo_watcher.py", "--webapp"]')[0])
sys.argv = ["combo_watcher.py", "--webapp"]
import importlib.util
spec = importlib.util.spec_from_file_location("W", "wtest/combo_watcher.py")
W = importlib.util.module_from_spec(spec); spec.loader.exec_module(W)
threading.Thread(target=W.webapp_main, daemon=True).start(); __import__("upwait").wait_up()
B = "http://127.0.0.1:" + os.environ.get("CW_WEBAPP_PORT", "8766")
from playwright.sync_api import sync_playwright
import requests

T = "KXMVENFLMULTIGAMEEXTENDED-S2026COMBO24"
MAY = "the Mac may still sell early if selling now beats holding"
fails = []


def check(name, cond):
    print(("PASS " if cond else "FAIL ") + name)
    if not cond:
        fails.append(name)
        print("PROBLEM:", name)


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


def combo(ch_sell, threshold, auto_sells=True, fullslate=None):
    d = {"t": T, "i": 24, "label": "Combo 24", "group": "pending", "kind": "waiting", "sports": ["nfl"],
            "p": .4, "pays": 30.0, "cost": 5.0, "back": 0, "live": True, "hold_value": 10.0, "won_some": True,
            "offer": 9.0, "offer_real": True, "offer_live": None, "fair_value": 10.0, "overpay": None, "offer_age": None,
            "verdict": "hold", "why": "", "threshold": threshold, "thr_over": False, "ch_sell": ch_sell, "auto_sells": auto_sells, "moment": None, "hedge": None,
            "nudge": None, "self": False, "own": False, "legs": [leg(0, "yes"), leg(1)]}
    if fullslate is not None:
        d["fullslate"] = fullslate
    return d


def payload(c):
    return {"at": time.time(), "balance": 211.0, "combos": [c], "today": {}, "singles": [], "auto_sell": True,
            "riding": 1, "staked": 5.0, "chance_one": .4, "best": 30.0, "cash_now": 9.0, "hold_value": 10.0,
            "locked": 0, "week_pl": 0.0, "games": [], "risk": None, "todo": [],
            "fresh": {"now": time.time(), "built": time.time() - 2, "scores": 3, "fast": True}}


state = {"p": payload(combo(True, 14.0))}
with sync_playwright() as pw:
    br = pw.chromium.launch()
    pg = br.new_page(viewport={"width": 390, "height": 844}, color_scheme="dark")
    errs = []
    pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.route("**/app/api/live*", lambda r: r.fulfill(status=200, content_type="application/json", body=json.dumps(state["p"])))
    pg.goto(B + "/app")
    pg.evaluate("go('live')")
    until(pg, "!!document.querySelector('.trow')", 20)

    def card_text(c):
        state["p"] = payload(c); pg.evaluate("load('live',true)"); time.sleep(.8)
        pg.evaluate("S.open={};S.open[%s]=true;renderLive()" % json.dumps(T))
        until(pg, "!!document.querySelector('.acts .s')", 6)
        return pg.evaluate("(document.querySelector('.acts .s')||{}).innerText||''")

    t = card_text(combo(True, 14.0))
    check("selling on: names the line and the early sale", "sells once the offer reaches" in t and "may sell early" in t)
    t = card_text(combo(False, 14.0, auto_sells=False))
    check("selling off or hands-off: no promise to sell", "sells once" not in t and "may sell" not in t and "sell early" not in t and "not selling this one for you" in t)
    t = card_text(combo(True, None, auto_sells=False))
    check("selling off, early-sale flag stale: still no early-sale words", "may still sell" not in t and "sell early" not in t)
    t = card_text(combo(True, 14.0, fullslate=True))
    check("full-slate ticket: no promise to sell", "sells once" not in t and "may sell" not in t and "sell early" not in t)
    t = card_text(combo(True, 14.0, fullslate=False))
    check("frozen ticket: no promise to sell", "sells once" not in t and "may sell" not in t and "sell early" not in t)
    check("no page errors", not errs)
    br.close()
print("FAILED:" if fails else "ALL OK", fails)
if fails:
    print("PROBLEMS", len(fails))   # the runner fails a page test on this word
