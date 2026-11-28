# autopilot-followups

Tighten-only, display and test fixes. No order body, amount or limit changed; Pete's outer limits untouched.

- #645 (partly): the open-slot evidence pre-filter no longer spends room on a bet that would not fit (it records evidence only; buys nothing). Skipped: flooring an old smart.json's stop-loss numbers at the start. It would change live loss-guard values that t_knobs and t_knobpr567 deliberately keep (a league's own value counts) and must match stoploss_params; commented on the issue. Issue stays open.
- #682: the Back to start card fails closed when the exit-knob file is damaged (`_ap_knob_braked(None)` now checks the file on disk), so it no longer shows Reset as allowed. Display only; the write already refused.
- #683: the weak `and ... or` asserts in t_autopilot_drift.py are parenthesised so they check the real condition.
- #665: the note() re-read, the smart-sell league brake on exit-knob resets and the raw caution check were already shipped in #676. Left open: `_event_day_ok` UTC-10h (watch skip counts; changing it would widen what is bought) and the issue stays open.
- Skipped: nothing that loosens a live value or moves money was changed.
