/* Motion round 3, package 2: Build and approve. Display only: nothing here reads or changes a price, stake, payout, balance, P/L, cap,
   Pause or Full-auto state, it fetches nothing, and it never waits on an animation (Approve, Add and Buy run first and unchanged; the
   motion is drawn afterwards from what the page already put in the DOM, so every number is at its true value at first paint).
   It wraps renderBuild, okSheet, closeModal and go (the same wrap pattern as motion6.js), every hook in try/catch: an error here leaves
   the page exactly as drawn. Only transform and opacity animate (Web Animations, no class left behind), on the Motion tokens, and only
   when Motion.ok() says so (not with reduced motion, not with data-motion=off, not in a hidden tab, not when the link is down).
   What it adds on the Build screen:
   - FLIP: when a render moves a bet, a combo card or a section header (a card grew because a price came in, a section folded or
     opened, a card left), it slides from where it was to where it is, translate only, no height tween.
   - Enter and leave: a card or bet that is new after the first paint rises in (first six, 30 ms apart, never below 60% opacity so it can
     be tapped mid-flight); one that is gone fades out as a ghost copy (aria-hidden, no pointer events) while the list closes the gap.
   - Chip pop-ins: a filter chip that appears, and the status tag on a bet when its state changes (Buying now to Bought), pop once.
   - Lock-in: after the Approved / Added / Bought sheet is closed, the panel gets one green ring flash, its chance ring pops and the
     bets settle in six steps (light haptic comes from the sheet itself). Nothing waits on it.
   - Bought signature: on top of the ring, a green check stamp lands on the card (a quick spring in, a hold, a fade, 1.4 s in all), the card
     gives one small lift, and a bought combo gets a light confetti puff. The stamp ignores taps (pointer-events:none), is created only after
     the confirmation sheet has closed, and the confirmation text, money info and every sell / approve action are already on screen and live.
   - One owner per entrance: before animating a bet or card it claims it (Motion.claim, data-mown=mbuild); one the page's own stagger already
     owns is left alone, and the stagger's css steps aside for one this file owns.
   The pure parts (keys, shifts, timings, diffs, gates) are exact-value tested by t_motion_build.py under node. */
const Mbuild=(()=>{
const MAX=6,STAG=30,GHOSTS=4,MOVE_MIN=2,LOCK_MS=300000;
const clamp=(v,a,b)=>Math.max(a,Math.min(b,v));
const num=v=>(v==null||v===''||isNaN(+v))?null:+v;

/* ---- pure logic ------------------------------------------------------------------------------------------------------------ */
// One animation key per thing that can move: a panel bet, a combo card or a section header. null when there is no id to key on.
function keyOf(kind,id){return id==null||id===''?null:kind+':'+id;}
// How far an element must be shifted so it starts where it was: old minus new position, whole pixels, 0 when it barely moved or
// when the move is far bigger than the screen (a rebuilt page, not a move).
function shiftOf(oldTop,newTop,vh){const a=num(oldTop),b=num(newTop);if(a==null||b==null)return 0;const d=Math.round(a-b);
 if(Math.abs(d)<MOVE_MIN)return 0;if(vh&&Math.abs(d)>vh*1.5)return 0;return d;}
// A move takes longer for a longer distance, never under 180 ms nor over 360 ms.
function moveMs(dy){return Math.round(clamp(160+Math.abs(+dy||0)*.3,180,360));}
// Entrance stagger: index to delay in ms, or null past the sixth (those just appear).
function enterDelay(i){return i>=0&&i<MAX?i*STAG:null;}
// Which keys are new after this render and which are gone. prev is the keys before (null on the first paint of a scene: nothing is new).
function diff(prev,next){if(!prev)return {enter:[],leave:[]};const p=new Set(prev),n=new Set(next);
 return {enter:next.filter(k=>!p.has(k)),leave:prev.filter(k=>!n.has(k))};}
// Chip keys that are new compared with the last render of this scene (first six); none on the first paint.
function newChips(prev,next){if(!prev)return [];const p=new Set(prev);return next.filter(k=>!p.has(k)).slice(0,MAX);}
// A bet's status tag pops only when it changed from a real earlier tag to a different one.
function tagChanged(prev,next){const a=String(prev==null?'':prev).trim(),b=String(next==null?'':next).trim();return !!a&&!!b&&a!==b;}
// Which sheet title arms the lock-in. Approved and Added mean the panel; Bought means one combo card. A failure sheet never does.
function lockKind(title,bad){if(bad)return null;const t=String(title==null?'':title).trim().toLowerCase();
 return t==='approved'||t==='added'?'panel':t==='bought'?'card':null;}
// The lock-in is still wanted: armed, not older than five minutes.
function lockLive(lock,now){return !!lock&&!!lock.kind&&(+now-+lock.t)>=0&&(+now-+lock.t)<LOCK_MS;}
// Where the ghost of a leaving element goes: only when it was on screen, at most GHOSTS of them.
function ghostable(top,h,vh){const t=num(top),hh=num(h);return t!=null&&hh!=null&&hh>0&&t+hh>0&&t<(+vh||0);}
// The same scene means the same view, league and panel tab: a change of any of them is a new screen, not a change on this one.
function sceneOf(s){s=s||{};return [s.view,s.lg,s.pview].join('|');}

/* ---- page side ------------------------------------------------------------------------------------------------------------- */
const EASE=(typeof Motion!=='undefined'&&Motion.EASE)||{out:'cubic-bezier(.22,.8,.24,1)',in:'cubic-bezier(.4,0,1,1)',spring:'cubic-bezier(.2,.9,.25,1.12)'};
const Dm=(typeof Motion!=='undefined'&&Motion.D)||{d1:120,d2:200,d3:320,c1:600,c2:1000,c3:1400};
const down=()=>{try{return typeof netIsDown==='function'&&netIsDown();}catch(e){return true;}};
const okNow=()=>{try{return typeof Motion!=='undefined'&&Motion.ok({live:true,stale:down()});}catch(e){return false;}};
const st=()=>{S.mb=S.mb||{scene:null,chips:null,tags:null,lock:null};return S.mb;};
const anim=(el,fr,o)=>{try{return el.animate?el.animate(fr,o):null;}catch(e){return null;}};
const own=e=>typeof Motion==='undefined'||!Motion.claim||Motion.claim(e,'mbuild');   // one owner per entrance
const scene=()=>sceneOf({view:S.view,lg:S.lg,pview:S.pview});
const SEL='.pitem[data-pid],.ccard[data-i],.sech[data-k]';
const keyEl=e=>e.dataset.pid!=null&&e.classList.contains('pitem')?keyOf('p',e.dataset.pid):e.classList.contains('ccard')?keyOf('c',e.dataset.i):keyOf('h',e.dataset.k);

// Measure every keyed element (page coordinates for the move, viewport box for a ghost) and the chips and tags.
function snap(root){root=root||document.getElementById('main');const sy=window.scrollY||0,vh=window.innerHeight||0,map=new Map();
 [].slice.call(root.querySelectorAll(SEL)).forEach(e=>{const k=keyEl(e);if(!k||map.has(k))return;const r=e.getBoundingClientRect();
  map.set(k,{el:e,top:r.top+sy,vt:r.top,vl:r.left,w:r.width,h:r.height});});
 const chips=[],seen={};[].slice.call(root.querySelectorAll('.chip')).forEach(c=>{const t=(c.textContent||'').trim();seen[t]=(seen[t]||0)+1;chips.push(t+'#'+seen[t]);});
 const tags={};[].slice.call(root.querySelectorAll('.pitem[data-pid]')).forEach(e=>{const t=[].slice.call(e.querySelectorAll('.ps .tag')).map(x=>x.textContent.trim()).join('|');if(t)tags[e.dataset.pid]=t;});
 return {map,chips,tags,sy,vh};}

function ghost(g){const c=g.el.cloneNode(true);c.removeAttribute('id');[].slice.call(c.querySelectorAll('[id]')).forEach(x=>x.removeAttribute('id'));
 [].slice.call(c.querySelectorAll('button,a,input,select,[onclick]')).forEach(x=>{x.removeAttribute('onclick');x.tabIndex=-1;});
 c.setAttribute('aria-hidden','true');c.setAttribute('inert','');c.classList.add('mbl-ghost');
 c.style.left=g.vl+'px';c.style.top=g.vt+'px';c.style.width=g.w+'px';c.style.height=g.h+'px';document.body.appendChild(c);
 const gone=()=>{try{c.remove();}catch(e){}};
 const a=anim(c,[{opacity:1,transform:'none'},{opacity:0,transform:'translateX(14px)'}],{duration:Math.round(Dm.d3*.6),easing:EASE.in,fill:'forwards'});
 if(a)a.onfinish=gone;else gone();setTimeout(gone,Dm.d3+200);}

// After a render: slide what moved, rise in what is new, fade out what is gone, pop new chips and changed tags.
function after(pre,root){root=root||document.getElementById('main');if(!pre||!root||!okNow())return false;
 const now=snap(root),d=diff([...pre.map.keys()],[...now.map.keys()]),vh=now.vh;let n=0;
 const fresh=pre.map.size===0;   // the earlier picture was a skeleton or empty: real data arriving is the page's own fade (motion6), not a second entrance here
 now.map.forEach((a,k)=>{const b=pre.map.get(k);if(!b)return;const dy=shiftOf(b.top,a.top,vh);if(!dy)return;
  if(anim(a.el,[{transform:'translateY('+dy+'px)'},{transform:'none'}],{duration:moveMs(dy),easing:EASE.out,fill:'backwards'}))n++;});
 (fresh?[]:d.enter).slice(0,MAX).forEach((k,i)=>{const a=now.map.get(k),dl=enterDelay(i);if(!a||dl==null)return;
  if(!own(a.el))return;
  if(anim(a.el,[{opacity:.6,transform:'translateY(10px)'},{opacity:1,transform:'none'}],{duration:Dm.d3,delay:dl,easing:EASE.spring,fill:'backwards'}))n++;});
 let gh=0;d.leave.forEach(k=>{const g=pre.map.get(k);if(!g||gh>=GHOSTS||!ghostable(g.vt,g.h,vh))return;try{ghost(g);gh++;n++;}catch(e){}});
 (fresh?[]:newChips(pre.chips,now.chips)).forEach(key=>{const t=key.replace(/#\d+$/,''),o=+(/#(\d+)$/.exec(key)||[0,1])[1];
  const c=[].slice.call(root.querySelectorAll('.chip')).filter(x=>(x.textContent||'').trim()===t)[o-1];if(c&&Motion.pop(c))n++;});
 Object.keys(now.tags).forEach(pid=>{if(!tagChanged(pre.tags[pid],now.tags[pid]))return;
  const e=[].slice.call(root.querySelectorAll('.pitem[data-pid]')).filter(x=>x.dataset.pid===pid)[0];if(!e)return;
  [].slice.call(e.querySelectorAll('.ps .tag')).slice(0,2).forEach(t=>{if(Motion.pop(t))n++;});});
 return n>0;}

// The lock-in: one green ring flash over the panel card, its chance ring pops, the bets settle in steps.
function playLock(kind,root){root=root||document.getElementById('main');if(!root||!okNow())return false;
 const host=kind==='panel'?root.querySelector('.card.panel'):root.querySelector('.ccard[data-bought]');if(!host)return false;
 const ring=document.createElement('i');ring.className='mbl-ring';ring.setAttribute('aria-hidden','true');host.classList.add('mbl-host');host.appendChild(ring);
 const done=()=>{try{ring.remove();}catch(e){}};   // the host keeps position:relative until the stamp has finished too (below)
 setTimeout(()=>{try{host.classList.remove('mbl-host');}catch(e){}},Dm.c3+350);
 const a=anim(ring,[{opacity:0,transform:'scale(.985)'},{opacity:1,transform:'scale(1)',offset:.28},{opacity:0,transform:'scale(1.006)'}],{duration:Dm.c2,easing:EASE.out,fill:'both'});
 if(a)a.onfinish=done;else done();setTimeout(done,Dm.c2+300);
 if(kind==='panel'){const pr=host.querySelector('.pring');if(pr)Motion.pop(pr);
  [].slice.call(host.querySelectorAll('.pitem')).slice(0,MAX).forEach((e,i)=>own(e)&&anim(e,[{opacity:.75,transform:'translateY(6px)'},{opacity:1,transform:'none'}],{duration:Dm.d3,delay:i*STAG,easing:EASE.spring,fill:'backwards'}));
  [].slice.call(host.querySelectorAll('.pitem .ps .tag.good')).slice(0,MAX).forEach(t=>Motion.pop(t));}
 stamp(host,kind);
 return true;}
// The Bought signature: a check stamp lands on the card, the card lifts once, a bought combo gets a light confetti puff. Display only.
function stampPlan(kind){return {stamp:kind==='card'||kind==='panel',lift:kind==='card',confetti:kind==='card'?16:0,ms:Dm.c3};}
function stamp(host,kind){const p=stampPlan(kind);if(!p.stamp)return false;
 const s=document.createElement('i');s.className='mbl-stamp';s.setAttribute('aria-hidden','true');s.textContent='\u2713';host.appendChild(s);
 const done=()=>{try{s.remove();}catch(e){}};
 const a=anim(s,[{opacity:0,transform:'scale(.3) rotate(-14deg)'},{opacity:1,transform:'scale(1.18) rotate(0deg)',offset:.22,easing:EASE.spring},{opacity:1,transform:'scale(1)',offset:.4},{opacity:1,transform:'scale(1)',offset:.78},{opacity:0,transform:'scale(.96)'}],{duration:p.ms,easing:EASE.out,fill:'both'});
 if(a)a.onfinish=done;else done();setTimeout(done,p.ms+300);
 if(p.lift&&own(host))anim(host,[{transform:'scale(1)'},{transform:'scale(1.014)',offset:.35},{transform:'scale(1)'}],{duration:Dm.d3+Dm.d2,easing:EASE.out});
 if(p.confetti&&typeof Motion4!=='undefined'&&Motion4.confetti){try{Motion4.confetti(p.confetti,{});}catch(e){}}
 return true;}
function lockNow(){const s=st();if(!lockLive(s.lock,Date.now())){s.lock=null;return false;}
 const m=document.getElementById('modal');if(m&&m.classList.contains('on'))return false;   // the sheet is still up: play when it closes
 const k=s.lock.kind;let ok=false;try{ok=playLock(k);}catch(e){}if(ok||!okNow())s.lock=null;return ok;}

function install(){
 if(typeof renderBuild==='function'){const o=renderBuild;renderBuild=function(){let pre=null;
   try{if(S.view==='build'){const s=st(),m=document.getElementById('main');if(m&&s.scene===scene()&&okNow()){pre=snap(m);}}}catch(e){}
   const r=o.apply(this,arguments);
   try{const s=st();s.scene=S.view==='build'?scene():null;if(pre)after(pre);lockNow();}catch(e){}
   return r;};}
 // a different tab is a different screen: the next Build paint is a first paint, not a change
 if(typeof go==='function'){const o=go;go=function(){try{st().scene=null;}catch(e){}return o.apply(this,arguments);};}
 if(typeof okSheet==='function'){const o=okSheet;okSheet=function(title,amt,sub,bad){const r=o.apply(this,arguments);
   try{const k=lockKind(title,bad);if(k)st().lock={kind:k,t:Date.now()};}catch(e){}return r;};}
 if(typeof closeModal==='function'){const o=closeModal;closeModal=function(){const r=o.apply(this,arguments);
   try{if(st().lock)requestAnimationFrame(()=>{try{lockNow();}catch(e){}});}catch(e){}return r;};}}
try{if(typeof document!=='undefined'&&typeof renderBuild==='function')install();}catch(e){}
return {keyOf,shiftOf,moveMs,enterDelay,diff,newChips,tagChanged,lockKind,lockLive,ghostable,sceneOf,stampPlan,snap,after,playLock,MAX,STAG,GHOSTS};
})();
if(typeof module!=='undefined'&&module.exports)module.exports=Mbuild;
