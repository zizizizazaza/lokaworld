"""No function may read a name before its own local import binds it.

A function-local `from X import N` makes N local for the WHOLE function body,
so every read of N earlier in that function raises

    cannot access local variable 'N' where it is not associated with a value

even when N is imported at module scope. Nothing catches it ahead of time:
py_compile passes, the module imports fine, and the failure only appears when
that code path runs.

Shipped: `ReportAgent.__init__` had a redundant `from ..config import Config`
near its end, left over from when the module had no top-level import. Adding a
`Config.DEFAULT_SCENARIO_MODE` read earlier in the same function turned every
report generation into an immediate failure — a whole run wasted before the
first chapter. The module-level import at line 21 was there the entire time;
the local one only served to shadow it.

The scan below is the actual protection. An earlier throwaway version of it
reported thirteen hits, ten of them parameters that a local import merely
rebinds (`complete_fn=None` → `from .llm_adapter import complete as
complete_fn`) and three from pairing one block's import line with another
block's use because ast.walk does not follow source order. Both are handled
here, so a real hit means a real bug.
"""

import ast
import io
from pathlib import Path

import pytest

_APP = Path(__file__).resolve().parents[1] / "app"


def _own_body_nodes(fn):
    """Nodes belonging to `fn` itself, not to a function nested inside it."""
    nested = [n for n in ast.walk(fn)
              if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef,
                                ast.Lambda)) and n is not fn]

    def inside_nested(node):
        return any(n.lineno <= node.lineno <= (n.end_lineno or n.lineno)
                   for n in nested)

    for node in ast.walk(fn):
        if node is fn or not hasattr(node, "lineno"):
            continue
        if not inside_nested(node):
            yield node


def _shadowed_reads(fn):
    """(name, read_line, bind_line) for reads before the name is bound."""
    params = {a.arg for a in
              (fn.args.posonlyargs + fn.args.args + fn.args.kwonlyargs)}
    for a in (fn.args.vararg, fn.args.kwarg):
        if a:
            params.add(a.arg)

    imported, bound = {}, {}
    for node in _own_body_nodes(fn):
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            for alias in node.names:
                name = (alias.asname or alias.name).split(".")[0]
                imported[name] = min(imported.get(name, node.lineno), node.lineno)
                bound[name] = min(bound.get(name, node.lineno), node.lineno)
        elif isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store):
            bound[node.id] = min(bound.get(node.id, node.lineno), node.lineno)

    out = []
    for node in _own_body_nodes(fn):
        if not isinstance(node, ast.Name) or not isinstance(node.ctx, ast.Load):
            continue
        n = node.id
        # A parameter already holds a value; a local import only rebinds it.
        if n in params or n not in imported:
            continue
        if node.lineno < bound.get(n, 0):
            out.append((n, node.lineno, bound[n]))
    return out


def _scan(path):
    try:
        tree = ast.parse(io.open(path, encoding="utf-8").read())
    except SyntaxError:  # pragma: no cover
        return []
    hits = []
    for fn in ast.walk(tree):
        if isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
            for name, read, bind in _shadowed_reads(fn):
                hits.append((fn.name, name, read, bind))
    return hits


_FILES = sorted(_APP.rglob("*.py"))


@pytest.mark.parametrize("path", _FILES, ids=lambda p: p.name)
def test_no_read_before_local_import(path):
    hits = _scan(path)
    assert not hits, "\n".join(
        f"{path.name}: {fn}() reads `{name}` at line {read}, but a local "
        f"import binds it at line {bind} — UnboundLocalError at runtime"
        for fn, name, read, bind in hits)


class TestTheScannerItself:
    """A checker that cannot fail is worse than none."""

    def _hits(self, src, tmp_path):
        p = tmp_path / "m.py"
        p.write_text(src, encoding="utf-8")
        return _scan(p)

    def test_it_catches_the_shipped_shape(self, tmp_path):
        src = ("from a import Config\n"
               "def f():\n"
               "    x = Config.A\n"
               "    from a import Config\n"
               "    return x, Config.B\n")
        hits = self._hits(src, tmp_path)
        assert len(hits) == 1 and hits[0][1] == "Config"

    def test_import_before_use_is_fine(self, tmp_path):
        src = ("def f():\n"
               "    from a import Config\n"
               "    return Config.A\n")
        assert self._hits(src, tmp_path) == []

    def test_a_parameter_rebound_by_import_is_fine(self, tmp_path):
        # The ten false positives the throwaway version produced.
        src = ("def f(complete_fn=None):\n"
               "    if complete_fn is None:\n"
               "        from a import complete as complete_fn\n"
               "    return complete_fn\n")
        assert self._hits(src, tmp_path) == []

    def test_two_blocks_each_importing_first_is_fine(self, tmp_path):
        # The three false positives from ast.walk not following source order.
        src = ("def f():\n"
               "    from a import x\n"
               "    y = x()\n"
               "    from a import x\n"
               "    return x(), y\n")
        assert self._hits(src, tmp_path) == []

    def test_a_nested_function_import_does_not_taint_the_outer(self, tmp_path):
        src = ("from a import Config\n"
               "def f():\n"
               "    v = Config.A\n"
               "    def g():\n"
               "        from a import Config\n"
               "        return Config.B\n"
               "    return v, g\n")
        assert self._hits(src, tmp_path) == []

    def test_assignment_before_use_is_fine(self, tmp_path):
        src = ("def f():\n"
               "    x = 1\n"
               "    y = x\n"
               "    from a import x\n"
               "    return y, x\n")
        assert self._hits(src, tmp_path) == []

    def test_it_scans_a_real_number_of_files(self):
        # A glob that silently matches nothing would make every test above vacuous.
        assert len(_FILES) > 30
