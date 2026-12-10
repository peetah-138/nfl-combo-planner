# CHECK: group=engine
# Small clean-ups after release 180 (docs/changes/250): a future-dated veto stamp is not accepted, the trial-budget list is lock-guarded and does not count a
# saved trade twice, the act-time Full auto read is made once per candidate loop (and nowhere else), and the card / Settings wording polish.
# No decision, gate or threshold is changed. No dollar amounts are printed.
import os, time, sys, tempfile, threading, importlib.util
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
spec = importlib.util.spec_from_file_location("E", "wahome/engine.py"); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
E.store_open(os.path.join(tempfile.mkdtemp(), "h.db")); E.HERE = tempfile.mkdtemp()
E.GRAD_PEND = os.path.join(E.HERE, "chooser_grad_pend.json")
ok = lambda n, c: print(("PASS " if c else "FAIL ") + n)
NOW = time.time()
ENG = open("wahome/engine.py", encoding="utf-8").read()
SLATE = open(os.path.join(os.environ.get("REPO", "../.."), "watcher/spa/slate.js"), encoding="utf-8").read()


def fresh():
    E.CH_GRAD.update(pend=[], veto={}, loaded=False, spent=0.0, acts=0)


# 1. a stamp dated in the future is not accepted (it would never age out)
fresh()
E.save_json(E.GRAD_PEND, {"veto|FUT": [NOW + 3 * 86400, 0.0], "veto|OLD": [NOW - 3600, 0.0], "FUTP": [NOW + 3 * 86400, 1.5], "YNG": [NOW - 60, 2.0]})
E._grad_pend_load(NOW)
ok("future veto stamp is not accepted", "FUT" not in E.CH_GRAD["veto"])
ok("a past veto stamp inside the hold is accepted", abs(E.CH_GRAD["veto"].get("OLD", 0) - (NOW - 3600)) < 1e-6)
ok("a future-dated pending approval is kept as of now (a skewed clock fails closed), a young one is kept",
   [x[1] for x in sorted(E.CH_GRAD["pend"], key=lambda x: x[1])] == ["FUTP", "YNG"] and all(abs(x[0] - w) < 1e-3 for x, w in zip(sorted(E.CH_GRAD["pend"], key=lambda x: x[1]), (NOW, NOW - 60))))
fresh()
E.save_json(E.GRAD_PEND, {"veto|EDGE": [NOW, 0.0]})
E._grad_pend_load(NOW)
ok("a stamp made exactly now still counts (<= now)", "EDGE" in E.CH_GRAD["veto"])
fresh()
E.save_json(E.GRAD_PEND, {"veto|OLDER": [NOW - E.GRAD["veto_hold"] - 5, 0.0]})
E._grad_pend_load(NOW)
ok("an expired stamp is still dropped", "OLDER" not in E.CH_GRAD["veto"])

# 2. wording
ok("the backup sentence sits lower-case after the label", E.card_reason(E.CARD_BACKUP_LINE).startswith("the backup rule is in charge"))
ok("a sell line under the loss label shows the lower-case backup sentence", E.card_reason(E.CARD_LINES["sell"], loss=True).startswith("the backup rule"))
ok("the other card lines are unchanged", E.card_reason(E.CARD_LINES["hold"]) == "selling now would give up more than it locks in")
ok("the full backup line is unchanged for a standalone line", E.CARD_BACKUP_LINE.startswith("The backup rule"))
ok("spend line says cautious, not brake", E._fa_spend_line(1, 0.6, 0.81) == "Daily cap at 30% of yours (cut back after recent losses and autopilot is trimming it); bets at 40% size.")
rows = E.chooser_why_lines({"nba": {"verdict": "COLLECTING", "n": 4, "need": 20, "frac": 0.1, "used": 0.2, "back": 0}}, "Sell")
ok("trial line says actions (it counts vetoes and hedges too)", bool(rows) and "of 10 trial actions)" in rows[0] and "trial acts)" not in rows[0])
E.CFG.update(chooser_live=True, chooser_shadow=True, chooser_graduated=False)
_real = (E.chooser_live_refresh, E.chooser_grad_refresh)
E.chooser_live_refresh = lambda *a, **k: None
E.chooser_grad_refresh = lambda *a, **k: None
E.CH_LIVE.clear(); E.CH_LIVE.update({"at": NOW, "ran": NOW, "by": {"nba": {"verdict": "COLLECTING", "n": 4, "need": 20, "hold_n": 1}}})
tx = E.chooser_live_view()["text"]
E.chooser_live_refresh, E.chooser_grad_refresh = _real
ok("Settings sentence has no double space", bool(tx) and "  " not in tx)
ok("the league switch label no longer adds showing", "', showing'" not in SLATE and "aria-pressed" in SLATE)

# 3. the budget list is guarded by a lock, and concurrent spenders lose nothing
ok("a lock guards the trial list", hasattr(E.GRAD_LOCK, "acquire") and hasattr(E.GRAD_LOCK, "release"))
E._grad_pend_save = lambda: None
fresh()
old = sys.getswitchinterval(); sys.setswitchinterval(1e-6)
errs = []


def worker(i):
    try:
        for j in range(150):
            E.chooser_grad_spend("W%d-%d" % (i, j), 1.0, time.time())
            E.chooser_grad_used()
            if j % 5 == 0 and j >= 5:
                E.chooser_grad_release("W%d-%d" % (i, j - 5))
    except Exception as e:
        errs.append(e)


th = [threading.Thread(target=worker, args=(i,)) for i in range(8)]
[t.start() for t in th]; [t.join() for t in th]
sys.setswitchinterval(old)
exp = 8 * 150 - 8 * 29
ok("8 threads spending and releasing: no error and nothing lost or doubled", not errs and len(E.CH_GRAD["pend"]) == len({x[1] for x in E.CH_GRAD["pend"]}) and len(E.CH_GRAD["pend"]) == exp)

# 4. a saved trade is not counted twice
fresh()
E.CH_GRAD["pend"] = [(NOW - 100, "A", 1.0), (NOW - 90, "B|veto", 2.0), (NOW - 80, "C", 3.0), (NOW - 10, "A", 4.0)]
E._grad_pend_flushed([{"ticker": "A", "ts": NOW - 95}, {"ticker": "B", "ts": NOW - 90, "would_do": "HOLD"}, {"ticker": "Z", "ts": NOW}])
ok("approvals whose rows are saved drop out; a later approval of the same position and unrelated ones stay",
   sorted((x[1], x[2]) for x in E.CH_GRAD["pend"]) == [("A", 4.0), ("C", 3.0)])
E.CH_GRAD.update(spent=5.0)
ok("the week's total counts each trade once (saved rows + the still-unsaved)", abs(E.chooser_grad_used(NOW) - 12.0) < 1e-9)
E._grad_pend_flushed([]); E._grad_pend_flushed(None)
ok("no saved rows changes nothing", len(E.CH_GRAD["pend"]) == 2)
# end to end through the real refresh: a saved explore row is in `spent`, so its pending entry goes
fresh()
E.CFG.update(chooser_graduated=True)
E._chooser_table = lambda: True
E.STORE["db"] = True
saved = [{"ticker": "S1", "ts": NOW - 20, "giveup": 2.5, "would_do": "SELL"}]
E.store_rows = E.store_rows_strict = lambda q, p=(): saved if "select ticker, ts" in q else [{"n": 0}]
E.chooser_grad_posts = lambda now: {}
E.fa_check = lambda **k: {"cap": 10.0}
E.trading_paused = lambda: False
E.chooser_graduated_on = lambda: True
E.CH_GRAD["pend"] = [(NOW - 30, "S1", 2.5)]
E.CH_GRAD["loaded"] = True
E.chooser_grad_refresh(NOW, force=True)
ok("refresh: the saved row's own pending entry is dropped, so the total is not doubled", E.CH_GRAD["pend"] == [] and abs(E.chooser_grad_used(NOW) - 2.5) < 1e-9)

# kind-aware: a hold (veto) row clears only a veto key, a sale row only a plain key
fresh()
E.CH_GRAD["pend"] = [(NOW - 50, "K", 1.0), (NOW - 50, "K|veto", 2.0)]
E._grad_pend_flushed([{"ticker": "K", "ts": NOW - 40, "would_do": "HOLD"}])
ok("a hold row clears only the veto approval", [x[1] for x in E.CH_GRAD["pend"]] == ["K"])
E.CH_GRAD["pend"] = [(NOW - 50, "K", 1.0), (NOW - 50, "K|veto", 2.0)]
E._grad_pend_flushed([{"ticker": "K", "ts": NOW - 40, "would_do": "HEDGE"}])
ok("a hedge row clears only the plain approval", [x[1] for x in E.CH_GRAD["pend"]] == ["K|veto"])
# interleaving: a row saved between two reads never leaves a trade counted zero times, and the pending entry stays visible during the refresh
fresh()
E.CH_GRAD["pend"] = [(NOW - 30, "S2", 3.0)]
E.CH_GRAD["loaded"] = True
E.CH_GRAD.update(spent=0.0, acts=0, ran=0.0)
reads = []
seen = []
def _rows(q, p=()):
    if "select ticker, ts" in q:
        reads.append(1)
        seen.append(("during", list(E.CH_GRAD["pend"]), E.chooser_grad_used(NOW)))   # the refresh is mid-way: the pending entry still counts
        return [] if len(reads) == 1 else [{"ticker": "S2", "ts": NOW - 20, "giveup": 3.0, "would_do": "SELL"}]
    return [{"n": 0}]
E.store_rows = E.store_rows_strict = _rows
E.chooser_grad_refresh(NOW, force=True)
ok("one select only (the total and the flush set come from the same rows)", len(reads) == 1)
ok("mid-refresh the pending entry still counts once", seen and abs(seen[0][2] - 3.0) < 1e-9)
ok("a row the select did not see leaves its pending entry (counted once, never zero)", [x[1] for x in E.CH_GRAD["pend"]] == ["S2"] and abs(E.chooser_grad_used(NOW) - 3.0) < 1e-9)
E.CH_GRAD.update(ran=0.0)
E.chooser_grad_refresh(NOW + 1, force=True)
ok("the next refresh sees the saved row: total moves in and the entry goes together, once", E.CH_GRAD["pend"] == [] and abs(E.chooser_grad_used(NOW + 1) - 3.0) < 1e-9)
# the candidate loop's switch is cleared even if the loop raises
src = open(E.__file__).read()
i = src.index("_fa_pass_begin()  "); j = src.index("_fa_pass_end()", i)
ok("auto_sell_now clears the candidate-loop read in a finally", "finally:" in src[j - 60:j])

# 5. one Full auto read per candidate loop, same answers
calls = []
FC = {"v": {"on": True, "brake": None, "cap": 10.0}}
E.fa_check = lambda **k: (calls.append(k), dict(FC["v"]))[1]
E.auto_cap_reached = lambda: False
fresh(); E.CH_GRAD.update(limit=10.0)
r_plain = [E.chooser_grad_act_ok("T%d" % i, 0.5, NOW) for i in range(5)]
ok("outside a pass: one read per candidate (unchanged)", len(calls) == 5)
del calls[:]
E._fa_pass_begin()
r_pass = [E.chooser_grad_act_ok("T%d" % i, 0.5, NOW) for i in range(5)]
ok("inside the candidate loop the act-time check still reads fresh (post-181: on / brake never come from a remembered copy), the same answers", len(calls) == 5 and r_pass == r_plain)
del calls[:]
FC["v"] = {"on": True, "brake": {"kind": "day"}, "cap": 10.0}
ok("a brake that landed mid-loop is seen by the very next candidate", E.chooser_grad_act_ok("T9", 0.5, NOW)[0] is False and len(calls) == 1)
res = []
FC["v"] = {"on": True, "brake": None, "cap": 10.0}
t = threading.Thread(target=lambda: res.append(E.chooser_grad_act_ok("TX", 0.5, NOW)))
n0 = len(calls); t.start(); t.join()
ok("another thread never reads the pass's copy", len(calls) == n0 + 1 and res[0][0] is True)
E._fa_pass_end(); del calls[:]
E.chooser_grad_act_ok("T1", 0.5, NOW); E.chooser_grad_act_ok("T2", 0.5, NOW)
ok("after the loop ends every candidate reads fresh again", len(calls) == 2)
E._fa_pass_begin(); E.FA_PASS["at"] = time.time() - 60; del calls[:]
E.chooser_grad_act_ok("T1", 0.5, NOW); E.chooser_grad_act_ok("T2", 0.5, NOW)
ok("a pass left open (an error) stops being trusted after 30 seconds", len(calls) == 2)
E._fa_pass_end()
i = ENG.index("def auto_sell_now(")
b = ENG.index("_fa_pass_begin()", i)
ok("the sell pass opens and closes the candidate loop around the per-combo scan",
   b < ENG.index('for t, h in list(MINE["hold"].items()):', b) < ENG.index("_fa_pass_end()", b) < ENG.index("chooser_ask_run(ask_later", b)
   and ENG.index("_fa_pass_end()", b) - ENG.index('for t, h in list(MINE["hold"].items()):', b) < 12000)


# ---- post-180 cleanups 2 (docs/changes/254): the count is read under the lock, and a failed read keeps the old totals (fails closed)
fresh()
E.CH_GRAD.update(spent=0.0, acts=3, limit=100.0, ran=0.0, at=0.0)
E.CH_GRAD["pend"] = [(NOW - 10, "C1", 1.0), (NOW - 5, "C2", 1.0)]
ok("the act count is the saved acts plus the unsaved approvals", E.chooser_grad_count(NOW) == 5)
ok("the count is computed under GRAD_LOCK", "GRAD_LOCK" in E.chooser_grad_count.__code__.co_names)
ok("the budget check reads the count through the helper, not the bare fields", "chooser_grad_count(now)" in ENG[ENG.index("def chooser_grad_budget_ok("):ENG.index("def chooser_grad_spend(")]
   and 'CH_GRAD["acts"]' not in ENG[ENG.index("def chooser_grad_budget_ok("):ENG.index("def chooser_grad_spend(")])
E.CH_GRAD["pend"] = [(NOW - 10, "C%d" % i, 0.0) for i in range(7)]
ok("3 saved + 7 unsaved is 10 acts: the cap stops the next one", E.chooser_grad_budget_ok(0.0, limit=100.0, now=NOW) is False)
E.CH_GRAD["pend"] = [(NOW - 10, "C%d" % i, 0.0) for i in range(6)]
ok("3 saved + 6 unsaved is 9 acts: one more fits", E.chooser_grad_budget_ok(0.0, limit=100.0, now=NOW) is True)

# a failed read of the saved rows: the old totals stay, the slice is switched off (so the old rules decide); a good read afterwards recovers
fresh()
E.CH_GRAD.update(spent=7.5, acts=4, limit=9.0, ran=0.0, at=NOW, fills=12)
def _boom(q, p=()):
    raise RuntimeError("db gone")
E.store_rows = E.store_rows_strict = _boom
E.chooser_grad_refresh(NOW, force=True)
ok("a failed read keeps the previous spend and act count", abs(E.CH_GRAD["spent"] - 7.5) < 1e-9 and E.CH_GRAD["acts"] == 4 and abs(E.CH_GRAD["limit"] - 9.0) < 1e-9)
ok("a failed read does not open the budget", E.chooser_grad_budget_ok(2.0, limit=9.0, now=NOW) is False and E.chooser_grad_budget_ok(1.0, limit=9.0, now=NOW) is True)
ok("a failed read switches the slice off, as before", E.CH_GRAD["at"] == 0.0 and E.CH_GRAD["fr"] == {"SELL": {}, "CUT": {}, "HEDGE": {}})
ok("the refresh reads through store_rows_strict", "store_rows_strict(" in ENG[ENG.index("def chooser_grad_refresh("):ENG.index("def chooser_live_fraction(")]
   and "store_rows(" not in ENG[ENG.index("def chooser_grad_refresh("):ENG.index("def chooser_live_fraction(")])
E.store_rows = E.store_rows_strict = lambda q, p=(): [] if "select ticker, ts" in q else [{"n": 0}]
E.chooser_grad_refresh(NOW + 1, force=True)
ok("a good read of no rows is a real zero (it recovers)", E.CH_GRAD["spent"] == 0.0 and E.CH_GRAD["acts"] == 0)
