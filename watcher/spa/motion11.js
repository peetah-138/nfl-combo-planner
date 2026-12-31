/* Motion 11 (display only; nothing here touches a price, a buy, a sale or a setting, and nothing delays a tap).
   1. Origin-aware pop-ups: a sheet grows from the spot that was tapped. 2. Velocity tilt: the share card leans with the speed of a finger
   dragged across it and springs back. (Search expand is motion11.css.) All gated by Motion.ok(). */
const M11=(()=>{
 let tap=null;                                              // where and when the last press was
 const now=()=>Date.now(),clamp=(v,a)=>Math.max(-a,Math.min(a,v));
 /* pure: the first frame of a sheet's entrance. A phone's bottom sheet still rises from below, leaning toward the tapped side;
    a centred pop-up starts small at the tapped spot. r is the sheet's resting box. */
 function from(t,r,phone){
  const dx=t.x-(r.left+r.width/2),dy=t.y-(r.top+r.height/2);
  return phone?{transform:`translate(${Math.round(clamp(dx*.4,90))}px,100%) scale(.9)`,opacity:.6}
              :{transform:`translate(${Math.round(dx*.6)}px,${Math.round(dy*.6)}px) scale(.55)`,opacity:0};}
 function grow(){
  const m=document.getElementById('modal'),sh=document.getElementById('sheet');
  if(!sh||!sh.animate||m.classList.contains('push')||!tap||now()-tap.at>900||!Motion.ok())return;
  const phone=matchMedia('(max-width:760px)').matches,w=sh.offsetWidth,h=sh.offsetHeight;
  if(!w||!h)return;
  const left=(innerWidth-w)/2,top=phone?innerHeight-h:(innerHeight-h)/2;   // the resting box, not the mid-transition one
  sh.animate([from(tap,{left,top,width:w,height:h},phone),{transform:'none',opacity:1}],{duration:320,easing:'cubic-bezier(.2,.9,.25,1.08)'});}
 /* pure: finger speed (px per ms) to degrees of lean */
 const lean=v=>clamp(v*9,12);
 let tilt=null;                                             // the card being dragged
 const set=(el,d)=>{el.style.transform=d?`perspective(700px) rotateY(${d.toFixed(1)}deg) rotateZ(${(d/5).toFixed(1)}deg)`:'';};
 function down(e){
  tap={x:e.clientX,y:e.clientY,at:now()};
  const el=e.target&&e.target.closest&&e.target.closest('#shcimg');
  if(el&&Motion.ok()){tilt={el,x:e.clientX,t:e.timeStamp,d:0};el.classList.add('m11drag');}}
 function move(e){
  if(!tilt)return;
  const dt=Math.max(8,e.timeStamp-tilt.t),d=lean((e.clientX-tilt.x)/dt);
  tilt.d=tilt.d*.5+d*.5;tilt.x=e.clientX;tilt.t=e.timeStamp;set(tilt.el,tilt.d);}
 function up(){if(!tilt)return;tilt.el.classList.remove('m11drag');set(tilt.el,0);tilt=null;}
 function start(){
  addEventListener('pointerdown',down,{capture:true,passive:true});
  addEventListener('pointermove',move,{passive:true});
  addEventListener('pointerup',up,{passive:true});addEventListener('pointercancel',up,{passive:true});
  const m=document.getElementById('modal');if(!m||!window.MutationObserver)return;
  let was=m.classList.contains('on');
  new MutationObserver(()=>{const on=m.classList.contains('on');if(on&&!was)grow();was=on;}).observe(m,{attributes:true,attributeFilter:['class']});}
 try{start();}catch(e){}
 return {from,lean};
})();
