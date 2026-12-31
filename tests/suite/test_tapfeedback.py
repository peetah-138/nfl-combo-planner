# CHECK: group=page secs=30
# Every tap answers at once: Keep and "Show again" spin while the Mac answers, a second tap sends nothing, and a Mac that
# can't be reached says so.
exec(open("test_sweep.py").read().split("with sync_playwright() as pw:")[0])
ok = lambda n, c, *why: print(("PASS " if c else "FAIL ") + n + ("" if c or not why else f" {why}"))
with sync_playwright() as pw:
    br = pw.chromium.launch()
    ctx = br.new_context(viewport={"width": 390, "height": 844})
    pg = ctx.new_page(); errs = []; pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.goto(B + "/app"); pg.wait_for_function("typeof act==='function'&&typeof S!=='undefined'")
    pg.evaluate("""()=>{window.__n=0;window.__go=null;const real=window.fetch.bind(window);window.fetch=(u,o)=>{if(String(u).includes('/app/api/act')&&/"(keep|idea_undo)"/.test((o&&o.body)||'')){window.__n++;
      return new Promise((res,rej)=>{window.__go=[res,rej];});}return real(u,o);};
      for(const [id,f] of [['k',"act('keep','T',this)"],['r','ideasRestore(this)']]){const b=document.createElement('button');b.id=id;b.className='btn';b.textContent='Keep';b.setAttribute('onclick',f);
       b.style.cssText='position:fixed;left:20px;top:'+(id==='k'?200:300)+'px;z-index:999';document.body.appendChild(b);}}""")
    for i, name in (("k", "Keep"), ("r", "Show again")):
        pg.evaluate("window.__n=0")
        pg.click("#" + i)
        ok(f"{name}: spins at once", pg.evaluate(f"!!document.querySelector('#{i} .spin')&&document.getElementById('{i}').disabled"))
        pg.evaluate(f"document.getElementById('{i}').click()")
        ok(f"{name}: a second tap sends nothing", pg.evaluate("window.__n") == 1)
        pg.evaluate("window.__go[1](new Error('down'))")
        pg.wait_for_function(f"!document.querySelector('#{i} .spin')")
        ok(f"{name}: an unreachable Mac is said", pg.evaluate(f"!document.getElementById('{i}').disabled&&document.getElementById('toast').textContent.includes(\"Couldn\")"))
    ok("no page errors", not errs, errs)
    br.close()
