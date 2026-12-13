# CHECK: group=static
# Theme switch + phone game page (display only). Every light-only (or dark-only) css rule has a data-theme twin so the
# Settings > Appearance choice works; the head script is valid JS, sits before the first stylesheet and always resolves
# data-theme; the "what I have in this game" strip never counts money up and draws nothing without bets; the Settings
# row is phone-local (no setv, so nothing reaches the Mac).
import os, re, subprocess, tempfile
bad = 0
def check(name, cond, why=""):
    global bad
    print(("PASS " if cond else "FAIL ") + name + ("" if cond else ": " + str(why)))
    bad += not cond
here = os.path.dirname(os.path.abspath(__file__))
spa = os.path.join(os.environ.get("REPO") or os.path.abspath(os.path.join(here, "..", "..")), "watcher", "spa")
rd = lambda f: open(os.path.join(spa, f), encoding="utf-8").read()

for f in sorted(x for x in os.listdir(spa) if x.endswith(".css")):
    c = rd(f)
    nl = len(re.findall(r"prefers-color-scheme:\s*light", c)); nd = len(re.findall(r"prefers-color-scheme:\s*dark", c))
    tl = len(re.findall(r"data-theme=\"?light\"?\]", c)); td = len(re.findall(r"data-theme=\"?dark\"?\]", c))
    if nl or nd:
        check(f + ": every light media block has a data-theme=light twin", tl >= nl, (nl, tl))
        check(f + ": every dark media block has a data-theme=dark twin", td >= nd, (nd, td))
    # the media arms must not out-rank the base rule: they may not be a bare :root[data-theme] compound with a class after it
    check(f + ": no specificity-raising :root[data-theme=light] .x selector", not re.search(r"(?<!:where\()(?<!\()\:root\[data-theme=\"?light\"?\]\s+[.#a-z]", c), "use :where(:root[data-theme=light]) .x")

idx = rd("index.html")
m = re.search(r"<script>(.*?)</script>", idx, re.S)
check("the head has a theme script", bool(m) and "cwTheme" in m.group(1))
if m:
    check("it runs before the first <style> (no flash)", idx.index("cwTheme") < idx.index("<style>"))
    check("it always writes data-theme and remembers the choice", "setAttribute('data-theme',r)" in m.group(1) and "cw_theme" in m.group(1))
    check("it follows the phone while on auto", "addEventListener('change'" in m.group(1))
    check("@@SPA_CSS@@ and @@SPA_JS@@ still stand on their own lines", re.search(r"^@@SPA_CSS@@$", idx, re.M) and re.search(r"^@@SPA_JS@@$", idx, re.M))
    with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False) as t:
        t.write(m.group(1)); p = t.name
    try:
        r = subprocess.run(["node", "--check", p], capture_output=True, text=True)
        check("the head script passes node --check", r.returncode == 0, r.stderr[:300])
    except FileNotFoundError:
        print("SKIP node not installed")
    finally:
        os.unlink(p)

sj = rd("settings.js")
look = sj.split("function lookCard()")[1].split("function seg(")[0]
check("Settings has an Appearance card with Auto, Light and Dark", all(x in sj for x in ("['auto','Auto']", "['light','Light']", "['dark','Dark']")))
check("the theme choice never goes to the Mac (no setv)", "setv(" not in look and "cwTheme.set" in look)
check("the card is in the section list and badge list", "['look','🎨','Appearance','Look']" in sj and "id==='look'" in sj)
check("the crossfade only runs when motion is allowed", "Motion.ok()" in look)

gj = rd("game.js")
gp = gj.split("function gamePos(r)")[1].split("function paintGame(")[0]
check("the position strip shows nothing without bets", "if(!cs.length)return ''" in gp)
check("the position strip never counts money up", "data-num" not in gp)
check("the position strip uses plain words, not combo labels or the bet text the header already shows", ".label" not in gp and "betPlain" not in gp)
check("paintGame draws the strip under the score", "${gamePos(r)}${fieldStrip(" in gj)
gcss = rd("phone_game.css")
check("the strip's entrance is transform and opacity only", re.search(r"@keyframes gposin\{from\{opacity:0;transform:translateY\(6px\)\}to\{opacity:1;transform:none\}\}", gcss))
check("the strip's entrance is off under reduced motion and the kill switch", "prefers-reduced-motion:reduce" in gcss and "data-motion=off" in gcss)
check("the new stylesheet is in MANIFEST.json just before delight.css, which stays last", 0 < rd("MANIFEST.json").find("phone_game.css") < rd("MANIFEST.json").find("delight.css"))
print("PROBLEMS" if bad else "OK")
raise SystemExit(1 if bad else 0)
