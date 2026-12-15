/* Motion pass 5 (issue #1316; display only). Nothing here reads, sends, delays or changes an order, a sale, a price, a stake, a balance, a cap,
   Pause or the Full-auto state, it fetches nothing and it adds no haptic. It wraps two display functions (winMoment, renderLive); each original
   runs first and its result is returned, every hook is in try/catch, so an error in here leaves the page as drawn. What it adds:
   1. A win seal (an edge glow and a check disc, motion10.css) when a settled win is celebrated live, after the original winMoment (a big hit has
      its own card and gets no seal). The dollar figure stays the toast's static text: nothing counts up.
   2. An edge bar and wash on a combo row that is new between two real consecutive Live pictures (the feed fresh, at most 90 s apart, the tab visible,
      at most three rows). First sight, a long gap, a stale feed, reduced motion and data-motion=off are nothing.
   Only transform and opacity animate (css in motion10.css). The pure parts are exported on Motion10 and exact-value tested by t_motion_pass5.py. */
const Motion10=(()=>{
const GAP_MS=90000,MAX_NEW=3,SEAL_MS=2000,NEW_MS=2200;
/* the keys in `cur` that were not in `prev`: only when there is a real earlier picture, the gap is short and the gate is open */
function newKeys(prev,cur,gate,gap){if(!gate||!Array.isArray(prev)||!prev.length||!Array.isArray(cur))return [];
 const g=+gap;if(!(g>=0)||g>GAP_MS)return [];const had=new Set(prev);return cur.filter(k=>!had.has(k)).slice(0,MAX_NEW);}
/* a seal shows for a win this call really celebrated (it was not seen before), a small one, with the gate open */
function sealPlan(fresh,big,gate){return !!(fresh&&!big&&gate);}
const okNow=o=>{try{return typeof Motion!=='undefined'&&!!Motion.ok(o);}catch(e){return false;}};
const staleNow=()=>{try{return typeof lvStale==='function'?lvStale():true;}catch(e){return true;}};
function seal(){const old=document.getElementById('m10win');if(old)old.remove();
 const el=document.createElement('div');el.id='m10win';el.setAttribute('aria-hidden','true');
 el.innerHTML='<i class="m10g"></i><b class="m10s"><svg viewBox="0 0 24 24"><path d="M6 12.5l4 4 8-9"/></svg></b>';document.body.appendChild(el);
 try{if(typeof Motion4!=='undefined')setTimeout(()=>{try{Motion4.sparks(el.querySelector('.m10s'),8);}catch(e){}},260);}catch(e){}
 setTimeout(()=>{try{el.remove();}catch(e){}},SEAL_MS);}
const D={ref:null,keys:null,at:0};
const keysOf=d=>((d&&d.combos)||[]).filter(c=>c&&c.group==='pending'&&c.t).map(c=>c.t);
const esc1=t=>(typeof CSS!=='undefined'&&CSS.escape)?CSS.escape(t):String(t).replace(/["\\'\]\[]/g,'\\$&');
function paintNew(){const d=typeof S!=='undefined'?S.live:null;if(!d||d.error||d===D.ref)return;const now=Date.now(),keys=keysOf(d),prev=D.keys,gap=now-D.at;
 D.ref=d;D.keys=keys;D.at=now;
 if(typeof S==='undefined'||S.view!=='live')return;
 const add=newKeys(prev,keys,okNow({live:true,stale:staleNow()}),gap);
 add.forEach(t=>{const row=document.querySelector('#main .trow[data-t="'+esc1(t)+'"]')||document.querySelector('#main .trow[data-key="c:'+esc1(t)+'"]');
  if(!row)return;row.classList.add('m10new');setTimeout(()=>{try{row.classList.remove('m10new');}catch(e){}},NEW_MS);});}
function install(){
 if(typeof winMoment==='function'){const o=winMoment;winMoment=function(c){const fresh=!(typeof S!=='undefined'&&S.momSeen&&c&&S.momSeen['w:'+c.t]);
  const r=o.apply(this,arguments);
  try{const big=typeof isBig==='function'?isBig(c):false;if(sealPlan(fresh,big,okNow({live:true,stale:staleNow()})))seal();}catch(e){}
  return r;};}
 if(typeof renderLive==='function'){const o=renderLive;renderLive=function(){const r=o.apply(this,arguments);try{paintNew();}catch(e){}return r;};}}
try{if(typeof document!=='undefined'&&typeof S!=='undefined'&&typeof winMoment==='function')install();}catch(e){}
return {newKeys,sealPlan,seal,GAP_MS,MAX_NEW,SEAL_MS,NEW_MS};})();
if(typeof module!=='undefined'&&module.exports)module.exports=Motion10;
