// ---------------- TODAY STRIP (Live) AND DAY BY DAY (Results)
/* Display only: nothing here buys, sells, sizes or changes a setting; every number is one the Mac already sent (Live's `today`,
   `fa_today` and open-bet count; Results' `days`, `weeks` and `history`). Dollar text is drawn at once and never counts up.
   The days are Pacific days (the Mac sends `day_today`; the browser's Pacific clock is only the fallback). */

/* ---- the Today strip, top of Live ---- */
const tdM=x=>'$'+(+x||0).toFixed(2).replace(/\.00$/,'');
function todayStrip(d,open){const t=d.today,f=d.fa_today;
 const n=t?(t.won||0)+(t.cashed||0)+(t.lost||0):0;
 const bits=t?[t.won?`${t.won} won`:'',t.cashed?`${t.cashed} cashed out`:'',t.lost?`${t.lost} lost`:''].filter(Boolean).join(' · '):'';
 const sp3=d.today_split;      // Combos, Singles and the Combined net (the Mac sends it; an older Mac sends none and the strip reads as before)
 const nAll=sp3?sp3.combos.n+sp3.singles.n:n,netAll=sp3?sp3.net:(t?t.pl:0);
 const head=nAll?`<b class="tdp ${netAll>=0?'up':'down'}">${lsm(netAll)}</b>`:`<span class="tdp tdq">Nothing settled yet</span>`;
 let sp='',fa='',bar='';
 if(f&&f.cap!=null){const fr=f.cap>0?Math.max(0,Math.min(1,(+f.spent||0)/f.cap)):0;
  sp=`<span class="tdsp">Spent <b>${tdM(f.spent)}</b> of ${tdM(f.cap)}</span>`;
  bar=`<span class="tdbar" aria-hidden="true"><i style="transform:scaleX(${fr.toFixed(3)})"></i></span>`;
  fa=`<span class="tdfa">${f.on&&f.hedge_unreadable?`Full auto can't read today's hedge record, so it's holding off for now · ${f.bought||0} bought today`:f.on&&f.live_unreadable?`Full auto can't read its record of in-game bets, so it's holding off for now · ${f.bought||0} bought today`:f.state==='off'?'Full auto is off':`Full auto ${f.state==='wait'?'is waiting':'is running'} · ${f.bought||0} bought today`}</span>`;}
 const sw=(()=>{try{return typeof Streak!=='undefined'?Streak.words(d):''}catch(e){return ''}})();
 const bw=(()=>{try{return typeof Record!=='undefined'?Record.words(d):''}catch(e){return ''}})();
 return `<button type="button" class="tdy" onclick="tdyGo()" aria-label="Today.${sw?' '+sw+'.':''}${bw?' '+bw+'.':''} Tap for the day's results.">
  <span class="tdh"><span class="tdl">Today</span>${head}${typeof Streak!=='undefined'?(()=>{try{return Streak.chip(d)}catch(e){return ''}})():''}<span class="tdg" aria-hidden="true">›</span></span>
  <span class="tds"><span><b>${nAll}</b> settled${bits&&!sp3?` <small>${bits}</small>`:''}</span><span><b>${open}</b> open</span>${sp}${typeof Record!=='undefined'?(()=>{try{return Record.chip(d)}catch(e){return ''}})():''}</span>${netLines(sp3)}${bar}${fa}</button>`;}
/* Three plain lines, Combos / Singles / Combined net, for Today (strip) and Yesterday (recap card). Only settled money:
   an open bet is in the "open" count, never in these lines. Drawn at once, no count-up. */
function netLines(x){if(!x||!(x.combos.n||x.singles.n))return '';
 const row=(l,v,n,c)=>(n===0&&Math.abs(v)<0.005)?'':`<span class="nl${c?' nlc':''}"><span class="nlk">${l}${n!=null?` <small>${n} bet${n===1?'':'s'}</small>`:''}</span><b class="${v>0.004?'up':v<-0.004?'down':''}">${lsm(v)}</b></span>`;
 return `<span class="nls">${row('Combos',x.combos.pl,x.combos.n)}${row('Singles',x.singles.pl,x.singles.n)}${row('Combined net',x.net,null,1)}</span>`;}
function tdyGo(){hap('selection');S.rv='day';S.rday=null;go('results');}

/* ---- Results: Week / Day, a day strip, and one day at a time ---- */
const RDAYS=14;
S.rv=S.rv==='day'?'day':'week';S.rday=S.rday||null;     // always opens on Week (today's page); the choice lasts this visit only
function pacToday(){try{return new Date().toLocaleDateString('en-CA',{timeZone:'America/Los_Angeles'});}catch(e){return new Date().toISOString().slice(0,10);}}
function dayAdd(s,n){return new Date(Date.parse(s+'T12:00:00Z')+n*864e5).toISOString().slice(0,10);}
function dayFmt(s,o){return new Date(s+'T12:00:00Z').toLocaleDateString('en-US',Object.assign({timeZone:'UTC'},o));}
function sundayOfDay(s){const w=new Date(s+'T12:00:00Z').getUTCDay();return dayAdd(s,w===1?-1:(7-w)%7);}   // the engine's sunday_of: a Monday belongs to the Sunday before, every other day to the coming Sunday
/* day -> {day, pl, n, won, cashed, lost}: the Mac's own day rows; with none (an older Mac) built from the history rows */
function resDays(d){const by={};
 if(Array.isArray(d.days)&&d.days.length)d.days.forEach(x=>{by[x.day]=x;});
 else(d.history||[]).forEach(h=>{if(!h.day)return;const x=by[h.day]||(by[h.day]={day:h.day,pl:0,n:0,won:0,cashed:0,lost:0});x.pl+=h.pl;x.n++;x[h.status]=(x[h.status]||0)+1;});
 return by;}
function dayView(d){const by=resDays(d),today=d.day_today||pacToday(),keys=Object.keys(by).sort();
 const low=keys.length&&keys[0]<dayAdd(today,-(RDAYS-1))?keys[0]:dayAdd(today,-(RDAYS-1));
 let sel=S.rday&&S.rday<=today?S.rday:today;if(sel<low)sel=low;
 const end=sel>=dayAdd(today,-(RDAYS-1))?today:(dayAdd(sel,RDAYS-1)<today?dayAdd(sel,RDAYS-1):today);
 let start=dayAdd(end,-(RDAYS-1));if(start<low)start=low;
 const strip=[];for(let x=start;x<=end;x=dayAdd(x,1))strip.push(x);
 return {by,today,low,sel,strip};}
function setRv(k){if(S.rv===k)return;hap('selection');S.rv=k;S.rday=null;S.rdShown=null;renderResults();}
function setRday(x){const v=dayView(S.res||{});if(x>v.today||x<v.low||x===v.sel)return;hap('selection');S.rdDir=x>v.sel?1:-1;S.rday=x===v.today?null:x;renderResults();}
function stepRday(n){const v=dayView(S.res||{});setRday(dayAdd(v.sel,n));}
function dayBet(h){return `<div class="hrow2" role="button" tabindex="0" data-t="${esc(h.t)}" onclick="openClosed(this.dataset.t)"><div class="hd2"><span class="hs">${(h.sports||[]).map(s=>ICON[s]||'').join('')||'🎲'}</span><b>${esc((h.picks||[]).map(short).slice(0,3).join(' + '))}${(h.picks||[]).length>3?' +'+((h.picks||[]).length-3):''}${faChip(h.t)}</b><span class="verdict ${h.status}" style="margin-left:auto">${h.status==='won'?'RODE IT':h.status==='cashed'?'CASHED':'LOST'}</span></div>${hnRow(h)}</div>`;}
function dayPanel(d){if(!d)return '';
 const has=(d.history||[]).length||(d.days||[]).length||d.settled;
 if(!has&&S.rv!=='day')return '';
 const sw=`<div class="tdsw" role="group" aria-label="Show results by">${[['week','Week'],['day','Day']].map(([k,l])=>`<button type="button" class="${S.rv===k?'on':''}" aria-pressed="${S.rv===k}" onclick="setRv('${k}')">${l}</button>`).join('')}</div>`;
 if(S.rv!=='day')return `<div class="tdbar2"><span class="tdt">Results by</span>${sw}</div>`;
 const v=dayView(d),x=v.by[v.sel],items=(d.history||[]).filter(h=>h.day===v.sel),isToday=v.sel===v.today;
 const can=(n)=>{const y=dayAdd(v.sel,n);return y<=v.today&&y>=v.low;};
 const label=dayFmt(v.sel,{weekday:'short',month:'short',day:'numeric'})+(isToday?' · Today':v.sel===dayAdd(v.today,-1)?' · Yesterday':'');
 const chips=v.strip.map(y=>{const r=v.by[y];return `<button type="button" class="tdc ${y===v.sel?'on':''}${y===v.today?' now':''}" data-day="${y}" aria-pressed="${y===v.sel}" aria-label="${esc(dayFmt(y,{weekday:'long',month:'long',day:'numeric'}))}" onclick="setRday('${y}')"><i>${dayFmt(y,{weekday:'short'})}</i><b>${dayFmt(y,{day:'numeric'})}</b><small class="${r?rcls(r.pl):''}">${r&&r.n?srmoney(r.pl):' '}</small></button>`;}).join('');
 let body;
 if(x&&x.n){const bits=[x.won?`${x.won} rode it and won`:'',x.cashed?`${x.cashed} cashed out`:'',x.lost?`${x.lost} lost`:''].filter(Boolean).join(' · ');
  body=`<div class="tdnet"><b class="${rcls(x.pl)}">${srmoney(x.pl)}</b><span>${x.n} settled bet${x.n===1?'':'s'}${bits?' · '+bits:''}</span></div>
   <div class="tbl tdl2">${items.map(dayBet).join('')||''}</div>${items.length<x.n?`<div class="m tdnote">Showing ${items.length} of ${x.n}. The bet-by-bet detail for the rest is older than the history kept here.</div>`:''}`;}
 else body=`<div class="empty tdempty" data-ic="🌤️"><b>${isToday?'Nothing has settled yet today':'Nothing settled on '+dayFmt(v.sel,{weekday:'long',month:'short',day:'numeric'})}</b>${isToday?'Bets show up here the moment they win, lose or cash out.':'No bet won, lost or cashed out that day.'}</div>`;
 const wk=sundayOfDay(v.sel),w=(d.weeks||[]).find(z=>z.week===wk);
 const wline=w?`<div class="m tdwk">${wk===sundayOfDay(v.today)?'This week so far':'Week of '+dayFmt(wk,{month:'short',day:'numeric'})}: <b class="${rcls(w.pl)}">${srmoney(w.pl)}</b> on ${w.n} bet${w.n===1?'':'s'}</div>`:'';
 return `<div class="tdbar2"><span class="tdt">Results by</span>${sw}</div>
  <div class="tdday card" data-sel="${v.sel}"><div class="tdnav"><button type="button" class="tda" aria-label="Previous day" ${can(-1)?'':'disabled'} onclick="stepRday(-1)">‹</button><h3 aria-live="polite">${esc(label)}</h3><button type="button" class="tda" aria-label="Next day" ${can(1)?'':'disabled'} onclick="stepRday(1)">›</button></div>
   <div class="tdstrip" role="group" aria-label="Pick a day">${chips}</div><div class="tdbody">${body}</div>${wline}</div>`;}

/* ---- motion: one entrance each, claimed through Motion.claim; transform and opacity only; nothing when motion is off ---- */
function todayFx(){try{
 const ok=typeof Motion!=='undefined'&&Motion.ok(),EZ='cubic-bezier(.22,.8,.24,1)';
 const an=(el,fr,ms)=>{try{if(el&&el.animate)el.animate(fr,{duration:ms,easing:EZ});}catch(e){}};
 const st=document.querySelector('.tdy');
 if(st&&!S.tdyIn){S.tdyIn=1;if(ok&&Motion.claim(st,'today')){an(st,[{opacity:.55,transform:'translateY(6px)'},{opacity:1,transform:'none'}],200);
  const bar=st.querySelector('.tdbar i');if(bar)an(bar,[{transform:'scaleX(0)'},{transform:bar.style.transform||'none'}],320);}}
 const dd=document.querySelector('.tdday');
 if(dd){const sel=dd.dataset.sel,sc=dd.querySelector('.tdstrip'),on=dd.querySelector('.tdc.on');
  if(sc&&on)sc.scrollLeft=Math.max(0,on.offsetLeft-(sc.clientWidth-on.offsetWidth)/2);
  const prev=S.rdShown;S.rdShown=sel;
  const b=dd.querySelector('.tdbody');
  if(ok&&b&&prev!==sel&&Motion.claim(b,'tday',400)){const dir=prev==null?0:(S.rdDir||(sel>prev?1:-1));an(b,[{opacity:.4,transform:`translateX(${dir*14}px)`},{opacity:1,transform:'none'}],200);}}
 else S.rdShown=null;
}catch(e){}}
