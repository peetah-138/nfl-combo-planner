# CHECK: group=page secs=20
"""Motion package 3 in a real browser: the sell button morph, the value flash and the Full auto card, drawn from the REAL css files on a
small synthetic page (no server, no data). With motion on, the done/refused/pending states of the sell buttons and the flash wash have an
animation; with prefers-reduced-motion or <html data-motion=off> every one of them has none (the end state shows at once). The text of a
flashed price is never touched. Display only."""
import os
from playwright.sync_api import sync_playwright
import pwcalm  # noqa: F401  (page tests default to calm; this test opts in per context)

SPA = os.path.join(os.path.abspath("wtest"), "spa")
css = "\n".join(open(os.path.join(SPA, f), encoding="utf-8").read() for f in ("app.css", "press.css", "motion_base.css", "motion_live.css", "fullauto.css"))
PAGE = """<!doctype html><html><head><meta charset=utf-8><meta name=viewport content="width=device-width"><style>%s</style></head><body>
<main id=main><button id=sssell class="btn yes fb-ok"><i>x</i>Sold</button><button id=sellgo class="btn fb-bad">Sell</button>
<button id=pend class="btn yes fb-pend">...</button><div class=sacts><button id=acts class="btn yes fb-ok">Sell</button></div>
<span id=px class="num offer mlf mlf-up">52c</span><span id=pd class="num offer mlf mlf-dn">48c</span>
<div class="card fa fain" id=fa data-fa=run><h3>Full auto <span class=tag>On</span></h3></div></main></body></html>""" % css
ok = lambda n, c, info=None: print(("PASS " if c else "FAIL ") + n + ("" if c or info is None else f"  ({info})"))

Q = """() => { const g=(s,p)=>getComputedStyle(document.querySelector(s),p||null).animationName;
 return {ok:g('#sssell'),chk:g('#sssell i'),bad:g('#sellgo'),pend:g('#pend'),acts:g('#acts'),up:g('#px','::after'),dn:g('#pd','::after'),fa:g('#fa'),
 txt:[document.querySelector('#px').textContent,document.querySelector('#pd').textContent]}; }"""

with sync_playwright() as p:
    b = p.chromium.launch()
    res = {}
    for name, kw, off in (("on", {"motion": True}, False), ("reduced", {"reduced_motion": "reduce"}, False), ("off", {"motion": True}, True)):
        ctx = b.new_context(viewport={"width": 390, "height": 844}, **kw)
        pg = ctx.new_page()
        pg.set_content(PAGE)
        if off:
            pg.evaluate("document.documentElement.dataset.motion='off'")
        res[name] = pg.evaluate(Q)
        ctx.close()
    b.close()

on, red, off = res["on"], res["reduced"], res["off"]
ok("motion on: the sell button done state pops, its check scales in, a refusal shakes, working settles, the Live single card's button too",
   (on["ok"], on["chk"], on["bad"], on["pend"], on["acts"]) == ("mlok", "mlchk", "mlno", "mlsettle", "mlok"), on)
ok("motion on: a gain flashes warm, a drop flashes calm, and the Full auto card enters", (on["up"], on["dn"], on["fa"]) == ("mlwash", "mlwash", "fain"), on)
ok("the flashed prices keep their true text", on["txt"] == ["52c", "48c"], on["txt"])
for label, r in (("prefers-reduced-motion", red), ("data-motion=off", off)):
    ok("%s: every one of those animations is none (end state at once)" % label,
       all(r[k] == "none" for k in ("ok", "chk", "bad", "pend", "acts", "up", "dn", "fa")), r)
