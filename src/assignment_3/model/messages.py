"""The run-time contract messages: Request, Response and ElevatorState (contract sections 8-10).

``from_contract`` validates the dict against the frozen contract first (``validate_message``),
plus a finiteness check on real-valued fields, so a bad message raises
``ContractValidationError``. Values are normalised (``0`` -> ``0.0`` in real fields), so a round
trip is equal in value though not always byte-identical as JSON text. The schema guarantees
JSON integers in integer fields, which may only be whole-number floats such as ``4.0``; they are
stored as ``int``. ``to_contract`` returns a new dict and omits absent optional fields.
"""

import math
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from assignment_3.model.contract import MessageKind, validate_message
from assignment_3.model.errors import ContractValidationError, Violation


def _validate(kind: MessageKind, data: Mapping[str, Any], real_fields: tuple[str, ...]) -> None:
    """Check the schema, then that real-valued fields are finite (the schema allows inf)."""
    validate_message(kind, data)
    problems = [
        Violation("schema", None, f"/{name}", f"{data[name]!r} is not a finite number")
        for name in real_fields
        if name in data and not math.isfinite(data[name])
    ]
    if problems:
        raise ContractValidationError(problems)


@dataclass(frozen=True, slots=True)
class Request:
    """A passenger call: go from ``src`` to ``dst``, made at ``time_s`` (contract section 9)."""

    request_id: str
    time_s: float
    src: int
    dst: int

    @classmethod
    def from_contract(cls, data: Mapping[str, Any]) -> "Request":
        """Validate and build a Request.

        Raises:
            ContractValidationError: If the dict breaks the contract.
        """
        _validate(MessageKind.REQUEST, data, ("time_s",))
        return cls(
            request_id=data["request_id"],
            time_s=float(data["time_s"]),
            src=int(data["src"]),
            dst=int(data["dst"]),
        )

    def to_contract(self) -> dict[str, Any]:
        """Return the contract's Request object."""
        return {
            "request_id": self.request_id,
            "time_s": self.time_s,
            "src": self.src,
            "dst": self.dst,
        }


@dataclass(frozen=True, slots=True)
class Response:
    """A dispatcher's answer: which elevator serves the request (contract section 10)."""

    request_id: str
    elevator_id: str

    @classmethod
    def from_contract(cls, data: Mapping[str, Any]) -> "Response":
        """Validate and build a Response.

        Raises:
            ContractValidationError: If the dict breaks the contract.
        """
        _validate(MessageKind.RESPONSE, data, ())
        return cls(request_id=data["request_id"], elevator_id=data["elevator_id"])

    def to_contract(self) -> dict[str, str]:
        """Return the contract's Response object."""
        return {"request_id": self.request_id, "elevator_id": self.elevator_id}


@dataclass(frozen=True, slots=True)
class ElevatorState:
    """The dynamic state of one elevator, sent before each Request (contract section 8).

    The engine always fills ``persons`` and ``load_kg``; they are ``None`` only when a message
    from elsewhere leaves them out.
    """

    elevator_id: str
    time_s: float
    floor: int
    queue: tuple[int, ...]
    persons: int | None = None
    load_kg: float | None = None

    def __post_init__(self) -> None:
        """Store the queue as a tuple, so the state stays immutable and hashable."""
        object.__setattr__(self, "queue", tuple(self.queue))

    @property
    def is_idle(self) -> bool:
        """Return whether the elevator has no floors queued."""
        return not self.queue

    @classmethod
    def from_contract(cls, data: Mapping[str, Any]) -> "ElevatorState":
        """Validate and build an ElevatorState.

        Raises:
            ContractValidationError: If the dict breaks the contract.
        """
        _validate(MessageKind.ELEVATOR_STATE, data, ("time_s", "load_kg"))
        persons = data.get("persons")
        load_kg = data.get("load_kg")
        return cls(
            elevator_id=data["elevator_id"],
            time_s=float(data["time_s"]),
            floor=int(data["floor"]),
            queue=tuple(int(floor) for floor in data["queue"]),
            persons=None if persons is None else int(persons),
            load_kg=None if load_kg is None else float(load_kg),
        )

    def to_contract(self) -> dict[str, Any]:
        """Return the contract's ElevatorState object, omitting absent optional fields."""
        out: dict[str, Any] = {
            "elevator_id": self.elevator_id,
            "time_s": self.time_s,
            "floor": self.floor,
            "queue": list(self.queue),
        }
        if self.persons is not None:
            out["persons"] = self.persons
        if self.load_kg is not None:
            out["load_kg"] = self.load_kg
        return out
