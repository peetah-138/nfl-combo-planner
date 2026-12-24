// ---------------- the Sold moment, wins and the big hit
/* Cashing out gets the same drawn-check sheet as buying: what came back, the profit and a ticket stub. A loss gets a
   calm grey version (no alarm), like Kalshi's "Position closed" card. Shown for your own taps and, while the page is
   open, for sales smart sell or auto cash-out made by themselves. */
function soldSheet(o){const back=+o.back||0,cost=+o.cost||0,unk=!(+o.back)&&!(+o.cost),pl=back-cost,tone=typeof Motion4!=='undefined'?Motion4.soldTone(back,cost):(pl>0.004?'win':pl>=-0.004?'flat':'loss'),up=tone==='win',flat=tone==='flat';hap(up?'success':'light');
 const id='sold:'+Date.now();S.nums[id]=0;
 modal(`<div class="okcard sold ${up?'':'okloss'}${flat?' okflat':''}"><svg viewBox="0 0 84 84"><circle cx="42" cy="42" r="38"/>${up?'<path d="M27 43 L37 53 L58 32"/>':'<path d="M28 42 L56 42"/>'}</svg>
  <div class="stamp">${o.auto?'SOLD BY SMART SELL':'POSITION CLOSED'}</div><h3>${up?'Sold':'Closed'} · ${esc(o.label||'')}</h3>
  <div class="amt" data-num="${id}" data-v="${back.toFixed(2)}">${money(back)}</div>
  <div class="plp">${unk?'Amount unknown':flat?'Break-even':(pl>=0?'+':'−')+money(Math.abs(pl))+' '+(pl>=0?'profit':'loss')}${cost&&!flat?` · ${pl>=0?'+':'−'}${Math.abs(Math.round(pl/cost*100))}%`:''}</div>
  <div class="tkt"><div>You paid<b>${money(cost)}</b></div><div>Got back<b>${money(back)}</b></div></div>
  <p>${up?(o.auto?'Smart sell took the offer because it beat holding.':'Locked in. The money is back in your balance.'):unk?'The amounts did not come through, so check Kalshi for the exact numbers.':flat?'It sold for about what you paid, so nothing won, nothing lost.':(o.auto?'Smart sell cut this one before it slid further.':'Some of it came back. On to the next one.')}</p>
  ${niceBtn(up?'Nice':'Done')}${up&&shcModel({back,cost,legs:o.legs,label:o.label})?'<div class="row" style="justify-content:center"><button class="btn sharebtn" type="button" onclick="shcOpen()">Share this</button></div>':''}</div>`);
 S.shcSrc={kind:'sold',label:o.label,legs:o.legs,logos:o.logos,back,cost};rollNums($('#sheet'));clearTimeout(S.okT);
 if(up&&typeof Motion4!=='undefined'){setTimeout(()=>{celebrate(Motion4.burstCounts('sold')[0]);Motion4.sparks($('#sheet .okcard svg'),12);},520);}}   // M4: a profit celebrates; flat and loss do not (#140: no auto-close, so a real tap on the big button lands the tick)
function bigWin(c){const pays=+c.pays||0,cost=+c.cost||0,reduce=matchMedia('(prefers-reduced-motion: reduce)').matches;
 document.querySelectorAll('.bigwin').forEach(e=>e.remove());const box=document.createElement('div');box.className='bigwin';
 box.innerHTML=`<i class="ring2"></i><i class="ring2 b"></i><div class="bw"><div class="ey">Big hit</div><div class="amt">${money(pays)}</div><div class="lb">${esc(momName(c))}</div>
  <div class="mx">+${money(pays-cost)}${cost?` · ${(pays/cost).toFixed(1)}× your money`:''}</div><br><button class="btn acc nice" type="button" aria-label="Nice, close">Nice</button></div>`;
 const close=()=>{box.classList.add('out');setTimeout(()=>box.remove(),380);};box.addEventListener('click',e=>{if(e.target.closest&&e.target.closest('.nice'))hap('success');close();});document.body.appendChild(box);
 hap('success');setTimeout(()=>hap('success'),650);if(!reduce&&typeof Motion4!=='undefined'){const bc=Motion4.burstCounts('big');celebrate(bc[0]);setTimeout(()=>celebrate(bc[1]),700);setTimeout(()=>Motion4.sparks(box.querySelector('.amt'),14),900);}
 }   // #140: stays until tapped (it used to close itself after 9 s, so the tap tick never landed)
function isBig(c){const p=(+c.pays||0)-(+c.cost||0);return p>=50||(p>=15&&c.cost>0&&c.pays/c.cost>=5);}
/* before = the Live picture from just before this win; a first win of the calendar day says so in its toast (delight.js firstWinPlan; words only). */
function winMoment(c,before){S.momSeen=S.momSeen||{};if(S.momSeen['w:'+c.t])return;S.momSeen['w:'+c.t]=1;
 let first='';try{const day=typeof pacToday==='function'?pacToday():'';if(typeof Delight!=='undefined'&&Delight.firstWinPlan(before,day,S.fwDay)){S.fwDay=day;first=' · first win today';}}catch(e){}
 if(isBig(c))bigWin(c);else{celebrate();try{if(typeof celebHold==='function')celebHold(5000);}catch(e){}toast(`${momName(c)} won · +${money((c.pays||0)-(c.cost||0))}${first}`,5000,'good');}}
/* (#201) Toast intent registry. A celebration that means to toast later (the best-day toast waits ~16 s behind the win, Clean sheet and
   streak toasts) registers that intent here the moment it is scheduled and clears it when the toast has shown or been dropped, so another
   module (delight.js asking Record.willToast) can ask what is really coming instead of guessing from its own copy of the rules. Display
   only; it reads and sets nothing but this in-page map (S.intents: id -> expiry time). An intent always expires by itself (ms), so a
   toast that never fires (page hidden, view changed, an error) can not hold the answer "yes" for ever. The slot rules are unchanged:
   celebHold / celebWait still decide when a toast may show, an urgent alert never waits, other lines re-check 6 times then drop. */
function intentReg(id,ms){S.intents=S.intents||{};S.intents[id]=Date.now()+Math.max(0,+ms||0);}
function intentHas(id){const t=(S.intents||{})[id];if(!t)return false;if(t>Date.now())return true;delete S.intents[id];return false;}
function intentDone(id){if(S.intents)delete S.intents[id];}
/* What changed between two loads of Live while the page was open: a combo that won, one that was cashed out, and
   any sale smart sell made by itself (singles included, from its log). */
function liveMoments(prev,d){if(!d||d.error)return;S.momSeen=S.momSeen||{};const was={};((prev&&prev.combos)||[]).forEach(c=>was[c.t]=c.group);
 if(prev&&!prev.error)(d.combos||[]).forEach(c=>{if(was[c.t]!=='pending')return;
  if(c.group==='won')winMoment(c,prev);
  else if(c.group==='cashed'&&!S.momSeen['s:'+c.t]){S.momSeen['s:'+c.t]=1;const auto=(d.sales||[]).some(x=>x.ticker===c.t);soldShow({label:momName(c),back:c.back,cost:c.cost,auto,legs:(c.legs||[]).map(betPlain),logos:(c.legs||[]).map(LgS.ofLeg)});}});
 (d.sales||[]).forEach(x=>{if((x.at||0)<S.t0||S.momSeen['s:'+x.ticker])return;S.momSeen['s:'+x.ticker]=1;const cc=(d.combos||[]).find(z=>z.t===x.ticker);soldShow({label:cc?momName(cc):x.combo,back:x.offer,cost:x.cost,auto:true,legs:cc&&cc.legs?cc.legs.map(betPlain):null,logos:cc&&cc.legs?cc.legs.map(LgS.ofLeg):null});soldReload();});}
/* Issue #242: a sale the Mac made shows its Sold moment at once; the list behind it is read again a few seconds
   later (even under the Sold sheet), so the sold bet leaves Live without waiting for the next refresh. */
function soldReload(){clearTimeout(S.soldT);S.soldT=setTimeout(()=>{if(S.view==='live'&&!S.scrub){S.lastLoad=Date.now();load('live');}},3000);}
/* Issue #242: every Mac tick carries when money last moved (a sale, hedge, fill or settlement). When it moves, the
   screen on show is read again now: Live/Games, and Results (which otherwise only loads when you open it). A finger
   on a chart or an open sheet waits for the next tick. */
function moneyTick(m){if(!(m>0))return;if(S.money==null){S.money=m;return;}if(m<=S.money)return;
 if(S.scrub||$('#modal').classList.contains('on'))return;
 S.money=m;if(['live','games'].includes(S.view)){S.lastLoad=Date.now();load(S.view);}else if(S.view==='results')load('results');}
function soldShow(o){if($('#modal').classList.contains('on')){const pl=(+o.back||0)-(+o.cost||0);toast(`Sold ${o.label} for ${money(o.back)} (${pl>=0?'+':'−'}${money(Math.abs(pl))})`,6000,pl>=0?'good':null);return;}soldSheet(o);}
S.t0=Date.now()/1000;
// ---------------- live events from the Mac
async function loadRecap(){const h=new Date().getHours();const day=new Date().toDateString();
 let seen='';try{seen=localStorage.getItem('cw_recap')||''}catch(e){}
 if(h<5||h>=14||seen===day){S.recap=null;return;}S.recap=await api('/app/api/recap').catch(()=>null);if(S.view==='live')renderLive();}
function recapCard(){const r=S.recap;if(!r||!r.bets||(!r.bets.length&&!(r.settling>0)))return '';
 return `<div class="card recap"><div class="rh"><div><div class="m" style="font-size:12px;font-weight:700;letter-spacing:.06em;text-transform:uppercase">Yesterday</div>
  ${r.bets.length?`<b style="font-size:26px" class="${(r.split?r.split.net:r.pl)>=0?'up':'down'}">${smoney(r.split?r.split.net:r.pl)}</b> `:''}<span class="m rcsum">${r.bets.length?`<span>${r.won} up ·</span> <span>${r.lost} down${(r.singles&&!r.split)||r.settling?' ·':''}</span>${r.singles&&!r.split?` <span>${r.singles} single-game${r.settling?' ·':''}</span>`:''}${r.settling?` <span>${r.settling} still settling</span>`:''}`:`<span>${r.settling} bet${r.settling===1?'':'s'} still settling</span>`}</span></div>
  <button class="x" onclick="try{localStorage.setItem('cw_recap',new Date().toDateString())}catch(e){};S.recap=null;renderLive()">✕</button></div>
  ${r.bets.length&&typeof netLines==='function'?netLines(r.split):''}
  ${r.best&&r.best.pl>0?`<div class="mini">Best<b class="up">${esc(r.best.what)} ${smoney(r.best.pl)}</b></div>`:''}${r.worst&&r.worst.pl<0?`<div class="mini">Worst<b class="down">${esc(r.worst.what)} ${smoney(r.worst.pl)}</b></div>`:''}
  ${r.note?`<div class="m" style="font-size:12.5px;margin-top:6px">${esc(r.note)}</div>`:''}${streakNote(r)}</div>`;}
/* The streak note in the morning recap: days in a row the panel finished up, a flame and a dot per day (up to a week).
   One good day says what starts a streak; a down day says nothing (no guilt trip). */
function streakNote(r){const s=+r.streak||0;if(s<1)return '';
 if(s===1)return `<div class="streak"><span class="fl">🔥</span><span><b>1 day up.</b> Another good day today starts a streak.</span></div>`;
 return `<div class="streak hot"><span class="fl">🔥</span><span><b>${s} days up</b> in a row${s>=7?'. A whole week.':s>=3?'. Keep it going.':''}</span><span class="dots">${Array.from({length:Math.min(s,7)},(_,i)=>`<i style="--i:${i}"></i>`).join('')}</span></div>`;}
function okSheet(title,amt,sub,bad){hap(bad?'error':'success');modal(`<div class="okcard ${bad?'bad':''}"><svg viewBox="0 0 84 84"><circle cx="42" cy="42" r="38"/>${bad?'<path d="M30 30 L54 54 M54 30 L30 54"/>':'<path d="M27 43 L37 53 L58 32"/>'}</svg>
 <h3>${esc(title)}</h3>${amt!=null?`<div class="amt">${esc(amt)}</div>`:''}<p>${esc(sub||'')}</p>${niceBtn(bad?'OK':'Nice')}</div>`);
 clearTimeout(S.okT);}   // #140: no auto-close: a good result ends on a big Nice button, so a real tap lands the buzz
/* #453: a buy whose reply was lost (or came back unclear) leaves a note that stays until tapped, not a 6 second toast.
   Shown as a sheet when none is open, else as a long toast. Display only; it sends nothing. */
function checkLive(msg,title){if(!$('#modal').classList.contains('on'))okSheet(title||'Check Kalshi',null,msg,true);else{hap('error');toast((title||'Check Kalshi')+': '+msg,9000,'bad');}}
function celebrate(n,seed){hap('success');if(typeof Motion4!=='undefined')Motion4.confetti(n==null?32:n,{seed});}   // M4: one capped, transform-only layer; none on reduced motion or a hidden page
function connect(){if(!window.EventSource)return;try{const es=new EventSource('/app/events');S.es=es;
 es.onopen=()=>{S.live_ok=true;S.esEver=true;S.esTries=0;stat();};
 es.onerror=()=>{S.live_ok=false;stat();   // a browser only re-opens a dropped stream by itself if the Mac answered 200; a 503 while it restarts closes it for good: re-open it ourselves
  if(es.readyState===2){clearTimeout(S.esRe);S.esRe=setTimeout(()=>{if(S.es===es||!S.es||S.es.readyState===2)connect();},Math.min(30000,2000*(1+(S.esTries=(S.esTries||0)+1))));}};
 es.onmessage=e=>{let ev;try{ev=JSON.parse(e.data)}catch(x){return}
  if(ev.kind==='tick'){moneyTick(ev.money);if(typeof verPoll==='function')verPoll();if(S.gameOpen&&$('#modal').classList.contains('on')){if(Date.now()-(S.gameAt||0)>GAME_TICK_GATE_MS)drawGame();return;}if(['live','games'].includes(S.view)&&Date.now()-(S.lastLoad||0)>TICK_GATE_MS&&!$('#modal').classList.contains('on')){S.lastLoad=Date.now();load(S.view);}return;}
  S.events=(S.events||[]).concat([ev]).slice(-30);
  let wonShown=false;   // (#192) the win moment above already is this event's toast: the plain text must not replace it
  if(ev.kind==='settled'&&/ won$/.test(ev.text||'')){const c=((S.live&&S.live.combos)||[]).find(x=>x.t===ev.combo);if(c){winMoment(c,S.live);wonShown=true;}else celebrate();}
  if(!wonShown&&['score','advice','alert','settled','idea'].includes(ev.kind)){const k=ev.kind+'|'+ev.text;S.seen=S.seen||{};if(Date.now()-(S.seen[k]||0)>90000){S.seen[k]=Date.now();const tt=()=>toast(ev.text,ev.kind==='score'?6000:ev.kind==='advice'?7000:4500,ev.kind==='score'?(ev.good?'good':'bad'):null,ev.kind==='advice'&&comboOk(ev.combo)?()=>openCombo(ev.combo):null),
     score=ev.kind==='score',alert=ev.kind==='alert',w=typeof celebWait!=='function'||alert?0:score?scoreWait():celebWait();
     // (#194) one slot: a score line waits at most SCORE_WAIT_MS behind a celebration and is dropped if it is still held (stale by then); an urgent alert never waits; every other line (a loss, a cash-out) waits its turn and re-checks the slot, and is dropped silently only if the slot is still busy after 6 re-checks, so none replaces a win toast that is still being read
     // (Release 171) an urgent alert (cash out, decide now) never waits behind a celebration; the other lines re-check after their wait, so a win toast that took the slot meanwhile is not covered
    const later=n=>{if(document.hidden)return;const cw=typeof celebWait==='function'?celebWait():0;if(cw>0){if(score||n>=6)return;setTimeout(()=>later(n+1),cw+250);return;}tt();};
    if(w>0)setTimeout(()=>later(0),w+250);else tt();}}
  if(S.gameOpen&&ev.ticker===S.gameOpen)drawGame();
  if(S.view==='live'||S.view==='games'){S.lastLoad=Date.now();load(S.view,ev.kind==='advice'||ev.kind==='settled'||ev.kind==='idea');}};
 }catch(x){}}
function stat(){netBanner();const el=$('#st');if(!el)return;el.innerHTML=`<span class="dot ${S.live_ok===false?'off':''}"></span>${S.live_ok===false?'Reconnecting…':'Mac · live'}`;}

/* #140: result moments end on a big button. Under 64px tall and a plain <button>, so the see-through switch (haptics.js,
   hswBig) still covers it and your own finger lands on a real switch: the tick iOS 27 only gives for a real tap. */
function niceBtn(label){return `<div class="row" style="justify-content:center"><button class="btn acc nice" type="button" onclick="niceTap()">${esc(label)}</button></div>`;}
function niceTap(){hap('success');closeModal();}
/* A bet's name for a moment: its legs, never "Combo 24" (the wording rule). */
function momName(c){const l=String((c&&c.label)||'').trim();if(!/^combo\s*\d+$/i.test(l)||!c.legs||!c.legs.length)return l;return c.legs.map(betPlain).filter(Boolean).join(' + ')||l;}
/* ---- Share card (display only; no money path). A Sold or Won result becomes one PNG drawn on a canvas at 3x, so it stays crisp when it is posted.
   It shows the percent return and the legs, never a balance or any account amount. What you staked is a line you can turn on (off by default),
   offered only because the Sold sheet and the closed bet page already show it. Each leg's mark is the team's logo when ESPN sent one and it loaded cleanly (logos.js), else its first
   word on a solid colour picked from the name (the same name always gets the same colour). Nothing here loops or animates. */
var SHC_COL=['#2f7d5b','#3a6fb0','#8a5bb5','#b5683a','#a8506a','#2f8a99','#7a8a2f','#5b66b5'];
function shcHash(s){let h=0;s=String(s||'');for(let i=0;i<s.length;i++)h=(h*31+s.charCodeAt(i))>>>0;return h;}
function shcMark(name){const ws=String(name||'').replace(/[^A-Za-z0-9 ]/g,' ').trim().split(/\s+/).filter(Boolean),ou=/^(over|under)$/i.test(ws[0]||'');
 const w=ou?'o/u':(ws.find(x=>!/^(not|yes|no|to|the|a|an|and|or)$/i.test(x)&&!/^\d/.test(x))||'?');return {txt:ou?'O/U':w.slice(0,3).toUpperCase(),col:SHC_COL[shcHash(w.toLowerCase())%SHC_COL.length]};}
/* null unless it was a real profit on a known stake: a loss or a flat close is never made into a brag card */
function shcModel(o){o=o||{};const back=+o.back,cost=+o.cost;if(!(cost>0)||!(back>cost))return null;
 if(!(o.legs&&o.legs.length)&&/^combo\s*\d+$/i.test(String(o.label||'').trim()))return null;
 const legs=((o.legs&&o.legs.length)?o.legs:String(o.label||'').split(/\s+\+\s+/)).map(x=>String(x||'').trim()).filter(Boolean);
 const lg=Array.isArray(o.logos)&&o.logos.length===legs.length&&legs.length===((o.legs&&o.legs.length)||0)?o.logos.map(LgS.url):[];   /* a logo per leg, only when the list lines up with the legs */
 return {kind:o.kind==='won'?'won':'sold',pct:Math.round((back-cost)/cost*100),legs,logos:lg,stake:'$'+cost.toFixed(2).replace(/\.00$/,'')};}
function shcFit(c,t,w){if(c.measureText(t).width<=w)return t;while(t.length>1&&c.measureText(t+'…').width>w)t=t.slice(0,-1);return t+'…';}
/* draws the card on cv at `sc` times 360x480; opt.stake adds the stake line */
function shcDraw(cv,m,sc,opt){opt=opt||{};const W=360,H=480;cv.width=W*sc;cv.height=H*sc;const c=cv.getContext('2d');c.setTransform(sc,0,0,sc,0,0);
 const FF='-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif';
 const bg=c.createLinearGradient(0,0,0,H);bg.addColorStop(0,'#07140e');bg.addColorStop(1,'#0d2b1c');c.fillStyle=bg;c.fillRect(0,0,W,H);
 const gl=c.createRadialGradient(W/2,150,10,W/2,150,230);gl.addColorStop(0,'rgba(52,211,153,.30)');gl.addColorStop(1,'rgba(52,211,153,0)');c.fillStyle=gl;c.fillRect(0,0,W,H);
 let h=shcHash(m.legs.join('|')+m.pct);const rnd=()=>{h=(h*1664525+1013904223)>>>0;return h/4294967296;};   // the same result always gets the same few sparks
 const sp=['#fbbf24','#34d399','#e6fff3','#60a5fa'];for(let i=0;i<22;i++){const x=rnd()*W,y=14+rnd()*190,s=3+rnd()*4;c.save();c.translate(x,y);c.rotate(rnd()*3);c.globalAlpha=.25+rnd()*.3;c.fillStyle=sp[i%4];c.fillRect(-s/2,-s/2,s,s*1.6);c.restore();}
 c.textAlign='center';c.textBaseline='alphabetic';
 c.font='700 12px '+FF;c.fillStyle='#8fe3bd';c.fillText((m.kind==='won'?'WON':'SOLD')+' · '+m.legs.length+(m.legs.length===1?' PICK':' PICKS'),W/2,52);
 const pt=(m.pct>=0?'+':'−')+Math.abs(m.pct).toLocaleString('en-US')+'%';c.font='800 '+(pt.length>6?64:80)+'px '+FF;c.fillStyle='#eafff3';c.fillText(pt,W/2,150);
 c.font='600 15px '+FF;c.fillStyle='#8fb9a4';c.fillText('return',W/2,176);
 c.strokeStyle='rgba(255,255,255,.12)';c.lineWidth=1;c.beginPath();c.moveTo(36,206);c.lineTo(W-36,206);c.stroke();
 const show=m.legs.slice(0,5);show.forEach((n,i)=>{const y=232+i*38,k=shcMark(n),im=opt.imgs&&opt.imgs[i];c.fillStyle=k.col;c.beginPath();c.arc(54,y,15,0,Math.PI*2);c.fill();
  if(im){c.fillStyle='#fff';c.beginPath();c.arc(54,y,15,0,Math.PI*2);c.fill();const r=Math.min(22/im.naturalWidth,22/im.naturalHeight);c.drawImage(im,54-im.naturalWidth*r/2,y-im.naturalHeight*r/2,im.naturalWidth*r,im.naturalHeight*r);}   /* the team logo on a white plate, scaled down from the large image */
  else{c.fillStyle='#fff';c.font='800 10px '+FF;c.fillText(k.txt,54,y+3.5);}c.textAlign='left';c.font='600 15px '+FF;c.fillStyle='#e6f4ec';c.fillText(shcFit(c,n,W-36-84),80,y+5);c.textAlign='center';});
 if(m.legs.length>5){c.font='600 12px '+FF;c.fillStyle='#8fb9a4';c.fillText('+'+(m.legs.length-5)+' more',W/2,232+5*38-8);}
 if(opt.stake){c.font='600 13px '+FF;c.fillStyle='#b5d6c5';c.fillText('Staked '+m.stake,W/2,430);}
 c.font='700 12px '+FF;c.fillStyle='#5e8f77';c.fillText('COMBO HUB',W/2,458);}
function shcDone(){const h=S.shcBack,t=S.shcBackT,pu=S.shcBackPush;S.shcBack=null;S.shcBackT=null;S.shcBackPush=false;if(h&&$('#modal').classList.contains('on')){if(pu){sheetMode(true);document.body.classList.add('pushed');}$('#sheet').innerHTML=h;S.comboOpen=t||null;rollNums($('#sheet'));wireScrubs($('#sheet'));hap('light');}else closeModal();}
function shcOpen(){const o=S.shcSrc,m=shcModel(o);if(!m)return;S.shcBack=$('#modal').classList.contains('on')?$('#sheet').innerHTML:null;S.shcBackT=S.shcBack?S.comboOpen:null;S.shcBackPush=!!S.shcBack&&$('#modal').classList.contains('push');S.shc={m,stake:false,cv:document.createElement('canvas')};
 modal(`<div class="shc"><h3>Share this ${m.kind==='won'?'win':'sale'}</h3><img alt="Your result card: ${m.pct>=0?'up':'down'} ${Math.abs(m.pct)} percent" id="shcimg">
  <label class="shopt"><input type="checkbox" id="shcstake" onchange="shcStake(this.checked)"> Show what I staked (${esc(m.stake)})</label>
  <p class="m" style="font-size:12px;margin:0 0 12px">The card shows your percent return and the picks. Never your balance. Or press and hold the picture to save it.</p>
  <div class="row"><button type="button" class="btn acc" onclick="shcShare()">${navigator.canShare?'Share':'Save image'}</button><button type="button" class="btn" onclick="shcDone()">Done</button></div></div>`);
 shcPaint();shcLogos();hap('light');}
/* paints at once with the marks (the card never waits on a logo), then, if any leg has a logo, loads them (CORS, 2.5 s at most) and paints again with the ones that arrived.
   A canvas the logos tainted (toDataURL throws) or any other failure repaints with the marks only: sharing always works. */
function shcPaint(imgs){const s=S.shc;if(!s)return false;
 try{shcDraw(s.cv,s.m,3,{stake:s.stake,imgs:imgs});const u=s.cv.toDataURL('image/png'),im=$('#shcimg');if(im)im.src=u;s.f=null;if(typeof File==='function'){const b=atob(u.split(',')[1]),a=new Uint8Array(b.length);for(let i=0;i<b.length;i++)a[i]=b.charCodeAt(i);s.f=new File([a],'combo-result.png',{type:'image/png'});}return true;}
 catch(e){if(imgs){s.imgs=null;return shcPaint();}return false;}}
function shcLogos(){const s=S.shc;if(!s||!s.m.logos||!s.m.logos.some(Boolean)||LgS.off())return;
 Promise.all(s.m.logos.slice(0,5).map(u=>u?LgS.fetchImg(u):null)).then(a=>{if(S.shc!==s||!a.some(Boolean))return;s.imgs=a;if(!shcPaint(a))shcPaint();}).catch(()=>{});}
function shcStake(on){if(!S.shc)return;S.shc.stake=!!on;hap('selection');shcPaint(S.shc.imgs);}
function shcShare(){const s=S.shc;if(!s)return;hap('success');const f=s.f;   /* the file is built at paint time so navigator.share runs inside the tap (iOS needs that) */
 const save=()=>{if(!f){toast('Press and hold the picture to save it',3500);return;}const u=URL.createObjectURL(f),a=document.createElement('a');a.href=u;a.download='combo-result.png';document.body.appendChild(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(u),4000);};
 if(f&&navigator.share&&navigator.canShare&&navigator.canShare({files:[f]})){navigator.share({files:[f],title:'My result'}).catch(e=>{if(!e||e.name!=='AbortError')save();});}else save();}
