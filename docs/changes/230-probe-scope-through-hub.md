# Probe refusal scope now survives the hub hop (no issue; safety fix)

**Section:** Smart check / chooser evidence probe, Mac hub.

- **Problem.** The chooser's evidence probe sets its refusal scope to `probe` only on the calling thread. When that device sends through
  the Mac hub, the hub ran the request on its own request thread, where the scope defaults to `buy`. A restriction-worded refusal on a
  probe's request could write a real buy hold (`combo_kalshi_block.json`), and a probe's successful request could clear a real buy/rfq
  restriction note early.
- **Fix.** `hub_kalshi` sends the caller's scope as an optional `scope` field. The hub handler (`hub_kalshi_send` in `combo_watcher.py`)
  runs the request under the `probe` scope when that is what arrived, and puts the scope back afterwards. `restriction_clear` does nothing for the
  `probe` scope (`note_refusal` already ignored it).
- **Unchanged.** Only `probe` is acted on by the hub, and only on `/communications/rfqs` paths (create, delete); real buy and sell requests, and a payload with no `scope` (an older phone), behave
  exactly as before. The `hub_up() and not has_kalshi_key()` guard in the probe stays. No order, price, size or gate changes.
- **Test:** new `t_probe_scope_hub.py` (payload, hub scope and restore, probe refusal on create and delete writes no hold, probe success
  keeps a buy note, buy refusals and clears as before, no-scope payload as before, six mutants).
