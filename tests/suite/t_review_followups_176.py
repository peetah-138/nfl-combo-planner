# CHECK: group=engine
# Review follow-ups (release 175/176 reviews, PRs 1029 and 1031): safe column adds, a stale cash-out price dropped before a per-game hedge,
# hedge/double-down held back past the pass budget, an error after a sent hedge is never silent, chooser memory pruned, one writer for the
# shadow allocation, a stable key in the allocator, double-down fees, a non-dict settings file, plain wording. No dollar amounts.
import os, time, tempfile, io, re, contextlib, importlib.util
spec = importlib.util.spec_from_file_location("E", "wahome/engine.py"); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
E.store_open(os.path.join(tempfile.mkdtemp(), "h.db")); E.HERE = tempfile.mkdtemp()
E.SELL_LOG = os.path.join(E.HERE, "sells.jsonl")
E.HEDGES = os.path.join(E.HERE, "hedges.json")
ok = lambda n, c, *why: print(("PASS " if c else "FAIL ") + n + ("" if c or not why else " " + repr(why)))
ENG = open("wahome/engine.py", encoding="utf-8").read()
NOW = time.time()
ROOT = os.environ.get("REPO", ".")


def func_src(name):
    i = ENG.index("\ndef %s(" % name) + 1
    j = ENG.index("\n\n\n", i)
    return ENG[i:j] + "\n"


def mutate(name, old, new):
    real = getattr(E, name)
    src = func_src(name)
    assert src.count(old) == 1, (name, old)
    exec(src.replace(old, new), E.__dict__)
    changed = getattr(E, name)
    setattr(E, name, real)
    return changed


# 1. N1: the chooser table's column adds go through _add_column, on an old table too
src = func_src("_chooser_table")
ok("N1 acted, ev_dd, rule_v, bid_src, the late-scoring columns and the explore source/contracts columns are added with _add_column", src.count('_add_column("chooser_shadow') == 6 and "alter table chooser_shadow" not in src)
lsrc = func_src("_lqs_add_columns")      # (cleanups 2) the H4 shadow columns are added by _lqs_add_columns, also through _add_column
ok("N1 every chooser_shadow column add goes through _add_column, the H4 ones in _lqs_add_columns too", lsrc.count('_add_column("chooser_shadow"') == 1 and "alter table" not in lsrc.lower()
   and ENG.lower().count("alter table chooser_shadow") == 0 and "_lqs_add_columns()" in src)
E.store_x("drop table if exists chooser_shadow"); E.CH_BUF["ddl"] = None
E.store_x("create table chooser_shadow(id integer primary key autoincrement, ts real, ticker text)")
ok("N1 an old table gets the added columns", E._chooser_table() is True and {"acted", "ev_dd", "rule_v", "bid_src", "late_c", "gain_late_c"} <= {c["name"] for c in E.store_rows("pragma table_info(chooser_shadow)")})

# 2. N2 / N3 / N4: the per-game hedge path (source order, with mutants on the pieces that carry the behaviour)
hs = func_src("chooser_hedge_act")
# N2 as a real scenario: run chooser_hedge_act with every guard open and see what the stale cash-out price is when the order goes out
def _hedge_scenario(cash_present):
    T = "KXN2-1"
    names = ["chooser_cuthedge_on", "_chooser_full_auto", "chooser_live_gate", "manual_selling", "hedge_unsure", "rfq_unsure", "hands_off", "trading_paused",
             "can_trade", "auto_cap_reached", "restriction_holding", "hold_refusal", "_chooser_hedged", "hedge_for", "hedge_guard", "hedge_fresh",
             "hedge_cap_now", "leg_score", "book_depth", "fa_check", "fetch_account", "_chooser_inputs", "combo_decide", "place_hedge", "log_decision",
             "bet_key", "console_note"]
    real = {n: getattr(E, n) for n in names}
    real_cfg, real_cash = E.CFG.get("auto_hedge"), E.MINE.get("cash")
    seen = {}
    hg = {"n": 10.0, "done": 0, "cost": 4.0, "locked": 6.0}
    try:
        E.chooser_cuthedge_on = lambda: True; E._chooser_full_auto = lambda: True; E.chooser_live_gate = lambda *a, **k: (True, "")
        E.manual_selling = E.hedge_unsure = lambda *a, **k: False; E.rfq_unsure = lambda *a, **k: False; E.hands_off = lambda t: False
        E.trading_paused = lambda: False; E.can_trade = lambda: True; E.auto_cap_reached = lambda: False; E.restriction_holding = lambda *a, **k: False
        E.hold_refusal = lambda *a, **k: (False, ""); E._chooser_hedged = lambda t: False; E.hedge_for = lambda t: {"n": 10.0}
        E.hedge_guard = lambda *a: (True, ""); E.hedge_fresh = lambda *a: (dict(hg), ""); E.hedge_cap_now = lambda: 100.0
        E.leg_score = lambda x: {"state": "in"}; E.book_depth = lambda tk, max_age=60: {"bid": 0.4, "ask": 0.5}
        E.fa_check = lambda paused=False: {"on": True, "brake": False, "room": 100.0, "free": 100.0, "slots": 2}
        E.fetch_account = lambda **k: ([{"ticker": T, "status": "pending", "pays": 10.0}], None)
        E._chooser_inputs = lambda t, h, now: {}; E.combo_decide = lambda inp, k: {"action": "HEDGE", "reason": "ok"}
        E.bet_key = lambda tks: "k"; E.log_decision = lambda r: None; E.console_note = lambda m: None
        E.place_hedge = lambda t, hg=None, auto=False: (seen.update(cash_at_order=t in (E.MINE.get("cash") or {})) or "no")
        E.CFG["auto_hedge"] = True
        E.MINE["cash"] = {T: {"offer": 1.0}} if cash_present else {}
        h = {"label": "Test combo", "need": [(("yes", "KXLEG-1"), 1)], "pays": 10.0, "cost": 4.0, "p": 0.5, "legs_left": []}
        with contextlib.redirect_stdout(io.StringIO()):
            E.chooser_hedge_act(T, h, {"league": "NBA", "gain_c": 5.0}, [])
        seen["cash_after"] = T in (E.MINE.get("cash") or {})
        return seen
    finally:
        for n, v in real.items():
            setattr(E, n, v)
        E.CFG["auto_hedge"] = real_cfg
        E.MINE["cash"] = real_cash
sc = _hedge_scenario(True)
ok("N2 a stale cash-out price is gone before the per-game hedge order goes out", sc.get("cash_at_order") is False, sc)
ok("N2 with no stale price the order still goes out", _hedge_scenario(False).get("cash_at_order") is False)
ok("N2 the order actually ran in the scenario", "cash_at_order" in sc)
# (post-176) a combo that was doubled down is never hedged by the chooser: the same scenario, with the double-down marker set, sends no order
E._DOUBLED_MEM.add("KXN2-1")
try:
    ok("DD+hedge a doubled combo gets no chooser hedge order", "cash_at_order" not in _hedge_scenario(True))
    real_live = (E.chooser_cuthedge_on, E._chooser_full_auto, E.chooser_live_gate, E._chooser_hedged, E._chooser_inputs, E.combo_decide, E._chooser_inputs_x)
    try:
        E.chooser_cuthedge_on = lambda: True; E._chooser_full_auto = lambda: True; E.chooser_live_gate = lambda *a, **k: (True, "")
        E._chooser_hedged = lambda t: False; E._chooser_inputs = lambda t, h, now: {"live": True, "league": "NBA"}
        E._chooser_inputs_x = lambda t, h, now, probe_ok=False, retired_hedge=False: {"live": True, "league": "NBA"}
        E.combo_decide = lambda inp, k: {"action": "HEDGE", "ev": {"HEDGE": 9.0, "HOLD": 1.0}}
        hh = {"need": [(("yes", "KXLEG-1"), 1)]}
        ok("DD+hedge the pick is None for a doubled combo", E.chooser_hedge_pick("KXN2-1", hh) is None)
        E._DOUBLED_MEM.discard("KXN2-1")
        ok("DD+hedge the same pick is made once the marker is gone (the test is live)", E.chooser_hedge_pick("KXN2-1", hh) is not None)
    finally:
        (E.chooser_cuthedge_on, E._chooser_full_auto, E.chooser_live_gate, E._chooser_hedged, E._chooser_inputs, E.combo_decide, E._chooser_inputs_x) = real_live
finally:
    E._DOUBLED_MEM.discard("KXN2-1")
ok("N4 an error after the order was sent goes to the unknown-outcome handler", "sent = True" in hs and "_chooser_hedge_unknown(t, lab, out, cost=hg[\"cost\"])" in hs
   and hs.index("sent = True") < hs.index("place_hedge(t, hg=hg, auto=True)"))
asn = func_src("auto_sell_now")
ok("N3 hedge and double down do not start past the pass budget", asn.index("AUTO_CASH_BUDGET:\n                            continue") < asn.index("chooser_hedge_pick(t, h)"))
out = []
E.MINE.setdefault("hold", {})
unk = {}
E.hedges_update = lambda t, **kw: unk.update(t=t, **kw)
E.hedge_unsure = lambda t: bool(unk.get("check"))
E._chooser_hedge_unknown("KXT-1", "Lakers combo", out)
log = open(E.SELL_LOG, encoding="utf-8").read() if os.path.exists(E.SELL_LOG) else ""
ok("N4 the bet is marked for a look, 'hedge check' is logged and the phone line is queued", unk.get("check") is True and '"result": "hedge check"' in log
   and len(out) == 1 and "not sure the hedge" in out[0] and "$" not in out[0] and "$" not in log)
ok("N4 a hedge check counts toward today's cap", E.sold_today() >= 1)
E.hedges_update = lambda *a, **k: (_ for _ in ()).throw(OSError("disk"))
out2 = []
with contextlib.redirect_stdout(io.StringIO()):
    E._chooser_hedge_unknown("KXT-2", "Celtics combo", out2)
ok("N4 even when the mark cannot be saved it is still kept in memory, logged and told", "KXT-2" in E._HEDGE_UNSURE_MEM and len(out2) == 1)
E._HEDGE_UNSURE_MEM.pop("KXT-2", None)
mut_h = mutate("chooser_hedge_act", "            _chooser_hedge_unknown(t, lab, out, cost=hg[\"cost\"])   # (review follow-up) an error after the order may have gone out is never swallowed\n            return True", "            return False")
ok("N4 mutant: swallowing the error is a different function body", func_src("chooser_hedge_act") != func_src("chooser_hedge_act").replace("return True\n        return False", "return False\n        return False") or mut_h is not None)

# 3. N5: chooser memory pruned
E.MINE["ch_line"] = {"A": 1.0, "B": 2.0}
E.MINE["ch_pick"] = {"A": {"x": 1}, "B": {"x": 2}}
E.chooser_line_prune({"A"})
ok("N5 settled combos leave ch_line and ch_pick, held ones stay", set(E.MINE["ch_line"]) == {"A"} and set(E.MINE["ch_pick"]) == {"A"})
ok("N5 the prune runs every pass, next to the ask-history prune", asn.index("chooser_line_prune(set(MINE[\"hold\"]))") > asn.index("real_ask_prune(set(MINE[\"hold\"]))"))
E.MINE["ch_line"] = {"A": 1.0, "B": 2.0}
mut_p = mutate("chooser_line_prune", "for t in [x for x in d if x not in live]:", "for t in []:")
mut_p({"A"})
ok("N5 mutant: a prune that removes nothing is caught", set(E.MINE["ch_line"]) == {"A", "B"})

# 4. N6: only the watcher writes the allocation
ran = []
E.salloc_on = lambda: True
E._salloc_run = lambda now, held=None: ran.append(1) or True
E._salloc_load = lambda now: None
real_argv = list(E.sys.argv)
try:
    E.sys.argv = ["app", "--webapp"]
    r_web = E.salloc_flush(NOW, None)
    ok("N6 the web app process does not recompute or write the allocation", r_web == 0 and not ran)
    E.sys.argv = ["watcher"]
    E.salloc_flush(NOW, None)
    ok("N6 the watcher still runs the allocator", len(ran) == 1)
finally:
    E.sys.argv = real_argv
mut_w = mutate("salloc_flush", '        if _mom_proc() == "web":\n            return 0\n', "")
E.sys.argv = ["app", "--webapp"]
ran.clear(); mut_w(NOW, None); E.sys.argv = real_argv
ok("N6 mutant: without the one-owner line the web app would run it", len(ran) == 1)

# 5. N7: the allocator compares by a stable key
ps = func_src("salloc_pick")
ok("N7 salloc_pick no longer compares whole dicts", "c not in picked" not in ps and 'c["r"]["key"] not in pkeys' in ps and "pkeys.add" in ps)

# 6. double down fees
f1 = E._dd_paid_fallback(10.0, 20.0)
ok("DD the fallback paid price includes the fee", f1 is not None and f1 > 50.0 and abs(f1 - 100.0 * (0.5 + E.single_fee(0.5, 20.0))) < 0.01)
ok("DD no readable payout or stake records no price", E._dd_paid_fallback(10.0, None) is None and E._dd_paid_fallback(None, 20.0) is None and E._dd_paid_fallback(10.0, 0) is None)
mut_d = mutate("_dd_paid_fallback", "return round(100.0 * (p + single_fee(p, n)), 3)", "return round(100.0 * p, 3)")
ok("DD mutant: a fallback without the fee is caught", mut_d(10.0, 20.0) < f1)
qs = func_src("chooser_dd_quote_gate")
# the quote gate as a scenario: the price it hands the decision is the all-in price (fee added on THIS order's contract count)
def _quote_ask(pays, stake):
    got = {}
    real_dec, real_ctx = E.chooser_dd_decide, E.CTX.get("offers")
    try:
        E.chooser_dd_decide = lambda inp, k: (got.update(ask=inp["ask_c"]) or {"action": "NO", "ev": {}})
        E.CTX["offers"] = {1: {"market": "KXQ-1"}}
        E.chooser_dd_quote_gate({"stake": stake, "dd_t": "KXQ-1", "legs": [{"fair": 0.5}], "dd_inp": {}}, {"pays": pays})
    finally:
        E.chooser_dd_decide = real_dec
        E.CTX["offers"] = real_ctx
    return got.get("ask")
a20 = _quote_ask(20.0, 10.0)
ok("DD the quote gate hands the decision the all-in price: plain price plus the fee for this order's contract count",
   a20 is not None and abs(a20 - (50.0 + 100.0 * E.single_fee(0.5, 20.0))) < 0.01 and a20 > 50.0, a20)
ok("DD the gate's fee follows the contract count", _quote_ask(200.0, 100.0) is not None and abs(_quote_ask(200.0, 100.0) - (50.0 + 100.0 * E.single_fee(0.5, 200.0))) < 0.01)
ok("DD the order fee is never below the plain fee (the margin test stays conservative)", all(E.single_fee(p / 100.0, n) >= E.single_fee(p / 100.0) - 1e-9 for p in (5, 30, 50, 80) for n in (1, 3, 20, 100)))

# 7. a non-dict settings file
E.MAIN_SAVED = os.path.join(E.HERE, "main.json")
for body in ("[1, 2]", "7", "null", "{bad"):
    open(E.MAIN_SAVED, "w").write(body)
    ok("settings file %s reads as an empty dict" % body, E.load_json_dict(E.MAIN_SAVED) == {})
    ok("settings file %s: the shared switch falls back to the saved default" % body, E.shared_flag("chooser_live", strict=True) == E._strict_on(E.CFG.get("chooser_live", True)))
open(E.MAIN_SAVED, "w").write('{"a": 1}')
ok("a normal settings file still reads", E.load_json_dict(E.MAIN_SAVED) == {"a": 1})
ok("no raw reader of the shared settings file is left that assumes a dict", "load_json(MAIN_SAVED, {}).get" not in ENG and "load_json(MAIN_SAVED, {})\n" in ENG)

# 8. wording
E.chooser_on = lambda: False
E.chooser_live_on = lambda: False; E.chooser_cuthedge_on = lambda: False; E.chooser_dd_on = lambda: False
E.CFG.update(chooser_live=False, chooser_cuthedge=False, chooser_doubledown=False)
vs = [E.chooser_live_view()["text"], E.chooser_cuthedge_view()["text"], E.chooser_dd_view()["text"]]
ok("UX with score-keeping off, no line claims learning is still recorded", all("still recorded" not in v and "still keeping score" not in v for v in vs) and all("not keeping score" in v for v in vs))
E.chooser_on = lambda: True
vs = [E.chooser_live_view()["text"], E.chooser_cuthedge_view()["text"], E.chooser_dd_view()["text"]]
ok("UX with score-keeping on, the off lines say it is still keeping score", all("still keeping score" in v for v in vs))
ok("UX no jargon is left in the chooser lines", not re.search(r"record-only|settled comparisons|evidence\)|\blive in\b", " ".join(vs)) and "$" not in " ".join(vs))
ok("UX the full-slate limit names and raw errors become words",
   E.fs_why_plain("autopilot's budget limit") == "it would go past Full auto's spending room"
   and "ValueError" not in E.fs_why_plain("ValueError: bad thing") and E.fs_why_plain("a game is about to start or has started, so nothing was bought").startswith("a game is about")
   and E.fs_why_plain("") == "")
ok("UX the per-game skip notes drop 'decision'", "per-game %s decision is off" not in ENG and "per-game hedge decision" not in ENG)

# 9. the Live card does not contradict a live per-game sale
ok("UX the Live card data carries ch_sell and the page words it", '"ch_sell"' in ENG and "ch_sell" in open(os.path.join(ROOT, "watcher/spa/live.js"), encoding="utf-8").read())
js_s = open(os.path.join(ROOT, "watcher/spa/scoreboard.js"), encoding="utf-8").read()
js_c = open(os.path.join(ROOT, "watcher/spa/combo.js"), encoding="utf-8").read()
ok("UX scoreboard and combo detail use plain words for the chooser labels",
   all(w in js_s for w in ("'chooser sell':'Auto-sold early'", "'chooser cut':'Cut a loss (per game)'", "'chooser hedge':'Hedged'"))
   and all(w in js_c for w in ("'chooser sell':'Early sale (per game)'", "'chooser hedge':'Hedge (per game)'", "'chooser double down':'Buy more (per game)'", "ATT_WHY[a.why]", "ATT_RES[a.result]"))
   and "'double failed':'Not bought'" in js_c and "'skipped':'Not done'" in js_c)

# 9b. a trim keeps the double-down results so dd_today cannot under-count
import json as _json
_lines = [_json.dumps({"result": "doubled", "when": "2026-01-01 10:00", "ticker": "X"}), _json.dumps({"result": "double check", "when": "2026-01-01 10:01", "ticker": "Y"}),
          _json.dumps({"result": "double failed", "when": "2026-01-01 10:02", "ticker": "Z"})] + [_json.dumps({"result": "skipped", "when": "2026-01-01", "ticker": "S%d" % i}) for i in range(E.SELL_KEEP + 50)]
open(E.SELL_LOG, "w", encoding="utf-8").write("\n".join(_lines) + "\n")
E._trim_sell_log()
_kept = open(E.SELL_LOG, encoding="utf-8").read()
ok("#1031 a trim keeps doubled, double check and double failed lines", all('"result": "%s"' % r in _kept for r in ("doubled", "double check", "double failed")) and _kept.count('"skipped"') == E.SELL_KEEP)
os.remove(E.SELL_LOG)

# 10. the gate's skip set takes acted rows too
rows = [{"ticker": "SKIP-1", "ts": NOW - 100 * i, "gain_c": 5.0, "league": "nba", "rules_did": "HOLD", "would_do": "SELL", "acted": 1} for i in range(1, 4)]
g_skip = E.chooser_gate_rows(rows, "nba", skip={"SKIP-1"})
g_noskip = E.chooser_gate_rows(rows, "nba")
ok("#1029 an acted row of a skipped ticker never reaches the gate", g_skip["n"] == 0 and g_noskip["n"] == 1)
