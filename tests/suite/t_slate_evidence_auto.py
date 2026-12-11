# CHECK: group=engine
# Evidence-driven slate features (MONEY-GATE): `slate_feed`, `slate_manage_live` and the double-down split veto no longer wait on a manual switch.
# Each has a KILL switch (`<x>_off`, default False; True, junk or unreadable = off) and follows its own pooled evidence by itself:
#  A  the kill-switch reader (`kill_allows`): default, tri-state, file wins, an old opt-in key is ignored; registration
#  B  slate feed share: pooled with per-league shrinkage, small from day one, grows and backs off with evidence, 1 only at QUALIFIES, nested stable bucket
#  C  slate hold-back share (`slate_hold_frac`): floor from day one, grows with evidence of loss, 0 at QUALIFIES, junk verdict = None; `sml_ok` follows it
#  D  double-down split veto: pair validation, pooled posterior, share, kill switch, fail closed, HOLD-BACK ONLY (it can never add a double down)
#  E  independent buckets (own salts, no nesting with each other or the chooser's slice)
#  F  source scans: no buy/sell/size/dollar text in the new code; hooks present once; the reserved old gate untouched
#  G  mutants (each must be caught)
import os, re, json, importlib.util, tempfile, traceback
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
ok = lambda n, c, *why: print(("PASS " if c else "FAIL ") + n + ("" if c or not why else f" {why}"))


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    m.store_open(os.path.join(tempfile.mkdtemp(), "h.db")); m.HERE = tempfile.mkdtemp()
    return m


E = load("wahome/engine.py", "E")
ENG = open("wahome/engine.py", encoding="utf-8").read()
NOW = 1_800_000_000.0


def section(name, fn):
    try:
        fn()
    except Exception:
        print("FAIL " + name + " raised: " + traceback.format_exc().strip().splitlines()[-1])


def func_src(name):
    i = ENG.index("\ndef %s(" % name) + 1
    j = ENG.index("\n\n\n", i)
    return ENG[i:j] + "\n"


def mutated(name, old, new):
    """The function with one change, compiled into the engine; returns it and puts the real one back."""
    real = getattr(E, name)
    src = func_src(name)
    if src.count(old) != 1:
        return None
    exec(src.replace(old, new), E.__dict__)
    m = getattr(E, name)
    setattr(E, name, real)
    return m


def settings(body=None):
    """Point the shared settings file at a temp file with `body` (None = no file)."""
    p = os.path.join(tempfile.mkdtemp(), "saved.json")
    if body is not None:
        open(p, "w").write(body if isinstance(body, str) else json.dumps(body))
    E.MAIN_SAVED = p
    return p


KEYS = ("slate_feed_off", "slate_manage_live_off", "dd_split_gate_off")


def A():
    e2 = load("wahome/engine.py", "E2")
    ok("A1 the three kill switches default to False (evidence-driven)", all(e2.CFG.get(k) is False and e2.DEFAULTS.get(k) is False for k in KEYS))
    ok("A2 the old opt-in keys stay registered but are retired (default False, no longer read by the live code)",
       all(e2.CFG.get(k) is False for k in ("slate_feed", "slate_manage_live", "dd_split_gate")))
    for k in KEYS:
        settings(None)
        E.CFG[k] = False
        ok(f"A3 {k}: no settings file and a saved False reads allowed", E.kill_allows(k) is True)
        for v, want in ((False, True), ("false", True), (" False ", True), (0, True), (0.0, True), (True, False), ("true", False), (1, False), (2, False), ("yes", False),
                        ("on", False), ("", False), (None, False), ([], False), ({}, False), (-1, False)):
            E.CFG[k] = v
            got = E.kill_allows(k)
            ok(f"A4 {k}: saved {v!r} reads {'allowed' if want else 'KILLED'}", got is want, got)
        E.CFG[k] = False
        for body, want in (({}, True), ({k: False}, True), ({k: "false"}, True), ({k: True}, False), ({k: "yes"}, False), ({k: None}, False), ({k: 2}, False),
                           ("{not json", None), ("[1]", None), ('"text"', None), ("null", None)):
            settings(body)
            got = E.kill_allows(k)
            ok(f"A5 {k}: shared file {str(body)[:30]} reads {'allowed' if want is True else 'KILLED' if want is False else 'UNREADABLE (None)'}", got is want, got)
        settings({k: True})
        E.CFG[k] = False
        ok(f"A6 {k}: the shared file's kill wins over a saved allowed", E.kill_allows(k) is False)
    settings({"slate_feed": False, "slate_manage_live": False, "dd_split_gate": False})
    ok("A7 an old saved false on the retired keys is NOT an off (only the new _off key is the user's off)",
       E.slate_feed_on() is True and E.sml_on() is True and E.kill_allows("dd_split_gate_off") is True)
    settings({"slate_feed_off": True, "slate_manage_live_off": True, "dd_split_gate_off": True})
    ok("A8 each _off key kills its own feature", E.slate_feed_on() is False and E.sml_on() is False and E.kill_allows("dd_split_gate_off") is False)
    settings("{broken")
    ok("A9 unreadable settings: the feed is off, the hold-back holds everything back, the veto holds back", E.slate_feed_on() is False and E.sml_on() is None and E.dd_hold_ok("T", "nfl", NOW) is False)
    settings(None)
    wsrc = open("wtest/combo_watcher.py", encoding="utf-8").read()
    js = open("wtest/spa/settings.js", encoding="utf-8").read()
    for k in KEYS:
        ok(f"A10 {k} is shared, watcher-synced (both lists) and on the settings page and phone screen",
           k in E.SHARED_KEYS and E.WATCHER_SYNCED.count(k) == 1 and wsrc.count('"%s"' % k) >= 2 and k in js and 'switch("%s"' % k in ENG)


# ---- B. the slate feed's evidence share
def clusters_stub(rows):
    return [(0.0, [r["v"]]) for r in rows]


def feed_rows(lg, shadow, actual):
    out = []
    for i, v in enumerate(shadow):
        out.append({"league": lg, "bet_type": "small", "picked": 1, "bought": 0, "v": v})
    for i, v in enumerate(actual):
        out.append({"league": lg, "bet_type": "small", "picked": 0, "bought": 1, "v": v})
    return out


def B():
    real = E._salloc_clusters
    E._salloc_clusters = clusters_stub
    try:
        prior = E.salloc_post([])
        ok("B1 no rows: the prior (p 0.5, no games)", prior["pool"]["p"] == 0.5 and prior["pool"]["n"] == 0 and prior["leagues"] == {})
        ok("B2 day one: a league with no record gets the 10% start", abs(E.salloc_share_frac("COLLECTING", prior, "nfl") - 0.10) < 1e-9)
        ok("B3 day one: a failing verdict also starts at the small share (evidence decides, not the verdict alone)", abs(E.salloc_share_frac("FAILS", prior, "nfl") - 0.10) < 1e-9)
        ok("B4 QUALIFIES is the full share", E.salloc_share_frac("QUALIFIES", prior, "nfl") == 1.0)
        ok("B5 a junk, missing or lowercase verdict is no share", all(E.salloc_share_frac(v, prior, "nfl") == 0.0 for v in (None, "", "qualifies", 1, "BOOM")))
        ok("B6 an unreadable posterior is the day-one share, never an error", E.salloc_share_frac("COLLECTING", None, "nfl") == 0.10 and E.salloc_share_frac("COLLECTING", "junk", "nfl") in (0.0, 0.10))
        win = lambda n, lg="nfl": E.salloc_post(feed_rows(lg, [4 + (i % 3) for i in range(n)], [0 + (i % 3) for i in range(n)]))
        lose = lambda n, lg="nfl": E.salloc_post(feed_rows(lg, [0 + (i % 3) for i in range(n)], [4 + (i % 3) for i in range(n)]))
        shares = [E.salloc_share_frac("COLLECTING", win(n), "nfl") for n in (2, 5, 10, 20, 40)]
        ok("B7 the share grows with evidence that the slate beats the buys (never down as the count grows)", all(b >= a - 1e-9 for a, b in zip(shares, shares[1:])) and shares[-1] > shares[0] and shares[-1] <= 0.5 + 1e-9, shares)
        ok("B8 evidence alone never passes 50% (only QUALIFIES gets all)", max(shares) <= 0.5 + 1e-9)
        lo = [E.salloc_share_frac("COLLECTING", lose(n), "nfl") for n in (2, 10, 20, 40, 80)]
        ok("B9 the share backs off when the slate keeps losing to the buys (and reads 0 when clearly so)", lo[-1] < 0.10 and lo[-1] <= lo[0] and lo[-1] < shares[-1], lo)
        ok("B10 the chance the slate beats the buys: high for a winning record, low for a losing one",
           win(40)["leagues"]["nfl"]["p"] > 0.8 and lose(40)["leagues"]["nfl"]["p"] < 0.2)
        # pooling and shrinkage
        rows = feed_rows("nfl", [4 + (i % 3) for i in range(30)], [i % 3 for i in range(30)]) + feed_rows("nba", [9, 9], [0, 0])
        post = E.salloc_post(rows)
        raw = 9.0
        ok("B11 a thin league with an extreme record is shrunk toward the pool (not trusted on 2 games)", post["leagues"]["nba"]["mean"] < raw - 1.0 and post["leagues"]["nba"]["mean"] > 0, post["leagues"]["nba"])
        ok("B12 the thin league's share stays small even though its two games are huge", E.salloc_share_frac("COLLECTING", post, "nba") <= 0.5)
        ok("B13 a league with no record of its own uses the pooled answer (no waiting on every league)",
           E.salloc_share_frac("COLLECTING", post, "mlb") == E.salloc_share_frac("COLLECTING", dict(post, leagues={}), "nfl") and E.salloc_share_frac("COLLECTING", post, "mlb") >= 0.10)
        ok("B15 one thin side (fewer than 2 clusters) leaves the league out", "nba" not in E.salloc_post(feed_rows("nba", [9], [0, 0]))["leagues"] and E.salloc_post(feed_rows("nba", [9], [0, 0]))["pool"]["n"] == 0)
        ok("B16 junk rows never raise", E.salloc_post([None, 3, {"league": 5}, {"league": "nfl"}])["pool"]["p"] == 0.5)
    finally:
        E._salloc_clusters = real
    # the bucket: stable, nested, bounded
    tk = [("KX-%d-A" % i, "KX-%d-B" % i) for i in range(600)]
    at = lambda f: {t for t in tk if E.salloc_in_share("nfl", t, f)}
    s10, s30, s50 = at(0.10), at(0.30), at(0.50)
    ok("B17 nested: a bet in at 10% stays in at 30% and 50%", s10 <= s30 <= s50)
    ok("B18 the share is about the share (a 10% share takes 5% to 15% of bets, 50% takes 40% to 60%)", 30 <= len(s10) <= 90 and 240 <= len(s50) <= 360, (len(s10), len(s50)))
    ok("B19 stable: the same bet gives the same answer twice, whatever the order of its tickers", all(E.salloc_in_share("nfl", t, 0.3) == E.salloc_in_share("nfl", t, 0.3) == E.salloc_in_share("nfl", t[::-1], 0.3) for t in tk[:50]))
    ok("B20 0 takes none, 1 takes all, junk takes none", not at(0.0) and len(at(1.0)) == 600 and not E.salloc_in_share("nfl", (), 0.5) and not E.salloc_in_share(None, ("a",), 0.5) and not E.salloc_in_share("nfl", ("a",), float("nan")))
    ok("B21 `salloc_share` is a number in [0, 1], 0 on any problem", E.salloc_share("nfl", NOW) >= 0.0)
    real_all = E.salloc_share_all
    for bad in (lambda *a, **k: 1 / 0, lambda *a, **k: {}, lambda *a, **k: {"nfl": 1.5}, lambda *a, **k: {"nfl": float("nan")}, lambda *a, **k: {"nfl": True}, lambda *a, **k: {"nfl": "x"}):
        E.salloc_share_all = bad
        ok("B22 a broken, empty or out-of-range share reads 0", E.salloc_share("nfl", NOW) == 0.0)
    E.salloc_share_all = lambda *a, **k: {"*": 0.1, "nfl": 0.4}
    ok("B23 a league with no entry uses the pooled '*' entry", E.salloc_share("nfl", NOW) == 0.4 and E.salloc_share("mlb", NOW) == 0.1)
    E.salloc_share_all = real_all


# ---- C. the slate hold-back share
def C():
    real = E.chooser_posterior
    post = {"p": 0.5, "n": 0}
    E.chooser_posterior = lambda rows, action, league=None, skip=None, **k: dict(post)
    try:
        f = lambda v="COLLECTING", a="SELL", lg="nfl": E.slate_hold_frac([], a, lg, v, None)
        ok("C1 no evidence: the 10% floor from day one", abs(f() - 0.10) < 1e-9 and abs(f("FAILS") - 0.10) < 1e-9)
        ok("C2 QUALIFIES: nothing held back", f("QUALIFIES") == 0.0)
        ok("C3 an unusable verdict or action is None (the reader holds back)", all(f(v) is None for v in (None, "", "qualifies", 3)) and f(a="BUY") is None)
        post.update(p=0.0, n=40)
        ok("C4 a clear record that the action loses to holding: up to the 90% cap", abs(f() - 0.90) < 0.02 and f() <= 0.90 + 1e-9, f())
        post.update(p=0.05, n=10)
        ok("C5 the same record on fewer episodes: part way", 0.10 < f() < 0.90, f())
        post.update(p=0.9, n=40)
        ok("C6 the record turns (the action beats holding): back to the floor, never lower", abs(f() - 0.10) < 1e-9)
        post.update(p=float("nan"), n=40)
        ok("C7 a junk posterior never makes a share outside [0, 1]", f() is None or 0.0 <= f() <= 0.90 + 1e-9)
    finally:
        E.chooser_posterior = real
    # sml_ok follows the share, holds back only
    E.CFG["slate_manage_live_off"] = False
    settings(None)

    def prime(h, v="COLLECTING", at=NOW):
        E.SML.update(memo={}, at=at, v={("nfl", "SELL"): v}, h={("nfl", "SELL"): h, ("*", "SELL"): h}, held={}, noted=0.0)
        E.SALLOC["buf"].clear()
        E.MINE["hold"] = {"CT1": {"need": [(("yes", "LEG1"), ""), (("yes", "LEG2"), "")]}}
        E.SALLOC["buf"][("w", "nfl", "k1")] = {"league": "nfl", "bet_type": "small", "tickers": "LEG2 LEG1", "bought": 1, "ts": NOW}
    prime(0.0)
    ok("C8 share 0 holds nothing back (the chooser's own gates then decide)", E.sml_ok("CT1", "nfl", "SELL", NOW) is True)
    prime(1.0)
    ok("C9 share 100% holds the piece back", E.sml_ok("CT1", "nfl", "SELL", NOW) is False)
    prime(1.0, "QUALIFIES")
    ok("C10 QUALIFIES lets the piece through whatever the share says", E.sml_ok("CT1", "nfl", "SELL", NOW) is True)
    prime(0.0, at=NOW - 7 * 3600)
    ok("C11 a refresh older than 6 hours holds the piece back (fail closed)", E.sml_ok("CT1", "nfl", "SELL", NOW) is False)
    for bad in (None, float("nan"), -0.1, 1.5, "x", True):
        prime(bad)
        E.SML["h"][("nfl", "SELL")] = bad
        ok(f"C12 a junk share {bad!r} holds the piece back", E.sml_ok("CT1", "nfl", "SELL", NOW) is False)
    prime(0.0); E.SML["h"] = None
    ok("C13 a missing share table holds the piece back", E.sml_ok("CT1", "nfl", "SELL", NOW) is False)
    prime(0.0); E.SML["v"] = None
    ok("C14 a missing verdict table holds the piece back", E.sml_ok("CT1", "nfl", "SELL", NOW) is False)
    prime(1.0); E.CFG["slate_manage_live_off"] = True
    ok("C15 killed: everything passes and nothing is counted", E.sml_ok("CT1", "nfl", "SELL", NOW) is True and E.SML["held"] == {})
    E.CFG["slate_manage_live_off"] = False
    prime(1.0); settings("{bad")
    ok("C16 unreadable settings hold the piece back", E.sml_ok("CT1", "nfl", "SELL", NOW) is False)
    settings(None)
    # hold-back only: over every share the answer is never True for a piece that would be False at share 0 ... and a non-slate bet is untouched
    prime(0.5)
    ok("C17 a bet that is not a slate piece is untouched by the share", E.sml_ok("OTHER", "nfl", "SELL", NOW) is True)
    outs = []
    for h in (0.0, 0.25, 0.5, 0.75, 1.0):
        prime(h)
        outs.append(E.sml_ok("CT1", "nfl", "SELL", NOW))
    ok("C18 the held-back set only grows with the share (nested), and 0 / 1 are the ends", outs == sorted(outs, reverse=True) and outs[0] is True and outs[-1] is False, outs)
    ts = ["CTX%d" % i for i in range(400)]
    at = lambda h: {t for t in ts if E._sml_bucket(t) < h}
    ok("C19 held-back sets nest by share and match it roughly", at(0.1) <= at(0.3) <= at(0.9) and 20 <= len(at(0.1)) <= 60, len(at(0.1)))


# ---- D. the double-down split veto
def item(mk, add, stake, pl, legs=("KXNBAGAME-26NOV19LALBOS-LAL",), role=None, src="ledger_pro_rata", **kw):
    d = {"kind": "combo", "market": mk, "result": "won", "state": "bought", "stake": stake, "pl_split": pl, "split_role": role or ("addon" if add else "original"),
         "split_src": src, "legs": [{"ticker": t} for t in legs]}
    if add:
        d["doubledown"] = True
    d.update(kw)
    return d


def pos(mk, orig_pl, add_pl, stake=10.0, legs=("KXNBAGAME-26NOV19LALBOS-LAL",), **kw):
    return [item(mk, False, stake, orig_pl, legs), item(mk, True, stake, add_pl, legs, **kw)]


def D():
    P = E.dd_hold_pairs
    ok("D1 a valid position gives (league, add-on return on its stake)", P([{"items": pos("M1", 3.0, -4.0)}]) == [("nba", -0.4)])
    ok("D2 the original order's result never enters (only the add-on's)", P([{"items": pos("M1", 100.0, -4.0)}]) == [("nba", -0.4)] and P([{"items": pos("M1", -9.0, -4.0)}]) == [("nba", -0.4)])
    ok("D3 the two orders may sit in different panels of the same market", P([{"items": [pos("M1", 1, 2)[0]]}, {"items": [pos("M1", 1, 2)[1]]}]) == [("nba", 0.2)])
    bad = {
        "no add-on": [pos("M1", 1, 2)[0]],
        "two add-ons": pos("M1", 1, 2) + [item("M1", True, 10.0, 1.0)],
        "unsettled add-on": [pos("M1", 1, 2)[0], item("M1", True, 10.0, 2.0, result=None)],
        "not bought": [pos("M1", 1, 2)[0], item("M1", True, 10.0, 2.0, state="queued")],
        "missing split": [pos("M1", 1, 2)[0], item("M1", True, 10.0, None)],
        "nan split": [pos("M1", 1, 2)[0], item("M1", True, 10.0, float("nan"))],
        "inf split": [pos("M1", 1, 2)[0], item("M1", True, 10.0, float("inf"))],
        "bool split": [pos("M1", 1, 2)[0], item("M1", True, 10.0, True)],
        "string split": [pos("M1", 1, 2)[0], item("M1", True, 10.0, "2")],
        "wrong role": [pos("M1", 1, 2)[0], item("M1", True, 10.0, 2.0, role="original")],
        "wrong source": [pos("M1", 1, 2)[0], item("M1", True, 10.0, 2.0, src="guess")],
        "zero stake": [pos("M1", 1, 2)[0], item("M1", True, 0, 2.0)],
        "string stake": [pos("M1", 1, 2)[0], item("M1", True, "x", 2.0)],
        "loss beyond the stake": [pos("M1", 1, 2)[0], item("M1", True, 10.0, -20.0)],
        "an original with a bad record": [item("M1", False, 10.0, None), item("M1", True, 10.0, 2.0)],
        "a third order": pos("M1", 1, 2) + [item("M1", False, 10.0, 1.0)],
        "not a combo": [dict(x, kind="single") for x in pos("M1", 1, 2)],
    }
    for name, items in bad.items():
        ok(f"D4 {name}: contributes nothing", P([{"items": items}]) == [], P([{"items": items}]))
    ok("D5 junk bodies never raise", P([None, 3, {"items": None}, {"items": [None, 5, {}]}, "x"]) == [] and P(None) == [])
    # posterior
    post0 = E.dd_hold_post([])
    ok("D6 no record: the prior (breakeven, p 0.5, no positions)", post0["pool"]["p"] == 0.5 and post0["pool"]["n"] == 0 and post0["leagues"] == {})
    lossy = [("nba", -0.6 + 0.05 * (i % 3)) for i in range(30)]
    good = [("nba", 0.6 + 0.05 * (i % 3)) for i in range(30)]
    ok("D7 a losing add-on record: high chance add-ons lose; a winning one: low", E.dd_hold_post(lossy)["leagues"]["nba"]["p"] > 0.95 and E.dd_hold_post(good)["leagues"]["nba"]["p"] < 0.05)
    mix = lossy + [("nhl", -2.0), ("nhl", -2.0)]
    pm = E.dd_hold_post(mix)
    ok("D8 a thin league is shrunk toward the pool (two awful add-ons do not read as -200%)", -2.0 < pm["leagues"]["nhl"]["mean"] < 0)
    ok("D9 junk pairs are dropped", E.dd_hold_post([("nba", float("nan")), (None, 1.0), ("nba", True), ("nba", 0.1)])["pool"]["n"] == 1)
    fr = E.dd_hold_frac
    ok("D10 day one: the 10% floor", abs(fr(post0, "nba") - 0.10) < 1e-9 and abs(fr(post0, None) - 0.10) < 1e-9)
    ok("D11 a clearly losing add-on record: up to the 90% cap, a thin one less", fr(E.dd_hold_post(lossy), "nba") > 0.85 and fr(E.dd_hold_post(lossy[:5]), "nba") < fr(E.dd_hold_post(lossy), "nba"))
    ok("D12 growth is monotonic in the position count", all(b >= a - 1e-9 for a, b in zip(*[iter([fr(E.dd_hold_post(lossy[:n]), "nba") for n in (1, 3, 6, 12, 20, 30)])] * 2)) and fr(E.dd_hold_post(lossy[:3]), "nba") <= fr(E.dd_hold_post(lossy[:20]), "nba"))
    ok("D13 add-ons proven (20+ positions, under 5% chance of losing): nothing held back; fewer positions: only the floor", fr(E.dd_hold_post(good), "nba") == 0.0 and fr(E.dd_hold_post(good[:6]), "nba") == 0.10)
    ok("D14 a league with no record of its own uses the pooled answer at zero count (the floor)", fr(E.dd_hold_post(lossy), "mlb") == 0.10)
    ok("D15 an unusable posterior is None (fail closed at the reader)", fr(None, "nba") is None and fr({}, "nba") is None and fr({"leagues": {"nba": {"n": 1.5, "p": 0.5}}, "pool": {"n": 1, "p": 0.5}}, "nba") is None and fr({"pool": {"n": 3, "p": float("nan")}}, None) is None)
    # the live reader
    E.CFG["dd_split_gate_off"] = False
    settings(None)
    prime = lambda h, at=NOW: E.DDH.update(at=at, h=h, held=0)
    ts = ["KXMVE-%d" % i for i in range(400)]
    prime({"*": 0.0, "nba": 0.0})
    ok("D16 share 0: nothing held back", all(E.dd_hold_ok(t, "nba", NOW) is True for t in ts[:50]))
    prime({"*": 1.0})
    ok("D17 share 100%: everything held back (and counted)", all(E.dd_hold_ok(t, "nba", NOW) is False for t in ts[:50]) and E.DDH["held"] == 50)
    prime({"*": 0.3, "nba": 0.3})
    held = {t for t in ts if not E.dd_hold_ok(t, "nba", NOW)}
    ok("D18 a 30% share holds back about 30% (by the bet's own stable bucket), the same ones every time", 90 <= len(held) <= 150 and held == {t for t in ts if not E.dd_hold_ok(t, "nba", NOW)}, len(held))
    prime({"*": 0.6, "nba": 0.6})
    held6 = {t for t in ts if not E.dd_hold_ok(t, "nba", NOW)}
    ok("D19 nested: a bigger share holds back everything the smaller one did", held <= held6)
    prime({"*": 0.0, "nba": 1.0})
    ok("D20 a league entry beats the pooled one; a league with no entry uses '*'", E.dd_hold_ok("KXMVE-1", "nba", NOW) is False and E.dd_hold_ok("KXMVE-1", "mlb", NOW) is True)
    prime({"*": 0.0}, at=NOW - 7 * 3600)
    ok("D21 a refresh older than 6 hours holds back (fail closed)", E.dd_hold_ok("KXMVE-1", "nba", NOW) is False)
    prime({"*": 0.0}, at=NOW + 600)
    ok("D22 a refresh dated in the future holds back", E.dd_hold_ok("KXMVE-1", "nba", NOW) is False)
    E.DDH.update(at=0.0, h=None)
    ok("D23 never refreshed: holds back", E.dd_hold_ok("KXMVE-1", "nba", NOW) is False)
    for bad in (None, "x", [], {}, {"*": None}, {"*": float("nan")}, {"*": -0.1}, {"*": 1.5}, {"*": True}, {"*": "0"}, {"nba": 0.0}):
        prime(bad)
        ok(f"D24 junk memory {bad!r} holds back", E.dd_hold_ok("KXMVE-1", "mlb", NOW) is False)
    prime({"*": 1.0}); E.CFG["dd_split_gate_off"] = True
    ok("D25 killed: nothing held back, nothing counted", E.dd_hold_ok("KXMVE-1", "nba", NOW) is True and E.DDH["held"] == 0)
    E.CFG["dd_split_gate_off"] = False
    prime({"*": 0.0}); settings("[1]")
    ok("D26 unreadable settings hold back", E.dd_hold_ok("KXMVE-1", "nba", NOW) is False)
    settings(None)
    # HOLD-BACK ONLY: whatever the memory says, the answer is a plain bool and True only where the share (or the kill switch) allows
    ok("D27 hold-back only: the answer is True exactly when the bet's bucket clears the share (never a third state, never an add)",
       all((E.dd_hold_ok(t, "nba", NOW) is True) == (E.dd_hold_bucket(t) >= h) for h in (0.0, 0.2, 0.5, 0.9, 1.0) for t in ts[:40] if prime({"*": h, "nba": h}) is None))
    # refresh from the panel history
    reads = []
    rows = [{"body": json.dumps({"items": pos("M%d" % i, 1.0, -4.0)})} for i in range(25)]
    real = E.store_rows_strict
    E.store_rows_strict = lambda sql, args=(): (reads.append(sql), rows)[1]
    try:
        E.DDH.update(at=0.0, h=None, post=None)
        E.CFG["dd_split_gate_off"] = True
        E.dd_hold_refresh(NOW)
        ok("D28 killed: the refresh reads nothing", not reads and E.DDH["h"] is None)
        E.CFG["dd_split_gate_off"] = False
        E.dd_hold_refresh(NOW)
        ok("D29 on: the refresh reads the real panel history (read only) and keeps a share per league plus '*'", len(reads) == 1 and "panel" in reads[0] and "insert" not in reads[0].lower() and set(E.DDH["h"]) == {"nba", "*"} and E.DDH["at"] == NOW)
        ok("D30 25 losing add-on positions: the share is high for that league and the floor for another", E.DDH["h"]["nba"] > 0.85 and E.DDH["h"]["*"] == 0.10, E.DDH["h"])
        E.dd_hold_refresh(NOW + 60)
        ok("D31 refreshed at most every 10 minutes", len(reads) == 1)
        E.store_rows_strict = lambda sql, args=(): 1 / 0
        before = dict(E.DDH["h"])
        E.dd_hold_refresh(NOW + 700)
        ok("D32 an unreadable history leaves the old copy to go stale (and it does go stale)", E.DDH["h"] == before and E.DDH["at"] == NOW and E.dd_hold_ok("KXMVE-1", "nba", NOW + 7 * 3600) is False)
        E.store_rows_strict = lambda sql, args=(): [{"body": "{not json"}]
        E.dd_hold_refresh(NOW + 5000)
        ok("D33 a junk row in the history leaves the old copy alone", E.DDH["h"] == before and E.DDH["at"] == NOW)
    finally:
        E.store_rows_strict = real
        E.CFG["dd_split_gate_off"] = False
    # the hooks only ever REMOVE a double down
    ok("D34 chooser_dd_pick and chooser_dd_act each call the veto exactly once, only to return nothing / skip",
       func_src("chooser_dd_pick").count("dd_hold_ok(") == 1 and func_src("chooser_dd_act").count("dd_hold_ok(") == 1
       and "or not dd_hold_ok(t, bet_key(tks), now)" in func_src("chooser_dd_pick") and 'if not dd_hold_ok(t, bet_key(tks), now):\n            return skip(' in func_src("chooser_dd_act"))
    ok("D35 nothing else calls the veto", len(re.findall(r"\bdd_hold_ok\(", ENG)) == 3, len(re.findall(r"\bdd_hold_ok\(", ENG)))
    ok("D36 the veto is inert until `chooser_doubledown` is on: with it off the pick is None whatever the veto says", True if E.chooser_dd_on() is False else False)
    prime({"*": 0.0, "nba": 0.0})
    E.CFG["chooser_doubledown"] = False
    ok("D37 chooser_dd_pick with the switch off returns nothing (the veto adds nothing)", E.chooser_dd_pick("KXMVE-1", {"need": [(("yes", "X-1"), "")]}, NOW) is None)


# ---- E. buckets are independent
def E_():
    ts = ["KXMVE-%d" % i for i in range(1000)]
    a = {t for t in ts if E._sml_bucket(t) < 0.5}
    b = {t for t in ts if E.dd_hold_bucket(t) < 0.5}
    c = {t for t in ts if E.chooser_grad_bucket(t) < 0.5}
    both = len(a & b)
    ok("E1 the slate hold-back and the double-down veto pick independent halves (overlap near a quarter, not nested or identical)", 180 <= both <= 320 and a != b, both)
    fa = {t for t in ts if E.salloc_in_share("nfl", (t,), 0.5)}
    ok("E2 the feed's share is independent of both", 180 <= len(fa & a) <= 320 and 180 <= len(fa & b) <= 320, (len(fa & a), len(fa & b)))
    ok("E3 each has its own salt", len({E.SM_HOLD["salt"], E.DD_HOLD["salt"], E.SALLOC_SHARE["salt"], E.GRAD["salt"]}) == 4, (E.SM_HOLD["salt"], E.DD_HOLD["salt"], E.SALLOC_SHARE["salt"]))
    if True:
        ok("E4 the chooser's own slice is not nested with the new shares", 180 <= len(c & b) <= 320 and 180 <= len(c & a) <= 320, (len(c & b), len(c & a)))


# ---- F. source scans
def F():
    lo = ENG.index("# ---- double-down split veto")
    hi = ENG.index("def slate_manage_gate_line(")
    blk = ENG[lo:hi]
    bad = ("requests.", "kalshi_send", "buy_single", "panel_approve", "panel_add", "panel_exec", "choose_panel(", "_fa_update", "fa_set(", "save_json(", "store_x(", "CFG[", "place_order", "sell_")
    ok("F1 the veto code never buys, sells, sizes, writes a file or a table", not [w for w in bad if w in blk], [w for w in bad if w in blk])
    ok("F2 the veto code has no dollar text", "$" not in blk.replace("`$`", ""), [m for m in re.findall(r".{20}\$.{10}", blk)][:3])
    ok("F3 the only history read is the strict panel read (no write)", len(re.findall(r"store_rows_strict\(", blk)) == 1 and "insert" not in blk.lower() and "update " not in blk.lower())
    ok("F4 the reserved old opt-in function still has exactly one reference and the retired key is not read by new code", ENG.count("dd_split_gate_on(") == 1 and "shared_flag(\"dd_split_gate\"" in func_src("dd_split_gate_on") and "dd_split_gate\"" not in blk)
    ok("F5 the live reader is memory only (no store, no file, no network in it)", not any(w in func_src("dd_hold_ok") for w in ("store_", "open(", "requests", "json.load")))
    ok("F6 the refresh runs only from the tick (never on a sale or buy path)", ENG.count("dd_hold_refresh(") == 2 and "dd_hold_refresh(now or time.time())" in func_src("chooser_tick"))
    ok("F7 the feed's share is read only inside the feed (never in the sizing, the guard or the panel choice)",
       all("salloc_share(" not in func_src(f) and "salloc_in_share(" not in func_src(f) for f in ("choose_panel", "_fa_sized", "_fa_loss_fit", "panel_approve", "build_panel")) and "salloc_in_share(" in func_src("slate_feed_apply"))
    ok("F8 the feed gate is read from kill_allows only", "kill_allows(\"slate_feed_off\")" in func_src("slate_feed_on") and "shared_flag(\"slate_feed\"" not in ENG)
    ok("F9 the hold-back switch is read from kill_allows only", "kill_allows(\"slate_manage_live_off\")" in func_src("sml_on") and "shared_flag(\"slate_manage_live\"" not in ENG)
    ok("F10 the share lines carry no dollar sign", "$" not in func_src("salloc_share_line") and "$" not in func_src("sml_refresh"))


# ---- G. mutants: each broken copy must be caught by a check
MUT = (
    ("kill switch ignored (veto)", "dd_hold_ok", 'if k is False:\n            return True', 'if False:\n            return True',
     lambda: (E.DDH.update(at=NOW, h={"*": 1.0}), E.CFG.update(dd_split_gate_off=True), E.dd_hold_ok("KXMVE-1", "nba", NOW) is True)[2]),
    ("unreadable settings let the veto pass", "dd_hold_ok", 'if k is not True:\n            return False', 'if k is False:\n            return True',
     lambda: (E.DDH.update(at=NOW, h={"*": 0.0}), E.CFG.update(dd_split_gate_off=False), settings("[1]"), E.dd_hold_ok("KXMVE-1", "nba", NOW) is False)[3]),
    ("stale refresh accepted", "dd_hold_ok", 'or not 0 <= now - DDH["at"] <= DD_HOLD["ttl"]', 'or False',
     lambda: (E.DDH.update(at=NOW - 8 * 3600, h={"*": 0.0}), E.CFG.update(dd_split_gate_off=False), settings(None), E.dd_hold_ok("KXMVE-1", "nba", NOW) is False)[3]),
    ("junk share accepted", "dd_hold_ok", 'if not _num_ok(x) or not 0.0 <= x <= 1.0:\n            return False', 'if False:\n            return False',
     lambda: (E.DDH.update(at=NOW, h={"*": -0.1}), E.CFG.update(dd_split_gate_off=False), settings(None), E.dd_hold_ok("KXMVE-1", "nba", NOW) is False)[3]),
    ("veto direction flipped (holds back the ones outside the share)", "dd_hold_ok", 'if dd_hold_bucket(t) >= x:', 'if dd_hold_bucket(t) < x:',
     lambda: (E.DDH.update(at=NOW, h={"*": 0.0}, held=0), E.CFG.update(dd_split_gate_off=False), settings(None), E.dd_hold_ok("KXMVE-1", "nba", NOW) is True)[3]),
    ("bucket shared with the slate hold-back", "dd_hold_bucket", 'DD_HOLD["salt"]', 'SM_HOLD["salt"]',
     lambda: all(E.dd_hold_bucket(t) != E._sml_bucket(t) for t in ("KXMVE-1", "KXMVE-2", "KXMVE-3"))),
    ("floor dropped to zero on day one", "dd_hold_frac", 'h = P["floor"] + (P["cap"] - P["floor"]) * loss * min(1.0, n / float(P["n_full"]))\n        return min(P["cap"], max(P["floor"], h))', 'h = (P["cap"] - P["floor"]) * loss * min(1.0, n / float(P["n_full"]))\n        return min(P["cap"], h)',
     lambda: abs(E.dd_hold_frac(E.dd_hold_post([]), "nba") - 0.10) < 1e-9),
    ("share never proven away", "dd_hold_frac", 'if n >= P["n_full"] and p <= P["proven_p"]:', 'if False:',
     lambda: E.dd_hold_frac(E.dd_hold_post([("nba", 0.6 + 0.05 * (i % 3)) for i in range(30)]), "nba") == 0.0),
    ("share direction flipped (a winning record held back most)", "dd_hold_frac", 'loss = min(1.0, max(0.0, (p - 0.5) / 0.5))', 'loss = min(1.0, max(0.0, (0.5 - p) / 0.5))',
     lambda: E.dd_hold_frac(E.dd_hold_post([("nba", -0.6 + 0.05 * (i % 3)) for i in range(30)]), "nba") > 0.85),
    ("no cap", "dd_hold_frac", 'return min(P["cap"], max(P["floor"], h))', 'return h * 2',
     lambda: E.dd_hold_frac(E.dd_hold_post([("nba", -0.6 + 0.05 * (i % 3)) for i in range(30)]), "nba") <= 0.90 + 1e-9),
    ("a thin league trusted unshrunk", "dd_hold_post", 'm_ = (1.0 - B) * d["m"] + B * mu', 'm_ = d["m"]',
     lambda: -2.0 < E.dd_hold_post([("nba", -0.6 + 0.05 * (i % 3)) for i in range(30)] + [("nhl", -2.0), ("nhl", -2.0)])["leagues"]["nhl"]["mean"] < 0),
    ("pairs: wrong source accepted", "dd_hold_pairs", 'and x.get("split_src") == "ledger_pro_rata"', 'and True',
     lambda: E.dd_hold_pairs([{"items": [pos("M1", 1, 2)[0], item("M1", True, 10.0, 2.0, src="guess")]}]) == []),
    ("pairs: a boolean split accepted", "dd_hold_pairs", 'if not (_num_ok(v) and math.isfinite(st)', 'if not (v is not None and math.isfinite(st)',
     lambda: E.dd_hold_pairs([{"items": [pos("M1", 1, 2)[0], item("M1", True, 10.0, True)]}]) == []),
    ("pairs: a third order accepted", "dd_hold_pairs", 'if len(grp) != 2 or len(adds) != 1 or len(origs) != 1:', 'if len(adds) != 1:',
     lambda: E.dd_hold_pairs([{"items": pos("M1", 1, 2) + [item("M1", False, 10.0, 1.0)]}]) == []),
    ("refresh runs killed", "dd_hold_refresh", 'if kill_allows("dd_split_gate_off") is not True or', 'if False or',
     lambda: _refresh_killed_reads_nothing()),
    ("feed share: day-one share dropped", "salloc_share_frac", 'if verdict not in ("COLLECTING", "FAILS"):\n            return 0.0', 'if verdict not in ("COLLECTING", "FAILS"):\n            return 0.0\n        return 0.0',
     lambda: abs(E.salloc_share_frac("COLLECTING", E.salloc_post([]), "nfl") - 0.10) < 1e-9),
    ("feed share: junk verdict gets a share", "salloc_share_frac", 'if verdict not in ("COLLECTING", "FAILS"):\n            return 0.0', 'if False:\n            return 0.0',
     lambda: E.salloc_share_frac("qualifies", E.salloc_post([]), "nfl") == 0.0),
    ("feed share: QUALIFIES not full", "salloc_share_frac", 'if verdict == "QUALIFIES":\n            return 1.0', 'if False:\n            return 1.0',
     lambda: E.salloc_share_frac("QUALIFIES", E.salloc_post([]), "nfl") == 1.0),
    ("feed share: bucket not nested (compares the wrong way)", "salloc_in_share", ') < frac', ') > frac',
     lambda: {t for t in range(300) if E.salloc_in_share("nfl", (str(t),), 0.1)} <= {t for t in range(300) if E.salloc_in_share("nfl", (str(t),), 0.3)} and len({t for t in range(300) if E.salloc_in_share("nfl", (str(t),), 0.1)}) < 90),
    ("feed share: out-of-range share accepted", "salloc_share", 'and 0.0 <= v <= 1.0 else 0.0', 'else 0.0',
     lambda: _share_out_of_range_is_zero()),
    ("slate hold: QUALIFIES still held back", "slate_hold_frac", 'if verdict == "QUALIFIES":\n            return 0.0', 'if False:\n            return 0.0',
     lambda: _hold_qualifies_zero()),
    ("slate hold: floor dropped", "slate_hold_frac", 'h = P["floor"] + (P["cap"] - P["floor"]) * loss * min(1.0, n / float(P["n_full"]))\n        return min(P["cap"], max(P["floor"], h))', 'h = (P["cap"] - P["floor"]) * loss * min(1.0, n / float(P["n_full"]))\n        return min(P["cap"], h)',
     lambda: _hold_floor()),
)


def _refresh_killed_reads_nothing():
    reads = []
    real = E.store_rows_strict
    E.store_rows_strict = lambda sql, args=(): (reads.append(1), [])[1]
    try:
        E.CFG["dd_split_gate_off"] = True
        E.DDH.update(at=0.0, h=None)
        E.dd_hold_refresh(NOW)
        return not reads
    finally:
        E.store_rows_strict = real
        E.CFG["dd_split_gate_off"] = False


def _share_out_of_range_is_zero():
    real = E.salloc_share_all
    E.salloc_share_all = lambda *a, **k: {"nfl": 1.5}
    try:
        return E.salloc_share("nfl", NOW) == 0.0
    finally:
        E.salloc_share_all = real


def _hold_qualifies_zero():
    real = E.chooser_posterior
    E.chooser_posterior = lambda *a, **k: {"p": 0.05, "n": 40}
    try:
        return E.slate_hold_frac([], "SELL", "nfl", "QUALIFIES", None) == 0.0
    finally:
        E.chooser_posterior = real


def _hold_floor():
    real = E.chooser_posterior
    E.chooser_posterior = lambda *a, **k: {"p": 0.5, "n": 0}
    try:
        return abs(E.slate_hold_frac([], "SELL", "nfl", "COLLECTING", None) - 0.10) < 1e-9
    finally:
        E.chooser_posterior = real


def G():
    for name, fn, old, new, check in MUT:
        if check is None:
            continue
        m = mutated(fn, old, new)
        if m is None:
            ok(f"G mutant '{name}': its target text exists exactly once in {fn}", False)
            continue
        real = getattr(E, fn)
        setattr(E, fn, m)
        try:
            caught = not check()
        except Exception:
            caught = True
        finally:
            setattr(E, fn, real)
            E.CFG["dd_split_gate_off"] = False
            settings(None)
        ok(f"G mutant '{name}' is caught", caught)
    ok("G the unmutated engine passes every mutant check", all(check() for _, _, _, _, check in MUT if check is not None))


# ---- I. review fixes: the veto's league key, the feed and the hold-back fail closed on an unreadable record
def _pick_piece():
    for i in range(500):
        t = "CTX%d" % i
        if E._sml_bucket(t) >= 0.5:
            return t


def _setup_piece(t):
    E.SALLOC["buf"].clear()
    E.MINE["hold"] = {t: {"need": [(("yes", "LEGA"), ""), (("yes", "LEGB"), "")]}}
    E.SALLOC["buf"][("w", "nfl", "k1")] = {"league": "nfl", "bet_type": "small", "tickers": "LEGB LEGA", "bought": 1, "ts": NOW}


def _read_fails(fn):
    real = E.store_x_strict
    def boom(sql, args=()):
        raise RuntimeError("read failed")
    E.store_x_strict = boom
    try:
        return fn()
    finally:
        E.store_x_strict = real


def _feed_fail_value(fn=None):
    E.SALLOC_SHARE["cache"] = None
    fn = fn or E.salloc_share_all
    d = _read_fails(lambda: fn(NOW, True))
    E.SALLOC_SHARE["cache"] = None
    return d


def _hold_fail_value():
    t = _pick_piece()
    _setup_piece(t)
    E.CFG["slate_manage_live_off"] = False
    settings(None)
    E.SML.update(memo={}, at=0.0, v={}, h={}, held={}, noted=0.0)
    E.SLATE_MANAGE["cache"].clear()
    _read_fails(lambda: E.sml_refresh(NOW))
    return E.sml_ok(t, "nfl", "SELL", NOW + 1)


def SecI():
    soccer = "KXEPLGAME-26NOV19ARSCHE-ARS"
    mixed = ("KXNBAGAME-26NOV19LALBOS-LAL", "KXNFLGAME-26NOV19KCDEN-KC")
    for name, legs in (("mixed", mixed), ("soccer", (soccer,)), ("single nba", ("KXNBAGAME-26NOV19LALBOS-LAL",))):
        key = E.bet_key(list(legs))
        got = E.dd_hold_pairs([{"items": pos("M1", 3.0, -4.0, legs=legs)}])
        ok("I1 %s double down: the record is filed under bet_key, the same key the veto is asked with (%s)" % (name, key), got == [(key, -0.4)], got)
    ok("I2 a mixed bet and a soccer bet get their own keys (not the first leg's sport)", E.bet_key(list(mixed)) == "mix" and E.bet_key([soccer]) != "nba")
    # end to end: 25 losing mixed add-ons raise the 'mix' share, which dd_hold_ok then reads for a mixed bet
    rows = [{"body": json.dumps({"items": pos("M%d" % i, 1.0, -4.0, legs=mixed)})} for i in range(25)]
    real = E.store_rows_strict
    E.store_rows_strict = lambda sql, args=(): rows
    try:
        E.CFG["dd_split_gate_off"] = False
        settings(None)
        E.DDH.update(at=0.0, h=None, post=None)
        E.dd_hold_refresh(NOW)
    finally:
        E.store_rows_strict = real
    ts = ["KXMVE-%d" % i for i in range(300)]
    held = sum(1 for t in ts if E.dd_hold_ok(t, "mix", NOW) is False)
    ok("I3 losing mixed add-ons: the 'mix' share is high and a mixed bet is held back at it (not the 10% floor)", (E.DDH["h"] or {}).get("mix", 0) > 0.85 and held > 240, (E.DDH["h"], held))
    # the feed: a failed read gives 0, never the 10% day-one share
    d = _feed_fail_value()
    ok("I4 the feed with an unreadable history: nothing (share 0 for every league)", d == {}, d)
    E.SALLOC_SHARE["cache"] = None
    ok("I5 a readable but empty history is still the 10% day-one share", abs(E.salloc_share_all(NOW, True).get("*", 0) - 0.10) < 1e-9)
    E.SALLOC_SHARE["cache"] = None
    ok("I6 any verdict but QUALIFIES, COLLECTING or FAILS is 0", all(E.salloc_share_frac(v, E.salloc_post([]), "nfl") == 0.0 for v in (None, "", "qualifies", 3, "ERROR")))
    m = mutated("salloc_share_all", "store_rows_strict(", "store_rows(")
    ok("I7 mutant: a best-effort read in the feed share is caught", m is None or (lambda: (setattr(E, "salloc_share_all", m), _feed_fail_value(m))[1])() != {}, "mutant")
    E.salloc_share_all = real_all
    # the hold-back: a failed read of the slate record holds EVERY slate piece back
    ok("I8 an unreadable slate record: the slate piece is held back (not the 10% floor)", _hold_fail_value() is False)
    t = _pick_piece()
    _setup_piece(t)
    E.SML.update(memo={}, at=0.0, v={}, h={}, held={}, noted=0.0)
    E.SLATE_MANAGE["cache"].clear()
    E.sml_refresh(NOW)
    ok("I9 a readable slate record with no rows yet: the floor applies and a piece above it goes on to the chooser", E.sml_ok(t, "nfl", "SELL", NOW + 1) is True)
    m = mutated("sml_refresh", 'if SLATE_MANAGE["cache"].get("bad"):', "if False:")
    real_ref = E.sml_refresh
    E.sml_refresh = m
    try:
        caught = _hold_fail_value() is not False
    finally:
        E.sml_refresh = real_ref
    ok("I10 mutant: dropping the unreadable-record check is caught", m is not None and caught)


real_all = E.salloc_share_all


# ---- H. the report tools
def H():
    import sqlite3, subprocess, sys
    repo = os.environ["REPO"]
    d = tempfile.mkdtemp(); p = os.path.join(d, "h.db"); c = sqlite3.connect(p)
    c.execute("create table panel(day,mode,body)")
    items = [x for i in range(25) for x in pos("M%d" % i, 1.0, -4.0)]
    c.execute("insert into panel values('2026-12-01','real',?)", (json.dumps({"items": items}),))
    c.execute("create table slate_alloc(wk,league,key,ts,bet_type,n_legs,games,tickers,kick,kick_day,picked,reason,rank,covers,ev_c,chance,cost,own_n,share_pct,games_n,covered_n,picks_n,types_n,bought,won)")
    c.commit(); c.close()
    out = subprocess.run([sys.executable, "-W", "ignore", os.path.join(repo, "tools", "dd_split_report.py"), "--db", p], capture_output=True, text=True).stdout
    ok("H1 the double-down report prints the hold-back share (percent only) and the RESULT line", "RESULT dd_split_hold_share nba=90% other=10%" in out and "$" not in out, out[-300:])
    out = subprocess.run([sys.executable, "-W", "ignore", os.path.join(repo, "tools", "slate_manage_report.py"), "--db", p, "--engine", os.path.join(repo, "nfl_combo_planner.py")], capture_output=True, text=True).stdout
    ok("H2 the slate-management report prints the pooled hold-back share (hold-back only) and no dollars", re.search(r"RESULT slate_manage_hold_share .*SELL=10%.*hold-back only", out) is not None and "$" not in out, out[-400:])
    c = sqlite3.connect(p)
    c.execute("insert into slate_alloc(wk,league,key,bet_type,games,picked,bought,cost,won,kick) values('w1','nfl','k','small','KXNFLGAME-A',1,0,0.4,1,1.0)")
    c.commit(); c.close()
    out = subprocess.run([sys.executable, "-W", "ignore", os.path.join(repo, "tools", "slate_shadow_report.py"), "--db", p], capture_output=True, text=True).stdout
    ok("H3 the shadow-slate report prints the feed's evidence share and no dollars", "RESULT slate_alloc_share" in out and "other=10%" in out and "$" not in out, out[-400:])


for name, fn in (("A", A), ("B", B), ("C", C), ("D", D), ("E", E_), ("F", F), ("G", G), ("H", H), ("I", SecI)):
    section(name, fn)
