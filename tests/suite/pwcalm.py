"""Page tests run with animations OFF by default (motion round 3). Importing this module (upwait does, and so does every page test)
patches Playwright's Browser.new_context / new_page once: a context gets reduced_motion="reduce" unless the test asked for something
else, plus <html data-motion="off"> at document start (the app's own kill switch; the JS gate Motion.ok() and the css both honour it).
A SMALL set of dedicated motion tests opt back in with reduced_motion="no-preference" (or motion=True) and assert only end states and
classes, never timing. Nothing here touches the app."""

# Tests that exercise motion itself, or the haptic switches (those are off under reduced motion). They opt back in; the rest run calm.
MOTION_TESTS = {"test_batch_e_ui", "test_buildbuttons", "test_buildlayout", "test_flipleg", "test_fun1_ui", "test_gametabs",
                "test_gtabscroll", "test_haptics", "test_hsw", "test_ideas2", "test_makeover2", "test_motion", "test_motion_build", "test_motion_shell", "test_newversion",
                "test_pbptabs", "test_pctchange", "test_polish_c_ui", "test_settings_scroll", "test_singlebuy_ui", "test_smallwins_ui", "test_trade_ticker"}

# Money buttons need a press and hold on the phone (hold.js). Page tests press them with a plain click, so it is off unless a test
# is about holding and says so (hold=True on new_context / new_page).
TAP_JS = "window.__holdOff=1"   # not localStorage: many tests clear it

OFF_JS = "(function s(){try{var d=document.documentElement;if(d)d.dataset.motion='off';else setTimeout(s,0);}catch(e){}})()"


def apply():
    try:
        from playwright.sync_api import Browser
    except Exception:
        return
    if getattr(Browser.new_context, "_cw_calm", False):
        return
    real_ctx, real_page = Browser.new_context, Browser.new_page

    def _opts(kw):
        import os, sys
        me = os.path.splitext(os.path.basename(getattr(sys.modules.get("__main__"), "__file__", "") or sys.argv[0] or ""))[0]
        motion = bool(kw.pop("motion", False)) or kw.get("reduced_motion") == "no-preference" or me in MOTION_TESTS
        if motion:
            kw.setdefault("reduced_motion", "no-preference")   # a test's own explicit "reduce" case is kept
        else:
            kw.setdefault("reduced_motion", "reduce")
        return motion

    def new_context(self, *a, **kw):
        hold = kw.pop("hold", False)
        motion = _opts(kw)
        ctx = real_ctx(self, *a, **kw)
        if not hold:
            ctx.add_init_script(TAP_JS)
        if not motion:
            ctx.add_init_script(OFF_JS)
        return ctx

    def new_page(self, *a, **kw):
        hold = kw.pop("hold", False)
        motion = _opts(kw)
        pg = real_page(self, *a, **kw)
        if not hold:
            pg.context.add_init_script(TAP_JS)
        if not motion:
            pg.context.add_init_script(OFF_JS)
        return pg

    new_context._cw_calm = True
    Browser.new_context, Browser.new_page = new_context, new_page


apply()
