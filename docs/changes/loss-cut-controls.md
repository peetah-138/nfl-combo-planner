# Loss-cut veto controls: switch, Undo, Freeze, Autopilot log, push (issue #926)

**Section:** Selling / Smart Sell / loss cuts (next to the #924 state-aware loss-cut veto paragraph)

The state-aware loss-cut veto (#924) now has real controls. This supersedes the #924 sentence that says the switch is
"hand-edit only" and that "no screen calls" Undo and Freeze: they are wired to buttons now.

- **Switch.** `loss_cut_state` (default on; it can only ever hold a cut back, and does nothing until a league's own record
  passes the evidence gate) is a normal shared setting: it is in the CFG defaults, `SHARED_KEYS`, `WATCHER_SYNCED`, the
  watcher `SYNCED` and `SET_KEYS`, and has a toggle on the Mac settings (`switch("loss_cut_state", ...)`) and the phone
  settings (`settings.js`, `tgl('loss_cut_state', ...)`), right under the Let it ride toggle. Off means cuts sell exactly as
  before #924 (`lcs_on` reads `shared_flag("loss_cut_state")`).
- **Line, Undo, Freeze, Resume.** `lcs_view()` / `lcs_html()` (Mac) and `lcsLine()` / `lcsAct()` (phone) show one line,
  modelled on the Full auto "managing this" line: which leagues the veto is holding cuts for, with Undo and Freeze, or Resume
  once frozen. Hidden when the switch is off. Undo (`lcs_undo_act`) undoes every league that is on (`lcs_undo`, which keeps
  it off for 14 days). Freeze (`lcs_freeze_act`, one global key `LCS_ALL = "*"`) stops the veto holding anything and
  stops it stepping a league on; Resume lifts it. Watcher actions `lcs_undo` / `lcs_freeze`; Pythonista `lcs-undo` /
  `lcs-freeze` / `lcs-resume`. A damaged state file is never rewritten: the buttons refuse and say so in plain words.
- **Autopilot log.** When the veto holds a cut, `lcs_flush` saves one plain line to the state file's `held` list (newest 20),
  "Loss cut held back: <League>: the model still gave it about N% to win, so the cut waited." It shows on the Autopilot log
  (`full_auto_view`) and in the `fal_report` knobs, once per held cut, no repeats.
- **Turn-on notice.** When a league's veto turns ON through the gate, `lcs_tick` writes the same `self-tuning loss cut state`
  log line as other self-tuning steps and queues one push (`LCS_BUF["push"]`, handed to the watcher's notifier by
  `knob_pass`) in plain words with no dollar amounts: the league, what changed and where to stop it.
- **Nit fixed.** `lcs_tick` saves its next-run time (a day ahead) even when `sell_log` does not exist yet, so it no longer
  prints "no such table: sell_log" on every call.
- **Isolation.** Hold-only: no new sells, no new automatic money movement. With no evidence, behaviour is identical to before.
- **Tests.** `tests/suite/t_loss_cut_controls.py`: registration in every key list, each control flips real
  `auto_sell_now` behaviour (switch, Freeze, Resume, Undo), damaged file, log lines, turn-on push through the real gate, the
  no-`sell_log` tick, and mutation checks that fail when a control is unwired (including the combo-path veto in
  `auto_sell_now`).

ROADMAP: none
