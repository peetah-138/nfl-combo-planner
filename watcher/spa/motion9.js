/* Motion pass 4 (display only). Nothing here reads, sends, delays or changes an order, a sale, a price, a stake, a balance, a cap, Pause or
   the Full-auto state, and nothing fetches. It wraps todayFx (the Today strip on Live and Day by day on Results; the original runs first and
   its result is kept, every hook is in try/catch) and adds three small one-shots, all gated by Motion.ok() and all about data the page
   already shows:
   1. Live Today strip: the settled COUNT (a whole number, never a dollar figure) pops once when it really rose between two consecutive
      fresh pictures (at most 90 s apart, feed not stale, tab visible). First sight, a fall (a new day) or a long gap is nothing.
   2. Results Day view: the picked day's chip pops once when the day really changed (not on the first paint of the view).
   3. Results Day view: the day's bet verdict pills pop in a stagger (first six, 30 ms apart) when the day really changed.
   Only transform and opacity animate (css in motion9.css). The pure parts are exact-value tested by t_motion_pass4.py under node. */
const Motion9=(()=>{
const MAX_GAP_MS=90000, MAX_ROWS=6;
const num=v=>(v==null||v===''||isNaN(+v))?null:+v;
// the settled count rose between two real pictures: only then (and only when motion is allowed and the gap is short)
function countRise(prev,next,ok,gapMs){const a=num(prev),b=num(next);if(!ok||a==null||b==null||!(b>a))return false;return gapMs!=null&&gapMs>=0&&gapMs<=MAX_GAP_MS;}
// the picked day changed (never the first paint of the view, never the same day again)
function dayChanged(prev,sel,ok){return !!ok&&prev!=null&&sel!=null&&prev!==sel;}
// how many verdict pills to stagger for a day change
function rowCount(n,changed){return changed?Math.max(0,Math.min(MAX_ROWS,+n||0)):0;}
const okNow=o=>{try{return typeof Motion!=='undefined'&&!!Motion.ok(o);}catch(e){return false;}};
const staleNow=()=>{try{return typeof lvStale==='function'?lvStale():true;}catch(e){return true;}};
const st=()=>{S.m9=S.m9||{n:null,at:0};return S.m9;};
function settledCount(d){const t=d&&d.today;return t?(+t.won||0)+(+t.cashed||0)+(+t.lost||0):null;}
function liveFx(){const d=S.live,el=document.querySelector('.tdy .tds>span:first-child b');if(!d||d.error||!el)return;
 const s=st(),now=Date.now(),n=settledCount(d);
 if(countRise(s.n,n,okNow({live:true,stale:staleNow()}),s.at?now-s.at:null)&&Motion.claim(el,'m9n',700)){Motion.pop(el);setTimeout(()=>{try{delete el.dataset.mown;}catch(e){}},700);}
 s.n=n;s.at=now;}
function dayFx(prev){const dd=document.querySelector('.tdday');if(!dd)return;const sel=dd.dataset.sel;
 if(!dayChanged(prev,sel,okNow()))return;
 const on=dd.querySelector('.tdc.on');if(on&&Motion.claim(on,'m9c',500)){Motion.pop(on);setTimeout(()=>{try{delete on.dataset.mown;}catch(e){}},500);}
 const list=dd.querySelector('.tdl2');if(!list)return;
 const rows=[].slice.call(list.children).filter(r=>r.classList&&r.classList.contains('hrow2')).slice(0,rowCount(list.children.length,true));
 if(!rows.length)return;rows.forEach((r,i)=>r.style.setProperty('--i',i));list.classList.add('m9in');clearTimeout(S.m9t);S.m9t=setTimeout(()=>list.classList.remove('m9in'),900);}
function install(){
 if(typeof todayFx==='function'){const o=todayFx;todayFx=function(){const prev=S.rdShown;const r=o.apply(this,arguments);try{liveFx();}catch(e){}try{dayFx(prev);}catch(e){}return r;};}}
try{if(typeof document!=='undefined'&&typeof S!=='undefined'&&typeof todayFx==='function')install();}catch(e){}
return {countRise,dayChanged,rowCount,settledCount,MAX_GAP_MS,MAX_ROWS};})();
if(typeof module!=='undefined'&&module.exports)module.exports=Motion9;
