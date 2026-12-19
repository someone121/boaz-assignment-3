"""T028: the public names of ``assignment_3.engine`` and ``assignment_3.dispatch``.

``__all__`` must equal, in both directions, the names the contracts define: every top-level
``class``/``def`` in the python blocks of ``engine-api.md`` (before its fake-engine example) and
``dispatch-api.md``, plus the plan's two extra engine names, ``read_requests`` and ``main``.
Every public class, method and function has a docstring and full type hints (constitution,
Technical Constraints).
"""

from __future__ import annotations

import dataclasses
import inspect
import re
from pathlib import Path
from types import ModuleType

import pytest

import assignment_3.dispatch as dispatch
import assignment_3.engine as engine

CONTRACTS = Path(__file__).resolve().parents[2] / "specs" / "003-simulation-engine" / "contracts"
PLAN_EXTRA = {"read_requests", "main"}  # plan.md, "assignment_3.engine"
FAKE_ENGINE_SECTION = "## Building against a fake engine"
DEFINITION = re.compile(r"^(?:class|def|async def)\s+([A-Za-z_]\w*)", re.MULTILINE)
CODE_BLOCK = re.compile(r"^```(?:python|py)[ \t]*\n(.*?)^```", re.MULTILINE | re.DOTALL)


def contract_names(path: Path, stop_at: str | None = None) -> set[str]:
    """The top-level classes and functions defined in the python blocks of a contract file."""
    text = path.read_text(encoding="utf-8")
    if stop_at is not None:
        text = text.split(stop_at, 1)[0]
    return {name for block in CODE_BLOCK.findall(text) for name in DEFINITION.findall(block)}


EXPECTED = {
    "engine": contract_names(CONTRACTS / "engine-api.md", FAKE_ENGINE_SECTION) | PLAN_EXTRA,
    "dispatch": contract_names(CONTRACTS / "dispatch-api.md"),
}
MODULES = {"engine": engine, "dispatch": dispatch}


@pytest.mark.parametrize("package", ["engine", "dispatch"])
def test_all_equals_the_contract_names(package: str) -> None:
    exported = set(MODULES[package].__all__)
    expected = EXPECTED[package]
    assert exported - expected == set(), "exported but not in the contract"
    assert expected - exported == set(), "in the contract but not exported"
    assert len(MODULES[package].__all__) == len(exported), "no duplicates in __all__"


def test_the_contract_scan_finds_the_known_names() -> None:
    # Guards the scan itself: a broken regex would make both sides empty and pass.
    assert {"Snapshot", "EngineApi", "SimulationEngine", "load_engine"} <= EXPECTED["engine"]
    assert "FakeEngine" not in EXPECTED["engine"]
    assert {"Dispatcher", "FcfsDispatcher", "create_dispatcher"} <= EXPECTED["dispatch"]


def _missing_hints(function: object) -> list[str]:
    signature = inspect.signature(function)  # type: ignore[arg-type]
    missing = [
        name
        for name, parameter in signature.parameters.items()
        if name not in ("self", "cls") and parameter.annotation is inspect.Parameter.empty
    ]
    if signature.return_annotation is inspect.Signature.empty:
        missing.append("return")
    return missing


def _own_doc(obj: object) -> str:
    """The docstring written on ``obj`` itself, never one inherited or generated.

    A class's ``__doc__`` is read from its own ``__dict__`` (subclasses do not inherit it there);
    a dataclass without a docstring gets ``Name(field, ...)`` generated, which does not count.
    """
    if inspect.isclass(obj):
        doc = vars(obj).get("__doc__") or ""
        if doc.startswith(f"{obj.__name__}("):
            return ""
        return doc.strip()
    return (getattr(obj, "__doc__", None) or "").strip()


def _public_members(module: ModuleType) -> list[tuple[str, object, bool]]:
    """``(name, object, needs a docstring)`` for each public function, class and method.

    ``__init__`` written in the class is checked for type hints only; its docstring may live on
    the class (Google style).
    """
    members: list[tuple[str, object, bool]] = []
    for name in module.__all__:
        obj = getattr(module, name)
        members.append((name, obj, True))
        if inspect.isclass(obj):
            for attr, value in vars(obj).items():
                if attr.startswith("_") and attr != "__init__":
                    continue
                if isinstance(value, (staticmethod, classmethod)):
                    value = value.__func__
                if isinstance(value, property):
                    value = value.fget
                if inspect.isfunction(value) and value.__qualname__.startswith(obj.__qualname__):
                    members.append((f"{name}.{attr}", value, attr != "__init__"))
    return members


@pytest.mark.parametrize("package", ["engine", "dispatch"])
def test_every_public_name_has_a_docstring_and_type_hints(package: str) -> None:
    problems = []
    for name, obj, needs_doc in _public_members(MODULES[package]):
        if needs_doc and not _own_doc(obj):
            problems.append(f"{name}: no docstring")
        if inspect.isfunction(obj) and (missing := _missing_hints(obj)):
            problems.append(f"{name}: no type hint for {', '.join(missing)}")
    assert problems == []


def test_the_doc_check_ignores_inherited_and_generated_docstrings() -> None:
    @dataclasses.dataclass
    class Bare:
        value: int

    class Child(ValueError):
        pass

    class Parent:
        def run(self) -> None:
            """Documented here."""

    assert _own_doc(Bare) == "" and _own_doc(Child) == ""
    assert _own_doc(Parent.run) == "Documented here."
