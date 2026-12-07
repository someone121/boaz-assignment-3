"""CostInsertion dispatcher support: the passenger book (items 5, 12; FR-010, FR-016).

The dispatcher remembers which passengers it assigned to which elevator. It never sees
pickups or dropoffs directly, so ``PassengerBook.reconcile`` infers each passenger's phase
from the elevator's queue and person count. No clock is used and request ids are never parsed.
"""

import dataclasses
from dataclasses import dataclass
from enum import StrEnum

from assignment_3.model import ElevatorState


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


class PassengerBook:
    """Passengers remembered by the dispatcher, held in a list ordered by ``seq``."""

    def __init__(self) -> None:
        """Create an empty book."""
        self._items: list[RememberedPassenger] = []

    def __len__(self) -> int:
        """Return the number of remembered passengers."""
        return len(self._items)

    def add(self, passenger: RememberedPassenger) -> None:
        """Append a passenger.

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
            updated = self._cap_riders(updated, index, state.persons)
        self._items = updated

    @staticmethod
    def _cap_riders(
        items: list[RememberedPassenger], index: int, persons: int
    ) -> list[RememberedPassenger]:
        """Drop the earliest riders of one elevator until at most ``persons`` remain."""
        excess = sum(1 for p in items if p.elevator_index == index and p.phase is Phase.RIDING)
        excess -= persons
        if excess <= 0:
            return items
        kept: list[RememberedPassenger] = []
        for passenger in items:
            if excess > 0 and passenger.elevator_index == index and passenger.phase is Phase.RIDING:
                excess -= 1
                continue
            kept.append(passenger)
        return kept
