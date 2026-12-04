#### Python 3.9 guard, #824 follow-up tests, dead CSS (chore; no money-path behaviour change)

Section: Testing (the check list). Nothing here changes a buy, sale, size, gate or setting.

- **Python 3.9 guard.** The dev Mac's `python3` is 3.9, CI runs 3.10 and 3.12, prod runs 3.13, so 3.10+-only code could pass CI and
  break on the Mac. `tools/py39_syntax_check.py` parses every tracked `.py` file with `ast.parse(feature_version=(3, 9))` and also flags
  3.10+ things that parse but fail at run time: `X | Y` in an annotation Python evaluates (function arguments and returns, module and
  class variables; not with `from __future__ import annotations`, not local variables), `isinstance(x, A | B)`, `zip(strict=)`,
  `itertools.pairwise`, `aiter`/`anext`, `dataclass(slots=/kw_only=)`, `except*`, and a few `typing` names. Fast (about a second for
  all files). It runs in the static group as `tests/suite/st_py39.py` (which also checks the scanner catches each pattern and allows the
  3.9-safe forms), so the existing `static` CI job runs it. Allowlist: `ALLOW` in the tool (empty; the current tree has no hits).
  Run by hand: `python3 tools/py39_syntax_check.py`.
- **#824 follow-ups (test only).** (1) `t_sellbar.py` 6d: a sale-bar read that fails once then works is not damage (read twice);
  two failed reads fail closed. (2) `t_loop_heartbeat.py`: a heartbeat whose log call raised is logged again on the next call, then
  rate limited again. (4) `t_res_build_yield_797.py` counts the `res_yield(lambda: ACT.waiting)` calls from the parsed code, not by
  string. Item (3) (soften `docs/changes/823-824-log-and-nits.md`) is moot: that file was already folded into CLAUDE.md.
  #777 and #767 are merged PRs, not open work, so nothing was done for them.
- **Dead CSS.** `watcher/spa/motion9.css`: removed `.tdc.prs` and `.tdsw button.prs` (press scale .95 and its reduced-motion reset).
  `motion.css` `.prs{transform:scale(.965)!important;...}` always won over them (and `.prs{transform:none!important}` in reduced
  motion), so there is no visual difference; the real `:active` rules stay.
