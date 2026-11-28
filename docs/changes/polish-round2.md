# Polish round 2 (#695, #697 client side; Refs #695, #697)

Display and motion only. No buy, sell, size, poll timing or server code changed. `field.js`, `field.css`, `common.js` and `press.js` untouched.

**Audit (390x844 phone, Live, Build, Games, game sheet, Results, Settings) and what changed:**
1. (Dropped) Games cards with no win chance keep their empty chance row on purpose so card heights match (existing page tests require it).
2. Games bet-type chips were clipped sideways; they now scroll with the edge fade (`.chips.scroll`).
3. New `motion5.js`/`motion5.css`: a hairline and soft shadow under the top bar once the page has scrolled (IntersectionObserver on a 1px sentinel; no scroll listener, nothing runs while hidden).
4. Switches (`.tg`): spring on the knob and a stretch while pressed.
5. Number flash: a gain lifts a touch; a loss is a short dim, no glow.
6. Sheets leave faster than they arrive, the backdrop blurs slightly, accordions fade as they fold.
7. The success check pops; segmented buttons ease between states.
8. Full auto rows ("Confidence" and its value) no longer run together (`.mini` gap, right-aligned value).

**#695 fixes:** game motion stops going stale at 20 s like the game feed (`staleLimit` in `motion3.js`, was 60 s); a lost reply on a panel tap says it may or may not have gone through and asks to check; the Sold sheet treats a $0 sale as break-even (neutral, "Closed", no tick or confetti).
**#697 client side:** leg scores escaped in `legTag`; `Motion4` calls guarded; `hedge()` guards a missing combo; dead `off` flag removed from `ssChip`.

**Deferred:** #695 item 4 (keep Cash out / Place hedge locked 90 s after an unknown answer) and the Sold label showing cents: money-request behaviour in `press.js`, needs its own reviewed PR. Left for the field builder: `field.js` stale/hidden items. Not done: `rollNums` hidden-tab gate (in `common.js`), `fbEnd` iOS haptics after an await, #697 server items.

Tests: `t_polish_r2.py`, `t_motion_m3.py` (stale limits).
