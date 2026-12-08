# CHECK: group=engine
"""Spectacular pass (issue 172, watcher/spa/spectacular.js and .css): exact-value tests of the pure logic under node (segment plan, bucketing,
what to animate, tick delays, score change) plus static checks (no dollar amount, no network, gated on Motion.ok, claims, transform and opacity
only, reduced-motion and kill-switch blocks, manifest order, vector icon). Display only: nothing here touches a price, bet, cap or setting."""
import os, json, re, subprocess
HERE = os.path.abspath("wtest")
ok = lambda n, c, info=None: print(("PASS " if c else "FAIL ") + n + ("" if c or info is None else f"  ({info})"))
SPA = os.path.join(HERE, "spa")
rd = lambda n: open(os.path.join(SPA, n), encoding="utf-8").read()
prog = r"""
const C=require(process.argv[1]),o={};
const L=(...s)=>s.map(x=>x==='w'?{res:'yes'}:x==='l'?{res:'no'}:x==='v'?{state:'live'}:{});
o.two=C.segPlan(L('w','i'));o.three=C.segPlan(L('w','l','v'));o.none=[C.segPlan(null),C.segPlan(undefined),C.segPlan([])];
o.big=C.segPlan(Array.from({length:48},(_,i)=>i<2?{res:'yes'}:{}));
o.bigLost=C.segPlan(Array.from({length:30},(_,i)=>i===0?{res:'no'}:{res:'yes'}));
o.n24=C.segPlan(Array.from({length:24},()=>({}))).length;o.n30=C.segPlan(Array.from({length:30},()=>({}))).length;
o.first=C.diffPlan(undefined,['idle','idle','idle']);o.same=C.diffPlan(['idle','idle','idle'],['idle','idle','idle']);
o.hit=C.diffPlan(['won','idle','idle'],['won','won','idle']);o.resize=C.diffPlan(['idle','idle','idle'],['idle','idle','idle','idle']);
o.empty=C.diffPlan(undefined,[]);
o.delays=[C.tickDelays(3),C.tickDelays(99).length,C.tickDelays(-1),C.tickDelays('x')];
o.sc=[C.scoreOf('Chiefs 27–24 Q3'),C.scoreOf('no score'),C.scoreOf(null)];
o.chg=[C.scoreChanged('10–7','14–7'),C.scoreChanged('10–7','10–7'),C.scoreChanged(null,'10–7'),C.scoreChanged('10–7','Final'),C.scoreChanged('Chiefs','10–7')];
o.k=[C.MAX_SEG,C.MIN_LEGS,C.STAG_MS,C.MAX_PULSE];
console.log(JSON.stringify(o));
"""
r = subprocess.run(["node", "-e", prog, os.path.join(SPA, "spectacular.js")], capture_output=True, text=True)
ok("spectacular.js loads under node and runs", r.returncode == 0, r.stderr[-300:])
o = json.loads(r.stdout) if r.returncode == 0 else {}
js = rd("spectacular.js"); css = rd("spectacular.css")
ok("two legs get no strip; three legs get one segment each in the right states", o.get("two") == [] and o.get("three") == ["won", "lost", "live"])
ok("nothing or junk gives no strip", o.get("none") == [[], [], []])
ok("a bigger slate is bucketed to 24 segments; a bucket is won only when all won, lost if any lost", o.get("n24") == 24 and o.get("n30") == 24
   and o.get("bigLost", [""])[0] == "lost" and o.get("bigLost", ["", ""])[1] == "won" and o.get("big", [""])[0] == "won" and o.get("big", ["", "", ""])[5] == "idle")
ok("first sight ticks in, an unchanged strip does nothing, a landed leg springs, a resized strip does not",
   o.get("first") == {"reveal": True, "hits": []} and o.get("same") == {"reveal": False, "hits": []} and o.get("hit") == {"reveal": False, "hits": [1]}
   and o.get("resize") == {"reveal": False, "hits": []} and o.get("empty") == {"reveal": False, "hits": []})
ok("tick delays are 28 ms apart and capped at 24", o.get("delays") == [[0, 28, 56], 24, [], []] and o.get("k") == [24, 3, 28, 6])
ok("score text is read exactly; only a real change between two scores counts",
   o.get("sc") == ["27–24", "", ""] and o.get("chg") == [True, False, False, False, False])
ok("no dollar sign, no network call, no storage in the script", "$" not in re.sub(r"\$&", "", js.replace("${", "")) and not re.search(r"fetch\(|XMLHttpRequest|localStorage|lset\(|api\(", js))
ok("both effects gated on Motion.ok with live and stale, pulses claimed, wrapper swallows errors",
   "Motion.ok({live:true,stale:stale()})" in js and "Motion.claim(e,'spx'" in js and re.search(r"try\{dress\(\);\}catch\(e\)\{\}", js) is not None)
ok("strip is inert and hidden from screen readers; no number is written", "aria-hidden" in css or "aria-hidden" in js and "textContent" not in js.split("function strip")[1].split("function dress")[0])
kfs = re.findall(r"@keyframes\s+(spx\w+)\{(.*?)\}\s*(?=@|\n|$)", css, re.S)
props = set(re.findall(r"([a-z-]+)\s*:", " ".join(re.sub(r"\d+%|from|to", "", b) for _, b in re.findall(r"@keyframes\s+(spx\w+)\{(.*)", css))))
body = "".join(re.findall(r"@keyframes spx\w+\{((?:[^{}]|\{[^{}]*\})*)\}", css))
used = set(re.findall(r"([a-z-]+):", re.sub(r"\{[^}]*\}", lambda m: m.group(0), body)))
ok("every spectacular keyframe animates transform and opacity only", len(re.findall(r"@keyframes spx", css)) == 6 and used <= {"transform", "opacity"}, used)
ok("no infinite animation", "infinite" not in css)
ok("reduced motion, the kill switch and a hidden tab each have a block", "prefers-reduced-motion:reduce" in css and "[data-motion=off]" in css and "html.mhide" in css)
ok("hover lift only on a mouse", "(hover:hover) and (pointer:fine)" in css and "translate:0 -2px" in css)
ok("sold halo and rings skip a loss and a flat close", ":not(.okloss):not(.okflat)" in css)
m = json.load(open(os.path.join(SPA, "MANIFEST.json")))
ok("manifest lists both new files before delight", m["css"].index("spectacular.css") < m["css"].index("delight.css") and m["js"].index("spectacular.js") < m["js"].index("delight.js"))
w = open(os.path.join(HERE, "combo_watcher.py"), encoding="utf-8").read(); idx = rd("index.html")
ok("a vector app icon is served, listed in the manifest (png kept) and linked", 'u.path == "/icon.svg"' in w and '"/icon.svg", "sizes": "any"' in w and '"/icon.png", "sizes": "180x180"' in w
   and 'rel="icon" type="image/svg+xml" href="/icon.svg"' in idx)
ok("a row with the strip hides the title dots (one picture of leg progress)", ".trow:has(>.spx-prog) .sweat{display:none}" in css)
ok("hover lift also shows on keyboard focus", ".gt:focus-visible" in css and ".card[onclick]:focus-visible" in css)
hv = css[css.index("@media (hover:hover)"):]; hv = hv[:hv.index("\n}\n")]
ok("(#173) the keyboard focus lift sits outside the hover query", ".gt:focus-visible" not in hv and ".gt:focus-visible,.card[onclick]:focus-visible" in css)
jsrc = open(os.path.join(SPA, "spectacular.js"), encoding="utf-8").read()
ok("(#173) the tick-in plays for at most 6 combos a paint", "MAX_REVEAL=6" in jsrc and "revealed>=MAX_REVEAL" in jsrc)
ok("a redrawn strip resumes (negative delay from elapsed time), glow and pulse stay small",
   "--e" in js and "var(--e,0ms)" in css and "scale(1.12)" in css and "scale(1.2,1.8)" in css)
ok("the Sold/Bought check mark shows under reduced motion and the no-motion modes",
   re.search(r"prefers-reduced-motion:reduce\)\{\.okcard circle,\.okcard path\{stroke-dashoffset:0\}", css) is not None and "html.nomo .okcard circle" in css and "[data-motion=off] .okcard path{stroke-dashoffset:0}" in css)
