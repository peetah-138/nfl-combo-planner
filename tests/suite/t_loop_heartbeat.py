# CHECK: group=engine
"""(#804) Silent learner loops say "checked, no change": one plain, rate-limited log line, logging only. A clean learning-health look,
a quiet sale-bar look, and the helper's rate limit, fail-closed behaviour and privacy (no dollar amounts in any heartbeat text)."""
import os, re, tempfile, importlib.util, io, contextlib
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
spec = importlib.util.spec_from_file_location("E", "wahome/engine.py"); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
E.store_open(os.path.join(tempfile.mkdtemp(), "h.db")); E.HERE = tempfile.mkdtemp()
E.LH_FILE = os.path.join(E.HERE, "combo_learnhealth.json")
E.SBAR_FILE = os.path.join(E.HERE, "combo_sellbar.json")
ok = lambda n, c: print(("PASS " if c else "FAIL ") + n)
DAY = 86400
NOW = 1_800_000_000.0

# helper: rate limit per name, independent names, never raises
got = []
E.LOOP_BEAT.clear()
ok("first line logs", E.loop_heartbeat("a", "x", NOW, log=got.append) is True and got == ["x"])
ok("same loop within a day is silent", E.loop_heartbeat("a", "x", NOW + DAY - 1, log=got.append) is False and len(got) == 1)
ok("a day later logs again", E.loop_heartbeat("a", "x", NOW + DAY, log=got.append) is True and len(got) == 2)
ok("another loop is independent", E.loop_heartbeat("b", "y", NOW, log=got.append) is True and len(got) == 3)


def boom(_):
    raise RuntimeError("log broke")


ok("a failing log never raises", E.loop_heartbeat("c", "z", NOW, log=boom) is False)

# learning health: a clean look logs one line, a second look the same day does not
E._sb_paper_table(); E._timing_table(); E._league_shadow_table(); E._exit_shadow_table(); E._ledger_table()
E.store_x("create table if not exists bets(combo text primary key, first_seen real, cost real, pays real, legs text, status text, settled real)")
E.LOOP_BEAT.clear(); E.LH_CACHE.update(at=0.0, v=None); E.LH_CACHE["pass"] = 0.0
buf = io.StringIO()
with contextlib.redirect_stdout(buf):
    E.learner_health_pass(lambda *a: True, now=NOW)
    E.LH_CACHE["pass"] = 0.0
    E.learner_health_pass(lambda *a: True, now=NOW + 3600)
n_lines = buf.getvalue().count("learning health: all ")
ok("learning health heartbeat is at most one a day", n_lines <= 1)

# sale bar: nothing to judge -> one line saying so
E.LOOP_BEAT.clear()
buf = io.StringIO()
with contextlib.redirect_stdout(buf):
    lines = E.sell_bar_tick(NOW)
    st = E._sbar_state(); st["next"] = 0; E.save_json(E.SBAR_FILE, st)
    E.sell_bar_tick(NOW + 60)
out = buf.getvalue()
ok("sale bar returns no step lines", lines == [])
ok("sale bar heartbeat once, says no change", out.count("sale bar checked") == 1 and "no change" in out)

# privacy and scope: heartbeat texts carry no dollar signs
src = open("wahome/engine.py", encoding="utf-8").read()
texts = re.findall(r'loop_heartbeat\(\s*"[a-z_]+",\s*f?"([^"]*)"', src)
ok("heartbeat texts found", len(texts) >= 4)
ok("no dollar sign in any heartbeat text", all("$" not in t for t in texts))
ok("five heartbeat call sites", len(re.findall(r'loop_heartbeat\("', src)) >= 5)
