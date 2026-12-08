# Per-game sell decisions go live in Full auto (chooser PR B)

**Section:** Selling (Full auto). This is a money-gate change: it can sell a held combo on its own. No dollar amounts anywhere in this note.

**What it does.** In Full auto, for an ordinary held combo (not the full-slate ticket), the chooser's SELL verdict now sells, through the
existing automatic cash-out path, but only when ALL of these hold:
1. The Settings switch "Per-game sell decisions (Full auto)" is on (default on, meaning evidence-gated live) and this is not the backup Mac.
2. Full auto is on. Manual mode is unchanged and still uses the Let it ride slider.
3. The combo's league has passed the evidence gate for the 'chooser_sell' action (see below), read from memory.
4. A game is in play, a fresh score is read, and a real, fresh, whole-position cash-out offer is already known.
5. Selling beats holding by more than the existing 5 cents per contract margin (a tie holds), on the net-of-fee bid and the learned slip.
6. At the moment of the sale `chooser_recheck` re-reads everything on the REAL offer: switch, Full auto, the league gate, the whole position,
   a young real offer, every open leg has a two-sided book, a fresh live score, SELL still wins by the margin, and the net is not under what
   was paid (a profit only; never routed as a loss cut).

Then the normal path takes over unchanged: hands-off, Pause, the daily cap, the sale bar, the real-ask gate, the account check, the retries
and Flexible price. Hedging is switched off for these sales. No double down, cut or hedge comes from this change.

**The evidence gate.** `chooser_live_refresh` runs off the sell path (from `chooser_tick` and the watcher copy's `shadow_flush`, at most
every 10 minutes). It reads the scored `chooser_shadow` rows where the chooser said SELL, and runs the shared `chooser_gate_rows` per league
(one row per bet, oldest 70% train / newest 30% holdout, 20+ settled comparisons, both slices gaining, t >= 2, bootstrap low end > 0). The
league must QUALIFY on its own record. A read older than `CHOOSER["live_ttl"]` (6 hours; a freshness rule, not a calendar limit), a
database that cannot be read, an unknown league or any other verdict means NOT live. A league that later FAILS drops back to learning by
itself.

**Until the gate passes the run is exactly as before (PR A):** shadow rows only. The chooser's inputs are not even built unless the gate
has passed, and nothing is written to the sell state unless a pick is made.

**Settings.** One switch (`chooser_live`, default on) registered like the full-slate switch (`CFG`, `SHARED_KEYS`, `WATCHER_SYNCED`, the
watcher `SYNCED` and `SET_KEYS`, the web Settings page and the older Settings page) and a read-only line, for example "Per-game sell
decisions: learning (4 of the 20 settled comparisons needed in the furthest league; nothing is sold from it yet)" or "live in NBA". Counts
only.

**Deviations from the brief (for the reviewer).**
- The chooser's HOLD verdict does not veto the rules' own smart sell. The evidence only covers SELL against HOLD, so the slider's influence
  is replaced only by ADDING verdict-driven sales where the gate passed. The slider still shapes the risk scale inside the HOLD value.
- A live SELL needs an already-fresh real offer in memory; it does not ask Kalshi for one.
- The gate is per league, not global.

Tests: `tests/suite/t_chooser_live.py` (gate and freshness, refresh from the database, the pick, the recheck, the live path with every
trading call faked: one sale through accept, gate not passed, kill switch off, manual mode, ties, one-sided and stale books, a price under
what was paid, a frozen full-slate ticket, Pause, the daily cap; the view; mutants). `t_chooser_shadow.py` still proves the PR A runs are
byte-identical.
