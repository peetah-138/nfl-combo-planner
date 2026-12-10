# CHECK: group=engine
# Graduated knobs (docs/changes/256): the four per-bet, skip-only autopilot bars (combo bar, Smart Buy bar, skip-filter bar, hold win-chance bar)
# may be judged on a small share of bets at their ONE-step-tighter value while the strict gate still decides the saved value. The share starts
# small, rises on pooled evidence, is capped, halves when the newest days disagree, is zero when anything is thin or unreadable, and is bounded by a
# weekly budget. It only ever skips: it never adds, enlarges or loosens, and it never touches Pete's limits. Real _fal_plan -> _fal_apply ->
# fal_filter path with fake loaders; pure helpers; kill switch; source scans; three mutants.
import os, time, tempfile, importlib.util, json, inspect, re
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")


def load(path="wahome/engine.py", name="E"):
    spec = importlib.util.spec_from_file_location(name, path); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    m.store_open(os.path.join(tempfile.mkdtemp(), "h.db")); m.HERE = tempfile.mkdtemp()
    return m


E = load()
ok = lambda n, c, *x: print(("PASS " if c else "FAIL ") + n + ("" if c or not x else "  " + repr(x[0])))
NOW = time.time()
DAY = 86400
KG = E.KG

# ---- pure: the fraction
f0, _ = E.kg_calc(None, 10, 0.1)
ok("no probability = 0", f0 == 0.0)
ok("too few days = 0", E.kg_calc(0.9, KG["min_days"] - 1, 0.1)[0] == 0.0)
ok("probability under the floor = 0", E.kg_calc(KG["p_min"] - 0.01, 20, 0.1)[0] == 0.0)
lo = E.kg_calc(KG["p_min"], KG["min_days"], 0.1)[0]
hi = E.kg_calc(0.999, 500, 0.1)[0]
ok("starts small (about the 5% start)", KG["start"] <= lo < 0.10, lo)
ok("never above the cap", 0.24 < hi <= KG["cap"], hi)
ok("rises with the evidence", E.kg_calc(0.9, 12, 0.1)[0] > E.kg_calc(0.7, 6, 0.1)[0] > 0)
ok("newest days disagree: halved", abs(E.kg_calc(0.9, 12, -0.05)[0] * 2 - E.kg_calc(0.9, 12, 0.05)[0]) < 1e-3 and E.kg_calc(0.9, 12, -0.05)[1] == 1)
ok("garbage in = 0", E.kg_calc(float("nan"), 12, 0.1)[0] == 0.0 and E.kg_calc("x", 12, 0.1) == (0.0, 0))

# ---- pure: the posterior
m1, s1, p1 = E._kg_post([0.1] * 4)
m2, s2, p2 = E._kg_post([0.1] * 16)
ok("more days = more certain", p2 > p1 > 0.5 and s2 < s1)
ok("posterior is shrunk toward zero", 0 < m1 < 0.1)
ok("a pooled prior that agrees helps, one that disagrees hurts", E._kg_post([0.05] * 5, 0.05)[2] > E._kg_post([0.05] * 5, 0.0)[2] > E._kg_post([0.05] * 5, -0.05)[2])
ok("a few identical days can't look certain (spread floor)", E._kg_post([0.1, 0.1, 0.1, 0.1])[1] > 0.04)
ok("losing days give P under a half", E._kg_post([-0.1] * 8)[2] < 0.5)

# ---- pure: nested, stable membership
ids = [f"bet{i}" for i in range(4000)]
in5 = {i for i in ids if E.kg_bucket("bar", "bar:nba", i) < 0.05}
in10 = {i for i in ids if E.kg_bucket("bar", "bar:nba", i) < 0.10}
in25 = {i for i in ids if E.kg_bucket("bar", "bar:nba", i) < 0.25}
ok("slices are nested as the share rises", in5 <= in10 <= in25 and len(in5) < len(in10) < len(in25))
ok("slice sizes track the share", abs(len(in10) / 4000 - 0.10) < 0.025 and abs(len(in25) / 4000 - 0.25) < 0.03, (len(in10), len(in25)))
ok("stable across calls and per setting", E.kg_bucket("bar", "bar:nba", "x1") == E.kg_bucket("bar", "bar:nba", "x1") != E.kg_bucket("sbev", "sbev:nba", "x1"))
ok("no id, no slice", E.kg_bucket("bar", "bar:nba", None) is None and E.kg_bucket("bar", "bar:nba", " ") is None)

# ---- the look: kg_compute on fake rows (tighter bar 0 -> 0.5 skips the bets under 0.5)
E.can_trade = lambda: True
E._fa_update(lambda s: s.update(on=True, gate="passed", bank=250, cap=25, max_open=9, streak=3, day_loss=15, fa_lessons=True))


def rows(spec):
    """spec = [(days_ago, pct, dollars, stake)] -> loader rows."""
    return [{"k": NOW - a * DAY, "pct": pct, "d": d, "s": s} for a, pct, d, s in spec]


def passes(rs, v):
    return [r["pct"] >= v for r in rs]


def look(by, st=None, rec="bar", L=None, passes_=passes):
    st = st or E.fa_state()
    vals, err = E._fal_vals(st)
    return E.kg_compute(st, vals, {rec: (by, passes_)}, L if L is not None else {}, NOW)


# the 0.5-point bar would have skipped bets that lost (d < 0): skipping them gains, so the ds entry is positive
good = rows([(i, 0.2, -1.0, 5.0) for i in range(1, 11)] + [(i, 0.9, 0.5, 5.0) for i in range(1, 11)])
g = look({"bar:nba": good})
e = g["entries"].get("bar:nba")
ok("a clearly good tighter bar gets a live share", e is not None and 0.05 <= e["frac"] <= KG["cap"] and e["to"] == 0.5 and e["from"] == 0.0, g["rows"])
ok("the shadow row has counts and percents, no money field", set(g["rows"][0]) == {"rec", "key", "n", "days", "post", "p", "pool_n", "pool_post", "frac", "back", "left", "cur", "cand", "note"})
bad = rows([(i, 0.2, 1.0, 5.0) for i in range(1, 11)])
ok("a tighter bar that would have skipped winners gets nothing", "bar:nba" not in look({"bar:nba": bad})["entries"])
ok("too few changed bets gets nothing", "bar:nba" not in look({"bar:nba": rows([(1, 0.2, -1.0, 5.0), (2, 0.2, -1.0, 5.0), (3, 0.2, -1.0, 5.0)])})["entries"])
ok("bets all on one day count as one day", "bar:nba" not in look({"bar:nba": rows([(1, 0.2, -1.0, 5.0)] * 12)})["entries"])
ok("a frozen setting gets nothing", "bar:nba" not in look({"bar:nba": good}, L={"frozen": {"bar:nba": True}})["entries"])
ok("a step still being watched gets nothing", "bar:nba" not in look({"bar:nba": good}, L={"last": {"bar": {"key": "bar:nba", "from": 0.0, "to": 0.5, "at": NOW, "judged": False}}})["entries"])
ok("a setting already at its tightest has no tighter neighbour", "bar:nba" not in look({"bar:nba": good}, st=dict(E.fa_state(), lessons={"vals": {"bar:nba": 5.0}}))["entries"])
ok("an unreadable bet drops only that key", look({"bar:nba": rows([(1, 0.2, float("nan"), 5.0)] * 3), "bar:nfl": good})["entries"].keys() <= {"bar:nfl"})
newest_bad = rows([(i, 0.2, -1.0, 5.0) for i in range(4, 14)] + [(i, 0.9, 0.5, 5.0) for i in range(1, 14)] + [(1, 0.2, 1.0, 5.0), (2, 0.2, 1.0, 5.0), (3, 0.2, 1.0, 5.0)])
gb = look({"bar:nba": newest_bad})
ok("the newest days disagreeing halves the share", gb["rows"][0]["back"] == 1 or "bar:nba" not in gb["entries"], gb["rows"])
# pooled prior across leagues: a thin league with agreeing neighbours scores higher than the same league alone
thin = rows([(i, 0.2, -0.3, 5.0) for i in range(1, 7)])
alone = look({"bar:nba": thin})["rows"][0]["p"]
pooled = [r for r in look({"bar:nba": thin, "bar:nfl": good, "bar:mlb": good})["rows"] if r["key"] == "bar:nba"][0]["p"]
ok("pooling across leagues lifts a thin league", pooled is not None and alone is not None and pooled > alone, (alone, pooled))
# a hold after Pete's undo or an evidence revert: the same wait the strict gate keeps
gh_ = look({"bar:nba": good}, L={"holds": {"bar:nba": NOW + DAY}})
ok("held after an undo or a revert (14 or 28 days): no entry, noted", "bar:nba" not in gh_["entries"] and gh_["rows"][0]["note"].startswith("held"), gh_["rows"][0])
ok("a hold that has ended no longer blocks", "bar:nba" in look({"bar:nba": good}, L={"holds": {"bar:nba": NOW - 1}})["entries"])
ok("a damaged hold record blocks (fail closed)", "bar:nba" not in look({"bar:nba": good}, L={"holds": {"bar:nba": "x"}})["entries"])
Lh = {"vals": {}, "holds": {"bar:nba": NOW + DAY}}
E._kg_save(Lh, {"live": True, "entries": {"bar:nba": {"from": 0.0, "to": 0.5, "frac": 0.1, "at": 1, "left": 5, "tleft": 5}}}, {}, NOW)
ok("save drops an entry for a held key", Lh["grad"] == {})
# the switch
E._fa_update(lambda s: s.update(knob_grad=False))
goff = look({"bar:nba": good})
ok("switch off: shadow rows still written, nothing live", goff["live"] is False and goff["entries"] == {} and goff["rows"][0]["note"].startswith("shadow"))
E._fa_update(lambda s: s.pop("knob_grad", None))
ok("switch back on (missing = on)", E._kg_on(E.fa_state()) is True and look({"bar:nba": good})["entries"])
# budget
E.kg_record({"rows": [], "entries": {}, "live": False}, NOW)      # makes the tables
for i in range(12):
    E.store_x("insert into knob_grad_act values(?,?,?,?,?,?,?)", (NOW - 3600, "d", "bar", "bar:nba", f"old{i}", 0.0, 0.5))
gused = look({"bar:nba": good})
ok("a key's weekly budget used up (from the saved act rows; a look always runs before the first buy pass after a restart, so a restart can't reset it): no entry", "bar:nba" not in gused["entries"] and "budget" in gused["rows"][0]["note"], gused["rows"][0])
E.store_x("delete from knob_grad_act")
for i in range(40):
    E.store_x("insert into knob_grad_act values(?,?,?,?,?,?,?)", (NOW - 3600, "d", "sbev", "sbev:other", f"o{i}", 0, 1))
gtot = look({"bar:nba": good})
ok("the week's total budget used up by other keys: no entry", "bar:nba" not in gtot["entries"] and "budget" in gtot["rows"][0]["note"], gtot["rows"][0])
E.store_x("insert into knob_grad_act values(?,?,?,?,?,?,?)", (NOW - 9 * DAY, "d", "bar", "bar:nba", "ancient", 0.0, 0.5))
E.store_x("delete from knob_grad_act where key='sbev:other'")
ok("acts older than a week don't count", "bar:nba" in look({"bar:nba": good})["entries"])
E.store_x("delete from knob_grad_act")

# ---- end to end: _fal_plan -> _fal_apply -> saved file -> fal_filter
real_load = E.AP_REG["bar"]["load"]
E.AP_REG["bar"]["load"] = lambda rec, now: ({"bar:nba": good}, passes)
st = E.fa_state()
plan = E._fal_plan(st, NOW)
ok("the real look produced an entry", "bar:nba" in plan["grad"]["entries"] and plan["grad"]["live"], plan["grad"]["rows"][:1])
ok("and no bar step (too few bets for the strict gate)", not [a for a in plan["actions"] if a["do"] == "step"])
E._fa_update(lambda s: E._fal_apply(s, plan, NOW))
saved = json.load(open(E._fa_path()))
ent = saved["lessons"].get("grad", {}).get("bar:nba")
ok("saved under lessons.grad", ent is not None and ent["from"] == 0.0 and ent["to"] == 0.5 and ent["frac"] == plan["grad"]["entries"]["bar:nba"]["frac"], ent)
ok("saved value of the bar did not move", "bar:nba" not in saved["lessons"].get("vals", {}))
ok("saved entry holds counts and percents only", not any("$" in str(v) for v in ent.values()))

E.combo_cutoff = lambda code, n, legs=None: 0.0


def item(i, pct=0.001, stake=5.0):
    return {"id": f"c{i}", "kind": "combo", "code": "x", "pct": pct, "stake": stake, "legs": [{"ticker": "KXNBAGAME-AAA", "event": "e"}, {"ticker": "KXNBAGAME-BBB", "event": "e"}]}


E.bet_key = lambda tks: "nba"
items = [item(i, pct=(0.001 if i % 2 else 0.9)) for i in range(600)]          # the bar is in points (0.5 points = +0.005): half fall under the tighter bar, all pass the saved 0.0 bar
st = E.fa_state()
ents = E.kg_entries(st, NOW)
ok("the buy path reads one fresh entry", set(ents) == {("bar", "nba")} and ents[("bar", "nba")]["to"] == 0.5)
kept, held = E.fal_filter(items, st, NOW, act=False)
lowers = [c for c in items if c["pct"] < 0.005]
ok("a preview skips only bets under the tighter bar and keeps order", [c["id"] for c in kept] == [c["id"] for c in kept if c in items] and all(c["pct"] < 0.005 for c in held) and len(held) + len(kept) == len(items))
frac = ents[("bar", "nba")]["frac"]
ok("the preview stops at the key budget like the real pass", len(held) <= ents[("bar", "nba")]["left"], len(held))
ok("the skipped share of the low bets tracks the fraction (budget aside)", abs(len(held) / len(lowers) - frac) < 0.07 or len(held) == ents[("bar", "nba")]["left"], (len(held), len(lowers), frac))
ok("bets at or over the tighter bar are never touched", all(c in kept for c in items if c["pct"] >= 0.005))
ok("stakes are the very same objects (never resized, never added)", all(any(c is k for k in items) for c in kept) and all(c["stake"] == 5.0 for c in kept))
nacts = lambda: (E.store_rows("select count(*) c from knob_grad_act") or [{"c": 0}])[0]["c"]
ok("a preview writes no act rows and uses no budget", nacts() == 0 and E.KG_RUN["total"] == 0)
kept2, held2 = E.fal_filter(items, st, NOW)
ok("on a fresh count the real pass decides exactly the preview's bets", [c["id"] for c in held2] == [c["id"] for c in held] and len(held2) == min(len(lowers), ents[("bar", "nba")]["left"]))
ok("act rows: one per bet decided differently", nacts() == len(held2) == E.KG_RUN["total"], (nacts(), len(held2)))
kept3, held3 = E.fal_filter(items, st, NOW)
ok("the same bets on the next pass are decided the same, counted once", [c["id"] for c in held3] == [c["id"] for c in held2] and nacts() == len(held2))
hits = set()
kept5, held5 = E.fal_filter(items, st, NOW, hits=hits)
ok("fal_filter reports the ids only the graduated share left out (so the skip record can say so)", hits == {c["id"] for c in held5} and len(hits) == len(held2) > 0, (len(hits), len(held2)))
hp = set()
E.fal_filter(items, st, NOW, act=False, hits=hp)
ok("a preview reports them too and still counts nothing", hp == hits and nacts() == len(held2))
ok("the skip record names a graduated skip distinctly", '"graduated tightening" if c.get("id") in gh else "autopilot filter' in inspect.getsource(E._fa_candidates))
gs = E._aps_gradskip(E.fa_state(), NOW)
ok("status line counts this week's graduated skips, words and a count only", gs["n"] == nacts() > 0 and gs["text"] == f"Graduated tightening left out {gs['n']} bets this week." and "$" not in gs["text"], gs)
_dup = E.store_rows("select * from knob_grad_act limit 1")[0]
E.store_x("insert into knob_grad_act values(?,?,?,?,?,?,?)", (_dup["at"], _dup["day"], _dup["rec"], "other_setting", _dup["cid"], _dup["frm"], _dup["tov"]))
ok("a bet skipped under two settings is counted once", nacts() == len(held2) + 1 and E._aps_gradskip(E.fa_state(), NOW)["n"] == len(held2))
E.store_x("delete from knob_grad_act where key=?", ("other_setting",))
ok("the status line is in the engine's status view and the card", "gradskip" in inspect.getsource(E.ap_status_view) and "gradskip" in open("wtest/spa/fullauto.js").read())
E._fa_update(lambda s: s.update(knob_grad=False))
ok("the status line is hidden when the switch is off", E._aps_gradskip(E.fa_state(), NOW) == {"n": 0, "text": ""})
E._fa_update(lambda s: s.pop("knob_grad", None))
ok("the status line is hidden with nothing skipped this week", E._aps_gradskip(E.fa_state(), NOW + 30 * DAY) == {"n": 0, "text": ""})
# the budget: entry with left = 3
small = dict(saved)
E._fa_update(lambda s: s["lessons"]["grad"]["bar:nba"].update(left=3, at=int(NOW) + 1))
st2 = E.fa_state()
E.KG_RUN.update(stamp=None, used={}, total=0, seen=set(), wrote=set())
k4, h4 = E.fal_filter(items, E.fa_state(), NOW + 2)
ok("the weekly budget caps the bets decided differently", len(h4) == 3, len(h4))
# stale / moved / frozen / off / quiet-off
E._fa_update(lambda s: s["lessons"]["grad"]["bar:nba"].update(left=50, at=int(NOW) - 13 * 3600))
ok("a stale entry is ignored", E.kg_entries(E.fa_state(), NOW) == {})
E._fa_update(lambda s: s["lessons"]["grad"]["bar:nba"].update(at=int(NOW)))
E._fa_update(lambda s: s["lessons"]["vals"].update({"bar:nba": 1.0}))
ok("a bar that moved since the look drops the entry", E.kg_entries(E.fa_state(), NOW) == {})
E._fa_update(lambda s: s["lessons"]["vals"].pop("bar:nba"))
ok("restored value: entry valid again", ("bar", "nba") in E.kg_entries(E.fa_state(), NOW))
E._fa_update(lambda s: s["lessons"].setdefault("frozen", {}).update({"bar:nba": True}))
ok("a frozen setting is ignored", E.kg_entries(E.fa_state(), NOW) == {})
E._fa_update(lambda s: s["lessons"]["frozen"].pop("bar:nba"))
E._fa_update(lambda s: s["lessons"].setdefault("holds", {}).update({"bar:nba": NOW + DAY}))
ok("a held setting is ignored on the buy path", E.kg_entries(E.fa_state(), NOW) == {})
E._fa_update(lambda s: s["lessons"]["holds"].pop("bar:nba"))
E._fa_update(lambda s: s.update(knob_grad=False))
base = E.fal_filter(items, E.fa_state(), NOW)
ok("switch off: nothing is decided differently, the lists are identical to the saved-values result", base[1] == [] and base[0] == items)
E._fa_update(lambda s: s.pop("knob_grad", None))
E._fa_update(lambda s: s.update(fa_lessons=False))
ok("autopilot off: ignored", E.kg_entries(E.fa_state(), NOW) == {})
E._fa_update(lambda s: s.update(fa_lessons=True))
E._fa_update(lambda s: s["lessons"]["grad"]["bar:nba"].update(frac=0.9))
ok("an entry above the cap is ignored", E.kg_entries(E.fa_state(), NOW) == {})
E._fa_update(lambda s: s["lessons"]["grad"]["bar:nba"].update(frac=0.1, to=-0.5))
ok("an entry whose value isn't tighter is ignored (it can never loosen)", E.kg_entries(E.fa_state(), NOW) == {})
E._fa_update(lambda s: s["lessons"]["grad"]["bar:nba"].update(to=0.5))
E._fa_update(lambda s: s["lessons"]["grad"]["bar:nba"].update(to=99.0))
ok("an entry outside the bounds is ignored", E.kg_entries(E.fa_state(), NOW) == {})
E._fa_update(lambda s: s.update(lessons="junk"))
ok("a damaged lessons block is ignored, never raises", E.kg_entries(E.fa_state(), NOW) == {})
E._fa_update(lambda s: s.update(lessons={}))
E.AP_REG["bar"]["load"] = real_load

# a step that moves the value drops the entry on save
L = {"vals": {"bar:nba": 0.5}}
E._kg_save(L, {"live": True, "entries": {"bar:nba": {"from": 0.0, "to": 0.5, "frac": 0.1, "at": 1, "left": 5, "tleft": 5}}}, {}, NOW)
ok("save drops an entry for a value that has moved", L["grad"] == {})
L = {"vals": {}}
E._kg_save(L, {"live": False, "entries": {"bar:nba": {"from": 0.0}}}, {}, NOW)
ok("save keeps nothing when the switch is off", L["grad"] == {})

# ---- shadow rows
E.kg_record(plan["grad"], NOW)
r = E.store_rows("select * from knob_grad")
ok("shadow rows saved, one per setting and key per day", len(r) == 1 and r[0]["rec"] == "bar" and r[0]["key"] == "bar:nba" and r[0]["live"] == 1, r)
E.kg_record(plan["grad"], NOW + 60)
ok("a second look the same day replaces, never piles up", len(E.store_rows("select * from knob_grad")) == 1)
ok("no dollar columns in either table", not [c for t in ("knob_grad", "knob_grad_act") for c in [x["name"] for x in E.store_rows(f"pragma table_info({t})")] if re.search(r"usd|dollar|net|pnl|stake", c)])

# ---- scope and safety scans
src = inspect.getsource(E)
ok("only the four per-bet bars are graduated", KG["recs"] == ("bar", "sbev", "skipfilter", "sbwin"))
ok("the global and running-total records stay on the strict gate", not set(KG["recs"]) & {"game", "open", "share", "stake", "capuse", "pbudget", "ride", "timing", "excl"})
for fn in (E.kg_entries, E._kg_flip, E._kg_take, E._kg_rule_ok, E.kg_bucket):
    s = inspect.getsource(fn)
    ok(f"{fn.__name__}: no database read on the buy path", not re.search(r"store_rows|store_x|execute\(|open\(", s))
ok("the explore value only ever comes from kg_entries (validated tighter, in bounds)", len(re.findall(r"(?<!def )kg_entries\(", src)) == 1 and "kg_entries(st, now)" in inspect.getsource(E.fal_filter))
ok("kg_compute is called from the look only", src.count("kg_compute(st, vals, kg_in, L, now)") == 1 and "kg_compute(" not in inspect.getsource(E.fal_filter))
ok("the weekly exit-knob stepper is not graduated here", not re.search(r"kg_|knob_grad", inspect.getsource(E.knob_tune)))
ok("nothing graduated touches the limits", not re.search(r'\["(bank|cap|max_open|streak|day_loss|paused)"\]|trading_paused|fa_set\(', inspect.getsource(E.kg_compute) + inspect.getsource(E._kg_flip) + inspect.getsource(E._kg_save)))
ok("fal_filter still only removes items (kept + held = items)", len(kept2) + len(held2) == len(items))

# ---- payoff-scaled spread floor, and the skipped-win-and-loss requirement (post-182 review)
ok("floor: even money keeps the plain floor", E._kg_floor(1.0) == KG["sd_floor"] and E._kg_floor(None) == KG["sd_floor"] and E._kg_floor(float("nan")) == KG["sd_floor"] and E._kg_floor(-3) == KG["sd_floor"])
ok("floor: rises with the payoff (about 1 / price) and is bounded", E._kg_floor(4.0) > E._kg_floor(2.0) > KG["sd_floor"] and abs(E._kg_floor(4.0) - 0.5) < 1e-9 and E._kg_floor(50.0) == KG["sd_floor_max"])
ok("a wider floor makes the same days less certain", E._kg_post([0.5] * 6, 0.0, 0.5)[2] < E._kg_post([0.5] * 6)[2] and E._kg_post([0.5] * 6, 0.0, 0.1) == E._kg_post([0.5] * 6))
E.store_x("delete from knob_grad_act")
# longshot days: every skipped bet lost, 4 straight days, then many days
longshot = lambda nd: rows([(i, 0.2, -5.0, 5.0) for i in range(1, nd + 1)] * 2 + [(i, 0.9, 20.0, 5.0) for i in range(1, nd + 1)])
for nd in (4, 14):
    gl = look({"bar:nba": longshot(nd)})
    fr = gl["entries"].get("bar:nba", {}).get("frac", 0.0)
    ok(f"{nd} straight losing longshot days: the share never goes above the 5% start", fr <= KG["start"] + 1e-9 and gl["rows"][0]["frac"] <= KG["start"] + 1e-9, gl["rows"])
ok("... and the shadow row says why", "start share only" in look({"bar:nba": longshot(14)})["rows"][0]["note"])
# the same record with one skipped bet that won: both observed, the share may grow past the start
mixed = longshot(14) + rows([(3, 0.2, 5.0, 5.0)])
gm = look({"bar:nba": mixed})
ok("once a skipped bet has won as well as lost, the share can rise above the start", gm["entries"].get("bar:nba", {}).get("frac", 0.0) > KG["start"], gm["rows"])
ok("... never above the cap", gm["entries"].get("bar:nba", {}).get("frac", 0.0) <= KG["cap"])
# store failure: tables are not marked ready
_sx = E.store_x
E.KG_RUN["tables"] = False
E.store_x = lambda *a, **k: None
E._kg_tables()
failed_flag = E.KG_RUN["tables"]
E.store_x = _sx
E._kg_tables()
ok("_kg_tables does not mark the tables ready when a create failed, and does when they worked", failed_flag is False and E.KG_RUN["tables"] is True)

# ---- post-183 follow-ups: a bet with no id never lands in `hits`; one skip record a day when both filters left the same bet out
noid = [dict(item(i, pct=0.001), id=(None if i % 2 else "")) for i in range(300)]
hn = set()
_flip = E._kg_flip
E._kg_flip = lambda *a, **k: (("bar", {"key": "bar:nba"}), None, False)      # every bet is a graduated hit
try:
    kn, hd = E.fal_filter(noid + [item(7001)], st, NOW, act=False, hits=hn)
finally:
    E._kg_flip = _flip
ok("hits never holds a missing or empty id", None not in hn and "" not in hn, hn)
ok("(same call) every bet was left out, and a bet with an id is still reported", len(hd) == 301 and hn == {"c7001"}, hn)
ok("the hits guard is in the source", 'c.get("id") not in (None, "")' in inspect.getsource(E.fal_filter))
_c = item(9001)
E.store_x("delete from skip_learn")
E.SKIPL["seen"].clear()
E._skipl_bet(_c, NOW, "graduated tightening", {"league": "nba"}, now=NOW)
E._skipl_bet(_c, NOW, "autopilot filter (bar / smart buy level / skip-filter level / hold win-chance bar / game limit)", {"league": "nba"}, now=NOW)
_r = E.store_rows("select * from skip_learn where src='fa_filter'")
ok("a bet left out by the graduated share AND the regular filter the same day is logged once, first reason stands", len(_r) == 1 and _r[0]["why"] == "graduated tightening", _r)
E.SKIPL["seen"].clear()
E._skipl_bet(_c, NOW, "something else entirely", {}, now=NOW)
ok("a different kind of skip for that bet is still its own record", len(E.store_rows("select * from skip_learn where src='fa_filter'")) == 2)

# ---- mutants: each breaks one guard; the guard's check must then fail
SRC = open("wahome/engine.py").read()


def mutant(old, new, check):
    assert SRC.count(old) == 1, old
    p = os.path.join(tempfile.mkdtemp(), "m.py"); open(p, "w").write(SRC.replace(old, new))
    M = load(p, "M" + str(abs(hash(old)) % 10 ** 6))
    try:
        return check(M)
    except Exception:
        return True


def members_check(M):
    M.KG_RUN.update(stamp=None, used={}, total=0, seen=set(), wrote=set())
    e = {"key": "bar:nba", "rec": "bar", "frac": 0.05, "from": 0.0, "to": 0.5, "at": 1.0, "left": 10 ** 6, "tleft": 10 ** 6}
    M.combo_cutoff = lambda code, n, legs=None: 0.0
    its = [item(i) for i in range(1000)]
    n = sum(1 for c in its if M._kg_flip({("bar", "nba"): e}, "nba", c, NOW, None, False, False)[0])
    return n > 120          # a 5% slice flipping this many means everyone is in
ok("control: the unmutated engine passes the slice check", members_check(E) is False)
ok("mutant: everyone in the slice is caught", mutant('if b is None or b >= e["frac"]:', 'if b is None:', members_check))


def budget_check(M):
    e = {"key": "bar:nba", "rec": "bar", "frac": 0.25, "from": 0.0, "to": 0.5, "at": 2.0, "left": 3, "tleft": 100}
    return sum(1 for i in range(50) if M._kg_take(e, f"z{i}")) > 3
ok("control: the unmutated engine passes the budget check", budget_check(E) is False)
ok("mutant: no budget is caught", mutant('if used >= e["left"] or total >= e["tleft"] or seen >= KG["seen_max"]:', 'if False:', budget_check))


def loosen_check(M):
    M._fa_update(lambda s: s.update(on=True, fa_lessons=True, lessons={"vals": {"bar:nba": 1.0}, "grad": {"bar:nba": {"frac": 0.1, "from": 1.0, "to": 0.5, "at": int(NOW)}}}))
    return ("bar", "nba") in M.kg_entries(M.fa_state(), NOW)
ok("control: the unmutated engine passes the loosen check", loosen_check(E) is False)
ok("mutant: an explore value that loosens is caught", mutant(' or (b - a) * AP_REG[rec]["sign"] <= 1e-9:', ':', loosen_check))


def held_check(M):
    M._fa_update(lambda s: s.update(on=True, fa_lessons=True, lessons={"vals": {}, "holds": {"bar:nba": NOW + DAY}, "grad": {"bar:nba": {"frac": 0.1, "from": 0.0, "to": 0.5, "at": int(NOW)}}}))
    return ("bar", "nba") in M.kg_entries(M.fa_state(), NOW)
ok("control: the unmutated engine ignores a held setting", held_check(E) is False)
ok("mutant: a held setting still graduating is caught", mutant('or _ap_frozen(L, key) or _ap_held(L, key, now):\n                    continue\n                fr, a, b, at', 'or _ap_frozen(L, key):\n                    continue\n                fr, a, b, at', held_check))


def look_hold_check(M):
    st = M.fa_state(); vals, _ = M._fal_vals(st)
    g = M.kg_compute(st, vals, {"bar": ({"bar:nba": good}, passes)}, {"holds": {"bar:nba": NOW + DAY}}, NOW)
    return "bar:nba" in g["entries"]
ok("control: the unmutated look honours a hold", look_hold_check(E) is False)
ok("mutant: a look that ignores a hold is caught", mutant('if _ap_held(L, key, now):                    # (the strict gate only', 'if False:                    # (the strict gate only', look_hold_check))

# a look that fails clears the saved shares at once (the old rule decides), not after the 12 hour life
E._fa_update(lambda s: s.update(on=True, fa_lessons=True, lessons={"vals": {}, "grad": {"bar:nba": {"frac": 0.1, "from": 0.0, "to": 0.5, "at": int(NOW), "left": 5, "tleft": 5}}}))
ok("setup: an entry is live", ("bar", "nba") in E.kg_entries(E.fa_state(), NOW))
_real_plan = E._fal_plan
E._fal_plan = lambda st, now: (_ for _ in ()).throw(RuntimeError("boom"))
E.FAL_RUN["at"] = 0
E.fal_tick(E.fa_state(), NOW, log=lambda *a: None)
E._fal_plan = _real_plan
ok("a failed look leaves no live share", E.kg_entries(E.fa_state(), NOW) == {} and not E.fa_state()["lessons"].get("grad"))


# a failed look must not repair-and-save a damaged saved file (rule #665): a damaged caution record stays as it is, and the share still stops at once
def damaged_clear_check(M):
    M._fa_update(lambda s: s.update(on=True, fa_lessons=True, lessons={"vals": {}, "grad": {"bar:nba": {"frac": 0.1, "from": 0.0, "to": 0.5, "at": int(NOW), "left": 5, "tleft": 5}}}))
    raw = json.load(open(M._fa_path())); raw["caution"] = "junk"; json.dump(raw, open(M._fa_path(), "w"))
    st = M.fa_state()                                   # (read before the failure, as the tick's caller does)
    M.KG_RUN["failed"] = 0.0
    real = M._fal_plan
    M._fal_plan = lambda st_, now: (_ for _ in ()).throw(RuntimeError("boom"))
    M.FAL_RUN["at"] = 0
    try:
        M.fal_tick(st, NOW, log=lambda *a: None)
    finally:
        M._fal_plan = real
    after = json.load(open(M._fa_path()))
    return after.get("caution") != "junk"               # True = the damaged record was overwritten (bad)
ok("control: a failed look leaves a damaged caution record alone", damaged_clear_check(E) is False)
ok("a failed look stops the share at once even when the file can't be written", E.kg_entries(E.fa_state(), NOW) == {})
ok("mutant: a failed-look clear that repairs the file is caught", mutant('''                    raw, _why = _ap_raw_fa()                 # #665: a damaged saved file (e.g. the caution record) is never repaired-and-saved by this
                    if raw is None:
                        raise _ApRefuse("unreadable")        # nothing written; the memory flag above already stops the shares
''', '', damaged_clear_check))
E.KG_RUN["failed"] = 0.0


def wrote_check(M):
    M._fa_update(lambda s: s.update(on=True, fa_lessons=True))
    e = {"key": "bar:nba", "rec": "bar", "frac": 0.1, "from": 0.0, "to": 0.5, "at": 7.0, "left": 5, "tleft": 5}
    M.KG_RUN.update(stamp=None, used={}, total=0, seen=set(), wrote=set())
    real = M.store_x
    M.store_x = lambda *a, **k: None                    # a write that fails
    try:
        M._kg_act_row("bar", e, {"id": "w1"}, NOW)
    finally:
        M.store_x = real
    return ("bar:nba", "w1") in M.KG_RUN["wrote"]       # True = marked written though it was not (bad)
ok("control: a failed act-row write is not marked written", wrote_check(E) is False)
ok("mutant: marking written without a saved row is caught", mutant('if done is not None and len(KG_RUN["wrote"])', 'if len(KG_RUN["wrote"])', wrote_check))
