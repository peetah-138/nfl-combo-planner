# CHECK: group=engine
"""The app updates (the Mac restarts) while a page is open: buttons must never end up dead. Display/transport only, no money logic.
Runs the real web-app code in node with a fake `fetch` that behaves like a Mac mid-restart:
 - a tap's POST that cannot connect or gets a non-JSON 503 page ends in a calm {ok:false,msg}, never a rejection,
   so the button's busy flag is cleared (the old code left it greyed out for good) and the in-flight count returns to zero;
 - an order tap says "may or may not have gone through: check Kalshi"; a plain tap says it could not reach the Mac;
 - nothing is retried (one fetch per tap: an order can never double-send);
 - a 403 (signed out) still sends the page to sign in;
 - a page that was open across the update learns the new version, reloads itself when idle, and only shows the pill when busy;
 - a stream the Mac closed with a 503 is re-opened by the page."""
import json, os, subprocess
ok = lambda n, c, *a: print(("PASS " if c else "FAIL ") + n, *(a if not c else ()))
SPA = os.path.join(os.path.abspath("wtest"), "spa")
common = open(os.path.join(SPA, "common.js"), encoding="utf-8").read()
upd = open(os.path.join(SPA, "update.js"), encoding="utf-8").read()
moments = open(os.path.join(SPA, "moments.js"), encoding="utf-8").read()
a = common.index("const ORDER_TAPS"); b = common.index("/* Kalshi's refusals, shown honestly")
api_code = common[a:b]
ok("the api slice carries the order list", "ORDER_TAPS" in api_code)
build = open(os.path.join(SPA, "build.js"), encoding="utf-8").read()
ok("Approve and Add stay off (no re-tap invitation) after a lost answer", build.count("pChkOn()?' disabled'") == 3 and "pChkHold())return" in build.split("async function panelApprove")[1][:120] and "pChkHold())return" in build.split("async function panelAdd")[1][:120] and "if(r.check)S.pChk=" in build)
ok("the stream is re-opened when the Mac closed it", "readyState===2" in moments and "connect()" in moments.split("es.onerror", 1)[1][:500])
H = r'''
const S={inflight:0,busy:{}};let toasts=[],calls=0,mode='ok',loc={href:'',reloads:0};
const TOK='t',GET_TIMEOUT_MS=25000,ABORTED={aborted:true},TIMED_OUT={timedOut:true};
const netUp=()=>{},rsSee=j=>j,toast=(m,ms,t)=>toasts.push([m,t]);let polled=0;const verPoll=()=>{polled++;};
const location=loc;const hap=()=>{};
class AbortController{constructor(){this.signal={};}abort(){this.aborted=true;if(this.signal._rej)this.signal._rej(Object.assign(new Error('aborted'),{name:'AbortError'}));}}
const realST=setTimeout;
function fetch(p,init){calls++;
 if(mode==='refused')return Promise.reject(new TypeError('Failed to fetch'));
 if(mode==='html503')return Promise.resolve({status:503,ok:false,json:()=>Promise.reject(new SyntaxError('Unexpected token <'))});
 if(mode==='403')return Promise.resolve({status:403,ok:false,json:()=>Promise.resolve({})});
 if(mode==='hang')return new Promise((_,rej)=>{init.signal._rej=rej;});
 return Promise.resolve({status:200,ok:true,json:()=>Promise.resolve({ok:true,msg:'done'})});}
''' + api_code + r'''
async function ask(t){S.busy[t]=true;const r=await api('/app/api/act',{a:'ask',t});S.busy[t]=false;return r;}   // the shape of every busy-flag button
(async()=>{const out={};
 mode='refused';let r=await ask('X');out.refused={r,busy:S.busy.X,inflight:S.inflight,calls};
 mode='html503';calls=0;r=await ask('Y');out.html503={ok:r.ok,busy:S.busy.Y,inflight:S.inflight,calls};
 mode='refused';calls=0;toasts=[];r=await api('/app/api/act',{a:'buy',t:'Z'});out.order={ok:r.ok,check:r.check,msg:r.msg,calls,toast:toasts[0]&&toasts[0][1]};
 out.taps={};for(const t of ['buy','go','hedgego','singlebuy','singlesell','pot_move','panel_approve','panel_add']){mode='refused';calls=0;toasts=[];const q=await api('/app/api/act',{a:t});out.taps[t]={check:q.check,msg:q.msg,ok:q.ok,calls,toast:toasts[0]&&toasts[0][1]};}
 mode='refused';out.plain=[];for(const t of ['panel_look','panel_whatif','sellquote','quote']){const q=await api('/app/api/act',{a:t});out.plain.push(q.check);}
 mode='403';let thrown=false;try{await api('/app/api/act',{a:'ask',t:'W'});}catch(e){thrown=e===0;}out.signedout={thrown,href:loc.href,inflight:S.inflight};
 mode='ok';r=await ask('V');out.ok={ok:r.ok,busy:S.busy.V};
 await new Promise(r=>setTimeout(r,1700));out.polled=polled;
 console.log(JSON.stringify(out));})();
'''
r = subprocess.run(["node", "-e", H], capture_output=True, text=True, timeout=60)
ok("the api code runs in node", r.returncode == 0, r.stderr[:400])
if r.returncode == 0:
    o = json.loads(r.stdout.strip().splitlines()[-1])
    ok("restart: a refused tap resolves ok:false (no rejection) and frees the button", o["refused"]["r"]["ok"] is False and o["refused"]["busy"] is False and o["refused"]["inflight"] == 0)
    ok("restart: a plain tap says it could not reach the Mac, not 'check Kalshi'", "reach your Mac" in o["refused"]["r"]["msg"] and o["refused"]["r"]["check"] is False)
    ok("restart: the 'starting' page (503, not JSON) also frees the button", o["html503"]["ok"] is False and o["html503"]["busy"] is False and o["html503"]["inflight"] == 0)
    ok("an order tap that lost its answer says check Kalshi, in red", o["order"]["check"] is True and "check Kalshi" in o["order"]["msg"] and o["order"]["toast"] == "bad")
    for t, v in o["taps"].items():
        ok(f"every order tap ({t}) that loses its answer says 'may or may not have gone through' and is never retried",
           v["check"] is True and v["ok"] is False and "may or may not have gone through" in v["msg"] and v["toast"] == "bad" and v["calls"] == 1)
    ok("a read-only tap does not claim an order may have gone through", o["plain"] == [False] * 4)
    ok("nothing is retried: exactly one request per tap", o["refused"]["calls"] == 1 and o["html503"]["calls"] == 1 and o["order"]["calls"] == 1)
    ok("signed out still goes to sign in", o["signedout"]["thrown"] and o["signedout"]["href"] == "/" and o["signedout"]["inflight"] == 0)
    ok("a normal tap is untouched", o["ok"]["ok"] is True and o["ok"]["busy"] is False)
    ok("a POST is never given a timer or signal by the page (an order may still go through)", "POST_CEIL" not in api_code and "get&&typeof AbortController" in api_code)
    ok("a failed tap asks for the version again (the Mac may be on a new one)", o["polled"] >= 1)

# The page open across the update: new version seen -> idle reload; busy -> pill only.
U = r'''
const S={inflight:0,busy:{},qpend:{},bpend:{},quotes:{},ideaq:{},fpend:{}};const PAGE_VER='2026.12.11.193';
let reloads=0,pill=false;const listeners=[];
const addEventListener=()=>{},setInterval=()=>0,setTimeout=(f)=>{f();return 1;};const sessionStorage=(()=>{const m={};return{getItem:k=>m[k]??null,setItem:(k,v)=>{m[k]=String(v);},removeItem:k=>{delete m[k];}};})();
const localStorage=(()=>{const m={};return{getItem:k=>m[k]??null,setItem:(k,v)=>{m[k]=String(v);},removeItem:k=>{delete m[k];}};})();
const els={};const document={hidden:false,addEventListener(){},activeElement:null,body:{classList:{add(){}},appendChild(e){els[e.id]=e;}},getElementById:i=>els[i]||null,querySelector:()=>null,createElement:()=>({classList:{add(){pill=true;},remove(){pill=false;},contains:()=>false},setAttribute(){},style:{},set innerHTML(v){},offsetWidth:1})};
const window={sessionStorage,localStorage};const $=s=>null;const matchMedia=()=>({matches:true});const location={reload(){reloads++;}};const hap=()=>{},api=()=>Promise.resolve({}),toast=()=>{};
''' + upd + r'''
const out={};
verLastAct=0;S.srvVer=PAGE_VER;verSeen('2026.12.11.194');S.verIdleAt=1;verCheck();out.idleReloads=reloads;
reloads=0;S.verGo=false;S.verIdleAt=0;S.inflight=1;verCheck();out.busyReloads=reloads;out.busyPill=pill;
console.log(JSON.stringify(out));
'''
r2 = subprocess.run(["node", "-e", U], capture_output=True, text=True, timeout=60)
ok("the update code runs in node", r2.returncode == 0, r2.stderr[:400])
if r2.returncode == 0:
    o = json.loads(r2.stdout.strip().splitlines()[-1])
    ok("open page + new version + idle = reloads by itself", o["idleReloads"] == 1, o)
    ok("open page + new version + a tap in flight = no reload, pill shows", o["busyReloads"] == 0 and o["busyPill"] is True, o)
