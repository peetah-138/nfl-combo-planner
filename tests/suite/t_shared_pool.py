# CHECK: group=engine
# Shared intelligence pool client (two-way sharing, kill switch `shared_pool_off`, default ON). Counts and public prices only; stricter-only on the way back.
#  A  the kill switch: default on, tri-state, registered in the engine, the watcher, the settings page
#  B  the allow-list: a record full of fake secrets and amounts leaves nothing but the allowed fields; the assert refuses anything extra
#  C  the cells: counts and unit-free returns only, small cells suppressed, the pseudonym random and not tied to the account
#  D  the ticks: held games, the combo tickers and fresh rows never leave; unreadable file shares nothing
#  E  the pack: signed, exact fields, dates, junk ignored; the kept pack is re-checked
#  F  the consumer: only ADDS skipped cells (stricter), off/stale/bad = nothing, the cell table merge
#  G  the transport (a local bare git repo and a plain folder), the view (no dollar sign), mutants
import os, re, sys, json, gzip, sqlite3, importlib.util, tempfile, traceback, subprocess
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
ok = lambda n, c, *why: print(("PASS " if c else "FAIL ") + n + ("" if c or not why else f" {why}"))
spec = importlib.util.spec_from_file_location("E", "wahome/engine.py"); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
E.store_open(os.path.join(tempfile.mkdtemp(), "h.db"))
ENG = open("wahome/engine.py", encoding="utf-8").read()
WAT = open("wtest/combo_watcher.py", encoding="utf-8").read()
SET = open("wtest/spa/settings.js", encoding="utf-8").read()
NOW = 1_800_000_000.0
sys.path.insert(0, os.path.join(os.environ.get("REPO", "."), "tools"))
import pool_analyze as PA


def section(name, fn):
    try:
        fn()
    except Exception:
        print("FAIL " + name + " raised: " + " | ".join(traceback.format_exc().strip().splitlines()[-3:]))


def fresh(body=None, on=True, pub=""):
    """A new home folder + settings file; returns the folder."""
    E.HERE = tempfile.mkdtemp()
    s = {} if on else {"shared_pool_off": True}
    p = os.path.join(E.HERE, "saved.json")
    open(p, "w").write(body if isinstance(body, str) else json.dumps(body if body is not None else s))
    E.MAIN_SAVED = p
    E.SP_RUN.update(pack=None, pack_at=None)
    if pub:
        open(os.path.join(E.HERE, "combo_sharedpool.json"), "w").write(json.dumps({"analyst_pubkey": pub}))
    return E.HERE


def func_src(name):
    i = ENG.index("\ndef %s(" % name) + 1
    j = ENG.index("\n\n\n", i)
    return ENG[i:j] + "\n"


def mutated(name, old, new):
    real = getattr(E, name)
    src = func_src(name)
    if src.count(old) != 1:
        return None
    exec(src.replace(old, new), E.__dict__)
    m = getattr(E, name)
    setattr(E, name, real)
    return m


def rows(n=30, days=10, kind="combo", lg="nba", cost=5.0, back=2.0, secret=False):
    out = []
    for i in range(n):
        r = {"kind": kind, "league": lg, "cost": cost, "back": back, "closed": NOW - (i % days) * 86400 - 60}
        if secret:
            r.update({"ticker": "KXNBAGAME-26DEC01LALBOS-LAL", "order_id": "ord-SECRET-1", "account": "ACCT-SECRET", "balance": 987654.32, "stake": 123.45,
                      "api_key": "KEY-SECRET"})
        out.append(r)
    return out


SEED = bytes(range(1, 33))
PUB = PA.ed_pub(SEED).hex()


def pack_body(now=NOW, cells=None, installs=3, until=None):
    cells = cells if cells is not None else [{"type": "combo", "league": "nba", "n": 120, "wins": 20, "days": 12, "installs": 3, "mean": -0.4, "se": 0.05, "agree": True}]
    return {"schema": 1, "kind": "pack", "built": int(now), "valid_until": int(until or now + 10 * 86400), "pool_hash": "a" * 64, "installs": installs,
            "cells": cells, "coverage": {"nba": {"games": 4, "rows": 90}}}


def signed(body, seed=SEED):
    return {"body": body, "sig": PA.ed_sign(seed, PA.canon(body)).hex()}


def A():
    fresh()
    ok("A default is ON", E.CFG.get("shared_pool_off") is False and E.sp_on() is True)
    for body, want, nm in ((None, True, "no file"), ({"shared_pool_off": False}, True, "false"), ({"shared_pool_off": True}, False, "true"),
                           ('{"shared_pool_off": "no"', False, "junk"), ({"shared_pool_off": 0}, True, "0 is a clean false"), ({"shared_pool_off": 1}, False, "1 is off"), ({"shared_pool_off": "weird"}, False, "odd text is off")):
        fresh(body if body is not None else {})
        ok("A tri-state " + nm, E.sp_on() is want, E.sp_on())
    fresh("not json at all")
    ok("A unreadable file = off", E.sp_on() is False)
    ok("A SHARED_KEYS", "shared_pool_off" in E.SHARED_KEYS)
    ok("A engine WATCHER_SYNCED", re.search(r"WATCHER_SYNCED\s*=\s*\([^)]*shared_pool_off", ENG, re.S) is not None)
    ok("A watcher SYNCED + phone list", WAT.count('"shared_pool_off"') >= 2)
    ok("A settings page toggle", "tgl('shared_pool_off'" in SET and "S.set.shared_pool" in SET)
    ok("A switch() row", 'switch("shared_pool_off"' in ENG)
    ok("A watcher starts it in the safe place", "E.sp_start()" in WAT and WAT.index("E.sp_start()") < WAT.index("E.lte_start()"))


def B():
    fresh()
    raw = {"schema": 1, "kind": "cells", "pseudo": "0123456789abcdef", "day": "2026-12-12", "balance": 5.0, "account": "X", "key": "K",
           "cells": [{"type": "combo", "league": "nba", "n": 30, "wins": 3, "days": 9, "sum_r": -10.0, "sum_r2": 12.0, "stake": 50, "order_id": "o", "cost": 5.0}]}
    b = E.sp_clean_batch(raw)
    dump = json.dumps(b)
    ok("B extra fields dropped", b is not None and "balance" not in b and "stake" not in dump and "order_id" not in dump and "account" not in dump and '"key"' not in dump, dump)
    ok("B exact allowed fields", set(b) == set(E.SP_TOP["cells"]) and set(b["cells"][0]) == set(E.SP_CELL_F))
    try:
        E.sp_assert_allowed(b)
        ok("B assert passes a clean batch", True)
    except Exception as e:
        ok("B assert passes a clean batch", False, e)
    for nm, mut in (("extra top field", lambda x: x.update(balance=1)), ("extra cell field", lambda x: x["cells"][0].update(stake=1)),
                    ("missing cell field", lambda x: x["cells"][0].pop("n")), ("bad kind", lambda x: x.update(kind="positions"))):
        c = json.loads(json.dumps(b))
        mut(c)
        try:
            E.sp_assert_allowed(c)
            ok("B assert refuses " + nm, False)
        except ValueError:
            ok("B assert refuses " + nm, True)
    ok("B bad pseudonym rejected", E.sp_clean_batch(dict(raw, pseudo="ACCT-SECRET")) is None)
    ok("B bad day rejected", E.sp_clean_batch(dict(raw, day="12/12/2026 13:45")) is None)
    ok("B bad kind rejected", E.sp_clean_batch(dict(raw, kind="positions")) is None)
    ok("B a bad cell field drops that cell", E.sp_clean_batch(dict(raw, cells=[dict(raw["cells"][0], n=-1)]))["cells"] == [])
    t = {"t": int(NOW), "league": "nba", "game": "KXNBAGAME-26DEC01LALBOS", "mk": "KXNBAGAME-26DEC01LALBOS-LAL", "bid": 40, "ask": 42}
    ok("B clean tick", E.sp_clean_tick(t) == t)
    ok("B combo ticker refused", E.sp_clean_tick(dict(t, mk="KXMVECROSSCATEGORY-26DEC01-ABC", game="KXMVECROSSCATEGORY-26DEC01")) is None)
    ok("B secret in a ticker slot refused", E.sp_clean_tick(dict(t, mk="ACCT-SECRET-123")) is None)
    ok("B nan price refused", E.sp_clean_tick(dict(t, bid=float("nan"))) is None)
    ok("B bool price refused", E.sp_clean_tick(dict(t, bid=True)) is None)
    # mutants
    m = mutated("sp_clean_batch", 'out = {"schema": SP["schema"], "kind": kind, "pseudo": pseudo, "day": day}', 'out = dict(raw)')
    ok("B mutant (copy the whole record) caught", m is not None and "balance" in (m(raw) or {}))
    m = mutated("sp_assert_allowed", 'if set(batch) != set(SP_TOP[batch["kind"]]):', 'if False:')
    c = json.loads(json.dumps(b)); c["balance"] = 1
    try:
        m(c); caught = False
    except ValueError:
        caught = True
    ok("B mutant (top-field assert off) caught by the rebuild check or fails", m is not None and caught)
    m = mutated("sp_clean_tick", 'or mk.startswith("KXMVE")', '')
    ok("B mutant (combo ticker allowed) caught", m is not None and m(dict(t, mk="KXMVECROSS-26DEC01-ABC", game="KXMVECROSS-26DEC01")) is not None)


def C():
    fresh()
    c = E.sp_cells_from_rows(rows(secret=True), NOW)
    ok("C one cell", len(c) == 1 and c[0]["n"] == 30 and c[0]["days"] == 10 and c[0]["wins"] == 0, c)
    ok("C unit-free: a -60% return each", abs(c[0]["sum_r"] - 30 * -0.6) < 1e-3 and abs(c[0]["sum_r2"] - 30 * 0.36) < 1e-3, c)
    ok("C no dollars or ids in the cell", set(c[0]) == set(E.SP_CELL_F) and "SECRET" not in json.dumps(c))
    ok("C small cell (19 bets) suppressed", E.sp_cells_from_rows(rows(n=19), NOW) == [])
    ok("C one-day cell suppressed", E.sp_cells_from_rows(rows(n=40, days=2), NOW) == [])
    ok("C old rows outside the window ignored", E.sp_cells_from_rows([dict(r, closed=NOW - 200 * 86400) for r in rows()], NOW) == [])
    ok("C junk rows skipped", len(E.sp_cells_from_rows(rows() + [{"cost": "x"}, {"cost": 0}, {}, None], NOW)) == 1)
    ok("C a huge win is clamped", E.sp_cells_from_rows(rows(back=5000.0), NOW)[0]["sum_r"] <= 30 * 10 + 1e-6)
    ok("C singles and combos are separate cells", len(E.sp_cells_from_rows(rows() + rows(kind="single"), NOW)) == 2)
    # pseudonym
    h1 = fresh(); p1 = E.sp_pseudonym(); p1b = E.sp_pseudonym()
    ok("C pseudonym is 16 hex and stable", re.match(r"^[0-9a-f]{16}$", p1) and p1 == p1b)
    fresh(); p2 = E.sp_pseudonym()
    ok("C a new install gets a different one (random)", p1 != p2)
    ok("C pseudonym file holds only the id", json.load(open(os.path.join(h1, "combo_sharedpool", "id.json"))) == {"id": p1})
    body = func_src("sp_pseudonym").split('"""')[2]
    ok("C source: random source, nothing from the account or machine", "secrets.token_hex" in body and not re.search(r"hashlib|uuid|getnode|hostname|key|account|CFG|kalshi", body, re.I), body)
    m = mutated("sp_cells_from_rows", 'if c["n"] >= SP["min_n"] and len(c["d"]) >= SP["min_days"]:', 'if True:')
    ok("C mutant (no small-cell suppression) caught", m is not None and len(m(rows(n=3, days=1), NOW)) == 1)
    m = mutated("sp_cells_from_rows", 'min(SP["r_hi"], (back - cost) / cost)', 'min(SP["r_hi"], (back - cost) * 100)')
    ok("C mutant (dollar return instead of unit-free) caught", m is not None and abs(m(rows(), NOW)[0]["sum_r"] - 30 * -0.6) > 1)


def mkticks(path, held=0):
    db = sqlite3.connect(path)
    db.execute("create table lt_quote(ts int, ticker text, league text, game text, bid real, ask real, mid real, src text, bid_sz real, ask_sz real, held int)")
    db.execute("create table lt_game(ts int, league text, game text, team_a text, team_b text, score_a int, score_b int, period text, clock text, poss text, frac real, poss_side text)")
    old = int(NOW - 10 * 3600)
    q = [(old, "KXNBAGAME-26DEC01LALBOS-LAL", "nba", "KXNBAGAME-26DEC01LALBOS", 40, 42, 41, "ws", 1, 1, 0),
         (old + 1, "KXNBAGAME-26DEC01LALBOS-BOS", "nba", "KXNBAGAME-26DEC01LALBOS", 58, 60, 59, "ws", 1, 1, 0),
         (old + 2, "KXNBAGAME-26DEC01NYKMIA-NYK", "nba", "KXNBAGAME-26DEC01NYKMIA", 50, 52, 51, "ws", 1, 1, 0),
         (old + 3, "KXNBAGAME-26DEC01NYKMIA-MIA", "nba", "KXNBAGAME-26DEC01NYKMIA", 47, 49, 48, "ws", 1, 1, 1),   # a held market: the whole game stays home
         (old + 4, "KXMVECROSSCATEGORY-26DEC01-ABC", "nba", "KXMVECROSSCATEGORY-26DEC01", 10, 12, 11, "ws", 1, 1, 0),
         (old + 5, "KXNBAGAME-26DEC02PHXDEN-PHX", "nba", "KXNBAGAME-26DEC02PHXDEN", 44, 46, 45, "ws", 1, 1, None),  # unknown: stays home
         (old + 6, "KXNBAGAME-26DEC02PHXDEN-DEN", "nba", "KXNBAGAME-26DEC02PHXDEN", 54, 56, 55, "ws", 1, 1, 0),
         (int(NOW - 3600), "KXNBAGAME-26DEC01LALBOS-LAL", "nba", "KXNBAGAME-26DEC01LALBOS", 41, 43, 42, "ws", 1, 1, 0)]  # too fresh
    db.executemany("insert into lt_quote values (?,?,?,?,?,?,?,?,?,?,?)", q)
    g = [(old, "nba", "401", "LAL", "BOS", 50, 48, "Q2", "5:00", "", 0, ""), (old + 1, "nba", "402", "NYK", "MIA", 60, 61, "Q3", "1:00", "", 0, ""),
         (old + 2, "nba", "403", "PHX", "DEN", 10, 12, "Q1", "9:00", "", 0, ""), (old + 3, "nba", "404", "GSW", "SAC", 1, 2, "Q1", "9:00", "", 0, "")]
    db.executemany("insert into lt_game values (?,?,?,?,?,?,?,?,?,?,?,?)", g)
    db.commit(); db.close()


def D():
    fresh()
    p = os.path.join(E.HERE, "live_ticks.db"); mkticks(p)
    tk, gm, cur = E.sp_read_ticks(NOW, NOW - 86400, path=p)
    mk = sorted(t["mk"] for t in tk)
    ok("D only the clean game's two markets leave", mk == ["KXNBAGAME-26DEC01LALBOS-BOS", "KXNBAGAME-26DEC01LALBOS-LAL"], mk)
    ok("D a game with a held or unknown market stays home whole", not any("NYKMIA" in t["mk"] or "PHXDEN" in t["mk"] for t in tk))
    ok("D no combo ticker, nothing fresh", not any("KXMVE" in t["mk"] for t in tk) and all(t["t"] <= NOW - E.SP["delay"] for t in tk))
    ok("D the score row of the clean game only", [g["game"] for g in gm] == ["401"], gm)
    ok("D a score row for a held team pair never leaves", not any(g["game"] in ("402", "403") for g in gm))
    ok("D a score row with no matching kept game never leaves (fail closed)", not any(g["game"] == "404" for g in gm))
    ok("D rows hold only allowed fields", all(set(t) == set(E.SP_TICK_F) for t in tk) and all(set(g) == set(E.SP_GAMEROW_F) for g in gm))
    ok("D missing file = nothing", E.sp_read_ticks(NOW, 0, path=p + ".none")[:2] == ([], []))
    open(p + ".bad", "w").write("this is not a database")
    try:
        E.sp_read_ticks(NOW, 0, path=p + ".bad"); ok("D unreadable file raises (caller shares nothing)", False)
    except Exception:
        ok("D unreadable file raises (caller shares nothing)", True)
    m = mutated("sp_read_ticks", "(held is null or held = 1)", "(held = 1)")
    r = m(NOW, NOW - 86400, path=p) if m else None
    ok("D mutant (an unknown-held market does not hold its game back) caught", m is not None and any("PHXDEN" in t["mk"] for t in r[0]))
    m = mutated("sp_read_ticks", "if gm in held or not isinstance(tk, str):", "if not isinstance(tk, str):")
    r = m(NOW, NOW - 86400, path=p) if m else None
    ok("D mutant (keep a game that has a held market) caught", m is not None and any("NYKMIA" in t["mk"] for t in r[0]))
    m = mutated("sp_read_ticks", "hi = now - SP[\"delay\"]", "hi = now")
    r = m(NOW, NOW - 86400, path=p) if m else None
    ok("D mutant (no delay) caught", m is not None and any(t["t"] > NOW - E.SP["delay"] for t in r[0]))
    # whole export writes only allowed files, off writes nothing
    fresh(); mkticks(os.path.join(E.HERE, "live_ticks.db")); E.lr_path = lambda: os.path.join(E.HERE, "live_ticks.db")
    E.sp_ledger_cells = lambda now: E.sp_cells_from_rows(rows(secret=True), now)
    r = E.sp_export(NOW)
    ok("D export writes files and records counts", r.get("cells") == 1 and r.get("ticks") == 2 and r.get("games") == 1, r)
    sent = [json.load(open(f)) if f.endswith(".json") else json.load(gzip.open(f, "rt")) for f in r["files"].values()]
    dump = json.dumps(sent)
    ok("D nothing secret in the files", not re.search(r"SECRET|987654|123\.45|NYKMIA|KXMVE", dump), dump[:200])
    fresh(on=False); E.lr_path = lambda: os.path.join(E.HERE, "live_ticks.db")
    ok("D switch off: nothing prepared", E.sp_export(NOW) == {} and not os.path.exists(os.path.join(E.HERE, "combo_sharedpool", "outbox")))


def E_():
    fresh(pub=PUB)
    good = signed(pack_body())
    pk = lambda raw, now=NOW, pub=PUB: E.sp_check_pack(raw, now, pub)
    ok("E a good pack passes", pk(good)[0] is not None, pk(good))
    ok("E no analyst key = refused", pk(good, pub="")[0] is None)
    ok("E another analyst's key = refused", pk(good, pub=PA.ed_pub(bytes(32)).hex())[0] is None)
    bad_sig = dict(good, sig=("0" if good["sig"][0] != "0" else "1") + good["sig"][1:])
    ok("E tampered signature refused", pk(bad_sig)[0] is None)
    t = json.loads(json.dumps(good)); t["body"]["cells"][0]["mean"] = -0.9
    ok("E tampered body refused (signature no longer matches)", pk(t)[0] is None)
    for nm, f in (("extra top field", lambda b: b.update(extra=1)), ("wrong schema", lambda b: b.update(schema=2)), ("dates backwards", lambda b: b.update(valid_until=b["built"])),
                  ("built in the future", lambda b: b.update(built=int(NOW + 5 * 86400), valid_until=int(NOW + 8 * 86400))),
                  ("valid too long", lambda b: b.update(valid_until=int(NOW + 30 * 86400))),
                  ("cell extra field", lambda b: b["cells"][0].update(balance=1)), ("cell bad league", lambda b: b["cells"][0].update(league="NBA; DROP")),
                  ("cell agree not bool", lambda b: b["cells"][0].update(agree=1)), ("cell nan", lambda b: b["cells"][0].update(mean=float("nan"))),
                  ("cell wins > n", lambda b: b["cells"][0].update(wins=999)), ("bad hash", lambda b: b.update(pool_hash="zz"))):
        b = pack_body(); f(b)
        ok("E signed but bad (%s) refused whole" % nm, pk(signed(b))[0] is None)
    b = pack_body(cells=[pack_body()["cells"][0], {"type": "combo"}])
    ok("E one bad cell rejects the whole pack", pk(signed(b))[0] is None)
    ok("E expired pack refused", pk(good, now=NOW + 11 * 86400)[0] is None and "too old" in pk(good, now=NOW + 11 * 86400)[1])
    for junk in (None, [], "x", {}, {"body": 1, "sig": 2}, {"body": {}, "sig": "ab"}):
        ok("E junk %r refused" % (junk,), pk(junk)[0] is None)
    # import + keep
    d = tempfile.mkdtemp(); f = os.path.join(d, "p.json")
    json.dump(good, open(f, "w"))
    r = E.sp_import_pack(f, NOW)
    ok("E import keeps a good pack", r["ok"] and E.sp_pack(NOW) is not None, r)
    open(f, "w").write("garbage")
    r2 = E.sp_import_pack(f, NOW)
    E.SP_RUN.update(pack=None, pack_at=None)
    ok("E junk after good: ignored, last good pack kept", not r2["ok"] and E.sp_pack(NOW) is not None)
    E.SP_RUN.update(pack=None, pack_at=None)
    ok("E the kept pack expires", E.sp_pack(NOW + 11 * 86400) is None)
    open(os.path.join(E.HERE, "combo_sharedpool", "pack.json"), "w").write(json.dumps(t))
    E.SP_RUN.update(pack=None, pack_at=None)
    ok("E the kept file is re-verified on read (edited on disk = ignored)", E.sp_pack(NOW) is None)
    big = os.path.join(d, "big.json"); open(big, "w").write(" " * (E.SP["pack_bytes"] + 10))
    ok("E oversized file ignored", E.sp_import_pack(big, NOW)["ok"] is False)
    # the plain-python verify
    ok("E verify: RFC 8032 key derivation matches", PA.ed_pub(bytes.fromhex("9d61b19deffd5a60ba844af492ec2cc44449c5697b326919703bac031cae7f60")).hex() == "d75a980182b10ab7d54bfed3c964073a0ee172f3daa62325af021a68f707511a")
    s = PA.ed_sign(SEED, b"m")
    ok("E verify: good, wrong message, wrong length, junk key", E.sp_ed_verify(bytes.fromhex(PUB), s, b"m") and not E.sp_ed_verify(bytes.fromhex(PUB), s, b"n")
       and not E.sp_ed_verify(bytes.fromhex(PUB), s[:-1], b"m") and not E.sp_ed_verify(b"\xff" * 32, s, b"m"))
    # mutants
    m = mutated("sp_check_pack", 'or not sp_ed_verify(bytes.fromhex(pub), bytes.fromhex(raw["sig"]), sp_canon(raw["body"])):', ':')
    ok("E mutant (signature not checked) caught", m is not None and m(t, NOW, PUB)[0] is not None)
    m = mutated("sp_check_pack", "if until < now:", "if False:")
    ok("E mutant (expiry not checked) caught", m is not None and m(good, NOW + 11 * 86400, PUB)[0] is not None)
    m = mutated("sp_check_pack", 'if set(b) != set(SP_PACK_TOP) or', 'if')
    e = pack_body(); e["extra"] = 1
    ok("E mutant (exact field set not checked) caught", m is not None and m(signed(e), NOW, PUB)[0] is not None)
    m = mutated("sp_check_pack", "or until - built > SP[\"valid_max\"]:", ":")
    ok("E mutant (validity length not capped) caught", m is not None and m(signed(pack_body(until=NOW + 30 * 86400)), NOW, PUB)[0] is not None)


def F():
    fresh(pub=PUB)
    d = tempfile.mkdtemp(); f = os.path.join(d, "p.json")
    cell = lambda **k: dict({"type": "combo", "league": "nba", "n": 120, "wins": 20, "days": 12, "installs": 3, "mean": -0.4, "se": 0.05, "agree": True}, **k)
    def load(cells):
        json.dump(signed(pack_body(cells=cells)), open(f, "w")); E.sp_import_pack(f, NOW); E.SP_RUN.update(pack=None, pack_at=None)
    load([cell()])
    ok("F a clear pooled loser is returned", list(E.sp_skip_cells(NOW)) == [("combo", "nba")], E.sp_skip_cells(NOW))
    for nm, kw in (("too few bets", dict(n=39)), ("too few days", dict(days=4)), ("one install", dict(installs=1)), ("installs disagree", dict(agree=False)),
                   ("a winner", dict(mean=0.2)), ("breakeven", dict(mean=0.0)), ("not clearly negative", dict(mean=-0.05, se=0.05)), ("noisy", dict(mean=-0.2, se=0.3))):
        load([cell(**kw)])
        ok("F not a skip: " + nm, E.sp_skip_cells(NOW) == {}, E.sp_skip_cells(NOW))
    load([cell(mean=0.5, n=500)])
    ok("F a pooled WINNER never creates anything (only skips exist)", E.sp_skip_cells(NOW) == {})
    load([cell()])
    E.MAIN_SAVED = os.path.join(E.HERE, "off.json"); open(E.MAIN_SAVED, "w").write(json.dumps({"shared_pool_off": True})); E.SP_RUN.update(pack=None, pack_at=None)
    ok("F switch off: nothing from the pool is used", E.sp_skip_cells(NOW) == {} and E.sp_pack(NOW) is None)
    open(E.MAIN_SAVED, "w").write("junk"); E.SP_RUN.update(pack=None, pack_at=None)
    ok("F unreadable settings: off", E.sp_skip_cells(NOW) == {})
    ok("F stale pack: nothing", (lambda: (open(E.MAIN_SAVED, "w").write("{}"), E.SP_RUN.update(pack=None, pack_at=None), E.sp_skip_cells(NOW + 12 * 86400))[2])() == {})
    # the consumer: cell_table merges as skips only
    open(E.MAIN_SAVED, "w").write("{}"); E.SP_RUN.update(pack=None, pack_at=None)
    src = func_src("cell_table")
    ok("F cell_table merges via setdefault (own evidence always wins)", "sp_skip_cells" in src and "if k not in out:\n                out[k] = v" in src)
    E.CELL_RUN.update(cells=None, good=None, at=0) if isinstance(getattr(E, "CELL_RUN", None), dict) else None
    tab = E.cell_table(NOW) if "now" in E.cell_table.__code__.co_varnames[:2] else E.cell_table()
    ok("F the table carries the pooled cell", ("combo", "nba") in tab, tab)
    E.MAIN_SAVED = os.path.join(E.HERE, "flip.json"); open(E.MAIN_SAVED, "w").write(json.dumps({"shared_pool_off": True}))
    ok("F flipping the switch off drops pooled skips at once (no cache wait)", ("combo", "nba") not in E.cell_table(NOW), E.cell_table(NOW))
    open(E.MAIN_SAVED, "w").write("{}")
    ok("F flipping it back on restores them at once", ("combo", "nba") in E.cell_table(NOW))
    m = mutated("cell_table", ' and CELL_RUN.get("sp", True) == sp_on()', "")
    open(E.MAIN_SAVED, "w").write(json.dumps({"shared_pool_off": True}))
    ok("F mutant (cache ignores the switch) is caught", m is not None and ("combo", "nba") in m(NOW))
    open(E.MAIN_SAVED, "w").write("{}")
    # the except path: ledger unreadable AND the switch just went off -> pooled skips still go
    open(E.MAIN_SAVED, "w").write("{}"); E.CELL_RUN.update(cells=None, good=None, at=0)
    ok("F table has the pooled cell before the flip", ("combo", "nba") in E.cell_table(NOW + 1))
    def broken(*a, **k):
        raise RuntimeError("ledger unreadable")
    real_rows = E.store_rows_strict
    def flip_broken(fn):
        open(E.MAIN_SAVED, "w").write("{}"); E.CELL_RUN.update(cells=None, good=None, at=0); fn(NOW + 2)
        open(E.MAIN_SAVED, "w").write(json.dumps({"shared_pool_off": True})); E.store_rows_strict = broken
        try:
            return fn(NOW + 3)
        finally:
            E.store_rows_strict = real_rows
    ok("F switch off + ledger unreadable: pooled skips dropped", ("combo", "nba") not in flip_broken(E.cell_table))
    m = mutated("cell_table", 'if CELL_RUN.get("pooled") and not sp_on():', 'if False:')
    ok("F mutant (except path keeps pooled skips) is caught", m is not None and ("combo", "nba") in flip_broken(m))
    open(E.MAIN_SAVED, "w").write("{}")
    ok("F the only code that reads the pool is the merge and the view", len(re.findall(r"sp_skip_cells\(|sp_pack\(", ENG.replace(func_src("sp_skip_cells"), "").replace(func_src("sp_view"), ""))) <= 3)
    m = mutated("sp_pooled_verdict", 'and c["agree"] is True', "")
    ok("F mutant (ignore install disagreement) caught", m is not None and m(cell(agree=False))[0] is True)
    m = mutated("sp_pooled_verdict", "and mean < 0 and up < -SP[\"margin\"])", "and True)")
    ok("F mutant (no negative-mean check) caught", m is not None and m(cell(mean=0.3))[0] is True)
    m = mutated("sp_pooled_verdict", 'c["installs"] >= SP["pack_installs"]', "True")
    ok("F mutant (one install is enough) caught", m is not None and m(cell(installs=1))[0] is True)
    m = mutated("sp_skip_cells", "if not b:", "if False:")
    ok("F mutant (no pack still reads) is harmless-or-caught", m is not None)
    m = mutated("sp_pack", "if not sp_on():\n            return None", "if False:\n            return None")
    E.MAIN_SAVED = os.path.join(E.HERE, "off2.json"); open(E.MAIN_SAVED, "w").write(json.dumps({"shared_pool_off": True})); E.SP_RUN.update(pack=None, pack_at=None)
    ok("F mutant (pack used while switch off) caught", m is not None and m(NOW) is not None)
    open(E.MAIN_SAVED, "w").write("{}")


def G():
    # transport: a local bare git repo
    base = tempfile.mkdtemp()
    bare = os.path.join(base, "pool.git")
    git = lambda *a, cwd=base: subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@invalid"] + list(a), cwd=cwd, capture_output=True, text=True)
    git("init", "--bare", "-b", "main", bare)
    seed = os.path.join(base, "seed"); os.makedirs(seed)
    git("init", "-b", "main", cwd=seed); os.makedirs(os.path.join(seed, "pack"))
    json.dump(signed(pack_body()), open(os.path.join(seed, "pack", "analysis_pack.json"), "w"))
    git("add", "-A", cwd=seed); git("commit", "-m", "seed", cwd=seed); git("remote", "add", "origin", bare, cwd=seed); git("push", "origin", "main", cwd=seed)
    fresh(); E.sp_ledger_cells = lambda now: E.sp_cells_from_rows(rows(secret=True), now)
    E.lr_path = lambda: os.path.join(E.HERE, "live_ticks.db"); mkticks(E.lr_path())
    json.dump({"remote": bare, "analyst_pubkey": PUB}, open(os.path.join(E.HERE, "combo_sharedpool.json"), "w"))
    ex = E.sp_export(NOW)
    st = E.sp_sync(NOW, ex)
    ok("G git: sent and got", st["sent"] and st["got"], st)
    ls = git("ls-tree", "-r", "--name-only", "main", cwd=bare).stdout.split()
    pseudo = E.sp_pseudonym()
    mine = [x for x in ls if x.startswith(("contrib/", "ticks/"))]
    ok("G git: only this install's own folders were added", mine and all(("/%s/" % pseudo) in x for x in mine), ls)
    ok("G git: the pack came back and is in use", ("combo", "nba") in E.sp_skip_cells(NOW))
    ok("G git: the view shows counts, never a dollar sign", "$" not in json.dumps(E.sp_view(NOW)) and E.sp_view(NOW)["gave"]["sent"] is True, E.sp_view(NOW))
    blob = subprocess.run(["git", "--git-dir", bare, "log", "-p", "--all"], capture_output=True, text=True).stdout
    ok("G git: nothing secret reached the pool", not re.search(r"SECRET|987654|123\.45|NYKMIA", blob))
    # a plain folder
    fresh(); folder = tempfile.mkdtemp(); E.sp_ledger_cells = lambda now: E.sp_cells_from_rows(rows(), now); E.lr_path = lambda: os.path.join(E.HERE, "none.db")
    json.dump({"dir": folder, "analyst_pubkey": PUB}, open(os.path.join(E.HERE, "combo_sharedpool.json"), "w"))
    ex = E.sp_export(NOW); st = E.sp_sync(NOW, ex)
    ok("G folder: sent", st["sent"] and os.path.isdir(os.path.join(folder, "contrib", E.sp_pseudonym())), st)
    os.makedirs(os.path.join(folder, "pack")); json.dump(signed(pack_body()), open(os.path.join(folder, "pack", "analysis_pack.json"), "w"))
    ok("G folder: pack fetched", E.sp_sync(NOW, ex)["got"])
    # symlinks in a shared folder are never followed
    def outbox_for(folder):
        fresh(); E.sp_ledger_cells = lambda now: E.sp_cells_from_rows(rows(), now); E.lr_path = lambda: os.path.join(E.HERE, "none.db")
        json.dump({"dir": folder, "analyst_pubkey": PUB}, open(os.path.join(E.HERE, "combo_sharedpool.json"), "w"))
        return E.sp_export(NOW)
    f1, away = tempfile.mkdtemp(), tempfile.mkdtemp()
    os.symlink(away, os.path.join(f1, "contrib"))
    ex = outbox_for(f1); st = E.sp_sync(NOW, ex)
    ok("G symlinked sub-folder refused, nothing written through it", st["sent"] is False and os.listdir(away) == [] and st["why"] == "unsafe pool folder", (st, os.listdir(away)))
    f2 = tempfile.mkdtemp(); ex = outbox_for(f2); pseudo = E.sp_pseudonym()
    os.makedirs(os.path.join(f2, "contrib")); os.symlink(away, os.path.join(f2, "contrib", pseudo))
    st = E.sp_sync(NOW, ex)
    ok("G symlinked id folder refused", st["sent"] is False and os.listdir(away) == [], (st, os.listdir(away)))
    f3 = tempfile.mkdtemp(); ex = outbox_for(f3); pseudo = E.sp_pseudonym()
    victim = os.path.join(away, "victim.txt"); open(victim, "w").write("keep")
    os.makedirs(os.path.join(f3, "contrib", pseudo)); os.symlink(victim, os.path.join(f3, "contrib", pseudo, "%s.json" % E.sp_day(NOW)))
    st = E.sp_sync(NOW, ex)
    ok("G symlinked destination file replaced, never written through", open(victim).read() == "keep" and not os.path.islink(os.path.join(f3, "contrib", pseudo, "%s.json" % E.sp_day(NOW))) and st["sent"], st)
    f4 = tempfile.mkdtemp(); ex = outbox_for(f4)
    real = os.path.join(away, "real_pack.json"); json.dump(signed(pack_body()), open(real, "w"))
    os.makedirs(os.path.join(f4, "pack")); os.symlink(real, os.path.join(f4, "pack", "analysis_pack.json"))
    st = E.sp_sync(NOW, ex)
    ok("G symlinked pack file refused", st["got"] is False and E.sp_skip_cells(NOW) == {}, st)
    f5 = tempfile.mkdtemp(); ex = outbox_for(f5)
    os.makedirs(os.path.join(away, "pack")); json.dump(signed(pack_body()), open(os.path.join(away, "pack", "analysis_pack.json"), "w")); os.symlink(os.path.join(away, "pack"), os.path.join(f5, "pack"))
    ok("G symlinked pack folder refused", E.sp_sync(NOW, ex)["got"] is False)
    ok("G import itself refuses a symlink", E.sp_import_pack(os.path.join(f4, "pack", "analysis_pack.json"), NOW)["ok"] is False)
    ok("G git runs with symlinks off", "core.symlinks=false" in func_src("_sp_git"))
    ok("G real reader refuses the symlinked pack", E._sp_read_pack(f4) is None and E._sp_read_pack(f5) is None)
    # hard link: a pre-existing destination that is a hard link to a victim must not be modified
    f8 = tempfile.mkdtemp(); ex = outbox_for(f8); pseudo = E.sp_pseudonym(); day = E.sp_day(NOW)
    hv = os.path.join(away, "hard_victim.txt"); open(hv, "w").write("keep")
    os.makedirs(os.path.join(f8, "contrib", pseudo)); os.link(hv, os.path.join(f8, "contrib", pseudo, "%s.json" % day))
    st = E.sp_sync(NOW, ex)
    ok("G hard-linked destination is replaced, victim untouched", open(hv).read() == "keep" and st["sent"], st)

    def mutated2(name, pairs):
        real = getattr(E, name); src = func_src(name)
        for o, n in pairs:
            if src.count(o) != 1:
                return None
            src = src.replace(o, n)
        exec(src, E.__dict__); m = getattr(E, name); setattr(E, name, real)
        return m
    srcf = os.path.join(away, "s.json"); open(srcf, "w").write("{}")
    m = mutated2("_sp_copy_in", [('os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=dfd)', 'os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600, dir_fd=dfd)'),
                                 ('            tmp = ".tmp-%s-%d" % (name, os.getpid())', '            tmp = name'), ("                os.unlink(tmp, dir_fd=dfd)", "                pass")])
    f9 = tempfile.mkdtemp(); hv2 = os.path.join(away, "hv2.txt"); open(hv2, "w").write("keep"); os.makedirs(os.path.join(f9, "contrib", "0123456789abcdef"))
    os.link(hv2, os.path.join(f9, "contrib", "0123456789abcdef", "x.json"))
    if m:
        m(f9, "contrib", "0123456789abcdef", srcf, "x.json")
    ok("G mutant (write straight into the existing file) is caught: it would corrupt the hard-linked victim", m is not None and open(hv2).read() == "{}")
    m = mutated2("_sp_dir_fd", [("os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW", "os.O_RDONLY | os.O_DIRECTORY")])
    f10 = tempfile.mkdtemp(); aw3 = tempfile.mkdtemp(); os.symlink(aw3, os.path.join(f10, "contrib"))
    mfd = m(f10, ["contrib"]) if m else None
    ok("G mutant (symlinked folder followed) is caught", mfd is not None)
    if mfd is not None:
        os.close(mfd)
    ok("G real code refuses a symlinked intermediate folder", E._sp_dir_fd(f10, ["contrib"]) is None and E._sp_copy_in(f10, "contrib", "0123456789abcdef", srcf, "x.json") is False and os.listdir(aw3) == [])
    m = mutated2("_sp_read_pack", [("os.O_RDONLY | os.O_NOFOLLOW | getattr(os, \"O_NONBLOCK\", 0), dir_fd=dfd", "os.O_RDONLY | getattr(os, \"O_NONBLOCK\", 0), dir_fd=dfd")])
    ok("G mutant (pack file symlink followed) is caught", m is not None and m(f4) is not None)
    f11 = tempfile.mkdtemp(); os.makedirs(os.path.join(f11, "pack")); os.mkfifo(os.path.join(f11, "pack", "analysis_pack.json"))
    import signal
    signal.alarm(20)
    try:
        ok("G a FIFO in place of the pack is refused without hanging", E._sp_read_pack(f11) is None)
        m = mutated2("_sp_read_pack", [("            if not _stat.S_ISREG(st.st_mode) or st.st_size > SP[\"pack_bytes\"]:\n                return None\n", "")])
        ok("G mutant (no regular-file check) is caught: it accepts the FIFO", m is not None and m(f11) is not None)
    finally:
        signal.alarm(0)
    E._sp_fd_ok_real = E._sp_fd_ok; E._sp_fd_ok = lambda: False
    try:
        ok("G without directory-fd support the export is skipped, not crashed", E._sp_copy_in(tempfile.mkdtemp(), "contrib", "0123456789abcdef", srcf, "x.json") is False and E._sp_read_pack(f4) is None)
    finally:
        E._sp_fd_ok = E._sp_fd_ok_real
    # nothing configured, off, bad addresses
    fresh(); ex = E.sp_export(NOW)
    ok("G no pool set up: nothing leaves", E.sp_sync(NOW, ex)["sent"] is False and E.sp_sync(NOW, ex)["why"] == "no pool set up")
    fresh(on=False); json.dump({"dir": folder}, open(os.path.join(E.HERE, "combo_sharedpool.json"), "w"))
    n0 = sum(len(f) for _, _, f in os.walk(folder))
    E.sp_tick(NOW)
    ok("G switch off: tick sends nothing", sum(len(f) for _, _, f in os.walk(folder)) == n0 and E.sp_sync(NOW)["why"] == "off")
    for bad in ("--upload-pack=evil", "http://evil.example/x", "ext::sh -c id", "https://github.com/a/b; rm -rf /", "../x"):
        fresh(); json.dump({"remote": bad}, open(os.path.join(E.HERE, "combo_sharedpool.json"), "w"))
        ok("G unsafe remote ignored: " + bad[:20], E.sp_conf()["remote"] == "")
    ok("G source: clone uses --", '["clone", "--", conf["remote"]' in ENG)
    fresh(on=False)
    ok("G off view says so", "off" in E.sp_view(NOW)["text"].lower() and E.sp_view(NOW)["on"] is False)
    ok("G view has no money words", not re.search(r"\$|dollar|balance|stake", json.dumps(E.sp_view(NOW)).lower()))
    ok("G JS card is words and counts", "What I gave" in SET and "What I got" in SET and "$" not in SET[SET.index("function spLine"):SET.index("function chchLine")].replace("${", ""))
    m = mutated("sp_sync", 'if ROLE_BACKUP or not sp_on():', 'if ROLE_BACKUP:')
    fresh(on=False); json.dump({"dir": folder}, open(os.path.join(E.HERE, "combo_sharedpool.json"), "w"))
    os.makedirs(os.path.join(E.HERE, "combo_sharedpool", "outbox"), exist_ok=True); open(os.path.join(E.HERE, "combo_sharedpool", "outbox", "cells_x.json"), "w").write("{}")
    rr = m(NOW) if m else {}
    ok("G mutant (sync ignores the switch) caught", m is not None and rr.get("sent") is True)
    m = mutated("sp_export", 'if ROLE_BACKUP or not sp_on():', 'if ROLE_BACKUP:')
    fresh(on=False); E.sp_ledger_cells = lambda now: E.sp_cells_from_rows(rows(), now)
    ok("G mutant (export ignores the switch) caught", m is not None and m(NOW) != {})


def H():
    # forged sums, flat se, outbox pruning, delivered-once, git failures
    good = {"type": "combo", "league": "nba", "n": 30, "wins": 6, "days": 9, "sum_r": -12.0, "sum_r2": 15.0}
    ok("H a possible cell passes", E.sp_clean_cell(dict(good)) is not None)
    for nm, kw in (("sum below -n", dict(n=20, sum_r=-1e5)), ("sum above 10n", dict(sum_r=400.0)), ("sum_r2 over 100n", dict(sum_r2=4000.0)), ("sum_r2 under s^2/n", dict(sum_r=-12.0, sum_r2=1.0))):
        ok("H forged cell refused: " + nm, E.sp_clean_cell(dict(good, **kw)) is None, kw)
    m = mutated("sp_clean_cell", "if not (-n <= s <= 10 * n and q <= 100 * n and q * n >= s * s - 1e-6):", "if False:")
    ok("H mutant (no sum consistency check) is caught", m is not None and m(dict(good, n=20, sum_r=-1e5, sum_r2=1e9 / 10)) is not None)
    fresh(pub=PUB)
    for se in (0.0, 0.03):
        c = {"type": "combo", "league": "nba", "n": 50, "wins": 5, "days": 9, "installs": 3, "mean": -0.5, "se": se, "agree": True}
        ok("H pack cell with se=%s %s" % (se, "refused" if se == 0 else "kept"), (E.sp_check_pack(signed(pack_body(cells=[c])), NOW, PUB)[0] is None) == (se == 0))
    m = mutated("sp_check_pack", " or (n > 1 and se == 0):", ":")
    c0 = {"type": "combo", "league": "nba", "n": 50, "wins": 5, "days": 9, "installs": 3, "mean": -0.5, "se": 0.0, "agree": True}
    ok("H mutant (flat se accepted) is caught", m is not None and m(signed(pack_body(cells=[c0])), NOW, PUB)[0] is not None)
    # the outbox keeps only the last keep_days
    fresh(); E.sp_ledger_cells = lambda now: E.sp_cells_from_rows(rows(), now); E.lr_path = lambda: os.path.join(E.HERE, "none.db")
    ob = os.path.join(E.HERE, "combo_sharedpool", "outbox"); os.makedirs(ob)
    for fn in ("cells_2020-01-01.json", "ticks_2020-01-01_5.json.gz", "cells_%s.json" % E.sp_day(NOW - 86400)):
        open(os.path.join(ob, fn), "w").write("{}")
    E.sp_export(NOW)
    left = sorted(os.listdir(ob))
    ok("H old outbox files pruned, recent kept", "cells_2020-01-01.json" not in left and "ticks_2020-01-01_5.json.gz" not in left and "cells_%s.json" % E.sp_day(NOW - 86400) in left, left)
    m = mutated("sp_export", "if m and m.group(1) < old:", "if False:")
    E.HERE = tempfile.mkdtemp(); E.MAIN_SAVED = os.path.join(E.HERE, "s.json"); open(E.MAIN_SAVED, "w").write("{}")
    ob = os.path.join(E.HERE, "combo_sharedpool", "outbox"); os.makedirs(ob); open(os.path.join(ob, "cells_2020-01-01.json"), "w").write("{}")
    if m:
        m(NOW)
    ok("H mutant (no pruning) is caught", m is not None and "cells_2020-01-01.json" in os.listdir(ob))

    # git: cells only (no ticks folder), sent only after the push, delivered once, failures are not "sent"
    def repo(with_ticks):
        base = tempfile.mkdtemp(); bare = os.path.join(base, "pool.git")
        g = lambda *a, cwd=base: subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@invalid"] + list(a), cwd=cwd, capture_output=True, text=True)
        g("init", "--bare", "-b", "main", bare); seed = os.path.join(base, "seed"); os.makedirs(seed); g("init", "-b", "main", cwd=seed)
        open(os.path.join(seed, "README"), "w").write("x"); g("add", "-A", cwd=seed); g("commit", "-m", "s", cwd=seed); g("remote", "add", "origin", bare, cwd=seed); g("push", "origin", "main", cwd=seed)
        fresh(); E.sp_ledger_cells = lambda now: E.sp_cells_from_rows(rows(), now)
        E.lr_path = (lambda: os.path.join(E.HERE, "live_ticks.db")) if with_ticks else (lambda: os.path.join(E.HERE, "none.db"))
        if with_ticks:
            mkticks(E.lr_path())
        json.dump({"remote": bare, "analyst_pubkey": PUB}, open(os.path.join(E.HERE, "combo_sharedpool.json"), "w"))
        return bare, g
    def tree(bare, g):
        return g("ls-tree", "-r", "--name-only", "main", cwd=bare).stdout.split()
    bare, g = repo(False)
    ex = E.sp_export(NOW); st = E.sp_sync(NOW, ex)
    ok("H cells-only sync (no ticks folder) really pushes and says sent", st["sent"] is True and any(x.startswith("contrib/") for x in tree(bare, g)), (st, tree(bare, g)))
    ok("H the card says sent only then", E.sp_view(NOW)["gave"]["sent"] is True)
    m = mutated("sp_sync", 'paths = [x + "/" + pseudo for x in ("contrib", "ticks", "xhold") if os.path.isdir(os.path.join(root, x, pseudo))]', 'paths = [x + "/" + pseudo for x in ("contrib", "ticks", "xhold")]')
    bare, g = repo(False); ex = E.sp_export(NOW); st = m(NOW, ex) if m else {}
    ok("H mutant (add a path that does not exist) is caught: it fails to send", m is not None and st.get("sent") is False and tree(bare, g) == ["README"], st)
    bare, g = repo(True); ex = E.sp_export(NOW); st = E.sp_sync(NOW, ex)
    ok("H cells + ticks pushed", st["sent"] and any(x.startswith("ticks/") for x in tree(bare, g)), (st, tree(bare, g)))
    calls = []; real = E._sp_copy_in
    E._sp_copy_in = lambda root, sub, pseudo, src, name: (calls.append(name), real(root, sub, pseudo, src, name))[1]
    try:
        ex2 = E.sp_export(NOW); E.sp_sync(NOW, ex2)
    finally:
        E._sp_copy_in = real
    ok("H a second sync copies only today's cells, never the tick files again", [c for c in calls if c.endswith(".json.gz")] == [] and len(calls) <= 1, calls)
    m = mutated("sp_sync", "if not sub or (fn in done and not fn.startswith(\"cells_\" + today)):", "if not sub:")
    calls.clear(); E._sp_copy_in = lambda root, sub, pseudo, src, name: (calls.append(name), real(root, sub, pseudo, src, name))[1]
    try:
        if m:
            m(NOW, E.sp_export(NOW))
    finally:
        E._sp_copy_in = real
    ok("H mutant (re-copy everything) is caught", m is not None and any(c.endswith(".json.gz") for c in calls), calls)
    # the pool goes away: a failed pull/push is not "sent"
    bare, g = repo(False); E.sp_sync(NOW, E.sp_export(NOW))
    sp_repo = os.path.join(E.HERE, "combo_sharedpool", "repo")
    subprocess.run(["git", "remote", "set-url", "origin", os.path.join(bare, "gone")], cwd=sp_repo, capture_output=True)
    st = E.sp_sync(NOW + 86400, E.sp_export(NOW + 86400))
    ok("H unreachable pool: not sent, the card says not sent", st["sent"] is False and E.sp_view(NOW)["gave"]["sent"] is False, st)
    # a push the pool refuses leaves a local commit: the next sync must still send it, and nothing says "sent" before then
    m_push = mutated("sp_sync", 'if _sp_git(["rev-parse", "--verify", "-q", "HEAD"], root)[0] and not _sp_git(["push", "origin", "HEAD"], root, 180, tx)[0]:', 'if False:')
    def rejected_then_ok(fn):
        bare, g = repo(False); ex = E.sp_export(NOW)
        hook = os.path.join(bare, "hooks", "pre-receive"); open(hook, "w").write("#!/bin/sh\necho no >&2\nexit 1\n"); os.chmod(hook, 0o755)
        s1 = fn(NOW, ex); os.remove(hook)
        s2 = fn(NOW + 60, ex)
        return s1, s2, tree(bare, g)
    s1, s2, t_ = rejected_then_ok(E.sp_sync)
    ok("H a rejected push is not sent", s1["sent"] is False and s1["why"] == "couldn't send", s1)
    ok("H the next sync pushes the kept local commit and only then says sent", s2["sent"] is True and any(x.startswith("contrib/") for x in t_), (s2, t_))
    s1, s2, t_ = rejected_then_ok(m_push) if m_push else ({}, {}, [])
    ok("H mutant (never pushes) is caught: it claims sent with nothing in the pool", m_push is not None and s2.get("sent") is True and not any(x.startswith("contrib/") for x in t_))
    m_ign = mutated("sp_sync", 'and not _sp_git(["push", "origin", "HEAD"], root, 180, tx)[0]:', 'and False:')
    s1, s2, t_ = rejected_then_ok(m_ign) if m_ign else ({}, {}, [])
    ok("H mutant (push result ignored) is caught", m_ign is not None and s1.get("sent") is True)
    # a failed pull must stop the sync (not fall through to a push from a stale clone)
    m_pull = mutated("sp_sync", 'if not ok and _sp_git(["rev-parse", "--verify", "-q", "HEAD"], repo)[0]:', 'if False:')
    for fnx, nm in ((E.sp_sync, "real"), (m_pull, "mutant")):
        if fnx is None:
            continue
        bare, g = repo(False); E.sp_sync(NOW, E.sp_export(NOW)); sp_repo = os.path.join(E.HERE, "combo_sharedpool", "repo")
        subprocess.run(["git", "remote", "set-url", "origin", os.path.join(bare, "gone")], cwd=sp_repo, capture_output=True)
        stp = fnx(NOW + 86400, E.sp_export(NOW + 86400))
        if nm == "real":
            ok("H a failed pull stops the sync before anything is sent", stp["sent"] is False and stp["why"] == "can't reach the pool", stp)
        else:
            ok("H mutant (failed pull ignored) is caught", stp.get("why") != "can't reach the pool", stp)
    ok("H mutants exist", m_pull is not None)



for nm, fn in (("A", A), ("B", B), ("C", C), ("D", D), ("E", E_), ("F", F), ("G", G), ("H", H)):
    section(nm, fn)
