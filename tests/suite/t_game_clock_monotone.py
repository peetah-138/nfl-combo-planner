# CHECK: group=engine
"""Game clock on the game sheet (watcher/spa/game.js clkNote/clkVal; display only, issue #1216): inside a period the shown time
never goes up, it ticks only while the polls show the clock moving and never more than 10 s past the last poll, a stopped
clock (timeout, free throws, dead ball) holds, a poll behind our tick holds instead of snapping back, and a new period or a
real rewind resets. Also checks that the clock helpers are not used by any engine or watcher decision path."""
import os, json, subprocess
HERE = os.path.abspath("wtest")
ok = lambda n, c, info=None: print(("PASS " if c else "FAIL ") + n + ("" if c or info is None else f"  ({info})"))
JS = os.path.join(HERE, "spa", "game.js")
prog = r"""
const fs=require('fs'),src=fs.readFileSync(process.argv[1],'utf8');
const a=src.indexOf('const CLK_SPORTS'),b=src.indexOf('function clkTick');
let NOW=0;const D={now:()=>NOW};
const mk=new Function('S','Date',src.slice(a,b)+';return {clkNote,clkVal};');
function sim(steps,sport){const S={};const f=mk(S,D);const out=[];
 for(const [t,det] of steps){NOW=t*1000;if(det!==null)f.clkNote('g',{state:'live',sport:sport||'nba',sc:{detail:det}});
  const c=S.clk.g;out.push(c?f.clkVal(c,NOW):null);}
 return out;}
const mono=(xs,lab)=>{for(let i=1;i<xs.length;i++)if(xs[i]>xs[i-1])return false;return true;};
const o={};
// running clock: polls every 5 s, ticks between (look every second)
{const st=[];let v=300;for(let t=0;t<=60;t++){if(t%5===0)v=300-t;st.push([t,t%5===0?'Q2 '+Math.floor(v/60)+':'+String(v%60).padStart(2,'0'):null]);}
 const x=sim(st);o.run_mono=mono(x);o.run_end=x[60];o.run_mid=x[7];}
// stopped clock: same value polled for 90 s (timeout), looked at each second
{const st=[[0,'Q2 5:00'],[5,'Q2 4:55']];for(let t=6;t<=95;t++)st.push([t,t%5===0?'Q2 4:55':null]);
 const x=sim(st);o.stop_mono=mono(x);o.stop_min=Math.min(...x);o.stop_last=x[x.length-1];}
// free throws: running, then 3 polls the same value, then running again
{const x=sim([[0,'Q4 2:00'],[5,'Q4 1:55'],[10,'Q4 1:50'],[15,'Q4 1:50'],[20,'Q4 1:50'],[40,'Q4 1:50'],[45,'Q4 1:46'],[50,'Q4 1:41']]);
 o.ft=x;o.ft_mono=mono(x);}
// poll late: no polls for 30 s while running, then a poll equal to where we stopped ticking, then one a bit higher than our tick
{const x=sim([[0,'Q1 9:00'],[5,'Q1 8:55'],[6,null],[20,null],[34,null],[35,'Q1 8:48'],[40,'Q1 8:44']]);o.late=x;o.late_mono=mono(x);o.late_floor=x[4]>=8*60+55-10;}
// source behind our tick: srv a little ABOVE what we show -> hold, never up
{const x=sim([[0,'Q3 6:00'],[3,'Q3 5:57'],[8,null],[9,'Q3 5:56'],[10,'Q3 5:56']]);o.behind=x;o.behind_mono=mono(x);}
// new period resets upward; label change in OT; real rewind (>5 s) accepted
{const x=sim([[0,'Q1 0:03'],[3,'Q1 0:00'],[4,'Q2 12:00'],[9,'Q2 11:55']]);o.newp=x;}
{const x=sim([[0,'Q2 8:00'],[5,'Q2 7:55'],[10,'Q2 8:30']]);o.rewind=x;}
{const x=sim([[0,'Q2 8:00'],[5,'Q2 7:55'],[10,'Q2 7:58']]);o.smallup=x;}
{const x=sim([[0,'Q2 8:00'],[5,'Q2 7:55'],[10,null],[11,null],[12,'Q2 7:52'],[13,null],[14,null]]);o.ahead=x;o.ahead_mono=mono(x);}
{const x=sim([[0,'Q2 8:00'],[5,'Q2 7:55'],[10,'Q2 7:58'],[11,null],[14,null],[17,null]]);o.wob=x;}
{const S={};const f=mk(S,D);o.direct=f.clkVal({lab:'Q1',srv:300,secs:300,recv:0,run:false,shown:290},0);}
// never negative; hockey too; non-live and non-clock sports drop the entry
{const x=sim([[0,'P3 0:02'],[3,'P3 0:01'],[40,null]],'nhl');o.nhl=x;o.nhl_nonneg=x.every(v=>v>=0);}
{const S={};const f=mk(S,D);f.clkNote('g',{state:'live',sport:'nfl',sc:{detail:'Q4 2:00'}});o.nfl=S.clk.g===undefined;
 f.clkNote('g',{state:'live',sport:'nba',sc:{detail:'Q4 2:00'}});f.clkNote('g',{state:'live',sport:'nba',sc:{detail:'Halftime'}});o.half=S.clk.g===undefined;}
console.log(JSON.stringify(o));
"""
r = subprocess.run(["node", "-e", prog, JS], capture_output=True, text=True)
try:
    o = json.loads(r.stdout.strip().splitlines()[-1])
except Exception:
    ok("game.js clock runs under node", False, (r.stdout + r.stderr)[-500:]); raise SystemExit
ok("running clock: counts down between polls, never goes up", o["run_mono"] and o["run_end"] == 240 and o["run_mid"] in (293, 294, 295), (o["run_mono"], o["run_end"], o["run_mid"]))
ok("stopped clock (timeout) never goes up and stops ticking within 10 s of the last poll", o["stop_mono"] and o["stop_min"] >= 285 - 10 - 1 and o["stop_last"] == o["stop_min"], (o["stop_min"], o["stop_last"]))
ok("free throws then play resumes: never goes up", o["ft_mono"], o["ft"])
ok("a poll that arrives late: ticking is capped, later polls never raise it", o["late_mono"] and o["late_floor"], o["late"])
ok("source behind our tick: hold, never jump up", o["behind_mono"], o["behind"])
ok("new period resets to the new period's time", o["newp"][2] == 720 and o["newp"][3] == 715, o["newp"])
ok("a real rewind (more than 5 s) is accepted", o["rewind"][-1] == 510, o["rewind"])
ok("a small upward wobble (5 s or less) is held, not shown", o["smallup"][-1] <= 475, o["smallup"])
ok("source a little behind our own tick: shown value never rises", o["ahead_mono"], o["ahead"])
ok("after a small upward wobble the clock holds (does not start ticking again by itself)", o["wob"][3] == o["wob"][5], o["wob"])
ok("the shown value is a ceiling even if a stored base is higher", o["direct"] == 290, o["direct"])
ok("never negative; hockey uses the same rule", o["nhl_nonneg"], o["nhl"])
ok("football and non-clock detail text keep no clock entry", o["nfl"] and o["half"])
BAN = ["clkVal", "clkNote", "S.clk", "curClock"]
bad = []
for f in ("wahome/engine.py", "wtest/combo_watcher.py"):
    p = os.path.abspath(f)
    if os.path.exists(p):
        t = open(p, errors="ignore").read()
        bad += [(f, w) for w in BAN if w in t]
ok("no engine or watcher decision code reads the page's ticking clock", not bad, bad)
