/* Live scenes (display only): one small reusable "scene" under the score on a game page, drawn only from data the feeds
   really carry. Football keeps its own field strip (field.js). Here:
   - hockey (NHL): a rink, who has the man advantage (5v4 / 5v3 only when ESPN's penalty list explains it), a penalty
     countdown that follows the game clock, a shimmer over the zone being attacked, and a horn burst on a new goal.
   - basketball (NBA / college / Euroleague): a half court, a scoring-run meter (built from the score changes we already record,
     one-sided stretches only) and a clutch-time glow (last five minutes of the last period, within five points).
   - soccer: a possession-neutral pitch, the match clock on a 90-minute rail, card pips per side, and a goal / red-card moment when the
     scoreboard row's own event list gains one. Counts are read only from that list (missing list = no counts, never guessed).
   - baseball (MLB): a diamond with the bases, outs, count and inning from the scoreboard's situation; each field is drawn only when
     the feed sent it, and a run scoring ripples from home plate. (The app has no MLB league yet, so this waits for a baseball row.)
   Not built, because the feed has no field for it: a basketball possession arrow, soccer possession.
   Animation is transform/opacity only, runs while the scene is live and the tab visible, and stills for reduced motion.
   The pure model functions are exported for the node tests. Nothing here touches an order, a price or a stake. */
const Scenes=(()=>{
const num=v=>(v!=null&&v!==''&&isFinite(+v))?+v:null;
const mmss=n=>Math.floor(n/60)+':'+String(n%60).padStart(2,'0');
const escs=s=>String(s==null?'':s).replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));

// ---- pure model ----
// Seconds of penalty left: the game clock (remaining in the period) minus the clock value at which the minor expires.
function ppLeft(endsAt,clock){const e=num(endsAt),c=num(clock);if(e==null||c==null)return null;const v=c-e;return v>0?Math.round(v):null;}
// What the rink shows. Never more than the server said: no pp -> no badge; no men -> no label and no timer.
function hockeyModel(sc,clock){
 if(!sc||sc.sport!=='nhl')return null;
 const m={away:sc.away||'',home:sc.home||'',pp:null,goals:num(sc.goals)};
 const pp=sc.pp;if(pp&&(pp.side==='home'||pp.side==='away')){
  const men=pp.men==='5v4'||pp.men==='5v3'?pp.men:null;
  m.pp={side:pp.side,abbr:pp.abbr||(pp.side==='home'?m.home:m.away),men,ends:men?num(pp.ends_at):null};
  m.pp.left=m.pp.ends==null?null:ppLeft(m.pp.ends,clock);
  m.attack=pp.side==='home'?'away':'home';}   // away team shown on the left; the power play attacks the other end
 return m;}
// A horn on a genuinely new goal between two consecutive snapshots of the same game (never the first look, never a drop).
function goalHorn(prev,sc){const g=sc?num(sc.goals):null;return prev!=null&&g!=null&&g>prev&&g-prev<=3;}

// Scoring run from the recorded score changes [{me,opp}] (oldest first): the unanswered stretch at the end. A change where both
// scored between two looks ends it (we cannot tell who scored first), so a run is only ever claimed from one-sided changes.
function runModel(plays){
 let side=null,pts=0,pm=null,po=null;
 (plays||[]).forEach(p=>{const m=num(p.me),o=num(p.opp);if(m==null||o==null)return;
  if(pm!=null){const dm=m-pm,dopp=o-po;
   if(dm>0&&dopp===0){if(side==='me')pts+=dm;else{side='me';pts=dm;}}
   else if(dopp>0&&dm===0){if(side==='opp')pts+=dopp;else{side='opp';pts=dopp;}}
   else if(dm!==0||dopp!==0){side=null;pts=0;}}
  pm=m;po=o;});
 return {side,pts,show:!!side&&pts>=6};}
const BB=['nba','ncaamb','ncaawb','euroleague'];
// Last five minutes of the last period (or any overtime), margin five or less. The label comes from the scoreboard's own detail text.
function clutchModel(sport,detail,me,opp){
 if(!BB.includes(sport))return {on:false};
 const m=/^(Q4|H2|OT\d?)\s+(\d{1,2}):(\d{2})/.exec(String(detail||'').trim());if(!m)return {on:false};
 const a=num(me),b=num(opp);if(a==null||b==null)return {on:false};
 const secs=+m[2]*60+ +m[3];
 return {on:secs<=300&&Math.abs(a-b)<=5,secs,margin:Math.abs(a-b)};}

// Soccer: minute and rail position from the server's clock; goal and card counts only when the server sent them. 'minute' past 90
// (stoppage or extra time) pins the rail to the end.
function soccerModel(sc){
 if(!sc||sc.sport!=='soccer')return null;
 const min=num(sc.minute),ex=num(sc.extra)||0,ht=!!sc.ht;
 if(min==null&&!ht)return null;
 const cnt=o=>o&&num(o.home)!=null&&num(o.away)!=null?{home:Math.max(0,+o.home),away:Math.max(0,+o.away)}:null;
 const last=sc.last&&(sc.last.kind==='goal'||sc.last.kind==='red')?sc.last:null;
 return {home:sc.home||'',away:sc.away||'',ht,minute:min,extra:ex,
  label:ht?'HT':(min!=null?min+(ex>0?'+'+ex:'')+"'":''),
  pct:ht?0.5:(min==null?null:Math.min(1,Math.max(0,min/90))),
  goals:num(sc.goals),reds:cnt(sc.reds),yellows:cnt(sc.yellows),last};}
// A moment is a real increase between two looks at the same game (never the first look, never a drop, never a jump over 3).
function soccerMoment(prev,sc){const m=soccerModel(sc);if(!m||!prev)return null;
 const rt=r=>r?r.home+r.away:null,r=rt(m.reds);
 if(prev.r!=null&&r!=null&&r>prev.r&&r-prev.r<=2)return 'red';
 if(prev.g!=null&&m.goals!=null&&m.goals>prev.g&&m.goals-prev.g<=3)return 'goal';
 return null;}
// Baseball: every field null unless the server sent a valid one.
function baseballModel(sc){
 if(!sc||sc.sport!=='mlb')return null;
 const inn=num(sc.inning);if(inn==null||inn<1)return null;
 const half=['top','bot','mid','end'].includes(sc.half)?sc.half:null;
 const ok=(v,hi)=>{const n=num(v);return n!=null&&n>=0&&n<=hi&&n===Math.floor(n)?n:null;};
 const b=Array.isArray(sc.bases)&&sc.bases.length===3?sc.bases.map(x=>!!x):null;
 return {home:sc.home||'',away:sc.away||'',inning:inn,half,bases:b,outs:ok(sc.outs,3),balls:ok(sc.balls,3),strikes:ok(sc.strikes,2),runs:num(sc.runs)};}
function runScored(prev,sc){const m=baseballModel(sc);return !!m&&prev!=null&&m.runs!=null&&m.runs>prev&&m.runs-prev<=6;}
const ordn=n=>n+(n%100>=11&&n%100<=13?'th':({1:'st',2:'nd',3:'rd'}[n%10]||'th'));
function inningLabel(m){return (m.half==='top'?'Top ':m.half==='bot'?'Bot ':m.half==='mid'?'Mid ':m.half==='end'?'End ':'')+ordn(m.inning);}

// ---- drawing ----
function rinkSvg(m){
 const atk=m.attack,x=atk==='home'?130:0,w=70;
 return `<svg class="scn-rink" viewBox="0 0 200 85" preserveAspectRatio="xMidYMid meet" aria-hidden="true">
 <defs><linearGradient id="scnice" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="var(--ice1)"/><stop offset="1" stop-color="var(--ice2)"/></linearGradient>
 <linearGradient id="scnshim" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#ffb020" stop-opacity="0"/><stop offset=".5" stop-color="#ffb020" stop-opacity=".5"/><stop offset="1" stop-color="#ffb020" stop-opacity="0"/></linearGradient>
 <clipPath id="scnzclip"><rect x="${x}" y="0" width="${w}" height="85"/></clipPath><clipPath id="scnclip"><rect x="1" y="1" width="198" height="83" rx="22"/></clipPath></defs>
 <rect x="1" y="1" width="198" height="83" rx="22" fill="url(#scnice)" stroke="var(--ice-edge)" stroke-width="1.6"/>
 <g clip-path="url(#scnclip)">${atk?`<rect class="scn-zone" x="${x}" y="0" width="${w}" height="85" fill="#ffb020" opacity=".14"/><g clip-path="url(#scnzclip)"><g class="scn-shimg ${atk==='home'?'fwd':'back'}"><rect class="scn-shim" x="${atk==='home'?x-30:x+w}" y="0" width="30" height="85" fill="url(#scnshim)"/></g></g>`:''}
 <line x1="100" y1="0" x2="100" y2="85" stroke="#d6403a" stroke-width="2.2" opacity=".85"/>
 <line x1="70" y1="0" x2="70" y2="85" stroke="#2b63c9" stroke-width="2.6" opacity=".85"/><line x1="130" y1="0" x2="130" y2="85" stroke="#2b63c9" stroke-width="2.6" opacity=".85"/>
 <line x1="12" y1="0" x2="12" y2="85" stroke="#d6403a" stroke-width="1" opacity=".7"/><line x1="188" y1="0" x2="188" y2="85" stroke="#d6403a" stroke-width="1" opacity=".7"/></g>
 <circle cx="100" cy="42.5" r="13" fill="none" stroke="#2b63c9" stroke-width="1.2" opacity=".7"/><circle cx="100" cy="42.5" r="1.8" fill="#2b63c9" opacity=".8"/>
 <g fill="none" stroke="#d6403a" stroke-width="1.1" opacity=".75"><circle cx="42" cy="22" r="9"/><circle cx="42" cy="63" r="9"/><circle cx="158" cy="22" r="9"/><circle cx="158" cy="63" r="9"/></g>
 <g fill="#d6403a" opacity=".8"><circle cx="42" cy="22" r="1.4"/><circle cx="42" cy="63" r="1.4"/><circle cx="158" cy="22" r="1.4"/><circle cx="158" cy="63" r="1.4"/></g>
 <path d="M12 36a7 7 0 0 1 0 13z" fill="#5aa0e8" opacity=".55" stroke="#d6403a" stroke-width=".8"/><path d="M188 36a7 7 0 0 0 0 13z" fill="#5aa0e8" opacity=".55" stroke="#d6403a" stroke-width=".8"/>
 </svg>`;}
function hockeyHtml(sc,clock){
 const m=hockeyModel(sc,clock);if(!m)return '';const pp=m.pp;
 const left=pp&&pp.left!=null?`<b class="scn-t" data-ppend="${pp.ends}">${mmss(pp.left)}</b>`:'';
 const badge=pp?`<span class="scn-badge pp"><i class="scn-pulse"></i>Power play${pp.men?` <b>${pp.men}</b>`:''}${left}</span>`:'';
 return `<div class="scn scn-hk${pp?' haspp':''}" data-scn="nhl" role="img" aria-label="${pp?escs(pp.abbr)+' on the power play':'Hockey rink'}">
  <div class="scn-top"><span class="scn-tm${pp&&pp.side==='away'?' adv':''}">${escs(m.away)}</span>${badge}<span class="scn-tm${pp&&pp.side==='home'?' adv':''}">${escs(m.home)}</span></div>
  <div class="scn-stage">${rinkSvg(m)}</div></div>`;}

function courtSvg(){return `<svg class="scn-court" viewBox="0 0 200 85" preserveAspectRatio="xMidYMid meet" aria-hidden="true">
 <rect x="1" y="1" width="198" height="83" rx="10" fill="var(--wood1)" stroke="var(--wood-edge)" stroke-width="1.6"/>
 <rect x="1" y="1" width="198" height="83" rx="10" fill="url(#scnplank)" opacity=".5"/>
 <defs><pattern id="scnplank" width="12" height="85" patternUnits="userSpaceOnUse"><rect width="6" height="85" fill="rgba(255,255,255,.07)"/></pattern></defs>
 <rect x="1" y="27" width="51" height="31" fill="var(--wood2)" stroke="rgba(255,255,255,.8)" stroke-width="1.3"/>
 <g fill="none" stroke="rgba(255,255,255,.8)" stroke-width="1.3"><path d="M52 31.5a11 11 0 0 1 0 22"/><path d="M1 8H22a34.5 34.5 0 0 1 0 69H1"/><path d="M199 30a12.5 12.5 0 0 0 0 25"/><line x1="199" y1="1" x2="199" y2="84"/></g>
 <line x1="7" y1="36" x2="7" y2="49" stroke="#fff" stroke-width="2"/><circle cx="12.5" cy="42.5" r="3.2" fill="none" stroke="#ff7a2e" stroke-width="1.7"/>
 </svg>`;}
function runHtml(rm,ab){
 const who=rm.show?(rm.side==='me'?ab.me:ab.opp):'',w=rm.show?Math.min(rm.pts,16)/16*50:0;
 return `<div class="scn-run${rm.show?' on '+(rm.side==='me'?'me':'opp'):''}"><div class="scn-rail"><i class="scn-fill" style="width:${w}%"></i></div>
  <div class="scn-runlab"><span>${escs(ab.me)}</span><b>${rm.show?escs(who)+' on a '+rm.pts+'-0 run':'No run'}</b><span>${escs(ab.opp)}</span></div></div>`;}
function basketHtml(r,l){
 const sc=l&&l.sc;if(!sc||!BB.includes(l.sport))return '';
 const plays=(r.story&&r.story.plays)||[],rm=runModel(plays),cl=clutchModel(l.sport,sc.detail,sc.me,sc.opp);
 return `<div class="scn scn-bb${cl.on?' clutch':''}" data-scn="bb" role="img" aria-label="${cl.on?'Clutch time. ':''}Basketball court">
  <div class="scn-top"><span class="scn-badge${cl.on?' clu':' quiet'}">${cl.on?'<i class="scn-pulse"></i>Clutch time':'Half court'}</span></div>
  <div class="scn-stage">${courtSvg()}</div>${plays.length>1?runHtml(rm,{me:sc.abbr||'',opp:sc.opp_abbr||''}):''}</div>`;}

function pitchSvg(m){
 const x=m.pct==null?null:1+m.pct*198;
 return `<svg class="scn-pitch" viewBox="0 0 200 85" preserveAspectRatio="xMidYMid meet" aria-hidden="true">
 <defs><pattern id="scngrass" width="20" height="85" patternUnits="userSpaceOnUse"><rect width="10" height="85" fill="rgba(255,255,255,.06)"/></pattern></defs>
 <rect x="1" y="1" width="198" height="83" rx="8" fill="var(--grass1)" stroke="var(--grass-edge)" stroke-width="1.6"/>
 <rect x="1" y="1" width="198" height="83" rx="8" fill="url(#scngrass)"/>
 <g fill="none" stroke="rgba(255,255,255,.78)" stroke-width="1.1"><line x1="100" y1="1" x2="100" y2="84"/><circle cx="100" cy="42.5" r="12"/>
 <rect x="1" y="21" width="30" height="43"/><rect x="1" y="32" width="11" height="21"/><rect x="169" y="21" width="30" height="43"/><rect x="188" y="32" width="11" height="21"/>
 <path d="M31 36a9 9 0 0 1 0 13"/><path d="M169 36a9 9 0 0 0 0 13"/></g>
 <circle cx="100" cy="42.5" r="1.6" fill="rgba(255,255,255,.85)"/>
 ${x==null?'':`<line class="scn-sweep" x1="${x.toFixed(1)}" y1="2" x2="${x.toFixed(1)}" y2="83" stroke="#ffb020" stroke-width="1.4" opacity=".75"/>`}
 </svg>`;}
function cardPips(r,y){const one=(n,c)=>n>0?`<i class="scn-cd ${c}"></i>${n>1?'<em>'+n+'</em>':''}`:'';
 return (r?one(r,'r'):'')+(y?one(y,'y'):'');}
function soccerHtml(sc){
 const m=soccerModel(sc);if(!m)return '';
 const rr=m.reds,yy=m.yellows,pip=side=>{const h=cardPips(rr?rr[side]:0,yy?yy[side]:0);return h?`<span class="scn-cards">${h}</span>`:'';};
 const red=rr&&(rr.home+rr.away)>0;
 return `<div class="scn scn-sc${red?' hasred':''}" data-scn="soccer" role="img" aria-label="Soccer pitch${m.label?', '+escs(m.label):''}${red?', a red card shown':''}">
  <div class="scn-top"><span class="scn-tm">${escs(m.away)}${pip('away')}</span><span class="scn-badge${m.ht?' quiet':''}">${m.ht?'Half time':'<i class="scn-pulse"></i><b>'+escs(m.label)+'</b>'}</span><span class="scn-tm">${escs(m.home)}${pip('home')}</span></div>
  <div class="scn-stage">${pitchSvg(m)}</div>
  ${m.pct!=null?`<div class="scn-run on"><div class="scn-rail scn-mrail"><i class="scn-mfill" style="width:${(m.pct*100).toFixed(1)}%"></i><b class="scn-ht"></b></div></div>`:''}</div>`;}

function diamondSvg(m){
 const pts=[[128,46],[100,18],[72,46]];   // first, second, third
 const base=(i)=>{const [x,y]=pts[i],on=m.bases&&m.bases[i];return `<rect class="scn-base${on?' on':''}" x="${x-5}" y="${y-5}" width="10" height="10" rx="1.5" transform="rotate(45 ${x} ${y})"/>`;};
 return `<svg class="scn-diamond" viewBox="0 0 200 85" preserveAspectRatio="xMidYMid meet" aria-hidden="true">
 <rect x="1" y="1" width="198" height="83" rx="10" fill="var(--grass1)" stroke="var(--grass-edge)" stroke-width="1.6"/>
 <path d="M100 82L8 30A116 116 0 0 1 192 30Z" fill="rgba(255,255,255,.05)"/>
 <path d="M100 74L128 46L100 18L72 46Z" fill="var(--dirt)" stroke="rgba(255,255,255,.8)" stroke-width="1.2"/>
 <circle cx="100" cy="46" r="9" fill="var(--grass1)" opacity=".55"/><circle cx="100" cy="46" r="2.2" fill="var(--dirt)" stroke="rgba(255,255,255,.7)" stroke-width=".6"/>
 ${base(0)}${base(1)}${base(2)}
 <path d="M100 79l5-4v-4h-10v4z" fill="#fff" stroke="rgba(0,0,0,.25)" stroke-width=".5"/>
 </svg>`;}
function baseballHtml(sc){
 const m=baseballModel(sc);if(!m)return '';
 const dots=m.outs==null?'':`<span class="scn-outs" aria-label="${m.outs} out">${[0,1,2].map(i=>`<i class="${i<m.outs?'on':''}"></i>`).join('')}<small>out</small></span>`;
 const cnt=m.balls!=null&&m.strikes!=null?`<span class="scn-count"><b>${m.balls}-${m.strikes}</b><small>count</small></span>`:'';
 const on=m.bases?m.bases.filter(Boolean).length:0;
 return `<div class="scn scn-bs" data-scn="mlb" role="img" aria-label="Baseball diamond, ${escs(inningLabel(m))}${m.bases?', '+on+' runner'+(on===1?'':'s')+' on':''}${m.outs!=null?', '+m.outs+' out':''}">
  <div class="scn-top"><span class="scn-tm">${escs(m.away)}</span><span class="scn-badge"><i class="scn-pulse"></i>${escs(inningLabel(m))}</span><span class="scn-tm">${escs(m.home)}</span></div>
  <div class="scn-stage">${diamondSvg(m)}</div>
  ${dots||cnt?`<div class="scn-bsrow">${dots}${cnt}</div>`:''}</div>`;}

function sceneStrip(r){try{const l=r&&r.leg;if(!l||l.state!=='live')return '';
 if(l.sport==='nhl'&&r.scene)return `<div class="scnwrap">${hockeyHtml(r.scene,curClock(S.gameOpen))}</div>`;
 if(l.sport==='soccer'&&r.scene)return `<div class="scnwrap">${soccerHtml(r.scene)}</div>`;
 if(l.sport==='mlb'&&r.scene)return `<div class="scnwrap">${baseballHtml(r.scene)}</div>`;
 if(BB.includes(l.sport))return `<div class="scnwrap">${basketHtml(r,l)}</div>`;
 }catch(e){}return '';}

// ---- live behaviour ----
function curClock(t){const c=(typeof S!=='undefined'&&S.clk||{})[t];if(!c)return null;return typeof clkVal==='function'?clkVal(c,Date.now()):c.secs;}
function still(){try{return !(typeof Motion!=='undefined'&&Motion.ok&&Motion.ok());}catch(e){return true;}}
function horn(kind){if(still())return;const st=document.querySelector('#sheet .scn .scn-stage');if(!st)return;
 const h=document.createElement('div');h.className='scn-horn'+(kind==='red'?' red':kind==='run'?' run':'');h.innerHTML='<i></i><i></i><i></i><b>'+(kind==='red'?'RED CARD':kind==='run'?'RUN':'GOAL')+'</b>';st.appendChild(h);setTimeout(()=>{try{h.remove();}catch(e){}},1800);}
function update(r){try{const root=document.querySelector('#sheet .scn');if(!root)return;
 const t=S.gameOpen;S.scnGoals=S.scnGoals||{};
 if(r&&r.scene&&r.leg&&r.leg.sport==='nhl'){const prev=S.scnGoals[t];if(goalHorn(prev,r.scene))horn('goal');if(r.scene.goals!=null)S.scnGoals[t]=r.scene.goals;}
 else if(r&&r.scene&&r.leg&&r.leg.sport==='soccer'){const prev=S.scnGoals[t],mo=soccerMoment(prev,r.scene);if(mo)horn(mo);
  const m=soccerModel(r.scene);if(m)S.scnGoals[t]={g:m.goals,r:m.reds?m.reds.home+m.reds.away:null};}
 else if(r&&r.scene&&r.leg&&r.leg.sport==='mlb'){const prev=S.scnGoals[t];if(runScored(prev,r.scene))horn('run');const m=baseballModel(r.scene);if(m&&m.runs!=null)S.scnGoals[t]=m.runs;}
 const on=!document.hidden&&!(S.live_ok===false);root.classList.toggle('on',on);}catch(e){}}
function tick(){try{const e=document.querySelector('#sheet [data-ppend]');if(!e)return;const c=curClock(S.gameOpen);const v=ppLeft(e.dataset.ppend,c);
 if(v==null){const b=e.closest('.scn-badge');if(b&&e.parentNode)e.remove();return;}
 const t=mmss(v);if(e.textContent!==t)e.textContent=t;}catch(x){}}
function install(){if(typeof document==='undefined')return;
 if(typeof gameAfterPaint==='function'){const o=gameAfterPaint;gameAfterPaint=function(r){o(r);update(r);};}
 if(typeof clkTick==='function'){const o=clkTick;clkTick=function(){o();tick();};}
 document.addEventListener('visibilitychange',()=>{try{const s=document.querySelector('#sheet .scn');if(s)s.classList.toggle('on',!document.hidden);}catch(e){}});}
install();
return {ppLeft,hockeyModel,goalHorn,runModel,clutchModel,hockeyHtml,basketHtml,soccerModel,soccerMoment,soccerHtml,baseballModel,runScored,baseballHtml,inningLabel,sceneStrip,update,tick};
})();
if(typeof module!=='undefined'&&module.exports)module.exports=Scenes;
