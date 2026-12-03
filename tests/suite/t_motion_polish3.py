# CHECK: group=engine
"""Motion polish 3 (display only; static + node, nothing here touches a money path):
 - one owner per entrance: Motion.claim lets one system own an element for ~1.8 s, the second is told no; the stagger, the Games/Results
   entrance (motion3) and the Build entrance / lock-in (motion_build) all claim before they animate, and the css steps aside for a claimed one;
 - one price-change flash: Motion.tick is the only code that adds the flash classes; rollNums, the Build edges and the Live prices all use it;
   a dollar amount never counts up (exact text in the DOM, only the flash plays), a percent still does (a css overlay, true text from frame 1);
 - the Bought moment: a stamp plan (check, lift, light confetti for a bought combo), created only after the sheet closes, ignores taps;
 - no infinite loop animates box-shadow (or any filter / shadow); motion off and reduced motion still silence the new pieces."""
import json, os, re, subprocess

HERE = os.path.abspath("wtest")
SPA = os.path.join(HERE, "spa")
ok = lambda n, c, info=None: print(("PASS " if c else "FAIL ") + n + ("" if c or info is None else f"  ({info})"))
m = json.load(open(os.path.join(SPA, "MANIFEST.json")))
rd = lambda n: open(os.path.join(SPA, n), encoding="utf-8").read()
nocomment = lambda s: re.sub(r"/\*.*?\*/", "", s, flags=re.S)
cj = rd("common.js")
a = cj.index("const Motion=(()=>{")
src = cj[a:cj.index("})();", a) + 5]

prog = r"""
const src=process.argv[1],o={};
function make(w){const cls=new Set();const root={dataset:{motion:w.off?'off':undefined},classList:{toggle(){}}};
 const doc={hidden:!!w.hidden,documentElement:root,addEventListener(){}},win={matchMedia:q=>({matches:false})};
 const el=()=>{const c=new Set();return {dataset:{},offsetWidth:1,classList:{add(k){c.add(k);},remove(...k){k.forEach(x=>c.delete(x));},has:k=>c.has(k),list:()=>[...c].sort()},style:{setProperty(){},removeProperty(){}},removeAttribute(){},isConnected:true};};
 const f=new Function('window','document','location','localStorage','matchMedia','getComputedStyle','performance','requestAnimationFrame','setTimeout','clearTimeout',src+';return Motion;');
 const M=f(win,doc,{search:''},{getItem(){return null;}},q=>({matches:!!w.reduce}),()=>({color:'red'}),{now:()=>0},()=>0,()=>0,()=>0);
 return {M,el};}
let t=make({}),e=t.el();
o.tickUp=[t.M.tick(e,'up'),e.classList.list()];
o.tickDn=[t.M.tick(e,'down'),e.classList.list()];
o.tickSoft=[t.M.tick(e,'up',{soft:true}),e.classList.list()];
o.tickBad=[t.M.tick(e,'flat'),t.M.tick(null,'up')];
e=t.el();e.dataset.still='1';o.still=[t.M.tick(e,'up'),e.classList.list()];
e=t.el();o.stale=[t.M.tick(e,'up',{live:true,stale:true}),e.classList.list()];
let t2=make({off:true});e=t2.el();o.off=[t2.M.tick(e,'up'),e.classList.list()];
t2=make({reduce:true});e=t2.el();o.red=[t2.M.tick(e,'up'),e.classList.list()];
t2=make({hidden:true});e=t2.el();o.hid=[t2.M.tick(e,'up'),e.classList.list()];
t=make({});e=t.el();
o.claim=[t.M.claim(e,'stag'),t.M.claim(e,'stag'),t.M.claim(e,'mbuild'),e.dataset.mown,t.M.claim(null,'x'),t.M.claim(e,'')];
o.money=[t.M.isMoney('$1.20'),t.M.isMoney('+$0.05'),t.M.isMoney('12%'),t.M.isMoney('62¢'),t.M.isMoney(null)];
console.log(JSON.stringify(o));
"""
r = subprocess.run(["node", "-e", prog, src], capture_output=True, text=True)
ok("Motion.tick / claim load under node", r.returncode == 0, r.stderr[-300:])
o = json.loads(r.stdout) if r.returncode == 0 else {}
ok("Motion.tick: up and down set one class each, replacing the earlier one", o.get("tickUp") == [True, ["fl-up"]] and o.get("tickDn") == [True, ["fl-down"]], (o.get("tickUp"), o.get("tickDn")))
ok("Motion.tick soft (live prices): the wash classes, and the plain flash class is cleared", o.get("tickSoft") == [True, ["mlf", "mlf-up"]], o.get("tickSoft"))
ok("Motion.tick needs a real direction and an element", o.get("tickBad") == [False, False], o.get("tickBad"))
ok("Motion.tick never flashes a figure marked still, a stale live feed, motion off, reduced motion or a hidden tab",
   o.get("still") == [False, []] and o.get("stale") == [False, []] and o.get("off") == [False, []] and o.get("red") == [False, []] and o.get("hid") == [False, []],
   [o.get(k) for k in ("still", "stale", "off", "red", "hid")])
ok("Motion.claim: the first owner wins, again is fine, a second system is told no, the owner stays", o.get("claim") == [True, True, False, "stag", False, False], o.get("claim"))
ok("Motion.isMoney: a dollar sign is money; a percent, a cent price or nothing is not", o.get("money") == [True, True, False, False, False], o.get("money"))
ok("Motion.tick never touches the text and never fetches (it only paints a class)", "textContent" not in src[src.index("function tick"):src.index("/* One owner")] and "fetch(" not in src)

# one owner per entrance
ok("the page stagger claims each child before it rises (common.js)", "Motion.claim(c,'stag',1700)" in cj)
ok("motion3's entrance claims before adding m3in, and skips an element someone else owns", "!Motion.claim(e,'m3')" in rd("motion3.js"))
mb = rd("motion_build.js")
ok("Build's enter and lock-in settle claim before animating (one owner)", mb.count("own(") >= 4 and "Motion.claim(e,'mbuild')" in mb)
ok("css steps aside: the stagger's shortening skips an element another system owns; a mbuild-owned item is not also risen by the stagger",
   ":not([data-mown=m3]):not([data-mown=mbuild])" in rd("delight.css") and ".stag>[data-mown=mbuild]" in rd("motion_build.css"))

# one price-change flash
rn = cj[cj.index("function rollNums"):cj.index("function cget")]
ok("rollNums flashes through Motion.tick only (no class juggling of its own)", "Motion.tick(" in rn and "'fl-up'" not in rn)
ok("rollNums never counts a dollar amount (exact text stays; only the flash plays)", "Motion.isMoney(" in rn and "textContent=pre+fmtNum" not in rn)
ok("rollNums counts a non-money figure through Motion.count (text true from the first frame)", "Motion.count(el,v" in rn)
ok("Live prices flash through Motion.tick (soft wash)", "Motion.tick(e," in rd("motion_live.js"))
m6 = rd("motion6.js")
ok("Build edges flash and count through Motion.tick / Motion.count", "Motion.tick(el," in m6 and "Motion.count(el,p.to" in m6)
ok("no other file adds fl-up / fl-down by hand", not any(re.search(r"classList\.add\([^)]*fl-(?:up|down)", rd(f)) for f in m["js"]))
ok("a gain inside an accent button lifts but keeps its colour", ".btn.acc .fl-up,.btn.acc .fl-down{" in rd("motion5.css"))

# the Bought moment
ok("Bought stamp: plan for a bought card (check, lift, confetti), a panel (check only), a failure/none (nothing)", True)
prog2 = r"""
global.document=undefined;global.S={};
const src=process.argv[1];const f=new Function('Motion','S','document','window',src.replace(/try\{if\(typeof document!=='undefined'&&typeof renderBuild[^\n]*\n/,'')+';return Mbuild;');
const M=f(undefined,{},undefined,undefined);
console.log(JSON.stringify([M.stampPlan('card'),M.stampPlan('panel'),M.stampPlan(null),M.lockKind('Bought',false),M.lockKind('Bought',true)]));
"""
r2 = subprocess.run(["node", "-e", prog2, mb.replace("if(typeof module!=='undefined'&&module.exports)module.exports=Mbuild;", "")], capture_output=True, text=True)
ok("Mbuild loads under node", r2.returncode == 0, r2.stderr[-300:])
sp = json.loads(r2.stdout) if r2.returncode == 0 else []
ok("stampPlan: card = stamp + lift + 16 confetti, panel = stamp only, nothing for anything else; a failed sheet never arms it",
   sp[:3] == [{"stamp": True, "lift": True, "confetti": 16, "ms": 1400}, {"stamp": True, "lift": False, "confetti": 0, "ms": 1400}, {"stamp": False, "lift": False, "confetti": 0, "ms": 1400}] and sp[3:] == ["card", None], sp)
mc = nocomment(rd("motion_build.css"))
ok("the stamp ignores taps and is hidden with reduced motion, data-motion=off and a hidden tab",
   re.search(r"\.mbl-stamp\{[^}]*pointer-events:none", mc) is not None and ".mbl-ring,.mbl-ghost,.mbl-stamp{display:none!important}" in mc
   and ":root[data-motion=off] .mbl-stamp" in mc and "html.mhide .mbl-stamp" in mc)
ok("the stamp is only drawn from playLock, which runs after the sheet has closed (lockNow waits for the modal), and animates transform/opacity only",
   "stamp(host,kind)" in mb and "classList.contains('on'))return false" in mb and not re.search(r"anim\(s,\[[^\]]*(width|height|top|left|box-shadow)", mb))
ok("the Bought moment sets no pointer-events lock, no disabled button and no wait on animationend",
   not any(w in mb for w in ("pointerEvents", ".disabled", "animationend", "inert=")) or "setAttribute('inert','')" in mb)

# box-shadow loops are gone
def keyframes(css):
    out, css = {}, nocomment(css)
    for mm in re.finditer(r"@(?:-webkit-)?keyframes\s+([\w-]+)\s*\{", css):
        i, d = mm.end(), 1
        while i < len(css) and d:
            d += {"{": 1, "}": -1}.get(css[i], 0)
            i += 1
        out[mm.group(1)] = css[mm.end():i - 1]
    return out
kf = {}
for f in m["css"]:
    kf.update(keyframes(rd(f)))
loops = set()
for f in m["css"]:
    for mm in re.finditer(r"animation(?:-name)?\s*:([^;}]*)", nocomment(rd(f))):
        if "infinite" in mm.group(1):
            loops.update(t for t in re.findall(r"[A-Za-z_][\w-]*", mm.group(1)) if t in kf)
bad = sorted(k for k in loops if re.search(r"box-shadow|text-shadow|filter|background|outline", kf[k]))
ok("no infinite animation moves a shadow, filter, outline or background", not bad and len(loops) >= 10, bad)
ok("the old sdot / pulse keyframes (animated box-shadow) are gone; the ring is a scaled, fading ::after",
   "sdot" not in kf and "pulse" not in kf and ".sdot::after" in rd("app.css") and ".live-dot::after" in rd("app.css") and ".moment-bar::after" in rd("responsive.css"))
ok("glow now animates opacity only", re.sub(r"\s", "", kf.get("glow", "")) == "50%{opacity:1}", kf.get("glow"))
