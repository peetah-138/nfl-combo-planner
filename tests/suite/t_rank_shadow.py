# CHECK: group=engine
# (#172) The rank shadow: record-only. For each panel candidate it queues, in memory, both rankings side by side (Kalshi price edge vs
# calibrated expected profit net of the combo fee and spread) and later scores them on finished games. Held here: live candidates, the
# chooser's picks and stakes are byte-identical with the switch on, off or broken; failures are swallowed; the buffer, the row table and the
# once-per-10-minutes rule are capped; the own hit rate falls back to the books' chance and is never zero; the settlement fills hit, bought
# and the net after the combo fee; nothing in the engine reads the table to decide anything (the single whitelisted reader is rs_cal_rows, used by the combo edge's calibration) or calls rank_gate_rows; and each rule has a
# mutant that the check catches.
import os, time, json, copy, tempfile, importlib.util
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
spec = importlib.util.spec_from_file_location("E", "wahome/engine.py"); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
E.injury_note = lambda code, *teams, hours=48: ([], False)
import datetime as _dt; _u = _dt.datetime.now(_dt.timezone.utc); E.PACIFIC = _dt.timezone(_dt.timedelta(hours=round(12 - _u.hour - _u.minute / 60)))
E.store_open(os.path.join(tempfile.mkdtemp(), "h.db")); E.HERE = tempfile.mkdtemp()
E.SIZING_FILE = os.path.join(E.HERE, "s.json"); E.CUTOFF_FILE = os.path.join(E.HERE, "c.json")
E.BUY_FLAG = os.path.join(E.HERE, "panel_buy.flag")
E.fetch_account = lambda **k: ([], 300.0, None)
E.account_events = lambda *a, **k: set()
E.kalshi_send = lambda *a, **k: {}
ok = lambda n, c: print(("PASS " if c else "FAIL ") + n)
now = time.time()
near = lambda a, b, t=1e-6: a is not None and abs(a - b) < t

# ---- the fixture: the same stubs as t_panelgame (three NHL games, real chooser), so panel_collect builds singles, early and combos
E.load_book_state = lambda snap: {}
E.fetch_markets = lambda: []
tag = time.strftime("%y%b%d", time.gmtime(now)).upper()
EV = [f"KXNHLGAME-{tag}PHIBOS", f"KXNHLGAME-{tag}COLSJ", f"KXNHLGAME-{tag}VGKLAK"]
names = [("Philadelphia Flyers", "Boston Bruins"), ("Colorado Avalanche", "San Jose Sharks"), ("Vegas Golden Knights", "Los Angeles Kings")]
live_games = {}
for ev, (n1, n2) in zip(EV, names):
    E.KICKOFF[ev] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now + 5 * 3600))
    live_games[ev] = [{"event": ev, "ticker": ev + "-A", "abbr": "A", "pick": n1, "p": .40, "tie": False, "bid": .38, "exp": "", "fair": .52, "fair_book": .50, "src": "Pinnacle"},
                      {"event": ev, "ticker": ev + "-B", "abbr": "B", "pick": n2, "p": .62, "tie": False, "bid": .60, "exp": "", "fair": .48, "fair_book": .50, "src": "Pinnacle"}]
E.week_games = lambda mk, **k: ({e: [dict(x) for x in s] for e, s in live_games.items()}, {}, None)
E.attach_fair = lambda g, b: None
E.record_closes = lambda g, c: None
E.live_panel_on = lambda: False
E.calib_fair = lambda code, fair, ticker=None: fair
E.line_candidates = lambda code, everything=False: []
E.sell_early_candidates = lambda g: []
E.value_combos = lambda g, k=6, live_ok=(), max_legs=None, per_n=None: [{"legs": [g[EV[0]][0], g[EV[2]][0]], "value_pct": 1.2},
                                                                       {"legs": [g[EV[0]][0], g[EV[1]][0], g[EV[2]][0]], "value_pct": 1.3}]
E.predict_quote = lambda c: None
E.combo_cutoff = lambda *a, **k: 0.9
E._held_all = lambda: []


def collect():
    E.PANEL_POOL.clear()
    return E.panel_collect({}, "nhl", log=lambda *a: None)


def reset():
    E.RS_BUF["rows"].clear(); E.RS_BUF["seen"].clear(); E.RS_OWN["cells"].clear(); E.RS_OWN["at"] = 0.0
    E.CFG.pop("rank_shadow", None)


def dumped(c):
    return json.dumps(c, sort_keys=True, default=str)


def picked(c):
    return dumped(E.choose_panel(copy.deepcopy(c), 60.0, 600.0))


# ---- A. byte-identical: the switch on, off, and every internal broken
reset()
on = collect()
q_on = len(E.RS_BUF["rows"])
ok("A the shadow queued rows from a normal pass (combos and straights)", q_on >= 3 and {r["kind"] for r in E.RS_BUF["rows"]} >= {"combo", "single"})
picks_on = picked(on)
reset(); E.CFG["rank_shadow"] = False
off = collect()
ok("A switch off: nothing queued", len(E.RS_BUF["rows"]) == 0)
reset()
real_hit = E.own_hit_rate
E.own_hit_rate = lambda *a, **k: 1 / 0
broken = collect()
E.own_hit_rate = real_hit
ok("A a broken helper is swallowed (the pass still returns its candidates)", len(broken) == len(on) and len(E.RS_BUF["rows"]) == 0)
reset()
real_rs = E.rank_shadow
E.rank_shadow = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("boom"))
raised = collect()
E.rank_shadow = real_rs
ok("A even a rank_shadow that raises past its own guard cannot reach the panel", dumped(raised) == dumped(on))
ok("A candidates byte-identical with the switch on, off and broken", dumped(on) == dumped(off) == dumped(broken))
ok("A the chooser's picks, stakes and order byte-identical on, off and broken", picks_on == picked(off) == picked(broken))
ok("A the pass left no candidate carrying a shadow field", not any(k in c for c in on for k in ("rank_p", "ev_cal", "chance_cal", "rank_shadow")))

# a mutant shadow that edits a candidate is caught by the same comparison
reset()


def mutating(code, cands, games=None, now=None):
    cands[0]["legs"][0]["fair"] = 0.01
    return 0
E.rank_shadow = mutating
mut = collect()
E.rank_shadow = real_rs
ok("A mutant: a shadow that edits a live candidate is caught by the byte comparison", dumped(mut) != dumped(on))
reset()
E.rank_shadow = lambda code, cands, games=None, now=None: cands.append({"id": "x", "kind": "single", "legs": []}) or 0
mut2 = collect()
E.rank_shadow = real_rs
ok("A mutant: a shadow that adds a candidate is caught", dumped(mut2) != dumped(on))
reset()
E.RS_BUF["rows"].clear()

# ---- B. the rows: both ranks, the fee, the spread, no mutation, once per gap, caps
reset()
cands = collect()
rows = list(E.RS_BUF["rows"])
combos = [r for r in rows if r["kind"] == "combo"]
before = dumped(cands)
reset(); E.rank_shadow("nhl", cands, live_games, now)
ok("B rank_shadow does not mutate its input", dumped(cands) == before)
rows = list(E.RS_BUF["rows"])
c2 = next(r for r in rows if r["kind"] == "combo" and r["n"] == 2)
ok("B ranks run 1..n in both orders", sorted(r["rank_p"] for r in rows) == list(range(1, len(rows) + 1)) and sorted(r["rank_e"] for r in rows) == list(range(1, len(rows) + 1)))
pc = next(c for c in cands if c["kind"] == "combo" and len(c["legs"]) == 2)
ok("B the pay multiple is pct x fair_mult and the fee is 7% x (1 - 1/M)", near(c2["fee"], E.FEE_RATE * (1 - 1 / c2["mult"])) and near(c2["mult"], pc["pct"] * pc["fair_mult"], 1e-6))
ok("B the books' chance is the product of the legs' fair_book", near(c2["ch_books"], 0.25))
ok("B with no own history the calibrated chance IS the books' chance", near(c2["ch_cal"], c2["ch_books"]) and c2["own_n"] == 0)
ok("B EV = chance x multiple - 1 - fee", near(c2["ev_cal"], c2["ch_cal"] * c2["mult"] - 1 - c2["fee"]))
ok("B the spread comes from the bids (1 - prod(bid/ask)), and is empty when a bid is missing", near(c2["spread"], 1 - (0.38 / 0.40) ** 2, 1e-3))
reset(); nb = {e: [dict(x, bid=None) for x in s] for e, s in live_games.items()}; E.rank_shadow("nhl", cands, nb, now)
ok("B no bid = spread left empty, never invented", all(r["spread"] is None for r in E.RS_BUF["rows"] if r["kind"] == "combo"))
reset(); n1 = E.rank_shadow("nhl", cands, live_games, now); n2 = E.rank_shadow("nhl", cands, live_games, now + 300); n3 = E.rank_shadow("nhl", cands, live_games, now + 700)
ok("B once per candidate per 10 minutes", n1 > 0 and n2 == 0 and n3 == n1)
reset(); E.RS["buf_max"] = 4; E.rank_shadow("nhl", cands, live_games, now); capped = len(E.RS_BUF["rows"]); E.RS["buf_max"] = 400
ok("B the in-memory buffer is capped", capped == 4)
reset(); E.CFG["rank_shadow"] = False
ok("B kill switch: nothing queued", E.rank_shadow("nhl", cands, live_games, now) == 0 and not E.RS_BUF["rows"])
reset(); E.ROLE_BACKUP = True
ok("B the backup copy records nothing", E.rank_shadow("nhl", cands, live_games, now) == 0)
E.ROLE_BACKUP = False
reset()
ok("B garbage in (None, empty, a leg with no price) is swallowed", E.rank_shadow("nhl", None) == 0 and E.rank_shadow("nhl", [{"kind": "combo", "legs": [{}]}]) == 0
   and E.rank_shadow("nhl", [{"kind": "combo"}], 5) == 0)

# no network or db in the note: it must run with both removed
reset()
real_x, real_rows, real_get = E.store_x, E.store_rows, E.requests
E.store_x = E.store_rows = lambda *a, **k: 1 / 0
E.requests = None
try:
    ran = E.rank_shadow("nhl", cands, live_games, now)
except Exception:
    ran = -1
E.store_x, E.store_rows, E.requests = real_x, real_rows, real_get
ok("B the note touches no database and no network", ran > 0)

# ---- C. own_hit_rate: fallbacks, never zero, shrinkage
reset()
r, n = E.own_hit_rate("combo", 2, "6-12x", "nhl", prior=0.25)
ok("C unknown cell = the books' chance with n=0", near(r, 0.25) and n == 0)
r, n = E.own_hit_rate("combo", 2, "6-12x", "nhl", prior=None)
ok("C no prior and no data = unknown (None), never a made-up zero", r is None and n == 0)
r, n = E.own_hit_rate("combo", 2, "6-12x", "nhl", prior=0.0)
ok("C a zero prior is lifted off zero", r is not None and r > 0)
cells = {("combo", 2, "6-12x", "nhl"): (1.0, 3)}
r, n = E.own_hit_rate("combo", 2, "6-12x", "nhl", prior=0.25, cells=cells)
ok("C low n (under the minimum) = the books' chance", near(r, 0.25) and n == 3)
cells = {("combo", 2, "6-12x", "nhl"): (0.0, 40)}
r, n = E.own_hit_rate("combo", 2, "6-12x", "nhl", prior=0.25, cells=cells)
ok("C 0 hits in 40 games shrinks toward the books but is not zero", 0 < r < 0.25 and near(r, E.RS["k"] * 0.25 / (40 + E.RS["k"])) and n == 40)
cells = {("combo", 2, "6-12x", "nhl"): (30.0, 40)}
r, n = E.own_hit_rate("combo", 2, "6-12x", "nhl", prior=0.25, cells=cells)
ok("C a strong own record pulls the rate up, still short of the raw rate", 0.25 < r < 0.75 and near(r, (30 + E.RS["k"] * 0.25) / (40 + E.RS["k"])))
ok("C buckets are plain", E.rs_bucket(2) == "<3x" and E.rs_bucket(7) == "6-12x" and E.rs_bucket(30) == "25x+" and E.rs_bucket(None) == "?" and E.rs_bucket(-1) == "?")
real_h = E.own_hit_rate
E.own_hit_rate = lambda kind, n_legs, b, lg, prior=None, cells=None: (0.0, 0)
reset(); E.rank_shadow("nhl", cands, live_games, now)
zero_rows = [r for r in E.RS_BUF["rows"] if r["ch_cal"] == 0]
E.own_hit_rate = real_h
ok("C mutant: a helper that returns zero is caught by the never-zero check", len(zero_rows) > 0 and E.own_hit_rate("combo", 2, "x", "nhl", prior=0.3)[0] != 0)

# ---- D. own-rate refresh from settled bets, clustered by game
reset()
E._ledger_table()
legs_a = [EV[0] + "-A", EV[1] + "-A"]
for i in range(8):
    E.store_x("insert into bets(combo, first_seen, cost, pays, legs, sports, status, p_first) values(?,?,?,?,?,?,?,?)",
              (f"k{i}", now - 86400 * 3, 5.0, 40.0, json.dumps([f"KXNHLGAME-26NOV0{i}AABB-A", f"KXNHLGAME-26NOV0{i}CCDD-A"]), "nhl", "won" if i < 2 else "lost", 0.1))
for i in range(5):                                         # five bets on ONE game count once
    E.store_x("insert into bets(combo, first_seen, cost, pays, legs, sports, status, p_first) values(?,?,?,?,?,?,?,?)",
              (f"z{i}", now - 86400, 5.0, 40.0, json.dumps(["KXNHLGAME-26NOV20XXYY-A", f"KXNHLGAME-26NOV20XXYY-B{i}"]), "nhl", "won", 0.1))
E.rs_own_refresh(now)
cell = E.RS_OWN["cells"].get(("combo", 2, "6-12x", "nhl"))
ok("D settled combos fill the cache, game-clustered (9 games, not 13 bets)", cell is not None and cell[1] == 9 and near(cell[0], 3.0))
r, n = E.own_hit_rate("combo", 2, "6-12x", "nhl", prior=0.2)
ok("D the live helper reads that cache", n == 9 and near(r, (3.0 + E.RS["k"] * 0.2) / (9 + E.RS["k"])))

# ---- E. write, then settle: hit, bought, net after the combo fee
reset(); E.store_x("delete from rank_shadow") if E._rs_table() else None
E.RS_OWN["at"] = now                                       # keep the cache as the test built it
E.rank_shadow("nhl", cands, live_games, now - 3 * 86400)
queued = list(E.RS_BUF["rows"])
wrote = E.rs_flush(now)
ok("E the flush writes what was queued, and leaves nothing queued", wrote == len(queued) and not E.RS_BUF["rows"])
t2 = next(r for r in queued if r["kind"] == "combo" and r["n"] == 2)
E.store_x("insert into bets(combo, first_seen, cost, pays, legs, sports, status, p_first) values(?,?,?,?,?,?,?,?)",
          ("bought1", now - 3 * 86400 + 120, 5.0, 40.0, json.dumps(list(reversed(t2["tickers"]))), "nhl", "pending", 0.1))   # (#173) stored in another order: still the same bet
res = {t: "yes" for t in t2["tickers"]}
E._market_results = lambda tk, failed=None: {t: res.get(t, "no") for t in tk if t in res or t.endswith("-B") or t.endswith("-A")}
E.rs_tick(now)
got = {r["cand_id"]: r for r in E.store_rows("select * from rank_shadow")}
row = got[t2["cand"]]
ok("E a combo with every leg yes is a hit, bought, net = M - 1 - fee", row["hit"] == 1 and row["bought"] == 1 and near(row["net_per_dollar"], t2["mult"] - 1 - t2["fee"], 1e-3))
lost = [r for r in got.values() if r["hit"] == 0]
ok("E a combo with a losing leg lost: net = -1 - fee, and unbought rows say 0", lost and all(near(r["net_per_dollar"], -1 - r["fee_in"], 1e-3) and r["bought"] == 0 for r in lost))
ok("E rows carry both ranks and the day", all(r["price_edge_rank"] and r["cal_ev_rank"] and r["day"] and r["n_cands"] for r in got.values()))
mut_fee = round(t2["mult"] - 1, 4)
ok("E mutant: dropping the fee from the realized net is caught", not near(row["net_per_dollar"], mut_fee, 1e-3))
# a row too young to score waits; a void row is not scored
reset(); E.rank_shadow("nhl", cands, live_games, now - 100, ) if False else None
E.store_x("delete from rank_shadow")
E.rank_shadow("nhl", cands, live_games, now - 60); E.rs_flush(now)
E.rs_tick(now)
ok("E a row under 10 minutes old waits for its result", all(r["hit"] is None for r in E.store_rows("select hit from rank_shadow")))
# caps: age and rows
E.RS["max_rows"] = 3
for i in range(6):
    E.RS_BUF["rows"].append(dict(queued[0], cand="cap%d" % i, ts=now - i))
E.rs_flush(now)
ok("E the table is capped (oldest rows go first)", E.store_rows("select count(*) n from rank_shadow")[0]["n"] <= 3)
E.RS["max_rows"] = 60000
E.RS_BUF["rows"].append(dict(queued[0], cand="old", ts=now - 200 * 86400)); E.rs_flush(now)
ok("E rows older than the keep window are dropped", E.store_rows("select count(*) n from rank_shadow where cand_id='old'")[0]["n"] == 0)
E.store_x("drop table rank_shadow"); E.RS_BUF["ddl"] = None
ok("E a missing table or database never raises", E.rs_tick(now) is not None and E.rs_flush(now) is not None)

# ---- F. nothing decides from it; the gate is not wired
src = open("wahome/engine.py").read()
lo, hi = src.index("def _rs_table"), src.index("def rank_gate_rows")
outside = src[:lo] + src[hi:]
# The ONE whitelisted reader: rs_cal_rows (the combo edge's calibration and recovery evidence; it only ever removes combos from Full auto's list, and
# only through ce_read). Anything else reading the table still fails this check.
wl_lo = outside.index("def rs_cal_rows"); wl_hi = outside.index("def ce_read", wl_lo)
outside = outside[:wl_lo] + outside[wl_hi:]
ok("F nothing outside the recorder (and the whitelisted rs_cal_rows) reads rank_shadow", "from rank_shadow" not in outside and "join rank_shadow" not in outside)
ok("F rs_cal_rows is called only by ce_read", src.count("rs_cal_rows(") == 2 and "rs_cal_rows(since" in src[src.index("def ce_read"):src.index("def ce_table")])
ok("F rank_gate_rows has no call site in the engine", src.count("rank_gate_rows(") == 1)
ok("F the switch is a known setting, default on, and listed as measurement-only", E.DEFAULTS.get("rank_shadow") is True and any("Ranking practice run" in n for n, w in E.FAL_NOT_WIRED))
ok("F the panel hook is guarded by its own try", "rank_shadow(code, cands, games)\n    except Exception:\n        pass" in src)

# ---- G. rank_gate_rows is pure and fails closed
g_in = [{"ev_per_dollar_cal": 0.30, "own_n": 12, "chance_cal": 0.2, "spread_est": 0.05},
        {"ev_per_dollar_cal": 0.50, "own_n": 2, "chance_cal": 0.2},
        {"ev_per_dollar_cal": None, "own_n": 20, "chance_cal": 0.2},
        {"ev_per_dollar_cal": 0.03, "own_n": 20, "chance_cal": 0.2, "spread_est": 0.05},
        {"ev_per_dollar_cal": 0.40, "own_n": 20, "chance_cal": None},
        {"ev_per_dollar_cal": 0.20, "own_n": 30, "chance_cal": 0.2}, {"junk": 1}]
snap = copy.deepcopy(g_in)
g = E.rank_gate_rows(g_in)
ok("G gate keeps known, backed, net-positive-after-spread rows, best first", [r["ev_per_dollar_cal"] for r in g] == [0.30, 0.20])
ok("G gate does not touch its input", g_in == snap and E.rank_gate_rows(None) == [] and E.rank_gate_rows([]) == [])
ok("G a low-n row is dropped even with a great EV (fails closed)", all(r["own_n"] >= E.RS["min_n"] for r in g))
