"""The committed runtime config files (T020): schema copy and complete default file."""

import json
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator

SPEC_SCHEMA = Path("specs/001-core-model-and-config/contracts/runtime_config.schema.json")
CONFIG_SCHEMA = Path("config/runtime_config.schema.json")
DEFAULT_FILE = Path("config/runtime_config.default.json")

EXPECTED_DEFAULTS = {
    "traffic": {"profile": "up_peak", "arrival_rate_per_s": 0.2, "duration_s": 3600},
    "passenger_weight_kg": {"mean": 75, "std": 15, "min": 40, "max": 150},
    "dispatcher": {"name": "CostInsertion", "alpha": 1.0, "fallback": "CostInsertion"},
    "esp32": {"host": "192.168.4.1", "port": 5000, "timeout_ms": 200},
    "gui": {"speed_factor": 1.0},
}


@pytest.fixture
def schema(repo_root: Path) -> dict:
    return json.loads((repo_root / CONFIG_SCHEMA).read_text(encoding="utf-8"))


@pytest.fixture
def defaults(repo_root: Path) -> dict:
    return json.loads((repo_root / DEFAULT_FILE).read_text(encoding="utf-8"))


def test_config_schema_is_a_byte_exact_copy_of_the_spec_draft(repo_root: Path) -> None:
    assert (repo_root / CONFIG_SCHEMA).read_bytes() == (repo_root / SPEC_SCHEMA).read_bytes()


def test_schema_is_a_valid_draft_2020_12_schema(schema: dict) -> None:
    Draft202012Validator.check_schema(schema)


def test_default_file_has_the_data_model_values(defaults: dict) -> None:
    assert defaults == EXPECTED_DEFAULTS


def test_default_file_text_keeps_number_types_and_key_order(repo_root: Path) -> None:
    # 1 == 1.0 in Python, so compare the text: it also is what quickstart section 4 prints.
    text = (repo_root / DEFAULT_FILE).read_text(encoding="utf-8")
    assert text == json.dumps(EXPECTED_DEFAULTS, indent=2) + "\n"


def test_default_file_validates_against_the_schema(schema: dict, defaults: dict) -> None:
    errors = list(Draft202012Validator(schema).iter_errors(defaults))
    assert errors == []


def test_default_weights_satisfy_min_le_mean_le_max(defaults: dict) -> None:
    weight = defaults["passenger_weight_kg"]
    assert weight["min"] <= weight["mean"] <= weight["max"]


def test_default_fallback_is_a_local_dispatcher(defaults: dict) -> None:
    assert defaults["dispatcher"]["fallback"] in {"FCFS", "SCAN", "CostInsertion"}
