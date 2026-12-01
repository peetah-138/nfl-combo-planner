# CHECK: group=page secs=25
"""(#758) "What it learned this week" on the Full auto card: one plain line per setting (value now, last change with its
dollars, or "No change yet: X of Y bets needed") plus the soft-brake line. Folded away by default, 44px tap target, wraps at
390px with no sideways scroll, dark and light, absent when the Mac sends no progress. Scripted answers; nothing real is touched."""
import sys, os, time, threading, json
exec(open("test_webapp_pw.py").read().split('sys.argv = ["combo_watcher.py", "--webapp"]')[0])
sys.argv = ["combo_watcher.py", "--webapp"]
import importlib.util
spec = importlib.util.spec_from_file_location("W", "wtest/combo_watcher.py")
W = importlib.util.module_from_spec(spec); spec.loader.exec_module(W)
threading.Thread(target=W.webapp_main, daemon=True).start(); __import__("upwait").wait_up()
B = "http://127.0.0.1:" + os.environ.get("CW_WEBAPP_PORT", "8766")
from playwright.sync_api import sync_playwright

SHOT = os.environ.get("SHOT_DIR", "")
fails = []


def check(name, cond):
    print(("PASS " if cond else "FAIL ") + name)
    if not cond:
        fails.append(name)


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


ROWS = [
    {"key": "bar:nhl", "name": "NHL combo bar", "now": "95%", "last": None, "x": 18, "y": 30,
     "text": "NHL combo bar: now 95% of fair. No change yet: 18 of 30 bets needed."},
    {"key": "bar:nba", "name": "NBA combo bar", "now": "97%", "last": "Raised", "x": 40, "y": 30,
     "text": "NBA combo bar: now 97% of fair. Last change: Raised the NBA combo bar a little: on 20 past bets this would have made $9.00 more after fees. Too early to tell: only 2 bets since this change (it takes 5)."},
    {"key": "sell:ncaamb", "name": "College basketball cash-out point with a very long name to force wrapping", "now": "62%", "last": None, "x": 31, "y": 30,
     "text": "College basketball cash-out point with a very long name to force wrapping: now 62%. No change yet: it has the 30 bets it needs and sees no clear lesson."},
]
PROG = {"rows": ROWS, "caution": {"level": 1, "pct": 50, "text": "Cautious: bets are at 50% of their normal size, and nothing loosens. 3 losses in a row."}, "brake": None}
FA = {"ok": True, "on": True, "gate_ready": True, "blockers": [], "free": 50, "bank": 211, "spent": 5, "open": 1, "max_open": 6, "streak": 0,
      "streak_limit": 3, "loss_today": 0, "day_loss": 25, "cap": 50, "limits": {"cap": 50, "max_open": 6, "streak": 3, "day_loss": 25},
      "lessons": {"switch": True, "week": "This week I made 1 change.", "week_quiet": False, "log": [], "learned": [], "frozen": [], "recs": [], "progress": PROG}}

with sync_playwright() as pw:
    br = pw.chromium.launch()
    for scheme in ("dark", "light"):
        pg = br.new_page(viewport={"width": 390, "height": 844}, color_scheme=scheme)
        errs = []
        pg.on("pageerror", lambda e: errs.append(str(e)))
        pg.goto(B + "/app")
        pg.evaluate("go('settings')")
        until(pg, "!!(S.set)&&S.view==='settings'", 15)
        for with_prog in (True, False):
            fa = json.loads(json.dumps(FA))
            if not with_prog:
                del fa["lessons"]["progress"]
            pg.evaluate("(a)=>{S.set.full_auto=a;render();}", fa)
            has = pg.evaluate("!!document.querySelector('#main .card.fa details.falw')")
            if not with_prog:
                check(f"{scheme}: no progress from the Mac, no section", not has)
                continue
            check(f"{scheme}: the section is on the Full auto card", has)
            check(f"{scheme}: it says 'What it learned this week'", "What it learned this week" in pg.inner_text("#main .card.fa details.falw summary"))
            check(f"{scheme}: folded away until tapped", not pg.evaluate("document.querySelector('details.falw').open"))
            h = pg.evaluate("document.querySelector('details.falw summary').getBoundingClientRect().height")
            check(f"{scheme}: the tap target is at least 44px tall", h >= 43.5)
            pg.evaluate("document.querySelector('details.falw summary').scrollIntoView({block:'center'})")
            pg.click("details.falw summary")
            check(f"{scheme}: tap opens it", pg.evaluate("document.querySelector('details.falw').open"))
            txt = pg.inner_text("details.falw")
            check(f"{scheme}: shows X of Y bets needed", "No change yet: 18 of 30 bets needed." in txt)
            check(f"{scheme}: shows the last change with its dollars", "Last change: Raised the NBA combo bar" in txt and "$9.00" in txt)
            check(f"{scheme}: shows the soft-brake level in words", "Cautious: bets are at 50% of their normal size, and nothing loosens." in txt)
            check(f"{scheme}: one line per setting", pg.evaluate("document.querySelectorAll('details.falw li').length") == 3)
            check(f"{scheme}: no sideways scroll at 390px", not pg.evaluate("document.documentElement.scrollWidth>innerWidth+1"))
            check(f"{scheme}: the card does not overflow", not pg.evaluate("(()=>{const e=document.querySelector('#main .card.fa');return e.scrollWidth>e.clientWidth+1})()"))
            if SHOT:
                try:
                    pg.screenshot(path=os.path.join(SHOT, f"learned-week-{scheme}.png"))
                except Exception:
                    pass
        check(f"{scheme}: no JS errors", not errs)
        pg.close()
    br.close()
print("FAILED: %d" % len(fails) if fails else "ALL PASS")
