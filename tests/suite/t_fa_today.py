# CHECK: group=engine
# The Live "Today" strip's full-auto line (fa_today_view): read-only, numbers from fa_check, plain state, never raises.
import os, tempfile, importlib.util
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
spec = importlib.util.spec_from_file_location("E", "wahome/engine.py"); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
E.store_open(os.path.join(tempfile.mkdtemp(), "h.db"))
E.HERE = tempfile.mkdtemp()
ok = lambda n, c: print(("PASS " if c else "FAIL ") + n)
base = {"day": "2026-11-25", "on": True, "spent": 14.0, "cap": 30.0, "loss_today": 0.0, "blockers": [], "brake": None}
E.fa_check = lambda *a, **k: dict(base)
E._fa_rows = lambda now, days=1: []
v = E.fa_today_view()
ok("running: state run, spent and cap passed through", v and v["state"] == "run" and v["spent"] == 14.0 and v["cap"] == 30.0 and v["bought"] == 0)
E.fa_check = lambda *a, **k: dict(base, spent=135.0, spent_shown=20.0, hedge_unreadable=True)
w = E.fa_today_view()
ok("an unreadable hedge record: the real spend and the flag, never the stand-in", w["spent"] == 20.0 and w["hedge_unreadable"] is True)
ok("a readable one carries no flag", E.fa_check is not None and (setattr(E, "fa_check", lambda *a, **k: dict(base)) or E.fa_today_view()["hedge_unreadable"] is False))
E.fa_check = lambda *a, **k: dict(base, on=False)
ok("off: state off", E.fa_today_view()["state"] == "off")
E.fa_check = lambda *a, **k: dict(base, blockers=["Today's spending cap is used up"])
ok("blocked: state wait", E.fa_today_view()["state"] == "wait")
E.fa_check = lambda *a, **k: dict(base, brake={"why": "x"}, blockers=["Paused itself after losses"])
w = E.fa_today_view()
ok("a brake is shown as paused, and its own blocker line does not double it", w["paused"] and w["state"] == "wait")
E.fa_check = lambda *a, **k: dict(base)
live_state = sorted(E.PANEL_LIVE)[0]
E._fa_rows = lambda now, days=1: [("2026-11-25", {"state": live_state}), ("2026-11-24", {"state": live_state}), ("2026-11-25", {"state": "zzz-not-live"})]
ok("bought counts only today's live panel bets", E.fa_today_view()["bought"] == 1)
def boom(*a, **k): raise RuntimeError("x")
E.fa_check = boom
ok("an error gives None, never raises", E.fa_today_view() is None)
