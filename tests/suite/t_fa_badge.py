# CHECK: group=engine
# The "Auto" chip's lookup (fa_bought_tickers): a market is marked only when it can be PROVEN full auto bought, from the ledger
# full auto already keeps (written before approving) and the swap chain. Display only: records nothing, touches no order.
import os, tempfile, json, time, importlib.util
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
spec = importlib.util.spec_from_file_location("E", "wahome/engine.py"); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
E.store_open(os.path.join(tempfile.mkdtemp(), "h.db")); E.HERE = tempfile.mkdtemp()
SENT = []
E.kalshi_send = lambda *a, **k: (SENT.append((a, k)) or {})
ok = lambda n, c: print(("PASS " if c else "FAIL ") + n)
now = time.time()
DAY = E._panel_day(now)
E._panel_table()


def single(i, t, state="bought", **kw):
    return dict({"id": i, "kind": "single", "state": state, "legs": [{"ticker": t}], "bought_at": now}, **kw)


def combo(i, m, state="bought", **kw):
    return dict({"id": i, "kind": "combo", "state": state, "market": m, "legs": [{"ticker": "X"}], "bought_at": now}, **kw)


def seed(items, ledger):
    E.store_x("delete from panel", ())
    E.store_x("insert into panel(day, mode, ts, status, body) values(?,?,?,?,?)", (DAY, "real", now, "approved", json.dumps({"at": now, "items": items})))
    try:
        os.remove(E._fa_path())
    except OSError:
        pass
    if ledger is not None:
        open(E._fa_path(), "w").write(json.dumps({"on": True, "bets": {f"{DAY}|{k}": {"at": now} for k in ledger}}))


def look():
    return E.fa_bought_tickers(fresh=True)


seed([single("a", "KXNBAGAME-A"), combo("b", "KXMVE-B"), single("c", "KXNBAGAME-C")], ["a", "b"])
ok("ledger bets that were bought are marked (single and combo), others are not", look() == frozenset({"KXNBAGAME-A", "KXMVE-B"}))
seed([single("a", "KXNBAGAME-A", state="scheduled"), single("c", "KXNBAGAME-C")], ["a"])
ok("a ledger bet that was never bought is not marked", look() == frozenset())
seed([single("a", "KXNBAGAME-A"), single("s", "KXNBAGAME-S", swap_of="a"), single("s2", "KXNBAGAME-S2", swap_of="s"), single("z", "KXNBAGAME-Z", swap_of="nope")], ["a"])
ok("a swap of a full-auto bet (and a swap of that swap) is marked, an unrelated swap is not", look() == frozenset({"KXNBAGAME-A", "KXNBAGAME-S", "KXNBAGAME-S2"}))
seed([single("a", "KXNBAGAME-A"), single("h", "KXNBAGAME-A")], ["a"])
ok("a market that was also bought another way is left unmarked (never guess)", look() == frozenset())
seed([single("a", "KXNBAGAME-A")], None)
ok("no ledger file: nothing marked (old bets are never guessed)", look() == frozenset())
seed([single("a", "KXNBAGAME-A")], [])
ok("an empty ledger: nothing marked", look() == frozenset())
seed([single("a", "KXNBAGAME-A")], ["a"])
open(E._fa_path(), "w").write("{not json")
ok("an unreadable ledger marks nothing and never raises", look() == frozenset())
seed([single("a", "KXNBAGAME-A")], ["a"])
first = look()
E.store_x("delete from panel", ())
ok("the answer is kept briefly (cache) and fresh=True re-reads", E.fa_bought_tickers() == first and look() == frozenset())
ok("it never sent anything to Kalshi", not SENT)
