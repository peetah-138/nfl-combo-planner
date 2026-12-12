# CHECK: group=page secs=12
"""Live scenes (watcher/spa/scenes.js): the hockey rink with its power-play badge, 5v4 label and penalty countdown, the
basketball half court with its scoring-run meter and clutch glow. Display only; the game answer is scripted. Checks that each
scene renders only from the data it is given (no scene when the feed gave none, no clock when the server gave no clock), that the
countdown follows the game clock, the phone has no sideways scroll, and that motion stays off under the kill switch and
under prefers-reduced-motion."""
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

TKH = "KXNHLGAME-26DEC11LASJ-SJ"
TKB = "KXNBAGAME-26DEC11NYCHA-CHA"


def hgame(scene, clock="P2 8:30", me=2, opp=1):
    return {"leg": {"ticker": TKH, "t": TKH, "sport": "nhl", "state": "live", "phase": "on", "on": True, "name": "Sharks", "opp": "Kings",
                    "kind": "win", "chance": .4, "live": .4, "side": "yes",
                    "sc": {"abbr": "SJ", "opp_abbr": "LA", "me": me, "opp": opp, "detail": clock}},
            "combos": [], "story": {"ticks": [{"ts": time.time() - 60 * i, "chance": .4} for i in range(4)], "plays": []},
            "whatif": None, "detail": None, "scene": scene, "fresh": {"now": time.time(), "built": time.time() - 2, "scores": 3, "fast": True}}


def bgame(plays, clock="Q4 3:10", me=101, opp=98):
    return {"leg": {"ticker": TKB, "t": TKB, "sport": "nba", "state": "live", "phase": "on", "on": True, "name": "Hornets", "opp": "Knicks",
                    "kind": "win", "chance": .55, "live": .55, "side": "yes",
                    "sc": {"abbr": "CHA", "opp_abbr": "NY", "me": me, "opp": opp, "detail": clock}},
            "combos": [], "story": {"ticks": [{"ts": time.time() - 60 * i, "chance": .55} for i in range(4)], "plays": plays},
            "whatif": None, "detail": None, "fresh": {"now": time.time(), "built": time.time() - 2, "scores": 3, "fast": True}}


PP = {"sport": "nhl", "period": 2, "goals": 3, "home": "SJ", "away": "LA", "pp": {"side": "away", "abbr": "LA", "men": "5v4", "ends_at": 1}}
state = {"g": None}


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


def run(pg, label):
    probs = []
    pg.route("**/app/api/game*", answer)
    # hockey with a power play the server could fully explain: badge, 5v4 and a timer
    if not open_game(pg, TKH, hgame(PP), "#sheet .scn-hk .scn-rink"):
        probs.append(label + ": rink didn't render")
        return probs
    t = pg.evaluate("document.querySelector('#sheet .scn-badge').innerText.replace(/\\s+/g,' ')")
    if "power play" not in t.lower() or "5v4" not in t.lower():
        probs.append(label + ": power-play badge wrong: " + repr(t))
    if not pg.evaluate("document.querySelectorAll('#sheet .scn-tm.adv').length===1 && document.querySelector('#sheet .scn-tm.adv').textContent==='LA'"):
        probs.append(label + ": man-advantage team not highlighted")
    # the countdown follows the game clock: clock 8:30 (510s) minus the expiry value 1 = 8:29
    if not until(pg, "(document.querySelector('#sheet [data-ppend]')||{}).textContent==='8:29'", 4):
        probs.append(label + ": penalty countdown wrong: " + repr(pg.evaluate("(document.querySelector('#sheet [data-ppend]')||{}).textContent")))
    # a power play with no countdown from the server: label only, no timer, no man count
    g = hgame({**PP, "pp": {"side": "home", "abbr": "SJ", "men": None, "ends_at": None}})
    state["g"] = g; pg.evaluate("S.gameSig=null;drawGame()")
    if not until(pg, "document.querySelector('#sheet .scn-badge.pp')&&!document.querySelector('#sheet [data-ppend]')", 4):
        probs.append(label + ": a timer was drawn without one from the server")
    if pg.evaluate("/5v/i.test(document.querySelector('#sheet .scn-badge').innerText)"):
        probs.append(label + ": a man count was drawn without one from the server")
    # no power play: rink only, no badge
    state["g"] = hgame({**PP, "pp": None}); pg.evaluate("S.gameSig=null;drawGame()")
    if not until(pg, "!document.querySelector('#sheet .scn-badge')&&!!document.querySelector('#sheet .scn-rink')", 4):
        probs.append(label + ": even strength should show the rink with no badge")
    # no scene from the server at all: nothing drawn
    state["g"] = hgame(None); pg.evaluate("S.gameSig=null;drawGame()")
    if not until(pg, "!document.querySelector('#sheet .scn')", 4):
        probs.append(label + ": a scene was drawn with no scene data")
    # the kill switch (and calm test mode): a new goal draws no horn
    state["g"] = hgame(PP); pg.evaluate("S.gameSig=null;drawGame()"); time.sleep(.5)
    state["g"] = hgame({**PP, "goals": 4}); pg.evaluate("S.gameSig=null;drawGame()"); time.sleep(.6)
    if pg.evaluate("!!document.querySelector('#sheet .scn-horn')"):
        probs.append(label + ": goal horn played with motion off")
    if label == "phone" and pg.evaluate("document.documentElement.scrollWidth>innerWidth+1"):
        probs.append(label + ": rink page scrolls sideways")
    pg.evaluate("closeModal()")
    # basketball: a one-sided 8-0 run for the pick's team inside the last 5 minutes of a 3-point game
    now = time.time()
    plays = [{"ts": now - 300, "me": 90, "opp": 90}, {"ts": now - 240, "me": 92, "opp": 90}, {"ts": now - 200, "me": 95, "opp": 90},
             {"ts": now - 150, "me": 98, "opp": 90}, {"ts": now - 100, "me": 98, "opp": 98}, {"ts": now - 60, "me": 101, "opp": 98}]
    if not open_game(pg, TKB, bgame(plays), "#sheet .scn-bb .scn-court"):
        probs.append(label + ": court didn't render")
        return probs
    if not pg.evaluate("document.querySelector('#sheet .scn-bb').classList.contains('clutch')"):
        probs.append(label + ": no clutch glow in the last 5 minutes of a 3-point game")
    lab = pg.evaluate("(document.querySelector('#sheet .scn-runlab b')||{}).textContent")
    if lab != "No run":
        probs.append(label + ": the run after a both-teams-scored change should be broken, got " + repr(lab))
    state["g"] = bgame(plays[:1] + [{"ts": now - 50, "me": 98, "opp": 90}, {"ts": now - 40, "me": 98, "opp": 90 + 0}], clock="Q2 6:00")
    pg.evaluate("S.gameSig=null;drawGame()")
    until(pg, "!document.querySelector('#sheet .scn-bb.clutch')", 4)
    if pg.evaluate("document.querySelector('#sheet .scn-bb').classList.contains('clutch')"):
        probs.append(label + ": clutch glow in the 2nd quarter")
    runs = [{"ts": now - 90, "me": 90, "opp": 90}, {"ts": now - 60, "me": 94, "opp": 90}, {"ts": now - 30, "me": 100, "opp": 90}]
    state["g"] = bgame(runs, clock="Q2 6:00", me=100, opp=90); pg.evaluate("S.gameSig=null;drawGame()")
    if not until(pg, "/10-0 run/.test((document.querySelector('#sheet .scn-runlab b')||{}).textContent||'')", 4):
        probs.append(label + ": a clean 10-0 run was not shown")
    # no recorded score changes: the court alone, no run meter
    state["g"] = bgame([], clock="Q2 6:00"); pg.evaluate("S.gameSig=null;drawGame()")
    if not until(pg, "!document.querySelector('#sheet .scn-run')&&!!document.querySelector('#sheet .scn-court')", 4):
        probs.append(label + ": a run meter was drawn with no score changes")
    pg.screenshot(path="scenes_%s.png" % label)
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
    if open_game(rpg, TKH, hgame(PP), "#sheet .scn-hk"):
        an = rpg.evaluate("getComputedStyle(document.querySelector('#sheet .scn-shimg')).animationName")
        if an not in ("none", ""):
            probs.append("reduced: the shimmer still animates (" + an + ")")
    else:
        probs.append("reduced: rink didn't render")
    ctx.close()
    print("errs:", errs)
    if errs:
        probs.append("JS errors")
    if probs:
        print("PROBLEMS:", probs)
    br.close()
