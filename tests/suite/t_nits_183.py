# CHECK: group=engine
"""Release 183 nits: (1) a score toast waits for a pending/showing celebration toast instead of replacing it; (2) the
"no notifier" line logs once per loop per process; (3) ACCT_CACHE bookkeeping (clear sets the two keys first; pop/popitem/
setdefault/del drop the partial combo record). Fakes only: no network, no orders."""
import os, sys, re, subprocess, importlib.util
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
sys.path.insert(0, "stub"); sys.path.insert(0, "run")
ok = lambda n, c: print(("PASS " if c else "FAIL ") + n)
SPA = os.path.join(os.path.abspath("wtest"), "spa")
rd = lambda n: open(os.path.join(SPA, n), encoding="utf-8").read()

# ---- (1) toast queue (pure helpers run under node, wiring checked in the source)
com = rd("common.js")
fn = re.search(r"function celebHold.*?\nfunction celebWait[^\n]*", com, re.S).group(0)
prog = "const S={};" + fn + r"""
const o=[celebWait()];
celebHold(1000);o.push(celebWait()>900&&celebWait()<=1000);
celebHold(200);o.push(celebWait()>900);          // a shorter hold never shortens a longer one
S.celebUntil=Date.now()-1;o.push(celebWait());   // expired
console.log(JSON.stringify(o));"""
r = subprocess.run(["node", "-e", prog], capture_output=True, text=True)
ok("1 celebHold/celebWait: none, holds, never shortened, expires", r.stdout.strip() == "[0,true,true,0]")
ok("1 streak, clean sheet and win toasts take the hold",
   "celebHold(TOAST_DELAY+5000)" in rd("streak.js") and "celebHold(TOAST_DELAY+5000)" in rd("clean.js") and "celebHold(5000)" in rd("cheer.js"))
mo = rd("moments.js")
ok("1 a score toast waits for the hold (at most SCORE_WAIT_MS, #194), other toasts wait for the whole slot",
   "celebWait()" in mo and "scoreWait()" in mo and "score=ev.kind==='score'" in mo and "later(0),w+250)" in mo
   and "alert=ev.kind==='alert'" in mo and "||alert?0:" in mo)   # (Release 171) an urgent alert never waits

# ---- (2) no notifier: once per loop per process
spec = importlib.util.spec_from_file_location("W", "wtest/combo_watcher.py")
W = importlib.util.module_from_spec(spec); spec.loader.exec_module(W)
LOG = []
W.log = lambda *a: LOG.append(" ".join(str(x) for x in a))
for _ in range(5):
    W.note_no_notifier("shadow")
ok("2 five rounds log one line", len(LOG) == 1 and W.NO_NOTIFIER["on"] is True)
W.note_no_notifier("rebuild"); W.note_no_notifier("rebuild")
ok("2 the other loop logs its own single line", len(LOG) == 2)

# ---- (3) ACCT_CACHE bookkeeping
spec = importlib.util.spec_from_file_location("E", "wahome/engine.py"); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
def arm():
    E.ACCT_PARTIAL.update(bets=[1], key="k", at=0.0, wall=0.0)
    return E.ACCT_WRITES["n"]
c = E.ACCT_CACHE
c.update(at=5, value=("v",)); c["extra"] = 1
n = arm(); c.clear()
ok("3 clear: at/value reset, extras gone, partial dropped, write counted",
   dict(c) == {"at": 0, "value": None} and E.ACCT_PARTIAL["bets"] is None and E.ACCT_WRITES["n"] == n + 1)
c["x"] = 1
for name, op in (("pop", lambda: c.pop("x")), ("popitem", lambda: c.popitem()), ("setdefault", lambda: c.setdefault("y", 2)),
                 ("del", lambda: c.__delitem__("y") if "y" in c else c.__delitem__("at"))):
    c["x"] = 1; n = arm(); op()
    ok(f"3 {name} drops the partial record and counts a write", E.ACCT_PARTIAL["bets"] is None and E.ACCT_WRITES["n"] == n + 1)
c.update(at=0, value=None)
ok("3 plain extra-key reads/writes elsewhere unchanged", c.get("at") == 0 and c["value"] is None)
print("nits 183 tests done")
