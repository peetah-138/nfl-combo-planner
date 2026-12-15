# CHECK: group=engine
"""Motion pass 5 (watcher/spa/motion10.js, motion10.css, and the sold-sheet glow in motion4.css): exact-value tests of the pure logic (new-row keys,
win seal plan) plus a static guard (compositor-only keyframes, the three gates, no money path, wrappers in try/catch) and MUTANTS: each mutated copy
must be flagged by the guard, so the guard itself is proven to bite."""
import os, json, subprocess, re

HERE = os.path.abspath("wtest")
SPA = os.path.join(HERE, "spa")
ok = lambda n, c, info=None: print(("PASS " if c else "FAIL ") + n + ("" if c or info is None else f"  ({info})"))
rd = lambda n: open(os.path.join(SPA, n), encoding="utf-8").read()
JS, CSS, M4 = rd("motion10.js"), rd("motion10.css"), rd("motion4.css")
nocomment = lambda s: re.sub(r"/\*.*?\*/", "", s, flags=re.S)

prog = r"""
const M=require(process.argv[1]),o={};
o.nk=[M.newKeys(['a'],['a','b'],true,5000),M.newKeys(['a'],['a'],true,5000),M.newKeys(null,['a'],true,5000),M.newKeys([],['a'],true,5000),
 M.newKeys(['a'],['a','b'],false,5000),M.newKeys(['a'],['a','b'],true,90000),M.newKeys(['a'],['a','b'],true,90001),M.newKeys(['a'],['a','b'],true,-1),
 M.newKeys(['a'],['a','b','c','d','e'],true,10),M.newKeys(['a'],'x',true,10),M.newKeys(['a'],['b'],true,undefined)];
o.sp=[M.sealPlan(true,false,true),M.sealPlan(false,false,true),M.sealPlan(true,true,true),M.sealPlan(true,false,false)];
o.k=[M.GAP_MS,M.MAX_NEW];
console.log(JSON.stringify(o));
"""
r = subprocess.run(["node", "-e", prog, os.path.join(SPA, "motion10.js")], capture_output=True, text=True)
ok("motion10.js loads under node and runs", r.returncode == 0, r.stderr[-300:])
o = json.loads(r.stdout) if r.returncode == 0 else {}
ok("new rows: only keys absent from a real earlier picture, gate open, gap 0..90 s, at most three",
   o.get("nk") == [["b"], [], [], [], [], ["b"], [], [], ["b", "c", "d"], [], []], o.get("nk"))
ok("win seal: only for a win really celebrated now, not a big hit, with the gate open", o.get("sp") == [True, False, False, False], o.get("sp"))
ok("limits: 90 s gap, three rows", o.get("k") == [90000, 3], o.get("k"))

ALLOWED = {"transform", "opacity", "offset"}


def keyframe_props(css):
    css = nocomment(css)
    out = {}
    for mm in re.finditer(r"@keyframes\s+([\w-]+)\s*\{", css):
        i, d = mm.end(), 1
        while i < len(css) and d:
            d += {"{": 1, "}": -1}.get(css[i], 0)
            i += 1
        body = css[mm.end():i - 1]
        out[mm.group(1)] = set(re.findall(r"(?<![-\w])([a-z-]+)\s*:", re.sub(r"\{[^{}]*\}", lambda x: x.group(0), body)))
    return out


def guard(css, js, m4):
    """Every violation found; an empty list = clean."""
    bad = []
    mine = {k: v for k, v in keyframe_props(css).items() if k.startswith("m10")}
    mine.update({k: v for k, v in keyframe_props(m4).items() if k in ("m4glow", "m4glowtx")})
    if len(mine) < 8:
        bad.append("keyframes missing")
    for k, props in mine.items():
        if props - ALLOWED:
            bad.append("keyframe %s animates %s" % (k, sorted(props - ALLOWED)))
    c = nocomment(css)
    if not re.search(r"@media \(prefers-reduced-motion:reduce\)\{[^@]*#m10win\{display:none\}", c):
        bad.append("no reduced-motion block")
    if ":root[data-motion=off] #m10win" not in c or ":root[data-motion=off] .trow.m10new" not in c:
        bad.append("no data-motion=off gate")
    if "html.mhide #m10win" not in c or "html.mhide .trow.m10new" not in c:
        bad.append("no hidden-tab gate")
    if re.search(r"\.okcard\.sold:not\(\.okloss\) \.amt\{[^}]*(text-shadow|box-shadow)", nocomment(m4)):
        bad.append("sold glow animates a shadow again")
    j = nocomment(js)
    if re.search(r"(?<![A-Za-z])fetch\(|XMLHttpRequest|/app/api|(?<![A-Za-z])sell\(|(?<![A-Za-z])buy\(|hedge|navigator\.vibrate|(?<![A-Za-z])hap\(|Motion\.count|Motion\.tick|textContent\s*=", j):
        bad.append("money path, haptic or digit counting in js")
    if "try{paintNew();}catch(e){}" not in j or "if(sealPlan(fresh,big,okNow({live:true,stale:staleNow()})))seal();}catch(e){}" not in j:
        bad.append("a wrapper is not guarded")
    if "return r;" not in j or "o.apply(this,arguments)" not in j:
        bad.append("a wrapper does not return the original result")
    return bad


clean = guard(CSS, JS, M4)
ok("static guard: motion10 and the sold glow are compositor-only, gated three ways, off every money path, wrappers guarded", clean == [], clean)

MUTANTS = [
    ("a layout property in a keyframe", lambda c, j, m: (c.replace("@keyframes m10wash{0%{opacity:0}", "@keyframes m10wash{0%{opacity:0;left:0}"), j, m)),
    ("a shadow in the sold glow keyframe", lambda c, j, m: (c, j, m.replace("@keyframes m4glow{50%{opacity:1}}", "@keyframes m4glow{50%{opacity:1;box-shadow:0 0 4px red}}"))),
    ("reduced-motion block removed", lambda c, j, m: (c.replace("@media (prefers-reduced-motion:reduce){#m10win{display:none}", "@media (min-width:1px){#m10win{display:none}"), j, m)),
    ("kill switch gate removed", lambda c, j, m: (c.replace(":root[data-motion=off] #m10win{display:none}", ""), j, m)),
    ("hidden-tab gate removed", lambda c, j, m: (c.replace("html.mhide #m10win{display:none}", ""), j, m)),
    ("a fetch in the js", lambda c, j, m: (c, j.replace("function seal(){", "function seal(){fetch('/x');"), m)),
    ("a haptic in the js", lambda c, j, m: (c, j.replace("function seal(){", "function seal(){hap('success');"), m)),
    ("a counted number in the js", lambda c, j, m: (c, j.replace("function seal(){", "function seal(){Motion.count(null,1);"), m)),
    ("a wrapper without try", lambda c, j, m: (c, j.replace("try{paintNew();}catch(e){}", "paintNew();"), m)),
    ("a wrapper that drops the result", lambda c, j, m: (c, j.replace("return r;", "return;"), m)),
    ("sold glow back to a text-shadow", lambda c, j, m: (c, j, m.replace(".okcard.sold:not(.okloss) .amt{position:relative;", ".okcard.sold:not(.okloss) .amt{text-shadow:0 0 9px red;position:relative;"))),
]
for name, mut in MUTANTS:
    c2, j2, m2 = mut(CSS, JS, M4)
    changed = (c2, j2, m2) != (CSS, JS, M4)
    ok("mutant is real and caught: " + name, changed and bool(guard(c2, j2, m2)), "mutation did not apply" if not changed else "guard missed it")

man = json.load(open(os.path.join(SPA, "MANIFEST.json")))
ok("manifest: motion10.css just before delight.css, motion10.js just before delight.js; delight stays last",
   man["css"][-2:] == ["motion10.css", "delight.css"] and man["js"][-3:] == ["motion10.js", "delight.js", "boot.js"])
ok("the empty-state icons: every data-ic the pages use has a line icon (nine), same 44px box (no size on the tile is changed here)",
   all(("data-ic=\"%s\"" % e) in CSS for e in ("💵", "🗒️", "🌤️", "🏈", "⚠️", "🔍", "📊", "🏟️")) and "width:44px" not in nocomment(CSS))
used = set()
for f in man["js"]:
    used.update(re.findall(r'data-ic="([^"]*)"', rd(f)))
ok("every data-ic emoji in the js has its icon", all(("data-ic=\"%s\"" % e) in CSS for e in used), sorted(e for e in used if ("data-ic=\"%s\"" % e) not in CSS))
