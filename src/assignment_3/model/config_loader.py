"""Load ``config.json``: read -> schema -> semantic rules -> model (FR-010 to FR-016).

The file is only read. A schema failure stops before the semantic rules (FR-013), so every
reported problem is a real one; otherwise all rule violations are reported together. A partial
model is never returned.
"""

from collections.abc import Mapping
from pathlib import Path
from typing import Any, cast

from assignment_3.model.building import SimulationConfig
from assignment_3.model.contract import MessageKind, schema_violations
from assignment_3.model.errors import ContractValidationError
from assignment_3.model.jsonio import read_json
from assignment_3.model.rules import config_rule_violations


def _parse(data: Any, schema_path: Path | None, source: Path | None) -> SimulationConfig:
    violations = schema_violations(MessageKind.SIMULATION_CONFIG, data, schema_path=schema_path)
    if violations:
        raise ContractValidationError(violations, path=source)
    document = cast(Mapping[str, Any], data)  # the schema guarantees a JSON object
    violations = config_rule_violations(document)
    if violations:
        raise ContractValidationError(violations, path=source)
    return SimulationConfig.from_contract(document)


def parse_simulation_config(data: Any, *, schema_path: Path | None = None) -> SimulationConfig:
    """Validate an already parsed ``config.json`` document and build the model.

    Args:
        data: The parsed document (plain dicts and lists); it is not changed.
        schema_path: Contract schema to use; defaults to the frozen contract.

    Returns:
        The immutable configuration.

    Raises:
        ContractValidationError: With all schema violations, or else all rule violations.
        ConfigFileError: If the schema file cannot be read.
    """
    return _parse(data, schema_path, source=None)


def load_simulation_config(
    path: Path | str, *, schema_path: Path | None = None
) -> SimulationConfig:
    """Read, validate and build ``config.json``.

    Args:
        path: The configuration file. It is opened read-only.
        schema_path: Contract schema to use; defaults to the frozen contract.

    Returns:
        The immutable configuration.

    Raises:
        ConfigFileError: If the file is missing, unreadable or not strict JSON.
        ContractValidationError: With all schema violations, or else all rule violations.
    """
    file_path = Path(path)
    return _parse(read_json(file_path), schema_path, source=file_path)
