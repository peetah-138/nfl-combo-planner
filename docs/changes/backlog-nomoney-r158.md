# Backlog sweep r158: Results wording and stale roadmap lines (display and docs only)

**Section:** Results page; ROADMAP.md backlog

Wording only on the Results page (`watcher/spa/results.js`), no number, rule or money path changed:
- The paper card is titled "Practice auto-trading" (was "Shadow auto-trading"); it still carries the "paper" tag.
- The Smart Buy preview line says "skipping saved $X" (was "shadow saved $X"). `test_analytics.py` pins the new words.
- The Bet types / Sports tables head their last column "Vs close" (was "CLV"), and the sentence above the table says
  "Vs close" too, matching the "Beat the close" wording on the spreads and totals table.

Docs: these `ROADMAP.md` backlog lines are stale and the release owner can drop them when folding this file. The log
access follow-ups (#378, #379, #380, #528) are all shipped and closed (`CLAUDE.md` "Already done on develop"). The wording
cards #283, #304, #307 and #313 are closed. #246 is closed too (what it left open is recorded in `CLAUDE.md`).
