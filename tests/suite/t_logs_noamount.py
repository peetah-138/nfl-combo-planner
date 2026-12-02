# CHECK: group=engine
"""#794: console log lines carry the fact, never a dollar amount or raw exception text (hedge_honest_rows, the pot
balance line, the insufficient_balance line, the watcher's start-up Kalshi line). Fake numbers only."""
import sys, re
sys.path.insert(0, "stub"); sys.path.insert(0, "run")
import nfl_combo_planner as M
ok = lambda n, c: print(("PASS " if c else "FAIL ") + n)
LOGS = []
M.print = lambda *a, **k: LOGS.append(" ".join(str(x) for x in a))

# hedge_honest_rows: an error logs its type only (the message can carry numbers)
M.STORE["db"] = True


def boom():
    raise ValueError("ledger row 12345.67 balance 999.99")


M._ledger_table = boom
rows, skipped = M.hedge_honest_rows()
ok("hedge_honest_rows still fails closed (no rows)", rows == [] and skipped == 0)
line = next((x for x in LOGS if x.startswith("hedge honest rows")), "")
ok("its log line names the error type and nothing else", "ValueError" in line and "12345" not in line
   and "999" not in line and "ledger" not in line)

# the pot balance line: which pots, never amounts
LOGS.clear()
M.ACCT_POTS["logged"] = ""
M.note_pots({"balance": 12345, "balance_dollars": "123.4500",
             "balance_breakdown": [{"exchange_index": 0, "balance": "100.0000"}, {"exchange_index": 1, "balance": "23.4500"}]})
pl = [x for x in LOGS if "balance by pot" in x]
ok("the pot line is logged once, with the pots and no amount",
   len(pl) == 1 and "index 0" in pl[0] and "index 1" in pl[0] and "$" not in pl[0] and not re.search(r"\d{3}", pl[0]))
ok("Settings still gets the numbers", M.kalshi_pots() is not None and M.ACCT_POTS["total"] == 123.45)

# the sources: no amount helper on these lines
src = open(M.__file__).read()
ok("insufficient_balance line has no amounts", "insufficient_balance: this market" in src
   and not re.search(r'print\(f"insufficient_balance:[^\n]*_usd', src))
ok("pot move log lines have no amounts", not re.search(r'print\(f"pot move[^\n]*_usd', src))
w = open("wtest/combo_watcher.py").read()
ok("watcher start-up line names no balance amount", "balance ${balance" not in w and "Kalshi OK:" in w)

# (#823) the phone pot move line says a move was requested, nothing else; results rebuild logs the error type only
pm = [ln.split("#")[0] for ln in w.splitlines() if "phone pot move" in ln]
ok("phone pot move log line has no amount, pot or request fields", len(pm) == 1 and not re.search(r"amount|frm|\"to\"|req\.get", pm[0]))
rb = [ln.split("#")[0] for ln in w.splitlines() if '"results rebuild:"' in ln]
ok("results rebuild log prints the error type, not its text", len(rb) == 1 and "type(err).__name__" in rb[0] and ", err)" not in rb[0])
