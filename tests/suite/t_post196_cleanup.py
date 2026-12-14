# CHECK: group=engine
# Post-release-196 cleanup (reviews of #1196/#1197 and the 196 release):
#  A  epc_gate: after the backstop hands a look to the caller's clock, the evidence clock restarts (it used to stay stale for good)
#  B  a double down's exploration spend sits under its own `t|dd` key, and its release drops only that key
#  C  a busy file lock makes the guarded callers fail closed with a count-only line, never a crash
#  D  source scans: the watcher day bar, the settings copy, the app pieces (theme shadows, keyboard scrub, share Done, Games refetch)
import os, io, time, importlib.util, tempfile, contextlib
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
ok = lambda n, c, *why: print(("PASS " if c else "FAIL ") + n + ("" if c or not why else f" {why}"))
spec = importlib.util.spec_from_file_location("E", "wahome/engine.py"); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
E.store_open(os.path.join(tempfile.mkdtemp(), "h.db")); E.HERE = tempfile.mkdtemp()
rd = lambda p: open(p, encoding="utf-8").read()
ENG, WAT = rd("wahome/engine.py"), rd("wtest/combo_watcher.py")
SPA = lambda f: rd("wtest/spa/" + f)
NOW = time.time()

# A
E.EPC["mark"].clear(); E.EPC["at"].clear()
E.epc_on = lambda: True; E.sb_epc_cum = lambda now: 10
ok("A1 first look runs", E.epc_gate("p196", NOW, 1, 60, 3600) is True)
ok("A2 inside the floor waits", E.epc_gate("p196", NOW + 10, 1, 60, 3600) is False)
ok("A3 past the backstop the caller's clock decides", E.epc_gate("p196", NOW + 7200, 1, 60, 3600) is None)
ok("A4 and the evidence clock restarted at that look", E.EPC["at"]["p196"] == NOW + 7200 and E.EPC["mark"]["p196"] == 10)
ok("A5 so pacing is back on right after (floor waits again)", E.epc_gate("p196", NOW + 7210, 1, 60, 3600) is False)

# B
E.CH_GRAD["pend"] = []
E.chooser_grad_spend("T1", 2.0, NOW, kind="dd"); E.chooser_grad_spend("T1", 3.0, NOW)
keys = sorted(x[1] for x in E.CH_GRAD["pend"])
ok("B1 two charges on one combo sit under two keys", keys == ["T1", "T1|dd"], keys)
E.chooser_grad_release("T1")
ok("B2 a sale's release leaves the double down's charge", [x[1] for x in E.CH_GRAD["pend"]] == ["T1|dd"])
E.chooser_grad_release("T1", kind="dd")
ok("B3 the double down's own release drops it", E.CH_GRAD["pend"] == [])
ok("B4 the double down path uses kind=dd for spend and release",
   'chooser_grad_spend(t, s, now, kind="dd")' in ENG and 'chooser_grad_release(t, kind="dd")' in ENG)

# C
E.FILE_LOCK_WAIT = 0.2
E.LCS_FILE = os.path.join(tempfile.mkdtemp(), "lcs.json"); E.IDEA_DISMISS = os.path.join(tempfile.mkdtemp(), "idea.json")
n0 = E.LOCK_BUSY["n"]
buf = io.StringIO()
with contextlib.redirect_stdout(buf):
    with E.file_lock(E.LCS_FILE), E.file_lock(E.IDEA_DISMISS):
        r1 = E.lcs_undo("nfl")
        r2 = E.idea_undismiss(everything=True)
out = buf.getvalue()
ok("C1 a busy lock: lcs_undo fails closed, no raise", r1 is None)
ok("C2 a busy lock: idea undismiss fails closed with an empty answer", r2 == {"n": 0}, r2)
ok("C3 each skip is counted", E.LOCK_BUSY["n"] == n0 + 2, E.LOCK_BUSY["n"])
ok("C4 the log lines carry the count and no path", out.count("file lock busy") == 2 and "lcs.json" not in out and "idea.json" not in out and "so far" in out, out)
ok("C5 free again, it works", E.lcs_undo("nfl") in (0, None) and E.idea_undismiss(everything=True) == {"n": 0})
def boom(): raise ValueError("x")
try:
    E.lock_safe(None, "x")(boom)(); ok("C7 other errors pass through", False)
except ValueError:
    ok("C7 other errors pass through", True)

# D
ok("D1 the watcher day bar cannot raise on an unknown status", 'dd[x["status"]] += 1' not in WAT.replace('if x["status"] in dd:', '').replace('                    dd[x["status"]] += 1', '') and 'if x["status"] in dd' in WAT)
st = SPA("settings.js")
ok("D2 the new toggle copy is plain English", not any(b in st for b in ("pooled evidence gate", "evidence-scaled", "win-chance blend", "Turn off evidence pacing")))
ok("D3 shadows follow the app theme, not only the phone", ":where(:root[data-theme=light])" in SPA("polish5.css") and ":where(:root:not([data-theme=dark]))" in SPA("polish5.css"))
ok("D4 chart points reachable by keyboard", "ArrowLeft" in SPA("game_tabs.js") and 'tabindex="0"' in SPA("charts.js"))
ok("D5 share Done returns to the closed-bet page", "shcDone()" in SPA("moments.js") and "S.shcBack" in SPA("moments.js"))
ok("D6 the other-games strip refetches when older than a minute", "60000" in SPA("game.js") and "S.gamesAt" in SPA("game.js") and "S.gamesAt" in SPA("common.js"))
