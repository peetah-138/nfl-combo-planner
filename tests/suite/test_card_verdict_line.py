# CHECK: group=page secs=25
"""The Live card's "Smart check" line: what the per-combo chooser says, in plain words; the old fixed-line text is shown small and labelled
"Old rule:". Display only: the page only renders the fields it is sent; nothing is sold or changed."""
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


def combo(verdict="", reason="", gate=False, auto_sells=True, self_sell=False, ch_sell=True, ch_cuthedge=True):
    return {"t": T, "i": 24, "label": "Combo 24", "group": "pending", "kind": "waiting", "sports": ["nfl"],
            "p": .4, "pays": 30.0, "cost": 5.0, "back": 0, "live": True, "hold_value": 10.0, "won_some": True,
            "offer": 9.0, "offer_real": True, "offer_live": None, "fair_value": 10.0, "overpay": None, "offer_age": None,
            "verdict": "hold", "why": "", "threshold": 14.0, "thr_over": False, "ch_sell": ch_sell, "ch_cuthedge": ch_cuthedge, "auto_sells": auto_sells,
            "ch_verdict": verdict, "ch_reason": reason, "ch_gate": gate, "smart_txt": "",
            "smart_profit": "Take profit: The backup rule is in charge while the smarter check is still learning",
            "loss_chip": "Loss cut: off (this league has not earned automatic loss cuts yet)", "moment": None, "hedge": None,
            "nudge": None, "self": self_sell, "own": False, "legs": [leg(0, "yes"), leg(1)]}


def payload(c):
    return {"at": time.time(), "balance": 211.0, "combos": [c], "today": {}, "singles": [], "auto_sell": True,
            "riding": 1, "staked": 5.0, "chance_one": .4, "best": 30.0, "cash_now": 9.0, "hold_value": 10.0,
            "locked": 0, "week_pl": 0.0, "games": [], "risk": None, "todo": [],
            "fresh": {"now": time.time(), "built": time.time() - 2, "scores": 3, "fast": True}}


state = {"p": payload(combo())}
with sync_playwright() as pw:
    br = pw.chromium.launch()
    pg = br.new_page(viewport={"width": 390, "height": 844}, color_scheme="dark")
    errs = []
    pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.route("**/app/api/live*", lambda r: r.fulfill(status=200, content_type="application/json", body=json.dumps(state["p"])))
    pg.goto(B + "/app")
    pg.evaluate("go('live')")
    until(pg, "!!document.querySelector('.trow')", 20)

    def lines(c):
        state["p"] = payload(c); pg.evaluate("load('live',true)"); time.sleep(.8)
        pg.evaluate("S.open={};S.open[%s]=true;renderLive()" % json.dumps(T))
        until(pg, "!!document.querySelector('.trow')", 6)
        return pg.evaluate("""(()=>{const e=document.querySelector('.sslines');return e?{main:(e.querySelector('.chk')||{}).innerText||'',
            old:[...e.querySelectorAll('.old')].map(x=>x.innerText),all:e.innerText}:null})()""")

    r = lines(combo("hold", "holding: nothing else beats holding by more than 5 cents per contract"))
    check("holding: plain main line", r and r["main"] == "Smart check: holding for now \u2014 selling would not beat holding by enough")
    check("holding: old rules kept, labelled, secondary", r and len(r["old"]) == 2 and all(o.startswith("Old rule") for o in r["old"]) and r["old"][0].startswith("Old rule (take profit):") and "Take profit" not in r["old"][0] and "backup rule" in r["old"][0])
    check("holding: main line comes before the old rules", r and r["all"].index("Smart check") < r["all"].index("Old rule"))
    r = lines(combo("hold", "holding: no real offer or hedge to compare with"))
    check("no buyer offer: honest line", r and r["main"] == "Smart check: no buyer offer to compare yet")
    r = lines(combo("hold", "holding: the score feed is stale"))
    check("another hold reason: shown as given", r and r["main"] == "Smart check: the score feed is stale")
    r = lines(combo("hold", "holding: could not work it out (KeyError)"))
    check("error: no exception name, plain words", r and r["main"] == "Smart check: holding \u2014 couldn't read this one right now" and "KeyError" not in r["all"])
    r = lines(combo("hold", "holding: could not read this one right now"))
    check("error (new server text): same plain words", r and r["main"] == "Smart check: holding \u2014 couldn't read this one right now")
    r = lines(combo("sell", "selling now beats holding by 9.0 cents per contract after fees", gate=False))
    check("would sell, league not qualified", r and r["main"] == "Smart check would sell, but this league has not earned live selling yet")
    r = lines(combo("cut", "x", gate=False))
    check("would cut, league not qualified", r and "would cut the loss" in r["main"] and "live cutting losses" in r["main"])
    r = lines(combo("sell", "selling now beats holding by 9.0 cents per contract after fees", gate=True))
    check("would sell, qualified: the chooser's words", r and r["main"] == "Smart check: selling now looks better than holding" and "cents" not in r["main"])
    r = lines(combo("sell", "selling now beats holding by 9.0 cents per contract after fees", gate=True, ch_sell=False))
    check("qualified but per-game selling is off: no sale promised", r and r["main"] == "Smart check says selling looks better, but per-game selling is turned off")
    r = lines(combo("cut", "x", gate=True, ch_cuthedge=False))
    check("qualified cut but per-game cutting/hedging is off: no cut promised", r and r["main"] == "Smart check says cutting the loss looks better, but per-game cut and hedge decisions are turned off")
    r = lines(combo("hedge", "x", gate=True, ch_cuthedge=False))
    check("qualified hedge but per-game cutting/hedging is off: no hedge promised", r and r["main"] == "Smart check says hedging looks better, but per-game cut and hedge decisions are turned off")
    r = lines(combo("cut", "x", gate=True, ch_cuthedge=True))
    check("qualified cut with the switch on: the chooser's words", r and r["main"] == "Smart check: cutting the loss now looks better than holding")
    r = lines(combo("sell", "x", gate=True, auto_sells=False))
    check("qualified but the app is not selling this one", r and "not selling this one for you right now" in r["main"])
    r = lines(combo(""))
    check("no chooser verdict: old text only, unlabelled, no smart check", r and r["main"] == "" and not r["old"] and "Take profit:" in r["all"] and "Old rule" not in r["all"])
    r = lines(combo("hold", "holding: nothing else beats holding by more than 5 cents per contract", self_sell=True))
    check("I'll sell it: no smart check line", r is None or "Smart check" not in r["all"])
    check("no page errors", not errs)
    br.close()
print("FAILED:" if fails else "ALL OK", fails)
if fails:
    print("PROBLEMS", len(fails))   # the runner fails a page test on this word
