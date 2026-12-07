# CHECK: group=engine
"""Clean sheet moment (issue 176, watcher/spa/clean.js): exact-value tests of the pure logic under node (fires once, only on a watched
step to three wins with no loss, silent on a phone's first look, a reload, or a loss, blocked storage) plus static checks (no dollar amount,
no network, motion gated on Motion.ok and reduced motion, manifest). Display only: nothing here touches a price, bet, cap or setting."""
import os, json, re, subprocess
HERE = os.path.abspath("wtest")
ok = lambda n, c, info=None: print(("PASS " if c else "FAIL ") + n + ("" if c or info is None else f"  ({info})"))
SPA = os.path.join(HERE, "spa")
rd = lambda n: open(os.path.join(SPA, n), encoding="utf-8").read()
prog = r"""
const C=require(process.argv[1]),o={};const D='2026-12-06';
const p=x=>C.plan(Object.assign({day:D,won:3,lost:0,prevWon:2,prevLost:0,seen:[]},x));
o.step=p({});o.step5=p({won:5,prevWon:2});o.one=p({won:3,prevWon:0});
o.first=p({seen:null});o.reload=p({prevWon:null});o.already=p({seen:[D]});o.under=p({won:2,prevWon:1});
o.loss=p({lost:1});o.lossBefore=p({prevLost:1});o.prevClean=p({prevWon:3});
o.badday=[p({day:'junk'}),p({day:null}),C.plan(null),C.plan({})];
o.keep=C.plan({day:D,won:3,lost:0,prevWon:2,prevLost:0,seen:['2026-12-01','2026-12-02','2026-12-03']}).seed;
o.k=[C.MIN_WINS,C.KEEP];o.delay=C.TOAST_DELAY;
console.log(JSON.stringify(o));
"""
r = subprocess.run(["node", "-e", prog, os.path.join(SPA, "clean.js")], capture_output=True, text=True)
ok("clean.js loads under node and runs", r.returncode == 0, r.stderr[-300:])
o = json.loads(r.stdout) if r.returncode == 0 else {}
src = rd("clean.js"); stk = rd("streak.js")
sd = re.search(r"TOAST_DELAY=(\d+)", stk)
ok("Clean sheet waits 5300 ms, and the streak toast waits twice that so they never land together",
   o.get("delay") == 5300 and sd is not None and int(sd.group(1)) == 2 * o["delay"], (o.get("delay"), sd and sd.group(1)))
ok("the Clean sheet toast and pulse both sit inside the delayed callback; the day is remembered before it; the callback re-checks that Live is still showing",
   re.search(r"lset\('cw_clean'.*?setTimeout\(\(\)=>\{if\(document\.hidden\|\|S\.view!=='live'\)return;.*?toast\(.*?\.animate\(.*?TOAST_DELAY", src, re.S) is not None)
ok("fires once on a watched step to three wins and no loss; the day is remembered",
   o["step"] == {"seed": ["2026-12-06"], "fire": {"text": "Clean sheet: 3 wins, no losses today"}}, o.get("step"))
ok("the toast counts wins, never money", o["step5"]["fire"]["text"] == "Clean sheet: 5 wins, no losses today" and "$" not in json.dumps(o))
ok("a jump from nothing counts as a step", o["one"]["fire"] is not None)
ok("silent on a phone's very first look (nothing remembered yet), but still remembers the day and never fires later for it",
   o["first"]["fire"] is None and o["first"]["seed"] == ["2026-12-06"], o.get("first"))
ok("silent on a reload or upgrade onto an already clean day (no earlier picture on this page load); day remembered",
   o["reload"]["fire"] is None and o["reload"]["seed"] == ["2026-12-06"], o.get("reload"))
ok("never twice for the same day", o["already"]["fire"] is None and o["already"]["seed"] == ["2026-12-06"])
ok("under three wins nothing fires and nothing is remembered", o["under"]["fire"] is None and o["under"]["seed"] == [])
ok("any loss today means no clean sheet (a loss seen earlier counts too)", o["loss"]["fire"] is None and o["lossBefore"]["fire"] is None)
ok("already at three wins when last seen is not a new step", o["prevClean"]["fire"] is None)
ok("bad or missing input is silent and never throws", all(x["fire"] is None for x in o["badday"]), o.get("badday"))
ok("the memory keeps only the last few days", o["keep"] == ["2026-12-02", "2026-12-03", "2026-12-06"] and o["k"] == [3, 3], o.get("keep"))
js, man = rd("clean.js"), json.load(open(os.path.join(SPA, "MANIFEST.json")))
code = re.sub(r"/\*.*?\*/", "", js, flags=re.S)
ok("js: no money, network or haptics (no toFixed, no dollar text, no fetch, no request wrapper)",
   "toFixed" not in code and "'$'" not in code and "fetch(" not in code and "api(" not in code and "hap(" not in code)
ok("js: storage in try/catch, only keys (days), no profit stored", "try{return localStorage.getItem" in code and "try{localStorage.setItem" in code and "pl" not in re.findall(r"lset\([^;]*\)", code)[0])
ok("js: motion gated on Motion.ok(), reduced motion and claim; transform only", "Motion.ok()" in code and "reduceNow()" in code and "Motion.claim(" in code and "box-shadow" not in code)
ok("manifest: clean.js right after streak.js, before delight.js and boot.js",
   man["js"].index("clean.js") == man["js"].index("streak.js") + 1 and man["js"][-2:] == ["delight.js", "boot.js"], man["js"][-6:])
