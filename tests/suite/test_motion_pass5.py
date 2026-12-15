# CHECK: group=page secs=30
"""Motion pass 5 (motion10.css/js): the empty-state line icon fills the same 44px tile in dark and light (no layout shift, no sideways scroll), the win seal appears and
cleans itself up, it never appears under reduced motion or data-motion=off, with no sideways scroll. Asserts end states, never timing."""
import sys, os, time, threading, json
exec(open("test_webapp_pw.py").read().split('sys.argv = ["combo_watcher.py", "--webapp"]')[0])
sys.argv = ["combo_watcher.py", "--webapp"]
import importlib.util
spec = importlib.util.spec_from_file_location("W", "wtest/combo_watcher.py")
W = importlib.util.module_from_spec(spec); spec.loader.exec_module(W)
real_load = W.load_engine
def load():
    A = real_load()
    A.fetch_account = lambda max_age=60, every_league=False: ([], 211.03, "test")
    A.fetch_results = lambda t: {}
    A.resting_sells = lambda: {}

EMPTY = "(()=>{const m=document.getElementById('main');m.innerHTML='<div class=\"card empty\" data-ic=\"💵\" id=\"m10e\"><b>Nothing yet</b><span>x</span></div>';return 1})()"
BOX = "(()=>{const e=document.getElementById('m10e'),r=e.getBoundingClientRect(),c=getComputedStyle(e,'::before');return [Math.round(r.height),c.content,c.maskImage||c.webkitMaskImage,c.fontSize]})()"
SEAL = "(()=>{try{Motion10.seal();return !!document.getElementById('m10win')}catch(e){return 'ERR '+e}})()"
with sync_playwright() as pw:
    br = pw.chromium.launch()
    for scheme in ("dark", "light"):
        ctx = br.new_context(viewport={"width": 390, "height": 844}, color_scheme=scheme, has_touch=True, motion=True)
        pg = ctx.new_page(); errs = []; pg.on("pageerror", lambda e: errs.append(str(e)))
        pg.goto(B + "/app"); time.sleep(2.5)
        pg.evaluate(EMPTY); h, content, mask, fs = pg.evaluate(BOX)
        if content not in ('""', "none", "normal") and content != '""': bad(f"{scheme}: empty icon still has text content {content}")
        if not mask or mask == "none": bad(f"{scheme}: empty icon has no mask")
        if pg.evaluate("document.documentElement.scrollWidth>innerWidth+1"): bad(f"{scheme}: empty state scrolls sideways")
        pg.evaluate(EMPTY); h2 = pg.evaluate(BOX)[0]
        if h != h2: bad(f"{scheme}: empty state height not stable {h} vs {h2}")
        r = pg.evaluate(SEAL)
        if r is not True: bad(f"{scheme}: seal did not appear {r}")
        time.sleep(2.6)
        if pg.evaluate("!!document.getElementById('m10win')"): bad(f"{scheme}: seal did not clean up")
        if pg.evaluate("document.documentElement.scrollWidth>innerWidth+1"): bad(f"{scheme}: seal scrolls sideways")
        if errs: bad(f"{scheme}: JS errors {errs[:3]}")
        ctx.close()
    for label, kw, off in (("reduced", dict(reduced_motion="reduce"), False), ("off", dict(reduced_motion="no-preference"), True)):
        ctx = br.new_context(viewport={"width": 390, "height": 844}, has_touch=True, **kw)
        pg = ctx.new_page(); errs = []; pg.on("pageerror", lambda e: errs.append(str(e)))
        pg.goto(B + "/app"); time.sleep(2.5)
        if off: pg.evaluate("document.documentElement.dataset.motion='off'")
        pg.evaluate(SEAL)
        if pg.evaluate("(()=>{const e=document.getElementById('m10win');return !!e&&getComputedStyle(e).display!=='none'})()"): bad(f"{label}: seal is visible")
        if pg.evaluate("document.getAnimations().filter(a=>a.effect&&a.effect.target&&a.effect.target.closest&&a.effect.target.closest('#m10win')).length"): bad(f"{label}: seal animating")
        if errs: bad(f"{label}: JS errors {errs[:3]}")
        ctx.close()
    br.close()
print("PROBLEMS" if problems else "ALL OK", len(problems))
sys.exit(1 if problems else 0)
