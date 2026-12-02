# CHECK: group=engine
# Two threads starting together must not both migrate an old history file (the CI "history: OperationalError: duplicate
# column name" noise): _ledger_table() hammered from 8 threads against a fresh file whose ledger/sell_log lack the newer
# columns finishes with no error and no "history:" note, every added column present exactly once, the flags set, and the
# other add-column migrations are safe to repeat. A slow table_info read forces the bad interleave. Synthetic file only.
import os, time, tempfile, threading, importlib.util
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
spec = importlib.util.spec_from_file_location("E", "wahome/engine.py"); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
ok = lambda n, c, *why: print(("PASS " if c else "FAIL ") + n + ("" if c or not why else f" {why}"))
E.store_open(os.path.join(tempfile.mkdtemp(), "h.db")); E.HERE = tempfile.mkdtemp()
# an old file: sell_log without live/ask/disc/mins_left/lead/bf_at/bf_n, ledger without nf/n_bought/unit_cost
E.store_x("create table ledger(ticker text primary key, kind text, league text, side text, cost real, back real, fees real, "
          "sold_back real, sell_fees real, n_sold real, status text, opened real, closed real, legs text, outcome text, "
          "held real, seen real)")
E.store_x("create table sell_log(ts real, ticker text, result text, why text, kind text, side text, offer real, cost real, "
          "pays real, frac real, chance real, by text, combo text, outcome text, held real, done real, "
          "primary key(ts, ticker, result))")
E.STORE.pop("ledger_ok", None)
notes, errs = [], []
E.console_note = lambda m: notes.append(str(m))
real_rows = E.store_rows
def slow_rows(sql, args=()):                         # widen the check-then-alter window: every thread reads before any alters
    out = real_rows(sql, args)
    if sql.startswith("pragma table_info"):
        time.sleep(0.05)
    return out
E.store_rows = slow_rows
gate = threading.Barrier(8)
def work():
    try:
        gate.wait(); E._ledger_table()
    except Exception as e:
        errs.append(repr(e))
ths = [threading.Thread(target=work) for _ in range(8)]
[t.start() for t in ths]; [t.join(30) for t in ths]
E.store_rows = real_rows
ok("no thread raised", not errs, errs)
ok("no history error logged", not [n for n in notes if n.startswith("history:")], notes[:3])
for tbl, cols in (("ledger", ("nf", "n_bought", "unit_cost")),
                  ("sell_log", ("live", "ask", "disc", "mins_left", "lead", "bf_at", "bf_n"))):
    names = [r["name"] for r in real_rows(f"pragma table_info({tbl})")]
    ok(f"{tbl}: each new column present exactly once", all(names.count(c) == 1 for c in cols), names)
ok("migration marked done", E.STORE.get("ledger_ok") is True and E.STORE.get("sell_live") and E.STORE.get("sell_ctx") and E.STORE.get("sell_bf"))
ok("the add-column helper ignores a repeat", E._add_column("ledger", "nf", "int") is not None and not [n for n in notes if n.startswith("history:")])
ok("the add-column helper still reports other errors", E._add_column("no_such_table", "x", "int") is None
   and any(n.startswith("history:") for n in notes))
