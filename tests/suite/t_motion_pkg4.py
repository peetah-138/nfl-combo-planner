# CHECK: group=engine
"""Motion package 4 (watcher/spa/motion_results.js, motion_results.css): exact-value tests of the pure logic behind the Results KPI
count-up, the line draw-in and the list crossfade, plus static checks (display only, no money path, no layout keyframes, manifest)."""
import os, json, subprocess, re
HERE = os.path.abspath("wtest")
ok = lambda n, c, info=None: print(("PASS " if c else "FAIL ") + n + ("" if c or info is None else f"  ({info})"))
JS = os.path.join(HERE, "spa", "motion_results.js")
prog = r"""
const M=require(process.argv[1]),o={};
o.parse=['+$1,234.50','−$54.00','$9.00','−76%','38%','3','—','','abc','0','12.5%',null].map(t=>{const p=M.kpiParse(t);return p&&[p.pre,p.num,p.dec,p.suf];});
o.fmt=[M.kpiFmt(M.kpiParse('+$1,234.50'),0),M.kpiFmt(M.kpiParse('+$1,234.50'),617.255),M.kpiFmt(M.kpiParse('−76%'),38),M.kpiFmt(M.kpiParse('3'),1.4),M.kpiFmt(M.kpiParse('12.5%'),-4)];
o.plan=['+$9.00','0','$0.00','—','7','−76%','−$54.00','$1,234.50'].map(t=>{const p=M.countPlan(t);return p&&[p.to,p.from,p.ms];});
o.gate=[M.drawGate({first:1}),M.drawGate({hadSkel:1}),M.drawGate({}),M.drawGate({first:1,reduce:1}),M.drawGate({first:1,hidden:1}),M.drawGate()];
o.sheet=[M.sheetDraw(null,5),M.sheetDraw(1000,1000+8000),M.sheetDraw(1000,1000+8001),M.sheetDraw(5000,1000)];
o.key=[M.fadeKey({a:1})===M.fadeKey({a:1}),M.fadeKey({a:1})===M.fadeKey({a:2}),M.fadeKey(null)];
o.sk=[(M.histSkel(3).match(/mrk-row/g)||[]).length,M.histSkel().includes('aria-hidden="true"')];
o.k=[M.MS_COUNT,M.MS_DRAW,M.MS_FADE,M.DRAW_GAP];
console.log(JSON.stringify(o));
"""
r = subprocess.run(["node", "-e", prog, JS], capture_output=True, text=True)
ok("motion_results.js loads under node and runs", r.returncode == 0, r.stderr[-300:])
o = json.loads(r.stdout) if r.returncode == 0 else {}
ok("parse: money, minus, percent, plain count; dashes and text are left alone",
   o.get("parse") == [["+$", 1234.5, 2, ""], ["−$", 54, 2, ""], ["$", 9, 2, ""], ["−", 76, 0, "%"], ["", 38, 0, "%"], ["", 3, 0, ""],
                      None, None, None, ["", 0, 0, ""], ["", 12.5, 1, "%"], None], o.get("parse"))
ok("format keeps the tile's own shape and never goes negative while counting",
   o.get("fmt") == ["+$0.00", "+$617.26", "−38", "1", "0.0%"] or o.get("fmt") == ["+$0.00", "+$617.26", "−38%", "1", "0.0%"], o.get("fmt"))
ok("count plan: only a non-money number above zero, from 0, 500 ms; a dollar amount never counts",
   o.get("plan") == [None, None, None, None, [7, 0, 500], [76, 0, 500], None, None], o.get("plan"))
ok("draw gate: first paint or just arrived, never reduced or hidden",
   o.get("gate") == [True, True, False, False, False, False], o.get("gate"))
ok("sheet chart draws when none was seen in the last 8 s (or the clock went back)", o.get("sheet") == [True, False, True, True], o.get("sheet"))
ok("crossfade key: same filter = same key", o.get("key") == [True, False, "{}"], o.get("key"))
ok("skeleton shape: three rows, hidden from screen readers", o.get("sk") == [3, True], o.get("sk"))
ok("timings: 500 ms count, 700 ms draw, 120 ms fade, 8 s gap", o.get("k") == [500, 700, 120, 8000], o.get("k"))
src = open(JS).read()
ok("hooks are guarded: a failure never escapes the page's own draw", "try{afterResults(pre);}catch(e){}" in src and "try{afterGames(pre);}catch(e){}" in src)
ok("restores the tile's data-v after Motion.count and keeps the true text", "b.dataset.v=keepV" in src and "b.textContent=orig" in src)
ok("never fetches, never touches api or money words",
   not re.search(r"press\.js|\bapi\s*=[^=]|\bapi\(|(?<![A-Za-z])fetch\(|XMLHttpRequest|/app/api|sell\(|hedge|buy\(", src, re.I))
ok("only transform/opacity/clip-path are animated (no layout properties in frames)",
   not re.search(r"\{(width|height|left|top|margin|padding)\s*:", src.split("function anim")[1]) )
css = open(os.path.join(HERE, "spa", "motion_results.css")).read()
ok("css: no new keyframes or loops, has a reduced-motion block", "@keyframes" not in css and "prefers-reduced-motion:reduce" in css)
man = json.load(open(os.path.join(HERE, "spa", "MANIFEST.json")))
ok("manifest lists both files", "motion_results.css" in man["css"] and "motion_results.js" in man["js"])
ok("loads after results.js and games.js and before boot.js",
   man["js"].index("motion_results.js") > max(man["js"].index("results.js"), man["js"].index("games.js")) and man["js"].index("motion_results.js") < man["js"].index("boot.js"))
