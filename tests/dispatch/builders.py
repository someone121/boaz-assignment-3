"""Builders for the dispatcher tests (feature 004, research R11).

Short helpers that build valid model objects. All numeric defaults are multiples of 1/8, so
arithmetic on them is exact in binary floating point.
"""

from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from assignment_3.dispatch.parity import parity_config  # noqa: F401  (re-export)
from assignment_3.model import (
    ElevatorState,
    Request,
    SimulationConfig,
    load_simulation_config,
    parse_simulation_config,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
EXAMPLE_CONFIG_PATH = REPO_ROOT / "contracts" / "example.config.json"


def _served_floors(floors: tuple[int, int] | list[int]) -> list[int]:
    """Lowest and highest floor served (as a two-item list)."""
    if isinstance(floors, tuple):
        return [floors[0], floors[1]]
    return [min(floors), max(floors)]


def elevator_spec(
    elevator_id: str,
    floors: tuple[int, int] | list[int] = (0, 10),
    *,
    initial_floor: int | None = None,
    speed: float = 2.0,
    acceleration: float = 1.0,
    door_open: float = 1.0,
    door_close: float = 1.0,
    boarding_mean: float = 0.5,
    boarding_std: float = 0.25,
    boarding_min: float = 0.25,
    max_persons: int = 8,
    max_weight_kg: float = 640.0,
) -> dict[str, Any]:
    """Build one contract elevator dict.

    Args:
        elevator_id: The elevator id.
        floors: A ``(min, max)`` tuple gives the contract range form; a list gives the
            explicit list form.
        initial_floor: Starting floor; defaults to the lowest served floor.
        speed: Maximum speed in floors/s.
        acceleration: Acceleration (and deceleration) in floors/s^2.
        door_open: Door opening time in seconds.
        door_close: Door closing time in seconds.
        boarding_mean: Mean boarding time in seconds.
        boarding_std: Boarding time standard deviation in seconds.
        boarding_min: Minimum boarding time in seconds.
        max_persons: Person capacity.
        max_weight_kg: Weight capacity in kg.

    Returns:
        The elevator as a plain dict, ready for the contract config.
    """
    floors_json: dict[str, int] | list[int]
    if isinstance(floors, tuple):
        floors_json = {"min": floors[0], "max": floors[1]}
    else:
        floors_json = list(floors)
    return {
        "id": elevator_id,
        "floors": floors_json,
        "initial_floor": min(_served_floors(floors)) if initial_floor is None else initial_floor,
        "max_weight_kg": max_weight_kg,
        "max_persons": max_persons,
        "door_open_s": door_open,
        "door_close_s": door_close,
        "max_speed_floors_per_s": speed,
        "acceleration_floors_per_s2": acceleration,
        "boarding_time_s": {"mean": boarding_mean, "std": boarding_std, "min": boarding_min},
    }


def make_config(
    elevators: Sequence[Mapping[str, Any]] | None = None,
    floors: tuple[int, int] | None = None,
    *,
    seed: int = 1,
    name: str = "Test Tower",
) -> SimulationConfig:
    """Build a validated ``SimulationConfig`` from elevator specs, keeping their order.

    Args:
        elevators: Contract elevator dicts (see ``elevator_spec``); defaults to E1 and E2.
        floors: Building ``(min, max)`` floors; defaults to the span of all served floors.
        seed: The simulation seed.
        name: The building name.

    Returns:
        The immutable configuration.

    Raises:
        ContractValidationError: If the resulting config breaks the contract or its rules.
    """
    chosen = (elevator_spec("E1"), elevator_spec("E2")) if elevators is None else elevators
    specs = [dict(e) for e in chosen]
    if floors is None:
        spans = [_served_floors(_floors_of(spec)) for spec in specs]
        floors = (min(s[0] for s in spans), max(s[1] for s in spans))
    document = {
        "seed": seed,
        "building": {
            "name": name,
            "floors": {"min": floors[0], "max": floors[1]},
            "elevators": specs,
        },
    }
    return parse_simulation_config(document)


def _floors_of(spec: Mapping[str, Any]) -> tuple[int, int] | list[int]:
    """Read an elevator dict's floors back as the ``elevator_spec`` argument form."""
    raw = spec["floors"]
    if isinstance(raw, Mapping):
        return (raw["min"], raw["max"])
    return list(raw)


def state(
    elevator_id: str,
    floor: int,
    queue: Sequence[int] = (),
    time_s: float = 0.0,
    persons: int = 0,
    load_kg: float = 0.0,
) -> ElevatorState:
    """Build an ``ElevatorState`` (the engine always fills ``persons`` and ``load_kg``)."""
    return ElevatorState(
        elevator_id=elevator_id,
        time_s=time_s,
        floor=floor,
        queue=tuple(queue),
        persons=persons,
        load_kg=load_kg,
    )


def request(request_id: str, time_s: float, src: int, dst: int) -> Request:
    """Build a ``Request``."""
    return Request(request_id=request_id, time_s=time_s, src=src, dst=dst)


def example_config() -> SimulationConfig:
    """Load ``contracts/example.config.json`` through the feature 001 loader."""
    return load_simulation_config(EXAMPLE_CONFIG_PATH)
