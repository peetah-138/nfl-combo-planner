# Probe scope through the hub: the quote poll, and a tighter path check (follow-up to #1050)

**Section:** Smart check / chooser evidence probe, Mac hub.

- **Quote poll.** #1050's path check dropped the probe's `GET /communications/quotes` poll, so a refusal on it ran under the hub's default
  `buy` scope again. The hub now honors the `probe` scope there (GET only).
- **Tighter check.** The probe scope is honored only for the probe's own requests: POST or GET on exactly `/communications/rfqs`, GET or
  DELETE on `/communications/rfqs/<id>` (no further segments), and GET `/communications/quotes`. The `PUT .../accept` (the one request under
  rfqs that really trades), `/portfolio/orders` and everything else run in the default scope exactly as before.
- **No other change.** No order, price, size or gate logic; a payload with no scope behaves as before.
- **Test:** `t_probe_scope_hub.py` (quotes GET honored, accept / orders / sub-paths / other methods / `..` ids not honored, four new mutants).
