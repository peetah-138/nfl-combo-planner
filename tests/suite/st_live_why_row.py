# CHECK: group=static
# The Live card's reason area (issue #1302, display only): ONE plain headline, the detail behind a small tap-to-expand "Why" row.
# Static guards on watcher/spa/live.js and app.css: a single headline, no "Old rule" jargon, a real button with aria-expanded and
# aria-controls that does not open the card, the open/close toggled in place (so it animates) and remembered across redraws, identical
# backup-rule lines merged, nothing counted up, nothing fetched or sold from this code; the CSS opens by rows 0fr to 1fr, hides the
# collapsed text from taps and readers, keeps a 44px tap target, uses theme tokens only (dark and light) and honours reduced motion.
# Mutants prove each guard can fail.
import os, re
bad = 0
def check(name, cond, why=""):
    global bad
    print(("PASS " if cond else "FAIL ") + name + ("" if cond else ": " + str(why)))
    bad += not cond
here = os.path.dirname(os.path.abspath(__file__))
spa = os.path.join(os.environ.get("REPO") or os.path.abspath(os.path.join(here, "..", "..")), "watcher", "spa")
rd = lambda f: open(os.path.join(spa, f), encoding="utf-8").read()

def fn(js, name):
    m = re.search(r"function " + name + r"\(.*?(?=\nfunction |\Z)", js, re.S)
    return m.group(0) if m else ""

def problems(js, css):
    out = []
    head, rows, tog, ss = fn(js, "cardHeadline"), fn(js, "whyRows"), fn(js, "whyTog"), fn(js, "ssLines")
    if not (head and rows and tog and ss): return ["a Why-row function is missing"]
    if ss.count('class="chk"') != 1: out.append("not exactly one headline")
    if re.search(r"Old rule|old rule", js): out.append("'Old rule' jargon is back")
    if not re.search(r'<button type="button" class="why-row"[^>]*aria-expanded=[^>]*aria-controls=', ss): out.append("Why is not an expanded/controls button")
    if "stopPropagation" not in ss: out.append("tapping Why would open the card")
    if "classList.toggle('open'" not in tog or "S.why" not in tog: out.append("not toggled in place / not remembered")
    if "S.why" not in ss: out.append("a redraw would forget the open state")
    if "seen" not in rows or "labs" not in rows: out.append("identical lines not merged")
    if re.search(r"data-num|data-f=|data-bar|countUp|Motion\.count|Motion\.tick", head + rows + tog + ss): out.append("a number is counted up here")
    if re.search(r"fetch\(|api\(|/app/api|sell\(|hedge\(|buy\(|ask\(", head + rows + tog + ss): out.append("this display code reaches a money/network path")
    cj = fn(js, "cantJudge")
    if not cj: out.append("the can't-judge test is missing")
    else:
        pat = re.search(r"/\^holding: \((.*?)\)/", cj)
        alts = pat.group(1).split("|") if pat else []
        for why in CANT:     # every reason the chooser gives for being unable to judge must map to the plain headline
            if not any(why[len("holding: "):].startswith(a) for a in alts): out.append("can't-judge reason not covered: " + why)
        if "cantJudge(r)" not in head or "backup rules decide" not in head: out.append("headline does not name the backup rules for a can't-judge hold")
        if head.find("cantJudge(r)") > head.find("'Holding — '+t"): out.append("can't-judge text is passed through before the plain headline")
        if "cantJudge(r)" not in fn(js, "smartCheckLine"): out.append("Smart check line passes can't-judge text through")
    c = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    if not re.search(r"\.sslines \.why-body\{[^}]*grid-template-rows:0fr[^}]*visibility:hidden[^}]*transition:grid-template-rows", c): out.append("collapsed body is not 0fr + hidden + animated")
    if not re.search(r"\.sslines\.open \.why-body\{[^}]*grid-template-rows:1fr[^}]*visibility:visible", c): out.append("open body is not 1fr + visible")
    if not re.search(r"\.sslines \.why-in\{[^}]*overflow:hidden[^}]*min-height:0", c): out.append("inner box can't shrink to nothing")
    if not re.search(r"\.sslines \.why-row\{[^}]*min-height:44px", c): out.append("tap target under 44px")
    if not re.search(r"prefers-reduced-motion:reduce\)\{[^}]*\.sslines \.why-body[^}]*\{transition:none\}", c): out.append("reduced motion not honoured")
    blocks = "".join(m.group(0) for m in re.finditer(r"\.sslines[^{}]*\{[^}]*\}", c))
    if re.search(r"#[0-9a-fA-F]{3,8}\b|rgba?\(", blocks): out.append("a hard-coded colour (breaks dark/light)")
    return out

js, css = rd("live.js"), rd("app.css")
CANT = ["holding: the league is not known well enough to judge", "holding: a spread, total or other kind of pick is not judged yet",
        "holding: no fresh score for a game still to play", "holding: no score for a pick still to play", "holding: the score feed is stale",
        "holding: no chance of winning is known", "holding: smart sell is off, or it cannot tell yet how risky this bet is", "holding: what was paid per contract is unknown"]
base = problems(js, css)
check("the reason area is one headline plus a Why row", base == [], base)
MUT = {
 "second headline": lambda: problems(js.replace('<span class="chk">', '<span class="chk">x</span><span class="chk">', 1), css),
 "'Old rule' is back": lambda: problems(js + "\n/* Old rule: */", css),
 "Why is a plain span": lambda: problems(js.replace('<button type="button" class="why-row"', '<span class="why-row"'), css),
 "tap opens the card": lambda: problems(js.replace("onclick=\"event.stopPropagation();whyTog(this)\"", "onclick=\"whyTog(this)\""), css),
 "redraw forgets": lambda: problems(js.replace("const o=!!(S.why&&S.why[x.t])", "const o=false"), css),
 "no dedupe": lambda: problems(js.replace("const seen=new Map();", "const seen=null;").replace("labs", "labz"), css),
 "can't-judge reason uncovered": lambda: problems(js.replace("smart sell is off|", ""), css),
 "can't-judge passed through": lambda: problems(js.replace("if(cantJudge(r))return 'The smart check", "if(false)return 'The smart check"), css),
 "counts up a number": lambda: problems(js.replace('<span class="chk">', '<span class="chk" data-num="x">'), css),
 "sells from the card": lambda: problems(js.replace("function whyTog(b){", "function whyTog(b){sell(1);"), css),
 "collapsed text stays visible": lambda: problems(js, css.replace("opacity:0;visibility:hidden;transition:grid-template-rows", "opacity:0;transition:grid-template-rows")),
 "no animation": lambda: problems(js, css.replace("grid-template-rows:0fr;opacity:0", "height:0;opacity:0")),
 "tap target shrinks": lambda: problems(js, css.replace(".sslines .why-row{display:inline-flex;align-items:center;gap:6px;min-height:44px", ".sslines .why-row{display:inline-flex;align-items:center;gap:6px;min-height:30px")),
 "reduced motion dropped": lambda: problems(js, css.replace("@media (prefers-reduced-motion:reduce){.sslines .why-body,.sslines .why-chev{transition:none}}", "")),
 "hard-coded colour": lambda: problems(js, css.replace(".sslines .chk{display:block;font-weight:600;color:var(--ink)", ".sslines .chk{display:block;font-weight:600;color:#fff")),
}
for name, f in MUT.items():
    check("mutant caught: " + name, f() != [], "mutant slipped through")
print("PROBLEMS" if bad else "OK")
raise SystemExit(1 if bad else 0)
