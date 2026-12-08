/* Best day lately (Today strip on Live). Display only: nothing here buys, sells, sizes or changes a setting, it fetches nothing and
   it reads only numbers the Mac already sent (Live's `today` and `day_today`, Results' day rows when Results has been opened, the
   same source the streak chip uses; a Results snapshot from another day is never read). Today is a "best day" when it has settled
   bets, its profit is above zero and it beats every one of the last LOOK days that had settled bets, with at least MIN_PRIOR such
   days to compare against (a phone with no history has nothing to be the best of). A small "Best in 7 days" tag then sits on the
   Today strip's second line (no new line; it wraps with the rest). When the page watches today climb into that spot a soft toast
   says so once a day, after the win, Clean sheet and streak toasts have had their turn (a third step of the same wait), through
   the single toast slot (celebHold); a phone's first look or a reload onto a day that is already the best stays silent. No dollar
   amount is shown, stored or logged: memory is the calendar day only (localStorage cw_best, in try/catch). Motion: one small pop
   on the tag when it appears (its words are also in the Today button's spoken label), transform and opacity only, never with reduced motion; the words show anyway.
   The pure parts are exported on Record and exact-value tested by t_record.py. */
const Record=(()=>{
const LOOK=7,MIN_PRIOR=2,TOAST_DELAY=15900,DAY=/^\d{4}-\d\d-\d\d$/;   // three steps of the 5300 ms wait: win, Clean sheet, streak, then this
const addDay=(s,n)=>new Date(Date.parse(s+'T12:00:00Z')+n*864e5).toISOString().slice(0,10);
// ---- pure parts
/* o: {by:{day:{pl,n}}, today:'YYYY-MM-DD', pl, n} (pl, n: today's live profit and settled count). -> true when today is the best of the last LOOK days */
function best(o){o=o||{};const by=o.by||{},today=o.today;if(typeof today!=='string'||!DAY.test(today))return false;
 const pl=+o.pl;if(!((+o.n||0)>0)||!(pl>0.004))return false;
 let prior=0;
 for(let i=1;i<=LOOK;i++){const r=by[addDay(today,-i)];if(!r||!((+r.n||0)>0))continue;   // an off day is skipped, not counted
  if(!(pl>(+r.pl||0)+0.004))return false;prior++;}   // must beat it by more than a cent: a tie is not a record
 return prior>=MIN_PRIOR;}
const tagText=()=>'★ Best in '+LOOK+' days';
/* o: {day, now (best today? bool), prev (null = nothing seen yet on this page load for today, else bool), seen (days already toasted, or null = first look ever)}
   -> {seed, fire}. Fires only on a step we watched (not best -> best) on a phone that has looked before, once per day. */
function plan(o){o=o||{};const day=o.day,seen=Array.isArray(o.seen)?o.seen:null;
 if(typeof day!=='string'||!DAY.test(day))return {seed:seen||[],fire:null};
 if(seen&&seen.includes(day))return {seed:seen,fire:null};
 if(!o.now)return {seed:seen||[],fire:null};
 const seed=(seen||[]).concat(day).slice(-3);
 return {seed,fire:seen!==null&&o.prev===false?{text:'Your best day in a week so far'}:null};}
// ---- page wiring (browser only)
const lget=k=>{try{return localStorage.getItem(k);}catch(e){return null;}};
const lset=(k,v)=>{try{localStorage.setItem(k,v);}catch(e){}};
const reduceNow=()=>{try{return matchMedia('(prefers-reduced-motion: reduce)').matches;}catch(e){return false;}};
function now(d){if(!d||d.error||!d.today)return {day:'',on:false,known:false};const today=d.day_today||(typeof pacToday==='function'?pacToday():''),
 by=S.res&&!S.res.error&&S.res.day_today===today&&typeof resDays==='function'?resDays(S.res):{};
 return {day:today,known:!!(S.res&&!S.res.error&&S.res.day_today===today),on:best({by,today,pl:d.today.pl,n:(+d.today.won||0)+(+d.today.cashed||0)+(+d.today.lost||0)})};}
/* the tag inside the Today strip's second line */
function chip(d){return now(d).on?`<span class="tdb" aria-label="Best day in the last ${LOOK} days">${tagText()}</span>`:'';}
/* the tag in words, for the Today button's spoken label ('' when today is not the best day): the button's own label hides the tag's, so a screen reader would never hear it */
function words(d){return now(d).on?'Best day in the last '+LOOK+' days':'';}
let memo=null,prev=null,shown=null;   // per-page-load memory: days toasted (kept even when storage is blocked), the last picture seen, the tag as last drawn
function check(){if(S.view!=='live'||!S.liveNet||document.hidden)return;const d=S.live,s=now(d);if(!s.day)return;
 const el=document.querySelector('.tdy .tdb');
 if(el&&shown===false&&typeof Motion!=='undefined'&&Motion.ok()&&!reduceNow()&&el.animate&&Motion.claim(el,'record',400))
  try{el.animate([{opacity:.4,transform:'scale(.8)'},{opacity:1,transform:'scale(1.08)',offset:.6},{opacity:1,transform:'none'}],{duration:360,easing:'cubic-bezier(.22,.8,.24,1)'});}catch(e){}
 shown=!!el;
 if(!s.known){prev={day:s.day,on:null};return;}   // Results has not loaded yet: not a step, and it must not look like one when it arrives
 let seen=null;try{seen=JSON.parse(lget('cw_best')||'null');}catch(e){}
 if(!Array.isArray(seen))seen=prev?[]:null;   // storage empty or blocked: a page that has already looked once is no longer a first look
 if(memo)seen=seen===null?memo.slice():seen.concat(memo);
 const p=plan({day:s.day,now:s.on,prev:prev&&prev.day===s.day?prev.on:null,seen});
 prev={day:s.day,on:s.on};
 lset('cw_best',JSON.stringify(p.seed));
 if(!p.fire)return;
 memo=(memo||[]).concat(s.day);
 try{if(typeof celebHold==='function')celebHold(TOAST_DELAY+5000);}catch(e){}   // a score toast waits until this one has been read
 try{if(typeof intentReg==='function')intentReg('best',TOAST_DELAY+5000);}catch(e){}   // (#201) tell the others this toast is coming, until it has shown or been dropped (the time is only a safety net)
 setTimeout(()=>{try{if(typeof intentDone==='function')intentDone('best');}catch(e){}
  if(document.hidden||S.view!=='live')return;try{if(typeof toast==='function')toast(p.fire.text,5000,'good');}catch(e){}},TOAST_DELAY);}
/* will the best-day toast fire for this picture? The same step check() makes, read only: delight.js asks so the winning-day words are skipped when this one is coming */
function willToast(d){try{if(typeof intentHas==='function'&&intentHas('best'))return true;}catch(e){}   // (#201) if check() has already scheduled it, the step it saw is no longer "not best -> best" but the toast is on its way. This is not the normal Live refresh order: there delight.js asks from liveMoments, which runs before render, so check() (called after todayFx) has not run yet and the step test below answers
 if(document.hidden||S.view!=='live')return false;   // (#201) it would be dropped at its turn, so it is not coming: the winning-day words may show
 const s=now(d);if(!s.known||!s.on||!prev||prev.day!==s.day||prev.on!==false)return false;
 let seen=null;try{seen=JSON.parse(lget('cw_best')||'null');}catch(e){}
 if(!Array.isArray(seen))seen=[];
 return !seen.includes(s.day)&&!(memo&&memo.includes(s.day));}
function install(){if(typeof todayFx==='function'){const o=todayFx;todayFx=function(){const r=o.apply(this,arguments);try{check();}catch(e){}return r;};}}
try{if(typeof document!=='undefined'&&typeof S!=='undefined'&&typeof todayFx==='function')install();}catch(e){}
return {best,plan,chip,words,willToast,tagText,LOOK,MIN_PRIOR,TOAST_DELAY};})();
if(typeof module!=='undefined'&&module.exports)module.exports=Record;
