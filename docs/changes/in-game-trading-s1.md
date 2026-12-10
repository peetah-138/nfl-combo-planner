# In-game trading S1: shadow log of "would enter now" signals

**Section:** Live recorder and live_q_stack (new `lte_*` block in the engine, beside the other shadow recorders)

The Mac now notes each moment in a live game where it would have bought, and later what that trade would have netted after fees. Shadow only: no order is placed, cancelled or sized, and nothing that trades reads the table or its gate. Switch `live_entry_shadow` (Settings, "Practise in-game trades on paper"), on by default, strict read; never runs on the Pi.

* Table `live_entry_shadow` in `combo_history.db`: league, strategy (E1 score reaction, E2 unexplained jump, E3 price band) and variant, the thesis in words, bid, ask, gap and size available at the signal, round-trip cost, game state, planned exit, which live guards held, entry and exit used, net cents per contract, and the settled result. Kept 90 days, at most 60,000 rows.
* Reads only the recorder's `live_ticks.db` (read-only) and the score cache, so it needs `live_recorder` on. One extra Kalshi request at most every 30 minutes (public settled results, up to 50 markets). Skipped during an account cooldown. Takes no money lock and not the history lock; a busy file means it tries again next pass; errors are counted, never raised.
* Hourly console line `live_entry_shadow:` (counts, cents per contract, verdicts). `tools/read_prod_logs.py` shows it, and its `--source db` can query the table.
* `tools/live_entry_report.py --shadow`: sample counts and after-fee results per league, strategy and variant, and the gate verdict (`COLLECTING`, `PASS`, `FAIL`, `REFUTED`). A shadow PASS is not enough on its own: the offline study's null and latency checks must pass too.
* Design note added: in-game trade losses will have their own tally, separate from the loss-streak brake (owner decision, S2).

Test: `tests/suite/t_live_entry_shadow.py`.

ROADMAP: in-game trading S1 shipped (shadow only); S2 is next and separate.
