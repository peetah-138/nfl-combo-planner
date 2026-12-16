// ---------------- games
/* Games: one live card per game you have money on (combos, single bets, spreads and totals). Team rows with the score,
   the clock, the chance line over the game with a glowing end dot, and the bets riding on it. When someone scores the
   card pulses (green when it's your side, red when it's theirs), the number bumps and the phone ticks. Tap to push
   into the game page. */
function gamesSkel(){return `<div class="gsk-h"><i></i></div><div class="games" aria-busy="true" aria-label="Loading games">${Array.from({length:4},()=>`<div class="gsk"><i class="s1"></i><i class="s2"></i><i class="s3"></i><i class="s4"></i><i class="s5"></i></div>`).join('')}</div>`;}
/* Plain-English states (display only). One place for the wording so the page never prints a raw error. */
function gamesErr(){return `<div class="card empty err" data-ic="⚠️"><b>Games didn't load</b>Check your connection, then try again. Your bets are not affected.<br><button class="btn acc" onclick="retry('games',this)">Try again</button></div>`;}
function gamesEmpty(all){return `<div class="card empty" data-ic="🏟️"><b>${all?'No games for this bet type':'No games to watch yet'}</b>${all?'Pick another bet type above to see your other games.':'When you have money on a game, it shows up here with the live score and your chance to win.'}<br>${all?'<button class="btn acc" onclick="setGtype(\'all\')">Show all games</button>':'<button class="btn acc" onclick="go(\'build\')">See today\'s bets</button>'}</div>`;}
/* Bet chips: one row, never more than two, then "+N" (so a card never grows to three rows of chips). */
const G_CHIPS=2;
function gBets(g){const all=[g.combos?`<span class="bt">🎯 ${g.combos} combo${g.combos>1?'s':''}</span>`:'',...(g.singles||[]).map(x=>`<span class="bt s">${x.kind==='spread'?'📏':x.kind==='total'?'↕':'✓'} ${esc(x.plain||x.label||'')}</span>`)].filter(Boolean);
 return all.slice(0,G_CHIPS).join('')+(all.length>G_CHIPS?`<span class="bt more" aria-label="${all.length-G_CHIPS} more bets">+${all.length-G_CHIPS}</span>`:'');}
function miniLine(pts,col){if(!pts||pts.length<2)return `<div class="mline"><svg viewBox="0 0 300 46" preserveAspectRatio="none"><line x1="0" x2="300" y1="23" y2="23" stroke="var(--line)" stroke-width="2" stroke-dasharray="3 5" vector-effect="non-scaling-stroke"/></svg></div>`;
 const t0=pts[0][0],t1=pts[pts.length-1][0],X=t=>(t-t0)/Math.max(1,t1-t0)*300,Y=v=>42-Math.max(0,Math.min(1,v))*38;
 const d=pts.map((p,i)=>`${i?'L':'M'}${X(p[0]).toFixed(1)} ${Y(p[1]).toFixed(1)}`).join('');const ly=Y(pts[pts.length-1][1]);const id='mg'+Math.random().toString(36).slice(2,7);
 return `<div class="mline"><svg viewBox="0 0 300 46" preserveAspectRatio="none"><defs><linearGradient id="${id}" x1="0" x2="0" y1="0" y2="1"><stop offset="0" stop-color="${col}" stop-opacity=".28"/><stop offset="1" stop-color="${col}" stop-opacity="0"/></linearGradient></defs>
  <line x1="0" x2="300" y1="${Y(.5)}" y2="${Y(.5)}" stroke="var(--line)" stroke-dasharray="3 5" vector-effect="non-scaling-stroke"/><path d="${d} L300 46 L0 46Z" fill="url(#${id})"/><path d="${d}" fill="none" stroke="${col}" stroke-width="2" vector-effect="non-scaling-stroke" stroke-linejoin="round" stroke-linecap="round"/></svg>
  <i class="sdot" style="left:100%;top:${(ly/46*100).toFixed(1)}%;background:${col};color:${col}"></i></div>`;}
function gameLine(g){S.gh=S.gh||{};const k=g.ticker||g.name;let h=S.gh[k]||[];const now=Date.now()/1000;   // the page keeps its own line too, for bets the Mac hasn't charted yet
 if(g.chance!=null&&(!h.length||h[h.length-1][1]!==g.chance))h=h.concat([[now,g.chance]]).slice(-240);S.gh[k]=h;
 const sp=(g.spark||[]).filter(p=>p[1]!=null);return sp.length>=2?sp.concat(h.filter(p=>p[0]>sp[sp.length-1][0])):h;}
const GLIVE=g=>g.state==='live'&&!['probably_over','waiting','over'].includes(g.phase);
/* Warm a live football game's page data before it is opened (display only): when its card is shown on Games, and when a card is hovered or pressed.
   Polite: a game is asked about at most once a minute (3 to 5 minutes after a failure), 2 at a time, 6 per 5 minutes, never in a hidden tab;
   the Mac dedupes and backs off again on its own. Nothing here prices, buys or sells. */
const WARM_SPORTS=['nfl','ncaaf'];
function warmGame(t){if(!t||typeof t!=='string'||document.hidden)return;S.warm=S.warm||{};S.warmN=S.warmN||[];const now=Date.now();
 if((S.warm[t]||0)>now||(S.warmBusy||0)>=2)return;S.warmN=S.warmN.filter(x=>now-x<300000);if(S.warmN.length>=6)return;
 S.warm[t]=now+60000;S.warmN.push(now);S.warmBusy=(S.warmBusy||0)+1;
 api('/app/api/game_warm?t='+encodeURIComponent(t)).then(r=>{if(!r||!r.known)S.warm[t]=now+180000;},()=>{S.warm[t]=now+300000;}).then(()=>{S.warmBusy=Math.max(0,(S.warmBusy||1)-1);});}
function warmShown(){if(S.view!=='games'||!S.games)return;(S.games.games||[]).forEach(g=>{if(GLIVE(g)&&WARM_SPORTS.includes(g.sport))warmGame(g.ticker);});}
function warmCard(e){const c=e.target&&e.target.closest?e.target.closest('.gc[data-gk]'):null;if(!c||!S.games)return;
 const g=(S.games.games||[]).find(x=>(x.ticker||x.name)===c.dataset.gk);if(g&&GLIVE(g)&&WARM_SPORTS.includes(g.sport))warmGame(g.ticker);}
addEventListener('pointerover',warmCard,{passive:true});addEventListener('pointerdown',warmCard,{passive:true});
function gameCard(g){const live=GLIVE(g),fin=g.phase==='over',sc=g.sc,ch=g.chance,lc=live?legCls({state:'live',sc,live:ch}):'';
 const col=ch==null?'var(--acc)':ch>=.5?'var(--yes)':'var(--no)';const sg=S.gscore&&S.gscore[g.ticker||g.name];
 const what=g.kind==='spread'?'to cover':g.kind==='total'?'to hit':live?'to win now':'to win';
 // both teams and both scores on every card: the full opponent name, else the short code from the score; no score (tennis/UFC) = no number, never a fake 0
 const shown=sc&&(live||fin),myPts=shown&&sc.me!=null?sc.me:null,oppPts=shown&&sc.opp!=null?sc.opp:null,oppNm=g.opp||(sc&&sc.opp_abbr)||'';
 const bets=gBets(g);
 const head=live?`<span class="lv"><i></i>${esc((sc&&sc.detail)||'Live')}</span>`:fin?`<span>Final${sc&&sc.detail?' · '+esc(sc.detail):''}</span>`:g.state==='over'||g.phase==='probably_over'?'<span>Probably finished</span>':g.phase==='waiting'?'<span>Not started yet</span>':`<span>${esc(g.short||g.starts||'Upcoming')}</span>`;
 return `<div class="gc ${live?'live l'+lc:''} ${sg?'scored '+sg:''}" data-gk="${esc(g.ticker||g.name)}" data-t="${esc(g.ticker||'')}" role="button" tabindex="0" aria-label="${esc((g.kind==='total'&&g.matchup?g.matchup:g.name)+(oppNm?' vs '+oppNm:''))}, open game" onclick="openGame(this.dataset.t)" onkeydown="if(event.key==='Enter'||event.key===' '){event.preventDefault();openGame(this.dataset.t);}">
  <div class="gh"><span class="gsp">${ICON[g.sport]||''} ${esc(SPN[g.sport]||g.sport||'')}<span class="mine">Your pick</span></span>${head}</div>
  <div class="tms"><div class="gtr me">${Logo.html(g.kind==='total'?null:Logo.url(sc&&sc.logo),g.name,22)}<span class="nm" title="${esc(g.kind==='total'&&g.matchup?g.matchup:g.name)}">${esc(g.kind==='total'&&g.matchup?g.matchup:g.name)}</span>${myPts!=null?`<b class="pts ${sg?'bump':''}">${esc(String(myPts))}</b>`:''}</div>
   ${oppNm||oppPts!=null?`<div class="gtr them">${Logo.html(g.kind==='total'?null:Logo.url(sc&&sc.opp_logo),oppNm||'Opponent',22)}<span class="nm" title="${esc(oppNm||'Opponent')}">${esc(oppNm||'Opponent')}</span>${oppPts!=null?`<b class="pts">${esc(String(oppPts))}</b>`:''}</div>`:''}</div>
  ${g.matchup&&g.kind&&g.kind!=='total'&&!oppNm&&oppPts==null?`<div class="gmu">${esc(g.matchup)}${g.found===false?' <i class="nf" title="Kalshi has no matching game on our schedule feed yet; this does not mean the bet is wrong">game not found</i>':''}</div>`:''}${g.kind==='total'&&g.found===false?'<div class="gmu"><i class="nf" title="Kalshi has no matching game on our schedule feed yet; this does not mean the bet is wrong">game not found</i></div>':''}
  <div class="gl${ch==null?' none':''}"><div class="ch"><b class="${ch==null?'':ch>=.5?'up':'down'}" ${ch!=null?`data-num="gch:${esc(g.ticker||g.name)}" data-v="${ch}" data-f="pct"`:''}>${ch==null?'—':pct(ch)}</b><small>${what}</small>
   <div class="gbar"><i data-m3b="${esc(g.ticker||g.name)}" data-v="${ch==null?0:Math.max(2,Math.min(100,ch*100))/100}" style="transform:scaleX(${ch==null?0:Math.max(2,Math.min(100,ch*100))/100});background:${col}"></i></div></div>${miniLine(gameLine(g),col)}</div>
  <div class="bets">${bets}</div><div class="gft"><span class="rd">${money(g.pays)} riding</span><span class="go">Open game ›</span></div></div>`;}
function scoreWatch(gs){/* who scored since the last paint: your side, or theirs */
 S.gsc=S.gsc||{};S.gscore={};let any=null;
 gs.forEach(g=>{const k=g.ticker||g.name,sc=g.sc;if(!sc||g.state!=='live')return;const o=S.gsc[k];S.gsc[k]=[sc.me,sc.opp];
  if(o&&(o[0]!==sc.me||o[1]!==sc.opp)){const good=sc.me>o[0];S.gscore[k]=good?'good':'bad';any=any||S.gscore[k];}});
 if(any&&S.view==='games')hap(any==='good'?'success':'warning');
 clearTimeout(S.gscT);S.gscT=setTimeout(()=>{S.gscore={};document.querySelectorAll('.gc.scored').forEach(e=>e.classList.remove('scored','good','bad'));},1700);}
/* Display order (Pete: sorted by next game): playing now first, then upcoming by start time (soonest first; no start time = after the
   timed ones), then finished (most recent first). Ties break on the ticker, then the name, so cards never shuffle between refreshes.
   Order only: nothing here prices, buys or sells. */
const gStart=g=>{const t=Number(g.start_ts);return g.start_ts!=null&&isFinite(t)&&t>0?t:null;};
const gDone=g=>g.phase==='over'||g.state==='over'||g.phase==='probably_over';
const gBucket=g=>GLIVE(g)?0:gDone(g)?2:1;
function gameOrder(a,b){const ba=gBucket(a),bb=gBucket(b);if(ba!==bb)return ba-bb;
 const sa=gStart(a),sb=gStart(b);if(sa!==sb){if(sa==null)return 1;if(sb==null)return -1;return ba===2?sb-sa:sa-sb;}
 const ka=String(a.ticker||a.name||''),kb=String(b.ticker||b.name||'');return ka<kb?-1:ka>kb?1:0;}
/* Bet-type chips (display only): a sideways row over the cards you already have, by the kind of bet on them (Moneyline, Total,
   Spread). It only hides cards on this page; nothing here prices, buys, sells or sizes. A chip shows only when a card of that kind
   exists, and the row only when there is a choice. The row scrolls inside itself and is in HSWX (no haptic switches, scrolling first). */
const GKIND=k=>k==='spread'?'spread':k==='total'?'total':'ml';
const GTYPES=[['ml','Moneyline'],['total','Total'],['spread','Spread']];
function gKinds(g){const s=new Set([GKIND(g.kind)]);(g.singles||[]).forEach(x=>s.add(GKIND(x.kind)));if(g.combos)s.add('ml');return s;}
function setGtype(k){hap();S.gtype=k;renderGames();}
function gTypeRow(all,cur){const n={};all.forEach(g=>gKinds(g).forEach(k=>{n[k]=(n[k]||0)+1;}));const have=GTYPES.filter(([k])=>n[k]);
 if(have.length<2)return {row:'',cur:'all'};if(cur!=='all'&&!n[cur])cur='all';
 const chip=(k,t,c)=>`<button class="chip ${cur===k?'on':''}" aria-pressed="${cur===k}" onclick="setGtype('${k}')">${t} <span class="n">${c}</span></button>`;
 return {row:`<div class="chips scroll btchips" role="group" aria-label="Bet type">${chip('all','All',all.length)}${have.map(([k,t])=>chip(k,t,n[k])).join('')}</div>`,cur};}
function renderGames(){const d=S.games;const m=$('#main');if(!d){m.innerHTML=(S.lerr||{}).games?gamesErr():gamesSkel();return;}
 const allG=(d.games||[]).slice().sort(gameOrder);const tr=gTypeRow(allG,S.gtype||'all');S.gtype=tr.cur;
 const keepX=(document.querySelector('.btchips')||{}).scrollLeft||0;
 const gs=tr.cur==='all'?allG:allG.filter(g=>gKinds(g).has(tr.cur));if(!gs.length){m.innerHTML=(tr.row||'')+gamesEmpty(allG.length>0);return;}
 scoreWatch(allG);setTimeout(warmShown,400);
 const on=GLIVE,live=gs.filter(on),fin=gs.filter(g=>g.phase==='over'),idle=gs.filter(g=>!on(g)&&!fin.includes(g)&&(g.phase==='probably_over'||g.state==='over')),rest=gs.filter(g=>!on(g)&&!fin.includes(g)&&!idle.includes(g));
 m.innerHTML=tr.row+(d.fresh?`<div class="fresh gfresh" data-fr="N">${frTxt('N')}</div>`:'')+(live.length?`<h2 class="gsec"><span class="live-dot"></span>Playing now <span class="n">${live.length}</span></h2><div class="games">${live.map(gameCard).join('')}</div>`:'')
  +(rest.length?`<h2 class="gsec">Coming up <span class="n">${rest.length}</span></h2><div class="games">${rest.map(gameCard).join('')}</div>`:'')
  +(fin.length?`<h2 class="gsec">Finished <span class="n">${fin.length}</span></h2><div class="m gnote">These games are over. Kalshi pays out once the result is in.</div><div class="games">${fin.map(g=>gameCard(g).replace('class="gc ','class="gc done ')).join('')}</div>`:'')
  +(idle.length?`<h2 class="gsec">Probably finished <span class="n">${idle.length}</span></h2><div class="m gnote">We have no live score for these. They are most likely over. Kalshi pays out once the result is in.</div><div class="games">${idle.map(g=>gameCard(g).replace('class="gc ','class="gc done ')).join('')}</div>`:'');
 const br=document.querySelector('.btchips');if(br&&keepX)br.scrollLeft=keepX;}
