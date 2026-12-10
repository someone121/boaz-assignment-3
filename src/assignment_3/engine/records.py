"""Passengers in a run and the event log (data-model.md: PassengerRun, Event records). Internal.

``PassengerRun`` is the mutable, engine-side record of one passenger across all of their request
attempts. ``EventLog`` keeps the ASSIGN/PICKUP/DROPOFF rows per current request id and the failed
attempts; the writers read it.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum

from assignment_3.model import Passenger, Request


class PassengerStatus(StrEnum):
    """Where a passenger is in the run."""

    WAITING = "waiting"
    RIDING = "riding"
    DELIVERED = "delivered"


class EventKind(StrEnum):
    """The ``event`` column of ``output.csv``."""

    ASSIGN = "ASSIGN"
    PICKUP = "PICKUP"
    DROPOFF = "DROPOFF"


class FailReason(StrEnum):
    """The ``reason`` column of ``failed_requests.csv``."""

    FULL_PERSONS = "FULL_PERSONS"
    FULL_WEIGHT = "FULL_WEIGHT"


@dataclass(eq=False)
class PassengerRun:
    """One passenger in the run (compared by identity).

    Attributes:
        passenger: The immutable passenger of the current attempt.
        call_time_s: Time of the current call (the original time, or the last fail time).
        manual: Created through ``add_request``.
        elevator_id: Elevator assigned to the current call; ``None`` until assigned.
        status: Waiting, riding or delivered.
        pickup_s: PICKUP time, once picked up.
        dropoff_s: DROPOFF time, once delivered.
    """

    passenger: Passenger
    call_time_s: float
    manual: bool = False
    elevator_id: str | None = None
    status: PassengerStatus = PassengerStatus.WAITING
    pickup_s: float | None = None
    dropoff_s: float | None = None

    @property
    def request_id(self) -> str:
        """Id of the current attempt (``R17``, ``R17-2``, ``M3``)."""
        return self.passenger.current_request_id

    @property
    def original_request_id(self) -> str:
        """Id of the original request; the key of every random value."""
        return self.passenger.original_request_id

    @property
    def original_time_s(self) -> float:
        """Time of the original call; metrics are measured from here."""
        return self.passenger.original_time_s

    @property
    def src(self) -> int:
        """Floor of the call."""
        return self.passenger.src

    @property
    def dst(self) -> int:
        """Destination floor."""
        return self.passenger.dst

    @property
    def weight_kg(self) -> float:
        """Keyed weight."""
        return self.passenger.weight_kg

    @property
    def call_order(self) -> tuple[float, str]:
        """Sort key of boarding decisions: original call time, then request id (R2.1)."""
        return (self.original_time_s, self.request_id)

    def to_request(self) -> Request:
        """The contract Request of the current call."""
        return self.passenger.to_request(self.call_time_s)


@dataclass(frozen=True, slots=True)
class EventRecord:
    """One ``output.csv`` row."""

    request_id: str
    time_s: float
    src: int
    dst: int
    elevator_id: str
    event: EventKind
    floor: int


@dataclass(frozen=True, slots=True)
class FailedAttempt:
    """One ``failed_requests.csv`` row."""

    request_id: str
    time_s: float
    src: int
    dst: int
    elevator_id: str
    fail_time_s: float
    reason: FailReason
    new_request_id: str


@dataclass
class EventLog:
    """The rows of a run so far: events per current request id, and failed attempts."""

    _events: dict[str, list[EventRecord]] = field(default_factory=dict)
    failed: list[FailedAttempt] = field(default_factory=list)

    def record(self, run: PassengerRun, kind: EventKind, time_s: float, floor: int) -> None:
        """Add one event of the passenger's current attempt.

        Raises:
            ValueError: If the passenger has no assigned elevator.
        """
        if run.elevator_id is None:
            raise ValueError(f"{run.request_id} has no assigned elevator")
        row = EventRecord(run.request_id, time_s, run.src, run.dst, run.elevator_id, kind, floor)
        self._events.setdefault(run.request_id, []).append(row)

    def fail(
        self, run: PassengerRun, fail_time_s: float, reason: FailReason, new_request_id: str
    ) -> None:
        """Turn the passenger's current attempt into a failed attempt (FR-014).

        Its rows (the ASSIGN) leave ``output.csv`` and a ``FailedAttempt`` is added.

        Raises:
            ValueError: If the passenger has no assigned elevator.
        """
        if run.elevator_id is None:
            raise ValueError(f"{run.request_id} has no assigned elevator")
        self._events.pop(run.request_id, None)
        self.failed.append(
            FailedAttempt(
                run.request_id,
                run.call_time_s,
                run.src,
                run.dst,
                run.elevator_id,
                fail_time_s,
                reason,
                new_request_id,
            )
        )

    def events_of(self, request_id: str) -> tuple[EventRecord, ...]:
        """The events of one request id, in the order they happened."""
        return tuple(self._events.get(request_id, ()))

    def rows(self) -> tuple[EventRecord, ...]:
        """Every event, grouped per request, requests by exact ASSIGN time then id (files.md)."""
        groups = sorted(
            self._events.values(), key=lambda rows: (rows[0].time_s, rows[0].request_id)
        )
        return tuple(row for rows in groups for row in rows)
