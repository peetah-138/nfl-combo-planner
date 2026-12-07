# CHECK: group=engine
# Characterization of `_one_per_combo` (one row per combo, earliest quote kept). It has ONE call site today: the edge-decay check for
# a "bar" (`_edge_decay_check`). `ap_gate` and `ap_chal_rows` do NOT use it and count every quote. This file pins both facts so a
# later change to either is a deliberate, measured one (see docs/changes/one-per-combo-dedupe.md). Pure functions only, no Kalshi.
import os, importlib.util
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
spec = importlib.util.spec_from_file_location("E", "wahome/engine.py"); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
ok = lambda n, c, *x: print(("PASS " if c else "FAIL ") + n + ("" if c or not x else "  " + repr(x[0])))


def row(k, leg, d=1.0, pct=60.0, cut=50.0, s=10.0):
    return {"k": k, "d": d, "s": s, "pct": pct, "cut": cut, "leg": leg}


ids = lambda rs: [r["k"] for r in rs]
rs = [row(5, "A|B"), row(1, "A|B"), row(3, "C|D"), row(2, None), row(4, None), row(None, "C|D"), row(9, "A|B")]
out = E._one_per_combo(rs)
ok("keeps the earliest quote of each leg set, sorted by time (missing time counts as 0)", ids(out) == [None, 1, 2, 4], ids(out))
ok("rows with no leg set each count alone", sum(1 for r in out if r["leg"] is None) == 2)
ok("empty in, empty out", E._one_per_combo([]) == [])
ok("input list is not changed", ids(rs) == [5, 1, 3, 2, 4, None, 9], ids(rs))
ok("stable for equal times: first in input order wins", ids(E._one_per_combo([row(1, "X", d=7.0), row(1, "X", d=8.0)])) == [1]
   and E._one_per_combo([row(1, "X", d=7.0), row(1, "X", d=8.0)])[0]["d"] == 7.0)
ok("rows without a leg key at all count alone", len(E._one_per_combo([{"k": 1}, {"k": 2}])) == 2)

# ap_gate counts every quote (no one-per-combo): the same losing combo quoted min_n times meets the minimum sample and passes the gate
# today. Deduped to one row it would not. That difference is exactly why deduping the gate is its own measured change.
passes = lambda rs_, v: [r["pct"] >= r["cut"] + v - 1e-9 for r in rs_]
mn = E.AP_REG["bar"]["min_n"]("bar")
same = [row(float(i), "A|B", d=-2.0, pct=55.0, cut=0.0) for i in range(mn)]
a = E.ap_gate("bar", "bar:nba", same, passes, 0.0, 60.0, 0)
b = E.ap_gate("bar", "bar:nba", E._one_per_combo(same), passes, 0.0, 60.0, 0)
ok("ap_gate today: quotes of one combo count separately and pass the gate", a[0] is True and round(a[2], 6) == 2.0, (a[0], a[2]))
ok("(contrast) the same rows deduped would NOT pass: a different step timing", b[0] is False, (b[0], b[2]))
ds = E._fal_ds(same, passes, 0.0, 60.0)
ok("_fal_ds (what ap_gate and ap_chal_rows read) has one entry per quote", len(ds) == mn and all(abs(d - 2.0) < 1e-9 for _, d, _ in ds), len(ds))
import inspect
src = inspect.getsource(E)
ok("_one_per_combo has exactly two call sites (the bar branch of _edge_decay_check and the bar count in _ap_fresh_n, #189)", src.count("_one_per_combo(") == 3, src.count("_one_per_combo("))
ok("ap_gate and ap_chal_rows do not call it", "_one_per_combo" not in inspect.getsource(E.ap_gate) + inspect.getsource(E.ap_chal_rows))
print("one_per_combo pin done")
