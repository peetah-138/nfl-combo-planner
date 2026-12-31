/* Hold to buy and sell (Pete's choice, 2026-12-29): every button that places an order carries data-hold="<what is being bought or
   sold, at what price>", and a plain tap on it does nothing. Holding it for HOLD_MS runs the button's own click, so every guard and
   request behind it is exactly as before (the old "tap again" step counts as done). A redraw during the hold is followed to the new
   button; if the price or amount in data-hold changed, or the button went away or was disabled, the hold is dropped and nothing is
   sent. Settings > Appearance can put tapping back (this phone only, localStorage cw_hold=off). */
const HOLD_MS=700,HOLD_SLOP=14;
function holdOn(){if(window.__holdOff)return false;try{return localStorage.getItem('cw_hold')!=='off';}catch(e){return true;}}   // __holdOff: page tests
function holdSet(v){try{if(v)localStorage.removeItem('cw_hold');else localStorage.setItem('cw_hold','off');}catch(e){}}
const HOLD=(()=>{
 let h=null,lastDown=0,spent=false,kb=null;               // the hold in progress; spent = its release click is to be swallowed; kb = a first keyboard press
 const find=key=>[...document.querySelectorAll('[data-hold]')].find(e=>e.dataset.hold===key&&!e.closest('#modal:not(.on)'));
 // the fill is set here, not animated by CSS: it is progress, so it must show with animations off too
 const paint=el=>{el.style.setProperty('--hold-p',Math.min(1,(performance.now()-h.t)/HOLD_MS).toFixed(3));el.classList.add('holding');h.el=el;};
 function stop(why){if(!h)return;clearInterval(h.iv);h.off();h.el.classList.remove('holding');h.el.style.removeProperty('--hold-p');h=null;if(why){spent=true;toast(why,2500);}}
 function check(){
  if(!h)return;
  const el=h.el.isConnected?h.el:find(h.key);
  if(!el||el.dataset.hold!==h.key||el.disabled||el.closest('#modal:not(.on)')||document.hidden)return stop('That changed while you were holding, so nothing was sent. Look, then hold again.');
  paint(el);
  if(performance.now()-h.t<HOLD_MS)return;
  stop();spent=true;
  el.dataset.sure='1';el._holdOk=true;                    // the hold is the confirmation the old second tap was
  el.classList.add('holddone');setTimeout(()=>el.classList.remove('holddone'),450);
  try{hap('success');}catch(e){}
  el.click();}
 function down(e){
  if(e.button||e.isPrimary===false){stop();return;}
  lastDown=Date.now();spent=false;
  const b=e.target&&e.target.closest&&e.target.closest('[data-hold]');
  if(!b||b.disabled||!holdOn())return;
  stop();h={el:b,key:b.dataset.hold,x:e.clientX,y:e.clientY,t:performance.now(),off:watch(e.target),iv:setInterval(check,16)};paint(b);}
 /* A redraw can remove the touched button mid-hold. Its lift then never reaches the window on some phones, so it is also heard on
    the touched element itself, which still gets its own events after it is removed. */
 function watch(t){const up=()=>stop(),evs=[['pointerup',up],['pointercancel',up],['touchend',up],['touchcancel',up],['pointermove',move],
  ['touchmove',e=>{const p=e.touches[0];if(p)move(p);}]];
  evs.forEach(([k,f])=>t.addEventListener(k,f,{passive:true}));return ()=>evs.forEach(([k,f])=>t.removeEventListener(k,f));}
 function move(e){if(h&&Math.hypot(e.clientX-h.x,e.clientY-h.y)>HOLD_SLOP)stop();}
 function click(e){
  const b=e.target&&e.target.closest&&e.target.closest('[data-hold]');
  if(b&&b._holdOk){b._holdOk=false;return;}                // our own click after a full hold
  if(spent&&e.detail>0){spent=false;e.preventDefault();e.stopImmediatePropagation();return;}   // the finger lifting after it
  if(!b||!holdOn())return;
  if(e.detail===0&&Date.now()-lastDown>1500){              // a keyboard or VoiceOver press has nothing to hold: it confirms twice
   if(kb&&kb.key===b.dataset.hold&&Date.now()-kb.at<8000){kb=null;b.dataset.sure='1';return;}   // kept here: a redraw replaces the button
   kb={key:b.dataset.hold,at:Date.now()};e.preventDefault();e.stopImmediatePropagation();toast('Press again to confirm',4000);return;}
  e.preventDefault();e.stopImmediatePropagation();
  if(!h)toast('Press and hold the button to confirm',2500);}
 addEventListener('pointerdown',down,{capture:true,passive:true});
 addEventListener('pointermove',move,{capture:true,passive:true});
 ['pointerup','pointercancel','dragstart'].forEach(k=>addEventListener(k,()=>stop(),{capture:true,passive:true}));
 addEventListener('scroll',e=>{const t=e.target;if(h&&(t===document||(t.contains&&t.contains(h.el))))stop();},{capture:true,passive:true});   // not a side row scrolling itself during a redraw
 addEventListener('blur',()=>stop());                     // the window only: a redraw blurring the old button must not end the hold
 addEventListener('click',click,true);
 // a held Enter auto-repeats into more clicks, which would answer "press again" by itself: a repeat does nothing
 addEventListener('keydown',e=>{if(e.repeat&&e.key==='Enter'&&holdOn()&&e.target.closest&&e.target.closest('[data-hold]'))e.preventDefault();},true);
 addEventListener('contextmenu',e=>{if(e.target&&e.target.closest&&e.target.closest('[data-hold]')&&holdOn())e.preventDefault();},true);
 return {stop};
})();
