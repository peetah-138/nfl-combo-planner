#### Historical priors research and offline script (#484; research only)

**Section:** Research tools

`docs/research/historical-priors.md` lists the free historical sources per league, their terms and size, and how each would map
onto combo pricing. `tools/historical_priors.py` reads a history file read-only and writes per-league hit rate vs price,
fee-adjusted ROI and edge with confidence intervals, plus a shrunk starting estimate for thin leagues, as JSON. No live code
reads it, no network call, no key, no order. Test: `tests/suite/t_historical_priors.py` (synthetic history; also checks no live
file mentions the script and its fee rate equals the engine's).

ROADMAP: none
