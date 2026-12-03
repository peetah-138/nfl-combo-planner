# Follow-up nits from the #862 review

Display and limits only. No buy or sell decision changes.

- **Price cache cap:** the weekly run's shared price copy (`TICK_CACHE_ROWS`) now holds up to 180,000 rows instead of 400,000, so it uses well under half the memory. When it fills it still starts over, as before.
- **`usd_signed`:** a NaN or infinite amount now shows a dash instead of "$nan" or "$inf", and amounts have thousands separators ("+$1,234.50"). The sign rules are unchanged.
- **`_lh_knob`:** reads the tuner state once and reuses it. Same output.

Tests: `t_signed_dollars.py` (NaN, inf, -inf, a value over 1,000) and `t_exit_tuner_timeout.py` (cap range).
