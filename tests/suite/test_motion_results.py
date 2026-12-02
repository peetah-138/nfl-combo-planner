# CHECK: group=page secs=30
"""Motion package 4 (Results): the KPI tiles count up on the first paint after a skeleton, with the TRUE value in the text from the
first frame; a repaint with no skeleton never counts; under reduced motion / data-motion=off nothing animates; the Results skeleton
is layout-shaped. Asserts end states and classes only, never timing."""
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
    return A
W.load_engine = load
threading.Thread(target=W.webapp_main, daemon=True).start(); __import__("upwait").wait_up()
B = "http://127.0.0.1:" + os.environ.get("CW_WEBAPP_PORT", "8766")
from playwright.sync_api import sync_playwright
problems = []
def bad(m): problems.append(m); print("PROBLEM:", m)
HIST = [{"t": "A", "day": "2026-11-20", "week": "2026-11-16", "status": "won", "sports": ["nba"], "picks": ["Aces to win"], "cost": 5, "back": 14, "pl": 9},
        {"t": "B", "day": "2026-11-21", "week": "2026-11-16", "status": "won", "sports": ["nba"], "picks": ["Bees to win"], "cost": 54, "back": 70, "pl": 16}]
RES = {"pl": 25, "roi": .42, "settled": 2, "won": 2, "cashed": 0, "best": 16, "history": HIST, "weeks": [{"week": "2026-11-16", "pl": 25, "n": 2}], "board": {"n": 0}}
TEXT = "[...document.querySelectorAll('.kpis.rk .kpi b')].map(b=>b.textContent.trim())"
ARRIVE = "(r=>{S.res=null;S.an=null;S.lerr={};S.view='results';renderResults();S.res=r;renderResults()})(" + json.dumps(RES) + ")"
with sync_playwright() as pw:
    br = pw.chromium.launch()
    for scheme in ("dark", "light"):
        # motion on: a real arrival after a skeleton counts, and the text is true at once
        ctx = br.new_context(viewport={"width": 390, "height": 844}, color_scheme=scheme, has_touch=True, motion=True)
        pg = ctx.new_page(); errs = []; pg.on("pageerror", lambda e: errs.append(str(e)))
        pg.goto(B + "/app"); time.sleep(2.5)
        pg.evaluate("S.res=null;S.an=null;S.lerr={};S.view='results';renderResults()")
        if not pg.evaluate("!!document.querySelector('#main .mrk-sk .mrk-row')"): bad(f"{scheme}: skeleton has no history-row shape")
        if pg.evaluate("document.documentElement.scrollWidth>innerWidth+1"): bad(f"{scheme}: skeleton scrolls sideways")
        pg.evaluate("(r=>{S.res=r;S.an=null;renderResults()})(" + json.dumps(RES) + ")")
        first = pg.evaluate(TEXT)
        if not first or any(not t for t in first): bad(f"{scheme}: tiles empty {first}")
        if not pg.evaluate("document.querySelectorAll('.kpis.rk .kpi b.mcnt').length>0"): bad(f"{scheme}: no tile counts after a skeleton")
        # money tiles never count: exact true text on the first frame, no count overlay, no animation (owner rule)
        if pg.evaluate("[...document.querySelectorAll('.kpis.rk .kpi b')].filter(b=>b.textContent.includes('$')&&b.classList.contains('mcnt')).length"): bad(f"{scheme}: a dollar tile counted up")
        if [t for t in first if "$" in t] != ["+$25.00", "+$16.00"]: bad(f"{scheme}: money tiles not exact on first frame {first}")
        if pg.evaluate("[...document.querySelectorAll('.kpis.rk .kpi b')].filter(b=>b.textContent.includes('$')&&b.getAnimations().length).length"): bad(f"{scheme}: a dollar tile is animating")
        time.sleep(1.2)
        end = pg.evaluate(TEXT)
        if end != first: bad(f"{scheme}: text changed while counting {first} -> {end}")
        if not any("25.00" in t for t in end): bad(f"{scheme}: true profit missing {end}")
        # a repaint with no skeleton does not count again
        pg.evaluate("document.querySelectorAll('.kpis.rk .kpi b').forEach(b=>b.classList.remove('mcnt'))")
        pg.evaluate("(r=>{S.res=r;renderResults()})(" + json.dumps(RES) + ")"); time.sleep(0.3)
        if pg.evaluate("document.querySelectorAll('.kpis.rk .kpi b.mcnt').length"): bad(f"{scheme}: a plain repaint counted again")
        if errs: bad(f"{scheme}: JS errors {errs[:3]}")
        ctx.close()
    # reduced motion and the kill switch: nothing animates, text is the same true value
    for label, kw, off in (("reduced", dict(reduced_motion="reduce"), False), ("off", dict(reduced_motion="no-preference"), True)):
        ctx = br.new_context(viewport={"width": 390, "height": 844}, has_touch=True, **kw)
        pg = ctx.new_page(); errs = []; pg.on("pageerror", lambda e: errs.append(str(e)))
        pg.goto(B + "/app"); time.sleep(2.5)
        if off: pg.evaluate("document.documentElement.dataset.motion='off'")
        pg.evaluate(ARRIVE)
        if pg.evaluate("document.querySelectorAll('.kpis.rk .kpi b.mcnt').length"): bad(f"{label}: a tile counted")
        if pg.evaluate("document.getAnimations().filter(a=>a.effect&&a.effect.target&&a.effect.target.closest&&a.effect.target.closest('.kpis.rk')).length"): bad(f"{label}: tile animation running")
        if not any("25.00" in t for t in pg.evaluate(TEXT)): bad(f"{label}: true profit missing")
        if errs: bad(f"{label}: JS errors {errs[:3]}")
        ctx.close()
    br.close()
print("PROBLEMS" if problems else "ALL OK", len(problems))
sys.exit(1 if problems else 0)
