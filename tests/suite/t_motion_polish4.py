# CHECK: group=engine
"""Motion polish 4 (cheers; display only, nothing here touches a money path): the pure rules of watcher/spa/cheer.js run under node with
exact values (what landed since the remembered picture, which milestone, the gate, the fired-key list), plus static checks: the files are
in the manifest in the right order, the css is see-through and transform/opacity only, and a dollar amount in the Bought sheet never counts up."""
import json, os, re, subprocess

HERE = os.path.abspath("wtest")
SPA = os.path.join(HERE, "spa")
ok = lambda n, c, info=None: print(("PASS " if c else "FAIL ") + n + ("" if c or info is None else f"  ({info})"))
rd = lambda n: open(os.path.join(SPA, n), encoding="utf-8").read()
m = json.load(open(os.path.join(SPA, "MANIFEST.json")))
nocomment = lambda s: re.sub(r"/\*.*?\*/", "", s, flags=re.S)

ok("cheer.css is in the css list and cheer.js loads before boot.js", "cheer.css" in m["css"] and "cheer.js" in m["js"] and m["js"].index("cheer.js") < m["js"].index("boot.js"), m["js"][-4:])

prog = r"""
const C=require(process.argv[1]);const o={};const H=3600000,now=1e12;
const d0={combos:[{t:'A',group:'pending',legs:[{ticker:'a1',res:null},{ticker:'a2',res:null}]},{t:'B',group:'pending',legs:[{ticker:'b1',res:null}]}],today:{pl:2},week_pl:2};
const base=C.snap(d0,now-H,'d','w');
o.snap=[base.grp,base.legs,Object.keys(base).sort()];
o.mk=[C.milestoneKeys('day',30,'d'),C.milestoneKeys('week',120,'w'),C.milestoneKeys('day',null,'d'),C.milestoneKeys('day',-3,'d')];
o.mn1=C.milestoneNow({kind:'day',cur:30,fired:[],id:'d'});
o.mn2=C.milestoneNow({kind:'day',cur:30,fired:['m:day:d:10','m:day:d:25'],id:'d'});
o.mn3=C.milestoneNow({kind:'day',cur:120,fired:['m:day:d:10','m:day:d:25'],id:'d'});
o.mn4=C.milestoneNow({kind:'week',cur:4,fired:[],id:'w'});
o.mn5=C.milestoneNow({kind:'day',cur:4,fired:[],id:'d'});
const won={combos:[{t:'A',group:'won',legs:[{ticker:'a1',res:'yes'},{ticker:'a2',res:'yes'}]},{t:'B',group:'pending',legs:[{ticker:'b1',res:'yes'}]}]};
o.catch=C.catchPlan(base,won,{now});
o.catchFired=C.catchPlan(base,won,{now,fired:['w:A','l:B|b1']});
o.lost=C.catchPlan(base,{combos:[{t:'A',group:'lost',legs:[{ticker:'a1',res:'no'}]}]},{now});
o.nobase=C.catchPlan(null,won,{now});
o.old=C.catchPlan(base,won,{now:now+40*H});
o.future=C.catchPlan(base,won,{now:now-2*H});
o.m1=C.milestonePlan({kind:'day',prev:2,cur:30,fired:[],id:'d'});
o.m2=C.milestonePlan({kind:'day',prev:2,cur:120,fired:[],id:'d'});
o.m3=C.milestonePlan({kind:'day',prev:12,cur:30,fired:['m:day:d:25'],id:'d'});
o.m4=C.milestonePlan({kind:'day',prev:30,cur:20,fired:[],id:'d'});
o.m5=C.milestonePlan({kind:'day',prev:-3,cur:4,fired:[],id:'d'});
o.m6=C.milestonePlan({kind:'week',prev:-3,cur:4,fired:[],id:'w'});
o.m7=C.milestonePlan({kind:'week',prev:20,cur:30,fired:[],id:'w'});
o.m8=C.milestonePlan({kind:'day',prev:null,cur:30,fired:[],id:'d'});
o.first=[C.firstPlan('win',{}),C.firstPlan('win',{win:1}),C.firstText('win','X'),C.firstText('week')];
o.gate=[C.gate({fresh:true}),C.gate({fresh:true,reduce:true}),C.gate({fresh:true,off:true}),C.gate({fresh:true,hidden:true}),C.gate({fresh:true,stale:true}),C.gate({})];
o.catchUp=[C.isCatchUp(null,now),C.isCatchUp(now-1000,now),C.isCatchUp(now-200000,now),C.isCatchUp(now+5,now)];
o.push=[C.pushFired(['a','b'],['b','c']),C.pushFired(Array.from({length:100},(_,i)=>'k'+i),['z']).length];
console.log(JSON.stringify(o));
"""
r = subprocess.run(["node", "-e", prog, os.path.join(SPA, "cheer.js")], capture_output=True, text=True)
ok("Cheer loads under node", r.returncode == 0, r.stderr[-300:])
o = json.loads(r.stdout) if r.returncode == 0 else {}
ok("snap remembers every combo group, every leg result and the profits", o.get("snap") == [{"A": "pending", "B": "pending"}, {"A|a1": "", "A|a2": "", "B|b1": ""}, ["at", "day", "grp", "legs", "wk"]], o.get("snap"))
ok("(r160) the remembered picture holds no money figures at all: no today / week profit", "dpl" not in str(o.get("snap")) and "wpl" not in str(o.get("snap")))
ok("(r160) milestone keys: every step at or under the profit, none for an unknown or a losing day, a week in the green also gets its zero key",
   o.get("mk") == [["m:day:d:10", "m:day:d:25"], ["m:week:w:25", "m:week:w:100", "m:week:w:0"], [], []], o.get("mk"))
ok("(r160) milestoneNow fires the highest unfired step once, marks the lower ones, and never repeats",
   o["mn1"]["text"] == "Today passed +$25" and o["mn1"]["keys"] == ["m:day:d:10", "m:day:d:25"] and o["mn2"] is None and o["mn3"]["step"] == 100, [o.get(k) for k in ("mn1", "mn2", "mn3")])
ok("(r160) a week crossing zero is its own moment; a day under its first step is nothing", o["mn4"]["text"] == "Week in the green" and o["mn5"] is None, [o.get("mn4"), o.get("mn5")])
src = nocomment(rd("cheer.js"))
ok("(r160) cheer.js no longer stores today's or the week's profit (dpl / wpl) and drops old stored ones on load", "dpl:" not in src and "wpl:" not in src and "delete o.base.dpl" in src and "delete o.base.wpl" in src)
c = o.get("catch", {})
ok("catchPlan: a pending combo that is now won is a win; a leg newly yes on a still-waiting combo is a leg (and a won combo's legs are not)",
   c.get("wins") == [{"t": "A"}] and [l["k"] for l in c.get("legs", [])] == ["B|b1"], c)
ok("catchPlan skips keys already shown", o.get("catchFired") == {"wins": [], "legs": []}, o.get("catchFired"))
ok("a loss is never a cheer", o.get("lost") == {"wins": [], "legs": []}, o.get("lost"))
ok("no remembered picture, one over 36 hours old, or one from the future gives nothing",
   all(o.get(k) == {"wins": [], "legs": []} for k in ("nobase", "old", "future")), [o.get(k) for k in ("nobase", "old", "future")])
ok("milestone: the highest newly passed step, worded with no balance", o.get("m1", {}).get("text") == "Today passed +$25" and o.get("m2", {}).get("text") == "Today passed +$100", [o.get("m1"), o.get("m2")])
ok("milestone: already shown, falling, a day's zero crossing (belongs to the existing green-day moment) or unknown gives nothing",
   o.get("m3") is None and o.get("m4") is None and o.get("m5") is None and o.get("m8") is None, [o.get(k) for k in ("m3", "m4", "m5", "m8")])
ok("milestone: a week crossing zero is its own moment; a week passing a step is worded", o.get("m6", {}).get("text") == "Week in the green" and o.get("m7", {}).get("text") == "This week passed +$25", [o.get("m6"), o.get("m7")])
ok("first-of-a-kind wording says 'on this phone' and is used once", o.get("first") == [True, False, "First win on this phone · X", "First week in the green on this phone"], o.get("first"))
g = o.get("gate", [])
ok("gate: words need a visible tab and a fresh picture; motion also needs motion allowed", g == [{"words": True, "motion": True}, {"words": True, "motion": False}, {"words": True, "motion": False}, {"words": False, "motion": False}, {"words": False, "motion": False}, {"words": False, "motion": False}], g)
ok("isCatchUp: the first paint or after a long gap, never back to back", o.get("catchUp") == [True, False, True, True], o.get("catchUp"))
ok("pushFired keeps the newest 80 keys and de-duplicates", o.get("push") == [["a", "b", "c"], 80], o.get("push"))

cj = rd("cheer.js")
ok("every effect is claimed before it plays and the page's request function is never wrapped", "Motion.claim(el,'cheer'" in cj and "fetch(" not in nocomment(cj) and "hap(" not in nocomment(cj))
css = nocomment(rd("cheer.css"))
ok("cheer css: overlays take no taps, nothing loops, animations move only transform and opacity",
   css.count("pointer-events:none") >= 2 and "infinite" not in css and not re.search(r"@keyframes[^{]*\{(?:[^{}]|\{[^{}]*\})*?(width|height|top|left|box-shadow|filter)", css))
ok("cheer css is silenced by reduced motion, data-motion=off and a hidden tab", "prefers-reduced-motion:reduce" in css and ":root[data-motion=off]" in css and "html.mhide" in css)
mj = nocomment(rd("moments.js"))
bw = mj[mj.index("function bigWin"):]
ok("the big-hit sheet shows its dollar amount from the first frame (no count-up)", "requestAnimationFrame" not in bw[:bw.index("\nfunction ") if "\nfunction " in bw else len(bw)])
