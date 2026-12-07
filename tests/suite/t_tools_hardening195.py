# CHECK: group=engine
# (#195) Measure-only hardening from the Release 170 reviews, all words and tools, no money decision:
#  1. the four report tools re-check the public allowlist on every redirect hop (an off-list redirect is refused, an on-list one followed);
#  2. polygap names its price-history cache file from a hash of the WHOLE Polymarket token (a shared 40-character prefix no longer
#     shares a file; the name stays safe; an old prefix-named file is ignored, not read);
#  3. the saved Kelly "typical stake" in the lessons file reaches no card, status view, log line or fal_view output;
#  4. the autopilot status view says "the early-cut evidence is stale" when the early-cut verdict has gone out of date.
import os, re, json, time, tempfile, importlib.util, traceback, urllib.error, urllib.request, email.message
from pathlib import Path
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
REPO = os.environ.get("REPO") or os.path.abspath("../..")
ok = lambda n, c, *why: print(("PASS " if c else "FAIL ") + n + ("" if c or not why else f" {why}"))


def load(name, fn):
    spec = importlib.util.spec_from_file_location(name, os.path.join(REPO, "tools", fn))
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    return m


# ---- 1. redirects stay on the allowlist
TOOLS = {"flscan": ("flscan_report.py", "https://api.elections.kalshi.com/trade-api/v2/series/KXFED"),
         "wxtail": ("wxtail_report.py", None), "macro": ("macro_report.py", None), "polygap": ("polygap_report.py", None)}
for key, (fn, _) in TOOLS.items():
    try:
        M = load("T_" + key, fn)
        good = next(u for u in ("https://api.elections.kalshi.com/trade-api/v2/series/KXFED",
                                "https://api.elections.kalshi.com/trade-api/v2/series/KXHIGHNY",
                                "https://api.elections.kalshi.com/trade-api/v2/historical/cutoff") if M.Client.allowed(u))
        h = M.AllowlistRedirect()
        req = urllib.request.Request(good)
        hdrs = email.message.Message()
        refused = []
        for bad in ("https://example.com/trade-api/v2/series/KXFED", "http://api.elections.kalshi.com/trade-api/v2/series/KXFED",
                    "https://api.elections.kalshi.com/trade-api/v2/portfolio/balance", "//evil.example/x", "https://api.elections.kalshi.com.evil.example/trade-api/v2/series/X"):
            try:
                h.redirect_request(req, None, 302, "Found", hdrs, bad)
                refused.append(False)
            except urllib.error.HTTPError as e:
                refused.append(e.code == 302)
        ok(f"{key}: off-allowlist redirect hops refused (other host, http, account path, scheme-relative, look-alike host)", all(refused) and len(refused) == 5, refused)
        nxt = h.redirect_request(req, None, 302, "Found", hdrs, good)
        ok(f"{key}: an on-allowlist redirect hop is followed", nxt is not None and nxt.full_url == good)
        ok(f"{key}: the default opener carries the redirect check", any(isinstance(x, M.AllowlistRedirect) for x in M.SAFE_OPENER.handlers))
        # the refusal surfaces as a plain give-up (no retry storm), never a silent follow
        def opener(r, t):
            raise urllib.error.HTTPError(r.full_url, 302, "redirect refused", hdrs, None)
        cl = M.Client(gap=0, opener=opener, sleep=lambda s: None, tries=4, budget=50)
        try:
            cl.get(good); got = "returned"
        except RuntimeError:
            got = "runtime"
        except Exception as e:
            got = type(e).__name__
        ok(f"{key}: a refused redirect is a clean give-up after ONE request", got == "runtime" and cl.calls == 1, got, cl.calls)
    except Exception:
        print("FAIL " + key + " redirect section raised: " + traceback.format_exc().strip().splitlines()[-1])

# ---- 2. polygap cache file name
try:
    G = load("T_pg", "polygap_report.py")
    t1 = "7" * 40 + "AAAA"
    t2 = "7" * 40 + "BBBB"
    n1, n2 = G.token_cache_name(t1), G.token_cache_name(t2)
    ok("polygap: two tokens sharing their first 40 characters get different cache files", n1 != n2 and t1[:40] == t2[:40], n1, n2)
    ok("polygap: the same token always gets the same file", n1 == G.token_cache_name(t1))
    nasty = G.token_cache_name("../../etc/passwd" + "x" * 80)
    ok("polygap: the name is safe ([A-Za-z0-9._-] only, no path pieces)", all(re.fullmatch(r"[A-Za-z0-9._-]+", x) and ".." not in x for x in (n1, n2, nasty)), nasty)
    tmp = Path(tempfile.mkdtemp())
    old = G.cache_path(tmp, "phist", t1[:40] + ".json")
    old.write_text(json.dumps({"stale": "old prefix-named file"}))
    new = G.cache_path(tmp, "phist", n1)
    fresh = G.cached(new, lambda: [1, 2, 3])
    ok("polygap: an old prefix-named cache file is ignored, the history is fetched and saved under the new name", fresh == [1, 2, 3] and new.exists() and new != old and json.loads(old.read_text()) == {"stale": "old prefix-named file"})
    ok("polygap: the call site names the file through the hash", 'token_cache_name(pr["poly"]["token"])' in open(os.path.join(REPO, "tools", "polygap_report.py")).read())
except Exception:
    print("FAIL polygap cache section raised: " + traceback.format_exc().strip().splitlines()[-1])

# ---- engine pieces
spec = importlib.util.spec_from_file_location("E", "wahome/engine.py"); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
E.store_open(os.path.join(tempfile.mkdtemp(), "h.db")); E.HERE = tempfile.mkdtemp()
E.KNOBS_FILE = os.path.join(E.HERE, "knobs.json"); E.KNOB_STATE_CACHE["d"] = None
E.SMART_FILE = os.path.join(E.HERE, "smart.json"); E.SMART_CACHE["at"] = 0
E.LCS_FILE = os.path.join(E.HERE, "lcs.json")
NOW = time.time()
DAY = 86400

# ---- 3. the Kelly typical stake stays out of every view
try:
    for f in (E._fa_path(), E.KNOBS_FILE, E.LCS_FILE):
        try:
            os.remove(f)
        except OSError:
            pass
    MARK = "7777.31"
    les = {"vals": {"stake_mult": 1.2}, "cq": {"first": round(NOW - 40 * DAY), "last": 0},
           "kelly": {"f": 0.2113, "base": float(MARK), "at": round(NOW)}}
    E._fa_update(lambda s: s.update({"on": True, "gate": "passed", "lessons": les}))
    st = E.fa_state()
    ok("kelly: the saved record is really in the state (the test is looking at the right thing)", st["lessons"]["kelly"]["base"] == float(MARK))
    blob = json.dumps({"fal_view": E.fal_view(st), "status": E.ap_status_view(st, NOW), "lines": E.ap_status_lines(E.ap_status_view(st, NOW))}, default=str)
    ok("kelly: fal_view, the status view and the status log lines never carry the typical stake", MARK not in blob and "7777" not in blob and '"kelly"' not in blob.lower())
    try:
        fv = json.dumps(E.full_auto_view(), default=str)
        ok("kelly: the Settings card view never carries the typical stake", MARK not in fv and "7777" not in fv and '"kelly"' not in fv.lower())
    except Exception:
        print("FAIL kelly full_auto_view raised: " + traceback.format_exc().strip().splitlines()[-1])
    ok("kelly: the stake check still reads the saved record (spend behaviour unchanged)",
       E._stake_kelly_fits((0.2113, float(MARK)), 1.0, 1e9) is True and E._stake_kelly_fits((0.2113, float(MARK)), 1.0, 100.0) is False)
except Exception:
    print("FAIL kelly section raised: " + traceback.format_exc().strip().splitlines()[-1])

# ---- 4. a stale early-cut verdict says so in words
try:
    V = {"verdict": "QUALIFIES", "n": 40, "need": 20, "leagues": {"nba": {"floor": 0.35, "by": {}}}}
    old_cache = dict(E.ECG_CACHE)
    st = E.fa_state()

    def early(at, v):
        E.ECG_CACHE.update(at=at, v=v)
        return E._aps_lossguards(NOW, False)["early"]

    fresh_t = early(NOW - 3600, V)
    stale_t = early(NOW - E.ECG["ttl"] - 3 * 3600, V)
    never_t = early(0.0, None)
    ok("early-cut note: a fresh verdict is not called stale", "stale" not in fresh_t and "acting earlier" in fresh_t, fresh_t)
    ok("early-cut note: a verdict older than its time limit says the early-cut evidence is stale, and that floors are back at 50%",
       "the early-cut evidence is stale" in stale_t and "no fresh look" in stale_t and "50%" in stale_t and "hours ago" in stale_t, stale_t)
    ok("early-cut note: never read at all keeps the old 'no fresh look yet' words", "no fresh look yet" in never_t and "stale" not in never_t, never_t)
    ok("early-cut note: it shows in the status view and the log lines too",
       any("the early-cut evidence is stale" in x for x in (E.ap_status_lines(E.ap_status_view(st, NOW + E.ECG["ttl"] + 5 * 3600)) if E.ECG_CACHE.update(at=NOW, v=V) is None else [])))
    ok("early-cut note: the sell path is unchanged (a stale verdict still gives the 50% floor)",
       (E.ECG_CACHE.update(at=NOW - E.ECG["ttl"] - 3600, v=V) is None) and E.more_prog_floor(NOW, "nba") == E.ECG["hi"])
    ok("early-cut note: words only, no jargon", not re.search(r"bootstrap|p-value|sharpe|kelly|z-score|alpha", stale_t, re.I))
    E.ECG_CACHE.update(old_cache)
except Exception:
    print("FAIL early-cut section raised: " + traceback.format_exc().strip().splitlines()[-1])
