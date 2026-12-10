# Live recorder: a status line in the engine log (visibility only)

**Section:** Live recorder (measure only; `CLAUDE.md` "Live recorder")

Pete could not tell from the Air's logs whether the live recorder (`live_ticks.db`) was writing. The engine now logs one plain line about it.

- **Every 5 minutes, only while the recorder is on:** `live recorder: <status text> rows_last_5m=N drops=N errors=N held_games=N unheld_games=N db_mb=N`.
  The status text is the same sentence the full-auto card already shows (without the lead and the final period). `rows_last_5m` is the rows written
  since the previous line; `drops` and `errors` are totals since the engine started; `held_games` / `unheld_games` are the games the last target pass
  recorded through held / watched markets and through unheld samples; `db_mb` is the file with its `-wal` and `-shm`. No dollar amounts.
- **Start and stop:** one line when the recorder starts (`live recorder: started`), one when it stops, and one when the master switch turns it off
  (`switched off; nothing is being recorded`); nothing more is logged while it is off, and a switch back on logs a line straight away.
- **Where it runs:** at the end of the recorder's existing writer-thread loop (`lr_log_status`); no new thread. It reads the recorder's own counters
  and its own status read only: no Kalshi call, no lock, no price cache, no money path. It never raises.
- **Full-auto card:** unchanged. The card's recorder line (`faRecorder`) already shows the same status sentence from the recorder's own file, so it is
  not blank.
- **Tests:** `tests/suite/t_live_recorder.py` section 22 (line format, 5-minute throttle on a fake clock, off / on transitions, bad state never raises,
  runs with every sale lock held and calls no money function).
