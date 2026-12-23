# Live: yesterday and today net show combos, singles and combined

**Section:** Live page (Today strip, Yesterday card). Issue #1397. Display only.

- Today strip: its net used `day_money`, which counts combos only, so finished single-game bets (won, lost, sold early)
  were left out. A new display function `single_day_money` reads them from the ledger (the same source Results uses) and the
  Live answer gains `today_split` (Combos, Singles, Combined net). `day_money` and the `today` field are unchanged.
- Yesterday card: it already added singles into one total but did not say so. `recap()` now also returns `split`, the same
  bets as the old total, grouped by kind, so the lines add up to the headline.
- Both print three lines: Combos, Singles, Combined net. Only settled money counts; open bets stay in the "open" count and
  "still settling" wording. A panel single that is also in the ledger counts once. No order, size or gate reads any of this.
- Tests: `tests/suite/t_net_split_combos_singles.py`, and the Today strip checks in `test_today_results.py`.
