# Loss-cut shadow rows now keep every leg's game clock (issue #171)

**Section:** Paper recorders (the state-aware loss cut's shadow table, `loss_cut_state`). Measure only.

- Each shadow row for a combo used to record the game clock (share of the game still to play, `frac`) of only its weakest leg.
  That made it hard to study later how often a combo's other legs were still early in their games when one leg was in trouble,
  which matters for leg-miss and comeback calibration.
- The row now also stores a new optional text column, `leg_fracs`: a short list, one entry per leg, with the ticker, side, the
  market's chance and that leg's share of the game left (empty when the leg has no fresh in-play score). Old rows stay empty.
- The change is additive. The table gains the column the first time it is opened (the same "add the column if it is missing"
  step used for the other columns). Every existing column and every reader that names its columns is unchanged.
- Nothing about a decision changes: no gate, bar, size, sale or veto reads the new column. It uses only scores already in
  memory, so it makes no new request to Kalshi or anyone else.
- It is exception-safe: if the extra column cannot be written, the row is written the old way, so the existing record is never lost.
  Any error while building the list just leaves the column empty.
- Test: `t_shadow_leg_fracs.py` (all legs recorded, no request, stale or missing scores stay empty, an old table is migrated and
  its old rows stay empty, a failing extra write keeps the old row).
