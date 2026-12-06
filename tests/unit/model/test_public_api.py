"""Public API of ``assignment_3.model`` (contracts/python-api.md). Extended in T026."""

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
