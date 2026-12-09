# Live card shows what the per-combo chooser says (display only)

**Section:** Live screen

The Live card showed only the old fixed-line text ("Take profit: waiting, win chance 21% is below the 50% needed", "Loss cut: off (this league hasn't earned it yet)") and the HOLD badge, so it looked as if full auto still ran on fixed lines. The per-combo chooser (`combo_decide`) decides for every combo, but its answer was never shown.

- **New `card_verdict(t, h)`** (engine, next to `chooser_live_gate`): for a held combo that is in play, runs `combo_decide(_chooser_inputs(t, h))` and returns `ch_verdict` (`hold`/`sell`/`cut`/`hedge`, or empty when not in play or unreadable), `ch_reason` (its plain words) and `ch_gate` (the league has passed the evidence gate for that action). Memory only: no fetch, no write, no counter, no log; wrapped so it never raises. `live_view` adds the three fields to each card (full-slate and frozen tickets do not get them).
- **Card (`watcher/spa/live.js`, `smartCheckLine` and `ssLines`).** A "Smart check:" line leads the smart-sell block: "holding for now — selling would not beat holding by enough", "no buyer offer to compare yet", the chooser's own reason otherwise. If the chooser would sell/cut/hedge but the league has not qualified: "Smart check would sell, but this league has not earned live selling yet". Qualified but the app is not selling this one: says so. The old rule lines stay underneath, smaller, each labelled "Old rule:". With no verdict (pregame, unreadable) the card is unchanged.
- No change to any order, gate, price, setting or selling behaviour. No dollar amounts of the account; only cents per contract.

Tests: `t_card_verdict.py` (engine), `test_card_verdict_line.py` (page).
