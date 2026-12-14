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
alters, real_add = [], E._add_column                   # (#844) the idempotent add hides a lost lock: count the ALTERs themselves
E._add_column = lambda t, c, y: (alters.append((t, c)), real_add(t, c, y))[1]
gate = threading.Barrier(8)
def work():
    try:
        gate.wait(); E._ledger_table()
    except Exception as e:
        errs.append(repr(e))
ths = [threading.Thread(target=work) for _ in range(8)]
[t.start() for t in ths]; [t.join(30) for t in ths]
E.store_rows = real_rows
E._add_column = real_add
ok("each missing column is ALTERed exactly once across 8 threads", len(alters) == 11 and len(set(alters)) == 11, sorted(alters))
ok("no thread raised", not errs, errs)
ok("no history error logged", not [n for n in notes if n.startswith("history:")], notes[:3])
for tbl, cols in (("ledger", ("nf", "n_bought", "unit_cost")),
                  ("sell_log", ("live", "ask", "disc", "mins_left", "lead", "bf_at", "bf_n", "spring"))):
    names = [r["name"] for r in real_rows(f"pragma table_info({tbl})")]
    ok(f"{tbl}: each new column present exactly once", all(names.count(c) == 1 for c in cols), names)
ok("migration marked done", E.STORE.get("ledger_ok") is True and E.STORE.get("sell_live") and E.STORE.get("sell_ctx") and E.STORE.get("sell_bf"))
ok("the add-column helper ignores a repeat", E._add_column("ledger", "nf", "int") is not None and not [n for n in notes if n.startswith("history:")])
ok("the add-column helper still reports other errors", E._add_column("no_such_table", "x", "int") is None
   and any(n.startswith("history:") for n in notes))

# (#844) a partly failed setup is not "ready": a failed column add leaves ledger_ok unset, is retried only after the wait, then completes
for tbl in ("ledger", "sell_log"):                     # an old file again: rebuild both tables without the new columns
    E.store_x(f"drop table {tbl}")
E.store_x("create table ledger(ticker text primary key, kind text, league text, side text, cost real, back real, fees real, "
          "sold_back real, sell_fees real, n_sold real, status text, opened real, closed real, legs text, outcome text, held real, seen real)")
E.store_x("create table sell_log(ts real, ticker text, result text, why text, kind text, side text, offer real, cost real, "
          "pays real, frac real, chance real, by text, combo text, outcome text, held real, done real, primary key(ts, ticker, result))")
E.STORE.pop("ledger_ok", None); E.STORE.pop("ledger_retry", None)
E._add_column = lambda t, c, y: None if c == "bf_n" else real_add(t, c, y)
E._ledger_table()
ok("a failed column add leaves the ready flag unset", not E.STORE.get("ledger_ok") and E.STORE.get("ledger_retry", 0) > time.time())
def too_soon(t, c, y):
    raise AssertionError("retried too soon")
E._add_column = too_soon
E._ledger_table()
ok("no retry before the wait is over", not E.STORE.get("ledger_ok"))
E._add_column = real_add; E.STORE["ledger_retry"] = 0
E._ledger_table()
ok("the retry completes the setup and sets the flag", E.STORE.get("ledger_ok") is True and E.STORE.get("sell_bf") is True)

# the wait doubles per failure (a permanent failure logs little): fail again after the retry window and check the gap grew
E.STORE.pop("ledger_ok", None); E.STORE.pop("ledger_retry", None); E.STORE.pop("ledger_fails", None)
E._add_column = lambda t, c, y: None if c == "bf_n" else real_add(t, c, y)
E.store_x("drop table sell_log")
E.store_x("create table sell_log(ts real, ticker text, result text, why text, kind text, side text, offer real, cost real, "
          "pays real, frac real, chance real, by text, combo text, outcome text, held real, done real, primary key(ts, ticker, result))")
E._ledger_table(); w1 = E.STORE["ledger_retry"] - time.time()
E.STORE["ledger_retry"] = 0; E._ledger_table(); w2 = E.STORE["ledger_retry"] - time.time()
ok("the retry wait doubles after a repeat failure", w2 > w1 * 1.8 and w2 <= 3600, (w1, w2))
E._add_column = real_add
