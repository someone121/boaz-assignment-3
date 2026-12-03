"""Tests for contract schema access and single-message validation (R5, FR-010, FR-015)."""

import json
import shutil
from pathlib import Path
from typing import Any

import pytest

from assignment_3.model.contract import (
    DEFAULT_SCHEMA_PATH,
    MessageKind,
    _pointer_from_parts,
    load_contract_schema,
    schema_violations,
    validate_message,
)
from assignment_3.model.errors import ConfigFileError, ContractValidationError

VALID_REQUEST = {"request_id": "r1", "time_s": 0.5, "src": 0, "dst": 7}
VALID_OUTPUT_ROW = {
    "request_id": "r1",
    "time_s": 3.0,
    "src": 0,
    "dst": 7,
    "elevator_id": "E1",
    "event": "PICKUP",
    "floor": 0,
}
VALID_STATE = {
    "elevator_id": "E1",
    "time_s": 1.0,
    "floor": 3,
    "queue": [5, 7],
    "persons": 2,
    "load_kg": 150.5,
}
VALID_RESPONSE = {"request_id": "r1", "elevator_id": "E2"}


def _with(data: dict[str, Any], **changes: Any) -> dict[str, Any]:
    return {**data, **changes}


def _without(data: dict[str, Any], *keys: str) -> dict[str, Any]:
    return {k: v for k, v in data.items() if k not in keys}


def _contract_copy(tmp_path: Path, repo_root: Path) -> Path:
    copy = tmp_path / "contract.json"
    shutil.copyfile(repo_root / "contracts" / "elevator-contract.schema.json", copy)
    return copy


# --- schema loading ---------------------------------------------------------------------------


def test_default_schema_is_the_frozen_contract() -> None:
    schema = load_contract_schema()
    assert schema["$schema"] == "https://json-schema.org/draft/2020-12/schema"
    assert "SimulationConfig" in schema["$defs"]


def test_schema_loads_from_explicit_path(tmp_path: Path, repo_root: Path) -> None:
    assert load_contract_schema(_contract_copy(tmp_path, repo_root)) == load_contract_schema()


def test_missing_schema_path_raises_config_file_error(tmp_path: Path) -> None:
    with pytest.raises(ConfigFileError):
        load_contract_schema(tmp_path / "nope.json")


def test_message_kind_has_six_members_named_after_contract_defs() -> None:
    assert {kind.value for kind in MessageKind} == {
        "SimulationConfig",
        "ElevatorState",
        "Request",
        "Response",
        "RequestsCsvRow",
        "OutputCsvRow",
    }
    defs = load_contract_schema()["$defs"]
    assert all(kind.value in defs for kind in MessageKind)


# --- SimulationConfig -------------------------------------------------------------------------


def test_contract_example_has_no_violations(example_config_dict: dict) -> None:
    assert schema_violations(MessageKind.SIMULATION_CONFIG, example_config_dict) == ()
    validate_message(MessageKind.SIMULATION_CONFIG, example_config_dict)


def test_violations_sorted_by_path_then_message(example_config_dict: dict, mutate, delete) -> None:
    data = mutate(example_config_dict, "/seed", "x")
    data = mutate(data, "/building/elevators/1/max_persons", -1)
    data = delete(data, "/building/name")
    violations = schema_violations(MessageKind.SIMULATION_CONFIG, data)
    keys = [(v.path, v.message) for v in violations]
    assert keys == sorted(keys)
    assert {v.path for v in violations} == {
        "/seed",
        "/building/elevators/1/max_persons",
        "/building",
    }
    assert all(v.source == "schema" and v.rule is None for v in violations)


def test_floors_range_with_extra_key_names_that_key(example_config_dict: dict, mutate) -> None:
    data = mutate(example_config_dict, "/building/floors", {"min": 0, "max": 5, "step": 1})
    violations = schema_violations(MessageKind.SIMULATION_CONFIG, data)
    assert len(violations) == 1
    assert violations[0].path == "/building/floors"
    assert "step" in violations[0].message


def test_validate_message_raises_with_all_violations(example_config_dict: dict, mutate) -> None:
    data = mutate(example_config_dict, "/seed", "x")
    data = mutate(data, "/building/color", "blue")
    with pytest.raises(ContractValidationError) as excinfo:
        validate_message(MessageKind.SIMULATION_CONFIG, data)
    assert len(excinfo.value.violations) == 2


def test_validators_honour_explicit_schema_path(
    tmp_path: Path, repo_root: Path, example_config_dict: dict
) -> None:
    copy = _contract_copy(tmp_path, repo_root)
    kind = MessageKind.SIMULATION_CONFIG
    assert schema_violations(kind, example_config_dict, schema_path=copy) == ()


# --- single messages (FR-015) -----------------------------------------------------------------


@pytest.mark.parametrize(
    ("kind", "valid"),
    [
        (MessageKind.REQUESTS_CSV_ROW, VALID_REQUEST),
        (MessageKind.REQUEST, VALID_REQUEST),
        (MessageKind.OUTPUT_CSV_ROW, VALID_OUTPUT_ROW),
        (MessageKind.ELEVATOR_STATE, VALID_STATE),
        (MessageKind.ELEVATOR_STATE, _without(VALID_STATE, "persons", "load_kg")),
        (MessageKind.RESPONSE, VALID_RESPONSE),
    ],
)
def test_valid_single_messages_pass(kind: MessageKind, valid: dict) -> None:
    assert schema_violations(kind, valid) == ()


@pytest.mark.parametrize(
    ("kind", "data", "path", "fragment"),
    [
        (MessageKind.REQUESTS_CSV_ROW, _with(VALID_REQUEST, extra=1), "", "extra"),
        (MessageKind.REQUESTS_CSV_ROW, _with(VALID_REQUEST, time_s=-1), "/time_s", "minimum"),
        (MessageKind.REQUESTS_CSV_ROW, _without(VALID_REQUEST, "dst"), "", "dst"),
        (MessageKind.OUTPUT_CSV_ROW, _with(VALID_OUTPUT_ROW, event="ARRIVE"), "/event", "ARRIVE"),
        (MessageKind.OUTPUT_CSV_ROW, _with(VALID_OUTPUT_ROW, extra=1), "", "extra"),
        (MessageKind.OUTPUT_CSV_ROW, _with(VALID_OUTPUT_ROW, time_s=-0.1), "/time_s", "minimum"),
        (MessageKind.ELEVATOR_STATE, _with(VALID_STATE, extra=1), "", "extra"),
        (MessageKind.REQUEST, _with(VALID_REQUEST, extra=1), "", "extra"),
        (MessageKind.RESPONSE, _with(VALID_RESPONSE, extra=1), "", "extra"),
    ],
)
def test_invalid_single_messages_fail(
    kind: MessageKind, data: dict, path: str, fragment: str
) -> None:
    violations = schema_violations(kind, data)
    assert len(violations) == 1, violations
    assert violations[0].path == path
    assert fragment in violations[0].message
    with pytest.raises(ContractValidationError):
        validate_message(kind, data)


# --- review follow-ups ------------------------------------------------------------------------


def test_default_schema_path_exists() -> None:
    assert DEFAULT_SCHEMA_PATH.is_file()


def test_kind_may_be_given_as_plain_string() -> None:
    assert schema_violations("Response", VALID_RESPONSE) == ()  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("parts", "pointer"),
    [
        ([], ""),
        (["building", "elevators", 0, "id"], "/building/elevators/0/id"),
        (["a/b", 1], "/a~1b/1"),
        (["t~x"], "/t~0x"),
        (["~/"], "/~0~1"),
    ],
)
def test_pointer_escapes_slash_and_tilde(parts: list, pointer: str) -> None:
    assert _pointer_from_parts(parts) == pointer


@pytest.mark.parametrize("missing", ["$schema", "$defs"])
def test_schema_without_required_top_level_key_is_a_config_file_error(
    tmp_path: Path, missing: str
) -> None:
    schema = load_contract_schema()
    del schema[missing]
    path = tmp_path / f"no-{missing[1:]}.json"
    path.write_text(json.dumps(schema), encoding="utf-8")
    with pytest.raises(ConfigFileError, match=missing.replace("$", r"\$")):
        schema_violations(MessageKind.REQUEST, VALID_REQUEST, schema_path=path)
