// ---------------- This week's slate (display only)
/* One plain screen for the football week: a one-line summary, one row per game in kickoff order with a status word, and the
   full-slate combo at the bottom described as a long shot. It only draws what /app/api/slate sends (the Mac's own memory and held
   positions); nothing here buys, sells, sizes or changes a setting. No dollar amounts, no balances: chances are whole percents.
   A row opens the existing combo (or game) card. Motion: CSS entrances only (transform and opacity), off for reduced motion. */
const SLATE_TTL=45000,SLATE_LG=[['nfl','NFL'],['ncaaf','College']];
const svName=lg=>lg==='ncaaf'?'College':'NFL';
const svGood=r=>!!(r&&typeof r==='object'&&!r.error&&typeof r.summary==='string');
function slateLoad(force){const now=Date.now();if(!force&&S.slateBusy)return Promise.resolve();if(!force&&S.slateAt&&now-S.slateAt<SLATE_TTL)return Promise.resolve();
 S.slateBusy=true;S.slateAt=now;S.slates=S.slates||{};
 const one=lg=>api('/app/api/slate?lg='+lg).then(r=>{if(svGood(r))S.slates[lg]=r;return svGood(r);}).catch(()=>false);
 return Promise.all([one('nfl'),one('ncaaf')]).then(ok=>{const was=S.slateSig,sig=SLATE_LG.map(([k])=>(S.slates[k]&&S.slates[k].summary)||'').join('|');S.slateSig=sig;S.slateErr=!ok[0]&&!ok[1];
  if(S.view==='live'&&!S.scrub&&was!==sig&&typeof renderLive==='function')renderLive();}).catch(()=>{S.slateErr=true;}).then(()=>{S.slateBusy=false;});}
/* which league the entry card shows: the one last picked, else the NFL; falls back to the other one when that one has no slate this week */
function svCardLg(){const m=S.slates||{},want=S.slateLg||'nfl',other=want==='nfl'?'ncaaf':'nfl';return m[want]&&m[want].ok?want:(m[other]&&m[other].ok?other:null);}
/* the card on Live, under the Today strip: hidden until the Mac says there is a slate this week */
function slateEntry(){try{slateLoad();}catch(e){}
 const lg=svCardLg();if(!lg)return '';const d=S.slates[lg];
 const tag=lg==='ncaaf'?' (college football)':'';
 return `<button type="button" class="sv-c" onclick="openSlate()" aria-label="This week's slate${tag}. ${esc(d.summary)} Tap to see every game.">
  <span class="sv-h"><span class="sv-l">This week's slate${lg==='ncaaf'?' · College':''}</span><span class="sv-g" aria-hidden="true">›</span></span>
  <span class="sv-s">${esc(d.summary)}</span></button>`;}
function slateOpenTarget(el){const k=el.dataset.k,t=el.dataset.t;if(!t)return;hap('light');if(k==='single')openGame(t);else openCombo(t);}
const svOpen=o=>o&&o.t?`data-k="${esc(o.kind)}" data-t="${esc(o.t)}"`:'';
function svPiece(p,tap){const inner=`<span class="sv-pn">${esc(p.name)}${p.chance!=null?` <small>${p.chance}% chance</small>`:''}</span>${p.word?`<span class="sv-pw ${esc(p.state)}">${esc(p.word)}</span>`:''}${p.doing?`<span class="sv-pd">${esc(p.doing)}</span>`:''}`;
 return tap&&p.open?`<button type="button" class="sv-p tap" ${svOpen(p.open)} onclick="slateOpenTarget(this)">${inner}</button>`:`<div class="sv-p">${inner}</div>`;}
function svSay(g){const ps=(g.pieces||[]).map(p=>[p.name,p.chance!=null?p.chance+'% chance':'',p.word,p.doing].filter(Boolean).join(', '));return [g.label+', '+g.word].concat(ps).join('. ');}
function svAgo(m){m=Math.round(+m);if(!(m>=0))return '';if(m<90)return m+' min ago';const h=Math.round(m/60);if(h<48)return h+' hours ago';return Math.round(h/24)+' days ago';}
function svRow(g,i){const ps=g.pieces||[],opens=ps.filter(p=>p.open),rowTap=!!g.open&&opens.length<=1,many=opens.length>1;
 const body=ps.length?`<div class="sv-ps">${ps.map(p=>svPiece(p,many)).join('')}</div>`:'';
 const attrs=rowTap?`role="button" tabindex="0" ${svOpen(g.open)} onclick="slateOpenTarget(this)" onkeydown="if(event.key==='Enter'||event.key===' '){event.preventDefault();slateOpenTarget(this);}" aria-label="${esc(svSay(g)+'. Open it')}"`:'';
 return `<div class="sv-row st-${esc(g.state)}${rowTap?' tap':''}" style="--i:${i}" data-e="${esc(g.e)}" ${attrs}>
  <div class="sv-t"><span class="sv-team">${esc(g.label)}</span><span class="sv-st ${esc(g.state)}"><i aria-hidden="true"></i>${esc(g.word)}</span></div>
  <div class="sv-when">${esc(g.when||'')}</div>${body}</div>`;}
function svFull(f,i){if(!f)return '';
 const lines=[];if(f.covers&&!f.doing)lines.push(`Covers ${f.covers} of ${f.total} games.`);
 if(f.alive!=null)lines.push(`${f.alive} still alive${f.won_legs?`, ${f.won_legs} won`:''}.`);
 const tap=!!f.open,attrs=tap?`role="button" tabindex="0" ${svOpen(f.open)} onclick="slateOpenTarget(this)" onkeydown="if(event.key==='Enter'||event.key===' '){event.preventDefault();slateOpenTarget(this);}"`:'';
 return `<h3 class="sv-sec">Full-slate combo</h3><div class="sv-row sv-full st-${esc(f.state)}${tap?' tap':''}" style="--i:${i}" ${attrs}>
  <div class="sv-t"><span class="sv-team">One combo on every game</span><span class="sv-st ${esc(f.state)}"><i aria-hidden="true"></i>${esc(f.word)}</span></div>
  <div class="sv-ps"><div class="sv-p"><span class="sv-pd">${esc(lines.join(' '))}</span>${f.doing?`<span class="sv-pd">${esc(f.doing)}</span>`:''}<span class="sv-pd slong">${esc(f.long_shot||'')}</span></div></div></div>`;}
function slateHtml(d,lg){lg=lg||'nfl';const nm=svName(lg);
 if(!svGood(d))return `<div class="card empty err" data-ic="⚠️"><b>The slate didn't load</b>Check your connection, then try again. Your bets are not affected.<br><button type="button" class="btn acc" onclick="slatePick('${lg}',true)">Try again</button></div>`;
 if(!d.ok||!(d.games||[]).length)return `<div class="sv-head"><div class="sv-kick">${nm}</div><h2 class="sv-sum">${esc(d.summary||'No slate planned for this week yet.')}</h2></div>
  <div class="card empty" data-ic="🏈"><b>Nothing planned yet</b>Once the week's games are priced, every game shows up here with what we hold on it.</div>`;
 const old=d.stale&&d.age_min!=null?`<div class="sv-stale m" role="status">Prices are old, last checked ${svAgo(d.age_min)}.</div>`:'';
 return `<div class="sv-ate"><div class="sv-head"><div class="sv-kick">${nm}${d.week_label?' · '+esc(d.week_label):''}</div><h2 class="sv-sum">${esc(d.summary)}</h2></div>${old}
  <div class="sv-list">${d.games.map((g,i)=>svRow(g,i)).join('')}</div>${svFull(d.full,Math.min(d.games.length,8))}
  <p class="m sv-foot">This page only shows what the app is already doing. Nothing here buys or sells. Chances are our own estimates.</p></div>`;}
/* the NFL / College switch: two 44px buttons, the picked one marked for screen readers; the body below swaps in place */
function svSwitch(lg){return `<div class="sv-sw" role="group" aria-label="Choose a league">${SLATE_LG.map(([k,n])=>`<button type="button" class="sv-sb${k===lg?' on':''}" aria-pressed="${k===lg}" aria-label="${k==='ncaaf'?'College football':'NFL'}${k===lg?', showing':''}" onclick="slatePick('${k}')">${n}</button>`).join('')}</div>`;}
function svPage(lg,inner){return svSwitch(lg)+`<div class="sv-body" id="svBody" role="region" aria-live="polite" aria-label="${svName(lg)} slate">${inner}</div>`;}
async function slatePick(lg,force){if(!SLATE_LG.some(x=>x[0]===lg))return;const same=S.slateLg===lg;S.slateLg=lg;S.slates=S.slates||{};const m=$('#modal');if(!m||!m.classList.contains('on'))return;
 if(!same||force)hap('light');
 const paint=d=>{if(S.slateLg!==lg||!m.classList.contains('on'))return;const pb=$('#sheet .pbody');if(!pb)return;pb.innerHTML=svPage(lg,d);};
 if(force||!S.slates[lg])paint(`<div class="sv-load m" role="status">Loading the ${svName(lg)} games…</div>`);else paint(slateHtml(S.slates[lg],lg));
 let r=null;try{r=await api('/app/api/slate?lg='+lg);}catch(e){r=null;}
 if(svGood(r))S.slates[lg]=r;
 paint(slateHtml(svGood(r)?r:S.slates[lg],lg));}
async function openSlate(){S.gameOpen=null;S.ideaOpen=null;S.comboOpen=null;S.slates=S.slates||{};S.slateLg=svCardLg()||S.slateLg||'nfl';const lg=S.slateLg;pushOpen("This week's slate");
 const [r]=await Promise.all([api('/app/api/slate?lg='+lg).catch(()=>null),pushWait()]);
 if(!$('#modal').classList.contains('on'))return;
 if(svGood(r)){S.slates[lg]=r;S.slateAt=Date.now();}
 pushFill(svPage(lg,slateHtml(r,lg)),"This week's slate");}
