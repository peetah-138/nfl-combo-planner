# CHECK: group=page secs=30
"""Light / dark / auto theme (Settings > Appearance) and the phone game page (display only).
The saved choice (localStorage cw_theme) wins over the phone's own setting; with nothing saved the page follows the phone;
the first paint is already the right theme (a probe injected at the very start of <body> reads the colour before any
script of the page ran); the Settings buttons switch it at once and remember it; the game page's "what I have in this
game" strip shows the bet in plain words, no counting-up money, only when there are bets; the buy bar's payout is not
repeated in the team rows on a phone. Phone size, both themes, no sideways scroll, no JS errors. No account amounts are real."""
import sys, os, time, threading, json, re
exec(open("test_webapp_pw.py").read().split('sys.argv = ["combo_watcher.py", "--webapp"]')[0])
sys.argv = ["combo_watcher.py", "--webapp"]
import importlib.util
spec = importlib.util.spec_from_file_location("W", "wtest/combo_watcher.py")
W = importlib.util.module_from_spec(spec); spec.loader.exec_module(W)
real_load = W.load_engine


def load():
    A = real_load()
    A.fetch_account = lambda max_age=60, every_league=False: ([], 0.0, "test")
    A.fetch_results = lambda t: {}
    A.resting_sells = lambda: {}
    return A


W.load_engine = load
threading.Thread(target=W.webapp_main, daemon=True).start(); __import__("upwait").wait_up()
B = "http://127.0.0.1:" + os.environ.get("CW_WEBAPP_PORT", "8766")
from playwright.sync_api import sync_playwright

TK = "KXNBAGAME-26DEC11NYCHA-CHA"
now = time.time()
BG = {"dark": "#0b0d12", "light": "#f6f7fa"}
HIT = []
PROBE_JS = "<script>window.__p0={th:document.documentElement.dataset.theme,bg:getComputedStyle(document.documentElement).getPropertyValue('--bg').trim()}</script>"


def game(combos):
    n = 60
    tk = [{"ts": now - 60 * (n - i), "chance": round(.5 + .2 * ((i % 30) / 30), 3), "state": "live"} for i in range(n)]
    return {"leg": {"ticker": TK, "t": TK, "sport": "nba", "state": "live", "phase": "on", "on": True, "name": "Hornets", "opp": "Knicks",
                    "matchup": "Knicks at Hornets", "kind": "win", "chance": .62, "live": .62, "side": "yes", "starts": "7:30 PM",
                    "sc": {"abbr": "CHA", "opp_abbr": "NY", "me": 101, "opp": 98, "detail": "Q4 3:10"}},
            "combos": combos, "story": {"ticks": tk, "plays": []}, "whatif": None, "detail": None, "start": now - 60 * 140,
            "buy": [{"t": TK, "name": "Hornets", "ask": .63, "mult": 1.52}, {"t": "KXNBAGAME-26DEC11NYCHA-NYK", "name": "Knicks", "ask": .38, "mult": 2.55}],
            "fresh": {"now": now, "built": now - 2, "scores": 3, "fast": True}}


MINE = [{"t": TK, "label": "Combo 7", "plain": "Hornets to win", "single": True, "pays": 12.5, "p": .62, "legs": 1, "parts": []}]
st = {"g": game(MINE)}
GAMES = {"games": [], "fresh": {"now": now, "built": now - 2, "scores": 3, "fast": True}}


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


def newpage(br, scheme, saved=None, view=None, probe=False):
    ctx = br.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, color_scheme=scheme, has_touch=True)
    pg = ctx.new_page(); pg.on("pageerror", lambda e: ERRS.append(str(e)))
    js = ""
    if saved:
        js += "try{if(!sessionStorage.getItem('__seed')){localStorage.setItem('cw_theme','%s');sessionStorage.setItem('__seed','1')}}catch(e){}" % saved
    if view:
        js += "try{localStorage.setItem('cw_view','%s')}catch(e){}" % view
    if js:
        pg.add_init_script(js)
    pg.route("**/app/api/game?*", lambda r: r.fulfill(status=200, content_type="application/json", body=json.dumps(st["g"])))
    pg.route("**/app/api/games*", lambda r: r.fulfill(status=200, content_type="application/json", body=json.dumps(GAMES)))
    if probe:
        def inject(route):
            resp = route.fetch(); body = resp.text()
            new = re.sub(r"</head>\s*<body\b[^>]*>", lambda m: m.group(0) + PROBE_JS, body, count=1)
            HIT.append(new != body)
            hd = {k: v for k, v in resp.headers.items() if k.lower() not in ("content-length", "content-encoding", "transfer-encoding")}
            route.fulfill(status=resp.status, headers=hd, body=new)
        pg.route(re.compile(r".*/app(\?.*)?$"), inject)
    return ctx, pg


def theme(pg):
    return pg.evaluate("(()=>{const d=document.documentElement;return {th:d.dataset.theme,pref:d.dataset.themePref,bg:getComputedStyle(d).getPropertyValue('--bg').trim(),meta:[...document.querySelectorAll('meta[name=theme-color]')].map(m=>m.content)}})()")


probs, ERRS = [], []
with sync_playwright() as pw:
    br = pw.chromium.launch()
    # 1. no saved choice: follows the phone, first paint already right (probe runs before any page script)
    for scheme in ("dark", "light"):
        ctx, pg = newpage(br, scheme, probe=True)
        pg.goto(B + "/app"); until(pg, "!!document.querySelector('#main')")
        p0 = pg.evaluate("window.__p0"); t = theme(pg)
        if not p0 or p0.get("th") != scheme or p0.get("bg") != BG[scheme]:
            probs.append("auto/%s: first paint was %s (hit %s)" % (scheme, p0, HIT))
        if t["th"] != scheme or t["pref"] != "auto" or t["bg"] != BG[scheme] or set(t["meta"]) != {BG[scheme]}:
            probs.append("auto/%s: %s" % (scheme, t))
        ctx.close()
    # 2. a saved choice beats the phone, in both directions, with no flash
    for scheme, saved in (("light", "dark"), ("dark", "light")):
        ctx, pg = newpage(br, scheme, saved=saved, probe=True)
        pg.goto(B + "/app"); until(pg, "!!document.querySelector('#main')")
        p0 = pg.evaluate("window.__p0"); t = theme(pg)
        if not p0 or p0.get("th") != saved or p0.get("bg") != BG[saved]:
            probs.append("phone %s, saved %s: first paint was %s" % (scheme, saved, p0))
        if t["th"] != saved or t["pref"] != saved or t["bg"] != BG[saved]:
            probs.append("phone %s, saved %s: %s" % (scheme, saved, t))
        if pg.evaluate("getComputedStyle(document.body).backgroundColor") != pg.evaluate("(()=>{const d=document.createElement('i');d.style.color='%s';document.body.appendChild(d);const c=getComputedStyle(d).color;d.remove();return c})()" % BG[saved]):
            probs.append("phone %s, saved %s: body is not the %s colour" % (scheme, saved, saved))
        ctx.close()
    # 3. Settings > Appearance: switches at once, is remembered, Auto goes back to the phone
    ctx, pg = newpage(br, "dark", view="settings")
    pg.goto(B + "/app")
    if not until(pg, "!!document.querySelector('.lookseg button[data-look=light]')", 25):
        probs.append("settings: the Appearance buttons did not draw")
    else:
        pg.evaluate("document.querySelector('.lookseg button[data-look=light]').click()")
        until(pg, "document.documentElement.dataset.theme==='light'", 5); t = theme(pg)
        if t["th"] != "light" or t["bg"] != BG["light"] or set(t["meta"]) != {BG["light"]}:
            probs.append("settings: light did not apply: %s" % t)
        if pg.evaluate("localStorage.getItem('cw_theme')") != "light":
            probs.append("settings: light was not remembered")
        if pg.evaluate("document.querySelector('.lookseg button.on').dataset.look") != "light":
            probs.append("settings: the chosen button is not marked")
        pg.reload(); until(pg, "!!document.querySelector('#main')")
        if theme(pg)["th"] != "light":
            probs.append("settings: light did not survive a reload")
        until(pg, "!!document.querySelector('.lookseg button[data-look=auto]')", 25)
        pg.evaluate("document.querySelector('.lookseg button[data-look=auto]').click()")
        until(pg, "document.documentElement.dataset.theme==='dark'", 5); t = theme(pg)
        if t["th"] != "dark" or t["pref"] != "auto" or pg.evaluate("localStorage.getItem('cw_theme')") is not None:
            probs.append("settings: auto did not go back to the phone: %s" % t)
        if pg.evaluate("document.documentElement.scrollWidth>innerWidth+1"):
            probs.append("settings: sideways scroll")
    ctx.close()
    # 4. phone game page in both themes, forced against the phone's own setting
    for scheme, saved in (("light", "dark"), ("dark", "light")):
        ctx, pg = newpage(br, scheme, saved=saved)
        st["g"] = game(MINE)
        pg.goto(B + "/app"); time.sleep(.4)
        pg.evaluate(f"openGame('{TK}')")
        tag = "game %s/%s" % (saved, scheme)
        if not until(pg, "!!document.querySelector('#sheet .board2')"):
            probs.append(tag + ": game page did not draw"); ctx.close(); continue
        until(pg, "!!document.querySelector('#sheet .gpos')", 5)
        info = pg.evaluate("""(()=>{const q=s=>document.querySelector('#sheet '+s),g=q('.gpos'),b=q('.board2');if(!g)return null;
          const r=g.getBoundingClientRect(),br=b.getBoundingClientRect(),bb=q('.gbuy');
          return {txt:g.innerText,nums:g.querySelectorAll('[data-num]').length,top:r.top,bottom:r.bottom,boardBottom:br.bottom,
           buy:!!bb&&bb.getBoundingClientRect().top<innerHeight,gtp:[...document.querySelectorAll('#sheet .gtp')].map(e=>getComputedStyle(e).display),
           kp:[...document.querySelectorAll('#sheet .gdk>div')].map(e=>getComputedStyle(e).display),th:document.documentElement.dataset.theme,
           sw:document.documentElement.scrollWidth>innerWidth+1}})()""")
        if not info:
            probs.append(tag + ": the position strip is missing")
        else:
            if info["th"] != saved: probs.append(tag + ": theme is " + info["th"])
            if "1 bet on this game" not in info["txt"] or "could pay" not in info["txt"] or "Combo" in info["txt"]: probs.append(tag + ": strip text is " + repr(info["txt"]))
            if info["nums"]: probs.append(tag + ": the strip has a counting number")
            if info["top"] < info["boardBottom"] - 1 or info["bottom"] > 844: probs.append(tag + ": the strip is not right under the score on the first screen")
            if not info["buy"]: probs.append(tag + ": the buy bar is not on the first screen")
            if info["gtp"] and set(info["gtp"]) != {"none"}: probs.append(tag + ": the payout is repeated in the team rows: %s" % info["gtp"])
            if info["kp"][1:] and set(info["kp"][1:]) != {"none"}: probs.append(tag + ": the overview cells are not folded on a phone: %s" % info["kp"])
            if info["sw"]: probs.append(tag + ": sideways scroll")
        # no bets: no strip
        st["g"] = game([])
        pg.reload(); time.sleep(.4)
        pg.evaluate(f"openGame('{TK}')"); until(pg, "!!document.querySelector('#sheet .board2')")
        time.sleep(.8)
        if pg.evaluate("!!document.querySelector('#sheet .gpos')"):
            probs.append(tag + ": the strip is drawn with no bets")
        ctx.close()
    br.close()
print("errs:", ERRS)
if ERRS:
    probs.append("JS errors")
print("PROBLEMS:" if probs else "OK", probs or "")
sys.exit(1 if probs else 0)
