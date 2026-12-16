#!/usr/bin/env python3
"""Nightly analysis of the shared intelligence pool (docs/design/shared_intelligence.md, section 5b). Run it on the analyst's Mac (Pete's Air).

READ-ONLY on the pooled data: it only reads `contrib/<id>/<day>.json` and `ticks/<id>/*.json.gz` under the pool folder and writes ONE file,
`pack/analysis_pack.json` (the signed pack every install downloads). It never touches an install's files, keys, balances or positions: the pool holds
none (every upload went through the exporter's allow-list). Counts, percents and unit-free returns only; no dollars anywhere.

  python3 tools/pool_analyze.py --init-key ~/combo_analyst.key        make the analyst signing key once; prints the PUBLIC key to put in each
                                                                      install's combo_sharedpool.json as "analyst_pubkey" (the private file stays here)
  python3 tools/pool_analyze.py --pubkey ~/combo_analyst.key          print the PUBLIC key of a key made earlier (read-only)
  python3 tools/pool_analyze.py --pool ~/combo-shared-pool --key ~/combo_analyst.key [--push]
  python3 tools/pool_analyze.py --pool DIR --dry-run                  print what the pack would say, write nothing

Per league and bet type (a "cell") it pools the installs' counts: n, wins, mean return, a standard error from the sum and sum of squares, how many
installs agree the cell loses. Uploads are strictly checked here too (same allow-list as the exporter): a file with ANY unknown field, a bad number, a
pseudonym that does not match its folder, or a day in the future is ignored whole. Only each install's NEWEST cells file counts (the windows overlap, so
older ones would double count). The pack carries `valid_until` (10 days) and `pool_hash` (a hash of the exact input files, so anyone can reproduce it).
"""
import argparse, gzip, hashlib, io, json, math, os, re, subprocess, sys, time

SCHEMA = 1
VALID = 10 * 86400
LEAGUE = re.compile(r"^[a-z0-9_]{1,12}$")
PSEUDO = re.compile(r"^[0-9a-f]{16}$")
DAY = re.compile(r"^\d{4}-\d{2}-\d{2}$")
CELL_F = ("type", "league", "n", "wins", "days", "sum_r", "sum_r2")
TOP_CELLS = ("schema", "kind", "pseudo", "day", "cells")
TOP_TICKS = ("schema", "kind", "pseudo", "day", "ticks", "games")
MAX_BYTES = 5_000_000
MAX_UNZIPPED = 20_000_000   # a tick file may not expand past this (read as a stream and stopped one byte over: a gzip bomb is refused before anything is parsed)
MAX_FILES = 200      # files read per install per folder
CAP_N = 300          # one install's bets in one cell never count for more than this (its sums are scaled down to match): a forged or inflated claim cannot dominate
CAP_DAYS = 90
CAP_TICK_ROWS = 20000  # per tick file, per install, for coverage counts
MAX_AGE_DAYS = 14    # an install's newest cells file older than this is ignored whole (that install then counts for nothing): stale numbers must not be renewed by every nightly run
XH_TOP = ("schema", "kind", "pseudo", "day", "cells")
XH_CELL_F = ("league", "cat", "band", "side", "n", "wins", "days", "sum_c", "sum_c2")
XH_BANDS = ("fav", "long")       # the contract bought costs 90-98 cents (fav) or 2-10 cents (long); see the engine's SP_XH_BANDS
XH_INFLATE = 1.5                 # same widening as the engine's SP["inflate"]: day clusters are not visible in counts
XH_Z = 1.645                     # one-sided 95%
MIN_INSTALLS = 2     # a cell can only be called "agreed losing" with at least this many distinct APPROVED installs holding 20+ bets in it


def num(v, lo, hi, integer=False):
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) or v < lo or v > hi:
        return None
    if integer:
        return int(v) if float(v) == int(v) else None
    return float(v)


def clean_cells_file(raw, pseudo, now):
    """The file's cells when it passes the strict check, else None."""
    try:
        if not isinstance(raw, dict) or set(raw) != set(TOP_CELLS) or raw["kind"] != "cells" or raw["schema"] != SCHEMA or raw["pseudo"] != pseudo:
            return None
        day = raw["day"]
        if not isinstance(day, str) or not DAY.match(day):
            return None
        t_day = time.mktime(time.strptime(day, "%Y-%m-%d"))
        if t_day > now + 2 * 86400 or t_day < now - MAX_AGE_DAYS * 86400:
            return None
        if not isinstance(raw["cells"], list) or len(raw["cells"]) > 500:
            return None
        out = []
        for c in raw["cells"]:
            if not isinstance(c, dict) or set(c) != set(CELL_F) or c["type"] not in ("combo", "single") or not isinstance(c["league"], str) \
                    or not LEAGUE.match(c["league"]):
                return None
            n, w, d = num(c["n"], 1, 10 ** 7, True), num(c["wins"], 0, 10 ** 7, True), num(c["days"], 1, 400, True)
            s, q = num(c["sum_r"], -10 ** 7, 10 ** 8), num(c["sum_r2"], 0, 10 ** 9)
            if None in (n, w, d, s, q) or w > n or d > n:
                return None
            if not (-n <= s <= 10 * n and q <= 100 * n and q * n >= s * s - 1e-6):   # the sums must be possible for n bets (returns within -1..10)
                return None
            out.append({"type": c["type"], "league": c["league"], "n": n, "wins": w, "days": d, "s": s, "q": q})
        return out
    except Exception:
        return None


def clean_xhold_file(raw, pseudo, now):
    """MEASURE-ONLY extreme-price shadow cells of one install's file (same strictness as `clean_cells_file`: ANY unknown field, bad number or impossible sum
    and the whole file is ignored), else None. Cents per contract AFTER the one-leg taker fee; counts and cents only."""
    try:
        if not isinstance(raw, dict) or set(raw) != set(XH_TOP) or raw["kind"] != "xhold" or raw["schema"] != SCHEMA:
            return None
        if raw["pseudo"] != pseudo:      # the folder name must be the file's own id
            return None
        day = raw["day"]
        if not isinstance(day, str) or not DAY.match(day):
            return None
        t_day = time.mktime(time.strptime(day, "%Y-%m-%d"))
        if t_day > now + 2 * 86400 or t_day < now - MAX_AGE_DAYS * 86400:
            return None
        if not isinstance(raw["cells"], list) or len(raw["cells"]) > 500:
            return None
        out = []
        for c in raw["cells"]:
            if not isinstance(c, dict) or set(c) != set(XH_CELL_F) or not isinstance(c["league"], str) or not LEAGUE.match(c["league"]) \
                    or not isinstance(c["cat"], str) or not LEAGUE.match(c["cat"]) or c["band"] not in XH_BANDS or c["side"] not in ("yes", "no"):
                return None
            n, w, d = num(c["n"], 1, 10 ** 7, True), num(c["wins"], 0, 10 ** 7, True), num(c["days"], 1, 400, True)
            s, q = num(c["sum_c"], -10 ** 9, 10 ** 9), num(c["sum_c2"], 0, 10 ** 11)
            if None in (n, w, d, s, q) or w > n or d > n or not (abs(s) <= 100 * n and q <= 10000 * n and q * n >= s * s - 1e-6):
                return None
            out.append({"league": c["league"], "cat": c["cat"], "band": c["band"], "side": c["side"], "n": n, "wins": w, "days": d, "s": s, "q": q})
        return out
    except Exception:
        return None


def read_xhold(pool, now, known=None):
    """({pseudo: (day, cells)}, bad_count) from `xhold/<pseudo>/<day>.json`. Read-only, approved installs only, newest valid file per install. A folder
    older analyzers never read: this data can never reach the signed pack or the cell skip."""
    known = set(known or ())
    newest, bad = {}, 0
    for pseudo in sorted(list_dir(pool, ["xhold"])):
        if not PSEUDO.match(pseudo) or pseudo not in known:
            continue
        for fn in sorted(list_dir(pool, ["xhold", pseudo]))[-MAX_FILES:]:
            try:
                data = read_in(pool, ["xhold", pseudo], fn, MAX_BYTES) if fn.endswith(".json") else None
                if data is None or len(data) > MAX_BYTES:
                    bad += 1
                    continue
                raw = json.loads(data.decode("utf-8"))
                day = fn[:-5]
                cells = clean_xhold_file(raw, pseudo, now) if DAY.match(day) and isinstance(raw, dict) and raw.get("day") == fn[:-5] else None
            except Exception:
                cells = None
            if cells is None:
                bad += 1
                continue
            prev = newest.get(pseudo)
            if prev is None or day > prev[0]:
                newest[pseudo] = (day, cells)
    return newest, bad


def xhold_cells(newest):
    """Pooled shadow cells per (league, cat, band, side): n, wins, days, installs, mean net cents per contract after the fee, and the one-sided 95% LOWER bound
    (normal approximation on the summed counts, se widened by XH_INFLATE; a per-install weight cap like `pool_cells`). Descriptive: nothing decides from it."""
    g = {}
    for pseudo, (_d, cells) in newest.items():
        for c in cells:
            x = g.setdefault((c["league"], c["cat"], c["band"], c["side"]), {"n": 0, "wins": 0, "s": 0.0, "q": 0.0, "days": 0, "ids": set()})
            share = min(1.0, CAP_N / c["n"])        # one install never outweighs the rest (same cap as the cells' pooling)
            x["n"] += int(round(c["n"] * share)); x["wins"] += int(round(c["wins"] * share)); x["s"] += c["s"] * share; x["q"] += c["q"] * share
            x["days"] = max(x["days"], min(c["days"], CAP_DAYS))
            x["ids"].add(pseudo)
    out = []
    for (lg, cat, band, side), x in sorted(g.items()):
        n = x["n"]
        if n < 1:
            continue
        mean = x["s"] / n
        var = max(0.0, (x["q"] - n * mean * mean) / (n - 1)) if n > 1 else 0.0
        se = math.sqrt(var / n) * XH_INFLATE
        out.append({"league": lg, "cat": cat, "band": band, "side": side, "n": n, "wins": x["wins"], "days": x["days"], "installs": len(x["ids"]),
                    "mean_c": round(mean, 3), "lcb95_c": round(mean - XH_Z * se, 3)})
    return out


def _read_fd(fd, limit):
    """Bytes of the open file, or None unless it is a regular file of at most `limit` bytes (checked by fstat BEFORE reading, so a FIFO or device cannot hang us)."""
    import stat
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode) or st.st_size > limit:
            return None
        with os.fdopen(fd, "rb", closefd=False) as f:
            return f.read(limit + 1)
    finally:
        os.close(fd)


def safe_read(path, limit):
    """Bytes of a regular file (never through a symlink, never a FIFO/device) of at most `limit` bytes, else None."""
    return _read_fd(os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)), limit)


def dir_fd(root, parts, create=False):
    """Open <root>/<parts...> one component at a time through directory fds with O_NOFOLLOW: a symlinked folder anywhere under the pool is refused, never
    followed. Returns an fd (caller closes) or None (missing, symlinked, or this OS lacks the calls: fail closed)."""
    if not (hasattr(os, "O_NOFOLLOW") and hasattr(os, "O_DIRECTORY") and os.open in os.supports_dir_fd and os.mkdir in os.supports_dir_fd):
        return None
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    try:
        fd = os.open(os.path.realpath(root), os.O_RDONLY | os.O_DIRECTORY)
    except OSError:
        return None
    try:
        for name in parts:
            try:
                nxt = os.open(name, flags, dir_fd=fd)
            except FileNotFoundError:
                if not create:
                    raise
                os.mkdir(name, 0o700, dir_fd=fd)
                nxt = os.open(name, flags, dir_fd=fd)
            os.close(fd)
            fd = nxt
        return fd
    except Exception:
        os.close(fd)
        return None


def list_dir(root, parts):
    """Names inside <root>/<parts...> (no-follow walk), [] when missing, symlinked or unsupported."""
    fd = dir_fd(root, parts)
    if fd is None:
        return []
    try:
        return os.listdir(fd)
    except OSError:
        return []
    finally:
        os.close(fd)


def read_in(root, parts, name, limit):
    """Bytes of the regular file <root>/<parts...>/<name> read through directory fds with no-follow and non-blocking open; None when refused."""
    dfd = dir_fd(root, parts)
    if dfd is None:
        return None
    try:
        return _read_fd(os.open(name, os.O_RDONLY | os.O_NOFOLLOW | getattr(os, "O_NONBLOCK", 0), dir_fd=dfd), limit)
    except OSError:
        return None
    finally:
        os.close(dfd)


def git(args, cwd, timeout=180):
    """Run system git with symlinks off (a symlink pushed into the pool is never materialised as one). (ok, short message)."""
    r = subprocess.run(["git", "-c", "user.name=combo-pool", "-c", "user.email=pool@invalid", "-c", "core.symlinks=false"] + args, cwd=cwd, capture_output=True,
                       text=True, timeout=timeout)
    return r.returncode == 0, ((r.stdout or "") + (r.stderr or ""))[-300:]


def write_pack(pool, blob, name="analysis_pack.json"):
    """Write pack/analysis_pack.json: through directory fds (refuses a symlinked or non-folder `pack`), a fresh temp file created O_EXCL|O_NOFOLLOW, then a
    rename over the target (never writes through a link or a hard link). True when written."""
    dfd = dir_fd(pool, ["pack"], create=True)
    if dfd is None:
        return False
    tmp = ".%s.tmp-%d" % (name.rsplit(".", 1)[0], os.getpid())
    try:
        try:
            os.unlink(tmp, dir_fd=dfd)
        except OSError:
            pass
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=dfd)
        with os.fdopen(fd, "wb") as f:
            f.write(blob)
            f.flush()
            os.fsync(f.fileno())
        os.rename(tmp, name, src_dir_fd=dfd, dst_dir_fd=dfd)
        return True
    except OSError:
        return False
    finally:
        os.close(dfd)


def read_pool(pool, now, known=None):
    """({pseudo: (day, cells)}, [input file hashes], held_back_count, {league: {games, rows}}). Read-only.
    `known` = the analyst's approved pseudonyms. A pseudonym not in it is IGNORED (counted as held back, never read as evidence): a forged contributor
    cannot steer the pool. None/empty = nobody approved = nothing is pooled (fail closed)."""
    known = set(known or ())
    newest, hashes, bad, cov = {}, [], 0, {}
    for pseudo in sorted(list_dir(pool, ["contrib"])):
        if not PSEUDO.match(pseudo) or pseudo not in known:
            bad += 1
            continue
        for fn in sorted(list_dir(pool, ["contrib", pseudo]))[-MAX_FILES:]:
            p = os.path.join(pool, "contrib", pseudo, fn)
            try:
                data = read_in(pool, ["contrib", pseudo], fn, MAX_BYTES) if fn.endswith(".json") else None
                if data is None or len(data) > MAX_BYTES:
                    bad += 1
                    continue
                raw = json.loads(data.decode("utf-8"))
                day = fn[:-5]
                # identity of the FILE: its name must be a valid day and equal the day written inside it (newest is chosen by this validated day)
                cells = clean_cells_file(raw, pseudo, now) if DAY.match(day) and isinstance(raw, dict) and raw.get("day") == day else None
            except Exception:
                cells = None
            if cells is None:
                bad += 1
                continue
            if pseudo not in newest or day > newest[pseudo][0]:
                newest[pseudo] = (day, cells, p, hashlib.sha256(data).hexdigest())
    for pseudo, (_d, _c, p, h) in sorted(newest.items()):
        hashes.append(h)
    for pseudo in sorted(list_dir(pool, ["ticks"])):
        if not PSEUDO.match(pseudo) or pseudo not in known:
            continue
        rows_left = CAP_TICK_ROWS    # ONE budget for all of an install's tick files (newest first), not one per file
        for fn in sorted(list_dir(pool, ["ticks", pseudo]), reverse=True)[:MAX_FILES]:
            if rows_left <= 0:
                break
            try:
                zraw = read_in(pool, ["ticks", pseudo], fn, MAX_BYTES) if fn.endswith(".json.gz") else None
                if zraw is None or len(zraw) > MAX_BYTES:
                    bad += 1
                    continue
                with gzip.GzipFile(fileobj=io.BytesIO(zraw)) as gz:
                    blob = gz.read(MAX_UNZIPPED + 1)
                if len(blob) > MAX_UNZIPPED:
                    bad += 1
                    continue
                raw = json.loads(blob.decode("utf-8"))
                if not isinstance(raw, dict) or set(raw) != set(TOP_TICKS) or raw["kind"] != "ticks" or raw["pseudo"] != pseudo \
                        or not isinstance(raw["day"], str) or not DAY.match(raw["day"]) or fn[:10] != raw["day"] or not isinstance(raw["ticks"], list):
                    bad += 1
                    continue
                for t in raw["ticks"][:rows_left]:
                    if isinstance(t, dict) and isinstance(t.get("league"), str) and LEAGUE.match(t["league"]):
                        c = cov.setdefault(t["league"], {"games": set(), "rows": 0})
                        c["rows"] += 1
                        c["games"].add(str(t.get("game")))
                rows_left -= min(len(raw["ticks"]), rows_left)
                hashes.append(hashlib.sha256(zraw).hexdigest())
            except Exception:
                bad += 1
    coverage = {lg: {"games": len(v["games"]), "rows": v["rows"]} for lg, v in sorted(cov.items())}
    return newest, hashes, bad, coverage


def pool_cells(newest):
    """Pooled cells, one per (type, league). `agree` = every install with 20+ bets in the cell has a negative mean (a cell the installs disagree on is
    never a skip candidate: the heterogeneity guard). mean/se come from the summed counts; se is per bet (day clusters are not visible in counts, so
    the install widens it when it decides)."""
    g = {}
    for pseudo, (_d, cells, _p, _h) in newest.items():
        for c in cells:
            x = g.setdefault((c["type"], c["league"]), {"n": 0, "wins": 0, "s": 0.0, "q": 0.0, "days": 0, "ids": [], "neg": []})
            f = min(1.0, CAP_N / c["n"])          # per-install weight cap: sums, wins and n all scaled by the same factor
            x["n"] += int(round(c["n"] * f)); x["wins"] += int(round(c["wins"] * f)); x["s"] += c["s"] * f; x["q"] += c["q"] * f
            x["days"] = max(x["days"], min(c["days"], CAP_DAYS))
            x["ids"].append(pseudo)
            if c["n"] >= 20:
                x["neg"].append(c["s"] / c["n"] < 0)
    out = []
    for (typ, lg), x in sorted(g.items()):
        n = x["n"]
        mean = x["s"] / n
        var = max(0.0, (x["q"] - n * mean * mean) / (n - 1)) if n > 1 else 0.0
        out.append({"type": typ, "league": lg, "n": n, "wins": x["wins"], "days": x["days"], "installs": len(x["ids"]),
                    "mean": round(max(-1.0, min(10.0, mean)), 6), "se": round(max(0.005, min(100.0, math.sqrt(var / n))), 6), "agree": len(x["neg"]) >= MIN_INSTALLS and all(x["neg"])})
    return out


def build_body(pool, now, known=None):
    newest, hashes, bad, coverage = read_pool(pool, now, known)
    cells = pool_cells(newest)
    return {"schema": SCHEMA, "kind": "pack", "built": int(now), "valid_until": int(now) + VALID,
            "pool_hash": hashlib.sha256("\n".join(sorted(hashes)).encode()).hexdigest(), "installs": len(newest), "cells": cells, "coverage": coverage}, bad


def canon(body):
    return json.dumps(body, sort_keys=True, separators=(",", ":")).encode("utf-8")


def _ed():
    """Plain-Python Ed25519 (RFC 8032): the same math the planner uses to check the pack, so no add-on package is needed."""
    p = 2 ** 255 - 19
    q = 2 ** 252 + 27742317777372353535851937790883648493
    d = -121665 * pow(121666, p - 2, p) % p
    sqrt_m1 = pow(2, (p - 1) // 4, p)

    def add(P, Q):
        A = (P[1] - P[0]) * (Q[1] - Q[0]) % p
        B = (P[1] + P[0]) * (Q[1] + Q[0]) % p
        C = 2 * P[3] * Q[3] * d % p
        D = 2 * P[2] * Q[2] % p
        E, F, G, H = B - A, D - C, D + C, B + A
        return (E * F % p, G * H % p, F * G % p, E * H % p)

    def mul(k, P):
        Q = (0, 1, 1, 0)
        while k:
            if k & 1:
                Q = add(Q, P)
            P = add(P, P)
            k >>= 1
        return Q

    def compress(P):
        zi = pow(P[2], p - 2, p)
        x, y = P[0] * zi % p, P[1] * zi % p
        return (y | ((x & 1) << 255)).to_bytes(32, "little")

    gy = 4 * pow(5, p - 2, p) % p
    x2 = (gy * gy - 1) * pow(d * gy * gy + 1, p - 2, p) % p
    gx = pow(x2, (p + 3) // 8, p)
    if (gx * gx - x2) % p:
        gx = gx * sqrt_m1 % p
    if gx & 1:
        gx = p - gx
    return q, mul, compress, (gx, gy, 1, gx * gy % p)


def ed_pub(seed):
    q, mul, compress, G = _ed()
    h = hashlib.sha512(seed).digest()
    a = (int.from_bytes(h[:32], "little") & ((1 << 254) - 8)) | (1 << 254)
    return compress(mul(a, G))


def ed_sign(seed, message):
    q, mul, compress, G = _ed()
    h = hashlib.sha512(seed).digest()
    a = (int.from_bytes(h[:32], "little") & ((1 << 254) - 8)) | (1 << 254)
    A = compress(mul(a, G))
    r = int.from_bytes(hashlib.sha512(h[32:] + message).digest(), "little") % q
    R = compress(mul(r, G))
    k = int.from_bytes(hashlib.sha512(R + A + message).digest(), "little") % q
    return R + ((r + k * a) % q).to_bytes(32, "little")


def load_seed(path):
    s = bytes.fromhex(open(path).read().strip())
    if len(s) != 32:
        raise ValueError("analyst key must be 32 bytes of hex")
    return s


def init_key(path):
    if os.path.exists(path):
        print("REFUSED: %s already exists (it would replace the signing key)" % path)
        return 1
    seed = os.urandom(32)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(seed.hex() + "\n")
    print("RESULT analyst_key written; public key (put in each install's combo_sharedpool.json as analyst_pubkey): " + ed_pub(seed).hex())
    return 0


def show_pubkey(path):
    """Print the PUBLIC half of an existing analyst key (read-only: it never writes, never prints the private seed). Used by the Pool setup panel to record a key that was made earlier."""
    try:
        seed = load_seed(path)
    except (OSError, ValueError):
        print("RESULT analyst_pubkey ERROR the key file is missing or not a key")
        return 1
    print("RESULT analyst_pubkey " + ed_pub(seed).hex())
    return 0


def load_known(path):
    """The approved pseudonyms (a JSON list), or [] when the file is missing or junk: nobody is trusted until approved."""
    try:
        v = json.load(open(path))
        return sorted({x for x in v if isinstance(x, str) and PSEUDO.match(x)}) if isinstance(v, list) else []
    except Exception:
        return []


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--pool"), ap.add_argument("--key"), ap.add_argument("--init-key"), ap.add_argument("--now", type=float)
    ap.add_argument("--pubkey", metavar="KEYFILE", help="print the PUBLIC key of an existing analyst key file (read-only)")
    ap.add_argument("--known", help="the analyst's approved-installs file (JSON list of pseudonyms), kept on the analyst's machine, NOT in the pool; default ~/combo_pool_known.json")
    ap.add_argument("--approve", nargs="+", metavar="ID", help="explicitly approve these pseudonyms (the only way an install is ever trusted)")
    ap.add_argument("--dry-run", action="store_true"), ap.add_argument("--push", action="store_true")
    a = ap.parse_args(argv)
    if a.init_key:
        return init_key(os.path.expanduser(a.init_key))
    if a.pubkey:
        return show_pubkey(os.path.expanduser(a.pubkey))
    kp = os.path.expanduser(a.known or "~/combo_pool_known.json")
    known = load_known(kp)
    if a.approve:
        bad_ids = [i for i in a.approve if not PSEUDO.match(i)]
        if bad_ids:
            print("RESULT approve ERROR not a pseudonym: " + ",".join(bad_ids))
            return 1
        known = sorted(set(known) | set(a.approve))
        with open(kp, "w") as f:
            json.dump(known, f)
        print("RESULT approved %d install(s); %d approved in total" % (len(a.approve), len(known)))
        return 0
    if not a.pool or not os.path.isdir(a.pool):
        print("RESULT pool_pack ERROR no pool folder")
        return 1
    now = a.now or time.time()
    gitp = os.path.join(a.pool, ".git")
    is_repo = os.path.lexists(gitp)     # a folder, or a file (worktree/submodule): both are a repo and both must be pulled
    if is_repo and os.path.islink(gitp):
        print("RESULT pool_pack ERROR .git is a link (refused)")
        return 1
    if is_repo:
        ok, msg = git(["pull", "--ff-only"], a.pool)     # analyse the CURRENT pool, and never push from a stale clone
        if not ok:
            print("RESULT pool_pack ERROR could not update the pool (git pull --ff-only failed)")
            return 1
    body, bad = build_body(a.pool, now, known)
    pending = sorted(p for p in list_dir(a.pool, ["contrib"]) if PSEUDO.match(p) and p not in set(known))
    if pending:
        print("RESULT pending_approval %s (ignored until you run --approve ID)" % ",".join(pending))
    skips = [c for c in body["cells"] if c["agree"] and c["mean"] < 0]
    print("RESULT pool_pack installs=%d cells=%d losing_agreed=%d files_ignored=%d valid_days=%d" % (body["installs"], len(body["cells"]), len(skips), bad, VALID // 86400))
    for c in body["cells"]:
        print("RESULT pool_cell %s %s n=%d days=%d installs=%d mean=%+.2f%% se=%.2f%% agree=%s" % (c["league"], c["type"], c["n"], c["days"], c["installs"],
                                                                                              c["mean"] * 100, c["se"] * 100, c["agree"]))
    xnew, xbad = read_xhold(a.pool, now, known)
    xc = xhold_cells(xnew)
    print("RESULT xhold_pack installs=%d cells=%d files_ignored=%d" % (len(xnew), len(xc), xbad))
    for c in xc:
        print("RESULT xhold_cell %s %s %s %s n=%d days=%d installs=%d wins=%d mean=%+.2fc lcb95=%+.2fc" % (c["league"], c["cat"], c["band"], c["side"], c["n"], c["days"],
                                                                                                        c["installs"], c["wins"], c["mean_c"], c["lcb95_c"]))
    if a.dry_run:
        return 0
    if not a.key:
        print("RESULT pool_pack ERROR no --key (a pack must be signed)")
        return 1
    seed = load_seed(os.path.expanduser(a.key))
    if not write_pack(a.pool, json.dumps({"body": body, "sig": ed_sign(seed, canon(body)).hex()}, sort_keys=True).encode("utf-8")):
        print("RESULT pool_pack ERROR refused: the pack folder is missing, a link, or not writable")
        return 1
    print("RESULT pool_pack written")
    xh_written = bool(xc) and write_pack(a.pool, json.dumps({"kind": "xhold_report", "built": int(now), "cells": xc}, sort_keys=True).encode("utf-8"), name="xhold_report.json")
    if xh_written:
        print("RESULT xhold_report written")       # unsigned, informational, outside the signed pack: nothing in the planner reads it
    if a.push and is_repo:
        for cmd in (["add", "--", "pack/analysis_pack.json"] + (["pack/xhold_report.json"] if xh_written else []), ["commit", "-m", "analysis pack"], ["push", "origin", "HEAD"]):
            ok, _ = git(cmd, a.pool)
            if not ok and cmd[0] != "commit":
                print("RESULT pool_pack PUSH FAILED at " + cmd[0])
                return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
