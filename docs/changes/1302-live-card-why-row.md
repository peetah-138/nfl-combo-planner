# Live card reason area: one plain headline, details behind a Why row (issue #1302)

**Section:** Web app (phone), Live tab. Display only.

A held combo's card showed up to four lines under the Smart sell pill: the Smart check line plus two "Old rule" lines that often said the
same thing ("selling now would give up more than it locks in", twice). Too much text, jargon, repeated.

Now (`watcher/spa/live.js` `cardHeadline`, `whyRows`, `whyTog`, `ssLines`; `app.css` `.sslines`):
- **One headline** in everyday words for the current decision, e.g. "Holding - selling now would not pay more than waiting", "Holding - no one
  has offered to buy it yet", "Selling now looks better than holding", or the honest "looks better, but ... isn't cleared / turned off"
  wording when the league gate or a per-game switch stops it. With no chooser verdict: "Smart sell is watching this one".
- **A small "Why" row** (button, `aria-expanded`/`aria-controls`, 44px tap target) opens the detail: the full Smart check line, then each
  backup-rule line (take profit, loss cut) once; identical lines are merged under both names. "Old rule" is now "Backup rule". The open/close
  is toggled in place so it animates (rows 0fr to 1fr, chevron turns); a redraw keeps it open (`S.why`, this page only); collapsed text is
  `visibility:hidden`. Reduced motion: no transition. Colours are theme tokens only, so dark and light both follow the theme. Nothing counts up.
- Unchanged: every decision, gate, data field (`ch_verdict`, `ch_reason`, `ch_gate`, `smart_profit`, `loss_chip`...), `smartCheckLine`, the Auto /
  Smart sell pill, the HOLD badge and the live score line. Double down has no card wording yet (the chooser's verdict is not sent for it).

Tests: `test_card_verdict_line.py` (page: headlines for every case, detail behind Why, dedupe, open/close animates and is remembered,
card not toggled, 390px, light theme, reduced motion) and `st_live_why_row.py` (static guard, 13 mutants).
