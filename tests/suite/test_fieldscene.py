# CHECK: group=page secs=12
"""Live scenes, soccer pitch and baseball diamond (watcher/spa/scenes.js). Display only; the game answer is scripted. Each scene
renders only from the data it is given: the clock and card pips only when sent, lit bases / outs / count only when sent, no scene
when the feed gave none, no sideways scroll on a phone, and no animation under prefers-reduced-motion."""
import sys, os, time, threading, json
exec(open("test_webapp_pw.py").read().split('sys.argv = ["combo_watcher.py", "--webapp"]')[0])
sys.argv = ["combo_watcher.py", "--webapp"]
import importlib.util
spec = importlib.util.spec_from_file_location("W", "wtest/combo_watcher.py")
W = importlib.util.module_from_spec(spec); spec.loader.exec_module(W)
real_load = W.load_engine
bets = []


def load():
    A = real_load()
    A.fetch_account = lambda max_age=60, every_league=False: (bets, 211.03, "test")
    A.fetch_results = lambda t: {}
    A.resting_sells = lambda: {}
    return A


W.load_engine = load
threading.Thread(target=W.webapp_main, daemon=True).start(); __import__("upwait").wait_up()   # waits for the port (was a fixed 3 s)
B = "http://127.0.0.1:" + os.environ.get("CW_WEBAPP_PORT", "8766")
from playwright.sync_api import sync_playwright

TKS = "KXEPLGAME-26DEC12ARSCHE-ARS"
TKM = "KXMLBGAME-26DEC12BOSNYY-NYY"
state = {"g": None}


def game(tk, sport, scene, me=2, opp=1):
    return {"leg": {"ticker": tk, "t": tk, "sport": sport, "state": "live", "phase": "on", "on": True, "name": "Home", "opp": "Away",
                    "kind": "win", "chance": .5, "live": .5, "side": "yes",
                    "sc": {"abbr": "HOM", "opp_abbr": "AWY", "me": me, "opp": opp, "detail": "H2 67'"}},
            "combos": [], "story": {"ticks": [{"ts": time.time() - 60 * i, "chance": .5} for i in range(4)], "plays": []},
            "whatif": None, "detail": None, "scene": scene, "fresh": {"now": time.time(), "built": time.time() - 2, "scores": 3, "fast": True}}


SOC = {"sport": "soccer", "home": "HOM", "away": "AWY", "minute": 67, "extra": 0, "clock": "67'", "ht": False, "goals": 3,
       "reds": {"home": 0, "away": 1}, "yellows": {"home": 1, "away": 0}, "last": None}
MLB = {"sport": "mlb", "home": "NYY", "away": "BOS", "inning": 7, "half": "bot", "bases": [True, False, True], "outs": 2,
       "balls": 3, "strikes": 1, "runs": 5}


def answer(route):
    route.fulfill(status=200, content_type="application/json", body=json.dumps(state["g"]))


def until(pg, js, secs=10):
    end = time.time() + secs
    while time.time() < end:
        try:
            if pg.evaluate(js):
                return True
        except Exception:
            pass
        time.sleep(.15)
    return False


def open_game(pg, tk, g, sel):
    state["g"] = g
    pg.goto(B + "/app"); time.sleep(.5)
    pg.evaluate(f"openGame('{tk}')")
    return until(pg, "!!document.querySelector('#sheet .board2')") and (sel is None or until(pg, f"!!document.querySelector('{sel}')", 4))


def redraw(pg, g):
    state["g"] = g; pg.evaluate("S.gameSig=null;drawGame()")


def run(pg, label):
    probs = []
    pg.route("**/app/api/game*", answer)
    if not open_game(pg, TKS, game(TKS, "soccer", SOC), "#sheet .scn-sc .scn-pitch"):
        return [label + ": pitch didn't render"]
    t = pg.evaluate("document.querySelector('#sheet .scn-badge').innerText.trim()")
    if t != "67'":
        probs.append(label + ": match clock wrong: " + repr(t))
    if not pg.evaluate("document.querySelectorAll('#sheet .scn-cd.r').length===1&&document.querySelectorAll('#sheet .scn-cd.y').length===1"):
        probs.append(label + ": card pips wrong")
    if not pg.evaluate("document.querySelector('#sheet .scn-sc').classList.contains('hasred')"):
        probs.append(label + ": red-card mark missing")
    w = pg.evaluate("document.querySelector('#sheet .scn-mfill').style.width")
    if w != "74.4%":
        probs.append(label + ": clock rail wrong: " + repr(w))
    # the feed lacks the event list: clock only, no pips
    redraw(pg, game(TKS, "soccer", {**SOC, "goals": None, "reds": None, "yellows": None}))
    if not until(pg, "!document.querySelector('#sheet .scn-cd')&&!!document.querySelector('#sheet .scn-pitch')", 4):
        probs.append(label + ": card pips drawn without an event list")
    redraw(pg, game(TKS, "soccer", {**SOC, "ht": True, "minute": None}))
    if not until(pg, "/half time/i.test((document.querySelector('#sheet .scn-badge')||{}).innerText||'')", 4):
        probs.append(label + ": half time not shown")
    redraw(pg, game(TKS, "soccer", None))
    if not until(pg, "!document.querySelector('#sheet .scn')", 4):
        probs.append(label + ": a scene was drawn with no scene data")
    # a goal under motion off / test mode draws no horn
    redraw(pg, game(TKS, "soccer", SOC)); time.sleep(.5)
    redraw(pg, game(TKS, "soccer", {**SOC, "goals": 4})); time.sleep(.6)
    if pg.evaluate("!!document.querySelector('#sheet .scn-horn')"):
        probs.append(label + ": goal horn played with motion off")
    if label == "phone" and pg.evaluate("document.documentElement.scrollWidth>innerWidth+1"):
        probs.append(label + ": pitch page scrolls sideways")
    pg.evaluate("closeModal()")
    if not open_game(pg, TKM, game(TKM, "mlb", MLB), "#sheet .scn-bs .scn-diamond"):
        probs.append(label + ": diamond didn't render")
        return probs
    if pg.evaluate("document.querySelectorAll('#sheet .scn-base.on').length") != 2:
        probs.append(label + ": expected two lit bases")
    txt = pg.evaluate("document.querySelector('#sheet .scn-bs').innerText.replace(/\\s+/g,' ')")
    for need in ("Bot 7th", "3-1", "OUT"):
        if need.lower() not in txt.lower():
            probs.append(label + ": diamond text missing " + need + ": " + repr(txt))
    if pg.evaluate("document.querySelectorAll('#sheet .scn-outs i.on').length") != 2:
        probs.append(label + ": outs lamps wrong")
    redraw(pg, game(TKM, "mlb", {**MLB, "bases": None, "outs": None, "balls": None, "strikes": None}))
    if not until(pg, "!document.querySelector('#sheet .scn-base.on')&&!document.querySelector('#sheet .scn-bsrow')&&!!document.querySelector('#sheet .scn-diamond')", 4):
        probs.append(label + ": lit bases or rows drawn without feed data")
    redraw(pg, game(TKM, "mlb", MLB)); time.sleep(.5)
    redraw(pg, game(TKM, "mlb", {**MLB, "runs": 6})); time.sleep(.6)
    if pg.evaluate("!!document.querySelector('#sheet .scn-horn')"):
        probs.append(label + ": run ripple played with motion off")
    if label == "phone" and pg.evaluate("document.documentElement.scrollWidth>innerWidth+1"):
        probs.append(label + ": diamond page scrolls sideways")
    pg.screenshot(path="fieldscene_%s.png" % label)
    pg.evaluate("closeModal()")
    return probs


with sync_playwright() as pw:
    br = pw.chromium.launch()
    errs, probs = [], []
    pg = br.new_page(viewport={"width": 390, "height": 844}, device_scale_factor=2, color_scheme="dark")
    pg.on("pageerror", lambda e: errs.append(str(e)))
    probs += run(pg, "phone")
    pg.close()
    ctx = br.new_context(viewport={"width": 390, "height": 844}, color_scheme="light", reduced_motion="reduce")
    rpg = ctx.new_page(); rpg.on("pageerror", lambda e: errs.append(str(e)))
    rpg.route("**/app/api/game*", answer)
    if open_game(rpg, TKM, game(TKM, "mlb", MLB), "#sheet .scn-bs"):
        an = rpg.evaluate("getComputedStyle(document.querySelector('#sheet .scn-base.on')).animationName")
        if an not in ("none", ""):
            probs.append("reduced: a lit base still animates (" + an + ")")
    else:
        probs.append("reduced: diamond didn't render")
    ctx.close()
    print("errs:", errs)
    if errs:
        probs.append("JS errors")
    if probs:
        print("PROBLEMS:", probs)
    br.close()
