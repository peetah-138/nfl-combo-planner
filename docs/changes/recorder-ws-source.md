# Recorder websocket source (optional, default OFF)

- Pete asked for data points every second. Research result: Kalshi's websocket requires API-key headers on the handshake, even for public market-data channels (docs.kalshi.com/websockets/websocket-connection). Auth is required, so the recorder does NOT connect to it and holds no key.
- Shipped OFF (`live_recorder_ws`, default false) with the whole stack behind the `LR["fetch"]` / `lr_poll` seam, proven against a fake feed: snapshot and delta books, best bid / ask, malformed and oversize frames, sequence gaps, idle feed, reconnect with 5 s doubling back-off (max 300 s), a 20-commands-a-minute budget, bounded memory (200 markets, 60 levels a side), fallback to the unchanged REST poll and its 30-a-minute budget, kill switch, the Pi.
- Rows still pass through the sampler (change-only plus 10 s heartbeat), so the 400 MB cap and 30-day retention are unchanged. New row source label: `ws` (REST rows stay `book`).
- Status line: `live_recorder_view()["ws"]` (`off` / `needs_key` / `fallback` / `live`), and "Book source: ..." in the line only when the switch is on.
- No new dependency, no order path, no key, no money lock; not on any sell path (no Opus review needed). Test: `tests/suite/t_live_recorder_ws.py`.
- Measured report: none yet, because nothing can connect without a key. The REST path is unchanged (about 30 calls a minute at most).
