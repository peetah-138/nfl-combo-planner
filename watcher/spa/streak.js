/* Winning-day streak (Today strip on Live). Display only: nothing here buys, sells, sizes or changes a setting, it fetches nothing and
   it reads only numbers the Mac already sent (Live's `today` and `day_today`, Results' day rows when Results has been opened).
   A winning day is a day with at least one settled bet and a profit above zero. Days with no settled bets are skipped (an off day
   does not break a streak); a losing or flat day ends it. Today counts only once it is up; while today is still empty it neither
   adds to the streak nor breaks it, and a losing today shows no streak at all (no guilt trip). The Today strip shows a small
   "N days up" chip from two days on. A milestone toast (3, 5, 7, 14, 30 days) shows once per streak, remembered on the phone
   (localStorage cw_streak, as keys only: no money is stored); the first look on a phone seeds the memory and says nothing, so a
   reload never replays one. The look-back is LOOK days: past it the streak's start day slides forward every day, so a streak that hits
   the limit is flagged `capped` and its milestone keys are dropped (every step up to 30 already fired on the way; none re-fires daily).
   The same goes for the oldest loaded Results day: a streak that runs unbroken down to it may really have begun on a day that is not loaded,
   so it is flagged `edge` (a lower bound): its steps still toast once under start-free keys 'edge:N' (a brand-new all-winning account gets its 3/5/7 celebration; a step at or under the loaded count is true whatever the older days hold) and
   the chip and spoken label say "N+" instead of "N". No dollar amount is shown or logged here. Motion: one small pop on the chip when its count changes,
   transform and opacity only, never with reduced motion. The pure parts are exported on Streak and exact-value tested by t_streak.py. */
const Streak=(()=>{
const STEPS=[3,5,7,14,30],MIN_SHOW=2,KEEP=24,LOOK=60,TOAST_DELAY=10600;   // twice the Clean sheet wait (5300): win toast, then Clean sheet, then this one, never together
const addDay=(s,n)=>new Date(Date.parse(s+'T12:00:00Z')+n*864e5).toISOString().slice(0,10);
// ---- pure parts
/* o: {by:{day:{pl,n}}, today:'YYYY-MM-DD', pl, n} (pl, n: today's live profit and settled count). -> {n, start} (n = 0: no streak) */
function plan(o){o=o||{};const by=o.by||{},today=o.today;if(typeof today!=='string'||!/^\d{4}-\d\d-\d\d$/.test(today))return {n:0,start:''};
 const pl=+o.pl,cnt=+o.n||0;let n=0,start='';
 if(cnt>0){if(!(pl>0.004))return {n:0,start:''};n=1;start=today;}
 const keys=Object.keys(by).filter(k=>k<today).sort();if(!keys.length)return {n,start};
 const low=keys[0];
 let i=1,d=addDay(today,-1),broke=false;
 for(;i<=LOOK&&d>=low;i++,d=addDay(d,-1)){const r=by[d];
  if(!r||!(+r.n>0))continue;                       // an off day: skipped, not a break
  if(+r.pl>0.004){n++;start=d;}else{broke=true;break;}}
 if(i>LOOK&&d>=low)return {n,start,capped:true};
 return !broke&&n>0&&d<low?{n,start,edge:true}:{n,start};}   // ran out of loaded days with the streak still alive: only a lower bound
const chipText=(n,more)=>n>=MIN_SHOW?'🔥 '+n+(more?'+':'')+' days up':'';
/* the highest milestone newly reached. seen = keys already shown (null = first look: remember, say nothing).
   edge (a streak that runs to the oldest loaded day, e.g. a brand-new account of only winning days): a step at or under n is already
   true whatever the unloaded days hold, so it fires too, once, under a start-free key 'edge:N' (a lower bound can't be keyed by a start day). */
function milestonePlan(n,start,seen,capped,edge){
 const steps=capped?[]:STEPS.filter(s=>n>=s&&(edge||start)),key=s=>edge?'edge:'+s:start+':'+s;
 const keys=steps.map(key);
 if(!Array.isArray(seen))return {seed:keys.slice(-KEEP),fire:null};
 /* the two kinds of key name the same step of the same streak: an "at least N" streak that later gets a known start day (more history
    loaded) must not toast a step again that its 'edge:N' key already celebrated, nor the reverse. */
 const twin=s=>start?(edge?start+':'+s:'edge:'+s):'';
 const fresh=steps.filter(s=>!seen.includes(key(s))&&!(twin(s)&&seen.includes(twin(s))));
 const seed=seen.concat(keys.filter(k=>!seen.includes(k))).slice(-KEEP);
 if(!fresh.length)return {seed,fire:null};
 const step=fresh[fresh.length-1];
 return {seed,fire:{step,text:step+' winning days in a row'}};}
// ---- page wiring (browser only)
const lget=k=>{try{return localStorage.getItem(k);}catch(e){return null;}};
const lset=(k,v)=>{try{localStorage.setItem(k,v);}catch(e){}};
const reduceNow=()=>{try{return matchMedia('(prefers-reduced-motion: reduce)').matches;}catch(e){return false;}};
function now(d){if(!d||d.error||!d.today)return {n:0,start:''};const today=d.day_today||pacToday(),by=S.res&&!S.res.error&&S.res.day_today===today?resDays(S.res):{};   // a snapshot from another day is never read
 return plan({by,today,pl:d.today.pl,n:(+d.today.won||0)+(+d.today.cashed||0)+(+d.today.lost||0)});}
/* the chip inside the Today strip's header line (no new line, so nothing below it moves) */
function chip(d){const s=now(d),t=chipText(s.n,s.capped||s.edge);
 return t?`<span class="tdk" aria-label="${s.capped||s.edge?'at least ':''}${s.n} winning days in a row">${t.replace(' days up','<span class="tdkw"> days up</span>')}</span>`:'';}
/* the streak in words, for the Today button's spoken label ('' when there is no chip) */
function words(d){const s=now(d);return s.n>=MIN_SHOW?(s.capped||s.edge?'at least ':'')+s.n+' winning days in a row':'';}
function check(){if(S.view!=='live'||!S.liveNet||document.hidden)return;const d=S.live,s=now(d);
 const el=document.querySelector('.tdy .tdk');
 if(el&&S.stkShown!==s.n){const had=S.stkShown!=null;S.stkShown=s.n;
  if(had&&typeof Motion!=='undefined'&&Motion.ok()&&el.animate&&Motion.claim(el,'streak',400))try{el.animate([{opacity:.4,transform:'scale(.8)'},{opacity:1,transform:'scale(1.08)',offset:.6},{opacity:1,transform:'none'}],{duration:360,easing:'cubic-bezier(.22,.8,.24,1)'});}catch(e){}}
 else if(!el)S.stkShown=s.n;
 let seen=null;try{seen=JSON.parse(lget('cw_streak')||'null');}catch(e){}
 const p=milestonePlan(s.n,s.start,seen,s.capped,s.edge);lset('cw_streak',JSON.stringify(p.seed));
 if(!p.fire)return;
 try{if(typeof celebHold==='function')celebHold(TOAST_DELAY+5000);}catch(e){}   // a score toast waits until this one has been read
 setTimeout(()=>{if(document.hidden||S.view!=='live')return;   // moved to another tab during the wait: no toast (the step stays remembered)
  toast(p.fire.text,5000,'good');   // after the win, day-in-the-green and Clean sheet toasts have had their moments
  try{if(typeof Motion!=='undefined'&&Motion.ok()&&!reduceNow()&&typeof Motion4!=='undefined')Motion4.confetti(14,{});}catch(e){}},TOAST_DELAY);}
function install(){if(typeof todayFx==='function'){const o=todayFx;todayFx=function(){const r=o.apply(this,arguments);try{check();}catch(e){}return r;};}}
try{if(typeof document!=='undefined'&&typeof S!=='undefined'&&typeof todayFx==='function')install();}catch(e){}
return {plan,chip,chipText,words,milestonePlan,STEPS,MIN_SHOW,KEEP,LOOK};})();
if(typeof module!=='undefined'&&module.exports)module.exports=Streak;
