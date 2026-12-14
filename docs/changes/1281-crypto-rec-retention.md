# Crypto recorder keeps 45 days (issue #1281)

**Section:** Crypto minute recorder (#1267). Recorder-only; no money-path change.

- `CRYP["keep_days"]` 14 -> 45. With 14 days the report's 30% test slice was about 4.2 days, under `MIN_TEST_DAYS` (5), so `tools/crypto_rec_report.py` could only ever say COLLECTING. At 45 days the slice is about 13 days. This matches the SOL/XRP recorder (#1279).
- Row caps sized for 45 days: `max_rows` (`cryp_tob`) 400,000 -> 4,000,000 and `spot_max_rows` 150,000 -> 500,000. A live count inside the 3% band found about 28 BTC and 17 ETH strikes a read (1 each for the 15-minute series), at about 1,920 hourly-ladder reads a day (60 s, 20 s near a close) and about 2,600 15-minute reads, so about 90k `cryp_tob` rows a day (about 4M over 45 days) and about 9k spot rows a day. The old 400k cap held only about 4.4 days, so the cap, not the 14 days, was the real limit; it would have capped the 45 days too. Disk cost is the trade: roughly 0.7 GB at the cap (about 170 bytes a row with its two indexes), against 70 MB before. #1277 had lowered the cap from 1.5M for disk; the history file is the only thing that grows, and nothing reads it but the report.
- The "Retention: 14 days and row caps (1.5M market rows, 150k spot rows)" line in the #1267 section of `CLAUDE.md` is superseded by this file; the release owner folds it in.
- Tests (`t_crypto_rec.py`): retention constants, pruning past 45 days, the cap holds 45 days at the measured rate, and the 30% slice at 45 days reaches `MIN_TEST_DAYS`.
