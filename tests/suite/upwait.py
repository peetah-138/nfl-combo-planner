# Page tests start the web app in a thread and then open it. They used to wait a fixed 3 s, but the web app loads
# the whole engine before it listens, and on a busy runner that can take longer: the first page.goto then hit a
# closed port ("connection refused", a traceback, a failed test). wait_up() waits for the port itself (up to `secs`),
# and never less than the old 3 s, so nothing that relied on those 3 s changes.
import os, socket, time
import pwcalm  # noqa: F401  (page tests default to animations OFF; see pwcalm.py)


# A page's first load can take far longer than Playwright's 30 s on a loaded runner (the web app loads the whole engine
# in the background), and a load that dies on a closed port or a timeout used to fail a whole test with a traceback.
# Every page test goes through wait_up(), so this module patches Page.goto once: 60 s per try, and up to 3 tries on a
# timeout or a refused connection. A page that really cannot load still fails, after the last try, with the real error.
def _harden_goto():
    try:
        from playwright.sync_api import Page
    except Exception:
        return
    if getattr(Page.goto, "_cw_retry", False):
        return
    real = Page.goto

    def goto(self, url, **kw):
        kw.setdefault("timeout", 60000)
        for k in range(3):
            try:
                return real(self, url, **kw)
            except Exception as e:
                m = str(e)
                if k == 2 or not ("Timeout" in m or "ERR_CONNECTION" in m or "ERR_EMPTY_RESPONSE" in m):
                    raise
                time.sleep(1 + k)
    goto._cw_retry = True
    Page.goto = goto


_harden_goto()


def wait_up(secs=90, at_least=3.0, port=None):
    port = int(port or os.environ.get("CW_WEBAPP_PORT", "8766"))
    t0 = time.time()
    while time.time() - t0 < secs:
        s = socket.socket()
        s.settimeout(1)
        try:
            if s.connect_ex(("127.0.0.1", port)) == 0:
                break
        finally:
            s.close()
        time.sleep(.1)
    else:
        print("PROBLEMS: the web app never started listening on port %d within %ds" % (port, secs), flush=True)
    time.sleep(max(0.0, at_least - (time.time() - t0)))


# Counts the page's requests in flight from before its own script runs (so the boot load counts too). Install it
# with pg.add_init_script(upwait.COUNT_FETCHES) before pg.goto; go_and_hold() then waits for them as well.
COUNT_FETCHES = """(()=>{const F=window.fetch;window.__fx=0;
  window.fetch=function(...a){window.__fx++;let p;try{p=F.apply(this,a)}catch(e){window.__fx--;throw e}
    return p.then(r=>{const j=r.json.bind(r),t=r.text.bind(r),end=x=>{window.__fx--;return x};let done=false;
      const once=f=>(...b)=>f(...b).then(x=>{if(!done){done=true;end()}return x},e=>{if(!done){done=true;end()}throw e});
      r.json=once(j);r.text=once(t);setTimeout(()=>{if(!done){done=true;end()}},15000);return r},
     e=>{window.__fx--;throw e});};})()"""


def quiet(pg, js="true", secs=60, still=0.5):
    """Waits until `js` holds, no counted request is in flight and no counted load() is running, steadily for
    `still` seconds (a request's body is read in a later step, so one instant of quiet isn't enough)."""
    cond = "(%s)&&!(window.__fx>0)&&!(window.__loads>0)" % js
    t0, since = time.time(), None
    while time.time() - t0 < secs:
        try:
            okay = pg.evaluate(cond)
        except Exception:
            okay = False
        if okay:
            since = since or time.time()
            if time.time() - since >= still:
                return True
        else:
            since = None
        time.sleep(.05)
    return False


def go_and_hold(pg, view, secs=60):
    """Opens `view`, waits until the page's own loads have finished (the boot load included, when COUNT_FETCHES is
    installed), then stops the page refreshing itself, so data a test draws in next is never overwritten by a load
    still on its way (a fixed sleep before `window.load=async()=>{}` lost that race on a slow runner)."""
    pg.wait_for_function("typeof window.load==='function'&&typeof S==='object'", timeout=secs * 1000)
    pg.evaluate("""(()=>{if(window.__ldw){window.load=window.__ldw;return;}const L=window.load;window.__loads=0;window.__done=0;
      window.load=window.__ldw=async(...a)=>{window.__loads++;try{return await L(...a)}finally{window.__loads--;window.__done++}};})()""")
    n0 = pg.evaluate("window.__done")
    pg.evaluate("S.resAt=0")    # the page skips re-asking Results within 20 s of an answer (perf); a test that calls this wants a real load
    pg.evaluate("v=>go(v)", view)
    ok = quiet(pg, "window.__done>%d&&S.view===%s" % (n0, repr(view)), secs)
    if not ok:
        print("PROBLEMS: the %s page never finished loading" % view, flush=True)
    pg.evaluate("window.load=async()=>{}")
    return ok


def instrument(pg):
    """Counts the page's own load() calls (window.__loads / __done) without stopping them. Safe to call twice."""
    pg.evaluate("""(()=>{if(window.__ldw){return;}const L=window.load;window.__loads=0;window.__done=0;
      window.load=window.__ldw=async(...a)=>{window.__loads++;try{return await L(...a)}finally{window.__loads--;window.__done++}};})()""")


def open_app(pg, B, view=None, hold=True, secs=60):
    """The one way to open the app and have it SETTLED: installs the request counter, loads /app (retrying a slow or
    refused load), waits until the page's own script is ready, then waits for the boot loads to finish. With hold=True
    (the default) it also stops the page refreshing itself, so nothing a test draws or sets in S is overwritten by a
    load still on its way; with hold=False the page keeps polling, but the boot loads are over before the test starts
    (a fixed sleep after goto lost that race on a slow runner). `view` is the page opened first (default: the one the
    app chose)."""
    pg.add_init_script(COUNT_FETCHES)
    pg.goto(B + "/app")
    pg.wait_for_function("typeof window.load==='function'&&typeof S==='object'&&typeof go==='function'", timeout=secs * 1000)
    if hold:
        return go_and_hold(pg, view or pg.evaluate("S.view||'build'"), secs)
    instrument(pg)
    okay = quiet(pg, "true", secs)
    if not okay:
        print("PROBLEMS: the page never finished its first load", flush=True)
    return okay
