# CHECK: group=engine
"""Issue #797: a Results rebuild steps aside briefly while a tap waits for the account lock (res_yield), bounded so the rebuild is
never starved, and the build's passes call it. Timing only: what Results shows is unchanged."""
import os, importlib.util
REPO = os.environ.get("REPO") or os.path.abspath("../..")
ok = lambda n, c, *why: print(("PASS " if c else "FAIL ") + n + ("" if c or not why else f" {why}"))
src = open(os.path.join(REPO, "watcher/combo_watcher.py")).read()
spec = importlib.util.spec_from_file_location("W", os.path.join(REPO, "watcher/combo_watcher.py"))
W = importlib.util.module_from_spec(spec); spec.loader.exec_module(W)

class Clock:
    def __init__(self): self.t = 100.0; self.sleeps = 0
    def now(self): return self.t
    def sleep(self, s): self.t += s; self.sleeps += 1

c = Clock()
w = W.res_yield(lambda: 0, sleep=c.sleep, now=c.now)
ok("no tap waiting: no wait at all", w == 0 and c.sleeps == 0, w, c.sleeps)

c = Clock(); left = [3]
def waiting():
    left[0] -= 1
    return left[0] >= 0
w = W.res_yield(waiting, sleep=c.sleep, now=c.now)
ok("a tap that clears quickly: the rebuild waits only a few steps", c.sleeps == 3 and w < 1, w, c.sleeps)

c = Clock()
w = W.res_yield(lambda: 1, sleep=c.sleep, now=c.now)
ok("a tap that never clears: the wait is capped at RES_YIELD_S", W.RES_YIELD_S <= w < W.RES_YIELD_S + 0.2, w)
c = Clock()
w = W.res_yield(lambda: 1, sleep=c.sleep, now=c.now, limit=0.3)
ok("an explicit limit is honoured", 0.3 <= w < 0.5, w)
ok("the cap is short enough not to starve the rebuild", W.RES_YIELD_S <= 3)
# (#824g) counted from the parsed code (real calls of res_yield whose argument is a lambda returning ACT.waiting), not by
# matching source text, so a reformat or a mention in a comment/string cannot change the count
import ast
def _is_act_waiting_call(n):
    return (isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == "res_yield" and n.args
            and isinstance(n.args[0], ast.Lambda) and ast.unparse(n.args[0].body) == "ACT.waiting") if hasattr(ast, "unparse") else \
           (isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == "res_yield" and n.args
            and isinstance(n.args[0], ast.Lambda) and isinstance(n.args[0].body, ast.Attribute)
            and n.args[0].body.attr == "waiting" and getattr(n.args[0].body.value, "id", None) == "ACT")
n_calls = sum(1 for n in ast.walk(ast.parse(src)) if _is_act_waiting_call(n))
ok("the build's pass and both lock steps yield to ACT.waiting", n_calls == 3, n_calls)
ok("freshness rules untouched", W.RES_TTL_S == 25 and W.RES_FAIL_PAUSE_S == 30 and W.RES_STALE_FAIL_S == 6 * 3600)
