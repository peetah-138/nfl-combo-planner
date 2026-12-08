# CHECK: group=engine
"""#910 follow-up: direct tests for the guards a reviewer could remove without a test noticing. Each has a plain control
that shows the all-picks-must-hit behaviour the guard switches off, so removing the guard fails a check. No network."""
import os, tempfile, importlib.util, datetime
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
spec = importlib.util.spec_from_file_location("E", "wahome/engine.py"); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
E.store_open(os.path.join(tempfile.mkdtemp(), "h.db")); E.HERE = tempfile.mkdtemp()
E.console_note = lambda *a, **k: None
ok = lambda n, c: print(("PASS " if c else "FAIL ") + n)

A, B = "KXNFLGAME-26NOV22BUFKC-KC", "KXNFLGAME-26NOV22DALNYG-DAL"
# edge_stats only reads accounts whose week is inside its 150-day lookback of the REAL clock, so the week must come from the
# real clock too (a fixed "2026-11-22" aged out in April 2027).
WEEK = (datetime.date.today() - datetime.timedelta(days=3)).isoformat()
LEGS = [{"ticker": A, "event": A.rsplit("-", 1)[0], "side": "yes"}, {"ticker": B, "event": B.rsplit("-", 1)[0], "side": "yes"}]

# ---- edge_stats games_say: a flagged cashed combo is not scored won/lost from its picks ----
E.EDGE_RES.clear()
E.fetch_results = lambda t: {A: "yes", B: "yes"}


def cashed(t, **extra):
    return {"ticker": t, "legs": [dict(l) for l in LEGS], "cost": 3.0, "pays": 10.0, "full_pays": 10.0, "status": "cashed",
            "back": 5.0, "week": WEEK, "lg": "nfl", **extra}


plain = E.edge_stats([cashed("KXMVE-P")])
flag = E.edge_stats([cashed("KXMVE-F", allowed_leg_misses=1)])
ok("edge_stats games_say: a plain cashed combo with every pick yes counts as would-have-won", plain["cash"][2] == 10.0)
ok("edge_stats games_say: a flagged one does not (not decided by the picks)", flag["cash"][2] == 0.0 and flag["cash"][0] == 1)

# ---- combo_chance_now: no all-picks valuation for a flagged combo, even when every pick is yes ----
E.fetch_results = lambda t: {A: "yes", B: "yes"}
E.LEG_MISSES.clear(); E.UNKNOWN_MISSES.clear()
ok("combo_chance_now: a plain combo with every pick yes is 1.0", E.combo_chance_now({"ticker": "KXMVE-P", "legs": LEGS}) == 1.0)
ok("combo_chance_now: flagged on the bet is None", E.combo_chance_now({"ticker": "KXMVE-P", "legs": LEGS, "allowed_leg_misses": 1}) is None)
E.LEG_MISSES["KXMVE-P"] = 1
ok("combo_chance_now: flagged by ticker is None", E.combo_chance_now({"ticker": "KXMVE-P", "legs": LEGS}) is None)
E.LEG_MISSES.clear(); E.UNKNOWN_MISSES.add("KXMVE-P")
ok("combo_chance_now: unknown field is None", E.combo_chance_now({"ticker": "KXMVE-P", "legs": LEGS}) is None)
E.UNKNOWN_MISSES.clear()
E.fetch_results = lambda t: {A: "no", B: "yes"}
ok("combo_chance_now: a plain combo with a lost pick is 0.0 (the guard is not hiding a plain loss)",
   E.combo_chance_now({"ticker": "KXMVE-P", "legs": LEGS}) == 0.0)
E.LEG_MISSES["KXMVE-P"] = 1
ok("combo_chance_now: a flagged combo with a lost pick is None, never 0", E.combo_chance_now({"ticker": "KXMVE-P", "legs": LEGS}) is None)
E.LEG_MISSES.clear()

# ---- check_combo: a flagged combo is refused before any pick is priced ----
GETS = []


class Resp:
    ok = True
    status_code = 200

    def __init__(self, d): self.d = d
    def json(self): return self.d


FIELD = {"v": 1}


def fake_get(url, **k):
    GETS.append(url)
    if "KXMVE" in url:
        return Resp({"market": {"mve_selected_legs": [{"market_ticker": l["ticker"], "event_ticker": l["event"]} for l in LEGS],
                                "mve_collection_ticker": "C", "allowed_leg_misses": FIELD["v"]}})
    return Resp({"market": {"yes_ask_dollars": "0.50", "yes_bid_dollars": "0.48"}})


E.requests.get = fake_get
E.withdraw_rfq = lambda *a, **k: True
E.LEG_MISSES.clear(); E.UNKNOWN_MISSES.clear()
out = E.check_combo("KXMVE-CC")
ok("check_combo: a combo that allows misses is refused", bool(out.get("misses")) and "error" in out)
ok("check_combo: ... before any pick's own market is read", not any(("/markets/" + A) in u or ("/markets/" + B) in u for u in GETS))
del GETS[:]
E.LEG_MISSES.clear(); E.UNKNOWN_MISSES.clear()
FIELD["v"] = 0
try:
    out = E.check_combo("KXMVE-CD")
except Exception as err:
    out = {}
    print("note: plain check_combo raised later:", type(err).__name__)
ok("check_combo: a plain combo reads each pick's market (control for the guard)",
   any(("/markets/" + A) in u for u in GETS) and not out.get("misses"))
