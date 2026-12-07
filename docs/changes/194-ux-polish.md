# UX polish from the Release 170 review (issue #194)

**Section:** Live page toasts, Today button, "What full auto is doing" card

Screen and wording only. No engine money logic changed; the only Python edits are status sentences.

- **Toast order.** One toast shows at a time. "Day in the green" now shows before "best day", or is skipped when the best-day toast is coming. A live-score toast waits at most about 6 seconds behind a celebration (was about 21) and is dropped if the slot is still held. Loss, cash-out and other generic toasts wait for a showing win toast instead of replacing it, and a win no longer gets a second plain toast. "Day in the green" only shows on the Live page.
- **Screen readers.** The Today button's spoken label now includes "Best day in the last 7 days", like the streak words.
- **Plain English.** "Would-hold-back games per league", "would-cut results" and the "'not before' number" are now sentences ("games where it would have held a cut back", "the earliest point in a game it may cut a loss").
- **"On", not "Moving".** A league whose loss-cut hold-back is active reads "On".
- **State tags.** Waiting and steady are neutral; held and frozen are muted; all readable (4.5:1) in light and dark.
- **Reduced motion** keeps the "Day in the green" words and drops only the confetti and glow.
- **Phones.** Let it ride, loss-cut and loss guards fold under one "More detail" (44px). Headline, brake and the list stay visible.

Tests: new `tests/suite/test_ux_polish_194.py`; `t_delight`, `test_delight_toast_192`, `t_nits_183`, `t_autopilot_status`, `t_lossguard_unlock193` updated.

ROADMAP: none
