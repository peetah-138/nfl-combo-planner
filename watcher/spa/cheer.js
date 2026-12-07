/* Cheers (motion polish 4): celebrations for things that REALLY changed since the phone last looked, remembered on the phone (localStorage
   cw_cheer) so a reload never replays one. Display only: nothing here reads or changes a price, bet, cap, Pause, setting or rule, it fetches
   nothing, never wraps the page's request function and adds no haptic (a refresh gives no buzz). It wraps renderLive and faCard (each returns
   what it returned; an error in here is swallowed and the page stays as drawn).
   What cheers: a combo that WON while the page was closed or away (a quiet ring and sparks on its row, one toast), a leg that landed while
   away (a pop and a few sparks on that leg), today / this week's profit passing a milestone (a glow on the hero and one toast), the first
   win / first green week this phone has seen (that same event, a little bigger, never a second one) and a Full auto step landing (sparks on
   its status tag). Never for a loss, a stale picture, a hidden tab or the first look ever (that one only seeds the memory).
   Honest by design: the money in a toast is static text (a dollar amount never counts up); the effects are see-through overlays that take
   no taps and never cover a number; with reduced motion or data-motion=off you still get the words, never the motion.
   One celebration per event: every effect claims its element (Motion.claim 'cheer'), and every event key is stored once it has been shown.
   The pure parts are exported on Cheer and exact-value tested by t_motion_polish4.py under node. */
const Cheer=(()=>{
const GAP_MS=90000,BASE_MAX_MS=36*3600000,FIRED_MAX=80,MAX_LEGS=3,MAX_WINS=2;
const DAY_STEPS=[10,25,50,100,250,500],WEEK_STEPS=[25,100,250,500,1000],ZERO=0.004;
const n0=v=>{if(v===null||v===undefined||v==='')return null;const x=+v;return Number.isFinite(x)?x:null;};
// ---- pure parts
/* the picture remembered for next time: every leg's result, every combo's group, today's and the week's profit */
function snap(d,now,day,wk){const legs={},grp={};((d&&d.combos)||[]).forEach(c=>{grp[c.t]=c.group||'';(c.legs||[]).forEach(l=>{legs[c.t+'|'+(l.ticker||'')]=l.res||'';});});
 return {at:now,day,wk,grp,legs};}   // (r160) no money figures are stored on the phone: milestones are remembered as fired keys only
/* what landed since the remembered picture: wins (pending -> won) and legs (not yes -> yes while the combo still waits). base null = nothing to compare. */
function catchPlan(base,d,o){o=o||{};const out={wins:[],legs:[]};
 if(!base||!d||d.error||!base.at||o.now-base.at>BASE_MAX_MS||o.now<base.at)return out;
 const fired=o.fired||[];
 ((d.combos)||[]).forEach(c=>{if(base.grp[c.t]==='pending'&&c.group==='won'){if(!fired.includes('w:'+c.t))out.wins.push({t:c.t});return;}
  if(c.group!=='pending')return;
  (c.legs||[]).forEach(l=>{const k=c.t+'|'+(l.ticker||''),was=base.legs[k];
   if(was!==undefined&&was!=='yes'&&l.res==='yes'&&!fired.includes('l:'+k))out.legs.push({t:c.t,lk:l.ticker||'',k});});});
 out.wins=out.wins.slice(0,MAX_WINS);out.legs=out.legs.slice(0,MAX_LEGS);return out;}
/* the highest milestone newly passed. kind 'day' | 'week'; prev/cur are profits in dollars (null = unknown: nothing); fired = keys already shown.
   A day's zero crossing belongs to the existing "Day in the green" moment, so only steps here; a week also gets its own zero crossing. */
function milestonePlan(o){o=o||{};const p=n0(o.prev),c=n0(o.cur);if(p==null||c==null||!(c>p))return null;
 const steps=o.kind==='week'?WEEK_STEPS:DAY_STEPS,fired=o.fired||[],id=o.id||'';
 let hit=null;steps.forEach(s=>{if(p<s&&c>=s&&!fired.includes('m:'+o.kind+':'+id+':'+s))hit=s;});
 if(hit!=null)return {key:'m:'+o.kind+':'+id+':'+hit,step:hit,text:(o.kind==='week'?'This week passed +$':'Today passed +$')+hit};
 if(o.kind==='week'&&p<=ZERO&&c>ZERO&&!fired.includes('m:week:'+id+':0'))return {key:'m:week:'+id+':0',step:0,text:'Week in the green'};
 return null;}
/* milestones without remembering any profit: the keys of every step the profit is already at or over (fired or not), and the highest one not yet shown.
   A first look seeds them (nothing celebrates); later the highest unfired step at or under the profit fires once and all the lower ones are marked too. */
function milestoneKeys(kind,cur,id){const c=n0(cur);if(c==null)return [];const steps=kind==='week'?WEEK_STEPS:DAY_STEPS,out=[];
 steps.forEach(s=>{if(c>=s)out.push('m:'+kind+':'+id+':'+s);});if(kind==='week'&&c>ZERO)out.push('m:week:'+id+':0');return out;}
function milestoneNow(o){o=o||{};const c=n0(o.cur);if(c==null)return null;const fired=o.fired||[],id=o.id||'',keys=milestoneKeys(o.kind,c,id).filter(k=>!fired.includes(k));
 if(!keys.length)return null;const steps=o.kind==='week'?WEEK_STEPS:DAY_STEPS;let hit=null;steps.forEach(s=>{if(keys.includes('m:'+o.kind+':'+id+':'+s))hit=s;});
 if(hit!=null)return {key:'m:'+o.kind+':'+id+':'+hit,step:hit,keys,text:(o.kind==='week'?'This week passed +$':'Today passed +$')+hit};
 return {key:'m:week:'+id+':0',step:0,keys,text:'Week in the green'};}
/* a first of its kind: true only the first time (firsts = {kind:1}) */
function firstPlan(kind,firsts){return !(firsts&&firsts[kind]);}
/* the cheer for a first: the words change, the event stays one */
function firstText(kind,name){return kind==='win'?'First win on this phone'+(name?' · '+name:''):kind==='week'?'First week in the green on this phone':'';}
/* may a cheer show now? words need a visible tab and a fresh picture; motion also needs motion allowed */
function gate(o){o=o||{};const words=!o.hidden&&!o.stale&&!!o.fresh;return {words,motion:words&&!o.reduce&&!o.off};}
/* is this paint a catch-up (the first fresh one of the page load, or after a gap)? consecutive pictures belong to the live moments */
function isCatchUp(lastAt,now){return lastAt==null||now-lastAt>GAP_MS||now<lastAt;}
function pushFired(list,keys){keys=Array.from(new Set(keys||[]));const a=(Array.isArray(list)?list:[]).filter(x=>!keys.includes(x)).concat(keys);return a.slice(-FIRED_MAX);}
function weekId(t){const d=new Date(t),w=(d.getDay()+6)%7;d.setHours(0,0,0,0);d.setDate(d.getDate()-w);return d.getFullYear()+'-'+(d.getMonth()+1)+'-'+d.getDate();}
function dayId(t){const d=new Date(t);return d.getFullYear()+'-'+(d.getMonth()+1)+'-'+d.getDate();}

// ---- page wiring (browser only)
const D={lastAt:null};
const lget=k=>{try{return localStorage.getItem(k);}catch(e){return null;}};
const lset=(k,v)=>{try{localStorage.setItem(k,v);}catch(e){}};
const stale=()=>{try{return typeof lvStale==='function'?lvStale():true;}catch(e){return true;}};
const reduceNow=()=>{try{return matchMedia('(prefers-reduced-motion: reduce)').matches;}catch(e){return false;}};
const offNow=()=>{try{return document.documentElement.dataset.motion==='off';}catch(e){return false;}};
const esc1=t=>(typeof CSS!=='undefined'&&CSS.escape)?CSS.escape(t):String(t).replace(/["\\'\]\[]/g,'\\$&');
function mem(){let o=null;try{o=JSON.parse(lget('cw_cheer')||'null');}catch(e){}if(!o||typeof o!=='object')return {fired:[],firsts:{},base:null};
 if(o.base&&typeof o.base==='object'){delete o.base.dpl;delete o.base.wpl;}return o;}   // old versions stored today's / the week's profit: dropped on load, never written back
function save(m){lset('cw_cheer',JSON.stringify(m));}
/* play one effect on one element once: claimed so nothing else animates it, removed when done */
function play(el,cls,ms,sp){if(!el||typeof Motion==='undefined'||reduceNow()||offNow()||document.hidden||!Motion.claim(el,'cheer',ms+200))return false;
 el.classList.add(cls);setTimeout(()=>{try{el.classList.remove(cls);}catch(e){}},ms);
 if(sp&&typeof Motion4!=='undefined')Motion4.sparks(el,sp);return true;}
function say(text){try{if(typeof celebHold==='function')celebHold(5000);if(typeof toast==='function')toast(text,5000,'good');}catch(e){}}
function paint(){const d=S.live;if(!d||d.error||S.view!=='live'||!S.liveNet)return;
 const g=gate({hidden:document.hidden,stale:stale(),fresh:true,reduce:reduceNow(),off:offNow()});if(!g.words)return;
 const now=Date.now(),m=mem(),catchUp=isCatchUp(D.lastAt,now),day=dayId(now),wk=weekId(now);D.lastAt=now;
 const base=m.base,fired=m.fired||[],firsts=m.firsts||{},newKeys=[];let text='',tone=null,big=false;
 const cp=catchUp?catchPlan(base,d,{now,fired}):{wins:[],legs:[]};
 // a win the page already celebrated live this visit is not celebrated again
 const seen=S.momSeen||{};cp.wins=cp.wins.filter(w=>{if(seen['w:'+w.t]){newKeys.push('w:'+w.t);return false;}return true;});
 const combo=t=>((d.combos)||[]).find(c=>c.t===t);
 cp.wins.forEach(w=>{const c=combo(w.t);if(!c)return;newKeys.push('w:'+w.t);S.momSeen=S.momSeen||{};S.momSeen['w:'+w.t]=1;
  const nm=typeof momName==='function'?momName(c):(c.label||''),first=firstPlan('win',firsts);
  if(!text){text=first?firstText('win',nm):`${nm} won · +${typeof money==='function'?money((c.pays||0)-(c.cost||0)):''}`;if(first){firsts.win=1;big=true;}}
  setTimeout(()=>play(document.querySelector('.trow[data-t="'+esc1(w.t)+'"]')||[...document.querySelectorAll('#main .lchips .chip')].find(b=>/Settled/.test(b.textContent)),'chw',1400,10),700);});
 cp.legs.forEach(l=>{newKeys.push('l:'+l.k);
  setTimeout(()=>play(document.querySelector('.trow[data-t="'+esc1(l.t)+'"] .leg[data-lk="'+esc1(l.lk)+'"]'),'chl',1200,6),700);});
 if(!text&&cp.legs.length)text=cp.legs.length===1?'A leg landed while you were away':cp.legs.length+' legs landed while you were away';
 // milestones: any real paint (consecutive too), against the remembered profit of the same day / week
 let ms=null;
 if(base&&now-base.at<=BASE_MAX_MS){
  const dcur=d.today?n0(d.today.pl):null,wcur=n0(d.week_pl);
  ms=milestoneNow({kind:'day',cur:dcur,fired,id:day})||milestoneNow({kind:'week',cur:wcur,fired,id:wk});
  if(ms)milestoneKeys('day',dcur,day).concat(milestoneKeys('week',wcur,wk)).forEach(k=>{if(k!==ms.key&&!fired.includes(k)&&newKeys.indexOf(k)<0)newKeys.push(k);});}   // one toast per look: the other kind's steps passed now are marked, not queued for the next paint
 else{const dcur=d.today?n0(d.today.pl):null,wcur=n0(d.week_pl);   // first look (or after a long gap): only remember where things stand, never celebrate
  milestoneKeys('day',dcur,day).concat(milestoneKeys('week',wcur,wk)).forEach(k=>{if(!fired.includes(k))newKeys.push(k);});}
 if(ms){ms.keys.forEach(k=>{if(k!==ms.key)newKeys.push(k);});newKeys.push(ms.key);const wkFirst=ms.step===0&&firstPlan('week',firsts);
  if(wkFirst){firsts.week=1;big=true;}
  if(!cp.wins.length){text=wkFirst?firstText('week'):ms.text;}   // a win's words win; the milestone still glows
  setTimeout(()=>{const h=document.querySelector('#main .kpis.hero');if(h&&!h.classList.contains('dlglow'))play(h,'chm',1600,10);
   if(big||ms.step>=100)try{if(g.motion&&typeof Motion4!=='undefined')Motion4.confetti(18,{});}catch(e){}},500);}
 if(newKeys.length||text){m.fired=pushFired(fired,newKeys);m.firsts=firsts;}
 m.base=snap(d,now,day,wk);save(m);
 if(text)say(text);}
// a Full auto step landing (the card says so with data-fap); sparks on its status tag, once per card
function faSparks(){const c=document.querySelector('#fa[data-fap]');if(!c)return;play(c.querySelector('h3 .tag'),'chf',1000,6);}
function install(){
 if(typeof renderLive==='function'){const o=renderLive;renderLive=function(){const r=o.apply(this,arguments);try{paint();}catch(e){}return r;};}
 if(typeof faCard==='function'){const o=faCard;faCard=function(){const h=o.apply(this,arguments);try{setTimeout(faSparks,60);}catch(e){}return h;};}}
try{if(typeof document!=='undefined'&&typeof S!=='undefined'&&typeof renderLive==='function')install();}catch(e){}
return {snap,catchPlan,milestonePlan,milestoneKeys,milestoneNow,firstPlan,firstText,gate,isCatchUp,pushFired,weekId,dayId,DAY_STEPS,WEEK_STEPS,GAP_MS,BASE_MAX_MS,FIRED_MAX,MAX_LEGS,MAX_WINS};})();
if(typeof module!=='undefined'&&module.exports)module.exports=Cheer;
