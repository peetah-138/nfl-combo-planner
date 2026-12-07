# CHECK: group=engine
# Autopilot step 8, buy timing, SKIP ONLY and ON BY DEFAULT (Pete's opt-in, #8, #145). Autopilot may switch off full auto's buys in one
# hours-before-start window (value 1 = skip) when real full-auto bets bought there lost net dollars after fees, proven by the shared
# evidence gate (42 days of timing data, 40 bets, older 70% / newest 30%, bootstrap), one window per step. It only ever REMOVES a chosen
# bet after sizing (the others keep their stakes, nothing is added, no cap/slot/bankroll is freed), never touches a price check, "live"
# is never skipped, undo/freeze/reset work, a malformed saved value fails closed, and with TIMING_LIVE False it is a true no-op. Kalshi is fake.
import os, time, tempfile, importlib.util
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
spec = importlib.util.spec_from_file_location("E", "wahome/engine.py"); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
E.store_open(os.path.join(tempfile.mkdtemp(), "h.db")); E.HERE = tempfile.mkdtemp()
ok = lambda n, c, *x: print(("PASS " if c else "FAIL ") + n + ("" if c or not x else "  " + repr(x[0])))
NOW = time.time()
DAY = 86400
E._timing_table()
cols = "key,ts,upd,mode,day,auto,league,kind,live,bucket,stake,result,pl,pl_real"
logs = []
note = lambda *a: logs.append(" ".join(str(x) for x in a))


def put(i, bucket, net, age, auto=1, mode="real"):
    E.store_x(f"insert into timing_log({cols}) values (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
              (f"k{i}", NOW - age * DAY, NOW, mode, "d", auto, "NBA", "single", 0, bucket, 5.0,
               "won" if net > 0 else "lost", None, net))


def fill(early_net, late_net, n=60, span=50, eb="lt1h", lb="1-6h"):
    E.store_x("delete from timing_log", ())
    for i in range(n):
        age = span - i * span / n
        put(f"a{i}", eb, early_net + (0.3 if i % 2 else -0.3), age)
        put(f"b{i}", lb, late_net + (0.3 if i % 2 else -0.3), age)


def fresh():
    try:
        os.remove(E._fa_path())
    except OSError:
        pass
    E.FAL_RUN["at"] = 0.0
    E._fa_update(lambda s: s.update(on=True, gate="passed", chal_confirm=False, lessons={"cq": {"first": NOW - 40 * DAY, "last": 0}}))


def vals():
    return E._fal_vals(E.fa_state())[0]


# ---- on by default, registered, bounded, start = buy as usual
ok("on by default", E.TIMING_LIVE is True)
ok("registered with outer bounds 0..1 and start 0", "timing" in E.AP_REG and E.FAL["timing"] == {"lo": 0, "hi": 1, "step": 1} and E.FAL_START["timing"] == 0)
ok("min sample is the shared timing 40", E._fal_min_n("timing") == 40 and E.FAL_TIMING["min_days"] == 42)

# ---- names merge, live and unknown never count
ok("split names merge", {E._timing_norm(x) for x in ("lt1h", "<1h", "Under 1h", "0-1h")} == {"lt1h"} and E._timing_norm("1-6H") == "1-6h"
   and E._timing_norm("24h") == "24h+" and E._timing_norm("6–24h") == "6-24h")
ok("live and unknown are never a window", E._timing_norm("live") is None and E._timing_norm("zzz") is None and E._timing_norm(None) is None)
try:
    E._fal_split("timing:live"); bad = False
except ValueError:
    bad = True
ok("a window not on the list (live) can't be saved", bad)

# ---- loader: span check, auto-only, real-only, merged names
fill(-2.0, 0.4)
by, passes = E._timing_load(NOW)
ok("loader: both windows, sorted rows with dollars", set(by) == {"timing:lt1h", "timing:1-6h"} and len(by["timing:lt1h"]) == 60
   and by["timing:lt1h"][0]["k"] <= by["timing:lt1h"][-1]["k"], list(by))
ok("loader: value 1 passes nothing, 0 passes all", passes(by["timing:lt1h"], 1) == [False] * 60 and passes(by["timing:lt1h"], 0) == [True] * 60)
fill(-2.0, 0.4, span=20)
ok("loader: under 42 days of data returns nothing", E._timing_load(NOW)[0] == {})
fill(-2.0, 0.4)
E.store_x("update timing_log set bucket='<1h' where key like 'ka1%'", ())
E.store_x("update timing_log set bucket='live' where key='ka0'", ())
by, _ = E._timing_load(NOW)
ok("loader: spellings merge into one window", len(by["timing:lt1h"]) == 59 - 0 and set(by) == {"timing:lt1h", "timing:1-6h"}, {k: len(v) for k, v in by.items()})
fill(-2.0, 0.4)
E.store_x("update timing_log set auto=0 where key like 'ka%'", ())
ok("loader: Pete's own bets are not judged", "timing:lt1h" not in E._timing_load(NOW)[0])
E.store_x("update timing_log set auto=1, mode='paper' where key like 'ka%'", ())
ok("loader: paper bets are not judged", "timing:lt1h" not in E._timing_load(NOW)[0])
E.store_x("update timing_log set mode='real'", ())

# ---- the tick takes ONE step: the losing window, never the winning one
fill(-2.0, 0.4)
fresh()
E.fal_tick(E.fa_state(), NOW, note)
v = vals()
ok("a clearly losing window is skipped, one window per step", v["timing"] == {"lt1h": 1}, v["timing"])
ok("the winning window keeps buying", "1-6h" not in v["timing"])
L = E.fa_state().get("lessons") or {}
ok("the step is marked judged (the weekly review never reverts it as 'thin')", ((L.get("last") or {}).get("timing") or {}).get("judged") is True, L.get("last"))
chg = L.get("change") or {}
tl = [x for x in (L.get("log") or []) if x.get("key") == "timing:lt1h"]
ok("the change is recorded for the window", chg.get("key") == "timing:lt1h" and chg.get("to") == 1, chg)
ok("its plain-English log line carries the dollars and how to undo", len(tl) == 1 and "$" in tl[0]["text"] and "lost" in tl[0]["text"] and "Undo" in tl[0]["text"], tl)
ok("shows on the card as learned", any("buy timing" in str(x.get("name")) for x in (E.fal_view(E.fa_state()).get("learned") or [])), E.fal_view(E.fa_state()).get("learned"))

fill(0.5, 0.4)
fresh()
E.fal_tick(E.fa_state(), NOW, note)
ok("nothing losing: nothing skipped", vals()["timing"] == {})
E.store_x("delete from timing_log", ())
for i in range(60):                                   # losing in the older 70%, winning in the newest 30%: the holdout refuses
    put(f"c{i}", "lt1h", (-2.0 if i < 42 else 2.5) + (0.3 if i % 2 else -0.3), 50 - i * 50 / 60)
fresh()
E.fal_tick(E.fa_state(), NOW, note)
ok("newest 30% disagrees: nothing skipped", vals()["timing"] == {})
fill(-2.0, 0.4, n=20)
fresh()
E.fal_tick(E.fa_state(), NOW, note)
ok("under 40 bets: nothing skipped", vals()["timing"] == {})
fill(-2.0, 0.4, span=20)
fresh()
E.fal_tick(E.fa_state(), NOW, note)
ok("under 42 days: nothing skipped", vals()["timing"] == {})
fill(-2.0, 0.4, eb="live")
fresh()
E.fal_tick(E.fa_state(), NOW, note)
ok("'live' is never skipped", vals()["timing"] == {})

# ---- the skip itself: remove-only after sizing
KICK = NOW + 30 * 60                                  # 30 minutes ahead: lt1h
items = [{"id": "x1", "kick": KICK, "stake": 5.0}, {"id": "x2", "kick": NOW + 3 * 3600, "stake": 4.0},
         {"id": "x3", "kick": None, "stake": 3.0}, {"id": "x4", "kick": NOW - 600, "stake": 2.0, "live": True},
         {"id": "x5", "kick": NOW + 20 * 60, "stake": 6.0}]
own0 = {"x1": 3.0, "x2": 2.5, "x5": 4.0}
fresh()
E._fa_update(lambda s: s.setdefault("lessons", {}).setdefault("vals", {}).update({"timing:lt1h": 1}))
logs.clear(); own = dict(own0)
out = E.fa_timing_skip(E.fa_state(), items, ["x1", "x2", "x3", "x4", "x5"], own, NOW, note)
ok("only the bets in the skipped window are removed", out == ["x2", "x3", "x4"], out)
ok("the others keep exactly their stakes and nothing is added", own == {"x2": 2.5} and set(out) <= {"x1", "x2", "x3", "x4", "x5"})
ok("a plain-English log line per skipped buy, with no dollar amount", len(logs) == 2 and "$" not in logs[0] and "under 1 hour before the start" in logs[0], logs)
ok("an unknown start and a game under way are never skipped", "x3" in out and "x4" in out)
out = E.fa_timing_skip(E.fa_state(), items, ["x2"], {}, NOW, note)
ok("no bet in a skipped window: unchanged", out == ["x2"])
E._fa_update(lambda s: s.update(on=False))
ok("autopilot/full auto off: unchanged", E.fa_timing_skip(E.fa_state(), items, ["x1"], {}, NOW, note) == ["x1"])
E._fa_update(lambda s: s.update(on=True, fa_lessons=False))
ok("lessons switch off: unchanged", E.fa_timing_skip(E.fa_state(), items, ["x1"], {}, NOW, note) == ["x1"])
E._fa_update(lambda s: s.update(fa_lessons=True))
E._fa_update(lambda s: s["lessons"]["vals"].update({"timing:lt1h": 7}))
logs.clear()
ok("a malformed saved value fails closed (nothing approved)", E.fa_timing_skip(E.fa_state(), items, ["x1", "x2"], {}, NOW, note) == [] and logs)

# ---- true no-op with TIMING_LIVE False
E._fa_update(lambda s: s["lessons"]["vals"].update({"timing:lt1h": 1}))
E.TIMING_LIVE = False
ok("TIMING_LIVE False: the skip changes nothing", E.fa_timing_skip(E.fa_state(), items, ["x1", "x2"], {}, NOW, note) == ["x1", "x2"])
ok("TIMING_LIVE False: a saved timing value is ignored, never a blocker", E._fal_vals(E.fa_state())[1] is None)
E._fa_update(lambda s: s["lessons"]["vals"].update({"timing:lt1h": 7}))
ok("TIMING_LIVE False: even a malformed saved timing value does not block", E._fal_vals(E.fa_state())[1] is None)
E.TIMING_LIVE = True

# ---- undo, freeze, reset
fill(-2.0, 0.4)
fresh()
E.fal_tick(E.fa_state(), NOW, note)
ok("(setup) a step was taken", vals()["timing"] == {"lt1h": 1})
ok("undo puts the window back", E.ap_undo(NOW + 1)[0] and vals()["timing"].get("lt1h", 0) == 0)
fresh()
ok("a window can be frozen", E.ap_freeze("timing:lt1h", True)[0] and E.ap_freeze("timing", True)[0])
E.FAL_RUN["at"] = 0.0
E.fal_tick(E.fa_state(), NOW + 10, note)
ok("a frozen window takes no step", vals()["timing"] == {})

# ---- the only call sites: the buy pass (after sizing) and the tick; never in candidate selection or the price checks
src = open("wahome/engine.py").read()
CALL = "fa_timing_skip(st, items, ids, own, now, log, day)"
ok("one call in the buy pass, after the sizing loop", src.count(CALL) == 1 and src.index(CALL) > src.index("why_g = guard.why(c, s) if guard else None"))
body = src[src.index("def _fa_candidates("):src.index("def _full_auto_pass(") if src.index("def _fa_candidates(") < src.index("def _full_auto_pass(") else len(src)]
ok("not in the candidate picker or the filter", "fa_timing_skip" not in body and "timing" not in src[src.index("def fal_filter("):src.index("def fal_filter(") + 3000])

# ---- a skip is not a delay: a skipped bet is never bought later that day, in ANY window (live included)
E._tskip_table()
E.store_x("delete from timing_skips", ())
fresh()
E._fa_update(lambda s: s.setdefault("lessons", {}).setdefault("vals", {}).update({"timing:lt1h": 1}))
real = {"status": "draft", "at": NOW, "items": [
    {"id": "s1", "kind": "single", "kick": NOW + 30 * 60, "stake": 5.0, "price": 0.5, "state": "draft",
     "legs": [{"ticker": "KXNBAGAME-26NOV30AAABBB-AAA"}]},
    {"id": "s2", "kind": "single", "kick": NOW + 3 * 3600, "stake": 4.0, "price": 0.5, "state": "draft",
     "legs": [{"ticker": "KXNBAGAME-26NOV30CCCDDD-CCC"}]}]}
day = E._panel_day(real["at"])
caut = {"level": 0}
logs.clear()
out = E.fa_timing_skip(E.fa_state(), real["items"], ["s1", "s2"], {}, NOW, note, day)
ok("(setup) the lt1h bet is skipped, the later one is kept", out == ["s2"], out)
ok("the skip is written down for the panel day", E.timing_skip_ids(day) == {"s1"}, E.timing_skip_ids(day))
ok("the log says it stays skipped all day", any("rest of the day" in x for x in logs), logs)
for label, when in (("the same window a minute later", NOW + 60), ("the next window", NOW + 29 * 60 + 60), ("live, after the start", NOW + 31 * 60),
                    ("hours later", NOW + 5 * 3600)):
    items2 = E._fa_candidates(E.fa_state(), real, when, caut, note, quiet=True)
    ok(f"never offered again: {label}", items2 is not None and [c["id"] for c in items2] == ["s2"], items2)
E.TIMING_LIVE = False
ok("TIMING_LIVE False: nothing is excluded (true no-op)", sorted(c["id"] for c in E._fa_candidates(E.fa_state(), real, NOW, caut, note, quiet=True)) == ["s1", "s2"])
E.TIMING_LIVE = True
real2 = dict(real, at=NOW + 2 * DAY)
ok("another panel day starts clean", sorted(c["id"] for c in E._fa_candidates(E.fa_state(), real2, NOW, caut, note, quiet=True)) == ["s1", "s2"])
orig = E.timing_skip_record
def boom(*a, **k):
    raise RuntimeError("disk full")
E.timing_skip_record = boom
logs.clear()
ok("can't write the skip down: buy nothing this pass (fail closed)", E.fa_timing_skip(E.fa_state(), real["items"], ["s1", "s2"], {}, NOW, note, day) == [] and logs)
E.timing_skip_record = orig

# a pre-PR timing_skips table whose `src` column can't be added: step 8 buys nothing; the next call retries and works
E.store_x("drop table if exists timing_skips", ())
E.store_x("create table timing_skips(key text primary key, ts real, day text, bucket text, kind text, stake real, "
          "pays real, tickers text, outcome text, pnl real)")
E.STORE.pop("tskip_src", None)
real_add = E._add_column
E._add_column = lambda *a, **k: None
logs.clear()
ok("alter failed: step 8 buys nothing (fail closed)", E.fa_timing_skip(E.fa_state(), real["items"], ["s1", "s2"], {}, NOW, note, day) == [] and logs)
ok("alter failed: the skip share is None", E.timing_skip_share(NOW) is None)
E._add_column = real_add
ok("next call retries the alter and step 8 works again", E.fa_timing_skip(E.fa_state(), real["items"], ["s1", "s2"], {}, NOW, note, day) == ["s2"])


def set_skipped():
    fresh()
    E._fa_update(lambda s: s.setdefault("lessons", {}).setdefault("vals", {}).update({"timing:lt1h": 1}))
    E._fa_update(lambda s: s["lessons"].setdefault("since", {}).update({"timing:lt1h": round(NOW - 40 * DAY)}))   # (#189) a loosening needs a readable last-step time
    E._fa_update(lambda s: s["lessons"].update(change={"key": "timing:lt1h", "at": NOW - 40 * DAY, "to": 1, "frm": 0}))
    E.FAL_RUN["at"] = 0.0


# ---- paper evidence: a skipped window can earn its way back (nothing is bought)
E.store_x("delete from timing_skips", ())
E.store_x("delete from timing_log", ())
for i in range(40):                                   # real buys there lost money, long ago
    put(f"r{i}", "lt1h", -0.5 + (0.3 if i % 2 else -0.3), 60 - i * 20 / 40)
for i in range(60):                                   # since the skip: bets turned away, held to the end, would have won
    E.store_x("insert into timing_skips(key,ts,day,bucket,kind,stake,pays,tickers,outcome,pnl) values (?,?,?,?,?,?,?,?,?,?)",
              (f"d|p{i}", NOW - (38 - i * 0.6) * DAY, "d", "lt1h", "single", 5.0, 9.0, '["T"]', "won", 3.0 + (0.2 if i % 2 else -0.2)))
by, _ = E._timing_load(NOW)
ok("paper rows join the window's evidence (40 real + 60 paper)", len(by.get("timing:lt1h", [])) == 100, {k: len(v) for k, v in by.items()})
set_skipped()
E.fal_tick(E.fa_state(), NOW, note)
ok("loosening 1 -> 0 passes the shared gate on the paper evidence", vals()["timing"].get("lt1h", 0) == 0,
   (vals()["timing"], E.ap_gate("timing", "timing:lt1h", by["timing:lt1h"], E._timing_passes, 1, 0, 0)))
E.store_x("delete from timing_skips", ())            # the same window with no paper evidence can never come back
set_skipped()
E.fal_tick(E.fa_state(), NOW, note)
ok("without paper evidence a skipped window stays skipped (the old starvation)", vals()["timing"] == {"lt1h": 1}, vals()["timing"])

# ---- paper results: settled from Kalshi's results, held to the end, after fees
for k, t in (("w1", "TW"), ("w2", "TL"), ("w3", "TX")):
    E.timing_skip_record({"id": k, "kind": "single", "price": 0.5, "stake": 5.0, "legs": [{"ticker": t}]}, "lt1h", 5.0, "d", NOW - 5 * 3600)
E.fetch_results = lambda tks: {"TW": "yes", "TL": "no"}
E.timing_skip_settle(NOW)
r = {x["key"]: x for x in E.store_rows("select key, outcome, pnl from timing_skips")}
ok("a skipped bet that would have won gets its dollars", r["d|w1"]["outcome"] == "won" and r["d|w1"]["pnl"] > 0, r)
ok("one that would have lost is minus its stake", r["d|w2"]["outcome"] == "lost" and abs(r["d|w2"]["pnl"] + 5.0) < 0.01, r)
ok("an unsettled one stays open", r["d|w3"]["outcome"] is None)

# ---- the closing-line (CLV) path can never speak for one timing window (its rows have no window)
_rows = [("nba", float(i), -0.05) for i in range(60)]
ok("CLV rows give a timing window no evidence (so no CLV path to a skip)", E._fal_clv_for(_rows, "timing:lt1h") is None)
ok("a league bar still gets its own league's CLV rows", E._fal_clv_for(_rows, "bar:nba") is not None)
