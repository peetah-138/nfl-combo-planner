# Yesterday card: a combo counts on the day it settled

**Section:** Full auto / Live (the Yesterday card and the 8am push). Display only; no money movement.

**The gap.** The card for a day covered only the bets placed on that panel day (the 4am-to-4am day) plus unlisted combos that settled inside that calendar day. A Full auto combo bought on an earlier panel day (for example at 11:30pm, or in the 12am-4am window, which still belongs to the previous panel day) that settled on the card's day was skipped as "already counted on its panel day". That day's card had been sent before it settled, so it appeared on no card at all, and the streak missed it too.

**The rule now (one rule for the card, the 8am push and the streak).** A combo with a recorded settle time counts on the Pacific calendar day it settled, wherever it was bought. This is the same day Results' profit bars use (`realized_buckets`), and it is what the card already did for combos outside the panel. A bet with no settle time (a single, or a combo the Mac has not yet recorded as settled) stays on the panel day it was bought on. Each bet counts once. Ambiguity chosen on purpose: settled time over placed time, because a card that totals "what finished yesterday" should match the money that moved.

**What changed.** `_recap_days()` builds each day's bets (looking back 10 days for earlier-bought combos); `recap()` and its streak both read it. The "already counted on its panel day" skip now only means "this combo is a panel combo, counted above on the day it settled". Plain-English wording and the "still settling" handling are unchanged; no balances are shown.

**Behavior change to know about.** A panel combo bought late on one day that settles after midnight now moves to the next day's card (the day it settled), rather than staying on the day it was bought.

Tests: `t_recap_real_pl.py` extended (earlier-day combo lands on the settle day once; 1am settles; a late-night combo settling the next day moves to that card; singles stay on their panel day; each bet once across three cards; streak agrees; unsettled combo stays put). `st_recap_polish` and the other recap tests unchanged.
