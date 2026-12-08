# Refused-offer measurement (issue #172)

**Section:** Selling (auto cash-out, the retry round in `_accept_with_retries`)

MEASURE ONLY: no behaviour change, no money movement. Prod logs showed auto cash-outs ("take a profit") ending with
`stop='offer too low'`: the first accepted offer was backed out by Kalshi (the quote expired), the bot asked for a fresh offer, and
the retry check refused it because it was 4-16% under the smart-sell bar; in 4 of 4 cases the offer later got worse. Before touching that
bar there has to be evidence, so this records every refusal and what happened next.

- **Recorder (`rfo_note`)**: at the `offer too low` stop in `_accept_with_retries` one row is queued in memory (no database call, no
  network, one short lock; never raises; at most one per combo per `RFO["gap"]` = 120 s; `RFO["on"]` is the kill switch). `rfo_flush`
  writes it (from `shadow_flush`, and from `rfo_tick`), prunes by age (90 days) and row cap (5000). Table `refused_offer`: `ts`,
  `ticker`, `league`, `purpose` (take a profit / cut a loss / tap), `auto`, `rnd` (round), `ratio_bar` (offer / smart-sell bar),
  `ratio_floor` (net offer / cost floor), `offer_share` (offer per contract of payout, a 0-1 number, not money), `p_start` (win chance
  when the round began), `p_now` (Flexible's chance at the refusal, when it ran), `p_trend` (the difference), `first_fail` (the first
  accept's status) and `fail_note` (Kalshi's words with every number scrubbed). **No dollar amounts or balances are stored or printed.**
- **Filler (`rfo_tick`)**, run from `sale_outcomes` (the existing sale follow-up pass, `ecs_tick`'s neighbour): once a window has closed
  it fills `b5`/`b15`/`b30` (best later real offer in the `offers` table over the refused one; -1 = none recorded) and `l30` (the last
  one at 30 minutes), `sold_later` (the combo was sold by another path, from `sell_log`) and `outcome` (won / lost / void from Kalshi's
  public market result, at most 100 markets a pass; `unknown` after 5 days with no result).
- **Gate (`refused_offer_gate_rows`)**: the shared KNOB_EVIDENCE bar via `knob_evidence`, one row for all and one per league. Per row the
  gain is `1 - l30` on a unit stake, so it asks whether taking the refused offer beat waiting. QUALIFIES = refusing is costing money on
  this evidence (a later PR may use it to loosen the retry bar); it changes nothing by itself and nothing reads it yet.
- **Report**: `tools/refused_offer_report.py --db <history db>` (read-only, `mode=ro`): counts, median ratio to the bar, share improved vs
  worsened, share sold later, won/lost, and the gate rows (`RESULT refused_offer_counts`, `refused_offer_gate_rows`, `refused_offer_verdict`).
- **Never touches** Pause, caps, rule 8, the retry check itself (the `low = ...` line is unchanged), or any sell/buy decision. Test:
  `t_refused_offer.py` (table, recorder through a real faked round, same result with the recorder off or broken, filler, gate parity with the
  report, report on an empty db).

ROADMAP: none
