# CHECK: group=engine
# Autopilot champion/challenger on PAPER (record only): each setting's one-step-tighter and one-step-looser neighbours are replayed
# on the settled bets the gate already reads; per day the hypothetical dollars after fees are saved in ap_chal. Bounded, never
# raises, changes nothing live, and only the veto-only step confirm reads it (t_ap_chal_confirm). Kalshi is fake.
import os, time, tempfile, importlib.util, ast, json
import datetime as dt
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
spec = importlib.util.spec_from_file_location("E", "wahome/engine.py"); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
E.store_open(os.path.join(tempfile.mkdtemp(), "h.db")); E.HERE = tempfile.mkdtemp()
ok = lambda n, c: print(("PASS " if c else "FAIL ") + n)
DAY = 86400


def snap_now(raw):
    # The panel day rolls over at 04:00 Pacific (12:00 UTC in winter, 11:00 UTC in summer). The rows below sit at NOW-1day+0..41s
    # and the pass is re-run at NOW+2..+7, so a wall-clock NOW within ~a minute before a rollover split them across two days
    # and "a recent day is rewritten" failed by chance. Snap to 12:00 Pacific of that Pacific date: 8 hours from either rollover.
    return dt.datetime.fromtimestamp(raw, E.PACIFIC).replace(hour=12, minute=0, second=0, microsecond=0).timestamp()


NOW = snap_now(time.time())
ROWS = []


def passes(rs, v):
    return [r["at"] < v for r in rs]          # the open-bet limit: a bet gets in when fewer than v were already open


def load(rec, now):
    return {"open_slots": list(ROWS)}, passes


def mk(i, at, d, age_days):
    return {"k": NOW - age_days * DAY + i, "d": d, "s": 5.0, "at": at}


E.AP_REG.clear()
E.ap_register("open", E.FAL_NAMES["open"], load, E._fal_min_n, E._fal_val_text, E.FAL["open"], E.FAL_START["open"], -1)
st = E.fa_state()
cur = E._fal_cur(E._fal_vals(st)[0], "open_slots")
for i in range(6):
    ROWS.append(mk(i, cur, 2.0, 1))               # the looser step lets these in: +2 each
    ROWS.append(mk(10 + i, cur - 1, -1.5, 1))     # the tighter step keeps these out: avoids -1.5 each
ROWS.append(mk(30, cur - 1, None, 1))             # unsettled: not evidence
ROWS.append(mk(31, cur, 3.0, 40))                 # an older day

before_state = json.dumps(E.fa_state(), sort_keys=True, default=str)
n = E.ap_chal_pass(st, NOW, force=True)
got = {(r["variant"], r["day"]): r for r in E.store_rows("select * from ap_chal")}
ok("rows written", n > 0 and len(got) >= 3)
today = E._panel_day(NOW - DAY)
lo, ti = got.get(("looser", today)), got.get(("tighter", today))
ok("looser: 6 bets differ, +$12 after fees", bool(lo) and lo["diff_n"] == 6 and abs(lo["net"] - 12.0) < 1e-6)
ok("tighter: 6 bets differ, +$9 (drops losers)", bool(ti) and ti["diff_n"] == 6 and abs(ti["net"] - 9.0) < 1e-6)
ok("unsettled bet not counted", bool(lo) and lo["n"] == 12)
ok("values recorded: base and challenger", bool(lo) and bool(ti) and lo["base"] == cur and lo["val"] > cur and ti["val"] < cur)
ok("an older day is its own row", any(k[1] == E._panel_day(NOW - 40 * DAY) for k in got))
ok("live state unchanged by the pass", json.dumps(E.fa_state(), sort_keys=True, default=str) == before_state)

# throttle, idempotence, rewriting recent days
ok("throttled inside the interval", E.ap_chal_pass(st, NOW + 60) == 0)
E.ap_chal_pass(st, NOW + 1, force=True)
ok("same data twice: same row count", len(E.store_rows("select * from ap_chal")) == len(got))
ROWS.append(mk(40, cur, 1.0, 1))
E.ap_chal_pass(st, NOW + 2, force=True)
lo2 = E.store_rows("select * from ap_chal where variant='looser' and day=?", (today,))[0]
ok("a recent day is rewritten with late results", abs(lo2["net"] - 13.0) < 1e-6)
ROWS.append(mk(41, cur, 5.0, 40))
E.ap_chal_pass(st, NOW + 3, force=True)
old = E.store_rows("select * from ap_chal where variant='looser' and day=?", (E._panel_day(NOW - 40 * DAY),))[0]
ok("an old day is written once and kept as it was", abs(old["net"] - 3.0) < 1e-6)

# view: under show_n differing bets no number; enough shows the line
v = E.ap_chal_view(NOW)
ok("card line says paper, read only", bool(v["line"]) and "paper" in v["line"] and "never uses it to take one" in v["line"])
ok("view carries both variants", bool(v["recs"]) and v["recs"][0]["looser"]["net"] is not None)
E.store_x("delete from ap_chal", ())
E.store_x("insert into ap_chal values(?,?,?,?,?,?,?,?,?,?,?)", (E._panel_day(NOW), "open", "open", "looser", 16, 15, 3, 2, 9.0, 4.0, NOW))
ok("under the minimum: no number shown", E.ap_chal_view(NOW)["line"] is None)

# bounded: age prune and row cap
E.store_x("delete from ap_chal", ())
E.store_x("insert into ap_chal values(?,?,?,?,?,?,?,?,?,?,?)", ("2020-01-01", "open", "open", "looser", 16, 15, 1, 1, 1.0, 1.0, 0))
E.ap_chal_pass(st, NOW + 4, force=True)
ok("rows past keep_days pruned", not E.store_rows("select * from ap_chal where day='2020-01-01'"))
E.APC["max_rows"] = 3
for i in range(10):
    E.store_x("insert or ignore into ap_chal values(?,?,?,?,?,?,?,?,?,?,?)", (E._panel_day(NOW - (i + 5) * DAY), "open", "open", "tighter", 14, 15, 1, 1, 1.0, 1.0, 0))
E.ap_chal_pass(st, NOW + 5, force=True)
ok("row cap holds", E.store_rows("select count(*) c from ap_chal")[0]["c"] <= 3)
E.APC["max_rows"] = 20000

# regression: the same scenario at fixed instants around a panel-day rollover, winter (12:00 UTC) and summer (11:00 UTC)
def scenario(raw):
    global NOW
    NOW = snap_now(raw)
    ROWS.clear()
    for i in range(6):
        ROWS.append(mk(i, cur, 2.0, 1))
        ROWS.append(mk(10 + i, cur - 1, -1.5, 1))
    E.store_x("delete from ap_chal", ())
    E.ap_chal_pass(st, NOW, force=True)
    day = E._panel_day(NOW - DAY)
    safe = E._panel_day(NOW - DAY) == E._panel_day(NOW - DAY + 45) and E._panel_day(NOW) == E._panel_day(NOW + 10)
    r1 = E.store_rows("select * from ap_chal where variant='looser' and day=?", (day,))
    ROWS.append(mk(40, cur, 1.0, 1))
    E.ap_chal_pass(st, NOW + 2, force=True)
    r2 = E.store_rows("select * from ap_chal where variant='looser' and day=?", (day,))
    return safe and bool(r1) and bool(r2) and abs(r1[0]["net"] - 12.0) < 1e-6 and abs(r2[0]["net"] - 13.0) < 1e-6


for label, hour_utc, d in (("winter", 12, dt.datetime(2026, 12, 7)), ("summer", 11, dt.datetime(2026, 7, 15))):
    bound = d.replace(hour=hour_utc, tzinfo=dt.timezone.utc).timestamp()
    ok(label + " boundary is the panel-day rollover", E._panel_day(bound - 1) != E._panel_day(bound))
    for off in (-20, -5, 0, 5):
        ok(f"{label}: recent day rewritten with late results at boundary{off:+d}s", scenario(bound + off))
    # the unpinned clock really did straddle the rollover: rows at raw-1day+0..41s land on two panel days
    raw = bound - 5 + DAY
    ok(label + ": an unpinned instant 5s before rollover splits the rows (the old flake)", E._panel_day(raw - DAY) != E._panel_day(raw - DAY + 41))
NOW = snap_now(time.time())

# never raises
E.AP_REG["open"]["load"] = lambda rec, now: (_ for _ in ()).throw(RuntimeError("boom"))
try:
    E.ap_chal_pass(st, NOW + 6, force=True)
    ok("unreadable record: no error", True)
except Exception:
    ok("unreadable record: no error", False)
E.AP_REG["open"]["load"] = load
_db = E.STORE["db"]
E.STORE["db"] = None
ok("no history: quiet zero", E.ap_chal_pass(st, NOW + 7, force=True) == 0 and E.ap_chal_view(NOW)["line"] is None)
E.STORE["db"] = _db

# isolation: only the recorder, fal_tick (the call), fal_view (the read) and the veto-only confirm (ap_chal_confirm, via _chal_check) may name it
src = open("wahome/engine.py").read()
allowed = {"ap_chal_rows", "ap_chal_pass", "ap_chal_view", "_apc_table", "fal_tick", "fal_view", "ap_chal_confirm", "_chal_check"}
fns = [x for x in ast.walk(ast.parse(src)) if isinstance(x, ast.FunctionDef)]
bad = []
for fn in fns:
    if fn.name in allowed:
        continue
    for nd in ast.walk(fn):
        if (isinstance(nd, ast.Name) and (nd.id.startswith("ap_chal") or nd.id in ("APC", "APC_RUN", "APC_SQL", "_apc_table"))) or \
           (isinstance(nd, ast.Constant) and isinstance(nd.value, str) and "ap_chal" in nd.value):
            bad.append(fn.name)
ok("no other function mentions the challenger data: " + str(sorted(set(bad))), not bad)
ok("the gate, planner and filter exist and are checked", len({f.name for f in fns} & {"ap_gate", "_fal_plan", "_fal_apply", "fal_filter"}) == 4)
