#### Learning safety switches: phone taps for the three file-edit kill switches

**Section:** Autopilot (full auto). Money-adjacent control: Opus review required before merge.

The three Autopilot learning kill switches used to need a hand edit of the saved full-auto file. They are now taps on the Autopilot
card (Settings, Full auto), under "Learning safety switches":

- `chal_confirm`, "Paper double-check": a step the evidence passed is only taken when the saved paper run also backed it.
- `sbwin`, "Win-chance bar for hold bets": Autopilot may raise the win chance a Smart Buy hold bet needs.
- `clv_veto`, "Closing-price veto": skips a buy window where full auto's settled bets keep losing to the closing price.

These are all the Autopilot learning kill switches with the file-edit-only pattern (an explicit `false` turns it off, anything else
is on). The Autopilot master switch (`fa_lessons`) and per-setting Freeze already had buttons.

How it works (same pattern as the Autopilot switch):
- Engine: `AP_SWITCHES`, `ap_switch_states`, `ap_switch_set(key, on)` and the thin setters `chal_confirm_set`, `sbwin_set`,
  `clv_veto_set`. The key must be one of the three and `on` a real bool, otherwise nothing is written ("That isn't one of the
  learning switches."). A tap writes an explicit true/false into the saved file through `_fa_update` (file lock, strict save) and, only
  when the value really changes, one plain-English line in the autopilot log (kind `switch`, no dollar figures). A failed save says so
  and writes nothing. `fal_view` carries `switches` (name, one-sentence text, on/off) for the card.
- Watcher: act `full_auto_switch` in `watcher/combo_watcher.py` (behind the hub's session and token, like `full_auto_lessons`).
- SPA: `faSwitches` / `faSwitchSet` in `watcher/spa/fullauto.js`: a folded section, one row per switch with its name, sentence, an
  On/Off tag and a 44px button; turning one off asks first. No dollar text and no new motion.
- Never touches the bankroll, daily cap, open-bet limit, losing-streak pause, daily loss limit or Pause.

**Heads up on "off is more cautious":** it is not strictly true for all three. Turning `chal_confirm` or `clv_veto` OFF removes a
veto, so Autopilot's steps (or buy windows) go by the evidence gate alone: it can let through a step or a buy the veto would have
held back, though it never adds a bet by itself, sells anything or raises a limit. Turning `sbwin` OFF makes any saved raised
win-chance bar be ignored, so hold bets fall back to the starting rule (never looser than today's starting rule). ON restores the
evidence-gated default for all three. That is why the page asks to confirm before turning one off and says "removes that extra check".

ROADMAP: none.

Tests: `tests/suite/t_learning_switches.py` (setters, bad input writes nothing, log only on change, no dollar text, the real
consumers `_chal_on`, `_sbwin_on`, `clv_veto_on` react, limits untouched, `fal_view`), `tests/suite/test_learning_switches_ui.py`
(the real `/app/api/act` route with good and bad input, and the card in `fullauto.js`).
