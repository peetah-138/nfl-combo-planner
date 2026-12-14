// ---------------- one game, live
async function openGame(t){if(!t)return;S.comboOpen=null;S.ideaOpen=null;S.gameOpen=t;S.gxWant=false;clearTimeout(S.gxT);S.gameSig=null;S.gtab=null;S.gtabPos=null;S.gtabScroll=null;S.pbpStep=null;S.pbpOpen={};S.pbpSeen=null;S.pbpBall=null;pushOpen('Game');await drawGame();}
// The open game sheet redraws on its own: on every Mac tick, on a score event for this game, and on a slow timer if the
// live link is down. It only repaints when something changed (and keeps its scroll place), and the clock below it counts
// down between updates while it is running. Only the first draw waits for the slide-in to finish.
/* Plain-English problem states: a failed load offers Try again, a missing game says why. Never a bare "not found". */
function gameErr(failed){return failed?`<div class="gerr"><h3>This game didn't load</h3><p>Check your connection and try again. Your bets are not affected.</p><button class="btn acc" type="button" onclick="gameRetry(this)">Try again</button></div>`
 :`<div class="gerr"><h3>This game isn't on the board</h3><p>It may have finished and been paid out. Check Results for the final.</p></div>`;}
function gameRetry(b){if(b)b.disabled=true;S.gameSig=null;const pb=document.querySelector('#sheet .pbody');if(pb)pb.innerHTML=pushSkel();drawGame();}
function gxAgain(){if(S.gxWant&&S.gameOpen&&$('#modal').classList.contains('on')){clearTimeout(S.gxT);S.gxT=setTimeout(drawGame,2500);}}   // team data still loading: look again soon, however this draw ends
async function drawGame(){const t=S.gameOpen;if(!t||!$('#modal').classList.contains('on'))return;
 if(S.gameBusy||S.scrub){gxAgain();return;}   // a finger on the chart holds the page still
 if(typeof gtabHeld==='function'&&gtabHeld()){clearTimeout(S.gtabRT);S.gtabRT=setTimeout(drawGame,700);return;}   // #218: a finger on the tab row too
 const sh=$('#sheet');S.gameBusy=true;S.gameAt=Date.now();
 try{const [r]=await Promise.all([api('/app/api/game?t='+encodeURIComponent(t)).catch(()=>null),S.gameSig?null:pushWait()]);if(S.gameOpen!==t)return;
  if(!r||!r.leg){if(!S.gameSig)pushFill(gameErr(!r),'Game');gxAgain();return;}
  frSet('G',r.fresh);clkNote(t,r.leg);S.gameHot=(r.fast|0)>=2;   // (#1215) a late, close or held game: look again sooner (the server still decides how fresh the score is)
 
  S.gxWant=!!(r.detail&&r.detail.gxp);clearTimeout(S.gxT);gxAgain();   // last 5 / season leaders still being fetched: look again soon, quietly
  const sig=JSON.stringify([r.leg,r.combos,r.story,r.whatif,r.detail,r.scene,r.pbp,r.buy]);
  if(sig===S.gameSig&&sh.querySelector('.board2')){frTick();return;}
  S.gameSig=sig;const top=sh.scrollTop;paintGame(r);sh.scrollTop=top;frTick();
 }finally{S.gameBusy=false;}}
const CLK_SPORTS=['nba','ncaamb','ncaawb','nhl','ahl','euroleague'];
/* The game clock between polls (display only; nothing reads it for a buy or sell). Rule: inside a period the shown time never
   goes UP. It ticks locally only after two polls showed the clock moving, never more than CLK_TICK_MAX seconds past the last
   poll (so a dead ball, timeout or free throws cannot keep it running), and a poll that is behind our tick holds the shown
   value instead of snapping back. A new period label, or a source that rewound by more than CLK_REWIND seconds, resets it. */
const CLK_TICK_MAX=10,CLK_REWIND=5,CLK_GRACE=25000;
function clkVal(c,now){let v=c.run?c.secs-Math.min(CLK_TICK_MAX,Math.floor((now-c.recv)/1000)):c.secs;v=Math.max(0,v);if(c.shown!=null&&v>c.shown)v=c.shown;c.shown=v;return v;}
function clkNote(t,l){S.clk=S.clk||{};const sc=l.sc,m=sc&&l.state==='live'&&CLK_SPORTS.includes(l.sport)?/^(.*?)\s*(\d{1,2}):(\d{2})$/.exec(sc.detail||''):null;
 if(!m){delete S.clk[t];return;}
 const lab=m[1].trim(),srv=+m[2]*60+ +m[3],p=S.clk[t],now=Date.now();
 if(!p||p.lab!==lab||srv>p.srv+CLK_REWIND){S.clk[t]={lab,srv,secs:srv,recv:now,run:false,shown:srv,chg:now};return;}   // first look, new period, or a real correction
 const cur=clkVal(p,now);
 if(srv===p.srv){if(p.run&&now-p.chg<CLK_GRACE)return;S.clk[t]={lab,srv,secs:cur,recv:now,run:false,shown:cur,chg:p.chg};return;}   // same value again: stopped (the old 25 s grace only covers a slow feed, and ticking is capped anyway)
 S.clk[t]={lab,srv,secs:Math.min(srv,cur),recv:now,run:srv<p.srv,shown:cur,chg:now};}   // moved down: running; moved up a little: hold
function clkTick(){document.querySelectorAll('[data-clk]').forEach(e=>{const c=(S.clk||{})[e.dataset.clk];if(!c)return;const v=clkVal(c,Date.now());
 const t=c.lab+' '+Math.floor(v/60)+':'+String(v%60).padStart(2,'0');if(e.textContent!==t)e.textContent=t;});}
/* "What I have in this game", one quiet line right under the score (display only; it says how many and how much, not which bet, because the header already names a single bet). The phone's first screen is score and clock,
   this line, then the live board; the overview tab's "Your bets on it / Riding on it" cells are hidden on a phone because this
   says the same thing. Plain words (never "Combo N"), the money is plain text (never a count-up), and nothing is drawn when
   there are no bets. The entrance slide plays once per game, not on every refresh. */
function gamePos(r){const cs=(r&&r.combos)||[];if(!cs.length)return '';const t=S.gameOpen,first=S.gposT!==t;S.gposT=t;
 const tot=cs.reduce((a,c)=>a+(+c.pays||0),0);
 const what=cs.length===1?(cs[0].single?'1 bet on this game':'1 combo with this game'):cs.length+' bets on this game';
 return `<div class="gpos${first?' in':''}" data-gpos="${cs.length}"><b class="gpw">${esc(what)}</b>${tot>0?`<span class="gpm">could pay ${money(tot)}</span>`:''}</div>`;}
function paintGame(r){const t=S.gameOpen;S.gameR=r;{const gb=document.querySelector('#sheet .gtabs');if(gb)S.gtabScroll=gb.scrollLeft;}
 const l=r.leg,sc=l.sc,st=r.story||{ticks:[],plays:[]};const ch=l.live!=null?l.live:l.chance;const lc=legCls(l);
 const wr=winRange(r,st),pts=wr.pts;
 const plays=st.plays.slice().reverse();
 const ov=`<div class="dkpis gdk"><div><span>${l.kind==='spread'?'Chance it covers':l.kind==='total'?'Chance it hits':esc(short(l.name))+' to win'}</span><b class="${ch>=.5?'up':'down'}" data-num="gc:${t}" data-v="${ch}" data-f="pct">${pct(ch)}</b></div><div><span>Your bets on it</span><b>${r.combos.length}</b></div><div><span>Riding on it</span><b>${money(r.combos.reduce((a,c)=>a+c.pays,0))}</b></div><div><span>Score changes</span><b>${Math.max(0,st.plays.length-1)}</b></div></div>
  <div class="chartbox">${winChart(pts,st.plays,wr)}</div>
  <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,300px),1fr));gap:16px">
   <div><h2 style="margin:0 0 6px">Scoring</h2>${plays.length>1?plays.slice(0,-1).map((p,i)=>{const prev=plays[i+1];const mine=p.me>prev.me;return `<div class="moment"><span class="k" style="color:${mine?'var(--yes)':'var(--no)'}">${mine?'▲':'▼'}</span><span>${mine?esc(short(l.name)):esc(short(l.opp||'Them'))} score · <b>${p.me}–${p.opp}</b> <span class="m">${esc(p.detail||'')}</span></span><time>${ago2(p.ts)}</time></div>`;}).join(''):'<div class="m">No score changes recorded yet.</div>'}</div>
   <div><h2 style="margin:0 0 6px">Your bets on this game</h2>${r.combos.map(c=>`<div class="moment" ${c.single?'':`style="cursor:pointer" data-t="${esc(c.t)}" onclick="openCombo(this.dataset.t)"`}><span class="k">${c.single?'📏':'🎯'}</span><span><b>${esc(c.single?betPlain(c):c.label)}</b>${(c.parts||[]).length>1&&(c.parts||[]).some(q=>q.plain)?`<span class="bparts">${c.parts.map(q=>esc(q.plain||'')+(q.matchup?' ('+esc(q.matchup)+')':'')).join(' + ')}</span>`:''} <span class="m">${c.single?(c.how?esc(c.how)+' · ':'')+pct(c.p)+' chance':c.legs+' picks · '+pct(c.p)+' to hit'}</span></span><b>${money(c.pays)}</b>${c.single&&typeof ssOpen==='function'?`<button class="btn yes sm" data-sss="${esc(c.t)}" onclick="event.stopPropagation();ssOpen('${c.t}')">Sell</button>`:''}</div>`).join('')||'<div class="m">None pending.</div>'}
   ${r.whatif?`<h2 style="margin:16px 0 6px">What if…</h2><div class="whatif"><div class="wi up"><span>${esc(short(l.name))} get the next ${esc(r.whatif.unit)}</span><b>${pct(r.whatif.up)}</b><small>to win${r.combos[0]&&r.combos[0].if_up!=null?` · ${esc(r.combos[0].label)} worth ≈${money(r.combos[0].if_up)}`:''}</small></div>
    <div class="wi down"><span>${esc(short(l.opp||'They'))} get it</span><b>${pct(r.whatif.down)}</b><small>to win${r.combos[0]&&r.combos[0].if_down!=null?` · ≈${money(r.combos[0].if_down)}`:''}</small></div></div>
    ${r.combos[0]&&r.combos[0].now!=null?`<div class="m" style="font-size:12px;margin-top:6px">Worth ≈${money(r.combos[0].now)} now. Estimates use Kalshi's usual cash-out discount.</div>`:''}`:''}</div></div>
  ${l.url?`<div class="row" style="margin-top:14px"><a class="btn" href="${esc(l.url)}" target="_blank">Kalshi game page ↗</a></div>`:''}`;
 pushFill(`<div class="dhead"><div><div class="m dsport">${esc(SPN[l.sport]||l.sport)}${(l.state==='live'||l.on)&&l.phase!=='probably_over'&&l.phase!=='waiting'?' · <span style="color:var(--live)">LIVE</span>':''} <span class="fresh dfresh" data-fr="G">${frTxt('G')}</span></div>
   ${l.matchup&&l.found!==false?`<h3 style="font-size:20px">${ICON[l.sport]||''} ${l.kind==='total'||l.kind==='spread'?'Game: ':''}${esc(l.matchup)}</h3><div class="bwhat">Your bet: ${esc(betPlain(l))}</div>`:l.matchup?`<h3 style="font-size:20px">${ICON[l.sport]||''} ${esc(betPlain(l))}</h3><div class="bwhat">${betWhere(l)}</div>`:`<h3 style="font-size:20px">${ICON[l.sport]||''} ${esc(l.name)}${l.opp?` <span class="m" style="font-weight:500">vs ${esc(l.opp)}</span>`:''}</h3>`}</div></div>
  <div class="board2 ${lc}">${sc?`<div class="tm2"><div><span>${esc(sc.abbr)}${scbPoss(r.detail,sc.abbr)}</span>${scbTimeouts(r.detail,sc.abbr)}</div><b data-num="sm:${t}" data-v="${sc.me}" data-f="int" data-still="1">${sc.me}</b></div><div class="mid2"><div class="clk"${(S.clk||{})[t]?` data-clk="${esc(t)}"`:''}>${(l.state==='live'||l.on)&&l.phase!=='probably_over'&&l.phase!=='waiting'?'<span class="live-dot"></span>':''}${esc(sc.detail||'')}</div><div class="m">${(l.state==='live'||l.on)&&l.phase!=='probably_over'&&l.phase!=='waiting'?'in progress':''}${l.src==='kalshi'?'<div style="font-size:10.5px;opacity:.75">score from Kalshi</div>':''}</div></div><div class="tm2 r"><b data-num="so:${t}" data-v="${sc.opp}" data-f="int" data-still="1">${sc.opp}</b><div><span>${scbPoss(r.detail,sc.opp_abbr)}${esc(sc.opp_abbr)}</span>${scbTimeouts(r.detail,sc.opp_abbr)}</div></div>`:
   `<div class="mid2" style="grid-column:1/-1"><div class="clk">${esc(l.note||l.starts||'Not started')}</div></div>`}</div>
  ${gamePos(r)}${fieldStrip(gameStepDetail(r),l)}${lastPlayLine(r)}${typeof Scenes!=='undefined'?Scenes.sceneStrip(r):''}${gameRows(r)}${typeof tkrGameHtml==='function'?tkrGameHtml(t):''}${sideChartBox(r)}
  ${gameTabsHtml(r,ov)}${gameOthers(t)}${gameBuyBar(r)}`,l.matchup&&l.found!==false?l.matchup:l.opp?short(l.name)+' vs '+short(l.opp):l.name);gameAfterPaint(r);if(typeof tkrGameLoad==='function')tkrGameLoad(t);}
/* The live field strip (football only, display only): our own art from ESPN's team colours. A 100-yard field with the
   two end zones tinted, a yard ruler (G 10 20 30 40 50 40 30 20 10 G), a ball at the line of scrimmage, a possession
   arrow pointing the way the offence is driving, a yellow first-down line and red-zone shading inside the 20. The ball
   slides to the new spot when the play changes (CSS transition; prefers-reduced-motion respected). Nothing here is read
   by any buy/sell path, and a bad or missing feed just returns '' so the page still works. */
/* A team colour, safe to drop into an inline style: a 6-hex-digit colour (with or without a leading #) becomes
   #rrggbb; anything else (empty, a name, something odd in the feed) falls back to the given CSS variable. The rest
   of the strip escapes its text with esc(); colours are the one place a raw feed value reaches a style attribute. */
/* The game page's pinned buy buttons (#113): each team's Kalshi price now as a chance and what $1 turns into after the
   fee ("IND · 24% · 3.96x"). A tap opens the buy sheet for that side, which prices it afresh; nothing is bought here. */
function gameBuyBar(r){const b=((r&&r.buy)||[]).filter(s=>/^[A-Z0-9._-]+$/.test(s.t||''));if(b.length<2)return '';const sp=(r.leg||{}).sport||'';
 return `<div class="gbuy" role="group" aria-label="Buy a team straight. Tap one to see the price and confirm first.">${b.map(s=>`<button type="button" aria-label="Buy ${esc(short(s.name)||s.t)} at ${Math.round(s.ask*100)} cents, pays ${(+s.mult).toFixed(2)} times" data-t="${esc(s.t)}" onclick="sbOpen(this.dataset.t,'${/^[a-z0-9_]+$/.test(sp)?sp:''}')"><b>${esc(short(s.name)||s.t)}</b><small>Buy · ${Math.round(s.ask*100)}% · ${(+s.mult).toFixed(2)}x</small></button>`).join('')}</div>`;}
/* Kalshi-style team rows (#1176, display only): one row per side with the score, the win chance and an outlined payout pill
   ("pays 3.96x", the same number the pinned buy buttons show). Only for a win market (a spread or total has no "other team"
   chance) with two sides; anything else draws nothing. The second side's chance is 1 minus the first's. Nothing here is
   tappable and nothing reads from it to buy or sell. */
function gameSides(r){const l=(r&&r.leg)||{};if(!l.name||!l.opp||(l.kind&&l.kind!=='win'))return null;const b=(r.buy||[]);if(b.length>2)return null;
 const ch=l.live!=null?l.live:l.chance;if(ch==null)return null;const sc=l.sc,shown=sc&&(l.state==='live'||l.phase==='over'||l.state==='over');
 const bd=((r.detail||{}).board)||{};const home=bd.home||{},away=bd.away||{};const mine=sc&&sc.abbr?String(sc.abbr).toUpperCase():'';
 const mineHome=mine&&home.abbr&&String(home.abbr).toUpperCase()===mine,mineAway=mine&&away.abbr&&String(away.abbr).toUpperCase()===mine;
 const mult=i=>{const x=b[i];return x&&x.mult>0?+x.mult:null;};
 return [{abbr:(sc&&sc.abbr)||'',name:short(l.name),ch:ch,score:shown&&sc&&sc.me!=null?sc.me:null,mult:mult(0),col:fcolor(mineHome?home.color:mineAway?away.color:'','var(--acc)'),k:'a'},
  {abbr:(sc&&sc.opp_abbr)||'',name:short(l.opp),ch:1-ch,score:shown&&sc&&sc.opp!=null?sc.opp:null,mult:mult(1),col:fcolor(mineHome?away.color:mineAway?home.color:'','var(--sub)'),k:'b'}];}
function gameRows(r){const sd=gameSides(r);if(!sd)return '';const t=S.gameOpen;
 return `<div class="gtrs" role="list" aria-label="Teams">${sd.map(x=>`<div class="gtr${x.ch>=.5?' lead':''}" role="listitem"><i class="gtd" style="background:${x.col}"></i>
  <span class="gtn"><b>${esc(x.abbr||x.name)}</b>${x.abbr?`<small>${esc(x.name)}</small>`:''}</span>${x.score!=null?`<span class="gts" data-num="gs:${t}:${x.k}" data-v="${x.score}" data-f="int" data-still="1">${x.score}</span>`:''}
  <b class="gtc" data-num="gr:${t}:${x.k}" data-v="${x.ch}" data-f="pct">${pct(x.ch)}</b>
  ${x.mult?`<span class="gtp" style="color:${x.col}" aria-label="Pays ${x.mult.toFixed(2)} times your stake">${x.mult.toFixed(2)}x</span>`:''}</div>`).join('')}</div>`;}
/* The other live games, one tap each (display only). Reads the Games list the app already keeps (S.games); if the page has not
   loaded it yet it asks once, shows a skeleton meanwhile, and a failed ask says so with Try again. No live game = nothing drawn. */
function oxList(t){return ((S.games||{}).games||[]).filter(g=>GLIVE(g)&&(g.ticker||'')!==t&&g.ticker);}
function oxChips(t){const a=oxList(t);if(!a.length)return '';
 return a.slice(0,12).map(g=>{const sc=g.sc||{},a1=sc.abbr||short(g.name),b1=sc.opp_abbr||short(g.opp||'');
  return `<button type="button" class="gox-c" data-t="${esc(g.ticker)}" onclick="openGame(this.dataset.t)" aria-label="Open ${esc(a1)} against ${esc(b1)}, live"><i class="gox-l"></i><span class="gox-n">${esc(a1)} <b>${sc.me!=null?sc.me:''}</b></span><span class="gox-n">${esc(b1)} <b>${sc.opp!=null?sc.opp:''}</b></span><small>${esc(sc.detail||'Live')}</small></button>`;}).join('');}
function gameOthers(t){if(S.games){if(S.gamesAt&&Date.now()-S.gamesAt>60000)goxLoad();   /* older than a minute: show what we have, refetch quietly (the strip fills in place) */
 const c=oxChips(t);return c?`<div class="gox" aria-label="Other live games"><div class="gox-h">Other live games</div><div class="gox-r">${c}</div></div>`:'';}
 if(S.goxErr)return `<div class="gox"><div class="gox-h">Other live games</div><div class="m gox-e">Couldn't load them. <button type="button" class="btn" onclick="goxLoad(true)">Try again</button></div></div>`;
 goxLoad();return `<div class="gox" aria-busy="true"><div class="gox-h">Other live games</div><div class="gox-r"><i class="gox-s"></i><i class="gox-s"></i><i class="gox-s"></i></div></div>`;}
async function goxLoad(force){if(S.goxBusy)return;if(force)S.goxErr=false;S.goxBusy=true;
 try{const d=await api('/app/api/games');if(d&&d.games){S.games=d;S.gamesAt=Date.now();S.goxErr=false;}else S.goxErr=true;}catch(e){S.goxErr=true;}
 S.goxBusy=false;const el=document.querySelector('#sheet .gox');if(!el||!S.gameOpen||!$('#modal').classList.contains('on'))return;   // fill the strip in place: no whole-page redraw, so the scroll and the open tab stay put
 const h=gameOthers(S.gameOpen);if(h){const d=document.createElement('div');d.innerHTML=h;el.replaceWith(d.firstElementChild);}else el.remove();}
function fcolor(c,fb){c=(c||'').replace(/^#/,'');return /^[0-9a-f]{6}$/i.test(c)?'#'+c:fb;}
function fieldStrip(d,l){if(!d)return '';const b=d.board||{},sit=d.situation||{},dr=d.drive||{};
 const home=b.home||{},away=b.away||{};const hc=fcolor(home.color,'var(--no)'),ac=fcolor(away.color,'var(--yes)');
 // Where is the ball? Prefer the drive's yards-to-end-zone; fall back to the situation's yardLine (0 own goal → 100 foe).
 let ytz=dr.ballYardsToEndzone;if(ytz==null&&sit.yardLine!=null)ytz=100-sit.yardLine;
 // Who has it, and which way do they drive? Away attacks right (home's zone), home attacks left (away's zone).
 const offAbbr=possTeam(d);                        // '' when nobody is known to have it (never guessed from the ball spot)
 const homeHas=!!offAbbr&&!!home.abbr&&offAbbr===home.abbr.toUpperCase();
 const haveBall=ytz!=null;
 // Field goes 0..100 left→right in the 100-yard playing area. Everything inside .grass (ball, arrow, ticks, first-down line,
 // red zone) is positioned in % of the GRASS box, which already sits between the two end zones, so a spot at N yards from the
 // left goal line is simply left:N%. The ruler lives in .fld (the whole strip), so it keeps its own end-zone inset below.
 const EZ=100/12,play=100-2*EZ;
 // Line of scrimmage as a % of the whole strip. For the away offence (driving right) distance from left goal = 100-ytz.
 let losYd=homeHas?ytz:(100-ytz);                 // yards from the LEFT goal line (0..100)
 let losPct=haveBall?Math.max(0,Math.min(100,losYd)):50;
 // First-down line: `distance` yards further toward the offence's target end zone.
 // A non-number distance ("goal", "inches", an odd feed value) must never reach the arithmetic (it drew the line at the wrong end of the field);
 // goal-to-go puts the first-down line on the goal line itself.
 const goalTo=/goal/i.test(String(sit.downDistanceText||dr.downDistanceText||'')+' '+String(sit.distance==null?'':sit.distance));
 const dist=(sit.distance!=null&&sit.distance!==''&&isFinite(+sit.distance))?+sit.distance:null;
 let fdYd=dist!=null?(homeHas?losYd-dist:losYd+dist):(goalTo&&haveBall&&offAbbr?(homeHas?0:100):null);
 let fdPct=fdYd!=null?Math.max(0,Math.min(100,fdYd)):null;
 const rz=!!sit.isRedZone;const reduce=matchMedia('(prefers-reduced-motion: reduce)').matches;
 const rulerN=['G','10','20','30','40','50','40','30','20','10','G'];
 const ruler=rulerN.map((n,i)=>`<span style="left:${(EZ+i*play/10).toFixed(2)}%">${n}</span>`).join('');
 const ticks=Array.from({length:11},(_,i)=>`<i style="left:${i*10}%"></i>`).join('');
 // The ball marker + possession arrow point the direction of the drive.
 const dir=homeHas?-1:1;                           // home drives left (−), away drives right (+)
 const ball=haveBall?`<i class="fball" style="left:${losPct.toFixed(2)}%"><svg viewBox="0 0 24 14" aria-hidden="true"><ellipse cx="12" cy="7" rx="11" ry="6"/><line x1="7" y1="7" x2="17" y2="7"/></svg></i>${offAbbr?`
   <i class="fdir" style="left:${losPct.toFixed(2)}%;transform:translate(${dir>0?'6px':'-110%'},-50%) scaleX(${dir})">▶</i>`:''}`:'';
 // Only draw the first-down line when a ball marker is shown, so a partial feed can't leave a floating line with no ball.
 const fdLine=(haveBall&&fdPct!=null)?`<i class="fdline" style="left:${fdPct.toFixed(2)}%"></i>`:'';
 // The red zone is 20 yards deep in front of the defending end zone: left end zone (home attacking) covers 0..20,
 // right end zone (away attacking) covers 80..100.
 const rzShade=rz?`<i class="frz" style="left:${dir>0?80:0}%;width:20%"></i>`:'';
 // The situation line: down & distance, ball spot, who has it; and the last play + its type.
 const dd=sit.downDistanceText||dr.downDistanceText||'';
 const spot=sit.possessionText||'';                 // ESPN's "IND 27"; no synthetic number if the feed lacks it
 const offName=!offAbbr?'':homeHas?short(home.name||home.abbr):short(away.name||away.abbr);
 const lastPlay=(sit.lastPlayText||'').trim();const lastType=(sit.lastPlayType||'').trim();
 return `<div class="fstrip${reduce?' noanim':''}">
  <div class="fld" role="img" aria-label="Field position">
   <i class="ez l" style="background:${ac}"><span>${esc(away.abbr||'')}</span></i>
   <i class="ez r" style="background:${hc}"><span>${esc(home.abbr||'')}</span></i>
   <div class="grass">${ticks}${rzShade}${fdLine}${ball}</div>
   <div class="ruler">${ruler}</div>
  </div>
  ${haveBall||dd?`<div class="situ"><span class="dd">${esc(dd||(sit.down?ordinal(sit.down)+' & '+(sit.distance??''):''))||(sit.replay?'Replay':'Live')}</span>
   ${spot?`<span class="m">· ball on ${esc(spot)}</span>`:''}${offName?`<span class="m">· ${esc(offName)} ball</span>`:''}${rz?'<span class="rzt">RED ZONE</span>':''}${sit.replay?'<span class="rzt rpl">REPLAY</span>':''}</div>`:''}
  ${lastPlay?`<div class="lastplay">${lastType?`<span class="lpt">${esc(lastType)}</span>`:''}<span>${esc(lastPlay)}</span></div>`:''}
 </div>`;}
/* The live last-play line for basketball and hockey (display only): the newest play's text from the play-by-play feed, drawn in the
   same strip the football page uses. Nothing when there is no play yet or the sport is football (its strip has its own). */
function lastPlayLine(r){const p=bpData(r),x=p&&p.plays[0];if(!x||!x.t)return '';
 return `<div class="lastplay"><span class="lpt">${esc(x.p||'')}${x.c?' '+esc(x.c):''}</span><span>${esc(x.t)}</span></div>`;}
function ordinal(n){n=+n;const s=['th','st','nd','rd'],v=n%100;return n+(s[(v-20)%10]||s[v]||s[0]);}
// Timeout dots under a team's code on the scoreboard (3 = full). Possession football next to the code with the ball.
function _teamSide(d,abbr){if(!d||!d.board||!abbr)return null;const a=(abbr||'').toUpperCase();
 const b=d.board;if((b.home||{}).abbr&&b.home.abbr.toUpperCase()===a)return 'home';if((b.away||{}).abbr&&b.away.abbr.toUpperCase()===a)return 'away';return null;}
function scbTimeouts(d,abbr){const side=_teamSide(d,abbr);const sit=(d||{}).situation||{};if(!side)return '';
 const to=side==='home'?sit.homeTimeouts:sit.awayTimeouts;if(to==null)return '';
 return `<div class="tdots">${[0,1,2].map(i=>`<i class="${i<to?'on':''}"></i>`).join('')}</div>`;}
/* Who has the ball (#318): the board team's code in capitals, or '' when it isn't known. One answer for the whole page, so
   the scoreboard can never put a ball on both teams. The current drive's team first (the strip's direction uses it too), then
   the scoreboard's possession team (possAbbr, from ESPN's situation.possession id). Never ESPN's possessionText: that is the
   ball SPOT ("PHI 8" = on Philadelphia's 8 while Pittsburgh has it), not the team with the ball. */
function possTeam(d){const sit=(d||{}).situation||{},dr=(d||{}).drive||{};
 for(const c of [dr.teamAbbr,sit.possAbbr]){const a=String(c||'').toUpperCase();if(a&&_teamSide(d,a))return a;}return '';}
function scbPoss(d,abbr){if(!abbr||!_teamSide(d,abbr))return '';
 return possTeam(d)===abbr.toUpperCase()?'<span class="poss" title="has the ball">🏈</span>':'';}

// Back to the tab with a game open: show current numbers at once if the last draw is over FG_RELOAD_MIN_MS old (same gate as Live/Games).
document.addEventListener('visibilitychange',()=>{if(document.hidden||!S.gameOpen||!$('#modal').classList.contains('on'))return;if(Date.now()-(S.gameAt||0)>FG_RELOAD_MIN_MS)drawGame();});
