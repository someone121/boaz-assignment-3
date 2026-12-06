"""Tests for loading config.json: read -> schema -> rules -> model (FR-010..FR-016, T012)."""

import hashlib
import json
import time
from pathlib import Path

import pytest

from assignment_3.model.building import BoardingTimeParams, SimulationConfig
from assignment_3.model.config_loader import load_simulation_config, parse_simulation_config
from assignment_3.model.contract import MessageKind, schema_violations
from assignment_3.model.errors import ConfigFileError, ContractValidationError
from assignment_3.model.floors import Floors

E0 = "/building/elevators/0"
E1 = "/building/elevators/1"


def _write(tmp_path: Path, data: object, name: str = "config.json") -> Path:
    path = tmp_path / name
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")
    return path


def test_example_loads_with_exact_values(repo_root: Path) -> None:
    config = load_simulation_config(repo_root / "contracts" / "example.config.json")
    assert isinstance(config, SimulationConfig)
    assert config.seed == 42
    assert config.building.name == "Ariel Tower"
    assert config.building.floors == Floors.from_range(-2, 20)
    e1, e2 = config.building.elevators
    assert (e1.id, e1.floors, e1.initial_floor) == ("E1", Floors.from_range(-2, 20), 0)
    assert (e1.max_weight_kg, e1.max_persons) == (1000, 13)
    assert (e1.door_open_s, e1.door_close_s) == (2.0, 2.5)
    assert (e1.max_speed_floors_per_s, e1.acceleration_floors_per_s2) == (0.8, 0.3)
    assert e1.boarding_time_s == BoardingTimeParams(1.2, 0.3, 0.3)
    assert e2.id == "E2"
    assert e2.floors.values == (0, *range(10, 21))
    assert e2.initial_floor == 10


def test_str_path_is_accepted(repo_root: Path) -> None:
    path = str(repo_root / "contracts" / "example.config.json")
    assert load_simulation_config(path).seed == 42


def test_parse_accepts_a_dict(example_config_dict: dict) -> None:
    assert parse_simulation_config(example_config_dict).building.name == "Ariel Tower"


def test_missing_file_raises_config_file_error(tmp_path: Path) -> None:
    with pytest.raises(ConfigFileError):
        load_simulation_config(tmp_path / "missing.json")


@pytest.mark.parametrize("text", ['{"seed": 1,', '{"seed": 1, "seed": 2, "building": {}}'])
def test_bad_json_raises_config_file_error(tmp_path: Path, text: str) -> None:
    path = tmp_path / "config.json"
    path.write_text(text, encoding="utf-8")
    with pytest.raises(ConfigFileError) as excinfo:
        load_simulation_config(path)
    assert excinfo.value.path == path


def test_schema_failure_skips_semantic_checks(
    tmp_path: Path, example_config_dict: dict, mutate
) -> None:
    data = mutate(example_config_dict, "/building/color", "blue")
    data = mutate(data, f"{E1}/id", "E1")  # would break rule 1, but is never checked
    path = _write(tmp_path, data)
    with pytest.raises(ContractValidationError) as excinfo:
        load_simulation_config(path)
    assert {v.source for v in excinfo.value.violations} == {"schema"}
    assert excinfo.value.path == path


def test_all_semantic_violations_are_reported_together(example_config_dict: dict, mutate) -> None:
    data = mutate(example_config_dict, f"{E1}/id", "E1")
    data = mutate(data, f"{E0}/boarding_time_s/min", 5)
    data = mutate(data, "/building/metadata/lobby_floor", 99)
    with pytest.raises(ContractValidationError) as excinfo:
        parse_simulation_config(data)
    assert [v.rule for v in excinfo.value.violations] == [1, 5, 7]


@pytest.mark.parametrize("seed", [-1, 0, -(2**63), 2**63 - 1, 10**30])
def test_negative_and_large_seeds_load(example_config_dict: dict, mutate, seed: int) -> None:
    assert parse_simulation_config(mutate(example_config_dict, "/seed", seed)).seed == seed


def test_loading_leaves_the_file_byte_identical(tmp_path: Path, repo_root: Path) -> None:
    source = (repo_root / "contracts" / "example.config.json").read_bytes()
    path = tmp_path / "config.json"
    path.write_bytes(source)
    before = (hashlib.sha256(path.read_bytes()).hexdigest(), path.stat().st_mtime_ns)
    load_simulation_config(path)
    after = (hashlib.sha256(path.read_bytes()).hexdigest(), path.stat().st_mtime_ns)
    assert after == before
    assert [entry.name for entry in tmp_path.iterdir()] == ["config.json"]


def test_parsing_does_not_change_the_dict(example_config_dict: dict, load_example_config) -> None:
    parse_simulation_config(example_config_dict)
    assert example_config_dict == load_example_config()


def test_explicit_schema_path_is_used(tmp_path: Path, example_config_dict: dict) -> None:
    with pytest.raises(ConfigFileError):
        parse_simulation_config(example_config_dict, schema_path=tmp_path / "missing.json")


def _big_config(elevators: int, floors: int) -> dict:
    return {
        "seed": 7,
        "building": {
            "name": "Big",
            "floors": {"min": 0, "max": floors - 1},
            "elevators": [
                {
                    "id": f"E{i}",
                    "floors": list(range(0, floors, 1 + i % 3)),
                    "initial_floor": 0,
                    "max_weight_kg": 1000,
                    "max_persons": 10,
                    "door_open_s": 2,
                    "door_close_s": 2,
                    "max_speed_floors_per_s": 1,
                    "acceleration_floors_per_s2": 0.5,
                    "boarding_time_s": {"mean": 1, "std": 0.2, "min": 0.3},
                }
                for i in range(elevators)
            ],
        },
    }


def test_large_config_parses_in_under_a_second() -> None:
    data = _big_config(elevators=100, floors=200)
    schema_violations(MessageKind.SIMULATION_CONFIG, data)  # warm up the cached validator
    timings = []
    for _ in range(3):  # best of three, so a busy machine does not make the test flaky
        start = time.perf_counter()
        config = parse_simulation_config(data)
        timings.append(time.perf_counter() - start)
    assert len(config.building.elevators) == 100
    assert min(timings) < 1.0, f"took {min(timings):.3f} s"


# --- T029 review: non-finite numbers from Python callers (the schema allows inf) -----------------


@pytest.mark.parametrize(
    ("value", "phrase"),
    [
        (float("inf"), "finite"),
        (float("nan"), "finite"),
        (float("-inf"), "minimum"),  # the schema's own minimum already rejects it
    ],
)
def test_non_finite_number_from_python_is_rejected(
    example_config_dict: dict, mutate, value: float, phrase: str
) -> None:
    data = mutate(example_config_dict, f"{E0}/max_speed_floors_per_s", value)
    with pytest.raises(ContractValidationError) as info:
        parse_simulation_config(data)
    [violation] = info.value.violations
    assert (violation.source, violation.rule) == ("schema", None)
    assert violation.path == f"{E0}/max_speed_floors_per_s"
    assert phrase in violation.message


def test_every_non_finite_number_is_reported_before_the_rules(
    example_config_dict: dict, mutate
) -> None:
    data = mutate(example_config_dict, f"{E1}/max_weight_kg", float("nan"))
    data = mutate(data, f"{E0}/boarding_time_s/mean", float("inf"))
    data = mutate(data, f"{E1}/id", "E1")  # rule 1, not reached
    with pytest.raises(ContractValidationError) as info:
        parse_simulation_config(data)
    assert [violation.path for violation in info.value.violations] == [
        f"{E0}/boarding_time_s/mean",
        f"{E1}/max_weight_kg",
    ]
