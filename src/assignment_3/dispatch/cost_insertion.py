"""CostInsertion dispatcher and its passenger book (items 5, 12; FR-010 to FR-017).

The dispatcher remembers which passengers it assigned to which elevator. It never sees
pickups or dropoffs directly, so ``PassengerBook.reconcile`` infers each passenger's phase
from the elevator's queue and person count. No clock is used and request ids are never parsed.
"""

import dataclasses
import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from enum import StrEnum
from typing import ClassVar, Final

from assignment_3.dispatch.base import DispatcherNotConfiguredError
from assignment_3.dispatch.common import (
    Candidate,
    Decision,
    candidates,
    direction,
    index_states,
    make_decision,
    pick_min,
)
from assignment_3.dispatch.sweep import StopPlan, estimate_plan
from assignment_3.model import (
    DispatcherName,
    ElevatorState,
    Request,
    Response,
    SimulationConfig,
)
from assignment_3.model.rules import response_violations

MAX_REMEMBERED_PER_ELEVATOR: Final[int] = 64
"""Hard cap of the passenger book per elevator (FR-016): the earliest assigned are dropped."""


class Phase(StrEnum):
    """Where a remembered passenger is in its trip."""

    WAITING = "waiting"
    RIDING = "riding"


@dataclass(frozen=True, slots=True)
class RememberedPassenger:
    """A passenger the dispatcher assigned to an elevator.

    Attributes:
        request_id: The request id as received (never parsed).
        src: Pickup floor.
        dst: Destination floor.
        elevator_index: Config index of the assigned elevator.
        seq: Assignment order since the last configure (0, 1, 2, ...).
        phase: Current phase; ``WAITING`` when created.
    """

    request_id: str
    src: int
    dst: int
    elevator_index: int
    seq: int
    phase: Phase = Phase.WAITING


def _classify(passenger: RememberedPassenger, queue: tuple[int, ...]) -> Phase | None:
    """Classify a passenger against a queue.

    Args:
        passenger: The passenger to classify.
        queue: The elevator's queue of stop floors.

    Returns:
        ``None`` if delivered (dst not in the queue), ``WAITING`` if some src stop precedes
        some dst stop, otherwise ``RIDING``.
    """
    if passenger.dst not in queue:
        return None
    for i, floor in enumerate(queue):
        if floor == passenger.src and passenger.dst in queue[i + 1 :]:
            return Phase.WAITING
    return Phase.RIDING


def _drop_earliest(
    items: list[RememberedPassenger],
    matches: Callable[[RememberedPassenger], bool],
    *,
    keep: int,
) -> list[RememberedPassenger]:
    """Drop the earliest (lowest ``seq``) matching passengers until at most ``keep`` match."""
    excess = sum(1 for p in items if matches(p)) - keep
    if excess <= 0:
        return items
    kept: list[RememberedPassenger] = []
    for passenger in items:
        if excess > 0 and matches(passenger):
            excess -= 1
            continue
        kept.append(passenger)
    return kept


class PassengerBook:
    """Passengers remembered by the dispatcher, held in a list ordered by ``seq``.

    At most ``max_per_elevator`` passengers are held per elevator (FR-016 hard cap).
    """

    def __init__(self, max_per_elevator: int | None = None) -> None:
        """Create an empty book.

        Args:
            max_per_elevator: The cap per elevator; ``None`` takes
                ``MAX_REMEMBERED_PER_ELEVATOR`` at creation time.

        Raises:
            ValueError: If the cap is below 1.
        """
        cap = MAX_REMEMBERED_PER_ELEVATOR if max_per_elevator is None else max_per_elevator
        if cap < 1:
            raise ValueError(f"max_per_elevator must be >= 1, got {cap}")
        self._cap = cap
        self._items: list[RememberedPassenger] = []

    def __len__(self) -> int:
        """Return the number of remembered passengers."""
        return len(self._items)

    def add(self, passenger: RememberedPassenger) -> None:
        """Append a passenger, then apply the hard cap on its elevator.

        If the elevator now holds more than the cap, its earliest-assigned passengers (lowest
        ``seq``, whatever their phase) are dropped until it holds exactly the cap.

        Args:
            passenger: The passenger to remember.

        Raises:
            ValueError: If its ``seq`` is not greater than the last one in the book.
        """
        if self._items and passenger.seq <= self._items[-1].seq:
            raise ValueError(
                f"seq {passenger.seq} is not greater than the last seq {self._items[-1].seq}"
            )
        self._items.append(passenger)
        index = passenger.elevator_index
        self._items = _drop_earliest(
            self._items, lambda p: p.elevator_index == index, keep=self._cap
        )

    def passengers(self) -> tuple[RememberedPassenger, ...]:
        """Return all passengers in ``seq`` order (named to avoid shadowing ``all``)."""
        return tuple(self._items)

    def on_elevator(self, index: int) -> tuple[RememberedPassenger, ...]:
        """Return the passengers assigned to one elevator, in ``seq`` order.

        Args:
            index: Config index of the elevator.
        """
        return tuple(p for p in self._items if p.elevator_index == index)

    def clear(self) -> None:
        """Forget every passenger."""
        self._items.clear()

    def reconcile(self, index: int, state: ElevatorState) -> None:
        """Update one elevator's passengers from its reported state.

        Delivered passengers (dst not in the queue) are removed; the others become
        ``WAITING`` (a src stop before a dst stop) or ``RIDING``. Then, if ``state.persons``
        is known and fewer people ride than are remembered as riding, the earliest riders
        (lowest ``seq``) are removed. Other elevators' passengers are untouched.

        Consequence: a state whose queue does not list a remembered passenger's ``dst`` means
        that passenger is delivered. Callers must therefore list the stops of every undelivered
        passenger in each state (the engine does; parity replays must too).

        Args:
            index: Config index of the elevator that reported ``state``.
            state: The elevator's state.
        """
        queue = state.queue
        updated: list[RememberedPassenger] = []
        for passenger in self._items:
            if passenger.elevator_index != index:
                updated.append(passenger)
                continue
            phase = _classify(passenger, queue)
            if phase is not None:
                updated.append(dataclasses.replace(passenger, phase=phase))
        if state.persons is not None:
            updated = _drop_earliest(
                updated,
                lambda p: p.elevator_index == index and p.phase is Phase.RIDING,
                keep=max(state.persons, 0),
            )
        self._items = updated


def _plan(candidate: Candidate, passengers: Sequence[RememberedPassenger]) -> StopPlan:
    """Estimate the plan of one elevator for the given remembered passengers (FR-011).

    Riders are passed in seq order: the contract does not report boarding order, so assignment
    order is the dispatcher's best estimate of it (spec FR-012).
    """
    riders = [(p.seq, p.dst) for p in passengers if p.phase is Phase.RIDING]
    waiting = [(p.seq, p.src, p.dst) for p in passengers if p.phase is Phase.WAITING]
    state = candidate.state
    return estimate_plan(
        candidate.elevator, state.floor, direction(state), state.time_s, riders, waiting
    )


def _dropoff(plan: StopPlan, seq: int) -> float:
    """Return the estimated drop-off time of ``seq`` in ``plan``."""
    for plan_seq, time_s in plan.dropoff_s:
        if plan_seq == seq:
            return time_s
    raise KeyError(seq)  # pragma: no cover - every planned passenger has a drop-off


class CostInsertionDispatcher:
    """Chooses the elevator with the lowest ``new_total + alpha * extra_delay`` (FR-015)."""

    name: ClassVar[DispatcherName] = DispatcherName.COST_INSERTION

    def __init__(self, *, alpha: float) -> None:
        """Create an unconfigured dispatcher.

        Args:
            alpha: Weight of the delay caused to already assigned passengers; no default.

        Raises:
            ValueError: If ``alpha`` is negative or not finite.
        """
        if not math.isfinite(alpha) or alpha < 0.0:
            raise ValueError(f"alpha must be finite and >= 0, got {alpha}")
        self._alpha = alpha
        self._config: SimulationConfig | None = None
        self._book = PassengerBook()
        self._next_seq = 0
        self._last: Decision | None = None

    @property
    def alpha(self) -> float:
        """The weight of the extra delay."""
        return self._alpha

    def configure(self, config: SimulationConfig) -> None:
        """Replace the configuration and forget every passenger; ``alpha`` is kept.

        Args:
            config: The active configuration.
        """
        self._config = config
        self._book.clear()
        self._next_seq = 0
        self._last = None

    def remembered(self) -> tuple[RememberedPassenger, ...]:
        """Return the remembered passengers in assignment order (read-only view)."""
        return self._book.passengers()

    def last_decision(self) -> Decision | None:
        """Return the diagnostic of the latest ``assign`` (scores are costs), or ``None``."""
        return self._last

    def assign(self, request: Request, elevator_states: Sequence[ElevatorState]) -> Response:
        """Choose the elevator for ``request`` and remember the passenger on it.

        Args:
            request: The new call.
            elevator_states: One state per elevator, in any order.

        Returns:
            The response naming the chosen elevator.

        Raises:
            DispatcherNotConfiguredError: If called before ``configure``.
            ElevatorStatesMismatchError: If the states do not match the configured elevators.
            ValueError: If no elevator stops at both ``src`` and ``dst``.
        """
        config = self._require_config()
        self._reconcile(config, elevator_states)
        eligible = candidates(config, request, elevator_states)
        if not eligible:
            raise ValueError(
                f"no elevator serves request {request.request_id}: "
                f"src {request.src} and dst {request.dst}"
            )
        costs = {c.index: self._cost(c, request) for c in eligible}
        chosen = pick_min(eligible, lambda c: costs[c.index])
        self._remember(request, chosen.index)
        self._last = make_decision(
            request.request_id,
            chosen.elevator.id,
            tuple((c.elevator.id, costs[c.index]) for c in eligible),
        )
        return Response(request_id=request.request_id, elevator_id=chosen.elevator.id)

    def observe(
        self,
        request: Request,
        elevator_states: Sequence[ElevatorState],
        response: Response,
    ) -> None:
        """Record an answer chosen elsewhere; ``last_decision`` is left unchanged.

        Args:
            request: The new call.
            elevator_states: One state per elevator, as passed to ``assign``.
            response: The answer chosen elsewhere.

        Raises:
            DispatcherNotConfiguredError: If called before ``configure``.
            ElevatorStatesMismatchError: If the states do not match the configured elevators.
            ValueError: If the request id differs or the elevator breaks rule 8.
        """
        config = self._require_config()
        states = index_states(config, elevator_states)
        if response.request_id != request.request_id:
            raise ValueError(
                f"response request_id {response.request_id!r} != request {request.request_id!r}"
            )
        violations = response_violations(response, request, config.building)
        if violations:
            raise ValueError(f"invalid response for {request.request_id}: {violations[0]}")
        self._reconcile(config, states)
        index = next(
            i for i, e in enumerate(config.building.elevators) if e.id == response.elevator_id
        )
        self._remember(request, index)

    def _cost(self, candidate: Candidate, request: Request) -> float:
        """Cost of giving ``request`` to ``candidate``: ``new_total + alpha * extra`` (R3)."""
        existing = self._book.on_elevator(candidate.index)
        new = RememberedPassenger(
            request.request_id, request.src, request.dst, candidate.index, self._next_seq
        )
        before = _plan(candidate, existing)
        after = _plan(candidate, (*existing, new))
        new_total = _dropoff(after, new.seq) - request.time_s
        extra = 0.0
        for passenger in existing:
            d = _dropoff(after, passenger.seq) - _dropoff(before, passenger.seq)
            extra = extra + (d if d > 0.0 else 0.0)
        return new_total + self._alpha * extra

    def _reconcile(self, config: SimulationConfig, states: Sequence[ElevatorState]) -> None:
        """Update the book from every state, in config order (FR-016)."""
        for index, item in enumerate(index_states(config, states)):
            self._book.reconcile(index, item)

    def _remember(self, request: Request, index: int) -> None:
        """Add the passenger to the book on elevator ``index``."""
        self._book.add(
            RememberedPassenger(request.request_id, request.src, request.dst, index, self._next_seq)
        )
        self._next_seq += 1

    def _require_config(self) -> SimulationConfig:
        """Return the configuration or raise if ``configure`` has not been called."""
        if self._config is None:
            raise DispatcherNotConfiguredError()
        return self._config
