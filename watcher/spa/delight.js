/* Delight pass: calm, cheap, honest moments. Display only: nothing here reads or changes a price, bet, cap, Pause, setting or
   rule, it fetches nothing and it never wraps the page's request function. It wraps four display functions (liveMoments, faCard,
   rollNums, renderLive), each returning what it always returned; an error in here is swallowed and the page stays as drawn.
   New here: a winning day (the Today profit crosses from nothing or less to above zero between two real consecutive Live
   fetches), a new autopilot lesson (the server's own words and its own dollar note, shown once per lesson on a phone), and a
   one-time count-up of the Live hero figures on the first fresh paint of a page load (never on a refresh, never on a cached
   copy, never on a figure marked data-still, #195). Animation is transform/opacity only (delight.css) and never delays data:
   the real figure is in the aria-label from the first frame (the digits on screen roll up for 420 ms).
   No-motion test mode: add ?nomo=1 to the address (or set localStorage cw_nomo=1) and the page behaves as if the phone asked
   for reduced motion (matchMedia says so, so every module stills itself) and delight.css switches every animation and
   transition off. Playwright's reduced_motion='reduce' works too. The pure parts are exported on Delight and exact-value
   tested by t_delight.py under node. */
const Delight=(()=>{
const GAP_MS=90000,PL_MIN=0.004,COUNT_MS=420,SHOW_MS=5000,COUNT_KEYS=/^h:(kalshi|worth|st|most)$/,SEEN_MAX=12;
// ---- pure parts
/* is the day newly in the green? prev/cur are the Today profit in dollars from two consecutive Live fetches */
function dayPlan(o){o=o||{};if(o.prev==null||o.cur==null)return null;const p=+o.prev,c=+o.cur;
 if(!Number.isFinite(p)||!Number.isFinite(c))return null;
 if(o.hidden)return null;   // reduced motion keeps the words (the toast and the tag); only the motion (confetti, glow) is dropped by the caller
 if(o.prevAt==null||o.now<o.prevAt||o.now-o.prevAt>GAP_MS)return null;   // not two consecutive pictures
 if(!(p<=PL_MIN)||!(c>PL_MIN))return null;                                // only a crossing into profit
 if(!(o.n>0))return null;                                                 // something actually finished today
 if(o.seenDay===o.day)return null;                                        // once per calendar day
 return {text:'Day in the green · +$'+c.toFixed(2)+' today'};}
/* new autopilot lessons. seen = the texts already shown on this phone (null = first look: remember them, say nothing) */
function lessonPlan(seen,log,notes,week){const L=(Array.isArray(log)?log:[]).filter(x=>typeof x==='string'&&x);
 if(!Array.isArray(seen))return {seed:L.slice(0,SEEN_MAX),fresh:[],text:''};
 const fresh=[];L.forEach((t,i)=>{if(!seen.includes(t))fresh.push({t,n:(notes&&notes[i])||''});});
 const keep=L.concat(seen.filter(x=>!L.includes(x))).slice(0,SEEN_MAX);
 if(!fresh.length)return {seed:keep,fresh,text:''};
 const f=fresh[0],more=fresh.length>1?' (+'+(fresh.length-1)+' more)':'';
 const full='Full auto learned something: '+f.t+(f.n?' — '+f.n:'')+more;
 return {seed:keep,fresh,text:(cp=>cp.length>260?cp.slice(0,259).join('').trimEnd()+'…':full)(Array.from(full))};}
/* should this hero figure count up now? once per key per page load, only on a fresh paint, never for a still figure */
function countPlan(o){o=o||{};if(!COUNT_KEYS.test(String(o.key||'')))return false;
 if(String(o.text==null?'':o.text).indexOf('$')>=0)return false;   // owner rule: a dollar amount never counts up; its exact text stays from the first frame
 if(o.counted||o.hadPrev||o.still||o.reduce||o.hidden||!o.fresh)return false;
 return Number.isFinite(+o.v)&&Math.abs(+o.v)>=0.01;}
/* is a win just seen the first one of this calendar day? before = the Live picture from just before it ({today:{won,...},day_today}); day = today's day; seenDay = the day already
   marked this page load. True only when that picture was today's own and showed no win yet, and not already used: the toast then says so. Words only, no money. */
function firstWinPlan(before,day,seenDay){const t=before&&!before.error&&before.today;if(!t||(+t.won||0)!==0)return false;
 if(typeof day!=='string'||!day||(before.day_today&&before.day_today!==day)||seenDay===day)return false;return true;}
const ease=k=>1-Math.pow(1-k,3);
function countAt(v,k){return v*ease(Math.max(0,Math.min(1,k)));}
// ---- page wiring (browser only)
const D={counted:{},prevPl:null,prevAt:null,glowAt:0,glowTxt:''};
const nomo=()=>{try{return /[?&]nomo=1\b/.test(location.search)||localStorage.getItem('cw_nomo')==='1';}catch(e){return false;}};
const reduceNow=()=>{try{return matchMedia('(prefers-reduced-motion: reduce)').matches;}catch(e){return false;}};
const lget=k=>{try{return localStorage.getItem(k);}catch(e){return null;}};
const lset=(k,v)=>{try{localStorage.setItem(k,v);}catch(e){}};
function install(){
 const root=document.documentElement;
 if(nomo()){root.classList.add('nomo');   // no-motion test mode: every module asks matchMedia, so tell them yes
  const mm=window.matchMedia.bind(window);window.matchMedia=q=>{const r=mm(q);if(/prefers-reduced-motion\s*:\s*reduce/.test(String(q))){return {matches:true,media:String(q),addEventListener(){},removeEventListener(){},addListener(){},removeListener(){},onchange:null,dispatchEvent(){return false;}};}return r;};}
 // #213: a page that has just reloaded itself for an update fades in, so a slow load never shows a flash
 try{const o=JSON.parse(sessionStorage.getItem('cw_vrl')||lget('cw_vrl')||'null');if(o&&Date.now()-(+o.at||0)<8000&&!reduceNow()){root.classList.add('dlreload');setTimeout(()=>root.classList.remove('dlreload'),600);}}catch(e){}
 // winning day: wraps liveMoments (already the one place that sees two consecutive real Live fetches)
 if(typeof liveMoments==='function'){const o=liveMoments;liveMoments=function(prev,d){const won0=Object.keys(S.momSeen||{}).filter(k=>k[0]==='w').length;
  const r=o.apply(this,arguments);try{dayMoment(prev,d,won0);}catch(e){}return r;};}
 // a new autopilot lesson: faCard is drawn from fresh Results / Settings data
 if(typeof faCard==='function'){const o=faCard;faCard=function(v,full){try{lessonCheck(v);}catch(e){}return o.apply(this,arguments);};}
 // hero figures count up once
 if(typeof rollNums==='function'){const o=rollNums;rollNums=function(root){let pre=null;try{pre=heroBefore(root);}catch(e){}
  const r=o.apply(this,arguments);try{heroCount(pre);}catch(e){}return r;};}
 // a glow on the hero for a winning day survives Live repaints (its age is passed to css as a negative delay)
 if(typeof renderLive==='function'){const o=renderLive;renderLive=function(){const r=o.apply(this,arguments);try{glowPaint();}catch(e){}try{if(typeof staleNote==='function')staleNote();}catch(e){}return r;};}
 // (#795) a direct redraw of Games / Build / Settings (a poll, a tap) replaces #main and the "older copy" note with it: put it back, the way Results does
 if(typeof renderGames==='function'){const o=renderGames;renderGames=function(){const r=o.apply(this,arguments);try{if(typeof staleNote==='function')staleNote();}catch(e){}return r;};}
 if(typeof renderBuild==='function'){const o=renderBuild;renderBuild=function(){const r=o.apply(this,arguments);try{if(typeof staleNote==='function')staleNote();}catch(e){}return r;};}
 if(typeof renderSettings==='function'){const o=renderSettings;renderSettings=function(){const r=o.apply(this,arguments);try{if(typeof staleNote==='function')staleNote();}catch(e){}return r;};}}
function dayMoment(prev,d,won0){const t=d&&d.today,pt=prev&&prev.today,now=Date.now(),pAt=D.prevAt;D.prevAt=now;
 if(!t||!pt){D.prevPl=t?+t.pl:null;return;}
 const day=new Date().toDateString();
 const plan=dayPlan({prev:pt.pl,cur:t.pl,n:(+t.won||0)+(+t.cashed||0)+(+t.lost||0),prevAt:pAt,now,hidden:document.hidden,reduce:reduceNow(),seenDay:lget('cw_dayup'),day});
 if(!plan)return;lset('cw_dayup',day);
 let bestOn=false;try{bestOn=typeof Record!=='undefined'&&Record.willToast(d);}catch(e){}   // today is also the best day in a week and that toast is coming: it says the bigger thing, so the winning-day words are skipped (the glow and the confetti stay)
 const wonNow=Object.keys(S.momSeen||{}).filter(k=>k[0]==='w').length>won0;   // a big win moment already celebrated on this fetch: no second burst
 D.glowAt=now;D.glowTxt=plan.text;glowPaint();
 if(!wonNow&&!reduceNow()&&typeof Motion4!=='undefined')Motion4.confetti(20,{});   // confetti only: a background refresh gives no haptic (celebrate() would)
 if(wonNow)celebHold(SHOW_MS);   // a win toast went up a moment ago on this same fetch (#192): it holds the slot too
 if(bestOn)return;
 const w=celebWait();S.dayUntil=Math.max(S.dayUntil||0,Date.now()+w+SHOW_MS);   // a score toast arriving later waits behind this one (kept apart from celebUntil so this toast can tell its own hold from the others')
 if(w>0)setTimeout(()=>dayToast(plan.text,0),w);else dayToast(plan.text,0);}
/* (#192) The SPA has one toast slot. The winning-day toast waits until the win, streak and Clean sheet toasts (they hold it with celebHold) have been read, and if one of
   them takes the hold later than this one was queued, it waits again: never swallowed, never swallowing. The words are fixed text, no count-up. */
function dayToast(text,tries){if(S.view!=='live')return;   // only the Live page: Results, Games and Settings have their own things on screen
 const extra=Math.max(0,(S.celebUntil||0)-Date.now());   // another celebration (win, streak, Clean sheet) still holds the slot, or took it after this was queued
 if(extra>100&&tries<8){S.dayUntil=Math.max(S.dayUntil||0,Date.now()+extra+SHOW_MS);setTimeout(()=>dayToast(text,tries+1),extra);return;}
 if(document.hidden||S.view!=='live')return;toast(text,SHOW_MS,'good');}
function glowPaint(){if(!D.glowAt||Date.now()-D.glowAt>1800){return;}const h=document.querySelector('#main .kpis.hero');if(!h||h.classList.contains('dlglow'))return;
 h.style.setProperty('--dlel',(Date.now()-D.glowAt)+'ms');h.classList.add('dlglow');}
function lessonCheck(v){const L=v&&v.lessons;if(!L||L.err||!Array.isArray(L.log))return;
 let seen=null;try{seen=JSON.parse(lget('cw_fa_seen')||'null');}catch(e){}
 const p=lessonPlan(seen,L.log,L.log_notes,L.week);lset('cw_fa_seen',JSON.stringify(p.seed));
 if(p.text&&!document.hidden)setTimeout(()=>toast(p.text,7000,'good',()=>{try{go('settings');}catch(e){}}),0);}
function heroBefore(root){const out=[];(root||document).querySelectorAll('[data-num]').forEach(el=>{const k=el.dataset.num;if(COUNT_KEYS.test(k))out.push({el,k,had:S.nums&&S.nums[k]!=null});});return out;}
function heroCount(pre){if(!pre||!pre.length)return;const hid=document.hidden,red=reduceNow(),fresh=!!(S.liveNet&&S.view==='live');
 pre.forEach(x=>{const el=x.el,v=parseFloat(el.dataset.v);
  if(!countPlan({key:x.k,counted:D.counted[x.k],hadPrev:x.had,still:!!el.dataset.still,reduce:red,hidden:hid,fresh,v,text:el.textContent}))return;
  D.counted[x.k]=1;if(el.classList.contains('fl-up')||el.classList.contains('fl-down'))return;
  const f=el.dataset.f,pre2=el.dataset.pre||'',fin=el.textContent;
  if(!el.getAttribute('aria-label')&&el.parentElement&&!el.closest('[aria-label]'))el.setAttribute('aria-label',fin);   // the real figure, for a screen reader, from the first frame
  const t0=performance.now();const step=t=>{if(!el.isConnected)return;const k=Math.min(1,(t-t0)/COUNT_MS);el.textContent=k<1?pre2+fmtNum(countAt(v,k),f):(el.dataset.v!=null&&Number.isFinite(parseFloat(el.dataset.v))&&parseFloat(el.dataset.v)!==v?pre2+fmtNum(parseFloat(el.dataset.v),f):fin);if(k<1)requestAnimationFrame(step);};requestAnimationFrame(step);});}
try{if(typeof document!=='undefined'&&typeof S!=='undefined'&&typeof renderLive==='function')install();}catch(e){}
return {dayPlan,firstWinPlan,lessonPlan,countPlan,countAt,dayMoment,COUNT_MS,GAP_MS,SEEN_MAX};})();
if(typeof module!=='undefined'&&module.exports)module.exports=Delight;
