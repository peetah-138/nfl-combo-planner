# CHECK: group=page secs=25
"""The Live card's "Smart check" line: what the per-combo chooser says, in plain words; the old fixed-line text is shown behind a small "Why" row
(one plain headline on the card). Display only: the page only renders the fields it is sent; nothing is sold or changed."""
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
        pg.evaluate("S.why={};S.open={};S.open[%s]=true;renderLive()" % json.dumps(T))
        until(pg, "!!document.querySelector('.trow')", 6)
        return pg.evaluate("""(()=>{const e=document.querySelector('.sslines');return e?{main:(e.querySelector('.chk')||{}).innerText||'',
            why:!!e.querySelector('button.why-row'),det:[...e.querySelectorAll('.why-in span')].map(x=>x.textContent),
            all:e.textContent,heads:e.querySelectorAll('.chk').length}:null})()""")

    HOLD = "holding: nothing else beats holding by more than 5 cents per contract"
    r = lines(combo("hold", HOLD))
    check("holding: ONE plain headline", r and r["main"] == "Holding \u2014 selling now would not pay more than waiting" and r["heads"] == 1)
    check("holding: no jargon ('old rule', 'smart check') in the headline", r and "old rule" not in r["main"].lower() and "smart check" not in r["main"].lower())
    check("holding: detail is behind a Why row (smart check first, then the backup rules)", r and r["why"] and r["det"][0].startswith("Smart check: holding for now") and len(r["det"]) == 3 and r["det"][1].startswith("Backup rule (take profit):") and r["det"][2].startswith("Backup rule (loss cut):") and "Old rule" not in r["all"])
    check("collapsed: detail text is not shown", pg.evaluate("(()=>{const w=document.querySelector('.sslines');return !w.classList.contains('open')&&getComputedStyle(w.querySelector('.why-body')).visibility==='hidden'&&!w.innerText.includes('Backup rule')})()"))
    r = lines(combo("hold", "holding: no real offer or hedge to compare with"))
    check("no buyer offer: plain headline", r and r["main"] == "Holding \u2014 no one has offered to buy it yet" and r["det"][0] == "Smart check: no buyer offer to compare yet")
    r = lines(combo("hold", "holding: the score feed is stale"))
    check("can't judge (stale score): plain headline naming the backup rules", r and r["main"] == "The smart check can't judge this one yet \u2014 the backup rules decide when to sell" and r["det"][0].startswith("Smart check: can't judge this one yet"))
    for why in ("the league is not known well enough to judge", "a spread, total or other kind of pick is not judged yet", "no fresh score for a game still to play", "no chance of winning is known", "smart sell is off, or it cannot tell yet how risky this bet is", "what was paid per contract is unknown"):
        r = lines(combo("hold", "holding: " + why))
        check("can't judge (" + why[:24] + "): same plain headline", r and r["main"] == "The smart check can't judge this one yet \u2014 the backup rules decide when to sell")
    r = lines(combo("hold", "holding: something else entirely"))
    check("another hold reason: shown as given", r and r["main"] == "Holding \u2014 something else entirely")
    r = lines(combo("hold", "holding: could not work it out (KeyError)"))
    check("error: no exception name, plain words", r and r["main"] == "Holding \u2014 couldn't check this one just now" and "KeyError" not in r["all"])
    r = lines(combo("hold", "holding: could not read this one right now"))
    check("error (new server text): same plain words", r and r["main"] == "Holding \u2014 couldn't check this one just now")
    r = lines(combo("sell", "selling now beats holding by 9.0 cents per contract after fees", gate=False))
    check("would sell, league not qualified", r and r["main"] == "Holding \u2014 selling looks better, but this league isn't cleared for it yet" and r["det"][0].startswith("Smart check would sell"))
    r = lines(combo("cut", "x", gate=False))
    check("would cut, league not qualified", r and "cutting the loss looks better" in r["main"] and "isn't cleared" in r["main"])
    r = lines(combo("sell", "selling now beats holding by 9.0 cents per contract after fees", gate=True))
    check("would sell, qualified: the chooser's words", r and r["main"] == "Selling now looks better than holding" and "cents" not in r["main"])
    r = lines(combo("sell", "selling now beats holding by 9.0 cents per contract after fees", gate=True, ch_sell=False))
    check("qualified but per-game selling is off: no sale promised", r and r["main"] == "Selling looks better, but game-by-game selling is turned off")
    r = lines(combo("cut", "x", gate=True, ch_cuthedge=False))
    check("qualified cut but per-game cutting/hedging is off: no cut promised", r and r["main"] == "Cutting the loss looks better, but game-by-game cut and hedge decisions are turned off")
    r = lines(combo("hedge", "x", gate=True, ch_cuthedge=False))
    check("qualified hedge but per-game cutting/hedging is off: no hedge promised", r and r["main"] == "Hedging looks better, but game-by-game cut and hedge decisions are turned off")
    r = lines(combo("cut", "x", gate=True, ch_cuthedge=True))
    check("qualified cut with the switch on: the chooser's words", r and r["main"] == "Cutting the loss now looks better than holding")
    r = lines(combo("hedge", "x", gate=True))
    check("qualified hedge: the chooser's words", r and r["main"] == "Hedging now looks better than holding")
    r = lines(combo("sell", "x", gate=True, auto_sells=False))
    check("qualified but the app is not selling this one", r and "isn't selling this one for you right now" in r["main"])
    r = lines(combo(""))
    check("no chooser verdict: neutral headline, backup rules only behind Why, unlabelled as old", r and r["main"] == "Smart sell is watching this one" and r["why"] and len(r["det"]) == 2 and r["det"][0].startswith("Take profit:") and r["det"][1].startswith("Loss cut:") and "Old rule" not in r["all"] and "Smart check" not in r["all"])
    c = combo("hold", HOLD); c["loss_chip"] = "Loss cut: " + c["smart_profit"].split(": ", 1)[1]
    r = lines(c)
    check("identical backup-rule lines are shown once, under both names", r and len(r["det"]) == 2 and r["det"][1].startswith("Backup rule (take profit and loss cut):"))
    r = lines(combo("hold", "holding: nothing else beats holding by more than 5 cents per contract", self_sell=True))
    check("I'll sell it: no smart check line", r is None or "Smart check" not in r["all"])

    # the Why row: tap opens/closes in place, smoothly; a redraw keeps it open; the row tap does not open the card
    lines(combo("hold", HOLD)); pg.evaluate("S.open={};renderLive()"); time.sleep(.3)
    st = lambda: pg.evaluate("""(()=>{const w=document.querySelector('.sslines'),b=w.querySelector('.why-row'),y=w.querySelector('.why-body');
        return {open:w.classList.contains('open'),exp:b.getAttribute('aria-expanded'),vis:getComputedStyle(y).visibility,h:y.getBoundingClientRect().height,card:!!document.querySelector('.exp'),
        txt:w.innerText}})()""")
    pg.emulate_media(color_scheme="dark", reduced_motion="no-preference"); pg.evaluate("document.documentElement.removeAttribute('data-motion')")   # the harness calms motion by default; turn it on for this part
    s0 = st(); check("closed to start", s0["exp"] == "false" and s0["vis"] == "hidden" and s0["h"] < 1 and not s0["card"])
    pg.click(".sslines .why-row"); time.sleep(.08)
    mid = st(); time.sleep(.6); s1 = st()
    check("tap opens it: expanded, visible, taller, card not toggled", s1["open"] and s1["exp"] == "true" and s1["vis"] == "visible" and s1["h"] > 20 and not s1["card"] and "Backup rule" in s1["txt"])
    check("it animates (mid-way height between closed and open)", s0["h"] <= mid["h"] <= s1["h"] and mid["h"] < s1["h"])
    pg.evaluate("renderLive()"); time.sleep(.2)
    check("a redraw keeps it open", st()["open"])
    check("no counting-up numbers inside the reason area", pg.evaluate("document.querySelectorAll('.sslines [data-num]').length") == 0)
    check("fits at 390px: no sideways scroll", pg.evaluate("document.documentElement.scrollWidth<=document.documentElement.clientWidth"))
    check("Why row tap target is at least 44px tall", pg.evaluate("document.querySelector('.why-row').getBoundingClientRect().height")>=43.5)
    pg.click(".sslines .why-row"); time.sleep(.6)
    s2 = st(); check("second tap closes it", not s2["open"] and s2["exp"] == "false" and s2["vis"] == "hidden" and s2["h"] < 1)
    # light theme: headline and detail colours come from the theme (readable, not the dark values)
    pg.click(".sslines .why-row"); time.sleep(.6)
    dark = pg.evaluate("getComputedStyle(document.querySelector('.sslines .chk')).color+'|'+getComputedStyle(document.querySelector('.why-in span')).color")
    pg.emulate_media(color_scheme="light", reduced_motion="no-preference"); pg.evaluate("document.documentElement.dataset.theme='light'"); time.sleep(.3)
    light = pg.evaluate("getComputedStyle(document.querySelector('.sslines .chk')).color+'|'+getComputedStyle(document.querySelector('.why-in span')).color")
    check("light theme re-colours the reason area", dark != light)
    # reduced motion: no transition on the open/close
    pg.emulate_media(reduced_motion="reduce"); time.sleep(.2)
    check("(the motion kill switch is off, so the next check is the css alone)", pg.evaluate("document.documentElement.dataset.motion") is None)
    rm = pg.evaluate("[getComputedStyle(document.querySelector('.why-body')).transitionDuration,getComputedStyle(document.querySelector('.why-chev')).transitionDuration]")
    check("reduced motion: the open/close does not animate", all(float(x.rstrip('s')) == 0 for x in rm[0].split(',') + rm[1].split(',')))
    check("no page errors", not errs)
    br.close()
print("FAILED:" if fails else "ALL OK", fails)
if fails:
    print("PROBLEMS", len(fails))   # the runner fails a page test on this word
