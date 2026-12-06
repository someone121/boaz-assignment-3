"""Guard: no code may use the global ``random`` stream (FR-021, constitution Principle II).

All randomness comes from explicitly seeded ``random.Random`` instances. This scans every source
file with ``ast`` and fails on module-level random functions, e.g. ``random.random()``,
``random.seed()``, ``random.gauss()`` or ``from random import gauss``. ``random.Random(...)`` and
``from random import Random`` are allowed.
"""

import ast
from pathlib import Path

import pytest

ALLOWED_NAMES = {"Random"}


def find_global_random_uses(source: str, filename: str = "<string>") -> list[str]:
    """Return a description of every forbidden use of the ``random`` module in ``source``."""
    tree = ast.parse(source, filename=filename)
    module_aliases = {"random"}
    problems: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            module_aliases.update(
                alias.asname or alias.name for alias in node.names if alias.name == "random"
            )
        elif isinstance(node, ast.ImportFrom) and node.module == "random":
            for alias in node.names:
                if alias.name not in ALLOWED_NAMES:
                    problems.append(f"{filename}:{node.lineno}: from random import {alias.name}")
    for node in ast.walk(tree):
        if (
            isinstance(node, ast.Attribute)
            and isinstance(node.value, ast.Name)
            and node.value.id in module_aliases
            and node.attr not in ALLOWED_NAMES
        ):
            problems.append(f"{filename}:{node.lineno}: {node.value.id}.{node.attr}")
    return problems


def _source_files() -> list[Path]:
    root = Path(__file__).resolve().parents[3] / "src" / "assignment_3"
    return sorted(root.rglob("*.py"))


def test_source_tree_is_found() -> None:
    assert any(path.name == "floors.py" for path in _source_files())


def test_no_source_file_uses_the_global_random_stream() -> None:
    problems = [
        problem
        for path in _source_files()
        for problem in find_global_random_uses(path.read_text(encoding="utf-8"), str(path))
    ]
    assert problems == []


@pytest.mark.parametrize(
    "source",
    [
        "import random\nrandom.random()",
        "import random\nrandom.seed(1)",
        "import random\nx = random.gauss(0, 1)",
        "import random as r\nr.shuffle([])",
        "from random import gauss",
        "from random import Random, choice",
        "import random\nf = random.uniform",
    ],
)
def test_guard_detects_global_random(source: str) -> None:
    assert find_global_random_uses(source)


@pytest.mark.parametrize(
    "source",
    [
        "import random\nrng = random.Random(42)\nrng.random()",
        "from random import Random\nRandom(1).gauss(0, 1)",
        "rng.random()",
        "import numpy\nnumpy.random",
    ],
)
def test_guard_allows_seeded_instances(source: str) -> None:
    assert find_global_random_uses(source) == []
