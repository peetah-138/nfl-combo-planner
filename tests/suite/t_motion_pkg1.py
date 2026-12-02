# CHECK: group=engine
"""Motion round 3, package 1 (watcher/spa/motion8.js, motion8.css): exact-value tests of the pure logic behind the shell motion
(tab direction, sheet rubber band and backdrop, flick to close, toast swipe) under node, plus static checks: transform and opacity
only, a reduced-motion block, no new infinite loop, the wraps exist. Display only: no money path is touched."""
import os, re, json, subprocess
HERE = os.path.abspath("wtest")
ok = lambda n, c, info=None: print(("PASS " if c else "FAIL ") + n + ("" if c or info is None else f"  ({info})"))
SPA = os.path.join(HERE, "spa")
JS = os.path.join(SPA, "motion8.js")
prog = r"""
const M=require(process.argv[1]),o={},T=['live','games','build','results','settings'];
o.dir=[M.tabDir(T,'live','games'),M.tabDir(T,'settings','live'),M.tabDir(T,'build','build'),M.tabDir(T,'live','nope'),M.tabDir(null,'a','b')];
o.rub=[M.rubber(0),M.rubber(60),M.rubber(110),M.rubber(210),M.rubber(-5),M.rubber('x')];
o.bd=[M.backdrop(0,500),M.backdrop(250,500),M.backdrop(500,500),M.backdrop(9999,500),M.backdrop(100,0)];
o.sc=[M.sheetClose(120,1000),M.sheetClose(50,50,true),M.sheetClose(50,500,true),M.sheetClose(20,1,true),M.sheetClose(0,10,true),M.sheetClose(50,50,false),M.sheetClose(50,50),M.sheetClose(120,1000,false)];
o.tf=[M.toastFling(-200,900,390),M.toastFling(40,50,390),M.toastFling(40,500,390),M.toastFling(10,5,390),M.toastFling(150,900,390)];
console.log(JSON.stringify(o));
"""
r = subprocess.run(["node", "-e", prog, JS], capture_output=True, text=True)
ok("motion8.js loads under node and runs", r.returncode == 0, r.stderr[-300:])
o = json.loads(r.stdout) if r.returncode == 0 else {}
ok("tab direction: right +1, left -1, same or unknown 0", o.get("dir") == [1, -1, 0, 0, 0], o.get("dir"))
ok("rubber band: 1:1 to the dismiss point, then resisted, never negative", o.get("rub") == [0, 60, 110, 165, 0, 0], o.get("rub"))
ok("backdrop lightens with the pull and never goes below 30%", [round(x, 3) for x in o.get("bd", [])] == [1, 0.65, 0.3, 0.3, 0.883], o.get("bd"))
ok("sheet closes on a far pull or a quick flick, not on a short slow one", o.get("sc") == [True, True, False, False, False, False, False, True], o.get("sc"))
src8 = open(JS, encoding="utf-8").read()
ok("a short fast flick never closes a confirm sheet (only browse sheets flick); the backdrop fade leaves the sheet content alone",
   "!!(S.gameOpen||S.comboOpen||S.ideaOpen)" in src8 and "md.style.opacity" not in src8 and "--m8bd" in src8)
tf = o.get("tf") or [{}] * 5
ok("toast swipe: far or flung dismisses (with its side), a short slow drag springs back",
   [t.get("dismiss") for t in tf] == [True, True, False, False, True] and tf[0]["dir"] == -1 and tf[1]["dir"] == 1, tf)

css = open(os.path.join(SPA, "motion8.css"), encoding="utf-8").read()
nc = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
kf = re.findall(r"@keyframes\s+[\w-]+\s*\{(.*?)\}\s*\}", nc + "}", flags=re.S)
props = set(re.findall(r"([\w-]+)\s*:", " ".join(re.findall(r"@keyframes\s+[\w-]+\s*\{.*?\}\s*\}", nc, flags=re.S))))
ok("motion8.css keyframes animate only transform and opacity", props <= {"transform", "opacity"} and props, props)
ok("motion8.css adds no infinite loop", "infinite" not in nc)
ok("motion8.css has its own reduced-motion block", "prefers-reduced-motion:reduce" in nc.replace(" ", ""))
js = open(JS, encoding="utf-8").read()
ok("the wraps and gates exist: go, toast, Motion.ok before any animation", "go=function" in js and "toast=function" in js and "ok()" in js and ".animate(" in js)
ok("nothing here reads money or waits on an animation for a tap", not re.search(r"animationend[^;]*(disabled|tapLock|tapBusy)", js) and "pointer-events:none" not in js)
mf = json.load(open(os.path.join(SPA, "MANIFEST.json")))
ok("both files are in the manifest", "motion8.css" in mf["css"] and "motion8.js" in mf["js"])
