# CHECK: group=engine
# Display-only follow-ups after release 190: the shown "spent" never includes a fail-closed stand-in (an unreadable S2 live-entry file, a hedge row
# with no recorded cost), the money (room, room_entry, spent) is unchanged, the card/strip wording, and the Yesterday card counts a panel combo
# bought 11-40 days before it settled once. Synthetic numbers; no dollar balances.
import os, json, time, tempfile, importlib.util, datetime as _dt
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
spec = importlib.util.spec_from_file_location("E", "wahome/engine.py"); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
E.store_open(os.path.join(tempfile.mkdtemp(), "h.db")); E._panel_table(); E.HERE = tempfile.mkdtemp()
E.SELL_LOG = os.path.join(E.HERE, "sells.jsonl")
E.fetch_account = lambda **k: ([], 300.0, None)
E.can_trade = lambda: True
E.TRADING_PAUSED = None
ok = lambda n, c: print(("PASS " if c else "FAIL ") + n)
REPO = os.environ.get("REPO", "../..")
FA = open(os.path.join(REPO, "watcher/spa/fullauto.js"), encoding="utf-8").read()
TD = open(os.path.join(REPO, "watcher/spa/today.js"), encoding="utf-8").read()
NOW = time.time(); DAY = E._panel_day(NOW)
E.panel_record = lambda: {"paper": {"ready": True, "bets": 60, "pl": 40.0, "days": 20, "days_up": 14, "clv": 0.01}, "real": {}}
E.fa_set(True, limits={"cap": 100, "max_open": 30, "day_loss": 100})
E._fa_rows = lambda now, days=None: []
def wr(lines):
    with open(E.SELL_LOG, "w", encoding="utf-8") as f:
        f.write("".join(l if l.endswith("\n") else l + "\n" for l in lines))
def row(**k): return json.dumps(dict({"at": int(NOW), "result": "hedged"}, **k))
def reset():
    E._FA_HEDGE_SPEND.update(key=None, val=0.0, bad=False, standin=0.0)
    wr([])

# (4) a hedge with no recorded cost counts at the hedge cap for the money, but is not shown as spent
reset(); cap = E.hedge_cap_now()
wr([row(ticker="T1", hedge_cost=3.0), row(ticker="T2")])
v = E.fa_check(now=NOW)
ok("no-cost hedge row: money counts it at the hedge cap", abs(v["hedge_spent"] - (3.0 + cap)) < 1e-9 and abs(v["spent"] - (3.0 + cap)) < 1e-9)
ok("...but the shown spend is only the recorded 3", v["spent_shown"] == 3.0 and v["hedge_standin"] == round(cap, 2))
ok("...the card says the dollar amount it is counted at, not 'its limit'", ("counted at " + E.money(cap) + ", the most one hedge may spend.") in " ".join(v["blockers"]) and "its limit" not in " ".join(v["blockers"]))
ok("...the rooms are unchanged (fail closed)", abs(v["room"] - max(0.0, 100.0 - 3.0 - cap)) < 1e-9)
v = E.fa_check(now=NOW)
ok("...same from the cache", v["spent_shown"] == 3.0)
wr([row(ticker="T1", hedge_cost=3.0), row(ticker="T1")])
E._FA_HEDGE_SPEND.update(key=None)
ok("a priced and an unpriced row of one hedge: counted once at the larger, shown at the recorded one", E.fa_check(now=NOW)["spent_shown"] == 3.0)

# (4) the S2 live-entry file unreadable: the whole cap counts for the money, never as spent in what is shown
reset()
real_ul = E._ltt_unclear_read
E._ltt_unclear_read = lambda day, fb: (float(fb), True)
v = E.fa_check(now=NOW)
ok("unreadable S2 file: money still the whole cap, no room", v["spent"] == 100.0 and v["room"] == 0.0 and v["room_entry"] == 0.0)
ok("...shown spend is 0, flag set, no 'of $' line", v["spent_shown"] == 0.0 and v["live_unreadable"] is True and not any("of $" in x for x in v["blockers"]))
ok("...calm reason", "Full auto can't read its record of in-game bets, so it's holding off for now." in v["blockers"])
fv = E.fa_today_view()
ok("the Today strip gets the flag and the real spend", fv["live_unreadable"] is True and fv["spent"] == 0.0)
E._ltt_unclear_read = real_ul
# real helper: a broken file is unreadable, a good one is dollars; ltt_unclear_spend keeps returning the stand-in
real_load = E.ltt_load
def boom(): raise RuntimeError("x")
E.ltt_load = boom
ok("ltt_unclear_spend still returns the whole cap when unreadable", E.ltt_unclear_spend(DAY, 100.0) == 100.0 and E._ltt_unclear_read(DAY, 100.0) == (100.0, True))
E.ltt_load = lambda: {"trades": {"a": {"state": "unclear", "day": DAY, "stake": 7.5, "filled": 0}, "b": {"state": "held", "day": DAY, "stake": 9}}}
ok("a readable file: the unclear dollars, not flagged", E._ltt_unclear_read(DAY, 100.0) == (7.5, False))
v = E.fa_check(now=NOW)
ok("readable unclear stake is shown as spent", v["spent_shown"] == 7.5 == v["spent"] and v["live_unreadable"] is False)
E.ltt_load = real_load
reset()
ok("nothing wrong: shown equals spent", (lambda v: v["spent_shown"] == v["spent"] == 0.0 and not v["hedge_unreadable"] and not v["live_unreadable"])(E.fa_check(now=NOW)))

# (1)(2)(3) page strings
ok("card: the unreadable-hedge sentence is no longer printed under 'Spent today' (the blocker list says it once)", "couldn't read today's hedge record" not in FA)
ok("card: the reserve line is gated on Full auto being on", "${on&&v.hedge_reserve_pct?" in FA and "${v.hedge_reserve_pct?" not in FA)
ok("strip: same wording as the card, keeps the bought count", "Full auto can't read today's hedge record, so it's holding off for now · ${f.bought||0} bought today" in TD)
ok("strip: in-game-bets wording, keeps the bought count", "Full auto can't read its record of in-game bets, so it's holding off for now · ${f.bought||0} bought today" in TD and "live-entry" not in TD)

# (5) a panel combo bought 11 and 35 days before it settles counts once on the settle-day card
D = "2026-03-10"; d0 = _dt.date.fromisoformat(D)
def leg(t): return {"ticker": t, "pick": t, "game": "A at B", "side": "yes"}
def put(day, items): E.STORE["db"].execute("insert or replace into panel values(?,?,?,?,?)", (day, "real", time.time(), "approved", json.dumps({"items": items})))
def item(i, mk): return {"id": i, "kind": "combo", "state": "bought", "stake": 5, "legs": [leg(i)], "result": "won", "pl": 3.0, "pl_real": 3.0, "chance": 0.6, "market": mk}
old11 = (d0 - _dt.timedelta(days=11)).isoformat(); old35 = (d0 - _dt.timedelta(days=35)).isoformat()
put(old11, [item("P11", "MK11")]); put(old35, [item("P35", "MK35")])
st = _dt.datetime.fromisoformat(D).replace(tzinfo=E.PACIFIC).timestamp() + 3600
for m in ("MK11", "MK35"):
    E.store_x("insert or replace into bets(combo, first_seen, cost, pays, back, legs, status, settled) values(?,?,?,?,?,?,?,?)",
              (m, st - 9e5, 5, 8, 8, json.dumps(["x", "y"]), "won", st))
r = E.recap(D)
ok("the 11-day-old and 35-day-old panel combos each count once (two rows, no 'Combo (N picks)' twin)", len(r["bets"]) == 2 and not any(b["what"].startswith("Combo (") for b in r["bets"]) and r["pl"] == 6.0)
