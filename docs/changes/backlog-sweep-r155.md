# Backlog sweep r155

Display only. No order body, amount, buy/sell timing or full-auto limit changed.

Fixed (#726 items 3 and 4; #664's last item, so #664 is now fully done; #726 items 1, 2 and 5 stay open):
- The lost-bet ghost on Live now says "Lost" (was "Out") and no longer shows the old greyed worth-now beside it.
- A leg hit no longer buzzes by itself (a haptic belongs to a tap).
- `settings.css` `.fa .fal label` uses the app's `--mute` colour (it named an undefined `--muted`).

Checked on current develop and found already fixed (closed with evidence): #708, #683, #710, #651.
Test: `tests/suite/t_backlog_r155.py`.
