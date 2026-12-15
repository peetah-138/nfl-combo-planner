# Set up your own Combo Planner in 6 steps (about 15 minutes)

Status: the first-run wizard for steps 3 to 5 is built (`friend_wizard.js`, tests in `t_friend_wizard.py`); the shared pool (what is sent is listed under Step 5) is built and your sharing choice controls it: while setup is unfinished, or if you switch sharing off, nothing is sent and nothing from the pool is used. Steps 1, 2 and 6 work today (the Combo Watcher app already installs the watcher and the Hub on a Mac) (see `docs/design/shared_intelligence.md`, build list PR A). Joining the shared pool needs no Terminal and no GitHub account: Pete sends one invite file, you paste it in Settings (steps in `docs/POOL_RUNBOOK.md`).

This is YOUR copy. It runs on YOUR computer, with YOUR Kalshi account and YOUR money. Nothing of anyone else's is shared with it: not their keys, not their balance, not their bets. The only thing the two of you share is anonymous "what worked" numbers, both ways, which you can switch off in one tap (Step 5).

You need: a Mac that can stay on and plugged in (leave the lid open), a Kalshi account with a little money in it, and about 15 minutes. No Terminal needed.

## The 6 steps

1. **Make a Kalshi API key.**
   - Open kalshi.com, sign in, go to Account, then API keys, then Create key.
   - Choose read and write. Kalshi shows the private key ONCE. Download the key file (it ends in .pem or .key) and copy the Key ID shown next to it.
   - Put the file somewhere you can find it, like Downloads. Do not email it or put it in a shared folder.
   - Tip: fund your Kalshi account with only what you are happy to lose. The planner can never spend more than your account holds, and Step 4 sets a much smaller limit anyway.

2. **Download and open Combo Watcher.**
   - Download `Combo-Watcher.zip` from the project page (the link Pete sends you), double-click it to unzip, and open **Combo Watcher**.
   - If your Mac says it cannot verify the app, right-click it, choose Open, then Open again. That is normal for apps outside the App Store.
   - It installs everything for you (no admin password, nothing outside your home folder) and starts it.

3. **Connect Kalshi.** The first screen asks for two things: the Key ID and the key file from Step 1. Choose the file, paste the ID, tap Connect. The app tests the key. A green "Kalshi connected" means it worked. The key stays on this Mac only (in a folder only you can read) and is never uploaded anywhere.

4. **Pick your safety limits (in plain English).** The app shows these, already filled in with SMALL numbers. Change any of them, or leave them.

   | Question the app asks | Starts at | What it means |
   |---|---|---|
   | How much money is this allowed to play with in total? | $50 | The planner treats this as its whole bankroll, even if your Kalshi account holds more. |
   | Most it may spend in one day | $5 | Stops buying for the day when reached. |
   | Stop for the day if it is down | $5 | A losing day stops buying until tomorrow. |
   | Slow down after this many losses in a row | 3 | It cuts its bet size, then pauses. |
   | Most bets open at once | 3 | Keeps your money spread thin. |

   Then the app shows one sentence and one tick box: "This runs by itself and buys and sells for me. I can lose all of the money I allow it. Nobody is promising I will make money." Tick it to continue. If you do not tick it, the app still installs but stays on Pause.

   **Full auto is ON** once you tick that box: it picks, buys and sells within your limits without asking you each time. Everything is inside the limits above.

5. **Share what works, both ways (ON, one tap to turn off).** The app explains in two lines: "Your planner and the other one swap anonymous what-worked numbers (counts of wins and losses per kind of bet, per league). Yours starts smarter, and theirs gets your results too." It shows exactly what leaves your computer and what never does (keys, balance, bets, stakes, who you are), with a button "Show me what would be sent". It is switched on to begin with (tap it off if you prefer; it stays off until you finish the setup). What is sent: counts per kind of bet and league (how many, how many won, summed returns, how many days), public market prices and public game scores, and a random install number. On a copy set up for you (the installer includes the small invite marker file `combo_friend_invite`, or the app is started with `CW_FRIEND_SETUP=1`), nothing is sent before you finish setup, or after you turn it off. A friend install made without that marker is treated like the owner's own copy until setup is started, so every friend install must ship with it. Later, Settings has a page "What I gave / What I got" so you can see it in numbers. Your first day starts from what the other planner has already learned, and your own results take over as they build up.
6. **Look at the Pause button.** On the main screen, top right, there is **Pause**. One tap stops all buying and selling at once. Tap it again to resume. Try it once now so you know where it is.

That is it. Open Combo Hub at the address the app shows (or from the Home Screen icon if you set up your iPhone). Check in on it daily for the first week.

## Your safety net (always on)

- **Pause** stops everything, one tap, anytime. The planner can never override it.
- **Master switch** (Settings, Money, Full auto) turns automatic buying off completely. Off means off.
- **Limits fail closed.** If the app cannot read your balance, your limits, or a price, it does not buy. It never retries a buy it is unsure about.
- **Your key is yours.** You can delete it any time at Kalshi (Account, API keys). That instantly cuts off the planner.
- Expect losses. Early results from the project's own data show the planner does not yet beat Kalshi's market price on average. Start small and treat the first month as learning.

## Updating

Open Combo Watcher and tap **Update**. It checks the version, installs only a complete download, and restarts. Your key, limits and history are not touched. If an update ever goes wrong, tap Update again (it repairs) or Remove, then Install again.

## Stopping or uninstalling

- **Stop for now:** tap Pause, or in Combo Watcher tap Stop.
- **Remove it:** open Combo Watcher and tap **Remove**. This stops it and removes the program. Your history stays in the `combowatch` folder in your home folder; drag that to the Trash if you want it gone too.
- **Also revoke the key** at kalshi.com, Account, API keys, Delete. Do this if you ever lose the Mac.

## If something looks wrong

- "Kalshi not connected": re-run Step 3 with a fresh key.
- Nothing is buying: that is often correct. It only buys when it likes a price, and Pause, the daily cap or the loss limit may be on. The main screen says in words what is blocking it.
- Anything about money you do not understand: tap Pause first, ask questions after.


The first-run wizard opens by itself only on a copy set up for a friend: start the app with CW_FRIEND_SETUP=1, or create an empty file named combo_friend_invite in the app folder. A normal fresh install is never shown it.
