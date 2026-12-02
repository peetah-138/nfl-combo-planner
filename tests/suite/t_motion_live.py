# CHECK: group=engine
"""Motion package 3 (Live, sell, full auto; watcher/spa/motion_live.js, motion_live.css, fullauto.css). Exact-value tests of the pure
logic under node (flash direction and plan, full auto's plain state, the entrance/swap/placed plan, the alive gate), the faDress hook on
a stubbed card, and static checks: only transform/opacity animate, the new loop is on the allowlist and gated by html.mlfresh, the sell
morph is pure css on press.js's classes (no js on the sale path), and reduced motion / data-motion=off stop it all (motion_base.css).
Display only: nothing here touches a money path."""
import os, json, re, subprocess
HERE = os.path.abspath("wtest")
SPA = os.path.join(HERE, "spa")
ok = lambda n, c, info=None: print(("PASS " if c else "FAIL ") + n + ("" if c or info is None else f"  ({info})"))
rd = lambda n: open(os.path.join(SPA, n), encoding="utf-8").read()
nocomment = lambda s: re.sub(r"/\*.*?\*/", "", s, flags=re.S)

prog = r"""
globalThis.S={view:'results'};let calls=[];globalThis.Motion={ok:()=>true};globalThis.hap=k=>calls.push(k);
const M=require(process.argv[1]),o={};
o.dir=[M.flashDir(10,12,true),M.flashDir(12,10,true),M.flashDir(10,10,true),M.flashDir(null,10,true),M.flashDir(10,'x',true),M.flashDir(10,12,false),M.flashDir('10','11',true)];
o.plan=M.flashPlan({a:1,b:2,c:3},{a:1,b:3,c:2,d:9},true,5000);
o.planGap=M.flashPlan({a:1},{a:2},true,M.MAX_GAP_MS+1);o.planOff=M.flashPlan({a:1},{a:2},false,1000);o.planNoPrev=M.flashPlan(null,{a:2},true,1);
o.st=[M.faState(null),M.faState({ok:false,on:true}),M.faState({on:false}),M.faState({on:true,blockers:[]}),M.faState({on:true,blockers:['Cap used up']}),
 M.faState({on:true,brake:true,blockers:['Paused itself after 4 losses']}),M.faState({on:true,brake:false,blockers:['Paused itself after 4 losses']})];
o.fp=[M.faPlan(null,{view:'a',st:'run',open:0},true),M.faPlan({view:'a',st:'run',open:0},{view:'a',st:'run',open:0},true),
 M.faPlan({view:'a',st:'run',open:0},{view:'a',st:'wait',open:0},true),M.faPlan({view:'a',st:'run',open:1},{view:'a',st:'run',open:2},true),
 M.faPlan({view:'a',st:'run',open:2},{view:'a',st:'run',open:1},true),M.faPlan({view:'a',st:'run',open:1},{view:'b',st:'run',open:2},true),
 M.faPlan(null,{view:'a',st:'run',open:0},false),M.faPlan({view:'a',st:'run',open:1},{view:'a',st:'wait',open:2},false)];
o.al=[M.aliveOn(false,false),M.aliveOn(true,false),M.aliveOn(false,true)];
const card='<div class="card fa" id="fa"><h3>Full auto</h3></div>';
S.view='results';const h1=M.faDress(card,{on:true,blockers:[],open:0});
const h2=M.faDress(card,{on:true,blockers:[],open:0});
const h3=M.faDress(card,{on:true,blockers:['x'],open:0});
calls.length=0;
const h4=M.faDress(card,{on:true,blockers:['x'],open:1});
o.d=[h1,h2,h3,h4,calls];
o.other=M.faDress('<div class="card fa">no id</div>',{ok:false});o.nostr=M.faDress(5,{});
console.log(JSON.stringify(o));
"""
r = subprocess.run(["node", "-e", prog, os.path.join(SPA, "motion_live.js")], capture_output=True, text=True)
ok("motion_live.js loads under node", r.returncode == 0, r.stderr[-300:])
o = json.loads(r.stdout) if r.returncode == 0 else {}
ok("flashDir: up/down only for a real move between two numbers; never on first sight, no change, bad data or motion off",
   o.get("dir") == ["up", "down", None, None, None, None, "up"], o.get("dir"))
ok("flashPlan: only keys that moved and existed before; empty when the gap is long, motion is off or there is no previous picture",
   o.get("plan") == [{"k": "b", "dir": "up"}, {"k": "c", "dir": "down"}] and o.get("planGap") == [] and o.get("planOff") == [] and o.get("planNoPrev") == [], (o.get("plan"), o.get("planGap")))
ok("faState: off / wait / run, and the brake's own 'Paused itself' note does not count as a blocker",
   o.get("st") == ["off", "off", "off", "run", "wait", "run", "wait"], o.get("st"))
ok("faPlan: entrance on first sight or a new view; swap only on a real status change; placed only when open grew; nothing when motion is off or on a repaint",
   o.get("fp") == [{"enter": True, "swap": False, "placed": False}, {"enter": False, "swap": False, "placed": False},
                   {"enter": False, "swap": True, "placed": False}, {"enter": False, "swap": False, "placed": True},
                   {"enter": False, "swap": False, "placed": False}, {"enter": True, "swap": False, "placed": False},
                   {"enter": False, "swap": False, "placed": False}, {"enter": False, "swap": False, "placed": False}], o.get("fp"))
ok("alive only with a fresh feed on a visible tab", o.get("al") == [True, False, False], o.get("al"))
d = o.get("d", [None] * 5)
ok("faDress: first paint gets the entrance and the state; the repaint of the same view gets neither; the card html is otherwise unchanged",
   d[0] == '<div class="card fa fain" id="fa" data-fa="run"><h3>Full auto</h3></div>' and d[1] == '<div class="card fa" id="fa" data-fa="run"><h3>Full auto</h3></div>', d[:2])
ok("faDress: a status change swaps the tag, a new order gives one beat and one light tap",
   d[2] == '<div class="card fa" id="fa" data-fa="wait" data-faw="1"><h3>Full auto</h3></div>'
   and d[3] == '<div class="card fa" id="fa" data-fa="wait" data-fap="1"><h3>Full auto</h3></div>' and d[4] == ["light"], d[2:])
ok("faDress leaves the card with no id (unavailable) and non-strings exactly as they were", o.get("other") == '<div class="card fa">no id</div>' and o.get("nostr") == 5)

js, live, fa = rd("motion_live.js"), nocomment(rd("motion_live.css")), nocomment(rd("fullauto.css"))
ok("motion_live.js never fetches, never touches a sale or an order, adds no tap lock",
   not any(w in js for w in ("fetch(", "XMLHttpRequest", "api(", "ssSell", "fbSell", "sellgo", "pointer-events", "disabled", "preventDefault")))
ok("the sell morph is css only: motion_live.js does not mention the sell buttons' classes or ids", not any(w in js for w in ("fb-pend", "fb-ok", "fb-bad", "sssell", "fbEnd", "fbPend")))


def kfs(css):
    out = []
    for mm in re.finditer(r"@keyframes\s+([\w-]+)\s*\{", css):
        i, dd = mm.end(), 1
        while i < len(css) and dd:
            dd += {"{": 1, "}": -1}.get(css[i], 0)
            i += 1
        out.append((mm.group(1), css[mm.end():i - 1]))
    return out


BAN = r"(?:min-|max-)?(?:width|height)|top|left|right|bottom|inset|margin(?:-[a-z]+)?|padding(?:-[a-z]+)?|font-size|background(?:-[a-z]+)?|color|box-shadow|filter"
allk = kfs(live) + kfs(fa)
ok("every new keyframe animates only transform and opacity", len(allk) >= 10 and not [n for n, b in allk if re.search(r"(?<![-\w])(" + BAN + r")\s*:", b)], [n for n, b in allk])
ok("the sell morph covers all three sell buttons on press.js's states (pending, done, refused, checking) and the arm step",
   all(re.search(r"#sssell\.%s\b[^{]*\{animation:" % s, live) for s in ("fb-pend", "fb-ok", "fb-bad", "fb-chk", "arm")) and ".sacts .btn.yes.fb-ok" in live and "#sellgo.fb-ok" in live)
m = json.load(open(os.path.join(SPA, "MANIFEST.json")))
ok("fullauto.css is listed in MANIFEST.json after motion_live.css; motion_live.js before boot.js",
   m["css"].index("fullauto.css") > m["css"].index("motion_live.css") and m["js"].index("motion_live.js") < m["js"].index("boot.js"))
loops = [x for x in re.findall(r"animation:([^;}]*infinite[^;}]*)", live + fa)]
ok("the one new loop (malive) is gated: only under html.mlfresh (feed fresh and tab visible), never on a bare rule",
   len(loops) == 2 and all("malive" in x for x in loops) and live.count("html.mlfresh .malive{") == 1 and fa.count("html.mlfresh .card.fa[data-fa=run] h3::before{") == 1)
ok("malive is on the loop allowlist in t_motion_rules.py", '"malive"' in open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "t_motion_rules.py")).read())
base = nocomment(rd("motion_base.css"))
ok("reduced motion and data-motion=off stop every animation including ::before/::after (so the flash wash, the dot and the morph all end at their end state)",
   re.search(r"prefers-reduced-motion:reduce\)\{\s*\*,\*::before,\*::after\{animation:none!important", base) is not None
   and re.search(r":root\[data-motion=off\] \*,[^{]*\{animation:none!important;transition:none!important", base) is not None)
ok("the hidden-tab pause (html.mhide) covers the dot", re.search(r"html\.mhide \*[^{]*\{animation-play-state:paused!important\}", base) is not None)
ok("the DOM holds the true value: the flash is a ::after overlay, it never changes text, and the wash starts and ends at opacity 0",
   ".mlf::after{" in live and "opacity:0" in live.split(".mlf::after{")[1].split("}")[0] and "@keyframes mlwash{0%{opacity:0}" in live and "100%{opacity:0}" in live.split("@keyframes mlwash")[1])
ok("full auto card never starts hidden (entrance starts at 60% opacity) and no money row is delayed",
   "opacity:.6" in fa and "animation-delay" not in fa and "animation-delay" not in live)
