# CHECK: group=engine
"""Field motion round 2 (package M5, watcher/spa/field.js): exact-value tests of the new pure logic (ball arc height, the pick's
side and the cheer/sober tone, win-chance swing, down-and-distance chip change, seeded capped scoring burst, the consecutive-snapshot
rule) plus source checks that every new loop is gated by the live-and-fresh class, pauses when hidden, and respects reduced motion.
Runs field.js under node. Display only: nothing here touches a money path."""
import os, json, subprocess, re
HERE = os.path.abspath("wtest") if os.path.isdir("wtest") else os.path.abspath("../../watcher")
ok = lambda n, c, info=None: print(("PASS " if c else "FAIL ") + n + ("" if c or info is None else f"  ({info})"))
JS = os.path.join(HERE, "spa", "field.js")
CSS = os.path.join(HERE, "spa", "field.css")
prog = r"""
const F=require(process.argv[1]),o={};
const d={board:{home:{abbr:'HOU'},away:{abbr:'IND'}}};
o.arc=[F.arcHeight(10,20),F.arcHeight(10,25),F.arcHeight(10,45),F.arcHeight(10,95),F.arcHeight(60,20),F.arcHeight(null,5)];
o.mine=[F.mineSide(d,{sc:{abbr:'IND'},kind:'win'}),F.mineSide(d,{sc:{abbr:'hou'}}),F.mineSide(d,{sc:{abbr:'IND'},kind:'total'}),F.mineSide(d,{sc:{abbr:'XXX'}}),F.mineSide(d,null)];
o.tone=[F.tone('away','away'),F.tone('home','away'),F.tone('home',null),F.tone(null,'away')];
o.swing=[F.swing(.5,.54),F.swing(.5,.53),F.swing(.5,.7),F.swing(.7,.5),F.swing(50,75),F.swing(null,.5),F.swing(.5,.51)];
o.chip=[F.chipKind('1st & 10','2nd & 4'),F.chipKind('3rd & 2','1st & 10'),F.chipKind('2nd & 8','2nd & 3'),F.chipKind('4th & 1','1st & 10'),F.chipKind('1st & 10','1st & 10'),F.chipKind(null,'1st & 10'),F.chipKind('Live','1st & 10'),F.chipKind('2nd & 4','1st & Goal')];
const a=F.burstPlan(24,77),b=F.burstPlan(24,77),c=F.burstPlan(24,78);
o.burst=[F.burstPlan(500,1).length,F.burstPlan(0,1).length,F.burstPlan(-4,1).length,F.burstPlan('x',1).length,F.burstPlan(14,1).length,JSON.stringify(a)===JSON.stringify(b),JSON.stringify(a)!==JSON.stringify(c),F.MAX_BURST];
o.bounds=a.every(p=>p.dx>=16&&p.dx<=76&&Math.abs(p.dy)<=27&&p.delay>=0&&p.delay<=140&&p.dur>=700&&p.dur<=1200&&p.size>=3&&p.size<=5);
const s0={poss:'IND'};
o.cons=[F.isConsecutive(null,{}),F.isConsecutive(s0,{prevMode:'live',mode:'live',prevAt:0,now:5000,prevStale:false}),F.isConsecutive(s0,{prevMode:'live',mode:'live',prevAt:0,now:F.GAP_MS+1,prevStale:false}),
 F.isConsecutive(s0,{prevMode:'live',mode:'live',prevAt:0,now:5000,prevStale:true}),F.isConsecutive(s0,{prevMode:'replay',mode:'live',prevAt:0,now:5000,prevStale:false}),F.isConsecutive(s0,{prevMode:'live',mode:'live',prevAt:null,now:5000,prevStale:false})];
console.log(JSON.stringify(o));
"""
r = subprocess.run(["node", "-e", prog, JS], capture_output=True, text=True)
ok("field.js loads under node and runs", r.returncode == 0, r.stderr[-300:])
o = json.loads(r.stdout) if r.returncode == 0 else {}
ok("ball arc: flat under 15 yards, half a pixel per yard from 15, 8 to 20 px", o.get("arc") == [0, 8, 18, 20, 20, 0], o.get("arc"))
ok("the pick's side comes from the leg's team; a game total has none", o.get("mine") == ["away", "home", None, None, None], o.get("mine"))
ok("tone: cheer for the pick's team, sober for the opponent, neutral when unknown", o.get("tone") == ["cheer", "sober", "neutral", "neutral"], o.get("tone"))
ok("win-chance swing: 4 points or more, magnitude capped at 1, percent inputs understood",
   o.get("swing") == [{"dir": 1, "mag": 0.2}, None, {"dir": 1, "mag": 1}, {"dir": -1, "mag": 1}, {"dir": 1, "mag": 1}, None, None], o.get("swing"))
ok("chip change: next down, new series, swap, none", o.get("chip") == ["next", "first", "swap", "first", None, None, "swap", "first"], o.get("chip"))
bu = o.get("burst", [])
ok("burst plan: capped at 24, never negative, repeatable per seed, different for another", bu == [24, 0, 0, 0, 14, True, True, 24], bu)
ok("burst particles stay inside their bounds", o.get("bounds") is True)
ok("consecutive rule: needs a previous snapshot, same mode, under the gap, not stale", o.get("cons") == [False, True, False, False, False, False], o.get("cons"))
js, css = open(JS).read(), open(CSS).read()
ok("field.js never touches a fetch or money path", not any(w in js for w in ("fetch(", "XMLHttpRequest", "api(", "kalshi")))
ok("every new infinite loop sits under .fxlive (live and fresh only)", all(
    re.search(r"\.fstrip\.fxlive[^{]*" + k, css) for k in ("b.fxrzg{animation", "b.fxezg{animation")) and "infinite" not in re.sub(r"\.fstrip\.fxlive[^}]*}", "", css.split("round 2 (M5)")[1].split("reduced motion")[0]))
ok("new loops pause when hidden, new decoration is hidden under reduced motion", "fxpaused b.fxrzg" in css and "b.fxpt,.fld b.fxcb" in css.split("prefers-reduced-motion")[1]
   and "b.fxrzg" in css.split("prefers-reduced-motion")[1])
ok("round 2 animates only transform-class properties and opacity", not re.search(r"@keyframes fx(rzg|ezg|sober)\{[^}]*(left|width|top|height|background)", css))
ok("the sober treatment exists: no wash, crowd or burst for the other team's score", "t==='sober'){say('sober',lab,SOBER,1800);flight" in js)
