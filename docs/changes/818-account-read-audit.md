# #818: the failed account read fails closed everywhere (audit, one small fix)

Since #767 a failed account read comes back as `(None, None, note)` instead of an error. Every place that reads the
account was checked to see what it does with that. All money gates already refuse. One gap was found and closed.

## Fixed (skip-only, never buys more)
- Full auto's extras overlap check (`_fa_overlap_ok`) asked `overlap_games`, which answers "nothing is over the line"
  when the account cannot be read. So with no readable account an extra passed the overlap guard. It now needs a
  readable account first: the account is read once per pass (`_fa_account_ok`, which calls `cap_bets()`), and if it can't be read every extra is left out with one log line. Other checks (size, cap, balance) already
  refused such a buy; this makes the overlap guard honest too.

## Audit (function, what it does with the failure tuple)
| Caller | Verdict |
| --- | --- |
| `cap_bets` and its users (`week_spend`, `cap_combo_spend`, `manual_cap`, `single_cap_block`, `killer_exposure`) | OK: raises CapUnknown, no buy |
| `killer_act` | OK: unreadable spend = skip |
| `maker_pass` (standing orders) | OK: posts nothing, retries later |
| `sizing_base` and users (`build_panel`, `panel_approve`, `base_unread`) | OK: no base, draft marked guess, approved bets hold |
| `_overlap_base` / `killer_overlap` | OK: no base, deal skipped |
| `_fa_overlap_ok` (full-auto extras) | FIXED |
| `autosell_pass`, loss-cut retry, cash-out retry | OK: sells stop with "account unreadable", no crash, nothing sent |
| `results_page`, `mine_page`, record page, diagnostics, `week_spend_shown`, `edge_stats`, `this_week` | OK: display only, show the note |
| watcher: report, standing-orders pre-warm, owned_sets, results work, sell details, hub "account" op, start-up loop | OK: read-only or result ignored; money gates re-check |

Sells and guard exits never need the balance, so they keep working as designed. Test: `t_acct_failclosed.py` feeds
the failure tuple into every engine caller in one table.
