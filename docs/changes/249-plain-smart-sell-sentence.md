# Plain smart-sell sentence, no fixed bars (#249)

**Section:** Live page

Follow-up to #245. The longer `smart_txt` sentence on the Live card ("Smart sell won't sell while the win chance is 38%, under 50%. It also needs an offer of $7.50+.") now reads "Smart sell is not selling right now: <plain reason>", using `chooser_card_line` / `card_reason`. When the fixed backup rule is the one deciding, it says "the backup rule is in charge while the smarter check is still learning", with no percent. `smart_at`, `smart_over`, the chips and every decision are unchanged.

Display text only; no decision, threshold, gate or sell/cut/hedge/buy/size code changed. Left alone on purpose: the internal log/table text from `mom_why_not` (never on a card) and Settings' description of the 12.5% starting loss cut (it describes the real setting). Tests: `t_mom_shadow.py`.
