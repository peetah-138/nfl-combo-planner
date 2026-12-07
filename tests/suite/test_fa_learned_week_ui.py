# CHECK: group=page secs=25
""""What I learned this week" note on the Full auto card: one plain line per step of the last 7 days, "Testing next", a calm idle
line, absent when the Mac sends none. Wraps at 390px, no sideways scroll, dark and light, reduced motion. Scripted answers."""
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


LINES = ["NBA combo bar: +0 points to +2 points. Why: on 20 past bets this would have made $9.00 more after fees. Since then: 5 bets, $20.00 better off.",
         "College basketball cash-out point with a very long name to force wrapping: 62% to 64%. Why: 12 of 40 past bets would have ended differently. Too early to tell: only 2 bets since this change (it takes 5)."]
FA = {"ok": True, "on": True, "gate_ready": True, "blockers": [], "free": 50, "bank": 211, "spent": 5, "open": 1, "max_open": 6, "streak": 0,
      "streak_limit": 3, "loss_today": 0, "day_loss": 25, "cap": 50, "limits": {"cap": 50, "max_open": 6, "streak": 3, "day_loss": 25},
      "lessons": {"switch": True, "week": "x", "week_quiet": False, "log": [], "learned": [], "frozen": [], "recs": []}}
CASES = {"busy": {"lines": LINES, "next": ["NHL combo bar has a clear lesson and waits for its turn (it steps once enough new settled bets have come in, inside your limits)."], "idle": None},
         "idle": {"lines": [], "next": [], "idle": "No changes this week: there is not enough evidence yet."},
         "none": None}

with sync_playwright() as pw:
    br = pw.chromium.launch()
    for scheme in ("dark", "light"):
        for reduced in ("no-preference", "reduce"):
            pg = br.new_page(viewport={"width": 390, "height": 844}, color_scheme=scheme, reduced_motion=reduced)
            errs = []
            pg.on("pageerror", lambda e: errs.append(str(e)))
            pg.goto(B + "/app")
            pg.evaluate("go('settings')")
            until(pg, "!!(S.set)&&S.view==='settings'", 15)
            tag = f"{scheme}/{reduced}"
            for case, W_ in CASES.items():
                fa = json.loads(json.dumps(FA))
                if W_ is not None:
                    fa["lessons"]["learned_week"] = W_
                pg.evaluate("(a)=>{S.set.full_auto=a;render();}", fa)
                has = pg.evaluate("!!document.querySelector('#main .card.fa .falnote')")
                if case == "none":
                    check(f"{tag}: none from the Mac, no section", not has)
                    continue
                check(f"{tag} {case}: the note is on the Full auto card", has)
                txt = pg.inner_text("#main .card.fa .falnote")
                check(f"{tag} {case}: titled 'What I learned this week'", "What I learned this week" in txt)
                if case == "busy":
                    check(f"{tag}: one line per step", pg.evaluate("document.querySelectorAll('.falnote ul')[0].children.length") == 2)
                    check(f"{tag}: from, to, why and result are shown", "+0 points to +2 points" in txt and "Why: on 20 past bets" in txt and "$20.00 better off" in txt)
                    check(f"{tag}: testing next is shown", "Testing next:" in txt and "NHL combo bar has a clear lesson" in txt)
                else:
                    check(f"{tag}: calm idle line", "No changes this week: there is not enough evidence yet." in txt and "Testing next" not in txt)
                check(f"{tag} {case}: no 'Combo N' and no balance wording", "Combo 1" not in txt and "balance" not in txt.lower())
                check(f"{tag} {case}: no sideways scroll at 390px", not pg.evaluate("document.documentElement.scrollWidth>innerWidth+1"))
                check(f"{tag} {case}: the card does not overflow", not pg.evaluate("(()=>{const e=document.querySelector('#main .card.fa');return e.scrollWidth>e.clientWidth+1})()"))
                check(f"{tag} {case}: no animation on the note", pg.evaluate("(()=>{const e=document.querySelector('.falnote');const c=getComputedStyle(e);return c.animationName==='none'&&c.transitionDuration.split(',').every(x=>parseFloat(x)===0)})()"))
                if SHOT and case == "busy":
                    try:
                        pg.evaluate("document.querySelector('.falnote').scrollIntoView({block:'center'})")
                        pg.screenshot(path=os.path.join(SHOT, f"learned-note-{scheme}.png"))
                    except Exception:
                        pass
            check(f"{tag}: no JS errors", not errs)
            pg.close()
    br.close()
print("FAILED: %d" % len(fails) if fails else "ALL PASS")
