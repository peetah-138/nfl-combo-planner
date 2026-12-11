# CHECK: group=engine
# Refused-offer BACKFILL (tools/refused_offer_backfill.py): past "offer too low" refusals rebuilt from the auto cash-out log + the history
# file, into its OWN table (never `refused_offer`), rows flagged backfilled = 1, REPORT-ONLY. Proves: the scoring equals the live recorder's on
# a REAL faked round (parity), the follow-up windows equal the live filler's, idempotent, dry run writes nothing, the live table and the
# engine's gate query never see backfilled rows, no dollars stored or printed. Fake data; every trading call is faked.
import os, time, tempfile, importlib.util, sqlite3, io, contextlib, json
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
ok = lambda n, c: print(("PASS " if c else "FAIL ") + n)
REPO = os.environ["REPO"]
def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m); return m
B = load("B", os.path.join(REPO, "tools", "refused_offer_backfill.py"))
E = load("E", "wahome/engine.py")
dbp = os.path.join(tempfile.mkdtemp(), "h.db")
E.store_open(dbp); E.HERE = tempfile.mkdtemp()
now = time.time()
T = "KXMVECROSS-26NOV19AAA"
E._rfo_table(); E._ledger_table()
E.store_x("create table if not exists offers(ts real, combo text, p real, pays real, hold real, offer real, real_offer int, verdict text)")
E.flex_shadow_table()

# ---- parity with the LIVE recorder: a real faked round through _accept_with_retries, then the same refusal rebuilt from its log line
state = {"offer": 8.0}
def fake_offer(t, frac=1.0): return {"offer": state["offer"], "contracts": 10, "frac": 1.0, "rfq": "r2", "quote": "q2", "ticker": t}
def fake_accept(o, ticker=None):
    E.ACCEPT_ERR[ticker or ""] = "quote 12.50 expired"; return "cancelled"
E.get_cash_offer = fake_offer; E.accept_once = fake_accept
E.flex_on = lambda: False; E._cash_pause = lambda *a, **k: None; E.cash_gap = lambda: 0
E.trading_paused = lambda: False; E.can_trade = lambda: True; E.resting_sells = lambda: {}
E.CFG["auto_sell"] = True
first = {"offer": 9.5, "contracts": 10, "frac": 1.0, "rfq": "r1", "quote": "q1", "ticker": T}
h = {"cost": 6.0, "pays": 10, "p": 0.80, "label": "test combo"}
def live_round(offer, cutting=False, cost_floor=6.0):
    state["offer"] = offer
    E.RFO_BUF["rows"].clear(); E.RFO_BUF["seen"].clear()
    E._CASH_CTX.auto, E._CASH_CTX.line, E._CASH_CTX.cost_floor, E._CASH_CTX.cutting = True, 9.0, (None if cutting else cost_floor), cutting
    E._CASH_CTX.first_offer = None
    E.MINE["cash"][T] = first
    try:
        E._accept_with_retries(T, first, h, "lbl", 1.0, 9.5)
    finally:
        E._CASH_CTX.auto, E._CASH_CTX.line, E._CASH_CTX.cost_floor, E._CASH_CTX.cutting = False, None, None, False
    info = dict(E.CASH_LAST.get(T) or {})
    q = E.RFO_BUF["rows"][0]
    rec = {"at": q["ts"] + 3, "ticker": T, "result": "failed", "stop": info["stop"], "why": "plan", "low_offer": info["low_offer"], "line": info["line"],
           "floor": info["floor"], "pays": h["pays"], "frac": 1.0, "chance": round(h["p"], 4), "tries": info["tries"],
           "purpose": "cut a loss" if cutting else "take a profit"}
    return q, rec
SAME = ("ratio_bar", "ratio_floor", "offer_share", "p_start", "p_trend", "first_fail", "fail_note", "purpose", "rnd", "auto") + B.WOULD
for label, offer, cut in (("8.00 under the bar and every tolerance", 8.0, False), ("8.90 inside the 2% tolerance", 8.9, False),
                          ("8.70 inside 4% not 2%", 8.7, False), ("8.40 inside 8% only", 8.4, False), ("a loss cut", 8.0, True)):
    q, rec = live_round(offer, cutting=cut)
    row, why = B.derive(rec)
    tol = 0.002 if cut else 0          # a loss cut's bar is a computed share of its first offer: logged to the cent, so the ratio can differ in the 3rd decimal (never scored anyway)
    ok("parity with the live row, %s: %s" % (label, [c for c in SAME if row and row.get(c) != q.get(c)]),
       row is not None and all(row.get(c) == q.get(c) or (c == "ratio_bar" and abs(row[c] - q[c]) <= tol) for c in SAME))
    ok("  would_* %s" % [row.get(c) for c in B.WOULD], row is not None and (cut or label.startswith("8.00") or any(row[c] == 1 for c in B.WOULD)))
ok("backfilled rows are flagged, restriction marked unknown", row["backfilled"] == 1 and row["held_unknown"] == 1)

# ---- the pure rule, held equal to the engine's rfo_would across a grid (restriction not held)
import itertools
bad = 0
for offer, net, floor, auto, one, fx in itertools.product((7.0, 8.2, 8.6, 8.9, 9.0), (5.9, 6.5, None), (6.0, None), (True, False), (True, False),
                                                           (None, {"mode": "flex"}, {"mode": "old"})):
    a = B.would(offer, 9.0, net, floor, auto, one, (fx or {}).get("mode"))
    b = E.rfo_would(offer, 9.0, net, floor, auto, one, fx, False)
    bad += a != b
ok("the backfill's would() equals the engine's rfo_would over a grid (%d mismatches)" % bad, bad == 0)
ok("single_fee mirrors the engine", all(abs(B.single_fee(p, n) - E.single_fee(p, n)) < 1e-12 for p in (0.1, 0.5, 0.8) for n in (None, 3, 10, 50)))

# ---- derive: skips, Flexible, thinning
rec0 = dict(rec, why="plan", purpose="take a profit", low_offer=8.9)
ok("Flexible's own verdict: every tolerance scores 0", all(B.derive(rec0, {"mode": "flex", "p_now": 0.7})[0][c] == 0 for c in B.WOULD))
r_unk = B.derive(rec0, "unknown")[0]
ok("Flexible on but its row lost: not scored (null), flex_known 0", all(r_unk[c] is None for c in B.WOULD) and r_unk["flex_known"] == 0)
ok("p_now and trend come from a matching flex_shadow row", B.derive(rec0, {"mode": "old", "p_now": 0.7})[0]["p_trend"] == round(0.7 - 0.8, 4))
ok("a one-try why never scores a tolerance", all(B.derive(dict(rec0, why="chooser sell"))[0][c] == 0 for c in B.WOULD))
ok("a chooser cut is a profit-labelled row scoring 0 (as live)", B.derive(dict(rec0, why="chooser cut", purpose="chooser cut"))[0]["purpose"] == "take a profit")
ok("no logged bar: skipped, not guessed", B.derive(dict(rec0, line=None))[1] == "no bar logged")
ok("not a refusal / junk: skipped", B.derive(dict(rec0, stop="paused"))[0] is None and B.derive({"result": "failed", "stop": "offer too low"})[0] is None and B.derive("x")[0] is None)

# ---- the backfill itself on a temp history file + log
fresh_t = lambda n: "KXMVECROSS-26NOV19%s" % n
t0 = now - 4 * 86400
def L(tk, at, offer=8.9, **kw):
    d = {"at": at, "ticker": tk, "result": "failed", "stop": "offer too low", "why": "plan", "low_offer": offer, "line": 9.0, "floor": 6.0, "pays": 10,
         "frac": 1.0, "chance": 0.8, "purpose": "take a profit", "tries": [{"try": 1, "quote": "cancelled", "offer": 9.5, "error": "quote 12.50 expired"}]}
    d.update(kw); return d
A, Bt, C, D, F = (fresh_t(x) for x in "ABCDF")
lines = [L(A, t0), L(A, t0 + 60), L(A, t0 + 600, offer=8.0), L(Bt, t0 + 10, line=None), L(C, t0 + 20, why="chooser sell"),
         L(D, now - 60), L(F, t0 + 30, purpose="cut a loss")]
logp = os.path.join(tempfile.mkdtemp(), "log.jsonl")
with open(logp, "w") as f:
    f.write("\n".join(json.dumps(x) for x in lines) + "\n{half a line\n" + json.dumps({"at": t0, "ticker": A, "result": "skipped", "stop": "offer too low"}) + "\n")
def off(ts, offer, tk=A, pays=10, real=1): E.store_x("insert into offers values(?,?,?,?,?,?,?,?)", (ts, tk, 0.8, pays, 7.0, offer, real, "x"))
off(t0 + 100, 7.6); off(t0 + 400, 8.4); off(t0 + 1000, 6.4); off(t0 + 1700, 7.2); off(t0 + 1790, 9.9, real=0); off(t0 + 4000, 9.9)
E.store_x("insert into sell_log(ts, ticker, result, why, outcome) values(?,?,?,?,?)", (t0 + 5000, A, "sold", "plan", "won"))
E.store_x("insert into ledger(ticker, kind, league) values(?,?,?)", (A, "combo", "nba"))
cnt = lambda t: E.store_rows("select count(*) n from %s" % t)[0]["n"]
E.store_x("insert into refused_offer(ts, ticker, league, purpose, auto, rnd, ratio_bar, offer_share, would_2) values(?,?,?,?,?,?,?,?,?)",
          (t0 + 2, A, "nba", "take a profit", 1, 1, 0.9889, 0.89, 1))        # the live recorder also caught the first refusal
live_before = E.store_rows("select * from refused_offer")
dry = B.backfill(dbp, logp, apply=False, now=now)
ok("dry run: counted, nothing written (no table made)", dry["rows"] == 5 and dry["new"] == 0 and not E.store_rows("select 1 from sqlite_master where name='refused_offer_backfill'"))
ok("the junk, skipped-result and no-bar lines are left out; the 2-minute thinning applies", dry["lines"] == 6 and dry["skipped"] == {"no bar logged": 1})
s1 = B.backfill(dbp, logp, apply=True, now=now)
rows = E.store_rows("select * from refused_offer_backfill order by ts")
ok("apply writes one row per scoreable refusal, all flagged backfilled", s1["new"] == 5 and len(rows) == 5 and all(r["backfilled"] == 1 for r in rows))
ra = rows[0]
ok("league from the ledger, unknown otherwise", ra["league"] == "nba" and rows[1]["league"] == "unknown")
ok("follow-up as the live filler: best later offer 5/15/30 and the last in 30 min over the refused one",
   abs(ra["b5"] - round(7.6 / 10 / 0.89, 4)) < 1e-3 and abs(ra["b15"] - round(8.4 / 10 / 0.89, 4)) < 1e-3 and abs(ra["l30"] - round(7.2 / 10 / 0.89, 4)) < 1e-3)
ok("sold later and the settled result", ra["sold_later"] == 1 and ra["outcome"] == "won")
ok("a fresh refusal (an hour-old window not closed) is not followed yet", [r for r in rows if r["ticker"] == D][0]["b5"] is None)
ok("overlap with a live row is flagged, others are not", ra["overlaps_live"] == 1 and sum(r["overlaps_live"] for r in rows) == 1)
before = E.store_rows("select * from refused_offer_backfill order by id")
s2 = B.backfill(dbp, logp, apply=True, now=now)
ok("idempotent: a second run adds nothing and changes nothing", s2["new"] == 0 and s2["filled"] == 0 and E.store_rows("select * from refused_offer_backfill order by id") == before)
s3 = B.backfill(dbp, logp, apply=True, now=now + 7200)
ok("a later run fills the window that had been open, only the empty cells", s3["new"] == 0 and [r for r in E.store_rows("select * from refused_offer_backfill") if r["ticker"] == D][0]["b30"] == -1.0
   and E.store_rows("select * from refused_offer_backfill where id=?", (ra["id"],))[0]["l30"] == ra["l30"])
ok("the live table is untouched", E.store_rows("select * from refused_offer") == live_before)
ok("the engine's gate query (rtl_refresh) reads only refused_offer, so backfilled rows can never feed it",
   "refused_offer_backfill" not in open(os.path.join(REPO, "nfl_combo_planner.py"), encoding="utf-8").read())
ok("no column can hold dollars", not ({"offer", "cost", "pays", "balance", "amount", "dollars", "low_offer", "line", "floor"} &
                                      {r["name"] for r in E.store_rows("pragma table_info(refused_offer_backfill)")}))
ok("a missing log is no rows, not an error", B.backfill(dbp, os.path.join(tempfile.mkdtemp(), "none.jsonl"), apply=True, now=now)["lines"] == 0)

# ---- Flexible recovery from flex_shadow
fl = fresh_t("G")
with open(logp, "a") as f:
    f.write(json.dumps(L(fl, now - 3600, offer=8.9)) + "\n")
E.store_x("insert into flex_shadow(ts, ticker, try, auto, cutting, offer, mode, p_now) values(?,?,?,?,?,?,?,?)", (now - 3601, fl, 1, 1, 0, 8.9, "flex", 0.7))
B.backfill(dbp, logp, apply=True, now=now)
g = [r for r in E.store_rows("select * from refused_offer_backfill") if r["ticker"] == fl][0]
ok("a matching flex_shadow row in flex mode scores 0 and gives p_now", g["would_2"] == 0 and g["p_now"] == 0.7 and g["flex_known"] == 1)
other = fresh_t("H")
with open(logp, "a") as f:
    f.write(json.dumps(L(other, now - 1800, offer=8.9)) + "\n")
B.backfill(dbp, logp, apply=True, now=now)
g = [r for r in E.store_rows("select * from refused_offer_backfill") if r["ticker"] == other][0]
ok("Flexible clearly on that day but no row for this round: left unscored", g["would_2"] is None and g["flex_known"] == 0)

# ---- the report: counts only, parity measured, nothing in dollars
buf = io.StringIO()
with contextlib.redirect_stdout(buf):
    rc = B.main(["--db", dbp, "--log", logp])
out = buf.getvalue()
ok("the dry-run report runs and prints counts, the backfilled-only gate and the parity line", rc == 0 and "RESULT backfill_counts" in out and "RESULT backfill_tol_gate" in out and "RESULT backfill_parity pairs=1" in out)
ok("no dollar sign in the output", "$" not in out)
buf = io.StringIO()
with contextlib.redirect_stdout(buf):
    rc2 = B.main(["--db", os.path.join(tempfile.mkdtemp(), "missing.db"), "--log", logp])
ok("an unreadable history file is a clean message, not a crash", rc2 == 1)
print("DONE")
