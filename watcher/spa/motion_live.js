/* Motion round 3, package 3 (Live, sell, full auto). Display only: nothing here reads, sends, delays or changes an order, a sale, a price,
   a stake, a balance, a cap, Pause or the Full-auto state. It fetches nothing and adds no tap lock; the sell button's look (pending, done,
   refused) is plain CSS on the classes press.js already sets, so the sale never waits on an animation. It wraps renderLive and faCard
   (returning exactly what they returned; an error in here is swallowed and the page stays as drawn) and adds: the "alive" dot (html.mlfresh
   when the feed is fresh and the tab visible), a quiet flash when a live offer or a sell quote really changed, and the Full auto card's
   entrance, status swap and order-placed beat. Only transform and opacity animate (css in motion_live.css and fullauto.css). The pure parts
   are exact-value tested by t_motion_live.py under node. */
const MLive=(()=>{
const MAX_GAP_MS=90000;   // a picture older than this is not "the last one": no replay of what was missed while away
const num=v=>(v==null||v===''||isNaN(+v))?null:+v;
const okNow=o=>{try{return typeof Motion!=='undefined'&&!!Motion.ok(o);}catch(e){return false;}};
const staleNow=()=>{try{return typeof lvStale==='function'?lvStale():true;}catch(e){return true;}};
const esc1=t=>(typeof CSS!=='undefined'&&CSS.escape)?CSS.escape(t):String(t).replace(/["\\'\]\[]/g,'\\$&');

/* ---- pure logic ---- */
// Which way a shown price really moved between two real values: 'up', 'down' or null (first sight, no change, bad data, or motion not allowed).
function flashDir(prev,next,ok){const a=num(prev),b=num(next);if(!ok||a==null||b==null||a===b)return null;return b>a?'up':'down';}
// Every key whose value moved since the last picture. prev/next are {key:number}. Nothing when the gap is too long or motion is not allowed.
function flashPlan(prev,next,ok,gapMs){if(!ok||!prev||!next||(gapMs!=null&&gapMs>MAX_GAP_MS))return [];
 return Object.keys(next).map(k=>({k,dir:flashDir(prev[k],next[k],true)})).filter(x=>x.dir);}
// Full auto's plain state: 'off' (not on, or not available), 'wait' (on but something blocks it), 'run' (on and free to act).
function faState(v){if(!v||v.ok===false||!v.on)return 'off';const br=v.brake,b=(v.blockers||[]).filter(x=>!(br&&String(x).indexOf('Paused itself')===0));return b.length?'wait':'run';}
// What the card should do this paint, given the last one (p: {view,st,open} or null) and this one (c: same). Never on a repaint of the same view.
function faPlan(p,c,ok){const first=!p||p.view!==c.view;
 return {enter:!!ok&&first,swap:!!ok&&!first&&!!p.st&&p.st!==c.st,placed:!!ok&&!first&&p.open!=null&&c.open>p.open};}
// The alive dot is only "fresh" with a recent feed on a visible tab; anything else is a still grey dot.
function aliveOn(stale,hidden){return !stale&&!hidden;}

/* ---- page side ---- */
const st=()=>{S.mlv=S.mlv||{vals:{},at:0,fa:null};return S.mlv;};
function flag(){try{document.documentElement.classList.toggle('mlfresh',aliveOn(staleNow(),!!document.hidden));}catch(e){}}
function once(el,cls,ms){if(!el)return;el.classList.remove('mlf-up','mlf-dn','mlf');void el.offsetWidth;cls.split(' ').forEach(c=>el.classList.add(c));setTimeout(()=>cls.split(' ').forEach(c=>el.classList.remove(c)),ms||1000);}
function liveDress(){const m=document.getElementById('main'),d=S.live;if(!m||!d||d.error)return;flag();
 const fresh=aliveOn(staleNow(),!!document.hidden),hero=m.querySelector('.kpis.hero');
 if(hero){let i=hero.querySelector('.malive');
  if(!i){i=document.createElement('i');i.className='malive';i.setAttribute('role','img');hero.appendChild(i);}
  i.setAttribute('aria-label',fresh?'Live data is fresh':'Live data is not fresh');}
 // value-change flashes: a combo's Kalshi offer, and a single bet's sell quote (bid and net), only between two real pictures
 const s=st(),now=Date.now(),next={},els={};
 (d.combos||[]).forEach(c=>{if(c.group!=='pending'||c.offer==null)return;const e=m.querySelector('.trow[data-t="'+esc1(c.t)+'"] .num.offer');if(!e)return;next['o:'+c.t]=+c.offer;els['o:'+c.t]=e;});
 Object.keys(S.sellq||{}).forEach(t=>{const p=S.sellq[t];if(!p||!p.ok)return;const btn=m.querySelector('.sacts [data-ssp="'+esc1(t)+'"]');const line=btn&&btn.parentNode&&btn.parentNode.querySelector('.s');
  if(!line)return;const bs=line.querySelectorAll('b');if(bs[0]){next['b:'+t]=Math.round(p.bid*100);els['b:'+t]=bs[0];}if(bs[1]){next['g:'+t]=+p.got;els['g:'+t]=bs[1];}});
 const plan=flashPlan(s.vals,next,okNow({live:true,stale:staleNow()}),s.at?now-s.at:null);
 plan.forEach(x=>{const e=els[x.k];if(!e)return;if(typeof Motion!=='undefined'&&Motion.tick)Motion.tick(e,x.dir==='up'?'up':'down',{soft:true});else once(e,'mlf '+(x.dir==='up'?'mlf-up':'mlf-dn'),1000);});
 s.vals=Object.assign({},s.vals,next);s.at=now;}
function faDress(h,v){if(typeof h!=='string'||h.indexOf('class="card fa" id="fa"')<0)return h;
 const s=st(),c={view:S.view,st:faState(v),open:+v.open||0},p=faPlan(s.fa,c,okNow());s.fa=c;
 if(p.placed&&typeof hap==='function'){try{hap('light');}catch(e){}}
 flag();
 const attrs=' data-fa="'+c.st+'"'+(p.swap?' data-faw="1"':'')+(p.placed?' data-fap="1"':'');
 return h.replace('class="card fa" id="fa"','class="card fa'+(p.enter?' fain':'')+'" id="fa"'+attrs);}
function install(){
 if(typeof renderLive==='function'){const o=renderLive;renderLive=function(){const r=o.apply(this,arguments);try{liveDress();}catch(e){}return r;};}
 if(typeof faCard==='function'){const o=faCard;faCard=function(v){const h=o.apply(this,arguments);try{return faDress(h,v);}catch(e){return h;}};}
 flag();document.addEventListener('visibilitychange',flag);setInterval(flag,5000);}
try{if(typeof document!=='undefined'&&typeof S!=='undefined'&&typeof renderLive==='function')install();}catch(e){}
return {flashDir,flashPlan,faState,faPlan,aliveOn,faDress,MAX_GAP_MS};})();
if(typeof module!=='undefined'&&module.exports)module.exports=MLive;
