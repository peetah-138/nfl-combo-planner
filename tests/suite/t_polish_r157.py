# CHECK: group=engine
"""Backlog sweep r157 (#652, #717): the Build fair-chance bar is quiet grey under 50%, and the Settings motion is safer
(Saved text is a text node, selectors are escaped, the shimmer pauses when the page opens hidden, a rolling number inside an
accent button keeps its colour). Source-level checks plus cssEsc under node. Display only: no money path is touched."""
import os, subprocess
HERE = os.path.abspath("wtest")
ok = lambda n, c, info=None: print(("PASS " if c else "FAIL ") + n + ("" if c or info is None else f"  ({info})"))
rd = lambda f: open(os.path.join(HERE, "spa", f)).read()
b, bc, m6, m6c = rd("build.js"), rd("build.css"), rd("motion6.js"), rd("motion6.css")
ok("build: a pick under 50% gets the lo class", "<.5?'lo':''" in b)
ok("build.css: lo bar is grey, selected bar stays accent", ".mrow .pickbtn.lo::after{background:color-mix(in srgb,var(--mute)" in bc and bc.index(".pickbtn.lo::after") < bc.index(".pickbtn.on::after"))
ok("motion6: Saved text is not set with innerHTML from the message", "e.innerHTML=" not in m6 and "createTextNode(' '+String(t))" in m6)
ok("motion6: ticker, key and setting selectors are escaped", m6.count("cssEsc(") >= 4)
ok("motion6: shimmer pause set at install", "classList.toggle('m6hide',!!document.hidden)" in m6)
ok("motion6.css: a gain inside an accent button keeps its colour", ".btn.acc .m6lift{color:inherit}" in m6c)
r = subprocess.run(["node", "-e", "const M=require(process.argv[1]);console.log(typeof M.cssEsc)", os.path.join(HERE, "spa", "motion6.js")], capture_output=True, text=True)
ok("motion6.js still loads under node", r.returncode == 0, r.stderr[-200:])
