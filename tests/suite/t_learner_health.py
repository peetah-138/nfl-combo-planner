# CHECK: group=engine
"""Learning health: a read-only monitor. A learner that has not written within its usual period is flagged (and a healthy
one is not), repeated account-read failures and a stall in settled bets are flagged, the full-auto card gets a plain
row, and the push goes out at most once per issue per day, never in quiet hours. It decides nothing about any buy, sell,
size, cap or brake, and only ever writes its own small file."""
import os, tempfile, json, importlib.util, datetime as dt
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
spec = importlib.util.spec_from_file_location("E", "wahome/engine.py"); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
E.store_open(os.path.join(tempfile.mkdtemp(), "h.db")); E.HERE = tempfile.mkdtemp()
E.LH_FILE = os.path.join(E.HERE, "combo_learnhealth.json")
E.KNOBS_FILE = os.path.join(E.HERE, "combo_knobs.json")
E.SIZING_FILE = os.path.join(E.HERE, "s.json")
ok = lambda n, c: print(("PASS " if c else "FAIL ") + n)
DAY = 86400
URGENT = ("cash out", "cashing out", "cashed out", "cash-out", "hedge", "auto", "turning", "at risk", "can't", "couldn't",
          "refused", "paused", "🤖")                      # the watcher's Notifier.URGENT: none may appear in our push
E._sb_paper_table(); E._timing_table(); E._league_shadow_table(); E._exit_shadow_table(); E._ledger_table()
E.store_x("create table if not exists bets(combo text primary key, first_seen real, cost real, pays real, legs text, status text, settled real)")


def noon(days_ahead=0):
    t = dt.datetime.now(E.PACIFIC).replace(hour=12, minute=0, second=0, microsecond=0) + dt.timedelta(days=days_ahead)
    return t.timestamp()


NOW = noon()


def clear():
    for t in ("sb_paper", "timing_log", "league_shadow", "exit_shadow", "bets", "ledger"):
        E.store_x(f"delete from {t}", ())
    E._READ_FAIL_HITS.clear()
    E.LH_CACHE.update(at=0.0, v=None)
    E.LH_CACHE["pass"] = 0.0
    for p in (E.LH_FILE, E.KNOBS_FILE):
        try:
            os.remove(p)
        except OSError:
            pass


def fresh(ts=None):
    ts = ts or NOW - 3600
    E.store_x("insert or replace into sb_paper(bet, ts) values('b1', ?)", (ts,))
    E.store_x("insert or replace into timing_log(key, ts, upd) values('k1', ?, ?)", (ts, ts))
    E.store_x("insert into league_shadow(ts) values(?)", (ts,))
    E.store_x("insert into exit_shadow(ts) values(?)", (ts,))
    E.save_json(E.KNOBS_FILE, {"run": {"at": ts, "done": True}})


def keys(now=NOW, state=None):
    iss, st = E.learner_health_scan(now, state if state is not None else E.learner_health_state())
    return {i["key"] for i in iss}, iss, st


# ---- healthy: nothing flagged, the card row is calm and green
clear(); fresh()
k, iss, _ = keys()
ok("a healthy set of learners flags nothing", not k)
v = E.learner_health_view(NOW)
ok("the card row is green with one calm line", v["ok"] is True and v["n"] == 0 and "on schedule" in v["line"])

# ---- a stale learner is detected, and only that one
clear(); fresh()
E.save_json(E.KNOBS_FILE, {"run": {"at": NOW - 20 * DAY, "done": True}})
k, iss, _ = keys()
ok("a weekly tuner silent for 20 days is flagged", k == {"exit_tuner"})
ok("the reason names the tuner, the last date and its period", "exit tuner" in iss[0]["text"] and "weekly" in iss[0]["text"])
v = E.learner_health_view(NOW, max_age=0)
ok("the card goes amber with one line why", v["ok"] is False and v["n"] == 1 and "exit tuner" in v["line"])
fresh()
E.store_x("update sb_paper set ts=?", (NOW - 6 * DAY,))
k, _, _ = keys()
ok("a daily recorder silent for 6 days is flagged", k == {"paper_book"})
E.store_x("update sb_paper set ts=?", (NOW - 60 * DAY,))
k, _, _ = keys()
ok("a recorder dormant for 60 days (off-season) is not nagged about", not k)
E.store_x("update sb_paper set ts=?", (NOW - 20 * 3600,))
k, _, _ = keys()
ok("a recorder inside its period is not flagged", not k)

# ---- 'ran out of time' (the tuner's own failed run) is flagged once it persists past a day and a half
clear(); fresh()
E.save_json(E.KNOBS_FILE, {"run": {"at": NOW - 100, "done": False, "why": "ran out of time reading the settled bets"}})
k, _, st = keys(NOW)
ok("a first sighting of an unfinished run is not yet flagged", "exit_tuner" not in k)
k, iss, _ = keys(NOW + 2 * DAY, st)
ok("an unfinished run still failing two days later is flagged as stuck", "exit_tuner" in k and "ran out of time" in
   next(i["text"] for i in iss if i["key"] == "exit_tuner"))
E.save_json(E.KNOBS_FILE, {"run": {"at": NOW + 2 * DAY, "done": True}})
k, _, st2 = keys(NOW + 2 * DAY, st)
ok("a finished run clears it", "exit_tuner" not in k and "exit_tuner" not in st2["bad"])

# ---- repeated account-read failures (log_read_failure's own reports)
clear(); fresh()
import io, contextlib
with contextlib.redirect_stdout(io.StringIO()):
    E.log_read_failure("spending cap", "Kalshi said 503", now=NOW - 100)
k, _, _ = keys()
ok("one failed read is not 'repeated'", "kalshi_read" not in k)
with contextlib.redirect_stdout(io.StringIO()):
    for i, m in enumerate((600, 1200, 1800, 2400)):
        E.log_read_failure("spending cap", "Kalshi said 503", now=NOW - m)
k, iss, _ = keys()
ok("failures in four separate ten-minute windows are flagged", "kalshi_read" in k)
ok("the line says it in plain words and keeps raw notes out", "Kalshi account" in iss[0]["text"] and "503" not in iss[0]["text"])
ok("the log_read_failure rate limit still holds (its log line is unchanged)", len(E._READ_FAIL_TOLD) >= 1)
k, _, _ = keys(NOW + 3 * 3600)
ok("old failures age out", "kalshi_read" not in k)

# ---- data stall: bets exist, nothing has settled for days
clear(); fresh()
for i in range(3):
    E.store_x("insert into bets(combo, first_seen, cost, pays, legs, status, settled) values(?,?,?,?,?,?,?)",
              (f"c{i}", NOW - 9 * DAY, 5, 20, "[]", "pending", None))
k, iss, _ = keys()
ok("bets exist but none settled in days is flagged", "no_settled" in k)
E.store_x("update bets set settled=?, status='won' where combo='c0'", (NOW - DAY,))
k, _, _ = keys()
ok("a recent settled bet clears it", "no_settled" not in k)
clear(); fresh()
k, _, _ = keys()
ok("no bets at all is not a stall", "no_settled" not in k)

# ---- the push: once per issue per day, quiet hours respected, restart-proof, no urgent words
clear(); fresh()
E.save_json(E.KNOBS_FILE, {"run": {"at": NOW - 20 * DAY, "done": True}})
SENT = []
send = lambda msg, kind=None: (SENT.append((msg, kind)) or True)
n1 = E.learner_health_pass(send, now=NOW)
ok("the first sighting of an issue pushes once", n1 == 1 and len(SENT) == 1 and SENT[0][0].startswith("Learning health:"))
ok("it goes as an ordinary update (digest and quiet hours apply), never an urgent one",
   SENT[0][1] == "info" and not any(w in SENT[0][0].lower() for w in URGENT))
E.LH_CACHE["pass"] = 0.0
n2 = E.learner_health_pass(send, now=NOW + 3600)
ok("the same issue the same day is not pushed again", n2 == 0 and len(SENT) == 1)
E.LH_CACHE["pass"] = 0.0
E.LH_CACHE.update(at=0.0, v=None)
n_rate = E.learner_health_pass(send, now=NOW + 3600 + 5)
ok("the check itself runs at most every 10 minutes", n_rate == 0 and len(SENT) == 1)
E.LH_CACHE["pass"] = 0.0
n3 = E.learner_health_pass(send, now=NOW + 2 * DAY)
ok("the next day it is told again while still true", n3 == 1 and len(SENT) == 2)
E.store_x("update sb_paper set ts=?", (NOW - 9 * DAY,))
d0 = json.load(open(E.LH_FILE)); d0["seen"].pop("paper_book", None); E.save_json(E.LH_FILE, d0)   # forget it was fresh earlier
E.LH_CACHE["pass"] = 0.0
E.save_json(E.KNOBS_FILE, {"run": {"at": NOW + 2 * DAY, "done": True}})
n4 = E.learner_health_pass(send, now=NOW + 2 * DAY + 700)
ok("a second, different issue is its own push", n4 == 1 and "paper book" in SENT[-1][0])

# quiet hours: nothing is sent, and nothing is marked told, so it goes out the next morning
clear(); fresh()
E.save_json(E.KNOBS_FILE, {"run": {"at": NOW - 20 * DAY, "done": True}})
SENT.clear()
night = noon() + 11 * 3600                                # 23:00 Pacific (the zone the code uses, not the machine's)
n = E.learner_health_pass(send, now=night)
ok("quiet hours (10 PM to 7 AM): no push", n == 0 and not SENT)
E.LH_CACHE["pass"] = 0.0
n = E.learner_health_pass(send, now=night + 9 * 3600)     # 08:00 next morning
ok("and it is sent once the quiet hours end", n == 1 and len(SENT) == 1)

# a state file that cannot be trusted or saved sends nothing, never twice
clear(); fresh()
E.save_json(E.KNOBS_FILE, {"run": {"at": NOW - 20 * DAY, "done": True}})
SENT.clear()
E.LH_FILE = os.path.join(E.HERE, "no_such_dir", "x.json")
n = E.learner_health_pass(send, now=NOW)
ok("if its own memory cannot be saved it sends nothing", n == 0 and not SENT)
E.LH_FILE = os.path.join(E.HERE, "combo_learnhealth.json")

# bounded storage and read-only
clear(); fresh()
E.save_json(E.LH_FILE, {"told": {f"old{i}": "2020-01-01" for i in range(500)}, "seen": {"gone": 1}, "bad": {}})
E.learner_health_pass(lambda m, k=None: True, now=NOW)
d = json.load(open(E.LH_FILE))
ok("its file is pruned on every write (old days and unknown learners dropped)", len(d["told"]) == 0 and "gone" not in d["seen"])
ok("it never writes any other learner's file", not os.path.exists(os.path.join(E.HERE, "combo_smart.json")))

# the card: the view carries the row and every other field is as before
E.fa_state()
v = E.full_auto_view()
ok("the full-auto card data carries the learning row", isinstance(v.get("learning"), dict) and "line" in v["learning"])
ok("it never raises when a learner is unreadable", E.learner_health_view(NOW, max_age=0)["ok"] in (True, False))
# when the health check itself fails the row is neutral, never a green OK
_real_scan = E.learner_health_scan
def _boom(*a, **k): raise RuntimeError("boom")
E.learner_health_scan = _boom
v = E.learner_health_view(NOW, max_age=0)
E.learner_health_scan = _real_scan
ok("a failed health check is not a green OK (neutral, says it could not be read)", v["ok"] is not True and v.get("unread") is True and "could not be read" in v["line"], v)
E.LH_CACHE.update(at=0.0, v=None)
