# CHECK: group=page secs=30
"""motion11 (display only): the settings search makes room for Cancel while typing, pop-ups grow from the tapped spot, the share card
leans with a dragging finger and springs back. Phone and desktop: no JS errors, no sideways scroll."""
import sys, os, threading
exec(open("test_webapp_pw.py").read().split('sys.argv = ["combo_watcher.py", "--webapp"]')[0])
sys.argv = ["combo_watcher.py", "--webapp"]
import importlib.util
spec = importlib.util.spec_from_file_location("W", "wtest/combo_watcher.py")
W = importlib.util.module_from_spec(spec); spec.loader.exec_module(W)
threading.Thread(target=W.webapp_main, daemon=True).start()
import upwait; upwait.wait_up()
B = "http://127.0.0.1:" + os.environ.get("CW_WEBAPP_PORT", "8766")
from playwright.sync_api import sync_playwright
ok = lambda n, c, *why: print(("PASS " if c else "PROBLEMS: ") + n + ("" if c or not why else f" {why}"))
SHOTS = os.environ.get("SHOTS") or ""
with sync_playwright() as p:
    br = p.chromium.launch()
    for name, kw in (("phone", dict(viewport={"width": 390, "height": 844}, has_touch=True)), ("desktop", dict(viewport={"width": 1280, "height": 860}))):
        pg = br.new_context(color_scheme="dark", reduced_motion="no-preference", **kw).new_page(); errs = []
        pg.on("pageerror", lambda e: errs.append(str(e)))
        upwait.open_app(pg, B, "settings")
        pg.wait_for_selector("#sq")
        w0 = pg.evaluate("document.getElementById('sq').offsetWidth")
        pg.click("#sq"); pg.keyboard.type("pause")
        pg.wait_for_function(f"document.getElementById('sq').offsetWidth < {w0 - 60} && getComputedStyle(document.querySelector('.scancel')).opacity === '1'")
        if SHOTS: pg.screenshot(path=f"{SHOTS}/{name}-search.png")
        ok(name + ": search makes room for Cancel", True)
        pg.click(".scancel")
        pg.wait_for_function(f"document.getElementById('sq').value === '' && document.activeElement.id !== 'sq' && document.getElementById('sq').offsetWidth >= {w0 - 1}")
        ok(name + ": Cancel clears and closes", True)
        pg.mouse.click(20, 400)
        anims = pg.evaluate("(()=>{modal('<h3>Test</h3><p>Hello</p>');return new Promise(r=>requestAnimationFrame(()=>r(document.getElementById('sheet').getAnimations().filter(a=>a.constructor.name==='Animation').length)))})()")
        ok(name + ": a pop-up grows from the tap", anims >= 1, anims)
        f = pg.evaluate("[M11.from({x:20,y:400},{left:100,top:100,width:400,height:200},false).transform, M11.from({x:20,y:800},{left:0,top:500,width:390,height:344},true).transform, M11.lean(99), M11.lean(-99), M11.lean(0)]")
        ok(name + ": it leans to the tapped side; tilt is capped", f[0].startswith("translate(-") and f[1].startswith("translate(-") and "100%" in f[1] and f[2:] == [12, -12, 0], f)
        pg.evaluate("closeModal&&closeModal()") if pg.evaluate("typeof closeModal==='function'") else pg.evaluate("document.getElementById('modal').classList.remove('on')")
        pg.evaluate("modal('<div class=\"shc\"><img id=\"shcimg\" alt=\"card\" style=\"width:240px;height:300px;background:#246\"></div>')")
        pg.wait_for_function("document.getElementById('sheet').getAnimations().every(a=>a.playState!=='running')")
        box = pg.locator("#shcimg").bounding_box()
        pg.mouse.move(box["x"] + 30, box["y"] + 100); pg.mouse.down(); pg.mouse.move(box["x"] + 200, box["y"] + 100, steps=4)
        tilted = pg.evaluate("getComputedStyle(document.getElementById('shcimg')).transform")
        pg.mouse.up()
        ok(name + ": the card leans, then springs back", tilted.startswith("matrix3d") and pg.evaluate("document.getElementById('shcimg').style.transform") == "", tilted)
        pg.evaluate("document.documentElement.dataset.motion='off'")
        pg.mouse.move(box["x"] + 30, box["y"] + 100); pg.mouse.down(); pg.mouse.move(box["x"] + 200, box["y"] + 100, steps=4)
        ok(name + ": motion off, no lean", pg.evaluate("document.getElementById('shcimg').style.transform") == "")
        pg.mouse.up()
        ok(name + ": no errors, no sideways scroll", not errs and pg.evaluate("document.documentElement.scrollWidth <= innerWidth"), errs)
    br.close()
os._exit(0)
