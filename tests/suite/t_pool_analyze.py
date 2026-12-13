# CHECK: group=engine
# The nightly pool analysis (tools/pool_analyze.py): read-only on the pool, strict checks on every upload, a signed pack the planner accepts.
import os, sys, json, gzip, time, tempfile, hashlib, importlib.util, traceback, subprocess
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
ok = lambda n, c, *why: print(("PASS " if c else "FAIL ") + n + ("" if c or not why else f" {why}"))
REPO = os.environ.get("REPO", ".")
sys.path.insert(0, os.path.join(REPO, "tools"))
import pool_analyze as PA
spec = importlib.util.spec_from_file_location("E", "wahome/engine.py"); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
E.store_open(os.path.join(tempfile.mkdtemp(), "h.db"))
NOW = 1_800_000_000.0
DAY = time.strftime("%Y-%m-%d", time.gmtime(NOW))
IDS = ["%016x" % (0xA1B2C3D4E5F60000 + i) for i in range(3)]


def cell(n=60, mean=-0.4, lg="nba", typ="combo", days=8):
    return {"type": typ, "league": lg, "n": n, "wins": n // 5, "days": days, "sum_r": round(n * mean, 4), "sum_r2": round(n * (mean * mean + 0.04), 4)}


def upload(pool, pseudo, cells, day=DAY, **extra):
    d = os.path.join(pool, "contrib", pseudo); os.makedirs(d, exist_ok=True)
    body = {"schema": 1, "kind": "cells", "pseudo": pseudo, "day": day, "cells": cells}
    body.update(extra)
    json.dump(body, open(os.path.join(d, day + ".json"), "w"))


def snapshot(pool):
    out = {}
    for r, _, fs in os.walk(pool):
        for f in fs:
            p = os.path.join(r, f); out[p] = hashlib.sha256(open(p, "rb").read()).hexdigest()
    return out


def run(fn, name):
    try:
        fn()
    except Exception:
        print("FAIL " + name + " raised: " + " | ".join(traceback.format_exc().strip().splitlines()[-3:]))


def main_t():
    pool = tempfile.mkdtemp()
    for i in IDS:
        upload(pool, i, [cell()])
    d = os.path.join(pool, "ticks", IDS[0]); os.makedirs(d)
    with gzip.open(os.path.join(d, DAY + "_1.json.gz"), "wt") as f:
        json.dump({"schema": 1, "kind": "ticks", "pseudo": IDS[0], "day": DAY, "ticks": [{"t": 1, "league": "nba", "game": "KXNBAGAME-26DEC01LALBOS", "mk": "x", "bid": 1, "ask": 2}] * 3, "games": []}, f)
    before = snapshot(pool)
    body, bad = PA.build_body(pool, NOW, IDS)
    ok("three installs pooled", body["installs"] == 3 and len(body["cells"]) == 1 and body["cells"][0]["n"] == 180 and bad == 0, body)
    c = body["cells"][0]
    ok("mean from the sums and every install agrees", abs(c["mean"] + 0.4) < 1e-6 and c["agree"] is True and c["installs"] == 3 and c["se"] > 0, c)
    ok("coverage counts per league", body["coverage"] == {"nba": {"games": 1, "rows": 3}}, body["coverage"])
    ok("read-only: the pool is byte for byte unchanged", snapshot(pool) == before)
    # the pack the planner accepts
    seed = bytes(range(5, 37)); pub = PA.ed_pub(seed).hex()
    raw = {"body": body, "sig": PA.ed_sign(seed, PA.canon(body)).hex()}
    chk, why = E.sp_check_pack(json.loads(json.dumps(raw)), NOW, pub)
    ok("the engine accepts the analyst's pack", chk is not None, why)
    ok("and turns it into a skip", E.sp_pooled_verdict(chk["cells"][0])[0] is True)
    ok("a different key's pack is refused", E.sp_check_pack(raw, NOW, PA.ed_pub(bytes(32)).hex())[0] is None)
    # one install that disagrees: not a skip candidate
    p2 = tempfile.mkdtemp()
    upload(p2, IDS[0], [cell()]); upload(p2, IDS[1], [cell()]); upload(p2, IDS[2], [cell(mean=0.3)])
    b2, _ = PA.build_body(p2, NOW, IDS)
    ok("an install that disagrees blocks agree", b2["cells"][0]["agree"] is False and E.sp_pooled_verdict(b2["cells"][0])[0] is False)
    # only the newest file per install counts
    p3 = tempfile.mkdtemp()
    upload(p3, IDS[0], [cell(n=40)], day=time.strftime("%Y-%m-%d", time.gmtime(NOW - 5 * 86400))); upload(p3, IDS[0], [cell(n=50)], day=DAY)
    b3, _ = PA.build_body(p3, NOW, IDS)
    ok("overlapping windows are not double counted (newest file per install)", b3["cells"][0]["n"] == 50, b3["cells"])
    # strict: junk is ignored whole
    p4 = tempfile.mkdtemp()
    upload(p4, IDS[0], [cell()])
    upload(p4, IDS[1], [cell()], balance=5.0)                                   # extra top field
    upload(p4, IDS[2], [dict(cell(), stake=3)])                                 # extra cell field
    upload(p4, "0123456789abcdeg", [cell()])                                    # bad folder name
    d = os.path.join(p4, "contrib", "ffffffffffffffff"); os.makedirs(d); open(os.path.join(d, DAY + ".json"), "w").write("not json")
    upload(p4, "eeeeeeeeeeeeeeee", [cell(n=60)], day="2999-01-01")              # future day
    d = os.path.join(p4, "contrib", "dddddddddddddddd"); os.makedirs(d)
    json.dump({"schema": 1, "kind": "cells", "pseudo": IDS[0], "day": DAY, "cells": [cell()]}, open(os.path.join(d, DAY + ".json"), "w"))  # pseudonym does not match folder
    b4, bad4 = PA.build_body(p4, NOW, IDS + ["eeeeeeeeeeeeeeee", "dddddddddddddddd", "ffffffffffffffff"])
    ok("junk and non-allow-listed uploads ignored, only the clean one counts", b4["installs"] == 1 and b4["cells"][0]["n"] == 60 and bad4 >= 5, (b4["installs"], bad4))
    # CLI
    kd = tempfile.mkdtemp(); knownf = os.path.join(kd, "known.json")
    r = subprocess.run([sys.executable, os.path.join(REPO, "tools", "pool_analyze.py"), "--known", knownf, "--approve", "nonsense"], capture_output=True, text=True)
    ok("approve refuses a non-pseudonym", r.returncode == 1 and not os.path.exists(knownf))
    r = subprocess.run([sys.executable, os.path.join(REPO, "tools", "pool_analyze.py"), "--known", knownf, "--pool", pool, "--dry-run", "--now", str(NOW)], capture_output=True, text=True)
    ok("nobody approved yet = nothing pooled, new installs listed as pending", "installs=0" in r.stdout and "pending_approval" in r.stdout and IDS[0] in r.stdout, r.stdout)
    r = subprocess.run([sys.executable, os.path.join(REPO, "tools", "pool_analyze.py"), "--known", knownf, "--approve"] + IDS, capture_output=True, text=True)
    ok("approve is explicit and recorded", r.returncode == 0 and json.load(open(knownf)) == sorted(IDS))
    keyf = os.path.join(kd, "k.key")
    r = subprocess.run([sys.executable, os.path.join(REPO, "tools", "pool_analyze.py"), "--init-key", keyf], capture_output=True, text=True)
    ok("init-key makes a private file (0600) and prints only the public key", r.returncode == 0 and (os.stat(keyf).st_mode & 0o777) == 0o600 and "RESULT analyst_key" in r.stdout and open(keyf).read().strip() not in r.stdout, r.stdout)
    r = subprocess.run([sys.executable, os.path.join(REPO, "tools", "pool_analyze.py"), "--init-key", keyf], capture_output=True, text=True)
    ok("init-key never overwrites", r.returncode == 1 and "REFUSED" in r.stdout)
    pub2 = [w for w in subprocess.run([sys.executable, os.path.join(REPO, "tools", "pool_analyze.py"), "--init-key", keyf + "2"], capture_output=True, text=True).stdout.split() if len(w) == 64][-1]
    keyf2 = keyf + "2"
    r = subprocess.run([sys.executable, os.path.join(REPO, "tools", "pool_analyze.py"), "--pool", pool, "--known", knownf, "--key", keyf2, "--now", str(NOW)], capture_output=True, text=True)
    packf = os.path.join(pool, "pack", "analysis_pack.json")
    ok("CLI writes the signed pack and RESULT lines (counts only)", r.returncode == 0 and os.path.exists(packf) and "RESULT pool_pack installs=3" in r.stdout and "$" not in r.stdout, r.stdout + r.stderr)
    E.HERE = tempfile.mkdtemp(); E.MAIN_SAVED = os.path.join(E.HERE, "s.json"); open(E.MAIN_SAVED, "w").write("{}")
    open(os.path.join(E.HERE, "combo_sharedpool.json"), "w").write(json.dumps({"analyst_pubkey": pub2}))
    ok("end to end: the engine imports the CLI's pack", E.sp_import_pack(packf, NOW)["ok"] is True)
    after = snapshot(pool)
    changed = [p for p in after if p in before and after[p] != before[p]]
    ok("the CLI only ever wrote pack/", not changed and [p for p in after if p not in before] == [packf], changed)
    r = subprocess.run([sys.executable, os.path.join(REPO, "tools", "pool_analyze.py"), "--pool", pool, "--known", knownf, "--dry-run", "--now", str(NOW)], capture_output=True, text=True)
    ok("dry run needs no key", r.returncode == 0 and "pool_cell nba combo" in r.stdout)
    r = subprocess.run([sys.executable, os.path.join(REPO, "tools", "pool_analyze.py"), "--pool", pool, "--known", knownf, "--now", str(NOW)], capture_output=True, text=True)
    ok("an unsigned pack is never written", r.returncode == 1 and "ERROR no --key" in r.stdout)
    # the validation mirrors the engine's
    good = {"schema": 1, "kind": "cells", "pseudo": IDS[0], "day": DAY, "cells": [cell()]}
    cases = [("good", good), ("extra", dict(good, x=1)), ("wrong schema", dict(good, schema=2)), ("wrong kind", dict(good, kind="ticks")),
             ("cell wins>n", dict(good, cells=[dict(cell(), wins=999)])), ("cell nan", dict(good, cells=[dict(cell(), sum_r=float("nan"))])),
             ("cell bad league", dict(good, cells=[dict(cell(), league="NBA!")])), ("cell bool n", dict(good, cells=[dict(cell(), n=True)]))]
    for nm, rec in cases:
        a = PA.clean_cells_file(json.loads(json.dumps(rec)), IDS[0], NOW) is not None
        b = E.sp_clean_batch(json.loads(json.dumps(rec))) is not None and all(E.sp_clean_cell(c) for c in rec.get("cells", [])) and set(rec) == set(E.SP_TOP["cells"]) and rec["kind"] == "cells" and rec["schema"] == 1
        ok("analyst and planner agree on: " + nm, a == b, (a, b))
    # a FIFO / symlink planted among the pool files is refused without hanging
    import signal
    p6 = tempfile.mkdtemp(); upload(p6, IDS[0], [cell()]); upload(p6, IDS[1], [cell()])
    os.mkfifo(os.path.join(p6, "contrib", IDS[0], "2026-12-11.json")); os.symlink(os.path.join(p6, "contrib", IDS[1], DAY + ".json"), os.path.join(p6, "contrib", IDS[0], "2026-12-10.json"))
    signal.alarm(20)
    try:
        nw, hs, bd, cv = PA.read_pool(p6, NOW, IDS[:2])
    finally:
        signal.alarm(0)
    ok("FIFO and symlinked files are refused and counted, the real ones still read", bd >= 2 and set(nw) == set(IDS[:2]), (bd, list(nw)))
    ok("safe_read refuses a FIFO", PA.safe_read(os.path.join(p6, "contrib", IDS[0], "2026-12-11.json"), 1000) is None and PA.read_in(p6, ["contrib", IDS[0]], "2026-12-11.json", 1000) is None)
    import inspect
    msrc = inspect.getsource(PA._read_fd).replace("not stat.S_ISREG(st.st_mode) or ", "")
    ns = {"os": os}; exec(msrc, ns)
    fifo = os.path.join(p6, "contrib", IDS[0], "2026-12-11.json")
    ok("mutant (no regular-file check) is caught: it accepts the FIFO", msrc != inspect.getsource(PA._read_fd) and ns["_read_fd"](os.open(fifo, os.O_RDONLY | os.O_NONBLOCK), 1000) is not None)
    # forged and inflated contributors
    FAKE = "badbadbadbadbad0"
    p5 = tempfile.mkdtemp()
    upload(p5, IDS[0], [cell()]); upload(p5, IDS[1], [cell()]); upload(p5, FAKE, [cell(n=100000, mean=0.9, days=90)])
    b5, bad5 = PA.build_body(p5, NOW, IDS[:2])
    ok("an unknown pseudonym is ignored (never counted)", b5["installs"] == 2 and b5["cells"][0]["n"] == 120 and bad5 >= 1, b5["cells"])
    b5n, _ = PA.build_body(p5, NOW, None)
    ok("no approved list at all = nothing pooled", b5n["installs"] == 0 and b5n["cells"] == [])
    p6 = tempfile.mkdtemp(); upload(p6, IDS[0], [cell(n=500)])
    b6, _ = PA.build_body(p6, NOW, IDS)
    ok("one install alone can never make a cell agree", b6["cells"][0]["agree"] is False and E.sp_pooled_verdict(dict(b6["cells"][0]))[0] is False, b6["cells"])
    p7 = tempfile.mkdtemp(); upload(p7, IDS[0], [cell(n=9_000_000, days=400, mean=-0.5)]); upload(p7, IDS[1], [cell(n=40, mean=-0.3)])
    b7, _ = PA.build_body(p7, NOW, IDS)
    ok("an inflated n is capped (its weight is bounded)", b7["cells"][0]["n"] <= PA.CAP_N + 40 and b7["cells"][0]["days"] <= PA.CAP_DAYS, b7["cells"])
    ok("capped sums keep the mean (scaled, not distorted)", abs(b7["cells"][0]["mean"] - (-0.5 * 300 + -0.3 * 40) / 340) < 1e-3, b7["cells"][0])
    p8 = tempfile.mkdtemp(); upload(p8, IDS[0], [cell(n=100000, mean=-0.6)]); upload(p8, IDS[1], [cell(n=25, mean=0.2)])
    b8, _ = PA.build_body(p8, NOW, IDS)
    ok("a huge install cannot outvote a disagreeing one into a skip", b8["cells"][0]["agree"] is False)
    # file identity and resource caps
    p9 = tempfile.mkdtemp(); upload(p9, IDS[0], [cell(n=60)], day=DAY)
    d9 = os.path.join(p9, "contrib", IDS[0])
    os.rename(os.path.join(d9, DAY + ".json"), os.path.join(d9, "2026-12-13.json"))                      # name says another day than the file does
    b9, bad9 = PA.build_body(p9, NOW, IDS)
    ok("filename day must equal the file's own day", b9["installs"] == 0 and bad9 >= 1)
    p10 = tempfile.mkdtemp(); upload(p10, IDS[0], [cell(n=60)], day=DAY)
    d10 = os.path.join(p10, "contrib", IDS[0]); os.rename(os.path.join(d10, DAY + ".json"), os.path.join(d10, "zzzz.json"))
    ok("filename must be a valid date (a name like 'zzzz' cannot win 'newest')", PA.build_body(p10, NOW, IDS)[0]["installs"] == 0)
    def tickfile(pool, pseudo, name, n, day=DAY):
        d = os.path.join(pool, "ticks", pseudo); os.makedirs(d, exist_ok=True)
        with gzip.open(os.path.join(d, name), "wt") as f:
            json.dump({"schema": 1, "kind": "ticks", "pseudo": pseudo, "day": day, "ticks": [{"t": 1, "league": "nba", "game": "G%d" % (i % 5), "mk": "x", "bid": 1, "ask": 2} for i in range(n)], "games": []}, f)
    p11 = tempfile.mkdtemp(); upload(p11, IDS[0], [cell()])
    for k in range(5):
        tickfile(p11, IDS[0], "%s_%d.json.gz" % (DAY, k), 8000)
    b11, _ = PA.build_body(p11, NOW, IDS)
    ok("the tick-row cap holds across all of an install's files", b11["coverage"]["nba"]["rows"] == PA.CAP_TICK_ROWS, b11["coverage"])
    p12 = tempfile.mkdtemp(); upload(p12, IDS[0], [cell()])
    d12 = os.path.join(p12, "ticks", IDS[0]); os.makedirs(d12)
    with gzip.open(os.path.join(d12, DAY + "_1.json.gz"), "wb") as f:                                      # a few KB on disk, huge when unpacked
        f.write(json.dumps({"schema": 1, "kind": "ticks", "pseudo": IDS[0], "day": DAY, "ticks": [{"t": 1, "league": "nba", "game": "G1", "mk": "x", "bid": 1, "ask": 2}], "games": []}).encode() + b" " * (PA.MAX_UNZIPPED + 5000))
    ok("the bomb is small on disk", os.path.getsize(os.path.join(d12, DAY + "_1.json.gz")) < PA.MAX_BYTES)
    b12, bad12 = PA.build_body(p12, NOW, IDS)
    ok("a gzip bomb is refused before parsing", "nba" not in b12["coverage"] and bad12 >= 1)
    p13 = tempfile.mkdtemp(); upload(p13, IDS[0], [cell()]); tickfile(p13, IDS[0], "2026-01-01_1.json.gz", 10)
    ok("a tick file whose name day differs from its own day is refused", PA.build_body(p13, NOW, IDS)[0]["coverage"] == {})
    # mutants of the analyst
    src = open(os.path.join(REPO, "tools", "pool_analyze.py")).read()
    def mut(old, new):
        assert src.count(old) == 1, old
        ns = {"__name__": "mut"}; exec(compile(src.replace(old, new), "mut", "exec"), ns); return ns
    m = mut("set(raw) != set(TOP_CELLS) or ", "")
    ok("mutant (extra fields allowed) caught", m["clean_cells_file"](dict(good, balance=5), IDS[0], NOW) is not None)
    m = mut("x[\"neg\"].append(c[\"s\"] / c[\"n\"] < 0)", "x[\"neg\"].append(True)")
    ok("mutant (disagreeing install ignored) caught", m["pool_cells"](m["read_pool"](p2, NOW, IDS)[0])[0]["agree"] is True)
    m = mut("if pseudo not in newest or day > newest[pseudo][0]:", "if pseudo not in newest or day < newest[pseudo][0]:")
    ok("mutant (oldest file kept, not the newest) caught", m["read_pool"](p3, NOW, IDS)[0][IDS[0]][1][0]["n"] != 50)
    m = mut("or pseudo not in known:\n            bad += 1", "or False:\n            bad += 1")
    ok("mutant (unknown pseudonym trusted) caught", m["build_body"](p5, NOW, IDS[:2])[0]["installs"] == 3)
    m = mut("f = min(1.0, CAP_N / c[\"n\"])", "f = 1.0")
    ok("mutant (no per-install cap) caught", m["build_body"](p7, NOW, IDS)[0]["cells"][0]["n"] > 1000)
    m = mut("len(x[\"neg\"]) >= MIN_INSTALLS and all", "len(x[\"neg\"]) >= 1 and all")
    ok("mutant (one install can swing a verdict) caught", m["build_body"](p6, NOW, IDS)[0]["cells"][0]["agree"] is True)
    m = mut('raw.get("day") == day else None', 'raw.get("day") == raw.get("day") else None')
    ok("mutant (file day not checked against its name) caught", m["build_body"](p9, NOW, IDS)[0]["installs"] == 1)
    m = mut("rows_left = CAP_TICK_ROWS    #", "rows_left = 10 ** 9    #")
    ok("mutant (no cross-file row cap) caught", m["build_body"](p11, NOW, IDS)[0]["coverage"]["nba"]["rows"] > PA.CAP_TICK_ROWS)
    m = mut("if len(blob) > MAX_UNZIPPED:", "if False:")
    ok("mutant (decompressed size not limited) caught", m["build_body"](p12, NOW, IDS)[0]["coverage"] != {})
    m = mut('or fn[:10] != raw["day"]', "")
    ok("mutant (tick file day not checked) caught", m["build_body"](p13, NOW, IDS)[0]["coverage"] != {})
    m = mut("or raw[\"pseudo\"] != pseudo:\n            return None\n        day", "or False:\n            return None\n        day")
    ok("mutant (folder/pseudonym mismatch allowed) caught", m["clean_cells_file"](dict(good, pseudo=IDS[1]), IDS[0], NOW) is not None)

    # --- round 5: forged sums, links in the pool, the pack writer, a stale clone ---
    forged = dict(good, cells=[dict(cell(), n=20, sum_r=-1e5, sum_r2=5.0)])
    ok("forged sums (n=20, sum_r=-1e5) are refused", PA.clean_cells_file(forged, IDS[0], NOW) is None and PA.clean_cells_file(good, IDS[0], NOW) is not None)
    for nm, c_ in (("sum_r2 under s^2/n", dict(cell(n=50), sum_r=-40.0, sum_r2=1.0)), ("sum_r2 over 100n", dict(cell(n=50), sum_r2=9000.0)), ("sum_r over 10n", dict(cell(n=50), sum_r=600.0))):
        ok("forged cell refused: " + nm, PA.clean_cells_file(dict(good, cells=[c_]), IDS[0], NOW) is None)
    m = mut("if not (-n <= s <= 10 * n and q <= 100 * n and q * n >= s * s - 1e-6):", "if False:")
    ok("mutant (sums not checked for consistency) caught", m["clean_cells_file"](forged, IDS[0], NOW) is not None)
    pf = tempfile.mkdtemp(); upload(pf, IDS[0], [dict(cell(n=30), wins=0, sum_r=-30.0, sum_r2=30.0)]); upload(pf, IDS[1], [dict(cell(n=30), wins=0, sum_r=-30.0, sum_r2=30.0)])
    ok("an all-losers cell keeps a nonzero se", all(c_["se"] > 0 for c_ in PA.build_body(pf, NOW, IDS)[0]["cells"]))
    away = tempfile.mkdtemp()
    # a symlinked folder is never listed or read
    pl = tempfile.mkdtemp(); upload(pl, IDS[0], [cell()]); upload(away, IDS[1], [cell()]); os.makedirs(os.path.join(pl, "contrib"), exist_ok=True)
    os.symlink(os.path.join(away, "contrib", IDS[1]), os.path.join(pl, "contrib", IDS[1]))
    bl, badl = PA.build_body(pl, NOW, IDS)
    ok("a symlinked contrib/<id> folder is not read", bl["installs"] == 1, bl["installs"])
    pl2 = tempfile.mkdtemp(); os.symlink(os.path.join(away, "contrib"), os.path.join(pl2, "contrib"))
    ok("a symlinked contrib folder is not read", PA.build_body(pl2, NOW, IDS)[0]["installs"] == 0)
    m = mut("flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW", "flags = os.O_RDONLY | os.O_DIRECTORY")
    ok("mutant (folders followed) caught", m["build_body"](pl, NOW, IDS)[0]["installs"] == 2 and m["build_body"](pl2, NOW, IDS)[0]["installs"] == 1)
    # the pack writer
    vic = os.path.join(away, "victim.txt"); open(vic, "w").write("keep")
    pw = tempfile.mkdtemp(); os.symlink(away, os.path.join(pw, "pack"))
    ok("a symlinked pack folder is refused, nothing written through it", PA.write_pack(pw, b"X") is False and not os.path.exists(os.path.join(away, "analysis_pack.json")))
    pw2 = tempfile.mkdtemp(); os.makedirs(os.path.join(pw2, "pack")); os.symlink(vic, os.path.join(pw2, "pack", ".analysis_pack.tmp-%d" % os.getpid()))
    os.link(vic, os.path.join(pw2, "pack", "analysis_pack.json"))
    ok("a planted temp symlink and a hard-linked target: written, victim untouched", PA.write_pack(pw2, b"NEW") is True and open(vic).read() == "keep"
       and open(os.path.join(pw2, "pack", "analysis_pack.json")).read() == "NEW")
    pw3 = tempfile.mkdtemp(); open(os.path.join(pw3, "pack"), "w").write("a file named pack")
    ok("a plain file named pack is refused", PA.write_pack(pw3, b"X") is False)
    m = mut("fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=dfd)", 'fd = os.open("analysis_pack.json", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600, dir_fd=dfd)')
    pw4 = tempfile.mkdtemp(); os.makedirs(os.path.join(pw4, "pack")); os.link(vic, os.path.join(pw4, "pack", "analysis_pack.json"))
    m["write_pack"](pw4, b"CLOBBER")
    ok("mutant (write straight into the existing file) caught: it corrupts the hard-linked victim", open(vic).read() == "CLOBBER")
    open(vic, "w").write("keep")
    m = mut("flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW", "flags = os.O_RDONLY | os.O_DIRECTORY")
    pw5 = tempfile.mkdtemp(); os.symlink(away, os.path.join(pw5, "pack"))
    ok("mutant (pack folder link followed) caught", m["write_pack"](pw5, b"X") is True and os.path.exists(os.path.join(away, "analysis_pack.json")))
    # the gzip read itself is bounded: spy on the size asked for
    sizes = []
    real_gf = gzip.GzipFile
    class Spy(real_gf):
        def read(self, size=-1):
            sizes.append(size)
            return real_gf.read(self, size)
    pg = tempfile.mkdtemp(); upload(pg, IDS[0], [cell()]); d_ = os.path.join(pg, "ticks", IDS[0]); os.makedirs(d_)
    with gzip.open(os.path.join(d_, DAY + "_1.json.gz"), "wt") as f:
        json.dump({"schema": 1, "kind": "ticks", "pseudo": IDS[0], "day": DAY, "ticks": [], "games": []}, f)
    PA.gzip.GzipFile = Spy
    try:
        PA.build_body(pg, NOW, IDS)
        mm = mut("blob = gz.read(MAX_UNZIPPED + 1)", "blob = gz.read()")
        n_ok = len(sizes); sizes_real = list(sizes); sizes.clear()
        mm["gzip"].GzipFile = Spy
        mm["build_body"](pg, NOW, IDS)
    finally:
        PA.gzip.GzipFile = real_gf
    ok("the gzip read asks for a bounded size", n_ok >= 1 and all(isinstance(x, int) and 0 < x <= PA.MAX_UNZIPPED + 1 for x in sizes_real), sizes_real)
    ok("mutant (unbounded gzip read) caught", any(not (isinstance(x, int) and 0 < x <= PA.MAX_UNZIPPED + 1) for x in sizes), sizes)
    # a stale clone: the CLI pulls first (and a clone that cannot fast-forward fails closed)
    base = tempfile.mkdtemp(); bare = os.path.join(base, "p.git")
    g = lambda *a, cwd=base: subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@invalid"] + list(a), cwd=cwd, capture_output=True, text=True)
    g("init", "--bare", "-b", "main", bare)
    ca, cb = os.path.join(base, "analyst"), os.path.join(base, "other")
    g("clone", bare, ca); g("clone", bare, cb)
    g("checkout", "-b", "main", cwd=ca); g("checkout", "-b", "main", cwd=cb)
    upload(cb, IDS[0], [cell()]); upload(cb, IDS[1], [cell()]); g("add", "-A", cwd=cb); g("commit", "-m", "contrib", cwd=cb); g("push", "origin", "main", cwd=cb)
    keyf = os.path.join(base, "key"); knownf = os.path.join(base, "known.json"); json.dump(IDS[:2], open(knownf, "w"))
    subprocess.run([sys.executable, os.path.join(REPO, "tools", "pool_analyze.py"), "--init-key", keyf], capture_output=True, text=True)
    g("branch", "--set-upstream-to=origin/main", "main", cwd=ca)
    r = subprocess.run([sys.executable, os.path.join(REPO, "tools", "pool_analyze.py"), "--pool", ca, "--known", knownf, "--key", keyf, "--push", "--now", str(NOW)], capture_output=True, text=True)
    ok("a stale clone is brought up to date before analysing, then the pack is pushed", r.returncode == 0 and "installs=2" in r.stdout and "pack/analysis_pack.json" in g("ls-tree", "-r", "--name-only", "main", cwd=bare).stdout, r.stdout + r.stderr)
    g("pull", "--ff-only", "origin", "main", cwd=cb)
    upload(cb, IDS[0], [cell(n=61)], day="2026-12-14"); g("add", "-A", cwd=cb); g("commit", "-m", "again", cwd=cb); g("push", "origin", "main", cwd=cb)
    open(os.path.join(ca, "local.txt"), "w").write("x"); g("add", "-A", cwd=ca); g("commit", "-m", "diverge", cwd=ca)
    r = subprocess.run([sys.executable, os.path.join(REPO, "tools", "pool_analyze.py"), "--pool", ca, "--known", knownf, "--key", keyf, "--now", str(NOW)], capture_output=True, text=True)
    ok("a clone that cannot fast-forward fails closed (nothing analysed)", r.returncode == 1 and "could not update" in r.stdout and "pool_pack written" not in r.stdout, r.stdout)

    # --- delta round: a symlinked leaf file, and a repo whose .git is a file ---
    pk = tempfile.mkdtemp(); upload(pk, IDS[0], [cell()]); upload(away, IDS[2], [cell()], day=DAY)
    leaf = os.path.join(pk, "contrib", IDS[2]); os.makedirs(leaf)
    os.symlink(os.path.join(away, "contrib", IDS[2], DAY + ".json"), os.path.join(leaf, DAY + ".json"))
    ok("a symlinked contrib/<id>/<day>.json is not read", PA.read_in(pk, ["contrib", IDS[2]], DAY + ".json", 100000) is None
       and PA.read_in(pk, ["contrib", IDS[0]], DAY + ".json", 100000) is not None and PA.build_body(pk, NOW, IDS)[0]["installs"] == 1)
    m = mut('os.O_RDONLY | os.O_NOFOLLOW | getattr(os, "O_NONBLOCK", 0), dir_fd=dfd), limit)', 'os.O_RDONLY | getattr(os, "O_NONBLOCK", 0), dir_fd=dfd), limit)')
    ok("mutant (leaf open follows links) caught", m["read_in"](pk, ["contrib", IDS[2]], DAY + ".json", 100000) is not None)
    import contextlib, io as _io
    def cli(ns_main, pool):
        old = sys.argv; sys.argv = ["pool_analyze.py", "--pool", pool, "--known", knownf, "--now", str(NOW), "--dry-run"]
        buf = _io.StringIO()
        try:
            with contextlib.redirect_stdout(buf):
                rc = ns_main()
        finally:
            sys.argv = old
        return rc, buf.getvalue()
    base2 = tempfile.mkdtemp(); bare2 = os.path.join(base2, "p.git"); wk = os.path.join(base2, "wk"); gd = os.path.join(base2, "gitdir")
    g2 = lambda *a, cwd=base2: subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@invalid"] + list(a), cwd=cwd, capture_output=True, text=True)
    g2("init", "--bare", "-b", "main", bare2); oth = os.path.join(base2, "oth"); g2("clone", bare2, oth); g2("checkout", "-b", "main", cwd=oth)
    upload(oth, IDS[0], [cell()]); g2("add", "-A", cwd=oth); g2("commit", "-m", "a", cwd=oth); g2("push", "origin", "main", cwd=oth)
    g2("clone", "--separate-git-dir", gd, bare2, wk)
    upload(oth, IDS[1], [cell()]); g2("add", "-A", cwd=oth); g2("commit", "-m", "b", cwd=oth); g2("push", "origin", "main", cwd=oth)
    ok("setup: .git in the analyst clone is a file", os.path.isfile(os.path.join(wk, ".git")))
    rc, out_ = cli(PA.main, wk)
    ok("a clone whose .git is a file is pulled before analysing", rc == 0 and "installs=2" in out_, out_)
    g2("reset", "-q", "--hard", "HEAD~1", cwd=wk)
    m = mut('is_repo = os.path.lexists(gitp)', 'is_repo = os.path.isdir(gitp)')
    rc, out_ = cli(m["main"], wk)
    ok("mutant (.git file means no pull) caught: it analyses the stale clone", "installs=2" not in out_, out_)
    lk = tempfile.mkdtemp(); os.makedirs(os.path.join(lk, "real")); os.symlink(os.path.join(lk, "real"), os.path.join(lk, ".git"))
    rc, out_ = cli(PA.main, lk)
    ok("a .git that is a link is refused", rc == 1 and "link" in out_, out_)
    src_main = open(os.path.join(REPO, "tools", "pool_analyze.py")).read()
    ok("the analyst's git always runs with symlinks off", src_main.count('"git", ') == 1 and "core.symlinks=false" in src_main)


run(main_t, "main")
