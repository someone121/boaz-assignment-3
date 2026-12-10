"""Public API of ``assignment_3.model`` (contracts/python-api.md). Extended in T026."""

import inspect
import re
from collections.abc import Callable
from pathlib import Path
from typing import Any, get_type_hints

import pytest

import assignment_3.model as model

US1_EXPORTS = [
    "Floors",
    "FloorsForm",
    "BoardingTimeParams",
    "Elevator",
    "BuildingType",
    "BuildingMetadata",
    "Building",
    "SimulationConfig",
    "Violation",
    "ConfigError",
    "ConfigFileError",
    "ContractValidationError",
    "RuntimeConfigError",
    "MessageKind",
    "schema_violations",
    "validate_message",
    "config_rule_violations",
    "load_simulation_config",
    "parse_simulation_config",
]


@pytest.mark.parametrize("name", US1_EXPORTS)
def test_us1_name_is_exported(name: str) -> None:
    assert name in model.__all__
    assert getattr(model, name) is not None


def test_all_names_exist() -> None:
    missing = [name for name in model.__all__ if not hasattr(model, name)]
    assert missing == []


US2_EXPORTS = ["Request", "Response", "ElevatorState", "Passenger", "Stop"]


@pytest.mark.parametrize("name", US2_EXPORTS)
def test_us2_name_is_exported(name: str) -> None:
    assert name in model.__all__
    assert getattr(model, name) is not None


US3_EXPORTS = ["request_violations", "response_violations"]


@pytest.mark.parametrize("name", US3_EXPORTS)
def test_us3_name_is_exported(name: str) -> None:
    assert name in model.__all__
    assert callable(getattr(model, name))


US4_EXPORTS = [
    "TrafficProfile",
    "DispatcherName",
    "TrafficParams",
    "WeightDistribution",
    "DispatcherParams",
    "Esp32Params",
    "GuiParams",
    "RuntimeConfig",
    "load_runtime_config",
    "parse_runtime_config",
]


@pytest.mark.parametrize("name", US4_EXPORTS)
def test_us4_name_is_exported(name: str) -> None:
    assert name in model.__all__
    assert getattr(model, name) is not None


def test_all_is_sorted() -> None:
    assert model.__all__ == sorted(model.__all__)


US5_EXPORTS = ["SimulationRandom", "boarding_time", "passenger_weight"]


@pytest.mark.parametrize("name", US5_EXPORTS)
def test_us5_name_is_exported(name: str) -> None:
    assert name in model.__all__
    assert callable(getattr(model, name))


# --- T026: every name in contracts/python-api.md -------------------------------------------------

API_DOC = (
    Path(__file__).resolve().parents[3]
    / "specs"
    / "001-core-model-and-config"
    / "contracts"
    / "python-api.md"
)


def documented_api() -> tuple[list[str], list[str], list[tuple[str, str]]]:
    """Classes, top-level functions and (class, method) pairs from the ```python blocks."""
    blocks = re.findall(r"```python\n(.*?)```", API_DOC.read_text(encoding="utf-8"), re.S)
    classes: list[str] = []
    functions: list[str] = []
    methods: list[tuple[str, str]] = []
    for block in blocks:
        current: str | None = None
        for line in block.splitlines():
            if match := re.match(r"class (\w+)", line):
                current = match.group(1)
                classes.append(current)
            elif match := re.match(r"def (\w+)", line):
                current = None
                functions.append(match.group(1))
            elif (match := re.match(r"    def (\w+)", line)) and current is not None:
                methods.append((current, match.group(1)))
    return classes, functions, methods


CLASSES, FUNCTIONS, METHODS = documented_api()


def underlying_function(owner: type, name: str) -> Callable[..., Any]:
    """The plain function behind a method, classmethod, staticmethod or property."""
    attribute = inspect.getattr_static(owner, name)
    if isinstance(attribute, property):
        assert attribute.fget is not None
        return attribute.fget
    if isinstance(attribute, (classmethod, staticmethod)):
        return attribute.__func__
    return attribute


def missing_hints(function: Callable[..., Any]) -> list[str]:
    """Parameters (other than a leading self/cls) and ``return`` that have no type hint."""
    hints = get_type_hints(function)
    parameters = list(inspect.signature(function).parameters.values())
    missing = [
        parameter.name
        for index, parameter in enumerate(parameters)
        if parameter.name not in hints and not (index == 0 and parameter.name in {"self", "cls"})
    ]
    if "return" not in hints:
        missing.append("return")
    return missing


def own_docstring(obj: object) -> str:
    """The object's own docstring (a class's inherited docstring does not count)."""
    doc = obj.__dict__.get("__doc__") if isinstance(obj, type) else obj.__doc__
    return (doc or "").strip()


def test_api_doc_lists_names() -> None:
    # Exact counts: a parser that silently drops names fails here. Update when the doc grows.
    assert (len(CLASSES), len(FUNCTIONS), len(METHODS)) == (28, 11, 36)


def test_every_exported_name_is_documented() -> None:
    assert sorted(model.__all__) == sorted(CLASSES + FUNCTIONS)
    assert {"load_runtime_config", "boarding_time", "passenger_weight"} <= set(FUNCTIONS)
    assert ("SimulationRandom", "keyed_normal") in METHODS


@pytest.mark.parametrize("name", CLASSES + FUNCTIONS)
def test_documented_name_is_exported_with_a_docstring(name: str) -> None:
    assert name in model.__all__
    obj = getattr(model, name)
    doc = own_docstring(obj)
    assert doc, f"{name} has no docstring"
    assert not doc.startswith(f"{name}("), f"{name} has only the generated dataclass docstring"


@pytest.mark.parametrize("name", FUNCTIONS)
def test_documented_function_has_complete_type_hints(name: str) -> None:
    assert missing_hints(getattr(model, name)) == []


@pytest.mark.parametrize(("owner", "name"), METHODS)
def test_documented_method_exists_with_hints_and_docstring(owner: str, name: str) -> None:
    cls = getattr(model, owner)
    function = underlying_function(cls, name)
    assert missing_hints(function) == []
    assert (function.__doc__ or "").strip(), f"{owner}.{name} has no docstring"


def public_methods() -> list[tuple[str, str]]:
    """Every public method defined (not inherited) by an exported class of this package."""
    found: list[tuple[str, str]] = []
    for owner in sorted(model.__all__):
        cls = getattr(model, owner)
        if not isinstance(cls, type) or not cls.__module__.startswith("assignment_3."):
            continue
        for name, attribute in vars(cls).items():
            if name.startswith("_") and name != "__init__":
                continue
            if isinstance(attribute, (property, classmethod, staticmethod)) or inspect.isfunction(
                attribute
            ):
                found.append((owner, name))
    return found


@pytest.mark.parametrize(("owner", "name"), public_methods())
def test_every_public_method_has_complete_type_hints(owner: str, name: str) -> None:
    # Includes dataclass-generated __init__ methods, whose hints come from the field annotations.
    assert missing_hints(underlying_function(getattr(model, owner), name)) == []


def is_generated(function: Callable[..., Any]) -> bool:
    """True for methods written by ``dataclasses`` (their code comes from ``exec``)."""
    return function.__code__.co_filename == "<string>"


@pytest.mark.parametrize(("owner", "name"), public_methods())
def test_every_hand_written_public_method_has_a_docstring(owner: str, name: str) -> None:
    function = underlying_function(getattr(model, owner), name)
    if not is_generated(function):
        assert (function.__doc__ or "").strip(), f"{owner}.{name} has no docstring"


def test_generated_dataclass_init_is_recognised() -> None:
    assert is_generated(underlying_function(model.Floors, "__init__"))
    assert not is_generated(underlying_function(model.SimulationRandom, "__init__"))
