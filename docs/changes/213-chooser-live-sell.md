# Per-game sell decisions go live in Full auto (chooser PR B)

**Section:** Selling (Full auto). This is a money-gate change: it can sell a held combo on its own. No dollar amounts anywhere in this note.

**What it does.** In Full auto, for an ordinary held combo (not the full-slate ticket), the chooser's SELL verdict now sells, through the
existing automatic cash-out path, but only when ALL of these hold:
1. The Settings switch "Per-game sell decisions (Full auto)" is on (default on, meaning evidence-gated live) and this is not the backup Mac. Live selling also needs the record-only rows switch (`chooser_shadow`) on: with no evidence recording a sale could leave no row, so `chooser_live_on` fails closed and the Settings line says so.
2. Full auto is on. Manual mode is unchanged and still uses the Let it ride slider.
3. The combo's league has passed the evidence gate for the 'chooser_sell' action (see below), read from memory.
4. A game is in play, a fresh score is read, and a real, fresh, whole-position cash-out offer is already known.
5. Selling beats holding by more than the existing 5 cents per contract margin (a tie holds), on the net-of-fee bid and the learned slip.
6. At the moment of the sale `chooser_recheck` re-reads everything on the REAL offer: switch, Full auto, the league gate, the whole position,
   a young real offer, every open leg has a two-sided book, a fresh live score, SELL still wins by the margin, and the net is not under what
   was paid (a profit only; never routed as a loss cut).

Then the normal path takes over: hands-off, Pause, the daily cap, the sale bar, the real-ask gate and the account check. These sales get
ONE try on the offer `chooser_recheck` just approved, and no Flexible price: the normal retries would re-read only Pause, automatic selling
and the account, not the switch, Full auto, the gate, a fresh score or SELL-still-wins, so a backed-out first accept could otherwise sell on
a fresh, worse offer. A new offer is a new decision on the next round. The single-try marker is its own flag (`_CASH_CTX.one`), set for
the full slate and for "chooser sell"; the full slate's gross-line swap still keys on the full slate alone. Hedging is switched off for
these sales. No double down, cut or hedge comes from this change.

**The evidence gate.** `chooser_live_refresh` runs off the sell path (from `chooser_tick` and the watcher copy's `shadow_flush`, at most
every 10 minutes). It reads the scored `chooser_shadow` rows where the chooser said SELL AND a game was in play (`live=1`: live selling only fires in play, so a
pregame row is not evidence for it), and runs the shared `chooser_gate_rows` per league
(one row per bet, oldest 70% train / newest 30% holdout, 20+ settled comparisons, both slices gaining, t >= 2, bootstrap low end > 0). The
league must QUALIFY on its own record. A read older than `CHOOSER["live_ttl"]` (6 hours; a freshness rule, not a calendar limit), a
database that cannot be read, an unknown league or any other verdict means NOT live. A league that later FAILS drops back to learning by
itself.

**What a live sale writes (evidence integrity).** `log_decision` calls `chooser_did_note` for every sale. For the chooser's own sale
(why = "chooser sell") the row says the rules HELD (true by construction: the chooser only acts when `take_profit_reason` gave nothing) with
the REAL net per contract, would_do SELL, and `acted=1` (a new column, added to older databases by an ALTER). `chooser_resolve` scores an
acted row as the real net against the settled or late held value, and the "next rules action" lookup (which matches only SELL, CUT and
HEDGE rows) no longer picks the chooser's own sale up. `chooser_gate_rows` counts the acted row as the bet's row (it replaces the earlier
model-valued row of the same bet), so live losses reach the gate: a league whose live sales do worse than holding falls out of QUALIFIES.
The HOLD value in every row is the model's, which uses `ride_lam` (the Let it ride setting); each row records `lam` so reports can separate
them.

**Known limit.** The gate is read again every 10 minutes on a growing record, and its holdout is the newest 30% of that record, so it is
not a fixed, untouched holdout: repeated looks can pass a league by chance. The holdout minimum is unchanged (3) to keep PR A's recorded
behaviour byte-identical; the live sales' own results now feed the same gate and pull a league back out if they do worse. A fixed holdout
or a larger minimum is a candidate for a later PR.

**Until the gate passes the run is exactly as before (PR A):** shadow rows only. The chooser's inputs are not even built unless the gate
has passed, and nothing is written to the sell state unless a pick is made.

**Settings.** One switch (`chooser_live`, default on) registered like the full-slate switch (`CFG`, `SHARED_KEYS`, `WATCHER_SYNCED`, the
watcher `SYNCED` and `SET_KEYS`, the web Settings page and the older Settings page) and a read-only line, for example "Per-game sell
decisions: learning (4 of the 20 settled comparisons needed in the furthest league; nothing is sold from it yet)" or "live in NBA". Counts
only.

**Deviations from the brief (for the reviewer).**
- The chooser's HOLD verdict does not veto the rules' own smart sell. The evidence only covers SELL against HOLD, so the slider's influence
  is replaced only by ADDING verdict-driven sales where the gate passed. The slider still shapes the risk scale inside the HOLD value.
- The pick needs an already-fresh real offer in memory and does not itself ask Kalshi for one. The normal sell path may request an offer if
  the cached one has aged out; `chooser_recheck` (including the backup-copy check) then judges that real offer before anything is sold.
- The gate is per league, not global.

Tests: `tests/suite/t_chooser_live.py` (gate and freshness, refresh from the database, the pick, the recheck, the live path with every
trading call faked: one sale through accept, gate not passed, kill switch off, manual mode, ties, one-sided and stale books, a price under
what was paid, a frozen full-slate ticket, Pause, the daily cap; the view; mutants; and the review fixes: a cancelled first accept is not
retried, no Flexible price, a hold value that rose before the sale, no hedge with auto-hedge on, Full auto and the backup copy re-read in
the recheck, a live sale scored against holding, a league falling out of QUALIFIES on losing live sales, pregame and HOLD rows ignored). `t_chooser_shadow.py` still proves the PR A runs are
byte-identical.
