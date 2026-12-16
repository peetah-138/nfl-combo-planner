# Hub and web app request authentication (issue #1351)

**Section:** Combo Hub web app and the hub's proxy (the "Combo Hub web app" bullet near the top of `CLAUDE.md`); `watcher/combo_watcher.py` only. No buy, sell or sizing code is touched.

A security review found two ways a web page open in a browser on the production Mac could act as Pete.

**A. DNS rebinding on the hub.** `is_local` used to trust any request from 127.0.0.1 with no forwarding headers and never read the Host header, while the hub listens on 0.0.0.0. A page that pointed its own name at 127.0.0.1 got a passcode-free session at `/`. Now:
- `host_of(handler)` reads the Host header (lower case, no port; malformed or missing is `''`).
- `is_local` also needs a loopback Host (`LOOPBACK_HOSTS`: `127.0.0.1`, `localhost`, `[::1]`).
- `hub_host_allowed(handler, conf)` runs first in the hub's `do_GET` and `do_POST` (`_host_refused`), for every route including the phone app's `/v1`. Allowed: loopback names, any literal IP address (a page cannot rebind a bare address, and the phone reaches the hub by its Tailscale or LAN IP), this machine's own names (`socket.gethostname()`, its short name, `<short>.local`), the Tailscale name from `conf["https"]["url"]` and its first label, names listed in the `hub_hosts` setting (a list; for a Pi or a custom name), and, only while `conf["https"]["url"]` is unknown (right after a restart, and for as long as Tailscale https stays off or failing), any `*.ts.net` name (Tailscale's DNS only resolves to tailnet addresses). Anything else gets **421 with an empty body**, no cookie, no detail.
- A browser POST, and any `/app/api/*` call, that says it is cross-site (`cross_origin`: an Origin whose host differs from Host or is `null`, or `Sec-Fetch-Site` cross-site / same-site) gets 403, empty. A tapped notification or link is a navigation (GET, not `/app/api/`), so it still opens the app. The phone app, the proxy and curl send neither header.

**B. The local web app on 127.0.0.1:8766.** It had no login, Host, Origin or Content-Type check, so a `text/plain` form POST (no CORS preflight) from any page reached `/app/api/act`. Now every request to it passes `_gate`:
- a loopback Host (else 421);
- the per-process secret in `X-CW-Secret`, compared with `hmac.compare_digest` (else 403). The hub makes the secret once per process (`webapp_secret()`, 32 random bytes), hands it to the web app process in `CW_WEBAPP_SECRET` (`start_webapp`) and `webapp_proxy` sends it on every proxied request. A web app that knows no secret refuses everything (fails closed);
- no cross-site Origin / Sec-Fetch-Site (403);
- for a POST, `Content-Type: application/json` (else 415). The page's own calls already send it.

**Phone and desktop access is unchanged**: the phone arrives by Tailscale IP, the Tailscale https name (`tailscale serve` keeps the Host and the browser's Origin matches it), or the Mac's LAN IP or name; all pass the allowlist. The page, passkeys (`rp_of` reads the same Host) and the proxy flow are otherwise as before.

**Startup and refusals.** The secret is made once, at import, under a lock (`webapp_secret`), so the hub's request threads and the web app spawner can never hold different values; a tap the web app refuses (403/421) is answered with the "planner is starting, nothing was done" 503. A refused Host name is logged (name only, cleaned, once per 10 minutes per name, 50 names at most) so a lockout is diagnosable; add the name to `hub_hosts`.

**Tests.** `run_checks.sh` and `dev.sh` set `CW_WEBAPP_TEST_OPEN=1`, which makes the web app skip only the secret check, and only in a throwaway home (an allowlist, `waiver_home_ok()`: a folder under the system temp folder, or a dev.sh home with its `.devhome` marker; real install folders, links to them and other spellings never qualify); about 150 page tests open the web app directly in a browser and cannot carry the secret. `tests/suite/test_hostauth.py` turns the waiver off and proves: wrong, missing and empty secret refused; text/plain, urlencoded and no-Content-Type POSTs refused; cross-origin Origin / Sec-Fetch-Site refused; rebinding-style and missing Host refused on the web app and on every hub route (and no local session); the normal flows (loopback Host, Tailscale name, IP, same-origin POST, proxied page, GET and POST through the hub) pass. It also switches each check off in turn (mutants) and requires the matching predicate to flip. The simulated Mac run exercises the real secret hand-off between the hub and the spawned web app.
