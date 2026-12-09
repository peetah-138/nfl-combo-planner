# CHECK: group=engine
# (card verdict) `card_verdict` shows what the per-combo chooser says on the Live card. DISPLAY ONLY: it reads memory, never raises, and changes
# nothing (no order, gate, price, setting, counter or log). Not in play: no verdict. No dollar amounts anywhere.
import os, time, tempfile, importlib.util
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
spec = importlib.util.spec_from_file_location("E", "wahome/engine.py"); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
E.store_open(os.path.join(tempfile.mkdtemp(), "h.db")); E.HERE = tempfile.mkdtemp()
ok = lambda n, c: print(("PASS " if c else "FAIL ") + n)
ENG = open("wahome/engine.py", encoding="utf-8").read()
NOW = time.time()

BASE = {"kind": "combo", "league": "nba", "kinds": ["win"], "q": 0.5, "lam": 0.0, "cost_c": 30.0, "bid_c": 40.0, "slip": 1.0,
        "hedge_c": None, "legs_left": 1, "live": True, "score": "fresh", "score_why": ""}


def run(**kw):
    inp = dict(BASE, **kw)
    E._chooser_inputs = lambda t, h, now=None: inp
    return E.card_verdict("T", {})


E.CH_LIVE.update(at=NOW, by={"nba": {"verdict": "QUALIFIES"}}, act={"CUT": {}, "HEDGE": {}, "DOUBLE_DOWN": {}})
r = run()
ok("a close call: holds, and says selling would not beat holding", r["ch_verdict"] == "hold" and r["ch_reason"].startswith("holding: nothing else beats"))
r = run(bid_c=None)
ok("no buyer offer: holds, says there is nothing to compare", r["ch_verdict"] == "hold" and r["ch_reason"].startswith("holding: no real offer"))
r = run(bid_c=90.0)
ok("a better offer, league qualified: sell, gate open", r["ch_verdict"] == "sell" and r["ch_gate"] is True and "selling now beats holding" in r["ch_reason"])
E.CH_LIVE.update(by={})
r = run(bid_c=90.0)
ok("a better offer, league NOT qualified: sell, gate closed", r["ch_verdict"] == "sell" and r["ch_gate"] is False)
r = run(bid_c=20.0, q=0.05, lam=0.0, cost_c=30.0)
ok("a price under what was paid: cut, gate closed", r["ch_verdict"] == "cut" and r["ch_gate"] is False)
r = run(live=False)
ok("not in play: no verdict", r["ch_verdict"] == "" and r["ch_reason"] == "")
r = run(score="no", score_why="the score feed is stale")
ok("stale score: holds and says why", r["ch_verdict"] == "hold" and "stale" in r["ch_reason"])


def boom(t, h, now=None):
    raise RuntimeError("x")


E._chooser_inputs = boom
r = E.card_verdict("T", {})
ok("a failure inside never raises: empty verdict", r == {"ch_verdict": "", "ch_reason": "", "ch_gate": False})
E.CH_LIVE.update(by={"nba": {"verdict": "QUALIFIES"}})
before = (dict(E.CH_LIVE), list(E.CFG.items()))
run(bid_c=90.0)
ok("changes nothing it reads", (dict(E.CH_LIVE), list(E.CFG.items())) == before)
body = ENG[ENG.index("\ndef card_verdict("):ENG.index("\n\n\n", ENG.index("\ndef card_verdict("))]
ok("reads memory only: no fetch, no write, no order call", not any(w in body for w in ("http", "requests", "open(", "save_json", "sell_combo", "place", "post(", "put(")))
ok("the Live view calls it once per card", ENG.count("v.update(card_verdict(t, h))") == 1)
ok("the could-not-work-it-out hold never carries a Python exception name", "could not work it out" not in ENG and ENG.count('hold("holding: could not read this one right now")') >= 2)
ok("the Live view carries ch_cuthedge from the CUT/HEDGE switch and Full auto", 'v["ch_cuthedge"] = bool(chooser_cuthedge_on() and not ROLE_BACKUP and _chooser_full_auto())' in ENG)
print("ALL OK")
