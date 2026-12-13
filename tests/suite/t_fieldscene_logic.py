# CHECK: group=engine
"""Soccer and baseball scenes (watcher/spa/scenes.js) pure logic under node: the models drop anything the server did not send,
the goal / red-card / run moments fire only on a real increase between two looks, and the rendered html shows only what is known.
Display only."""
import os, json, subprocess
HERE = os.path.abspath("wtest")
ok = lambda n, c, info=None: print(("PASS " if c else "FAIL ") + n + ("" if c or info is None else f"  ({info})"))
JS = os.path.join(HERE, "spa", "scenes.js")
prog = r"""
const S=require(process.argv[1]),o={};
const sc={sport:'soccer',home:'HOM',away:'AWY',minute:67,extra:0,ht:false,goals:2,reds:{home:0,away:1},yellows:{home:1,away:0},last:null};
o.m=S.soccerModel(sc);o.mHt=S.soccerModel({...sc,ht:true,minute:null});o.mNo=[S.soccerModel({sport:'soccer',home:'A',away:'B'}),S.soccerModel(null),S.soccerModel({...sc,sport:'nhl'})];
o.stop=S.soccerModel({...sc,minute:90,extra:4});o.noCounts=S.soccerModel({...sc,goals:null,reds:null,yellows:null});
o.mom=[S.soccerMoment(null,sc),S.soccerMoment({g:1,r:1},sc),S.soccerMoment({g:2,r:0},sc),S.soccerMoment({g:2,r:1},sc),S.soccerMoment({g:3,r:1},sc),S.soccerMoment({g:0,r:1},sc),S.soccerMoment({g:null,r:null},sc),S.soccerMoment({g:1,r:1},{...sc,goals:null,reds:null})];
const h=S.soccerHtml(sc);o.h=[/scn-sc/.test(h),/67'/.test(h),/scn-cd r/.test(h),/scn-cd y/.test(h),/scn-mfill" style="width:74\.4%/.test(h),/hasred/.test(h)];
const hn=S.soccerHtml({...sc,goals:null,reds:null,yellows:null});o.hNo=[/scn-cd/.test(hn),/hasred/.test(hn),/scn-pitch/.test(hn)];
o.hHt=/Half time/.test(S.soccerHtml({...sc,ht:true,minute:null}));o.hNone=S.soccerHtml({sport:'soccer'});
const bs={sport:'mlb',home:'NYY',away:'BOS',inning:7,half:'bot',bases:[true,false,true],outs:2,balls:3,strikes:1,runs:5};
o.b=S.baseballModel(bs);o.bNo=[S.baseballModel({sport:'mlb',inning:0}),S.baseballModel({sport:'soccer',inning:3}),S.baseballModel(null)];
o.bBad=S.baseballModel({...bs,outs:4,balls:'x',strikes:3,bases:[1,0],half:'sideways'});
o.run=[S.runScored(null,bs),S.runScored(4,bs),S.runScored(5,bs),S.runScored(0,bs),S.runScored(9,bs),S.runScored(4,{...bs,runs:null})];
o.lab=[S.inningLabel(S.baseballModel(bs)),S.inningLabel(S.baseballModel({...bs,inning:1,half:'top'})),S.inningLabel(S.baseballModel({...bs,inning:12,half:'mid'})),S.inningLabel(S.baseballModel({...bs,inning:3,half:null})),S.inningLabel(S.baseballModel({...bs,inning:22,half:'end'}))];
const bh=S.baseballHtml(bs);o.bh=[/scn-bs/.test(bh),(bh.match(/scn-base on/g)||[]).length,/Bot 7th/.test(bh),/3-1/.test(bh),(bh.match(/<i class="on">/g)||[]).length,/2 out/.test(bh)];
const bn=S.baseballHtml({...bs,bases:null,outs:null,balls:null,strikes:null});o.bnh=[/scn-base on/.test(bn),/scn-bsrow/.test(bn),/scn-diamond/.test(bn),/runner/.test(bn)];
o.bNone=S.baseballHtml({sport:'mlb'});
const esc=S.soccerHtml({...sc,home:'<b>',away:'"x"'});o.esc=!/<b>"/.test(esc)&&!/<b>[^<]*<\/span>.*<b>&lt/.test('')&&/&lt;b&gt;/.test(esc);
console.log(JSON.stringify(o));
"""
r = subprocess.run(["node", "-e", prog, JS], capture_output=True, text=True)
try:
    o = json.loads(r.stdout.strip().splitlines()[-1])
except Exception:
    ok("scenes.js runs under node", False, (r.stdout + r.stderr)[-400:]); raise SystemExit
m = o["m"]
ok("soccer model: label, rail position, counts", m["label"] == "67'" and abs(m["pct"] - 67 / 90) < 1e-9 and m["goals"] == 2 and m["reds"] == {"home": 0, "away": 1}, m)
ok("half time: no minute, rail at the middle", o["mHt"]["ht"] and o["mHt"]["label"] == "HT" and o["mHt"]["pct"] == 0.5, o["mHt"])
ok("no clock, null, other sport: no soccer model", o["mNo"] == [None, None, None])
ok("stoppage time pins the rail to the end and shows the extra", o["stop"]["label"] == "90+4'" and o["stop"]["pct"] == 1, o["stop"])
ok("missing counts stay null (never guessed as zero)", o["noCounts"]["goals"] is None and o["noCounts"]["reds"] is None and o["noCounts"]["yellows"] is None)
ok("moments: only a real increase (red wins a tie), never the first look, a drop or a missing count", o["mom"] == [None, "goal", "red", None, None, "goal", None, None], o["mom"])
ok("pitch html: clock, card pips, rail, red-card mark", all(o["h"]), o["h"])
ok("without counts there are no pips and no red mark, the pitch still draws", o["hNo"] == [False, False, True], o["hNo"])
ok("half time label and an empty feed", o["hHt"] is True and o["hNone"] == "")
b = o["b"]
ok("baseball model", b["inning"] == 7 and b["half"] == "bot" and b["bases"] == [True, False, True] and b["outs"] == 2 and b["balls"] == 3 and b["strikes"] == 1, b)
ok("no inning, wrong sport, null: no baseball model", o["bNo"] == [None, None, None])
ok("bad fields are dropped one by one", o["bBad"]["outs"] is None and o["bBad"]["balls"] is None and o["bBad"]["strikes"] is None and o["bBad"]["bases"] is None and o["bBad"]["half"] is None, o["bBad"])
ok("a run only on a real increase of at most 6", o["run"] == [False, True, False, True, False, False], o["run"])
ok("inning labels", o["lab"] == ["Bot 7th", "Top 1st", "Mid 12th", "3rd", "End 22nd"], o["lab"])
ok("diamond html: two bases lit, inning, count, outs", o["bh"] == [True, 2, True, True, 2, True], o["bh"])
ok("no bases, outs or count from the feed: diamond only, nothing lit, no rows", o["bnh"] == [False, False, True, False], o["bnh"])
ok("no inning: no diamond", o["bNone"] == "")
ok("team codes are escaped", o["esc"] is True)
