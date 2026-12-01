# CHECK: group=page secs=60
"""Tab-switch lag (perf): Results draws fast on a big history (History shows the first rows, totals still count all), a Results
read that never answers becomes a visible Try again inside the timeout (never a spinner forever), quick tab switching does not
pile up requests and a cancelled read is not shown as an error, a repeat visit does not re-ask, and reads are the only thing
with a timeout/abort (an order tap is never abandoned by the page). The server's second Results answer comes from its copy."""
import sys, os, time, threading, json, re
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

N = 2500
HIST = [{"t": f"T{i}", "day": "2026-%02d-%02d" % (1 + i % 11, 1 + i % 27), "week": "2026-11-16", "status": ("won", "lost", "cashed")[i % 3], "sports": ["nba"],
         "picks": [f"Team {i} to win", f"Other {i} over 200"], "cost": 5, "back": 14 if i % 3 == 0 else 0, "pl": 9 if i % 3 == 0 else -5} for i in range(N)]
RES = {"pl": -45, "roi": -.7627, "settled": N, "won": 1, "cashed": 0, "best": 9, "history": HIST, "weeks": [{"week": "2026-11-16", "pl": -45, "n": N}], "board": {"n": 0}}

src = open("wtest/spa/common.js").read()
m = re.search(r"const apiRaw=.*?\n(?=/\* Every POST)", src, re.S)
if not m or "ac=get&&" not in m.group(0).replace(" ", "") and "get&&typeof AbortController" not in m.group(0): bad("apiRaw: only a read (GET) may get an abort controller")
if m and "method:'POST'" in m.group(0) and re.search(r"POST[^;]*signal", m.group(0)): bad("a POST carries a signal")

with sync_playwright() as pw:
    br = pw.chromium.launch()
    ctx = br.new_context(viewport={"width": 390, "height": 844}, has_touch=True)
    pg = ctx.new_page(); errs = []; pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.goto(B + "/app"); time.sleep(2.5)

    # 1. big history: fast draw, first rows only, totals count everything, Show more adds rows
    t = pg.evaluate("(r=>{S.res=r;S.an=null;S.view='results';S.hmax=0;const t0=performance.now();renderResults();return performance.now()-t0})(" + json.dumps(RES) + ")")
    rows = pg.evaluate("document.querySelectorAll('.hrow2').length")
    print("results draw ms", round(t), "rows", rows)
    if t > 1500: bad(f"Results took {t:.0f} ms to draw {N} history rows")
    if rows != 40: bad(f"History drew {rows} rows, wanted 40")
    head = pg.evaluate("document.querySelector('#main h2 .n')&&[...document.querySelectorAll('#main h2 .n')].map(e=>e.textContent).join('|')")
    if str(N) not in (head or ""): bad(f"History count should still say {N}: {head}")
    if not pg.evaluate("!!document.querySelector('.hmore')"): bad("no Show more button")
    pg.evaluate("document.querySelector('.hmore').click()")
    rows2 = pg.evaluate("document.querySelectorAll('.hrow2').length")
    if rows2 != 120: bad(f"Show more should reach 120 rows, got {rows2}")
    pg.evaluate("renderResults()")
    if pg.evaluate("document.querySelectorAll('.hrow2').length") != 120: bad("a redraw collapsed the shown rows")
    pg.evaluate("hset('res','won')")
    if pg.evaluate("document.querySelectorAll('.hrow2').length") != 40: bad("changing a filter should start back at 40 rows")

    # 2. a hung Results read becomes a visible Try again inside the timeout
    pg.evaluate("GET_TIMEOUT_MS=1500;S.res=null;S.resAt=0;S.an=null;S.lerr={};S.stale={};localStorage.clear()")
    pg.route("**/app/api/results", lambda r: None)
    t0 = time.time()
    pg.evaluate("go('results')")
    try:
        pg.wait_for_function("!!document.querySelector('#main .card.err button')", timeout=8000)
        dt = time.time() - t0
        print("hung results shows retry after s", round(dt, 2))
        if dt > 5: bad(f"retry took {dt:.1f}s with a 1.5 s timeout")
    except Exception:
        bad("hung Results never showed a Try again")
    pg.unroute("**/app/api/results")
    pg.evaluate("document.querySelector('#main .card.err button')&&document.querySelector('#main .card.err button').click()")
    try:
        pg.wait_for_function("!!document.querySelector('#main .kpis.rk')||!!document.querySelector('#main .empty')||(S.res&&!!S.res.history)", timeout=30000)
    except Exception:
        bad("Try again did not bring Results back")

    # 3. rapid switching: cancelled reads are silent, requests do not pile up, a cancelled read is not an error card
    pg.evaluate("GET_TIMEOUT_MS=25000;S.res=null;S.resAt=0;S.lerr={};S.stale={};S.an=null;S.pr=null")
    reqs = []
    pg.on("request", lambda r: reqs.append(r.url) if "/app/api/" in r.url else None)
    pg.evaluate("go('live')"); time.sleep(0.3)
    n0 = len(reqs)
    for tab in ["results", "live", "results", "games", "results", "build", "results", "live", "results"]:
        pg.evaluate(f"go('{tab}')"); time.sleep(0.05)
    time.sleep(6)
    res_reqs = len([u for u in reqs[n0:] if "/app/api/results" in u])
    print("results requests during rapid switching", res_reqs)
    if res_reqs > 4: bad(f"{res_reqs} Results requests while switching quickly")
    pg.evaluate("go('results')"); time.sleep(0.3)
    if pg.evaluate("!!document.querySelector('#main .card.err')"): bad("a cancelled read showed an error card")

    # 4. a repeat visit within 20 s does not ask again
    pg.evaluate("go('results')")
    try: pg.wait_for_function("S.res&&S.res.history!==undefined", timeout=30000)
    except Exception: bad("Results did not load")
    time.sleep(1)
    pg.evaluate("go('live')"); time.sleep(0.5)
    n1 = len(reqs)
    pg.evaluate("go('results')"); time.sleep(1.5)
    again = [u for u in reqs[n1:] if "/app/api/results" in u]
    if again: bad("revisiting Results within 20 s re-asked the server")

    # 5. the server answers the second Results read from its copy (same answer, quick)
    out = pg.evaluate("""async()=>{const g=async()=>{const t=performance.now();const r=await fetch('/app/api/results',{credentials:'same-origin',headers:{'X-CW':TOK}});const j=await r.json();return [performance.now()-t,JSON.stringify(j)]};
      const a=await g();const b=await g();return [a[0],b[0],a[1]===b[1]]}""")
    print("server results ms", [round(out[0]), round(out[1])], "same", out[2])
    if out[1] > 800: bad(f"second Results answer took {out[1]:.0f} ms")
    if not out[2]: bad("second Results answer differs from the first")
    if errs: bad(f"JS errors {errs[:3]}")
    ctx.close(); br.close()
print("PROBLEMS" if problems else "ALL OK", len(problems))
sys.exit(1 if problems else 0)
