#### Missed-pick guard follow-ups: collection names, held-combo recovery, louder failures (#914; stricter only)

Section: Fair prices and data / The daily panel (money paths). Nothing here adds a buy, an order or a quote accept; it only refuses
more, recovers a refusal that was a read failure, and says so more clearly. No new network calls beyond the existing market read.

**Why.** On 2026-12-04 Kalshi opened `KXMVECROSSCATEGORY-1MISS-R` ("a combo in which one leg may miss", 3 to 8 picks) with the same
games as the all-picks-must-hit collections. The collection answer does not carry `allowed_leg_misses` yet (the field shows on
collections from Dec 10), so the #910 field check could not tell it apart, and `find_collection` kept it as the first of the ties.
Its combo markets do carry the field (1), so every 3 to 8 pick buy was refused: safe, but an outage.

- **Collections are skipped by name too** (`collection_names_misses`, `collection_unsafe`): a ticker or series containing `MISS`
  (any case), or a title / description with the word miss ("may miss"), counts as allowing misses, on top of a non-zero or
  unreadable `allowed_leg_misses`. `find_collection`, `combo_rules` and `combo_probe` skip those and choose among the rest, with the
  old tie rule. Nothing safe left: no collection (the buy is refused). A collection with no miss signal and no field is still read as 0.
  A word such as "Missouri" is not a miss signal.
- **A held combo recovers from a read failure.** `combo_legs` now re-reads a combo flagged unknown (`UNKNOWN_MISSES`), even when its
  legs are cached, at most once a minute (`UNKNOWN_RECHECK`) and never while Kalshi has the account paused (`acct_cooldown_left`).
  A good read clears the flag and the combo goes back to its hold / take-profit / loss-cut entry; a bad or missing read leaves it
  flagged (still refused). There is no blind expiry: only a good read un-flags. The same one-read-a-minute window means a combo whose
  field is missing is no longer re-fetched on every account refresh (`UNKNOWN_READ`); it still counts as unknown.
- **Two different messages.** "Couldn't read whether Kalshi lets this combo miss a pick" (`UNKNOWN_WORDS`, `UNKNOWN_ERROR`) is
  separate from "Kalshi lets this combo miss a pick and still pay" (`MISSES_WORDS`). The refusal still carries `misses: True`;
  an unreadable one also carries `unknown: True` and is not pinned as a real miss.
- **A loud banner.** After 5 buys or price checks in a row refused because the field could not be read, one console line and one
  push (the watcher's `misses_alert`, through the existing push channel) go out, at most once an hour. A good read resets the count.
- **`check_combo` always withdraws its price request**, like `get_offer`: if the quote read raises, the request is withdrawn in a
  `finally`, and the normal end uses `withdraw_rfq` (one retry, then the combo is marked unsure).

**If a combo shows "Needs review" and you want out: sell it in the Kalshi app.** The planner will not price, value, buy or sell a
combo that allows misses (or whose field it cannot read), but the position is yours and Kalshi's own app can sell it at any time:
open the combo under Portfolio in the Kalshi app and use Sell. The Needs review text on the Mine card now says "You can still sell it
in the Kalshi app." For a combo that only could not be read, the planner re-checks it about once a minute and puts it back to
normal by itself as soon as Kalshi's answer reads; if the message stays for a long time, tell Claude (the banner above fires after
5 unreadable refusals in a row).

Tests: `t_leg_misses_followups.py` (the real shapes of the collections Kalshi served on 2026-12-04 with 1MISS-R first, in several
orders, for `find_collection`, `combo_rules` and `combo_probe`; mutation checks that the name skip is what makes them pass; held
combo: transient 429 then good read restores it, persistent unknown stays refused, bounded re-reads, no read during the pause;
the two messages; the banner once an hour; the watcher push; `check_combo` withdraws when a read raises). `t_leg_misses.py` resets
the re-read window before its "later 0 clears the flag" case.
