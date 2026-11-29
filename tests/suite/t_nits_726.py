# CHECK: group=engine
"""Release 153 delight nits (#726): status line vs HOLD, win ghost not clipped, loss ghost says Lost and hides worth-now,
no haptic without a tap, error card announced once. Source-level checks plus a node run of errCard. Display only."""
import os, re, subprocess
HERE = os.path.abspath("wtest")
ok = lambda n, c, info=None: print(("PASS " if c else "FAIL ") + n + ("" if c or info is None else f"  ({info})"))
rd = lambda f: open(os.path.join(HERE, "spa", f)).read()
m7, p3, com = rd("motion7.js"), rd("polish3.css"), rd("common.js")

ok("status line on a burst row is a block that wraps (not an inline-block under HOLD)",
   re.search(r"\.trow\.burst \.name>span\{[^}]*display:block", p3) is not None)
ok("ghost is min-height, not a fixed height (PAID/PAYS not clipped)",
   "min-height:'+Math.round(box.h)" in m7 and "height:'+Math.round(box.h)" not in m7.replace("min-height:'+Math.round(box.h)", ""))
# (the loss ghost wording and the leg-hit haptic are fixed in #730)
ok("motion7.js stays display only (no money words)", all(w not in m7 for w in ("accept_offer", "buy(", "sellquote", "hedge")))

m = re.search(r"function errCard\(v\)\{.*?\n[^\n]*`;\}", com, re.S)
ok("errCard found", m is not None)
if m:
    js = "var S={lerr:{live:'boom'}};const esc=x=>x;" + m.group(0) + \
         ";const a=errCard('live'),b=errCard('live');S.lerr.live='other';const c=errCard('live');delete S.errSaid.live;const d=errCard('live');" \
         "console.log(JSON.stringify([a,b,c,d].map(x=>x.includes('role=\"alert\"'))))"
    r = subprocess.run(["node", "-e", js], capture_output=True, text=True)
    ok("error card is an alert once per message, again after a retry or a new message",
       r.stdout.strip() == "[true,false,true,true]", r.stdout + r.stderr)
ok("retry clears the announced mark", "delete S.errSaid[v]" in com)
