# CHECK: group=engine
# Release 148 delight nits (GitHub #664), display only: the games card names its teams for a screen reader, a finished
# game's empty line takes no room, the settings css uses the app's own --mute colour, and the Back to start sheet shows the
# frozen sentence only when the tap can really go ahead, in the app's own --no red. Reads the web app's files as text.
import os
ok = lambda n, c, info=None: print(("PASS " if c else "FAIL ") + n + ("" if c or info is None else f"  ({info})"))
SPA = os.path.join("wtest", "spa")
rd = lambda f: open(os.path.join(SPA, f), encoding="utf-8").read()
games, gcss, scss, fa = rd("games.js"), rd("games.css"), rd("settings.css"), rd("fullauto.js")
ok("games card: aria-label is 'team vs opponent, open game' on the role=button card",
   """role="button" tabindex="0" aria-label="${esc((g.kind==='total'&&g.matchup?g.matchup:g.name)+(oppNm?' vs '+oppNm:''))}, open game" onclick=""" in games)
ok("finished game card: an empty .gl.none takes no room (display:none), live ones keep visibility:hidden",
   ".gc.done .gl.none{display:none}" in gcss and ".gc .gl.none{visibility:hidden}" in gcss)
ok("settings.css .fadw uses --mute, never the undefined --muted", ".fadw{color:var(--mute,inherit)}" in scss and ".fadw{color:var(--muted" not in scss)
ok("reset sheet: the paused sentence needs one.frozen && one.reset_ok", "${one.frozen&&one.reset_ok?' You paused it" in fa)
ok("reset sheet: the refusal text uses the app's --no red (--red is undefined)", "color:var(--no,inherit)" in fa and "--red" not in fa)

# release 154 delight nits (display only): smart sell log shows percents, "paused by you", visible toast ring
sb, p4 = rd("scoreboard.js"), rd("polish4.css")
ok("smart sell log: from/to are formatted as percents (half-point steps keep one decimal)", "${esc(pbPct(g.from))} to ${esc(pbPct(g.to))}" in sb and "Math.round(v*10)/10" in sb)
ok("a paused league reads 'paused by you' (scoreboard and full-auto card), not 'frozen'", "' · paused by you'" in sb and "' (paused by you)'" in fa and "· frozen" not in sb and "(frozen)" not in fa)
ok(".toast.good ring uses the ink colour, not the green it sits on", "--yes) 55%" not in p4 and ".toast.good{box-shadow:var(--elev-2),0 0 0 1px color-mix(in srgb,var(--ink) 40%,transparent)}" in p4)
