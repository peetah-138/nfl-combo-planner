# Refused-offer tolerance, Stage 1: shadow record (issue #179)

**Section:** Selling (next to "Refused offers: measure only", #172)

Stage 1 of three. RECORD ONLY: it changes no sale. Auto cash-out refuses a retry offer that is under the smart-sell bar ("offer too low");
in 4 of 4 prod cases the offer later got worse. Before the bar is ever loosened, each refusal now also records what a small tolerance
would have done.

- **Rule (`rfo_would`, pure)**: for t in `RFO["tols"]` = 2%, 4%, 8%, would a bar lowered by t (offer >= bar * (1 - t)) have taken the
  refused offer? Stored on the same `refused_offer` row as `would_2` / `would_4` / `would_8` (1 yes, 0 no, null unknown). 0 whenever a
  tolerance could never apply: a tap, a one-try chooser / full-slate sale (`_CASH_CTX.one`), Flexible's own verdict (mode "flex": its wait
  line, backstop and cost check stand), or the net-of-fee floor (the cost floor on a profit sale: net >= floor - 0.005, the real check) fails.
  null (not scored) while Kalshi's sale restriction is holding (`restriction_holding("sell")`): a restriction is not a price refusal.
  Columns are added to an existing history file by `_rfo_table` (once per open file). Ratios and 0/1 only; no dollars or balances.
- **Gate (`refused_tol_gate_rows`, pure)**: for each tolerance, "all" and per league, only rows that tolerance would have taken and that
  have a later real offer (`l30 >= 0`), gain = 1 - l30, through `knob_evidence` with the STRICT bar `KNOB_EVIDENCE_STRICT` (se 3.0: a
  sell-side money question). Also `cents` = mean cents per contract of payout those offers lost by 30 minutes (a share of payout, not an
  account amount). QUALIFIES only means the evidence would support looking; nothing reads it.
- **Report**: `tools/refused_offer_report.py` adds `RESULT refused_tol_counts` (per tolerance: would_take, scored, restricted),
  `RESULT refused_tol_gate_rows` (per tolerance and group: verdict, n, cents, share, t) and `RESULT refused_tol_verdict` (per tolerance,
  "all"). Counts, cents and verdicts only; it also reads a file from before the columns existed (COLLECTING).
- **Console**: `rfo_gate_note`, at most hourly from `rfo_tick`: one counts-only line, "refused-offer tolerance (shadow, records only):
  rows=.. scored=..; 2% n=.. COLLECTING; ...", plus the leagues that qualify.
- **Never touches**: `_accept_with_retries` and its `low` line (byte-identical), any live sale, Pause, caps, rule 8, Flexible. The recorder
  stays exception-isolated (a failure in the shadow step leaves the row without the shadow answers and the round unchanged). A source scan
  proves only the recorder, gate, report and note functions read the new columns.
- **Next**: Stage 2 (live tolerance, per league, off by default, Opus money review) only after a league QUALIFIES on the strict gate.

Tests: `t_refused_tol.py` (rule battery with 9 mutants, a real faked round identical with the shadow on / broken / off, restriction, tap,
cost floor, column migration, strict vs plain gate, per-league isolation, report parity and RESULT lines, console line, source scan);
`t_refused_offer.py` unchanged and green.
