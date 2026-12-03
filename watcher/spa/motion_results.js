/* Motion round 3, package 4: the Results and Games screens. Display only: nothing here reads or changes a price, stake, payout,
   balance, P/L, cap, setting or rule; it fetches nothing. It wraps the page's own draw functions (resultsSkel, renderResults,
   renderGames) and hands back exactly what they returned; an error in here is swallowed and the page stays as drawn. Only
   transform, opacity and a clip-path reveal are animated, all gated by Motion.ok() (false under reduced motion, data-motion=off
   and a hidden tab).
   What it adds:
   - A Results loading skeleton shaped like the real page (profit tile, four tiles, chart, history rows), so nothing jumps on arrival.
   - The Results KPI tiles that are NOT dollar amounts (return %, won, cashed) count up from zero on the first paint of a visit
     (500 ms at most, Motion.count). Dollar tiles (profit / loss, best result) never count: they show their exact value at once.
     The tile's text is
     already the TRUE value from the first frame (a screen reader, a test and a copy of the text all see it); only the drawn digits
     count, and only when the page was empty or had just arrived. A refresh, a filter tap or a stale redraw never counts.
   - The little win-chance line on each Games card, and the value line in a combo sheet, draw in left to right (a clip reveal) the
     first time they appear; never on a refresh.
   - A history filter or sort tap, and the Games bet-type chip, crossfade the list (120 ms, no slide, no re-stagger).
   The pure parts (kpiParse, kpiFmt, countPlan, drawGate, sheetDraw, fadeKey) are exact-value tested by t_motion_pkg4.py under node. */
const MotionR=(()=>{
const MS_COUNT=500,MS_DRAW=700,MS_FADE=120,DRAW_GAP=8000;
/* "+$1,234.50" -> {pre:'+$',num:1234.5,dec:2,suf:''}; "−76%" -> {pre:'−',num:76,dec:0,suf:'%'}; "3" -> {pre:'',num:3,dec:0,suf:''}.
   Anything else (an em dash, empty, text) is null: it is left exactly as drawn. */
function kpiParse(t){const m=/^([+−-]?\$?)(\d{1,3}(?:,\d{3})+|\d+)(?:\.(\d+))?(%?)$/.exec(String(t==null?'':t).trim());if(!m)return null;
 const num=parseFloat(m[2].replace(/,/g,'')+(m[3]?'.'+m[3]:''));if(!isFinite(num))return null;return {pre:m[1],num,dec:m[3]?m[3].length:0,suf:m[4]};}
function kpiFmt(p,v){const x=Math.max(0,+v||0);return p.pre+x.toLocaleString('en-US',{minimumFractionDigits:p.dec,maximumFractionDigits:p.dec})+p.suf;}
/* A count-up is planned only for a tile worth counting: a real number above zero. A zero, an em dash or a non-number stays still.
   NEVER a dollar amount: money is shown at once, true, at first paint (owner rule: never delay money info). */
function countPlan(text){if(String(text==null?'':text).indexOf('$')>=0)return null;const p=kpiParse(text);if(!p||!(p.num>0))return null;return {p,to:p.num,from:0,ms:MS_COUNT};}
/* A line draws in only when the page was empty or had just arrived, and only when motion is allowed. */
function drawGate(c){c=c||{};if(c.reduce||c.hidden)return false;return !!(c.first||c.hadSkel);}
/* The value line in a sheet draws when no chart was seen in the last 8 s (a refresh repaints it every few seconds). */
function sheetDraw(last,now){return last==null||now-last>DRAW_GAP||now<last;}
/* Crossfade key for a list: what the filter or chip says. A change of key is a tap; the same key is a refresh. */
function fadeKey(o){try{return JSON.stringify(o==null?{}:o);}catch(e){return '';}}

/* ---- page side -------------------------------------------------------------------------------------------------------------- */
const okNow=()=>{try{return typeof Motion!=='undefined'&&Motion.ok();}catch(e){return false;}};
const mst=()=>{S.mr=S.mr||{rk:null,gk:null,sheetAt:null};return S.mr;};
function anim(el,frames,opt){try{return el&&el.animate?el.animate(frames,opt):null;}catch(e){return null;}}
const EASE='cubic-bezier(.22,.8,.24,1)';
function before(m){return {first:!!(typeof S!=='undefined'&&S.entered),hadSkel:!!(m&&m.querySelector('[aria-busy="true"],.skel,.hsk,.ansk')),resSkel:!!(m&&m.querySelector('.kpi.skel,.mrk-sk'))};}

// a skeleton shaped like the Results page: a heading and three history rows (legs line, a title line, three number columns)
function histSkel(n){const row='<div class="mrk-row"><i class="skel mrk-a"></i><i class="skel mrk-b"></i><div class="mrk-c"><i class="skel"></i><i class="skel"></i><i class="skel"></i></div></div>';
 return '<div class="mrk-sk" aria-hidden="true"><i class="skel mrk-h"></i><div class="tbl mrk-t">'+row.repeat(n||3)+'</div></div>';}

function countTiles(m){let n=0;
 m.querySelectorAll('.kpis.rk .kpi b').forEach(b=>{const plan=countPlan(b.textContent);if(!plan)return;const keepV=b.dataset.v,orig=b.textContent.trim();
  const fmt=v=>v>=plan.to?orig:kpiFmt(plan.p,v);
  Motion.count(b,plan.to,{from:plan.from,ms:plan.ms,fmt});
  if(keepV==null)delete b.dataset.v;else b.dataset.v=keepV;   // Motion.count writes data-v; the page's own roll reads it, so put it back
  if(b.textContent!==orig)b.textContent=orig;
  n++;});
 return n;}

function drawLines(root,sel){let n=0;
 root.querySelectorAll(sel).forEach((el,i)=>{if(i>5)return;n++;
  anim(el,[{clipPath:'inset(0 100% 0 0)'},{clipPath:'inset(0 0 0 0)'}],{duration:MS_DRAW,delay:i*30,easing:EASE,fill:'backwards'});});
 return n;}

function fadeList(el){if(el)anim(el,[{opacity:0},{opacity:1}],{duration:MS_FADE,easing:'ease-out'});}

function afterResults(pre){const m=document.getElementById('main'),d=S.res;if(!m||!d||!pre)return;if(m.querySelector('[aria-busy="true"]'))return;
 if(!m.querySelector('.kpis.rk'))return;
 const s=mst(),fresh=drawGate({first:pre.first,hadSkel:pre.hadSkel}),ok=okNow();
 if(s.armed){s.armed=false;if(ok){try{countTiles(m);}catch(e){}}}
 const key=fadeKey(S.hf);
 if(!fresh&&ok&&s.rk!=null&&s.rk!==key)fadeList(m.querySelector('.hfilters ~ .tbl'));
 s.rk=key;}

function afterGames(pre){const m=document.getElementById('main');if(!m||!pre||!S.games)return;
 if(m.querySelector('[aria-busy="true"]'))return;
 const s=mst(),ok=okNow(),fresh=drawGate({first:pre.first,hadSkel:pre.hadSkel});
 if(fresh&&ok)drawLines(m,'.gc .mline');
 const key=fadeKey([S.gtype]);
 if(!fresh&&ok&&s.gk!=null&&s.gk!==key)m.querySelectorAll('.games').forEach(fadeList);
 s.gk=key;}

// a value chart in a combo sheet or the game page: seen again within 8 s means a refresh, so only a fresh open draws
let chartObs=null;
function watchCharts(){if(chartObs||typeof MutationObserver==='undefined'||!document.body)return;
 chartObs=new MutationObserver(list=>{try{let found=null;
  for(const r of list){for(const n of r.addedNodes){if(n.nodeType!==1)continue;
   const q=n.matches&&n.matches('.chartbox')?[n]:n.querySelectorAll?[].slice.call(n.querySelectorAll('.chartbox')):[];if(q.length){found=q;break;}}if(found)break;}
  if(!found)return;const s=mst(),now=Date.now(),go=sheetDraw(s.sheetAt,now);s.sheetAt=now;
  if(go&&okNow())found.forEach(cb=>{if(typeof S!=='undefined'&&S.gameOpen&&cb.closest('#sheet'))return;   // the game sheet chart already has its one entrance (m3chart in motion3.js)
   const svg=cb.querySelector(':scope>svg');if(svg)anim(svg,[{clipPath:'inset(0 100% 0 0)'},{clipPath:'inset(0 0 0 0)'}],{duration:MS_DRAW,easing:EASE,fill:'backwards'});});
 }catch(e){}});
 chartObs.observe(document.body,{childList:true,subtree:true});}

function install(){
 if(typeof resultsSkel==='function'){const o=resultsSkel;resultsSkel=function(){const r=o.apply(this,arguments);
  try{const tail=typeof skel==='function'?skel(4):'';return tail&&r.endsWith(tail)?r.slice(0,r.length-tail.length)+histSkel(3):r;}catch(e){return r;}};}
 if(typeof renderResults==='function'){const o=renderResults;renderResults=function(){let pre=null;try{pre=before(document.getElementById('main'));}catch(e){}
  try{if(pre&&pre.resSkel)mst().armed=true;}catch(e){}   // a new arrival counts again
  const r=o.apply(this,arguments);if(pre){try{afterResults(pre);}catch(e){}}return r;};}
 if(typeof renderGames==='function'){const o=renderGames;renderGames=function(){let pre=null;try{pre=before(document.getElementById('main'));}catch(e){}
  const r=o.apply(this,arguments);if(pre){try{afterGames(pre);}catch(e){}}return r;};}
 try{watchCharts();}catch(e){}}
try{if(typeof document!=='undefined'&&typeof renderResults==='function')install();}catch(e){}
return {kpiParse,kpiFmt,countPlan,drawGate,sheetDraw,fadeKey,histSkel,MS_COUNT,MS_DRAW,MS_FADE,DRAW_GAP};
})();
if(typeof module!=='undefined'&&module.exports)module.exports=MotionR;
