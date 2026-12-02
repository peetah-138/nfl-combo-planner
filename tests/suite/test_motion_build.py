# CHECK: group=page secs=60
"""Build motion (package 2): with motion on, the lock-in ring appears over the panel and goes away by itself, a bet that moved slides
(an animation runs, nothing is left behind), a card that left leaves a hidden ghost that is removed, a changed tag pops; with
reduced motion or data-motion=off none of it is created. The real renderBuild runs twice without errors and the scene is remembered,
and go() resets it. Asserts end states and created elements only, never timing. Display only."""
import sys, os, time, threading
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
    return A
W.load_engine = load
threading.Thread(target=W.webapp_main, daemon=True).start(); __import__("upwait").wait_up()
B = "http://127.0.0.1:" + os.environ.get("CW_WEBAPP_PORT", "8766")
from playwright.sync_api import sync_playwright
problems = []
def bad(m): problems.append(m); print("PROBLEM:", m)
def wait(pg, js, secs=12):
    for _ in range(int(secs / .2)):
        try:
            if pg.evaluate(js): return True
        except Exception:
            pass
        time.sleep(.2)
    return False

FAKE = """(()=>{const m=document.getElementById('main');const h=document.createElement('div');h.id='mbtest';
 h.innerHTML='<div class="card panel"><div class="pring">55%</div><div class="pitem" data-pid="a"><span class="ps"><span class="tag">Buying now</span></span></div><div class="pitem" data-pid="b"><span class="ps"></span></div><div class="pitem" data-pid="c">c</div></div>';
 m.prepend(h);return true})()"""
CHANGE = """(()=>{const r=document.getElementById('mbtest');const a=r.querySelector('[data-pid=a]');a.style.marginBottom='40px';
 r.querySelector('[data-pid=c]').remove();r.querySelector('[data-pid=a] .tag').textContent='Bought';
 const d=document.createElement('div');d.className='pitem';d.dataset.pid='z';d.textContent='new';r.querySelector('.panel').appendChild(d);})()"""

def run(pg, tag, want):
    pg.evaluate(FAKE)
    pg.evaluate("window.__an=0;const o=Element.prototype.animate;Element.prototype.animate=function(){window.__an++;return o.apply(this,arguments)};0")
    pg.evaluate("window.__pre=Mbuild.snap(document.getElementById('mbtest'))")
    pg.evaluate(CHANGE)
    res = pg.evaluate("Mbuild.after(window.__pre,document.getElementById('mbtest'))")
    ghosts = pg.evaluate("document.querySelectorAll('.mbl-ghost').length")
    pops = pg.evaluate("document.querySelectorAll('#mbtest .tag.mpop').length")
    anims = pg.evaluate("window.__an")
    lock = pg.evaluate("Mbuild.playLock('panel',document.getElementById('mbtest'))")
    ring = pg.evaluate("document.querySelectorAll('.mbl-ring').length")
    if want:
        if not (res and anims >= 2): bad(f"{tag}: nothing animated (res={res}, animate calls={anims})")
        if ghosts != 1: bad(f"{tag}: expected 1 ghost, got {ghosts}")
        if pops < 1: bad(f"{tag}: changed tag did not pop")
        if not (lock and ring == 1): bad(f"{tag}: no lock-in ring (lock={lock}, ring={ring})")
        if not wait(pg, "document.querySelectorAll('.mbl-ring,.mbl-ghost').length===0", 5): bad(f"{tag}: ring or ghost left behind")
    else:
        if res or ghosts or ring or lock or anims or pops:
            bad(f"{tag}: motion is off but something was created (res={res} ghosts={ghosts} ring={ring} anims={anims} pops={pops})")
    pg.evaluate("document.getElementById('mbtest').remove()")
    # a skeleton (empty picture) followed by real data: no second entrance and no chip pops from Build motion (the page's own fade owns it)
    pg.evaluate("(()=>{const h=document.createElement('div');h.id='mbtest';h.innerHTML='<div class=\"skel\"></div>';document.getElementById('main').prepend(h);})()")
    pg.evaluate("window.__pre=Mbuild.snap(document.getElementById('mbtest'))")
    pg.evaluate("document.getElementById('mbtest').innerHTML='<span class=\"chip\">NBA</span><div class=\"ccard\" data-i=\"1\">a</div><div class=\"ccard\" data-i=\"2\">b</div>'")
    pg.evaluate("window.__an=0;0")
    pg.evaluate("Mbuild.after(window.__pre,document.getElementById('mbtest'))")
    if pg.evaluate("window.__an") or pg.evaluate("document.querySelectorAll('#mbtest .mpop').length"):
        bad(f"{tag}: data replacing a skeleton still got an entrance or a chip pop")
    pg.evaluate("document.getElementById('mbtest').remove()")
    # the Bought lock-in: the real card markup is matched, the ring plays once the confirmation closes, and never blocks a tap
    pg.evaluate("window.__card=ccard({bought:1,fair:5,chance:.5,i:7,legs:[]});0")
    if 'data-bought' not in pg.evaluate("window.__card"): bad(f"{tag}: the bought card markup lost its data-bought hook")
    pg.evaluate("(()=>{const h=document.createElement('div');h.id='mbtest';h.innerHTML=window.__card+'<button id=mbb>tap</button>';document.getElementById('main').prepend(h);})()")
    pg.evaluate("okSheet('Bought','x','y')")
    if not pg.evaluate("document.getElementById('modal').classList.contains('on')&&!!document.querySelector('#modal .okcard')"):
        bad(f"{tag}: the Bought confirmation is not showing at once")
    pg.evaluate("closeModal()")
    if want:
        if not wait(pg, "document.querySelectorAll('#mbtest .ccard[data-bought] .mbl-ring').length===1", 4): bad(f"{tag}: the Bought lock-in never played on the bought card")
        else:
            if pg.evaluate("getComputedStyle(document.querySelector('#mbtest .mbl-ring')).pointerEvents") != "none": bad(f"{tag}: the lock-in ring can catch taps")
            pg.evaluate("window.__tap=0;document.getElementById('mbb').onclick=()=>window.__tap++;0")
            pg.click("#mbb", timeout=2000)
            if pg.evaluate("window.__tap") != 1: bad(f"{tag}: a tap during the lock-in did not land")
    else:
        time.sleep(.5)
        if pg.evaluate("document.querySelectorAll('.mbl-ring').length"): bad(f"{tag}: lock-in ring created with motion off")
    pg.evaluate("document.getElementById('mbtest').remove()")

with sync_playwright() as pw:
    br = pw.chromium.launch()
    for tag, scheme, rm, want in (("on-dark", "dark", "no-preference", True), ("on-light", "light", "no-preference", True),
                                  ("reduced", "dark", "reduce", False), ("off", "dark", "no-preference", False)):
        ctx = br.new_context(viewport={"width": 390, "height": 844}, color_scheme=scheme, has_touch=True, reduced_motion=rm)
        pg = ctx.new_page(); errs = []; pg.on("pageerror", lambda e: errs.append(str(e)))
        pg.add_init_script("localStorage.clear();localStorage.setItem('cw_view','build');localStorage.setItem('cw_lg','nba');localStorage.setItem('cw_pview','nba')"
                           + (";localStorage.setItem('cw_motion','off')" if tag == "off" else ""))
        pg.goto(B + "/app")
        if not wait(pg, "typeof Mbuild==='object'&&typeof renderBuild==='function'&&S.build&&S.build.board&&S.build.board.length>1", 40):
            bad(f"{tag}: the Build page didn't load"); ctx.close(); continue
        if tag == "off" and pg.evaluate("document.documentElement.dataset.motion") != "off": bad("off: data-motion not set")
        pg.evaluate("renderBuild()"); time.sleep(.3)
        sc = pg.evaluate("S.mb&&S.mb.scene")
        if not sc or not str(sc).startswith("build|"): bad(f"{tag}: scene not remembered ({sc})")
        pg.evaluate("renderBuild()"); time.sleep(.5)
        pg.evaluate("go('live')"); time.sleep(.3)
        if pg.evaluate("S.mb.scene") is not None: bad(f"{tag}: go() did not reset the scene")
        pg.evaluate("go('build')"); time.sleep(.5)
        run(pg, tag, want)
        if errs: bad(f"{tag}: page errors {errs[:2]}")
        ctx.close()
    br.close()
print(("PROBLEMS " + str(problems)) if problems else "PASS build motion (package 2): ring, slide, ghost and pop with motion on; none with reduced motion or off")
sys.exit(1 if problems else 0)
