/* Motion package M6: Build, Settings and the self-tuning (knobs) cards. Display only: nothing here reads or changes a price, bet,
   cap, Pause, setting or rule, and it fetches nothing. It reads what the page already drew and adds motion on top; an error in
   here is swallowed and the page stays as drawn. Hooks: loaded after motion5.js, it wraps renderBuild, renderSettings,
   renderResults, pick, stkSet, setv, saved, sShow and segInd, so build.js, settings.js, stake.js, knobs.js and common.js keep their
   own logic. Only transform and opacity animate (CSS in motion6.css, WAAPI here), on the --dur-* tokens. Rules: a number rolls
   only when a real new value arrives (never on first sight, never while the page is hidden, offline or in reduced motion); a gain
   gets a small lift, a drop stays sober (a short dim, no colour alarm); a step the self-tuning took is an arrow with no win or
   loss colour (a step is not a result); numbers are always final in the DOM. The pure parts (roll, fly, fold timing, tones,
   arrows, sparkline) are exact-value tested by t_motion_m6.py under node. */
const Motion6=(()=>{
const MAX_STAG=6,STAG_MS=30;
const num=v=>(v==null||v===''||isNaN(+v))?null:+v;
const clamp=(v,a,b)=>Math.max(a,Math.min(b,v));

/* ---- pure logic ------------------------------------------------------------------------------------------------------------ */
// Decorative motion needs a visible page and no reduced-motion setting; motion that implies live data also needs a working link.
function gate(c){c=c||{};if(c.reduce||c.hidden)return false;return c.live?!c.stale:true;}
const easeOut=t=>1-Math.pow(1-clamp(t,0,1),3);   // numbers never overshoot
// A price or edge number rolls from its old value to the new one only between two real values (not the first sight), when it
// moved by at least half of its last shown digit, and when motion is allowed. Longer for a bigger move, never over 600 ms.
function rollPlan(old,next,dec,ok){const a=num(old),b=num(next);if(!ok||a==null||b==null)return null;const d=Math.max(0,Math.min(3,+dec||0));
 const step=Math.pow(10,-d);if(Math.abs(b-a)<step/2)return null;
 return {from:a,to:b,dir:b>a?'up':'down',ms:Math.round(clamp(280+Math.abs(b-a)*10,280,600))};}
function rollText(from,to,t,dec){const d=Math.max(0,Math.min(3,+dec||0));if(t>=1)return (+to).toFixed(d);return (+from+(+to-+from)*easeOut(t)).toFixed(d);}
// How a number change feels: up is a small lift, down is sober (dim only), same is nothing.
const rollTone=dir=>dir==='up'?'lift':dir==='down'?'dim':'';
// Add-to-slip: a dot flies from the tapped pick to the slip bar. Duration grows a little with the distance; the arc lifts it.
function flyPlan(a,b){if(!a||!b||num(a.x)==null||num(a.y)==null||num(b.x)==null||num(b.y)==null)return null;
 const dx=Math.round(b.x-a.x),dy=Math.round(b.y-a.y),dist=Math.hypot(dx,dy);if(dist<8)return null;
 return {dx,dy,lift:Math.round(clamp(dist*.2,16,64)),ms:Math.round(clamp(360+dist*.25,360,620))};}
// The stake stepper: the amount ticks up for a bigger amount and down for a smaller one.
function stepDir(old,next){const a=num(old),b=num(next);if(a==null||b==null||Math.abs(a-b)<.005)return null;return b>a?'up':'down';}
// A Settings section opens or closes with the measured height of its body: the sections below slide by that distance, over a time
// that grows with it (a short section is quick, a long one eases for longer), never under 180 ms or over 420 ms.
function foldMs(h){const v=num(h);if(v==null||v<=0)return 0;return Math.round(clamp(120+v*.4,180,420));}
function foldFrames(dy){const d=Math.round(+dy||0);return d?[{transform:'translateY('+d+'px)'},{transform:'none'}]:null;}
// The saved tick: what the "Saved" label is doing right now.
function savedTone(t,c){if(c==='ok')return 'ok';t=String(t==null?'':t);if(/^\s*Not saved/i.test(t))return 'fail';if(/Saving/i.test(t))return 'saving';return '';}
// A number out of a shown value such as "45¢", "$1,250" or "1.5x" (the first one), or null.
function numOf(s){const m=/-?\d[\d,]*\.?\d*/.exec(String(s==null?'':s));if(!m)return null;const v=parseFloat(m[0].replace(/,/g,''));return isFinite(v)?v:null;}
// The arrow on a self-tuning step: which way it moved. No colour for good or bad: a step is not a result.
function arrowDir(from,to){const a=numOf(from),b=numOf(to);if(a==null||b==null)return null;return b>a?'up':b<a?'down':'flat';}
// A knob's value history from its change rows (newest first, as shown): oldest value, then each new value. Only a real history of
// at least two steps (three values) is drawn; one step is just the arrow.
function seriesFromChanges(rows){const rs=(rows||[]).filter(r=>r&&numOf(r.from)!=null&&numOf(r.to)!=null).slice().reverse();if(rs.length<2)return [];
 return [numOf(rs[0].from)].concat(rs.map(r=>numOf(r.to)));}
// Sparkline points in a w x h box with pad on every side: oldest left, newest right. A flat series is a middle line.
function sparkPoints(vals,w,h,pad){const v=(vals||[]).filter(x=>num(x)!=null);if(v.length<2)return '';pad=pad==null?2:pad;const lo=Math.min.apply(null,v),hi=Math.max.apply(null,v),rg=hi-lo;
 const r=x=>Math.round(x*10)/10;return v.map((y,i)=>r(pad+(w-2*pad)*i/(v.length-1))+','+r(rg?pad+(h-2*pad)*(1-(y-lo)/rg):h/2)).join(' ');}
// The "Undo last change" chip pops once for each new thing it undoes (keyed by its words), never on every repaint.
function undoPop(prevKey,key){const k=String(key==null?'':key).trim();return !!k&&k!==prevKey;}
// Entrance stagger: index -> delay in ms, or null past the sixth.
function stagDelay(i){return i>=0&&i<MAX_STAG?i*STAG_MS:null;}
// The confidence meter refills only when its value really moved and motion is on.
function meterFrom(old,next,ok){const a=num(old),b=num(next);if(!ok||a==null||b==null)return null;return Math.abs(a-b)>.004?a:null;}

/* ---- page side ------------------------------------------------------------------------------------------------------------- */
const reduceNow=()=>typeof matchMedia==='function'&&matchMedia('(prefers-reduced-motion: reduce)').matches;
const down=()=>{try{return typeof netIsDown==='function'&&netIsDown();}catch(e){return true;}};
const st=()=>{S.m6=S.m6||{nums:{},meter:{},seen:{},undo:{},seg:null};return S.m6;};
const okNow=live=>gate({reduce:reduceNow(),hidden:!!document.hidden,live:!!live,stale:down()});
const EASE='cubic-bezier(.2,.8,.2,1)',POP='cubic-bezier(.2,.9,.25,1.12)';
function anim(el,frames,opt){try{return el.animate?el.animate(frames,opt):null;}catch(e){return null;}}
// Selector-safe text for an attribute value (a ticker or setting key), so an odd character can never break a query.
function cssEsc(v){v=String(v);return typeof CSS!=='undefined'&&CSS.escape?CSS.escape(v):v.replace(/["\\'\]\[]/g,'\\$&');}
function once(el,cls,ms){if(!el)return;el.classList.remove(cls);void el.offsetWidth;el.classList.add(cls);setTimeout(()=>el.classList.remove(cls),ms||900);}
function before(m){return {first:!!(typeof S!=='undefined'&&S.entered),hadSkel:!!(m&&m.querySelector('[aria-busy="true"],.skel,.hsk,.ansk'))};}

// Build prices and edges: a number that changes rolls to its new value (frame by frame) with a lift for a gain and a dim for a drop.
function rollEdges(root){const s=st(),ok=okNow(true);
 root.querySelectorAll('[data-m6e]').forEach(el=>{const k=el.dataset.m6e,v=parseFloat(el.dataset.v),d=+el.dataset.d||0;if(isNaN(v))return;const old=s.nums[k];s.nums[k]=v;
  const p=rollPlan(old,v,d,ok);if(!p)return;
  // the one shared flash (Motion.tick) and the one count overlay (Motion.count): the text is the true value from the first frame
  if(typeof Motion!=='undefined'){Motion.tick(el,p.dir==='up'?'up':'down');Motion.count(el,p.to,{from:p.from,ms:p.ms,fmt:x=>(+x).toFixed(d)});return;}
  once(el,'m6'+rollTone(p.dir),p.ms+300);});}

// The confidence meter under each pick: it fills in on the first paint, and refills from the old level when its value moves.
function meters(m,pre){const s=st(),first=(pre.first||pre.hadSkel)&&okNow(false);
 m.querySelectorAll('.pickbtn[data-t]').forEach((b,i)=>{const t=b.dataset.t,w=parseFloat(b.style.getPropertyValue('--w')),was=s.meter[t];s.meter[t]=w;
  const f=meterFrom(was,w,okNow(true));
  if(f!=null){b.style.setProperty('--w0',String(f));once(b,'m6refill',800);}
  else if(first){const d=stagDelay(i);b.style.setProperty('--m6i',(d==null?MAX_STAG*STAG_MS:d)+'ms');once(b,'m6fill',900);}});}

function afterBuild(pre){const m=document.getElementById('main');if(!m)return;
 const reduce=reduceNow(),hidden=!!document.hidden;
 m.querySelectorAll('.cgrid,.panel-items,.board,.plist').forEach(b=>b.classList.add('m6st'));
 try{rollEdges(m);}catch(e){}
 try{meters(m,pre);}catch(e){}
 if(!reduce&&!hidden&&(pre.first||pre.hadSkel)){
  m.querySelectorAll('.empty').forEach(e=>once(e,'m6soft',700));
  if(pre.hadSkel)[].slice.call(m.children).forEach(e=>once(e,'m6fade',700));}
 try{undoChip(m);}catch(e){}}

// Add to slip: a dot flies from the tapped pick to the slip bar, which pops when it lands.
function fly(from){if(!from||reduceNow()||document.hidden)return;
 const bar=document.querySelector('.slipbar');if(!bar)return;const r=bar.getBoundingClientRect();
 const p=flyPlan({x:from.x,y:from.y},{x:r.left+Math.min(40,r.width/2),y:r.top+Math.min(26,r.height/2)});if(!p)return;
 const d=document.createElement('i');d.className='m6fly';d.setAttribute('aria-hidden','true');d.style.left=from.x-7+'px';d.style.top=from.y-7+'px';document.body.appendChild(d);
 const done=()=>{d.remove();anim(bar,[{transform:'scale(1)'},{transform:'scale(1.035)',offset:.4},{transform:'scale(1)'}],{duration:260,easing:POP});};
 const a=anim(d,[{transform:'translate(0,0) scale(1)',opacity:.95},{transform:'translate('+Math.round(p.dx*.5)+'px,'+Math.round(p.dy*.5-p.lift)+'px) scale(1.15)',opacity:1,offset:.5},
  {transform:'translate('+p.dx+'px,'+p.dy+'px) scale(.45)',opacity:.2}],{duration:p.ms,easing:EASE,fill:'forwards'});
 if(a)a.onfinish=done;else done();setTimeout(()=>{if(d.isConnected)d.remove();},p.ms+400);}

// The stake stepper: the amount slides a few pixels up or down in the direction it moved.
function tick(key,old){const e=document.querySelector('.stk[data-sk="'+cssEsc(key)+'"] .stkh b');if(!e||reduceNow()||document.hidden)return;
 const d=stepDir(old,parseFloat(e.dataset.v));if(!d)return;
 anim(e,[{transform:'translateY('+(d==='up'?'55%':'-55%')+')',opacity:.25},{transform:'none',opacity:1}],{duration:260,easing:POP});}

// Settings: the "Saved" tick is a ring that pulses once and a check that pops; "Not saved" just settles, grey, no shake.
function paintSaved(t,c){const e=document.getElementById('saved');if(!e)return;const tone=savedTone(t,c);e.classList.remove('m6ok','m6bad');
 if(tone==='ok'){const tk=document.createElement('span');tk.className='m6tick';tk.setAttribute('aria-hidden','true');tk.innerHTML='<svg viewBox="0 0 20 20"><circle cx="10" cy="10" r="9"/><path d="M5.8 10.4l2.8 2.8 5.6-5.8"/></svg>';e.textContent='';e.appendChild(tk);e.appendChild(document.createTextNode(' '+String(t)));if(okNow(false))once(e,'m6ok',900);}
 else if(tone==='fail'&&okNow(false))once(e,'m6bad',900);}

// A setting just changed: its row gets a short wash of colour that fades (a child element, so nothing in the row moves).
function highlightRow(row){if(!row||!okNow(false))return;const w=document.createElement('i');w.className='m6wash';w.setAttribute('aria-hidden','true');row.classList.add('m6row');row.appendChild(w);
 const gone=()=>{w.remove();row.classList.remove('m6row');};const a=anim(w,[{opacity:0},{opacity:1,offset:.18},{opacity:0}],{duration:1400,easing:EASE});if(a)a.onfinish=gone;else gone();setTimeout(gone,1700);}
function rowFor(k){try{const kk=cssEsc(k),q='.srow [onchange*="\''+kk+'\'"],.srow [onclick*="\''+kk+'\'"]';const e=document.querySelector(q);return e?e.closest('.srow'):null;}catch(e){return null;}}

// The "Undo last change" chip pops once for each new thing it can undo.
function undoChip(m){const s=st();m.querySelectorAll('.fabtns').forEach(f=>{const b=f.querySelector('.btn'),t=f.querySelector('.m');if(!b)return;const key=t?t.textContent:'undo';
 if(undoPop(s.undo.k,key)){s.undo.k=String(key).trim();if(okNow(false))once(b,'m6pop',600);}});}

// Self-tuning cards: each step gets an arrow that nudges once (no win or loss colour), a knob with two or more steps gets a drawn
// sparkline of its values, and a change made since the card was last opened gets a wash.
function knobs(m){const rows=[].slice.call(m.querySelectorAll('.ksc[data-k]'));if(!rows.length)return;const s=st(),ok=okNow(false),by={};
 rows.forEach(r=>{const b=r.querySelector('b');if(!b||r.querySelector('.m6arr'))return;const mt=/^(.*?):\s*(.+?)\s*→\s*(.+)$/.exec(b.textContent||'');if(!mt)return;
  const dir=arrowDir(mt[2],mt[3]);(by[r.dataset.k]=by[r.dataset.k]||[]).push({from:mt[2],to:mt[3],row:r});
  if(!dir||dir==='flat')return;const a=document.createElement('i');a.className='m6arr '+dir;a.setAttribute('aria-hidden','true');a.textContent=dir==='up'?'▲':'▼';b.insertBefore(a,b.firstChild);
  const key=r.dataset.k+'|'+mt[2]+'|'+mt[3];if(!s.seen[key]){s.seen[key]=1;if(ok)a.classList.add('m6go');}});
 Object.keys(by).forEach(k=>{const list=by[k],ser=seriesFromChanges(list);if(!ser.length)return;const row=list[0].row;if(row.querySelector('.m6spark'))return;
  const pts=sparkPoints(ser,56,16,2);if(!pts)return;const last=pts.split(' ').pop().split(',');
  const sp=document.createElement('span');sp.className='m6spark'+(ok?' m6draw':'');sp.setAttribute('role','img');sp.setAttribute('aria-label','Value history: '+ser.join(', '));
  sp.innerHTML='<svg viewBox="0 0 56 16" preserveAspectRatio="none"><polyline points="'+pts+'" fill="none" vector-effect="non-scaling-stroke"/></svg><i style="left:'+last[0]+'px;top:'+last[1]+'px"></i>';
  const fl=row.firstElementChild;if(fl)fl.appendChild(sp);});
 rows.forEach(r=>{if(r.querySelector('.tag.good')&&ok&&!r.classList.contains('m6seen')){r.classList.add('m6seen');highlightRow(r);}});}

function afterSettings(){const m=document.getElementById('main');if(!m)return;try{undoChip(m);}catch(e){}try{knobs(m);}catch(e){}}
function afterResults(){const m=document.getElementById('main');if(!m)return;try{knobs(m);}catch(e){}try{undoChip(m);}catch(e){}}

// A section opens or closes: the sections below slide from where they were to where they are (transform only), over a time set by
// the measured height of the body. The body itself fades and rises a few pixels on open.
function foldWrap(orig,id,o){const c=document.getElementById('s-'+id),ok=c&&okNow(false)&&!(typeof S!=='undefined'&&S.sq);
 if(!ok)return orig.apply(this,[].slice.call(arguments,1));
 const sibs=[].slice.call(document.querySelectorAll('.scard')).filter(x=>x!==c&&(c.compareDocumentPosition(x)&4)),tops=sibs.map(x=>x.getBoundingClientRect().top);
 const h0=c.getBoundingClientRect().height;
 const r=orig.apply(this,[].slice.call(arguments,1));
 const h1=c.getBoundingClientRect().height,ms=foldMs(Math.abs(h1-h0));if(!ms)return r;
 sibs.forEach((x,i)=>{const f=foldFrames(tops[i]-x.getBoundingClientRect().top);if(f)anim(x,f,{duration:ms,easing:EASE});});
 const fin=c.querySelector('.fold>.fin');if(o&&fin)anim(fin,[{transform:'translateY(-8px)',opacity:0},{transform:'none',opacity:1}],{duration:ms,easing:EASE});
 return r;}

// The segmented control's thumb slides by transform: after the page placed it, it plays from its old box to the new one.
function thumb(prev){const now=(typeof S!=='undefined'&&S.segs)||{};if(!prev||!okNow(false))return;
 document.querySelectorAll('.seg,.ant').forEach((sg,k)=>{const ind=sg.querySelector(':scope>.segind');if(!ind)return;const key=sg.dataset.k||(sg.className+':'+k),a=prev[key],b=now[key];
  if(!a||!b||(a.left===b.left&&a.top===b.top&&a.width===b.width))return;
  anim(ind,[{transformOrigin:'0 0',transform:'translate('+(a.left-b.left)+'px,'+(a.top-b.top)+'px) scale('+(a.width/(b.width||1))+','+(a.height/(b.height||1))+')'},{transformOrigin:'0 0',transform:'none'}],{duration:320,easing:POP});});}

function install(){
 // Function declarations are globals; rebinding the global name is how M3 and M4 hook, so do the same.
 if(typeof renderBuild==='function'){const o=renderBuild;renderBuild=function(){let pre=null;try{pre=before(document.getElementById('main'));}catch(e){}
  const r=o.apply(this,arguments);if(pre){try{afterBuild(pre);}catch(e){}}return r;};}
 if(typeof renderSettings==='function'){const o=renderSettings;renderSettings=function(){const r=o.apply(this,arguments);try{afterSettings();}catch(e){}return r;};}
 if(typeof renderResults==='function'){const o=renderResults;renderResults=function(){const r=o.apply(this,arguments);try{afterResults();}catch(e){}return r;};}
 if(typeof pick==='function'){const o=pick;pick=function(t,ev){let from=null;try{const b=document.querySelector('#main .pickbtn[data-t="'+cssEsc(t)+'"]');
   if(b&&!(S.slip||[]).includes(t)){const r=b.getBoundingClientRect();from={x:r.left+r.width/2,y:r.top+r.height/2};}}catch(e){}
  const r=o.apply(this,arguments);try{if(from&&(S.slip||[]).includes(t))fly(from);}catch(e){}return r;};}
 if(typeof stkSet==='function'){const o=stkSet;stkSet=function(key,v){let old=null;try{const e=document.querySelector('.stk[data-sk="'+cssEsc(key)+'"] .stkh b');old=e?parseFloat(e.dataset.v):null;}catch(e){}
  const r=o.apply(this,arguments);try{tick(key,old);}catch(e){}return r;};}
 if(typeof saved==='function'){const o=saved;saved=function(t,c){const r=o.apply(this,arguments);try{paintSaved(t,c);}catch(e){}return r;};}
 if(typeof setv==='function'){const o=setv;setv=function(k){const r=o.apply(this,arguments);try{highlightRow(rowFor(k));}catch(e){}return r;};}
 if(typeof sShow==='function'){const o=sShow;sShow=function(id,v){try{return foldWrap.call(this,o,id,v);}catch(e){return o.apply(this,arguments);}};}
 if(typeof segInd==='function'){const o=segInd;segInd=function(){let prev=null;try{prev=Object.assign({},S.segs||{});}catch(e){}const r=o.apply(this,arguments);try{thumb(prev);}catch(e){}return r;};}
 // A switch gets a ring when it flips: green for on, grey for off.
 document.addEventListener('change',e=>{try{const t=e.target;if(!t||!t.classList||!t.classList.contains('tg')||!okNow(false))return;t.classList.remove('m6on','m6off');void t.offsetWidth;t.classList.add(t.checked?'m6on':'m6off');setTimeout(()=>t.classList.remove('m6on','m6off'),700);}catch(x){}},true);
 // Loops (the shimmer) stop while the page is hidden (also when the page opens in a background tab).
 document.documentElement.classList.toggle('m6hide',!!document.hidden);
 document.addEventListener('visibilitychange',()=>{try{document.documentElement.classList.toggle('m6hide',document.hidden);}catch(e){}});}
try{if(typeof document!=='undefined'&&typeof renderBuild==='function')install();}catch(e){}
return {gate,easeOut,rollPlan,rollText,rollTone,flyPlan,stepDir,foldMs,foldFrames,savedTone,numOf,arrowDir,seriesFromChanges,sparkPoints,undoPop,stagDelay,meterFrom,MAX_STAG,STAG_MS};
})();
if(typeof module!=='undefined'&&module.exports)module.exports=Motion6;
