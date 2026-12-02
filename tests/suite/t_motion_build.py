# CHECK: group=engine
"""Motion round 3, package 2 (Build and approve): exact values of the pure logic under node, plus static rules for the css and the
script's wiring. Display only: nothing here touches a money path; the script never wraps buy, approve or add, only renderBuild, go,
okSheet and closeModal, and calls the original first."""
import json, os, re, subprocess

HERE = os.path.abspath("wtest")
SPA = os.path.join(HERE, "spa")
JS = os.path.join(SPA, "motion_build.js")
ok = lambda n, c, info=None: print(("PASS " if c else "FAIL ") + n + ("" if c or info is None else f"  ({info})"))
rd = lambda n: open(os.path.join(SPA, n), encoding="utf-8").read()
js, css = rd("motion_build.js"), rd("motion_build.css")

prog = r"""
const M=require(process.argv[1]);const o={};
o.key=[M.keyOf('p','12'),M.keyOf('c',0),M.keyOf('h',null),M.keyOf('h','')];
o.shift=[M.shiftOf(100,160),M.shiftOf(160,100),M.shiftOf(100,101),M.shiftOf(100,100.4),M.shiftOf(0,5000,800),M.shiftOf(0,1100,800),M.shiftOf(null,5),M.shiftOf('x',5)];
o.ms=[M.moveMs(0),M.moveMs(10),M.moveMs(200),M.moveMs(-200),M.moveMs(5000),M.moveMs('a')];
o.stag=[0,1,5,6,7,-1].map(M.enterDelay);
o.diff=[M.diff(null,['a','b']),M.diff(['a','b','c'],['b','c','d'])];
o.chips=[M.newChips(null,['a#1']),M.newChips(['a#1'],['a#1','b#1']),M.newChips([],'abcdefghij'.split('').map(x=>x+'#1'))];
o.tag=[M.tagChanged('Buying now','Bought'),M.tagChanged('','Bought'),M.tagChanged('Bought','Bought'),M.tagChanged(null,null),M.tagChanged('Bought',' Bought ')];
o.lock=[M.lockKind('Approved'),M.lockKind('Added'),M.lockKind('Bought'),M.lockKind('bought'),M.lockKind('Approved',true),M.lockKind('Sold'),M.lockKind(null)];
o.live=[M.lockLive({kind:'panel',t:1000},2000),M.lockLive({kind:'panel',t:1000},1000+300000),M.lockLive(null,5),M.lockLive({kind:'',t:1},2),M.lockLive({kind:'card',t:5000},1000)];
o.ghost=[M.ghostable(100,50,800),M.ghostable(-60,50,800),M.ghostable(900,50,800),M.ghostable(10,0,800),M.ghostable(null,5,800)];
o.scene=[M.sceneOf({view:'build',lg:'nfl',pview:'a'}),M.sceneOf(null)];
o.consts=[M.MAX,M.STAG,M.GHOSTS];
console.log(JSON.stringify(o));
"""
r = subprocess.run(["node", "-e", prog, JS], capture_output=True, text=True)
ok("node loads the module without a document", r.returncode == 0, r.stderr[-300:])
try:
    o = json.loads(r.stdout.strip().splitlines()[-1])
except Exception as e:  # noqa
    o = {}
    ok("node output parses", False, str(e))
if o:
    ok("keyOf: kind:id, none without an id", o["key"] == ["p:12", "c:0", None, None], o["key"])
    ok("shiftOf: old minus new, whole px, ignores under 2px and moves over 1.5 screens, bad input is 0",
       o["shift"] == [-60, 60, 0, 0, 0, -1100, 0, 0], o["shift"])
    ok("moveMs is 180..360 and grows with distance", o["ms"] == [180, 180, 220, 220, 360, 180], o["ms"])
    ok("enterDelay: 0,30..150 for the first six, then none", o["stag"] == [0, 30, 150, None, None, None], o["stag"])
    ok("diff: first paint has nothing new; later enter/leave exact",
       o["diff"][0] == {"enter": [], "leave": []} and o["diff"][1] == {"enter": ["d"], "leave": ["a"]}, o["diff"])
    ok("newChips: none on first paint, only the new ones, at most six",
       o["chips"][0] == [] and o["chips"][1] == ["b#1"] and len(o["chips"][2]) == 6, o["chips"])
    ok("tagChanged only from a real tag to a different one", o["tag"] == [True, False, False, False, False], o["tag"])
    ok("lockKind: Approved/Added panel, Bought card, failure or other none",
       o["lock"] == ["panel", "panel", "card", "card", None, None, None], o["lock"])
    ok("lockLive: armed and under five minutes", o["live"] == [True, False, False, False, False], o["live"])
    ok("ghostable: on-screen, real height, finite", o["ghost"] == [True, False, False, False, False], o["ghost"])
    ok("sceneOf joins view, league, tab", o["scene"] == ["build|nfl|a", "||"], o["scene"])
    ok("constants: six staggered, 30ms apart, four ghosts", o["consts"] == [6, 30, 4], o["consts"])

# ---- static wiring ------------------------------------------------------------------------------------------------------------
man = json.load(open(os.path.join(SPA, "MANIFEST.json")))
j, c = man["js"], man["css"]
ok("manifest: motion_build.js after motion8.js and before motion_live.js, delight.js and boot.js",
   j.index("motion8.js") < j.index("motion_build.js") < j.index("motion_live.js") and j.index("motion_build.js") < j.index("boot.js"))
ok("manifest: motion_build.css after motion_base.css", c.index("motion_base.css") < c.index("motion_build.css"))
nocom = lambda s: re.sub(r"/\*.*?\*/", "", s, flags=re.S)
code = nocom(js)
ok("css has no @keyframes and no infinite animation (Web Animations only)", "@keyframes" not in css and "infinite" not in css)
ok("css hides ring and ghost under reduced motion, data-motion=off and a hidden tab",
   re.search(r"prefers-reduced-motion:reduce\)\{[^}]*mbl-ring[^}]*display:none", css) is not None
   and "data-motion=off] .mbl-ring" in css and "mhide .mbl-ring" in css)
ok("every effect is gated by Motion.ok (live, stale aware)", "Motion.ok({live:true,stale:down()})" in code)
ok("only transform and opacity are animated", not re.search(r"\{(?:[^{}]*)\b(?:width|height|top|left|margin|padding)\s*:[^{}]*\}\s*,\s*\{[^{}]*\}\s*\]", code))
ok("never wraps or calls an order path", not re.search(r"\b(panelApprove|panelAdd|buy|api|post|fetch)\s*=\s*function", code)
   and not re.search(r"\bfetch\(|XMLHttpRequest|\.then\(", code))
ok("wraps call the original first and swallow errors", len(re.findall(r"o\.apply\(this,arguments\)", code)) >= 4 and "catch(e)" in code)
ok("lock-in waits for the sheet to close, never delays it (no setTimeout before the original)", "requestAnimationFrame" in code)
ok("ghost is aria-hidden, inert and removed by timeout", "aria-hidden" in code and "inert" in code and "setTimeout(gone" in code)
ok("no storage and no new loop", "localStorage" not in code and "setInterval" not in code and "requestAnimationFrame(function loop" not in code)
