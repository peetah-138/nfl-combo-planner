# CHECK: group=engine
"""Polish round 3: pressed/working buttons, empty/error/loading states, calm number rolls, compact scoreboard note.
Source-level checks. Display only: no money path is touched."""
import os, json
HERE = os.path.abspath("wtest")
ok = lambda n, c, info=None: print(("PASS " if c else "FAIL ") + n + ("" if c or info is None else f"  ({info})"))
rd = lambda f: open(os.path.join(HERE, "spa", f)).read()
man = json.load(open(os.path.join(HERE, "spa", "MANIFEST.json")))
css, com, sb = rd("polish3.css"), rd("common.js"), rd("scoreboard.js")
ok("manifest lists polish3.css after motion6.css", man["css"].index("polish3.css") > man["css"].index("motion6.css"))
ok("press is held at least 130 ms so a quick tap is visible", "PRS_MIN=130" in com and "Math.max(70,PRS_MIN" in com)
ok("busy button stays opaque with a sheen, not grey", "[disabled]:has(>.spin)" in css and "opacity:.92" in css and "m6sweepin" in css)
ok("hit areas: summary, section heads, ghost buttons, steppers >= 44", "min-height:var(--hit,44px)" in css and ".stp button::before" in css)
ok("error card is an alert and settles in without shaking", 'role="alert"' in com and ".card.empty.err{animation:p3rise" in css and "shake" not in css)
ok("empty icon pops in once; skeleton cards cascade", "p3pop" in css and "nth-child(3)" in css)
ok("reduced motion switches every new animation off", css.count("prefers-reduced-motion") == 1 and "animation:none!important" in css)
ok("numbers do not roll when stale, offline or hidden", "function calmNow()" in com and "||calmNow()" in com and "document.hidden" in com and ">60" in com)
ok("scoreboard: one calm line when only the older totals exist", "pbmini" in sb and "S.res.settled" in sb and ".card.pb.pbmini" in css)
ok("Live status line wraps instead of running under the verdict", ".trow .name>span{white-space:normal" in css)
ok("no money path is mentioned", all(w not in css for w in ("buy", "sell(", "accept")))

import subprocess, re
m = re.search(r"function calmKeys\(\)\{.*?\n", com).group(0) + re.search(r"function calmNow\(\)\{.*?\n", com).group(0)
js = "var document={hidden:false},S={view:'results',fr:{N:{}},gameOpen:null},netIsDown=()=>false,frBuilt=k=>k==='N'?300:5;" + m + \
     "const o=[];o.push(calmNow());S.view='games';o.push(calmNow());S.view='live';o.push(calmNow());S.fr.L={};frBuilt=k=>k==='L'?300:5;o.push(calmNow());S.view='results';o.push(calmNow());console.log(JSON.stringify(o))"
r = subprocess.run(["node", "-e", js], capture_output=True, text=True)
ok("a stale feed from a screen you left does not freeze rolls; the current one still does", r.stdout.strip() == "[false,true,false,true,false]", r.stdout + r.stderr)
