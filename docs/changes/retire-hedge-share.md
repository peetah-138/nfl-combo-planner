# Retire the fixed 95% hedge bar from the per-game chooser (north-star PR 11)

**Section:** Selling and hedging (per-game chooser), Settings

**Money-gate change.** It can make the per-game chooser hedge (a buy of the other side) in a case it never saw before. It adds no new order path, no new
sale and no new buy: the live chooser hedge (`chooser_hedge_pick` and `chooser_hedge_act`) is unchanged and still acts only inside the HEDGE action's own
evidence gate or graduated slice (a league's strict record, or the 10% day-one share that needs 10 real SELL/CUT fills first, backed down on bad fills).

**The bar that goes.** `HEDGE_LOCK_SHARE` (0.95, self-tuned per league by the knob stepper) lived in `hedge_beats`. Besides the old rules path, `_chooser_inputs`
used it as a prefilter: the chooser was shown a hedge (`hedge_c`) only when the hedge already locked in 95% of the real cash-out offer. So a fixed
number decided what the chooser was allowed to weigh, although `combo_decide` already compares HEDGE, SELL and HOLD in cents per contract after fees for
that one bet (its chance, risk scale, price paid, real offer, slip and the hedge haircut) and picks a non-HOLD action only when it beats HOLD by more
than 5 cents. The live hedge act already passes `whole=0.0` to `hedge_fresh`, so the bar only bit in these inputs.

**What changes (`hedge_share_retired`, used in `_chooser_inputs`).** With the switch on and every number the comparison needs known for THIS bet (a fresh
score, its chance, its risk scale, what was paid, a real sell offer, the slip), a hedge that fails the 95% bar is still handed to the chooser, and
`combo_decide` decides per bet whether hedging beats selling and holding. Any number missing, a stale or missing score, an unreadable value or settings
file: the old `hedge_beats` bar stays in charge (fail closed). With no real offer nothing changes (the bar never applied there).

**Single-sourced, cannot starve a sale.** Only `chooser_hedge_pick` asks for the retired hedge (`_chooser_inputs(..., retired_hedge=True)`). Every other caller (the live sell
pick, cut, double down, the review and every record) gets exactly the inputs it always did, so SELL, CUT and the live pick decide as before whether or not a hedge could
be placed (guards, confirmations, Full auto room, trial budget, loss rules, shrunk numbers). The hedge pick runs only after the sale and cut picks found nothing, so the
retired hedge acts only where the old code held. Tests: a grid showing default callers equal the original inputs with the switch on, a one-call-site check, and mutants.

**Untouched floors.** The hedge must still lock in at least what was paid (`hedge_lock_cost`), fit the hedge cap, cover the whole position, and the
auto-hedge setting must be on. A hedge still needs a fresh score, a game in play, a two-sided book, the existing 3-check confirmation, Pause, the daily
cap, Full auto's outer limits, the strict HEDGE gate or graduated slice with its 10 real fills, the weekly exploration budget, and a re-read of the
fresh price before the order (`chooser_recheck`, `hedge_fresh`). The rules' own auto-hedge (`auto_sell_now`, the 95% share) is unchanged and is the fallback.

**Kill switch `hedge_share_off`** (Settings, default False = on). True, junk or an unreadable settings file = the old bar gates the chooser's hedge
exactly as before (strict tri-state read through `kill_allows`, at use time). Registered in `DEFAULTS`/`CFG`, `SHARED_KEYS`, `WATCHER_SYNCED`, the watcher's
`SYNCED` and settings payload lists, the engine Settings page and `settings.js` ("Turn off the per-game hedge choice").

**Honest status.** This is graduated, not proven. The proof board has no PROVE verdict for the chooser's HEDGE action; read `tools/proof_board.py` on the Air
before the share grows past the day-one slice. The record the gate reads now mixes episodes from both definitions of "a hedge was on offer". Log lines
carry no balances or amounts.

**Tests:** `t_hedge_share.py` (A switch and registrations, B evidence needed, C inputs on and off with each floor, D a 360-point grid showing switch-off equals the
original expression, E the decision, F mutants: switch ignored, unreadable read as on, slip or score not required, switch ignored by the helper, bar
dropped for everyone, retirement removed, hedge cap dropped).

ROADMAP: none
