/* Clean sheet (issue 176): one small celebration on the Today strip when today reaches three wins with no loss, seen happening
   while the page is open. Display only: nothing here buys, sells, sizes or changes a setting, it fetches nothing and it reads only
   numbers the Mac already sent (Live's `today` counts and `day_today`). No dollar amount is shown, stored or logged: the toast is
   "Clean sheet: N wins, no losses today" and the memory holds only the calendar day (localStorage cw_clean, in try/catch; when
   storage is blocked a per-page-load memory still keeps it to once a day). It fires only on a real step: this page load must have
   already seen today with fewer than MIN_WINS wins and no loss, and then seen the threshold reached, so a phone's very first look,
   a reload or an upgrade onto a day that is already clean stays silent (that day is just remembered). A loss ends the chance for
   the day. Motion: one soft pulse of the Today strip (transform and opacity only), never with reduced motion; the words show anyway. Toast and pulse
   wait TOAST_DELAY (5300 ms) together, so the win toast (and any winning-day toast) that came with the third win is read first; the streak toast waits twice that, so the three never land together. The day is remembered at trigger time, not when the wait ends.
   The pure parts are exported on Clean and exact-value tested by t_clean.py. */
const Clean=(()=>{
const MIN_WINS=3,KEEP=3,TOAST_DELAY=5300,DAY=/^\d{4}-\d\d-\d\d$/;
// ---- pure parts
/* o: {day, won, lost, prevWon (null = nothing seen yet on this page load), prevLost, seen (days already celebrated: array, or null = first look ever on this phone)}
   -> {seed, fire}. fire is null or {text}. seed is the list of days to remember. */
function plan(o){o=o||{};const day=o.day,won=+o.won||0,lost=+o.lost||0,seen=Array.isArray(o.seen)?o.seen:null;
 if(typeof day!=='string'||!DAY.test(day))return {seed:seen||[],fire:null};
 const clean=lost===0&&won>=MIN_WINS;
 const keep=l=>l.slice(-KEEP);
 if(seen&&seen.includes(day))return {seed:seen,fire:null};
 if(!clean)return {seed:seen||[],fire:null};
 // clean today: remember it either way, but celebrate only a step we watched happen on a phone that has looked before
 const seed=keep((seen||[]).concat(day));
 const stepped=seen!==null&&o.prevWon!=null&&(+o.prevWon||0)<MIN_WINS&&(+o.prevLost||0)===0;
 return {seed,fire:stepped?{text:'Clean sheet: '+won+(won===1?' win':' wins')+', no losses today'}:null};}
// ---- page wiring (browser only)
const lget=k=>{try{return localStorage.getItem(k);}catch(e){return null;}};
const lset=(k,v)=>{try{localStorage.setItem(k,v);}catch(e){}};
let memo=null,prev=null;   // per-page-load memory: days celebrated (kept even when storage is blocked) and the last picture seen
function check(){if(S.view!=='live'||!S.liveNet||document.hidden)return;const d=S.live;if(!d||d.error||!d.today||!d.day_today)return;
 const day=d.day_today,won=+d.today.won||0,lost=+d.today.lost||0;
 let seen=null;try{seen=JSON.parse(lget('cw_clean')||'null');}catch(e){}
 if(!Array.isArray(seen))seen=prev?[]:null;   // storage empty or blocked: a page that has already looked once is no longer a first look
 if(memo)seen=seen===null?memo.slice():seen.concat(memo);   // this page load never repeats a day, even when storage is blocked
 const same=prev&&prev.day===day;
 const p=plan({day,won,lost,prevWon:same?prev.won:null,prevLost:same?prev.lost:0,seen});
 prev={day,won,lost};
 lset('cw_clean',JSON.stringify(p.seed));
 if(!p.fire)return;
 memo=(memo||[]).concat(day);
 try{if(typeof celebHold==='function')celebHold(TOAST_DELAY+5000);}catch(e){}   // a score toast waits until this one has been read (#183)
 /* The day is remembered above (cw_clean and memo) at trigger time, so a redraw or reload inside the wait can never queue a second one.
    Toast and pulse wait together (same idea as streak.js) so the win toast for the win that earned this is read first and is not replaced. */
 setTimeout(()=>{if(document.hidden||S.view!=='live')return;   // moved to another tab during the wait: skip it (the day stays remembered)
  try{if(typeof toast==='function')toast(p.fire.text,5000,'good');}catch(e){}
  try{const el=document.querySelector('.tdy');
   if(el&&el.animate&&typeof Motion!=='undefined'&&Motion.ok()&&!reduceNow()&&Motion.claim(el,'clean',900))
    el.animate([{transform:'scale(1)'},{transform:'scale(1.025)',offset:.4},{transform:'scale(1)'}],{duration:620,easing:'cubic-bezier(.22,.8,.24,1)'});}catch(e){}},TOAST_DELAY);}
const reduceNow=()=>{try{return matchMedia('(prefers-reduced-motion: reduce)').matches;}catch(e){return false;}};
function install(){if(typeof todayFx==='function'){const o=todayFx;todayFx=function(){const r=o.apply(this,arguments);try{check();}catch(e){}return r;};}}
try{if(typeof document!=='undefined'&&typeof S!=='undefined'&&typeof todayFx==='function')install();}catch(e){}
return {plan,MIN_WINS,KEEP,TOAST_DELAY};})();
if(typeof module!=='undefined'&&module.exports)module.exports=Clean;
