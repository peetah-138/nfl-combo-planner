/* Trade ticker (display only): the app's recent actions in plain English, newest first. Two places read the same
   answer from the Mac (GET /app/api/ticker, reads only): a thin strip under the header on Live and Games (the last few
   actions anywhere), and a short list on a game's page (that game only). A row says what happened to which pick
   ("Bought CHA to win", "Cut your combo", "Waiting sell filled on CHA to win") and how long ago. No dollar amounts and no
   balances appear in it, and nothing here can buy, sell or change anything. A row that is new since the last look slides in
   once (transform and opacity only); the first paint and a reduced-motion setting show it still. */
const TKR_KINDS={bought:'Bought',sold:'Sold',cut:'Cut',hedged:'Hedged',resting:'Filled',check:'Check'};
const TKR_EVERY_MS=20000;
S.tkr=S.tkr||{rows:[],seen:null,at:0,busy:false,g:{}};
function tkrRow(x,fresh){const k=TKR_KINDS[x.kind]?x.kind:'sold';
 return `<li class="tk tk-${k}${fresh?' tin':''}" data-id="${esc(x.id)}"><i class="tkd" aria-hidden="true"></i><span class="tkt">${esc(x.text)}</span><time class="tka" data-ts="${+x.ts||0}">${ago2(+x.ts||0)}</time></li>`;}
/* Which rows are new since the last paint of this list: none on the very first one, so opening a page never animates a pile. */
function tkrFresh(bag,rows){const had=bag.seen;bag.seen=new Set(rows.map(r=>r.id));return x=>!!had&&!had.has(x.id);}
function tkrStrip(){const el=document.getElementById('tkr');if(!el)return;
 const on=['live','games'].includes(S.view)&&S.tkr.rows.length>0&&!document.querySelector('#modal.on');
 if(!on){el.hidden=true;return;}
 const rows=S.tkr.rows.slice(0,8),f=tkrFresh(S.tkr,rows);
 el.innerHTML=`<div class="tkh">Latest</div><ol class="tkl" aria-label="Recent actions, newest first">${rows.map(x=>tkrRow(x,f(x))).join('')}</ol>`;el.hidden=false;}
async function tkrLoad(force){if(S.tkr.busy||document.hidden)return;if(!force&&Date.now()-S.tkr.at<TKR_EVERY_MS)return;S.tkr.busy=true;
 try{const r=await api('/app/api/ticker?n=12');if(r&&Array.isArray(r.rows)){const old=S.tkr.seen,rows=r.rows.slice(0,12);S.tkr.at=Date.now();S.tkr.rows=rows;
   const fresh=old?rows.filter(x=>!old.has(x.id)):[];tkrStrip();
   if(fresh.length){const lv=document.getElementById('repLive');if(lv)lv.textContent='New: '+fresh[0].text;}}}
 catch(e){}finally{S.tkr.busy=false;}}
function tkrTimes(){document.querySelectorAll('.tk .tka').forEach(e=>{const v=ago2(+e.dataset.ts||0);if(e.textContent!==v)e.textContent=v;});}
setInterval(()=>{if(document.hidden)return;if(['live','games'].includes(S.view))tkrLoad();else{const el=document.getElementById('tkr');if(el&&!el.hidden)el.hidden=true;}tkrTimes();},5000);
document.addEventListener('visibilitychange',()=>{if(!document.hidden)tkrLoad(true);});
/* One game's list, inside the game page. Drawn at once from what was last fetched for that game, then refreshed in place so the
   page's own redraw never loses the list or re-animates rows it already showed. */
function tkrGameHtml(t){const b=S.tkr.g[t];if(!b||!b.rows.length)return `<section class="gtkr" data-t="${esc(t)}" hidden aria-label="Recent actions on this game"></section>`;
 const rows=b.rows.slice(0,5);
 return `<section class="gtkr" data-t="${esc(t)}" aria-label="Recent actions on this game"><h2>Activity</h2><ol class="tkl v">${rows.map(x=>tkrRow(x,false)).join('')}</ol></section>`;}
async function tkrGameLoad(t){if(!t)return;const b=S.tkr.g[t]=S.tkr.g[t]||{rows:[],seen:null,busy:false,at:0};
 if(b.busy||Date.now()-b.at<8000){tkrGameFill(t);return;}b.busy=true;
 try{const r=await api('/app/api/ticker?n=8&t='+encodeURIComponent(t));if(r&&Array.isArray(r.rows)){b.rows=r.rows.slice(0,8);b.at=Date.now();}}catch(e){}finally{b.busy=false;}
 tkrGameFill(t);}
function tkrEsc(v){v=String(v);return typeof CSS!=="undefined"&&CSS.escape?CSS.escape(v):v.replace(/["\\'\]\[]/g,"\\$&");}
function tkrGameFill(t){const b=S.tkr.g[t];const el=document.querySelector(`#sheet .gtkr[data-t="${tkrEsc(t)}"]`);if(!el||!b)return;
 if(!b.rows.length){el.hidden=true;return;}
 const rows=b.rows.slice(0,5),f=tkrFresh(b,rows);el.hidden=false;
 el.innerHTML=`<h2>Activity</h2><ol class="tkl v" aria-label="Recent actions on this game, newest first">${rows.map(x=>tkrRow(x,f(x))).join('')}</ol>`;}
