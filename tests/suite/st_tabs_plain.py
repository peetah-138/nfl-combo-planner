# CHECK: group=static
# Games / Build / Results polish (display only): plain-English labels instead of trading jargon, the history of the user's
# own bets right under the profit chart (the learning lab follows under a "Behind the scenes" heading), the Build "Look now"
# button 44px tall, and no sigma symbol on the Games chips. Each check is also run against a broken copy of the source
# (a "mutant") to prove it can fail.
import os, re
bad = 0
def check(name, cond, why=""):
    global bad
    print(("PASS " if cond else "FAIL ") + name + ("" if cond else ": " + why))
    bad += not cond
here = os.path.dirname(os.path.abspath(__file__))
spa = os.path.join(os.environ.get("REPO") or os.path.abspath(os.path.join(here, "..", "..")), "watcher", "spa")
rd = lambda f: open(os.path.join(spa, f), encoding="utf-8").read()
SRC = {f: rd(f) for f in ("build.js", "build.css", "games.js", "results.js", "results.css")}

def verdicts(s):
    b, bc, g, r, rc = (s[f] for f in ("build.js", "build.css", "games.js", "results.js", "results.css"))
    hist, lab = r.find("${historyBlock(d.history||[])}"), r.find("${anBlock(S.an)}")
    return {
        "Games total chip has no sigma": "'Σ'" not in g and "'↕'" in g,
        "Results: history comes right after the chart, before the lab": 0 < r.find("${plChart(d)}") < hist < r.find('class="labhd"') < lab,
        "Results: the lab section has a plain heading and promise": 'Behind the scenes</h2>' in r and "Nothing here moves your money by itself." in r and ".labhd{" in rc,
        "Build: payout floor label is plain": "Lowest payout we'll take<b>" in b and "Combo cut-off<b>" not in b,
        "Build: offer numbers are plain": "Our estimate<b>" in b and "Your advantage<b" in b and "Pays vs its worth<b" in b and "Our fair<b>" not in b and "<div>Edge<b" not in b,
        "Build: route says better than fair, not edge": "better than fair`" in b and " edge`" not in b.split("const route=")[1].split("\n")[0],
        "Build: best-bets blurb is plain": "priced better than their real chance" in b and "ranked by expected dollars" not in b,
        "Build: Look now is 44px": re.search(r"#pblock \.btn\.acc\{[^}]*min-height:44px", bc) is not None,
    }
real = verdicts(SRC)
for k, v in real.items(): check(k, v)
# mutants: undo one change at a time; the matching check must fail
MUT = [("build.js", "Lowest payout we'll take<b>", "Combo cut-off<b>", "Build: payout floor label is plain"),
       ("build.js", "Our estimate<b>", "Our fair<b>", "Build: offer numbers are plain"),
       ("build.js", "better than fair`", "edge`", "Build: route says better than fair, not edge"),
       ("games.js", "'↕'", "'Σ'", "Games total chip has no sigma"),
       ("build.css", "#pblock .btn.acc{min-height:44px", "#pblock .btn.acc{min-height:37px", "Build: Look now is 44px"),
       ("results.js", 'Behind the scenes</h2>', 'Stuff</h2>', "Results: the lab section has a plain heading and promise")]
for f, a, b, k in MUT:
    m = dict(SRC); m[f] = m[f].replace(a, b, 1)
    check("mutant caught: " + k, m[f] != SRC[f] and not verdicts(m)[k])
# order mutant: move history after the lab
m = dict(SRC); r = m["results.js"]; h = "${historyBlock(d.history||[])}"
m["results.js"] = r.replace(h, "", 1).replace("${edgeBlock(d)}", "${edgeBlock(d)}" + h, 1)
check("mutant caught: history after the lab", not verdicts(m)["Results: history comes right after the chart, before the lab"])
print("ALL OK" if not bad else "FAILED")
raise SystemExit(1 if bad else 0)
