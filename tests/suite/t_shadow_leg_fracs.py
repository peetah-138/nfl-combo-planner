# CHECK: group=engine
# (#171) The loss-cut shadow row (`loss_cut_state`) also stores EVERY leg's game clock in a new nullable text column `leg_fracs`
# (JSON), beside the weakest leg's `frac`. Measure only: no decision reads it, no request is made, an old table gains the column,
# old rows stay NULL, and a failure to store it never drops the existing row. Fake data only.
import os, time, json, tempfile, importlib.util
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
spec = importlib.util.spec_from_file_location("E", "wahome/engine.py"); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
E.store_open(os.path.join(tempfile.mkdtemp(), "h.db")); E.HERE = tempfile.mkdtemp()
ok = lambda n, c: print(("PASS " if c else "FAIL ") + n)
now = time.time()
cols = lambda: [c["name"] for c in E.store_rows("pragma table_info(loss_cut_state)")]
rowd = lambda t: {"ts": now, "ticker": t, "kind": "combo", "side": "yes", "league": "nba", "game": "G", "guard": "ok", "p": 0.2,
                  "would_veto": 1, "acted": 0, "why": "", "frac": 0.4}

# 1. the column exists on a fresh table; the old columns are all still there
E.LCS_BUF["ddl"] = None
ok("fresh table has leg_fracs", E._lcs_table() is True and "leg_fracs" in cols())
ok("every old column is kept", all(c in cols() for c in ("ts", "ticker", "frac", "leg", "leg_out", "cutval", "out")))

# 2. the helper: every leg, from memory only (no request), None for a leg with no fresh in-play score
E.ticker_sport = lambda t: "nba"
E.score_age = lambda code, now=None: 5
scs = {"A": {"state": "in", "frac": 0.4}, "B": {"state": "in", "frac": 0.71234}, "C": {"state": "pre", "frac": 1.0}}
E.leg_score = lambda l: scs.get(l["ticker"])
net = []
E.book_depth_shared = E.book_depth = lambda *a, **k: net.append(a)
need = [("yes", "A"), ("yes", "B"), ("no", "C"), ("yes", "D")]
legs = [{"tk": "A", "side": "yes", "q": 0.1, "frac": 0.4}]
out = json.loads(E._lcs_leg_fracs(need, legs, {"A": 0.1, "B": 0.6}, now))
ok("all four legs recorded in order", [x["tk"] for x in out] == ["A", "B", "C", "D"])
ok("a trouble leg keeps its own frac; another leg's comes from the score in memory", out[0]["frac"] == 0.4 and out[1]["frac"] == 0.712)
ok("a game not under way or with no score is None, not guessed", out[2]["frac"] is None and out[3]["frac"] is None)
ok("no book or other request was made", net == [])
E.score_age = lambda code, now=None: 9999
ok("a stale score feed records None", all(x["frac"] is None for x in json.loads(E._lcs_leg_fracs([("yes", "B")], [], {}, now))))
E.leg_score = lambda l: (_ for _ in ()).throw(RuntimeError("boom"))
ok("an error inside the helper returns None, never raises", E._lcs_leg_fracs([("yes", "B")], [], {}, now) is None)
E.leg_score = lambda l: scs.get(l["ticker"]); E.score_age = lambda code, now=None: 5

# 3. flush writes the row with leg_fracs; a row without it leaves NULL
E.store_x("delete from loss_cut_state")
E.LCS_BUF["rows"].clear(); E.LCS_BUF["seen"].clear()
E._lcs_note(dict(rowd("T1"), leg_fracs=json.dumps(out)))
E._lcs_note(rowd("T2"))
ok("flush writes both rows", E.lcs_flush(now) == 2)
r = {x["ticker"]: x for x in E.store_rows("select ticker, frac, leg_fracs from loss_cut_state")}
ok("the new column is stored; the old frac column is unchanged", json.loads(r["T1"]["leg_fracs"]) == out and r["T1"]["frac"] == 0.4)
ok("a row with no leg_fracs stays NULL", r["T2"]["leg_fracs"] is None and r["T2"]["frac"] == 0.4)

# 4. a failing store of leg_fracs never drops the existing row (column missing but flag wrongly true)
E.store_x("drop table loss_cut_state")
E.store_x("create table loss_cut_state(id integer primary key autoincrement, ts real, ticker text, kind text, side text, league text, "
          "game text, leg text, leg_side text, guard text, kq real, mq real, wp real, cb real, margin real, mins real, frac real, "
          "period integer, poss text, p real, would_veto integer, acted integer, why text, out integer, leg_out integer, cutval real)")
E.LCS_BUF["ddl"] = E.STORE["db"]; E.LCS_BUF["lf"] = True
E.LCS_BUF["rows"].clear(); E.LCS_BUF["seen"].clear()
E._lcs_note(dict(rowd("T3"), leg_fracs="[]"))
ok("flush still writes the old row when the extra column write fails", E.lcs_flush(now) == 1
   and E.store_rows("select count(*) n from loss_cut_state where ticker='T3'")[0]["n"] == 1)

# 5. an older table (no leg_fracs) is migrated; old rows stay NULL; readers that name their columns are unaffected
E.store_x("insert into loss_cut_state(ts, ticker, kind, guard, would_veto) values(?,?,?,?,?)", (now - 100, "OLD", "combo", "ok", 1))
E.LCS_BUF["ddl"] = None
ok("older table migrated", E._lcs_table() is True and "leg_fracs" in cols() and E.LCS_BUF["lf"] is True)
ok("old rows have NULL leg_fracs", E.store_rows("select leg_fracs from loss_cut_state where ticker='OLD'")[0]["leg_fracs"] is None)
ok("migration is idempotent", (E.LCS_BUF.__setitem__("ddl", None), E._lcs_table())[1] is True and cols().count("leg_fracs") == 1)
E.LCS_BUF["rows"].clear(); E.LCS_BUF["seen"].clear()
E._lcs_note(dict(rowd("T4"), leg_fracs=json.dumps(out))); E.lcs_flush(now)
ok("after migration new rows carry the column", E.store_rows("select leg_fracs from loss_cut_state where ticker='T4'")[0]["leg_fracs"] is not None)
ok("replay rows reader unchanged", isinstance(E.lcs_replay_rows(now), dict))
