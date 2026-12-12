# CHECK: group=engine
"""Live scenes (watcher/spa/scenes.js) pure logic under node: the power-play model (a timer only when the server gave one, never
negative, none after it ran out), the goal-horn rule (only a real increase between two looks), the scoring-run model (one-sided
stretches only), the clutch-time rule, and the rendered shapes of the rink and the court. Display only."""
import os, json, subprocess
HERE = os.path.abspath("wtest")
ok = lambda n, c, info=None: print(("PASS " if c else "FAIL ") + n + ("" if c or info is None else f"  ({info})"))
JS = os.path.join(HERE, "spa", "scenes.js")
prog = r"""
const S=require(process.argv[1]),o={};
const base={sport:'nhl',home:'SJ',away:'LA',goals:2};
o.left=[S.ppLeft(570,600),S.ppLeft(570,570),S.ppLeft(570,500),S.ppLeft(null,500),S.ppLeft(570,null)];
o.m1=S.hockeyModel({...base,pp:{side:'away',abbr:'LA',men:'5v4',ends_at:570}},600);
o.m2=S.hockeyModel({...base,pp:{side:'home',abbr:'SJ',men:null,ends_at:570}},600);
o.m3=S.hockeyModel({...base,pp:{side:'sideways',men:'5v4'}},600);
o.m4=S.hockeyModel({...base,pp:null},600);
o.m5=S.hockeyModel({sport:'nba'},600);o.m6=S.hockeyModel(null,1);
o.m7=S.hockeyModel({...base,pp:{side:'away',men:'6v3',ends_at:570}},600);
o.horn=[S.goalHorn(null,{goals:3}),S.goalHorn(2,{goals:3}),S.goalHorn(3,{goals:3}),S.goalHorn(3,{goals:2}),S.goalHorn(0,{goals:9}),S.goalHorn(2,{}),S.goalHorn(2,null)];
const P=(...a)=>a.map(([me,opp])=>({me,opp}));
o.run=[S.runModel(P([0,0],[3,0],[8,0])),S.runModel(P([0,0],[3,0],[3,2],[8,2])),S.runModel(P([0,0],[3,0],[3,2],[3,6],[3,9])),S.runModel(P([5,5],[5,5])),S.runModel([]),S.runModel(P([0,0],[3,0],[3,2],[8,4])),S.runModel(P([4,4],[3,4]))];
o.clu=[S.clutchModel('nba','Q4 4:59',100,97),S.clutchModel('nba','Q4 5:01',100,97),S.clutchModel('nba','Q4 2:00',100,94),S.clutchModel('nba','OT 3:00',100,100),S.clutchModel('nba','Q3 2:00',100,100),S.clutchModel('nba','Half',1,1),S.clutchModel('ncaamb','H2 4:00',60,58),S.clutchModel('nhl','P3 1:00',1,1),S.clutchModel('nba','Q4 1:00',null,3)].map(x=>x.on);
const hk=S.hockeyHtml({...base,pp:{side:'away',abbr:'LA',men:'5v3',ends_at:570}},600);
o.hk=[/scn-hk/.test(hk),/5v3/.test(hk),/data-ppend="570"/.test(hk),/0:30/.test(hk),/class="scn-tm adv">LA/.test(hk)];
o.hkNone=S.hockeyHtml(null,1);
const bb=S.basketHtml({story:{plays:P([91,97],[94,97],[100,97])}},{sport:'nba',sc:{abbr:'CHA',opp_abbr:'NY',me:100,opp:97,detail:'Q4 2:00'}});
o.bb=[/clutch/.test(bb),/9-0 run/.test(bb),/scn-court/.test(bb)];
o.bbNo=[S.basketHtml({story:{}},{sport:'nfl',sc:{}}),S.basketHtml({},{sport:'nba'})];
console.log(JSON.stringify(o));
"""
r = subprocess.run(["node", "-e", prog, JS], capture_output=True, text=True)
try:
    o = json.loads(r.stdout.strip().splitlines()[-1])
except Exception:
    ok("scenes.js runs under node", False, (r.stdout + r.stderr)[-400:]); raise SystemExit
ok("penalty seconds left: positive only, none at or after expiry, none without both numbers", o["left"] == [30, None, None, None, None], o["left"])
ok("power play with a timer from the server", o["m1"]["pp"]["men"] == "5v4" and o["m1"]["pp"]["left"] == 30 and o["m1"]["attack"] == "home", o["m1"])
ok("power play without a man count carries no timer", o["m2"]["pp"]["men"] is None and o["m2"]["pp"]["left"] is None, o["m2"])
ok("an unknown side or man count is dropped", o["m3"]["pp"] is None and o["m7"]["pp"]["men"] is None)
ok("no power play, other sports and null give no hockey model", o["m4"]["pp"] is None and o["m5"] is None and o["m6"] is None)
ok("goal horn only on a real increase between two looks", o["horn"] == [False, True, False, False, False, False, False], o["horn"])
r_ = o["run"]
ok("a clean unanswered stretch is a run", r_[0]["show"] and r_[0]["side"] == "me" and r_[0]["pts"] == 8, r_[0])
ok("a run is broken when the other side scores", (not r_[1]["show"]) and r_[2]["side"] == "opp" and r_[2]["pts"] == 9 and r_[2]["show"], r_[1:3])
ok("no change, no data, a both-scored change and a score correction are not runs", not r_[3]["show"] and not r_[4]["show"] and not r_[5]["show"] and not r_[6]["show"], r_[3:])
ok("clutch time: last five minutes, within five, last period or overtime only",
   o["clu"] == [True, False, False, True, False, False, True, False, False], o["clu"])
ok("rink html carries the badge, men label, the timer value and the highlighted team", all(o["hk"]), o["hk"])
ok("no rink without a scene", o["hkNone"] == "")
ok("court html shows the clutch glow and the run", all(o["bb"]), o["bb"])
ok("no court for other sports or a missing score row", o["bbNo"] == ["", ""], o["bbNo"])
