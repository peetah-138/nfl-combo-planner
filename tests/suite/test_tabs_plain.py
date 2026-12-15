# CHECK: group=page secs=12 retry
"""Games / Build / Results plain-English polish at 390x844, light and dark: Results shows the history right after the chart and a
"Behind the scenes" heading before the lab; the Build Look now button is 44px; the Games total chip has no sigma; no sideways scroll.
Prints PROBLEMS on any failure."""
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
    A.open_singles = lambda: []
    return A
W.load_engine = load
threading.Thread(target=W.webapp_main, daemon=True).start(); __import__("upwait").wait_up()   # waits for the port (was a fixed 3 s)
B = "http://127.0.0.1:" + os.environ.get("CW_WEBAPP_PORT", "8766")
from playwright.sync_api import sync_playwright
problems = []
def bad(m): problems.append(m); print("PROBLEM:", m)
def wait(pg, js, secs=12):
    for _ in range(int(secs / .2)):
        if pg.evaluate(js): return True
        time.sleep(.2)
    return False



CARD = {"name": "Boston Celtics", "opp": "New York Knicks", "sport": "nba", "ticker": "KXNBAGAME-26NOV28BOSNYK-BOS", "combos": 1, "pays": 12.5, "kind": "win",
        "state": "pre", "phase": "", "sc": None, "chance": .56, "singles": [{"kind": "total", "plain": "Over 225.5 total points"}], "spark": []}
RES = """()=>{S.an=null;S.res={pl:9,roi:.8,settled:1,won:1,cashed:0,best:9,board:{n:0},history:[{t:'A',day:'2026-11-20',week:'2026-11-15',status:'won',sports:['nba'],picks:['Aces to win'],cost:5,back:14,pl:9}],weeks:[{week:'2026-11-15',pl:9,n:1}]};
 S.view='results';try{renderResults()}catch(e){return {err:String(e.message)+' '+String(e.stack).split(' at ')[1]}}const m=document.querySelector('#main');const h=[...m.querySelectorAll('h2')].map(x=>x.textContent.trim());
 const lab=m.querySelector('h2.labhd'),hist=m.querySelector('.hfilters,#hist,[id*=hist]');
 return {h:h,lab:lab?lab.textContent:null,labSub:lab&&lab.nextElementSibling?lab.nextElementSibling.textContent:'',
  histBeforeLab:!!(hist&&lab&&(hist.compareDocumentPosition(lab)&4)),sideways:document.documentElement.scrollWidth>document.documentElement.clientWidth+1};}"""
BTN = """()=>{const d=document.createElement('div');d.id='pblock';d.innerHTML='<button class="btn acc">Look now</button>';document.querySelector('#main').appendChild(d);
 const h=d.querySelector('button').getBoundingClientRect().height;d.remove();return h;}"""
CHIP = """(c)=>{S.games={games:[c],fresh:null};S.view='games';render();return [...document.querySelectorAll('#main .gc .bets .bt')].map(b=>b.textContent.trim());}"""
with sync_playwright() as pw:
    br = pw.chromium.launch()
    for scheme in ("light", "dark"):
        ctx = br.new_context(viewport={"width": 390, "height": 844}, color_scheme=scheme, has_touch=True)
        pg = ctx.new_page(); errs = []; pg.on("pageerror", lambda e: errs.append(str(e)))
        pg.add_init_script("localStorage.clear();localStorage.setItem('cw_view','games')")
        __import__("upwait").open_app(pg, B, "games")
        t = scheme
        if not wait(pg, "typeof renderResults==='function'&&typeof gameCard==='function'&&!!document.querySelector('#main')", 20): bad(f"{t}: page didn't load")
        chips = pg.evaluate(CHIP, CARD)
        if not any(c.startswith("\u2195") for c in chips) or any("\u03a3" in c for c in chips): bad(f"{t}: total chip should start with the up-down arrow, no sigma: {chips}")
        r = pg.evaluate(RES)
        if r.get("err"): bad(f"{t}: renderResults threw {r['err']}"); ctx.close(); continue
        if r["lab"] != "Behind the scenes": bad(f"{t}: lab heading missing: {r}")
        if "Nothing here moves your money by itself" not in r["labSub"]: bad(f"{t}: lab promise missing: {r}")
        if not r["histBeforeLab"]: bad(f"{t}: history should sit before the lab heading: {r}")
        if r["sideways"]: bad(f"{t}: Results scrolls sideways")
        h = pg.evaluate(BTN)
        if h < 44: bad(f"{t}: Look now is {h}px tall")
        if errs: bad(f"{t}: JS errors {errs}")
        ctx.close()
    br.close()
print("PROBLEMS: " + " | ".join(problems) if problems else "all tab plain-English checks passed")
