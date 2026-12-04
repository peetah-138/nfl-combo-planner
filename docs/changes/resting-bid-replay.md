#### Resting-bid replay (offline research tool; opportunity A, the cheapest experiment)

**Section:** Research tools (next to `tools/exit_replay.py`). Nothing in the app, watcher or any money path changes.

**The question.** Would resting a buy a cent or so under the ask (a maker order that waits) beat paying the ask now (taker)? It
saves the spread and may pay a lower fee, but only a fraction of bets fill, and the ones that never fill may be the winners.

`tools/resting_bid_replay.py` replays "rest N cents under the ask" (default 1, `--cents`) against SETTLED buys using the
recorded per-minute `price_path` (bid and ask):
- **Bets replayed:** paper buys (`sb_paper`, held to the end = `plain`) and real YES buys from the `ledger`. A NO-side real buy is
  left out and counted. The ledger keeps no per-contract entry price, so a real buy's entry ask is read from `price_path` near
  `opened`.
- **Fill rule:** the engine's standing-order rule. The bid fills when the recorded ask trades `MAKER_THROUGH` (1 cent) through
  our price within the window (`--window-mins`, default 180, never past 20 minutes before kickoff, `MAKER["cancel_mins"]`).
  Optimistic (no queue position) but no more than the engine's own paper rule.
- **Fees:** the entry fee is the engine's `single_fee`. Resting fills use the fee actually charged on past real resting fills
  when the ledger shows at least 3 (ratio to the taker formula). Otherwise they are assumed to cost the same as a taker (the
  conservative case), and a second line shows the result if the maker fee were a quarter of the taker fee (an assumption).
- **Output (per $1 of stake after fees, counts and fractions only, no dollar balances, tickers or dates):** fill rate; filled
  resting vs the same bets taken at the ask; the unfilled bets taken at the ask (what we would have missed); all bets taken;
  filled minus taker in cents per $1 with a seeded game-level bootstrap 95% range (`--boot`, `--seed`); the policy view
  (rest on everything, nothing when unfilled) per $1 of all stake; real and paper shown apart.
- **Verdict line:** PROVE if filled beats taker by at least 1 cent per $1 and the bootstrap low end is above zero. KILL if the
  fill rate is under 40% and the unfilled did better, or if the observed fee is no lower and the policy does not beat taker
  (1 cent does not cover the missed bets). Otherwise INCONCLUSIVE, with the sample size. An unverified fee never kills.
- **Degrades gracefully:** with no `price_path` table, or none for these bets, it exits 0 with a message saying exactly what
  is missing and an INCONCLUSIVE verdict.
- **Safety:** opens the history file `mode=ro`, analyses a private copy made with SQLite's backup API (so the WAL is read, the
  file is never written; a test proves it is byte-identical), makes no network call, places no order, imports no engine code.
  `--out` writes only the aggregate JSON.

**Run it (on a COPY of the history file; the dev Mac never holds the real one, so Pete or the Air runs it):**

```
python3 tools/resting_bid_replay.py --db <COPY of combo_history.db> --cents 1 --window-mins 180 --boot 1000 --out resting_bid.json
```

and send back only the printed summary (it holds counts, fractions and cents per $1).

Test: `tests/suite/t_resting_bid_replay.py` (synthetic history with hand-worked fill rate, net per $1 for filled, taker and
unfilled, a pinned seeded bootstrap range, the observed fee, the verdict rule, a missing `price_path`, read-only and
aggregates-only, no network or write SQL in the source).

ROADMAP: none
