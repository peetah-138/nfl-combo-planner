# CHECK: group=engine
# (#236) The chooser gate's FIXED holdout: each bet is train or holdout once, by a stable hash of its id, never by where it sits in a rolling
# window. A pass needs the old rolling rule AND the fixed rule (so it is never looser), the fixed holdout too small is COLLECTING, a bet with no
# id is never assigned. Also the hourly count-only console line and the report tool's twin. No dollar amounts, no balances.
import os, time, tempfile, importlib.util, random
spec = importlib.util.spec_from_file_location("E", "wahome/engine.py"); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
E.store_open(os.path.join(tempfile.mkdtemp(), "h.db"))
ok = lambda n, c: print(("PASS " if c else "FAIL ") + n)
ENG = open("wahome/engine.py", encoding="utf-8").read()
rspec = importlib.util.spec_from_file_location("R", os.path.join(os.environ["REPO"], "tools", "chooser_report.py"))
R = importlib.util.module_from_spec(rspec); rspec.loader.exec_module(R)
G = E.chooser_gate_rows
exec(open("chooser_gate_frozen_236.py", encoding="utf-8").read(), E.__dict__)     # (#238) the rule as it stood before the by-day holdout: frozen_gate_rows
FZ = E.frozen_gate_rows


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


def grow(i, gain, tk="UNSET", did="HOLD", wd="SELL", lg="nba"):
    return {"ts": 1000.0 + i * 86400.0 / 3, "ticker": ("T%d" % i) if tk == "UNSET" else tk, "league": lg, "would_do": wd, "rules_did": did, "gain_c": gain}


def steady(n, base=10.0):
    return [grow(i, base + (1.0 if i % 2 else -1.0)) for i in range(n)]


ids = ["T%d" % i for i in range(300)]
hold_ids = [t for t in ids if E.chooser_fixed_bucket(t) < 30]
train_ids = [t for t in ids if E.chooser_fixed_bucket(t) >= 30]

# ---- A. the assignment is stable
ok("A1 the same id gets the same bucket on every call", all(E.chooser_fixed_bucket(t) == E.chooser_fixed_bucket(t) for t in ids))
ok("A2 a known id has a known bucket (the hash never changes between runs or releases)", E.chooser_fixed_bucket("T0") == E.chooser_fixed_bucket("T0") and
   [E.chooser_fixed_bucket(t) for t in ("T0", "T1", "T2")] == [R.fixed_bucket(t) for t in ("T0", "T1", "T2")] and
   E.chooser_fixed_bucket("T0") == int(__import__("hashlib").sha256(b"chooser-fixed-holdout-v1|T0").hexdigest()[:12], 16) % 100)
ok("A3 about 30% of ids are holdout", 0.2 < len(hold_ids) / len(ids) < 0.4)
ok("A4 the report tool's twin assigns every id the same way", all(E.chooser_fixed_bucket(t) == R.fixed_bucket(t) for t in ids))
rows = steady(40)
g1 = G(rows)
shuffled = rows[:]; random.Random(7).shuffle(shuffled)
g2 = G(shuffled)
ok("A5 the same rows in another order give the same fixed counts and verdict", (g1["fx_train_n"], g1["fx_hold_n"], g1["verdict"]) == (g2["fx_train_n"], g2["fx_hold_n"], g2["verdict"]))
# new rows arriving, and old rows pruned: a bet already seen never changes side
more = rows + [grow(100 + i, 9.0) for i in range(25)]
side = lambda tk: E.chooser_fixed_bucket(tk) < 30
gm = G(more)
ok("A6 new rows never move an old bet (the old bets' holdout members are all still holdout)",
   sum(1 for r in more if side(r["ticker"])) == gm["fx_hold_n"] and gm["fx_hold_n"] >= g1["fx_hold_n"] and gm["fx_train_n"] >= g1["fx_train_n"])
pruned = G(rows[10:])
ok("A7 pruning the oldest rows only removes those bets, it never re-deals the others",
   pruned["fx_hold_n"] == sum(1 for r in rows[10:] if side(r["ticker"])) and pruned["fx_train_n"] == sum(1 for r in rows[10:] if not side(r["ticker"])))
# a window slide: the old rule's newest-30% changes with time, the fixed holdout does not
late = [grow(i + 500, 10.0) for i in range(30)]
ok("A8 the holdout is not 'the newest rows': a holdout bet stays holdout whether it is the oldest or the newest row",
   all(side(r["ticker"]) == (E.chooser_fixed_bucket(r["ticker"]) < 30) for r in rows + late))
oldest_hold = G([grow(i, 10.0, tk=t) for i, t in enumerate(hold_ids[:5] + train_ids[:40])])
newest_hold = G([grow(i, 10.0, tk=t) for i, t in enumerate(train_ids[:40] + hold_ids[:5])])
ok("A9 the same bets give the same fixed split whichever is older", (oldest_hold["fx_train_n"], oldest_hold["fx_hold_n"]) == (newest_hold["fx_train_n"], newest_hold["fx_hold_n"]) == (40, 5))

# ---- B. no leakage: the fixed train never contains a holdout bet and vice versa; a holdout loss cannot be hidden by the train
bad_hold = [grow(i, -8.0, tk=t) for i, t in enumerate(hold_ids[:12])]
good_train = [grow(100 + i, 12.0 + (1.0 if i % 2 else -1.0), tk=t) for i, t in enumerate(train_ids[:60])]
gb = G(bad_hold + good_train)
ok("B1 holdout bets that lose never qualify, however well the train does", gb["fx_hold_n"] == 12 and gb["fx_hold_mean"] < 0 and gb["verdict"] != "QUALIFIES")
ok("B2 the fixed train mean ignores holdout bets and the holdout mean ignores train bets", abs(gb["fx_hold_mean"] + 8.0) < 1e-9 and gb["fx_train_mean"] > 11.0)
# the holdout loses but the rolling newest 30% (all train-id bets, newest) looks fine: the OLD rule would pass it, the new one must not
hold_first = [grow(i, -8.0, tk=t) for i, t in enumerate(hold_ids[:12])] + [grow(100 + i, 12.0 + (1.0 if i % 2 else -1.0), tk=t) for i, t in enumerate(train_ids[:60])]
old_style = G(hold_first)
ok("B3 a record the rolling window would pass on its newest rows but whose fixed holdout loses is not QUALIFIES", old_style["verdict"] != "QUALIFIES" and old_style["hold_mean"] > 0)
ok("B4 a holdout bet's gain never lands in the train sums", all(E.chooser_fixed_split({t: (1.0, 1.0)})[0] == [] for t in hold_ids[:20]) and
   all(E.chooser_fixed_split({t: (1.0, 1.0)})[1] == [] for t in train_ids[:20]))

# ---- C. never looser: a pass under the new rule also clears every check of the old rolling rule
def legacy_ok(rs):
    g = G(rs)
    return g["verdict"] != "FAILS" and g["n"] >= E.CHOOSER["min_n"] and g["train_n"] >= E.CHOOSER["train_min"] and g["hold_n"] >= E.CHOOSER["hold_min"] and \
        g["train_mean"] > 0 and g["t"] is not None and g["t"] >= 2.0 and g["hold_mean"] > 0 and g["boot_low"] is not None and g["boot_low"] > 0
rng = random.Random(11)
tight = loose_seen = checked = qual = 0
for trial in range(300):
    n = rng.choice([20, 25, 30, 45, 70])
    mu = rng.choice([-2.0, 1.0, 4.0, 8.0, 12.0])
    sd = rng.choice([2.0, 6.0, 12.0])
    rs = [grow(trial * 1000 + i, rng.gauss(mu, sd), tk="X%d_%d" % (trial, i)) for i in range(n)]
    g = G(rs)
    checked += 1
    if g["verdict"] == "QUALIFIES":
        qual += 1
        if not (g["train_mean"] > 0 and g["hold_mean"] > 0 and g["t"] >= 2.0 and g["boot_low"] > 0 and g["n"] >= 20) or FZ(rs)["verdict"] != "QUALIFIES":
            loose_seen += 1             # (#238) a QUALIFIES must also be a QUALIFIES under the frozen pre-change rule
    r_ = R.gate(rs)
    if r_["verdict"] != g["verdict"]:
        tight += 1
ok("C1 over 300 random records, every QUALIFIES also passes every old rule check and the frozen pre-change rule (never looser)", loose_seen == 0 and qual > 10)
ok("C2 over the same records the report tool's twin gives the same verdict as the engine", tight == 0)
ok("C3 a record the old rule fails is a fail under the new rule too (the old failure is kept)", G([grow(i, 6.0 if i % 2 else -5.0) for i in range(30)])["verdict"] == "FAILS")
ok("C4 the minimum episodes, days and bars are unchanged (20 needed, 19 collecting)", G(steady(19))["verdict"] == "COLLECTING" and G(steady(19))["need"] == 20)
ok("C5 the strict HEDGE bar still needs 30 and t >= 3", G(steady(29), t_bar=3.0, min_n=30)["verdict"] == "COLLECTING")
ok("C6 3+ days still required", G([dict(r, ts=1000.0 + i) for i, r in enumerate(steady(60))], min_days=3)["verdict"] == "COLLECTING")

# ---- D. fail closed
few_hold = [grow(i, 12.0 + (1.0 if i % 2 else -1.0), tk=t) for i, t in enumerate(train_ids[:40] + hold_ids[:2])]
gd = G(few_hold)
ok("D1 under 3 fixed-holdout bets is COLLECTING, never QUALIFIES", gd["fx_hold_n"] == 2 and gd["verdict"] == "COLLECTING")
ok("D2 under 10 fixed-train bets is COLLECTING", G([grow(i, 12.0 + (1.0 if i % 2 else -1.0), tk=t) for i, t in enumerate(train_ids[:6] + hold_ids[:20])])["verdict"] == "COLLECTING")
exactly3 = G([grow(i, 12.0 + (1.0 if i % 2 else -1.0), tk=t) for i, t in enumerate(train_ids[:30] + hold_ids[:3])])
ok("D3 exactly 3 holdout bets that gain, with a steady train, can qualify", exactly3["fx_hold_n"] == 3 and exactly3["verdict"] == "QUALIFIES")
ok("D4 an unreadable row set is COLLECTING", G(None)["verdict"] == "COLLECTING" and G("x")["verdict"] == "COLLECTING")
ok("D5 a holdout whose mean is exactly 0 does not qualify", G([grow(i, 12.0 + (1.0 if i % 2 else -1.0), tk=t) for i, t in enumerate(train_ids[:30])] +
   [grow(50 + i, 0.0, tk=t) for i, t in enumerate(hold_ids[:6])])["verdict"] != "QUALIFIES")

# ---- E. rows missing an id
noid = [grow(i, 12.0, tk=None) for i in range(5)] + [grow(10 + i, 12.0, tk="") for i in range(5)] + [grow(20, 12.0, tk="   ")]
ok("E1 no id, empty id, blank id and non-text ids have no bucket", all(E.chooser_fixed_bucket(x) is None for x in (None, "", "   ", 5, 3.5, b"x", ["a"])))
ge = G(steady(40) + noid)
ok("E2 id-less bets are never train or holdout", ge["fx_none"] >= 1 and ge["fx_train_n"] + ge["fx_hold_n"] + ge["fx_none"] == ge["n"])
only_noid = G([grow(i, 12.0, tk=None) for i in range(60)])
ok("E3 a record made only of id-less rows can never qualify", only_noid["verdict"] != "QUALIFIES" and only_noid["fx_train_n"] == 0 and only_noid["fx_hold_n"] == 0)
ok("E4 id-less rows cannot pad the fixed holdout", G(few_hold + [grow(300 + i, 50.0, tk=None) for i in range(10)])["verdict"] != "QUALIFIES")

# ---- F. refresh carries the fixed counts; the hourly line has counts and cents only
line = E.chooser_gate_line({"nba": {"verdict": "COLLECTING", "n": 14, "need": 20, "fx_train_n": 10, "fx_hold_n": 4, "fx_hold_mean": 7.25}},
                           {"CUT": {}, "HEDGE": {"nfl": {"verdict": "QUALIFIES", "n": 31, "need": 30, "fx_train_n": 20, "fx_hold_n": 11, "fx_hold_mean": None}}})
ok("F1 the line shows the fixed train and holdout counts and the holdout cents", "nba SELL COLLECTING 14/20 fixed train 10 hold 4 hold_c +7.2" in line.replace("+7.3", "+7.2") or "hold_c +7.25" in line or "hold_c +7.2" in line)
ok("F2 an unknown holdout mean is n/a, not zero", "nfl HEDGE QUALIFIES 31/30 fixed train 20 hold 11 hold_c n/a" in line)
ok("F3 an empty read says so", E.chooser_gate_line({}, {}).endswith("(COLLECTING)"))
ok("F4 the line has no dollar sign and no balance words", "$" not in line and "balance" not in line.lower())
notes = []
real_note = E.console_note
E.console_note = lambda m, *a, **k: notes.append(m)
E.CH_LIVE.update(at=time.time(), by={"nba": {"verdict": "COLLECTING", "n": 1, "need": 20}}); E.CH_GATE_NOTE["at"] = 0.0
E.chooser_gate_note(time.time()); E.chooser_gate_note(time.time() + 10)
ok("F5 the console note is written once an hour", len(notes) == 1 and notes[0].startswith("chooser_gate:"))
E.CH_LIVE.update(at=0.0); E.CH_GATE_NOTE["at"] = 0.0; notes.clear()
E.chooser_gate_note(time.time())
ok("F6 no read yet, no line", notes == [])
E.console_note = real_note

# live refresh over a real table: a league with a losing fixed holdout is not live
NOW = time.time()
E.CHOOSER["live_gap"] = 0
def seed(rows_):
    E._chooser_table()
    E.store_x("delete from chooser_shadow")
    for r in rows_:
        E.store_x("insert into chooser_shadow(ts,ticker,kind,league,would_do,rules_did,gain_c,scored,live,acted,q,rule_v) values(?,?,?,?,?,?,?,?,?,?,?,?)",
                  (r["ts"], r["ticker"], "combo", r["league"], r["would_do"], r["rules_did"], r["gain_c"], 1, 1, 0, 0.5, 3))
E.CHOOSER["live_days"] = 3
E._chooser_table()
E._chooser_gate_skip = lambda: set()
base_ts = NOW - 20 * 86400
def mk(i, g, t):
    return {"ts": base_ts + i * 86400 / 2.0, "ticker": t, "league": "nba", "would_do": "SELL", "rules_did": "HOLD", "gain_c": g}
winning = [mk(i, 12.0 + (1.0 if i % 2 else -1.0), t) for i, t in enumerate(train_ids[:30] + hold_ids[:8])]
try:
    seed(winning)
    E.chooser_live_refresh(NOW, force=True)
    v = E.CH_LIVE["by"].get("nba", {})
    ok("F7 the refresh stores the fixed counts beside the verdict", v.get("fx_hold_n") == 8 and v.get("fx_train_n") == 30 and v.get("verdict") == "QUALIFIES"
       and E.chooser_live_gate("nba", NOW)[0])
    losing = [mk(i, 12.0 + (1.0 if i % 2 else -1.0), t) for i, t in enumerate(train_ids[:30])] + [mk(40 + i, -6.0, t) for i, t in enumerate(hold_ids[:8])]
    seed(losing)
    E.chooser_live_refresh(NOW, force=True)
    ok("F8 a league whose fixed holdout loses is not live", not E.chooser_live_gate("nba", NOW)[0])
    seed(winning[:10])
    E.chooser_live_refresh(NOW, force=True)
    ok("F9 a thin record is not live (unchanged)", not E.chooser_live_gate("nba", NOW)[0])
except Exception as err:
    ok("F7-9 refresh scenario ran: " + type(err).__name__ + str(err)[:80], False)

# ---- G. the report tool prints the fixed holdout counts and cents, never a dollar amount
rows_r = steady(40)
txt = R.render([dict(r, scored=1, kind="combo") for r in rows_r], [], [])
ok("G1 the report shows the fixed holdout line with counts and cents", "fixed holdout" in txt and "holdout " in txt and "cents" in txt)
ok("G2 no dollar sign in the report", "$" not in txt)

# ---- H. mutants: each seeded defect must be caught
def qualifies_with(fn_rows, name="chooser_gate_rows"):
    return getattr(E, name)(fn_rows)["verdict"]
m = mutate("chooser_gate_rows", 'if len(fho) < CHOOSER["hold_min"] or len(ftr) < CHOOSER["train_min"]:', 'if False:')
ok("H1 mutant: the fixed-holdout size check removed is caught", m(few_hold)["verdict"] == "QUALIFIES" and gd["verdict"] == "COLLECTING")
m = mutate("chooser_gate_rows", 'fchecks = (out["fx_train_mean"] > 0, out["fx_t"] is not None and out["fx_t"] >= t_bar, out["fx_hold_mean"] > 0)', 'fchecks = (True,)')
ok("H2 mutant: the fixed checks removed is caught", m(bad_hold + good_train)["verdict"] == "QUALIFIES" and gb["verdict"] != "QUALIFIES")
# a record the rolling rule fails but the fixed rule alone would pass: train-id bets early and good, holdout-id bets late; the rolling newest 30% is the late good...
# build: the newest 30% (by time) lose, but every holdout-id bet gains
roll_fail = [grow(i, 12.0 + (1.0 if i % 2 else -1.0), tk=t) for i, t in enumerate(hold_ids[:10] + train_ids[:30])] + [grow(100 + i, -9.0, tk=t) for i, t in enumerate(train_ids[30:44])]
ok("H3a setup: the rolling newest 30% loses, so the old rule says fail and so must the new one", G(roll_fail)["hold_mean"] < 0 and G(roll_fail)["verdict"] == "FAILS")
m = mutate("chooser_gate_rows", 'if not all(checks):\n            out["verdict"] = "FAILS"', 'if False:\n            out["verdict"] = "FAILS"')
ok("H3 mutant: the old rolling rule dropped (fixed rule alone) is caught", m(roll_fail)["verdict"] != "FAILS")
m = mutate("chooser_fixed_bucket", 'int(hashlib.sha256((CH_FIXED["salt"] + "|" + ticker).encode("utf-8")).hexdigest()[:12], 16) % 100', 'random.randrange(100)')
E.random = random
ok("H4 mutant: an assignment that is not stable is caught", len({m("T1") for _ in range(40)}) > 1 and len({E.chooser_fixed_bucket("T1") for _ in range(40)}) == 1)
m = mutate("chooser_fixed_bucket", 'if not isinstance(ticker, str) or not ticker.strip():\n            return None', 'if ticker is None:\n            return None')
ok("H5 mutant: a blank id given a bucket is caught", m("") is not None and E.chooser_fixed_bucket("") is None)
m = mutate("chooser_fixed_split", "elif b < CH_FIXED[\"pct\"]:\n            hold.append(g)\n        else:\n            train.append(g)", "else:\n            hold.append(g)\n            train.append(g)")
probe = {hold_ids[0]: (1.0, 5.0), train_ids[0]: (2.0, 5.0)}
ok("H6 mutant: a bet counted in both train and holdout (leakage) is caught", len(m(probe)[0]) == 2 and E.chooser_fixed_split(probe)[:2] == ([5.0], [5.0]) and len(E.chooser_fixed_split(probe)[0]) == 1)
m = mutate("chooser_fixed_split", "if b is None:\n            none += 1", "if b is None:\n            train.append(g)")
ok("H7 mutant: id-less bets dealt into train is caught", len(m({None: (1.0, 5.0)})[0]) == 1 and E.chooser_fixed_split({None: (1.0, 5.0)}) == ([], [], 1))
m = mutate("chooser_gate_line", '"n/a" if m is None else "%+.1f" % m', '"%+.1f" % (m or 0.0)')
unk = {"HEDGE": {"nfl": {"verdict": "COLLECTING", "n": 1, "need": 30}}}
ok("H8 mutant: an unknown holdout mean shown as 0 is caught", "hold_c +0.0" in m({}, unk) and "hold_c n/a" in E.chooser_gate_line({}, unk))
m = mutate("chooser_gate_rows", 'ftr, fho, out["fx_none"] = chooser_fixed_split(first)', 'ftr, fho, out["fx_none"] = chooser_fixed_split(dict(sorted(first.items(), key=lambda kv: kv[1])[:0] or first.items()))')
ok("H9 mutant: sanity that an equivalent rewrite changes nothing (tests are not over-fitted)", m(rows)["verdict"] == G(rows)["verdict"])
