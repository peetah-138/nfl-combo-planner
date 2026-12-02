# 804: "checked, no change" lines for the silent learner loops

**Section:** Logging (no product behaviour change)

The learner loops only logged when they stepped or errored, so a loop that looked and changed nothing could not be told from a stopped one (#799).
`loop_heartbeat(name, text, now, every=86400)` (engine, beside `learner_health_pass`) writes one plain line, at most once per loop per `every`
seconds in this process (a restart may log one more). It only logs: it touches no file, setting, gate, cap or decision, never raises, and its
texts carry counts and reasons only, never dollar amounts.

- **Full auto lessons** (`fal_tick`, looks every 6 h): "full auto lessons: checked N records, no step (not enough settled bets yet)", at most daily.
- **Learning health** (`learner_health_pass`): "learning health: all N learners on schedule, nothing to report", at most daily, only when the scan finds no issue.
- **Weekly self-tuning** (`knob_tune`): "self-tuning: weekly run done, N groups judged, no change (...)", once per finished run that changed nothing.
- **Sale bar** (`sell_bar_tick`, about daily): "sale bar checked N leagues, no change (not enough finished sales yet)".
- Not added: `ap_chal_pass` and the timing proposal (record-only, already covered by the lessons line).

Test: `tests/suite/t_loop_heartbeat.py`.
