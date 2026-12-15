/* First-run setup for a friend running their own copy: welcome, Kalshi key, limits, one risk tick, sharing, go.
   Plain words, one question per screen. It never shows money figures and never logs the key: the key goes to the Mac
   itself (only when this page is open on the Mac) and the answer is just "connected" or a plain reason. No animated money. */
function fwSkippedGet(){try{return sessionStorage.getItem('fw_skipped')==='1';}catch(e){return false;}}
const FW={step:0,view:null,busy:false,lim:{},share:true,tick:false,keyOk:false,msg:'',done:null,skipped:fwSkippedGet()};
function fwLocal(){return typeof LOCAL!=='undefined'&&!!LOCAL;}
const FW_STEPS=['Welcome','Kalshi key','Limits','Risk','Sharing','Go'];
const FW_LIM=[['bank','Money I allow it to use','dollars','Most it can have in play at any time.'],
 ['cap','Most it can spend in a day','dollars','It stops buying for the day at this number.'],
 ['day_loss','Most it can lose in a day','dollars','It stops for the day if losses reach this.'],
 ['streak','Slow down after this many losses in a row','losses','It cuts its bet size after this many losing bets in a row.'],
 ['max_open','Most bets open at once','bets','It never holds more than this many at the same time.']];
function fwRoot(){let r=document.getElementById('fw');if(!r){r=document.createElement('div');r.id='fw';r.setAttribute('role','dialog');r.setAttribute('aria-modal','true');r.setAttribute('aria-labelledby','fwh');document.body.appendChild(r);document.body.classList.add('fw-open');document.addEventListener('keydown',fwKeys,true);}return r;}
function fwClose(){const r=document.getElementById('fw');if(r)r.remove();document.body.classList.remove('fw-open');document.removeEventListener('keydown',fwKeys,true);}
function fwLater(){FW.skipped=true;try{sessionStorage.setItem('fw_skipped','1');}catch(e){}fwClose();}
/* Escape closes the sheet (same as Not now); Tab stays inside it. */
function fwKeys(e){const r=document.getElementById('fw');if(!r)return;
 if(e.key==='Escape'){e.preventDefault();if(FW.step===5){fwClose();location.reload();}else fwLater();return;}
 if(e.key!=='Tab')return;const f=[...r.querySelectorAll('button,input,textarea,summary,[tabindex]:not([tabindex="-1"])')].filter(x=>!x.disabled&&x.offsetParent!==null);
 if(!f.length)return;const a=document.activeElement,i=f.indexOf(a);
 if(e.shiftKey&&(i<=0)){e.preventDefault();f[f.length-1].focus();}else if(!e.shiftKey&&(i===f.length-1||i<0)){e.preventDefault();f[0].focus();}}
function fwPick(inp){const f=inp.files&&inp.files[0];if(!f)return;
 if(f.size>20000){FW.msg='That file is too big to be a Kalshi key. Choose the key file Kalshi downloaded.';fwDrawKeepKey();return;}
 f.text().then(t=>{if(t.indexOf('BEGIN')<0||t.indexOf('PRIVATE KEY')<0){FW.msg="That file isn't a private key. Choose the file Kalshi downloaded when you made the key.";fwDrawKeepKey();return;}
  document.getElementById('fwpem').value=t;const kid=document.getElementById('fwid');FW.msg=(kid&&kid.value.trim())?'Key file read. Your Key ID is filled in, so tap Check and connect.':'Key file read. Now paste the Key ID and tap Check and connect.';fwDrawKeepKey();}).catch(()=>{FW.msg='That file could not be read. Paste the key below instead.';fwDrawKeepKey();});}
function fwDrawKeepKey(){const m=document.querySelector('#fw .fw-msg');if(m)m.textContent=FW.msg;}
function fwGo(n){FW.step=Math.max(0,Math.min(FW_STEPS.length-1,n));FW.msg='';fwDraw();}
function fwDraw(){const r=fwRoot(),v=FW.view||{},i=FW.step;let h='';
 const dots='<ol class="fw-dots" aria-label="Step '+(i+1)+' of '+FW_STEPS.length+': '+esc(FW_STEPS[i])+'">'+FW_STEPS.map((s,k)=>'<li class="'+(k<i?'done':k===i?'now':'')+'"'+(k===i?' aria-current="step"':'')+'><span class="fw-sr">'+esc(s)+'</span></li>').join('')+'</ol>';
 const say='<p class="fw-msg" role="status" aria-live="polite">'+esc(FW.msg)+'</p>';
 const back=i>0&&i<5?'<button class="fw-ghost" onclick="fwGo('+(i-1)+')">Back</button>':'';
 if(i===0)h='<h1 id="fwh">Let\'s get you set up</h1><p>This takes about 3 minutes. You will connect your own Kalshi account, pick how much this app may use, and then it can run by itself inside the limits you choose.</p><p class="fw-sub">Your key stays on this computer. Nothing about your money or your bets is ever shared.</p>'+(fwLocal()?'<button class="fw-main" onclick="fwStart(this)">Get started</button>':'<p class="fw-warn">For safety, setup can only be done on the computer that runs this app. Open this page on that computer to start.</p>')+say+'<button class="fw-ghost" onclick="fwLater()">Not now</button>';
 else if(i===1){const loc=fwLocal();
  h='<h1 id="fwh">Connect your Kalshi account</h1><p>On Kalshi, open your account settings, then API keys, and create a key. Kalshi shows you a Key ID and lets you download a private key file. Paste both here.</p>'+
  (loc?'<label for="fwid">Key ID</label><input id="fwid" autocomplete="off" autocapitalize="off" spellcheck="false" inputmode="text" placeholder="Paste the Key ID"><label for="fwfile">Private key file</label><input id="fwfile" type="file" accept=".pem,.key,.txt,text/plain" onchange="fwPick(this)"><p class="fw-sub">Choose the file Kalshi downloaded (usually in Downloads). Or paste the whole key below, from BEGIN to END.</p><label for="fwpem">Private key (pasted)</label><textarea id="fwpem" rows="6" autocomplete="off" autocapitalize="off" spellcheck="false" placeholder="-----BEGIN ... PRIVATE KEY-----"></textarea><p class="fw-sub">It is saved only on this computer, in a file only you can open. The key itself is never sent anywhere, not even to Kalshi: the app only uses it to sign its requests, and checking it now sends one signed request.</p><button class="fw-main" onclick="fwKey(this)">Check and connect</button>'
   :'<p class="fw-warn">For safety, the key can only be entered on the computer that runs this app. Open this page on that computer to continue.</p>')+
  (v.has_key?'<button class="fw-ghost" onclick="fwGo(2)">'+(FW.keyOk?'Continue':'I already connected a key. Continue')+'</button>':'')+say+back;}
 else if(i===2)h='<h1 id="fwh">How much may it use?</h1><p>These are your outer limits. The app never goes past them. The small starting numbers are filled in for you; change any you like.</p>'+
  FW_LIM.map(l=>{const rg=(v.ranges||{})[l[0]]||[0,0];return '<label for="fw_'+l[0]+'">'+esc(l[1])+'</label><div class="fw-in"><input id="fw_'+l[0]+'" type="number" inputmode="decimal" min="'+rg[0]+'" max="'+rg[1]+'" value="'+esc(FW.lim[l[0]]??(v.defaults||{})[l[0]]??'')+'" oninput="FW.lim[\''+l[0]+'\']=this.value"><span>'+l[2]+'</span></div><p class="fw-sub">'+esc(l[3])+' ('+rg[0]+' to '+rg[1]+')</p>';}).join('')+
  '<p class="fw-sub">For the first 2 weeks it also uses only a quarter of its normal bet size, however things go.</p><button class="fw-main" onclick="fwLimits()">Continue</button><button class="fw-ghost" onclick="fwDefaults()">Use the small starting numbers</button>'+say+back;
 else if(i===3)h='<h1 id="fwh">One thing to understand</h1><p>Full auto buys and sells for you without asking each time. You can switch it off any time.</p><label class="fw-tick"><input id="fwtick" type="checkbox" '+(FW.tick?'checked':'')+' onchange="FW.tick=this.checked;fwTickSync()"><span>'+esc(v.risk_text||'')+'</span></label><button id="fwtickgo" class="fw-main" onclick="fwGo(4)" '+(FW.tick?'':'disabled')+'>Continue</button><button class="fw-ghost" onclick="FW.tick=false;fwGo(4)">Set up without turning Full auto on</button>'+back;
 else if(i===4)h='<h1 id="fwh">Share anonymous results?</h1><p>You can share anonymous win and loss counts. Other copies of the app use them to leave out kinds of bets that keep losing; it never makes a bet bigger or adds one. No promise it helps you make money. It is on by default and you can turn it off with one tap.</p><div class="fw-row"><span id="fwsl">Share anonymous counts</span><button id="fwsw" class="fw-sw" role="switch" aria-labelledby="fwsl" aria-checked="'+(FW.share?'true':'false')+'" onclick="fwSwap()"><i></i></button></div>'+
  '<details><summary>Show me what would be sent</summary><p><b>Sent:</b></p><ul>'+(v.share_sends||[]).map(s=>'<li>'+esc(s)+'</li>').join('')+'</ul><p><b>Never sent:</b></p><ul>'+(v.share_never||[]).map(s=>'<li>'+esc(s)+'</li>').join('')+'</ul></details>'+
  '<button class="fw-main" onclick="fwFinish(this)">'+(FW.tick?'Finish and start Full auto':'Finish')+'</button>'+say+back;
 else{const d=FW.done||{};h=d.auto?'<h1 id="fwh">You are all set</h1><p>Full auto is ON, inside your limits. It starts at a quarter of its normal bet size for 2 weeks. You can change limits or switch it off in Settings at any time.</p>':'<h1 id="fwh">Saved</h1><p>'+esc(d.msg||'')+' You can turn Full auto on later in Settings.</p>';h+='<button class="fw-main" onclick="fwClose();location.reload()">Done</button>';}
 r.innerHTML='<div class="fw-card">'+dots+h+'</div>';const f=r.querySelector('h1');if(f){f.setAttribute('tabindex','-1');try{f.focus({preventScroll:true});}catch(e){}}}
function fwTickSync(){const b=document.getElementById('fwtickgo');if(b)b.disabled=!FW.tick;}
function fwSwap(){FW.share=!FW.share;const b=document.getElementById('fwsw');if(b)b.setAttribute('aria-checked',FW.share?'true':'false');}
function fwDefaults(){FW.lim={};fwGo(3);}
function fwLimits(){const v=FW.view||{},bad=[];
 for(const l of FW_LIM){const rg=(v.ranges||{})[l[0]]||[0,0];const raw=FW.lim[l[0]];if(raw===undefined||String(raw).trim()==='')continue;const x=Number(raw);
  if(!isFinite(x)||x<rg[0]||x>rg[1]){bad.push(l[1]+' must be a number from '+rg[0]+' to '+rg[1]+'.');}}
 if(bad.length){FW.msg=bad[0];fwDraw();return;}fwGo(3);}
async function fwStart(b){btnBusy(b,'One moment');try{const r=await api('/app/api/act',{a:'friend_start'});FW.view=r.friend||FW.view;if(r.ok)fwGo(1);else{FW.msg=r.msg||'';fwDraw();}}catch(e){FW.msg='Could not reach the app. Try again.';fwDraw();}}
function fwSay(t){FW.msg=t;const m=document.querySelector('#fw .fw-msg');if(m)m.textContent=t;}
async function fwKey(b){const id=document.getElementById('fwid').value,pem=document.getElementById('fwpem').value;btnBusy(b,'Checking with Kalshi');
 try{const r=await api('/app/api/act',{a:'friend_key_save',key_id:id,pem:pem});if(r.ok){FW.keyOk=true;document.getElementById('fwpem').value='';document.getElementById('fwid').value='';FW.view=Object.assign({},FW.view,{has_key:true});fwGo(2);return;}fwSay(r.msg||'That did not work.');}catch(e){fwSay('Could not reach the app. Try again.');}
 if(b&&b.isConnected&&b._old!=null){b.disabled=false;b.innerHTML=b._old;b._old=null;}}   // what he typed stays; only the message changes
async function fwFinish(b){btnBusy(b,'Saving');try{const r=await api('/app/api/act',{a:'friend_finish',limits:FW.lim,risk_ack:FW.tick===true,share:FW.share===true});
 if(r.ok){FW.done=r;FW.info=r.friend||FW.info;fwGo(5);}else if(r.fix_limits){FW.step=2;FW.msg=r.msg||'Check the limits.';fwDraw();}else{FW.msg=r.msg||'That did not work.';fwDraw();}}catch(e){FW.msg='Could not reach the app. Try again.';fwDraw();}}
async function fwBoot(){if(document.getElementById('fw'))return;let v;try{v=await api('/app/api/friend');}catch(e){return;}
 FW.info=v||null;fwShareSync();if(!v||v.show!==true||FW.skipped)return;FW.view=v;FW.share=true;FW.step=v.friend?1:0;fwDraw();}

/* Settings rows: the one-tap sharing switch, shown only once a friend's setup is finished. The choice gates the shared pool on the server.
   The rows sit in wrappers so they can fill in (or hide) when the friend answer arrives after Settings was drawn. */
function fwShareInner(){const i=FW.info;if(!i||i.friend!==true||i.done!==true)return '';
 return `<label class="srow"><div class="l"><b>Share anonymous results</b><small>Win and loss counts per kind of bet, public prices and scores, and a random install number. Never your key, your money, your bets or who you are.</small><small class="fwnote">${i.share?'Sharing is ON: only anonymous counts are sent.':'Sharing is OFF right now: nothing is sent until you switch this on.'}</small></div><input type="checkbox" switch class="tg" ${i.share?'checked':''} onchange="fwShareTap(this)"></label>`;}
function fwFinishRow(){const i=FW.info;if(!i||i.show!==true||!fwLocal())return '';
 return `<div class="srow"><div class="l"><b>Finish setup</b><small>You skipped the first-run setup. Open it again to connect Kalshi, choose your limits and start.</small></div><button class="btn" type="button" onclick="fwResume()">Finish setup</button></div>`;}
function fwResume(){FW.skipped=false;try{sessionStorage.removeItem('fw_skipped');}catch(e){}if(FW.info&&FW.info.show===true){FW.view=FW.info;FW.share=true;FW.step=FW.info.friend?1:0;}fwDraw();}
/* After something changes the friend's setup from elsewhere in Settings (Full auto started, which closes an unfinished setup), ask the Mac again so the Finish setup and sharing rows are not stale until a reload. Never throws. */
async function fwRefresh(){let v;try{v=await api('/app/api/friend');}catch(e){return;}if(v&&typeof v==='object'){FW.info=v;fwShareSync();}}
function fwShareRow(){return '<div id="fwsr" style="display:contents">'+fwShareInner()+fwFinishRow()+'</div>';}
function fwIsFriend(){return !!(FW.info&&FW.info.friend===true);}
/* The two engineering switches: the Mac's own pool switch is replaced by the friend's sharing row on a friend copy; the friend-setup kill switch is for friend copies only. */
function fwPoolWrap(h){return '<div id="fwpool" style="display:'+(fwIsFriend()?'none':'contents')+'">'+h+'</div>';}
function fwKillWrap(h){return '<div id="fwkill" style="display:'+(fwIsFriend()?'contents':'none')+'">'+h+'</div>';}
function fwShareSync(){const a=document.getElementById('fwsr');if(a)a.innerHTML=fwShareInner()+fwFinishRow();
 const p=document.getElementById('fwpool'),k=document.getElementById('fwkill');if(p)p.style.display=fwIsFriend()?'none':'contents';if(k)k.style.display=fwIsFriend()?'contents':'none';}
async function fwShareTap(el){const on=el.checked;try{const r=await api('/app/api/act',{a:'friend_share_set',on:on});if(r&&r.ok){FW.info.share=r.share===true;fwShareSync();}else{el.checked=!on;toast('Could not change sharing. Try again.');}}catch(e){el.checked=!on;toast('Could not change sharing. Try again.');}}
