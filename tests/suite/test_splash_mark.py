# CHECK: group=page secs=30
"""Boot splash mark (watcher/spa/motion4.css body::after): the gradient app-icon square must fade out when the splash lifts (html.m4go), not
sit on top of the live app until the 2.4 s fallback. Its entrance animation used fill-mode `both`, which held opacity 1 and beat the m4go
fade, so a 64 px blue-to-purple square stayed over the Live screen for about a second after the cover lifted. Real path: cold page load at
phone size; in the page, wait for the lift, then read the mark's computed opacity 400 ms later (the fade is 0.32 s) while the 'gone' class has
not yet removed it. Prints PROBLEMS on any failure."""
exec(open("test_settings.py").read().split("with sync_playwright() as pw:")[0])

problems = []
def bad(m): problems.append(m); print("PROBLEM:", m)

WAIT_LIFT = """() => new Promise(res => {
  const h = document.documentElement, t0 = performance.now();
  (function poll() {
    if (h.classList.contains('m4go')) {
      setTimeout(() => res({lifted: true, gone: h.classList.contains('m4gone'),
        op: parseFloat(getComputedStyle(document.body, '::after').opacity)}), 400);
    } else if (performance.now() - t0 > 6000) res({lifted: false});
    else requestAnimationFrame(poll);
  })();
})"""

with sync_playwright() as pw:
    br = pw.chromium.launch()
    ctx = br.new_context(viewport={"width": 390, "height": 844}, color_scheme="dark", has_touch=True, is_mobile=True, reduced_motion="no-preference")
    pg = ctx.new_page(); errs = []; pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.add_init_script("try{localStorage.setItem('cw_view','live')}catch(e){}")
    pg.goto(B + "/app", wait_until="commit")
    r = pg.evaluate(WAIT_LIFT)
    if not r.get("lifted"): bad("the splash never lifted (no html.m4go)")
    elif not r["gone"] and r["op"] > 0.1: bad("the splash mark is still opaque (opacity %.2f) 400 ms after the cover lifted" % r["op"])
    if errs: bad("page errors: %s" % errs[:2])
    ctx.close(); br.close()

print("PROBLEMS" if problems else "ALL OK")
sys.exit(1 if problems else 0)
