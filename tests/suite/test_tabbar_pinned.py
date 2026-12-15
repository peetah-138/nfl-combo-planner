# CHECK: group=page secs=30
"""The bottom tab bar stays pinned to the bottom of the screen on a phone. An iPhone can leave the layout that position:fixed uses
stale (after the keyboard, after the Home Screen app is resumed, while the address bar collapses), so the bar floated up the screen
with the page showing below it. Checked on a phone (390x844, touch): the bar sits flush with the bottom; when its placement is
forced 300px too high it is brought back down (measured, not from innerHeight); a keyboard (shorter visible area) does NOT move it;
an absurd gap is ignored; the correction clears once the placement is right again. Prints PROBLEMS."""
exec(open("test_settings.py").read().split("with sync_playwright() as pw:")[0])
problems = []
def bad(m): problems.append(m); print("PROBLEM:", m)
GAP = "(()=>{const r=document.getElementById('tabbar').getBoundingClientRect();return Math.round(innerHeight-r.bottom);})()"
with sync_playwright() as pw:
    br = pw.chromium.launch()
    ctx = br.new_context(viewport={"width": 390, "height": 844}, color_scheme="dark", has_touch=True)
    pg = ctx.new_page(); errs = []; pg.on("pageerror", lambda e: errs.append(str(e))); pg.on("dialog", lambda d: d.dismiss())
    pg.add_init_script("if(!sessionStorage.getItem('k')){localStorage.clear();sessionStorage.setItem('k','1');}localStorage.setItem('cw_view','live')")
    __import__("upwait").open_app(pg, B, hold=False)
    time.sleep(3)
    g0 = pg.evaluate(GAP); print("flush at start:", g0)
    if abs(g0) > 1: bad(f"the tab bar isn't flush with the bottom to begin with: {g0}px")
    # stale layout: the fixed bar is placed 300px too high (what the iPhone did)
    pg.add_style_tag(content=".tabbar{bottom:300px!important}"); time.sleep(.3)
    g1 = pg.evaluate(GAP)
    if g1 < 290: bad(f"the test could not lift the bar: {g1}")
    pg.evaluate("tbSet({height:innerHeight,offsetTop:0})"); time.sleep(.3)
    g2 = pg.evaluate(GAP); print("lifted", g1, "-> after tbSet", g2, "tbo", pg.evaluate("S.tbo"))
    if abs(g2) > 2: bad(f"a bar lifted by a stale layout isn't brought back to the bottom: {g1} -> {g2}")
    # the real (timer) path also fixes it, with no hand-fed reading: two readings in a row
    pg.evaluate("S.tbo=0;document.documentElement.style.setProperty('--tbo','0px')"); time.sleep(.2)
    ok = False
    for _ in range(25):
        time.sleep(.2)
        if abs(pg.evaluate(GAP)) <= 2: ok = True; break
    if not ok: bad("the page's own timer never brought a lifted bar back down")
    # an absurd gap (more than most of the screen) is not chased
    pg.add_style_tag(content=".tabbar{bottom:790px!important}"); time.sleep(.2)
    pg.evaluate("tbSet({height:innerHeight,offsetTop:0})")
    if pg.evaluate("S.tbo") != 0: bad("an absurd gap was chased")
    pg.add_style_tag(content=".tabbar{bottom:0!important}"); time.sleep(.2)       # placed right again (the lift above is over)
    # the keyboard: shorter visible area -> the bar is left alone
    pg.evaluate("tbSet({height:innerHeight-300,offsetTop:0})")
    if pg.evaluate("S.tbo") != 0: bad("the keyboard moved the bar")
    # placement right again -> no leftover correction
    pg.add_style_tag(content=".tabbar{bottom:0!important}"); time.sleep(.2)
    pg.evaluate("tbSet({height:innerHeight,offsetTop:0})"); time.sleep(.2)
    g3 = pg.evaluate(GAP); t3 = pg.evaluate("S.tbo")
    if abs(g3) > 1 or t3 != 0: bad(f"a leftover correction after the layout recovered: gap {g3}, tbo {t3}")
    if errs: bad(f"JS errors {errs[:3]}")
    ctx.close(); br.close()
print("PROBLEMS: " + " | ".join(problems) if problems else "all tab bar checks passed")
