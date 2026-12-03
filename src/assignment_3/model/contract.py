"""Structural validation against the frozen class contract (research.md R5, FR-010, FR-015).

The contract file ``contracts/elevator-contract.schema.json`` is only ever read, never copied or
edited. Each message type is checked with a small wrapper schema that keeps the contract's
``$defs`` and points ``$ref`` at one definition; the validators are built once and cached.
"""

from collections.abc import Iterable
from enum import StrEnum
from functools import cache
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator
from jsonschema.exceptions import ValidationError, best_match

from assignment_3.model.errors import ConfigFileError, ContractValidationError, Violation
from assignment_3.model.jsonio import read_json

DEFAULT_SCHEMA_PATH = (
    Path(__file__).resolve().parents[3] / "contracts" / "elevator-contract.schema.json"
)


class MessageKind(StrEnum):
    """The contract message types; each value is the name of its ``$defs`` entry."""

    SIMULATION_CONFIG = "SimulationConfig"
    ELEVATOR_STATE = "ElevatorState"
    REQUEST = "Request"
    RESPONSE = "Response"
    REQUESTS_CSV_ROW = "RequestsCsvRow"
    OUTPUT_CSV_ROW = "OutputCsvRow"


def load_contract_schema(schema_path: Path | None = None) -> dict[str, Any]:
    """Read the contract schema (a fresh copy on every call).

    Args:
        schema_path: Schema file to use; defaults to the repository's frozen contract.

    Returns:
        The parsed schema document.

    Raises:
        ConfigFileError: If the file is missing or is not strict JSON.
    """
    return read_json(schema_path or DEFAULT_SCHEMA_PATH)


@cache
def _validator(schema_file: str, kind: MessageKind) -> Draft202012Validator:
    """Build the validator for one definition; cached per (resolved file, kind).

    The cache is never invalidated, which is safe because the contract file is frozen.
    """
    path = Path(schema_file)
    schema = load_contract_schema(path)
    missing = [key for key in ("$schema", "$defs") if key not in schema]
    if missing:
        message = f"schema file has no {' or '.join(missing)}"
        raise ConfigFileError([Violation("parse", None, "", message)], path=path)
    wrapper = {
        "$schema": schema["$schema"],
        "$defs": schema["$defs"],
        "$ref": f"#/$defs/{kind.value}",
    }
    Draft202012Validator.check_schema(wrapper)
    return Draft202012Validator(wrapper)


def _pointer_from_parts(parts: Iterable[str | int]) -> str:
    """Format path parts as an RFC 6901 JSON pointer (``~`` -> ``~0``, ``/`` -> ``~1``)."""
    return "".join("/" + str(part).replace("~", "~0").replace("/", "~1") for part in parts)


def _most_specific(error: ValidationError) -> ValidationError:
    """For a failed ``oneOf``/``anyOf`` (e.g. Floors), report the best-matching branch error.

    ``best_match`` already descends into nested branches and is deterministic: ties follow the
    key order of the schema file.
    """
    if error.validator in ("oneOf", "anyOf") and error.context:
        return best_match(error.context) or error
    return error


def schema_violations(
    kind: MessageKind, data: Any, *, schema_path: Path | None = None
) -> tuple[Violation, ...]:
    """Check one message or document against its contract definition.

    Args:
        kind: Which contract definition to check against.
        data: The parsed JSON value (plain dicts and lists).
        schema_path: Schema file to use; defaults to the frozen contract.

    Returns:
        Every schema violation, sorted by (path, message); empty when the data is valid.

    Raises:
        ConfigFileError: If the schema file cannot be read.
    """
    schema_file = str((schema_path or DEFAULT_SCHEMA_PATH).resolve())
    validator = _validator(schema_file, MessageKind(kind))
    found = []
    for error in validator.iter_errors(data):
        specific = _most_specific(error)
        found.append(
            Violation("schema", None, _pointer_from_parts(specific.absolute_path), specific.message)
        )
    return tuple(sorted(found, key=lambda violation: (violation.path, violation.message)))


def validate_message(kind: MessageKind, data: Any, *, schema_path: Path | None = None) -> None:
    """Raise if ``data`` breaks its contract definition.

    Args:
        kind: Which contract definition to check against.
        data: The parsed JSON value.
        schema_path: Schema file to use; defaults to the frozen contract.

    Raises:
        ContractValidationError: With every schema violation, if there is at least one.
        ConfigFileError: If the schema file cannot be read.
    """
    violations = schema_violations(kind, data, schema_path=schema_path)
    if violations:
        raise ContractValidationError(violations)
