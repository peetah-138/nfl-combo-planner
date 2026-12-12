#!/usr/bin/env python3
"""Nightly analysis of the shared intelligence pool (docs/design/shared_intelligence.md, section 5b). Run it on the analyst's Mac (Pete's Air).

READ-ONLY on the pooled data: it only reads `contrib/<id>/<day>.json` and `ticks/<id>/*.json.gz` under the pool folder and writes ONE file,
`pack/analysis_pack.json` (the signed pack every install downloads). It never touches an install's files, keys, balances or positions: the pool holds
none (every upload went through the exporter's allow-list). Counts, percents and unit-free returns only; no dollars anywhere.

  python3 tools/pool_analyze.py --init-key ~/combo_analyst.key        make the analyst signing key once; prints the PUBLIC key to put in each
                                                                      install's combo_sharedpool.json as "analyst_pubkey" (the private file stays here)
  python3 tools/pool_analyze.py --pool ~/combo-shared-pool --key ~/combo_analyst.key [--push]
  python3 tools/pool_analyze.py --pool DIR --dry-run                  print what the pack would say, write nothing

Per league and bet type (a "cell") it pools the installs' counts: n, wins, mean return, a standard error from the sum and sum of squares, how many
installs agree the cell loses. Uploads are strictly checked here too (same allow-list as the exporter): a file with ANY unknown field, a bad number, a
pseudonym that does not match its folder, or a day in the future is ignored whole. Only each install's NEWEST cells file counts (the windows overlap, so
older ones would double count). The pack carries `valid_until` (10 days) and `pool_hash` (a hash of the exact input files, so anyone can reproduce it).
"""
import argparse, gzip, hashlib, json, math, os, re, subprocess, sys, time

SCHEMA = 1
VALID = 10 * 86400
LEAGUE = re.compile(r"^[a-z0-9_]{1,12}$")
PSEUDO = re.compile(r"^[0-9a-f]{16}$")
DAY = re.compile(r"^\d{4}-\d{2}-\d{2}$")
CELL_F = ("type", "league", "n", "wins", "days", "sum_r", "sum_r2")
TOP_CELLS = ("schema", "kind", "pseudo", "day", "cells")
TOP_TICKS = ("schema", "kind", "pseudo", "day", "ticks", "games")
MAX_BYTES = 5_000_000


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
        if not isinstance(day, str) or not DAY.match(day) or time.mktime(time.strptime(day, "%Y-%m-%d")) > now + 2 * 86400:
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
            out.append({"type": c["type"], "league": c["league"], "n": n, "wins": w, "days": d, "s": s, "q": q})
        return out
    except Exception:
        return None


def read_pool(pool, now):
    """({pseudo: (day, cells)}, [input file hashes], held_back_count, {league: {games, rows}}). Read-only."""
    newest, hashes, bad, cov = {}, [], 0, {}
    base = os.path.join(pool, "contrib")
    for pseudo in sorted(os.listdir(base)) if os.path.isdir(base) else []:
        if not PSEUDO.match(pseudo):
            bad += 1
            continue
        for fn in sorted(os.listdir(os.path.join(base, pseudo))):
            p = os.path.join(base, pseudo, fn)
            try:
                if not fn.endswith(".json") or os.path.getsize(p) > MAX_BYTES:
                    bad += 1
                    continue
                data = open(p, "rb").read()
                cells = clean_cells_file(json.loads(data.decode("utf-8")), pseudo, now)
            except Exception:
                cells = None
            if cells is None:
                bad += 1
                continue
            day = fn[:-5]
            if pseudo not in newest or day > newest[pseudo][0]:
                newest[pseudo] = (day, cells, p, hashlib.sha256(data).hexdigest())
    for pseudo, (_d, _c, p, h) in sorted(newest.items()):
        hashes.append(h)
    tbase = os.path.join(pool, "ticks")
    for pseudo in sorted(os.listdir(tbase)) if os.path.isdir(tbase) else []:
        if not PSEUDO.match(pseudo):
            continue
        for fn in sorted(os.listdir(os.path.join(tbase, pseudo))):
            p = os.path.join(tbase, pseudo, fn)
            try:
                if not fn.endswith(".json.gz") or os.path.getsize(p) > MAX_BYTES:
                    continue
                raw = json.loads(gzip.open(p, "rt", encoding="utf-8").read())
                if not isinstance(raw, dict) or set(raw) != set(TOP_TICKS) or raw["kind"] != "ticks" or raw["pseudo"] != pseudo:
                    bad += 1
                    continue
                for t in raw["ticks"]:
                    if isinstance(t, dict) and isinstance(t.get("league"), str) and LEAGUE.match(t["league"]):
                        c = cov.setdefault(t["league"], {"games": set(), "rows": 0})
                        c["rows"] += 1
                        c["games"].add(str(t.get("game")))
                hashes.append(hashlib.sha256(open(p, "rb").read()).hexdigest())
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
            x["n"] += c["n"]; x["wins"] += c["wins"]; x["s"] += c["s"]; x["q"] += c["q"]
            x["days"] = max(x["days"], c["days"])
            x["ids"].append(pseudo)
            if c["n"] >= 20:
                x["neg"].append(c["s"] / c["n"] < 0)
    out = []
    for (typ, lg), x in sorted(g.items()):
        n = x["n"]
        mean = x["s"] / n
        var = max(0.0, (x["q"] - n * mean * mean) / (n - 1)) if n > 1 else 0.0
        out.append({"type": typ, "league": lg, "n": n, "wins": x["wins"], "days": x["days"], "installs": len(x["ids"]),
                    "mean": round(max(-1.0, min(10.0, mean)), 6), "se": round(min(100.0, math.sqrt(var / n)), 6), "agree": bool(x["neg"]) and all(x["neg"])})
    return out


def build_body(pool, now):
    newest, hashes, bad, coverage = read_pool(pool, now)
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


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--pool"), ap.add_argument("--key"), ap.add_argument("--init-key"), ap.add_argument("--now", type=float)
    ap.add_argument("--dry-run", action="store_true"), ap.add_argument("--push", action="store_true")
    a = ap.parse_args(argv)
    if a.init_key:
        return init_key(os.path.expanduser(a.init_key))
    if not a.pool or not os.path.isdir(a.pool):
        print("RESULT pool_pack ERROR no pool folder")
        return 1
    now = a.now or time.time()
    body, bad = build_body(a.pool, now)
    skips = [c for c in body["cells"] if c["agree"] and c["mean"] < 0]
    print("RESULT pool_pack installs=%d cells=%d losing_agreed=%d files_ignored=%d valid_days=%d" % (body["installs"], len(body["cells"]), len(skips), bad, VALID // 86400))
    for c in body["cells"]:
        print("RESULT pool_cell %s %s n=%d days=%d installs=%d mean=%+.2f%% se=%.2f%% agree=%s" % (c["league"], c["type"], c["n"], c["days"], c["installs"],
                                                                                              c["mean"] * 100, c["se"] * 100, c["agree"]))
    if a.dry_run:
        return 0
    if not a.key:
        print("RESULT pool_pack ERROR no --key (a pack must be signed)")
        return 1
    seed = load_seed(os.path.expanduser(a.key))
    out = os.path.join(a.pool, "pack", "analysis_pack.json")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    tmp = out + ".tmp"
    with open(tmp, "w") as f:
        json.dump({"body": body, "sig": ed_sign(seed, canon(body)).hex()}, f, sort_keys=True)
    os.replace(tmp, out)
    print("RESULT pool_pack written")
    if a.push and os.path.isdir(os.path.join(a.pool, ".git")):
        for cmd in (["add", "--", "pack/analysis_pack.json"], ["commit", "-m", "analysis pack"], ["push", "origin", "HEAD"]):
            r = subprocess.run(["git", "-c", "user.name=combo-pool", "-c", "user.email=pool@invalid"] + cmd, cwd=a.pool, capture_output=True, text=True)
            if r.returncode and cmd[0] != "commit":
                print("RESULT pool_pack PUSH FAILED at " + cmd[0])
                return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
