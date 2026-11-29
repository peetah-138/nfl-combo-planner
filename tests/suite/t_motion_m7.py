# CHECK: group=engine
"""Motion M7 (watcher/spa/motion7.js, motion7.css): exact-value tests of the pure logic behind the Live tab and Your Combos motion:
the animate-or-snap gate, the consecutive-picture rule, the list slide plan, how a combo left the list (win, loss, cashed), leg tone
(a loss is dim, never alarm), the worth-now change chip, the win dots, the updating-bar timing; plus static checks on the css,
manifest and the files M7 must not touch. Display only: no money path is touched."""
import os, json, subprocess, re
HERE = os.path.abspath("wtest")
ok = lambda n, c, info=None: print(("PASS " if c else "FAIL ") + n + ("" if c or info is None else f"  ({info})"))
JS = os.path.join(HERE, "spa", "motion7.js")
prog = r"""
const M=require(process.argv[1]),o={};
o.gate=[M.gate({}),M.gate({reduce:1}),M.gate({hidden:1}),M.gate({live:1,stale:1}),M.gate({stale:1}),M.gate({live:1})];
o.snap=[M.snapOk(1000,2000,false),M.snapOk(null,2000,false),M.snapOk(1000,2000,true),M.snapOk(1000,1000+90000,false),M.snapOk(1000,1000+90001,false),M.snapOk(5000,1000,false)];
const a={},b={};
o.fetch=[M.isFetch(a,b),M.isFetch(a,a),M.isFetch(null,b),M.isFetch(a,null)];
o.ms=[M.slideMs(0),M.slideMs(100),M.slideMs(2000),M.slideMs(-100)];
o.slide=[M.slidePlan(300,200,0),M.slidePlan(200,201,0),M.slidePlan(null,5,0),M.slidePlan(100,300,1040),M.slidePlan(10,5,-3)];
o.fr=M.slideFrames(100);
o.exit=[M.exitKind('pending','won'),M.exitKind('pending','lost'),M.exitKind('pending','cashed'),M.exitKind('pending','pending'),M.exitKind('won','won'),M.exitKind(undefined,'won'),M.exitKind('pending','x')];
o.hold=[M.holdFor('win'),M.holdFor('loss'),M.holdFor('cash'),M.holdFor('leave'),M.holdFor('zzz')];
const L=(cls,res)=>({cls,res:res||''});
o.tone=[M.legTone(L('live'),L('done','yes')),M.legTone(L('live'),L('done','no')),M.legTone(L('live'),L('up')),M.legTone(L('up'),L('down')),
 M.legTone(L('up'),L('up')),M.legTone(L('done','yes'),L('done','yes')),M.legTone(L('done','yes'),L('up')),M.legTone(null,L('up')),M.legTone(L('x'),L('up'))];
o.chip=[M.chipPlan(10,10.5),M.chipPlan(10,9),M.chipPlan(10,10.05),M.chipPlan(100,100.5),M.chipPlan(null,3),M.chipPlan(10,'x'),M.chipPlan(1000,2234.5)];
o.dots=[M.dotPlan(0).length,M.dotPlan(3).length,M.dotPlan(99).length,M.dotPlan(6).map(p=>p.delay)];
o.bar=[M.barShow(699,false),M.barShow(700,false),M.barShow(5000,true),M.barShow(null,false)];
const nums={'h:kalshi':1,'o:t1':2,'x:other':3,'p:q':4};
const kept=M.snapNums(nums,true).length;
const dropped=M.snapNums(nums,false).sort();
o.snapnums=[kept,dropped,Object.keys(nums)];
o.stag=[M.stagDelay(0),M.stagDelay(5),M.stagDelay(6),M.stagDelay(-1)];
console.log(JSON.stringify(o));
"""
r = subprocess.run(["node", "-e", prog, JS], capture_output=True, text=True)
ok("motion7.js loads under node and runs", r.returncode == 0, r.stderr[-300:])
o = json.loads(r.stdout) if r.returncode == 0 else {}
ok("gate: reduce or hidden snaps; live cues also need fresh data", o.get("gate") == [True, False, False, False, True, True], o.get("gate"))
ok("consecutive pictures: known, not stale, within 90 s, clock forward", o.get("snap") == [True, False, False, True, False, False], o.get("snap"))
ok("a list move needs a new picture, not a repaint of the same one", o.get("fetch") == [True, False, False, False], o.get("fetch"))
ok("slide time 200-460 ms, grows with distance", o.get("ms") == [200, 230, 460, 230], o.get("ms"))
ok("slide plan: only a real move (2 px+), carries the hold as a delay",
   o.get("slide") == [{"dy": 100, "ms": 230, "delay": 0}, None, None, {"dy": -200, "ms": 260, "delay": 1040}, {"dy": 5, "ms": 202, "delay": 0}], o.get("slide"))
ok("slide frames are a translateY only", o.get("fr") == [{"transform": "translateY(100px)"}, {"transform": "none"}], o.get("fr"))
ok("how a combo left Riding: win, loss, cashed, else none", o.get("exit") == ["win", "loss", "cash", None, None, None, None], o.get("exit"))
ok("hold before the fade: win longest, a loss shorter, none for a plain leave", o.get("hold") == [1040, 650, 450, 0, 0], o.get("hold"))
ok("leg tone: hit, miss, lead, trail; nothing else",
   o.get("tone") == ["hit", "miss", "lead", "trail", "", "", "", "", ""], o.get("tone"))
ok("change chip: gain green, drop calm (no red), tiny moves nothing",
   o.get("chip") == [{"tone": "up", "text": "+$0.50"}, {"tone": "calm", "text": "−$1.00"}, None, None, None, None, {"tone": "up", "text": "+$1,234.50"}], o.get("chip"))
ok("win dots: at most 6, 40 ms apart; none for zero", o.get("dots") == [0, 3, 6, [0, 40, 80, 120, 160, 200]], o.get("dots"))
ok("updating bar: only after 700 ms and never with the network down", o.get("bar") == [False, True, False, False], o.get("bar"))
ok("a gap drops the Live number memory (no roll across a gap); a good picture keeps it",
   o.get("snapnums") == [0, ["h:kalshi", "o:t1", "p:q"], ["x:other"]], o.get("snapnums"))
ok("stagger: first six, 30 ms apart", o.get("stag") == [0, 150, None, None], o.get("stag"))
src = open(JS).read()
ok("hooks are guarded: before and after never throw out of renderLive", "try{pre=before();}catch(e){}" in src and "try{after(pre);}catch(e){}" in src)
ok("never wraps or calls api, fetches nothing, no press.js or money words",
   not re.search(r"press\.js|\bapi\s*=[^=]|\bapi\(|(?<![A-Za-z])fetch\(|XMLHttpRequest|/app/api|sell\(|hedge|buy\(", src, re.I))
css = open(os.path.join(HERE, "spa", "motion7.css")).read()
bad = [k for k in re.findall(r"@keyframes[^\n]*", css) if re.search(r"\b(width|height|left|top|right|bottom|margin|padding|background-position)\s*:", k)]
ok("keyframes animate transform and opacity (and a grey filter on a loss) only", not bad, bad)
ok("css: reduced-motion block and the hidden-page pause", "prefers-reduced-motion:reduce" in css and "html.m7hide" in css)
ok("css uses the tokens", all(t in css for t in ("var(--dur-3)", "var(--spring)", "var(--elev-1)", "var(--pos)")))
ok("a loss is sober: no green in the loss rule or its keyframes",
   "--pos" not in css.split(".m7g.loss{")[1].split("}")[0] and "--pos" not in css.split("@keyframes m7loss")[1].split("\n")[0])
man = json.load(open(os.path.join(HERE, "spa", "MANIFEST.json")))
ok("manifest: motion7 right after motion6 (css and js), js before boot",
   man["css"].index("motion7.css") == man["css"].index("motion6.css") + 1 and man["js"].index("motion7.js") == man["js"].index("motion6.js") + 1 and man["js"].index("motion7.js") < man["js"].index("boot.js"))
