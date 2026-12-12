# CHECK: group=page secs=60
"""Issue #822 (display wording only): during a Kalshi outage the Results screen shows the server's own words when there is no saved
copy (building:true), says neutral words when a rebuild fails for a reason that is not Kalshi (no 'money moved' guess), and keeps the
cause and the age in the 'tap to try again' note. Also the full-auto card says 'turn full auto off' for the switch, and its
'(and N more)' agrees with 'See the other N problems'. Dark and light."""
import sys, os, time, threading, json
exec(open("test_webapp_pw.py").read().split('sys.argv = ["combo_watcher.py", "--webapp"]')[0])
sys.argv = ["combo_watcher.py", "--webapp"]
import importlib.util
spec = importlib.util.spec_from_file_location("W", "wtest/combo_watcher.py")
W = importlib.util.module_from_spec(spec); spec.loader.exec_module(W)
W.RES_FAIL_PAUSE_S = 1
W.RES_TTL_S = 0
MODE = {"fail": False}
real_load = W.load_engine
def load():
    A = real_load()
    def fa(max_age=60, every_league=False):
        if MODE["fail"]:
            raise RuntimeError("boom not kalshi")      # a rebuild that fails for a reason other than reading Kalshi
        return [], 211.03, "ok"
    A.fetch_account = fa
    A.fetch_results = lambda t: {}
    A.resting_sells = lambda: {}
    A.fetch_markets = lambda *a, **k: []
    return A
W.load_engine = load
threading.Thread(target=W.webapp_main, daemon=True).start(); __import__("upwait").wait_up()
B = "http://127.0.0.1:" + os.environ.get("CW_WEBAPP_PORT", "8766")
from playwright.sync_api import sync_playwright
problems = []
def bad(m): problems.append(m); print("PROBLEM:", m)

SERVER_SAYS = "Couldn't reach your Kalshi account just now, and there is no recent copy to show. Try again in a moment."
RES = {"pl": -45, "roi": -.76, "settled": 3, "won": 1, "cashed": 0, "best": 9, "history": [], "weeks": [], "board": {"n": 0}}
reset = "S.res=null;S.resAt=0;S.an=S.pr=null;S.anAt=S.prAt=0;S.stale={};S.lerr={};S.resTries=0;S.actAt=0;S.staleShown=false;localStorage.clear();S.view='live';go('results')"

with sync_playwright() as pw:
    br = pw.chromium.launch()
    # the server side: a rebuild that fails for a non-Kalshi reason does not claim money moved
    ctx0 = br.new_context(viewport={"width": 390, "height": 844})
    p0 = ctx0.new_page(); p0.goto(B + "/app"); time.sleep(2.5)
    get = lambda: json.loads(p0.evaluate("fetch('/app/api/results').then(r=>r.text())"))
    if get().get("balance") != 211.03: bad("first answer should be the good copy")
    MODE["fail"] = True
    g = {}
    for _ in range(40):
        g = get()
        if g.get("stale"): break
        time.sleep(0.3)
    time.sleep(0.5); g = get()
    if not g.get("stale") or g.get("balance") != 211.03: bad(f"the last good copy should still be served stale: {str(g)[:160]}")
    if g.get("moved"): bad(f"a rebuild that failed for a non-Kalshi reason must not say money moved: {str(g)[:160]}")
    if g.get("failed"): bad(f"a non-Kalshi failure must not be flagged as Kalshi unreadable: {str(g)[:160]}")
    ctx0.close()

    for scheme in ("dark", "light"):
        ctx = br.new_context(viewport={"width": 390, "height": 844}, color_scheme=scheme, has_touch=True)
        pg = ctx.new_page(); errs = []; pg.on("pageerror", lambda e: errs.append(str(e)))
        pg.goto(B + "/app"); time.sleep(2.5)
        def serve(body):
            pg.unroute("**/app/api/results")
            pg.route("**/app/api/results", lambda r: r.fulfill(status=200, content_type="application/json", body=json.dumps(body)))
        note = lambda: pg.evaluate("(document.querySelector('#stalenote')||{}).textContent||''")
        def seen(js, label):
            try: pg.wait_for_function(js, timeout=10000); return True
            except Exception: bad(f"[{scheme}] {label}"); return False

        # (a) no saved copy, the server says it is still building: its own text reaches the screen
        serve({"error": SERVER_SAYS, "building": True})
        pg.evaluate(reset)
        if seen("!!document.querySelector('#main .card.err')", "no error card for a Results answer with no copy"):
            t = pg.inner_text("#main .card.err")
            if "Kalshi account" not in t: bad(f"[{scheme}] the server's own words should show: {t}")
            if "Your Mac is still working" in t: bad(f"[{scheme}] the error should not point at the Mac: {t}")
        # the generic first-build answer (warming) is a loading state, not an error card
        serve({"error": "Results are still being worked out. Try again in a moment.", "building": True, "warming": True})
        pg.evaluate(reset)
        seen("!!document.querySelector('#warmnote')", "the warming answer should show the loading note")
        if pg.evaluate("!!document.querySelector('#main .card.err')"): bad(f"[{scheme}] a warming answer showed the error card")
        # an error without building:true keeps the old wording
        serve({"error": "something odd"})
        pg.evaluate(reset)
        if seen("!!document.querySelector('#main .card.err')", "no error card for a plain refusal"):
            if "still working this out" not in pg.inner_text("#main .card.err"): bad(f"[{scheme}] a refusal without building keeps the old wording")

        # (b) an old copy whose rebuild failed for a non-Kalshi reason: neutral words, no money-moved claim
        serve(dict(RES, stale=True, age=300))
        pg.evaluate(reset)
        if seen("!!document.querySelector('#stalenote')", "a 5-minute-old copy showed no note"):
            t = note()
            if "Showing results from 5 minutes ago. A fresh answer is on its way." not in t: bad(f"[{scheme}] neutral wording expected: {t}")
            if "oney moved" in t: bad(f"[{scheme}] must not claim money moved: {t}")
        # (c) the retries ran out: cause and age stay in the 'tap to try again' note
        serve(dict(RES, stale=True, age=300, moved=True, failed=True))
        pg.evaluate(reset)
        pg.wait_for_function("S.res&&S.res.stale", timeout=10000)
        pg.evaluate("S.resTries=10;render()")
        t = note()
        for want in ("reach Kalshi", "tap to try again", "5 minutes ago", "may have changed"):
            if want not in t: bad(f"[{scheme}] the give-up note after a Kalshi outage should keep {want!r}: {t}")
        serve(dict(RES, stale=True, age=300))
        pg.evaluate(reset)
        pg.wait_for_function("S.res&&S.res.stale", timeout=10000)
        pg.evaluate("S.resTries=10;render()")
        t = note()
        for want in ("refresh just now", "tap to try again", "5 minutes ago"):
            if want not in t: bad(f"[{scheme}] the give-up note for another failure should keep {want!r}: {t}")
        if "Kalshi" in t or "may have changed" in t: bad(f"[{scheme}] a non-Kalshi give-up note must not blame Kalshi or money: {t}")

        # nits: full-auto card
        h = pg.evaluate("""(()=>{const v={on:true,ok:true,open:0,max_open:5,spent:0,cap:20,free:50,bank:100,loss_today:0,day_loss:10,streak:0,streak_limit:3,blockers:[],gate_ready:false,limits:{cap:20,max_open:5,streak:3,day_loss:10},
          learning:{ok:false,n:9,line:'Exit tuner has not written.',issues:['Exit tuner has not written.','Kalshi read failing.','No settled bets.']},
          lessons:{switch:true,log:[],recs:[],frozen:[]}};
          const d=document.createElement('div');d.innerHTML=faCard(v,true);const s=d.querySelector('#fa_health_more summary');return {t:d.textContent,hl:(d.querySelector('#fa_health_line')||{}).textContent||'',sum:s?s.textContent:''}})()""")
        if "(and 2 more)" not in h["hl"]: bad(f"[{scheme}] '(and N more)' should count the listed problems (2): {h['hl']}")
        if "2 problems" not in h["sum"]: bad(f"[{scheme}] the opener should say 2 problems: {h['sum']}")
        if "turn full auto off" not in h["t"]: bad(f"[{scheme}] the switch should be called 'turn full auto off'")
        if "switch to pause" in h["t"]: bad(f"[{scheme}] the switch must not be called 'pause'")
        if errs: bad(f"[{scheme}] page errors: {errs[:3]}")
        ctx.close()
    br.close()
if problems: print("PROBLEMS:", problems); sys.exit(1)
print("PASS results stale wording (#822), dark and light")
