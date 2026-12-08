# CHECK: group=engine
# The per-combo action chooser, PR B (SELL goes live): in Full auto, for an ordinary held combo, a SELL verdict that beats HOLD by the margin
# sells through the EXISTING auto-sell path, but only in a league whose own shadow record has passed the evidence gate. Gate not passed (or a
# stale read, an unknown league, the kill switch off, Full auto off, a frozen full-slate ticket): the run is byte-identical to PR A. Stale or
# one-sided books, ties and a price under what was paid never sell. No dollar amounts anywhere. Every trading call is faked.
import os, io, json, time, tempfile, importlib.util, contextlib
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
spec = importlib.util.spec_from_file_location("E", "wahome/engine.py"); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
E.store_open(os.path.join(tempfile.mkdtemp(), "h.db")); E.HERE = tempfile.mkdtemp()
E.SMART_FILE = os.path.join(E.HERE, "smart.json"); E.SMART_CACHE["at"] = 0
E.SELL_LOG = os.path.join(E.HERE, "sells.jsonl"); E.PREGAME = os.path.join(E.HERE, "pregame.json")
E.LCS_FILE = os.path.join(E.HERE, "combo_losscut_state.json")
ok = lambda n, c: print(("PASS " if c else "FAIL ") + n)
ENG = open("wahome/engine.py", encoding="utf-8").read()
NOW = time.time()
T = "KXNBAGAME-26NOV19LALBOS-LAL"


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


SC = {"sc": None}
E.leg_score = lambda l: SC["sc"]
E.SCORES_BY["nba"] = {"at": NOW, "by": {}}
E.leg_start = lambda l, s: E.dt.datetime.fromtimestamp(NOW - 3600, E.dt.timezone.utc)
live = {"state": "in", "frac": 0.4, "detail": "Q3 7:12", "brk": False, "me": 95, "opp": 100, "wp": 0.5}
E.CFG.update(smart_sell=True, ride=2, take_profit=0, lock_trail=False, stop_loss=False, auto_hedge=False, auto_cap=5, loss_cut_default=False,
             chooser_shadow=True, chooser_live=True, auto_sell=True)
E.save_json(E.SMART_FILE, {"nba": {"floor": 1.5, "lam": 1.0, "loss": 0.2, "n": 40}}); E.SMART_CACHE["at"] = 0
h = {"label": "Combo 1", "need": [(("yes", T), "Lakers")], "pre_of": {T: 0.6}, "ch_of": {T: 0.5},
     "legs_left": [(0.5, True, 0)], "cost": 10, "p": 0.5, "pays": 20, "won_some": False, "left": 1}
BOOK = {"bid": 0.45, "ask": 0.48}
E.book_depth = lambda tk, max_age=60: dict(BOOK) if BOOK else None
E.fresh_live_score = lambda tk, side, x=None, **k: (SC["sc"], "")
FA = {"on": True}
E.fa_state = lambda: {"on": FA["on"]}
E.ROLE_BACKUP = False
GATE_OK = {"at": NOW, "ran": NOW, "by": {"nba": {"verdict": "QUALIFIES", "n": 30, "need": 20, "hold_n": 9}}}
GATE_NO = {"at": NOW, "ran": NOW, "by": {"nba": {"verdict": "COLLECTING", "n": 4, "need": 20, "hold_n": 1}}}


def gate(g):
    E.CH_LIVE.clear(); E.CH_LIVE.update(json.loads(json.dumps(g)))


def offer_for(x, t0):
    return {"offer": x, "frac": 1.0, "rfq": "x", "contracts": 20, "at": t0}


# ---- pure pieces
gate(GATE_OK)
ok("gate: a league that qualifies passes", E.chooser_live_gate("nba")[0] is True)
ok("gate: another league does not", E.chooser_live_gate("nfl")[0] is False)
ok("gate: unknown or empty league fails closed", not E.chooser_live_gate("")[0] and not E.chooser_live_gate(None)[0] and not E.chooser_live_gate("mix")[0])
gate(GATE_NO)
ok("gate: still collecting is not live", E.chooser_live_gate("nba")[0] is False)
gate(dict(GATE_OK, at=NOW - 7 * 3600))
ok("gate: a read older than the freshness limit is not live", E.chooser_live_gate("nba")[0] is False)
E.CH_LIVE.update(at=0.0, by={})
ok("gate: nothing read yet is not live", E.chooser_live_gate("nba")[0] is False)
gate(dict(GATE_OK, by={"nba": {"verdict": "FAILS", "n": 30, "need": 20, "hold_n": 9}}))
ok("gate: a verdict that failed is not live", E.chooser_live_gate("nba")[0] is False)

# the refresh reads scored rows from the database and uses the shared gate
E.store_x("delete from chooser_shadow") if E._chooser_table() else None
for i in range(30):
    E.store_x("insert into chooser_shadow (ts, ticker, kind, side, league, would_do, rules_did, gain_c, scored) values (?,?,?,?,?,?,?,?,1)",
              (1000.0 + i, "T%d" % i, "combo", "yes", "nba", "SELL", "HOLD", 10.0 + (1.0 if i % 2 else -1.0)))
for i in range(30):
    E.store_x("insert into chooser_shadow (ts, ticker, kind, side, league, would_do, rules_did, gain_c, scored) values (?,?,?,?,?,?,?,?,1)",
              (1000.0 + i, "N%d" % i, "combo", "yes", "nfl", "SELL", "HOLD", -3.0))
E.CH_LIVE.update(at=0.0, by={}, ran=0.0)
n_live = E.chooser_live_refresh(NOW, force=True)
ok("refresh: the league with a clear record passes, the losing one does not", n_live == 1 and E.chooser_live_gate("nba", NOW)[0] and not E.chooser_live_gate("nfl", NOW)[0])
E.CH_LIVE["ran"] = NOW
ok("refresh: throttled between runs", E.chooser_live_refresh(NOW + 5) == 1)
real_rows = E.store_rows
E.store_rows = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("db down"))
E.chooser_live_refresh(NOW + 5000, force=True)
E.store_rows = real_rows
ok("refresh: a failed read leaves no league live (fails closed)", E.CH_LIVE["by"] == {} and not E.chooser_live_gate("nba", NOW + 5000)[0])

# the pick (memory only)
SC["sc"] = live
E.SCORES_BY["nba"]["at"] = NOW
OFF = {"o": offer_for(14.0, NOW)}
E.fresh_offer = lambda t: OFF["o"]
gate(GATE_OK)
pk = E.chooser_live_pick("C1", h, NOW)
ok("pick: gate passed, live, a strong real offer: a pick with a gross line under the offer", pk is not None and 0 < pk["line"] <= 14.0 and pk["league"] == "nba" and pk["gain_c"] > 5.0)
ok("pick: line is where the margin is just met (a lower offer is a hold)", E.combo_decide(dict(E._chooser_inputs("C1", h, NOW), bid_c=100.0 * E.combo_sale_net_info(offer_for(pk["line"] - 0.05, NOW))[0] / 20))["action"] == "HOLD")
OFF["o"] = offer_for(6.0, NOW)
ok("pick: a weak offer (selling does not win by the margin) holds", E.chooser_live_pick("C1", h, NOW) is None)
OFF["o"] = None
ok("pick: no real offer holds", E.chooser_live_pick("C1", h, NOW) is None)
OFF["o"] = offer_for(14.0, NOW)
gate(GATE_NO)
ok("pick: gate not passed gives nothing", E.chooser_live_pick("C1", h, NOW) is None)
gate(GATE_OK)
E.CFG["chooser_live"] = False
ok("pick: kill switch off gives nothing", E.chooser_live_pick("C1", h, NOW) is None)
E.CFG["chooser_live"] = True
FA["on"] = False
ok("pick: Full auto off gives nothing", E.chooser_live_pick("C1", h, NOW) is None)
FA["on"] = True
SC["sc"] = None
ok("pick: no score holds", E.chooser_live_pick("C1", h, NOW) is None)
SC["sc"] = live
E.SCORES_BY["nba"]["at"] = NOW - 1000
ok("pick: stale score feed holds", E.chooser_live_pick("C1", h, NOW) is None)
E.SCORES_BY["nba"]["at"] = NOW
ok("pick: picked again is the same (pure, no state)", E.chooser_live_pick("C1", h, NOW) == E.chooser_live_pick("C1", h, NOW))
hs = dict(h, need=[(("yes", "KXNBASPREAD-26NOV19LALBOS-LAL5"), "Lakers")])
ok("pick: a spread leg holds", E.chooser_live_pick("C1", hs, NOW) is None)
ok("pick: bad input never raises", E.chooser_live_pick("C1", None, NOW) is None and E.chooser_live_pick("C1", {}, NOW) is None)

# the recheck on the real offer
o = offer_for(14.0, NOW)
E.time.time = lambda: NOW
ok("recheck: everything holds: ok", E.chooser_recheck("C1", h, o)[0] is True)
BOOK_SAVE = dict(BOOK)
BOOK.update(bid=0.0)
ok("recheck: no bid on the open leg: no", E.chooser_recheck("C1", h, o)[0] is False)
BOOK.clear(); BOOK.update(bid=0.45, ask=1.0)
ok("recheck: ask at a dollar (one-sided): no", E.chooser_recheck("C1", h, o)[0] is False)
BOOK.clear(); BOOK.update(BOOK_SAVE)
real_bd = E.book_depth
E.book_depth = lambda tk, max_age=60: None
ok("recheck: no book or a stale one: no", E.chooser_recheck("C1", h, o)[0] is False)
E.book_depth = real_bd
real_fl = E.fresh_live_score
E.fresh_live_score = lambda *a, **k: (None, "stale")
ok("recheck: a score that is not fresh: no", E.chooser_recheck("C1", h, o)[0] is False)
E.fresh_live_score = real_fl
SC["sc"] = dict(live, state="pre")
ok("recheck: no game in play: no", E.chooser_recheck("C1", h, o)[0] is False)
SC["sc"] = live
ok("recheck: part of the position only: no", E.chooser_recheck("C1", h, dict(o, frac=0.5, contracts=10))[0] is False)
ok("recheck: an estimate is not a real offer: no", E.chooser_recheck("C1", h, dict(o, rfq="estimate"))[0] is False)
ok("recheck: an old offer: no", E.chooser_recheck("C1", h, dict(o, at=NOW - 3600))[0] is False)
ok("recheck: a tie or small edge: no", E.chooser_recheck("C1", h, offer_for(8.0, NOW))[0] is False)
hlow = dict(h, cost=15.0)
ok("recheck: under what was paid: no, even if the numbers favour selling", E.chooser_recheck("C1", hlow, offer_for(14.0, NOW))[0] is False)
gate(GATE_NO)
ok("recheck: the gate failing between pick and sale: no", E.chooser_recheck("C1", h, o)[0] is False)
gate(GATE_OK)
E.CFG["chooser_live"] = False
ok("recheck: kill switch flipped meanwhile: no", E.chooser_recheck("C1", h, o)[0] is False)
E.CFG["chooser_live"] = True
ok("recheck: a broken input never raises", E.chooser_recheck("C1", None, None)[0] is False)
E.time.time = time.time

# ---- the live path: auto_sell_now with every trading call faked
calls = []
E.can_trade = lambda: True
E.fetch_account = lambda **k: ([{"ticker": "C1", "status": "pending", "pays": 20}], None)
E.sold_today = lambda: 0
E.smart_sell_singles = lambda: []
E.accept_cash = lambda t, floor=None: (calls.append(("accept", t, floor)), "✅ sold")[1]
E.place_hedge = lambda *a, **k: (calls.append(("hedge",) + a), (False, "faked"))[1]
E.kalshi_send = lambda *a, **k: (calls.append(("send",) + tuple(str(x) for x in a)), {})[1]
E.get_cash_offer = lambda t, f=1.0: (calls.append(("offer", t, f)), dict(OFF["o"] or offer_for(14.0, E.time.time()), at=E.time.time()))[1]
E.hands_off = lambda t: False
E.MINE["busy"] = False; E.MINE.setdefault("selling", set())
E.save_json(E.LCS_FILE, {"v": {}})
RUN = {"n": 0}
plan = {"acts": {}}
real_time_time = time.time


def scenario(tag, hold=None, price=14.0, passes=1, step=100):
    """Several passes over one combo; returns (accepts, everything the live side did as text)."""
    calls.clear(); E.COMBO_WAIT.clear()
    RUN["n"] += 1
    t0 = NOW + 20000 * RUN["n"]
    for k_ in ("peak", "tp_asked", "sl_streak", "cut_told", "sl_ready", "combo_fail_told", "ch_line", "ch_pick"):
        E.MINE[k_] = {}
    if os.path.exists(E.SELL_LOG):
        os.remove(E.SELL_LOG)
    outs = []
    try:
        for k in range(passes):
            SC["sc"] = live
            E.time.time = lambda k=k: t0 + k * step
            E.SCORES_BY["nba"]["at"] = t0 + k * step
            E.CH_LIVE["at"] = t0 + k * step
            OFF["o"] = offer_for(price, t0 + k * step)
            E.MINE["cash"] = {"C1": dict(OFF["o"])}
            E.MINE["hold"] = {"C1": dict(hold or h)}
            with contextlib.redirect_stdout(io.StringIO()):
                outs.append(E.auto_sell_now(plan))
    finally:
        E.time.time = real_time_time
    log = ""
    if os.path.exists(E.SELL_LOG):
        recs = [json.loads(x) for x in open(E.SELL_LOG, encoding="utf-8")]
        for rc in recs:
            rc.pop("when", None)
        log = json.dumps(recs, sort_keys=True, default=str)
    return [c for c in calls if c[0] == "accept"], json.dumps({"outs": outs, "calls": calls, "log": log}, sort_keys=True, default=str), log


E.CFG["chooser_live"] = True
gate(GATE_OK)
acc, txt, log = scenario("go")
ok("live: gate passed + margin: exactly one sale, through the normal accept path", len(acc) == 1 and acc[0][1] == "C1")
ok("live: the sale is logged as a per-game sell decision, in cents, no dollar signs", '"why": "chooser sell"' in log and '"chooser"' in log and "$" not in log and '"result": "sold"' in log)
acc_t, _, _ = scenario("twice quickly", passes=2, step=30)
ok("live: asked again inside 90 seconds? no, one sale only", len(acc_t) == 1)
ok("live: no hedge or other order came from it", not [c for c in calls if c[0] in ("hedge", "send")])
gate(GATE_NO)
acc0, txt0, _ = scenario("no gate")
ok("live: gate not passed: no sale", acc0 == [])
E.CFG["chooser_live"] = False
gate(GATE_OK)
acc1, txt1, _ = scenario("kill")
ok("live: kill switch off: no sale", acc1 == [])
ok("live: kill switch off is byte-identical to the gate not passed (shadow only, as PR A)", txt1 == txt0)
E.CFG["chooser_live"] = True
FA["on"] = False
acc2, txt2, _ = scenario("manual")
ok("live: Full auto off (manual mode): no sale, identical to the unpassed gate", acc2 == [] and txt2 == txt0)
FA["on"] = True
gate(GATE_OK)
acc3, _, _ = scenario("tie", price=8.0)
ok("live: selling does not beat holding by the margin: no sale", acc3 == [])
BOOK_SAVE = dict(BOOK); BOOK.clear(); BOOK.update(bid=0.0, ask=0.5)
acc4, _, _ = scenario("onesided")
ok("live: a one-sided book: no sale", acc4 == [])
BOOK.clear(); BOOK.update(BOOK_SAVE)
E.fresh_live_score = lambda *a, **k: (None, "stale")
acc5, _, _ = scenario("stale")
ok("live: a score that is not fresh: no sale", acc5 == [])
E.fresh_live_score = lambda tk, side, x=None, **k: (SC["sc"], "")
acc6, _, _ = scenario("loss", hold=dict(h, cost=15.0), price=14.0)
ok("live: an offer under what was paid is never sold by this path", acc6 == [])
# a frozen full-slate ticket: untouched
real_fs = E.fs_frozen
E.fs_frozen = lambda hold: (set(), {"C1"})
acc7, _, _ = scenario("frozen")
E.fs_frozen = real_fs
ok("live: a frozen full-slate ticket is untouched", acc7 == [])
E.CFG["auto_sell"] = False
acc8, _, _ = scenario("autosell off")
E.CFG["auto_sell"] = True
ok("live: automatic selling off: nothing", acc8 == [])
E.trading_paused = lambda: True
acc9, _, _ = scenario("paused")
E.trading_paused = lambda: False
ok("live: Pause stops it", acc9 == [])
E.sold_today = lambda: 99
accA, _, _ = scenario("capped")
E.sold_today = lambda: 0
ok("live: the daily cap stops it", accA == [])
accB, _, _ = scenario("go again")
ok("live: and it works again once those are cleared (no stuck state)", len(accB) == 1)

# ---- the view: counts only
gate(GATE_NO)
v = E.chooser_live_view()
ok("view: learning, with counts and plain words", v["on"] and "learning" in v["text"].lower() and "4 of the 20" in v["text"])
gate(GATE_OK)
v = E.chooser_live_view()
ok("view: live in a qualified league", "live in NBA" in v["text"])
E.CFG["chooser_live"] = False
ok("view: switch off says off", E.chooser_live_view()["on"] is False and "off" in E.chooser_live_view()["text"])
E.CFG["chooser_live"] = True
FA["on"] = False
ok("view: Full auto off is said plainly", "Full auto is off" in E.chooser_live_view()["text"])
FA["on"] = True
ok("view: no dollar sign anywhere", all("$" not in E.chooser_live_view()["text"] for g_ in (GATE_OK, GATE_NO) if gate(g_) is None))

# ---- the switch is registered everywhere the fullslate switch is
ok("switch: default on", E.CFG["chooser_live"] is True or E.CFG.get("chooser_live") is True)
WSRC = open("wtest/combo_watcher.py", encoding="utf-8").read()
ok("switch: in the shared and watcher-synced lists", "chooser_live" in E.SHARED_KEYS and WSRC.count('"chooser_live"') >= 3)
ok("switch: in the Settings page", "chooser_live" in open("wtest/spa/settings.js", encoding="utf-8").read())

# ---- mutants
E.CFG["chooser_live"] = True; FA["on"] = True; gate(GATE_NO)
m = mutate("chooser_live_gate", "v.get(\"verdict\") != \"QUALIFIES\"", "False")
ok("mutant: gate that ignores the verdict is caught", m("nba", NOW)[0] is True and E.chooser_live_gate("nba", NOW)[0] is False)
gate(dict(GATE_OK, at=NOW - 7 * 3600))
m = mutate("chooser_live_gate", "now - CH_LIVE[\"at\"] > CHOOSER[\"live_ttl\"]", "False")
ok("mutant: no freshness limit is caught", m("nba", NOW)[0] is True and E.chooser_live_gate("nba", NOW)[0] is False)
gate(GATE_OK)
m = mutate("chooser_live_pick", "or not _chooser_full_auto()", "")
FA["on"] = False
ok("mutant: Full-auto check dropped is caught", m("C1", h, NOW) is not None and E.chooser_live_pick("C1", h, NOW) is None)
FA["on"] = True
m = mutate("chooser_live_refresh", "chooser_gate_rows(rows, group=lg)", "{\"verdict\": \"QUALIFIES\", \"n\": 99, \"need\": 20, \"hold_n\": 9}")
E.CH_LIVE.update(at=0.0, by={}, ran=0.0)
m(NOW, force=True)
ok("mutant: a refresh that skips the gate is caught", E.chooser_live_gate("nfl", NOW)[0] is True)
E.CH_LIVE.update(at=0.0, by={}, ran=0.0)
E.chooser_live_refresh(NOW, force=True)
ok("real refresh keeps the losing league off", E.chooser_live_gate("nfl", NOW)[0] is False)
