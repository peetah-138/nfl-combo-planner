# Keeping the Air reachable (issue #1165)

Plain English. The Air runs the watcher and Combo Hub. If it sleeps or drops off Tailscale, the phone app cannot load. The Air cannot warn you
about that itself (it is asleep), so a second machine watches it.

## One-time setup on the Air
1. System Settings > Battery > Options: turn on "Prevent automatic sleeping on power adapter when the display is off". Keep it plugged in.
2. System Settings > Lock Screen: set "Turn display off on power adapter" to whatever you like; that is fine, only system sleep matters.
3. Open the Tailscale menu bar icon: it must say Connected. In Tailscale settings turn on "Launch at login", and on the admin page "Disable key expiry" for this machine.
4. Check the watcher starts at login (it does when installed with install_mac.sh). Settings > The Mac in the app shows the version when it is up.

## Getting an alert when it goes quiet (set up on the dev Mac, not the Air)
Run the checker on a schedule so you hear once when the Air stops answering and once when it is back:

    python3 tools/check_air_reachable.py http://<air-tailscale-name>:8765 --state ~/.air_state.json --notify-macos

Schedule it every 5 minutes (a launchd job or a cron line). You are told after 3 misses in a row (about 15 minutes). For a phone alert too,
pick your own private ntfy topic, subscribe to it in the ntfy app, put it in an environment variable on the dev Mac (for example `AIR_ALERT_TOPIC`)
and add `--ntfy-env AIR_ALERT_TOPIC`. launchd does not pass your shell's environment variables, so a launchd job needs an `EnvironmentVariables` entry in its plist (`AIR_ALERT_TOPIC` set to `<your-private-topic>`, a placeholder here; put the real one only in your own plist). Do not use the Air's own topic and never commit it. Nothing else is needed: no new account or key.
Without that, the dev Mac's own notification is the alert, and it only reaches you when you are at that Mac.
When the Air wakes, the watcher also sends a quiet "Mac was away" push (body: "The Mac was asleep or paused for about N min") through the existing notifications.

## When the app will not load: steps in order
1. On the dev Mac: `python3 tools/check_air_reachable.py http://<air-tailscale-name>:8765`. "reachable" means the Air is fine and the problem is your phone (check its Tailscale is on).
2. Unreachable: wake the Air (touch the keyboard). Check Tailscale says Connected; if not, click Connect.
3. Still unreachable but the Air is awake: in Terminal on the Air, `tail -50 ~/combowatch/watcher.log` (look for "heartbeat:" lines; a gap line says how long it slept).
4. Restart the watcher: run `launchctl kickstart -k gui/$(id -u)/com.combowatch.watcher` (or log out and back in). Only "Update the Mac now" in the app also restarts it, and that needs the app to load. Do not start a second copy.
5. After a restart, wait about a minute and reload the app. If it keeps failing, tell Claude what the log says (no keys or balances needed).
