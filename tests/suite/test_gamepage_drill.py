# CHECK: group=page secs=25
"""Kalshi-style game page drill-down (#1176, display only): team rows with outlined payout pills, one chart with a line per side
and a range switcher, and a strip of the other live games. Checks each piece renders only from the data it is given, the
switcher changes the stretch drawn and survives a redraw, the other-games strip taps through and has skeleton/error/empty
states, nothing scrolls sideways at 320 px, and motion is off under prefers-reduced-motion. The game answers are scripted
and carry no account amounts. SHOT_DIR (optional) saves screenshots there."""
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
    A.fetch_account = lambda max_age=60, every_league=False: (bets, 0.0, "test")
    A.fetch_results = lambda t: {}
    A.resting_sells = lambda: {}
    return A


W.load_engine = load
threading.Thread(target=W.webapp_main, daemon=True).start(); __import__("upwait").wait_up()
B = "http://127.0.0.1:" + os.environ.get("CW_WEBAPP_PORT", "8766")
from playwright.sync_api import sync_playwright

TK = "KXNBAGAME-26DEC11NYCHA-CHA"
TK2 = "KXNHLGAME-26DEC11LASJ-SJ"
SHOT = os.environ.get("SHOT_DIR")
now = time.time()


def game(state="live", ticks=True, start=None):
    n = 130
    tk = [{"ts": now - 60 * (n - i), "chance": round(.5 + .3 * ((i % 40) / 40) - .1 * (i % 7) / 7, 3), "state": "live"} for i in range(n)] if ticks else []
    return {"leg": {"ticker": TK, "t": TK, "sport": "nba", "state": state, "phase": "on" if state == "live" else "pre", "on": state == "live", "name": "Hornets", "opp": "Knicks",
                    "matchup": "Knicks at Hornets", "kind": "win", "chance": .62, "live": .62, "side": "yes", "starts": "7:30 PM",
                    "sc": {"abbr": "CHA", "opp_abbr": "NY", "me": 101, "opp": 98, "detail": "Q4 3:10"}},
            "combos": [], "story": {"ticks": tk, "plays": []}, "whatif": None, "detail": None, "start": start or now - 60 * 140,
            "buy": [{"t": TK, "name": "Hornets", "ask": .63, "mult": 1.52}, {"t": "KXNBAGAME-26DEC11NYCHA-NYK", "name": "Knicks", "ask": .38, "mult": 2.55}],
            "fresh": {"now": now, "built": now - 2, "scores": 3, "fast": True}}


GAMES = {"games": [{"ticker": TK, "name": "Hornets", "opp": "Knicks", "state": "live", "phase": "on", "chance": .62, "sc": {"abbr": "CHA", "opp_abbr": "NY", "me": 101, "opp": 98, "detail": "Q4 3:10"}},
                   {"ticker": TK2, "name": "Sharks", "opp": "Kings", "state": "live", "phase": "on", "chance": .4, "sport": "nhl", "sc": {"abbr": "SJ", "opp_abbr": "LA", "me": 2, "opp": 1, "detail": "P2 8:30"}},
                   {"ticker": "KXNBAGAME-26DEC11BOSMIA-BOS", "name": "Celtics", "opp": "Heat", "state": "live", "phase": "on", "chance": .7, "sport": "nba", "sc": {"abbr": "BOS", "opp_abbr": "MIA", "me": 55, "opp": 50, "detail": "Q2 1:00"}}],
         "fresh": {"now": now, "built": now - 2, "scores": 3, "fast": True}}
st = {"g": None, "games": GAMES, "gcode": 200}


def ans_game(route):
    g = dict(st["g"]); 
    if g["leg"]["ticker"] != TK:
        g = dict(g)
    route.fulfill(status=200, content_type="application/json", body=json.dumps(st["g"]))


def ans_games(route):
    if st["gcode"] != 200:
        route.fulfill(status=500, content_type="application/json", body="{}")
    else:
        route.fulfill(status=200, content_type="application/json", body=json.dumps(st["games"]))


def until(pg, js, secs=8):
    end = time.time() + secs
    while time.time() < end:
        try:
            if pg.evaluate(js):
                return True
        except Exception:
            pass
        time.sleep(.15)
    return False


def open_game(pg, g, games_loaded=True):
    st["g"] = g
    pg.goto(B + "/app"); time.sleep(.4)
    pg.evaluate("S.games=null;S.goxErr=false;S.goxBusy=false" if not games_loaded else "S.goxErr=false")
    pg.evaluate(f"openGame('{TK}')")
    return until(pg, "!!document.querySelector('#sheet .board2')")


def shot(pg, name):
    if SHOT:
        os.makedirs(SHOT, exist_ok=True); pg.screenshot(path=os.path.join(SHOT, name))


def run(pg, label, theme):
    probs = []
    pg.route("**/app/api/game?*", ans_game); pg.route("**/app/api/games*", ans_games)
    st["gcode"] = 200
    if not open_game(pg, game(), games_loaded=False):
        return [label + ": game page did not draw"]
    if not until(pg, "document.querySelectorAll('#sheet .gtr').length===2"):
        probs.append(label + ": expected two team rows")
        return probs
    if pg.evaluate("[...document.querySelectorAll('#sheet .gtp')].map(e=>e.textContent).join()") != "1.52x,2.55x":
        probs.append(label + ": payout pills wrong")
    if "rgb(0, 0, 0)" == pg.evaluate("getComputedStyle(document.querySelector('#sheet .gtp')).borderTopColor") or pg.evaluate("getComputedStyle(document.querySelector('#sheet .gtp')).backgroundColor") not in ("rgba(0, 0, 0, 0)", "transparent"):
        probs.append(label + ": pill is not outlined")
    if pg.evaluate("document.querySelectorAll('#sheet .gc-p path').length") != 2:
        probs.append(label + ": chart should have a line per side")
    # the other-games strip: skeleton or chips, then chips with the other two live games (not this one)
    if not until(pg, "document.querySelectorAll('#sheet .gox-c').length===2"):
        probs.append(label + ": other live games strip wrong: " + repr(pg.evaluate("(document.querySelector('#sheet .gox')||{}).innerText")))
    shot(pg, f"after_{label}_{theme}.png")
    # range switcher: fewer points in a shorter range, kept after a redraw
    n_all = pg.evaluate("document.querySelector('#sheet .gc-p path:last-of-type').getAttribute('d').split('L').length")
    pg.evaluate("document.querySelector('#sheet .gcsw button:nth-child(3)').click()")
    n_15 = pg.evaluate("document.querySelector('#sheet .gc-p path:last-of-type').getAttribute('d').split('L').length")
    if not n_15 < n_all:
        probs.append(f"{label}: 15 min range drew {n_15} points, all game {n_all}")
    if pg.evaluate("document.querySelector('#sheet .gcsw button.on').textContent") != "15 min":
        probs.append(label + ": switcher did not mark the chosen range")
    pg.evaluate("S.gameSig=null;drawGame()"); time.sleep(.5)
    if pg.evaluate("document.querySelector('#sheet .gcsw button.on').textContent") != "15 min":
        probs.append(label + ": range not kept across a redraw")
    shot(pg, f"after_{label}_{theme}_15m.png")
    pg.evaluate("document.querySelector('#sheet .gcsw button:nth-child(1)').click()")
    # tap another game: opens it
    pg.evaluate("document.querySelector('#sheet .gox-c').click()")
    if not until(pg, "S.gameOpen==='%s'" % TK2):
        probs.append(label + ": tapping another game did not open it")
    # not started: plain note, no lines
    pg.evaluate("closeModal()")
    if open_game(pg, game(state="pre", ticks=False, start=now + 3600)):
        until(pg, "!!document.querySelector('#sheet .gc-e')")
        if not pg.evaluate("/begins|play begins/.test((document.querySelector('#sheet .gc-e')||{}).innerText||'')"):
            probs.append(label + ": pre-game note missing")
        shot(pg, f"after_{label}_{theme}_pre.png")
    else:
        probs.append(label + ": pre-game page did not draw")
    pg.evaluate("closeModal()")
    # no ticks yet while live: note, no crash
    if open_game(pg, game(ticks=False)):
        if not until(pg, "/fill in as/.test((document.querySelector('#sheet .gc-e')||{}).innerText||'')"):
            probs.append(label + ": empty chart note missing")
    pg.evaluate("closeModal()")
    # the Games list failing: a plain message with Try again, then it recovers
    st["gcode"] = 500
    if open_game(pg, game(), games_loaded=False):
        if not until(pg, "!!document.querySelector('#sheet .gox-e')"):
            probs.append(label + ": no error state for the other games strip")
        else:
            shot(pg, f"after_{label}_{theme}_err.png")
            st["gcode"] = 200
            pg.evaluate("document.querySelector('#sheet .gox-e .btn').click()")
            if not until(pg, "document.querySelectorAll('#sheet .gox-c').length===2"):
                probs.append(label + ": Try again did not load the other games")
    pg.evaluate("closeModal()")
    # a spread has no "other team" chance: no rows, no chart
    g = game(); g["leg"]["kind"] = "spread"
    if open_game(pg, g):
        time.sleep(.4)
        if pg.evaluate("!!document.querySelector('#sheet .gtr,#sheet .gcw')"):
            probs.append(label + ": rows or chart drawn for a spread")
    pg.evaluate("closeModal()")
    if pg.evaluate("document.documentElement.scrollWidth>innerWidth+1"):
        probs.append(label + ": sideways scroll")
    return probs


with sync_playwright() as pw:
    br = pw.chromium.launch()
    errs, probs = [], []
    for label, vw, theme in (("phone", 390, "dark"), ("phone", 390, "light"), ("narrow", 320, "dark")):
        ctx = br.new_context(viewport={"width": vw, "height": 844}, device_scale_factor=2, color_scheme=theme)
        pg = ctx.new_page(); pg.on("pageerror", lambda e: errs.append(str(e)))
        probs += run(pg, label, theme)
        ctx.close()
    ctx = br.new_context(viewport={"width": 390, "height": 844}, color_scheme="light", reduced_motion="reduce")
    rpg = ctx.new_page(); rpg.on("pageerror", lambda e: errs.append(str(e)))
    rpg.route("**/app/api/game?*", ans_game); rpg.route("**/app/api/games*", ans_games)
    if open_game(rpg, game()):
        until(rpg, "!!document.querySelector('#sheet .gcd')")
        for sel in ("#sheet .gcw", "#sheet .gcd"):
            an = rpg.evaluate("getComputedStyle(document.querySelector('%s')).animationName" % sel)
            if an not in ("none", ""):
                probs.append("reduced: %s still animates (%s)" % (sel, an))
    else:
        probs.append("reduced: page did not draw")
    ctx.close()
    print("errs:", errs)
    if errs:
        probs.append("JS errors")
    print("PROBLEMS:" if probs else "OK", probs or "")
    br.close()
