# CHECK: group=engine
"""Winning-day streak (watcher/spa/streak.js, today.js, today.css): exact-value tests of the pure logic under node (what counts as a
winning day, off days skipped, a losing day breaks it, today's rules, the chip words, once-per-streak milestones that stay silent on
a first look) plus static checks on the css (chip never wraps, reduced-motion block covers the new pressed states) and the manifest.
Display only: nothing here touches a price, bet, cap or setting."""
import os, json, re, subprocess
HERE = os.path.abspath("wtest")
ok = lambda n, c, info=None: print(("PASS " if c else "FAIL ") + n + ("" if c or info is None else f"  ({info})"))
SPA = os.path.join(HERE, "spa")
rd = lambda n: open(os.path.join(SPA, n), encoding="utf-8").read()
prog = r"""
const S=require(process.argv[1]),o={};
const by={'2026-12-01':{pl:5,n:2},'2026-12-02':{pl:1,n:1},'2026-12-03':{pl:-2,n:2},'2026-12-04':{pl:3,n:1},'2026-12-05':{pl:0.5,n:3}};
const T='2026-12-06';
const p=x=>S.plan(Object.assign({by,today:T,pl:0,n:0},x));
o.plan=[p({}),p({pl:2,n:1}),p({pl:-1,n:1}),p({pl:0,n:1}),p({pl:0.004,n:1}),p({by:{}, pl:2,n:1}),p({by:{}}),p({today:'junk'}),S.plan(null),S.plan({today:T})];
// an off day (no row, or n=0) is skipped, a flat day breaks
const by2={'2026-12-01':{pl:1,n:1},'2026-12-03':{pl:0,n:0},'2026-12-04':{pl:2,n:1},'2026-12-05':{pl:0,n:2}};
o.skip=[S.plan({by:by2,today:T,pl:0,n:0}),S.plan({by:Object.assign({},by2,{'2026-12-05':{pl:1,n:1}}),today:T,pl:0,n:0})];
o.chip=[S.chipText(0),S.chipText(1),S.chipText(2),S.chipText(9)];
const k=(n,s,seen)=>S.milestonePlan(n,s,seen);
o.ms=[k(3,'a',null),k(3,'a',[]),k(3,'a',['a:3']),k(5,'a',['a:3']),k(7,'a',[]),k(2,'a',[]),k(0,'',[]),k(3,'b',['a:3']),k(3,'a','zz')];
o.keep=k(30,'a',[]).seed.length;
o.k=[S.STEPS,S.MIN_SHOW,S.KEEP];
// now(): Results' snapshot counts only when it is today's data (an app left open past midnight must not carry a streak through a losing day)
globalThis.resDays=r=>r.by;globalThis.pacToday=()=>'2026-12-06';
const live={today:{pl:-1,won:0,cashed:0,lost:1},day_today:'2026-12-06'},up={today:{pl:0,won:0,cashed:0,lost:0},day_today:'2026-12-06'};
S.res={by,day_today:'2026-12-06'};o.fresh=[S.words(up),S.chip(up)!==''];
S.res={by,day_today:'2026-12-05'};o.stale=[S.words(up),S.chip(up)];
S.res={by};o.nodate=S.words(up);
S.res={by,day_today:'2026-12-05'};o.stalelose=S.words({today:{pl:2,won:1,cashed:0,lost:0},day_today:'2026-12-07'});
S.res=null;o.nores=S.words(up);
// a streak longer than the look-back: the start day slides forward daily, so it is flagged capped and no milestone re-fires
const big={};for(let i=1;i<=80;i++)big[S_addDay(T,-i)]={pl:1,n:1};
function S_addDay(s,n){return new Date(Date.parse(s+'T12:00:00Z')+n*864e5).toISOString().slice(0,10);}
const c1=S.plan({by:big,today:T,pl:1,n:1}),c2=S.plan({by:big,today:S_addDay(T,1),pl:1,n:1});
const big2={};for(let i=1;i<=S.LOOK-1;i++)big2[S_addDay(T,-i)]={pl:1,n:1};
big2[S_addDay(T,-S.LOOK)]={pl:-1,n:1};   // a real break just inside the look-back: not capped, not an edge
const c3=S.plan({by:big2,today:T,pl:1,n:1});
o.cap=[c1.n,c1.capped===true,c2.n,c2.capped===true,c1.start!==c2.start,c3.capped===undefined,Object.keys(c3).join()];
o.capms=[S.milestonePlan(c1.n,c1.start,['x:30'],true),S.milestonePlan(c2.n,c2.start,['x:30'],c2.capped),S.milestonePlan(30,'a',['a:3'],false).fire.step];
// the oldest loaded day: a streak running unbroken down to it may have begun on an unloaded day -> `edge`, a lower bound, no milestone keys, '+' in the words
const e1=S.plan({by:{'2026-12-03':{pl:1,n:1},'2026-12-04':{pl:1,n:1},'2026-12-05':{pl:1,n:1}},today:T,pl:0,n:0});
const e2=S.plan({by:{'2026-12-02':{pl:-1,n:1},'2026-12-03':{pl:1,n:1},'2026-12-04':{pl:1,n:1},'2026-12-05':{pl:1,n:1}},today:T,pl:0,n:0});
const e3=S.plan({by:{'2026-12-03':{pl:1,n:1},'2026-12-05':{pl:1,n:1}},today:T,pl:0,n:0});   // oldest loaded day is a win; yesterday off
const e4=S.plan({by:{'2026-12-03':{pl:0,n:0},'2026-12-04':{pl:1,n:1},'2026-12-05':{pl:1,n:1}},today:T,pl:0,n:0});   // oldest loaded day is an off day
o.edge=[e1,e2,e3,e4,S.plan({by:{},today:T,pl:2,n:1}),S.plan({by:{'2026-12-05':{pl:1,n:1}},today:T,pl:-1,n:1})];
o.edgems=[S.milestonePlan(3,'2026-12-03',[],false,true),S.milestonePlan(3,'2026-12-03',null,false,true),S.milestonePlan(3,'2026-12-03',[],false).fire.step,
 S.milestonePlan(3,'2026-12-03',['edge:3'],false,true),S.milestonePlan(5,'2026-12-01',['edge:3'],false,true),S.milestonePlan(2,'2026-12-04',[],false,true),S.milestonePlan(7,'x',[],true,true)];
// an 'at least N' streak later gets a known start day: the step already celebrated under 'edge:N' must not toast again, nor the reverse
o.twin=[S.milestonePlan(3,'2026-12-03',['edge:3'],false,false),S.milestonePlan(5,'2026-12-01',['edge:3'],false,false),S.milestonePlan(3,'2026-12-03',['2026-12-03:3'],false,true),
 S.milestonePlan(3,'2026-12-03',['2026-12-01:3'],false,true),S.milestonePlan(3,'2026-12-03',['edge:5'],false,false)];
o.edgechip=[S.chipText(4,true),S.chipText(4,false),S.chipText(1,true)];
globalThis.resDays=r=>r.by;globalThis.pacToday=()=>T;
S.res={by:{'2026-12-03':{pl:1,n:1},'2026-12-04':{pl:1,n:1},'2026-12-05':{pl:1,n:1}},day_today:T};
o.edgenow=[S.words({today:{pl:0,won:0,cashed:0,lost:0},day_today:T}),S.chip({today:{pl:0,won:0,cashed:0,lost:0},day_today:T})];
S.res={by:{'2026-12-02':{pl:-1,n:1},'2026-12-03':{pl:1,n:1},'2026-12-04':{pl:1,n:1},'2026-12-05':{pl:1,n:1}},day_today:T};
o.edgenow2=[S.words({today:{pl:0,won:0,cashed:0,lost:0},day_today:T}),S.chip({today:{pl:0,won:0,cashed:0,lost:0},day_today:T})];
console.log(JSON.stringify(o));
"""
r = subprocess.run(["node", "-e", prog, os.path.join(SPA, "streak.js")], capture_output=True, text=True)
ok("streak.js loads under node and runs", r.returncode == 0, r.stderr[-300:])
o = json.loads(r.stdout) if r.returncode == 0 else {}
p = o.get("plan", [])
ok("plan: today still empty -> the streak is the days before (5th, 4th up; the 3rd lost)", p[:1] == [{"n": 2, "start": "2026-12-04"}], p[:1])
ok("plan: today up adds one", p[1] == {"n": 3, "start": "2026-12-04"}, p[1:2])
ok("plan: today losing or flat or barely up ends it", p[2]["n"] == 0 and p[3]["n"] == 0 and p[4]["n"] == 0, p[2:5])
ok("plan: no history -> only today counts; nothing at all -> zero", p[5]["n"] == 1 and p[6]["n"] == 0, p[5:7])
ok("plan: junk in, zero out", p[7]["n"] == 0 and p[8]["n"] == 0 and p[9]["n"] == 0, p[7:])
s = o.get("skip", [])
ok("plan: an off day is skipped, a flat day breaks the streak", s[0] == {"n": 0, "start": ""}, s)
ok("plan: skipping an off day keeps the streak going", s[1]["n"] == 3 and s[1]["start"] == "2026-12-01", s[1:])
ok("chip: from two days on, in words; none for 0 or 1", o["chip"][0] == "" and o["chip"][1] == "" and o["chip"][2].endswith("2 days up") and o["chip"][3].endswith("9 days up"), o.get("chip"))
m = o.get("ms", [])
ok("milestone: the first look seeds quietly", m[0]["fire"] is None and m[0]["seed"] == ["a:3"], m[:1])
ok("milestone: a step reached after the first look fires once, in words only", m[1]["fire"] == {"step": 3, "text": "3 winning days in a row"} and m[2]["fire"] is None, m[1:3])
ok("milestone: the next step fires, the seen one is kept", m[3]["fire"]["step"] == 5 and m[3]["seed"] == ["a:3", "a:5"], m[3:4])
ok("milestone: several at once -> only the highest speaks", m[4]["fire"]["step"] == 7 and m[4]["seed"] == ["a:3", "a:5", "a:7"], m[4:5])
ok("milestone: under three days or no streak says nothing", m[5]["fire"] is None and m[6]["fire"] is None, m[5:7])
ok("milestone: a new streak (new start day) can fire again; junk memory is treated as a first look", m[7]["fire"] is not None and m[8]["fire"] is None, m[7:])
ok("milestone: the memory stays small", o.get("keep", 99) <= 24, o.get("keep"))
ok("constants", o.get("k") == [[3, 5, 7, 14, 30], 2, 24], o.get("k"))
ok("now: today's Results snapshot feeds the streak (words and chip)", o["fresh"] == ["2 winning days in a row", True], o.get("fresh"))
ok("now: a snapshot from another day is never read (no streak, no chip), with or without a date, or with no snapshot",
   o["stale"] == ["", ""] and o["nodate"] == "" and o["nores"] == "" and o["stalelose"] == "", [o.get("stale"), o.get("nodate"), o.get("nores")])
cp = o.get("cap", [])
ok("plan: a streak that runs past the look-back is flagged capped (start slides daily); a shorter one is not", cp[:2] == [61, True] and cp[2] >= 60 and cp[3] is True and cp[4] is True and cp[5] is True and cp[6] == "n,start", cp)
cm = o.get("capms", [])
ok("milestone: a capped streak fires nothing, day after day, and keeps the memory; an uncapped one still fires its step",
   cm[0]["fire"] is None and cm[0]["seed"] == ["x:30"] and cm[1]["fire"] is None and cm[1]["seed"] == ["x:30"] and cm[2] == 30, cm)
eg = o.get("edge", [])
ok("plan: a streak running unbroken to the oldest loaded day is flagged edge (a lower bound), off days at either end included",
   eg[0] == {"n": 3, "start": "2026-12-03", "edge": True} and eg[2]["edge"] is True and eg[3]["edge"] is True and eg[2]["n"] == 2 and eg[3]["n"] == 2, eg[:4])
ok("plan: a streak that ends on a real losing day is exact (no edge); no history or a losing today is never an edge",
   eg[1] == {"n": 3, "start": "2026-12-03"} and "edge" not in eg[4] and eg[5]["n"] == 0 and "edge" not in eg[5], eg[1:])
em = o.get("edgems", [])
ok("milestone: an all-winning (edge) streak still toasts its step once under a start-free key, silent on a first look, never twice, nothing under 3, capped still silent",
   em[0]["fire"] == {"step": 3, "text": "3 winning days in a row"} and em[0]["seed"] == ["edge:3"] and em[1]["fire"] is None and em[1]["seed"] == ["edge:3"] and em[2] == 3
   and em[3]["fire"] is None and em[4]["fire"]["step"] == 5 and em[4]["seed"] == ["edge:3", "edge:5"] and em[5]["fire"] is None and em[5]["seed"] == []
   and em[6]["fire"] is None and em[6]["seed"] == [], em)
tw = o.get("twin", [])
ok("milestone: a step already celebrated under 'edge:N' does not toast again once the streak has a known start (and the reverse); a new step still does; the step is remembered under both keys",
   tw[0]["fire"] is None and tw[0]["seed"] == ["edge:3", "2026-12-03:3"] and tw[1]["fire"]["step"] == 5 and tw[1]["seed"] == ["edge:3", "2026-12-01:3", "2026-12-01:5"]
   and tw[2]["fire"] is None and tw[2]["seed"] == ["2026-12-03:3", "edge:3"] and tw[3]["fire"]["step"] == 3 and tw[4]["fire"]["step"] == 3, tw)
ok("chip: an edge or capped streak reads 'N+ days up'; an exact one and a one-day edge are unchanged",
   o["edgechip"][0].endswith("4+ days up") and o["edgechip"][1].endswith("4 days up") and o["edgechip"][2] == "", o.get("edgechip"))
css_t = open(os.path.join(SPA, "today.css")).read()
ok("today.css: on 380 px phones and narrower the chip never truncates (flex none, no ellipsis) and shrinks to the flame and count",
   "@media (max-width:380px){.tdk{flex:none;overflow:visible" in css_t and ".tdk .tdkw{display:none}" in css_t and ".tdk .tdkw{display:inline}" in css_t)
ok("now: the chip words and spoken label say 'at least N' for an edge streak and plain N when the streak is exact",
   o["edgenow"][0] == "at least 3 winning days in a row" and "3+<span class=\"tdkw\"> days up" in o["edgenow"][1] and 'aria-label="at least 3 winning days in a row"' in o["edgenow"][1]
   and o["edgenow2"][0] == "3 winning days in a row" and "3<span class=\"tdkw\"> days up" in o["edgenow2"][1] and "3+" not in o["edgenow2"][1], [o.get("edgenow"), o.get("edgenow2")])
st = rd("settings.js")
ok("settings.js: the daily-limit row uses the shared money rule (fmtMoney), not a hand-built dollar string",
   "fmtMoney(m.limit)" in st and "fmtMoney(m.used)" in st and "'$'+(+m." not in st and "$'+(+m." not in st)
lget_keys = lambda t: " ".join(re.findall(r"lset\([^)]*\)", t))
js, css, man = rd("streak.js"), rd("today.css"), json.load(open(os.path.join(SPA, "MANIFEST.json")))
ok("css: the chip shrinks and truncates before it can overflow a 360px phone (profit shrinks next; label and arrow never), one line, nothing wraps",
   re.search(r"\.tdk\{[^}]*flex:0 3 auto[^}]*min-width:0[^}]*overflow:hidden[^}]*text-overflow:ellipsis[^}]*white-space:nowrap", css) is not None
   and re.search(r"\.tdh \.tdp\{[^}]*min-width:0[^}]*overflow:hidden[^}]*text-overflow:ellipsis[^}]*white-space:nowrap", css) is not None
   and re.search(r"\.tdh\{min-width:0\}", css) is not None)
ok("manifest: streak.js right after today.js, before delight.js and boot.js",
   man["js"].index("streak.js") == man["js"].index("today.js") + 1 and man["js"][-2:] == ["delight.js", "boot.js"], man["js"][-6:])
ok("css: chip never wraps and takes no taps; pressed day controls have a reduced-motion off switch",
   re.search(r"\.tdk\{[^}]*white-space:nowrap", css) is not None and "pointer-events" not in css.split(".tdk{")[1].split("}")[0]
   and re.search(r"prefers-reduced-motion:reduce\)\{[^@]*\.tdc:active,\.tdsw button:active\{transform:none\}", css) is not None)
ok("js: no money is stored or shown (no toFixed, no dollar text)", "toFixed" not in js and "'$'" not in js and "'+$'" not in js and "pl:" not in lget_keys(js))
ok("js: the delayed toast re-checks that Live is still showing; the css comment says the chip takes no more room, not that the profit keeps its room",
   js.count("S.view!=='live'") >= 2 and "profit keeps its room" not in css and "profit number may still ellipsize" in css)
ok("js: motion is gated on Motion.ok() and goes through claim", "Motion.ok()" in js and "Motion.claim(" in js)
r2 = subprocess.run(["node", "-e", "const S=require(process.argv[1]);console.log(Object.keys(S).sort().join())", os.path.join(SPA, "streak.js")], capture_output=True, text=True)
ok("streak.js exports everything today.js and the page call (chip, plan, chipText, milestonePlan)", all(k in r2.stdout for k in ("chip", "plan", "chipText", "milestonePlan")), r2.stdout)
