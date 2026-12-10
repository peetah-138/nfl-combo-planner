# Yesterday recap counts real cash only

The Yesterday card now sums what each bet really made (`panel_pl`: Kalshi's ledger, early sales, fees, part fills), not the game result held to the end.
A break-even bet is neither up nor down. A combo bought a day or more earlier that settles yesterday is counted once, on its own panel day.
A combo win whose payout was only modeled (no recorded payout and no ledger match) is not cash: it is left out of the total, the up/down counts, best and worst, and the card says "N still settling".
Test: `tests/suite/t_recap_real_pl.py`. Display only: no buy, sell or setting reads this.
