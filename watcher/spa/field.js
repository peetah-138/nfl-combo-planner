/* Field motion (package M1). Display only: it reads what the game page already drew and adds motion on top. It never changes
   what a number says, never touches a fetch, a bet or a price, and an error in here is swallowed (the page stays as drawn).
   Hooks: loaded after game_tabs.js, it wraps gameAfterPaint (every game-sheet paint) and pbpRefresh/pbpFx (replay stepping), so
   game.js and game_tabs.js are untouched. Everything animates transform / opacity (translate, scale, rotate properties too).
   Rules: events fire only between two real consecutive snapshots (never after a gap, never while the feed is stale or the page is
   hidden); prefers-reduced-motion = the final state only; loops pause when the strip is offscreen or the tab is hidden.
   Pure logic (positions, event classification, the animate-or-snap decision) is at the top and unit-tested from Node.
   Round 2 (M5): ball arc + shadow, gliding line of scrimmage / first-down marker, possession arrow swing, red-zone glow, scoring
   particle burst (sober, no burst, for the opponent of the pick), rolling down-and-distance chip, crowd band pulsing on a
   win-chance swing, team-coloured end zones. Every loop runs only under .fxlive (live AND feed fresh); one-shots only between two
   real consecutive snapshots. The football field only; the hockey rink and basketball court are in scenes.js (no MLB feed, so no diamond). */
const Field=(()=>{
const GAP_MS=90000;            // a longer silence between two snapshots is a gap: snap to the new picture, replay nothing
const STALE_S=60;              // prices' ".old" threshold
const GAME_STALE_S=20;         // the game sheet's feed goes ".old" at 20 s (common.js GAME_STALE_S), so field motion stops there too (#695)
const clamp=(v,a,b)=>Math.max(a,Math.min(b,v));
const num=v=>(v==null||v===''||isNaN(+v))?null:+v;

/* ---- pure logic ------------------------------------------------------------------------------------------------------------ */
// % across the grass (0 = left goal line, 100 = right goal line) of a spot `ytz` yards from the end zone the offence attacks.
// Home attacks left (so its yards-to-go IS the distance from the left line); away attacks right.
function losPct(homeHas,ytz){const y=num(ytz);if(y==null)return null;return clamp(homeHas?y:100-y,0,100);}
// The first-down line: `dist` yards further toward the attacked end zone, or null when the feed gave no distance.
function fdPct(homeHas,los,dist){const d=num(dist);if(los==null||d==null)return null;return clamp(homeHas?los-d:los+d,0,100);}
function pctPx(pct,width){return +(pct/100*width).toFixed(2);}
function sideOf(d,abbr){const b=(d||{}).board||{},a=String(abbr||'').toUpperCase();if(!a)return null;
 if((b.home||{}).abbr&&b.home.abbr.toUpperCase()===a)return 'home';if((b.away||{}).abbr&&b.away.abbr.toUpperCase()===a)return 'away';return null;}
// Same answer as the page's possTeam(): the drive's team first, then the scoreboard's possession team; '' when unknown.
function possAbbr(d){const sit=(d||{}).situation||{},dr=(d||{}).drive||{};
 for(const c of [dr.teamAbbr,sit.possAbbr]){const a=String(c||'').toUpperCase();if(a&&sideOf(d,a))return a;}return '';}
// One normalised picture of the strip from a game-detail block (the same one fieldStrip draws), or null when no ball spot.
function snap(d){if(!d)return null;const b=d.board||{},sit=d.situation||{},dr=d.drive||{};
 let ytz=num(dr.ballYardsToEndzone);if(ytz==null&&num(sit.yardLine)!=null)ytz=100-sit.yardLine;if(ytz==null)return null;
 const poss=possAbbr(d),homeHas=!!poss&&sideOf(d,poss)==='home';const los=losPct(homeHas,ytz);
 return {poss,homeHas,los,fd:fdPct(homeHas,los,sit.distance),rz:!!sit.isRedZone,down:num(sit.down),
  home:num((b.home||{}).score),away:num((b.away||{}).score),
  type:String(sit.lastPlayType||''),text:String(sit.lastPlayText||''),live:b.state==='in',replay:!!sit.replay};}
const TURN=/intercept|fumble|on downs|turnover/i;
// What changed between two consecutive real snapshots, in the order it should be shown: a score beats a turnover beats a
// possession change beats a first down beats the red zone. [] when nothing happened (a plain gain is a glide, not an event).
function classify(a,b){if(!a||!b)return [];const ev=[];
 const dh=(a.home!=null&&b.home!=null)?b.home-a.home:0,da=(a.away!=null&&b.away!=null)?b.away-a.away:0;
 const side=dh>=da?'home':'away',pts=Math.max(dh,da);let scored=false;
 if(pts>=6){ev.push({k:'td',side});scored=true;}
 else if(pts===3){ev.push({k:'fg',side});scored=true;}
 else if(pts===2&&/safety/i.test(b.type+' '+b.text)){ev.push({k:'safety',side});scored=true;}
 if(!scored&&a.poss&&b.poss&&a.poss!==b.poss)ev.push({k:TURN.test(b.type+' '+b.text)?'turnover':'possession',team:b.poss});
 if(a.poss&&a.poss===b.poss&&b.down===1&&a.down!=null&&a.down>1&&b.los!=null&&a.los!=null){
  const dir=b.homeHas?-1:1;if((b.los-a.los)*dir>0)ev.push({k:'firstdown',team:b.poss});}
 if(!a.rz&&b.rz&&!scored)ev.push({k:'redzone'});
 return ev;}
// The drive trail: it starts where this possession was first seen and grows to the ball. A new possession restarts it.
function driveTrail(prev,s){if(!s)return null;const start=(prev&&prev.poss===s.poss&&prev.start!=null)?prev.start:s.los;
 return {start,los:s.los,left:Math.min(start,s.los),width:+Math.abs(s.los-start).toFixed(2),fromLeft:start<=s.los};}
// How the ball should travel: nothing under half a yard, a pass-like hop from 15 yards, a plain slide otherwise.
function glideKind(from,to){if(from==null||to==null)return 'none';const m=Math.abs(to-from);return m<.5?'none':m>=15?'hop':'slide';}
// Should motion run at all? Reduced motion and a hidden page never; a live feed only while fresh; a replay step is calm and fine.
function gate(o){if(o.reduce||o.hidden)return false;return o.replay?true:!o.stale;}
// The whole decision for one new snapshot: events to show (only when everything is real, fresh and consecutive) and the ball glide.
function isConsecutive(prev,c){return !!prev&&c.prevMode===c.mode&&c.prevAt!=null&&(c.now-c.prevAt)<=GAP_MS&&!c.prevStale;}
function plan(prev,next,c){const out={events:[],glide:null};if(!next)return out;
 const consecutive=isConsecutive(prev,c);
 if(c.ok&&prev&&prev.los!=null&&next.los!=null){const k=glideKind(prev.los,next.los);if(k!=='none'&&(c.mode!=='live'||consecutive))out.glide={from:prev.los,to:next.los,kind:k};}
 if(c.ok&&consecutive&&c.mode==='live')out.events=classify(prev,next);
 return out;}
// ---- round 2 (M5) pure logic ----
const SOBER='#6b7380',MAX_BURST=24;
// Which side holds the pick: the leg's own team (a game total has no side). null when unknown.
function mineSide(d,leg){const l=leg||{},sc=l.sc||{};if(!sc.abbr||l.kind==='total')return null;return sideOf(d,sc.abbr);}
// cheer = the pick's team did it, sober = the pick's opponent did it, neutral = no pick side known (treated like cheer).
function tone(side,mine){return (!mine||!side)?'neutral':side===mine?'cheer':'sober';}
// Peak height (px) of the ball's arc: a flat slide under 15 yards, then half a pixel per yard, 8 to 20 px.
function arcHeight(from,to){if(from==null||to==null)return 0;const m=Math.abs(to-from);return m<15?0:clamp(Math.round(m*.5),8,20);}
const pct01=v=>{v=num(v);return v==null?null:(v>1?v/100:v);};
// A win-chance swing worth a crowd reaction: 4 points or more between two snapshots; mag 0..1 (1 = a 20 point swing).
function swing(a,b){a=pct01(a);b=pct01(b);if(a==null||b==null)return null;const d=b-a;if(Math.abs(d)<.04)return null;return {dir:d>0?1:-1,mag:+Math.min(1,Math.abs(d)/.2).toFixed(2)};}
// How the down-and-distance chip changes: 'first' (a new series), 'next' (down went up), 'swap' (anything else), null (same).
function chipKind(a,b){if(a==null||b==null||a===b)return null;const d=t=>{const m=/^\s*(\d)(?:st|nd|rd|th)\b/i.exec(t);return m?+m[1]:null;},x=d(a),y=d(b);
 if(y===1&&x!=null&&x>1)return 'first';if(x!=null&&y!=null&&y>x)return 'next';return 'swap';}
// A seeded, capped particle plan for the scoring burst (same seed, same burst; never more than MAX_BURST).
function burstPlan(n,seed){n=clamp(Math.floor(+n)||0,0,MAX_BURST);let s=(seed>>>0)||1;const r=()=>{s=(Math.imul(s,1664525)+1013904223)>>>0;return s/4294967296;};
 return Array.from({length:n},()=>({dx:+(16+r()*60).toFixed(1),dy:+((r()-.5)*54).toFixed(1),delay:Math.round(r()*140),dur:700+Math.round(r()*500),size:3+Math.round(r()*2)}));}

/* ---- the DOM side ----------------------------------------------------------------------------------------------------------- */
const D4=520,ST=80;      // field move time (the planned --d-4); the stagger between ball, first-down line and chips
const R={};              // per game: {snap,mode,at,stale,start,fx,pids}
let io=null,lastDelay=0;
const reduceMQ=()=>typeof matchMedia==='function'&&matchMedia('(prefers-reduced-motion: reduce)').matches;
function isStale(){try{const b=typeof frBuilt==='function'?frBuilt('G'):null;
 return b==null||b>GAME_STALE_S||(typeof netIsDown==='function'&&netIsDown())||(typeof S!=='undefined'&&S.live_ok===false&&!!S.esEver);}catch(e){return true;}}
const col=(c,fb)=>typeof fcolor==='function'?fcolor(c,fb):fb;
const strip=()=>document.querySelector('#sheet .fstrip');
const el=(tag,cls,css)=>{const e=document.createElement(tag);if(cls)e.className=cls;if(css)e.style.cssText=css;return e;};
function anim(e,frames,o){if(!e||!e.animate)return null;try{return e.animate(frames,Object.assign({fill:'backwards',easing:'cubic-bezier(.2,.8,.2,1)'},o));}catch(x){return null;}}
function gone(e,ms){setTimeout(()=>{if(e&&e.parentNode)e.parentNode.removeChild(e);},ms);}

function glideBall(st,g,W,delay){const px=pctPx(g.from-g.to,W),ball=st.querySelector('.fball'),dir=st.querySelector('.fdir'),grass=st.querySelector('.grass'),h=arcHeight(g.from,g.to);
 const hop=g.kind==='hop',frames=hop?[{translate:px+'px 0',rotate:'0deg',offset:0},{translate:(px/2)+'px '+(-h)+'px',rotate:(px>0?-1:1)*200+'deg',offset:.5},{translate:'0 0',rotate:(px>0?-1:1)*360+'deg',offset:1}]:[{translate:px+'px 0'},{translate:'0 0'}];
 anim(ball,frames,{duration:hop?D4+120:D4,delay});anim(dir,[{translate:px+'px 0'},{translate:'0 0'}],{duration:D4,delay});
 // the ball's shadow stays on the ground, shrinking while the ball is high, so the arc reads as height
 if(hop&&grass&&ball){const sh=el('b','fxshd',`left:${ball.style.left||g.to+'%'}`);grass.appendChild(sh);
  anim(sh,[{translate:px+'px 0',scale:'1 1',opacity:.45,offset:0},{translate:(px/2)+'px 0',scale:'.55 .55',opacity:.2,offset:.5},{translate:'0 0',scale:'1 1',opacity:.45,offset:1}],{duration:D4+120,delay,fill:'both'});gone(sh,D4+delay+400);}}
// A bar that was already there (line of scrimmage, first-down line) glides from its old spot instead of jumping.
function shift(e,from,to,W,delay){if(!e||from==null||to==null||Math.abs(from-to)<.5)return;anim(e,[{translate:pctPx(from-to,W)+'px 0'},{translate:'0 0'}],{duration:D4,delay:ST+(delay||0)});}
// The yard-line marker under the ball (so the ball can arc over it) and the persistent red-zone and attacked-end-zone glow.
function drawMarks(st,s,d){const grass=st.querySelector('.grass');if(!grass)return null;
 const los=el('b','fxlos',`left:${s.los}%`);grass.insertBefore(los,grass.firstChild);
 [['.ez.l',((d.board||{}).away||{}).alt],['.ez.r',((d.board||{}).home||{}).alt]].forEach(x=>{const e=st.querySelector(x[0]),c=col(x[1],'');if(e&&c)e.style.setProperty('--ezalt',c);});
 if(s.poss){const home=((d.board||{}).home)||{},away=((d.board||{}).away)||{},c=col(s.homeHas?home.color:away.color,'#ffffff');
  if(s.rz)grass.insertBefore(el('b','fxrzg'+(s.homeHas?'':' r')),grass.firstChild);
  const ez=st.querySelector(s.homeHas?'.ez.l':'.ez.r');if(ez)ez.appendChild(el('b','fxezg',`--c:${c}`));}
 return los;}
function drawTrail(st,tr,s,prevTr,animate,d){const grass=st.querySelector('.grass');if(!grass||!tr||tr.width<.5)return;
 const home=((d.board||{}).home)||{},away=((d.board||{}).away)||{},c=s.poss?col(s.homeHas?home.color:away.color,'#ffffff'):'#ffffff';
 const t=el('i','fxtrl'+(tr.fromLeft?'':' r'),`left:${tr.left}%;width:${tr.width}%;--c:${c}`);grass.insertBefore(t,grass.firstChild);
 if(animate){const was=prevTr&&prevTr.start===tr.start?prevTr.width:0;anim(t,[{scale:(was/tr.width)+' 1'},{scale:'1 1'}],{duration:D4,delay:ST});}}

function banner(st,kind,txt,color,elapsed){const fld=st.querySelector('.fld');if(!fld)return;
 const b=el('span','fxban '+kind,color?`--c:${color}`:'');b.textContent=txt;if(elapsed)b.style.animationDelay=(-elapsed)+'ms';fld.appendChild(b);gone(b,2200);}
function wash(st,color,delay){const fld=st.querySelector('.fld');if(!fld)return;const w=el('i','fxwash',`--c:${color}`);if(delay)w.style.animationDelay=delay+'ms';fld.appendChild(w);gone(w,1800);}
function crowd(st,color){const fld=st.querySelector('.fld');if(!fld)return;const c=el('span','fxcrowd',`--c:${color}`);
 for(let i=0;i<14;i++){const d=el('i','',`left:${(i*7.2+3).toFixed(1)}%;animation-delay:${(i*37)%320}ms`);c.appendChild(d);}fld.appendChild(c);gone(c,1800);}
function sweep(st,color){const fld=st.querySelector('.fld');if(!fld)return;const w=el('i','fxsweep',`--c:${color}`);fld.appendChild(w);gone(w,1100);}
// The ball (a ghost copy) flies from the line of scrimmage into the end zone; a field goal adds the uprights it goes through.
function flight(st,s,prev,sideScored,kind,W){const grass=st.querySelector('.grass'),ball=st.querySelector('.fball');if(!grass||!ball||prev.los==null)return;
 const goal=sideScored==='home'?0:100,dx=pctPx(prev.los-goal,W),g=ball.cloneNode(true);g.classList.add('fxg');g.style.left=goal+'%';g.removeAttribute('style');g.style.left=goal+'%';
 grass.appendChild(g);const fg=kind==='fg';
 anim(g,[{translate:(-pctPx(goal-prev.los,W))+'px 0',opacity:1,offset:0},{translate:(-pctPx(goal-prev.los,W)/2)+'px '+(fg?-16:-11)+'px',opacity:1,offset:.5},{translate:'0 0',opacity:1,offset:.85},{translate:'0 0',opacity:0,offset:1}],{duration:fg?900:760,delay:ST,fill:'both'});
 if(fg){const up=el('i','fxup',goal===0?'left:0':'right:0');grass.appendChild(up);gone(up,1700);}
 void dx;gone(g,1700);}
// Scoring burst: seeded particles fly out of the scoring end zone in the scoring team's colour.
function burst(st,side,color,n,seed){const fld=st.querySelector('.fld'),ez=st.querySelector(side==='home'?'.ez.l':'.ez.r');if(!fld||!ez)return;
 const w=fld.getBoundingClientRect().width,h=fld.getBoundingClientRect().height-20,x0=side==='home'?w*.042:w*.958,sg=side==='home'?1:-1;
 burstPlan(n,seed).forEach(p=>{const b=el('b','fxpt',`left:${x0}px;top:${h/2}px;width:${p.size}px;height:${p.size}px;background:${p.size>3?color:'#f5d020'}`);fld.appendChild(b);
  anim(b,[{translate:'0 0',opacity:1,offset:0},{translate:(sg*p.dx*.6)+'px '+(p.dy-14)+'px',opacity:1,offset:.5},{translate:(sg*p.dx)+'px '+(p.dy+8)+'px',opacity:0,offset:1}],{duration:p.dur,delay:ST+p.delay,fill:'both'});gone(b,p.dur+ST+p.delay+200);});}
// The possession arrow turns around (it shows the old way for an instant, then swings to the new one).
function swingArrow(st){anim(st.querySelector('.fdir'),[{scale:'-1 1'},{scale:'1 1'}],{duration:D4,delay:ST,easing:'cubic-bezier(.3,1.4,.4,1)'});}
// The crowd band along the bottom of the grass: it swells for a win-chance swing toward the pick, and only dips (slow, once, grey) against it.
function crowdBand(st,sw,color){const fld=st.querySelector('.fld');if(!fld||!sw)return;const up=sw.dir>0,b=el('b','fxcb',`--c:${up?color:SOBER}`);fld.appendChild(b);
 anim(b,[{scale:'1 .15',opacity:0},{scale:'1 '+(.5+.7*sw.mag),opacity:up?.8:.4},{scale:'1 .15',opacity:0}],{duration:up?650:1000,iterations:up?2:1,easing:'ease-in-out',fill:'both'});gone(b,up?1500:1100);}
function ezPulse(st,sideScored,color){const ez=st.querySelector(sideScored==='home'?'.ez.l':'.ez.r');if(!ez)return;const p=el('i','fxezp',`--c:${color}`);ez.appendChild(p);gone(p,1500);}

function runEvents(st,ev,s,prev,d,W){const home=(d.board||{}).home||{},away=(d.board||{}).away||{};
 const hc=col(home.color,'#444'),ac=col(away.color,'#444'),teamCol=a=>sideOf(d,a)==='home'?hc:ac,sideCol=x=>x==='home'?hc:ac,sideAbbr=x=>x==='home'?home.abbr:away.abbr;
 let shown=false;const f=R.cur,mine=f&&f.mine,seed=((s.home||0)*31+(s.away||0)*7+(prev.los||0)*3)>>>0;
 const say=(kind,txt,color,ms)=>{if(shown)return;shown=true;banner(st,kind,txt,color);if(f)f.fx={kind,txt,color,t0:Date.now(),ms};};
 ev.forEach(e=>{const t=f&&f.total?'sober':tone(e.side||sideOf(d,e.team),mine);   /* #709: a game-total pick has no side, so nothing here is cheered (an Under bet must not celebrate a TD) */
  if(e.k==='td'||e.k==='fg'){const td=e.k==='td',lab=(sideAbbr(e.side)||'')+(td?' TOUCHDOWN':' FIELD GOAL');
   if(t==='sober'){say('sober',lab,SOBER,1800);flight(st,s,prev,e.side,e.k,W);}   // the other team scored: the ball is shown, nothing is celebrated
   else{say(td?'td':'fg',lab,sideCol(e.side),1800);wash(st,sideCol(e.side),0);if(td)ezPulse(st,e.side,sideCol(e.side));flight(st,s,prev,e.side,e.k,W);crowd(st,sideCol(e.side));burst(st,e.side,sideCol(e.side),td?24:14,seed);}}
  else if(e.k==='safety'){say(t==='sober'?'sober':'fg',(sideAbbr(e.side)||'')+' SAFETY',t==='sober'?SOBER:sideCol(e.side),1800);if(t!=='sober')ezPulse(st,e.side==='home'?'away':'home',sideCol(e.side));}
  else if(e.k==='turnover'){const so=t==='sober';say(so?'sober':'to','TURNOVER',so?SOBER:teamCol(e.team),1800);sweep(st,so?SOBER:teamCol(e.team));if(!so)crowd(st,teamCol(e.team));const b=st.querySelector('.fball');if(b)b.classList.add('fxturn');swingArrow(st);}
  else if(e.k==='possession'){const so=t==='sober';say('sm',e.team+' BALL',so?SOBER:teamCol(e.team),1500);sweep(st,so?SOBER:teamCol(e.team));swingArrow(st);}
  else if(e.k==='firstdown'){say('sm','1ST DOWN','#f5d020',1400);const l=st.querySelector('.fdline');if(l)l.classList.add('fxlock');}
  else if(e.k==='redzone'){const z=st.querySelector('.frz');if(z)z.classList.add('fxrz');const c=st.querySelector('.rzt:not(.rpl)');if(c)c.classList.add('fxpop');}
 });}

// A banner still running when the strip is redrawn is redrawn too, from where it was, so a repaint never cuts it short.
function resume(st,f){if(!f||!f.fx)return;const el=Date.now()-f.fx.t0;if(el>=f.fx.ms){f.fx=null;return;}banner(st,f.fx.kind,f.fx.txt,f.fx.color,el);}

function rows(r,key,f,ok){const pan=document.querySelector('#sheet .gpanel[data-tab="pbp"]');if(!pan)return;
 const ids=Array.from(pan.querySelectorAll('.pp[data-pid]'));if(!ids.length)return;
 const seen=f.pids,now=new Set(ids.map(x=>x.dataset.pid));f.pids=now;
 if(!seen||!ok)return;let i=0;
 ids.forEach(x=>{if(seen.has(x.dataset.pid))return;const n=i++;if(n>=6)return;
  anim(x,[{translate:'0 -10px',opacity:0},{translate:'0 0',opacity:1}],{duration:260,delay:n*30});
  if(x.classList.contains('sc')){const rl=el('i','fxrail');x.appendChild(rl);gone(rl,1600);}});}

function watch(st){if(typeof IntersectionObserver==='undefined')return;if(io)io.disconnect();
 io=new IntersectionObserver(es=>{es.forEach(e=>{e.target.dataset.off=e.isIntersecting?'':'1';e.target.classList.toggle('fxpaused',!e.isIntersecting||document.hidden);});},{threshold:0});io.observe(st);}

// Live state of the strip: the pulsing dot and the arrow nudge run only while the game is live AND the feed is fresh.
function liveState(){const st=strip();if(!st)return;const f=R.cur;if(!f||!f.snap)return;
 const live=f.mode==='live'&&f.snap.live,run=live&&!isStale()&&!reduceMQ()&&!document.hidden;
 st.classList.toggle('fxlive',run);st.classList.toggle('fxstale',live&&!run);st.classList.toggle('fxpaused',document.hidden||st.dataset.off==='1');   /* #709: keep the offscreen pause the observer set */
 const dot=st.querySelector('.fxdot');if(dot)dot.title=run?'Live, feed fresh':live?'Feed is not fresh, so nothing here is moving':'';}

function update(r){const st=strip();if(!st||!r)return;const t=(typeof S!=='undefined'&&S.gameOpen)||'';
 const d=typeof gameStepDetail==='function'?gameStepDetail(r):r.detail;if(!d)return;
 const s=snap(d);st.classList.add('fx');const replay=!!(s&&s.replay)||(typeof S!=='undefined'&&S.pbpStep!=null);
 const mode=replay?'replay':'live',f=R[t]||(R[t]={snap:null,mode:null,at:null,stale:false,start:null,fx:null,pids:null,ch:null,mine:null,sit:'',spot:''});R.cur=f;
 const reduce=reduceMQ(),stale=isStale(),ok=gate({reduce,hidden:document.hidden,stale,replay});
 const grass=st.querySelector('.grass'),W=grass?grass.getBoundingClientRect().width:0;
 // the dot for a live game, always drawn (static) so the strip never shifts; liveState() decides whether it pulses
 const fld=st.querySelector('.fld');if(fld&&s&&mode==='live'&&s.live)fld.appendChild(el('i','fxdot'));
 if(s){st.style.setProperty('--fxdir',s.homeHas?-1:1);
  const prevSnap=f.snap&&f.mode===mode?f.snap:(f.snap||null);
  const pl=plan(prevSnap,s,{now:Date.now(),prevAt:f.at,prevStale:f.stale,prevMode:f.mode,mode,ok:ok&&W>0});
  const tr=driveTrail(f.snap&&f.mode===mode?{poss:f.snap.poss,start:f.start}:null,s);
  const prevTr=f.snap&&f.mode===mode&&f.start!=null?{start:f.start,width:Math.abs(f.snap.los-f.start)}:null;
  const lead=(typeof S!=='undefined'&&S.gameR&&S.gameR.leg)||r.leg||{},mine=mineSide(d,lead),ch=lead.live!=null?lead.live:lead.chance;f.mine=mine;f.total=lead.kind==='total';
  drawTrail(st,tr,s,prevTr,!!pl.glide,d);const los=drawMarks(st,s,d);
  if(pl.glide){glideBall(st,pl.glide,W,lastDelay);shift(los,pl.glide.from,pl.glide.to,W,lastDelay);}
  const ps=f.snap,fdl=st.querySelector('.fdline');
  if(ok&&ps&&f.mode===mode){if(ps.poss===s.poss)shift(fdl,ps.fd,s.fd,W,lastDelay);else{anim(fdl,[{opacity:0},{opacity:1}],{duration:D4,delay:ST});anim(los,[{opacity:0},{opacity:1}],{duration:D4,delay:ST});}}
  if(pl.events.length)runEvents(st,pl.events,s,f.snap,d,W);else if(ok)resume(st,f);
  if(ok&&f.snap&&f.mode===mode){const dd=st.querySelector('.situ .dd'),k=dd?chipKind(f.sit,dd.textContent):null;
   if(k)anim(dd,k==='swap'?[{opacity:.35},{opacity:1}]:[{translate:'0 '+(k==='next'?8:-8)+'px',opacity:0},{translate:'0 0',opacity:1}],{duration:k==='swap'?200:D4*.6,easing:'cubic-bezier(.2,.8,.2,1)'});
   if(k==='first')anim(dd,[{scale:'.88'},{scale:'1.08',offset:.6},{scale:'1'}],{duration:D4,delay:D4*.3,fill:'none'});
   const sp=st.querySelector('.situ .m');if(sp&&f.spot&&f.spot!==sp.textContent)anim(sp,[{translate:'8px 0',opacity:0},{translate:'0 0',opacity:1}],{duration:D4*.6,delay:ST});}
  // crowd: a real win-chance swing between two consecutive fresh snapshots (toward or against the pick)
  const sw=(ok&&mode==='live'&&isConsecutive(f.snap,{prevMode:f.mode,mode,prevAt:f.at,prevStale:f.stale,now:Date.now()}))?swing(f.ch,ch):null;
  if(sw)crowdBand(st,sw,mine?col(mine==='home'?(d.board.home||{}).color:(d.board.away||{}).color,'#2fbf71'):'#2fbf71');
  f.ch=ch==null?null:ch;
  f.sit=(st.querySelector('.situ .dd')||{}).textContent||'';f.spot=(st.querySelector('.situ .m')||{}).textContent||'';
  f.start=tr?tr.start:null;f.snap=s;
 }else{f.snap=null;f.start=null;f.ch=null;}
 f.mode=mode;f.at=Date.now();f.stale=!replay&&stale;lastDelay=0;
 if(mode==='live')rows(r,t,f,ok&&!stale);
 watch(st);liveState();}

function install(){if(typeof document==='undefined')return;
 if(typeof gameAfterPaint==='function'){const o=gameAfterPaint;gameAfterPaint=function(r){o(r);try{update(r);}catch(e){}};}
 if(typeof pbpFx==='function'){const o=pbpFx;pbpFx=function(p){const v=o(p);lastDelay=v||0;return v;};}
 if(typeof pbpRefresh==='function'){const o=pbpRefresh;pbpRefresh=function(mode){lastDelay=0;o(mode);if(mode){try{update(S.gameR);}catch(e){}}};}
 document.addEventListener('visibilitychange',()=>{try{liveState();const s=strip();if(s)s.classList.toggle('fxpaused',document.hidden||s.dataset.off==='1');}catch(e){}});
 setInterval(()=>{try{liveState();}catch(e){}},2000);}
install();

return {losPct,fdPct,pctPx,snap,classify,driveTrail,glideKind,gate,plan,isConsecutive,mineSide,tone,arcHeight,swing,chipKind,burstPlan,MAX_BURST,SOBER,GAP_MS,STALE_S,GAME_STALE_S,update};
})();
if(typeof module!=='undefined'&&module.exports)module.exports=Field;
