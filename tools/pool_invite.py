#!/usr/bin/env python3
"""Make one friend's invite to the private shared pool (docs/SHARED_POOL.md, "Inviting a friend"). Run it on Pete's Air, which is logged in to GitHub (`gh`).

  python3 tools/pool_invite.py --name friend --analyst-pubkey <64 hex printed by pool_analyze.py --init-key> --repo OWNER/NAME [--out FILE] [--dry-run]

What it does, in order (any failure stops it and writes no invite file):
  1. makes a fresh ed25519 keypair in a private temp folder (ssh-keygen, no passphrase);
  2. registers ONLY the public half on the pool repo as a read/write DEPLOY KEY (`gh repo deploy-key add --allow-write`). A deploy key belongs to that one
     repo, needs no GitHub account for the friend, and is cancelled by deleting it on the repo's Settings > Deploy keys page. GitHub cannot limit a key to a
     folder (nor can any token), so the friend's key can write anywhere in the pool repo; the pool's real protections are in docs/SHARED_POOL.md;
  3. writes ONE line `COMBOPOOL1.<text>` to the --out file (mode 600): the pool's ssh address, the analyst's public key and the private key. Send that file
     to the friend by AirDrop or iMessage; they paste it into Settings. Delete your copy and the message afterwards;
  4. wipes the temp folder.
The private key is never printed, never logged and never put in the repo (the repo ignores *.key and the invite file lives outside it).
--dry-run does steps 1 and 3 into a temp folder without calling GitHub, prints only a summary, and removes everything.
"""
import argparse, base64, json, os, re, shutil, subprocess, sys, tempfile

TAG = "COMBOPOOL1."
HEX = re.compile(r"^[0-9a-f]{64}$")
REPO = re.compile(r"^(?![.\-])[\w.\-]+/(?![.\-])[\w.\-]+\Z", re.ASCII)
NAME = re.compile(r"^[A-Za-z0-9_][A-Za-z0-9_-]{0,29}\Z")


def run(argv):
    """Run a command, return (ok, stdout). Never prints the output (a key file's text must never reach a screen or log)."""
    try:
        r = subprocess.run(argv, capture_output=True, text=True, timeout=60)
        return r.returncode == 0, r.stdout or ""
    except Exception:
        return False, ""


def make_keypair(folder, comment):
    """(private text, public text) from a new ed25519 key made inside `folder`, or (None, None)."""
    path = os.path.join(folder, "k")
    ok, _ = run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", comment, "-f", path])
    if not ok:
        return None, None
    with open(path, encoding="ascii") as f:
        priv = f.read()
    with open(path + ".pub", encoding="ascii") as f:
        pub = f.read()
    return priv, pub


def register(repo, pub_path, title):
    """Add the public key to the repo as a deploy key with write access. True only when GitHub accepted it."""
    return run(["gh", "repo", "deploy-key", "add", pub_path, "-R", repo, "-t", title, "--allow-write"])[0]


def build_invite(repo, analyst_pubkey, priv):
    body = {"v": 1, "remote": "git@github.com:%s.git" % repo, "analyst_pubkey": analyst_pubkey, "deploy_key": priv.strip()}
    raw = json.dumps(body, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return TAG + base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def wipe(folder):
    """Overwrite then remove every file in the temp folder, then the folder. Best effort; never raises."""
    try:
        for n in os.listdir(folder):
            p = os.path.join(folder, n)
            try:
                with open(p, "r+b") as f:
                    f.write(b"\0" * os.path.getsize(p))
                    f.flush()
                    os.fsync(f.fileno())
            except OSError:
                pass
        shutil.rmtree(folder, ignore_errors=True)
    except Exception:
        pass


def write_private(path, text):
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0), 0o600)    # never overwrites a file and never follows a link
    with os.fdopen(fd, "w", encoding="ascii") as f:
        os.fchmod(f.fileno(), 0o600)
        f.write(text + "\n")


def main(argv=None):
    ap = argparse.ArgumentParser(description="Make a friend's invite to the private shared pool.")
    ap.add_argument("--name", required=True, help="a short label for the friend; it only names the deploy key on GitHub")
    ap.add_argument("--analyst-pubkey", required=True, help="the 64-hex PUBLIC key printed by pool_analyze.py --init-key")
    ap.add_argument("--repo", required=True, help="the private pool repo as owner/name, e.g. peetah-138/combo-shared-pool")
    ap.add_argument("--out", help="where to write the invite (default ~/combo-pool-invite-<name>.txt, outside Desktop/Documents so iCloud does not copy the key); must not exist")
    ap.add_argument("--dry-run", action="store_true", help="make everything but do not call GitHub; writes nothing that stays")
    a = ap.parse_args(argv)
    if not NAME.match(a.name) or not HEX.match(a.analyst_pubkey.strip().lower()) or not REPO.match(a.repo):
        print("RESULT pool_invite ERROR bad --name, --analyst-pubkey or --repo")
        return 2
    pubkey = a.analyst_pubkey.strip().lower()
    out = os.path.abspath(os.path.expanduser(a.out or "~/combo-pool-invite-%s.txt" % a.name))
    if not a.dry_run and os.path.lexists(out):
        print("RESULT pool_invite ERROR the output file already exists; choose another --out")
        return 2
    tmp = tempfile.mkdtemp(prefix="pool-invite-")
    os.chmod(tmp, 0o700)
    try:
        priv, pub = make_keypair(tmp, "combo-pool-" + a.name)
        if not priv or not pub:
            print("RESULT pool_invite ERROR could not make a key (is ssh-keygen available?)")
            return 1
        if not a.dry_run and not register(a.repo, os.path.join(tmp, "k.pub"), "combo-pool-" + a.name):
            print("RESULT pool_invite ERROR GitHub did not accept the key (run `gh auth status`; you must be the repo's owner)")
            return 1
        line = build_invite(a.repo, pubkey, priv)
        if a.dry_run:
            print("RESULT pool_invite dry-run ok bytes=%d" % len(line))
            return 0
        try:
            write_private(out, line)
        except OSError:
            print("RESULT pool_invite ERROR the key is registered on GitHub but the invite could not be written; delete that deploy key and retry")
            return 1
        print("RESULT pool_invite written")
        print("Invite file: " + out)
        print("Send it to your friend (AirDrop or iMessage), then delete it and the message. To cancel it later, delete the deploy key named combo-pool-%s on %s (Settings, Deploy keys)." % (a.name, a.repo))
        return 0
    finally:
        wipe(tmp)


if __name__ == "__main__":
    sys.exit(main())
