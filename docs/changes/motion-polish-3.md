#### Motion polish 3: one owner per entrance, one price ticker, the Bought moment

**Section:** Look and feel (display only; no buy, sell, size, price or setting changes, no new automatic money movement)

- **One owner per entrance.** `Motion.claim(el, who, ms)` (common.js) marks an element with `data-mown` for about 1.8 s; a second system asking for
  the same element is told no. The page stagger (`stag`), the Games/Results entrance (`m3`) and Build's entrance and lock-in (`mbuild`) all claim
  before they animate, and the css steps aside for an element someone else owns, so nothing is animated by two systems at once.
- **One price ticker.** `Motion.tick(el, dir, {soft})` is the only code that adds the flash classes (`fl-up`/`fl-down`, or the soft `mlf` wash for
  Live prices). `rollNums`, Build's edge numbers (motion6) and Live prices (motion_live) all use it. It does nothing with motion off, reduced motion,
  a hidden tab, a stale live feed or a figure marked still. A gain inside an accent button lifts but keeps its colour.
- **Dollar amounts never count up.** The true text is in the page from the first paint and only the flash plays (`Motion.isMoney`). Percent and other
  figures still count, through `Motion.count` (a css overlay; the real text is already there).
- **Bought moment.** After a buy lands and its sheet has closed, a check stamp springs in on the card or panel for about 1.4 s (a bought card also
  lifts a little and throws light confetti). It is drawn after the confirmation, ignores taps, has no tap lock, never delays the confirmation text,
  money info or any sell/approve action, and is hidden with reduced motion and `data-motion=off`.
- **No more shadow loops.** The status dots, the live dot and the moment bar pulsed a box-shadow forever. They now use a scaled, fading ring
  (`::after`) or opacity only. The `LOOPS` allowlist in `t_motion_rules.py` lost `sdot` and `pulse`, and `t_motion_polish3.py` fails if any infinite
  animation moves a shadow, filter, outline or background.

Not done: a general "shared element" transition between list and detail, and sound. Tests: `t_motion_polish3.py` (new), `t_motion_rules.py`.
