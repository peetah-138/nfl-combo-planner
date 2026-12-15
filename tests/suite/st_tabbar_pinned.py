# CHECK: group=static
# The bottom tab bar stays pinned to the bottom of the screen (it floated up the page on an iPhone). Static guards: the bar is a direct
# child of <body>; position:fixed with bottom:0 and the safe-area inset; no rule gives html/body/:root a transform, filter, perspective,
# contain, will-change or backdrop-filter (any of those makes position:fixed relative to that box); and tbSet() MEASURES the bar
# (getBoundingClientRect) instead of trusting innerHeight, and runs on scroll. Mutants prove each guard can fail.
import os, re
bad = 0
def check(name, cond, why=""):
    global bad
    print(("PASS " if cond else "FAIL ") + name + ("" if cond else ": " + str(why)))
    bad += not cond
here = os.path.dirname(os.path.abspath(__file__))
spa = os.path.join(os.environ.get("REPO") or os.path.abspath(os.path.join(here, "..", "..")), "watcher", "spa")
rd = lambda f: open(os.path.join(spa, f), encoding="utf-8").read()
BADPROP = re.compile(r"(?<![-\w])(transform|filter|perspective|contain|will-change|backdrop-filter|-webkit-backdrop-filter)\s*:\s*(?!none\b|initial\b|unset\b)")

def problems(idx, css, resp, app, js):
    out = []
    if not re.search(r"^<nav class=\"tabbar\" id=\"tabbar\">", idx[idx.index("<body"):], re.M): out.append("bar not a direct child of body")
    m = re.search(r"\.tabbar\{display:flex;position:fixed;([^}]*)\}", resp)
    if not (m and "left:0;right:0;bottom:0" in m.group(1)): out.append("phone rule not fixed at bottom:0")
    if not (m and "env(safe-area-inset-bottom)" in m.group(1)): out.append("no safe-area inset")
    if not re.search(r"\.tabbar\{position:fixed;[^}]*bottom:0", app): out.append("base rule not pinned")
    for blk in re.finditer(r"([^{}]+)\{([^{}]*)\}", re.sub(r"/\*.*?\*/", "", css, flags=re.S)):
        for sel in (x.strip() for x in blk.group(1).split(",")):
            if re.fullmatch(r"(html|body|:root)(\.[\w-]+|\[[^\]]+\]|:not\([^)]*\))*", sel) and BADPROP.search(blk.group(2)):
                out.append("containing-block property on " + sel)
    t = re.search(r"function tbSet\(.*?--tbo[^\n]*\n?", js, re.S)
    if not t: out.append("no tbSet")
    else:
        if "getBoundingClientRect" not in t.group(0): out.append("tbSet doesn't measure the bar")
        if not re.search(r"d>=\d", t.group(0)): out.append("tbSet not down-only")
    if not re.search(r"hcSync\(\);tbSet\(\)", js): out.append("tbSet not run on scroll")
    return out

idx, resp, app, js = rd("index.html"), rd("responsive.css"), rd("app.css"), rd("common.js")
css = "\n".join(rd(f) for f in sorted(os.listdir(spa)) if f.endswith(".css"))
base = problems(idx, css, resp, app, js)
check("the tab bar is pinned and tbSet measures it", base == [], base)
MUT = {
 "bar moved inside <main>": (lambda: problems(idx.replace('<nav class="tabbar" id="tabbar"></nav>', ''), css, resp, app, js)),
 "bar made sticky": (lambda: problems(idx, css, resp.replace("display:flex;position:fixed;", "display:flex;position:sticky;"), app, js)),
 "safe-area dropped": (lambda: problems(idx, css, resp.replace("calc(6px + env(safe-area-inset-bottom))", "6px"), app, js)),
 "body transform": (lambda: problems(idx, css + "\nbody{transform:translateZ(0)}", resp, app, js)),
 "html filter": (lambda: problems(idx, css + "\nhtml.x{filter:blur(1px)}", resp, app, js)),
 "root will-change": (lambda: problems(idx, css + "\n:root{will-change:transform}", resp, app, js)),
 "tbSet trusts innerHeight": (lambda: problems(idx, css, resp, app, js.replace("bar.getBoundingClientRect().bottom", "innerHeight"))),
 "tbSet not on scroll": (lambda: problems(idx, css, resp, app, js.replace("hcSync();tbSet();", "hcSync();"))),
}
for name, f in MUT.items():
    check("mutant caught: " + name, f() != [], "mutant slipped through")
print("PROBLEMS" if bad else "OK")
raise SystemExit(1 if bad else 0)
