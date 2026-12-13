# CHECK: group=static
# Post-187 recap polish (display only): the amber "Not sure, check Kalshi" tag has its own rule in the app stylesheet,
# the Yesterday card has no count-up and keeps each summary piece whole, and shows when every bet is still settling.
import os, re
bad = 0
def check(name, cond, why=""):
    global bad
    print(("PASS " if cond else "FAIL ") + name + ("" if cond else ": " + why))
    bad += not cond
here = os.path.dirname(os.path.abspath(__file__))
root = os.environ.get("REPO") or os.path.abspath(os.path.join(here, "..", ".."))
rd = lambda *p: open(os.path.join(root, *p), encoding="utf-8").read()
css, mj, cw = rd("watcher", "spa", "app.css"), rd("watcher", "spa", "moments.js"), rd("watcher", "combo_watcher.py")
check("app.css has a .tag.warn rule on the amber colours", re.search(r"\.tag\.warn\{background:var\(--livebg\);color:var\(--live\)\}", css) is not None)
check("light mode darkens the warn text for contrast", re.search(r"prefers-color-scheme:light\)\{:where\(:root:not\(\[data-theme=dark\]\)\) \.tag\.warn\{color:#92400e\}\}:where\(:root\[data-theme=light\]\) \.tag\.warn\{color:#92400e\}", css) is not None)
card = mj[mj.index("function recapCard"):mj.index("function streakNote")]
check("Yesterday P/L has no count-up", "data-num" not in card)
check("Yesterday card shows when only settling bets exist", "r.settling>0" in card and "still settling" in card)
check("the up piece always carries its separator", "${r.won} up ·</span>" in card)
check("summary pieces are nowrap", ".recap .rcsum span{white-space:nowrap}" in css)
check("8am push mentions settling and handles all-settling", cw.count("still settling") >= 2 and 'elif r.get("settling")' in cw)
raise SystemExit(1 if bad else 0)
