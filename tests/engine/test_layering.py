"""T027: layering and side-effect guards, as AST scans (constitution III; research R1).

* ``assignment_3.dispatch`` never imports ``assignment_3.engine``.
* ``engine/api.py`` imports only the standard library and ``assignment_3.model``.
* No module of ``dispatch`` or ``engine`` except ``engine/writers.py`` writes, moves or deletes
  files.

Each checker is also run on a small planted snippet, so a guard that stopped finding anything
would fail too.
"""

from __future__ import annotations

import ast
import sys
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parents[2] / "src" / "assignment_3"
DISPATCH = sorted((SRC / "dispatch").rglob("*.py"))
ENGINE = sorted((SRC / "engine").rglob("*.py"))
WRITERS = SRC / "engine" / "writers.py"

# Calls that change the file system, per module: os.replace(...), from os import replace, ...
MODULE_CALLS = {
    "os": {"replace", "rename", "renames", "remove", "unlink", "rmdir", "removedirs", "mkdir",
           "makedirs", "fdopen", "open", "write", "truncate"},
    "shutil": {"copy", "copy2", "copyfile", "copytree", "move", "rmtree"},
    "tempfile": {"mkstemp", "mkdtemp", "NamedTemporaryFile", "TemporaryFile"},
    "logging": {"FileHandler"},
}  # fmt: skip
OPEN_MODULES = {"io", "builtins"}  # io.open and builtins.open behave like open()
# Path methods that change the file system. ``.replace`` is told apart by its argument count:
# Path.replace(target) takes one argument, str.replace(old, new) at least two.
PATH_METHODS = {"write_text", "write_bytes", "mkdir", "touch", "unlink", "rmdir", "rename"}


def _parse(path: Path) -> ast.Module:
    return ast.parse(path.read_text(encoding="utf-8"), filename=str(path))


def imported_modules(tree: ast.AST, package: str) -> list[str]:
    """Every name imported in ``tree``, fully qualified.

    ``import a.b`` gives ``a.b`` and ``from a import b`` gives ``a.b``, so importing a submodule
    by name (``from assignment_3 import engine``) is seen. Relative imports are resolved against
    ``package``.
    """
    modules = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            modules.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                base = package.rsplit(".", node.level - 1)[0] if node.level > 1 else package
                source = f"{base}.{node.module}" if node.module else base
            else:
                source = node.module or ""
            modules.extend(f"{source}.{alias.name}" for alias in node.names)
    return modules


def _aliases(tree: ast.AST) -> tuple[dict[str, str], dict[str, str]]:
    """Local names of imported modules (``o`` -> ``os``) and functions (``rm`` -> ``os.remove``)."""
    modules: dict[str, str] = {}
    functions: dict[str, str] = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.asname:
                    modules[alias.asname] = alias.name
                else:
                    top = alias.name.split(".")[0]
                    modules[top] = top
        elif isinstance(node, ast.ImportFrom) and not node.level and node.module:
            for alias in node.names:
                functions[alias.asname or alias.name] = f"{node.module}.{alias.name}"
    return modules, functions


def _open_mode(node: ast.Call, mode_position: int) -> str:
    """The mode of an open call; "?" if it is not a literal."""
    for keyword in node.keywords:
        if keyword.arg == "mode":
            value = keyword.value
            return str(value.value) if isinstance(value, ast.Constant) else "?"
    if len(node.args) > mode_position:
        value = node.args[mode_position]
        return str(value.value) if isinstance(value, ast.Constant) else "?"
    return "r"


def _writes(mode: str) -> bool:
    return mode == "?" or any(flag in mode for flag in "wax+")


def _module_call(qualified: str, node: ast.Call) -> str | None:
    """The finding for a call to ``module.function`` (or plain ``open``), or None."""
    module, _, function = qualified.rpartition(".")
    if function in MODULE_CALLS.get(module, set()):
        return qualified
    if function == "open" and module in OPEN_MODULES | {""}:
        mode = _open_mode(node, 1)
        return f"{qualified}(mode={mode!r})" if _writes(mode) else None
    return None


def file_writes(tree: ast.AST) -> list[str]:
    """Each call in ``tree`` that may write, move or delete a file, as ``"line: call"``."""
    modules, functions = _aliases(tree)
    found = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        name = None
        if isinstance(func, ast.Name):
            name = _module_call(functions.get(func.id, func.id), node)
        elif isinstance(func, ast.Attribute):
            owner = func.value.id if isinstance(func.value, ast.Name) else None
            if owner in modules or owner in MODULE_CALLS.keys() | OPEN_MODULES:
                # a module: os.replace, io.open, tarfile.open, ...
                name = _module_call(f"{modules.get(owner, owner)}.{func.attr}", node)
            elif func.attr in PATH_METHODS:
                name = f".{func.attr}"
            elif func.attr == "replace" and len(node.args) == 1 and not node.keywords:
                name = ".replace (Path.replace)"
            elif func.attr == "open" and _writes(_open_mode(node, 0)):
                name = f".open(mode={_open_mode(node, 0)!r})"
        if name:
            found.append(f"{node.lineno}: {name}")
    return found


# --- the guards ----------------------------------------------------------------------------------


@pytest.mark.parametrize("path", DISPATCH, ids=lambda p: p.name)
def test_dispatch_never_imports_the_engine(path: Path) -> None:
    assert DISPATCH and ENGINE, "the scan found the source files"
    modules = imported_modules(_parse(path), "assignment_3.dispatch")
    assert [m for m in modules if m.split(".")[:2] == ["assignment_3", "engine"]] == []


def test_engine_api_imports_only_the_standard_library_and_the_model() -> None:
    modules = imported_modules(_parse(SRC / "engine" / "api.py"), "assignment_3.engine")
    allowed = set(sys.stdlib_module_names) | {"__future__"}
    bad = [
        m
        for m in modules
        if m.split(".")[0] not in allowed and m.split(".")[:2] != ["assignment_3", "model"]
    ]
    assert bad == []


@pytest.mark.parametrize("path", [p for p in DISPATCH + ENGINE if p != WRITERS], ids=str)
def test_only_writers_touches_the_file_system(path: Path) -> None:
    assert file_writes(_parse(path)) == []


def test_writers_is_where_the_files_are_written() -> None:
    calls = file_writes(_parse(WRITERS))
    assert any("os.replace" in call for call in calls)
    assert any("tempfile.mkstemp" in call for call in calls)


# --- the checkers catch planted violations ----------------------------------------------------


def test_import_checker_resolves_relative_imports() -> None:
    tree = ast.parse("from ..engine import api\nimport assignment_3.engine.car\nfrom . import base")
    assert imported_modules(tree, "assignment_3.dispatch") == [
        "assignment_3.engine.api",
        "assignment_3.engine.car",
        "assignment_3.dispatch.base",
    ]
    tree = ast.parse("from assignment_3 import engine\nfrom .. import engine as e")
    assert imported_modules(tree, "assignment_3.dispatch") == [
        "assignment_3.engine",
        "assignment_3.engine",
    ]


@pytest.mark.parametrize(
    "snippet",
    [
        "open(p, 'w')",
        "open(p, mode='ab')",
        "open(p, m)",
        "path.open('w', encoding='utf-8')",
        "path.write_text('x')",
        "path.write_bytes(b'')",
        "os.replace(a, b)",
        "os.remove(a)",
        "shutil.move(a, b)",
        "tempfile.mkstemp()",
        "folder.mkdir()",
        "import os as o\no.replace(a, b)",
        "from os import replace\nreplace(a, b)",
        "from os import remove as rm\nrm(a)",
        "import io\nio.open(p, 'w')",
        "temp.replace(target)",
        "import logging\nlogging.FileHandler(p)",
    ],
)
def test_write_checker_finds_writes(snippet: str) -> None:
    assert len(file_writes(ast.parse(snippet))) == 1


@pytest.mark.parametrize(
    "snippet",
    [
        "open(p)",
        "open(p, 'r', encoding='utf-8')",
        "path.open(encoding='utf-8')",
        "s.replace('a', 'b')",
        "import io\nio.open(p, 'r')",
        "import tarfile\ntarfile.open(name)",
    ],
)
def test_write_checker_ignores_reads(snippet: str) -> None:
    assert file_writes(ast.parse(snippet)) == []
