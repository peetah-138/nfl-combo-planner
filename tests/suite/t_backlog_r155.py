# CHECK: group=engine
"""Backlog round 155 (#726, #664): display-only. A lost-bet ghost says Lost and drops the old worth-now, a leg hit makes no
buzz on its own, and the Full auto drift card uses the app's real --mute colour. No order, amount, timing or limit changes."""
import os
REPO = os.environ.get("REPO") or os.path.abspath("../..")
ok = lambda n, c, *why: print(("PASS " if c else "FAIL ") + n + ("" if c or not why else f" {why}"))
rd = lambda p: open(os.path.join(REPO, p)).read()
m7, st, app = rd("watcher/spa/motion7.js"), rd("watcher/spa/settings.css"), rd("watcher/spa/app.css")
ok("loss ghost says Lost, not Out", "'Lost')+'</small>'" in m7 and "'Out')" not in m7)
ok("loss ghost removes the old worth-now (.offer)", "if(kind==='loss')row.querySelectorAll('.offer').forEach(e=>e.remove())" in m7)
cues = m7[m7.index("function cues("):m7.index("// worth-now: a change chip")]
ok("a leg hit fires no haptic by itself", "hap(" not in cues)
ok("settings.css uses --mute (defined), not --muted", "--muted" not in st and "var(--mute," in st and "--mute:" in app)
