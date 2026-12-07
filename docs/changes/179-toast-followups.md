# 179: toast follow-ups (UI only)

Three small fixes from the Release 169 reviews. Display only; nothing here buys, sells, sizes or changes a setting. No version bump.

- **No second streak toast when an "at least N" streak gets a known start.** A streak that ran back to the oldest loaded Results day was remembered under `edge:N`; when more history loaded and its start day became known, the same step was remembered under a different key and could toast again. The check now treats the two keys as the same step of the same streak, so each milestone toasts at most once.
- **No toast if you left the Live tab during the wait.** The Clean sheet (5300 ms) and winning-streak (10600 ms) toasts now re-check that Live is still showing when the wait ends. If you moved to another tab they are skipped, and the day or step stays remembered so nothing surprises you on return.
- **Comment fix in `today.css`.** The narrow-phone note said the profit "keeps its room"; it now says the chip takes no more room than the flame and count, and the profit number may still ellipsize on a very narrow line.

Kept as before: reduced motion, no dollar amounts, storage reads and writes in try/catch.

Tests: `t_streak.py` (twin-key milestones, Live re-check present, comment), `test_streak_ui.py` (no duplicate toast on flip; navigate away during the wait), `test_clean_ui.py` (navigate away during the wait).
