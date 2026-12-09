# CHECK: group=page secs=25
"""Release-176 follow-ups on the page and the settings save (no real engine build, nothing real is touched):
(1) the Live card says "the Mac may still sell early if selling now beats holding" only when the Mac says the per-game sale is live for that
combo (`ch_sell`), with and without a sell line, and stays on the plain wording otherwise;
(2) Settings shows the read-only double-down line (#chddline) with the Mac's own words;
(3) a saved on/off setting takes only a real JSON true/false: the text "false", 0, 1 and null are ignored (bool("false") used to turn it ON)."""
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


def combo(ch_sell, threshold):
    return {"t": T, "i": 24, "label": "Combo 24", "group": "pending", "kind": "waiting", "sports": ["nfl"],
            "p": .4, "pays": 30.0, "cost": 5.0, "back": 0, "live": True, "hold_value": 10.0, "won_some": True,
            "offer": 9.0, "offer_real": True, "offer_live": None, "fair_value": 10.0, "overpay": None, "offer_age": None,
            "verdict": "hold", "why": "", "threshold": threshold, "thr_over": False, "ch_sell": ch_sell, "auto_sells": True, "moment": None, "hedge": None,
            "nudge": None, "self": False, "own": False, "legs": [leg(0, "yes"), leg(1)]}


def payload(c):
    return {"at": time.time(), "balance": 211.0, "combos": [c], "today": {}, "singles": [], "auto_sell": True,
            "riding": 1, "staked": 5.0, "chance_one": .4, "best": 30.0, "cash_now": 9.0, "hold_value": 10.0,
            "locked": 0, "week_pl": 0.0, "games": [], "risk": None, "todo": [],
            "fresh": {"now": time.time(), "built": time.time() - 2, "scores": 3, "fast": True}}


state = {"p": payload(combo(True, 14.0))}
DD_TEXT = "Per-game double down: buying more in NBA, where its own results have beaten simply holding."

with sync_playwright() as pw:
    br = pw.chromium.launch()
    pg = br.new_page(viewport={"width": 390, "height": 844}, device_scale_factor=2, color_scheme="dark")
    errs = []
    pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.route("**/app/api/live*", lambda r: r.fulfill(status=200, content_type="application/json", body=json.dumps(state["p"])))

    def settings_route(route):
        if route.request.method != "GET":
            return route.continue_()
        r = route.fetch()
        d = r.json()
        d["chooser_doubledown"] = {"on": True, "text": DD_TEXT}      # the Mac's own words for the live double down
        route.fulfill(response=r, body=json.dumps(d))
    pg.route("**/app/api/settings*", settings_route)
    pg.goto(B + "/app")
    pg.evaluate("go('live')")
    until(pg, "!!document.querySelector('.trow')", 20)

    def card_text():
        pg.evaluate("S.open={};S.open[%s]=true;renderLive()" % json.dumps(T))
        until(pg, "!!document.querySelector('.acts .s')", 6)
        return pg.evaluate("(document.querySelector('.acts .s')||{}).innerText||''")

    t1 = card_text()
    check("per-game sale live + a sell line: the card names the line AND the early sale", "sells once the offer reaches" in t1 and "or the Mac may sell early if selling now beats holding" in t1)
    state["p"] = payload(combo(True, None)); pg.evaluate("load('live',true)"); time.sleep(.8)
    t2 = card_text()
    check("per-game sale live, no sell line: 'the Mac may still sell early if selling now beats holding'", MAY in t2 and "sells once" not in t2)
    state["p"] = payload(combo(False, 14.0)); pg.evaluate("load('live',true)"); time.sleep(.8)
    t3 = card_text()
    check("per-game sale NOT live: plain line only, no early-sale words", "sells once the offer reaches" in t3 and "may still sell" not in t3 and "sell early" not in t3)
    state["p"] = payload(combo(False, None)); pg.evaluate("load('live',true)"); time.sleep(.8)
    t4 = card_text()
    check("per-game sale NOT live, no line: no early-sale words", "may still sell" not in t4 and "sell early" not in t4)

    pg.evaluate("go('settings')")
    check("Settings shows the double-down line with the Mac's words", until(pg, "!!document.querySelector('#chddline')", 20)
          and pg.evaluate("document.querySelector('#chddline').textContent.trim()") == DD_TEXT)
    check("no page errors", not errs)
    br.close()

# the settings save: on/off only from a real true/false
H = {"X-CW": "x"}


def post(vals):
    return requests.post(B + "/app/api/settings", headers=H, json={"lg": "nba", "values": vals}).json()


def val(k):
    return requests.get(B + "/app/api/settings?lg=nba", headers=H).json().get("values", {}).get(k)


K = "size_auto"
post({K: True})
check("a real true is saved", val(K) is True)
for bad in ("false", "False", "0", "", 0, None, [], {}, 2.5):
    post({K: bad})
    check("an on/off setting ignores %r (stays ON)" % (bad,), val(K) is True)
post({K: False})
check("a real false is saved", val(K) is False)
for bad in ("true", "1", 1, "on"):
    post({K: bad})
    check("an on/off setting ignores %r (stays OFF)" % (bad,), val(K) is False)
post({K: True})
check("a real true turns it back on", val(K) is True)
sl0 = val("stop_loss")
post({"stop_loss": "false" if sl0 else "true"})
check("the older stop_loss on/off is also real-true/false only (text ignored)", val("stop_loss") == sl0)
post({"safer_count": 3})
check("number settings still save numbers", val("safer_count") == 3)
print("FAILED:" if fails else "ALL OK", fails)
if fails:
    print("PROBLEMS", len(fails))   # the runner fails a page test on this word
