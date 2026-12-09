# Plain wording on the bet card (#245)

**Section:** Live page

The Live card no longer shows the fixed-rule percent bars ("Take profit: waiting, win chance 21% is below the 50% needed",
"Loss cut: armed at 15% win chance", "waiting, offer $1.00 is below the $6.50 it sells at"). `chooser_card_line(t, h)` builds one
plain sentence from `card_verdict`: "Holding: selling now would give up more than it locks in", "Selling: locking in a profit beats
waiting", "Cutting: what is left is worth less than the offer", "Hedging: a small side bet protects more than it costs". When the
smarter check has not earned that live action in the league, the fixed backup rule is the one deciding and the line says so:
"The backup rule is in charge while the smarter check is still learning". `card_reason` trims the label so the line sits after
"Take profit: " / "Loss cut: ". `_smart_trigger` and `stop_loss_chip` use it for the waiting / armed chips.

Display text only: no decision, threshold, gate or sell / cut / hedge / buy / size code changed; the fixed rules decide exactly as
before. The longer `smart_txt` sentence is unchanged. Tests: `t_mom_shadow.py` (card line cases, chips), `test_lossline_ui.py`,
`test_card_verdict_line.py`.
