# CHECK: group=engine
"""Motion M6 (watcher/spa/motion6.js, motion6.css): exact-value tests of the pure logic behind the Build, Settings and self-tuning
motion: the animate-or-snap gate, number rolls (gain lift, drop sober, no first-sight roll), the add-to-slip fly, the settings
section height timing, the saved tone, the step arrow (never a win/loss colour), the sparkline (only with a real history) and the
undo chip pop; plus static checks on the css and manifest. Display only: no money path is touched."""
import os, json, subprocess, re
HERE = os.path.abspath("wtest")
ok = lambda n, c, info=None: print(("PASS " if c else "FAIL ") + n + ("" if c or info is None else f"  ({info})"))
JS = os.path.join(HERE, "spa", "motion6.js")
prog = r"""
const M=require(process.argv[1]),o={};
o.gate=[M.gate({}),M.gate({reduce:1}),M.gate({hidden:1}),M.gate({live:1,stale:1}),M.gate({stale:1}),M.gate({live:1})];
o.roll=[M.rollPlan(45,47,0,true),M.rollPlan(45,45,0,true),M.rollPlan(null,45,0,true),M.rollPlan(45,47,0,false),M.rollPlan(5.0,5.04,1,true),M.rollPlan(5.0,4.5,1,true),M.rollPlan(0,100,0,true)];
o.rt=[M.rollText(0,10,0,1),M.rollText(0,10,1,1),M.rollText(0,10,2,1),M.rollText(10,20,1,0)];
o.tone=[M.rollTone('up'),M.rollTone('down'),M.rollTone('x')];
o.fly=[M.flyPlan({x:0,y:0},{x:300,y:400}),M.flyPlan({x:0,y:0},{x:3,y:3}),M.flyPlan(null,{x:1,y:1}),M.flyPlan({x:0,y:0},{x:10000,y:0})];
o.step=[M.stepDir(5,10),M.stepDir(10,5),M.stepDir(5,5),M.stepDir(null,5)];
o.fold=[M.foldMs(0),M.foldMs(10),M.foldMs(300),M.foldMs(2000),M.foldMs(null)];
o.ff=[M.foldFrames(0),M.foldFrames(120)];
o.saved=[M.savedTone('Saved','ok'),M.savedTone('Not saved: x','x'),M.savedTone('Saving…',''),M.savedTone('hi','')];
o.numof=[M.numOf('45¢'),M.numOf('$1,250.5'),M.numOf('none'),M.numOf(null)];
o.arrow=[M.arrowDir('45¢','50¢'),M.arrowDir('$12','$8'),M.arrowDir('3','3'),M.arrowDir('on','off')];
const ch=(f,t)=>({from:f,to:t});
o.ser=[M.seriesFromChanges([ch('5','6')]),M.seriesFromChanges([ch('6','7'),ch('5','6')]),M.seriesFromChanges([]),M.seriesFromChanges(null)];
o.spark=[M.sparkPoints([1,2,3],56,16,2),M.sparkPoints([5,5],56,16,2),M.sparkPoints([1],56,16,2),M.sparkPoints([],56,16,2)];
o.undo=[M.undoPop(undefined,'Undid x'),M.undoPop('Undid x','Undid x'),M.undoPop('a','b'),M.undoPop('a','')];
o.stag=[M.stagDelay(0),M.stagDelay(5),M.stagDelay(6),M.stagDelay(-1)];
o.mf=[M.meterFrom(.5,.7,true),M.meterFrom(.5,.501,true),M.meterFrom(.5,.7,false),M.meterFrom(null,.7,true)];
console.log(JSON.stringify(o));
"""
r = subprocess.run(["node", "-e", prog, JS], capture_output=True, text=True)
ok("motion6.js loads under node and runs", r.returncode == 0, r.stderr[-300:])
o = json.loads(r.stdout) if r.returncode == 0 else {}
ok("gate: reduce or hidden snaps; live motion also needs fresh data",
   o.get("gate") == [True, False, False, False, True, True], o.get("gate"))
ok("roll plan: only between two real values, only when it moved, never when motion is off",
   [bool(x) for x in o.get("roll", [])] == [True, False, False, False, False, True, True], o.get("roll"))
ok("roll plan direction and duration", (o.get("roll") or [{}])[0] == {"from": 45, "to": 47, "dir": "up", "ms": 300}
   and o["roll"][5]["dir"] == "down" and o["roll"][6]["ms"] == 600, o.get("roll"))
ok("roll text: ends exactly on the new value, never overshoots", o.get("rt") == ["0.0", "10.0", "10.0", "20"], o.get("rt"))
ok("tone: a gain lifts, a drop is sober (dim), nothing else", o.get("tone") == ["lift", "dim", ""], o.get("tone"))
ok("fly: arc lift 16-64 and 360-620 ms, none for a tiny or bad move",
   o.get("fly") and o["fly"][0] == {"dx": 300, "dy": 400, "lift": 64, "ms": 485} and o["fly"][1] is None and o["fly"][2] is None
   and o["fly"][3]["ms"] == 620, o.get("fly"))
ok("stake step direction", o.get("step") == ["up", "down", None, None], o.get("step"))
ok("fold timing from the measured height, clamped 180-420 ms", o.get("fold") == [0, 180, 240, 420, 0], o.get("fold"))
ok("fold frames are a translateY only", o.get("ff") == [None, [{"transform": "translateY(120px)"}, {"transform": "none"}]], o.get("ff"))
ok("saved tone", o.get("saved") == ["ok", "fail", "saving", ""], o.get("saved"))
ok("number parsing", o.get("numof") == [45, 1250.5, None, None], o.get("numof"))
ok("step arrow: up, down, flat, none; no tone at all", o.get("arrow") == ["up", "down", "flat", None], o.get("arrow"))
ok("sparkline series only with 2+ real steps (oldest first)", o.get("ser") == [[], [5, 6, 7], [], []], o.get("ser"))
ok("sparkline points", o.get("spark") == ["2,14 28,8 54,2", "2,8 54,8", "", ""], o.get("spark"))
ok("undo chip pops once per new thing", o.get("undo") == [True, False, True, False], o.get("undo"))
ok("stagger: first six, 30 ms apart", o.get("stag") == [0, 150, None, None], o.get("stag"))
ok("meter refills only on a real move with motion on", o.get("mf") == [0.5, None, None, None], o.get("mf"))
src = open(JS).read()
for h in ("afterBuild(pre)", "afterSettings()", "afterResults()", "fly(from)", "tick(key,old)", "paintSaved(t,c)", "highlightRow(rowFor(k))", "thumb(prev)"):
    ok("hook guarded: " + h, "try{" + h + ";}catch(e){}" in src or "try{if(from&&(S.slip||[]).includes(t))fly(from);}catch(e){}" in src and h == "fly(from)", h)
ok("untouched files: no press.js, field, server or money words in motion6.js", not re.search(r"press\.js|field\.|fetch\(|XMLHttpRequest|kalshi|/app/api", src, re.I))
css = open(os.path.join(HERE, "spa", "motion6.css")).read()
kf = re.findall(r"@keyframes\s+\w+\{(.*?)\}\s*(?=\n|@|\.|$)", css)
bad = [k for k in re.findall(r"@keyframes[^\n]*", css) if re.search(r"\b(width|height|left|top|right|bottom|margin|padding|background-position)\s*:", k)]
ok("keyframes animate transform and opacity only", not bad, bad)
ok("css: reduced-motion block and the hidden-page pause", "prefers-reduced-motion:reduce" in css and "html.m6hide" in css)
ok("css uses the tokens", all(t in css for t in ("var(--dur-3)", "var(--spring)", "var(--elev-2)", "var(--s3)")))
ok("meter is a transform now, not a width", "transition:transform" in open(os.path.join(HERE, "spa", "build.css")).read().split(".mrow .pickbtn::after")[1].split("\n")[0])
man = json.load(open(os.path.join(HERE, "spa", "MANIFEST.json")))
ok("manifest: motion6 after motion5, js before boot", man["css"].index("motion6.css") == man["css"].index("motion5.css") + 1 and man["js"].index("motion6.js") < man["js"].index("boot.js") and man["js"].index("motion5.js") < man["js"].index("motion6.js"))
