# CHECK: group=page secs=40
"""This week's slate screen (#179), display only: the entry card on Live, the pushed page with one row per game and a plain status word,
the empty and stale cases, a row opening the existing combo card, no dollars, no jargon, no sideways scroll on a phone in both themes,
and the entrance animation turning off for reduced motion. The page only draws what /app/api/slate sends; nothing is bought or sold."""
import sys, os, time, threading, json
exec(open("test_webapp_pw.py").read().split('sys.argv = ["combo_watcher.py", "--webapp"]')[0])
sys.argv = ["combo_watcher.py", "--webapp"]
import importlib.util
spec = importlib.util.spec_from_file_location("W", "wtest/combo_watcher.py")
W = importlib.util.module_from_spec(spec); spec.loader.exec_module(W)
threading.Thread(target=W.webapp_main, daemon=True).start(); __import__("upwait").wait_up()
B = "http://127.0.0.1:" + os.environ.get("CW_WEBAPP_PORT", "8766")
from playwright.sync_api import sync_playwright

fails = []


def check(name, cond):
    print(("PASS " if cond else "FAIL ") + name)
    if not cond:
        fails.append(name)
        print("PROBLEM:", name)


def until(pg, js, secs=12):
    end = time.time() + secs
    while time.time() < end:
        try:
            if pg.evaluate(js):
                return True
        except Exception:
            pass
        time.sleep(.15)
    return False


def piece(name, state, word, doing="", chance=None, t=None, kind="combo"):
    return {"name": name, "state": state, "word": word, "doing": doing, "verdict": "", "chance": chance,
            "open": {"kind": kind, "t": t} if t else None, "legs": 2}


def grow(i, label, state, word, pieces, when="Sun 1:00 PM", t=None):
    ps = pieces
    op = next((p["open"] for p in ps if p["open"]), None)
    return {"e": f"KXNFLGAME-26DEC06G{i:02d}XX", "label": label, "kick": 1.0 + i, "when": when, "state": state, "word": word, "pieces": ps, "open": op}


COMBO_T = "KXMVENFLMULTIGAMEEXTENDED-S2026SLATE1"
GAMES = [
    grow(0, "Lions at Packers", "hold", "Holding", [piece("2-pick combo", "hold", "Holding", "Smart check: holding for now", 58, COMBO_T)], "Thu 5:15 PM"),
    grow(1, "Bills at Jets", "wait", "Waiting to buy", [piece("Bills to win", "wait", "Waiting to buy", "Will buy when the price is right", 61)]),
    grow(2, "Chiefs at Raiders", "skip", "Skipped (no good price)", []),
    grow(3, "Rams at Cards", "sold", "Sold", [piece("Rams to win", "sold", "Sold", "Sold before the game ended")]),
    grow(4, "Bears at Vikings", "won", "Won", [piece("Bears to win", "won", "Won")]),
    grow(5, "Cowboys at Giants", "lost", "Lost", [piece("Cowboys to win", "lost", "Lost")], "Mon 5:15 PM"),
    grow(6, "Dolphins at Pats", "live", "Under way", [piece("Dolphins to win", "live", "Under way", "Game under way", 44)]),
]
VIEW = {"ok": True, "league": "nfl", "week": "2026-12-07", "week_label": "Week of Dec 3",
        "summary": "We have bets on 6 of 7 games, 1 held, 1 waiting, 1 sold, 1 won, 1 lost, 1 under way.",
        "counts": {}, "games": GAMES, "age_min": 3, "stale": False,
        "full": {"state": "wait", "word": "Waiting to buy", "covers": 7, "total": 7, "alive": None, "won_legs": None, "doing": "Waiting for the games to be priced.",
                 "open": None, "long_shot": "A long shot: it only wins if every game it covers goes our way, so most weeks it does not."}}
EMPTY = {"ok": False, "league": "nfl", "week": None, "week_label": "", "summary": "No slate planned for this week yet.", "counts": {}, "games": [],
         "full": None, "age_min": None, "stale": False}
LIVE = {"at": time.time(), "balance": 0, "combos": [], "today": {}, "singles": [], "auto_sell": True, "riding": 0, "staked": 0, "chance_one": 0,
        "best": 0, "cash_now": 0, "hold_value": 0, "locked": 0, "week_pl": 0.0, "games": [], "risk": None, "todo": [],
        "fresh": {"now": time.time(), "built": time.time() - 2, "scores": 0, "fast": True}}
CGAMES = [grow(0, "Ohio St at Michigan", "hold", "Holding", [piece("Michigan to win", "hold", "Holding", "Waiting for kickoff", 64, "KXNCAAFGAME-26DEC05OSUMICH-MICH", "single")], "Sat 9:00 AM"),
          grow(1, "Utah at BYU", "skip", "Skipped (no good price)", [], "Sat 12:30 PM")]
CVIEW = {"ok": True, "league": "ncaaf", "week": "2026-12-03", "week_label": "Week of Dec 5",
         "summary": "We have bets on 1 of 2 games, 1 held.", "counts": {}, "games": CGAMES, "age_min": 3, "stale": False, "full": None}
CEMPTY = dict(EMPTY, league="ncaaf")
state = {"v": VIEW, "c": CEMPTY, "hits": 0}


def slate_route(r):
    state["hits"] += 1
    v = state["c"] if "lg=ncaaf" in r.request.url else state["v"]
    if v == "err":
        return r.fulfill(status=500, content_type="application/json", body="{}")
    r.fulfill(status=200, content_type="application/json", body=json.dumps(v))


def fresh(br, scheme="dark", reduce=False, w=390):
    ctx = br.new_context(viewport={"width": w, "height": 844}, color_scheme=scheme, reduced_motion="reduce" if reduce else "no-preference")
    pg = ctx.new_page()
    errs = []
    pg.on("pageerror", lambda e: errs.append(str(e) + " @ " + str(getattr(e, "stack", ""))[:500]))
    pg.route("**/app/api/live*", lambda r: r.fulfill(status=200, content_type="application/json", body=json.dumps(LIVE)))
    pg.route("**/app/api/slate*", slate_route)
    pg.goto(B + "/app")
    pg.evaluate("go('live')")
    return pg, errs


TXT = "(()=>{const m=document.querySelector('#modal');return m?m.innerText:''})()"
with sync_playwright() as pw:
    br = pw.chromium.launch()
    pg, errs = fresh(br)
    until(pg, "!!document.querySelector('.sv-c')", 20)
    check("the entry card shows on Live with the plain sentence", pg.evaluate("(document.querySelector('.sv-c')||{}).innerText||''").find("We have bets on 6 of 7 games") >= 0)
    check("the card says what it is", "this week's slate" in pg.evaluate("((document.querySelector('.sv-c')||{}).textContent||'').toLowerCase()"))
    check("the entry card is a button", pg.evaluate("(document.querySelector('.sv-c')||{}).tagName") == "BUTTON")
    pg.click(".sv-c")
    until(pg, "!!document.querySelector('.sv-row')", 10)
    rows = pg.evaluate("[...document.querySelectorAll('.sv-list .sv-row')].map(r=>({t:r.querySelector('.sv-team').innerText,w:r.querySelector('.sv-st').innerText.trim(),e:r.dataset.e}))")
    check("one row per game", len(rows) == 7)
    check("rows keep kickoff order as sent", [r["t"] for r in rows] == [g["label"] for g in GAMES])
    check("each row shows its plain status word", [r["w"] for r in rows] == [g["word"] for g in GAMES])
    check("the summary sentence is the page headline", "We have bets on 6 of 7 games" in pg.evaluate("document.querySelector('.sv-sum').innerText"))
    check("the per-piece doing-now wording shows", "Smart check: holding for now" in pg.evaluate(TXT))
    check("the chance shows as a whole percent", "58% chance" in pg.evaluate(TXT))
    check("the full-slate combo sits at the bottom, in words, as a long shot",
          pg.evaluate("(()=>{const l=[...document.querySelectorAll('#modal .sv-row')];const f=document.querySelector('.sv-full');return !!f&&l[l.length-1]===f&&/long shot/i.test(f.innerText)})()"))
    txt = pg.evaluate(TXT)
    check("no dollar sign anywhere", "$" not in txt)
    check("no analyst jargon", not any(w in txt.lower() for w in ("chooser", "gate", "qualif", "edge")))
    check("no sideways scroll on a phone (dark)", pg.evaluate("document.documentElement.scrollWidth<=window.innerWidth+1 && (document.querySelector('#modal .sv-ate')||document.body).scrollWidth<=window.innerWidth+1"))
    check("the rows animate in with transform and opacity only",
          pg.evaluate("getComputedStyle(document.querySelector('.sv-row')).animationName")=="sv-rise")
    pg.click(".sv-row[data-t]")
    until(pg, "S.comboOpen===%s" % json.dumps(COMBO_T), 8)
    check("a row opens the existing combo card", pg.evaluate("S.comboOpen") == COMBO_T)
    check("no page errors", not errs)
    pg.context.close()

    pg, errs = fresh(br, scheme="light")
    until(pg, "!!document.querySelector('.sv-c')", 20)
    pg.click(".sv-c"); until(pg, "!!document.querySelector('.sv-row')", 10)
    check("no sideways scroll on a phone (light)", pg.evaluate("document.documentElement.scrollWidth<=window.innerWidth+1"))
    col = pg.evaluate("getComputedStyle(document.querySelector('.sv-row')).backgroundColor")
    check("light theme uses the light card colour (%s)" % col, col == "rgb(255, 255, 255)")
    pg.set_viewport_size({"width": 320, "height": 640})
    check("no sideways scroll at 320 wide", pg.evaluate("document.documentElement.scrollWidth<=window.innerWidth+1"))
    pg.context.close()

    pg, errs = fresh(br, reduce=True)
    until(pg, "!!document.querySelector('.sv-c')", 20)
    pg.click(".sv-c"); until(pg, "!!document.querySelector('.sv-row')", 10)
    check("reduced motion: the entrance animation is off", pg.evaluate("getComputedStyle(document.querySelector('.sv-row')).animationName") == "none")
    check("reduced motion: the entry card does not animate", pg.evaluate("getComputedStyle(document.querySelector('.sv-c')).animationName") == "none")
    pg.context.close()

    state["v"] = EMPTY
    pg, errs = fresh(br)
    time.sleep(1.5)
    check("no slate this week: the entry card stays hidden", pg.evaluate("!document.querySelector('.sv-c')"))
    pg.evaluate("openSlate()"); until(pg, "/Nothing planned yet/.test(document.querySelector('#modal').innerText)", 8)
    check("the empty page says so in words", "No slate planned for this week yet." in pg.evaluate(TXT) and "Nothing planned yet" in pg.evaluate(TXT))
    pg.context.close()

    state["v"] = dict(VIEW, stale=True, age_min=42)
    pg, errs = fresh(br)
    until(pg, "!!document.querySelector('.sv-c')", 20)
    pg.click(".sv-c"); until(pg, "!!document.querySelector('.sv-row')", 10)
    check("old prices show a plain banner", "Prices are old, last checked 42 min ago." in pg.evaluate(TXT))
    pg.context.close()

    state["v"] = "err"
    pg, errs = fresh(br)
    time.sleep(1.2)
    check("a failing endpoint shows no card and no crash", pg.evaluate("!document.querySelector('.sv-c')") and not errs)
    pg.evaluate("openSlate()"); until(pg, "/didn.t load/.test(document.querySelector('#modal').innerText)", 8)
    check("the open page says it did not load, plainly", "didn't load" in pg.evaluate(TXT) and "$" not in pg.evaluate(TXT))
    check("no page errors on failure", not errs)
    pg.context.close()

    state["v"], state["c"] = VIEW, CVIEW
    pg, errs = fresh(br)
    until(pg, "!!document.querySelector('.sv-c')", 20)
    pg.click(".sv-c"); until(pg, "!!document.querySelector('.sv-row')", 10)
    sw = pg.evaluate("[...document.querySelectorAll('#modal .sv-sb')].map(b=>({t:b.innerText.trim(),p:b.getAttribute('aria-pressed'),a:b.getAttribute('aria-label'),h:b.getBoundingClientRect().height,w:b.getBoundingClientRect().width}))")
    check("the switch has NFL and College buttons, NFL showing first", [b["t"] for b in sw] == ["NFL", "College"] and [b["p"] for b in sw] == ["true", "false"])
    check("the switch buttons are at least 44px tall and wide with plain labels", all(b["h"] >= 44 and b["w"] >= 44 and b["a"] for b in sw))
    check("the switch sits in a labelled group", pg.evaluate("!!document.querySelector('#modal .sv-sw[role=group][aria-label]')"))
    pg.click("#modal .sv-sb:nth-child(2)")
    until(pg, "/Ohio St at Michigan/.test(document.querySelector('#modal').innerText)", 8)
    ctxt = pg.evaluate(TXT)
    check("College shows its own games", "Ohio St at Michigan" in ctxt and "Bills at Jets" not in ctxt)
    check("College uses the same plain sentence", "We have bets on 1 of 2 games" in pg.evaluate("document.querySelector('.sv-sum').innerText"))
    check("College labels the page College", pg.evaluate("document.querySelector('.sv-kick').innerText").lower().startswith("college"))
    check("College has no full-slate combo and no dollars", pg.evaluate("!document.querySelector('.sv-full')") and "$" not in ctxt)
    check("the picked button is marked pressed", pg.evaluate("document.querySelectorAll('#modal .sv-sb')[1].getAttribute('aria-pressed')") == "true")
    check("College rows still animate in", pg.evaluate("getComputedStyle(document.querySelector('.sv-row')).animationName") == "sv-rise")
    check("no sideways scroll with College showing", pg.evaluate("document.documentElement.scrollWidth<=window.innerWidth+1"))
    pg.click("#modal .sv-sb:nth-child(1)")
    until(pg, "/Bills at Jets/.test(document.querySelector('#modal').innerText)", 8)
    check("switching back shows the NFL again", "Bills at Jets" in pg.evaluate(TXT) and pg.evaluate("document.querySelector('.sv-kick').innerText").lower().startswith("nfl"))
    check("no page errors with the switch", not errs)
    pg.context.close()

    state["v"], state["c"] = VIEW, CEMPTY
    pg, errs = fresh(br)
    until(pg, "!!document.querySelector('.sv-c')", 20)
    pg.click(".sv-c"); until(pg, "!!document.querySelector('.sv-row')", 10)
    pg.click("#modal .sv-sb:nth-child(2)")
    until(pg, "/Nothing planned yet/.test(document.querySelector('#modal').innerText)", 8)
    check("College with no games says so in words, switch still there", "Nothing planned yet" in pg.evaluate(TXT) and pg.evaluate("document.querySelectorAll('#modal .sv-sb').length") == 2)
    pg.context.close()

    state["v"], state["c"] = VIEW, dict(CVIEW, stale=True, age_min=95)
    pg, errs = fresh(br)
    until(pg, "!!document.querySelector('.sv-c')", 20)
    pg.click(".sv-c"); until(pg, "!!document.querySelector('.sv-row')", 10)
    pg.click("#modal .sv-sb:nth-child(2)")
    until(pg, "/Prices are old/.test(document.querySelector('#modal').innerText)", 8)
    check("College old prices show the plain banner", "Prices are old, last checked 2 hours ago." in pg.evaluate(TXT))
    pg.context.close()

    state["v"], state["c"] = VIEW, "err"
    pg, errs = fresh(br)
    until(pg, "!!document.querySelector('.sv-c')", 20)
    pg.click(".sv-c"); until(pg, "!!document.querySelector('.sv-row')", 10)
    pg.click("#modal .sv-sb:nth-child(2)")
    until(pg, "/didn.t load/.test(document.querySelector('#modal').innerText)", 8)
    check("College failing says it did not load, with a way to retry", "didn't load" in pg.evaluate(TXT) and pg.evaluate("!!document.querySelector('#modal .btn.acc')"))
    state["c"] = CVIEW
    pg.click("#modal .btn.acc")
    until(pg, "/Ohio St at Michigan/.test(document.querySelector('#modal').innerText)", 8)
    check("retry brings the College games back", "Ohio St at Michigan" in pg.evaluate(TXT))
    check("no page errors on a College failure", not errs)
    pg.context.close()

    state["v"], state["c"] = EMPTY, CVIEW
    pg, errs = fresh(br)
    until(pg, "!!document.querySelector('.sv-c')", 20)
    check("no NFL slate but a college one: the card shows College", "college" in pg.evaluate("document.querySelector('.sv-c').innerText").lower() and "1 of 2 games" in pg.evaluate("document.querySelector('.sv-c').innerText"))
    pg.click(".sv-c"); until(pg, "!!document.querySelector('.sv-row')", 10)
    check("the page opens on College", pg.evaluate("document.querySelectorAll('#modal .sv-sb')[1].getAttribute('aria-pressed')") == "true" and "Ohio St at Michigan" in pg.evaluate(TXT))
    pg.context.close()

    state["v"], state["c"] = VIEW, CVIEW
    pg, errs = fresh(br, reduce=True)
    until(pg, "!!document.querySelector('.sv-c')", 20)
    pg.click(".sv-c"); until(pg, "!!document.querySelector('.sv-row')", 10)
    pg.click("#modal .sv-sb:nth-child(2)"); until(pg, "/Ohio St at Michigan/.test(document.querySelector('#modal').innerText)", 8)
    check("reduced motion: the switch and the swapped page do not animate",
          pg.evaluate("getComputedStyle(document.querySelector('.sv-row')).animationName") == "none" and pg.evaluate("getComputedStyle(document.querySelector('.sv-body')).animationName") == "none")
    pg.context.close()
    state["v"], state["c"] = VIEW, CEMPTY
    br.close()
print("FAILED:" if fails else "ALL OK", fails)
if fails:
    print("PROBLEMS", len(fails))
