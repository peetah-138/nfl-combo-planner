# Loss-cut shadow report now summarises every leg's game clock (issue #174)

**Section:** Tools (`tools/loss_cut_state_report.py`). Measure only.

- The read-only shadow report gains a third part that uses the `leg_fracs` list added in #171. For rows that carry it, it counts
  how often the lowest leg clock differs from the weakest-leg clock stored earlier (`frac`), and how often more than one leg has
  under half the game left.
- Rows with no list (old rows, or a file without the column) are counted as `absent` and skipped. A list that cannot be read
  (bad JSON or the wrong shape) is counted as `unreadable`. Neither stops the report.
- The part ends with one `RESULT leg_fracs ...` line of counts. Counts only: no dollar or account amounts anywhere.
- Nothing about a decision changes: no gate, bar, sale, size or veto reads the new data, and the file is still opened read-only.
- Test: `t_loss_cut_leg_fracs_report.py`.
