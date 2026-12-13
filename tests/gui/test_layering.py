"""Layering rules for the GUI package (FR-004, constitution III)."""

from __future__ import annotations

import ast
import json
import subprocess
import sys
from pathlib import Path

import pytest

GUI_DIR = Path(__file__).resolve().parents[2] / "src" / "assignment_3" / "gui"
DISPLAY_FREE = {"session", "messages", "cars", "pace", "layout", "theme", "view_model", "cli"}
TK_MODULES = {"canvas_view", "panel", "dialogs", "app"}
ENTRY = {"__main__"}  # display-free too, but importing it runs the CLI
ALLOWED_ROOTS = {"engine", "dispatch", "model", "gui"}
MARKER = "LAYERING:"


def _modules() -> list[Path]:
    return sorted(p for p in GUI_DIR.glob("*.py") if p.stem != "__init__")


def _present() -> set[str]:
    return {p.stem for p in _modules()}


def _imports(path: Path) -> list[tuple[str, ast.AST]]:
    """Return (absolute module name, node) for every import in ``path``.

    Relative imports are resolved against ``assignment_3.gui``, and names imported
    from a package (``from assignment_3 import engine``) are expanded, so both
    are checked like absolute imports.
    """
    found: list[tuple[str, ast.AST]] = []
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            found.extend((alias.name, node) for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            if node.level == 0:
                base = node.module or ""
            else:
                package = ["assignment_3", "gui"][: max(0, 3 - node.level)]
                base = ".".join([*package, *([node.module] if node.module else [])])
            if base in {"assignment_3", "assignment_3.gui"} or not node.module:
                found.extend((f"{base}.{alias.name}", node) for alias in node.names)
            else:
                found.append((base, node))
    return found


def _is_tkinter(name: str) -> bool:
    return name.split(".")[0] in {"tkinter", "_tkinter"}


def test_no_subpackages() -> None:
    subdirs = [p.name for p in GUI_DIR.iterdir() if p.is_dir() and p.name != "__pycache__"]
    assert subdirs == [], f"layering checks only scan top-level modules: {subdirs}"


def test_every_module_is_classified() -> None:
    unknown = _present() - DISPLAY_FREE - TK_MODULES - ENTRY
    assert not unknown, f"add these modules to DISPLAY_FREE or TK_MODULES: {sorted(unknown)}"


@pytest.mark.xfail(
    strict=True,
    reason="gui modules arrive task by task; drop this marker when dialogs.py lands (US6)",
)
def test_all_planned_modules_exist() -> None:
    assert DISPLAY_FREE | TK_MODULES | ENTRY <= _present()


def test_display_free_modules_do_not_load_tkinter() -> None:
    names = sorted(DISPLAY_FREE & _present())
    code = (
        "import importlib, json, sys\n"
        "import assignment_3.gui\n"
        f"for name in {names!r}:\n"
        "    importlib.import_module('assignment_3.gui.' + name)\n"
        "loaded = sorted(k for k in sys.modules if k.split('.')[0] in ('tkinter', '_tkinter'))\n"
        f"print({MARKER!r} + json.dumps(loaded))\n"
    )
    result = subprocess.run(
        [sys.executable, "-c", code], check=False, capture_output=True, text=True, timeout=60
    )
    assert result.returncode == 0, result.stderr
    line = next(ln for ln in result.stdout.splitlines() if ln.startswith(MARKER))
    assert json.loads(line[len(MARKER) :]) == []


def test_gui_imports_only_package_roots() -> None:
    for path in [*_modules(), GUI_DIR / "__init__.py"]:
        for name, node in _imports(path):
            where = f"{path.name}:{getattr(node, 'lineno', '?')} imports {name}"
            parts = name.split(".")
            if parts[0] != "assignment_3" or len(parts) == 1:
                continue
            assert parts[1] in ALLOWED_ROOTS, where
            if parts[1] != "gui":
                assert len(parts) == 2, f"{where}: use the package root, not a submodule"


def test_only_tk_modules_import_tkinter() -> None:
    importers = {path.stem for path in _modules() if any(_is_tkinter(n) for n, _ in _imports(path))}
    assert importers <= TK_MODULES, sorted(importers - TK_MODULES)


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        ("from ..engine.runner import X\n", "assignment_3.engine.runner"),
        ("from .. import dispatch\n", "assignment_3.dispatch"),
        ("from assignment_3 import contracts\n", "assignment_3.contracts"),
        ("from . import theme\n", "assignment_3.gui.theme"),
        ("from .theme import Theme\n", "assignment_3.gui.theme"),
        ("import tkinter.ttk as ttk\n", "tkinter.ttk"),
    ],
)
def test_import_resolution(tmp_path: Path, source: str, expected: str) -> None:
    path = tmp_path / "mod.py"
    path.write_text(source, encoding="utf-8")
    assert [name for name, _ in _imports(path)] == [expected]
