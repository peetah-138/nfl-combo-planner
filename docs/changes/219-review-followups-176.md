# Review follow-ups (releases 175 and 176 reviews, PRs 1029 and 1031)

**Section:** Selling and hedging (Full auto), Settings wording, Live card. Cleanup only. No new switch, no dollar amounts anywhere in this note.
Existing money-path behaviour is unchanged except where an item below says so.

**Code.**

1. **Safe column adds.** `_chooser_table` adds `acted`, `ev_dd` and `rule_v` through `_add_column` (under the store lock; a duplicate-column race is fine).
2. **The per-game hedge drops a stale cash-out price** (`drop_cash`) before its order, as the other hedge paths do.
3. **Over the pass budget, hedge and double down wait.** In `auto_sell_now` a per-game hedge or double down no longer starts once `AUTO_CASH_BUDGET` seconds
   have passed; nothing is marked as asked, so the next check tries again.
4. **An error after a sent hedge is never silent.** `chooser_hedge_act` tracks that the order may have gone out; any later error goes to
   `_chooser_hedge_unknown`: the bet is marked for a look (no more automatic action on it), a "hedge check" decision is logged (it counts toward the
   daily cap like any unknown outcome) and a phone message goes out, no dollars. Errors before the order stay a quiet "no hedge".
5. **Chooser memory is pruned.** `chooser_line_prune` forgets `MINE["ch_line"]` and `MINE["ch_pick"]` of combos no longer held, every pass.
6. **One writer for the shadow allocation.** `salloc_flush` returns at once in the web app process; only the watcher writes `slate_alloc` (the two built
   different plans and overwrote each other). Reads are untouched.
7. **`salloc_pick` compares by a stable key** (the row key, kept in a set) instead of comparing whole dicts.
8. **Double down fees.** The quote gate passes the order's contract count to `single_fee` (the per-order fee rounds up, so it is never lower than the plain
   fee and the 5 cent margin test is the same or stricter). The recorded price when the gate left no note (`_dd_paid_fallback`) now includes the fee, or is empty.
9. **A non-dict settings file** falls back safely: `load_json_dict` returns `{}` for a list or number, used at every read of the shared settings file.
10. **The "unreadable identity" message** (full-slate identity unknown) now says in plain words what is paused and that it resumes by itself.
11. **Acted rows in the skip set:** already true in `chooser_gate_rows` (the skip set is applied before the acted-row logic); locked by a test.

**Wording.** The chooser Settings lines say whether the Mac is still keeping score (the false "learning is still recorded" is gone when score-keeping is
off) and drop the jargon. The per-game notes are plainer. The full-slate Settings line replaces raw limit names and raw error text (`fs_why_plain`,
display only). The scoreboard and combo detail show Auto-sold early, Cut a loss, Hedged and Bought more instead of the raw chooser labels. The Live card
(`ch_sell`) no longer says "no offer can beat waiting" or a single sell line when the per-game sale is live for that league.

**Deferred (money paths, need their own design and review).** Counting hedge spending in Full auto's spend room; reserving a daily-cap slot for
protective sales (stop-loss, cut, hedge).

Tests: `tests/suite/t_review_followups_176.py` (each item above, with mutants).
