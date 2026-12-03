# Release 160 final nits

Two tiny tidy-ups. No behaviour change; nothing here touches money, Pause, caps or rule 8.

- **Shared cooldown setup is safer.** When the watcher's engine copies share one Kalshi cooldown, a copy that has no
  cooldown state (an older engine) while another copy's live-loop bypass state was shared first could hit a missing-key
  error. It now skips quietly, the same as it already did for a missing attribute.
- **A stale comment is fixed.** The note in the account read said every answered read ends the cooldown. That is no longer
  true for the live loop's bypass reads; only a genuine good read outside a cooldown clears it.

A small test covers the first item: an engine copy without cooldown state no longer raises.
