# CHECK: group=engine
"""Motion rules (round 3, package 0; generalises t_motion_m4's keyframe check to every css file). Static: reads watcher/spa only.
 - @keyframes in ANY css file animate no layout property and no background-position (transform and opacity only);
 - every infinite animation is one of the known, gated loops (a new loop needs a deliberate edit here);
 - the shared pieces exist: tokens at the top of app.css, the one reduced-motion block + the data-motion=off kill switch + the shared
   hidden-tab pause in motion_base.css, and the Motion helpers in common.js (exact values under node);
 - a css file for the new packages that declares motion carries its own reduced-motion block;
 - every file in the spa folder is in MANIFEST.json (and every listed file exists); no new backdrop-filter.
Display only: nothing here touches a money path."""
import json, os, re, subprocess

HERE = os.path.abspath("wtest")
SPA = os.path.join(HERE, "spa")
ok = lambda n, c, info=None: print(("PASS " if c else "FAIL ") + n + ("" if c or info is None else f"  ({info})"))
m = json.load(open(os.path.join(SPA, "MANIFEST.json")))
rd = lambda n: open(os.path.join(SPA, n), encoding="utf-8").read()
nocomment = lambda s: re.sub(r"/\*.*?\*/", "", s, flags=re.S)


def keyframes(css):
    """[(name, body)] with nested braces handled."""
    out, css = [], nocomment(css)
    for mm in re.finditer(r"@(?:-webkit-)?keyframes\s+([\w-]+)\s*\{", css):
        i, d = mm.end(), 1
        while i < len(css) and d:
            d += {"{": 1, "}": -1}.get(css[i], 0)
            i += 1
        out.append((mm.group(1), css[mm.end():i - 1]))
    return out


BANNED = r"(?:min-|max-)?(?:width|height)|top|left|right|bottom|inset|margin(?:-[a-z]+)?|padding(?:-[a-z]+)?|border(?:-[a-z]+)?-width|font-size|line-height|gap|flex(?:-[a-z]+)?|background-position(?:-[xy])?|grid-template-[a-z]+"
bad, nk, bgpos = [], 0, []
for f in m["css"]:
    for name, body in keyframes(rd(f)):
        nk += 1
        hit = re.findall(r"(?<![-\w])(" + BANNED + r")\s*:", body)
        if hit:
            bad.append((f, name, sorted(set(hit))))
ok("keyframes in every css file animate no layout property and no background-position", not bad and nk > 40, bad)
ok("no css file animates a background (background-position is gone everywhere)", not any("background-position" in nocomment(rd(f)) for f in m["css"]),
   [f for f in m["css"] if "background-position" in nocomment(rd(f))])

# every infinite animation must be a known loop. Names are the keyframes used; a new one fails until it is gated and listed here.
LOOPS = {"floaty", "sp", "pulse2", "lvring", "lvsheen", "fxdot", "fxnudge", "fxrzg", "fxezg", "m6sweep", "m6sweepin", "m4halo", "m7sweep", "flick", "glow", "ring2", "malive", "fxchev", "fxchevr", "fxfd", "scnshim", "scnshimb", "scnpulse", "scnzone", "scnclu", "gcpulse"}
found, unknown = set(), []
for f in m["css"]:
    for mm in re.finditer(r"animation(?:-name)?\s*:([^;}]*)", nocomment(rd(f))):
        v = mm.group(1)
        if "infinite" not in v:
            continue
        names = [t for t in re.findall(r"[A-Za-z_][\w-]*", v) if t not in ("infinite", "linear", "ease", "ease-in-out", "ease-in", "ease-out", "var", "both", "none", "forwards", "backwards", "alternate", "reverse", "normal", "paused", "running", "cubic-bezier", "calc", "s", "ms", "ease")]
        found.update(names)
        if not any(n in LOOPS for n in names):
            unknown.append((f, v.strip()[:60]))
ok("every infinite animation is a known loop (dots, spinner, sweeps, flame, halo, field strip)", not unknown and len(found & LOOPS) >= 10, unknown or sorted(LOOPS - found))

base = nocomment(rd("motion_base.css"))
ok("one shared hidden-tab pause: html.mhide pauses every animation", re.search(r"html\.mhide \*[^{]*\{animation-play-state:paused!important\}", base) is not None)
ok("one reduced-motion block turns every animation and transition off", re.search(r"@media \(prefers-reduced-motion:reduce\)\{\s*\*,\*::before,\*::after\{animation:none!important;transition:none!important", base) is not None)
ok("the kill switch :root[data-motion=off] does the same", re.search(r":root\[data-motion=off\] \*,[^{]*\{animation:none!important;transition:none!important", base) is not None)
ok("loops that imply live data stop when the feed is stale", "main.lvstale .sdot" in base and "main.m3stale" in base)
ok("the old shimmers now sweep by transform", all(k in base for k in (".bsk::after", ".gsk i::after", ".lrow.wait::after", "m6sweep")))
for old in ("@keyframes sk", "@keyframes lshim", "@keyframes p3work"):
    ok("%s (a background-position shimmer) is gone" % old, not any(old in rd(f) for f in m["css"]))
ok("duplicate rules are gone: .fl-up lives only in motion5.css, --out only in app.css",
   sum(rd(f).count(".fl-up{") for f in m["css"]) == 1 and sum(len(re.findall(r"--out:", rd(f))) for f in m["css"]) == 1)

app = rd("app.css")
ok("tokens: durations 120 / 200 / 320 ms, the celebrate tier 600 / 1000 / 1400 ms, and the easings, once, at the top of app.css",
   all(t in app.split("*{box-sizing")[0] for t in ("--dur-1:.12s", "--dur-2:.2s", "--dur-3:.32s", "--dur-c1:.6s", "--dur-c2:1s", "--dur-c3:1.4s", "--ease:", "--out:", "--in:", "--spring:", "--stag:30ms")))
ok("no second definition of --dur-N or --spring/--ease anywhere", all(sum(len(re.findall(re.escape(t) + r"\s*:", rd(f))) for f in m["css"]) == 1 for t in ("--dur-1", "--dur-2", "--dur-3", "--ease", "--spring")))
ok("no new backdrop-filter on scrolling content (the nine existing uses at most)", sum(len(re.findall("backdrop-filter", rd(f))) for f in m["css"]) <= 18)

# reduced motion per file for the new packages' css: a file that declares motion carries its own block
pk = [f for f in m["css"] if f in ("motion8.css", "motion_build.css", "motion_live.css", "motion_results.css")]
ok("the four package css stubs are listed after motion_base.css", len(pk) == 4 and all(m["css"].index(f) > m["css"].index("motion_base.css") for f in pk))
ok("every new-package css that declares motion has its own reduced-motion block",
   all(("@keyframes" not in rd(f) and "animation" not in rd(f)) or "prefers-reduced-motion" in rd(f) for f in pk))
js_pk = ["motion8.js", "motion_build.js", "motion_live.js", "motion_results.js"]
ok("the four package js stubs are listed (before boot.js)", all(f in m["js"] and m["js"].index(f) < m["js"].index("boot.js") for f in js_pk))

# every file on disk is in the manifest and every listed file is on disk
listed = [m["shell"], *m["css"], *m["js"], m["login"]]
disk = sorted(n for n in os.listdir(SPA) if n != "MANIFEST.json")
ok("every file in watcher/spa is in MANIFEST.json (nothing listed twice or missing)", sorted(listed) == disk and len(set(listed)) == len(listed), sorted(set(disk) ^ set(listed)))

# the Motion helpers, exact values under node
cj = rd("common.js")
a = cj.index("const Motion=(()=>{")
b = cj.index("})();", a) + 5
src = cj[a:b]
ok("common.js defines the Motion helpers (ok, flip, count, pop) and the one shared class", all(k in src for k in ("ok,", "flip", "count", "pop", "'mhide'")))
prog = r"""
const src=process.argv[1],o={};
function make(w){const cls={};const rootEl={dataset:{motion:w.off?'off':undefined},classList:{toggle(k,v){cls[k]=!!v;}}};
 const doc={hidden:!!w.hidden,documentElement:rootEl,addEventListener(){}},win={matchMedia:q=>({matches:false})};
 const el=()=>({textContent:'',dataset:{},style:{setProperty(){},removeProperty(){}},classList:{add(){},remove(){}},removeAttribute(){},isConnected:true});
 const f=new Function('window','document','location','localStorage','matchMedia','getComputedStyle','performance','requestAnimationFrame','setTimeout','clearTimeout',src+';return Motion;');
 const M=f(win,doc,{search:''},{getItem(){return null;}},q=>({matches:!!w.reduce}),()=>({color:'red'}),{now:()=>0},()=>0,()=>0,()=>0);
 return {M,cls,el,win};}
let t=make({});o.ok=[t.M.ok(),t.M.ok({live:true,stale:true}),t.M.ok({live:true,stale:false}),t.M.ok({stale:true})];
t=make({reduce:true});o.reduce=[t.M.ok(),t.M.reduced()];
t=make({off:true});o.off=[t.M.ok(),t.M.reduced(),t.win.matchMedia('(prefers-reduced-motion: reduce)').matches,t.win.matchMedia('(min-width:1px)').matches];
t=make({hidden:true});o.hid=[t.M.ok(),t.cls.mhide,t.cls.m4hide,t.cls.m6hide];
t=make({});o.vis=[t.cls.mhide,t.cls.m7hide];
t=make({off:true});let e=t.el();o.cnt=[t.M.count(e,1234,{from:1000,fmt:v=>'$'+Math.round(v)}),e.textContent,e.dataset.v];
t=make({});e=t.el();o.first=[t.M.count(e,50),e.textContent,t.M.count(e,50,{from:50}),t.M.count(e,7,{from:NaN})];
function rec(){const added=[];const e=t.el();e.classList={add(k){added.push(k);},remove(){}};e.added=added;return e;}
t=make({});e=rec();o.money=[t.M.count(e,1234.5,{from:1000,fmt:v=>'$'+v.toFixed(2)}),e.textContent,e.added.length,t.M.count(e,1234.5,{from:1000,fmt:v=>'-\u2212$'+Math.round(v)}),e.added.length];
t=make({});e=rec();o.nonmoney=[t.M.count(e,80,{from:50,fmt:v=>Math.round(v)+'%'}),e.textContent,e.added.length];
t=make({off:true});o.pop=t.M.pop(t.el());
o.at=[0,.5,1,2,-1].map(x=>t.M.countAt(0,100,x));o.D=[t.M.D.d1,t.M.D.d2,t.M.D.d3,t.M.D.c1,t.M.D.c3,t.M.D.countMax];
let ran=0;o.flip=[t.M.flip([],()=>{ran++;}),ran];
console.log(JSON.stringify(o));
"""
r = subprocess.run(["node", "-e", prog, src], capture_output=True, text=True)
ok("Motion helpers load under node", r.returncode == 0, r.stderr[-300:])
o = json.loads(r.stdout) if r.returncode == 0 else {}
ok("Motion.ok: yes when visible and fresh; no when live and stale; stale only matters for live motion", o.get("ok") == [True, False, True, True], o.get("ok"))
ok("Motion.ok honours prefers-reduced-motion", o.get("reduce") == [False, True], o.get("reduce"))
ok("data-motion=off: no motion, and matchMedia says 'reduced' for old code (other queries untouched)", o.get("off") == [False, True, True, False], o.get("off"))
ok("hidden tab: no motion, and html.mhide plus the older m4hide / m6hide are set; visible clears them", o.get("hid") == [False, True, True, True] and o.get("vis") == [False, False], (o.get("hid"), o.get("vis")))
ok("Motion.count puts the TRUE value in the text and data-v at once, even with motion off", o.get("cnt") == [False, "$1234", "1234"], o.get("cnt"))
ok("Motion.count never plays on first sight (no real previous value) or when nothing changed", o.get("first") == [False, "50", False, False], o.get("first"))
ok("Motion.count never counts text with a dollar sign: exact text, no count overlay (synthetic values)", o.get("money") == [False, "$1234.50", 0, False, 0], o.get("money"))
ok("Motion.count still counts a non-money value such as a percent", o.get("nonmoney") == [True, "80%", 1], o.get("nonmoney"))
ok("Motion.pop does nothing with motion off", o.get("pop") is False)
ok("the count curve is ease-out, exact at both ends, clamped", o.get("at") == [0, 87.5, 100, 100, 0], o.get("at"))
ok("JS duration tokens match the css tokens; the count roll is capped at 600 ms", o.get("D") == [120, 200, 320, 600, 1400, 600], o.get("D"))
ok("Motion.flip with nothing to move still runs the change", o.get("flip") == [False, 1], o.get("flip"))
ok("common.js Motion never fetches or touches a money path", not any(w in src for w in ("fetch(", "XMLHttpRequest", "api(", "kalshi", "place", "buy(")))

# the test harness default: contexts are calm unless a test opts in
pw = open("pwcalm.py").read()
ok("page tests default to reduced motion + data-motion=off (pwcalm), and a test can opt back in", "reduced_motion" in pw and "data-motion" in pw.replace("dataset.motion", "data-motion") and "no-preference" in pw)
ok("upwait (every page test) imports it", "import pwcalm" in open("upwait.py").read())

# release-159 delight fixes (static)
_css = {f: rd(f) for f in m["css"]}
ok("a live price that gets the soft wash (.mlf) does not also run the fl-up/fl-down colour flash",
   re.search(r"\.mlf\.fl-up,\.mlf\.fl-down\{animation:none\}", _css["motion_live.css"]) is not None)
ok("the game sheet chart has one entrance: the clip-path draw skips the open game sheet (m3chart owns it)",
   "S.gameOpen&&cb.closest('#sheet')" in rd("motion_results.js") and ".m3chart{animation:m3in" in _css["motion3.css"])
_fa = _css["fullauto.css"]
ok("Full auto heading dot keeps its space when off (opacity, never display:none), so the heading does not shift",
   "[data-fa=off] h3::before{opacity:0}" in _fa and "[data-fa=off] h3::before{display:none}" not in _fa)
ok("one tab-slide definition: app.css has no swl/swr, motion8.css owns m8l/m8r",
   "@keyframes swl" not in _css["app.css"] and "@keyframes swr" not in _css["app.css"] and not re.search(r"main\.sw-l\{animation", _css["app.css"])
   and "main.sw-l{animation:m8l" in _css["motion8.css"] and not any(re.search(r"\bswl\b|\bswr\b", rd(f)) for f in m["js"]))
ok("the Bought lock-in finds the card by a real hook (data-bought), not a style guess",
   "ccard[data-bought]" in rd("motion_build.js") and 'data-bought="1"' in rd("build.js") and '[style*="opacity"]' not in rd("motion_build.js"))
