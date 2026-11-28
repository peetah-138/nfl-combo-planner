# CHECK: group=engine
"""Polish round 2: the client-only fixes (#695, #697) and the new motion5 files. Source-level checks plus the Sold sheet's tone
logic under node. Display only: no money path is touched."""
import os, json, subprocess
HERE = os.path.abspath("wtest")
ok = lambda n, c, info=None: print(("PASS " if c else "FAIL ") + n + ("" if c or info is None else f"  ({info})"))
rd = lambda f: open(os.path.join(HERE, "spa", f)).read()
man = json.load(open(os.path.join(HERE, "spa", "MANIFEST.json")))
ok("manifest lists motion5 (css last, js before boot)", man["css"][-1] == "motion5.css" and man["js"].index("motion5.js") == man["js"].index("boot.js") - 1)
mom = rd("moments.js")
ok("sold sheet: a break-even sale is neutral, not a win", "tone==='flat'" in mom and "Break-even" in mom and "up=tone==='win'" in mom)
ok("sold sheet: Motion4 calls are guarded", mom.count("typeof Motion4!=='undefined'") >= 3)
m4 = os.path.join(HERE, "spa", "motion4.js")
r = subprocess.run(["node", "-e", "const M=require(process.argv[1]);console.log(JSON.stringify([M.soldTone(5,5),M.soldTone(5.003,5),M.soldTone(6,5),M.soldTone(4,5)]))", m4], capture_output=True, text=True)
ok("soldTone: zero is flat, profit win, loss loss", r.returncode == 0 and json.loads(r.stdout) == ["flat", "flat", "win", "loss"], r.stdout + r.stderr[-200:])
live = rd("live.js")
ok("live: leg score is escaped, dead 'off' removed, hedge guards a missing combo", "esc(l.sc.me)" in live and "const off=false" not in live and "no longer available" in live)
ok("build: lost reply on a panel tap says it may or may not have gone through and asks to check", "ok:false,check:true,msg:'Couldn\\'t reach the Mac, so this may or may not" in rd("build.js"))
g = rd("games.js")
ok("games: bet-type chips scroll; empty win-chance block is left out", 'class="chips scroll btchips"' in g and "ch==null&&(gameLine(g)||[]).length<2?''" in g)
css = rd("motion5.css")
ok("css: loss flash has no glow, reduced motion respected, no scroll listener", "text-shadow" not in css.split("fldn")[1].split("}")[0] and "prefers-reduced-motion:reduce" in css and "addEventListener('scroll'" not in rd("motion5.js"))
