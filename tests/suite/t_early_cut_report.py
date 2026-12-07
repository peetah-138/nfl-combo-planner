# CHECK: group=engine
# #188 early-cut shadow: (1) tools/early_cut_report.py replays a state-aware early cut vs holding, with the shared evidence gate, cents/counts only;
# (2) the record-only recorder in stop_loss_leg: a pick held ONLY by the progress clock leaves one compact row, never changes the returned answer,
# never raises, never touches the network, and is bounded. Fake data; every trading call is faked.
import os, time, tempfile, importlib.util, sqlite3, io, contextlib
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
ok = lambda n, c: print(("PASS " if c else "FAIL ") + n)
spec = importlib.util.spec_from_file_location("R", os.path.join(os.environ["REPO"], "tools", "early_cut_report.py"))
R = importlib.util.module_from_spec(spec); spec.loader.exec_module(R)

# ---- the replay (pure)
def row(i, mq, bid, ask, out, game=None, ts=None, side="yes"):
    return {"ts": ts if ts is not None else 1000.0 + i, "ticker": "T%d" % i, "side": side, "league": "nba", "game": game or "G%d" % i,
            "mq": mq, "bid": bid, "ask": ask, "leg_out": out}
c, cands = R.replay([row(1, 0.05, 0.20, 0.23, 0)])
ok("model well under the net bid and the pick lost: cut beats hold", c["would_cut"] == 1 and cands[0][1] > 0.15)
c, cands = R.replay([row(1, 0.05, 0.20, 0.23, 1)])
ok("...and the pick won: cutting cost the whole payout", cands[0][1] < -0.7)
c, cands = R.replay([row(1, 0.40, 0.20, 0.23, 0)])
ok("model above the bid: the replay holds (no would-cut)", c["scored"] == 1 and c["would_cut"] == 0)
c, _ = R.replay([row(1, 0.05, None, None, 0)])
ok("no book: counted, not replayed", c["no_book"] == 1 and c["scored"] == 0)
c, _ = R.replay([row(1, 0.05, 0.10, 0.30, 0)])
ok("a book wider than LIVE_SPREAD: counted, not replayed", c["thin_book"] == 1 and c["scored"] == 0)
c, _ = R.replay([row(1, None, 0.2, 0.22, 0)])
ok("no model chance: counted, not replayed", c["no_model"] == 1)
c, _ = R.replay([row(1, 0.05, 0.2, 0.22, None), row(2, 0.05, 0.2, 0.22, -1)])
ok("unsettled or void: not scored", c["unscored"] == 2)
c, cands = R.replay([row(1, 0.05, 0.20, 0.22, 0, game="G"), row(2, 0.05, 0.20, 0.22, 0, game="G")])
ok("one would-cut row per game and pick", c["would_cut"] == 1 and c["games"] == 1)

# ---- the gate
good = [(i, 0.10 + (0.01 if i % 2 else -0.01), "nba") for i in range(30)]
g = R.gate(good)
ok("a clear, steady gain qualifies", g["verdict"] == "QUALIFIES" and g["n"] == 30 and g["boot_low"] > 0)
ok("thin data is COLLECTING", R.gate(good[:8])["verdict"] == "COLLECTING" and R.gate([])["verdict"] == "COLLECTING")
bad_new = [(i, 0.10 + (0.01 if i % 2 else -0.01), "nba") for i in range(21)] + [(100 + i, -0.5, "nba") for i in range(9)]
ok("a newest-30% that loses fails the sign check", R.gate(bad_new)["verdict"] == "FAILS")
noisy = [(i, (0.6 if i % 2 else -0.5), "nba") for i in range(30)]
ok("noise with a bootstrap low end under 0 fails", R.gate(noisy)["verdict"] == "FAILS")
ok("the bootstrap is deterministic", R.gate(noisy)["boot_low"] == R.gate(noisy)["boot_low"])

# ---- knob_shadow summary
ks = R.knob_summary([{"knob": "sl_prog", "status": "would have loosened", "league": "nba", "share": 0.05, "hold": 3.0},
                     {"knob": "sl_prog", "status": "qualifies", "league": "nba", "share": 0.05, "hold": 3.0},
                     {"knob": "sl_drop", "status": "would have loosened", "league": "nfl", "share": -0.01, "hold": -1.0}])
ok("knob summary counts only would-have-loosened", ks["sl_prog"]["rows"] == 1 and ks["sl_drop"]["rows"] == 1)
ok("...and how many had a positive logged replay", ks["sl_prog"]["positive"] == 1 and ks["sl_drop"]["positive"] == 0)

# ---- end to end on a file: RESULT lines, read-only, no dollar sign, empty file is COLLECTING
d = tempfile.mkdtemp(); p = os.path.join(d, "h.db")
con = sqlite3.connect(p)
con.execute("create table early_cut_shadow(id integer primary key, ts real, ticker text, side text, league text, game text, frac real, played real, lead real, mq real, p real, pre real, bid real, ask real, floor real, would_cut integer, leg_out integer)")
con.execute("create table knob_shadow(ts real, league text, knob text, status text, share real, hold real, hold_n int, band int)")
con.execute("insert into knob_shadow values(1,'nba','sl_prog','would have loosened',0.04,2.0,4,12)")
for i in range(30):
    con.execute("insert into early_cut_shadow(ts,ticker,side,league,game,frac,played,lead,mq,p,pre,bid,ask,floor,would_cut,leg_out) values(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (1000 + i, "T%d" % i, "yes", "nba", "G%d" % i, 0.7, 0.3, -12, 0.04, 0.2, 0.6, 0.20, 0.22, 0.5, 1, 0))
con.commit(); con.close()
before = open(p, "rb").read()
buf = io.StringIO()
with contextlib.redirect_stdout(buf):
    rc = R.main(["--db", p])
out = buf.getvalue()
ok("main exits 0, prints the three RESULT lines", rc == 0 and all(("RESULT " + k) in out for k in ("early_cut_counts", "early_cut_h1", "early_cut_verdict")))
ok("counts line has the rows and the knob rows", "RESULT early_cut_counts rows=30 " in out and "knob_loosen_sl_prog=1 knob_loosen_sl_drop=0" in out)
ok("verdict QUALIFIES on 30 clean rows", "RESULT early_cut_verdict QUALIFIES" in out)
ok("no dollar sign anywhere", "$" not in out)
ok("the file is untouched (read-only)", open(p, "rb").read() == before)
p2 = os.path.join(d, "empty.db"); sqlite3.connect(p2).close()
buf = io.StringIO()
with contextlib.redirect_stdout(buf):
    rc = R.main(["--db", p2])
ok("a file with neither table: COLLECTING, exit 0", rc == 0 and "RESULT early_cut_verdict COLLECTING" in buf.getvalue() and "rows=0 " in buf.getvalue())
buf = io.StringIO()
with contextlib.redirect_stdout(buf):
    rc = R.main(["--db", os.path.join(d, "missing.db")])
ok("a missing file: exit 1, no crash", rc == 1)

# ---- the recorder in the engine
spec = importlib.util.spec_from_file_location("E", "wahome/engine.py"); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
E.store_open(os.path.join(tempfile.mkdtemp(), "h.db")); E.HERE = tempfile.mkdtemp()
now = time.time()
T = "KXNBAGAME-26NOV19LALBOS-LAL"
SC = {"sc": None}
E.leg_score = lambda l: SC["sc"]
E.SCORES_BY["nba"] = {"at": now, "by": {}}
E.leg_start = lambda l, s: E.dt.datetime.fromtimestamp(now - 3600, E.dt.timezone.utc)
early = {"state": "in", "frac": 0.7, "detail": "Q1 4:00", "brk": False, "me": 20, "opp": 35, "wp": 0.1}
late = dict(early, frac=0.3)
PR = {"prog": 0.50, "drop": 0.20, "key": None}
E.ECS["on"] = True; E.ECS_BUF["rows"].clear(); E.ECS_BUF["seen"].clear()

def called(pre, ch, sc, pr=PR, t=T):
    SC["sc"] = sc
    return E.stop_loss_leg(t, "yes", pre, ch, pr, now)

E.ECS["on"] = False
off = [called(0.6, 0.15, early), called(0.6, 0.15, late), called(0.6, 0.45, early), called(0.6, 0.15, None)]
ok("recorder off: no rows", not E.ECS_BUF["rows"])
E.ECS["on"] = True; E.ECS_BUF["seen"].clear()
on = [called(0.6, 0.15, early), called(0.6, 0.15, late), called(0.6, 0.45, early), called(0.6, 0.15, None)]
ok("the returned answers are identical with the recorder on or off", on == off)
ok("early + in trouble: 'too early in the game' and ONE row", on[0] == (False, "too early in the game") and len(E.ECS_BUF["rows"]) == 1)
r = E.ECS_BUF["rows"][0]
ok("row has game, league, share left, lead, chance, price, floor", r["game"] == "KXNBAGAME-26NOV19LALBOS" and r["league"] and r["frac"] == 0.7 and r["lead"] == -15 and r["p"] == 0.15 and r["floor"] == 0.5 and r["mq"] is not None and 0 <= r["mq"] <= 1)
ok("would-cut flag is 0/1", r["would_cut"] in (0, 1))
ok("a late game (clock passed) leaves no row", len(E.ECS_BUF["rows"]) == 1)
ok("not far enough below pregame: no row (blocked by more than the clock)", len(E.ECS_BUF["rows"]) == 1)
called(0.6, 0.15, early)
ok("the same pick again inside the gap: no second row", len(E.ECS_BUF["rows"]) == 1)
E.ECS_BUF["seen"].clear(); called(0.6, 0.15, early)
ok("after the gap: a new row", len(E.ECS_BUF["rows"]) == 2)
ok("a price above SL_UNDER: no row", (E.ECS_BUF["seen"].clear(), called(0.9, 0.7, early), len(E.ECS_BUF["rows"]))[2] == 2)
# the MORE_PROG_MIN floor path (smart sell more B): the same call with prog raised to 0.5
E.ECS_BUF["rows"].clear(); E.ECS_BUF["seen"].clear()
ok("a raised floor (MORE_PROG_MIN) still holds and still records", called(0.6, 0.15, dict(early, frac=0.45), dict(PR, prog=0.60)) == (False, "too early in the game") and len(E.ECS_BUF["rows"]) == 1)
# a held book copy is read, never fetched
E.ECS_BUF["rows"].clear(); E.ECS_BUF["seen"].clear()
E.BOOK_DEPTH[T] = (now, {"bid": 0.14, "ask": 0.16, "spread": 0.02})
called(0.6, 0.15, early)
ok("a fresh in-memory book is recorded", E.ECS_BUF["rows"][0]["bid"] == 0.14 and E.ECS_BUF["rows"][0]["ask"] == 0.16)
E.BOOK_DEPTH.clear(); E.ECS_BUF["rows"].clear(); E.ECS_BUF["seen"].clear()
called(0.6, 0.15, early)
ok("no book held: bid/ask are None", E.ECS_BUF["rows"][0]["bid"] is None)

# never raises into the trade path, never goes to the network
class Boom(Exception): pass
def boom(*a, **k): raise Boom()
real_sport, real_req = E.ticker_sport, E.requests.get
E.ECS_BUF["rows"].clear(); E.ECS_BUF["seen"].clear()
E.requests.get = boom
E.live_model_chance = boom
res = called(0.6, 0.15, early)
ok("a recorder error (model blows up) still returns the same answer", res == off[0] and isinstance(res, tuple))
E.ECS_BUF["seen"].clear()
E.ECS_BUF["lock"] = None                                # even a broken buffer cannot raise
ok("a broken buffer still returns the same answer", called(0.6, 0.15, early) == off[0])
E.ECS_BUF["lock"] = E.threading.Lock()
E.requests.get = real_req
import importlib as _il
E.live_model_chance = _il.util.module_from_spec(spec) and None or E.live_model_chance
E2spec = importlib.util.spec_from_file_location("E2", "wahome/engine.py"); E2 = importlib.util.module_from_spec(E2spec); E2spec.loader.exec_module(E2)
E.live_model_chance = E2.live_model_chance

# bounded buffer
E.ECS_BUF["rows"].clear(); E.ECS_BUF["seen"].clear()
for i in range(E.ECS["buf_max"] + 50):
    E._ecs_note("KXNBAGAME-26NOV19LALBOS-X%d" % i, "yes", 0.6, 0.15, PR, early, now, 0.3)
ok("the in-memory queue is capped", len(E.ECS_BUF["rows"]) == E.ECS["buf_max"])

# the follow-up pass writes, resolves, caps, and never raises
E.ECS_BUF["rows"].clear(); E.ECS_BUF["seen"].clear()
E._ecs_note(T, "yes", 0.6, 0.15, PR, early, now - 7200, 0.3)
E._ecs_note(T.replace("LAL", "BOS", 1) if False else "KXNBAGAME-26NOV19LALBOS-BOS", "yes", 0.6, 0.15, PR, early, now - 7200, 0.3)
E.requests.get = boom
ok("with no network the pass still writes the rows and does not raise", E.ecs_tick(now) >= 2)
rows = E.store_rows("select * from early_cut_shadow")
ok("rows landed with no result yet", len(rows) == 2 and all(r["leg_out"] is None for r in rows))
E.requests.get = real_req
E._market_results = lambda tks, failed=None: {T: "yes", "KXNBAGAME-26NOV19LALBOS-BOS": "no"}
E.ecs_tick(now)
got = {r["ticker"]: r["leg_out"] for r in E.store_rows("select ticker, leg_out from early_cut_shadow")}
ok("results fill leg_out for the pick's own side", got[T] == 1 and got["KXNBAGAME-26NOV19LALBOS-BOS"] == 0)
E.ECS["max_rows"] = 1
E.ecs_tick(now)
ok("the table is row-capped", E.store_rows("select count(*) n from early_cut_shadow")[0]["n"] == 1)
E.STORE["db"] = None
ok("no database: the pass returns 0, no raise", E.ecs_tick(now) == 0)
