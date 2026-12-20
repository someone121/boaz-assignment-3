"""The GUI-facing engine interface (contracts/engine-api.md; shared with feature 005).

This module is the whole shared interface between the simulation engine and the GUI: the
``EngineApi`` protocol, the immutable snapshot and metrics value types, and the engine errors.
It depends only on the standard library and ``assignment_3.model``, so the GUI can be built and
tested against a fake engine before the real one exists (research.md R11). Changing anything
here needs a pull request approved by both partners (spec FR-030).

Every value type is a frozen, slotted dataclass. Collections passed in as lists are stored as
tuples, so a snapshot never shares mutable state with its caller or with the engine (FR-027).
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Any, Protocol, runtime_checkable

from assignment_3.model import Request, Response, SimulationConfig, Violation


class Direction(StrEnum):
    """Direction a car is moving in, or will leave in."""

    UP = "up"
    DOWN = "down"
    NONE = "none"


class DoorState(StrEnum):
    """Door state of a car."""

    CLOSED = "closed"
    OPENING = "opening"
    OPEN = "open"
    CLOSING = "closing"


def _freeze(instance: object, *names: str) -> None:
    """Store the named collection fields of a frozen dataclass as tuples."""
    for name in names:
        object.__setattr__(instance, name, tuple(getattr(instance, name)))


@dataclass(frozen=True, slots=True)
class RiderView:
    """A passenger inside a car.

    Attributes:
        request_id: Current id (``"R17"``, ``"R17-2"``, ``"M3"``).
        original_request_id: Id of the first call (``"R17"`` for ``"R17-2"``).
        src: Floor the passenger boarded at.
        dst: Destination floor.
        weight_kg: The passenger's keyed weight.
    """

    request_id: str
    original_request_id: str
    src: int
    dst: int
    weight_kg: float


@dataclass(frozen=True, slots=True)
class WaitingView:
    """A passenger waiting at a floor for the car assigned to them.

    Attributes:
        request_id: Current id.
        original_request_id: Id of the first call.
        src: The floor they wait on.
        dst: Destination floor.
        elevator_id: The assigned elevator.
        call_time_s: Time of the current call (a re-request's fail time).
        original_time_s: Time of the original call; wait is measured from here.
    """

    request_id: str
    original_request_id: str
    src: int
    dst: int
    elevator_id: str
    call_time_s: float
    original_time_s: float


@dataclass(frozen=True, slots=True)
class ElevatorView:
    """One car at the snapshot instant.

    Attributes:
        elevator_id: Id from ``config.json``.
        position: Exact, fractional position in floors.
        floor: Last floor passed (``ElevatorState.floor``); the floor itself when stopped.
        direction: Current or departure direction.
        door: Door state.
        riders: Passengers inside, in boarding order.
        persons: Number of riders.
        load_kg: Sum of the riders' weights.
        queue: Planned stops in serving order (same as ``ElevatorState.queue``).
    """

    elevator_id: str
    position: float
    floor: int
    direction: Direction
    door: DoorState
    riders: tuple[RiderView, ...]
    persons: int
    load_kg: float
    queue: tuple[int, ...]

    def __post_init__(self) -> None:
        """Store ``riders`` and ``queue`` as tuples."""
        _freeze(self, "riders", "queue")


@dataclass(frozen=True, slots=True)
class FloorWaiting:
    """Everyone waiting at one floor, in call order (original time, then request id)."""

    floor: int
    waiting: tuple[WaitingView, ...]

    def __post_init__(self) -> None:
        """Store ``waiting`` as a tuple."""
        _freeze(self, "waiting")


@dataclass(frozen=True, slots=True)
class LiveMetrics:
    """Figures so far (FR-022). ``None`` means "no data yet", not zero.

    Attributes:
        avg_wait_s: Average wait over passengers picked up so far.
        avg_total_s: Average total time over passengers delivered so far.
        waiting: Passengers waiting at floors now.
        riding: Passengers inside cars now.
        delivered: Passengers delivered so far.
        failed_attempts: Boarding attempts that failed so far.
    """

    avg_wait_s: float | None
    avg_total_s: float | None
    waiting: int
    riding: int
    delivered: int
    failed_attempts: int


@dataclass(frozen=True, slots=True)
class Snapshot:
    """The whole run at one instant (FR-027).

    Attributes:
        time_s: Simulated time.
        elevators: One view per configured elevator, in ``config.json`` order.
        floors: Only floors with at least one waiting passenger, ascending.
        metrics: Live metrics.
        pending_requests: File requests whose call time has not come yet.
        finished: No request to come, nobody waiting or riding, every car idle and closed.
    """

    time_s: float
    elevators: tuple[ElevatorView, ...]
    floors: tuple[FloorWaiting, ...]
    metrics: LiveMetrics
    pending_requests: int
    finished: bool

    def __post_init__(self) -> None:
        """Store ``elevators`` and ``floors`` as tuples."""
        _freeze(self, "elevators", "floors")

    def waiting_at(self, floor: int) -> tuple[WaitingView, ...]:
        """Return the passengers waiting at ``floor``, or ``()`` when nobody waits there."""
        for entry in self.floors:
            if entry.floor == floor:
                return entry.waiting
        return ()


def _round2(value: float | None) -> float | None:
    return None if value is None else round(value, 2)


@dataclass(frozen=True, slots=True)
class TimeStats:
    """Average, maximum and nearest-rank 95th percentile of one time measure.

    All three are ``None`` when no passenger was delivered.
    """

    avg: float | None
    max: float | None
    p95: float | None

    def to_dict(self) -> dict[str, float | None]:
        """Return ``{"avg", "max", "p95"}`` rounded to 2 decimals (``None`` kept)."""
        return {"avg": _round2(self.avg), "max": _round2(self.max), "p95": _round2(self.p95)}


@dataclass(frozen=True, slots=True)
class MetricsSummary:
    """The figures written to ``metrics.json`` (FR-021); field order is the key order.

    Attributes:
        dispatcher: Dispatcher name, e.g. ``"FCFS"``.
        seed: Seed of the run.
        traffic_profile: ``traffic.profile`` of the runtime settings.
        finished: Whether the run had finished.
        end_time_s: End of the run if finished, else the current time.
        requests: Rows in ``requests.csv``.
        manual_requests: Manual requests added (``M1``..``Mn``).
        delivered: Passengers delivered.
        failed_attempts: Failed boarding attempts.
        wait: PICKUP minus original call time.
        ride: DROPOFF minus PICKUP.
        total: DROPOFF minus original call time.
    """

    dispatcher: str
    seed: int
    traffic_profile: str
    finished: bool
    end_time_s: float
    requests: int
    manual_requests: int
    delivered: int
    failed_attempts: int
    wait: TimeStats
    ride: TimeStats
    total: TimeStats

    def to_dict(self) -> dict[str, Any]:
        """Return the exact ``metrics.json`` object, times rounded to 2 decimals."""
        return {
            "dispatcher": self.dispatcher,
            "seed": self.seed,
            "traffic_profile": self.traffic_profile,
            "finished": self.finished,
            "end_time_s": round(self.end_time_s, 2),
            "requests": self.requests,
            "manual_requests": self.manual_requests,
            "delivered": self.delivered,
            "failed_attempts": self.failed_attempts,
            "wait": self.wait.to_dict(),
            "ride": self.ride.to_dict(),
            "total": self.total.to_dict(),
        }


@dataclass(frozen=True, slots=True)
class OutputFiles:
    """Paths of the three files written by ``write_outputs``."""

    output_csv: Path
    failed_requests_csv: Path
    metrics_json: Path


class EngineError(Exception):
    """Base class of every engine error."""


@dataclass(frozen=True, slots=True)
class RowProblem:
    """One problem with a request.

    Attributes:
        line: 1-based line in ``requests.csv`` (header = 1); 0 when not tied to a line.
        request_id: The request's id, when known.
        message: Human-readable reason.
    """

    line: int
    request_id: str | None
    message: str

    def __str__(self) -> str:
        """Format as ``line 9 (R8): msg``, ``line 1: msg``, ``M1: msg`` or just ``msg``."""
        if self.line > 0:
            where = f"line {self.line}"
            if self.request_id is not None:
                where += f" ({self.request_id})"
            return f"{where}: {self.message}"
        if self.request_id is not None:
            return f"{self.request_id}: {self.message}"
        return self.message


class RequestFileError(EngineError):
    """``requests.csv`` is invalid, or a request cannot be served by the building.

    It always lists every problem found, so the user sees all of them at once (FR-019).
    """

    def __init__(self, problems: Iterable[RowProblem], path: Path | None = None) -> None:
        """Create the error.

        Args:
            problems: Every problem found, in report order.
            path: The request file, if any.

        Raises:
            ValueError: If ``problems`` is empty.
        """
        self.problems: tuple[RowProblem, ...] = tuple(problems)
        if not self.problems:
            raise ValueError("a RequestFileError needs at least one problem")
        self.path: Path | None = path
        count = len(self.problems)
        noun = "problem" if count == 1 else "problems"
        where = f" in {path}" if path is not None else ""
        lines = [f"{count} {noun} with requests{where}", *(f"  {p}" for p in self.problems)]
        super().__init__("\n".join(lines))

    def __reduce__(self) -> tuple[type[RequestFileError], tuple[Any, ...]]:
        """Rebuild from problems and path, so pickling keeps the error intact."""
        return (type(self), (self.problems, self.path))


class RequestRejectedError(EngineError):
    """A manual request was refused; nothing changed in the engine."""

    def __init__(self, src: int, dst: int, reasons: Iterable[str]) -> None:
        """Create the error.

        Args:
            src: Requested source floor.
            dst: Requested destination floor.
            reasons: One readable reason per broken rule.

        Raises:
            ValueError: If ``reasons`` is empty.
        """
        self.src = src
        self.dst = dst
        self.reasons: tuple[str, ...] = tuple(reasons)
        if not self.reasons:
            raise ValueError("a RequestRejectedError needs at least one reason")
        super().__init__(f"manual request {src}->{dst} refused: " + "; ".join(self.reasons))

    def __reduce__(self) -> tuple[type[RequestRejectedError], tuple[Any, ...]]:
        """Rebuild from the floors and reasons."""
        return (type(self), (self.src, self.dst, self.reasons))


class DispatcherAnswerError(EngineError):
    """The dispatcher answered with an unknown elevator or one that breaks rule 8.

    The engine is failed from that instant on, until ``reset`` (research.md R12).
    """

    def __init__(
        self, request: Request, response: Response, violations: Iterable[Violation]
    ) -> None:
        """Create the error.

        Args:
            request: The request that was being assigned.
            response: The dispatcher's answer.
            violations: What is wrong with the answer.
        """
        self.request = request
        self.response = response
        self.violations: tuple[Violation, ...] = tuple(violations)
        details = "; ".join(str(v) for v in self.violations) or "invalid answer"
        super().__init__(
            f"dispatcher answer for request {request.request_id} "
            f"(elevator {response.elevator_id!r}) rejected: {details}"
        )

    def __reduce__(self) -> tuple[type[DispatcherAnswerError], tuple[Any, ...]]:
        """Rebuild from the request, response and violations."""
        return (type(self), (self.request, self.response, self.violations))


class EngineFailedError(EngineError):
    """The engine stopped after an invalid dispatcher answer; call ``reset()`` first."""

    def __init__(
        self,
        message: str = "the engine failed after an invalid dispatcher answer; call reset() first",
    ) -> None:
        """Create the error with an optional custom message."""
        super().__init__(message)


class OutputWriteError(EngineError):
    """An output file could not be written; no partial files were left."""

    def __init__(self, folder: Path, reason: str) -> None:
        """Create the error.

        Args:
            folder: The output folder.
            reason: Why writing failed.
        """
        self.folder = folder
        self.reason = reason
        super().__init__(f"could not write output files to {folder}: {reason}")

    def __reduce__(self) -> tuple[type[OutputWriteError], tuple[Any, ...]]:
        """Rebuild from the folder and reason."""
        return (type(self), (self.folder, self.reason))


@runtime_checkable
class EngineApi(Protocol):
    """What the GUI may call. ``SimulationEngine`` implements it; a fake may too."""

    @property
    def config(self) -> SimulationConfig:
        """The configuration of the current run (read-only)."""
        ...

    def advance(self, dt_s: float) -> None:
        """Move simulated time forward by exactly ``dt_s`` (> 0, finite)."""
        ...

    def snapshot(self) -> Snapshot:
        """Return the immutable state at the current time, without changing anything."""
        ...

    def add_request(self, src: int, dst: int) -> str:
        """Add a passenger at the current time and return their id (``M1``, ``M2``, ...)."""
        ...

    def reset(self, config: SimulationConfig | None = None) -> None:
        """Restart from time 0 with ``config`` (or the current one); refused if invalid."""
        ...

    def run_to_completion(self) -> MetricsSummary:
        """Advance until the run is finished and return the final metrics."""
        ...

    def write_outputs(self, folder: Path | str) -> OutputFiles:
        """Write ``output.csv``, ``failed_requests.csv`` and ``metrics.json`` into ``folder``."""
        ...
