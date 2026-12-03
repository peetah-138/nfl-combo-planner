# CHECK: group=engine
# Release 160 learning nits: the CLV veto and the timing skip never shut all 4 pre-game windows together, CLV skips count in the
# skip share, thin-data holds say so plainly, Undo survives a saved Infinity hold and says the right number of weeks, the
# "less cautious" switch wording, and the cheer memory keeps no profit figures. (The decay-tighten bypass and the "backed it"
# wording are exercised end to end in t_edge_decay and t_ap_chal_confirm.)
# CHECK_PORT_BASE for ad-hoc runs: 59952
import os, re, time, tempfile, importlib.util
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
spec = importlib.util.spec_from_file_location("E", "wahome/engine.py"); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
E.store_open(os.path.join(tempfile.mkdtemp(), "h.db")); E.HERE = tempfile.mkdtemp()
ok = lambda n, c, *x: print(("PASS " if c else "FAIL ") + n + ("" if c or not x else "  " + repr(x[0])))
NOW = time.time()
DAY = 86400

# 1. the combined cap
W = ["lt1h", "1-6h", "6-24h", "24h+"]
ok("the four pre-game windows are the ones capped", set(E.PREGAME_WINDOWS) == set(W), E.PREGAME_WINDOWS)
ok("nothing blocked: the veto may use up to three windows", E.learner_window_cap(set(), W) == W[:3], E.learner_window_cap(set(), W))
ok("timing skip holds three: the veto gets none of a fourth", E.learner_window_cap({"lt1h", "1-6h", "6-24h"}, ["24h+"]) == [])
ok("a window the timing skip already shut costs the veto nothing", E.learner_window_cap({"lt1h", "1-6h", "6-24h"}, ["lt1h"]) == ["lt1h"])
ok("the worst window (first) is kept when the cap bites", E.learner_window_cap({"lt1h", "1-6h"}, ["6-24h", "24h+"]) == ["6-24h"])
ok("live passes through the cap untouched", E.learner_window_cap(set(W), ["live"]) == ["live"])

# the real veto: all four windows vetoed by the evidence still leaves one open
E.clv_veto_windows = lambda st, now: set(W)
E.CLV_RUN["ord"] = list(W)
E.timing_skip_windows = lambda st: set()
logs = []
items = [{"id": f"x{i}", "kind": "single", "stake": 5.0, "kick": NOW + h * 3600, "legs": [{"ticker": f"T{i}", "p": 0.5}]}
         for i, h in enumerate([0.5, 3, 12, 40])]
E._tskip_table()
out = E.fa_clv_veto({}, items, [c["id"] for c in items], {}, NOW, lambda *a: logs.append(" ".join(map(str, a))), "dR")
ok("all four windows vetoed: exactly one buy window stays open", len(out) == 1, out)
ok("and the log says why", any("stays open" in line for line in logs), logs)
logs.clear()
E.fa_clv_veto({}, items, [c["id"] for c in items], {}, NOW, lambda *a: logs.append(" ".join(map(str, a))), "dR")
ok("the 'stays open' line is once per window per panel day (a second pass says nothing)", not any("stays open" in line for line in logs), logs)
E.fa_clv_veto({}, items, [c["id"] for c in items], {}, NOW, lambda *a: logs.append(" ".join(map(str, a))), "dR2")
ok("...and speaks again on the next panel day", any("stays open" in line for line in logs), logs)
E.timing_skip_windows = lambda st: {"lt1h", "1-6h", "6-24h"}
E.CLV_RUN["ord"] = ["24h+"]
E.clv_veto_windows = lambda st, now: {"24h+"}
out = E.fa_clv_veto({}, items, [c["id"] for c in items], {}, NOW, lambda *a: None, "dS")
ok("timing skip holding three windows: the veto adds nothing", out == [c["id"] for c in items], out)

# the skip share counts CLV skips too
E.store_x("delete from timing_skips", ())
for i, src in enumerate(["timing", "clv", "clv"]):
    E.store_x("insert into timing_skips(key,ts,day,bucket,kind,stake,pays,tickers,outcome,pnl,src) values (?,?,?,?,?,?,?,?,?,?,?)",
              (f"k{i}", NOW - 60, "d", "lt1h", "single", 5.0, 9.0, "[]", None, None, src))
sh = E.timing_skip_share(NOW)
ok("the skip share counts timing and CLV skips", bool(sh) and sh["skipped"] == 3, sh)

# 2. the thin-data words
words = E._chal_veto_words({"why": "thin", "n": 3, "days": 3})
ok("the thin veto says it is held for thin data, not turned down", "held for thin data" in words and "not turned down" in words, words)

# 4. Undo: an Infinity or NaN saved hold must not raise; the weeks text follows a kept longer hold
KEY = "bar:nba"


def seed(hold):
    try:
        os.remove(E._fa_path())
    except OSError:
        pass
    E._fa_update(lambda s: s.update(on=True, gate="passed", lessons={"vals": {KEY: 0.5}, "since": {}, "holds": {KEY: hold}, "log": [],
        "change": {"rec": "bar", "key": KEY, "from": 0.0, "to": 0.5, "at": NOW - 100, "kind": "step"}}))


for label, hold in (("Infinity", float("inf")), ("NaN", float("nan"))):
    seed(hold)
    try:
        res = E.ap_undo(NOW)
        ok(f"a saved {label} hold does not crash Undo", bool(res) and res[0] is True and "2 weeks" in res[1], res)
        h = E.fa_state()["lessons"]["holds"][KEY]
        ok(f"{label}: the hold is a real, finite 2 weeks", abs(h - (NOW + 14 * DAY)) < 5, h - NOW)
    except Exception as e:
        ok(f"a saved {label} hold does not crash Undo", False, repr(e))
seed(NOW + 28 * DAY)
res = E.ap_undo(NOW)
ok("a 28-day hold is kept and the text says 4 weeks", res[0] is True and "4 weeks" in res[1] and "2 weeks" not in res[1], res)
seed(NOW + 5 * DAY)
res = E.ap_undo(NOW)
ok("a short old hold is lifted to 2 weeks", res[0] is True and "2 weeks" in res[1], res)
seed(NOW + 9999 * DAY)
res = E.ap_undo(NOW)
ok("an absurd saved hold is capped at 4 weeks", res[0] is True and "4 weeks" in res[1], res)

# 6. the switch wording
for k in ("chal_confirm", "sbwin", "clv_veto", "edge_decay"):
    off = (E.AP_SWITCHES.get(k) or {}).get("off", "")
    ok(f"switch {k}: off text says it makes full auto less cautious", "less cautious" in off, off)
fa = open("wtest/spa/fullauto.js").read()
ok("the page's confirm says less cautious and that bankroll, caps and Pause do not change",
   fa.count("makes full auto less cautious") >= 2 and "Pause do not change" in fa)

# 7. the cheer memory keeps no profit figures
ch = open("wtest/spa/cheer.js").read()
ok("cheer.js stores no day or week profit", not re.search(r"\b(dpl|wpl)\s*:", ch) and "delete o.base.dpl" in ch)
