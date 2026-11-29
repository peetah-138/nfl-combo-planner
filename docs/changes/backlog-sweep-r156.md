# Backlog sweep r156

Display and wording only. No order body, amount, buy/sell timing or full-auto limit changed.

Changed:
- The panel Approve and Add sheets titled an unknown outcome "Checking with Kalshi"; every other buy flow says "Check Kalshi". They now match (#695 note).

Checked on current develop and found already done, closed with evidence: #726 (items 3-4 in #730, items 1, 2, 5 in #732), #664 (all four items; drift lines already read "from X to Y"), #709 (liveState keeps the offscreen pause, totals picks are sober, switch uses scale not width, .seg transition is bg/colour/transform).
Also already shipped before this sweep (issues closed): #438 #439 #435 #456 #196 #195 #213 #283 #290 #304 #307 #313.
Still open on purpose: #695 (win-chance bar glide not gated on stale, focus-ring clip), #652, #112, #281 (needs a device).
Test: `tests/suite/t_backlog_r156.py`.
