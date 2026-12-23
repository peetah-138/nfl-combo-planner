# CHECK: group=page secs=40
"""Trade ticker and the game page's pinned buy (display only; the buy goes through the existing Buy straight sheet).
Checks: the strip under the header lists the recent actions newest first in plain English with no dollar sign; the first paint
never animates and only a row that is new since the last look slides in; reduced motion shows it still; the strip hides off
Live/Games and when there is nothing to say; a game's own list fills in place and survives a redraw without re-animating;
on a phone the live field sits right under the scoreboard (before the team rows, the chart and the other-games strip) and
the team rows do not repeat the score; the pinned buy buttons say Buy, tap to the EXISTING price sheet, send only a quote
request until Pete confirms there, and a refusal from the Mac (Pause, caps, freshness) is shown and nothing else is sent;
nothing scrolls sideways at 320 px; the new scripts hold no order call of their own."""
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

TK = "KXNFLGAME-26DEC11INDHOU-IND"
HOU = "KXNFLGAME-26DEC11INDHOU-HOU"
now = time.time()
SHOT = os.environ.get("SHOT_DIR")
D = {"board": {"home": {"abbr": "HOU", "name": "Houston Texans", "color": "#03202f", "score": 0}, "away": {"abbr": "IND", "name": "Indianapolis Colts", "color": "#002c5f", "score": 3}},
     "situation": {"down": 1, "distance": 10, "yardLine": 31, "downDistanceText": "1st & 10", "possessionText": "IND 31", "possAbbr": "IND"},
     "drive": {"teamAbbr": "IND", "ballYardsToEndzone": 69, "downDistanceText": "1st & 10"}}
GAME = {"leg": {"ticker": TK, "t": TK, "sport": "nfl", "state": "live", "phase": "on", "on": True, "name": "Colts", "opp": "Texans", "matchup": "Colts at Texans",
                "kind": "win", "chance": .44, "live": .44, "side": "yes", "sc": {"abbr": "IND", "opp_abbr": "HOU", "me": 3, "opp": 0, "detail": "Q1 6:50"}},
        "combos": [], "story": {"ticks": [{"ts": now - 60 * (30 - i), "chance": .4 + i / 200, "state": "live"} for i in range(30)], "plays": []},
        "whatif": None, "detail": D, "start": now - 3000,
        "buy": [{"t": TK, "name": "Colts", "ask": .44, "mult": 2.2}, {"t": HOU, "name": "Texans", "ask": .57, "mult": 1.7}],
        "fresh": {"now": now, "built": now - 2, "scores": 3, "fast": True}}
GAMES = {"games": [{"ticker": "KXNBAGAME-26DEC11BOSMIA-BOS", "name": "Celtics", "opp": "Heat", "state": "live", "phase": "on", "chance": .7, "sport": "nba",
                    "sc": {"abbr": "BOS", "opp_abbr": "MIA", "me": 55, "opp": 50, "detail": "Q2 4:00"}}], "fresh": GAME["fresh"]}
TROW = lambda i, k, text, ago, t=TK: {"id": i, "kind": k, "text": text, "ts": now - ago, "t": t}
ROWS = {"all": [TROW("a", "bought", "Bought IND to win", 30), TROW("b", "sold", "Sold HOU to win (71% chance then)", 300, HOU), TROW("c", "cut", "Cut your combo", 4000, "KXMVE-X")],
        "game": [TROW("a", "bought", "Bought IND to win", 30), TROW("d", "resting", "Waiting sell filled on IND to win", 900)]}
Q = {"ok": True, "q": "0123456789abcdef", "t": TK, "pick": "Colts", "opp": "Texans", "game": "", "sport": "nfl", "kind": "win", "live": True, "ask": .44, "bid": .42,
     "gap": .02, "depth": 500, "fee": .02, "per": .46, "fair": .5, "how": "sportsbooks", "nofair": None, "edge": .04, "ret": .08, "sug": 10, "stake": 5, "n": 11,
     "cost": 5.0, "pays": 11.0, "profit": 6.0, "spent": 0, "budget": 100, "room": 100, "blocked": None, "warn": [], "clears": True, "secs": 20, "arm": 25, "max": 100, "presets": [3, 5, 10]}
SENT, REFUSE = [], {"msg": None}


def j(route, body):
    route.fulfill(status=200, content_type="application/json", body=json.dumps(body))


def act(route):
    try:
        b = json.loads(route.request.post_data or "{}")
    except ValueError:
        b = {}
    if b.get("a") not in ("singlequote", "singlebuy"):
        return route.continue_()
    SENT.append(b)
    if b["a"] == "singlequote":
        return j(route, dict(Q, t=b.get("t") or TK))
    if REFUSE["msg"]:
        return j(route, {"ok": False, "msg": REFUSE["msg"]})
    return j(route, {"ok": True, "msg": "Bought 11 at 44c.", "pays": 11.0})


def ticker(route):
    u = route.request.url
    j(route, {"rows": ROWS["game"] if "t=" in u else ROWS["all"], "now": time.time()})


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


def setup(pg):
    pg.route("**/app/api/game?*", lambda r: j(r, GAME)); pg.route("**/app/api/games*", lambda r: j(r, GAMES))
    pg.route("**/app/api/ticker*", ticker); pg.route("**/app/api/act", act)
    pg.goto(B + "/app"); time.sleep(.5)


def run_phone(pg, label, vw):
    p = []
    setup(pg)
    pg.evaluate("S.view='live';tkrLoad(true)")
    if not until(pg, "!document.getElementById('tkr').hidden&&document.querySelectorAll('#tkr .tk').length===3"):
        return [label + ": the strip did not show three actions"]
    txt = pg.evaluate("document.getElementById('tkr').innerText")
    if "$" in txt: p.append(label + ": a dollar sign in the strip: " + txt)
    if pg.evaluate("[...document.querySelectorAll('#tkr .tkt')].map(e=>e.textContent).join('|')") != "Bought IND to win|Sold HOU to win (71% chance then)|Cut your combo":
        p.append(label + ": order or words wrong")
    if pg.evaluate("document.querySelectorAll('#tkr .tin').length") != 0: p.append(label + ": the first paint animated")
    if pg.evaluate("document.getElementById('tkr').getAttribute('role')") != "region" or not pg.evaluate("document.querySelector('#tkr .tkl').getAttribute('aria-label')"):
        p.append(label + ": strip lacks its region or list label")
    # a new row slides in once, on top
    ROWS["all"].insert(0, TROW("n", "sold", "Sold IND to win", 2))
    pg.evaluate("tkrLoad(true)")
    if not until(pg, "document.querySelectorAll('#tkr .tk.tin').length===1&&document.querySelector('#tkr .tk').dataset.id==='n'"):
        p.append(label + ": the new row did not enter on top, alone")
    elif pg.evaluate("getComputedStyle(document.querySelector('#tkr .tk.tin')).animationName") != "tkin": p.append(label + ": enter animation missing: " + str(pg.evaluate("getComputedStyle(document.querySelector('#tkr .tk.tin')).animationName")))
    if pg.evaluate("document.getElementById('repLive').textContent") != "New: Sold IND to win": p.append(label + ": new action not announced")
    pg.evaluate("tkrLoad(true)"); time.sleep(.3)
    if pg.evaluate("document.querySelectorAll('#tkr .tin').length") != 0: p.append(label + ": a row animated again with nothing new")
    ROWS["all"].pop(0)
    # hidden away from Live/Games, and when it has nothing to say
    pg.evaluate("S.view='settings';tkrStrip()")
    if not pg.evaluate("document.getElementById('tkr').hidden"): p.append(label + ": the strip shows on Settings")
    pg.evaluate("S.view='live';S.tkr.rows=[];tkrStrip()")
    if not pg.evaluate("document.getElementById('tkr').hidden"): p.append(label + ": an empty strip is shown")
    pg.evaluate("S.tkr.rows=%s;S.tkr.seen=null;tkrStrip()" % json.dumps(ROWS["all"]))
    # the game page
    pg.evaluate(f"openGame('{TK}')")
    if not until(pg, "!!document.querySelector('#sheet .board2')&&!!document.querySelector('#sheet .fstrip')&&document.querySelectorAll('#sheet .gtkr li').length===2"):
        return p + [label + ": game page or its activity list did not draw"]
    order = pg.evaluate("""(()=>{const q=s=>{const e=document.querySelector('#sheet '+s);return e?e.getBoundingClientRect().top+scrollY:-1};
      return {board:q('.board2'),field:q('.fstrip'),rows:q('.gtrs'),tk:q('.gtkr'),chart:q('.gcw'),tabs:q('.gtabs'),others:q('.gox')}})()""")
    if not (0 < order["board"] < order["field"] < order["rows"] < order["tk"]): p.append(f"{label}: wrong order {order}")
    if order["others"] > 0 and order["others"] < order["tabs"]: p.append(f"{label}: other games should sit under the tabs {order}")
    fb = pg.evaluate("document.querySelector('#sheet .fstrip').getBoundingClientRect().bottom")
    if vw <= 600 and fb > 640: p.append(f"{label}: the live field is not on the first screen (bottom {fb})")
    sh = pg.evaluate("[...document.querySelectorAll('#sheet .gts')].map(e=>getComputedStyle(e).display)")
    if vw <= 600 and any(d != "none" for d in sh): p.append(label + ": the team rows repeat the score on a phone")
    if pg.evaluate("[...document.querySelectorAll('#sheet .gtkr .tk')].some(e=>e.classList.contains('tin'))"): p.append(label + ": game list animated on its first paint")
    pg.evaluate("S.gameSig=null;drawGame()"); time.sleep(.6)
    if pg.evaluate("document.querySelectorAll('#sheet .gtkr li').length") != 2: p.append(label + ": list lost on a redraw")
    ROWS["game"].insert(0, TROW("z", "hedged", "Hedged IND to win", 1))
    pg.evaluate(f"S.tkr.g['{TK}'].at=0;tkrGameLoad('{TK}')")
    if not until(pg, "document.querySelectorAll('#sheet .gtkr .tk.tin').length===1"): p.append(label + ": the new game row did not enter")
    ROWS["game"].pop(0)
    # pinned buy: says Buy, opens the existing price sheet, sends a quote only; the buy waits for the confirm tap
    btns = pg.evaluate("[...document.querySelectorAll('#sheet .gbuy button')].map(b=>b.innerText.replace(/\\s+/g,' '))")
    if len(btns) != 2 or not all("Buy" in b for b in btns): p.append(f"{label}: pinned buttons should say Buy: {btns}")
    if pg.evaluate("Math.min(...[...document.querySelectorAll('#sheet .gbuy button')].map(b=>b.getBoundingClientRect().height))") < 44: p.append(label + ": buy buttons under 44px")
    n0 = len(SENT)
    pg.locator("#sheet .gbuy button").nth(0).click()
    if not until(pg, "!!document.querySelector('#sbx #sbbuy')"): return p + [label + ": the price sheet did not open"]
    if [x["a"] for x in SENT[n0:]] != ["singlequote"]: p.append(f"{label}: opening should only ask for a price: {SENT[n0:]}")
    REFUSE["msg"] = "Paused from an alert, so nothing was bought."
    pg.evaluate("document.getElementById('sbbuy').click()")
    if not until(pg, "!!document.querySelector('#sbx [data-w=failed]')"): p.append(label + ": a refusal was not shown")
    if [x["a"] for x in SENT[n0:]] != ["singlequote", "singlebuy"]: p.append(f"{label}: exactly one buy request expected: {SENT[n0:]}")
    REFUSE["msg"] = None
    if pg.evaluate("document.documentElement.scrollWidth>innerWidth+1"): p.append(label + ": sideways scroll")
    if SHOT: pg.screenshot(path=os.path.join(SHOT, f"ticker_{label}.png"))
    return p


src = open("wtest/combo_watcher.py", encoding="utf-8").read() if os.path.exists("wtest/combo_watcher.py") else ""
with sync_playwright() as pw:
    br = pw.chromium.launch()
    errs, probs = [], []
    for label, vw in (("phone", 390), ("narrow", 320), ("wide", 1100)):
        ctx = br.new_context(viewport={"width": vw, "height": 844}, device_scale_factor=2, reduced_motion="no-preference")
        pg = ctx.new_page(); pg.on("pageerror", lambda e: errs.append(str(e)))
        probs += run_phone(pg, label, vw)
        ctx.close()
    # reduced motion: the row appears still
    ctx = br.new_context(viewport={"width": 390, "height": 844}, reduced_motion="reduce")
    rpg = ctx.new_page(); rpg.on("pageerror", lambda e: errs.append(str(e)))
    setup(rpg)
    rpg.evaluate("S.view='live';tkrLoad(true)"); until(rpg, "document.querySelectorAll('#tkr .tk').length>0")
    ROWS["all"].insert(0, TROW("r", "sold", "Sold IND to win", 1))
    rpg.evaluate("tkrLoad(true)")
    if until(rpg, "document.querySelectorAll('#tkr .tk.tin').length===1"):
        if rpg.evaluate("getComputedStyle(document.querySelector('#tkr .tk.tin')).animationName") != "none": probs.append("reduced: the row still animates")
    else:
        probs.append("reduced: the new row never showed")
    ctx.close()
    br.close()
for f in ("watcher/spa/ticker.js", "watcher/spa/ticker.css"):
    pass
spa = os.path.join(os.path.dirname(os.path.abspath("wtest/combo_watcher.py")), "spa")
for f in ("ticker.js",):
    fp = os.path.join(spa, f)
    if os.path.exists(fp):
        t = open(fp, encoding="utf-8").read()
        if "/app/api/act" in t or "singlebuy" in t or "'buy'" in t: probs.append(f + " holds an order call of its own")
        if "money(" in t or "'$'" in t: probs.append(f + " formats a dollar amount")
print("errs:", errs)
if errs:
    probs.append("JS errors")
print("PROBLEMS:" if probs else "OK", probs or "")
