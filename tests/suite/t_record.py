# CHECK: group=engine
"""Best day lately + first win of the day (watcher/spa/record.js, delight.js firstWinPlan, moments.js, today.js/css): exact-value tests of the
pure logic under node (what counts as a best day, off days skipped, ties and thin history never count, the once-a-day silent-on-first-look
toast plan, the chip words, the first-win rule) plus static checks (no money shown or stored, motion gated, manifest order, wiring).
Display only: nothing here touches a price, bet, cap or setting."""
import os, json, re, subprocess
HERE = os.path.abspath("wtest")
ok = lambda n, c, info=None: print(("PASS " if c else "FAIL ") + n + ("" if c or info is None else f"  ({info})"))
SPA = os.path.join(HERE, "spa")
rd = lambda n: open(os.path.join(SPA, n), encoding="utf-8").read()
prog = r"""
const R=require(process.argv[1]),D=require(process.argv[2]),o={};
const T='2026-12-06';
const by={'2026-12-05':{pl:2,n:2},'2026-12-04':{pl:5,n:1},'2026-12-03':{pl:-1,n:1},'2026-12-02':{pl:0,n:0},'2026-12-01':{pl:1,n:1}};
const b=x=>R.best(Object.assign({by,today:T,pl:6,n:1},x));
o.best=[b({}),b({pl:5}),b({pl:5.003}),b({pl:5.02}),b({pl:0}),b({n:0}),b({pl:-3}),b({today:'junk'}),R.best(null),R.best({today:T,pl:9,n:1})];
// off days are skipped; fewer than MIN_PRIOR days with settled bets means nothing to be the best of
o.thin=[R.best({by:{'2026-12-05':{pl:1,n:1}},today:T,pl:9,n:1}),R.best({by:{'2026-12-05':{pl:1,n:1},'2026-12-04':{pl:0,n:0}},today:T,pl:9,n:1})];
// only the last LOOK days are compared: a bigger day 8 days back does not block it
const far={'2026-11-28':{pl:50,n:1},'2026-12-05':{pl:1,n:1},'2026-12-04':{pl:1,n:1}};
o.far=[R.best({by:far,today:T,pl:3,n:1}),R.best({by:Object.assign({},far,{'2026-11-29':{pl:50,n:1}}),today:T,pl:3,n:1})];
o.offday=R.best({by:{'2026-12-05':{pl:1,n:1},'2026-12-04':{pl:0,n:0},'2026-12-03':{pl:2,n:1}},today:T,pl:9,n:1});
o.look=[R.LOOK,R.MIN_PRIOR,R.TOAST_DELAY,R.tagText()];
const p=x=>R.plan(Object.assign({day:T,now:true,prev:false,seen:[]},x));
o.plan=[p({}),p({seen:null}),p({prev:null}),p({prev:true}),p({seen:[T]}),p({now:false}),p({day:'junk'}),p({seen:['a','b','c','d']}),p({seen:null,prev:false})];
globalThis.resDays=r=>r.by;globalThis.pacToday=()=>T;globalThis.S={res:{by,day_today:T}};
const live=pl=>({today:{pl,won:1,cashed:0,lost:0},day_today:T});
o.chip=[R.chip(live(6)),R.chip(live(1)),R.chip({error:'x'}),R.chip(null)];
S.res={by,day_today:'2026-12-05'};o.stale=R.chip(live(6));
S.res=null;o.nores=R.chip(live(6));
const f=D.firstWinPlan;
o.first=[f({today:{won:0},day_today:T},T,undefined),f({today:{won:1},day_today:T},T,undefined),f({today:{won:0},day_today:T},T,T),f({today:{won:0},day_today:'2026-12-05'},T,undefined),
 f({today:{won:0}},T,undefined),f(null,T,undefined),f({error:'x',today:{won:0}},T,undefined),f({today:{won:0},day_today:T},'',undefined),f({today:{won:0},day_today:T},T,'2026-12-05')];
console.log(JSON.stringify(o));
"""
r = subprocess.run(["node", "-e", prog, os.path.join(SPA, "record.js"), os.path.join(SPA, "delight.js")], capture_output=True, text=True)
try:
    o = json.loads(r.stdout.strip().splitlines()[-1])
except Exception:
    o = {}; print("node failed:", r.stderr[:400])
ok("best: only a profit above every compared day (by more than a cent), with settled bets, counts; tie, zero, loss, bad day, no history do not",
   o.get("best") == [True, False, False, True, False, False, False, False, False, False], o.get("best"))
ok("best: thin history (under two days with settled bets, off days not counted; one off day between two real days still counts them) is never a record", o.get("thin") == [False, False], o.get("thin"))
ok("best: an off day in between is skipped, the two real days still count", o.get("offday") is True)
ok("best: only the last 7 days are compared", o.get("far") == [True, False], o.get("far"))
ok("constants and words", o.get("look") == [7, 2, 15900, "★ Best in 7 days"], o.get("look"))
ok("plan: fires once, only on a watched step (prev false) on a phone that has looked before; first look, reload, already best, already shown, not best, junk stay silent",
   [x["fire"] is not None for x in o.get("plan", [])] == [True, False, False, False, False, False, False, True, False]
   and o["plan"][0]["fire"]["text"] == "Your best day in a week so far", o.get("plan"))
ok("plan: the day is remembered either way (first look seeds it) and the memory keeps only the last 3 days",
   o["plan"][1]["seed"] == [o["plan"][0]["seed"][-1]] and o["plan"][2]["seed"][-1] == "2026-12-06" and len(o["plan"][7]["seed"]) == 3 and o["plan"][5]["seed"] == [], o.get("plan"))
ok("chip: shows only when best, never from another day's Results snapshot or without Results, no dollar text",
   o.get("chip", [""])[0].startswith('<span class="tdb"') and "Best in 7 days" in o["chip"][0] and o["chip"][1:] == ["", "", ""] and o.get("stale") == "" and o.get("nores") == ""
   and "$" not in o["chip"][0], o.get("chip"))
ok("firstWinPlan: only a today picture with no win yet, not used yet today; another day's picture, a dayless-but-zero picture is fine, errors and junk are not",
   o.get("first") == [True, False, False, False, True, False, False, False, True], o.get("first"))
js, css, man = rd("record.js"), rd("today.css"), json.load(open(os.path.join(SPA, "MANIFEST.json")))
mom, tj, dl = rd("moments.js"), rd("today.js"), rd("delight.js")
ok("manifest: record.js right after clean.js, before delight.js and boot.js", man["js"].index("record.js") == man["js"].index("clean.js") + 1 and man["js"][-2:] == ["delight.js", "boot.js"])
ok("js: no money is shown, stored or logged (no toFixed, no dollar text, memory is the day only)", "toFixed" not in js and "'$'" not in js and "`$" not in js and "pl:" not in " ".join(re.findall(r"lset\([^)]*\)", js)))
ok("js: motion is gated on Motion.ok(), reduced motion and claim; toast goes through the toast slot (celebHold) and re-checks Live is showing",
   "Motion.ok()" in js and "reduceNow()" in js and "Motion.claim(" in js and "celebHold(" in js and "S.view!=='live'" in js)
ok("js: storage in try/catch, nothing fetched or sent", js.count("try{") >= 4 and "fetch(" not in js and "api(" not in js)
ok("wiring: the tag sits in the Today strip's second line; the first-win suffix goes through winMoment from both paths",
   "Record.chip(d)" in tj and "${sp}${typeof Record" in tj and "winMoment(c,prev)" in mom and "winMoment(c,S.live)" in mom and "firstWinPlan" in mom and "first win today" in mom and "firstWinPlan" in dl)
ok("css: the tag never wraps and takes no taps", re.search(r"\.tds \.tdb\{[^}]*white-space:nowrap", css) is not None and "pointer-events" not in css.split(".tds .tdb{")[1].split("}")[0])
