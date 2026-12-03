# CHECK: group=page secs=40
"""Motion round 3, package 1 (motion8.js / motion8.css) in a real browser at phone size, dark and light: a tab change slides in from the
side its tab lives on, a second toast hands the first off (a ghost lifts away, the new text is on screen at once), a tappable toast can be
swiped away, a sheet pulled down has rubber-band resistance and a quick flick closes it. With data-motion=off none of it animates and the
same actions still work. Prints PROBLEMS on any failure."""
exec(open("test_settings.py").read().split("with sync_playwright() as pw:")[0])

problems = []
def bad(m): problems.append(m); print("PROBLEM:", m)

def wait(pg, js, secs=12):
    for _ in range(int(secs / .2)):
        if pg.evaluate(js): return True
        time.sleep(.2)
    return False

TOUCH = """(([type,sel,y,x])=>{const el=document.querySelector(sel);const t=new Touch({identifier:1,target:el,clientX:x,clientY:y});
 el.dispatchEvent(new TouchEvent(type,{bubbles:true,cancelable:true,touches:type==='touchend'?[]:[t],changedTouches:[t]}));})"""

with sync_playwright() as pw:
    br = pw.chromium.launch()
    for scheme in ("dark", "light"):
        for off in (False, True):
            tag = f"{scheme}/{'off' if off else 'on'}"
            ctx = br.new_context(viewport={"width": 390, "height": 844}, color_scheme=scheme, has_touch=True,
                                 reduced_motion="reduce" if off else "no-preference")
            pg = ctx.new_page(); errs = []; pg.on("pageerror", lambda e: errs.append(str(e)))
            pg.add_init_script("localStorage.setItem('cw_view','live');" + ("(function s(){try{document.documentElement.dataset.motion='off'}catch(e){setTimeout(s,0)}})()" if off else ""))
            pg.goto(B + "/app")
            if not wait(pg, "!!document.querySelector('.hv .big')", 25): bad(f"{tag}: the Live hero didn't draw")
            time.sleep(.8)
            ok_now = pg.evaluate("Motion.ok()")
            if ok_now == off: bad(f"{tag}: Motion.ok() is {ok_now}")

            # ---- tab slide: a classes recorder on <main>
            pg.evaluate("window.__mc=new Set();new MutationObserver(()=>document.querySelector('main').classList.forEach(c=>__mc.add(c))).observe(document.querySelector('main'),{attributes:true,attributeFilter:['class']})")
            pg.evaluate("go('games')"); time.sleep(.6)
            cl = pg.evaluate("[...__mc]")
            if off and ("sw-l" in cl or "sw-r" in cl): bad(f"{tag}: a tab change slid with motion off: {cl}")
            if not off and "sw-l" not in cl: bad(f"{tag}: going right gave no sw-l: {cl}")
            pg.evaluate("__mc.clear();go('live')"); time.sleep(.6)
            cl = pg.evaluate("[...__mc]")
            if not off and "sw-r" not in cl: bad(f"{tag}: going left gave no sw-r: {cl}")
            if pg.evaluate("S.view") != "live": bad(f"{tag}: the tab did not change")

            # ---- toast hand-off
            pg.evaluate("toast('First one',4000)"); time.sleep(.3)
            pg.evaluate("toast('Second one',4000)"); time.sleep(.1)
            ghosts = pg.evaluate("document.querySelectorAll('.toast.m8ghost').length")
            txt = pg.evaluate("document.getElementById('toast').textContent")
            if "Second one" not in txt: bad(f"{tag}: the new toast text wasn't on screen at once: {txt!r}")
            if off and ghosts: bad(f"{tag}: a ghost toast appeared with motion off")
            if not off and ghosts != 1: bad(f"{tag}: expected 1 ghost toast, got {ghosts}")
            time.sleep(.7)
            if pg.evaluate("document.querySelectorAll('.toast.m8ghost').length"): bad(f"{tag}: the ghost toast wasn't removed")

            # ---- swipe a tappable toast away
            pg.evaluate("window.__tapped=0;toast('Tap or swipe me',8000,'',()=>{__tapped++})"); time.sleep(.4)
            box = pg.evaluate("(()=>{const r=document.getElementById('toast').getBoundingClientRect();return [r.left+r.width/2,r.top+r.height/2]})()")
            x, y = box
            pg.evaluate(TOUCH, ["touchstart", "#toast", y, x]); pg.evaluate(TOUCH, ["touchmove", "#toast", y, x + 40])
            pg.evaluate(TOUCH, ["touchmove", "#toast", y, x + 160]); pg.evaluate(TOUCH, ["touchend", "#toast", y, x + 160])
            time.sleep(.7)
            if pg.evaluate("document.getElementById('toast').classList.contains('on')"): bad(f"{tag}: a swiped toast stayed on")
            if pg.evaluate("__tapped"): bad(f"{tag}: a swipe counted as a tap")

            # ---- sheet: rubber band and flick
            pg.evaluate("modal('<h3>Sheet</h3><p>hello</p>')"); time.sleep(.6)
            sy = pg.evaluate("(()=>{const r=document.getElementById('sheet').getBoundingClientRect();return r.top+40})()")
            pg.evaluate(TOUCH, ["touchstart", "#sheet", sy, 100]); pg.evaluate(TOUCH, ["touchmove", "#sheet", sy + 60, 100])
            pg.evaluate(TOUCH, ["touchmove", "#sheet", sy + 100, 100])
            tr = pg.evaluate("document.getElementById('sheet').style.transform")
            if tr != "translateY(100px)": bad(f"{tag}: under the dismiss point the sheet should follow 1:1, got {tr!r}")
            pg.evaluate(TOUCH, ["touchmove", "#sheet", sy + 210, 100])
            tr = pg.evaluate("document.getElementById('sheet').style.transform")
            if tr != "translateY(165px)": bad(f"{tag}: past the dismiss point the pull should be resisted to 165px, got {tr!r}")
            op = pg.evaluate("document.getElementById('modal').style.getPropertyValue('--m8bd')")
            if not op or float(op) >= 1: bad(f"{tag}: the backdrop did not lighten while pulled ({op!r})")
            pg.evaluate(TOUCH, ["touchend", "#sheet", sy + 210, 100]); time.sleep(.5)
            if pg.evaluate("document.getElementById('modal').classList.contains('on')"): bad(f"{tag}: a far pull didn't close the sheet")
            if pg.evaluate("document.getElementById('modal').style.getPropertyValue('--m8bd')"): bad(f"{tag}: the backdrop opacity wasn't cleared")
            # a short slow pull springs back and stays open
            pg.evaluate("modal('<h3>Sheet</h3>')"); time.sleep(.6)
            pg.evaluate(TOUCH, ["touchstart", "#sheet", sy, 100]); pg.evaluate(TOUCH, ["touchmove", "#sheet", sy + 30, 100])
            time.sleep(.6); pg.evaluate(TOUCH, ["touchend", "#sheet", sy + 30, 100]); time.sleep(.3)
            if not pg.evaluate("document.getElementById('modal').classList.contains('on')"): bad(f"{tag}: a short slow pull closed the sheet")
            pg.evaluate("closeModal()")
            if errs: bad(f"{tag}: JS errors: {errs[:3]}")
            print(tag, "done")
            ctx.close()
    br.close()
print("PROBLEMS: " + "; ".join(problems) if problems else "all motion shell checks passed")
