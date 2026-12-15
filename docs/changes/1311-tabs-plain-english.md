# 1311: Games / Build / Results design pass (display only)

Audited the three tabs at 390px in dark and light. Tap targets, safe areas, skeleton/empty/error states and themes were already in good shape; the
gaps were wording and order. No decision logic, gate, setting or data changed.

- **Results:** the user's own bet history now sits right under the profit chart. The learning lab (What's working, Ready to promote, Your edge) follows
  under a plain "Behind the scenes" heading (`h2.labhd`) with the line "Nothing here moves your money by itself." (`renderResults`, `results.css`).
- **Build:** plain labels. "Combo cut-off" is "Lowest payout we'll take"; offer numbers read "Our estimate / Your advantage / Pays vs its worth";
  the route line says "better than fair" instead of "edge"; the Best bets blurb and "Expected" (now "Likely") are plain. The "Look now" button is 44px
  (`#pblock .btn.acc`).
- **Games:** the total-points chip uses an up-down arrow instead of a sigma.
- No count-up animation was added to any dollar amount.
- Tests: `st_tabs_plain.py` (static guard with mutants), `test_tabs_plain.py` (page test, light and dark); `test_games_polish.py` updated for the arrow.
