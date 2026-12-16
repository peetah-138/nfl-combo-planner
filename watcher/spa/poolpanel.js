/* Settings > Pool setup panel (docs/POOL_RUNBOOK.md "From the phone"). Fixed steps only: it asks the Mac to run its own pool tools. The page never holds or shows
   a key or an invite's contents: only yes/no answers, the public key's presence, an install id the person is approving and the invite file's place on the Mac. */
function ppBox(){return document.querySelector('#ppbox');}
function ppRow(ok,t,sub){return `<div class="pprow"><span class="ppdot ${ok===true?'ok':ok===false?'no':'na'}" aria-hidden="true"></span><div class="l"><b>${esc(t)}</b>${sub?`<small>${esc(sub)}</small>`:''}</div></div>`;}
function ppPanel(){setTimeout(ppLoad,0);return `<div class="pp" id="ppbox"><div class="pph"><b>Pool setup</b><small>Loading...</small></div></div>`;}
async function ppCall(b){let r;try{r=await api('/app/api/act',b);}catch(e){toast('Couldn\'t reach the Mac. Try again.',4000,'bad');return null;}return r||null;}
async function ppLoad(){const el=ppBox();if(!el)return;const r=await ppCall({a:'pool_status'});if(!r){el.innerHTML='<div class="pph"><b>Pool setup</b><small>Couldn\'t reach the Mac. Pull to refresh and try again.</small></div>';return;}S.pp=r;ppDraw();}
function ppDraw(){const el=ppBox(),r=S.pp;if(!el||!r)return;
 const sw=`<label class="srow"><div class="l"><b>Allow Pool setup from my phone</b><small>${r.phone?'On. Your phone can do the steps below (up to 5 an hour).':'Off. Only this Mac can do the steps. This is the real lock: only the Mac itself can turn it on. '+(LOCAL?'':'To turn this on, open Settings on the Mac itself.')}</small></div><input type="checkbox" switch class="tg" id="ppsw" aria-label="Allow Pool setup from my phone" ${r.phone?'checked':''} ${(!LOCAL&&!r.phone)||r.off?'disabled':''} onchange="ppPhone(this)"></label>`;
 if(r.off||!r.can_act){el.innerHTML=`<div class="pph"><b>Pool setup</b><small>${esc(r.msg||'Pool setup is switched off.')}</small></div>${sw}`;return;}
 const steps=[ppRow(r.tools,'The planner\'s tools folder is on this Mac',r.tools?'':'Needs someone at the Air: put a copy of the project in the home folder (runbook, step 1).'),
  ppRow(r.gh,'GitHub is signed in on the Air',r.gh?'':'Needs someone at the Air: sign in to GitHub in Terminal (runbook, step 2). It can\'t be done from here.'),
  ppRow(r.key==='ok'&&r.public_key,'The signing key is made and recorded',r.key==='bad'?'Something unsafe is at the key\'s place. I won\'t touch it.':''),
  ppRow(r.github_pool,'The pool is a GitHub repository',r.github_pool?'':'Set up the shared pool first (the box above).'),
  ppRow(r.linked,'The nightly check knows where its tools are',''),
  ppRow(r.host,'This Mac is the nightly analysis host',r.host?'':'Only one computer should be the host (the nightly switch above).')].join('');
 const last=r.last?`<p class="ppm">Last step: ${esc(r.last.name)} (${esc(r.last.via)}), ${ppAgo(r.last.at)}.</p>`:'';
 el.innerHTML=`<div class="pph"><b>Pool setup</b><small>Do the shared-pool steps from here. It only runs fixed steps and never shows a key.</small></div>${sw}<div class="ppl">${steps}</div>
  <div class="ppa"><button class="btn acc" type="button" id="ppkey" onclick="ppMakeKey()" ${r.tools?'':'disabled'}>${r.key==='ok'&&r.public_key?'Check the key':'Make the signing key'}</button></div>
  <div class="ppa"><b>Approve a friend's install</b><small>${r.pending?r.pending+' waiting. ':'Nothing is waiting yet. '}Type the 16-letter id shown on your friend's screen, then check it again on the next screen.</small>
   <div class="pprowi"><input id="ppid" class="ppin" maxlength="16" autocapitalize="none" autocomplete="off" spellcheck="false" placeholder="16 letters and digits" aria-label="Install id"><button class="btn acc" type="button" onclick="ppAsk()">Approve...</button></div></div>
  <div class="ppa"><b>Make an invite for a friend</b><small>Pick a short name. The invite file stays on the Air; it is never shown here.</small>
   <div class="pprowi"><input id="ppname" class="ppin" maxlength="30" autocapitalize="none" autocomplete="off" spellcheck="false" placeholder="friend-name" aria-label="Friend name"><button class="btn acc" type="button" onclick="ppInvite()" ${r.invite_tool?'':'disabled'}>Make invite</button></div></div>
  <p class="ppm">${r.calls_left} of 5 steps left this hour.</p>${last}`;}
function ppAgo(t){const s=Math.max(0,Math.round(Date.now()/1000-t));return s<90?'just now':s<5400?Math.round(s/60)+' min ago':Math.round(s/3600)+' h ago';}
async function ppPhone(el){const on=el.checked;el.disabled=true;const r=await ppCall({a:'pool_phone_set',on});el.disabled=false;if(!r||r.ok===false){toast((r&&r.msg)||'Couldn\'t change it.',4000,'bad');el.checked=!on;return;}S.pp=r;toast(r.msg||'Saved');ppDraw();}
async function ppMakeKey(){const b=$('#ppkey');if(b)b.disabled=true;const r=await ppCall({a:'pool_make_key'});if(b)b.disabled=false;if(!r)return;
 modal(`<h3>${r.ok?'Signing key ready':'Not done'}</h3><p>${esc(r.msg||'')}</p>${r.ok&&r.public_key?`<p class="m" style="font-size:12.5px">Public key (safe to share):</p><div class="code">${esc(r.public_key)}</div>`:''}<div class="row" style="margin-top:12px"><button class="btn" onclick="closeModal();ppLoad()">Done</button></div>`);}
function ppAsk(){ppApproveAsk((($('#ppid')||{}).value||'').trim().toLowerCase());}
async function ppApproveAsk(id){const r=await ppCall({a:'pool_approve_ask',id});if(!r)return;if(!r.ok){toast(r.msg||'That id isn\'t valid.',4500,'bad');return;}
 modal(`<h3>Approve this install?</h3><p>Check this id is the one on your friend's screen. Approving lets his shared numbers count.</p><div class="code">${esc(r.id)}</div><div class="row" style="margin-top:12px"><button class="btn" onclick="closeModal()">Cancel</button><button class="btn acc" onclick="ppApproveGo('${esc(r.id)}','${esc(r.nonce)}')">Approve</button></div>`);}
async function ppApproveGo(id,nonce){closeModal();const r=await ppCall({a:'pool_approve',id,nonce});if(!r)return;toast(r.msg||'Done',4500,r.ok?'good':'bad');ppLoad();}
async function ppInvite(){const n=($('#ppname')||{}).value||'';if(!/^[A-Za-z0-9_-]{1,30}$/.test(n)){toast('Use a short name: letters, numbers, - or _ (up to 30).',4500,'bad');return;}
 const r=await ppCall({a:'pool_invite',name:n});if(!r)return;
 modal(`<h3>${r.ok?'Invite made':'Not done'}</h3><p>${esc(r.msg||'')}</p>${r.ok?'<p>Next step needs someone at the Air: move that file to your friend (AirDrop or a message). This page never shows what is inside it.</p>':''}${r.need_person&&!r.ok?'<p><b>This one needs someone at the Air.</b></p>':''}<div class="row" style="margin-top:12px"><button class="btn" onclick="closeModal();ppLoad()">Done</button></div>`);}
