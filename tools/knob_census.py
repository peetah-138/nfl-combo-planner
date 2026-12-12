#!/usr/bin/env python3
"""Knob and sell-path census (North Star PR 7, issue #1181). Offline, READ-ONLY, MEASURE ONLY.

    python3 tools/knob_census.py [--engine nfl_combo_planner.py] [--max-depth 3] [--decision-depth 2] [--json] [--bars N]

Reads the engine's SOURCE (never imports or runs it, never opens a database, never calls Kalshi) and prints, in plain text:

  1. the SELL SINKS: the functions that build a sell order for Kalshi (a dict with "action": "sell").
  2. the SELL PATHS: every function that reaches a sink through plain calls within --max-depth calls (reverse call graph; default
     3), with its depth and how many callers it has, so a bar's blast radius is visible. Plus the DECISION functions those
     paths call whose names say they decide a sale (exit, profit, loss, cut, hedge, ride, trail, floor, chooser ...), to
     --decision-depth calls down, because the bars usually sit there (exit_policy, take_profit_reason).
  3. the BARS inside those functions, in three kinds: `literal` (a comparison against a bare number other than 0, 1, -1),
     `fixed` (a module-level UPPER constant used as is), and `default` (an UPPER constant used as the fallback of a
     `.get(key, CONST)` / `g(key, CONST)` read: self-tuning may override it, so it is a tunable's resting value, not a hard bar).
     A bar read from a setting, the Autopilot or the chooser's posterior is not listed.
  4. a RECOMMENDED RETIREMENT ORDER over the `literal` and `fixed` bars (a `default` is already on the way to a learned value):
     functions the chooser already shadows first (it has counterfactual data to move a bar onto the live posterior), then by
     fewest callers (smallest blast radius), then by most hard bars per function.

The census is a map for a human, not a verdict: it cannot tell how often a bar decides a sale (the proof board and the chooser
reports measure that) and it follows plain `name(...)` calls only, so a path through a callback or a dict of functions is
missed (it errs toward fewer paths, never toward inventing one). Retiring any bar is a separate, money-gated change.

Ends with RESULT lines: knob_census_sinks, knob_census_paths, knob_census_bars, knob_census_order.
"""
import argparse
import ast
import collections
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_ENGINE = os.path.join(os.path.dirname(HERE), "nfl_combo_planner.py")
TRIVIAL = (0, 1, -1)                      # comparing with these is a sign / presence test, not a tuned bar
# The functions the chooser reports a counterfactual for today (its shadow rows compare a chooser action with what the rules
# did), so a bar inside one of them can be moved onto the posterior with evidence in hand.
CHOOSER_SHADOWED = ("take_profit_reason", "exit_policy", "single_sell_reason", "cut_loss_single_check", "fs_exit_decision",
                    "smart_sell_singles", "auto_sell_now", "inplay_exit_ok", "hedge_beats", "hedge_guard")


def load(path):
    with open(path, encoding="utf-8") as f:
        return ast.parse(f.read(), path)


def numeric(node):
    """The float of a bare number node (negatives included), or None."""
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
        v = numeric(node.operand)
        return None if v is None else -v
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
        return float(node.value)
    return None


def module_constants(tree):
    """{NAME: number} for every module-level UPPER_CASE name bound to a bare number."""
    out = {}
    for n in tree.body:
        if isinstance(n, ast.Assign):
            for t in n.targets:
                if isinstance(t, ast.Name) and t.id.isupper():
                    v = numeric(n.value)
                    if v is not None:
                        out[t.id] = v
    return out


def functions(tree):
    return {n.name: n for n in tree.body if isinstance(n, ast.FunctionDef)}


def sell_sinks(fns):
    """Functions with a dict literal {"action": "sell", ...}: where a sell order is built."""
    out = set()
    for name, f in fns.items():
        for d in ast.walk(f):
            if isinstance(d, ast.Dict):
                for k, v in zip(d.keys, d.values):
                    if isinstance(k, ast.Constant) and k.value == "action" and isinstance(v, ast.Constant) and v.value == "sell":
                        out.add(name)
    return out


def call_graph(fns):
    """{caller: {callee}} over module-level functions, counting a bare name use too (a thread target, a callback)."""
    calls = collections.defaultdict(set)
    for name, f in fns.items():
        for n in ast.walk(f):
            if isinstance(n, ast.Name) and n.id in fns and n.id != name:
                calls[name].add(n.id)
    return calls


def reach(sinks, calls, max_depth):
    """{function: depth}: how many calls up from a sink (a sink is 0). Reverse breadth-first search."""
    rev = collections.defaultdict(set)
    for a, bs in calls.items():
        for b in bs:
            rev[b].add(a)
    depth = {s: 0 for s in sinks}
    queue = list(sinks)
    while queue:
        x = queue.pop(0)
        if depth[x] >= max_depth:
            continue
        for y in sorted(rev[x]):
            if y not in depth:
                depth[y] = depth[x] + 1
                queue.append(y)
    return depth, {k: len(v) for k, v in rev.items()}


def bars_in(fn, consts, registered):
    """The bars in one function: [{line, text, kind (literal | fixed | default), value, name, registered}]."""
    out = []
    defaults = set()                      # id() of a Name that is the fallback of a .get(key, CONST) / g(key, CONST) read
    for n in ast.walk(fn):
        if isinstance(n, ast.Call) and len(n.args) >= 2 and isinstance(n.args[1], ast.Name) and n.args[1].id in consts:
            f = n.func
            if (isinstance(f, ast.Attribute) and f.attr == "get") or (isinstance(f, ast.Name) and f.id == "g"):
                defaults.add(id(n.args[1]))
    seen = set()
    for n in ast.walk(fn):
        if isinstance(n, ast.Compare):
            for p in [n.left] + list(n.comparators):
                v = numeric(p)
                if v is not None and v not in TRIVIAL:
                    out.append(_bar(n, "literal", v, None, registered))
        elif isinstance(n, ast.Name) and n.id in consts and isinstance(n.ctx, ast.Load) and (n.id, n.lineno) not in seen:
            seen.add((n.id, n.lineno))
            out.append(_bar(n, "default" if id(n) in defaults else "fixed", consts[n.id], n.id, registered))
    out.sort(key=lambda b: (b["line"], b["text"]))
    return out


def _bar(node, kind, value, name, registered):
    try:
        text = ast.unparse(node)
    except Exception:                                    # an unparse gap never stops the census
        text = "?"
    b = {"line": node.lineno, "text": text[:90] if kind == "literal" else name, "kind": kind, "value": value, "name": name,
         "registered": bool(name and name in registered)}
    b["plumbing"] = is_plumbing(b)
    return b


DECISION_WORDS = ("sell", "exit", "profit", "loss", "cut", "hedge", "ride", "trail", "lock", "floor", "chooser", "policy", "smart",
                  "swing", "lam", "knob_exit", "checkpoint", "double")


def decisions(paths, calls, max_depth):
    """{function: depth}: functions the sell-path functions call (down) whose names say they decide a sale, to max_depth calls."""
    found = {}
    frontier = set(paths)
    for d in range(1, max_depth + 1):
        nxt = set()
        for f in frontier:
            for c in calls.get(f, ()):
                if c not in paths and c not in found and any(w in c for w in DECISION_WORDS):
                    found[c] = d
                    nxt.add(c)
        frontier = nxt
    return found


# A comparison that is plumbing, not a money bar: a clock or age test, a cache size, a rounding tolerance, a sanity range, a retry count,
# a fee fact. These are listed in the totals as `plumbing` and left out of the retirement order.
PLUMBING_TEXT = re.compile(r"time\.time\(\)|\bnow\b|\bage\b|len\(|\.count\(|\babs\(|1e-0|\b0 < [a-z_]+ < 100|\[.at.\]|\.get\(.(?:at|ts)")
PLUMBING_NAME = re.compile(r"SECS|_AGE|WAIT|BUDGET|RETRIES|KEEP|TTL|FAIL|HOUR|FEE_RATE|PANEL_OWN_MIN|THREADS|WARM|_ERR|ACCT")


def is_plumbing(b):
    return bool(PLUMBING_NAME.search(b["name"]) if b["name"] else PLUMBING_TEXT.search(b["text"]))


def string_constants(tree):
    return {n.value for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, str)}


def census(path, max_depth=3, decision_depth=2):
    tree = load(path)
    fns = functions(tree)
    consts = module_constants(tree)
    sinks = sell_sinks(fns)
    calls = call_graph(fns)
    depth, ncallers = reach(sinks, calls, max_depth)
    rev_n = collections.Counter(c for cs in calls.values() for c in cs)
    via = decisions(set(depth), calls, decision_depth)
    for k, d in via.items():
        depth[k] = max_depth + d                       # shown after the paths: the number is calls down from a path, see `via`
        ncallers[k] = rev_n.get(k, 0)
    strings = string_constants(tree)
    registered = {k for k in consts if k in strings}           # a name that also appears as a string is probably a setting / knob key
    rows = []
    for name in sorted(depth, key=lambda k: (depth[k], k)):
        bars = bars_in(fns[name], consts, registered)
        rows.append({"function": name, "line": fns[name].lineno, "depth": depth[name], "via": name in via, "callers": ncallers.get(name, 0),
                     "shadowed": name in CHOOSER_SHADOWED, "bars": bars})
    return {"sinks": sorted(sinks), "paths": rows, "constants": len(consts), "max_depth": max_depth}


def hard(r):
    """The bars worth retiring: `literal` and `fixed` money bars (a `default` is a tunable's resting value; plumbing is not a money bar)."""
    return [b for b in r["bars"] if b["kind"] != "default" and not b["plumbing"]]


def order(rows):
    """Functions with hard bars, in the recommended retirement order (see the module doc)."""
    with_bars = [r for r in rows if hard(r)]
    return sorted(with_bars, key=lambda r: (not r["shadowed"], r["callers"], -len(hard(r)), r["function"]))


def render(res, max_bars=4):
    L = ["Knob and sell-path census (source read only; nothing ran, nothing was bought or sold).", ""]
    L.append("SELL SINKS (build a sell order): " + ", ".join(res["sinks"]))
    rows = res["paths"]
    paths = [r for r in rows if not r["via"]]
    L.append("")
    L.append("SELL PATHS: %d functions reach a sink within %d calls; %d decision functions below them (via)" % (len(paths), res["max_depth"], len(rows) - len(paths)))
    L.append("  (callers = functions that call it; hard = literal + fixed bars; default = a tunable's resting value)")
    for r in rows:
        nd = sum(1 for b in r["bars"] if b["kind"] == "default")
        if not hard(r) and not nd:
            continue
        L.append("  %-5s %-32s line %-6d callers %-3d hard %-2d default %-2d%s" % (
            "via" if r["via"] else "d%d" % r["depth"], r["function"], r["line"], r["callers"], len(hard(r)), nd,
            "  [chooser shadows this]" if r["shadowed"] else ""))
        for b in hard(r)[:max_bars]:
            L.append("          L%-6d %s %s%s%s" % (b["line"], b["kind"], b["text"], "" if b["name"] is None else " = %g" % b["value"], "  (also a knob key)" if b["registered"] else ""))
    o = order(rows)
    L.append("")
    L.append("RECOMMENDED RETIREMENT ORDER (chooser-shadowed first, then fewest callers, then most hard bars):")
    for i, r in enumerate(o[:15], 1):
        L.append("  %2d. %-32s hard %-3d callers %-3d%s" % (i, r["function"], len(hard(r)), r["callers"], "  shadowed" if r["shadowed"] else ""))
    allb = [b for r in rows for b in r["bars"]]
    L.append("")
    L.append("RESULT knob_census_sinks n=%d names=%s" % (len(res["sinks"]), ",".join(res["sinks"])))
    L.append("RESULT knob_census_paths functions=%d decision=%d with_hard_bars=%d shadowed=%d" % (
        len(paths), len(rows) - len(paths), len(o), sum(1 for r in o if r["shadowed"])))
    L.append("RESULT knob_census_bars literal=%d fixed=%d default=%d plumbing=%d module_constants=%d" % (
        sum(1 for b in allb if b["kind"] == "literal" and not b["plumbing"]), sum(1 for b in allb if b["kind"] == "fixed" and not b["plumbing"]),
        sum(1 for b in allb if b["kind"] == "default"), sum(1 for b in allb if b["plumbing"] and b["kind"] != "default"), res["constants"]))
    L.append("RESULT knob_census_order first=%s" % ",".join(r["function"] for r in o[:5]))
    return "\n".join(L)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--engine", default=DEFAULT_ENGINE, help="the engine source to read (default: nfl_combo_planner.py beside tools/)")
    ap.add_argument("--max-depth", type=int, default=3, help="calls up from a sell sink to follow (default 3)")
    ap.add_argument("--decision-depth", type=int, default=2, help="calls down from a sell path to follow for decision functions (default 2)")
    ap.add_argument("--bars", type=int, default=4, help="hard bars to show per function (default 4)")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    try:
        res = census(a.engine, a.max_depth, a.decision_depth)
    except (OSError, SyntaxError) as err:
        print("cannot read the engine source: %s" % type(err).__name__)
        return 2
    print(json.dumps(res, indent=1) if a.json else render(res, a.bars))
    return 0


if __name__ == "__main__":
    sys.exit(main())
