# CHECK: group=engine
"""#910: a combo that allows missed picks (or whose allowed_leg_misses can't be read) is flagged on the account bet,
left out of the closing-line and calibration numbers, and shown as Needs review on the Live page with no
all-picks-must-hit numbers. Everything is faked; nothing touches the network or a real account."""
import os, time, tempfile, importlib.util
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
spec = importlib.util.spec_from_file_location("E", "wahome/engine.py"); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
E.store_open(os.path.join(tempfile.mkdtemp(), "h.db")); E.HERE = tempfile.mkdtemp()
E.console_note = lambda *a, **k: None
ok = lambda n, c: print(("PASS " if c else "FAIL ") + n)

A, B = "KXNFLGAME-26NOV22BUFKC-KC", "KXNFLGAME-26NOV22DALNYG-DAL"
LEGS = [{"ticker": A, "event": A.rsplit("-", 1)[0], "side": "yes"}, {"ticker": B, "event": B.rsplit("-", 1)[0], "side": "yes"}]

# ---- edge_stats: a flagged combo is out of the closing-line and calibration numbers, a plain one is in ----
E.CLOSING = os.path.join(E.HERE, "closing.json")
E.save_json(E.CLOSING, {A: 0.6, B: 0.5})


def bet(t, **extra):
    return {"ticker": t, "legs": [dict(l) for l in LEGS], "cost": 3.0, "pays": 10.0, "full_pays": 10.0, "status": "won",
            "back": 10.0, "week": time.strftime("%Y-%m-%d"), "lg": "nfl", **extra}


def stats(*bets):
    return E.edge_stats(list(bets))


plain = stats(bet("KXMVE-P"))
flag = stats(bet("KXMVE-F", allowed_leg_misses=1))
both = stats(bet("KXMVE-P"), bet("KXMVE-F", allowed_leg_misses=1))
cal_n = lambda s: sum(v[0] for v in s["cal"].values())
ok("edge_stats: a plain combo counts in closing-line and calibration", plain["clv"][2] == 1 and cal_n(plain) == 1)
ok("edge_stats: a flagged combo is out of closing-line and calibration", flag["clv"][2] == 0 and cal_n(flag) == 0)
ok("edge_stats: a flagged combo beside a plain one adds nothing to either", both["clv"][2] == 1 and cal_n(both) == 1)

# ---- _fetch_account: the flag is copied onto the account bet ----
E.CFG = dict(E.CFG, kalshi_key_id="fake")
E.load_private_key = lambda pem: "key"
E.KEYFILE = os.path.join(E.HERE, "key.pem"); open(E.KEYFILE, "w").close()
E.account_get = lambda key, kid, path, params=None: {"balance": 30000}
E.all_positions = lambda key, kid, strict=False: []
E.fetch_legs_parallel = lambda tickers, cache: cache.update({t: [dict(l) for l in LEGS] for t in tickers if t not in cache})
E.combo_legs = lambda t, cache: cache.get(t)
E.hub_up = lambda: False


def pages(key, kid, path, name, params=None):
    if name == "fills":
        return [{"ticker": t, "side": "yes", "action": "buy", "count": 10, "yes_price": "0.30",
                 "created_time": "2026-11-10T12:00:00Z", "fee_cost": "0.00"} for t in ("KXMVE-PLAIN", "KXMVE-FLAG", "KXMVE-UNK")]
    return []


E.account_pages = pages
E.LEG_MISSES.clear(); E.UNKNOWN_MISSES.clear()
E.LEG_MISSES["KXMVE-FLAG"] = 2
E.UNKNOWN_MISSES.add("KXMVE-UNK")
E.ACCT_CACHE = {"at": 0, "value": None}
bets, bal, note = E._fetch_account()
by = {b["ticker"]: b for b in bets}
ok("fetch_account: a combo that allows misses carries the flag", by["KXMVE-FLAG"].get("allowed_leg_misses") == 2)
ok("fetch_account: a combo whose field is unknown carries the flag", bool(by["KXMVE-UNK"].get("allowed_leg_misses")))
ok("fetch_account: a plain combo carries none", "allowed_leg_misses" not in by["KXMVE-PLAIN"])

# ---- mine_page: the Needs review card ----
E.HERE = tempfile.mkdtemp()
E.set_league("nfl")
now = time.time()
for t in (A, B):
    E.KICKOFF[t.rsplit("-", 1)[0]] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now + 3600))
    E.MARKET_INFO[t] = {"status": "open", "exp": "", "live": .55, "name": t}
card = {"ticker": "KXMVE-FLAG", "legs": [dict(l) for l in LEGS], "cost": 3.0, "pays": 12.0, "status": "pending", "back": 0,
        "week": "2026-11-22", "full_pays": 12.0, "lg": "nfl", "lgs": ["nfl"], "allowed_leg_misses": 1}
state = {"bets": [card]}
E.fetch_account = lambda max_age=60, every_league=False: (state["bets"], 200.0, "test")
E.fetch_results = lambda t: {}
E.resting_sells = lambda: {}
E.fetch_scores = lambda *a, **k: {}
E.fetch_markets = lambda *a, **k: []
E.week_games = lambda *a, **k: ({}, {}, None)
E.auto_cash_checks = lambda: []
E.present = lambda *a, **k: None
E.notify = lambda *a, **k: None
E.in_pythonista = lambda: False
E.MINE.update(all_games={}, days={}, book={}, notes=[], live=True)
try:
    page, snap = E.mine_page(live=True)
except Exception as err:
    page, snap = "", {}
    print("page error", type(err).__name__, err)
ok("mine_page: a flagged combo shows Needs review", "Needs review" in page)
ok("mine_page: no fair value on the review card", "Fair value" not in page)
ok("mine_page: the review card is not marked lost and has no hold entry", snap.get("KXMVE-FLAG", {}).get("status") == "pending"
   and "KXMVE-FLAG" not in E.MINE.get("hold", {}))
state["bets"] = [dict(card, ticker="KXMVE-OK")]
del state["bets"][0]["allowed_leg_misses"]
E.ACCT_CACHE = {"at": 0, "value": None}
page2, _ = E.mine_page(live=True)
ok("mine_page: a plain combo is not marked Needs review", "Needs review" not in page2)

# (#914) a held combo flagged only because its field could not be read: its own words, no hold entry; one good read puts it back
E.UNKNOWN_MISSES.clear(); E.LEG_MISSES.clear()
E.UNKNOWN_MISSES.add("KXMVE-OK")
E.ACCT_CACHE = {"at": 0, "value": None}
page4, _ = E.mine_page(live=True)
ok("mine_page: an unreadable-field combo says it couldn't read, not that Kalshi lets it miss",
   "Needs review" in page4 and ("couldn&#x27;t read whether" in page4.replace("'", "&#x27;") or "couldn't read whether" in page4))
ok("... and has no hold entry (no take-profit / loss-cut)", "KXMVE-OK" not in E.MINE.get("hold", {}))
E.UNKNOWN_MISSES.discard("KXMVE-OK")                 # what combo_legs / combo_market_refused do after a good read
E.ACCT_CACHE = {"at": 0, "value": None}
page5, _ = E.mine_page(live=True)
ok("mine_page: after a good read it is back to normal with its hold entry", "Needs review" not in page5 and "KXMVE-OK" in E.MINE.get("hold", {}))
# the review check asks combo_has_misses for the bet's ticker, so an unknown (not yet on the account bet) is still caught
E.UNKNOWN_MISSES.clear(); E.UNKNOWN_MISSES.add("KXMVE-LATE")
state["bets"] = [dict(card, ticker="KXMVE-LATE")]
del state["bets"][0]["allowed_leg_misses"]
E.ACCT_CACHE = {"at": 0, "value": None}
page3, _ = E.mine_page(live=True)
ok("mine_page: reviews a combo through combo_has_misses even when the bet carries no flag", "Needs review" in page3)

# ---- follow-up: each guard on the card is tested against a plain control that shows the thing the guard hides ----
RES = {}
E.fetch_results = lambda t: dict(RES)
# The card's "Fair value" line (guard on fair_pay) is not testable by output: a review card is always in the pending
# group, and a pending card's value block is replaced by the cash-out box, so a Fair value line never reaches the page.


def render(ticker, flagged, res):
    RES.clear(); RES.update(res)
    c = dict(card, ticker=ticker)
    if flagged:
        c["allowed_leg_misses"] = 1
    else:
        c.pop("allowed_leg_misses", None)
    state["bets"] = [c]
    E.ACCT_CACHE = {"at": 0, "value": None}
    E.MINE.update(all_games={}, days={}, book={}, notes=[], live=True)
    return E.mine_page(live=True)


E.UNKNOWN_MISSES.clear()
ctl, _ = render("KXMVE-C3", False, {A: "no"})
rev, snap = render("KXMVE-C4", True, {A: "no"})
ok("guard (lost mark/preview): a plain card with a lost pick shows the lost mark and 'Lost on'",
   "class='n l'" in ctl and "Lost on" in ctl)
ok("guard (lost mark): the review card with a lost pick has no lost mark", "Needs review" in rev and "class='n l'" not in rev)
ok("guard (preview text): the review card says the review words, not 'Lost on'",
   "needs review: Kalshi lets this combo miss a pick" in rev and "Lost on" not in rev)
ok("guard: the review card is still pending in the snapshot", snap.get("KXMVE-C4", {}).get("status") == "pending")
