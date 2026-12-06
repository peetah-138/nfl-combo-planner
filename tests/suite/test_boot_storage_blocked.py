# CHECK: group=page secs=30
"""Issue #177: the phone app must boot when the browser throws on EVERY localStorage / sessionStorage call (some private windows, blocked
site data). Before the fix common.js read localStorage while building the top-level state object, so the whole script died with
"Cannot access 'S' before initialization". Here all storage calls throw; the app must show its main view with no uncaught page errors, and
tapping through the tabs must still work (settings just don't stick). Scripted answers only. Prints PROBLEMS on any failure."""
import sys, os, time, threading, json
exec(open("test_webapp_pw.py").read().split('sys.argv = ["combo_watcher.py", "--webapp"]')[0])
sys.argv = ["combo_watcher.py", "--webapp"]
import importlib.util
spec = importlib.util.spec_from_file_location("W", "wtest/combo_watcher.py")
W = importlib.util.module_from_spec(spec); spec.loader.exec_module(W)
threading.Thread(target=W.webapp_main, daemon=True).start(); __import__("upwait").wait_up()
B = "http://127.0.0.1:" + os.environ.get("CW_WEBAPP_PORT", "8766")
BLOCK = """(()=>{const bad=()=>{throw new DOMException('blocked','SecurityError')};
for(const C of [Storage]){for(const m of ['getItem','setItem','removeItem','clear','key'])C.prototype[m]=bad;}
for(const n of ['localStorage','sessionStorage']){try{Object.defineProperty(window,n,{get:bad,configurable:true})}catch(e){}}})()"""
from playwright.sync_api import sync_playwright
probs = []
with sync_playwright() as pw:
    br = pw.chromium.launch()
    pg = br.new_page(viewport={"width": 390, "height": 844}, color_scheme="dark", has_touch=True, is_mobile=True)
    errs = []; pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.add_init_script(BLOCK)
    pg.goto(B + "/app"); time.sleep(5)
    try:
        blocked = pg.evaluate("()=>{try{localStorage.getItem('x');return false}catch(e){return true}}")
    except Exception as e:
        blocked = False
    if not blocked:
        probs.append("test setup: storage was not actually blocked")
    booted = pg.evaluate("()=>typeof S==='object'&&!!S&&typeof go==='function'")
    print("booted:", booted)
    if not booted:
        probs.append("the app did not boot (S / go() missing)")
    else:
        shown = pg.evaluate("()=>{const a=document.getElementById('app')||document.body;return (a.innerText||'').trim().length}")
        print("text on screen:", shown)
        if shown < 20:
            probs.append("the main view is empty")
        for v in ("build", "live"):
            pg.evaluate("v=>go(v)", v); time.sleep(1.5)
        if pg.evaluate("()=>S.view") != "live":
            probs.append("switching tabs did not work with storage blocked")
    print("errs:", errs)
    if errs:
        probs.append("uncaught page errors: %r" % errs)
    br.close()
if probs:
    print("PROBLEMS:", probs)
