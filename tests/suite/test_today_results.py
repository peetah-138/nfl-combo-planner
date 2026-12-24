# CHECK: group=page secs=60
"""Today strip at the top of Live, and Results day by day. Real path: the served Results answer is built by api_results_work from
fake settled bets whose money moved either side of a Pacific midnight and a Pacific week edge (the days must add up to their
week, and land on the Pacific day, not the UTC day); the page is drawn at phone width (390x844) with that answer."""
import sys, os, time, threading, json, datetime as _dt
from zoneinfo import ZoneInfo
exec(open("test_webapp_pw.py").read().split('sys.argv = ["combo_watcher.py", "--webapp"]')[0])
sys.argv = ["combo_watcher.py", "--webapp"]
import importlib.util
spec = importlib.util.spec_from_file_location("W", "wtest/combo_watcher.py")
W = importlib.util.module_from_spec(spec); spec.loader.exec_module(W)
PT = ZoneInfo("America/Los_Angeles")
at = lambda y, m, d, hh, mm: _dt.datetime(y, m, d, hh, mm, tzinfo=PT).timestamp()
def bet(t, status, cost, pays, ts):
    return {"ticker": t, "status": status, "cost": cost, "pays": pays, "back": pays if status == "cashed" else 0.0, "legs": [], "lgs": ["nba"],
            "week": "2026-11-16", "settled_at": ts}
BETS = [bet("T1", "won", 5.0, 12.0, at(2026, 11, 17, 23, 59)),       # Tue night, 23:59 Pacific (already the 18th in UTC)
        bet("T2", "lost", 4.0, 9.0, at(2026, 11, 18, 0, 1)),         # one minute later: Wednesday
        bet("T3", "cashed", 6.0, 8.5, at(2026, 11, 18, 10, 0)),
        bet("T4", "lost", 3.0, 7.0, at(2026, 11, 23, 23, 59)),       # Monday night: still the week labelled Sunday the 22nd
        bet("T5", "won", 2.0, 6.0, at(2026, 11, 24, 0, 1))]          # Tuesday just after midnight: the next week (weeks run Tuesday to Monday)
for b in BETS:
    if b["status"] == "cashed": b["back"] = 8.5
real_load = W.load_engine
def load():
    A = real_load()
    A.fetch_account = lambda max_age=60, every_league=False: (BETS, 211.03, "test")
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

with sync_playwright() as pw:
    br = pw.chromium.launch()
    ctx = br.new_context(viewport={"width": 390, "height": 844}, has_touch=True)
    pg = ctx.new_page(); errs = []; pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.goto(B + "/app"); time.sleep(2.5)
    res = json.loads(pg.evaluate("fetch('/app/api/results').then(r=>r.text())"))

    # 1. the served answer: Pacific days, and the days add up to their week
    days = {d["day"]: d for d in res.get("days") or []}
    if sorted(days) != ["2026-11-17", "2026-11-18", "2026-11-23", "2026-11-24"]: bad(f"days should be the four Pacific days: {sorted(days)}")
    if days.get("2026-11-17", {}).get("n") != 1 or days.get("2026-11-18", {}).get("n") != 2: bad("23:59 and 00:01 Pacific must land on different days")
    if res.get("day_today") != _dt.datetime.now(PT).date().isoformat(): bad(f"day_today should be today's Pacific date: {res.get('day_today')}")
    weeks = {w["week"]: w for w in res.get("weeks") or []}
    by_week = {}
    for d in days.values(): by_week[d["week"]] = round(by_week.get(d["week"], 0) + d["pl"], 2)
    if not weeks: bad("no weeks in the answer")
    for wk, w in weeks.items():
        if abs(by_week.get(wk, 0) - w["pl"]) > 0.005: bad(f"days must sum to their week {wk}: {by_week.get(wk)} vs {w['pl']}")
    if abs(sum(by_week.values()) - sum(w["pl"] for w in weeks.values())) > 0.005: bad("days must sum to all weeks")
    if sum(d["n"] for d in days.values()) != len(BETS): bad("every settled bet must be on exactly one day")
    if len(weeks) != 2: bad(f"Monday night and Tuesday just after midnight are two weeks: {list(weeks)}")

    # 2. the page: Week is still the default, Day opens on today, arrows and strip work, the future is closed
    today = res["day_today"]
    d0 = _dt.date.fromisoformat(today)
    iso = lambda n: (d0 - _dt.timedelta(days=n)).isoformat()
    R = dict(res, days=[{"day": iso(1), "week": "x", "pl": 4.5, "n": 2, "won": 1, "cashed": 0, "lost": 1},
                        {"day": iso(3), "week": "x", "pl": -3.0, "n": 1, "won": 0, "cashed": 0, "lost": 1}],
             history=[{"t": "H1", "day": iso(1), "week": "x", "status": "won", "sports": ["nba"], "picks": ["Alpha to win"], "cost": 5, "back": 12, "pl": 7},
                      {"t": "H2", "day": iso(1), "week": "x", "status": "lost", "sports": ["nba"], "picks": ["Beta to win"], "cost": 2.5, "back": 0, "pl": -2.5},
                      {"t": "H3", "day": iso(3), "week": "x", "status": "lost", "sports": ["nba"], "picks": ["Gamma to win"], "cost": 3, "back": 0, "pl": -3}],
             weeks=[], settled=3)
    pg.evaluate("(r=>{S.res=r;S.an=null;S.view='results';S.rv='week';S.rday=null;renderResults();})(" + json.dumps(R) + ")")
    if pg.evaluate("!!document.querySelector('.tdday')"): bad("Week must stay the default (no day panel)")
    if not pg.evaluate("!!document.querySelector('.tdsw')"): bad("no Week/Day toggle")
    pg.evaluate("setRv('day')")
    if not pg.evaluate("!!document.querySelector('.tdday')"): bad("Day toggle shows no day panel")
    if "Today" not in pg.inner_text(".tdnav h3"): bad("Day should open on today")
    if pg.evaluate("document.querySelectorAll('.tdc').length") != 14: bad("the day strip should list 14 days")
    if not pg.evaluate("document.querySelector('.tdnav .tda:last-child').disabled"): bad("Next must be closed on today (never into the future)")
    if "Nothing has settled yet today" not in pg.inner_text(".tdbody"): bad("empty today needs a plain-English line")
    pg.evaluate("stepRday(-1)")
    if "Yesterday" not in pg.inner_text(".tdnav h3"): bad("Previous should reach yesterday")
    body = pg.inner_text(".tdbody")
    if "+$4.50" not in body or "2 settled bets" not in body: bad(f"yesterday's net and count: {body[:200]}")
    if pg.evaluate("document.querySelectorAll('.tdbody .hrow2').length") != 2: bad("yesterday should list its two settled bets")
    pg.evaluate("setRday('" + iso(3) + "')")
    if pg.evaluate("document.querySelectorAll('.tdbody .hrow2').length") != 1 or "\u2212$3.00" not in pg.inner_text(".tdbody"): bad("a strip tap should jump to that day")
    pg.evaluate("setRday('" + iso(2) + "')")
    if "Nothing settled on" not in pg.inner_text(".tdbody"): bad("an empty past day needs a plain-English line")
    pg.evaluate("setRday('" + (d0 + _dt.timedelta(days=1)).isoformat() + "')")
    if pg.evaluate("S.rday") not in (iso(2),): bad("a future day must be refused")
    if pg.evaluate("document.documentElement.scrollWidth > innerWidth + 1"): bad("Results day view scrolls sideways at 390px")
    pg.evaluate("setRv('week')")
    if pg.evaluate("!!document.querySelector('.tdday')"): bad("back to Week")

    # 3. Live: the Today strip is at the top, readable, taps through to Results > Day
    LIVE = {"today_split": None, "today": {"pl": 12.34, "n": 3, "won": 2, "cashed": 0, "lost": 1}, "fa_today": {"on": True, "state": "run", "spent": 14.0, "cap": 30.0, "bought": 2, "loss_today": 0, "paused": False}}
    pg.evaluate("(x=>{const d=Object.assign({}, S.live||{}, x);S.live=d;S.view='live';})(" + json.dumps(LIVE) + ")")
    html = pg.evaluate("todayStrip(S.live, 4)")
    for want in ("+$12.34", "3</b> settled", "2 won", "1 lost", "4</b> open", "$14", "of $30", "Full auto is running", "2 bought today"):
        if want not in html: bad(f"Today strip is missing {want!r}")
    pg.evaluate("document.getElementById('main').innerHTML=todayStrip(S.live,4)")
    box = pg.evaluate("(e=>{const r=e.getBoundingClientRect();return [r.top,r.height,r.width]})(document.querySelector('.tdy'))")
    if box[2] > 390 or box[1] < 44: bad(f"strip size at phone width: {box}")
    if pg.evaluate("document.documentElement.scrollWidth > innerWidth + 1"): bad("Today strip scrolls sideways at 390px")
    SPL = {"combos": {"pl": 12.34, "n": 3}, "singles": {"pl": -4.5, "n": 2}, "net": 7.84}
    pg.evaluate("(x=>{S.live=Object.assign({}, S.live, {today_split:x});})(" + json.dumps(SPL) + ")")
    html = pg.evaluate("todayStrip(S.live, 4)")
    for want in ("+$7.84", "5</b> settled", "Combos", "+$12.34", "Singles", "\u2212$4.50", "Combined net"):
        if want not in html: bad(f"split Today strip is missing {want!r}")
    if html.count("Combined net") != 1 or html.count("+$7.84") != 2: bad("combined net shows in the headline and the last line")
    if "2 won" in html or "1 lost" in html: bad("split strip: the won/lost breakdown is combos-only and must not sit beside the all-bets settled count")
    if "3 bets" not in html or "2 bets" not in html: bad("split lines say how many bets each line has")
    if "Singles" in pg.evaluate("netLines({combos:{pl:3,n:2},singles:{pl:0,n:0},net:3})"): bad("an empty $0.00 Singles bucket is hidden")
    pg.evaluate("document.getElementById('main').innerHTML=todayStrip(S.live,4)")
    if pg.evaluate("document.documentElement.scrollWidth > innerWidth + 1"): bad("split Today strip scrolls sideways at 390px")
    if "Combos" in pg.evaluate("todayStrip({today:{pl:1,won:1,cashed:0,lost:0},today_split:{combos:{pl:0,n:0},singles:{pl:0,n:0},net:0},fa_today:null},0)"): bad("nothing settled: no split lines")
    pg.evaluate("S.live=Object.assign({}, S.live, {today_split:null})")
    if "Combined net" in pg.evaluate("todayStrip(S.live, 4)"): bad("an older Mac with no split sends no split lines")
    if pg.evaluate("todayStrip({today:null,fa_today:null},0)").count("Nothing settled yet") != 1: bad("no settled bets: say so, no invented zero profit")
    if "Full auto" in pg.evaluate("todayStrip({today:{pl:0,n:0},fa_today:null},0)"): bad("no full-auto data: no full-auto line")
    lv = open('wtest/spa/live.js').read()
    if lv.find('todayStrip(d') < 0 or lv.find('todayStrip(d') - lv.find('heroLive(d,pend') > 120: bad('the Today strip must sit right under the Live hero, top of the page')
    if errs: bad(f"page errors: {errs[:3]}")
    br.close()
if problems: print("PROBLEMS:", problems); sys.exit(1)
print("PASS today strip and results day by day")
