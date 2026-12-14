/* Full auto (issue #7): the real master switch, OFF until Pete turns it on. This card shows on/off, today's spend, the
   confidence level and what is blocking it, in plain words. The switch itself lives in the Mac's own file (never a
   setting), and turning it on asks for the paper gate to have passed or an explicit "override the paper gate". */
function faCard(v,full){if(!v)return '';const on=!!v.on,m=x=>'$'+(+x||0).toFixed(2).replace(/\.00$/,'');
 if(v.ok===false)return `<div class="card fa"><h3>Full auto <span>off</span></h3><div class="m">${esc((v.blockers||[])[0]||'Not available.')}</div></div>`;
 const br=v.brake,ca=v.caution||{level:0},b=(v.blockers||[]).filter(x=>!(br&&x.indexOf('Paused itself')===0));
 const state=on?(b.length?'<span class="tag">Waiting</span>':'<span class="tag good">Running</span>'):'<span class="tag">Off</span>';
 const say=on?(b.length?'It is on, but not buying right now:':'It is on. Each minute it approves and adds the bets Smart Buy picks, inside your limits.'):'Off. Nothing is approved or bought on its own until you turn it on.';
 const gate=v.gate_ready?'Its practice run (pretend bets, no real money) has passed.':'Its practice run (pretend bets, no real money) has not passed yet.';
 return `<div class="card fa" id="fa"><h3>Full auto <span>${state}</span></h3>
  <div class="m" style="font-size:12.5px;margin-bottom:8px">${esc(say)}</div>
  ${on&&b.length?`<ul class="fab">${b.map(x=>`<li>${esc(x)}</li>`).join('')}</ul>`:''}
  <div class="mini">Spent today<b>${m(v.spent_shown!=null?v.spent_shown:v.spent)} <span class="m" style="font-weight:500">of ${m(v.cap)}</span></b></div>
  ${on&&v.hedge_reserve_pct?`<div class="m" style="font-size:12.5px;margin:2px 0 6px">${v.hedge_reserve_pct}% of the daily cap (${m(v.hedge_reserve)}) is kept back from new bets so a hedge always has room.</div>`:''}
  ${on&&v.spend_line?`<div class="m" style="font-size:12.5px;margin:2px 0 6px">${esc(v.spend_line)}</div>`:''}
  <div class="mini">Bets open<b>${v.open} <span class="m" style="font-weight:500">of ${v.max_open} allowed${v.max_open_set!=null&&v.max_open_set!==v.max_open?` (you set ${v.max_open_set}; Autopilot moved it)`:''}</span></b></div>
  <div class="mini">Confidence<b class="${ca.level?'down':''}">${ca.level?'Cautious ('+ca.pct+'%)':'Normal'} <span class="m" style="font-weight:500">${ca.level?'':'('+v.streak+' lost, goes cautious after '+v.streak_limit+' in a row)'}</span></b></div>
  ${ca.level?`<div class="m" style="font-size:12.5px;margin:2px 0 6px">Cautious: ${esc(ca.why||'')} Bets and the daily cap are cut to ${ca.pct}% of normal${ca.bar_extra?' and combos must clear the bar by '+ca.bar_extra+' more point'+(ca.bar_extra===1?'':'s'):''}. Back up a step after ${ca.wins_need} winning bets in a row (${ca.wins} so far)${ca.calm_days_left!=null?' or in about '+ca.calm_days_left+' calm days':''}. It never turns itself off.</div>`:''}
  ${br?`<div class="sbw sbx"><i>⚠️</i><span style="flex:1">Paused itself: ${esc(br.why)}</span></div>`:''}
  <div class="mini">Down today<b>${m(Math.max(0,-v.loss_today))} <span class="m" style="font-weight:500">pauses at ${m(v.day_loss)}</span></b></div>${v.split_today?'<div class="m" style="font-size:12px;margin:0 0 4px">Includes the extra bet\'s split loss, so this can read worse than the bets listed below.</div>':''}
  ${on&&!br&&v.loss_room!=null&&v.loss_room<(v.loss_room_min||2)?`<div class="m" style="font-size:12.5px;margin:2px 0 6px">Taking a breather: under ${m(v.loss_room_min||2)} of today's loss room is left, so it adds no new bets until one settles or tomorrow starts.</div>`:''}
  <div class="mini">Bankroll free<b>${m(v.free)} <span class="m" style="font-weight:500">of ${m(v.bank)}</span></b></div>
  ${faHealth(v)}
  ${faRecorder(v)}
  ${faLessons(v,on,full)}
  <div class="m" style="font-size:12px;margin-top:6px">${esc(gate)}${on&&v.gate==='overridden'?' You turned it on by overriding the gate.':''} It buys with the same checks as Smart Buy, respects Pause, and exits use smart sell and the loss cut.</div>
  ${full?`<div class="fal"><label>Daily cap<input class="txt" type="text" inputmode="decimal" id="fa_cap" value="${v.limits.cap}"></label><label>Open bets<input class="txt" type="text" inputmode="numeric" id="fa_max_open" value="${v.limits.max_open}"></label><label>Go cautious after losses in a row<input class="txt" type="text" inputmode="numeric" id="fa_streak" value="${v.limits.streak}"></label><label>Daily loss limit<input class="txt" type="text" inputmode="decimal" id="fa_day_loss" value="${v.limits.day_loss}"></label></div>
  <div class="fabtns"><button class="btn ${on?'':'acc'}" onclick="faSet(this,${on?'false':'true'})">${on?'Turn off':'Turn on'}</button><button class="btn" onclick="faSet(this,${on?'true':'false'},{limits:1})">Save limits</button>${(br||ca.level)?`<button class="btn" onclick="faSet(this,${on},{reset:1})">${ca.level?'Back to normal now':'Reset the pause'}</button>`:''}</div>`:`<div class="fabtns"><button class="btn ghost" onclick="go('settings')">Change in Settings</button></div>`}</div>`;}
/* (#144) "Autopilot" (the Lessons switch): while full auto is on, it may take one small step, once enough new settled bets have come in, from the paper records that passed their bar.
   Every step is listed here in plain words, with its reason; the switch is its own tap. */
function faLessons(v,on,full){const L=v.lessons;if(!L)return '';
 const nt=L.log_notes||[],lines=(L.log||[]).map((x,i)=>`<li>${esc(x)}${nt[i]?`<br><span class="m fanote">${esc(nt[i])}</span>`:''}</li>`).join(''),
  learned=(L.learned||[]).map(x=>`<li>${esc(x.name)}: ${esc(x.text)}</li>`).join(''),
  fz=new Set(L.frozen||[]),
  recs=(L.recs||[]).map(x=>`<li>${esc(x.name)}: ${esc(x.state)}${x.n!=null?` (${x.n} bets, needs ${x.min})`:''}${x.note?' - '+esc(x.note):''}${full?` <button class="btn ghost" style="min-height:44px;min-width:44px" aria-label="${fz.has(x.rec)?'Resume':'Pause'} ${esc(x.name)}" data-rec="${esc(x.rec)}" data-on="${fz.has(x.rec)?'false':'true'}" onclick="faFreeze(this,this.dataset.rec,this.dataset.on==='true')">${fz.has(x.rec)?'Resume':'Pause'} this</button>`:''}</li>`).join('');
 return `<div class="m" style="font-size:12px;margin-top:8px"><b>Autopilot</b> <span class="tag ${L.switch&&on?'good':''}">${!L.switch?'Off':on?'On':'Waits for full auto'}</span><br>When enough new settled bets back it up, it may nudge one setting a small step, always inside your limits.
  <details class="m fafmore" style="font-size:12px;margin-top:4px"><summary data-hsw="0" style="min-height:44px;display:flex;align-items:center;cursor:pointer">More about Autopilot</summary>While full auto is on, a record with enough bets that clearly passes its bar may move one small step once enough new settled bets have come in, inside fixed limits. Your daily cap, loss limit and bankroll never change, and bets can grow up to 150% of their normal size, never past your limits. After a losing streak it gets more careful on its own, then eases back. A looser step that does worse the next week is undone. Smart sell's own numbers also adjust weekly, even with full auto off, and are never undone for you. You can take any change back with Undo last change, pause a setting, or turn full auto off with the switch.</details></div>
  ${L.err?`<div class="sbw sbx"><i>⚠️</i><span style="flex:1">${esc(L.err)}</span></div>`:''}
  ${L.week?`<div class="m fawk" style="font-size:12.5px;margin:6px 0">${(L.week_quiet!=null?L.week_quiet:/made no changes/i.test(L.week))?esc(L.week):`<b>${esc(L.week)}</b>`}</div>`:''}
  ${faStatus(L.status)}
  ${faLearnedNote(L)}
  ${faLearnedWeek(L,on)}
  ${lines?`<ul class="fab">${lines}</ul>`:'<div class="m" style="font-size:12px">Nothing learned yet.</div>'}
  ${learned?`<div class="m" style="font-size:12px">In use now:</div><ul class="fab">${learned}</ul>`:''}
  ${recs?`<details class="m" style="font-size:12px"><summary>What each record says</summary><ul class="fab">${recs}</ul></details>`:''}
  ${L.cautious?`<div class="m" style="font-size:12px">The brake is cautious, so nothing loosens right now.</div>`:''}
  ${(L.holds||[]).length?`<div class="m" style="font-size:12px">Held after your undo: ${(L.holds).map(h=>esc(h.name)).join(', ')}.</div>`:''}
  ${(()=>{const x=[L.chal&&L.chal.line?`<div class="m fachal" style="font-size:12px">${esc(L.chal.line)}</div>`:'',L.timing&&L.timing.text?`<div class="m" style="font-size:12px">${esc(L.timing.text)}</div>`:'',L.clv&&L.clv.text?`<div class="m" style="font-size:12px">${esc(L.clv.text)}${(L.clv.lines||[]).map(y=>`<br>${esc(y)}`).join('')}</div>`:''].filter(Boolean).join('');return x?`<details class="m fafmore" style="font-size:12px;margin:6px 0"><summary data-hsw="0" style="min-height:44px;display:flex;align-items:center;cursor:pointer"><b>More detail</b></summary>${x}</details>`:'';})()}
  ${faDrift(L.drift,full)}
  ${faScore(L.scorecard)}
  ${full&&L.undo?`<div class="fabtns"><button class="btn" onclick="faUndo(this)">Undo last change</button> <span class="m" style="font-size:12px">${esc(L.undo)}</span></div>`:''}
  ${full?`<div class="fabtns"><button class="btn" onclick="faLessonsSet(this,${L.switch?'false':'true'})">${L.switch?'Turn Autopilot off':'Turn Autopilot on'}</button></div>`:''}
  ${faSwitches(L.switches,full)}`;}
/* Learning safety switches: protective checks that used to need a file edit. Plain words, state and one tap each; the server checks the key again. */
function faSwitches(sw,full){if(!Array.isArray(sw)||!sw.length)return '';
 const rows=sw.map(x=>`<li class="faswrow" style="display:flex;gap:8px;align-items:center;justify-content:space-between;overflow-wrap:anywhere"><span><b>${esc(x.name)}</b> <span class="tag ${x.on?'good':''}">${x.on?'On':'Off'}</span><br><span class="m" style="font-size:12px">${esc(x.text)}</span></span>${full?`<button class="btn ghost" type="button" style="min-height:44px;min-width:44px" aria-label="${x.on?'Turn off':'Turn on'} ${esc(x.name)}" data-key="${esc(x.key)}" data-on="${x.on?'false':'true'}" onclick="faSwitchSet(this,this.dataset.key,this.dataset.on==='true')">${x.on?'Turn off':'Turn on'}</button>`:''}</li>`).join('');
 return `<details class="m faswitches" style="font-size:12px;margin-top:8px"><summary data-hsw="0" style="min-height:44px;display:flex;align-items:center;cursor:pointer"><b>Learning safety switches</b></summary><div class="m" style="font-size:12px">On is the normal setting. Turning one off removes that extra check; turning it on puts it back. Your bankroll, daily cap, loss limit and Pause never change.</div><ul class="fab">${rows}</ul></details>`;}
function faSwitchSet(b,key,on){if(!on&&!confirm(key==='edge_decay'?'Turn this off? Turning it off makes full auto less cautious: it will be allowed to stay looser after its results get worse, until the normal weekly check says otherwise. Your bankroll, daily cap, loss limit and Pause do not change. You can turn it back on any time.':'Turn this check off? Turning it off makes full auto less cautious: it will skip this extra safety check until you turn it back on. Your bankroll, daily cap, loss limit and Pause do not change.'))return;
 hap('light');btnBusy(b);return api('/app/api/act',{a:'full_auto_switch',key:key,on:on}).then(r=>{toast(r.msg,5000);btnState(b,!!r.ok);setTimeout(()=>load(S.view),600)}).catch(()=>btnState(b,false));}
/* (#187) "What full auto is doing": every autopilot setting in one plain state (moving, waiting for data, held, frozen, steady, off or unknown),
   Let it ride per league and the loss-cut hold-back's progress. Read-only: built by the engine (ap_status_view), nothing here changes anything. */
const FA_ST={moving:'Moving',waiting:'Waiting for data',held:'Held',frozen:'Frozen',steady:'Steady',off:'Off',unknown:'Unknown'};
function faStatus(T){if(!T)return '';const st=k=>FA_ST[k]||'Unknown',onw=k=>k==='moving'?'On':st(k),   // the loss-cut hold-back is either on in a league or not: "On", not "Moving"
 li=(r,w)=>`<li style="overflow-wrap:anywhere"><span class="tag fast ${esc(r.state)}">${esc((w||st)(r.state))}</span> <b>${esc(r.name||r.league||'')}</b><br><span class="m">${esc(r.text||'')}</span></li>`,
 rows=T.rows||[],act=rows.filter(r=>['moving','held','frozen','unknown'].includes(r.state)),rest=rows.filter(r=>!['moving','held','frozen','unknown'].includes(r.state)),
 R=T.ride||{},C=T.losscut||{},G=T.lossguards||{},H=T.hedge||{};
 return `<div class="m fastat" style="font-size:12.5px;margin:8px 0"><b>What full auto is doing</b>
  <div class="m" style="font-size:12.5px;margin-top:4px;overflow-wrap:anywhere">${esc(T.headline||'Unknown: I could not read this just now.')}</div>
  ${T.brake?`<div class="m" style="font-size:12px;overflow-wrap:anywhere">${esc(T.brake)}</div>`:''}
  ${(T.gradskip&&T.gradskip.n>0&&T.gradskip.text)?`<div class="m" id="fa_gradskip" style="font-size:12px;overflow-wrap:anywhere">${esc(T.gradskip.text)}</div>`:''}
  ${act.length?`<ul class="fab fastl">${act.map(r=>li(r)).join('')}</ul>`:''}
  ${rest.length?`<details class="m" style="font-size:12px"><summary data-hsw="0" style="min-height:44px;display:flex;align-items:center;cursor:pointer">Waiting or steady (${rest.length})</summary><ul class="fab fastl">${rest.map(r=>li(r)).join('')}</ul></details>`:''}
  <details class="m fastmore" style="font-size:12px;margin-top:4px"><summary data-hsw="0" style="min-height:44px;display:flex;align-items:center;cursor:pointer"><b>More detail</b></summary>
  <div class="m" style="font-size:12px;margin-top:6px"><span class="tag fast ${esc(R.state||'unknown')}">${esc(st(R.state))}</span> <b>Let it ride</b><br><span class="m" style="overflow-wrap:anywhere">${esc(R.text||'')}</span></div>
  <div class="m" style="font-size:12px;margin-top:6px"><span class="tag fast ${esc(C.state||'unknown')}">${esc(onw(C.state))}</span> <b>Loss-cut hold-back</b> <span class="m">(needs ${esc(String(C.need==null?20:C.need))} games per league where it would have held a cut back)</span><br><span class="m" style="overflow-wrap:anywhere">${esc(C.text||'')}</span>
   ${(C.leagues||[]).length?`<ul class="fab fastl">${C.leagues.map(r=>li(r,onw)).join('')}</ul>`:''}</div>
  ${G.text?`<div class="m" style="font-size:12px;margin-top:6px"><span class="tag fast ${esc(G.state||'unknown')}">${esc(st(G.state))}</span> <b>Loss guards</b><br><span class="m" style="overflow-wrap:anywhere">${esc(G.text)}</span>${G.early?`<br><span class="m" style="overflow-wrap:anywhere">${esc(G.early)}</span>`:''}
   ${(G.leagues||[]).length?`<ul class="fab fastl">${G.leagues.map(r=>li(r)).join('')}</ul>`:''}</div>`:''}
  ${H.text?`<div class="m" style="font-size:12px;margin-top:6px"><span class="tag fast ${esc(H.state||'unknown')}">${esc(st(H.state))}</span> <b>Hedge check</b><br><span class="m" style="overflow-wrap:anywhere">${esc(H.text)}</span></div>`:''}</details></div>`;}
/* (#758) "What it learned this week": one plain line per setting (its value now, the last change with the dollars behind it, or
   "no change yet: X of Y bets needed") and how careful the brake is. Display only: the lines come built from the engine (fal_progress). */
/* "What I learned this week": one plain line per autopilot or Smart Sell step of the last 7 days (what changed, from and to, why, what the
   bets it changed did since), what waits for its turn, or a calm "no changes" line. Display only; the lines come built from the engine. */
function faLearnedNote(L){const W=L.learned_week;if(!W)return '';
 const li=(W.lines||[]).map(x=>`<li style="overflow-wrap:anywhere">${esc(x)}</li>`).join(''),nx=(W.next||[]).map(x=>`<li style="overflow-wrap:anywhere">${esc(x)}</li>`).join('');
 return `<div class="m falnote" style="font-size:12.5px;margin:8px 0"><b>What I learned this week</b>
  ${li?`<ul class="fab">${li}</ul>`:`<div class="m" style="font-size:12.5px;overflow-wrap:anywhere">${esc(W.idle||'No changes this week.')}</div>`}
  ${nx?`<div class="m" style="font-size:12px;margin-top:4px">Testing next:</div><ul class="fab">${nx}</ul>`:''}</div>`;}
function faLearnedWeek(L,on){const P=L.progress;if(!P)return '';
 const rows=(P.rows||[]).map(r=>`<li style="overflow-wrap:anywhere">${esc(r.text)}</li>`).join(''),
  ca=P.caution||{};
 return `<details class="m falw" style="font-size:12px;margin:6px 0"><summary data-hsw="0" style="min-height:44px;display:flex;align-items:center;cursor:pointer"><b>What it learned this week</b></summary>
  ${rows?`<ul class="fab">${rows}</ul>`:'<div class="m" style="font-size:12px">Nothing to report yet.</div>'}
  <div class="m" style="font-size:12px;overflow-wrap:anywhere">${esc(ca.text||'')}${P.brake?` ${esc(P.brake)}`:''}</div></details>`;}
/* Learner scorecard: did each autopilot step make money? Before/after dollars after fees, read-only; a clue, never proof. */
function faScore(C){if(!C)return '';const its=C.items||[];
 return `<details class="m fascore" style="font-size:12px;margin-top:8px"><summary><b>Did its steps make money?</b></summary>
  ${C.err?`<div class="sbw sbx"><i>⚠️</i><span style="flex:1">${esc(C.err)}</span></div>`:`<div class="m" style="font-size:12px;margin:4px 0">${esc(C.summary||'')}</div>
  <ul class="fab">${its.map(x=>`<li>${esc(x.text)}<br><span class="m">${esc(x.line)}</span></li>`).join('')}</ul>`}</details>`;}
/* (#145) "Drift since start": every setting autopilot has moved, start -> now in one plain line, with a Back to start tap per setting
   and Reset all. A tap opens a confirm sheet (never confirm()); the server decides again and says why in words when it holds one back. */
const FA_DG=[['spend','How much it bets'],['picky','How picky it is'],['sell','How smart sell sells']];
function faDrift(D,full){if(!D)return '';S.faDrift=D;
 const its=D.items||[],ck=its.length?'':'<div class="m" style="font-size:12px">Everything is where you started it.</div>';
 const grp=FA_DG.map(([g,t])=>{const xs=its.map((x,i)=>[x,i]).filter(([x])=>x.group===g);if(!xs.length)return '';
  return `<div class="m" style="font-size:12px;margin-top:8px"><b>${esc(t)}</b></div><ul class="fab fadr">${xs.map(([x,i])=>`<li><span>${esc(x.line)}${x.frozen?' (paused by you)':''}${x.note?`<br><span class="m">${esc(x.note)}</span>`:''}${full&&x.why_not&&!x.reset_ok?`<br><span class="m fadw">${esc(x.why_not)}</span>`:''}</span>${full&&x.resettable!==false?`<button class="btn ghost" type="button" aria-label="Back to start: ${esc(x.name)}" onclick="faResetAsk(${i})">Back to start</button>`:''}</li>`).join('')}</ul>`;}).join('');
 return `<div class="m fadrift" style="font-size:12px;margin-top:8px"><div class="fadh"><b>Drift since start</b>${its.length?` &nbsp;(${its.length})`:''}</div>
  ${D.err?`<div class="sbw sbx"><i>⚠️</i><span style="flex:1">${esc(D.err)}</span></div>`:ck+grp}
  ${D.cautious&&its.length&&!D.err?'<div class="m" style="font-size:12px">The brake is being careful, so a reset that would loosen something waits.</div>':''}
  ${full&&D.can_reset?`<div class="fabtns"><button class="btn" type="button" onclick="faResetAsk(-1)">Reset all</button></div>`:''}</div>`;}
function faResetAsk(i){const D=S.faDrift||{};const its=D.items||[],one=i>=0?its[i]:null;if(i>=0&&!one)return;
 const all=its.filter(x=>x.reset_ok&&!x.frozen),body=one?`<p style="font-size:14px;line-height:1.45">${esc(one.name)} goes from ${esc(one.cur_text)} back to ${esc(one.start_text)}, where you started it.${one.frozen&&one.reset_ok?' You paused it, and your tap puts it back anyway.':''}${one.reset_ok?'':' '+esc(one.why_not||'')}</p>`:
  `<p style="font-size:14px;line-height:1.45">${all.length} setting${all.length===1?'':'s'} go back to where you started:</p><ul class="fab">${all.map(x=>`<li>${esc(x.name)}: ${esc(x.cur_text)} to ${esc(x.start_text)}</li>`).join('')}</ul>${its.length>all.length?'<p class="m" style="font-size:12.5px">Paused settings and ones that would loosen while the brake is careful stay as they are.</p>':''}`;
 S.faResetKey=one?one.key:'all';
 modal(`<h3>${one?'Put this back to start?':'Put everything back to start?'}</h3>${body}<p class="m" style="font-size:12.5px;line-height:1.4">They stay there for 2 weeks. Your bankroll, daily cap, loss limit and Pause never change.</p><p id="faResetErr" class="m" role="alert" style="font-size:12.5px;line-height:1.4;color:var(--no,inherit)"></p>
  <button class="btn" type="button" style="width:100%;min-height:44px;justify-content:center" onclick="faResetDo(this)"${(one&&!one.reset_ok)||(!one&&!all.length)?' disabled':''}>${one?'Back to start':'Reset all'}</button>
  <button class="btn ghost" type="button" style="width:100%;min-height:44px;justify-content:center;margin-top:8px" onclick="closeModal()">Cancel</button>`);}
function faResetDo(b){const key=S.faResetKey;if(!key)return;hap('light');btnBusy(b);
 return api('/app/api/act',{a:'autopilot_reset',key:key,confirm:true}).then(r=>{if(!r.ok){const e=document.getElementById('faResetErr');if(e)e.textContent=r.msg||'That did not change anything.';btnState(b,false);return}closeModal();toast(r.msg,7000);setTimeout(()=>load(S.view),600)}).catch(()=>btnState(b,false));}
function faUndo(b){hap('light');btnBusy(b);return api('/app/api/act',{a:'autopilot_undo'}).then(r=>{toast(r.msg,5000);btnState(b,!!r.ok);setTimeout(()=>load(S.view),600)}).catch(()=>btnState(b,false));}
function faFreeze(b,key,on){hap('light');btnBusy(b);return api('/app/api/act',{a:'autopilot_freeze',key:key,on:on}).then(r=>{toast(r.msg,4000);btnState(b,!!r.ok);setTimeout(()=>load(S.view),600)}).catch(()=>btnState(b,false));}
function faLessonsSet(b,on){hap('light');btnBusy(b);return api('/app/api/act',{a:'full_auto_lessons',on:on}).then(r=>{toast(r.msg,4000);btnState(b,!!r.ok);setTimeout(()=>load(S.view),600)}).catch(()=>btnState(b,false));}
function faSet(b,on,o){o=o||{};const lim={};if(o.limits)for(const k of ['cap','max_open','streak','day_loss']){const e=$('#fa_'+k);if(e)lim[k]=e.value.trim();}
 const send=(ov,ack)=>{hap('light');btnBusy(b);return api('/app/api/act',{a:'full_auto_set',on:on,turn_on:!!(on&&!o.limits&&!o.reset),override:!!ov,risk_ack:!!ack,reset_brake:!!o.reset,limits:o.limits?lim:undefined}).then(r=>{
  if(r.needs_risk_tick&&!ack){btnState(b,false);return faTickAsk(r.risk_text,ack2=>send(ov,ack2));}   // a friend copy's first start: the same one tick as the setup
  if(r.needs_override&&!ov){btnState(b,false);if(confirm('Its practice run (pretend bets, no real money) has not passed yet. Turn full auto on anyway? It will start approving real bets within your limits.'))return send(true,ack);toast('Left off.');return;}
  toast(r.msg,5000);btnState(b,!!r.ok);if(r.ok&&typeof fwRefresh==='function')fwRefresh();setTimeout(()=>load(S.view),600)}).catch(()=>btnState(b,false));};
 if(on&&!o.limits&&!o.reset&&!confirm('Turn full auto on? It will approve and buy bets on its own, inside your limits, until you turn it off.'))return;
 return send(false,false);}
/* One tick before Full auto first starts on a friend's copy (same sentence the first-run setup shows, sent by the server). The server checks it again. */
function faTickAsk(text,go){S.faTickGo=go;modal(`<h3>One thing to understand</h3><p style="font-size:14px;line-height:1.45">Full auto buys and sells for you without asking each time. You can switch it off any time.</p><label style="display:flex;gap:12px;align-items:flex-start;margin:12px 0;font-weight:600;font-size:14px;line-height:1.45"><input id="fa_tick" type="checkbox" style="width:24px;height:24px;flex:none" onchange="$('#fa_tickgo').disabled=!this.checked"><span>${esc(text||'')}</span></label>
  <button id="fa_tickgo" class="btn" type="button" disabled style="width:100%;min-height:44px;justify-content:center" onclick="const f=S.faTickGo,t=$('#fa_tick');if(t&&t.checked&&f){closeModal();f(true);}">Turn Full auto on</button>
  <button class="btn ghost" type="button" style="width:100%;min-height:44px;justify-content:center;margin-top:8px" onclick="closeModal()">Cancel</button>`);}
/* Live recorder (H3): one quiet plain-English status line, read-only; hidden when the switch is off. No money. */
function faRecorder(v){const r=v&&v.recorder;if(!r||!r.line||r.hide)return '';return `<div class="m" id="fa_recorder_line" style="font-size:12.5px;margin:2px 0 6px">${esc(r.line)}</div>`;}
/* Learning health: a calm, read-only row. Green when everything that learns is writing on schedule; amber with the first reason otherwise; plain grey "Not checked" when the check itself could not run. */
function faHealth(v){const h=v&&v.learning;if(!h)return '';const unread=h.ok==null||h.unread,ok=!unread&&h.ok!==false;   // unread = the check itself failed: neutral, never a green OK
 const line=String(h.line||''),extra=(h.issues||[]).slice(1),n=(h.issues||[]).length||+h.n||0,more=!ok&&!unread&&n>1&&!/more\)/.test(line)?` (and ${n-1} more)`:'';   // (#795) the "(and N more)" shows on screen again, and the other problems can be opened
 return `<div class="mini" id="fa_health">Is it keeping up?<b class="${ok||unread?'':'down'}">${unread?'<span class="tag">Not checked</span>':ok?'<span class="tag good">OK</span>':'<span class="tag">Needs a look</span>'}</b></div><div class="m" id="fa_health_line" style="font-size:12.5px;margin:2px 0 6px">${esc(line+more)}</div>${extra.length?`<details class="m" id="fa_health_more" style="font-size:12px;margin:0 0 6px"><summary style="min-height:44px;display:flex;align-items:center;cursor:pointer">See the other ${extra.length===1?'problem':extra.length+' problems'}</summary><ul class="fab">${extra.map(x=>`<li>${esc(x)}</li>`).join('')}</ul></details>`:''}`;}
