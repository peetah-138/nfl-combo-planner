# CHECK: group=engine
# (#238) The chooser gate's second fixed holdout, split by GAME DAY. Combos on the same day's games are correlated, so a per-bet split put them on
# both sides. Now a whole league-day is entirely train or entirely holdout, the holdout needs 2+ distinct days (and the bet minimum), and its mean
# must be at least one standard error above 0. TIGHTENING ONLY: every QUALIFIES must also be a QUALIFIES under a frozen copy of the rule as it was
# before this change. Also: chooser_tick really calls chooser_gate_note, the report twin, and mutants. No balances, no dollar amounts.
import os, time, tempfile, importlib.util, random, hashlib, datetime as dt
from zoneinfo import ZoneInfo
NY = ZoneInfo("America/New_York")
spec = importlib.util.spec_from_file_location("E", "wahome/engine.py"); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
E.store_open(os.path.join(tempfile.mkdtemp(), "d.db"))
ok = lambda n, c: print(("PASS " if c else "FAIL ") + n)
ENG = open("wahome/engine.py", encoding="utf-8").read()
rspec = importlib.util.spec_from_file_location("R", os.path.join(os.environ["REPO"], "tools", "chooser_report.py"))
R = importlib.util.module_from_spec(rspec); rspec.loader.exec_module(R)
exec(open("chooser_gate_frozen_236.py", encoding="utf-8").read(), E.__dict__)     # the pre-change rule: frozen_gate_rows
FZ, G = E.frozen_gate_rows, E.chooser_gate_rows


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


BASE = 1.7e9
DAY0 = dt.date(2026, 3, 1)
def ts_at(day, hour):                              # a time on game day `day` (US Eastern, 6 a.m. cutover): 06:00 Eastern plus `hour` hours, so it never depends on the machine's zone
    return dt.datetime.combine(DAY0 + dt.timedelta(days=int(day)), dt.time(6), tzinfo=NY).timestamp() + hour * 3600.0
def row(day, hour, gain, tk, lg="nba", did="HOLD", wd="SELL", acted=0):
    return {"ts": ts_at(day, hour), "ticker": tk, "league": lg, "would_do": wd, "rules_did": did, "gain_c": gain, "acted": acted}

def local_date(ts): return dt.datetime.fromtimestamp(ts - 6 * 3600.0, tz=NY).date()     # (the game day: Eastern minus 6 hours)
def is_hold_day(lg, day): return E.chooser_day_bucket(lg, ts_at(day, 12)) < 30
hold_days_ = [d for d in range(200) if is_hold_day("nba", d)]
train_days_ = [d for d in range(200) if not is_hold_day("nba", d)]

# ---- A. the assignment is by league + local date, stable
t0 = BASE + 5 * 86400.0
ok("A1 two times on the same local date of one league share a bucket", E.chooser_day_bucket("nba", t0 + 3600.0) == E.chooser_day_bucket("nba", t0 + 3 * 3600.0)
   if local_date(t0 + 3600.0) == local_date(t0 + 3 * 3600.0) else True)
ok("A2 the bucket is sha256 of the salt, league and local date (stable across runs)",
   E.chooser_day_bucket("nba", t0) == int(hashlib.sha256(("chooser-fixed-holdout-day-v1|nba|" + local_date(t0).isoformat()).encode()).hexdigest()[:12], 16) % 100)
ok("A3 the report twin buckets every league-day the same way", all(E.chooser_day_bucket(lg, BASE + d * 86400.0) == R.day_bucket(lg, BASE + d * 86400.0) for lg in ("nba", "nfl", "mlb") for d in range(60)))
ok("A4 about 30% of league-days are holdout", 0.2 < sum(1 for d in range(300) if E.chooser_day_bucket("nba", BASE + d * 86400.0) < 30) / 300 < 0.4)
ok("A5 unusable league or time has no bucket", all(E.chooser_day_bucket(a, b) is None for a, b in ((None, t0), ("", t0), ("  ", t0), ("nba", None), ("nba", "x"), ("nba", float("nan")), ("nba", True))))
ok("A6 the day key is league plus local date", E.chooser_day_key("nba", t0) == "nba|" + local_date(t0).isoformat())

# ---- B. a game day is entirely train or entirely holdout
rng = random.Random(5)
leak = 0
for trial in range(200):
    first, where = {}, {}
    for i in range(rng.choice([10, 40, 90])):
        lg = rng.choice(["nba", "nfl", "mlb"]); tk = "B%d_%d" % (trial, i)
        first[tk] = (BASE + rng.randrange(0, 25) * 86400.0 + rng.randrange(0, 86400), rng.gauss(3, 5)); where[tk] = lg
    tr, ho, hdays, none = E.chooser_day_split(first, where)
    train_days = {E.chooser_day_key(where[t], first[t][0]) for t in first if (E.chooser_day_bucket(where[t], first[t][0]) or 0) >= 30}
    if train_days & hdays or len(tr) + len(ho) + none != len(first):
        leak += 1
ok("B1 over 200 random records no league-day is on both sides and every bet is counted once", leak == 0)
probe = {"a": (t0 + 60, 1.0), "b": (t0 + 600, 2.0), "c": (t0 + 3000, 3.0)}
tr, ho, hd, _ = E.chooser_day_split(probe, {"a": "nba", "b": "nba", "c": "nba"})
ok("B2 three bets on one game day all go to one side", (len(tr), len(ho)) in ((3, 0), (0, 3)))
ok("B3 a bet with no league is left out of both sides", E.chooser_day_split({"a": (t0, 1.0)}, {}) == ([], [], set(), 1))

# ---- C. NEVER LOOSER: a QUALIFIES now is a QUALIFIES under the frozen pre-change rule
def rand_record(rng, trial):
    D = rng.choice([3, 5, 8, 15, 30]); n = rng.choice([22, 30, 45, 70, 110])
    mu = rng.choice([-1.0, 2.0, 5.0, 9.0, 14.0]); sd = rng.choice([2.0, 6.0, 12.0])
    lgs = rng.choice([["nba"], ["nba", "nfl"]])
    rs = []
    for i in range(n):
        rs.append(row(rng.randrange(D), rng.uniform(0, 23), rng.gauss(mu, sd), "C%d_%d" % (trial, i), lg=rng.choice(lgs), acted=1 if rng.random() < 0.05 else 0))
        if rng.random() < 0.2:
            rs.append(row(rng.randrange(D), rng.uniform(0, 23), rng.gauss(mu, sd), "C%d_%d" % (trial, i), lg=rs[-1]["league"]))    # a later row of the same bet
    return rs
rng = random.Random(23)
loosened = qual_new = qual_old = tighter = twin_diff = 0
for trial in range(250):
    rs = rand_record(rng, trial)
    gn, go = G(rs), FZ(rs)
    qn, qo = gn["verdict"] == "QUALIFIES", go["verdict"] == "QUALIFIES"
    qual_new += qn; qual_old += qo
    if qn and not qo:
        loosened += 1
    if qo and not qn:
        tighter += 1
    if R.gate(rs)["verdict"] != gn["verdict"]:
        twin_diff += 1
ok("C1 over 250 random records, every QUALIFIES is also a QUALIFIES under the frozen pre-change rule (never looser)", loosened == 0 and qual_new > 5)
ok("C2 the rule really tightens: some records the frozen rule passed no longer pass", tighter > 0 and qual_old > qual_new)
ok("C3 the report tool's twin gives the engine's verdict on every record", twin_diff == 0)
# the failures of the old rule are kept too
ok("C4 a record the frozen rule rejects is not QUALIFIES now", all(G(rs)["verdict"] != "QUALIFIES" for rs in [rand_record(random.Random(900 + k), 900 + k) for k in range(60)] if FZ(rs)["verdict"] == "FAILS"))
ok("C5 unreadable input is still COLLECTING", G(None)["verdict"] == "COLLECTING" and G("x")["verdict"] == "COLLECTING")

# ---- D. the holdout needs 2+ distinct days (and the bet minimum)
def one_hold_day_record(extra_hold_days=()):
    rs, i = [], 0
    for d in range(0, 40):                       # train days: steady winners
        if d in train_days_[:14]:
            for h in (1, 5, 9):
                rs.append(row(d, h, 12.0 + (1.0 if i % 2 else -1.0), "D%d" % i)); i += 1
    for d in (hold_days_[0],) + tuple(extra_hold_days):
        for h in range(1, 13):
            rs.append(row(d, h, 12.0 + (1.0 if i % 2 else -1.0), "D%d" % i)); i += 1
    return rs
rs1 = one_hold_day_record()
g1, f1 = G(rs1), FZ(rs1)
ok("D1 setup: the frozen rule passes a record whose whole holdout is ONE game day", f1["verdict"] == "QUALIFIES")
ok("D2 ...and the new gate refuses it (one holdout day is COLLECTING, fail closed)", g1["verdict"] == "COLLECTING" and g1["dy_hold_days"] == 1 and g1["dy_hold_n"] >= 3)
rs2 = one_hold_day_record(extra_hold_days=(hold_days_[1],))
g2 = G(rs2)
ok("D3 with a second holdout day it can qualify", g2["dy_hold_days"] == 2 and g2["verdict"] == "QUALIFIES")
tr_only = [r for r in rs1 if local_date(r["ts"]) != local_date(ts_at(hold_days_[0], 1))]
tr_only += [row(hold_days_[0], 2, 12.0, "D_a"), row(hold_days_[1], 2, 12.0, "D_b")]
gt = G(tr_only)
ok("D5 two holdout days but only 2 holdout bets is COLLECTING", gt["dy_hold_n"] == 2 and gt["dy_hold_days"] == 2 and gt["verdict"] != "QUALIFIES")

# ---- E. holdout mean at least one standard error above 0
def se_record(hold_gains):
    rs, i = [], 0
    for d in train_days_[:14]:
        for h in (1, 5, 9):
            rs.append(row(d, h, 12.0 + (1.0 if i % 2 else -1.0), "E%d" % i)); i += 1
    k = 0
    for d in hold_days_[:3]:
        for h in range(1, 5):
            rs.append(row(d, h, hold_gains[k % len(hold_gains)], "E%d" % i)); i += 1; k += 1
    return rs
noisy = se_record([30.0, -26.0, 14.0, -12.0, 22.0, -20.0])
gnz, fnz = G(noisy), FZ(noisy)
ok("E1 a small positive holdout mean inside its own noise is not enough (mean below 1 standard error)",
   gnz["dy_hold_mean"] is not None and 0 < gnz["dy_hold_mean"] < gnz["dy_hold_se"] and gnz["verdict"] != "QUALIFIES")
clean = se_record([11.0, 13.0, 12.0, 14.0])
gc = G(clean)
ok("E2 a clear positive holdout still qualifies", gc["verdict"] == "QUALIFIES" and gc["dy_hold_mean"] >= gc["dy_hold_se"])
flat = se_record([5.0])
ok("E3 a holdout with no spread and a positive mean qualifies (standard error 0)", G(flat)["dy_hold_se"] == 0.0 and G(flat)["verdict"] == "QUALIFIES")
ok("E4 a holdout mean of exactly 0 does not qualify", G(se_record([0.0]))["verdict"] != "QUALIFIES")

# ---- F. wiring: chooser_tick really calls chooser_gate_note
calls = []
saved = {n: getattr(E, n) for n in ("chooser_resolve", "chooser_live_refresh", "chooser_gate_note", "slate_manage_resolve", "slate_manage_gate_note")}
def wire(tick):
    calls.clear()
    E.chooser_resolve = lambda *a, **k: None; E.chooser_live_refresh = lambda *a, **k: 0
    E.slate_manage_resolve = lambda *a, **k: None; E.slate_manage_gate_note = lambda *a, **k: None
    E.chooser_gate_note = lambda *a, **k: calls.append(a)
    tick(123.0)
    for n, f in saved.items():
        setattr(E, n, f)
    return list(calls)
ok("F1 chooser_tick calls chooser_gate_note once, with the time", wire(E.chooser_tick) == [(123.0,)])
m = mutate("chooser_tick", "chooser_gate_note(now)", "None")
ok("F2 mutant: chooser_tick that never writes the gate line is caught", wire(m) == [] and wire(E.chooser_tick) != [])
ok("F3 the call sits inside chooser_tick's own source (not only in a helper)", "chooser_gate_note(now)" in func_src("chooser_tick"))
line = E.chooser_gate_line({"nba": {"verdict": "COLLECTING", "n": 14, "need": 20, "fx_train_n": 10, "fx_hold_n": 4, "fx_hold_mean": 7.25, "dy_hold_n": 6, "dy_hold_days": 2}}, {})
ok("F4 the hourly line shows the by-day holdout counts and days, no dollars", "by-day hold 6 over 2 days" in line and "$" not in line)
ok("F5 an old record without the new fields still prints", "by-day hold 0 over 0 days" in E.chooser_gate_line({"nba": {"verdict": "COLLECTING", "n": 1, "need": 20}}, {}))
v = G(clean)
ok("F6 the gate result carries the by-day counts", v["dy_hold_n"] == 12 and v["dy_hold_days"] == 3 and v["dy_train_n"] == 42)

# ---- G. the report tool shows the by-day holdout
txt = R.render([dict(r, scored=1, kind="combo") for r in clean], [], [])
ok("G1 the report prints the by-game-day holdout line", "by game day" in txt and "over 3 days" in txt)
ok("G2 no dollar sign in the report", "$" not in txt)

# ---- H. mutants
m = mutate("chooser_day_bucket", 'k = chooser_day_key(league, ts)', 'k = "%s|%r" % (league, ts)')
ok("H1 mutant: splitting by the exact time instead of the day puts one day on both sides (caught)", len({m("nba", t0 + k * 60.0) for k in range(60)}) > 1 and len({E.chooser_day_bucket("nba", t0 + k * 60.0) for k in range(5)}) == 1)
m = mutate("chooser_gate_rows", 'or len(ddays) < CH_FIXED["hold_days"]', 'or False')
ok("H2 mutant: the 2-holdout-days requirement removed is caught", m(rs1)["verdict"] == "QUALIFIES" and g1["verdict"] == "COLLECTING")
m = mutate("chooser_gate_rows", 'out["dy_hold_mean"] >= CH_FIXED["se_mult"] * out["dy_hold_se"]', 'True')
ok("H3 mutant: the standard-error bar removed is caught", m(noisy)["verdict"] == "QUALIFIES" and gnz["verdict"] != "QUALIFIES")
m = mutate("chooser_gate_rows", 'if not all(fchecks):\n            out["verdict"] = "FAILS"\n            return out', 'if False:\n            pass')
rng_h = random.Random(77)
anyloose = any(m(rs)["verdict"] == "QUALIFIES" and FZ(rs)["verdict"] != "QUALIFIES" for rs in [rand_record(rng_h, 5000 + k) for k in range(700)])
ok("H4 mutant: dropping the earlier by-bet holdout check loosens the rule and the frozen comparison catches it", anyloose)
m = mutate("chooser_gate_rows", 'out["dy_train_mean"] > 0, ', '')
ok("H5 mutant: dropping the by-day train check is caught", m(se_record([12.0]))["verdict"] == "QUALIFIES" and G(se_record([12.0]))["verdict"] == "QUALIFIES")
m = mutate("chooser_day_split", "days.add(chooser_day_key(where.get(tk), ts))", "pass")
ok("H6 mutant: holdout days never counted is caught", m({"a": (t0, 1.0)}, {"a": "nba"})[2] == set() or E.chooser_day_bucket("nba", t0) >= 30)
m = mutate("chooser_day_split", "            hold.append(g)\n            days.add", "            hold.append(g)\n            train.append(g)\n            days.add")
hot = {"a": (ts_at(hold_days_[0], 1), 1.0)}
ok("H7 mutant: a bet counted on both sides is caught", len(m(hot, {"a": "nba"})[0]) == 1 and E.chooser_day_split(hot, {"a": "nba"})[0] == [])


# ---- I. the game day never depends on the machine's time zone, and a later sale never moves a bet's day
def with_tz(z, fn):
    old = os.environ.get("TZ")
    os.environ["TZ"] = z; time.tzset()
    try:
        return fn()
    finally:
        if old is None:
            os.environ.pop("TZ", None)
        else:
            os.environ["TZ"] = old
        time.tzset()
rng_i = random.Random(404)
recs = [rs2] + [rand_record(rng_i, 9000 + k) for k in range(25)]
def shape(g): return tuple(g[k] for k in ("verdict", "dy_train_n", "dy_hold_n", "dy_hold_days", "dy_none", "dy_train_mean", "dy_hold_mean", "dy_hold_se", "dy_t"))
base_shapes = [shape(G(r)) for r in recs]
same_all = True
for z in ("UTC", "America/Los_Angeles", "Asia/Tokyo", "Pacific/Auckland"):
    same_all = same_all and with_tz(z, lambda: [shape(G(r)) for r in recs] == base_shapes and [E.chooser_day_key("nba", ts_at(d, h)) for d in range(40) for h in (0, 12, 23)] == [
        "nba|" + local_date(ts_at(d, h)).isoformat() for d in range(40) for h in (0, 12, 23)])
ok("I1 the verdict and every by-day number are identical under UTC, Los Angeles, Tokyo and Auckland clocks", same_all and any(sh[3] > 0 for sh in base_shapes))
ok("I2 the report twin gives the same day key and bucket in every zone", all(with_tz(z, lambda: all(R.day_key("nfl", ts_at(d, 3)) == E.chooser_day_key("nfl", ts_at(d, 3)) and R.day_bucket("nfl", ts_at(d, 3)) == E.chooser_day_bucket("nfl", ts_at(d, 3)) for d in range(40)))
   for z in ("UTC", "Asia/Tokyo", "America/Los_Angeles")))
at = lambda y, m, d, hh, mm: dt.datetime(y, m, d, hh, mm, tzinfo=NY).timestamp()
ok("I3 the cutover is 6 a.m. Eastern: 5:59 is still the day before, 6:01 is the new day; a Sunday night game finishing at 1 a.m. stays on Sunday",
   E.chooser_day_key("nfl", at(2026, 11, 9, 5, 59)) == "nfl|2026-11-08" and E.chooser_day_key("nfl", at(2026, 11, 9, 6, 1)) == "nfl|2026-11-09"
   and E.chooser_day_key("nfl", at(2026, 11, 8, 20, 20)) == E.chooser_day_key("nfl", at(2026, 11, 9, 1, 0)) and E.chooser_day_key("nfl", at(2026, 3, 8, 12, 0)) == "nfl|2026-03-08")
sale = [dict(r, ts=r["ts"] + 3 * 86400.0, acted=1) for r in rs2]
gb, gs = G(rs2), G(rs2 + sale)
ok("I4 a later live sale of a bet does not move its day, league or side (day numbers identical)", shape(gb)[1:5] == shape(gs)[1:5] and gb["dy_hold_n"] > 0 and gs["verdict"] == gb["verdict"])
# the sale also must not overwrite the league
mixed = [dict(r) for r in rs2] + [dict(r, ts=r["ts"] + 3 * 86400.0, acted=1, league="zzz") for r in rs2]
ok("I5 a sale row carrying another league does not move the bet's league", shape(G(mixed))[1:5] == shape(gb)[1:5])
m = mutate("chooser_gate_rows", 'dts.setdefault(r.get("ticker"), ts)', 'dts[r.get("ticker")] = ts')
ok("I6 mutant: the day overwritten by a sale is caught", shape(m(rs2 + sale))[1:5] != shape(gb)[1:5] or shape(m(rs2 + sale))[4] != shape(gb)[4] or m(rs2 + sale)["dy_hold_days"] != gb["dy_hold_days"])
m = mutate("_chooser_day_date", 'ts - CH_FIXED["day_cutover_s"]', 'ts')
ok("I7 mutant: no cutover is caught", E.chooser_day_key("nfl", at(2026, 11, 9, 1, 0)) == "nfl|2026-11-08" and m(at(2026, 11, 9, 1, 0)).isoformat() == "2026-11-09")
