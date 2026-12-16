// ---------------- team logos (display only; nothing here touches money, selling or buying)
/* A team's logo where the app used to draw only a coloured first-word mark: Live leg rows, Games cards, the game page head and the
   share card. The address is ESPN's own (the scoreboard the Mac already reads sends it; the server passes it on as sc.logo /
   sc.opp_logo / board team .logo), shown straight from ESPN's image host: no new request from the Mac, nothing bundled. Logos are the
   teams' trademarks, shown via ESPN's URLs only.
   Rules: (1) the box is fixed-size and always there, so a logo arriving, failing or being absent never moves anything; (2) the mark
   (shcMark: first word on a colour picked from the name, same name same colour) is underneath and IS the fallback: a bad address,
   an unreachable host, being offline, or the kill switch below leaves exactly the old mark; (3) the large (500px) image is scaled
   down, so it is sharp on a 3x screen; width and height are set and loading is lazy; (4) a small bounded memory of what worked
   or failed (localStorage cw_logos_v1, at most LG_MAX addresses, failures forgotten after 6 h, successes after 7 d) means a known
   good logo shows at once and a known bad one never even asks again; (5) the share card loads its own copy with CORS; a logo the
   host will not share with the canvas (or one that would taint it) is dropped and that leg keeps its mark. */
var LOGOS_ON=true;   // kill switch (plain constant: display only, no setting): false = every mark is the old coloured one. Also: localStorage cw_logos=off, or ?logos=off in the address.
var LG_MAX=120,LG_OK_MS=7*864e5,LG_BAD_MS=6*36e5,LG_RE=/^https:\/\/a\d?\.espncdn\.com\/[A-Za-z0-9_\/.-]{1,200}\.(?:png|webp|svg)$/;
var Logo=(function(){
 let m=null,t=0;const imgs=new Map();
 function mem(){if(m)return m;m={};try{const j=JSON.parse(localStorage.getItem('cw_logos_v1')||'{}');if(j&&typeof j==='object')Object.keys(j).slice(0,LG_MAX).forEach(k=>{const e=j[k];if(LG_RE.test(k)&&Array.isArray(e)&&(e[0]===1||e[0]===-1)&&+e[1]>0)m[k]=[e[0],+e[1]];});}catch(e){}return m;}
 function save(){clearTimeout(t);t=setTimeout(()=>{try{const ks=Object.keys(mem()).sort((a,b)=>m[b][1]-m[a][1]).slice(0,LG_MAX),o={};ks.forEach(k=>o[k]=m[k]);m=o;localStorage.setItem('cw_logos_v1',JSON.stringify(o));}catch(e){}},600);}
 function url(u){return typeof u==='string'&&LG_RE.test(u)?u:'';}
 function off(){try{return !LOGOS_ON||localStorage.getItem('cw_logos')==='off'||/[?&]logos=off\b/.test(location.search);}catch(e){return !LOGOS_ON;}}
 function state(u){const e=mem()[u];if(!e)return 0;const a=Date.now()-e[1];return e[0]===1?(a<LG_OK_MS?1:0):(a<LG_BAD_MS?-1:0);}
 function note(u,ok){if(!u)return;if(!ok&&navigator.onLine===false)return;   // offline is not the logo's fault
  mem()[u]=[ok?1:-1,Date.now()];if(Object.keys(m).length>LG_MAX+20){const ks=Object.keys(m).sort((a,b)=>m[a][1]-m[b][1]);ks.slice(0,ks.length-LG_MAX).forEach(k=>delete m[k]);}save();}
 /* the box: the old mark underneath, the logo (if the address is good, we are online and it has not failed before) on top */
 function html(u,name,px,cls){if(u===null)return '';const k=typeof shcMark==='function'?shcMark(name):{txt:'?',col:'#5b66b5'},a=url(u),st=a?state(a):0,px2=px||20;
  const img=a&&!off()&&st>=0&&navigator.onLine!==false?`<img src="${esc(a)}" alt="" width="${px2}" height="${px2}" loading="lazy" decoding="async" referrerpolicy="no-referrer" draggable="false" onload="Logo.ok(this)" onerror="Logo.bad(this)">`:'';
  return `<span class="tlg${img&&st===1?' ok':''}${cls?' '+cls:''}" aria-hidden="true" style="--lg:${px2}px;--lc:${k.col}"><span class="tx">${esc(k.txt)}</span>${img}</span>`;}
 function ok(el){try{note(el.getAttribute('src'),true);const p=el.parentNode;if(p)p.classList.add('ok');}catch(e){}}
 function bad(el){try{note(el.getAttribute('src'),false);const p=el.parentNode;if(p)p.classList.remove('ok');el.remove();}catch(e){}}
 /* a decoded copy for the share card canvas: CORS-anonymous so the canvas is not tainted; null (the mark stays) on any failure or after 2.5 s */
 function fetchImg(u,ms){u=url(u);if(!u||off()||navigator.onLine===false||state(u)<0)return Promise.resolve(null);
  if(imgs.has(u)){const v=imgs.get(u);imgs.delete(u);imgs.set(u,v);return Promise.resolve(v);}
  return new Promise(res=>{let done=false;const im=new Image(),fin=v=>{if(done)return;done=true;clearTimeout(tm);if(v){imgs.set(u,v);if(imgs.size>24)imgs.delete(imgs.keys().next().value);}res(v);};
   const tm=setTimeout(()=>fin(null),ms||2500);im.crossOrigin='anonymous';im.referrerPolicy='no-referrer';im.onload=()=>fin(im.naturalWidth>0?im:null);im.onerror=()=>fin(null);try{im.src=u;}catch(e){fin(null);}});}
 /* the logo address for one leg ('' when ESPN sent none: the box then shows the mark), or null for a total (no side, so no box at all) */
 function ofLeg(l){try{if(!l||l.kind==='total'||/^(over|under)\b/i.test(String((l.plain||l.label||l.name)||'')))return null;return url(l.sc&&l.sc.logo);}catch(e){return null;}}
 return {html,ok,bad,url,state,note,fetchImg,ofLeg,off,_mem:mem,_reset(){m=null;imgs.clear();}};})();
