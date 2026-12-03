"""Tests for the error model (research.md R10, data-model.md Errors)."""

import copy
import dataclasses
import pickle
from pathlib import Path

import pytest

from assignment_3.model.errors import (
    ConfigError,
    ConfigFileError,
    ContractValidationError,
    RuntimeConfigError,
    Violation,
)

SCHEMA = Violation(source="schema", rule=None, path="/building", message="'color' is not allowed")
RULE_1 = Violation(source="semantic", rule=1, path="/building/elevators/1/id", message="duplicate")


def test_violation_is_frozen() -> None:
    with pytest.raises(dataclasses.FrozenInstanceError):
        SCHEMA.message = "x"  # type: ignore[misc]


def test_violation_equality_by_value() -> None:
    assert SCHEMA == Violation("schema", None, "/building", "'color' is not allowed")
    assert SCHEMA != RULE_1


def test_violation_has_no_implicit_ordering() -> None:
    with pytest.raises(TypeError):
        _ = SCHEMA < RULE_1  # type: ignore[operator]


def test_violation_str_with_and_without_rule() -> None:
    assert str(RULE_1) == "[semantic rule 1] /building/elevators/1/id: duplicate"
    assert str(SCHEMA) == "[schema] /building: 'color' is not allowed"


def test_violation_str_shows_root_for_empty_path() -> None:
    root = Violation("parse", None, "", "not valid JSON")
    assert str(root) == "[parse] <root>: not valid JSON"


def test_config_error_keeps_violations_as_tuple_in_given_order() -> None:
    error = ConfigError([RULE_1, SCHEMA], path=Path("config.json"))
    assert error.violations == (RULE_1, SCHEMA)
    assert error.path == Path("config.json")


def test_config_error_message_lists_every_violation_one_per_line() -> None:
    error = ConfigError([RULE_1, SCHEMA], path=Path("config.json"))
    lines = str(error).splitlines()
    assert "config.json" in lines[0]
    assert "2" in lines[0]
    assert lines[1:] == [f"  {RULE_1}", f"  {SCHEMA}"]


def test_config_error_without_path() -> None:
    error = ConfigError([SCHEMA])
    assert error.path is None
    assert str(error).splitlines()[1:] == [f"  {SCHEMA}"]


def test_config_error_requires_at_least_one_violation() -> None:
    with pytest.raises(ValueError, match="at least one violation"):
        ConfigError([])


SUBCLASSES = [ConfigFileError, ContractValidationError, RuntimeConfigError]


@pytest.mark.parametrize("cls", SUBCLASSES)
def test_subclasses_derive_from_config_error(cls: type[ConfigError]) -> None:
    error = cls([SCHEMA])
    assert isinstance(error, ConfigError)
    assert isinstance(error, Exception)
    assert error.violations == (SCHEMA,)
    assert str(error).splitlines()[0].startswith(cls.__name__)


def test_subclasses_are_distinct() -> None:
    for cls in SUBCLASSES:
        others = [other for other in SUBCLASSES if other is not cls]
        assert not any(issubclass(cls, other) for other in others)


@pytest.mark.parametrize("cls", [ConfigError, *SUBCLASSES])
def test_config_error_survives_pickle_and_copy(cls: type[ConfigError]) -> None:
    error = cls([RULE_1, SCHEMA], path=Path("config.json"))
    for clone in (pickle.loads(pickle.dumps(error)), copy.copy(error), copy.deepcopy(error)):
        assert type(clone) is cls
        assert clone.violations == error.violations
        assert clone.path == error.path
        assert str(clone) == str(error)
