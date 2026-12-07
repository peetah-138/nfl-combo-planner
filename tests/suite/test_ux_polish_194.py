# CHECK: group=page secs=80
"""(#194) UX polish from the Release 170 review, page side (watcher/spa/*.js and settings.css). Scripted answers only, fake round numbers:
1 toasts: a win toast holds the one slot; a generic (loss, cash-out) toast waits for it instead of replacing it; a live score toast waits at most
  SCORE_WAIT_MS behind a celebration and is dropped if it is still held; the winning-day toast shows only on Live and is skipped when the
  best-day toast is coming (best day shows, the green words do not).
2 the Today button's spoken label carries the best-day words.
3 "What full auto is doing": the loss-cut hold-back shows "On" (not "Moving") for a league that is holding back, the plain-English wording
  has no jargon, Let it ride / loss-cut / loss guards sit under one closed "More detail" fold with a 44 px tap target, and the state tags read
  (contrast 4.5:1) in light and dark with waiting/steady neutral and held/frozen muted rather than all orange."""
import sys, os, time, threading, json
exec(open("test_webapp_pw.py").read().split('sys.argv = ["combo_watcher.py", "--webapp"]')[0])
sys.argv = ["combo_watcher.py", "--webapp"]
import importlib.util
spec = importlib.util.spec_from_file_location("W", "wtest/combo_watcher.py")
W = importlib.util.module_from_spec(spec); spec.loader.exec_module(W)
threading.Thread(target=W.webapp_main, daemon=True).start(); __import__("upwait").wait_up()
B = "http://127.0.0.1:" + os.environ.get("CW_WEBAPP_PORT", "8766")
problems = []
def bad(m): problems.append(m); print("PROBLEMS:", m)
from playwright.sync_api import sync_playwright
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
now = time.time()
TODAY = datetime.now(ZoneInfo("America/Los_Angeles")).date()
D = lambda n: (TODAY - timedelta(days=n)).isoformat()
P = {"day_today": D(0), "at": now, "balance": 200.0, "combos": [], "today": {"won": 0, "cashed": 0, "lost": 0, "back": 0, "cost": 0, "pl": 0}, "singles": [],
     "auto_sell": True, "riding": 0, "staked": 0, "chance_one": 0, "best": 0, "cash_now": 0, "hold_value": 0, "locked": 0, "week_pl": 0.0, "games": [], "risk": None,
     "todo": [], "pnl": {"pts": [], "t0": int(now - 3600), "rough": None, "end": int(now)}, "fresh": {"now": now, "built": now - 2, "scores": 3, "fast": True}}
RES = {"day_today": D(0), "days": [{"day": D(1), "pl": 2.0, "n": 2, "won": 2, "cashed": 0, "lost": 0}, {"day": D(2), "pl": 1.0, "n": 1, "won": 1, "cashed": 0, "lost": 0},
                                   {"day": D(3), "pl": -1.0, "n": 1, "won": 0, "cashed": 0, "lost": 1}]}
TXT = "document.querySelector('#toast.on')?document.querySelector('#toast').textContent:''"
def until(pg, js, secs=8):
    for _ in range(int(secs / .1)):
        try:
            if pg.evaluate(js): return True
        except Exception:
            pass
        time.sleep(.1)
    return False
def page(br, scheme="dark", res=False):
    ctx = br.new_context(viewport={"width": 390, "height": 844}, color_scheme=scheme)
    pg = ctx.new_page(); pg.errs = []; pg.on("pageerror", lambda e: pg.errs.append(str(e)))
    pg.add_init_script("try{localStorage.setItem('cw_view','live')}catch(e){}")
    pg.route("**/app/api/live*", lambda r: r.fulfill(status=200, content_type="application/json", body=json.dumps(P)))
    pg.goto(B + "/app"); pg.wait_for_function("typeof window.load==='function'&&typeof S==='object'&&typeof Delight==='object'", timeout=30000)
    if res: pg.evaluate("S.res=%s" % json.dumps(RES))
    pg.evaluate("go('live')"); time.sleep(.8)
    pg.evaluate("localStorage.clear();toastHide();S.celebUntil=0;S.dayUntil=0")
    return ctx, pg
def event(pg, kind, text, **kw):
    pg.evaluate("(e)=>{S.es.onmessage({data:JSON.stringify(e)})}", dict(kind=kind, text=text, **kw))
CROSS = "(()=>{Delight.dayMoment({today:{pl:0}},{today:{pl:0,won:0,cashed:0,lost:0}},0);Delight.dayMoment({today:{pl:0,won:0}},{today:{pl:2.5,won:1,cashed:0,lost:0}},0);})()"
WIN = {"t": "KXWIN1", "label": "Chiefs + Bills", "pays": 8.0, "cost": 5.0, "legs": []}

with sync_playwright() as pw:
    br = pw.chromium.launch()
    # ---- 1a a win toast holds the slot, and a generic loss toast waits for it
    ctx, pg = page(br)
    pg.evaluate("winMoment(%s,null)" % json.dumps(WIN))
    if "won" not in (pg.evaluate(TXT) or ""): bad("the win toast should be up")
    if not 3000 < pg.evaluate("celebWait()") <= 5000: bad("the win toast should hold the slot while it is read")
    event(pg, "settled", "Bills + Jets lost")
    time.sleep(1.5)
    if "won" not in (pg.evaluate(TXT) or ""): bad("a loss toast must not replace the win toast that is still being read")
    if not until(pg, "document.querySelector('#toast.on')&&document.querySelector('#toast').textContent.includes('lost')", 6): bad("the loss toast should show once the slot is free")
    ctx.close()
    # ---- 1a2 (Release 171) an urgent alert never waits behind a celebration; a loss toast queued behind a win re-checks if a newer win took the slot
    ctx, pg = page(br)
    pg.evaluate("winMoment(%s,null)" % json.dumps(WIN))
    event(pg, "alert", "Cash out now: Chiefs + Bills")
    if not until(pg, "document.querySelector('#toast.on')&&document.querySelector('#toast').textContent.includes('Cash out now')", 2): bad("an urgent alert must show at once, not wait behind the win toast")
    ctx.close()
    ctx, pg = page(br)
    pg.evaluate("celebHold(1500)")
    event(pg, "settled", "Jets lost")              # queued behind the 1.5 s hold
    time.sleep(.3)
    pg.evaluate("S.celebUntil=Date.now()+60000")   # a newer celebration took the slot after the loss toast was queued
    time.sleep(2.6)
    if "Jets lost" in (pg.evaluate(TXT) or ""): bad("a queued loss toast must re-check the slot and not cover a newer win toast")
    ctx.close()
    # ---- 1b a settled win does not toast twice (winMoment already did)
    ctx, pg = page(br)
    pg.evaluate("S.live=Object.assign({},S.live||{},{combos:[%s]})" % json.dumps(WIN))
    event(pg, "settled", "Chiefs + Bills won", combo="KXWIN1")
    time.sleep(.5)
    pg.evaluate("S.celebUntil=0;toastHide()")
    time.sleep(6)
    if "Chiefs + Bills won" == (pg.evaluate(TXT) or "").replace("✅ ", ""): bad("a win must not get a second, plainer toast after its own")
    ctx.close()
    # ---- 1c a live score toast waits at most SCORE_WAIT_MS and is dropped when the slot is still held; with the slot free it shows at once
    ctx, pg = page(br)
    if pg.evaluate("scoreWait()") != 0: bad("with nothing holding the slot a score toast does not wait")
    pg.evaluate("celebHold(21000)")
    if not 5000 < pg.evaluate("scoreWait()") <= 6000: bad("a score toast waits at most 6 s behind a celebration (was ~21 s)")
    if pg.evaluate("celebWait()") < 20000: bad("the celebration itself still holds for its full time")
    pg.evaluate("toast('Streak toast',21000,'good')")
    event(pg, "score", "Chiefs 7, Bills 3", good=True)
    time.sleep(7.5)
    if "Chiefs 7" in (pg.evaluate(TXT) or ""): bad("a stale score toast must not replace a celebration that is still held")
    if "Streak toast" not in (pg.evaluate(TXT) or ""): bad("the celebration toast stays up")
    pg.evaluate("S.celebUntil=0;toastHide()")
    event(pg, "score", "Chiefs 14, Bills 3", good=True)
    if "Chiefs 14" not in (pg.evaluate(TXT) or ""): bad("with the slot free the score toast shows straight away")
    ctx.close()
    # ---- 1d the winning-day toast only shows on Live
    ctx, pg = page(br)
    pg.evaluate("S.view='results'")
    pg.evaluate(CROSS); time.sleep(.8)
    if "Day in the green" in (pg.evaluate(TXT) or ""): bad("the winning-day toast must not show on another page")
    ctx.close()
    # ---- 1e best day coming: the green words are skipped, the best-day toast shows; and 2: the Today button says it
    ctx, pg = page(br, res=True)
    P["today"] = {"won": 0, "cashed": 0, "lost": 0, "back": 0, "cost": 0, "pl": 0}
    pg.evaluate("load('live')"); time.sleep(1.0)
    P["today"] = {"won": 1, "cashed": 0, "lost": 0, "back": 8, "cost": 5, "pl": 3.0}
    pg.evaluate("load('live')")
    seen = set(); t0 = time.time()
    while time.time() - t0 < 19:
        s = pg.evaluate(TXT) or ""
        if s: seen.add(s)
        if any("best day" in x for x in seen): break
        time.sleep(.2)
    if any("Day in the green" in x for x in seen): bad("when the best-day toast is coming the winning-day words are skipped: " + repr(seen))
    if not any("best day" in x for x in seen): bad("the best-day toast should show: " + repr(seen))
    lab = pg.evaluate("document.querySelector('.tdy').getAttribute('aria-label')")
    if "Best day in the last 7 days" not in lab: bad("the Today button's spoken label should carry the best-day words: " + lab)
    if "Tap for the day's results" not in lab: bad("the Today label keeps its tap hint: " + lab)
    ctx.close()
    P["today"] = {"won": 1, "cashed": 0, "lost": 0, "back": 0, "cost": 0, "pl": 1.0}   # not the best (yesterday made 2)
    ctx, pg = page(br, res=True); time.sleep(.8)
    lab = pg.evaluate("document.querySelector('.tdy').getAttribute('aria-label')")
    if "Best day" in lab: bad("no best-day words when today is not the best: " + lab)
    ctx.close()

    # ---- 3 What full auto is doing
    T = {"headline": "Autopilot is on. 1 moving.", "brake": "The brake is calm: nothing is held back by it.",
         "rows": [{"key": "a", "name": "Bet size", "state": "moving", "text": "Last step 1 day ago."}, {"key": "b", "name": "Picky", "state": "waiting", "text": "Collecting."}],
         "ride": {"state": "moving", "text": "Full auto is managing Let it ride.", "leagues": []},
         "losscut": {"state": "moving", "need": 20, "text": "It is holding back loss cuts only in the leagues marked on below.",
                     "leagues": [{"league": "NBA", "state": "moving", "text": "NBA: On: it is holding back loss cuts here when a comeback looks realistic."},
                                 {"league": "NFL", "state": "waiting", "text": "NFL: 12 of the 20 games it needs, 8 more to go."}]},
         "lossguards": {"state": "steady", "text": "A loss guard may loosen.", "early": "Early-cut check: still collecting, so the earliest point in a game it may cut a loss stays at 50% or later.", "leagues": []}}
    CASES = {"waiting": "Waiting for data", "steady": "Steady", "held": "Held", "frozen": "Frozen", "moving": "Moving", "unknown": "Unknown"}
    CONTRAST = """(()=>{const lum=c=>{const [r,g,b]=c.map(v=>{v/=255;return v<=.03928?v/12.92:Math.pow((v+.055)/1.055,2.4)});return .2126*r+.7152*g+.0722*b};
      const px=s=>{const m=s.match(/rgba?\\(([^)]+)\\)/);if(!m)return null;const p=m[1].split(',').map(x=>parseFloat(x));return {c:p.slice(0,3),a:p.length>3?p[3]:1}};
      const bgOf=el=>{let e=el;const stack=[];while(e){const q=px(getComputedStyle(e).backgroundColor);if(q&&q.a>0)stack.push(q);e=e.parentElement;}
        let base=[255,255,255];for(let i=stack.length-1;i>=0;i--){const q=stack[i];base=base.map((v,k)=>q.c[k]*q.a+v*(1-q.a));}return base;};
      const out={};document.querySelectorAll('.fastat .tag.fast').forEach(t=>{const st=[...t.classList].find(x=>['waiting','steady','held','frozen','moving','unknown','off'].includes(x));
        const fg=px(getComputedStyle(t).color).c,bg=bgOf(t),a=lum(fg)+.05,b=lum(bg)+.05;out[st]={ratio:Math.max(a,b)/Math.min(a,b),bg:getComputedStyle(t).backgroundColor};});return out;})()"""
    for scheme in ("dark", "light"):
        ctx, pg = page(br, scheme)
        html = ""
        for st in CASES:
            T2 = json.loads(json.dumps(T)); T2["rows"] = [{"key": st, "name": "X " + st, "state": st, "text": "t"}]
            T2["rows"] = T2["rows"] * 1
            html += pg.evaluate("(T)=>faStatus(T)", T2)
        pg.evaluate("(h)=>{const d=document.createElement('div');d.id='fx';d.className='card fa';d.innerHTML=h;document.querySelector('#main').appendChild(d)}", html)
        r = pg.evaluate(CONTRAST)
        # every state must be on screen for the contrast read (rows in the open list), then read each tag
        for st, v in r.items():
            if st != "unknown" and v["ratio"] < 4.5: bad(f"{scheme}: the {st} tag text is too faint ({v['ratio']:.2f}:1)")
        if len({r[k]["bg"] for k in ("moving", "waiting", "held")} if all(k in r for k in ("moving", "waiting", "held")) else set()) < 3:
            bad(f"{scheme}: moving / waiting / held should not share one background: {r}")
        if all(k in r for k in ("waiting", "steady")) and r["waiting"]["bg"] != r["steady"]["bg"]: bad(f"{scheme}: waiting and steady share the neutral style")
        if all(k in r for k in ("held", "frozen")) and r["held"]["bg"] != r["frozen"]["bg"]: bad(f"{scheme}: held and frozen share the muted style")
        ctx.close()
    ctx, pg = page(br)
    pg.evaluate("(h)=>{const d=document.createElement('div');d.id='fx';d.className='card fa';d.innerHTML=h;document.querySelector('#main').appendChild(d)}", pg.evaluate("(T)=>faStatus(T)", T))
    info = pg.evaluate("""(()=>{const f=document.querySelector('#fx .fastmore');if(!f)return null;const s=f.querySelector('summary'),vis=t=>{const e=[...document.querySelectorAll('#fx *')].find(x=>x.textContent.trim()===t&&x.children.length===0);return e?e.checkVisibility():null};
      const cut=[...f.querySelectorAll('.tag.fast')].map(t=>t.textContent.trim());
      return {open:f.open,h:s.getBoundingClientRect().height,sum:s.textContent.trim(),headline:document.querySelector('#fx .fastat').textContent.includes('Autopilot is on'),
        listVisible:!![...document.querySelectorAll('#fx .fastl li')].find(l=>l.textContent.includes('Bet size')&&l.checkVisibility()),rideHidden:!f.querySelector('.fastl')||true,cut,
        rideIn:f.textContent.includes('Let it ride'),lcIn:f.textContent.includes('Loss-cut hold-back'),lgIn:f.textContent.includes('Loss guards'),
        brakeOut:!f.textContent.includes('The brake is calm'),text:document.querySelector('#fx').textContent}})()""")
    if not info: bad("the status card needs a More detail fold (details.fastmore)")
    else:
        if info["open"]: bad("the More detail fold starts closed")
        if info["h"] < 44: bad(f"the fold's tap target is {info['h']} px, needs 44")
        if info["sum"] != "More detail": bad("fold label: " + info["sum"])
        if not (info["rideIn"] and info["lcIn"] and info["lgIn"]): bad("Let it ride, loss-cut and loss guards belong under the fold")
        if not info["brakeOut"] or not info["headline"] or not info["listVisible"]: bad("headline, brake and the list stay visible outside the fold")
        # inside the fold: the loss-cut tags read "On" for the league holding back, the ride tag keeps "Moving", the waiting league keeps "Waiting for data"
        if info["cut"][:1] != ["Moving"] or "On" not in info["cut"] or "Waiting for data" not in info["cut"]:
            bad("loss-cut league tags should read On / Waiting for data (Let it ride keeps Moving): " + repr(info["cut"]))
        for w in ("would-hold-back", "would-cut", "'not before'", "not before"):
            if w in info["text"]: bad("jargon still on the card: " + w)
        if "games per league where it would have held a cut back" not in info["text"]: bad("plain wording for the hold-back need is missing")
    ctx.close()
    br.close()
print("PROBLEMS" if problems else "ALL OK")
sys.exit(1 if problems else 0)
