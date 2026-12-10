"""Stop-plan estimator for CostInsertion (feature 004, T009; spec FR-011 to FR-014).

``estimate_plan`` orders the stops of one elevator with the same collective-sweep rule as the
engine's route planner (003 research R5, 004 research R2) and times them with the shared
``travel_time`` helper in the exact operation order of research R3, so a C++ port on the ESP32
gives bit-identical doubles. It is pure and imports nothing from the engine.

Sweep rules:

1. While any stop lies ahead in the current direction, go to the nearest one. A stop is a rider's
   destination, the source of a waiting passenger going the same way, or, when neither exists,
   the farthest opposite-direction source ahead (the turning point).
2. At a stop, riders for that floor alight, the departure direction is fixed, and waiting
   passengers there whose direction equals it board.
3. When nothing lies ahead, reverse. An idle car goes toward its nearest stop; on a tie the
   riders win over the waiting passengers, and within each group the lowest seq wins (as
   ``engine/route.py``). Idle at a floor where passengers wait, it takes the direction of the
   first of them.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Final

from assignment_3.dispatch.common import Direction
from assignment_3.dispatch.motion import travel_time
from assignment_3.model import Elevator

_SIGN: Final = {Direction.UP: 1, Direction.DOWN: -1, Direction.NONE: 0}
_OPPOSITE: Final = {
    Direction.UP: Direction.DOWN,
    Direction.DOWN: Direction.UP,
    Direction.NONE: Direction.NONE,
}

_Rider = tuple[int, int]  # (seq, dst)
_Waiting = tuple[int, int, int]  # (seq, src, dst)


@dataclass(frozen=True, slots=True)
class PlannedStop:
    """One stop of a plan with its times.

    Attributes:
        floor: The floor stopped at.
        arrive_s: Arrival time, after travel.
        open_s: ``arrive_s + door_open_s``; the pickup and drop-off time of this stop.
        depart_s: ``open_s + mean * (alight + board) + door_close_s``.
        alighting: Seqs of the passengers dropped here, in seq order.
        boarding: Seqs of the passengers picked up here, in seq order.
    """

    floor: int
    arrive_s: float
    open_s: float
    depart_s: float
    alighting: tuple[int, ...]
    boarding: tuple[int, ...]


@dataclass(frozen=True, slots=True)
class StopPlan:
    """The estimated stops of one elevator.

    Attributes:
        stops: The stops in serving order.
        dropoff_s: ``(seq, drop-off time)`` of every passenger, ordered by seq.
    """

    stops: tuple[PlannedStop, ...]
    dropoff_s: tuple[tuple[int, float], ...]


def _direction_of(src: int, dst: int) -> Direction:
    return Direction.UP if dst > src else Direction.DOWN


def _has_stop_toward(
    floor: int, direction: Direction, riders: Sequence[_Rider], waiting: Sequence[_Waiting]
) -> bool:
    """Whether anything is planned beyond ``floor`` in ``direction`` (or boards there that way)."""
    sign = _SIGN[direction]
    return (
        any(sign * (dst - floor) > 0 for _, dst in riders)
        or any(sign * (src - floor) > 0 for _, src, _ in waiting)
        or any(src == floor and _direction_of(src, dst) is direction for _, src, dst in waiting)
    )


def _idle_direction(floor: int, riders: Sequence[_Rider], waiting: Sequence[_Waiting]) -> Direction:
    """Direction of an idle car at ``floor``: first waiting passenger here, else nearest stop.

    Mirrors ``engine/route.py``: on a distance tie the riders come first, then the waiting
    passengers, each group in the order held: riders in boarding order (as given, then boarders
    appended), waiting passengers in seq order.
    """
    for _, src, dst in waiting:
        if src == floor:
            return _direction_of(floor, dst)
    targets = [dst for _, dst in riders if dst != floor] + [src for _, src, _ in waiting]
    if not targets:
        return Direction.NONE
    nearest = min(targets, key=lambda target: abs(target - floor))  # first wins ties
    return Direction.UP if nearest > floor else Direction.DOWN


def _departure_direction(
    floor: int, current: Direction, riders: Sequence[_Rider], waiting: Sequence[_Waiting]
) -> Direction:
    """Direction the car leaves ``floor`` in, after the riders for it alighted."""
    if current is Direction.NONE:
        return _idle_direction(floor, riders, waiting)
    for candidate in (current, _OPPOSITE[current]):
        if _has_stop_toward(floor, candidate, riders, waiting):
            return candidate
    return Direction.NONE


@dataclass(slots=True)
class _Sweep:
    """Mutable working state of one planning run (private)."""

    floor: int
    direction: Direction
    riders: list[_Rider]
    waiting: list[_Waiting]

    def _stop_here(self) -> bool:
        return any(dst == self.floor for _, dst in self.riders) or any(
            src == self.floor and _direction_of(src, dst) is self.direction
            for _, src, dst in self.waiting
        )

    def next_stop(self) -> int | None:
        """The next stop in the current direction, or ``None`` when nothing lies ahead."""
        if self._stop_here():
            return self.floor
        sign = _SIGN[self.direction]
        on_the_way = [dst for _, dst in self.riders if sign * (dst - self.floor) > 0] + [
            src
            for _, src, dst in self.waiting
            if _direction_of(src, dst) is self.direction and sign * (src - self.floor) > 0
        ]
        if on_the_way:
            return min(on_the_way, key=lambda floor: sign * floor)
        turning = [src for _, src, _ in self.waiting if sign * (src - self.floor) > 0]
        if turning:
            return max(turning, key=lambda floor: sign * floor)
        return None

    def visit(self, floor: int) -> tuple[tuple[int, ...], tuple[int, ...]]:
        """Stop at ``floor``; return the seqs that alight and the seqs that board."""
        self.floor = floor
        alighting = tuple(sorted(seq for seq, dst in self.riders if dst == floor))
        self.riders = [r for r in self.riders if r[1] != floor]
        self.direction = _departure_direction(floor, self.direction, self.riders, self.waiting)
        boarding = [
            w for w in self.waiting if w[1] == floor and _direction_of(w[1], w[2]) is self.direction
        ]
        self.waiting = [w for w in self.waiting if w not in boarding]
        self.riders.extend((seq, dst) for seq, _, dst in boarding)
        return alighting, tuple(sorted(seq for seq, _, _ in boarding))


def _order_stops(
    start_floor: int,
    start_dir: Direction,
    riders: Sequence[_Rider],
    waiting: Sequence[_Waiting],
) -> list[tuple[int, tuple[int, ...], tuple[int, ...]]]:
    """Run the sweep: ``(floor, alighting seqs, boarding seqs)`` per stop, in serving order."""
    sweep = _Sweep(start_floor, start_dir, list(riders), list(waiting))
    order: list[tuple[int, tuple[int, ...], tuple[int, ...]]] = []
    reversals = 0
    while sweep.riders or sweep.waiting:
        if sweep.direction is Direction.NONE:
            sweep.direction = _idle_direction(sweep.floor, sweep.riders, sweep.waiting)
        target = sweep.next_stop()
        if target is None:
            reversals += 1
            if reversals > 1:  # pragma: no cover - one reversal always finds the next stop
                raise RuntimeError("stop planner found no stop in either direction")
            sweep.direction = _OPPOSITE[sweep.direction]
            continue
        reversals = 0
        alighting, boarding = sweep.visit(target)
        order.append((target, alighting, boarding))
    return order


def _time_stops(
    elevator: Elevator,
    start_floor: int,
    start_time: float,
    order: Sequence[tuple[int, tuple[int, ...], tuple[int, ...]]],
) -> StopPlan:
    """Time the stops step by step in the research R3 order."""
    speed = elevator.max_speed_floors_per_s
    accel = elevator.acceleration_floors_per_s2
    mean = elevator.boarding_time_s.mean
    t = start_time
    prev = start_floor
    stops: list[PlannedStop] = []
    dropoffs: list[tuple[int, float]] = []
    for floor, alighting, boarding in order:
        t = t + travel_time(float(abs(floor - prev)), speed, accel)
        arrive = t
        opened = t + elevator.door_open_s
        t = opened + mean * float(len(alighting) + len(boarding))
        t = t + elevator.door_close_s
        stops.append(PlannedStop(floor, arrive, opened, t, alighting, boarding))
        dropoffs.extend((seq, opened) for seq in alighting)
        prev = floor
    return StopPlan(stops=tuple(stops), dropoff_s=tuple(sorted(dropoffs)))


def _check_floors(
    elevator: Elevator, riders: Sequence[_Rider], waiting: Sequence[_Waiting]
) -> None:
    """Raise ``ValueError`` for an unserved passenger floor or a waiting passenger going nowhere.

    The start floor is not checked: it is the last floor passed (``ElevatorState.floor``), which
    an elevator serving only some floors may pass without stopping there.
    """
    floors = [dst for _, dst in riders]
    floors += [f for _, src, dst in waiting for f in (src, dst)]
    for floor in floors:
        if not elevator.stops_at(floor):
            raise ValueError(f"floor {floor} is not served by elevator {elevator.id}")
    for seq, src, dst in waiting:
        if src == dst:
            raise ValueError(f"waiting passenger {seq} has src == dst == {src}")


def estimate_plan(
    elevator: Elevator,
    start_floor: int,
    start_dir: Direction,
    start_time: float,
    riders: Sequence[tuple[int, int]],
    waiting: Sequence[tuple[int, int, int]],
) -> StopPlan:
    """Estimate the stops and times of one elevator, starting at rest (FR-011 to FR-014).

    Args:
        elevator: The elevator (speed, acceleration, door times, mean boarding time).
        start_floor: The floor the car is at (``ElevatorState.floor``).
        start_dir: Its direction (FR-007); ``NONE`` when idle.
        start_time: ``ElevatorState.time_s``.
        riders: ``(seq, dst)`` of the passengers on board, in boarding order (kept as given,
            like the engine's riders; it decides idle ties between riders).
        waiting: ``(seq, src, dst)`` of the passengers still to be picked up, ascending seq.

    Returns:
        The plan: stops in serving order and every passenger's drop-off time.

    Raises:
        ValueError: If a passenger floor (a rider's ``dst``, a waiting ``src`` or ``dst``) is
            not served by ``elevator``, or a waiting passenger has ``src == dst``. The start
            floor may be one the elevator passes without serving.
    """
    _check_floors(elevator, riders, waiting)
    order = _order_stops(start_floor, start_dir, list(riders), sorted(waiting))
    return _time_stops(elevator, start_floor, start_time, order)
