# CHECK: group=static
# Static check: no Python 3.10+-only code anywhere in the repo's .py files (the dev Mac's python3 is 3.9, CI runs 3.10 and
# 3.12, prod runs 3.13, so 3.10+ code slips through CI and breaks on the Mac). The scanner is tools/py39_syntax_check.py:
# ast.parse(feature_version=(3, 9)) on every tracked .py file plus a few run-time-only 3.10+ patterns.
import importlib.util, os, tempfile

here = os.path.dirname(os.path.abspath(__file__))
repo = os.environ.get("REPO") or os.path.abspath(os.path.join(here, "..", ".."))
spec = importlib.util.spec_from_file_location("py39chk", os.path.join(repo, "tools", "py39_syntax_check.py"))
M = importlib.util.module_from_spec(spec); spec.loader.exec_module(M)
ok = lambda n, c, *why: print(("PASS " if c else "FAIL ") + n + ("" if c or not why else ": " + "; ".join(map(str, why))))

found = M.run()
ok("no 3.10+-only syntax or stdlib use in any tracked .py file", not found, *found[:10])

# the scanner itself catches each pattern (and leaves the 3.9-safe forms alone)
CASES = {
    "match statement": ("match x:\n    case 1:\n        pass\n", True),
    "zip strict": ("list(zip([1], [2], strict=True))\n", True),
    "runtime union annotation": ("def f(a: int | None): pass\n", True),
    "isinstance union": ("isinstance(1, int | str)\n", True),
    "pairwise": ("from itertools import pairwise\n", True),
    "union with future import": ("from __future__ import annotations\ndef f(a: int | None): pass\n", False),
    "local variable annotation": ("def f():\n    x: int | None = None\n", False),
    "plain 3.9 code": ("import typing\ndef f(a: typing.Optional[int]) -> int:\n    return a or 0\nx = 1 | 2\n", False),
}
for name, (code, bad) in CASES.items():
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code)
    try:
        hits = M.check_file(f.name)
    finally:
        os.unlink(f.name)
    ok("scanner " + ("flags " if bad else "allows ") + name, bool(hits) == bad, hits)
