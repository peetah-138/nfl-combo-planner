// ---------------- BUILD
function buildSkel(){/* the panel's shape while it loads: header, a few bet rows with a price block, the Approve bar */
 return `<div class="card hsk" style="margin-bottom:14px"><i style="height:16px;width:42%"></i><i style="height:11px;width:70%"></i>${'<div style="display:grid;grid-template-columns:1fr 64px;gap:12px;align-items:center"><div style="display:grid;gap:6px"><i style="height:14px;width:80%"></i><i style="height:10px;width:50%"></i></div><i style="height:34px"></i></div>'.repeat(4)}<i style="height:44px;border-radius:12px"></i></div>`+skel(3);}
/* Build redraws itself often (picks, quotes, folds), so its numbers roll on every redraw, not only on page loads */
/* Chip rows that scroll sideways (Build leagues, Settings sports, the lines filter): bring the chosen chip into view only if it is hidden (a visible one never moves the row), by scrolling the row only, never the page. */
function chrowFit(){document.querySelectorAll('.chrow').forEach(r=>{const c=r.querySelector('.chip.on');if(c&&r.scrollWidth>r.clientWidth&&(c.offsetLeft<r.scrollLeft||c.offsetLeft+c.offsetWidth>r.scrollLeft+r.clientWidth-28))r.scrollLeft=Math.max(0,c.offsetLeft-(r.clientWidth-c.offsetWidth)/2);});}
function renderBuild(){const keep=[...document.querySelectorAll('#main .ccard[data-ph]')].filter(n=>n.dataset.ph!=='idle');const rl=(document.querySelector('#main .chrow')||{}).scrollLeft||0;_renderBuild();const hr=document.querySelector('#main .chrow');if(hr&&rl)hr.scrollLeft=rl;else chrowFit();
 keep.forEach(old=>{const nw=document.querySelector(`#main .ccard[data-i="${old.dataset.i}"]`);   // same card, same phase: keep the very same button (no flicker, no lost tap)
  if(nw&&nw!==old&&nw.dataset.ph===old.dataset.ph&&nw.dataset.sig===old.dataset.sig){nw.replaceWith(old);
   const q=S.quotes&&S.quotes[old.dataset.i];      // putting a node back restarts its CSS animations: keep the draining bar where it was, and don't replay the entrance
   old.querySelectorAll('.qline.new').forEach(e=>e.classList.remove('new'));
   if(q)old.querySelectorAll('.qt').forEach(t=>{t.style.animationDelay='-'+Math.max(0,Date.now()/1000-q.at).toFixed(2)+'s';});}});
 rollNums($('#main'));rbWatch();}
/* One column up to 1360px (the CSS collapses .grid there): the slip then sits right under the games board, in the same column,
   so picking a team and seeing the combo happen in one place (#249). On a wide screen it stays in the sticky side column. */
const NARROW='(max-width:1360px)';
function narrowBuild(){try{return !!(window.matchMedia&&matchMedia(NARROW).matches);}catch(e){return true;}}
try{matchMedia(NARROW).addEventListener('change',()=>{if(S.view==='build'&&S.build)renderBuild();});}catch(e){}
function _renderBuild(){const d=S.build;const m=$('#main');
 /* The chip row never changes while a league loads: the list of leagues and the per-league game counts are remembered
    (also on this phone) instead of read from the data that is cleared on a tap; the built-in list is only for a phone that has never loaded */
 if(d&&d.leagues&&d.leagues.length>1){S.lgs=d.leagues;try{localStorage.setItem('cw_leagues',JSON.stringify(d.leagues))}catch(e){}}
 if(S.panel){S.gn=S.panel.games||null;try{localStorage.setItem('cw_gn',JSON.stringify(S.gn))}catch(e){}}   /* a panel replaces the counts; none at all while one loads */
 const lgs=S.lgs||Object.keys(SPN).map(k=>[k,SPN[k],ICON[k]||'🎲']);
 const pv=S.pview||'all';const gameN=S.gn;const chipRow=`<div class="chips chrow" style="margin-bottom:14px"><button class="chip ${pv==='all'?'on':''}" data-hsw="0" onclick="setPview('all')">⭐ All</button>${lgs.filter(([k])=>k!=='mix'&&(k===pv||k===S.lg||!gameN||gameN[k]==null||gameN[k]>0)).map(([k,n,i])=>`<button class="chip ${pv===k?'on':''}" data-hsw="0" onclick="setPview('${k}')">${esc(i||'')} ${esc(SPN[k]||n)}</button>`).join('')}</div>`;
 if(!d||d.lg!==S.lg){m.innerHTML=chipRow+(S.dayHold&&S.dayHold.lg===S.lg&&S.dayHold.days?dayRange(S.dayHold):'')+((S.lerr||{}).build&&!d?errCard('build'):'<div class="grid"><div>'+buildSkel()+'</div><div class="skel" style="height:300px"></div></div>');return;}
 S.dayHold=null;const adv=S.adv||S.slip.length>0,narrow=narrowBuild();
 m.innerHTML=chipRow+dayRange(d)+`<div class="grid"><div>
  <div id="pblock">${panelBlock(S.panel)}</div>
  ${bestFeed(d)}
  ${lsSection(d,false)}
  <button class="btn ghost" style="width:100%;margin:18px 0 6px;justify-content:center" onclick="toggleAdv()">${adv?'Hide the full board ▴':`Build your own · all ${d.board.length} games ▾`}</button>
  ${adv?`${secHead('games',`${esc(d.icon)} ${esc(d.name)} games`,d.board.length,'Kalshi price · fair chance from the sportsbooks')}
  ${secOpen('games')?`<div class="board">${d.board.slice().sort(ovLast).map(g=>{const sc=g.sc;return `<div class="mrow ${g.started?'livegame':''}${g.over?' over':''}" data-key="b:${g.event}" data-sig="${sc?sc.me+'-'+sc.opp:''}"><div class="when">${SPN[g.sport]?`<div class="wlg">${ICON[g.sport]||''} ${esc(SPN[g.sport])}</div>`:''}${g.started?(sc?`<span class="lvsc"><i class="livedot"></i>${esc(sc.detail||'LIVE')}</span>`:'<span class="lvsc"><i class="livedot"></i>LIVE</span>'):esc(g.label||'')}</div>
   ${g.sides.filter(s=>!s.tie).map(s=>{const on=S.slip.includes(s.ticker);const mine=sc?(s.ticker===g.first?sc.me:sc.opp):null,their=sc?(s.ticker===g.first?sc.opp:sc.me):null;
    return `<button class="pickbtn ${on?'on':''} ${on&&S.justPicked===s.ticker?'pop':''} ${mine!=null?(mine>their?'lead':mine<their?'trail':''):''} ${(s.fair!=null?s.fair:(s.p||0))<.5?'lo':''}" style="--w:${Math.max(0,Math.min(1,s.fair!=null?s.fair:(s.p||0))).toFixed(2)}" ${g.over?'aria-disabled="true" tabindex="-1"':`data-t="${esc(s.ticker)}" data-ev="${esc(g.event)}" onclick="pick(this.dataset.t,this.dataset.ev)"`}><span class="nm">${mine!=null?`<em class="scr">${mine}</em>`:''}<span class="full">${esc(s.pick)}</span><span class="short">${esc(short(s.pick))}</span>${s.edge!=null&&s.edge>=.01?'<span class="val">VALUE</span>':''}</span>
    <span class="pr"><b ${s.p!=null?`data-num="bp:${s.ticker}" data-v="${s.p}" data-f="cent"`:''}>${s.p!=null?Math.round(s.p*100)+'¢':'—'}</b><span>${s.fair!=null?'fair '+pct(s.fair):''}</span></span></button>`}).join('')}${ovBar(g.over,'build')}</div>`;}).join('')||'<div class="empty"><b>No games right now</b>Try another sport.</div>'}</div>`:''}
  ${narrow?slip(d):''}
  ${lsSection(d,true)}
  ${secHead('combos','🎲 Surprise me',d.combos.length,'',`<button class="btn" id="rebuildb" onclick="event.stopPropagation();rebuild(this)">Rebuild</button>`)}
  ${secOpen('combos')?`<div class="m" style="font-size:12px;margin:-4px 2px 10px">Random combos built to your mix, for fun. They aren't recommendations unless marked ★.</div>
  ${surToggle(d.combos)}
  <div class="cgrid">${surList(d.combos).map(ccard).join('')||`<div class="empty sur0"><b>No ★ value picks right now</b>Switch to All to see every combo.</div>`}</div>`:''}`:''}
 </div><aside>${adv?(narrow?'':slip(d))+singlesCard(d):budgetCard(d)}</aside></div>${slipBar()}`;}
setInterval(()=>{if(S.view==='build'&&S.build&&(S.build.board||[]).some(g=>g.started)&&!document.hidden&&!S.buying&&!$('#modal').classList.contains('on'))load('build').catch(()=>{});},30000);
// Surprise me: "All | ★ Only". Starred = kind 'value' (the server drops the star from a combo with a pick under way).
try{S.sur=localStorage.getItem('cw_sur')==='star'?'star':'all'}catch(e){S.sur='all'}
function surList(cs){const l=(cs||[]).slice().sort((a,b)=>ovLast(a,b)||(b.kind==='value')-(a.kind==='value')||((b.pred||{}).p_clear??-1)-((a.pred||{}).p_clear??-1));return S.sur==='star'?l.filter(c=>c.kind==='value'):l;}
function surToggle(cs){const n=(cs||[]).filter(c=>c.kind==='value').length;return `<div class="seg sursw" role="group" aria-label="Show combos">${[['all','All'],['star','★ Only '+n]].map(([k,l])=>`<button type="button" class="${S.sur===k?'on':''}" aria-pressed="${S.sur===k}" onclick="setSur('${k}')">${l}</button>`).join('')}</div>`;}
function setSur(k){hap();S.sur=k==='star'?'star':'all';try{localStorage.setItem('cw_sur',S.sur)}catch(e){}renderBuild();}
function setPview(k){hap();S.pview=k;try{localStorage.setItem('cw_pview',k)}catch(e){}S.panel=cget('panel_'+k);const want=k==='all'?'mix':k;if(want!==S.lg){setLg(want);}else load('build');}
try{S.pview=localStorage.getItem('cw_pview')||'all'}catch(e){S.pview='all'}
try{const l=JSON.parse(localStorage.getItem('cw_leagues')||'null');if(Array.isArray(l)&&l.length>1&&l.every(x=>Array.isArray(x)&&x.length>=3&&/^[a-z0-9_]+$/.test(x[0])&&typeof x[1]==='string'&&typeof x[2]==='string'))S.lgs=l;
 const g=JSON.parse(localStorage.getItem('cw_gn')||'null');if(g&&typeof g==='object'&&!Array.isArray(g))S.gn=g}catch(e){}
S.lg=S.pview==='all'?'mix':S.pview;
const KIND={single:['🎯','Single game'],early:['🎢','Sell-early favorite'],line:['📏','Spread / total'],combo:['🧩','Combo']};
function pTime(ts){return ts?new Date(ts*1000).toLocaleString([], {weekday:'short',hour:'numeric',minute:'2-digit'}):'';}
const started=c=>!c.live&&c.kick&&c.kick*1000<Date.now()+5*60e3;
function panelItem(c,st,approved,verb,view){const k=KIND[c.kind]||['•',c.kind];const off=S.pOff&&S.pOff.has(c.id);
 const state=c.state||'';const unsure=state==='skipped'&&/^Not sure this bought/.test(c.note||'');const rp=approved&&!view&&!unsure&&(state==='skipped'||state==='failed');const cl=!rp&&['skipped','failed','cancelled','swapped','left out'].includes(state);const chip={'':approved||off||started(c)?'':`<span class="tag pwhen">buys when you ${verb==='add'?'add it':'approve'}</span>`,scheduled:started(c)?'<span class="tag bad">Game started · won\'t buy</span>':c.buy_at&&c.buy_at*1000>Date.now()?`<span class="tag">buys ${pTime(c.buy_at)}</span>`:`<span class="tag">${{paused:'Paused · not bought yet','no key':'Can\'t trade from here',price:'Waiting for a fresh price',balance:'Waiting to read your Kalshi balance',region:'Kalshi isn\'t allowing orders right now',bets:'Waiting to check your open bets'}[c.hold]||'Buying now'}</span>`,bought:'<span class="tag good">Bought</span>',buying:'<span class="tag">Buying…</span>',check:'<span class="tag bad">Check Kalshi</span>',paper:'<span class="tag">Paper</span>',
  skipped:unsure?'<span class="tag warn">Not sure, check Kalshi</span>':'<span class="tag bad">Skipped</span>',swapped:'<span class="tag">Swapped</span>',failed:'<span class="tag bad">Didn\'t buy</span>',cancelled:'<span class="tag">Cancelled</span>','left out':'<span class="tag">Left out</span>'}[state]||'';
 const res=c.result?`<span class="tag ${c.pl>=0?'good':'bad'}">${c.pl>=0?'+':'−'}${money(Math.abs(c.pl))}</span>`:'';
 const title=c.kind==='combo'?(c.legs.every(l=>l.game)?c.legs.map(l=>esc(l.game)).join('<br>'):c.legs.map(l=>esc(short(l.pick))).join(' + ')):c.kind==='line'?esc(c.legs[0].pick.replace(/ \(.*\)$/,'')):`${esc(short(c.legs[0].pick))}${c.kind==='single'?' to win':''}`;
 const games=pGames(c);
 const nums=c.kind==='early'?`${pct(c.chance)} it reaches ${Math.round(c.exit*100)}¢ · buy ${Math.round(c.price*100)}¢`:c.kind==='combo'?`${pct(c.chance)} to hit · ${pStale(c)?'earlier guess: ':''}pays ≈${pct(c.pct)} of fair`:`${pct(c.chance)} to win · ${Math.round(c.price*100)}¢`;
 return `<div class="pitem ${off?'off':''} ${S.pJust===c.id?'tog':''}${rp?' prp':''}" data-pid="${esc(c.id)}"${rp?` onclick="if(!event.target.closest('button'))pReprice(this.dataset.pid)"`:cl?` style="cursor:pointer" onclick="if(!event.target.closest('button,a'))panelClosed(this.dataset.pid)"`:''}><div class="pi">${c.icon||k[0]}</div><div class="pm"><div class="pk">${k[1]}${c.slate?' · slate':''}${c.league?' · '+esc(c.league):''} · ${c.live?'<span class="pliv">Under way · priced live</span>':esc(pTime(c.kick))}</div><b>${title}</b>
  <div class="pg">${games.map(g=>`<div>${pGameLink(c,g)}</div>`).join('')}</div>
  <div class="pn${pStale(c)?' stl':''}">${nums}${c.fullslate||(c.origin==='livetrade'&&!(+c.ret>0))?'':` · <span class="up">+<span data-m6e="pr:${esc(c.id)}" data-v="${(c.ret*100).toFixed(0)}" data-d="0">${Math.round(c.ret*100)}</span>% expected${c.kind==='combo'?' before fees':''}</span>`}</div>${c.why?`<div class="pw">${esc(c.why)}</div>`:''}${c.note?`<div class="pw">${rp?'<b>Why not:</b> '+esc(pNote(c.note)):esc(c.note)}</div>`:''}${rp?pRepHtml(c)+`<button type="button" class="pdet" data-pid="${esc(c.id)}" aria-label="Open the details for this bet" onclick="event.stopPropagation();panelClosed(this.dataset.pid)" onkeydown="event.stopPropagation()">Details ›</button>`:''}</div>
  <div class="ps">${(()=>{const edit=!approved&&!off&&!state&&!started(c),mine=edit&&stkGet('pn:'+c.id)!=null&&Math.abs(pStake(c)-c.stake)>=.005,v=edit?pStake(c):+c.stake||0;
   const amt=`<b data-num="ps:${esc(c.id)}" data-v="${v.toFixed(2)}">${money(v)}</b>`;
   return edit?`<button type="button" class="pstb${mine?' mine':''}" aria-label="Change the amount for this bet" data-pid="${esc(c.id)}" onclick="pStakeSheet(this.dataset.pid,'${view||''}')">${amt}<small>${mine?'yours · rec '+money(c.stake):'Change'}</small></button>`:amt;})()}${pxSpark(c)}${chip}${res}${!approved?`<button class="x" title="${off?'Put back':'Leave out'}" data-pid="${esc(c.id)}" onclick="pToggle(this.dataset.pid)">${off?'↺':'✕'}</button>`:''}</div></div>`;}
/* (#358) Skipped / Didn't buy cards: the Mac's note in plain words, and a tap that asks the Mac where that exact bet would
   land now (panel_reprice: reads only, the quote request is dropped, nothing is bought, refused while paused). */
function pNote(n){n=String(n||'').trim();let m;
 if(/^Kalshi wouldn't price it/.test(n))return 'Kalshi didn\'t answer with a price when the Mac asked.';
 if((m=/^Kalshi offered (\d+)% of fair, under the (\d+)% cut-off/.exec(n)))return `Kalshi only offered ${m[1]}% of what it's worth; the panel needs ${m[2]}%.`;
 if(/^no longer priced well enough/.test(n))return 'Its price got worse before it could be bought, and nothing similar was good enough to swap in.';
 if(/^its game was about to start/.test(n))return 'Its game was about to start before the Mac could check the price.';
 if(/^games under way are switched off/.test(n))return 'Its game started, and bets on games under way are switched off in Settings.';
 if(/^No offers came in/.test(n))return 'Nobody on Kalshi offered a price for this combo.';
 if(/^no price on Kalshi/.test(n))return 'Nobody was selling it on Kalshi at the time.';
 if(/^nobody was selling/.test(n))return 'Nobody was selling at that price when the order went in.';
 return n.charAt(0).toUpperCase()+n.slice(1)+(/[.!?)]$/.test(n)?'':'.');}
/* (wording-2) a fresh price from "Tap for a fresh price" is newer than the numbers the card was built with: the old
   ones are dimmed and labelled "earlier guess" so one card never shows 106% and 99% side by side as if both were current */
function pStale(c){const r=(S.prep||{})[c.id];return c.kind==='combo'&&!!r&&r.pct!=null;}
function pRepHtml(c){const r=(S.prep||{})[c.id];
 if((S.prepP||{})[c.id])return `<div class="prq wait" aria-live="polite"><span class="spin" aria-hidden="true"></span> Getting a fresh price…</div>`;
 /* (#405) the tap target is its own real button (the card is not a button any more, so Details can sit beside it) */
 const btn=t=>`<button type="button" class="prt prbtn" data-pid="${esc(c.id)}" onclick="pReprice(this.dataset.pid)">${t}</button>`;
 if(!r)return btn('Tap for a fresh price');
 const age=Math.max(0,Math.round(Date.now()/1000-r.at));
 return `<div class="prq ${r.would?'good':'bad'}${r.fail?' fail':''}${r.fresh?' pin':''}" aria-live="polite"><b>${esc(r.verdict)}</b><span>${esc(r.why||'')}</span><small>${r.fail?'Nothing was bought.':`Priced ${age<60?'just now':Math.round(age/60)+' min ago'} · a look only, nothing was bought`}</small></div>${r.check?'':btn(r.fail?'Try again':'Refresh the price')}`;}
/* (#403) a reprice that fails keeps its reason on the card (it used to be a 6 s toast): same slot as a result, with
   would:false so nothing reads it as a go-ahead. Display only: the Mac's refusals are unchanged. */
function pRepFail(r){const m=String(r.msg||'No price came in.');
 return {verdict:r.check?'Check Kalshi':r.paused?'Paused':/^Just priced/.test(m)?'Just priced':'Couldn\'t get a fresh price',why:m,would:false,fail:true,check:!!r.check,at:Date.now()/1000};}
async function pReprice(id){S.prepP=S.prepP||{};S.prep=S.prep||{};if(S.prepP[id])return;hap();S.prepP[id]=1;renderBuild();
 const r=await api('/app/api/act',{a:'panel_reprice',id}).catch(e=>({ok:false,msg:'Couldn\'t reach your Mac ('+(e&&e.message||e)+').'}));
 delete S.prepP[id];
 // (#402) no haptic after the await (silent on iOS 27): the tap ticked, and the card now shows the result with a small motion
 S.prep[id]=r.ok?r:pRepFail(r);S.prep[id].fresh=true;
 renderBuild();if(S.prep[id])S.prep[id].fresh=false;
 // (#435) the redraw replaced the button the keyboard / VoiceOver was on: say the result in a live region that is never redrawn,
 // and put focus back on the card's button (or on the result when there is no button left)
 const lv=document.getElementById('repLive'),q=S.prep[id];if(lv&&q)lv.textContent=[q.verdict,q.why].filter(Boolean).join('. ');
 const card=[...document.querySelectorAll('.pitem')].find(e=>e.dataset.pid===id);if(card){const f=card.querySelector('.prbtn')||card.querySelector('.prq');if(f){if(!f.matches('button'))f.tabIndex=-1;f.focus({preventScroll:true});}}}
/* Which game each bet is on, in plain English ("Over 7.5" alone told Pete nothing): one line per game. Spreads and totals
   say "Flyers at Bruins"; a single or one leg of a combo says "Flyers vs Bruins" (the team picked first). Older saved
   drafts have no game text, so fall back to what they do carry. */
function pGames(c){const L=c.legs||[];
 if(c.kind==='line'){const m=/\((.*)\)$/.exec(L[0]&&L[0].pick||'');return [c.game||(L[0]&&L[0].game)||(m?m[1]:'')].filter(Boolean);}
 if(c.kind==='combo')return [];   // its title already lists each leg's game
 return [c.game||(L[0]&&L[0].game)||(c.opp&&L[0]?short(L[0].pick)+' vs '+short(c.opp):'')].filter(Boolean);}
/* (#64) a panel card's game line opens that game's page. A real button, so it never counts as a tap on the card itself. */
function pGameLink(c,g){const t=(c.legs||[]).length===1&&c.legs[0].ticker;
 return t?`<button type="button" class="pglink" data-t="${esc(t)}" aria-label="Open the game page, ${esc(g)}" onclick="openGame(this.dataset.t)">${esc(g)}</button>`:esc(g);}
function pToggle(id){hap();S.pOff=S.pOff||new Set();S.pOff.has(id)?S.pOff.delete(id):S.pOff.add(id);S.pJust=id;renderBuild();S.pJust=null;}
/* A tiny line on each panel card: the bet's Kalshi price (a combo's share of fair) over the times this phone has seen
   it, kept for 36 hours. It only shows once there are two or more readings, so it never makes data up. */
function pxVal(c){const v=c.kind==='combo'?c.pct:(c.price!=null?c.price:((c.legs||[])[0]||{}).p);return v==null||isNaN(v)?null:+v;}
function pxHist(){if(!S.pxh){try{S.pxh=JSON.parse(localStorage.getItem('cw_pxh')||'{}')||{}}catch(e){S.pxh={}}}return S.pxh;}
function pxNote(c){const v=pxVal(c);if(v==null||!c.id)return [];const h=pxHist(),now=Date.now()/1000;let a=(h[c.id]||[]).filter(p=>now-p[0]<36*3600);const last=a[a.length-1];
 if(!last||Math.abs(last[1]-v)>1e-4||now-last[0]>600){a=a.concat([[Math.round(now),+v.toFixed(4)]]).slice(-48);h[c.id]=a;clearTimeout(S.pxT);
  S.pxT=setTimeout(()=>{try{const hh=pxHist();for(const k in hh)if(!(hh[k]||[]).some(p=>Date.now()/1000-p[0]<36*3600))delete hh[k];localStorage.setItem('cw_pxh',JSON.stringify(hh))}catch(e){}},400);}
 return a;}
function pxSpark(c){const a=pxNote(c);if(a.length<2)return '';const vs=a.map(p=>p[1]),lo=Math.min(...vs),hi=Math.max(...vs),rg=Math.max(hi-lo,.01),t0=a[0][0],t1=a[a.length-1][0];
 const d=a.map((p,i)=>`${i?'L':'M'}${((p[0]-t0)/Math.max(1,t1-t0)*64).toFixed(1)} ${(19-(p[1]-lo)/rg*16).toFixed(1)}`).join('');const col=vs[vs.length-1]>=vs[0]?'var(--yes)':'var(--no)';
 const f=c.kind==='combo'?pct:(x=>Math.round(x*100)+'¢');
 return `<svg class="psp" viewBox="0 0 64 22" preserveAspectRatio="none" aria-label="Price ${f(vs[0])} then ${f(vs[vs.length-1])}"><title>Kalshi price since this phone first saw it: ${f(vs[0])} → ${f(vs[vs.length-1])}</title><path d="${d}" fill="none" stroke="${col}" stroke-width="1.8" stroke-linejoin="round" stroke-linecap="round"/></svg>`;}
function rbOn(r){return !!(r&&(r.state==='asked'||r.state==='running'));}
/* A requested rebuild, from the Mac's own notes: waiting to start, which sport it's on, or picking the mix. */
function rbText(r){if(r.state==='asked')return r.wait>=90?'Waiting for the Mac to start. It hasn\'t picked this up yet: is it on and awake?':'Starting…';
 if(r.step==='choosing')return 'Picking the best mix for today…';return `Looking at ${esc(SPN[r.sport]||String(r.sport||'').toUpperCase())}… ${Math.min((r.i||0)+1,r.n||1)} of ${r.n||1} sports`;}
function rbFrac(r){if(r.state==='asked')return .04;const n=(r.n||1)+1;return Math.min(.97,r.step==='choosing'?(n-.5)/n:((r.i||0)+.5)/n);}
function rbCard(r){return `<div class="card rbcard" style="text-align:center;padding:22px 18px"><div style="font-size:30px">🔎</div><b style="display:block;margin:6px 0 4px;font-size:17px">Putting together a fresh panel</b>
  <div class="m rbtxt" style="font-size:13px;line-height:1.5"><span class="spin" aria-hidden="true"></span> ${rbText(r)}</div><div class="rbtrack"><i style="width:${Math.round(rbFrac(r)*100)}%"></i></div>
  <div class="m" style="font-size:12px">It appears here on its own when it's ready. Only bets priced better than their real chance make it.</div></div>`;}
function rbStrip(r){return rbOn(r)?`<div class="rbstrip rbcard"><span class="spin" aria-hidden="true"></span><span class="rbtxt">${rbText(r)}</span></div>`:'';}
/* #341: an empty panel still says how the search was narrowed, from the Mac's last funnel. */
function fnLink(d){S.funnel=d&&d.funnel&&Array.isArray(d.funnel.why)&&d.funnel.why.length?d.funnel:null;
 return S.funnel?`<button class="linkb fnwhy" type="button" style="margin:6px auto 0" onclick="funnelOpen()">Why so few?</button>`:'';}
function panelEmpty(d){const r=d&&d.rebuild;if(rbOn(r))return rbCard(r);
 if(d&&d.view&&d.view!=='all')return `<div class="card" style="text-align:center;padding:24px 18px"><div style="font-size:30px">🧘</div><b style="display:block;margin:6px 0 4px;font-size:17px">Nothing in ${esc(SPN[d.view]||d.view)} clears the bar right now</b>
  <div class="m" style="font-size:13px;line-height:1.5">No ${esc(SPN[d.view]||d.view)} bet is priced better than its real chance at the moment. The Mac keeps checking through the day. You can still build your own below.</div></div>`;
 const look=`<button class="btn acc" style="width:100%;justify-content:center;margin-top:14px" onclick="panelLook(this)">${r&&r.state==='done'?'Look again now':'Look now'}</button>`;
 if(r&&r.state==='done'&&!r.found)return `<div class="card" style="text-align:center;padding:24px 18px"><div style="font-size:30px">🧘</div><b style="display:block;margin:6px 0 4px;font-size:17px">No bets clear the bar right now</b>
  <div class="m rbwhy" style="font-size:13px;line-height:1.5">${esc(r.why||'Nothing is priced better than its real chance at the moment.')}</div><div class="m" style="font-size:12px;margin-top:6px">Looked ${ago2(r.upd)==='now'?'just now':ago2(r.upd)+' ago'}. The Mac keeps checking through the day and the panel shows up here if bets turn up.</div>${fnLink(d)}${look}</div>`;
 return `<div class="card" style="text-align:center;padding:24px 18px"><div style="font-size:30px">🗓️</div><b style="display:block;margin:6px 0 4px;font-size:17px">No panel yet today</b>
  <div class="m" style="font-size:13px;line-height:1.5">The Mac builds one on its own as prices come in, keeping only bets priced better than their real chance. Tap below to have it look at every sport right now.</div>${fnLink(d)}${look}</div>`;}
function panelBlock(d){if(!d||!d.panel)return panelEmpty(d);
 const p=d.panel;let st=p.stats||{};const approved=d.view==='all'&&p.status!=='draft',items=p.items||[];S.pOff=S.pOff||new Set();
 const live=items.filter(c=>!S.pOff.has(c.id)&&!(p.status==='draft'&&started(c)));const total=live.reduce((a,c)=>a+(approved?c.stake:pStake(c)),0);
 const wst=!approved&&pWhatSt(p);if(wst)Object.assign(st={},p.stats||{},wst);
 const head=`<div class="phead"><div><h2 style="margin:0">${d.view==='all'?"Today's panel":(SPN[d.view]||d.view)+(d.approved_other?' picks':' panel')}</h2>
   <div class="m" style="font-size:12.5px;margin-top:2px">${items.length} bet${items.length===1?'':'s'} · ${money(approved?items.filter(c=>['scheduled','buying','bought','check'].includes(c.state)).reduce((a,c)=>a+c.stake,0):total)} of your ${money(p.budget)} · picked together for the best chance the day ends up ahead</div></div>
   <div class="pring" style="--p:${Math.round((st.p_ahead||0)*100)}"><b data-num="pn:ahead" data-v="${st.p_ahead||0}" data-f="pct">${pct(st.p_ahead||0)}</b><small>chance up</small></div></div>`;
 const addMode=d.view!=='all'&&d.approved_other;
 const btn=addMode?`<button class="btn acc" style="width:100%;justify-content:center;font-size:16px;padding:13px" data-hold="add:${holdBets(items)}" onclick="panelAdd(this)"${pChkOn()?' disabled':''}>${pChkOn()?'Check Kalshi first':`Add ${live.length} to today's panel · ${money(total)}`}</button>
   <div class="m" style="font-size:12px;text-align:center;margin-top:6px">Today's panel is already approved. These are bought right after you add them, the same way, inside your daily panel budget.</div>`:approved?(p.status==='approved'?`<button class="btn ghost" style="width:100%;justify-content:center" onclick="panelCancel(this)">Stop buying the rest</button>`:p.status==='cancelled'?`<button class="btn acc" style="width:100%;justify-content:center" onclick="panelRestart(this)">Build a fresh panel for today</button>
   <div class="m" style="font-size:12px;text-align:center;margin-top:6px">Bets already bought stay. The Mac looks at today's remaining games again and puts together a new panel for you to approve.</div>`:'')
  :!items.length?'':`<button class="btn acc" style="width:100%;justify-content:center;font-size:16px;padding:13px" data-hold="approve:${esc(p.at)}:${holdBets(items)}" onclick="panelApprove(this)"${pChkOn()?' disabled':''}>${pChkOn()?'Check Kalshi first':`Approve ${live.length} bet${live.length===1?'':'s'} · ${money(total)}`}</button>
   <div class="m" style="font-size:12px;text-align:center;margin-top:6px">The Mac buys them right after you approve, checking each price again first. If one no longer qualifies, it swaps in a similar bet or skips it.</div>`;
 const longer=(p.longer||[]).length?`<h2 style="margin-top:20px">Longer plays <span class="n">${p.longer.length}</span></h2><div class="m" style="font-size:12px;margin:-4px 2px 10px">Over the next few days. Each day is a chance to cash out early. Not part of the approval above.</div><div class="plist">${p.longer.map(c=>panelItem(c,'',true)).join('')}</div>`:'';
 const other='';
 return `${d.view==='all'?rbStrip(d.rebuild):''}<div class="card panel">${head}${other}<div class="plist">${items.map(c=>panelItem(c,c.state,approved,addMode?'add':'approve','')).join('')||'<div class="m">Nothing qualifies right now.</div>'}</div>${sbSkipLine(p.sb_skipped,'panel')}
  ${items.length?`<div class="m" style="font-size:12px;margin:10px 2px">Likely <span data-num="pn:ev" data-v="${st.ev||0}" data-f="sm">${smoney(st.ev||0)}</span> · range <span data-num="pn:lo" data-v="${st.worst||0}" data-f="sm">${smoney(st.worst||0)}</span> to <span data-num="pn:hi" data-v="${st.best||0}" data-f="sm">${smoney(st.best||0)}</span></div>`:''}${poolLine(st.pool,st.funnel,items.length)}${btn}</div>${extraBlock(d.extra)}${longer}`;}
/* what a panel hold is for (hold.js): each bet that would be sent, with its stake */
function holdBets(list){return esc((list||[]).filter(c=>!S.pOff.has(c.id)).map(c=>c.id+'='+pStake(c)).join(','));}
function extraBlock(x){const its=((x||{}).items||[]).filter(c=>!pSentHas(c.id));if(!its.length)return '';x=Object.assign({},x,{items:its});const live=its.filter(c=>!S.pOff.has(c.id)&&!c.over);const tot=live.reduce((a,c)=>a+pStake(c),0);
 return `<div class="card panel" style="margin-top:14px;border-color:color-mix(in srgb,var(--yes) 40%,var(--line))"><div class="phead"><div><h2 style="margin:0">🆕 New since you approved</h2>
  <div class="m" style="font-size:12.5px;margin-top:2px">Good bets that turned up after you approved, on games today's panel doesn't have a bet on. Checked every few minutes as games get close.</div></div></div>
  <div class="plist">${x.items.slice().sort(ovLast).map(c=>c.over?ovExtra(c):panelItem(c,'',false,'add','extra')).join('')}</div>
  ${live.length?`<button class="btn acc" style="width:100%;justify-content:center;margin-top:10px" data-hold="extra:${holdBets(live)}" onclick="panelAdd(this,'extra')"${pChkOn()?' disabled':''}>${pChkOn()?'Check Kalshi first':`Add ${live.length} to today's panel · ${money(tot)}`}</button>`:''}</div>`;}
function poolLine(pl,fn,shown){if(!pl)return '';const n=k=>pl[k]||0;
 const parts=[[n('combo'),'combo','combos'],[n('single'),'single game','single games'],[n('early'),'sell-early favorite','sell-early favorites'],[n('line'),'spread or total','spreads or totals']].map(([v,a,b])=>`${v} ${v===1?a:b}`);
 S.funnel=fn&&Array.isArray(fn.why)&&fn.why.length?fn:null;
 return `<div class="m" style="font-size:12px;margin:-4px 2px 10px">Qualifying today: ${parts.join(' · ')}.${n('combo')?'':' No combo is priced at your cut-off or better right now; Kalshi usually pays less than fair on combos.'}${S.funnel?` <button class="linkb fnwhy" type="button" onclick="funnelOpen()">${(shown||0)<4?'Why so few?':'How these were picked'}</button>`:''}</div>`;}
/* #341: the panel's funnel, from the Mac's own counts: what each sport's search saw and every step that left bets out. */
function funnelOpen(){const f=S.funnel;if(!f)return;
 modal(`<h3>How today's panel was narrowed</h3><p class="m" style="font-size:13px;line-height:1.45">Every step the Mac's search took, with how many bets each one left out. Only bets priced better than their real chance, with a likely way to make money, get through.</p>
  ${f.why.map(w=>`<div class="fnrow" style="padding:9px 0;border-top:1px solid var(--line);font-size:13.5px;line-height:1.4">${esc(w)}</div>`).join('')}
  <button class="btn ghost" type="button" style="width:100%;justify-content:center;margin-top:12px" onclick="closeModal()">Close</button>`);}
/* Approve / Add: the first tap arms the button, the second sends it once. While it's on its way (S.pSend) every
   other Approve/Add tap does nothing, and a redraw can't bring back a live button (the arm timer stands aside). */
function pArm(b,txt){b.dataset.sure='1';b.textContent=txt;b.classList.add('arm');hap('warning');
 setTimeout(()=>{if(b.isConnected&&!S.pSend&&b.dataset.sure==='1'){b.dataset.sure='';renderBuild();}},4000);}
/* (#194) An Approve/Add whose answer was lost (the Mac restarting, Wi-Fi dropped) may still have bought: both buttons stay off, saying
   "Check Kalshi first", until the panel on screen changes (a fresh read shows what the Mac did) or 2 minutes pass. A new Approve is never one tap away. */
function pChkSig(){const p=S.panel||{};return [(p.panel||{}).items,(p.extra||{}).items].map(a=>(a||[]).map(c=>c.id+':'+c.state).join(',')).join('|');}
function pChkOn(){const k=S.pChk;if(!k)return false;if(Date.now()-k.at>120000||pChkSig()!==k.sig){S.pChk=null;return false;}return true;}
function pChkHold(){if(!pChkOn())return false;checkLive('The last Approve or Add may or may not have gone through. Look at Kalshi first. These buttons come back by themselves in a minute or two, or as soon as the panel shows a change.','Check Kalshi');return true;}
async function panelApprove(b){if(S.pSend||b.disabled||pChkHold())return;const its=(S.panel.panel.items||[]).filter(c=>!S.pOff.has(c.id)),ids=its.map(c=>c.id),stakes=pStakes(its);
 if(!b.dataset.sure){pArm(b,'Tap again to approve');return;}
 S.pSend=true;b.dataset.sure='sent';b.classList.remove('arm');fbPend(b,'Sending…');let r;
 try{r=await pPost({a:'panel_approve',ids,view:S.pview||'all',at:S.panel.panel.at,stakes});}finally{S.pSend=false;}
 if(r.ok){const tot=its.reduce((a,c)=>a+(+stakes[c.id]||+c.stake||0),0);okSheet('Approved',`${its.length} bet${its.length===1?'':'s'}${tot>0?' · '+money(tot)+' at work':''}`,r.msg||'The Mac buys them within seconds.');pStakeClear(its);}   // #140: a big Approved moment, after the answer is in
 else{if(r.check)S.pChk={at:Date.now(),sig:pChkSig()};else fbIdle(b);hap(r.check?'warning':'error');}
 S.pOff=new Set();try{await load('build');}catch(e){}if(r.ok)pBuyWatch();else if(r.check)checkLive(r.msg,'Check Kalshi');else btnFail('button[onclick^="panelApprove"]',r.msg,b);}
/* Right after Approve / Add the Mac buys within seconds: look again a few times so "Buying now" turns into "Bought". */
function pBuyWatch(){clearTimeout(S.pbT);let i=0;const tick=()=>{if(S.view!=='build')return;
 if(document.hidden||S.buying||$('#modal').classList.contains('on')){S.pbT=setTimeout(tick,3000);return;}
 const pn=((S.panel||{}).panel||{}),its=pn.items||[];if(i&&S.pview==='all'&&pn.status==='approved'&&!its.some(c=>c.state==='scheduled'||c.state==='buying'))return;
 load('build').catch(()=>{}).finally(()=>{if(++i<8)S.pbT=setTimeout(tick,[6,10,15,20,30,60,90][i-1]*1000);});};S.pbT=setTimeout(tick,4000);}
/* Extras this phone just added stay off the New-since-you-approved card for 2 min, even if a refresh that left
   before the Mac saved the add still lists them (the Mac drops them from the card itself too). */
function pSentHas(id){const t=(S.pSent||{})[id];return !!t&&Date.now()-t<120000;}
async function panelAdd(b,view){if(S.pSend||b.disabled||pChkHold())return;const src=view==='extra'?(S.panel.extra||{}):S.panel.panel;
 const its=(src.items||[]).filter(c=>!S.pOff.has(c.id)&&!(view==='extra'&&(pSentHas(c.id)||c.over))),ids=its.map(c=>c.id),stakes=pStakes(its);
 if(!b.dataset.sure){pArm(b,'Tap again to add');return;}
 S.pSend=true;b.dataset.sure='sent';b.classList.remove('arm');fbPend(b,'Adding…');let r;
 try{r=await pPost({a:'panel_add',ids,view:view||S.pview,stakes,allow:ovList()});}finally{S.pSend=false;}
 hap(r.ok?'success':'error');if(!r.ok){if(r.check)S.pChk={at:Date.now(),sig:pChkSig()};else fbIdle(b);}if(r.ok)toast(r.msg,6000,'good');if(r.ok)pStakeClear(its);
 if(r.ok){if(view==='extra'){S.pSent=S.pSent||{};const now=Date.now();ids.forEach(id=>S.pSent[id]=now);}
  if(b.isConnected){fbEnd(b,'ok','Added');b.classList.add('done');}await new Promise(res=>setTimeout(res,700));}
 S.pOff=new Set();if(r.ok&&view==='extra'&&S.view==='build'&&S.panel)renderBuild();   // the added card goes now, not when the refresh answers (load's own warm repaint used to do this on every call)
 try{await load('build');}catch(e){}
 /* keep hidden only what today's panel now really has; anything the Mac left out (budget, same game) shows again */
 if(r.ok&&view==='extra'&&S.panel&&S.panel.panel){const has=new Set((S.panel.panel.items||[]).filter(c=>['scheduled','buying','bought','check','failed'].includes(c.state)).map(c=>c.id));
  let back=false;ids.forEach(id=>{if(!has.has(id)){delete S.pSent[id];back=true;}});if(back)renderBuild();}
 if(r.ok)pBuyWatch();else if(r.check)checkLive(r.msg,'Check Kalshi');else btnFail('button[onclick^="panelAdd"]',r.msg,b);}
/* Approve/Add requests give up waiting after 30 s so a hung link can't leave every button dead; the Mac's side is
   safe to repeat (panel_tx), so the next tap can't buy anything twice. */
function pPost(body){return Promise.race([api('/app/api/act',body).catch(()=>({ok:false,check:true,msg:'Couldn\'t reach the Mac, so this may or may not have gone through. Check Kalshi before trying again.'})),
 new Promise(res=>setTimeout(()=>res({ok:false,check:true,msg:'The Mac is slow to answer, so this may or may not have gone through. Pull to refresh in a moment to see.'}),30000))]);}   // check: an unknown answer, shown as "checking", never as a plain failure
async function panelRestart(b){if(!fbPend(b,'Restarting…'))return;hap();   // one tap at a time (press.js)
 const r=await api('/app/api/act',{a:'panel_restart'}).catch(()=>({ok:false,msg:'Couldn\'t reach the Mac.'}));
 hap(r.ok?'success':'error');toast(r.msg,7000,r.ok?'good':'bad');S.rbWas=!!r.ok;fbIdle(b);await load('build');}
async function panelLook(b){hap();if(b){b.disabled=true;b.innerHTML='<span class="spin" aria-hidden="true"></span> Asking the Mac…';}
 const r=await api('/app/api/act',{a:'panel_look'}).catch(()=>({ok:false,msg:'Couldn\'t reach the Mac.'}));
 if(!r.ok){hap('error');toast(r.msg,6000,'bad');}else{S.rbWas=true;if(S.panel){S.panel.rebuild=r.rebuild||{state:'asked',wait:0};}}
 await load('build');}
/* While the Mac rebuilds, ask it every 2 s how far it's got and redraw just the panel card; when it's done, the
   new panel (or the reason there isn't one) drops in by itself. */
function rbWatch(){const on=S.view==='build'&&rbOn((S.panel||{}).rebuild);if(on){S.rbWas=true;if(!S.rbT)S.rbT=setInterval(rbPoll,2000);}else if(S.rbT){clearInterval(S.rbT);S.rbT=null;}}
async function rbPoll(){if(S.view!=='build'){rbWatch();return;}if(document.hidden||S.rbBusy)return;S.rbBusy=true;const pv=S.pview||'all';
 try{const p=await api('/app/api/panel?v='+pv+ovQ('&'));if(!p||pv!==(S.pview||'all'))return;S.panel=p;cput('panel_'+pv,p);
  if(rbOn(p.rebuild)){const el=$('#pblock');const t=el&&el.querySelector('.rbtxt'),bar=el&&el.querySelector('.rbtrack i');
   if(t&&!!bar===!p.panel){t.innerHTML=(p.panel?'':'<span class="spin" aria-hidden="true"></span> ')+rbText(p.rebuild);if(bar)bar.style.width=Math.round(rbFrac(p.rebuild)*100)+'%';}else renderBuild();return;}
  const r=p.rebuild;if(S.rbWas&&r&&r.state==='done'){if(r.found){hap('success');toast(r.kind==='extra'?`Found ${r.found} new bet${r.found===1?'':'s'} since you approved.`:`Your fresh panel is ready: ${r.found} bet${r.found===1?'':'s'}.`,5000,'good');}else hap('warning');}
  S.rbWas=false;renderBuild();}catch(e){}finally{S.rbBusy=false;rbWatch();}}
async function panelCancel(b){hap('warning');if(!confirm('Stop the Mac from buying the rest of today\'s panel?'))return;if(b&&!fbPend(b,'Stopping…'))return;   // one tap at a time (press.js)
 const r=await api('/app/api/act',{a:'panel_cancel'}).catch(()=>({ok:false,msg:'Couldn\'t reach the Mac, so it may not have stopped. Check Build before trying again.'}));toast(r.msg,5000,r.ok?'good':'bad');if(b)fbIdle(b);await load('build');}
function toggleAdv(){hap();const open=S.adv||S.slip.length>0;S.adv=!open;if(open){S.slip=[];S.custom=null;}try{localStorage.setItem('cw_adv',S.adv?'1':'')}catch(e){}renderBuild();
 if(S.adv)setTimeout(()=>{const h=document.querySelector('.board');if(h)h.scrollIntoView({behavior:'smooth',block:'start'});},60);}
/* Best bets today (#63): ONE ranked, recommend-only feed across single games, spreads/totals and value combos, built by the
   Mac (best_bets_feed): each has an edge at a fair price AND a likely route to profit (cash out early, or hold). Nothing is
   bought here: Buy straight opens the guarded sheet, a combo is priced in its own card. */
const BF_KIND={single:['🎯','Single game'],line:['📏','Spread / total'],combo:['🧩','Combo']};
function bfType(){return S.bfType||'all';}
function setBfType(k){S.bfType=k;try{localStorage.setItem('cw_bftype',k)}catch(e){}renderBuild();}
try{S.bfType=localStorage.getItem('cw_bftype')||'all'}catch(e){S.bfType='all'}
/* (#482) the sportsbook's own number for this game, to check the Kalshi strike against. A spread is the home team's. */
function bookLine(x){const v=x.book_line;if(x.kind!=='line'||typeof v!=='number')return '';
 return x.kind_of==='total'?`Sportsbook total: ${v}`:x.kind_of==='spread'?`Sportsbook spread (home team): ${v>0?'+':''}${v}`:'';}
function bfRow(x){const k=BF_KIND[x.kind]||['•',x.kind];const ex=x.exposure;
 const route=x.kind==='line'?`${lineRoute(x)}.${x.n?` Stake ${money(x.stake)} for ${Number(x.n).toLocaleString()} contract${x.n===1?'':'s'}${x.capped==='depth'?', all Kalshi has inside the edge right now':''}.`:''}${x.min_edge?` Your bar here: ${(x.min_edge*100).toFixed(1)}¢.`:''}`:x.route==='sell'?`Likely to cash out early for a profit: <b>${Math.round((x.p_exit||0)*100)}%</b>${x.exit_mins?` · ${exitWhen(x.exit_mins)}`:''}`:`Profit if it holds: <b>${Math.round((x.win||0)*100)}%</b> to win, +${((x.edge||0)*100).toFixed(1)}${x.kind==='combo'?'%':'¢'} better than fair`;
 const warn=ex&&ex.label!=='low'?`<div class="bfwarn ${ex.label==='watch it'?'w':'h'}" role="note">⚠ ${esc(short(ex.team||''))} is already in ${ex.n} of your ${ex.of} open combos (${esc(ex.label)}). The stake is cut to match.</div>`:'';
 const nums=x.kind==='combo'?`<div>Chance to hit<b>${pct(x.chance)}</b></div><div>Pays vs its worth<b class="up">≈${pct((x.edge||0)+1)}</b></div><div>Stake<b>${money(x.stake)}</b></div>`
  :`<div>Kalshi<b>${Math.round((x.price||0)*100)}¢</b>${x.kind==='line'&&x.avg!=null&&Math.round(x.avg*100)!==Math.round((x.price||0)*100)?`<small class="avgc">avg ${Math.round(x.avg*100)}¢</small>`:''}</div><div>Our estimate<b>${pct(x.fair)}</b></div><div>Your advantage<b class="up">${((x.edge||0)*100).toFixed(1)}¢</b></div><div>Stake<b>${money(x.stake)}</b></div>`;
 const btn=x.kind==='combo'?`<button class="btn acc" style="width:100%" onclick="feedCombo(${+x.i})">Price it ›</button>`:`<button class="btn acc" style="width:100%" data-t="${esc(x.ticker)}" onclick="sbOpen(this.dataset.t,S.lg)">Buy straight ›</button>`;
 return `<div class="bet bfrow" data-key="bf:${esc(x.id)}"><div class="bt"><div><span class="kind">${esc(x.icon||k[0])} ${k[1]}${x.league?' · '+esc(x.league):''}${x.kick?' · '+esc(pTime(x.kick)):''}</span><b>${esc(x.pick)}</b>${x.game&&x.kind!=='combo'?`<div class="m" style="font-size:12px">${esc(x.game)}</div>`:''}${bookLine(x)?`<div class="m bkline" style="font-size:12px">${bookLine(x)}</div>`:''}</div>
  <span class="ret"><span data-num="bf:${esc(x.id)}" data-v="${(+x.ev||0).toFixed(2)}" data-pre="+">+${money(x.ev)}</span><small>expected</small></span></div>
  <div class="bnums">${nums}</div><div class="why">${route}</div>${warn}${btn}</div>`;}
function bestFeed(d){const f=d.best;if(!f)return '';const all=f.items||[];const t=bfType();const xs=t==='all'?all:all.filter(x=>x.kind===t);
 const types=[['all','All'],['single','Singles'],['line','Spreads & totals'],['combo','Combos']].filter(([k])=>k==='all'||all.some(x=>x.kind===k)||k===t);
 const tot=xs.reduce((a,x)=>a+(+x.ev||0),0);
 const sub=xs.length?`${money(xs.reduce((a,x)=>a+(+x.stake||0),0))} in · expected ${smoney(tot)}`:'';
 return secHead('best','⭐ Best bets today',xs.length,sub)+(!secOpen('best')?'':`<div class="m" style="font-size:12px;margin:-4px 2px 10px">Only bets priced better than their real chance <b>and</b> with a likely way to profit, best first. Nothing is bought until you tap.</div>
  ${types.length>2?`<div class="chips chrow" style="margin-bottom:10px">${types.map(([k,l])=>`<button class="chip ${t===k?'on':''}" data-hsw="0" onclick="setBfType('${k}')">${l}</button>`).join('')}</div>`:''}
  ${xs.length?`<div class="cgrid">${xs.map(bfRow).join('')}</div>`:`<div class="empty" role="status"><b>${t==='all'?'Nothing clears your bar right now':'No '+esc((types.find(a=>a[0]===t)||[0,t])[1].toLowerCase())+' clear your bar right now'}</b>${esc((f.why||'').replace(/^Nothing clears your bar right now\.\s*/,'')||'Check back after the next price update.')}</div>`}${ovLeft(f)}`);}
function feedCombo(i){hap();S.bsec.combos=true;S.adv=true;try{localStorage.setItem('cw_adv','1')}catch(e){}renderBuild();
 setTimeout(()=>{const el=document.querySelector(`#main .ccard[data-i="${i}"]`);if(el)el.scrollIntoView({behavior:'smooth',block:'center'});},60);quote(i);}
function comboRet(c){const r=c.pred&&c.pred.n>=20?c.pred.pct:c.est_pct;return r==null?null:r;}
function budgetCard(d){return d.spent!=null?`<div class="card"><h3>This week <span>${esc(d.name)}</span></h3><div class="mini">Spent<b>${money(d.spent)}</b></div><div class="mini">Your cap<b>${money(d.budget)}</b></div><div class="mini">Lowest payout we'll take<b>${d.cut}% of fair</b></div></div>`:'';}
/* The slip's Single bet / Combo switch (#113): Single bet keeps one team and its button buys it straight (the buy sheet);
   Combo is the slip as before. */
function slipTog(){const one=S.slipMode==='single';return `<div class="sbtog" role="tablist"><button type="button" role="tab" class="${one?'on':''}" aria-selected="${one}" onclick="slipMode('single')">Single bet</button><button type="button" role="tab" class="${one?'':'on'}" aria-selected="${!one}" onclick="slipMode('combo')">Combo</button></div>`;}
function slipMode(m){S.slipMode=m==='single'?'single':'combo';if(S.slipMode==='single'&&S.slip.length>1)S.slip=[S.slip[S.slip.length-1]];S.custom=null;renderBuild();}
function slipBar(){const legs=S.slip.map(sideBy).filter(Boolean);const was=S.slipWas;S.slipWas=legs.length;if(!legs.length)return '';
 const ch=legs.reduce((a,l)=>a*(l.fair||l.p||0),1);
 if(S.slipMode==='single'){const l=legs[legs.length-1],w=legWhere(l);
  return `<div class="slipbar ${was?'':'in'}"><small class="sbey">Your bet</small>${slipTog()}<div class="sbrow"><span>${ICON[w.sp]||''} ${esc(short(l.pick))}${w.opp?' vs '+esc(short(w.opp.pick)):''} · ${l.p!=null?Math.round(l.p*100)+'¢':''}</span><button data-t="${esc(l.ticker)}" onclick="sbOpen(this.dataset.t,S.lg)">Buy straight ›</button><button class="x" aria-label="Clear" onclick="S.slip=[];S.custom=null;renderBuild()">✕</button></div></div><div class="slipgap" style="height:104px"></div>`;}
 return `<div class="slipbar ${was?'':'in'}"><small class="sbey">Your combo</small>${slipTog()}<div class="sbrow"><span>${legs.length<2?`${ICON[legWhere(legs[0]).sp]||''} ${esc(short(legs[0].pick))}${legWhere(legs[0]).opp?' vs '+esc(short(legWhere(legs[0]).opp.pick)):''} picked · tap 1 more team`:`${legs.map(l=>ICON[legWhere(l).sp]||'').join('')} ${legs.length} picks · ${pct(ch)} to hit`}</span>${legs.length>=2?`<button onclick="document.querySelector('.slip').scrollIntoView({behavior:'smooth',block:'center'});if($('#slipq'))quoteSlip()">Price it ›</button>`:''}<button class="x" aria-label="Clear" onclick="S.slip=[];S.custom=null;renderBuild()">✕</button></div></div><div class="slipgap" style="height:104px"></div>`;}
try{S.adv=!!localStorage.getItem('cw_adv')}catch(e){}
function setLg(k){S.lg=k;S.slip=[];try{localStorage.setItem('cw_lg',k)}catch(e){};S.build=cget('build_'+k);renderBuild();load('build');}
function pick(t,ev){const d=S.build;const same=d.board.find(g=>g.event===ev).sides.map(s=>s.ticker);
 if(S.slip.includes(t))S.slip=S.slip.filter(x=>x!==t);else{S.slip=S.slipMode==='single'?[]:S.slip.filter(x=>!same.includes(x));S.slip.push(t);S.justPicked=t;}S.custom=null;renderBuild();S.justPicked=null;}
function sideBy(t){for(const g of S.build.board)for(const s of g.sides)if(s.ticker===t)return s;}
function slip(d){const legs=S.slip.map(sideBy).filter(Boolean);const stake=stkGet('slip:c')||d.stake||5;
 const fairChance=legs.reduce((a,l)=>a*(l.fair||l.p||0),1),kal=legs.reduce((a,l)=>a*(l.p||0),1);const c=S.custom;
 const one=S.slipMode==='single';
 return `<div class="card slip${narrowBuild()?' inl':''}"><h3>${one?'Single bet':'Your combo'} <span>${legs.length} pick${legs.length==1?'':'s'}</span></h3>
  <div style="margin:-2px 0 8px">${slipTog()}</div>
  ${legs.length?legs.map(l=>`<div class="pick">${legRow(l)}<button aria-label="Remove" data-t="${esc(l.ticker)}" data-ev="${esc(l.event)}" onclick="pick(this.dataset.t,this.dataset.ev)">×</button></div>`).join(''):`<div class="m" style="padding:6px 0 10px">${one?'Tap a team on the board to buy it on its own.':'Tap teams on the board to build your own combo, or use one of the ideas.'}</div>`}
  ${legs.length===1?`<button class="btn ${one?'acc':'ghost'}" id="sbslip" style="width:100%;margin-top:10px;justify-content:center" data-t="${esc(legs[0].ticker)}" onclick="sbOpen(this.dataset.t,S.lg)">Buy ${esc(short(legs[0].pick))} straight${legs[0].p!=null?' · '+Math.round(legs[0].p*100)+'¢':''}</button>`:''}
  ${legs.length>=2?`<div style="margin-top:10px"><div class="sum">Chance it hits<b>${pct(fairChance)}</b></div><div class="sum">Fair payout for ${money(stake)}<b>${money(stake/fairChance)}</b></div>
   <div class="sum">Kalshi's single prices imply<b>${money(stake/kal)}</b></div>
   ${c&&c.offer?`<div class="sum">Kalshi offers<b class="${c.offer.clears===false?'':'up'}" ${c.offer.clears===false?'style="color:#f5b544"':''}>${money(c.offer.pays)}</b></div><div class="sum">That's<b>${qWhy(Object.assign({},c.offer,{clears:c.offer.clears!==false}))}</b></div>${Date.now()/1000-c.offer.at<20?ovQuote(c.offer.ov):''}`:''}
   ${(c&&c.offer&&Date.now()/1000-c.offer.at<20)||stkGet('slip:c')!=null?stakeCtl({key:'slip:c',rec:(S.slipRec||{}).rec||d.stake||5,cur:c&&c.offer&&Date.now()/1000-c.offer.at<20?c.offer.stake:stkGet('slip:c'),min:(S.slipRec||{}).min||1,max:(S.slipRec||{}).max||100,room:(S.slipRec||{}).room,ev:c&&c.offer?c.offer.ev:null,evShow:c&&c.offer&&c.offer.ev_cal!=null?c.offer.ev_cal:null,evNote:c&&c.offer&&c.offer.ev_cal!=null?'based on how your past bets did, before fees':'before fees',small:(S.slipRec||{}).small}):''}
   <div style="display:flex;gap:8px;margin-top:12px">${c&&c.offer&&Date.now()/1000-c.offer.at<20?`<button class="btn qb ${c.offer.clears===false?'warn':'yes'}" style="flex:1" data-hold="slip:${esc(c.offer.stake)}:${esc(c.offer.pays)}:${esc(c.offer.at)}" onclick="buy(${c.i},true)">${qBar(c.offer)}${c.offer.clears===false?'Buy anyway':'Buy'} ${money(c.offer.stake)} to win ${money(c.offer.pays)}</button>`:`<button class="btn acc" style="flex:1" id="slipq" onclick="quoteSlip()">Get Kalshi's price${stkLbl('slip:c')}</button>`}</div></div>`:''}
  <div class="m" style="font-size:12px;margin-top:12px">${d.spent!=null?`Spent ${money(d.spent)} of your ${money(d.budget)} cap · cut-off ${d.cut}% of fair`:''}</div></div>`;}
async function quoteSlip(){$('#slipq').innerHTML='<span class="spin" aria-hidden="true"></span> Asking Kalshi…';const r=await api('/app/api/act',{a:'custom',tickers:S.slip});
 if(!r.ok){toast(r.msg);renderBuild();return;}const q=await api('/app/api/act',{a:'quote',i:r.i,legs:S.slip.slice(),stake:stkGet('slip:c')});
 if(!q.ok){toast(q.error||q.msg||'No price came in.');renderBuild();return;}S.custom={i:r.i,offer:{pays:q.pays,stake:q.stake,at:Date.now()/1000,pct:q.pct,clears:q.clears,ev:q.ev,ev_cal:q.ev_cal,cut:q.cut,why:q.why,nofair:q.nofair,live:q.live,ov:q.overlap||''}};S.slipRec={rec:q.rec,min:q.min,max:q.max,room:q.room,small:q.small};hap(q.clears?'success':'warning');renderBuild();clearInterval(S.qT);S.qT=setInterval(qTick,1000);
 toast(`Kalshi pays ${money(q.pays)} for ${money(q.stake)}${q.pct!=null?` (${pct(q.pct)} of fair)`:''}. Buy within 20 seconds.`,6000);}
async function rebuild(b){hap();if(b){b.disabled=true;b.innerHTML='<span class="spin" aria-hidden="true"></span> Rebuilding…';}
 const before=JSON.stringify(((S.build||{}).combos||[]).map(c=>c.legs.map(l=>l.ticker)));S.quotes={};
 await load('build',true);const after=JSON.stringify(((S.build||{}).combos||[]).map(c=>c.legs.map(l=>l.ticker)));
 toast(before===after?'Prices refreshed. The best combos are still the same ones.':'New combos are ready.',4000,'good');}
async function swapCombo(i,b){hap();if(b){b.disabled=true;b.innerHTML='<span class="spin" aria-hidden="true"></span>';}
 const r=await api('/app/api/act',{a:'swap',i,allow:ovList()}).catch(()=>({ok:false}));if(S.quotes)delete S.quotes[i];if(S.stk)delete S.stk['cc:'+i];if(S.ccRec)delete S.ccRec[i];if(S.flips)delete S.flips[i];
 if(!r.ok){hap('error');toast(r.msg||'Couldn\'t find another one.');renderBuild();return;}
 const k=S.build.combos.findIndex(x=>x.i===i);if(k>=0)S.build.combos[k]=r.combo;S.ccJust=i;renderBuild();S.ccJust=null;hap('success');}
/* Flip a leg (issue #104, display only: the 'flip' act and the combo it returns are exactly as before). The moment you tap, the
   price asked for earlier is dropped (it was for other legs, so Buy can never be tapped on it) and the card shows a loading state
   (phase 'flip': the tapped row folds away, the numbers that depend on the flip shimmer, Get price waits). When the answer is in
   (after at least FLIP_MIN ms, so a quick answer still reads as one turn) the new row turns in, the numbers roll, the note slides in. */
const FLIP_MIN=220;
/* One polite announcer for the whole page (outside the cards, which are redrawn): set its text, never re-added. */
function flipSay(m){let e=document.getElementById('flipsay');if(!e){e=document.createElement('div');e.id='flipsay';e.className='sr';e.setAttribute('role','status');e.setAttribute('aria-live','polite');document.body.appendChild(e);}e.textContent=m;}
async function flipLeg(i,t){const c0=(S.build&&S.build.combos||[]).find(c=>c.i===i);if(!c0||S.buying)return;
 const ph0=ccPhase(c0);if(ph0==='flip'||ph0==='buy')return;
 const k=c0.legs.findIndex(l=>l.ticker===t),hadFocus=!!(document.activeElement&&document.activeElement.classList&&document.activeElement.classList.contains('lrow'));
 const lg=S.lg,sig=ccSig(c0),cel=document.querySelector(`#main .ccard[data-i="${i}"]`),qel=cel&&cel.querySelector('.qline,.stk'),bel=cel&&cel.querySelector('.brow'),hq=qel&&bel?Math.max(0,bel.offsetTop-qel.offsetTop-10):0,tok={t:Date.now(),sig,k,hq};   // hq = the quote line AND the amount row (the stake control hides while a flip is on its way), so the buttons never move (the 10 is the card's row gap, which the placeholder brings again)   // tok is also this flip's token: only it may clear itself
 S.fpend=S.fpend||{};S.fpend[i]=tok;if(S.quotes)delete S.quotes[i];flipSay('Updating…');renderBuild();
 const t0=Date.now();const r=await api('/app/api/act',{a:'flip',i,t,allow:ovList()}).catch(()=>({ok:false}));
 const rest=FLIP_MIN-(Date.now()-t0);if(rest>0)await new Promise(res=>setTimeout(res,rest));
 const mine=!!S.fpend&&S.fpend[i]===tok;if(mine)delete S.fpend[i];
 if(!mine){renderBuild();return;}   // a newer flip owns this card now: this answer is dropped
 const cur=S.build&&S.build.combos&&S.build.combos.find(x=>x.i===i);
 if(S.lg!==lg||!cur||ccSig(cur)!==sig){renderBuild();return;}   // another board, a rebuild or a swap happened meanwhile: never write this answer over it
 try{
  if(!r.ok){const msg=r.msg||'Couldn\'t flip that one.';toast(msg,6000);S.flips=S.flips||{};S.flips[i]={v:'bad',text:msg,err:1};flipSay(msg);S.ccJust=null;S.fturn={i,k,fail:1,hq:tok.hq};renderBuild();}
  else{const kk=S.build.combos.findIndex(x=>x.i===i);if(kk>=0)S.build.combos[kk]=r.combo;if(S.quotes)delete S.quotes[i];
   S.flips=S.flips||{};S.flips[i]={v:r.verdict,text:r.text};flipSay((r.verdict==='good'?'Good flip. ':r.verdict==='bad'?'Worse bet. ':'Trade-off. ')+(r.text||''));S.ccJust=i;S.fturn={i,k,hq:tok.hq};renderBuild();}
 }finally{S.ccJust=null;S.fturn=null;}
 if(hadFocus){const row=document.querySelector(`#main .ccard[data-i="${i}"] .lrow.flip:nth-child(${k+1})`);if(row)row.focus({preventScroll:true});}}
/* A bet's leg, Kalshi-style: sport icon, the pick in bold, then who it plays, the league and when, with the price on the right
   (and the live score when the game is under way). Display only: it reads the Build board the page already has. */
function gameOf(l){const ev=l.event||String(l.ticker||'').replace(/-[^-]*$/,'');const b=S.build&&S.build.board;if(!b)return undefined;
 if(!S._gm||S._gm.b!==b){S._gm={b,m:new Map(b.map(x=>[x.event,x]))};}return S._gm.m.get(ev);}
function legWhere(l){const g=gameOf(l)||{};const opp=(g.sides||[]).find(s=>!s.tie&&s.ticker!==l.ticker);return {g,opp,sp:g.sport||''};}
function legRow(l,o){o=o||{};const {g,opp,sp}=legWhere(l);const meta=[opp?'vs '+opp.pick:'',SPN[sp]||'',g.started?'':(g.label||'')].filter(Boolean).join(' · ');
 const live=g.started?(legLive(l)||'<span class="legsc even">● Live</span>'):'';
 return `<div class="lrow${o.flip?' flip':''}${o.wait?' wait':''}${o.turn?' turn':''}${o.shake?' shake':''}"${o.flip?` role="button" tabindex="0" aria-label="Flip ${esc(l.pick)} to the other team" aria-busy="${o.wait?'true':'false'}" data-t="${esc(l.ticker)}" onkeydown="if(event.key==='Enter'||event.key===' '){event.preventDefault();flipLeg(${o.i},this.dataset.t)}" onclick="flipLeg(${o.i},this.dataset.t)" title="Tap to flip to the other team"`:''}>${ICON[sp]?`<span class="li">${ICON[sp]}</span>`:''}<div class="lm"><b>${esc(l.pick)}</b><small>${esc(meta)}</small>${live}</div><span class="lp">${l.fair!=null?pct(l.fair):''}${o.flip?'<i>⇄</i>':''}</span></div>`;}
function legSummary(ls){return (ls||[]).map(l=>{const {opp,sp}=legWhere(l);return `${ICON[sp]||''} ${l.pick}${opp?' vs '+opp.pick:''}`.trim();}).join(' · ');}
function legLive(l){const ev=(l.event||String(l.ticker||'').replace(/-[^-]*$/,''));const g=(S.build&&S.build.board||[]).find(x=>x.event===ev);if(!g||!g.sc)return '';
 const sc=g.sc,me=l.ticker===g.first?sc.me:sc.opp,th=l.ticker===g.first?sc.opp:sc.me;return `<span class="legsc ${me>th?'up':me<th?'down':'even'}">● ${me}–${th} · ${esc(sc.detail||'live')}</span>`;}
/* a fresh Kalshi quote: it rises in once, and a thin bar under it drains over the 20 seconds the price lasts */
function qNew(o){return o&&Date.now()/1000-o.at<1.2?'new':'';}
function qBar(o){return o?`<i class="qt" style="animation-delay:-${Math.max(0,Date.now()/1000-o.at).toFixed(2)}s"></i>`:'';}
function ccSig(c){return (c&&c.legs||[]).map(l=>l.ticker).join('|');}
function ccPhase(c){const o=S.quotes&&S.quotes[c.i],wait=v=>v&&Date.now()-v.t<60000&&v.sig===ccSig(c);   // a price or a buy still on its way (never stuck for more than a minute)
 return wait(S.bpend&&S.bpend[c.i])?'buy':wait(S.fpend&&S.fpend[c.i])?'flip':wait(S.qpend&&S.qpend[c.i])?'ask':o&&Date.now()/1000-o.at<20?'quote'+o.at:'idle';}
function ccard(c){if(c.over&&!c.bought&&!(S.quotes&&S.quotes[c.i]&&Date.now()/1000-S.quotes[c.i].at<20))return ovCombo(c);const o=S.quotes&&S.quotes[c.i];const fl=S.flips&&S.flips[c.i];const ph=ccPhase(c);const fresh=o&&Date.now()/1000-o.at<20&&ph!=='flip';const busy=ph==='buy'||ph==='ask'||ph==='flip';const fp=ph==='flip'?S.fpend[c.i]:null,ft=S.fturn&&S.fturn.i===c.i?S.fturn:null;
 if(c.bought)return `<div class="ccard" data-bought="1" style="opacity:.62"><div class="hd"><div><div class="tier" style="color:var(--yes)">✓ You bought this</div><b>${money(c.fair)}</b> <span class="m">fair payout</span></div><span class="verdict hold">${pct(c.chance)}</span></div>
  <div class="lrows">${c.legs.map(l=>legRow(l)).join('')}</div>
  <div class="brow"><button class="btn ghost pri" onclick="go('live')">See it on Live</button><button class="btn ghost sec" onclick="swapCombo(${c.i},this)">↻ Another</button></div></div>`;
 return `<div class="ccard ${S.ccJust===c.i?'flash':''}" data-i="${c.i}" data-ph="${ph}" data-sig="${esc(ccSig(c))}"><div class="hd"><div><div class="tier" ${c.kind==='value'?'style="color:var(--yes)"':''}>${c.kind==='value'?'★ Value pick':esc(c.tier||c.kind||'')}</div><b class="dep" data-num="cf:${c.i}" data-v="${(+c.fair||0).toFixed(2)}">${money(c.fair)}</b> <span class="m">fair payout</span></div><span class="verdict hold dep" data-num="cc:${c.i}" data-v="${c.chance}" data-f="pct">${pct(c.chance)}</span></div>
  <div class="lrows">${c.legs.map((l,n)=>legRow(l,{flip:1,i:c.i,wait:fp&&fp.k===n,turn:ft&&!ft.fail&&ft.k===n,shake:ft&&ft.fail&&ft.k===n})).join('')}</div>
  <div class="fnw">${fl?`<div class="flipnote ${fl.v}${ft&&!ft.fail?' in':''}${ph==='flip'?' dep':''}"><b class="v">${fl.err?'Couldn\'t flip':fl.v==='good'?'Good flip':fl.v==='bad'?'Worse bet':'Trade-off'}</b>${esc(fl.text)}</div>`:`<div class="m" style="font-size:11.5px">Tap a team to flip it to the other side.</div>`}</div>
  <div class="s dep" style="font-size:12.5px">${fresh?'':c.pred&&c.pred.n>=20?`<span class="pred ${c.pred.p_clear>=.6?'good':c.pred.p_clear<.2?'bad':''}">Likely ≈ ${pct(c.pred.pct)} of fair before fees · ${c.pred.p_clear>=.9?'very likely':c.pred.p_clear>=.6?'likely':c.pred.p_clear>=.35?'maybe':'unlikely'} to clear your cut-off</span><div class="m" style="font-size:11.5px;margin-top:4px">Guess from ${c.pred.n} past Kalshi prices. Get price for the real one.</div>`:c.est?`Kalshi will likely pay about ${money(c.est)} (${pct(c.est_pct)} of fair, before fees)`:fresh||(fp&&fp.hq)?'':'Get a price to see what Kalshi pays.'}
   ${c.size?`<div class="m" style="margin-top:6px">Suggested bet ${money(c.size)}${c.exposure?` · smaller: you already need ${esc(short(c.exposure.team))} a lot`:''}</div>`:c.exposure?`<div class="m" style="margin-top:6px">You already need ${esc(short(c.exposure.team))} in a lot of combos</div>`:''}</div>
  ${ph==='flip'&&fp&&fp.hq?`<div class="qgap" aria-hidden="true" style="height:${fp.hq}px"></div>`:ft&&ft.hq?`<div class="qgap out" aria-hidden="true" style="--h:${ft.hq}px"></div>`:''}
  ${fresh?`<div class="qline ${o.clears?'good':'bad'} ${qNew(o)}">${qBar(o)}<b>Kalshi pays ${money(o.pays)} for ${money(o.stake)}</b><span>${qWhy(o)} · <span class="qs" data-at="${o.at}">${Math.max(0,Math.round(20-(Date.now()/1000-o.at)))}</span>s left</span></div>${ovQuote(o.ov)}`:''}
  ${ccStake(c,o,fresh,busy)}
  <div class="brow"${ph==='buy'?' role="status" aria-busy="true"':''}>${ph==='buy'?`<button class="btn pri ${o&&o.clears?'yes':'warn'}" id="b${c.i}" disabled><span class="spin" aria-hidden="true"></span> Buying… confirming with Kalshi</button>`:
   ph==='ask'?`<button class="btn pri" id="q${c.i}" disabled><span class="spin" aria-hidden="true"></span> Asking Kalshi…</button>`:
   ph==='flip'?`<button class="btn pri" id="q${c.i}" disabled data-stale="1"><span class="spin" aria-hidden="true"></span> Updating…</button>`:
   fresh?`<button class="btn pri ${o.clears?'yes':'warn'}" id="b${c.i}" data-hold="buy:${c.i}:${esc(o.stake)}:${esc(o.pays)}:${esc(o.at)}" onclick="buy(${c.i},false,this)">${o.clears?'Buy':'Buy anyway'} ${money(o.stake)} → ${money(o.pays)}</button>`:
   `<button class="btn pri" id="q${c.i}" onclick="quote(${c.i})">Get price${stkLbl('cc:'+c.i)}</button>`}<button class="btn ghost sec" title="Not this one: show a different combo" ${busy?'disabled':''} onclick="swapCombo(${c.i},this)">↻ Not this one</button></div></div>`;}
/* the amount row on a combo card: once a price came in (or Pete already chose an amount); hidden while asking or buying */
function ccStake(c,o,fresh,busy){const key='cc:'+c.i,mine=stkGet(key);if(busy||(!fresh&&mine==null))return '';S.ccRec=S.ccRec||{};
 const m=(fresh&&o)||S.ccRec[c.i]||{};const rec=m.rec||c.size||(S.build&&S.build.stake)||5;
 return stakeCtl({key,rec,cur:fresh?o.stake:mine,min:m.min||1,max:m.max||100,room:m.room,ev:fresh?o.ev:null,evShow:fresh&&o.ev_cal!=null?o.ev_cal:null,evNote:fresh&&o.ev_cal!=null?'based on how your past bets did, before fees':'before fees',small:m.small});}
/* (#358) what a combo quote means, in words: the real bar it was judged by (green_bar, sent as cut), and when the bar
   wasn't the reason (no live fair chance, too far over fair to trust, the in-play test, a long shot's hold test), that */
function qWhy(o){const bar=o.cut?`your ${o.cut}% bar`:'your bar',lv=o.live?' on the live chance':'';
 if(o.pct==null)return `No fair price to check it against${o.nofair?': '+esc(o.nofair):''}`;
 const head=`${pct(o.pct)} of fair${lv}`;
 if(o.why==='suspect')return `${head} · too far over fair to trust, so not green`;
 if(o.why==='inplay')return `${head} · over ${bar}, but a profitable exit from here doesn't look likely`;
 if(o.why==='longshot')return `${head} · over ${bar}, but it fails the long shot's hold-to-win test`;
 return `${head} · ${o.clears?'at or above':'below'} ${bar}`;}
async function quote(i){hap();S.qpend=S.qpend||{};const cur0=(S.build&&S.build.combos||[]).find(c=>c.i===i),sig=ccSig(cur0);
 if(cur0&&ccPhase(cur0)==='flip')return;   // a flip is being worked out: the legs on screen aren't settled, so no price is asked until it lands
 if(S.qpend[i]&&Date.now()-S.qpend[i].t<60000&&S.qpend[i].sig===sig)return;S.qpend[i]={t:Date.now(),sig};const b=$('#q'+i);
 if(b){b.disabled=true;b.innerHTML='<span class="spin" aria-hidden="true"></span> Asking Kalshi…';const sc=b.parentNode.querySelector('.sec');if(sc)sc.disabled=true;const cc=b.closest('.ccard');if(cc)cc.dataset.ph='ask';}
 const shown=((S.build&&S.build.combos||[]).find(c=>c.i===i)||{}).legs;
 const r=await api('/app/api/act',{a:'quote',i,legs:shown?shown.map(l=>l.ticker):undefined,stake:stkGet('cc:'+i)}).catch(e=>({ok:false,error:'Couldn\'t reach your Mac ('+(e&&e.message||e)+').'}));
 if(S.qpend[i]&&S.qpend[i].sig===sig)delete S.qpend[i];
 if(ccSig((S.build&&S.build.combos||[]).find(c=>c.i===i))!==sig){renderBuild();return;}   // the card was swapped, flipped or rebuilt while we waited: that price isn't for what's on screen
 if(!r.ok){hap('error');toast(r.error||r.msg||'No price came in.',6000);renderBuild();return;}
 S.quotes=S.quotes||{};S.quotes[i]={pays:r.pays,stake:r.stake,pct:r.pct,clears:r.clears,cut:r.cut,at:Date.now()/1000,rec:r.rec,ev:r.ev,ev_cal:r.ev_cal,room:r.room,max:r.max,min:r.min,why:r.why,nofair:r.nofair,live:r.live,small:r.small,ov:r.overlap||''};
 S.ccRec=S.ccRec||{};S.ccRec[i]={rec:r.rec,room:r.room,max:r.max,min:r.min,small:r.small};hap(r.clears?'success':'warning');renderBuild();
 clearInterval(S.qT);S.qT=setInterval(qTick,1000);}
/* The quote countdown: once a second only the "Ns left" numbers change, in place. A card is redrawn once, when its quote
   runs out (the button goes back to Get price), never every second (that replaced the button under your finger). */
function qTick(){if(S.view!=='build')return;const now=Date.now()/1000;
 document.querySelectorAll('#main .qs').forEach(e=>{const left=Math.max(0,Math.round(20-(now-(+e.dataset.at||0))));if(e.textContent!==String(left))e.textContent=left;});
 const old=q=>q&&!q.x&&now-q.at>=20;   // a quote that has just run out: one redraw puts Get price back (and drops the dead Buy)
 const over=Object.values(S.quotes||{}).some(old)||old(S.custom&&S.custom.offer);
 if(over&&!S.buying){Object.values(S.quotes||{}).forEach(q=>{if(old(q))q.x=1;});if(old(S.custom&&S.custom.offer))S.custom.offer.x=1;renderBuild();}
 if(!Object.values(S.quotes||{}).some(q=>q&&now-q.at<21)&&!(S.custom&&S.custom.offer&&now-S.custom.offer.at<21))clearInterval(S.qT);}
async function buy(i,custom,btn){if(S.buying)return;
 if(!custom){const cb=(S.build&&S.build.combos||[]).find(x=>x.i===i);if(cb&&ccPhase(cb)==='flip')return;}   // a flip is being worked out: no buy on this card
 S.buying=true;
 if(!custom){S.bpend=S.bpend||{};S.bpend[i]={t:Date.now(),sig:ccSig((S.build&&S.build.combos||[]).find(x=>x.i===i))};const cc=btn&&btn.closest('.ccard');if(cc)cc.dataset.ph='buy';const sc=btn&&btn.parentNode&&btn.parentNode.querySelector('.sec');if(sc)sc.disabled=true;}
 hap();const named=legSummary(custom?S.slip.map(sideBy).filter(Boolean):((S.build&&S.build.combos||[]).find(x=>x.i===i)||{}).legs);if(btn)fbPend(btn,'Buying… confirming with Kalshi');
 const lgs=custom?S.slip.slice():(((S.build&&S.build.combos||[]).find(x=>x.i===i)||{}).legs||[]).map(l=>l.ticker);   // rule 7: the Mac checks the offer is for these picks
 let r;try{r=await api('/app/api/act',{a:'buy',i,legs:lgs.length?lgs:undefined});}catch(e){r={ok:false,lost:true,msg:'Couldn\'t reach your Mac ('+(e&&e.message||e)+'). Check Kalshi before trying again, so you don\'t buy twice.'};}
 S.buying=false;if(S.bpend)delete S.bpend[i];if(r.ok&&S.stk)delete S.stk[custom?'slip:c':'cc:'+i];if(r.ok){okSheet('Bought',`${money(r.pays||0)} if it hits`,(named?named+'. ':'')+'It shows on Live within a minute. Smart sell watches it from there.');}else{S.failMsg=r.msg||'Didn\'t go through.';}
 if(custom)S.custom=null;else if(S.quotes)delete S.quotes[i];if(r.ok&&custom)S.slip=[];
 if(r.ok&&!custom&&S.build){const c=S.build.combos.find(x=>x.i===i);if(c)c.bought=true;}renderBuild();
 if(!r.ok){const m=S.failMsg;S.failMsg=null;if(r.check)checkLive(m,'Check Kalshi');else if(r.lost)checkLive(m);else btnFail(custom?'#main .qb, #main .ccard':'.ccard[data-i="'+i+'"]',m);}}

// A bet the auto-buy skipped or couldn't place: what it was and why, read-only, from the panel data already on the page.
function panelClosed(id){const its=(S.panel&&S.panel.panel&&S.panel.panel.items)||[];const c=its.find(x=>x.id===id);if(!c)return;
 const tag={skipped:/^Not sure this bought/.test(c.note||'')?'Not sure, check Kalshi':'Skipped',failed:'Didn\'t buy',cancelled:'Cancelled',swapped:'Swapped','left out':'Left out'}[c.state]||'Closed';
 modal(`<h3>${tag}</h3><div class="pg">${((c.legs||[]).map(l=>l.game||l.pick)).map(g=>`<div>${esc(g)}</div>`).join('')}</div>
  <p class="m" style="font-size:13px;line-height:1.45">${c.chance!=null?pct(c.chance)+' to hit · ':''}stake ${money(+c.stake||0)}</p>
  ${c.why?`<p>${esc(c.why)}</p>`:''}${c.note?`<p>${esc(c.note)}</p>`:'<p class="m">No note was kept for why.</p>'}
  <div class="row"><button class="btn acc" onclick="closeModal()">Done</button></div>`);}
