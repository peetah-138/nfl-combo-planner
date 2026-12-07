# CHECK: group=engine
"""Delight pass (watcher/spa/delight.js, delight.css): exact-value tests of the pure logic (winning-day moment, new autopilot lesson,
one-time hero count-up) and static checks on the css, manifest and the shared files the pass must not touch. Display only."""
import os, json, subprocess
HERE = os.path.abspath("wtest")
ok = lambda n, c, info=None: print(("PASS " if c else "FAIL ") + n + ("" if c or info is None else f"  ({info})"))
JS = os.path.join(HERE, "spa", "delight.js")
CSS = os.path.join(HERE, "spa", "delight.css")
prog = r"""
const D=require(process.argv[1]),o={};
const base={prev:-1,cur:2.5,prevAt:1000,now:2000,n:3,seenDay:null,day:'d'};
const mk=x=>Object.assign({},base,x);
o.day=[D.dayPlan(base),D.dayPlan(mk({prev:0})),D.dayPlan(mk({prev:0.01})),D.dayPlan(mk({cur:0})),D.dayPlan(mk({cur:0.004})),D.dayPlan(mk({n:0})),
 D.dayPlan(mk({seenDay:'d'})),D.dayPlan(mk({hidden:true})),D.dayPlan(mk({reduce:true})),D.dayPlan(mk({prevAt:null})),
 D.dayPlan(mk({now:1000+90000})),D.dayPlan(mk({now:1000+90001})),D.dayPlan(mk({now:500})),D.dayPlan(mk({prev:null})),D.dayPlan(mk({cur:'x'})),D.dayPlan(null)];
o.les=[D.lessonPlan(null,['a','b'],['na','nb'],{}),D.lessonPlan(['a','b'],['a','b'],[],{}),D.lessonPlan(['a'],['c','a'],['nc','na'],{}),
 D.lessonPlan(['a'],['c','d','a'],['nc','nd','na'],{}),D.lessonPlan([],[],[],{}),D.lessonPlan(['a'],'zz',[],{}),D.lessonPlan(['a'],['x'.repeat(400)],[],{}),
 D.lessonPlan(['a'],['c'],null,{})];
o.seedcap=D.lessonPlan(null,Array.from({length:20},(_, i)=>'t'+i),[],{}).seed.length;
const c=x=>D.countPlan(Object.assign({key:'h:kalshi',v:12.5,fresh:true},x));
o.cnt=[c({}),c({key:'h:worth'}),c({key:'h:n'}),c({key:'o:t1'}),c({counted:true}),c({hadPrev:true}),c({still:true}),c({reduce:true}),c({hidden:true}),c({fresh:false}),c({v:0}),c({v:'x'}),c({v:-4})];
o.money=[c({text:'$12.50'}),c({text:'\u2248 $1,234.00'}),c({text:'\u2212$3.00'}),c({text:'45%'}),c({text:''})];
o.at=[D.countAt(100,0),D.countAt(100,1),D.countAt(100,2),D.countAt(100,-1),D.countAt(100,.5)];
o.k=[D.COUNT_MS,D.GAP_MS,D.SEEN_MAX];
console.log(JSON.stringify(o));
"""
r = subprocess.run(["node", "-e", prog, JS], capture_output=True, text=True)
ok("delight.js loads under node and runs", r.returncode == 0, r.stderr[-300:])
o = json.loads(r.stdout) if r.returncode == 0 else {}
d = o.get("day", [])
ok("day: a crossing into profit says so once, with the dollars", d[:1] == [{"text": "Day in the green · +$2.50 today"}] and d[1] is not None, d[:2])
ok("day: from zero counts, a profit already above zero does not", d[1] is not None and d[2] is None, d[1:3])
ok("day: needs a real profit and something finished", d[3] is None and d[4] is None and d[5] is None, d[3:6])
ok("day: once a calendar day, never hidden; reduced motion keeps the words (#194: only the motion is dropped)", d[6] is None and d[7] is None and d[8] == d[0] and "Day in the green" in d[8]["text"], d[6:9])
ok("day: only between two consecutive pictures (90 s), clock forward", d[9] is None and d[10] is not None and d[11] is None and d[12] is None, d[9:13])
ok("day: junk in, nothing out", d[13] is None and d[14] is None and d[15] is None, d[13:])
l = o.get("les", [])
ok("lesson: first sight seeds silently", l and l[0]["text"] == "" and l[0]["seed"] == ["a", "b"], l[:1])
ok("lesson: nothing new says nothing", l[1]["text"] == "" and l[1]["fresh"] == [], l[1:2])
ok("lesson: a new one is named with its own dollar note", l[2]["text"] == "Full auto learned something: c — nc", l[2:3])
ok("lesson: several new ones say how many more", l[3]["text"] == "Full auto learned something: c — nc (+1 more)", l[3:4])
ok("lesson: empty or junk logs are safe", l[4]["text"] == "" and l[5]["text"] == "" and l[7]["text"] == "Full auto learned something: c", l[4:])
ok("lesson: text is capped at 260 and the seen list at 12", len(l[6]["text"]) == 260 and l[6]["text"].endswith("…") and not l[2]["text"].endswith("…") and o.get("seedcap") == 12, (len(l[6]["text"]), o.get("seedcap")))
ok("count-up: only the four hero figures, once, fresh, not still, with something to show", o.get("cnt") == [True, True, False, False, False, False, False, False, False, False, False, False, True], o.get("cnt"))
ok("count-up: any text with a dollar sign never counts (money is true from the first frame); non-money text still can", o.get("money") == [False, False, False, True, True], o.get("money"))
ok("count-up: heroCount hands the figure's own text to countPlan", "text:el.textContent" in open(JS).read())
ok("count-up curve: starts at 0, ends at the real value, clamps", o.get("at") == [0, 100, 100, 0, 87.5], o.get("at"))
ok("constants", o.get("k") == [420, 90000, 12], o.get("k"))
src = open(JS).read()
for bad in ("fetch(", "api(", "XMLHttpRequest", "sendBeacon", "hap(", "post("):
    ok("delight.js never touches the network or haptics: " + bad, bad not in src)
css = open(CSS).read()
ok("css: no-motion mode and reduced motion are honoured", "html.nomo" in css and "prefers-reduced-motion" in css)
ok("css: tab switch under 150 ms", "view-transition-new(root){animation-duration:120ms" in css and "main.enter,main.sw-l,main.sw-r{animation-duration:140ms" in css)
ok("css: only transform and opacity animate (no width/height/top/left keyframes)", all(x not in css.split("@keyframes")[1] + css.split("@keyframes")[2] for x in ("width", "height", "top:", "left:")))
man = json.load(open(os.path.join(HERE, "spa", "MANIFEST.json")))
ok("manifest: delight.css last in css, delight.js just before boot.js", man["css"][-1] == "delight.css" and man["js"][-2:] == ["delight.js", "boot.js"], (man["css"][-1], man["js"][-2:]))
ok("manifest keeps its shape", set(man) == {"css", "js", "login"} or {"css", "js", "login"} <= set(man), list(man))
