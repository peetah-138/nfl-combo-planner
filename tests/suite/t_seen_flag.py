# CHECK: group=engine
# (#883) The strict overlap read trusts the "seen" flags: ACCT_POS["seen"] (set by a successful positions read in the
# real _fetch_account) and SINGLES["seen"] (set by a full open_singles build). A failed positions read must leave
# the flag unset. Fakes only: no network, no orders.
import os, tempfile, time, importlib.util
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
spec = importlib.util.spec_from_file_location("E", "wahome/engine.py"); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
E.store_open(os.path.join(tempfile.mkdtemp(), "h.db")); E.HERE = tempfile.mkdtemp()
ok = lambda n, c: print(("PASS " if c else "FAIL ") + n)

E.hub_up = lambda: False
kf = os.path.join(tempfile.mkdtemp(), "k.pem"); open(kf, "w").write("x")
E.KEYFILE = kf
E.CFG["kalshi_key_id"] = "fake-key-id"
E.load_private_key = lambda _t: object()
E.account_pages = lambda *a, **k: []
E.account_get = lambda *a, **k: {}
E.note_pots = lambda *a, **k: None
E.acct_cooldown_left = lambda: 0

def run(positions):
    E.ACCT_POS.update(at=0, items=[], seen=False)
    if isinstance(positions, Exception):
        def bad(*a, **k):
            raise positions
        E.all_positions = bad
    else:
        E.all_positions = lambda *a, **k: positions
    try:
        E._fetch_account(fresh=True)
    except Exception:
        pass                                           # only the flag matters here

run([])
ok("a successful positions read (even an empty one) sets ACCT_POS seen", E.ACCT_POS.get("seen") is True)
run(ValueError("kalshi said no"))
ok("a failed positions read leaves ACCT_POS seen unset", not E.ACCT_POS.get("seen"))
ok("a failed positions read caches nothing", E.ACCT_POS["items"] == [] and E.ACCT_POS["at"] == 0)

# the strict overlap read refuses before the first good read, and accepts after it
E.SINGLES.update(at=0, items=[], seen=False); E.ACCT_POS.update(at=0, items=[], seen=False)
try:
    E._overlap_singles(strict=True); refused = False
except RuntimeError:
    refused = True
ok("strict singles read refuses while neither flag is set", refused)
run([])
ok("strict singles read passes after a good positions read", E._overlap_singles(strict=True) == [])

# a full singles build sets SINGLES seen
E.SINGLES.update(at=0, items=[], seen=False); E.ACCT_POS.update(at=time.time(), items=[], seen=False)
E.all_positions = lambda *a, **k: []
try:
    E.open_singles(max_age=0)
except Exception as err:
    print("note: open_singles raised", type(err).__name__)
ok("a full open_singles build sets SINGLES seen", E.SINGLES.get("seen") is True)
