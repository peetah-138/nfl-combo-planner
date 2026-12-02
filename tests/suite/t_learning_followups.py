# CHECK: group=engine
# Learning data follow-ups (#838, record only): spread/total skips are finished at once so they do not hog the oldest-500 close window;
# one noisy source filling its share of skip_learn silences only itself; an sb_paper skip is recorded again on a later day.
import os, tempfile, importlib.util, json
import datetime as dt
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
spec = importlib.util.spec_from_file_location("E", "wahome/engine.py"); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
E.store_open(os.path.join(tempfile.mkdtemp(), "h.db")); E.HERE = tempfile.mkdtemp()
ok = lambda n, c: print(("PASS " if c else "FAIL ") + n)
NOW = dt.datetime.now(E.PACIFIC).timestamp()
rows = E.store_rows
E._skipl_table()

# 1. unfillable legs are finished at once; a game-winner skip stays open
E.skip_note("fa_filter", "d|s", "x", None, ["KXNBASPREAD-26NOV19AABB-AA5"], 0.5, now=NOW - 7200)
E.skip_note("fa_filter", "d|t", "x", None, ["KXNBATOTAL-26NOV19AABB-220"], 0.5, now=NOW - 7200)
E.skip_note("fa_filter", "d|w", "x", None, ["KXNBAGAME-26NOV19AABB-AA"], 0.5, now=NOW - 7200)
E.close_prices = lambda tks, mid=False: {}
E.skip_close_fill(NOW)
d = {r["key"]: r["done"] for r in rows("select key, done from skip_learn")}
ok("1 spread and total skips are done, close empty", d["d|s"] and d["d|t"] and not rows("select close from skip_learn where key='d|s'")[0]["close"])
ok("1b game-winner skip still waits", d["d|w"] is None)

# 2. per-source cap
E.SKIPL["src_max"] = 3
for i in range(3):
    E.skip_note("league_shadow_q", f"q{i}", "x", None, ["KXNBAGAME-26NOV19AABB-AA"], 0.5, now=NOW - 7200)
E.skip_close_fill(NOW)
ok("2 the full source is marked", "league_shadow_q" in E.SKIPL["full_src"] and "fa_slots" not in E.SKIPL["full_src"] and not E.SKIPL["full"])
ok("2b the full source stops", E.skip_note("league_shadow_q", "q9", "x", None, None, None, now=NOW) is False)
ok("2c another source still writes", E.skip_note("fa_slots", "d|9", "x", None, None, None, now=NOW) is True)

# 3. the sb_paper key carries the day
E.SKIPL["src_max"] = 50000
E.SKIPL["seen"].clear()
k1, k2 = f'2026-11-26|{json.dumps(["T1", "T2"])}', f'2026-11-27|{json.dumps(["T1", "T2"])}'
E.skip_note("sb_paper", k1, "x", None, ["T1", "T2"], 0.5, day="2026-11-26", now=NOW)
E.skip_note("sb_paper", k2, "x", None, ["T1", "T2"], 0.5, day="2026-11-27", now=NOW)
ok("3 same combo on two days is two rows", len(rows("select 1 from skip_learn where src='sb_paper'")) == 2)
src = open("wahome/engine.py").read()
ok("3b sb_paper_build keys by day", """skip_note("sb_paper", f'{r["day"]}|{json.dumps(r["tickers"])}'""" in src)

# 4. one-time sb_paper key migration: an old ["T1",..] skip is renamed day|[..]; one that already has a new-key twin is dropped; idempotent
E.store_x("delete from skip_learn where src='sb_paper'")
day = dt.datetime.now(E.PACIFIC).strftime("%Y-%m-%d")
old, tw = json.dumps(["KXNBAGAME-26NOV19AABB-AA"]), json.dumps(["KXNBAGAME-26NOV19CCDD-CC"])
for k in (old, f"{day}|{tw}", tw):
    E.store_x("insert into skip_learn(src, key, ts, day, role, why) values('sb_paper',?,?,?,'skip','x')", (k, NOW, day))
E.SKIPL["db"] = None
E._skipl_table()
ks = sorted(r["key"] for r in rows("select key from skip_learn where src='sb_paper'"))
ok("4 old key renamed, twin not doubled", ks == sorted([f"{day}|{old}", f"{day}|{tw}"]))
E.SKIPL["db"] = None
E._skipl_table()
ok("4b migration is idempotent", len(rows("select key from skip_learn where src='sb_paper'")) == 2)
