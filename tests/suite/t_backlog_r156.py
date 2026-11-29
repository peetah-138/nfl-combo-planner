# CHECK: group=engine
"""Backlog round 156 (#695 wording note): display only. The panel Buy/Add sheets name an unknown outcome 'Check Kalshi', the same words
every other buy flow uses, not 'Checking with Kalshi'. No order, amount, timing or limit changes."""
import os
REPO = os.environ.get("REPO") or os.path.abspath("../..")
ok = lambda n, c, *why: print(("PASS " if c else "FAIL ") + n + ("" if c or not why else f" {why}"))
b = open(os.path.join(REPO, "watcher/spa/build.js")).read()
ok("panel approve names an unknown outcome Check Kalshi", "else if(r.check)checkLive(r.msg,'Check Kalshi');else btnFail('button[onclick^=\"panelApprove\"]'" in b)
ok("panel add names an unknown outcome Check Kalshi", "else if(r.check)checkLive(r.msg,'Check Kalshi');else btnFail('button[onclick^=\"panelAdd\"]'" in b)
ok("no 'Checking with Kalshi' sheet title left in build.js", "checkLive(r.msg,'Checking with Kalshi')" not in b)
