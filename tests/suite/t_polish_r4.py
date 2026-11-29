# CHECK: group=engine
"""Polish round 4: tab bar slide and tap feedback, Results, toasts, empty states, skeletons.
Source-level checks. Display only: no money path is touched."""
import os, json, re
HERE = os.path.abspath("wtest")
ok = lambda n, c, info=None: print(("PASS " if c else "FAIL ") + n + ("" if c or info is None else f"  ({info})"))
rd = lambda f: open(os.path.join(HERE, "spa", f)).read()
man = json.load(open(os.path.join(HERE, "spa", "MANIFEST.json")))
css, com = rd("polish4.css"), rd("common.js")
ok("manifest lists polish4.css after motion7.css", man["css"].index("polish4.css") > man["css"].index("motion7.css"))
ok("tab indicator slides on transform, not left/width", ".tabind{left:0!important;width:28px!important;transition:transform" in css
   and "ti.style.transform='translateX('" in com and "ti.style.left=" not in com)
ok("chrome() keeps the tab buttons so the bar can glide", "bs.length===tabs.length" in com and "classList.toggle('on'" in com)
ok("tab press shows a pill and sinks the icon", "button:active::before" in css and "button:active svg" in css)
ok("results rows and chips show a pressed state", ".hrow2:active::before" in css and ".hsort:active" in css)
ok("toast leaves faster than it arrives", ".toast:not(.on){transition:transform var(--dur-2)" in css and ".toast.on{transition:transform var(--dur-3) var(--spring)" in css)
ok("one reduced-motion block turns the new motion off", css.count("prefers-reduced-motion") == 1 and "animation:none!important" in css)
props = set(re.findall(r"transition:([a-z-]+)", css)) | set(re.findall(r",([a-z-]+) var\(--dur", css))
ok("transitions only color/transform/opacity", props <= {"transform", "opacity", "color", "none"}, props)
ok("keyframes animate only transform and opacity", all(set(re.findall(r"([a-z-]+):", b)) <= {"opacity", "transform"}
   for b in re.findall(r"@keyframes p4\w+\{(.*?)\}\}", css)))
ok("no money path is mentioned", all(w not in css.lower() for w in ("buy", "sell", "hedge", "accept", "amount")))
ok("press.js is not edited", "polish4" not in rd("press.js"))
