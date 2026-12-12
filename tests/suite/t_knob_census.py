# CHECK: group=engine
# Knob census (MEASURE ONLY): tools/knob_census.py reads the engine source (never runs it) and lists sell sinks, sell paths and fixed bars.
#  A  synthetic source: a sink, a caller, a bare-number bar, a named-constant bar and a .get default are found and classified
#  B  plumbing (clock ages, sizes) is separated from money bars; trivial 0/1 compares are ignored
#  C  the retirement order puts chooser-shadowed functions first, then fewest callers
#  D  the real engine: both sell sinks are found, the known decision functions are listed, and the census is deterministic
#  E  the tool imports no engine and opens nothing for writing
import os, io, contextlib, importlib.util, tempfile, traceback
REPO = os.environ.get("REPO") or os.path.abspath("../..")
ok = lambda n, c, *why: print(("PASS " if c else "FAIL ") + n + ("" if c or not why else f" {why}"))
SRC = os.path.join(REPO, "tools", "knob_census.py")
spec = importlib.util.spec_from_file_location("KC", SRC); KC = importlib.util.module_from_spec(spec); spec.loader.exec_module(KC)

FAKE = '''
TP_MIN_GAIN = 0.07
HOLD_AGE = 90
def g(k, d): return d
def post_sell(t): return {"action": "sell", "ticker": t}
def exit_policy(s):
    q = g("q_min", TP_MIN_GAIN)
    return q
def take_profit_reason(p):
    if p > 0.12 and p > 1: return "tp"
    return None
def auto_sell_now(t, now, at):
    exit_policy(t)
    if now - at > 90: return None
    if take_profit_reason(0.5): post_sell(t)
def cut_loss(t): post_sell(t)
def unrelated(): return 5
'''


def section(name, fn):
    try:
        fn()
    except Exception:
        print("FAIL " + name + " raised: " + traceback.format_exc().strip().splitlines()[-1])


def fake():
    p = os.path.join(tempfile.mkdtemp(), "eng.py")
    open(p, "w").write(FAKE)
    return KC.census(p)


def A():
    res = fake()
    rows = {r["function"]: r for r in res["paths"]}
    ok("A1 the sink is found", res["sinks"] == ["post_sell"], res["sinks"])
    ok("A2 callers of the sink are paths, the unrelated one is not", "auto_sell_now" in rows and "cut_loss" in rows and "unrelated" not in rows, sorted(rows))
    ok("A3 the decision functions below a path are listed as via", rows.get("exit_policy", {}).get("via") and rows.get("take_profit_reason", {}).get("via"), sorted(rows))
    kinds = {(b["kind"], b["name"] or b["text"][:8]) for b in rows["exit_policy"]["bars"]}
    ok("A4 a constant used as a .get/g() fallback is a default", ("default", "TP_MIN_GAIN") in kinds, kinds)
    lit = [b for b in rows["take_profit_reason"]["bars"] if b["kind"] == "literal"]
    ok("A5 a bare number is a literal bar and 1 is ignored", len(lit) == 1 and lit[0]["value"] == 0.12, lit)


def B():
    rows = {r["function"]: r for r in fake()["paths"]}
    age = [b for b in rows["auto_sell_now"]["bars"] if b["value"] == 90]
    ok("B1 a clock-age compare is plumbing", age and all(b["plumbing"] for b in age), age)
    ok("B2 hard() leaves out defaults and plumbing", KC.hard(rows["auto_sell_now"]) == [] and len(KC.hard(rows["take_profit_reason"])) == 1)


def C():
    rows = [{"function": "a", "bars": [{"kind": "fixed", "plumbing": False}], "callers": 1, "shadowed": False},
            {"function": "b", "bars": [{"kind": "fixed", "plumbing": False}], "callers": 9, "shadowed": True},
            {"function": "c", "bars": [{"kind": "fixed", "plumbing": False}], "callers": 0, "shadowed": False},
            {"function": "d", "bars": [{"kind": "default", "plumbing": False}], "callers": 0, "shadowed": True}]
    ok("C1 shadowed first, then fewest callers, defaults never ordered", [r["function"] for r in KC.order(rows)] == ["b", "c", "a"])


def D():
    eng = os.path.join(REPO, "nfl_combo_planner.py")
    a = KC.census(eng)
    b = KC.census(eng)
    ok("D1 both engine sell sinks are found", a["sinks"] == ["post_sell", "sell_single_now"], a["sinks"])
    names = {r["function"] for r in a["paths"]}
    ok("D2 the known sell decision functions are in the census", {"exit_policy", "take_profit_reason", "single_sell_reason", "smart_sell_singles", "auto_sell_now"} <= names, sorted({"exit_policy", "take_profit_reason", "single_sell_reason", "smart_sell_singles", "auto_sell_now"} - names))
    ok("D3 deterministic", KC.render(a) == KC.render(b))
    out = KC.render(a)
    ok("D4 RESULT lines present", all(t in out for t in ("RESULT knob_census_sinks", "RESULT knob_census_paths", "RESULT knob_census_bars", "RESULT knob_census_order")))
    with contextlib.redirect_stdout(io.StringIO()):
        rc_real = KC.main(["--engine", eng])
        rc_missing = KC.main(["--engine", os.path.join(tempfile.mkdtemp(), "no.py")])
    ok("D5 main runs and a missing file exits 2", rc_real == 0 and rc_missing == 2)


def E_():
    s = open(SRC, encoding="utf-8").read()
    ok("E1 no engine import, no write-mode open, no network", not any(t in s for t in ("importlib", "exec(", "eval(", "open(path, \"w\"", "urllib", "requests")))


for n, f in (("A", A), ("B", B), ("C", C), ("D", D), ("E", E_)):
    section(n, f)
