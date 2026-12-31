# CHECK: group=page secs=30
"""Hold to buy and sell (hold.js): a tap on a money button does nothing, a full hold runs it once, and letting go, sliding away or a
price change during the hold sends nothing. The hold runs on a stand-in button, so no order path is touched."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import upwait
from playwright.sync_api import sync_playwright

fails = []


def ok(name, cond, extra=""):
    print(("PASS " if cond else "FAIL ") + name + (" " + str(extra) if extra and not cond else ""))
    if not cond:
        fails.append(name)


SPA = os.path.join(os.environ["REPO"], "watcher", "spa")
js = open(os.path.join(SPA, "hold.js"), encoding="utf-8").read()
css = open(os.path.join(SPA, "hold.css"), encoding="utf-8").read()
PAGE = """<meta name=viewport content="width=device-width"><style>button{font-size:20px;padding:14px 60px}%s</style>
<div id=box></div><script>window.said=[];function toast(m){said.push(m)}function hap(){}window.n=0;window.sure=[];
function draw(key){box.innerHTML='<button id=b data-hold="'+key+'" onclick="n++;sure.push(this.dataset.sure||\\'\\')">Buy</button>'}
%s;draw('k1')</script>""" % (css, js)

with sync_playwright() as p:
    br = p.chromium.launch()
    pg = br.new_page(viewport={"width": 390, "height": 844}, has_touch=True, hold=True)
    errs = []
    pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.set_content(PAGE)
    mid = lambda: (lambda r: (r["x"] + r["width"] / 2, r["y"] + r["height"] / 2))(pg.locator("#b").bounding_box())
    n = lambda: pg.evaluate("n")

    def press(ms, during=None):
        x, y = mid()
        pg.mouse.move(x, y)
        pg.mouse.down()
        if during:
            during(x, y)
        pg.wait_for_timeout(ms)
        pg.mouse.up()

    def fill():
        return pg.evaluate("(()=>{const m=getComputedStyle(b,'::before').transform.match(/matrix\\(([^,]+)/);return m?+m[1]:-1})()")
    half = []
    pg.evaluate("document.documentElement.dataset.motion='off'")
    press(0, lambda x, y: (pg.wait_for_timeout(350), half.append(fill())))
    ok("the button fills while held, animations off too", 0.2 < half[0] < 0.9, half)
    ok("and empties when let go", fill() == 0, fill())

    press(60)
    ok("a tap does nothing", n() == 0, n())
    ok("and says to hold", "Press and hold" in " ".join(pg.evaluate("said")))
    press(300)
    ok("letting go early does nothing", n() == 0, n())
    press(1100)
    ok("a full hold runs the button once", n() == 1, n())
    ok("with the second-tap step counted as done", pg.evaluate("sure") == ["1"], pg.evaluate("sure"))
    press(1100, lambda x, y: pg.mouse.move(x + 60, y))
    ok("sliding away cancels", n() == 1, n())
    press(1100, lambda x, y: pg.evaluate("setTimeout(()=>draw('k1'),150)"))
    ok("a redraw with the same price carries the hold on", n() == 2, n())
    pg.evaluate("said.length=0")
    press(1100, lambda x, y: pg.evaluate("setTimeout(()=>draw('k2'),150)"))
    ok("a price change during the hold sends nothing", n() == 2, n())
    ok("and says so", "nothing was sent" in " ".join(pg.evaluate("said")))
    pg.evaluate("draw('k1')")
    press(1100, lambda x, y: pg.evaluate("setTimeout(()=>{b.disabled=true},150)"))
    ok("a button disabled during the hold sends nothing", n() == 2, n())
    pg.evaluate("draw('k1');said.length=0")
    pg.wait_for_timeout(1600)
    pg.focus("#b")
    pg.keyboard.press("Enter")
    ok("keyboard: the first press only asks", n() == 2 and "Press again" in " ".join(pg.evaluate("said")), n())
    pg.keyboard.press("Enter")
    ok("keyboard: the second press runs it", n() == 3, n())
    pg.evaluate("draw('k3');said.length=0")
    pg.focus("#b")
    pg.keyboard.press("Enter")
    pg.evaluate("draw('k3')")
    pg.focus("#b")
    pg.keyboard.press("Enter")
    ok("keyboard: a redraw between the two presses does not lose the first", n() == 4, n())
    # one held Enter auto-repeats: it must never answer "Press again" by itself
    pg.evaluate("draw('k8')")
    pg.focus("#b")
    for _ in range(3):
        pg.keyboard.down("Enter")
    pg.keyboard.up("Enter")
    ok("keyboard: a held Enter does not confirm itself", n() == 4, n())
    # a finger, with the button redrawn under it and lifted early: the lift must still cancel
    cdp = pg.context.new_cdp_session(pg)
    pg.evaluate("draw('k4')")
    x, y = mid()
    cdp.send("Input.dispatchTouchEvent", {"type": "touchStart", "touchPoints": [{"x": x, "y": y}]})
    pg.wait_for_timeout(100)
    pg.evaluate("draw('k4')")
    pg.wait_for_timeout(100)
    cdp.send("Input.dispatchTouchEvent", {"type": "touchEnd", "touchPoints": []})
    pg.wait_for_timeout(900)
    ok("a finger lifted after a redraw sends nothing", n() == 4, n())
    cdp.send("Input.dispatchTouchEvent", {"type": "touchStart", "touchPoints": [{"x": x, "y": y}]})
    pg.wait_for_timeout(1100)
    cdp.send("Input.dispatchTouchEvent", {"type": "touchEnd", "touchPoints": []})
    ok("a finger held runs it once", n() == 5, n())
    ok("no JS errors", not errs, errs)
    br.close()

build = open(os.path.join(SPA, "build.js"), encoding="utf-8").read()
ok("panel holds name each bet and stake", all(k in build for k in ("approve:${esc(p.at)}:${holdBets(items)}", "add:${holdBets(items)}", "extra:${holdBets(live)}")))

# every button that places an order is marked (a new one must be added here and given data-hold)
for fname, calls in {"build.js": ["buy(${c.i},true)", "buy(${c.i},false,this)", "panelApprove(this)", "panelAdd(this)", "panelAdd(this,'extra')"],
                     "buy_straight.js": ["sbBuy(this)"], "sell_single.js": ["ssSell(this)"], "live.js": ["doSell(", "fbHedge(this)"],
                     "longshots.js": ["lsBuy(this.dataset.lsid"], "results.js": ["potGo(this)"], "ideas.js": ["'buySingle':'buyIdea'"]}.items():
    text = open(os.path.join(SPA, fname), encoding="utf-8").read()
    for call in calls:
        tags = [t for t in text.split("<button")[1:] if call in t.split("</button>")[0]]
        ok("%s %s is held" % (fname, call), tags and all("data-hold=" in t.split("</button>")[0] for t in tags))

sys.exit(1 if fails else 0)
