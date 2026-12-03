"""Shared pytest fixtures: repository paths, the contract example config, and path helpers.

Paths for ``mutate``/``delete`` are JSON-pointer-like: ``""`` is the whole document,
otherwise ``"/building/elevators/0/id"`` (list items addressed by integer index).
"""

import copy
import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
EXAMPLE_CONFIG = REPO_ROOT / "contracts" / "example.config.json"


def _split(path: str) -> list[str]:
    if path == "":
        return []
    if not path.startswith("/"):
        raise ValueError(f"path must be '' or start with '/': {path!r}")
    return path[1:].split("/")


def _index(segment: str) -> int:
    index = int(segment)
    if index < 0:
        raise ValueError(f"negative list index not allowed: {segment!r}")
    return index


def _step(node: Any, segment: str) -> Any:
    if isinstance(node, list):
        return node[_index(segment)]
    if isinstance(node, dict):
        return node[segment]
    raise KeyError(segment)


def _parent_and_key(data: Any, path: str) -> tuple[Any, str]:
    segments = _split(path)
    if not segments:
        raise ValueError("path must address an item, not the whole document")
    node = data
    for segment in segments[:-1]:
        node = _step(node, segment)
    return node, segments[-1]


def _mutate(data: Any, path: str, value: Any) -> Any:
    """Return a deep copy of ``data`` with the value at ``path`` set (dict keys may be new)."""
    if path == "":
        return copy.deepcopy(value)
    result = copy.deepcopy(data)
    parent, key = _parent_and_key(result, path)
    if isinstance(parent, list):
        parent[_index(key)] = copy.deepcopy(value)  # IndexError if out of range
    elif isinstance(parent, dict):
        parent[key] = copy.deepcopy(value)
    else:
        raise KeyError(key)
    return result


def _delete(data: Any, path: str) -> Any:
    """Return a deep copy of ``data`` without the key or list item at ``path``."""
    result = copy.deepcopy(data)
    parent, key = _parent_and_key(result, path)
    if isinstance(parent, list):
        del parent[_index(key)]
    elif isinstance(parent, dict):
        del parent[key]
    else:
        raise KeyError(key)
    return result


@pytest.fixture
def repo_root() -> Path:
    """Absolute path of the repository root."""
    return REPO_ROOT


@pytest.fixture
def load_example_config() -> Callable[[], dict[str, Any]]:
    """Factory that returns a fresh copy of contracts/example.config.json on every call."""

    def load() -> dict[str, Any]:
        return json.loads(EXAMPLE_CONFIG.read_text(encoding="utf-8"))

    return load


@pytest.fixture
def example_config_dict(load_example_config: Callable[[], dict[str, Any]]) -> dict[str, Any]:
    """A fresh copy of the contract's example configuration for this test."""
    return load_example_config()


@pytest.fixture
def mutate() -> Callable[[Any, str, Any], Any]:
    """Helper: ``mutate(data, path, value)`` returns a modified deep copy."""
    return _mutate


@pytest.fixture
def delete() -> Callable[[Any, str], Any]:
    """Helper: ``delete(data, path)`` returns a deep copy without the addressed item."""
    return _delete
