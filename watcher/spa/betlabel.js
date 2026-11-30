// ---------------- bet wording, shared by Live, Games, the game page and the combo page
/* The Mac gives every single bet and every combo leg four plain fields (display only, nothing here prices or sells):
   plain   what the bet is: "Over 144.5 total points", "Duke -6.5 (wins by 7+)", "Duke to win"
   matchup both teams: "Duke vs UNC"
   league  "CBB", "NFL", ...
   found   false when the teams could not be named (the matchup is then the ticker's own letters)
   These helpers read them and fall back to the older name/label/opp fields when a field is missing. */
function betPlain(x){return String((x&&(x.plain||x.label||x.name))||'');}
function betMatch(x){return String((x&&x.matchup)||'');}
/* "CBB · Duke vs UNC", plus a quiet "game not found" when the teams are only the ticker's letters (HTML, escaped) */
function betWhere(x){const m=betMatch(x);if(!m)return '';
 return `<span class="bwh">${x.league?esc(x.league)+' · ':''}${esc(m)}${x.found===false?' <i class="nf" title="Kalshi has no matching game on our schedule feed yet; this does not mean the bet is wrong">game not found</i>':''}</span>`;}
/* the short form for a chip: spread/win keep the team and line, a total keeps over/under and its matchup */
function betChip(l){const p=betPlain(l);if(!l||!l.plain)return short(p);
 const base=p.replace(/\s*\(.*\)$/,'');
 return /total points$/.test(base)&&l.matchup?base.replace(/ total points$/,'')+' · '+l.matchup:base;}

/* "Auto" chip on a bet full auto bought (display only). The Mac lists the markets it can prove full auto bought (live.fa and
   results.fa); a bet it cannot prove gets nothing. Fixed size, so nothing shifts. */
function faChip(t){let on=false;try{on=!!t&&((S.live&&S.live.fa||[]).includes(t)||(S.res&&S.res.fa||[]).includes(t));}catch(e){}
 return on?' <span class="fachip" title="Bought by full auto"><span class="fae" aria-hidden="true">\u{1F916}\uFE0E</span>Auto<span class="fav"> bought by full auto</span></span>':'';}
