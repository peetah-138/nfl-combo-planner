/* Motion package M7: the Live tab and the Your Combos list. Display only: nothing here reads or changes a price, bet, cap, Pause,
   setting or rule, it fetches nothing and it never wraps the page's request function. It reads what the page already drew and
   adds motion on top; an error in here is swallowed and the page stays as drawn. Hooks: loaded after motion6.js, it wraps
   renderLive and load (same promise back, errors pass through), so live.js, common.js and moments.js keep their own logic.
   Only transform and opacity animate (CSS in motion7.css, WAAPI here), on the --dur-* tokens.
   Honest motion: list moves (rows sliding, a new row arriving, a settled row leaving) and every "something just changed" cue
   happen only between two real consecutive fetches (a new S.live object): never on a tap, a filter or an open/close (those
   snap), never after a gap over 90 s or when the earlier picture was stale, never while the page is hidden or in reduced motion;
   cues that imply live data (a leg now winning, a worth-now move, a score pop) also stop when the feed is stale. Numbers are
   always final in the DOM. A win is calm (a soft tint, the payout pill settles, a few dots rise); a loss is sober (grey, a slow
   fade, no colour alarm, no dots, no confetti: moments.js owns the confetti). The pure parts (gate, slide plan, exit plan, leg
   tone, change chip, dots, indicator timing) are exact-value tested by t_motion_m7.py under node. */
const Motion7=(()=>{
const GAP_MS=90000;                 // a longer silence between two fetches is a gap: snap, replay nothing (same as M2/M3)
const BAR_MS=700;                   // the updating bar shows only for a fetch that takes longer than this
const MAX_SLIDE=16,MAX_DOTS=6;
const CHIP_MIN=.10,CHIP_REL=.02;    // a worth-now chip needs a move of at least 10 cents and 2% of the old value
const FX_MS={hit:900,lead:700,trail:420,chip:1100};
// How long a settled row stays on screen at its old place before it fades (ms). These are the visible-hold fractions of the
// ghost animations in motion7.css (win 1.44 s at 72%, loss 1.08 s at 60%, cashed 0.9 s at 50%, a plain leave has no hold).
const HOLD={win:1040,loss:650,cash:450,leave:0};
const num=v=>(v==null||v===''||isNaN(+v))?null:+v;
const clamp=(v,a,b)=>Math.max(a,Math.min(b,v));

/* ---- pure logic ------------------------------------------------------------------------------------------------------------ */
// Decorative motion needs a visible page and no reduced-motion setting; a cue that implies live data also needs a fresh feed.
function gate(c){c=c||{};if(c.reduce||c.hidden)return false;return c.live?!c.stale:true;}
// Two fetches are consecutive when the earlier one is known, was not stale, and is no more than 90 s old (and the clock did not go back).
function snapOk(prevAt,now,prevStale){return prevAt!=null&&!prevStale&&now>=prevAt&&(now-prevAt)<=GAP_MS;}
// A list move plays only when the page got a NEW picture (a new object), not when it repainted the same one.
function isFetch(prevRef,nextRef){return prevRef!=null&&nextRef!=null&&prevRef!==nextRef;}
// A row that moved: invert by the distance (old top minus new top), over a time that grows with it (200-460 ms), after an optional hold.
function slideMs(dy){return Math.round(clamp(200+Math.abs(dy)*.3,200,460));}
function slidePlan(oldTop,newTop,delay){const a=num(oldTop),b=num(newTop);if(a==null||b==null)return null;const dy=Math.round(a-b);if(Math.abs(dy)<2)return null;
 return {dy,ms:slideMs(dy),delay:Math.max(0,Math.round(num(delay)||0))};}
function slideFrames(dy){return [{transform:'translateY('+Math.round(dy)+'px)'},{transform:'none'}];}
// How a combo left the Riding list: it won, it lost, it was cashed out (or it just left the view).
function exitKind(prevGroup,nextGroup){if(prevGroup!=='pending')return null;return nextGroup==='won'?'win':nextGroup==='lost'?'loss':nextGroup==='cashed'?'cash':null;}
function holdFor(kind){return HOLD[kind]==null?0:HOLD[kind];}
// What a leg did between two real pictures: it hit, it missed, it took the lead (now winning), it fell behind (now losing).
// A lead settles green; a miss and a fall behind only dim (sober). Only the four live states count as a lead or a fall.
function legTone(a,b){if(!a||!b)return '';if(a.res!=='yes'&&b.res==='yes')return 'hit';if(a.res!=='no'&&b.res==='no')return 'miss';if(a.res||b.res)return '';
 const live=c=>c==='up'||c==='down'||c==='live';if(!live(a.cls)||!live(b.cls))return '';
 if(b.cls==='up'&&a.cls!=='up')return 'lead';if(b.cls==='down'&&a.cls!=='down')return 'trail';return '';}
// The little change chip beside a combo's worth-now: a gain is green, a drop is a calm grey (no red). Only a real move.
function chipPlan(old,next){const a=num(old),b=num(next);if(a==null||b==null)return null;const c=Math.round((b-a)*100);
 if(Math.abs(c)<Math.round(CHIP_MIN*100)||Math.abs(b-a)<CHIP_REL*Math.abs(a))return null;
 return {tone:c>0?'up':'calm',text:(c>0?'+':'\u2212')+'$'+(Math.abs(c)/100).toLocaleString('en-US',{minimumFractionDigits:2,maximumFractionDigits:2})};}
// A few soft dots that rise from a won payout: n (at most 6) in a fan, 40 ms apart. Not confetti.
function dotPlan(n){n=Math.max(0,Math.min(MAX_DOTS,Math.round(+n||0)));const out=[];
 for(let i=0;i<n;i++){const a=(-150+(n>1?120*i/(n-1):60))*Math.PI/180,r=24+(i%2)*10;out.push({dx:Math.round(Math.cos(a)*r),dy:Math.round(Math.sin(a)*r),delay:i*40});}return out;}
// The updating bar: only a fetch that is still going after 700 ms, never with the network down.
function barShow(elapsed,down){return !down&&num(elapsed)!=null&&elapsed>=BAR_MS;}
// Numbers must not roll across a gap: when the picture before was stale or old, the Live number memory is dropped so the next
// paint shows the new values without a roll. Returns the keys it dropped.
const NUM_KEYS=/^(h:|o:|p:|oc:|sc:|w:)/;
function snapNums(nums,ok){const gone=[];if(ok||!nums)return gone;Object.keys(nums).forEach(k=>{if(NUM_KEYS.test(k)){gone.push(k);delete nums[k];}});return gone;}
// Entrance stagger for a list or a skeleton hand-over: index -> delay in ms, or null past the sixth.
function stagDelay(i){return i>=0&&i<6?i*30:null;}

/* ---- page side ------------------------------------------------------------------------------------------------------------- */
const reduceNow=()=>typeof matchMedia==='function'&&matchMedia('(prefers-reduced-motion: reduce)').matches;
const downNow=()=>{try{return typeof netIsDown==='function'&&netIsDown();}catch(e){return true;}};
const staleNow=()=>{try{return typeof lvStale==='function'?lvStale():true;}catch(e){return true;}};
const st=()=>{S.m7=S.m7||{ref:null,at:null,stale:true,key:null,rows:{},groups:{},legs:{},nums:{},gsc:{},fx:{},ghosts:0};return S.m7;};
const okNow=live=>gate({reduce:reduceNow(),hidden:!!document.hidden,live:!!live,stale:live?staleNow():false});
const EASE='cubic-bezier(.2,.8,.2,1)',POP='cubic-bezier(.2,.9,.25,1.12)';
const q=v=>String(v==null?'':v).replace(/["\\]/g,'\\$&');
function anim(el,frames,opt){try{return el&&el.animate?el.animate(frames,opt):null;}catch(e){return null;}}
function boxes(m){const o={};m.querySelectorAll('.trow[data-key]').forEach(e=>{const r=e.getBoundingClientRect();o[e.dataset.key]={el:e,top:r.top,left:r.left,w:r.width,h:r.height};});return o;}
const viewKey=()=>String(S.filter)+'|'+JSON.stringify(S.sf||{});

function before(){if(S.view!=='live')return null;const m=document.getElementById('main');if(!m)return null;const s=st();
 // A new picture after a gap or a stale one: forget the Live number memory so rollNums shows the new values without a roll.
 if(S.live&&s.ref&&s.ref!==S.live&&!snapOk(s.at,Date.now(),s.stale)){try{snapNums(S.nums,false);}catch(e){}}
 return {m,rows:boxes(m),skel:!!m.querySelector('.skel,.hsk,[aria-busy="true"]'),first:m.firstElementChild};}

// A settled combo's old row, kept on screen above the page (so the list repaint cannot wipe it) while it settles and fades.
function ghostLayer(){let g=document.getElementById('m7gl');if(!g){g=document.createElement('div');g.id='m7gl';g.setAttribute('aria-hidden','true');document.body.appendChild(g);}return g;}
function makeGhost(box,kind,c){const lay=ghostLayer(),g=document.createElement('div'),row=box.el;
 g.className='tbl m7g '+kind;g.style.cssText='left:'+Math.round(box.left+scrollX)+'px;top:'+Math.round(box.top+scrollY)+'px;width:'+Math.round(box.w)+'px;min-height:'+Math.round(box.h)+'px';
 row.classList.remove('lvhot','lvwin','lvloss','burst','rowpop');g.appendChild(row);
 try{if(c){const lg=row.querySelector('.legs');if(lg&&typeof legTags==='function')lg.innerHTML=legTags(c.legs||[]);
  const v=row.querySelector('.verdict');
  if(v&&typeof plOf==='function'&&typeof lsm==='function'){const pl=plOf(c);
   v.className='verdict pl '+(kind==='win'?'won':'cashed');
   v.innerHTML='<b>'+lsm(pl)+'</b><small>'+(kind==='win'?'<span class="m7ck">\u2713</span> Won':kind==='cash'?'Cashed out':'Lost')+'</small>';
   if(kind==='loss')row.querySelectorAll('.offer').forEach(e=>e.remove());}}}catch(e){}   /* #726: a lost bet says Lost and shows no old worth-now */
 if(kind==='win'){const d=document.createElement('span');d.className='m7dots';dotPlan(MAX_DOTS).forEach(p=>{const i=document.createElement('i');
   i.style.cssText='--dx:'+p.dx+'px;--dy:'+p.dy+'px;animation-delay:'+(200+p.delay)+'ms';d.appendChild(i);});g.appendChild(d);}
 lay.appendChild(g);const s=st();s.ghosts++;let done=false;const fin=()=>{if(done)return;done=true;g.remove();s.ghosts=Math.max(0,s.ghosts-1);};
 g.addEventListener('animationend',e=>{if(e.target===g)fin();});setTimeout(fin,2400);return g;}

function after(pre){const m=document.getElementById('main'),d=S.live;if(!pre||!m)return;const s=st(),now=Date.now();
 if(!d||d.error){s.ref=null;return;}
 if(pre.rows&&Object.keys(pre.rows).length&&Object.values(pre.rows).some(b=>b.el.isConnected))return;   // nothing was repainted (a finger on a chart): nothing to do
 const fetched=isFetch(s.ref,d),stale=staleNow(),prevAt=s.at,prevStale=s.stale,key=viewKey();
 const consec=fetched&&snapOk(prevAt,now,prevStale)&&s.key===key,calm=okNow(false),live=okNow(true)&&!stale;
 const cs=d.combos||[],byT={};cs.forEach(c=>{byT[c.t]=c;});
 const rows=boxes(m);
 // 1. a repaint after a skeleton: the first blocks settle in 30 ms apart (the page was empty, so nothing else moves)
 if(pre.skel&&calm){[].slice.call(m.children).slice(0,6).forEach((e,i)=>anim(e,[{opacity:0,transform:'translateY(8px)'},{opacity:1,transform:'none'}],{duration:320,delay:i*30,easing:EASE,fill:'backwards'}));}
 // 2. the filter or sort changed: the rows swap with a short crossfade (no slide: it is a different list)
 else if(s.key!=null&&s.key!==key&&calm){let i=0;Object.keys(rows).forEach(k=>{const dl=stagDelay(i++);if(dl!=null)anim(rows[k].el,[{opacity:0,transform:'translateY(6px)'},{opacity:1,transform:'none'}],{duration:220,delay:dl,easing:EASE,fill:'backwards'});});}
 // 3. a real new picture: rows that moved slide to their new place, new rows arrive, settled rows stay a moment and fade
 else if(consec&&calm&&Object.keys(pre.rows).length){
  let hold=0;const gone=[];
  Object.keys(pre.rows).forEach(k=>{if(rows[k]||k.slice(0,2)!=='c:')return;const t=k.slice(2),c=byT[t],kind=exitKind(s.groups[t],c&&c.group);if(kind){gone.push([k,kind,c]);hold=Math.max(hold,holdFor(kind));}});
  let n=0;Object.keys(rows).forEach(k=>{const a=pre.rows[k],b=rows[k];if(n>=MAX_SLIDE)return;
   if(a){const p=slidePlan(a.top,b.top,hold);if(p){n++;anim(b.el,slideFrames(p.dy),{duration:p.ms,delay:p.delay,easing:EASE,fill:'backwards'});}}
   else{n++;anim(b.el,[{opacity:0,transform:'translateY(10px)'},{opacity:1,transform:'none'}],{duration:320,delay:hold,easing:EASE,fill:'backwards'});}});
  gone.forEach(([k,kind,c])=>{try{makeGhost(pre.rows[k],kind,c);}catch(e){}});}
 // 4. leg cues, worth-now chips and score pops: only between two real pictures and only on a fresh feed
 try{cues(m,s,d,byT,consec&&live,now);}catch(e){}
 try{applyFx(m,s,now);}catch(e){}
 // the pictures for next time: the legs, groups and numbers as they are now
 const grp={},legs={};cs.forEach(c=>{grp[c.t]=c.group||'';(c.legs||[]).forEach(l=>{legs[c.t+'|'+(l.ticker||'')]={cls:typeof legCls==='function'?legCls(l):'',res:l.res||''};});});
 s.groups=grp;s.legs=legs;s.key=key;
 if(fetched||s.ref==null){s.at=now;s.stale=stale;}
 s.ref=d;}

function cues(m,s,d,byT,ok,now){
 // legs: a hit settles (the check pops), a lead settles green, a fall behind or a miss only dims
 if(ok){Object.keys(s.legs).length&&Object.keys(s.legs).forEach(k=>{});
  (d.combos||[]).forEach(c=>(c.legs||[]).forEach(l=>{const k=c.t+'|'+(l.ticker||''),a=s.legs[k];if(!a)return;
   const t=legTone(a,{cls:typeof legCls==='function'?legCls(l):'',res:l.res||''});if(!t||t==='miss'&&false)return;
   const fx='l:'+k+'|'+t;if(s.fx[fx])return;s.fx[fx]={kind:t,sel:'.trow[data-key="c:'+q(c.t)+'"] .leg[data-lk="'+q(l.ticker||'')+'"]',at:now,ms:FX_MS[t]||FX_MS.trail};
   /* #726: no buzz here; a haptic belongs to a tap, and a leg hit lands from a refresh */}));}
 // worth-now: a change chip beside the number when it moved by a real amount, from the displayed value itself
 m.querySelectorAll('.trow[data-key^="c:"] .offer b[data-num]').forEach(b=>{const nk=b.dataset.num,v=parseFloat(b.dataset.v);if(isNaN(v))return;const old=s.nums[nk];s.nums[nk]=v;
  if(!ok)return;const p=chipPlan(old,v);if(!p)return;const row=b.closest('.trow');if(!row)return;
  s.fx['c:'+nk]={kind:'chip',tone:p.tone,text:p.text,sel:'.trow[data-key="'+q(row.dataset.key)+'"] .offer',at:now,ms:FX_MS.chip};});
 // "Games you need": the score pops when it moved
 m.querySelectorAll('.side .g[data-t]').forEach(g=>{const e=g.querySelector('.e b'),t=g.dataset.t;if(!e)return;const was=s.gsc[t];s.gsc[t]=e.textContent;
  if(ok&&was!=null&&was!==e.textContent)anim(e,[{transform:'scale(.9)',opacity:.4},{transform:'scale(1.12)',opacity:1,offset:.5},{transform:'none'}],{duration:420,easing:POP});});}

// Effects last a moment but the page repaints every few seconds, so they are kept with a start time and put back on the new
// elements after each repaint, from where they were (a negative delay), until they have played out.
function applyFx(m,s,now){Object.keys(s.fx).forEach(k=>{const f=s.fx[k],age=now-f.at;if(age>=f.ms){delete s.fx[k];return;}
  const el=m.querySelector(f.sel);if(!el)return;el.style.animationDelay='-'+age+'ms';
  if(f.kind==='chip'){if(!el.querySelector('.m7d')){const i=document.createElement('i');i.className='m7d '+f.tone;i.setAttribute('aria-hidden','true');i.textContent=f.text;i.style.animationDelay='-'+age+'ms';el.appendChild(i);}
   if(f.tone==='up')el.classList.add('m7up');}
  else{el.classList.add('m7'+f.kind);
   if(f.kind==='hit'){const tn=el.firstChild;if(tn&&tn.nodeType===3&&tn.nodeValue.charAt(0)==='\u2713'&&!el.querySelector('.m7ck')){const i=document.createElement('i');i.className='m7ck';i.textContent='\u2713';tn.nodeValue=tn.nodeValue.slice(1);el.insertBefore(i,tn);}}}});}

// The updating bar: a thin sweep under the top bar while a fetch of the tab on show is still going after 700 ms. It does not show
// with the network down (that would look like activity), pauses with a hidden page, and is a still faint line in reduced motion.
function bar(){let b=document.getElementById('m7bar');if(!b){const t=document.querySelector('.top');if(!t)return null;b=document.createElement('i');b.id='m7bar';b.setAttribute('aria-hidden','true');b.innerHTML='<i></i>';t.appendChild(b);}return b;}
function busyStart(v){if(v!==S.view)return null;const t0=Date.now(),tok={t0,on:false,h:null};
 tok.h=setTimeout(()=>{if(barShow(Date.now()-t0,downNow())&&!document.hidden&&v===S.view){const b=bar();if(b){tok.on=true;S.m7=S.m7||st();S.m7.busy=(S.m7.busy||0)+1;document.documentElement.classList.add('m7busy');}}},BAR_MS);return tok;}
function busyEnd(tok){if(!tok)return;clearTimeout(tok.h);if(tok.on){const s=st();s.busy=Math.max(0,(s.busy||0)-1);if(!s.busy)document.documentElement.classList.remove('m7busy');}}

function install(){
 // Function declarations are globals; rebinding the global name is how M3, M4 and M6 hook, so do the same.
 if(typeof renderLive==='function'){const o=renderLive;renderLive=function(){let pre=null;try{pre=before();}catch(e){}
  const r=o.apply(this,arguments);if(pre){try{after(pre);}catch(e){}}return r;};}
 // load: the same promise goes back untouched (a failure still reaches its callers); this only times the fetch for the bar.
 if(typeof load==='function'){const o=load;load=function(v){let tok=null;try{tok=busyStart(v);}catch(e){}
  const p=o.apply(this,arguments);try{Promise.resolve(p).then(()=>busyEnd(tok),()=>busyEnd(tok));}catch(e){busyEnd(tok);}return p;};}
 // Loops (the bar, the dots) stop while the page is hidden.
 document.addEventListener('visibilitychange',()=>{try{document.documentElement.classList.toggle('m7hide',document.hidden);}catch(e){}});}
try{if(typeof document!=='undefined'&&typeof renderLive==='function')install();}catch(e){}
return {gate,snapOk,isFetch,slideMs,slidePlan,slideFrames,exitKind,holdFor,legTone,chipPlan,dotPlan,barShow,snapNums,stagDelay,GAP_MS,BAR_MS,HOLD,FX_MS};
})();
if(typeof module!=='undefined'&&module.exports)module.exports=Motion7;
