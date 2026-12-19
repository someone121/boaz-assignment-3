"""Collective-sweep route planner and departure-direction rule (FR-006 to FR-008, research R5).

``plan_route`` simulates the sweep symbolically and returns the planned stops in serving order.
The engine drives the car to the first stop, and the same tuple is ``ElevatorState.queue``, so the
dispatcher sees exactly the plan the engine carries out. Everything here is pure.

Sweep rules:

1. While any stop lies ahead in the current direction, go to the nearest one. A stop is a rider's
   destination, the source of a waiting passenger going the same way, or, when neither exists,
   the farthest opposite-direction source ahead (the turning point).
2. At a stop, riders for that floor alight, the departure direction is fixed, and waiting
   passengers there whose direction equals it board (their destinations become stops).
3. When nothing lies ahead, reverse.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass

from assignment_3.engine.api import Direction

_SIGN = {Direction.UP: 1, Direction.DOWN: -1, Direction.NONE: 0}
_OPPOSITE = {
    Direction.UP: Direction.DOWN,
    Direction.DOWN: Direction.UP,
    Direction.NONE: Direction.NONE,
}


@dataclass(frozen=True, slots=True)
class Call:
    """A waiting passenger assigned to the car: from ``src`` to ``dst`` (``src != dst``)."""

    src: int
    dst: int

    def __post_init__(self) -> None:
        """Reject a call that goes nowhere.

        Raises:
            ValueError: If ``src == dst``.
        """
        if self.src == self.dst:
            raise ValueError(f"a call must change floor, got {self.src} -> {self.dst}")

    @property
    def direction(self) -> Direction:
        """``UP`` or ``DOWN``: the way the passenger wants to go."""
        return Direction.UP if self.dst > self.src else Direction.DOWN


def _has_stop_toward(
    floor: int, direction: Direction, riders: Sequence[int], waiting: Sequence[Call]
) -> bool:
    """Whether anything is planned beyond ``floor`` in ``direction``.

    A waiting passenger at ``floor`` going that way counts, since their destination lies ahead.
    """
    sign = _SIGN[direction]
    return (
        any(sign * (dst - floor) > 0 for dst in riders)
        or any(sign * (call.src - floor) > 0 for call in waiting)
        or any(call.src == floor and call.direction is direction for call in waiting)
    )


def _idle_direction(floor: int, riders: Sequence[int], waiting: Sequence[Call]) -> Direction:
    """Direction an idle car at ``floor`` takes (R5).

    The first waiting passenger at the floor (call order) decides; otherwise the nearest stop,
    with ties going to the passenger assigned first (riders, then waiting in call order).
    """
    for call in waiting:
        if call.src == floor:
            return call.direction
    targets = [dst for dst in riders if dst != floor] + [call.src for call in waiting]
    if not targets:
        return Direction.NONE
    nearest = min(targets, key=lambda target: abs(target - floor))  # first wins ties
    return Direction.UP if nearest > floor else Direction.DOWN


def departure_direction(
    floor: int, current: Direction, riders: Sequence[int], waiting: Sequence[Call]
) -> Direction:
    """Return the direction a car leaves ``floor`` in, after riders for the floor alighted (R5).

    Keep ``current`` if any stop is still ahead in it, else reverse if any stop is behind, else
    ``NONE``. A waiting passenger at ``floor`` going ``current``'s way counts as a stop ahead
    (their destination lies ahead; the car stopped there for them). An idle car (``current`` is
    ``NONE``) takes the direction of the first waiting passenger at the floor, else that of its
    nearest stop.

    Args:
        floor: The floor the car is stopped at.
        current: The direction it arrived in, or ``NONE`` if idle.
        riders: Destinations of the passengers still on board.
        waiting: Waiting passengers assigned to the car, in call order.

    Returns:
        ``UP``, ``DOWN`` or ``NONE``.
    """
    if current is Direction.NONE:
        return _idle_direction(floor, riders, waiting)
    for candidate in (current, _OPPOSITE[current]):
        if _has_stop_toward(floor, candidate, riders, waiting):
            return candidate
    return Direction.NONE


@dataclass(slots=True)
class _Sweep:
    """Mutable working state of one planning run (private to ``plan_route``)."""

    here: float
    direction: Direction
    riders: list[int]
    waiting: list[Call]
    # The boundary of "ahead": beyond ``start``, or at it too when ``inclusive`` (moving car).
    start: float
    inclusive: bool
    stopped: bool

    def ahead(self, floor: int) -> bool:
        """Whether ``floor`` lies ahead of the boundary in the current direction."""
        offset = _SIGN[self.direction] * (floor - self.start)
        return offset > 0 or (self.inclusive and offset == 0)

    def stop_here(self) -> bool:
        """Whether a stopped car has a stop at its own floor in the current direction."""
        if not self.stopped:
            return False
        floor = int(self.here)  # a stopped car is always at a whole floor
        return floor in self.riders or any(
            call.src == floor and call.direction is self.direction for call in self.waiting
        )

    def next_stop(self) -> int | None:
        """The next stop in the current direction, or ``None`` when nothing lies ahead."""
        if self.stop_here():
            return int(self.here)
        sign = _SIGN[self.direction]
        on_the_way = [dst for dst in self.riders if self.ahead(dst)] + [
            call.src
            for call in self.waiting
            if call.direction is self.direction and self.ahead(call.src)
        ]
        if on_the_way:
            return min(on_the_way, key=lambda floor: sign * floor)
        turning = [call.src for call in self.waiting if self.ahead(call.src)]
        if turning:
            return max(turning, key=lambda floor: sign * floor)
        return None

    def visit(self, floor: int) -> None:
        """Stop at ``floor``: alight, fix the departure direction, board (R5 step 2)."""
        self.here, self.start, self.inclusive, self.stopped = floor, floor, False, True
        self.riders = [dst for dst in self.riders if dst != floor]
        self.direction = departure_direction(floor, self.direction, self.riders, self.waiting)
        boarding = [c for c in self.waiting if c.src == floor and c.direction is self.direction]
        self.waiting = [c for c in self.waiting if c not in boarding]
        self.riders.extend(call.dst for call in boarding)


def _check_arguments(position: float, direction: Direction, reachable: int | None) -> None:
    """Raise ``ValueError`` for an impossible car state."""
    if not math.isfinite(position):
        raise ValueError(f"position must be finite, got {position}")
    if reachable is None:
        if position != int(position):
            raise ValueError(f"a stopped car must be at a floor, got position {position}")
        return
    if direction is Direction.NONE:
        raise ValueError("a moving car (reachable given) needs a direction")
    if _SIGN[direction] * (reachable - position) < 0:
        raise ValueError(f"reachable floor {reachable} is behind position {position}")


def plan_route(
    position: float,
    direction: Direction,
    rider_destinations: Sequence[int],
    waiting: Sequence[Call],
    reachable: int | None = None,
) -> tuple[int, ...]:
    """Return the car's planned stops in serving order (collective sweep, research R5).

    Args:
        position: The car's position in floors; a floor number when it is stopped.
        direction: The direction it is moving in, its departure direction when stopped at a
            floor, or ``NONE`` when idle.
        rider_destinations: Destinations of the passengers on board, in boarding order.
        waiting: Waiting passengers assigned to the car, in call order.
        reachable: For a moving car, the nearest floor in ``direction`` it can still stop at
            (closer floors are not offered and come back on a later pass). ``None`` when the
            car is stopped at ``position``.

    Returns:
        The stops, never the same floor twice in a row; empty when nothing is planned. This is
        ``ElevatorState.queue`` and the first entry is the car's next target.

    Raises:
        ValueError: If a stopped car is between floors, a moving car has no direction,
            ``reachable`` lies behind the car, or a moving car has no stop at or beyond
            ``reachable`` (it is always heading to a reachable planned stop, research R3).
    """
    _check_arguments(position, direction, reachable)
    moving = reachable is not None
    sweep = _Sweep(
        here=position,
        direction=direction,
        riders=list(rider_destinations),
        waiting=list(waiting),
        start=float(reachable) if moving else position,
        inclusive=moving,
        stopped=not moving,
    )
    if moving and sweep.next_stop() is None:
        raise ValueError(
            f"a moving car must have a stop at or beyond its reachable floor {reachable}"
        )
    stops: list[int] = []
    reversals = 0
    while sweep.riders or sweep.waiting:
        if sweep.direction is Direction.NONE:
            sweep.direction = _idle_direction(int(sweep.here), sweep.riders, sweep.waiting)
        target = sweep.next_stop()
        if target is None:
            reversals += 1
            if reversals > 1:  # pragma: no cover - one reversal always finds the next stop
                raise RuntimeError("route planner found no stop in either direction")
            sweep.direction = _OPPOSITE[sweep.direction]
            continue
        reversals = 0
        # Never a consecutive duplicate: after a visit, nobody left at that floor can stop the
        # car there in its departure direction (checked by the property tests).
        stops.append(target)
        sweep.visit(target)
    return tuple(stops)
