#!/usr/bin/env python3
"""Static guard: no Python 3.10+-only code in any .py file in the repo.

Why: the dev Mac's python3 is 3.9, CI runs 3.10 and 3.12, prod runs 3.13. Code that only works on 3.10+ has slipped
through before because CI never runs 3.9. This parses every tracked .py file with ast.parse(feature_version=(3, 9)) and
also flags the common 3.10+ things that parse fine but fail at run time on 3.9:
  - match statements, parenthesized context managers, except* (the parser rejects these under feature_version (3, 9);
    except* is also caught by node type)
  - `X | Y` unions evaluated at run time: in an annotation that Python evaluates (function arguments and returns,
    module and class level variable annotations) when the file has no `from __future__ import annotations`, and in
    isinstance()/issubclass() second arguments
  - zip(..., strict=...), itertools.pairwise, aiter()/anext(), dataclass(slots=..., kw_only=...), int.bit_count()
    is not checked (needs types); bisect/dataclass keyword changes are limited to the dataclass ones above.

Usage: python3 tools/py39_syntax_check.py [paths...]   (default: every .py file git tracks, else every .py under the repo)
Exit code 0 = clean, 1 = findings. Line format: path:line: message.
A line that is deliberately 3.10+ (inside a version-guarded branch) can be allowlisted below with a reason.
"""
import ast
import os
import subprocess
import sys

REPO = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

# "relative/path.py:LINE" -> why it is allowed. Keep this empty unless a hit is truly guarded for old Pythons.
ALLOW = {}


def _py_files(paths):
    if paths:
        out = []
        for p in paths:
            if os.path.isdir(p):
                for root, dirs, files in os.walk(p):
                    dirs[:] = [d for d in dirs if d not in (".git", "node_modules", "__pycache__")]
                    out += [os.path.join(root, f) for f in files if f.endswith(".py")]
            else:
                out.append(p)
        return sorted(out)
    try:
        r = subprocess.run(["git", "ls-files", "*.py"], cwd=REPO, capture_output=True, text=True, timeout=30)
        if r.returncode == 0 and r.stdout.strip():
            return sorted(os.path.join(REPO, f) for f in r.stdout.splitlines() if os.path.exists(os.path.join(REPO, f)))
    except Exception:
        pass
    return _py_files([REPO])


def _has_future_annotations(tree):
    for n in tree.body:
        if isinstance(n, ast.ImportFrom) and n.module == "__future__" and any(a.name == "annotations" for a in n.names):
            return True
    return False


def _has_bitor(node):
    return any(isinstance(n, ast.BinOp) and isinstance(n.op, ast.BitOr) for n in ast.walk(node))


def _name(node):
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return node.attr
    return None


class _Scan(ast.NodeVisitor):
    def __init__(self, lazy_annotations):
        self.lazy = lazy_annotations
        self.depth = 0                      # >0 inside a function body (local variable annotations are never evaluated)
        self.hits = []

    def hit(self, node, msg):
        self.hits.append((getattr(node, "lineno", 0), msg))

    def _annotation(self, ann, what):
        if ann is not None and not self.lazy and _has_bitor(ann):
            self.hit(ann, f"`X | Y` in {what} annotation is evaluated at run time (3.10+); use Optional/Union or add "
                          "`from __future__ import annotations`")

    def visit_FunctionDef(self, node):
        a = node.args
        for arg in a.posonlyargs + a.args + a.kwonlyargs + [a.vararg, a.kwarg]:
            if arg is not None:
                self._annotation(arg.annotation, "function argument")
        self._annotation(node.returns, "function return")
        for d in node.decorator_list + a.defaults + [x for x in a.kw_defaults if x is not None]:
            self.visit(d)
        self.depth += 1
        for s in node.body:
            self.visit(s)
        self.depth -= 1

    visit_AsyncFunctionDef = visit_FunctionDef

    def visit_AnnAssign(self, node):
        if self.depth == 0:
            self._annotation(node.annotation, "variable")
        if node.value is not None:
            self.visit(node.value)

    def visit_Call(self, node):
        n = _name(node.func)
        kws = {k.arg for k in node.keywords}
        if n == "zip" and "strict" in kws:
            self.hit(node, "zip(strict=...) is 3.10+")
        if n in ("aiter", "anext") and isinstance(node.func, ast.Name):
            self.hit(node, f"{n}() is 3.10+")
        if n == "dataclass" and kws & {"slots", "kw_only", "match_args"}:
            self.hit(node, "dataclass(slots=/kw_only=/match_args=) is 3.10+")
        if n in ("isinstance", "issubclass") and len(node.args) == 2 and _has_bitor(node.args[1]):
            self.hit(node, f"{n}(x, A | B) is 3.10+")
        self.generic_visit(node)

    def visit_Attribute(self, node):
        if node.attr == "pairwise" and _name(node.value) == "itertools":
            self.hit(node, "itertools.pairwise is 3.10+")
        self.generic_visit(node)

    def visit_ImportFrom(self, node):
        if node.module == "itertools" and any(a.name == "pairwise" for a in node.names):
            self.hit(node, "itertools.pairwise is 3.10+")
        if node.module == "typing" and any(a.name in ("TypeAlias", "ParamSpec", "Concatenate", "TypeGuard") for a in node.names):
            self.hit(node, "typing.TypeAlias/ParamSpec/Concatenate/TypeGuard are 3.10+")

    def visit_TryStar(self, node):         # except* (3.11); ast.TryStar only exists on 3.11+, harmless elsewhere
        self.hit(node, "except* is 3.11+")
        self.generic_visit(node)


def check_file(path):
    """Return a list of (line, message) for one file."""
    try:
        with open(path, "rb") as f:
            src = f.read()
        tree = ast.parse(src, filename=path, feature_version=(3, 9))
    except SyntaxError as e:
        return [(e.lineno or 0, f"not valid Python 3.9 syntax: {e.msg}")]
    except (OSError, ValueError) as e:
        return [(0, f"could not read: {e}")]
    sc = _Scan(_has_future_annotations(tree))
    sc.visit(tree)
    return sc.hits


def run(paths=None):
    """Return a list of 'path:line: message' findings (allowlist applied)."""
    out = []
    for p in _py_files(paths):
        rel = os.path.relpath(p, REPO)
        for line, msg in check_file(p):
            if f"{rel}:{line}" not in ALLOW:
                out.append(f"{rel}:{line}: {msg}")
    return out


if __name__ == "__main__":
    found = run(sys.argv[1:])
    for f in found:
        print(f)
    n = len(_py_files(sys.argv[1:]))
    print(f"py39 guard: {n} files, {len(found)} problem(s)")
    sys.exit(1 if found else 0)
