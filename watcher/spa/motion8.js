/* Motion round 3, package 1: app shell and chrome. Display only: nothing here reads or changes a price, stake, payout, balance, P/L,
   confirmation, cap, error text or the Pause / Full-auto state, and nothing waits on an animation to enable a tap (the tap lock is
   untouched). Loaded after common.js; it wraps go() and toast() and adds listeners, so common.js keeps its own logic. Every bit of motion
   asks Motion.ok() first (reduced motion, data-motion=off, hidden tab) and uses transform and opacity only.
   - Tab change: go() is given a direction from the tab order, so the new screen slides in 8 px from the side it lives on (old: fade only).
   - Toast: a new toast while one is showing hands the old one off (it lifts away and fades) instead of snapping its text; the new one
     is on screen at once, never queued behind the old (an error or confirmation is never delayed). A toast you can tap can also be
     swiped away; a fling dismisses it, a short drag springs back; a dragged toast never counts as a tap.
   - Bottom sheet: pulling it down has resistance past the dismiss point (rubber band), the dimmed backdrop lightens as it goes, and a
     quick flick closes it even when it has not gone far. The pure parts are exact-value tested by t_motion_pkg1.py under node. */
const MotionShell=(()=>{
const clamp=(v,a,b)=>Math.max(a,Math.min(b,v));
const SLIDE_PX=8,DISMISS_AT=110;

/* ---- pure logic ---- */
// +1 moving to a tab on the right (content arrives from the right), -1 to the left, 0 for the same tab or an unknown one.
function tabDir(tabs,from,to){const a=(tabs||[]).indexOf(from),b=(tabs||[]).indexOf(to);if(a<0||b<0||a===b)return 0;return b>a?1:-1;}
// A pull follows the finger 1:1 up to the dismiss point, then with resistance (k) so the sheet feels attached, not loose.
function rubber(d,t,k){t=t==null?DISMISS_AT:t;k=k==null?.55:k;d=Math.max(0,+d||0);return d<=t?d:t+(d-t)*k;}
// How much of the dimmed backdrop is left while the sheet is pulled down (1 at rest, 0.3 once it has gone its own height).
function backdrop(d,h){h=+h>0?+h:600;return 1-clamp((+d||0)/h,0,1)*.7;}
// A flick: far enough with a fast finger (px per ms), or simply far enough. Returns whether to close.
// Only a browse sheet (game, combo, idea) takes the quick flick; a buy, confirm or approve sheet needs the long drag, so a scroll flick never dismisses it.
function sheetClose(dy,ms,browse){dy=+dy||0;ms=Math.max(1,+ms||1);return dy>DISMISS_AT||(!!browse&&dy>36&&dy/ms>.6);}
// A toast swipe: dismiss when dragged past a third of the width, or flung (fast and past 24 px). dir is -1 left, +1 right.
function toastFling(dx,ms,w){dx=+dx||0;ms=Math.max(1,+ms||1);w=+w>0?+w:390;const v=dx/ms,fast=Math.abs(v)>.5&&Math.abs(dx)>24;
 return {dismiss:Math.abs(dx)>w*.35||fast,dir:dx<0?-1:1,v};}

/* ---- the browser part ---- */
function install(){
 const M=typeof Motion!=='undefined'?Motion:null,ok=()=>!!(M&&M.ok());
 // Tab change: give go() a direction from the tab order unless the caller (the swipe) already did.
 if(typeof go==='function'&&typeof TABS!=='undefined'){const o=go;go=function(v,dir){try{if(dir==null&&ok()&&S.view!==v){const d=tabDir(TABS,S.view,v);if(d)dir=d;}}catch(e){}return o.call(this,v,dir);};}
 // Toast hand-off: the toast that was showing lifts away while the new one comes in.
 if(typeof toast==='function'){const o=toast;toast=function(){let was=null;try{const t=$('#toast');if(t&&t.classList.contains('on')&&!t.hidden)was={txt:t.textContent,tone:t.classList.contains('good')?'good':t.classList.contains('bad')?'bad':''};}catch(e){}
  const r=o.apply(this,arguments);try{const t=$('#toast');if(was&&ok()&&t&&t.classList.contains('on')&&t.textContent!==was.txt)ghost(was);}catch(e){}return r;};}
 function ghost(was){const g=document.createElement('div');g.className='toast on m8ghost'+(was.tone?' '+was.tone:'');g.textContent=was.txt;g.setAttribute('aria-hidden','true');
  document.body.appendChild(g);const end=()=>{try{g.remove();}catch(e){}};g.addEventListener('animationend',end);setTimeout(end,500);}
 // Swipe a tappable toast away.
 (()=>{let x0=null,t0=0,dx=0,moved=false,el=null;
  const tgt=e=>{const t=document.getElementById('toast');return t&&t.classList.contains('on')&&t.classList.contains('tap')&&t.contains(e.target)?t:null;};
  document.addEventListener('touchstart',e=>{const t=tgt(e);if(!t||e.touches.length!==1){x0=null;return;}el=t;x0=e.touches[0].clientX;t0=performance.now();dx=0;moved=false;},{passive:true,capture:true});
  document.addEventListener('touchmove',e=>{if(x0==null||!el)return;dx=e.touches[0].clientX-x0;if(Math.abs(dx)>8)moved=true;if(!moved)return;
   el.classList.add('m8drag');el.style.transform='translateX(calc(-50% + '+Math.round(dx)+'px))';el.style.opacity=String(clamp(1-Math.abs(dx)/(innerWidth*.9),.2,1));},{passive:true,capture:true});
  const done=()=>{if(x0==null||!el){x0=null;return;}const t=el,f=toastFling(dx,performance.now()-t0,innerWidth),was=moved;x0=null;el=null;
   if(!was)return;t._m8moved=performance.now();
   const reset=()=>{t.classList.remove('m8drag');t.style.transform='';t.style.opacity='';};
   if(!f.dismiss){reset();return;}   // short drag: the css spring brings it back
   const fin=()=>{t.style.transition='none';if(typeof toastHide==='function')toastHide();void t.offsetWidth;reset();t.style.transition='';};
   if(ok()&&t.animate){try{const a=t.animate([{transform:t.style.transform,opacity:t.style.opacity||1},{transform:'translateX(calc(-50% + '+(f.dir*innerWidth)+'px))',opacity:0}],{duration:M.D.d2,easing:M.EASE.in,fill:'forwards'});
    a.onfinish=()=>{fin();try{a.cancel();}catch(e){}};return;}catch(e){}}
   fin();};
  document.addEventListener('touchend',done,{passive:true,capture:true});document.addEventListener('touchcancel',done,{passive:true,capture:true});
  document.addEventListener('click',e=>{const t=document.getElementById('toast');if(t&&t._m8moved&&performance.now()-t._m8moved<400&&t.contains(e.target)){e.stopImmediatePropagation();e.preventDefault();t._m8moved=0;}},true);})();
 // Bottom sheet: rubber band, a backdrop that follows, and a flick to close. The existing handler tracks the drag; this runs after it.
 (()=>{const sh=document.getElementById('sheet'),md=document.getElementById('modal');if(!sh||!md)return;let y0=null,t0=0,dy=0;
  sh.addEventListener('touchstart',e=>{y0=null;if(md.classList.contains('push')||sh.scrollTop>0||innerWidth>760||e.touches.length!==1)return;y0=e.touches[0].clientY;t0=performance.now();dy=0;},{passive:true});
  sh.addEventListener('touchmove',e=>{if(y0==null)return;dy=Math.max(0,e.touches[0].clientY-y0);if(dy<=4||!sh.classList.contains('drag'))return;
   sh.style.transform='translateY('+Math.round(rubber(dy))+'px)';md.classList.add('m8drag');md.style.setProperty('--m8bd',String(backdrop(dy,sh.offsetHeight||600)));},{passive:true});
  const end=()=>{if(y0==null)return;const d=dy,ms=performance.now()-t0;y0=null;dy=0;md.classList.remove('m8drag');md.style.removeProperty('--m8bd');
   if(sheetClose(d,ms,!!(S.gameOpen||S.comboOpen||S.ideaOpen))&&md.classList.contains('on')&&typeof closeModal==='function')closeModal();};
  sh.addEventListener('touchend',end,{passive:true});sh.addEventListener('touchcancel',end,{passive:true});})();
}
try{if(typeof document!=='undefined'&&typeof go==='function')install();}catch(e){}
return {tabDir,rubber,backdrop,sheetClose,toastFling,SLIDE_PX,DISMISS_AT};
})();
if(typeof module!=='undefined'&&module.exports)module.exports=MotionShell;
