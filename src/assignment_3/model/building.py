"""Immutable configuration classes from ``config.json`` (data-model.md, contract sections 3-7).

``from_contract`` constructors assume the data already passed the contract schema and the semantic
rules (see ``config_loader``); they only convert types. Whole-number floats in integer fields
(JSON Schema accepts ``1.0`` as an integer) become ``int``, and numbers in real-valued fields
become ``float``, so the objects hold one type per field.
"""

from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any

from assignment_3.model.floors import Floors


def _int(value: Any) -> int:
    """Convert a JSON integer (possibly a whole-number float) to ``int``, never truncating."""
    if isinstance(value, bool) or not isinstance(value, int | float):
        raise TypeError(f"expected an integer, got {value!r}")
    if isinstance(value, float) and not value.is_integer():
        raise ValueError(f"expected a whole number, got {value!r}")
    return int(value)


def _float(value: Any) -> float:
    return float(value)


def _optional_int(value: Any) -> int | None:
    return None if value is None else _int(value)


def _floors(data: Any) -> Floors:
    if isinstance(data, Mapping):
        return Floors.from_range(_int(data["min"]), _int(data["max"]))
    return Floors.from_list(_int(floor) for floor in data)


@dataclass(frozen=True, slots=True)
class BoardingTimeParams:
    """Per-elevator boarding time distribution, in seconds: Normal(mean, std) truncated at min."""

    mean: float
    std: float
    min: float

    @classmethod
    def from_contract(cls, data: Mapping[str, Any]) -> "BoardingTimeParams":
        """Build from the contract's ``boarding_time_s`` object."""
        return cls(mean=_float(data["mean"]), std=_float(data["std"]), min=_float(data["min"]))

    def to_contract(self) -> dict[str, float]:
        """Return the contract's ``boarding_time_s`` object."""
        return {"mean": self.mean, "std": self.std, "min": self.min}


@dataclass(frozen=True, slots=True)
class Elevator:
    """Static data of one elevator (contract section 7)."""

    id: str
    floors: Floors
    initial_floor: int
    max_weight_kg: float
    max_persons: int
    door_open_s: float
    door_close_s: float
    max_speed_floors_per_s: float
    acceleration_floors_per_s2: float
    boarding_time_s: BoardingTimeParams

    def stops_at(self, floor: int) -> bool:
        """Return whether this elevator stops at ``floor``."""
        return floor in self.floors

    def serves(self, src: int, dst: int) -> bool:
        """Return whether this elevator stops at both ``src`` and ``dst``."""
        return src in self.floors and dst in self.floors

    @classmethod
    def from_contract(cls, data: Mapping[str, Any]) -> "Elevator":
        """Build from one validated entry of ``building.elevators``."""
        return cls(
            id=str(data["id"]),
            floors=_floors(data["floors"]),
            initial_floor=_int(data["initial_floor"]),
            max_weight_kg=_float(data["max_weight_kg"]),
            max_persons=_int(data["max_persons"]),
            door_open_s=_float(data["door_open_s"]),
            door_close_s=_float(data["door_close_s"]),
            max_speed_floors_per_s=_float(data["max_speed_floors_per_s"]),
            acceleration_floors_per_s2=_float(data["acceleration_floors_per_s2"]),
            boarding_time_s=BoardingTimeParams.from_contract(data["boarding_time_s"]),
        )

    def to_contract(self) -> dict[str, Any]:
        """Return the contract's elevator object (a new dict on every call)."""
        return {
            "id": self.id,
            "floors": self.floors.to_contract(),
            "initial_floor": self.initial_floor,
            "max_weight_kg": self.max_weight_kg,
            "max_persons": self.max_persons,
            "door_open_s": self.door_open_s,
            "door_close_s": self.door_close_s,
            "max_speed_floors_per_s": self.max_speed_floors_per_s,
            "acceleration_floors_per_s2": self.acceleration_floors_per_s2,
            "boarding_time_s": self.boarding_time_s.to_contract(),
        }


class BuildingType(StrEnum):
    """The contract's building types."""

    OFFICE = "office"
    RESIDENTIAL = "residential"
    HOTEL = "hotel"
    HOSPITAL = "hospital"
    MIXED = "mixed"


@dataclass(frozen=True, slots=True)
class BuildingMetadata:
    """Optional building information (contract section 6); absent fields are ``None``."""

    building_type: BuildingType | None = None
    lobby_floor: int | None = None
    occupants: int | None = None
    timezone: str | None = None
    notes: str | None = None

    @classmethod
    def from_contract(cls, data: Mapping[str, Any]) -> "BuildingMetadata":
        """Build from the contract's ``metadata`` object."""
        building_type = data.get("building_type")
        return cls(
            building_type=None if building_type is None else BuildingType(building_type),
            lobby_floor=_optional_int(data.get("lobby_floor")),
            occupants=_optional_int(data.get("occupants")),
            timezone=data.get("timezone"),
            notes=data.get("notes"),
        )

    def to_contract(self) -> dict[str, Any]:
        """Return the contract's metadata object, omitting absent fields."""
        values = {
            "building_type": None if self.building_type is None else self.building_type.value,
            "lobby_floor": self.lobby_floor,
            "occupants": self.occupants,
            "timezone": self.timezone,
            "notes": self.notes,
        }
        return {key: value for key, value in values.items() if value is not None}


@dataclass(frozen=True, slots=True)
class Building:
    """The building and its elevators; the elevator order of ``config.json`` is canonical."""

    name: str
    floors: Floors
    elevators: tuple[Elevator, ...]
    address: str | None = None
    metadata: BuildingMetadata | None = None
    _index: dict[str, int] = field(
        init=False, repr=False, compare=False, hash=False, default_factory=dict
    )

    def __post_init__(self) -> None:
        """Store the elevators as a tuple and build the id -> position map once.

        The first elevator wins for a repeated id (rule 1 rejects such configs before this).
        """
        object.__setattr__(self, "elevators", tuple(self.elevators))
        index: dict[str, int] = {}
        for position, elevator in enumerate(self.elevators):
            index.setdefault(elevator.id, position)
        object.__setattr__(self, "_index", index)

    def elevator(self, elevator_id: str) -> Elevator:
        """Return the elevator with ``elevator_id``.

        Raises:
            KeyError: If no elevator has that id.
        """
        try:
            return self.elevators[self._index[elevator_id]]
        except KeyError:
            raise KeyError(f"unknown elevator id {elevator_id!r}") from None

    def has_elevator(self, elevator_id: str) -> bool:
        """Return whether an elevator has ``elevator_id``."""
        return elevator_id in self._index

    def index_of(self, elevator_id: str) -> int:
        """Return the elevator's position in ``config.json``: the tie-break order (Q2).

        Raises:
            KeyError: If no elevator has that id.
        """
        try:
            return self._index[elevator_id]
        except KeyError:
            raise KeyError(f"unknown elevator id {elevator_id!r}") from None

    def eligible_elevators(self, src: int, dst: int) -> tuple[Elevator, ...]:
        """Return the elevators that stop at both ``src`` and ``dst``, in config order."""
        return tuple(elevator for elevator in self.elevators if elevator.serves(src, dst))

    @property
    def lobby_floor(self) -> int | None:
        """The lobby floor from the metadata, or ``None`` when it is not given."""
        return None if self.metadata is None else self.metadata.lobby_floor

    @classmethod
    def from_contract(cls, data: Mapping[str, Any]) -> "Building":
        """Build from the contract's ``building`` object."""
        metadata = data.get("metadata")
        return cls(
            name=str(data["name"]),
            floors=_floors(data["floors"]),
            elevators=tuple(Elevator.from_contract(entry) for entry in data["elevators"]),
            address=data.get("address"),
            metadata=None if metadata is None else BuildingMetadata.from_contract(metadata),
        )

    def to_contract(self) -> dict[str, Any]:
        """Return the contract's building object, omitting absent optional fields."""
        out: dict[str, Any] = {"name": self.name}
        if self.address is not None:
            out["address"] = self.address
        out["floors"] = self.floors.to_contract()
        if self.metadata is not None:
            out["metadata"] = self.metadata.to_contract()
        out["elevators"] = [elevator.to_contract() for elevator in self.elevators]
        return out


@dataclass(frozen=True, slots=True)
class SimulationConfig:
    """The whole ``config.json``: the seed and the building (contract section 4).

    This is the value later passed to ``Dispatcher.configure(config)``.
    """

    seed: int
    building: Building

    @classmethod
    def from_contract(cls, data: Mapping[str, Any]) -> "SimulationConfig":
        """Build from a ``config.json`` document that already passed schema and rule checks."""
        return cls(seed=_int(data["seed"]), building=Building.from_contract(data["building"]))

    def to_contract(self) -> dict[str, Any]:
        """Return the ``config.json`` document (a new dict that validates against the schema).

        This is the exact JSON object RemoteDispatcher sends to the ESP32 first.
        """
        return {"seed": self.seed, "building": self.building.to_contract()}
