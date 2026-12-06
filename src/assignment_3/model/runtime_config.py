"""Project-owned runtime configuration (``runtime_config.json``, item 6, research.md R9).

Shared [S] module. Everything that is not allowed in ``config.json`` lives here: traffic profile,
passenger weight distribution, dispatcher choice, ESP32 link and GUI defaults. Every key has a
default in the committed ``config/runtime_config.default.json``; a user file may give any subset.

Loading order: reject unknown keys (and sections that are not objects) -> overlay the user file
on the defaults one section at a time -> validate the merged result against
``config/runtime_config.schema.json`` -> check ``passenger_weight_kg`` ``min <= mean <= max`` ->
build ``RuntimeConfig``. The schema's ``fallback`` enum has no ``Remote``, so a remote fallback
is rejected there. Numbers keep their JSON type (``3600`` stays an int), so ``to_dict()`` of the
defaults gives back the default file exactly; ``esp32.port`` and ``timeout_ms`` are always ints.
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum
from functools import cache
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator
from jsonschema.exceptions import SchemaError

from assignment_3.model.contract import json_pointer
from assignment_3.model.errors import ConfigFileError, RuntimeConfigError, Violation
from assignment_3.model.jsonio import read_json

# The repository root (src/assignment_3/model -> 3 levels up), as for the contract (research R5):
# works from a checkout or an editable install, not from a built wheel.
CONFIG_DIR = Path(__file__).resolve().parents[3] / "config"
DEFAULT_RUNTIME_DEFAULTS_PATH = CONFIG_DIR / "runtime_config.default.json"
DEFAULT_RUNTIME_SCHEMA_PATH = CONFIG_DIR / "runtime_config.schema.json"


class TrafficProfile(StrEnum):
    """Passenger arrival pattern used by the request generator."""

    UP_PEAK = "up_peak"
    DOWN_PEAK = "down_peak"
    LUNCH = "lunch"
    INTER_FLOOR = "inter_floor"


class DispatcherName(StrEnum):
    """Dispatcher algorithm (Strategy) selected for a run."""

    FCFS = "FCFS"
    SCAN = "SCAN"
    COST_INSERTION = "CostInsertion"
    REMOTE = "Remote"


@dataclass(frozen=True, slots=True)
class TrafficParams:
    """How requests are generated: profile, mean arrival rate (1/s) and run length (s)."""

    profile: TrafficProfile
    arrival_rate_per_s: float
    duration_s: float


@dataclass(frozen=True, slots=True)
class WeightDistribution:
    """Passenger weight in kg: Normal(mean, std) clamped to [min, max]."""

    mean: float
    std: float
    min: float
    max: float


@dataclass(frozen=True, slots=True)
class DispatcherParams:
    """Dispatcher choice, its cost weight ``alpha``, and the local fallback for Remote."""

    name: DispatcherName
    alpha: float
    fallback: DispatcherName

    def __post_init__(self) -> None:
        """Reject a ``Remote`` fallback: the fallback must work without the ESP32.

        Raises:
            ValueError: If ``fallback`` is ``Remote``.
        """
        if self.fallback == DispatcherName.REMOTE:
            raise ValueError("dispatcher fallback must be a local dispatcher, not Remote")


@dataclass(frozen=True, slots=True)
class Esp32Params:
    """TCP link to the ESP32 dispatcher: host, port and reply timeout in milliseconds."""

    host: str
    port: int
    timeout_ms: int


@dataclass(frozen=True, slots=True)
class GuiParams:
    """GUI defaults: simulation speed relative to real time."""

    speed_factor: float


@dataclass(frozen=True, slots=True)
class RuntimeConfig:
    """The fully resolved runtime parameters of one run."""

    traffic: TrafficParams
    passenger_weight_kg: WeightDistribution
    dispatcher: DispatcherParams
    esp32: Esp32Params
    gui: GuiParams

    def to_dict(self) -> dict[str, Any]:
        """Return every key, in file order; loading the result gives an equal RuntimeConfig."""
        weight = self.passenger_weight_kg
        return {
            "traffic": {
                "profile": self.traffic.profile.value,
                "arrival_rate_per_s": self.traffic.arrival_rate_per_s,
                "duration_s": self.traffic.duration_s,
            },
            "passenger_weight_kg": {
                "mean": weight.mean,
                "std": weight.std,
                "min": weight.min,
                "max": weight.max,
            },
            "dispatcher": {
                "name": self.dispatcher.name.value,
                "alpha": self.dispatcher.alpha,
                "fallback": self.dispatcher.fallback.value,
            },
            "esp32": {
                "host": self.esp32.host,
                "port": self.esp32.port,
                "timeout_ms": self.esp32.timeout_ms,
            },
            "gui": {"speed_factor": self.gui.speed_factor},
        }

    @classmethod
    def _from_valid_dict(cls, data: Mapping[str, Any]) -> RuntimeConfig:
        traffic, weight = data["traffic"], data["passenger_weight_kg"]
        dispatcher, esp32 = data["dispatcher"], data["esp32"]
        return cls(
            traffic=TrafficParams(
                TrafficProfile(traffic["profile"]),
                traffic["arrival_rate_per_s"],
                traffic["duration_s"],
            ),
            passenger_weight_kg=WeightDistribution(
                weight["mean"], weight["std"], weight["min"], weight["max"]
            ),
            dispatcher=DispatcherParams(
                DispatcherName(dispatcher["name"]),
                dispatcher["alpha"],
                DispatcherName(dispatcher["fallback"]),
            ),
            esp32=Esp32Params(esp32["host"], int(esp32["port"]), int(esp32["timeout_ms"])),
            gui=GuiParams(data["gui"]["speed_factor"]),
        )


def _violation(path: str, message: str) -> Violation:
    return Violation("runtime", None, path, message)


@cache
def _schema_validator(schema_file: str) -> Draft202012Validator:
    path = Path(schema_file)
    schema = read_json(path)
    try:
        Draft202012Validator.check_schema(schema)
    except SchemaError as error:
        message = f"not a valid JSON Schema: {error.message}"
        raise ConfigFileError([Violation("parse", None, "", message)], path=path) from error
    return Draft202012Validator(schema)


def _sections(validator: Draft202012Validator) -> Mapping[str, Mapping[str, Any]]:
    """Map each section name to its allowed keys (as schema properties)."""
    return {
        name: section.get("properties", {})
        for name, section in validator.schema["properties"].items()
    }


def _key_violations(data: Any, sections: Mapping[str, Mapping[str, Any]]) -> list[Violation]:
    """Unknown keys and non-object sections of the user's data, before merging (R9)."""
    if not isinstance(data, Mapping):
        return [_violation("", "runtime config must be a JSON object")]
    found: list[Violation] = []
    for name, section in data.items():
        if name not in sections:
            found.append(_violation(f"/{name}", f"unknown key {name!r}"))
        elif not isinstance(section, Mapping):
            found.append(_violation(f"/{name}", f"section {name!r} must be a JSON object"))
        else:
            found.extend(
                _violation(f"/{name}/{key}", f"unknown key {key!r} in section {name!r}")
                for key in section
                if key not in sections[name]
            )
    return found


def _merge(
    defaults: Mapping[str, Mapping[str, Any]], user: Mapping[str, Mapping[str, Any]]
) -> dict[str, Any]:
    """Overlay ``user`` on ``defaults`` section by section; neither input is changed.

    Both are already checked: the defaults passed the schema (every section is an object) and the
    user's data has only known sections, each an object.
    """
    merged: dict[str, Any] = {name: dict(section) for name, section in defaults.items()}
    for name, section in user.items():
        # .get: still safe if a future schema adds an optional section.
        merged[name] = {**merged.get(name, {}), **section}
    return merged


def _weight_violations(weight: Mapping[str, Any]) -> list[Violation]:
    found: list[Violation] = []
    base = "/passenger_weight_kg"
    if weight["min"] > weight["mean"]:
        message = f"min {weight['min']} is above mean {weight['mean']}"
        found.append(_violation(f"{base}/min", message))
    if weight["mean"] > weight["max"]:
        message = f"max {weight['max']} is below mean {weight['mean']}"
        found.append(_violation(f"{base}/max", message))
    return found


def _non_finite_violations(document: Mapping[str, Any]) -> list[Violation]:
    """NaN and infinity pass ``minimum`` checks, so report them here (Python callers only)."""
    return [
        _violation(f"/{name}/{key}", f"{value} is not a finite number")
        for name, section in document.items()
        if isinstance(section, Mapping)
        for key, value in section.items()
        if isinstance(value, float) and not math.isfinite(value)
    ]


def _value_violations(validator: Draft202012Validator, document: Any) -> list[Violation]:
    """Schema and finiteness problems; the weight cross-check only once those pass."""
    found = [
        _violation(json_pointer(error.absolute_path), error.message)
        for error in validator.iter_errors(document)
    ]
    if not found:
        found = _non_finite_violations(document)
    if not found:
        found = _weight_violations(document["passenger_weight_kg"])
    return sorted(found, key=lambda violation: (violation.path, violation.message))


def _resolve(data: Any, defaults_path: Path | None, source: Path | None) -> RuntimeConfig:
    """Check keys, validate the defaults, merge, validate the result, build (R9).

    Problems in the user's data name ``source``; problems in the defaults name the defaults file.
    """
    validator = _schema_validator(str(DEFAULT_RUNTIME_SCHEMA_PATH))
    found = _key_violations(data, _sections(validator))
    if found:
        raise RuntimeConfigError(sorted(found, key=lambda v: (v.path, v.message)), path=source)
    defaults_file = Path(defaults_path or DEFAULT_RUNTIME_DEFAULTS_PATH)
    defaults = read_json(defaults_file)
    found = _value_violations(validator, defaults)
    if found:
        raise RuntimeConfigError(found, path=defaults_file)
    merged = _merge(defaults, data)
    found = _value_violations(validator, merged)
    if found:
        raise RuntimeConfigError(found, path=source)
    return RuntimeConfig._from_valid_dict(merged)


def parse_runtime_config(
    data: Mapping[str, Any] | None, *, defaults_path: Path | None = None
) -> RuntimeConfig:
    """Resolve already-parsed runtime data over the defaults.

    Args:
        data: The user's runtime document, or ``None`` for "no file" (same as ``{}``).
        defaults_path: Defaults file to use instead of ``config/runtime_config.default.json``.

    Returns:
        The fully resolved RuntimeConfig.

    Raises:
        RuntimeConfigError: Unknown keys, invalid or non-finite values, or ``min <= mean <= max``
            broken; all problems are listed, each with the JSON path of the field. The error's
            ``path`` is the defaults file when the problem is in the defaults.
        ConfigFileError: The defaults or schema file is missing or not strict JSON.
    """
    return _resolve({} if data is None else data, defaults_path, None)


def load_runtime_config(
    path: Path | str | None = None, *, defaults_path: Path | None = None
) -> RuntimeConfig:
    """Load an optional ``runtime_config.json`` and resolve it over the defaults.

    The file is only read, never written.

    Args:
        path: The user's runtime file, or ``None`` to use only the defaults.
        defaults_path: Defaults file to use instead of ``config/runtime_config.default.json``.

    Returns:
        The fully resolved RuntimeConfig.

    Raises:
        ConfigFileError: A file is missing, unreadable or not strict JSON (e.g. duplicate keys).
        RuntimeConfigError: The runtime values are invalid (see ``parse_runtime_config``); a
            file holding JSON ``null`` is invalid too, not the same as no file.
    """
    if path is None:
        return _resolve({}, defaults_path, None)
    source = Path(path)
    return _resolve(read_json(source), defaults_path, source)
