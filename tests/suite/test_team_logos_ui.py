# CHECK: group=page secs=60
"""Team logos (display only). A Live leg row, a Games card, the game page head and the share card show the team's logo when ESPN's own
address came with the data, in a fixed-size box that holds the old coloured first-word mark underneath. Checked here with ESPN's image
host faked (nothing leaves the machine): a good logo covers the mark; a 404, a blocked host, being offline, an odd address and the
kill switch all leave exactly the old mark with the box the same size (no layout shift); width/height and lazy loading are set; the
memory of good/bad addresses is bounded and survives a reload (a known bad one is never asked for again); the share card still
exports a PNG with a logo, with a logo the host will not share with the canvas (CORS) and with none; both themes. Prints PROBLEMS on failure."""
import sys, os, time, threading, json, base64
exec(open("test_webapp_pw.py").read().split('sys.argv = ["combo_watcher.py", "--webapp"]')[0])
sys.argv = ["combo_watcher.py", "--webapp"]
import importlib.util
spec = importlib.util.spec_from_file_location("W", "wtest/combo_watcher.py")
W = importlib.util.module_from_spec(spec); spec.loader.exec_module(W)
threading.Thread(target=W.webapp_main, daemon=True).start(); __import__("upwait").wait_up()
B = "http://127.0.0.1:" + os.environ.get("CW_WEBAPP_PORT", "8766")
SHOTS = os.environ.get("CW_SHOTS", "")
from playwright.sync_api import sync_playwright

problems = []
def bad(m): problems.append(m); print("PROBLEM:", m)
def check(name, cond):
    print(("PASS " if cond else "FAIL ") + name)
    if not cond: bad(name)
def until(pg, js, secs=10):
    end = time.time() + secs
    while time.time() < end:
        try:
            if pg.evaluate(js): return True
        except Exception: pass
        time.sleep(.1)
    return False

# a 2x2 opaque PNG; served with and without CORS headers
PNG = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAIAAAACCAYAAABytg0kAAAAEklEQVR4nGP8z8Dwn4EIwDiqEAAeKAIB8Rc2BwAAAABJRU5ErkJggg==")
U = lambda n: f"https://a.espncdn.com/i/teamlogos/nfl/500/{n}.png"
HITS = []
def espn(route):
    u = route.request.url; HITS.append(u)
    n = u.rsplit("/", 1)[-1][:-4]
    if n == "gone": return route.fulfill(status=404, body="no")
    if n == "nocors": return route.fulfill(status=200, content_type="image/png", body=PNG)      # displays fine, taints a canvas
    route.fulfill(status=200, content_type="image/png", body=PNG, headers={"access-control-allow-origin": "*"})

def sc(me, opp, logo="", ologo=""):
    return {"me": 24, "opp": 17, "abbr": me, "opp_abbr": opp, "detail": "Q3 4:10", "logo": logo, "opp_logo": ologo}
LEGS = [{"ticker": "KXNFLGAME-26DEC14KCBUF-KC", "name": "Chiefs", "plain": "Chiefs to win", "opp": "Bills", "chance": .6, "live": .7, "res": None, "state": "live", "sport": "nfl",
         "score": "KC 24-17 BUF", "sc": sc("KC", "BUF", U("kc"), U("buf")), "side": "yes", "starts": ""},
        {"ticker": "KXNFLGAME-26DEC14DETGB-DET", "name": "Lions", "plain": "Lions to win", "opp": "Packers", "chance": .5, "live": .5, "res": None, "state": "live", "sport": "nfl",
         "score": "", "sc": sc("DET", "GB", U("gone"), U("gb")), "side": "yes", "starts": ""},
        {"ticker": "KXNFLTOTAL-26DEC14KCBUF-45", "name": "Over 45.5 points", "plain": "Over 45.5 points", "opp": "", "chance": .5, "res": None, "state": "live", "sport": "nfl",
         "score": "", "sc": sc("KC", "BUF", U("kc"), U("buf")), "side": "yes", "starts": ""}]
COMBO = {"t": "KXLIVE-1", "label": "Chiefs + Lions", "group": "pending", "status": "open", "cost": 3.0, "pays": 10.0, "p": .4, "offer": 3.5, "offer_real": True,
         "sports": ["nfl"], "legs": LEGS, "when": "Tonight", "why": "", "preview": ""}
LIVE = {"at": time.time(), "balance": 211.0, "combos": [COMBO], "today": {}, "singles": [], "auto_sell": True, "riding": 0, "staked": 0, "chance_one": 0, "best": 0,
        "cash_now": 0, "hold_value": 0, "locked": 0, "week_pl": 0.0, "games": [], "risk": None, "todo": [],
        "fresh": {"now": time.time(), "built": time.time() - 2, "scores": 3, "fast": True}}
def G(tk, name, opp, s, **kw):
    g = {"name": name, "opp": opp, "sport": "nfl", "ticker": tk, "combos": 1, "pays": 12.5, "kind": "win", "state": "live", "phase": "", "sc": s, "chance": .56,
         "singles": [], "spark": [[time.time() - 600 + i * 60, .5 + .01 * i] for i in range(8)]}
    g.update(kw); return g
CARDS = [G("KXNFLGAME-A-KC", "Kansas City Chiefs", "Buffalo Bills", sc("KC", "BUF", U("kc"), U("buf"))),
         G("KXNFLGAME-B-DET", "Detroit Lions", "Green Bay Packers", sc("DET", "GB", U("gone"), "")),
         G("KXNFLTOTAL-C-45", "Over 45.5", "", sc("KC", "BUF", U("kc"), U("buf")), kind="total", matchup="Chiefs at Bills")]
PROBE_CARDS = """(cards)=>{S.games={games:cards,fresh:null};S.view='games';render();
 return [...document.querySelectorAll('#main .gc')].map(e=>({tlg:[...e.querySelectorAll('.tlg')].map(t=>({ok:t.classList.contains('ok'),img:!!t.querySelector('img'),w:t.getBoundingClientRect().width,h:t.getBoundingClientRect().height,tx:t.querySelector('.tx').textContent})),h:e.getBoundingClientRect().height}))}"""

def run(br, scheme):
    ctx = br.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=3, color_scheme=scheme)
    ctx.route("https://a.espncdn.com/**", espn)
    p = ctx.new_page(); errs = []
    p.on("pageerror", lambda e: errs.append(str(e)))
    p.route("**/app/api/live*", lambda r: r.fulfill(status=200, content_type="application/json", body=json.dumps(LIVE)))
    p.goto(B + "/app"); until(p, "typeof Logo==='object'&&typeof soldSheet==='function'", 20)
    # ---- the pure pieces
    check(f"{scheme}: only https ESPN image addresses pass", p.evaluate("""[Logo.url('https://a.espncdn.com/i/teamlogos/nfl/500/kc.png')!=='',Logo.url('http://a.espncdn.com/i/x.png')==='',
      Logo.url('https://evil.example/x.png')==='',Logo.url('https://a.espncdn.com/x.png?q=1')==='',Logo.url('javascript:alert(1)')==='',Logo.url(null)===''].every(Boolean)"""))
    check(f"{scheme}: a total gets no logo; a team leg does", p.evaluate("(()=>{const L=%s;return Logo.ofLeg(L[2])===null&&Logo.ofLeg(L[0]).endsWith('/kc.png')})()" % json.dumps(LEGS)))
    # ---- Games cards
    r = p.evaluate(PROBE_CARDS, CARDS); until(p, "document.querySelectorAll('.gc .tlg.ok').length>=2", 8)
    # the 404 logo (card 2) is only a mark once its image has failed and been removed; the good logos loading first does not mean that
    # has happened yet, so wait for it (the checks below still assert the same thing, just not before the page has settled)
    until(p, "(()=>{const t=document.querySelectorAll('#main .gc')[1].querySelector('.tlg');return !!t&&!t.querySelector('img')&&!t.classList.contains('ok')})()", 8)
    r = p.evaluate("""()=>[...document.querySelectorAll('#main .gc')].map(e=>({tlg:[...e.querySelectorAll('.tlg')].map(t=>({ok:t.classList.contains('ok'),img:!!t.querySelector('img'),w:t.getBoundingClientRect().width,h:t.getBoundingClientRect().height,tx:t.querySelector('.tx').textContent,
       lazy:t.querySelector('img')&&t.querySelector('img').loading,wa:t.querySelector('img')&&t.querySelector('img').getAttribute('width'),ha:t.querySelector('img')&&t.querySelector('img').getAttribute('height'),nat:t.querySelector('img')&&t.querySelector('img').naturalWidth}))}))""")
    check(f"{scheme}: a card with both logos shows both on a plate, mark hidden", len(r[0]["tlg"]) == 2 and all(t["ok"] and t["img"] for t in r[0]["tlg"]))
    check(f"{scheme}: logos are lazy with width and height set", all(t["lazy"] == "lazy" and t["wa"] == "22" and t["ha"] == "22" for t in r[0]["tlg"]))
    check(f"{scheme}: a 404 logo and a missing one fall back to the mark, same size", len(r[1]["tlg"]) == 2 and not r[1]["tlg"][0]["ok"] and not r[1]["tlg"][0]["img"] and r[1]["tlg"][0]["tx"] == "DET"
          and not r[1]["tlg"][1]["img"] and all(t["w"] == 22 and t["h"] == 22 for t in r[1]["tlg"] + r[0]["tlg"]))
    check(f"{scheme}: a total card has no logo boxes", r[2]["tlg"] == [])
    # ---- no layout shift: the card is the same height with logos, failed logos and none
    h_ok = p.evaluate("[...document.querySelectorAll('#main .gc')].map(e=>e.getBoundingClientRect().height)")
    p.evaluate("localStorage.setItem('cw_logos','off');Logo._reset()")
    h_off = p.evaluate("(cards)=>{render();return [...document.querySelectorAll('#main .gc')].map(e=>e.getBoundingClientRect().height)}", CARDS)
    check(f"{scheme}: switching logos off does not change any card height (no layout shift)", all(abs(a - b) < .6 for a, b in zip(h_ok[:2], h_off[:2])))
    check(f"{scheme}: kill switch (cw_logos=off) leaves only marks", p.evaluate("document.querySelectorAll('#main .tlg img').length===0&&document.querySelectorAll('#main .tlg').length>=4"))
    p.evaluate("localStorage.removeItem('cw_logos');Logo._reset()")
    # ---- Live leg row
    p.evaluate("S.live=%s;S.view='live';S.open={'KXLIVE-1':true};render()" % json.dumps(LIVE)); until(p, "document.querySelectorAll('.lrow .tlg').length>=2", 8)
    check(f"{scheme}: an open Live combo shows a logo box on its team legs only", p.evaluate("document.querySelectorAll('.lrow .tlg').length===2"))
    until(p, "document.querySelectorAll('.lrow .tlg.ok').length>=1", 8)
    check(f"{scheme}: the loaded logo hides its mark, the 404 one keeps it", p.evaluate("(()=>{const t=[...document.querySelectorAll('.lrow .tlg')];return t[0].classList.contains('ok')&&!t[1].classList.contains('ok')})()"))
    # ---- the bounded memory
    until(p, "Object.keys(Logo._mem()).length>=2", 5)
    p.wait_for_timeout(900)
    st = p.evaluate("JSON.parse(localStorage.getItem('cw_logos_v1')||'{}')")
    check(f"{scheme}: good and bad addresses are remembered on this phone", st.get(U("kc"), [0])[0] == 1 and st.get(U("gone"), [0])[0] == -1)
    p.evaluate("(()=>{for(let i=0;i<400;i++)Logo.note('https://a.espncdn.com/i/teamlogos/nfl/500/x'+i+'.png',i%2==0)})()"); p.wait_for_timeout(900)
    check(f"{scheme}: the memory stays bounded", p.evaluate("Object.keys(JSON.parse(localStorage.getItem('cw_logos_v1'))).length<=LG_MAX"))
    p.evaluate("localStorage.removeItem('cw_logos_v1');Logo._reset()")
    # ---- a known-bad address is never asked for again after a reload; a known-good one shows at once
    p.evaluate("Logo.note(%s,false);Logo.note(%s,true)" % (json.dumps(U("gone")), json.dumps(U("kc")))); p.wait_for_timeout(900)
    p.reload(); until(p, "typeof Logo==='object'", 15); HITS.clear()
    html = p.evaluate("[Logo.html(%s,'Lions',20),Logo.html(%s,'Chiefs',20)]" % (json.dumps(U("gone")), json.dumps(U("kc"))))
    check(f"{scheme}: a remembered-bad logo renders no image tag, a remembered-good one renders already shown", "<img" not in html[0] and "<img" in html[1] and 'tlg ok' in html[1])
    # ---- offline
    ctx.set_offline(True)
    off = p.evaluate("Logo.html(%s,'Chiefs',20)" % json.dumps(U("buf")))
    check(f"{scheme}: offline renders the mark with no image request", "<img" not in off and "tx" in off)
    ctx.set_offline(False)
    # ---- the share card
    # a canvas that a logo tainted refuses toDataURL (a real browser does when the host sends no CORS header); here simulated, since
    # the fake network does not enforce CORS. The card must repaint with marks only and still export.
    p.evaluate("""(()=>{window.__draw=0;const d=CanvasRenderingContext2D.prototype.drawImage,t=CanvasRenderingContext2D.prototype.setTransform,u=HTMLCanvasElement.prototype.toDataURL;
      CanvasRenderingContext2D.prototype.drawImage=function(){window.__draw++;this.canvas.__t=window.__taint?1:this.canvas.__t;return d.apply(this,arguments)};
      CanvasRenderingContext2D.prototype.setTransform=function(){this.canvas.__t=0;return t.apply(this,arguments)};
      HTMLCanvasElement.prototype.toDataURL=function(){if(this.__t)throw new DOMException('tainted','SecurityError');return u.apply(this,arguments)};})()""")
    for case, legs, logos, taint, want in (("a logo", ["Chiefs to win", "Over 45.5 points"], [U("kc"), None], 0, "drawn"),
                                           ("a canvas-tainting logo (CORS)", ["Chiefs to win", "Lions to win"], [U("kc"), U("gone")], 1, "marks"),
                                           ("a logo that fails to load", ["Chiefs to win", "Lions to win"], [U("gone"), U("gone")], 0, "marks"),
                                           ("no logos", ["Chiefs to win"], [], 0, "marks")):
        p.evaluate("Logo._reset();closeModal()")
        p.evaluate("""([legs,logos,t])=>{window.__draw=0;window.__taint=t;soldSheet({label:'x',back:3.61,cost:2.19,legs,logos})}""", [legs, logos, taint])
        until(p, "!!document.querySelector('#sheet .sharebtn')", 5)
        p.evaluate("document.querySelector('#sheet .sharebtn').click()")
        until(p, "(document.querySelector('#shcimg')||{}).src&&document.querySelector('#shcimg').src.startsWith('data:image/png')", 6)
        p.wait_for_timeout(1500)
        png = p.evaluate("(document.querySelector('#shcimg')||{}).src||''")
        check(f"{scheme}: share card with {case} still exports a PNG", png.startswith("data:image/png") and len(png) > 5000 and p.evaluate("S.shc.f&&S.shc.f.size>5000&&S.shc.f.type==='image/png'"))
        n = p.evaluate("window.__draw")
        if want == "drawn":
            check(f"{scheme}: share card with {case}: the logo is drawn on the card", n >= 1 and p.evaluate("!S.shc.cv.__t"))
        elif taint:
            check(f"{scheme}: share card with {case}: tried the logo, then repainted with marks only", n >= 1 and p.evaluate("!S.shc.cv.__t&&S.shc.imgs===null"))
        else:
            check(f"{scheme}: share card with {case}: every leg keeps its mark", n == 0)
        if want == "drawn" and SHOTS:
            open(os.path.join(SHOTS, f"logos_card_{scheme}.png"), "wb").write(base64.b64decode(png.split(",", 1)[1]))
        p.evaluate("closeModal()")
    check(f"{scheme}: no sideways scroll", not p.evaluate("document.documentElement.scrollWidth>innerWidth+1"))
    check(f"{scheme}: no JS errors", not errs)
    if errs: print("errs:", errs)
    if SHOTS:
        p.evaluate("Logo._reset();localStorage.removeItem('cw_logos_v1')"); p.evaluate(PROBE_CARDS, CARDS); p.wait_for_timeout(1200)
        p.screenshot(path=os.path.join(SHOTS, f"logos_games_{scheme}.png"))
        p.evaluate("S.live=%s;S.view='live';S.open={'KXLIVE-1':true};render()" % json.dumps(LIVE)); p.wait_for_timeout(1200)
        p.screenshot(path=os.path.join(SHOTS, f"logos_live_{scheme}.png"))
    ctx.close()

with sync_playwright() as pw:
    br = pw.chromium.launch()
    for scheme in ("dark", "light"): run(br, scheme)
    br.close()

# the money path files never mention logos
repo = os.environ.get("REPO", "..")
for f in ("sell_single.js", "buy_straight.js", "stake.js", "build_cards.js", "build_sections.js", "build.js", "press.js", "fullauto.js"):
    pth = os.path.join(repo, "watcher", "spa", f)
    if os.path.exists(pth):
        check(f"{f} (sell/buy screens) never touches logos", "Logo" not in open(pth).read())
print("PROBLEMS: " + " | ".join(problems) if problems else "all team logo checks passed")
sys.exit(1 if problems else 0)
