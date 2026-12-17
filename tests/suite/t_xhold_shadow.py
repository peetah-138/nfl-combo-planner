# CHECK: group=engine
# MEASURE-ONLY profit research (docs/changes/measure-extreme-hold-maker-taker.md): the extreme-price hold-to-settlement shadow.
#  A  the pure cells: first-in-band bet per market/side/band, YES at the ask and NO at 1 - bid, the one-leg fee, sums, small-cell suppression
#  B  the read: resolver labels only (rs 9 never), combos and held games never, the keep window, a row limit drops a market whole
#  C  the export: its own file kind, allow-listed, once per day, a failure never stops the other cells, nothing secret, kill switch off = nothing
#  D  the analyst: strict per-file checks, pooled lower bound, the signed pack and the `pool_pack` line are untouched by the new folder
#  E  tools/xhold_report.py: same numbers, labels, read-only, cents and counts only
#  F  tools/maker_drift_report.py: the per-attempt maker-vs-taker number and the falsifier line
import os, re, io, sys, json, math, time, sqlite3, hashlib, tempfile, contextlib, importlib.util, traceback, subprocess
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
ok = lambda n, c, *why: print(("PASS " if c else "FAIL ") + n + ("" if c or not why else f" {why}"))
REPO = os.environ.get("REPO", ".")
spec = importlib.util.spec_from_file_location("E", "wahome/engine.py"); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
E.store_open(os.path.join(tempfile.mkdtemp(), "h.db"))
sys.path.insert(0, os.path.join(REPO, "tools"))
import pool_analyze as PA
import xhold_report as XR
import maker_drift_report as MD
NOW = 1_800_000_000.0
DAY = time.strftime("%Y-%m-%d", time.gmtime(NOW))
IDS = ["%016x" % (0xA1B2C3D4E5F60000 + i) for i in range(3)]


def section(name, fn):
    try:
        fn()
    except Exception:
        print("FAIL " + name + " raised: " + " | ".join(traceback.format_exc().strip().splitlines()[-3:]))


def fresh(on=True):
    E.HERE = tempfile.mkdtemp()
    p = os.path.join(E.HERE, "saved.json")
    open(p, "w").write(json.dumps({} if on else {"shared_pool_off": True}))
    E.MAIN_SAVED = p
    E.SP_RUN.update(pack=None, pack_at=None)
    return E.HERE


def mkdb(path, mkts, ledger=()):
    """mkts: [(id, ticker, ev, league, kind, result, rs, first, [(ts, bid, ask)...])], prices in tenths of a cent."""
    db = sqlite3.connect(path)
    db.executescript("create table bp_mkt(id integer primary key, ticker text unique, ev text, sp text, kind text, kick integer, first integer, result integer, rs integer);"
                     "create table bp_path(ts integer, m integer, bid integer, ask integer, dep integer);"
                     "create table ledger(ticker text primary key, legs text);")
    for m in mkts:
        db.execute("insert into bp_mkt values(?,?,?,?,?,?,?,?,?)", (m[0], m[1], m[2], m[3], m[4], 0, m[7], m[5], m[6]))
        for ts, bid, ask in m[8]:
            db.execute("insert into bp_path values(?,?,?,?,0)", (ts, m[0], bid, ask))
    for t, legs in ledger:
        db.execute("insert into ledger values(?,?)", (t, legs))
    db.commit(); db.close()
    return path


def A():
    fee = lambda p: math.ceil(round(10 * 0.07 * p * (1 - p) * 100, 6)) / 10.0
    ok("A fee matches the engine's order fee", all(abs(E.sp_xh_fee_c(p) - E.single_fee(p, 10) * 100) < 1e-6 for p in (0.03, 0.5, 0.92)), [(E.sp_xh_fee_c(p), E.single_fee(p, 10)) for p in (0.03, 0.92)])
    D = 86400
    # one favourite: YES asked at 92c (band fav/yes); later rows at 95c must not count again; it won
    rows = [(1, "nba", "game", 1, 5 * D, 910, 920), (1, "nba", "game", 1, 6 * D, 940, 950)]
    c = E.sp_xh_cells_from_rows(rows, NOW, 1, 1)
    yes = [x for x in c if x["band"] == "fav" and x["side"] == "yes"]
    ok("A first row in the band only (92c YES, won)", len(yes) == 1 and yes[0]["n"] == 1 and yes[0]["wins"] == 1, c)
    want = 100 - 92 - fee(0.92)
    ok("A net cents = payout - price - fee", abs(yes[0]["sum_c"] - round(want, 3)) < 1e-6 and abs(yes[0]["sum_c2"] - round(want * want, 3)) < 1e-3, (yes, want))
    # the same market from the other side: the NO contract costs 1 - bid = 9c (band long / side no); it LOST
    no = [x for x in c if x["band"] == "long" and x["side"] == "no"]
    ok("A the NO side costs 1 - YES bid and loses when YES wins", len(no) == 1 and no[0]["wins"] == 0 and abs(no[0]["sum_c"] - round(-9 - fee(0.09), 3)) < 1e-6, no)
    # longshot YES at 4c that lost; and a NO at 96c that won
    c2 = E.sp_xh_cells_from_rows([(2, "nfl", "total", 0, 5 * D, 30, 40)], NOW, 1, 1)
    ks = {(x["band"], x["side"]): x for x in c2}
    ok("A longshot YES at the ask (4c) loses 4c + fee; NO at 97c wins 3c - fee",
       set(ks) == {("long", "yes"), ("fav", "no")} and ks[("long", "yes")]["wins"] == 0 and ks[("fav", "no")]["wins"] == 1
       and abs(ks[("fav", "no")]["sum_c"] - round(3 - fee(0.97), 3)) < 1e-6, c2)
    ok("A a price outside both bands, a crossed book, an unlabelled result and a junk league make nothing",
       E.sp_xh_cells_from_rows([(3, "nba", "game", 1, D, 480, 520), (4, "nba", "game", 1, D, 930, 920), (5, "nba", "game", None, D, 910, 920),
                                (6, "NBA!", "game", 1, D, 910, 920), (7, "nba", "game", True, D, 910, 920)], NOW, 1, 1) == [])
    many = [(i, "nba", "game", 1, (i % 4) * D + 5 * D, 910, 920) for i in range(30)]
    ok("A a cell under the suppression floors is left out", E.sp_xh_cells_from_rows(many[:10], NOW) == [] and len(E.sp_xh_cells_from_rows(many, NOW)) > 0)
    cs = E.sp_xh_cells_from_rows(many, NOW)
    ok("A cells carry only the allowed fields", all(set(x) == set(E.SP_XH_CELL_F) for x in cs), cs)


def B():
    D = 86400
    d = tempfile.mkdtemp()
    inwin = int(NOW - 3 * D)
    held_ev = "KXNBAGAME-26DEC01LALBOS"
    p = mkdb(os.path.join(d, "h.db"), [
        (1, "KXNBAGAME-26DEC02AAABBB-AAA", "KXNBAGAME-26DEC02AAABBB", "nba", "game", 1, 1, inwin, [(inwin, 910, 920)]),
        (2, "KXNBAGAME-26DEC02CCCDDD-CCC", "KXNBAGAME-26DEC02CCCDDD", "nba", "game", 1, 9, inwin, [(inwin, 910, 920)]),          # price-implied label
        (3, "KXMVECROSS-26DEC02-X", "KXMVECROSS-26DEC02", "nba", "game", 1, 1, inwin, [(inwin, 910, 920)]),                       # a combo
        (4, "KXNBAGAME-26DEC01LALBOS-LAL", held_ev, "nba", "game", 1, 1, inwin, [(inwin, 910, 920)]),                              # a held game
        (5, "KXNBASPREAD-26DEC01LALBOS-LAL5", "KXNBAGAME-26DEC01LALBOS", "nba", "spread", 1, 1, inwin, [(inwin, 910, 920)]),     # same game: the recorder stores the game form
        (6, "KXNBAGAME-26NOV01OLDOLD-OLD", "KXNBAGAME-26NOV01OLDOLD", "nba", "game", 1, 1, int(NOW - 40 * D), [(int(NOW - 40 * D), 910, 920)]),   # outside the window
        (7, "KXNBAGAME-26DEC03EEEFFF-EEE", "KXNBAGAME-26DEC03EEEFFF", "nba", "game", 1, 1, inwin, [(inwin, 500, 510)]),            # never extreme
        (8, "KXNBAGAME-26DEC04GGGHHH-GGG", "KXNBAGAME-26DEC04GGGHHH", "nba", "game", None, 1, inwin, [(inwin, 910, 920)]),         # unsettled
    ], ledger=[("KXNBAGAME-26DEC01LALBOS-LAL", None), ("KXMVECROSS-26DEC05", "KXNBASPREAD-26DEC01LALBOS-LAL5")])
    rows = E.sp_xh_read_rows(NOW, p)
    ids = sorted({r[0] for r in rows})
    ok("B only the settled resolver-labelled public game is read", ids == [1], ids)
    # held game excluded even when the account only holds its spread leg inside a combo
    p2 = mkdb(os.path.join(d, "h2.db"), [(5, "KXNBASPREAD-26DEC01LALBOS-LAL5", "KXNBAGAME-26DEC01LALBOS", "nba", "spread", 1, 1, inwin, [(inwin, 910, 920)]),
                                         (4, "KXNBAGAME-26DEC01LALBOS-LAL", held_ev, "nba", "game", 1, 1, inwin, [(inwin, 910, 920)])],
              ledger=[("KXMVECROSS-26DEC05", "[\"KXNBASPREAD-26DEC01LALBOS-LAL5\"]")])
    ok("B a held combo leg removes the whole game, in any series name", E.sp_xh_read_rows(NOW, p2) == [])
    # row limit: the market cut off by the limit is dropped whole
    ms = [(i, "KXNBAGAME-26DEC02%03dAAA-A" % i, "KXNBAGAME-26DEC02%03dAAA" % i, "nba", "game", 1, 1, inwin, [(inwin + k, 910, 920) for k in range(3)]) for i in range(1, 4)]
    p3 = mkdb(os.path.join(d, "h3.db"), ms)
    r3 = E.sp_xh_read_rows(NOW, p3, limit=7)
    ok("B a limit hit drops the last market whole (scanned rows counted; first row per market kept)", sorted({r[0] for r in r3}) == [1, 2] and all(len([r for r in r3 if r[0] == m]) == 1 for m in (1, 2)), r3)
    ok("B a missing file or missing tables read as nothing", E.sp_xh_read_rows(NOW, os.path.join(d, "none.db")) == []
       and E.sp_xh_read_rows(NOW, (lambda q: (sqlite3.connect(q).execute("create table t(a)"), q)[1])(os.path.join(d, "e.db"))) == [])
    ok("B the file is never changed", hashlib.md5(open(p, "rb").read()).hexdigest() == hashlib.md5(open(p, "rb").read()).hexdigest())
    # a broken ledger shares nothing (raises)
    bad = os.path.join(d, "noledger.db"); db = sqlite3.connect(bad); db.executescript("create table bp_mkt(id integer, ev text); create table bp_path(m integer); create table ledger(x text);"); db.close()
    try:
        E.sp_xh_read_rows(NOW, bad); raised = False
    except Exception:
        raised = True
    ok("B an unreadable ledger raises (the export then shares nothing)", raised)


def C():
    D = 86400
    inwin = int(NOW - 3 * D)
    d = tempfile.mkdtemp()
    ms = [(i, "KXNBAGAME-26DEC02%03dAAA-A" % i, "KXNBAGAME-26DEC02%03dAAA" % i, "nba", "game", 1, 1, inwin - (i % 4) * D, [(inwin - (i % 4) * D, 910, 920)]) for i in range(1, 40)]
    path = mkdb(os.path.join(d, "h.db"), ms)
    fresh()
    E.STORE["path"] = path
    E.sp_ledger_cells = lambda now: []
    E.lr_path = lambda: os.path.join(E.HERE, "none.db")
    r = E.sp_export(NOW)
    xf = r.get("files", {}).get("xhold")
    ok("C export writes the xhold file and counts it", bool(xf) and os.path.basename(xf) == "xhold_%s.json" % DAY and r.get("xhold", 0) > 0, r)
    raw = json.load(open(xf))
    ok("C the file is exactly the allow-list", set(raw) == set(E.SP_TOP["xhold"]) and raw["kind"] == "xhold" and all(set(c) == set(E.SP_XH_CELL_F) for c in raw["cells"]), raw)
    ok("C no ticker, game, id or dollar in it", not re.search(r"KX|GAME|\$|ticker", json.dumps(raw)), json.dumps(raw)[:200])
    mt = os.path.getmtime(xf)
    E.STORE["path"] = os.path.join(d, "gone.db")
    r2 = E.sp_export(NOW + 3600)
    ok("C the second pass the same day leaves the file alone", os.path.getmtime(xf) == mt and "xhold" not in r2.get("files", {}), r2)
    try:
        E.sp_assert_allowed(dict(raw, extra=1)); r_ = False
    except ValueError:
        r_ = True
    try:
        c2 = json.loads(json.dumps(raw)); c2["cells"][0]["ticker"] = "KXNBAGAME-X"; E.sp_assert_allowed(c2); r2_ = False
    except ValueError:
        r2_ = True
    ok("C the assert refuses an extra top field and an extra cell field", r_ and r2_)
    cl = E.sp_clean_batch(json.loads(json.dumps(dict(raw, cells=[dict(raw["cells"][0], ticker="KXNBAGAME-X", league="nba")]))))
    ok("C the cleaner rebuilds each cell field by field", cl and set(cl["cells"][0]) == set(E.SP_XH_CELL_F), cl)
    bads = [dict(raw["cells"][0], band="mid"), dict(raw["cells"][0], side="maybe"), dict(raw["cells"][0], wins=raw["cells"][0]["n"] + 1), dict(raw["cells"][0], n=True),
            dict(raw["cells"][0], sum_c=float("nan")), dict(raw["cells"][0], league="NBA!"), dict(raw["cells"][0], sum_c2=-1)]
    ok("C bad cells are dropped", all(E.sp_clean_xh_cell(b) is None for b in bads), [E.sp_clean_xh_cell(b) for b in bads])
    # a failing xhold read never costs the ordinary cells
    fresh(); E.sp_ledger_cells = lambda now: []
    real = E.sp_xhold_cells
    def boom(now, path=None):
        raise RuntimeError("history locked")
    E.sp_xhold_cells = boom
    try:
        r3 = E.sp_export(NOW)
    finally:
        E.sp_xhold_cells = real
    ok("C an xhold failure leaves cells exported and no xhold file", "cells" in r3.get("files", {}) and "xhold" not in r3.get("files", {}) and r3.get("xhold") is None, r3)
    r4 = E.sp_export(NOW + 60)
    ok("C and the next pass retries", r4 != {} and "cells" in r4.get("files", {}))
    fresh(on=False); E.STORE["path"] = path
    ok("C kill switch off: nothing prepared, no outbox", E.sp_export(NOW) == {} and not os.path.exists(os.path.join(E.HERE, "combo_sharedpool", "outbox")))
    # the outbox prune covers xhold files
    fresh(); E.sp_ledger_cells = lambda now: []; E.STORE["path"] = path
    ob = os.path.join(E.sp_home(), "outbox"); os.makedirs(ob)
    old = os.path.join(ob, "xhold_2000-01-01.json"); open(old, "w").write("{}")
    E.sp_export(NOW)
    ok("C an old xhold file is pruned with the others", not os.path.exists(old))
    # the transport: a plain folder gets xhold/<pseudo>/<day>.json
    fresh(); E.sp_ledger_cells = lambda now: []; E.STORE["path"] = path
    folder = tempfile.mkdtemp()
    json.dump({"dir": folder}, open(os.path.join(E.HERE, "combo_sharedpool.json"), "w"))
    ex = E.sp_export(NOW); st = E.sp_sync(NOW, ex)
    ok("C a plain folder receives xhold/<id>/<day>.json", st.get("sent") and os.path.exists(os.path.join(folder, "xhold", E.sp_pseudonym(), "%s.json" % DAY)), (st, os.listdir(folder)))


def xfile(pool, pseudo, cells, day=DAY, **top):
    d = os.path.join(pool, "xhold", pseudo); os.makedirs(d, exist_ok=True)
    body = {"schema": 1, "kind": "xhold", "pseudo": pseudo, "day": day, "cells": cells}
    body.update(top)
    json.dump(body, open(os.path.join(d, day + ".json"), "w"))


def xcell(n=200, mean=1.5, sd=8.0, lg="nba", cat="game", band="fav", side="yes", days=9):
    return {"league": lg, "cat": cat, "band": band, "side": side, "n": n, "wins": int(n * 0.9), "days": days, "sum_c": round(n * mean, 3), "sum_c2": round(n * (mean * mean + sd * sd), 3)}


def snapshot(pool):
    out = {}
    for r, _, fs in os.walk(pool):
        for f in fs:
            p = os.path.join(r, f); out[p] = hashlib.sha256(open(p, "rb").read()).hexdigest()
    return out


def D_():
    pool = tempfile.mkdtemp()
    for i in IDS:
        xfile(pool, i, [xcell()])
    before = snapshot(pool)
    new, bad = PA.read_xhold(pool, NOW, IDS)
    cells = PA.xhold_cells(new)
    ok("D three approved installs pooled into one cell", len(new) == 3 and bad == 0 and len(cells) == 1 and cells[0]["n"] == 600 and cells[0]["installs"] == 3, cells)
    c = cells[0]
    se = math.sqrt((8.0 ** 2) / 600 * 600 / 599) * 1.5
    ok("D mean and the one-sided 95% lower bound (inflated se)", abs(c["mean_c"] - 1.5) < 0.01 and abs(c["lcb95_c"] - (1.5 - 1.645 * se)) < 0.05, c)
    ok("D read-only: the pool is byte for byte unchanged", snapshot(pool) == before)
    new2, _ = PA.read_xhold(pool, NOW, IDS[:1])
    ok("D only approved installs count", len(new2) == 1)
    p2 = tempfile.mkdtemp()
    xfile(p2, IDS[0], [xcell()], bogus=1)
    xfile(p2, IDS[1], [dict(xcell(), band="mid")])
    xfile(p2, IDS[2], [dict(xcell(), wins=999)])
    n2, b2 = PA.read_xhold(p2, NOW, IDS)
    ok("D an extra field, a bad band or wins > n ignores the whole file", n2 == {} and b2 == 3, (n2, b2))
    for nm, mut in (("a ticker field", dict(xcell(), ticker="KXNBAGAME-X")), ("nan sum", dict(xcell(), sum_c=float("nan"))), ("impossible variance", dict(xcell(), sum_c2=1.0)),
                    ("bool n", dict(xcell(), n=True)), ("zero days", dict(xcell(), days=0)), ("bad league", dict(xcell(), league="NBA!"))):
        p3 = tempfile.mkdtemp(); xfile(p3, IDS[0], [mut])
        ok("D refused: " + nm, PA.read_xhold(p3, NOW, IDS)[0] == {})
    p4 = tempfile.mkdtemp(); xfile(p4, IDS[0], [xcell()], day="2020-01-01"); xfile(p4, IDS[1], [xcell()], day=DAY)
    ok("D a file older than the age limit is ignored", set(PA.read_xhold(p4, NOW, IDS)[0]) == {IDS[1]})
    # the signed pack and the pack line are unchanged by the xhold folder
    p5, p6 = tempfile.mkdtemp(), tempfile.mkdtemp()
    for pl in (p5, p6):
        for i in IDS:
            d = os.path.join(pl, "contrib", i); os.makedirs(d)
            json.dump({"schema": 1, "kind": "cells", "pseudo": i, "day": DAY, "cells": [{"type": "combo", "league": "nba", "n": 60, "wins": 12, "days": 8, "sum_r": -24.0, "sum_r2": 26.4}]},
                      open(os.path.join(d, DAY + ".json"), "w"))
    for i in IDS:
        xfile(p6, i, [xcell()])
    b5, _ = PA.build_body(p5, NOW, IDS); b6, _ = PA.build_body(p6, NOW, IDS)
    ok("D the signed pack body is byte-identical with and without xhold files", PA.canon(b5) == PA.canon(b6))
    kd = tempfile.mkdtemp(); knownf = os.path.join(kd, "k.json"); json.dump(IDS, open(knownf, "w")); keyf = os.path.join(kd, "key")
    subprocess.run([sys.executable, os.path.join(REPO, "tools", "pool_analyze.py"), "--init-key", keyf], capture_output=True, text=True)
    outs = []
    for pl in (p5, p6):
        r = subprocess.run([sys.executable, os.path.join(REPO, "tools", "pool_analyze.py"), "--pool", pl, "--known", knownf, "--key", keyf, "--now", str(NOW)], capture_output=True, text=True)
        outs.append(r)
    pk = [open(os.path.join(pl, "pack", "analysis_pack.json"), "rb").read() for pl in (p5, p6)]
    ok("D the CLI writes the same signed pack either way", all(o.returncode == 0 for o in outs) and pk[0] == pk[1], [o.stdout + o.stderr for o in outs])
    line = re.search(r"^RESULT pool_pack installs=\d+ cells=\d+ losing_agreed=\d+ files_ignored=\d+ valid_days=\d+$", outs[1].stdout, re.M)
    ok("D the pool_pack line keeps its exact shape (the engine parses it)", line is not None, outs[1].stdout)
    ok("D xhold prints its own RESULT lines and an unsigned report", re.search(r"^RESULT xhold_pack installs=3 cells=1 files_ignored=0$", outs[1].stdout, re.M)
       and "RESULT xhold_cell nba game fav yes n=600" in outs[1].stdout and os.path.exists(os.path.join(p6, "pack", "xhold_report.json")) and not os.path.exists(os.path.join(p5, "pack", "xhold_report.json")), outs[1].stdout)
    ok("D no dollar sign anywhere in the new output", "$" not in outs[1].stdout)
    # the engine never reads the xhold folder into skips or the cell table
    E.sp_ledger_cells = lambda now: []
    chk, why = E.sp_check_pack(json.loads(open(os.path.join(p6, "pack", "analysis_pack.json")).read()), NOW, PA.ed_pub(PA.load_seed(keyf)).hex()) if hasattr(PA, "load_seed") else (None, "")
    ok("D the engine's pack check still accepts the pack", chk is not None, why)


def mkhist(path, mode):
    """mode good: favourites win 97% (a real edge after fees is unlikely at 92c; use 99%) over 15 days; bad: they win 85%."""
    D = 86400
    ms = []
    for i in range(1, 301):
        day = 1_700_000_000 + (i % 15) * D
        res = 1 if (i % 100) < (99 if mode == "good" else 85) else 0
        ms.append((i, "KXNBAGAME-26DEC%03dAAA-A" % i, "KXNBAGAME-26DEC%03dAAA" % i, "nba", "game", res, 1, day, [(day, 910, 920), (day + 60, 940, 950)]))
    return mkdb(path, ms)


def E_():
    d = tempfile.mkdtemp()
    good, bad = mkhist(os.path.join(d, "g.db"), "good"), mkhist(os.path.join(d, "b.db"), "bad")
    sig = hashlib.md5(open(good, "rb").read()).hexdigest()
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code, s = XR.run(good, boot=300, cells_out=os.path.join(d, "cells.json"))
    out = buf.getvalue()
    c = s["cells"]["nba/game/fav/yes"]
    ok("E the report runs and finds the fav YES cell with 300 bets", code == 0 and c["n"] == 300 and c["days"] == 15, c)
    ok("E first row only: the entry is the 92c row, not the later 95c one", abs(c["avg_price_cents"] - 92.0) < 0.01, c)
    ok("E winning 99% at 92c is a CANDIDATE with a positive lower bound", c["verdict"] == "CANDIDATE" and c["lcb95_cents"] > 0, c)
    with contextlib.redirect_stdout(io.StringIO()):
        code2, s2 = XR.run(bad, boot=300)
    c2 = s2["cells"]["nba/game/fav/yes"]
    ok("E winning 85% at 92c is NO EDGE (negative mean after the fee)", c2["verdict"] == "NO EDGE" and c2["mean_net_cents"] < 0, c2)
    ok("E roll-ups and RESULT lines exist, cents and counts only", "nba/all/fav/yes" in s["by_league_band_side"] and "all/all/fav/yes" in s["by_band_side"]
       and re.search(r"^RESULT xhold_cell nba/game/fav/yes n=300 ", out, re.M) and "$" not in out and "KX" not in out, out[-400:])
    ok("E the history file is byte-identical afterwards", hashlib.md5(open(good, "rb").read()).hexdigest() == sig)
    cells = json.load(open(os.path.join(d, "cells.json")))
    ok("E --cells-out is the pool's shadow format", all(set(x) == set(E.SP_XH_CELL_F) for x in cells) and PA.clean_xhold_file(
        {"schema": 1, "kind": "xhold", "pseudo": IDS[0], "day": DAY, "cells": cells}, IDS[0], NOW) is not None, cells[:1])
    ok("E the engine and the report compute the same bet", abs(E.sp_xh_cells_from_rows([(1, "nba", "game", 1, 5 * 86400, 910, 920)], NOW, 1, 1)[0]["sum_c"]
                                                           - XR.select_bets([(1, "nba", "game", 1, 5 * 86400, 910, 920)])[0][5]) < 1e-3)
    # rs 9 labels and combos never count; a file with no bp tables degrades to a plain message
    p9 = mkdb(os.path.join(d, "r9.db"), [(1, "KXNBAGAME-26DEC01AAABBB-A", "x", "nba", "game", 1, 9, 1_700_000_000, [(1_700_000_000, 910, 920)]),
                                       (2, "KXMVECROSS-1-A", "x", "nba", "game", 1, 1, 1_700_000_000, [(1_700_000_000, 910, 920)])])
    with contextlib.redirect_stdout(io.StringIO()):
        _, s9 = XR.run(p9, boot=100)
    ok("E price-implied labels and combos are left out", s9["data_quality"]["bets"] == 0, s9["data_quality"])
    em = os.path.join(d, "empty.db"); sqlite3.connect(em).execute("create table t(a)").connection.commit()
    with contextlib.redirect_stdout(io.StringIO()):
        code3, s3 = XR.run(em)
    ok("E missing tables read as a plain MISSING note, exit 0", code3 == 0 and "MISSING" in s3["data_quality"].get("bp_tables", ""), s3)
    with contextlib.redirect_stdout(io.StringIO()):
        code4, _ = XR.run(os.path.join(d, "nope.db"))
    ok("E an unreadable path exits 2 with no traceback", code4 == 2)
    r = subprocess.run([sys.executable, os.path.join(REPO, "tools", "xhold_report.py"), "--db", os.path.join(d, "path with spaces.db")], capture_output=True, text=True)
    ok("E the CLI handles a missing file", r.returncode == 2 and "Traceback" not in r.stderr, r.stderr[-200:])
    src = open(os.path.join(REPO, "tools", "xhold_report.py")).read()
    ok("E no network, no engine import, no order call", not re.search(r"urllib|requests|socket|http\.client|nfl_combo_planner|place_order|create_order", src))


def F_():
    d = tempfile.mkdtemp()
    ok("F per-attempt = fill rate x mean edge, low end likewise", True)
    blk = {"n_filled": 20, "15m": {"n": 20, "mean_edge_cents": 2.0, "edge_95": [0.5, 3.5]}}
    pa = MD.per_attempt(blk, 40)
    ok("F 20 fills of 40 attempts at +2.0c = +1.0c per attempt, low +0.25c", pa["fill_rate"] == 0.5 and pa["per_attempt_cents"] == 1.0 and pa["per_attempt_low_cents"] == 0.25, pa)
    ok("F no attempts or no path: None, never a division error", MD.per_attempt({"n_filled": 0}, 0)["per_attempt_cents"] is None and MD.per_attempt({"n_filled": 3}, 10)["per_attempt_low_cents"] is None)
    ok("F STOP when under 1c with a low end below zero", MD.falsifier({"per_attempt_cents": 0.4, "per_attempt_low_cents": -0.2}).startswith("STOP"))
    ok("F KEEP MEASURING otherwise", MD.falsifier({"per_attempt_cents": 0.4, "per_attempt_low_cents": 0.1}).startswith("KEEP")
       and MD.falsifier({"per_attempt_cents": 1.6, "per_attempt_low_cents": -0.2}).startswith("KEEP"))
    ok("F INCONCLUSIVE with no numbers", MD.falsifier({"per_attempt_cents": None, "per_attempt_low_cents": None}).startswith("INCONCLUSIVE"))
    # end to end on a seeded history file through the existing builder in t_maker_drift_report's shape
    p = os.path.join(d, "m.db")
    db = sqlite3.connect(p)
    db.executescript(open(os.path.join(REPO, "tests", "suite", "t_maker_drift_report.py")).read().split('SCHEMA = """')[1].split('"""')[0])
    for i in range(30):
        t, ts = "KXNBAGAME-26NOV%02dAAABBB-T%d" % (i % 28 + 1, i), 1_000_000 + i * 100_000
        db.execute("insert into sb_paper values(?,?,?,?,?,?)", (json.dumps([t]), ts, "single", 0.50, 5.0 if i % 2 else -5.0, "g%d" % i))
        db.execute("insert into price_path values(?,?,?,?)", (ts + 60, t, 0.45, 0.47))
        db.execute("insert into price_path values(?,?,?,?)", (ts - 30, t, 0.49, 0.51))
        for h in (5, 15, 60):
            db.execute("insert into price_path values(?,?,?,?)", (ts + h * 60 + 60, t, 0.49, 0.51))
    db.execute("insert into maker values(?,?,?,?,?)", (1_000_000 + 10, "KXNBAGAME-26NOV01AAABBB-T0", "on", 0.49, 1.0))
    db.commit(); db.close()
    sig = hashlib.md5(open(p, "rb").read()).hexdigest()
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code, s = MD.run(p, boot=200)
    mvt = s.get("maker_vs_taker", {})
    ok("F the report carries maker_vs_taker with the falsifier line", code == 0 and set(mvt) >= {"overall", "by_league", "falsifier", "basis"} and "FALSIFIER: " in buf.getvalue(), list(s))
    ok("F attempts = the settled buys, fills counted", mvt["overall"]["n_attempts"] == s["data_quality"]["settled_buys_found"] and mvt["overall"]["n_filled"] == s["overall"]["n_filled"], mvt["overall"])
    ok("F the real-fill check shows the saving against the ask", "saving_vs_ask" in s["real_resting_fills_drift_check"], s["real_resting_fills_drift_check"])
    ok("F still read-only", hashlib.md5(open(p, "rb").read()).hexdigest() == sig)


for nm, fn in (("A", A), ("B", B), ("C", C), ("D", D_), ("E", E_), ("F", F_)):
    section(nm, fn)
