# CHECK: group=engine
"""Trade ticker rows are drawn as text, never as markup (watcher/spa/ticker.js; display only, #1213 follow-up). A row whose text (or id) holds
`<img src=x onerror=...>` must come out escaped, in the strip, the game list and the row itself, and ticker.js must not build a row from
unescaped data. Runs the real tkrRow / tkrStrip / tkrGameHtml with the real `esc` from common.js against a small fake page."""
import os, json, subprocess
HERE = os.path.abspath("wtest")
ok = lambda n, c, info=None: print(("PASS " if c else "FAIL ") + n + ("" if c or info is None else f"  ({info})"))
TK = os.path.join(HERE, "spa", "ticker.js")
CM = os.path.join(HERE, "spa", "common.js")
prog = r"""
const fs=require('fs');
const common=fs.readFileSync(process.argv[1],'utf8'), tk=fs.readFileSync(process.argv[2],'utf8');
const m=common.match(/^const esc=.*$/m); if(!m){console.log(JSON.stringify({err:'no esc'}));process.exit(0);}
const a=tk.indexOf('const TKR_KINDS'), b=tk.indexOf('async function tkrLoad');
const g=tk.indexOf('function tkrGameHtml'), h=tk.indexOf('async function tkrGameLoad');
const strip={hidden:true,innerHTML:''};
const doc={getElementById:id=>id==='tkr'?strip:null,querySelector:()=>null,hidden:false};
const S={view:'live'};
const ago2=t=>'now';
const src=m[0]+';'+tk.slice(a,b).replace(/setInterval[\s\S]*$/,'')+';'+tk.slice(g,h)+';return {tkrRow,tkrStrip,tkrGameHtml,S,strip};';
const f=new Function('document','S','ago2','api',src)(doc,S,ago2,()=>null);
const EVIL='<img src=x onerror=alert(1)>';
const row={id:'x"><script>alert(2)</script>',ts:1,kind:'bought',text:'Bought '+EVIL};
const o={};
o.row=f.tkrRow(row,false);
o.rowFresh=f.tkrRow(Object.assign({},row,{kind:'"><b onmouseover=1>'}),true);
S.tkr={rows:[row],seen:null,at:0,busy:false,g:{}};
f.tkrStrip(); o.strip=strip.innerHTML;
S.tkr.g['T"><i>']={rows:[row],seen:null};
o.game=f.tkrGameHtml('T"><i>');
console.log(JSON.stringify(o));
"""
r = subprocess.run(["node", "-e", prog, CM, TK], capture_output=True, text=True)
try:
    o = json.loads(r.stdout.strip().splitlines()[-1])
except Exception:
    ok("the node run answered", False, (r.stdout + r.stderr)[-400:])
    raise SystemExit
ok("common.js still has the one-line esc the test uses", "err" not in o, o.get("err"))
RAW = ("<img", "<script", "<b ", "<i>", 'onerror=alert(1)>')
def clean(h):
    return not any(w in h for w in RAW)
ok("a row's text is shown as text: the <img onerror> fixture is escaped", clean(o["row"]) and "&lt;img src=x onerror=alert(1)&gt;" in o["row"], o["row"])
ok("a hostile id never leaves its attribute", "&quot;&gt;&lt;script&gt;" in o["row"] and clean(o["row"]), o["row"])
ok("an unknown kind falls back to a known class instead of being echoed", "tk-sold" in o["rowFresh"] and "onmouseover" not in o["rowFresh"].split("class=")[1].split('"')[1], o["rowFresh"])
ok("the strip under the header escapes the same row", clean(o["strip"]) and "&lt;img" in o["strip"], o["strip"])
ok("the game page list escapes the row and the game ticker", clean(o["game"]) and "&lt;img" in o["game"] and 'data-t="T&quot;&gt;&lt;i&gt;"' in o["game"], o["game"])
