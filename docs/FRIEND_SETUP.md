# Set up your own Combo Planner in 6 steps (about 15 minutes in all)

Status: the installer window (Combo Watcher, Friend download) and the first-run wizard in Combo Hub (steps 3 to 5) are built (`watcher/setup_wizard.py`, `friend_wizard.js`, tests `t_friend_install.py` and `t_friend_wizard.py`); the shared pool (what is sent is listed under Step 5) is built and your sharing choice controls it: while setup is unfinished, or if you switch sharing off, nothing is sent and nothing from the pool is used (see `docs/design/shared_intelligence.md`, build list PR A). Joining the shared pool needs no Terminal and no GitHub account: Pete sends one invite file, you paste it in Settings (steps in `docs/POOL_RUNBOOK.md`).

This is YOUR copy. It runs on YOUR computer, with YOUR Kalshi account and YOUR money. Nothing of anyone else's is shared with it: not their keys, not their balance, not their bets. The only thing the two of you share is anonymous "what worked" numbers, both ways, which you can switch off in one tap (Step 5).

You need: a Mac that can stay on and plugged in (leave the lid open), a Kalshi account with a little money in it, and about 15 minutes (about 5 in the installer window, then about 3 in the first-run wizard, plus making the Kalshi key). No Terminal needed.

## The 6 steps

1. **Make a Kalshi API key.**
   - Open kalshi.com, sign in, go to Account, then API keys, then Create key.
   - Choose read and write. Kalshi shows the private key ONCE. Download the key file (it ends in .pem or .key) and copy the Key ID shown next to it.
   - Put the file somewhere you can find it, like Downloads. Do not email it or put it in a shared folder.
   - Tip: fund your Kalshi account with only what you are happy to lose. The planner can never spend more than your account holds, and Step 4 sets a much smaller limit anyway.

2. **Download and open Combo Watcher.**
   - Pete sends you a file called **`Combo-Watcher-Friend.zip`** (not `Combo-Watcher.zip`: that one is Pete's own and does not open the friend setup). There is no page to browse for it; use the file or link he sends. Double-click it to unzip, drag **Combo Watcher** into Applications (or leave it in Downloads), and open it.
   - **The first time, your Mac will refuse to open it.** The app is not from the App Store, so macOS shows a message like "Combo Watcher" Not Opened: Apple could not verify "Combo Watcher" is free of malware that may harm your Mac or compromise your privacy. Click **Done** (not Move to Trash). Then open **System Settings**, go to **Privacy & Security**, scroll down to the **Security** section, find the line saying "Combo Watcher" was blocked to protect your Mac, and click **Open Anyway**. Enter your Mac password or use Touch ID, then click **Open Anyway** again in the next box. You only do this once. (On older versions of macOS, right-click the app, choose Open, then Open again.)
   - The installer window opens in your browser. You will see three screens:
     1. **Welcome** (what you need). Click **Get started**.
     2. **Kalshi key.** Click **Open Kalshi** if you still need to make the key. Paste the Key ID (there is a Paste button), then click **Choose file...** and pick the key file from Step 1. If you would rather paste the key text, click **Paste instead** after copying the whole key (from BEGIN to END). Click **Continue**. There is no Skip on this screen; the app cannot run without a key.
     3. **Setting up.** A short list ticks off (Python, download, key, start, Kalshi check). It takes a minute or two. Then it says **Your planner is installed**: click **Open** on the Combo Hub card, then **Done**. (The last screen has an **Open Combo Hub** button too.)
   - On the friend download there is no Tailscale step and no iPhone "pairing code" step. Those (with their Skip for now button) belong to Pete's own copy. You do not need Tailscale or an iPhone.
   - It installs everything for you (no admin password, nothing outside your home folder) and starts it. If macOS asks whether python3.12 may accept incoming connections, click Allow.

3. **Connect Kalshi (in Combo Hub).** Combo Hub opens and its first-run wizard starts by itself ("Let's get you set up", about 3 minutes). Because you already gave the installer your key, the Kalshi screen shows **I already connected a key. Continue**: tap it. (If you want to change the key, you can enter it here instead: choose the key file with the file picker, or paste the whole key, paste the Key ID, and tap Check and connect. The app tests the key; a green "Kalshi connected" means it worked.) The key stays on this Mac only (in a folder only you can read) and is never uploaded anywhere. For safety the key can only be entered on the Mac that runs the app, not from a phone.

4. **Pick your safety limits (in plain English).** The app shows these, already filled in with SMALL numbers. Change any of them, or leave them.

   | Question the app asks | Starts at | What it means |
   |---|---|---|
   | How much money is this allowed to play with in total? | $50 | The planner treats this as its whole bankroll, even if your Kalshi account holds more. $50 is also the lowest it accepts (it goes up to $1,000). |
   | Most it may spend in one day | $5 | Stops buying for the day when reached. |
   | Stop for the day if it is down | $5 | A losing day stops buying until tomorrow. |
   | Slow down after this many losses in a row | 3 | It cuts its bet size, then pauses. |
   | Most bets open at once | 3 | Keeps your money spread thin. |

   Then the app shows one sentence and one tick box: "This runs by itself and buys and sells for me. I can lose all of the money I allow it. Nobody is promising I will make money." Tick it to continue. If you do not tick it, the app still installs but stays on Pause.

   **Full auto is ON** once you tick that box: it picks, buys and sells within your limits without asking you each time. Everything is inside the limits above.

5. **Share what works, both ways (ON, one tap to turn off).** The app explains in two lines: "Your planner and the other one swap anonymous what-worked numbers (counts of wins and losses per kind of bet, per league). Yours starts smarter, and theirs gets your results too." It shows exactly what leaves your computer and what never does (keys, balance, bets, stakes, who you are), with a button "Show me what would be sent". It is switched on to begin with (tap it off if you prefer; it stays off until you finish the setup). What is sent: counts per kind of bet and league (how many, how many won, summed returns, how many days), public market prices and public game scores, and a random install number. The friend download marks your copy as a friend copy (it leaves a small empty file named `combo_friend_invite` in your `combowatch` folder), and on a friend copy nothing is sent before you finish setup, or after you turn it off. Pete's own copy is never marked this way. Later, Settings has a page "What I gave / What I got" so you can see it in numbers. Your first day starts from what the other planner has already learned, and your own results take over as they build up.
6. **Look at the Pause button.** On the main screen, top right, there is **Pause**. One tap stops all buying and selling at once. Tap it again to resume. Try it once now so you know where it is.

That is it. Combo Hub lives at http://localhost:8765/ on your Mac (the installer also leaves a **Combo Hub** icon on your Desktop). Check in on it daily for the first week.

## Your safety net (always on)

- **Pause** stops everything, one tap, anytime. The planner can never override it.
- **Master switch** (Settings, Money, Full auto) turns automatic buying off completely. Off means off.
- **Limits fail closed.** If the app cannot read your balance, your limits, or a price, it does not buy. It never retries a buy it is unsure about.
- **Your key is yours.** You can delete it any time at Kalshi (Account, API keys). That instantly cuts off the planner.
- Expect losses. Early results from the project's own data show the planner does not yet beat Kalshi's market price on average. Start small and treat the first month as learning.

## Updating

Updates are automatic. The planner checks the app's release channel (the project's main release on GitHub) about every 10 minutes, installs only a complete, checked download, and restarts itself. You do not tap anything and nobody has to approve it for you. Your key, limits and history are not touched. That also means the planner can change between your check-ins. If an update ever goes wrong, open Combo Watcher and tap **Update now** (it repairs), or Remove, then install again.

## Stopping or uninstalling

- **Stop for now:** tap Pause, or in Combo Watcher tap Stop.
- **Remove it:** open Combo Watcher and tap **Remove**. This stops it and removes the program. Your history stays in the `combowatch` folder in your home folder; drag that to the Trash if you want it gone too.
- **Also revoke the key** at kalshi.com, Account, API keys, Delete. Do this if you ever lose the Mac.

## If something looks wrong

- "Kalshi not connected": open Combo Watcher, tap **Replace Kalshi key**, and use a fresh key (or re-enter it in Combo Hub, Step 3).
- Nothing is buying: that is often correct. It only buys when it likes a price, and Pause, the daily cap or the loss limit may be on. The main screen says in words what is blocking it.
- **"Something went wrong"** (on a screen or after tapping a button): nothing has been bought or changed by that message. Wait a minute and try the same tap once more. If it keeps happening, reload Combo Hub; if it still happens, tell Pete the words on the screen.
- Anything about money you do not understand: tap Pause first, ask questions after.
