# Post-190 follow-ups: calmer Full auto wording, honest "spent", Yesterday double count

**Section:** Full auto card, Live page (Today strip), Yesterday card

Display only. The money behavior (rooms, `spent`, `room_entry`, fail-closed reads) is unchanged.

1. The Full auto card said the unreadable-hedge-record sentence twice (blocker list and under "Spent today"). The duplicate under "Spent today" is gone.
2. The 10% reserve explainer now shows only while Full auto is on, like its neighbors.
3. The Today strip says "Full auto can't read today's hedge record, so it's holding off." (short enough for 375px). A matching line covers the live-entry record.
4. The shown spend no longer includes stand-ins. `fa_check` returns `spent_shown` without (a) the whole cap that `ltt_unclear_spend` returns when the S2 live-entry file can't be read, and (b) the hedge cap a hedge row with no recorded cost counts at. New fields: `live_unreadable`, `hedge_standin`. With an unreadable S2 file the card says "Full auto couldn't read its live-entry record, so it's holding off for now." and the "cap is used up" line uses the shown spend. `ltt_unclear_spend` still returns the stand-in for the money; `_fa_hedge_spend_read` keeps its two-value answer (`_fa_hedge_spend_read3` adds the stand-in).
5. `recap()` built its "already counted" set of panel combos from day-10 while `_recap_days` reads panel rows back to day-40, so a combo bought 11-40 days before it settled was counted twice on the settle-day card. Both now start from the same date.

Tests: `t_post190_display.py` (new: stand-ins not shown, money unchanged, page strings, 11- and 35-day-old combos counted once); `t_hedge_budget`, `t_fullauto`, `t_fa_today`, `t_recap_real_pl`, `t_live_entry_trade` unchanged and green.
