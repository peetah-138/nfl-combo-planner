# CHECK: group=engine
"""Motion pass 4 (watcher/spa/motion9.js, motion9.css): exact-value tests of the pure logic (settled-count pop, day change pop and
verdict stagger) plus static checks (display only, transform/opacity only, reduced-motion guard, manifest, no dollar digits animated)."""
import os, json, subprocess, re
HERE = os.path.abspath("wtest")
ok = lambda n, c, info=None: print(("PASS " if c else "FAIL ") + n + ("" if c or info is None else f"  ({info})"))
JS = os.path.join(HERE, "spa", "motion9.js")
prog = r"""
const M=require(process.argv[1]),o={};
o.rise=[M.countRise(2,3,true,5000),M.countRise(3,3,true,5000),M.countRise(3,2,true,5000),M.countRise(null,3,true,5000),M.countRise(2,3,false,5000),
 M.countRise(2,3,true,90000),M.countRise(2,3,true,90001),M.countRise(2,3,true,null),M.countRise(2,3,true,-1),M.countRise('2','5',true,100),M.countRise(2,'x',true,100)];
o.day=[M.dayChanged('a','b',true),M.dayChanged('a','a',true),M.dayChanged(null,'b',true),M.dayChanged('a',null,true),M.dayChanged('a','b',false),M.dayChanged(undefined,'b',true)];
o.rows=[M.rowCount(3,true),M.rowCount(30,true),M.rowCount(30,false),M.rowCount(0,true),M.rowCount(-2,true),M.rowCount('x',true)];
o.cnt=[M.settledCount({today:{won:2,cashed:1,lost:3}}),M.settledCount({today:{won:2}}),M.settledCount({}),M.settledCount(null)];
o.k=[M.MAX_GAP_MS,M.MAX_ROWS];
console.log(JSON.stringify(o));
"""
r = subprocess.run(["node", "-e", prog, JS], capture_output=True, text=True)
ok("motion9.js loads under node and runs", r.returncode == 0, r.stderr[-300:])
o = json.loads(r.stdout) if r.returncode == 0 else {}
ok("count pop: only a real rise between two fresh pictures, gate open, gap within 90 s",
   o.get("rise") == [True, False, False, False, False, True, False, False, False, True, False], o.get("rise"))
ok("day pop: only when the picked day really changed, never first paint", o.get("day") == [True, False, False, False, False, False], o.get("day"))
ok("verdict stagger: at most six rows, none when the day did not change", o.get("rows") == [3, 6, 0, 0, 0, 0], o.get("rows"))
ok("settled count is won + cashed + lost (a whole number, not dollars)", o.get("cnt") == [6, 2, None, None], o.get("cnt"))
ok("limits: 90 s gap, 6 rows", o.get("k") == [90000, 6], o.get("k"))
src = open(JS).read()
ok("hooks are guarded: a failure never escapes todayFx", "try{liveFx();}catch(e){}" in src and "try{dayFx(prev);}catch(e){}" in src)
ok("never fetches, counts digits, or touches money paths",
   not re.search(r"(?<![A-Za-z])fetch\(|XMLHttpRequest|/app/api|Motion\.count|Motion\.tick|textContent\s*=|innerHTML|sell\(|hedge|buy\(|navigator\.vibrate|hap\(", src, re.I))
ok("gated by Motion.ok and claims a single owner", "Motion.ok(" in src and "Motion.claim(" in src)
css = open(os.path.join(HERE, "spa", "motion9.css")).read()
ok("css: no new keyframes (reuses p4pop), no loops", "@keyframes" not in css and "infinite" not in css and "animation:p4pop" in css)
ok("css: reduced-motion, kill switch and hidden-tab blocks", "prefers-reduced-motion:reduce" in css and "data-motion=off" in css and "html.mhide" in css)
ok("css: only transform/opacity/background in transitions, no layout properties",
   not re.search(r"(width|height|left|top|right|bottom|margin|padding|background-position)\s*[:,]", re.sub(r"/\*.*?\*/", "", css, flags=re.S)))
man = json.load(open(os.path.join(HERE, "spa", "MANIFEST.json")))
ok("manifest lists both files", "motion9.css" in man["css"] and "motion9.js" in man["js"])
ok("loads after today.js and before boot.js; delight files stay last",
   man["js"].index("motion9.js") > man["js"].index("today.js") and man["js"].index("motion9.js") < man["js"].index("boot.js")
   and man["css"][-1] == "delight.css" and man["js"][-2:] == ["delight.js", "boot.js"])
