"""Guard: the model package never writes files (FR-016, US4 scenario 4, T012).

Scans ``src/assignment_3/model/**/*.py`` with ``ast`` and fails on:

- ``open(...)`` with a writing mode (``w``, ``a``, ``x`` or ``+``) or a mode it cannot read;
- ``Path`` methods that write, delete or create (``write_text``, ``unlink``, ``mkdir``, ...);
- ``json.dump`` and the file-changing ``os`` functions, also when imported under an alias;
- importing ``shutil`` or ``tempfile`` at all (the model has no use for them).
"""

import ast
from pathlib import Path

import pytest

WRITE_METHODS = {
    "write_text",
    "write_bytes",
    "touch",
    "unlink",
    "mkdir",
    "rmdir",
    "rename",
    "symlink_to",
    "hardlink_to",
}
FORBIDDEN_FUNCTIONS = {
    "json": {"dump"},
    "os": {
        "replace",
        "rename",
        "renames",
        "remove",
        "unlink",
        "makedirs",
        "mkdir",
        "rmdir",
        "truncate",
        "write",
    },
}
FORBIDDEN_MODULES = {"shutil", "tempfile"}
MODULE_OPENERS = {"io", "codecs", "builtins", "gzip", "bz2", "lzma"}


def _imports(tree: ast.AST) -> tuple[dict[str, str], dict[str, tuple[str, str]], list[ast.AST]]:
    """Map module aliases and imported function names; collect forbidden module imports."""
    modules: dict[str, str] = {name: name for name in FORBIDDEN_FUNCTIONS}
    functions: dict[str, tuple[str, str]] = {}
    forbidden: list[ast.AST] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                root = alias.name.split(".")[0]
                modules[alias.asname or root] = root
                if root in FORBIDDEN_MODULES:
                    forbidden.append(node)
        elif isinstance(node, ast.ImportFrom) and node.module:
            root = node.module.split(".")[0]
            if root in FORBIDDEN_MODULES:
                forbidden.append(node)
            for alias in node.names:
                functions[alias.asname or alias.name] = (root, alias.name)
    return modules, functions, forbidden


def _open_mode(call: ast.Call) -> str | None:
    """Return the mode of an ``open`` call, ``"?"`` if it cannot be read, ``None`` if absent.

    ``open(file, mode)`` and ``io.open(file, mode)`` take the mode second; ``Path.open(mode)``
    takes it first.
    """
    if any(isinstance(arg, ast.Starred) for arg in call.args) or any(
        keyword.arg is None for keyword in call.keywords
    ):
        return "?"
    func = call.func
    is_path_method = isinstance(func, ast.Attribute) and not (
        isinstance(func.value, ast.Name) and func.value.id in MODULE_OPENERS
    )
    position = 0 if is_path_method else 1
    candidates = [keyword.value for keyword in call.keywords if keyword.arg == "mode"]
    if len(call.args) > position:
        candidates.append(call.args[position])
    if not candidates:
        return None
    mode = candidates[0]
    if isinstance(mode, ast.Constant) and isinstance(mode.value, str):
        return mode.value
    return "?"


def _resolve(func: ast.expr, modules: dict, functions: dict) -> tuple[str, str] | None:
    """Return (module, function) for ``mod.f`` or an imported ``f``, else ``None``."""
    if isinstance(func, ast.Attribute) and isinstance(func.value, ast.Name):
        module = modules.get(func.value.id)
        return None if module is None else (module, func.attr)
    if isinstance(func, ast.Name):
        return functions.get(func.id)
    return None


def find_file_writes(source: str, filename: str = "<string>") -> list[str]:
    """Return a description of every file-writing construct in ``source``."""
    tree = ast.parse(source, filename=filename)
    modules, functions, forbidden = _imports(tree)
    problems = [f"{filename}:{node.lineno}: imports a file-writing module" for node in forbidden]
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        where = f"{filename}:{node.lineno}"
        func = node.func
        name = func.attr if isinstance(func, ast.Attribute) else getattr(func, "id", None)
        if name == "open":
            mode = _open_mode(node)
            if mode is not None and (mode == "?" or set(mode) & set("wax+")):
                problems.append(f"{where}: open(..., {mode!r})")
        resolved = _resolve(func, modules, functions)
        if resolved is not None and resolved[1] in FORBIDDEN_FUNCTIONS.get(resolved[0], set()):
            problems.append(f"{where}: {resolved[0]}.{resolved[1]}()")
        elif isinstance(func, ast.Attribute) and func.attr in WRITE_METHODS:
            problems.append(f"{where}: .{func.attr}()")
    return problems


def _model_files() -> list[Path]:
    root = Path(__file__).resolve().parents[3] / "src" / "assignment_3" / "model"
    return sorted(root.rglob("*.py"))


def test_model_files_are_found() -> None:
    assert any(path.name == "jsonio.py" for path in _model_files())


def test_model_never_writes_files() -> None:
    problems = [
        problem
        for path in _model_files()
        for problem in find_file_writes(path.read_text(encoding="utf-8"), str(path))
    ]
    assert problems == []


@pytest.mark.parametrize(
    "source",
    [
        "open('f', 'w')",
        "open('f', mode='a')",
        "open('f', 'r+')",
        "open('f', 'xb')",
        "open('f', m)",
        "open(*args)",
        "open('f', **options)",
        "io.open('f', 'w')",
        "p.open('w')",
        "Path('f').open(mode='a')",
        "p.write_text('x')",
        "p.write_bytes(b'x')",
        "p.touch()",
        "p.unlink()",
        "p.mkdir()",
        "json.dump({}, f)",
        "from json import dump\ndump({}, f)",
        "os.replace('a', 'b')",
        "import os as o\no.remove('a')",
        "from os import replace\nreplace('a', 'b')",
        "from os import replace as r\nr('a', 'b')",
        "import shutil",
        "from shutil import copy",
        "import tempfile",
        "from tempfile import mkstemp",
    ],
)
def test_guard_detects_writes(source: str) -> None:
    assert find_file_writes(source)


@pytest.mark.parametrize(
    "source",
    [
        "open('f')",
        "open('f', 'rb')",
        "p.open()",
        "p.open('r', encoding='utf-8')",
        "Path('f').open(mode='r')",
        "p.read_bytes()",
        "json.dumps({})",
        "text.replace('a', 'b')",
        "import os\nos.path.join('a', 'b')",
    ],
)
def test_guard_allows_reads(source: str) -> None:
    assert find_file_writes(source) == []
