"""Core domain model and configuration for the smart elevator dispatch system.

This package is the ``model`` layer (constitution, Principle III): immutable domain classes,
loading and validation of ``config.json`` against the frozen class contract, the project-owned
``runtime_config.json``, and the seeded, order-independent random values. The public API is
listed in ``specs/001-core-model-and-config/contracts/python-api.md``.
"""

from assignment_3.model.building import (
    BoardingTimeParams,
    Building,
    BuildingMetadata,
    BuildingType,
    Elevator,
    SimulationConfig,
)
from assignment_3.model.config_loader import load_simulation_config, parse_simulation_config
from assignment_3.model.contract import MessageKind, schema_violations, validate_message
from assignment_3.model.errors import (
    ConfigError,
    ConfigFileError,
    ContractValidationError,
    RuntimeConfigError,
    Violation,
)
from assignment_3.model.floors import Floors, FloorsForm
from assignment_3.model.messages import ElevatorState, Request, Response
from assignment_3.model.passenger import Passenger, Stop
from assignment_3.model.rng import SimulationRandom, boarding_time, passenger_weight
from assignment_3.model.rules import (
    config_rule_violations,
    request_violations,
    response_violations,
)
from assignment_3.model.runtime_config import (
    DispatcherName,
    DispatcherParams,
    Esp32Params,
    GuiParams,
    RuntimeConfig,
    TrafficParams,
    TrafficProfile,
    WeightDistribution,
    load_runtime_config,
    parse_runtime_config,
)

__all__ = [
    "BoardingTimeParams",
    "Building",
    "BuildingMetadata",
    "BuildingType",
    "ConfigError",
    "ConfigFileError",
    "ContractValidationError",
    "DispatcherName",
    "DispatcherParams",
    "Elevator",
    "ElevatorState",
    "Esp32Params",
    "Floors",
    "FloorsForm",
    "GuiParams",
    "MessageKind",
    "Passenger",
    "Request",
    "Response",
    "RuntimeConfig",
    "RuntimeConfigError",
    "SimulationConfig",
    "SimulationRandom",
    "Stop",
    "TrafficParams",
    "TrafficProfile",
    "Violation",
    "WeightDistribution",
    "boarding_time",
    "config_rule_violations",
    "load_runtime_config",
    "load_simulation_config",
    "parse_runtime_config",
    "parse_simulation_config",
    "passenger_weight",
    "request_violations",
    "response_violations",
    "schema_violations",
    "validate_message",
]
