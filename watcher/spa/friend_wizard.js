/* First-run setup for a friend running their own copy: welcome, Kalshi key, limits, one risk tick, sharing, go.
   Plain words, one question per screen. It never shows money figures and never logs the key: the key goes to the Mac
   itself (only when this page is open on the Mac) and the answer is just "connected" or a plain reason. No animated money. */
const FW={step:0,view:null,busy:false,lim:{},share:true,tick:false,keyOk:false,msg:'',done:null,skipped:false};
const FW_STEPS=['Welcome','Kalshi key','Limits','Risk','Sharing','Go'];
const FW_LIM=[['bank','Money I allow it to use','dollars','Most it can have in play at any time.'],
 ['cap','Most it can spend in a day','dollars','It stops buying for the day at this number.'],
 ['day_loss','Most it can lose in a day','dollars','It stops for the day if losses reach this.'],
 ['streak','Slow down after this many losses in a row','losses','It cuts its bet size after this many losing bets in a row.'],
 ['max_open','Most bets open at once','bets','It never holds more than this many at the same time.']];
function fwRoot(){let r=document.getElementById('fw');if(!r){r=document.createElement('div');r.id='fw';r.setAttribute('role','dialog');r.setAttribute('aria-modal','true');r.setAttribute('aria-labelledby','fwh');document.body.appendChild(r);document.body.classList.add('fw-open');}return r;}
function fwClose(){const r=document.getElementById('fw');if(r)r.remove();document.body.classList.remove('fw-open');}
function fwLater(){FW.skipped=true;fwClose();}
function fwGo(n){FW.step=Math.max(0,Math.min(FW_STEPS.length-1,n));FW.msg='';fwDraw();}
function fwDraw(){const r=fwRoot(),v=FW.view||{},i=FW.step;let h='';
 const dots='<ol class="fw-dots" aria-label="Step '+(i+1)+' of '+FW_STEPS.length+': '+esc(FW_STEPS[i])+'">'+FW_STEPS.map((s,k)=>'<li class="'+(k<i?'done':k===i?'now':'')+'"'+(k===i?' aria-current="step"':'')+'><span class="fw-sr">'+esc(s)+'</span></li>').join('')+'</ol>';
 const say='<p class="fw-msg" role="status" aria-live="polite">'+esc(FW.msg)+'</p>';
 const back=i>0&&i<5?'<button class="fw-ghost" onclick="fwGo('+(i-1)+')">Back</button>':'';
 if(i===0)h='<h1 id="fwh">Let\'s get you set up</h1><p>This takes about 3 minutes. You will connect your own Kalshi account, pick how much this app may use, and then it can run by itself inside the limits you choose.</p><p class="fw-sub">Your key stays on this computer. Nothing about your money or your bets is ever shared.</p><button class="fw-main" onclick="fwStart(this)">Get started</button><button class="fw-ghost" onclick="fwLater()">Not now</button>';
 else if(i===1){const loc=typeof LOCAL!=='undefined'&&LOCAL;
  h='<h1 id="fwh">Connect your Kalshi account</h1><p>On Kalshi, open your account settings, then API keys, and create a key. Kalshi shows you a Key ID and lets you download a private key file. Paste both here.</p>'+
  (loc?'<label for="fwid">Key ID</label><input id="fwid" autocomplete="off" autocapitalize="off" spellcheck="false" inputmode="text" placeholder="Paste the Key ID"><label for="fwpem">Private key (the whole file, from BEGIN to END)</label><textarea id="fwpem" rows="6" autocomplete="off" autocapitalize="off" spellcheck="false" placeholder="-----BEGIN ... PRIVATE KEY-----"></textarea><p class="fw-sub">It is saved only on this computer, in a file only you can open. It is never sent anywhere except Kalshi, to check it works.</p><button class="fw-main" onclick="fwKey(this)">Check and connect</button>'
   :'<p class="fw-warn">For safety, the key can only be entered on the computer that runs this app. Open this page on that computer to continue.</p>')+
  (v.has_key?'<button class="fw-ghost" onclick="fwGo(2)">'+(FW.keyOk?'Continue':'I already connected a key. Continue')+'</button>':'')+say+back;}
 else if(i===2)h='<h1 id="fwh">How much may it use?</h1><p>These are your outer limits. The app never goes past them. The small starting numbers are filled in for you; change any you like.</p>'+
  FW_LIM.map(l=>{const rg=(v.ranges||{})[l[0]]||[0,0];return '<label for="fw_'+l[0]+'">'+esc(l[1])+'</label><div class="fw-in"><input id="fw_'+l[0]+'" type="number" inputmode="decimal" min="'+rg[0]+'" max="'+rg[1]+'" value="'+esc(FW.lim[l[0]]??(v.defaults||{})[l[0]]??'')+'" oninput="FW.lim[\''+l[0]+'\']=this.value"><span>'+l[2]+'</span></div><p class="fw-sub">'+esc(l[3])+' ('+rg[0]+' to '+rg[1]+')</p>';}).join('')+
  '<p class="fw-sub">For the first 2 weeks it also uses only a quarter of its normal bet size, however things go.</p><button class="fw-main" onclick="fwLimits()">Continue</button><button class="fw-ghost" onclick="fwDefaults()">Use the small starting numbers</button>'+say+back;
 else if(i===3)h='<h1 id="fwh">One thing to understand</h1><p>Full auto buys and sells for you without asking each time. You can switch it off any time.</p><label class="fw-tick"><input id="fwtick" type="checkbox" '+(FW.tick?'checked':'')+' onchange="FW.tick=this.checked;fwTickSync()"><span>'+esc(v.risk_text||'')+'</span></label><button id="fwtickgo" class="fw-main" onclick="fwGo(4)" '+(FW.tick?'':'disabled')+'>Continue</button><button class="fw-ghost" onclick="FW.tick=false;fwGo(4)">Set up without turning Full auto on</button>'+back;
 else if(i===4)h='<h1 id="fwh">Help everyone get better odds</h1><p>You can share anonymous win and loss counts, so every copy of the app learns faster. It is on by default and you can turn it off with one tap.</p><div class="fw-row"><span id="fwsl">Share anonymous counts</span><button id="fwsw" class="fw-sw" role="switch" aria-labelledby="fwsl" aria-checked="'+(FW.share?'true':'false')+'" onclick="fwSwap()"><i></i></button></div>'+
  '<details><summary>Show me what would be sent</summary><p><b>Sent:</b></p><ul>'+(v.share_sends||[]).map(s=>'<li>'+esc(s)+'</li>').join('')+'</ul><p><b>Never sent:</b></p><ul>'+(v.share_never||[]).map(s=>'<li>'+esc(s)+'</li>').join('')+'</ul></details>'+
  '<button class="fw-main" onclick="fwFinish(this)">'+(FW.tick?'Finish and start Full auto':'Finish')+'</button>'+say+back;
 else{const d=FW.done||{};h=d.auto?'<h1 id="fwh">You are all set</h1><p>Full auto is ON, inside your limits. It starts at a quarter of its normal bet size for 2 weeks. You can change limits or switch it off in Settings at any time.</p>':'<h1 id="fwh">Saved</h1><p>'+esc(d.msg||'')+' You can turn Full auto on later in Settings.</p>';h+='<button class="fw-main" onclick="fwClose();location.reload()">Done</button>';}
 r.innerHTML='<div class="fw-card">'+dots+h+'</div>';const f=r.querySelector('h1');if(f){f.setAttribute('tabindex','-1');try{f.focus({preventScroll:true});}catch(e){}}}
function fwTickSync(){const b=document.getElementById('fwtickgo');if(b)b.disabled=!FW.tick;}
function fwSwap(){FW.share=!FW.share;const b=document.getElementById('fwsw');if(b)b.setAttribute('aria-checked',FW.share?'true':'false');}
function fwDefaults(){FW.lim={};fwGo(3);}
function fwLimits(){fwGo(3);}
async function fwStart(b){btnBusy(b,'One moment');try{const r=await api('/app/api/act',{a:'friend_start'});FW.view=r.friend||FW.view;if(r.ok)fwGo(1);else{FW.msg=r.msg||'';fwDraw();}}catch(e){FW.msg='Could not reach the app. Try again.';fwDraw();}}
async function fwKey(b){const id=document.getElementById('fwid').value,pem=document.getElementById('fwpem').value;btnBusy(b,'Checking with Kalshi');
 try{const r=await api('/app/api/act',{a:'friend_key_save',key_id:id,pem:pem});FW.msg=r.msg||'';if(r.ok){FW.keyOk=true;document.getElementById('fwpem').value='';document.getElementById('fwid').value='';FW.view=Object.assign({},FW.view,{has_key:true});fwGo(2);return;}}catch(e){FW.msg='Could not reach the app. Try again.';}fwDraw();}
async function fwFinish(b){btnBusy(b,'Saving');try{const r=await api('/app/api/act',{a:'friend_finish',limits:FW.lim,risk_ack:FW.tick===true,share:FW.share===true});
 if(r.ok){FW.done=r;FW.info=r.friend||FW.info;fwGo(5);}else{FW.msg=r.msg||'That did not work.';fwDraw();}}catch(e){FW.msg='Could not reach the app. Try again.';fwDraw();}}
async function fwBoot(){if(FW.skipped||document.getElementById('fw'))return;let v;try{v=await api('/app/api/friend');}catch(e){return;}
 FW.info=v||null;if(!v||v.show!==true)return;FW.view=v;FW.share=true;FW.step=v.friend?1:0;fwDraw();}

/* Settings row: the one-tap sharing switch, shown only once a friend's setup is finished. The choice gates the shared pool on the server. */
function fwShareRow(){const i=FW.info;if(!i||i.friend!==true||i.done!==true)return '';
 return `<label class="srow"><div class="l"><b>Share anonymous results</b><small>Win and loss counts per kind of bet, public prices and scores, and a random install number. Never your key, your money, your bets or who you are.</small></div><input type="checkbox" switch class="tg" ${i.share?'checked':''} onchange="fwShareTap(this)"></label>`;}
async function fwShareTap(el){const on=el.checked;try{const r=await api('/app/api/act',{a:'friend_share_set',on:on});if(r&&r.ok){FW.info.share=r.share===true;}else{el.checked=!on;}}catch(e){el.checked=!on;}}
