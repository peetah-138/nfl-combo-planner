# Clean-ups after release 180

**Section:** the per-game chooser's trial budget, the history bootstrap tool, card and Settings wording

Small, behaviour-preserving fixes found in review of release 180. No decision, gate or threshold changes, and no version bump.

- **Future-dated stamps.** The saved trial-budget file (`chooser_grad_pend.json`) accepted a veto stamp (and a pending approval) dated in the future, which
  would never age out. A veto stamp is now accepted only when it is at or before now. A future-dated pending approval is kept as of now (it fails closed).
- **History bootstrap tool.** `tools/hist_bootstrap.py` drops the `Authorization` header when a redirect moves to a different host, so a key meant for one
  host is never handed to another. A same-host redirect keeps it; the allowlist check is unchanged.
- **Wording.** After the "Take profit:" / "Loss cut:" labels the backup sentence reads lower-case ("the backup rule is in charge ..."). The spend line says
  "cautious" to match the card ("cautious 50% x autopilot 80%"). "N of 10 trial acts" is "N of 10 trial actions" (the count includes holds that overruled a sale and hedges). The double space in the per-game
  selling Settings sentence is gone. The College / NFL switch buttons no longer say "showing" twice (the pressed state already says which is on).
- **Trial budget list.** The in-memory list of approved-but-unsaved trial acts is now guarded by a lock (the sell pass, the tick and web threads all touch
  it). The refresh reads the week's rows once and swaps the new total in and drops the saved acts' pending entries together (a trade is never counted zero times). A saved row clears only a pending entry of the same kind (hold / sale), so one trade is not counted twice for up to 30 minutes.
- **One Full auto read per candidate loop.** The sell pass's per-combo scan read all saved bets once per explore candidate (through `fa_check`). It now
  reads once per loop (same thread, at most 30 seconds, and fresh again after a hedge order). The answers are the same.
- **Test gap from #1073.** `t_autopilot_stake.py` now covers the self-heal after the brake ends: the episode closes, a damaged stamp number is zeroed, and
  the next brake is a new episode that can tighten once.
- **Tests.** `t_post180_cleanups.py` (new), `t_hist_bootstrap.py` (redirect), `t_autopilot_stake.py`, `t_chooser_graduated_live.py` (wording).
