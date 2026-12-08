/* Spectacular pass (issue #172; display only): nothing here reads or changes a price, bet, cap, Pause, setting or rule, it fetches
   nothing and never wraps the page's request function. It wraps one display function (renderLive), which returns what it always
   returned; an error in here is swallowed and the page stays as drawn.
   Two live effects, both drawn AFTER the Live screen paints from what is already on it:
   1. A leg-progress strip along the bottom edge of every waiting combo with three or more legs (the full-slate combo has many). One
      small segment per leg (24 at most, a bigger slate is bucketed): green won, red lost, amber live, grey waiting. It is absolutely
      positioned inside the row, so it moves nothing. The first time a combo is seen on a page load its segments tick in one after
      another; when a leg lands the segment springs and glows once. No number anywhere, and no dollar amount ever counts up.
   2. A live-score pulse: when a leg's score changes between two real pictures its chip gets one soft amber ring.
   Gated by Motion.ok({live:true,stale}) (reduced motion, the data-motion=off kill switch, a hidden tab and a stale feed all give the
   final state with no animation), claimed with Motion.claim, transform and opacity only, 6 pulses per paint at most.
   The pure parts are exported on Spectacular and exact-value tested by t_spectacular.py under node. */
const Spectacular=(()=>{
const MAX_SEG=24,MIN_LEGS=3,STAG_MS=28,MAX_PULSE=6,MAX_REVEAL=6,SEEN_MAX=80;   // MAX_REVEAL (#173): at most this many combos play the tick-in on one paint (a long slate lands calmly)
// ---- pure parts
/* one leg's state word: won, lost, live (under way), or idle (waiting) */
function legState(l){l=l||{};return l.res==='yes'?'won':l.res==='no'?'lost':l.state==='live'?'live':'idle';}
/* the segments for a combo's legs: one per leg up to MAX_SEG, otherwise legs are bucketed evenly. A bucket is won only when every leg in it
   won, lost if any lost, live if any is live or some (not all) won, else idle. Returns an array of state words. */
function segPlan(legs){const L=Array.isArray(legs)?legs:[],n=L.length;if(n<MIN_LEGS)return [];
 const st=L.map(legState);if(n<=MAX_SEG)return st;
 const out=[];for(let i=0;i<MAX_SEG;i++){const a=Math.floor(i*n/MAX_SEG),b=Math.max(a+1,Math.floor((i+1)*n/MAX_SEG)),g=st.slice(a,b);
  out.push(g.every(x=>x==='won')?'won':g.includes('lost')?'lost':(g.includes('live')||g.includes('won'))?'live':'idle');}
 return out;}
/* what to animate when a strip is drawn. prev = the words from the last paint of this combo (undefined the first time on this page load),
   next = the words now. reveal: tick every segment in, first sight only. hits: indexes that just became won (a leg landed), only when the
   strip is the same length as before. */
function diffPlan(prev,next){const N=Array.isArray(next)?next:[];if(!N.length)return {reveal:false,hits:[]};
 if(!Array.isArray(prev))return {reveal:true,hits:[]};
 const hits=[];if(prev.length===N.length)N.forEach((s,i)=>{if(s==='won'&&prev[i]!=='won')hits.push(i);});
 return {reveal:false,hits};}
/* the delay of each segment's tick-in: 28 ms apart, so the whole strip lands inside 24 x 28 = 672 ms */
function tickDelays(n){const N=Math.max(0,Math.min(MAX_SEG,Math.floor(+n||0))),o=[];for(let i=0;i<N;i++)o.push(i*STAG_MS);return o;}
/* the score text of a leg chip ("27-24" with an en dash) or '' when it shows none */
function scoreOf(text){const m=/(\d+)\u2013(\d+)/.exec(String(text==null?'':text));return m?m[1]+'\u2013'+m[2]:'';}
/* did a leg's score really change between two pictures of the same leg? first sight (prev null) and a score that vanished never pulse */
function scoreChanged(prev,next){const p=scoreOf(prev),n=scoreOf(next);return prev!=null&&p!==''&&n!==''&&p!==n;}
// ---- page wiring (browser only)
const reduceNow=()=>{try{return matchMedia('(prefers-reduced-motion: reduce)').matches;}catch(e){return false;}};
const stale=()=>{try{return typeof lvStale==='function'?lvStale():true;}catch(e){return true;}};
const HOLD_MS=1300,seg=new Map(),sc=new Map(),born=new Map();   // per page load: combo -> segment words last drawn; leg -> score text last seen (never stored)
function remember(m,k,v){m.delete(k);m.set(k,v);while(m.size>SEEN_MAX*4)m.delete(m.keys().next().value);}
function strip(words,plan,go,el_ms){const el=document.createElement('i');el.className='spx-prog'+(go&&plan.reveal?' rev':'');el.setAttribute('aria-hidden','true');if(el_ms>0)el.style.setProperty('--e',Math.round(el_ms)+'ms');
 const d=tickDelays(words.length);
 words.forEach((w,i)=>{const b=document.createElement('b');b.className='s '+w+(go&&plan.hits.includes(i)?' hit':'');b.style.setProperty('--d',d[i]+'ms');el.appendChild(b);});
 return el;}
function dress(){const m=document.getElementById('main'),d=S.live;if(!m||!d||d.error||S.view!=='live')return;
 const go=typeof Motion!=='undefined'&&Motion.ok({live:true,stale:stale()}),by={};(d.combos||[]).forEach(c=>{by[c.t]=c;});
 let pulses=0,revealed=0;
 m.querySelectorAll('.trow[data-key^="c:"]').forEach(r=>{const c=by[r.dataset.t];if(!c)return;
  const old=r.querySelector(':scope>.spx-prog');if(old)old.remove();
  if(c.group==='pending'){const words=segPlan(c.legs);
   if(words.length){const plan=diffPlan(seg.get(c.t),words);if(go)remember(seg,c.t,words);
    if(plan.reveal){if(revealed>=MAX_REVEAL)plan.reveal=false;else revealed++;}   // the rest draw in their final state
    /* the Live screen rebuilds its rows on every paint, so an animation still running when the next paint lands is carried over to it */
    const b=born.get(c.t),now=Date.now(),ela=b&&now-b.t<HOLD_MS?now-b.t:0;   // elapsed: the redrawn strip resumes where the old one was (negative delay)
    if(b&&now-b.t<HOLD_MS){plan.reveal=plan.reveal||b.rev;b.hits.forEach(i=>{if(i<words.length&&!plan.hits.includes(i))plan.hits.push(i);});}
    if(plan.reveal||plan.hits.length)born.set(c.t,{t:b&&now-b.t<HOLD_MS?b.t:now,rev:plan.reveal,hits:plan.hits.slice()});else born.delete(c.t);
    r.appendChild(strip(words,plan,go,ela));}}
  r.querySelectorAll('.leg[data-lk]').forEach(e=>{const k=c.t+'|'+e.dataset.lk,was=sc.get(k),now=e.textContent;remember(sc,k,now);
   if(go&&pulses<MAX_PULSE&&scoreChanged(was,now)&&!/\b(lvhit|lvmiss|chl)\b/.test(e.className)&&Motion.claim(e,'spx',1000)){
    pulses++;e.classList.add('spxp');setTimeout(()=>{try{e.classList.remove('spxp');}catch(x){}},900);}});});}
function install(){if(typeof renderLive!=='function')return;const o=renderLive;
 renderLive=function(){const r=o.apply(this,arguments);try{dress();}catch(e){}return r;};}
try{if(typeof document!=='undefined'&&typeof S!=='undefined'&&typeof renderLive==='function')install();}catch(e){}
return {legState,segPlan,diffPlan,tickDelays,scoreOf,scoreChanged,MAX_SEG,MIN_LEGS,STAG_MS,MAX_PULSE,MAX_REVEAL};})();
if(typeof module!=='undefined'&&module.exports)module.exports=Spectacular;
