"""One car: its motion, its door cycle and its passenger lists (data-model.md Car, R3, R4).

The car owns the mechanics only. The engine decides who alights, who boards and when, and drives
the phases by calling ``finish_phase`` at ``phase_end_s`` and ``replan`` after any change to the
car's passengers. Motion is closed-form (``MotionProfile``), so positions and event times never
depend on how time is stepped.
"""

from __future__ import annotations

import math
from enum import StrEnum
from typing import Protocol

from assignment_3.dispatch.motion import STOP_TOLERANCE, MotionProfile, plan_motion
from assignment_3.engine.api import Direction, DoorState
from assignment_3.engine.route import Call, departure_direction, plan_route
from assignment_3.model import Elevator, ElevatorState


class CarPassenger(Protocol):
    """What the car needs to know about a passenger it carries or will pick up."""

    @property
    def src(self) -> int:
        """Floor of the passenger's call."""
        ...

    @property
    def dst(self) -> int:
        """Destination floor."""
        ...

    @property
    def weight_kg(self) -> float:
        """Keyed weight of the passenger."""
        ...


class CarState(StrEnum):
    """Phase of the car (research R4)."""

    IDLE = "idle"
    MOVING = "moving"
    DOORS_OPENING = "doors_opening"
    DOORS_OPEN = "doors_open"
    DOORS_CLOSING = "doors_closing"


_DOOR_STATE = {
    CarState.IDLE: DoorState.CLOSED,
    CarState.MOVING: DoorState.CLOSED,
    CarState.DOORS_OPENING: DoorState.OPENING,
    CarState.DOORS_OPEN: DoorState.OPEN,
    CarState.DOORS_CLOSING: DoorState.CLOSING,
}


class Car:
    """The live state of one configured elevator.

    Attributes:
        elevator: Static parameters from config.json.
        index: Position in config.json (the tie-break order).
        state: Current phase.
        phase_start_s: When the current phase began.
        phase_end_s: When it ends; ``None`` while idle.
        origin: Position at ``phase_start_s``.
        motion: The trip being made while moving, else ``None``.
        direction: Direction of travel, or departure direction at a stop; ``NONE`` when idle.
        target: The floor it is moving to or stopped at.
        riders: Passengers inside, in boarding order.
        assigned_waiting: Passengers assigned to this car and still waiting, in call order.
        dwell_end_s: End of the door-open period while the doors are open.
        no_retry_this_visit: Waiting passengers who failed to board at this floor; they are left
            out of the plan until the car arrives at another floor (R6).
    """

    def __init__(self, elevator: Elevator, index: int) -> None:
        """Create the car idle at its initial floor with doors closed."""
        self.elevator = elevator
        self.index = index
        self.state = CarState.IDLE
        self.phase_start_s = 0.0
        self.phase_end_s: float | None = None
        self.origin = float(elevator.initial_floor)
        self.motion: MotionProfile | None = None
        self.direction = Direction.NONE
        self.target = elevator.initial_floor
        self.riders: list[CarPassenger] = []
        self.assigned_waiting: list[CarPassenger] = []
        self.dwell_end_s: float | None = None
        self.no_retry_this_visit: list[CarPassenger] = []

    # --- derived values ----------------------------------------------------------------------

    @property
    def elevator_id(self) -> str:
        """The elevator's id."""
        return self.elevator.id

    @property
    def door_state(self) -> DoorState:
        """``CLOSED`` while idle or moving, else the door phase."""
        return _DOOR_STATE[self.state]

    @property
    def persons(self) -> int:
        """Number of riders."""
        return len(self.riders)

    @property
    def load_kg(self) -> float:
        """Sum of the riders' weights (``math.fsum``, so it does not depend on order)."""
        return math.fsum(rider.weight_kg for rider in self.riders)

    def _travel_sign(self) -> int:
        return 1 if self.target > self.origin else -1

    def _arrived(self, t: float) -> bool:
        return self.phase_end_s is not None and t >= self.phase_end_s

    def position(self, t: float) -> float:
        """Exact position in floors at time ``t``; exactly ``target`` from the arrival time on."""
        if self.motion is None or self._arrived(t):
            return float(self.target)
        return self.origin + self._travel_sign() * self.motion.distance_at(t - self.phase_start_s)

    def velocity(self, t: float) -> float:
        """Signed speed in floors/s at time ``t`` (positive going up); 0 from arrival on."""
        if self.motion is None or self._arrived(t):
            return 0.0
        return self._travel_sign() * self.motion.speed_at(t - self.phase_start_s)

    def last_floor(self, t: float) -> int:
        """Last floor passed: ``floor`` going up, ``ceil`` going down, the floor when stopped."""
        if self.motion is None:
            return self.target
        position = self.position(t)
        return math.floor(position) if self._travel_sign() > 0 else math.ceil(position)

    def _reachable(self, t: float) -> int:
        """Nearest floor ahead the moving car can still stop at (R3, tolerance 1e-9).

        A floor the car has just left (still within the tolerance of it) is never offered: the
        car is moving away from it.
        """
        position = self.position(t)
        speed = abs(self.velocity(t))
        braking = speed * speed / (2 * self.elevator.acceleration_floors_per_s2)
        sign = self._travel_sign()
        just_left = abs(position - self.origin) <= STOP_TOLERANCE
        if sign > 0:
            ahead = math.floor(self.origin) + 1 if just_left else math.ceil(position)
            return max(math.ceil(position + braking - STOP_TOLERANCE), ahead)
        ahead = math.ceil(self.origin) - 1 if just_left else math.floor(position)
        return min(math.floor(position - braking + STOP_TOLERANCE), ahead)

    def _calls(self) -> tuple[Call, ...]:
        return tuple(Call(p.src, p.dst) for p in self.assigned_waiting if not self.is_held(p))

    def _rider_destinations(self) -> tuple[int, ...]:
        return tuple(rider.dst for rider in self.riders)

    def route(self, t: float) -> tuple[int, ...]:
        """Planned stops in serving order at time ``t`` (``ElevatorState.queue``, R5)."""
        if self.motion is None:
            return plan_route(
                self.target, self.direction, self._rider_destinations(), self._calls()
            )
        return plan_route(
            self.position(t),
            self.direction,
            self._rider_destinations(),
            self._calls(),
            reachable=self._reachable(t),
        )

    def to_state(self, t: float) -> ElevatorState:
        """The contract message for this car at ``t``; ``persons`` and ``load_kg`` always set."""
        return ElevatorState(
            self.elevator_id,
            t,
            self.last_floor(t),
            self.route(t),
            self.persons,
            self.load_kg,
        )

    # --- passenger lists ----------------------------------------------------------------------

    def add_waiting(self, passenger: CarPassenger) -> None:
        """Assign a waiting passenger to this car (call order)."""
        self.assigned_waiting.append(passenger)

    def remove_waiting(self, passenger: CarPassenger) -> None:
        """Remove a waiting passenger (the same object).

        Raises:
            ValueError: If the passenger is not waiting for this car.
        """
        for i, candidate in enumerate(self.assigned_waiting):
            if candidate is passenger:
                del self.assigned_waiting[i]
                return
        raise ValueError(f"passenger {passenger!r} is not waiting for {self.elevator_id}")

    def hold(self, passenger: CarPassenger) -> None:
        """Keep a passenger who could not board from making the car stop here again (R6).

        The passenger stays out of the plan until the car arrives at another floor (a departure
        that is undone at the same instant does not count). A passenger whose re-request goes to
        another car may stay listed here; it is only read for this car's waiting passengers.
        A car with nothing else to do stays idle: a passenger who failed on an otherwise empty
        car is too heavy for it, and reopening would only fail again.
        """
        if not self.is_held(passenger):
            self.no_retry_this_visit.append(passenger)

    def is_held(self, passenger: CarPassenger) -> bool:
        """Whether the passenger (the same object) failed to board on this visit."""
        return any(held is passenger for held in self.no_retry_this_visit)

    def board(self, passenger: CarPassenger) -> None:
        """Add a rider (boarding order)."""
        self.riders.append(passenger)

    def alight_all_for(self, floor: int) -> list[CarPassenger]:
        """Remove and return the riders whose destination is ``floor``, in boarding order."""
        leaving = [rider for rider in self.riders if rider.dst == floor]
        self.riders = [rider for rider in self.riders if rider.dst != floor]
        return leaving

    def fix_departure_direction(self) -> Direction:
        """Set and return the departure direction at the current floor (R5)."""
        self.direction = departure_direction(
            self.target, self.direction, self._rider_destinations(), self._calls()
        )
        return self.direction

    # --- phases -------------------------------------------------------------------------------

    def replan(self, t: float) -> None:
        """React at ``t`` to a change in the car's passengers.

        An idle car departs (doors open here or it starts moving); a moving car re-targets from
        its current position and speed if its first planned stop changed. A car that started
        moving from rest at this very instant has not left its floor, so it departs again from
        there. A car with doors not closed waits for its door phase to end, so it never moves
        with doors open.
        """
        if self.state is CarState.IDLE:
            self._depart(t, self.target, Direction.NONE)
        elif self.state is CarState.MOVING and self.motion is not None:
            if t == self.phase_start_s and self.motion.v0 == 0:
                self._depart(t, round(self.origin), self.direction)
                return
            first = self.route(t)[0]
            if first != self.target:
                self._retarget(t, first)

    def finish_phase(self, t: float) -> None:
        """End the current phase at ``t`` (its ``phase_end_s``) and start the next one.

        Doors become fully open with a zero dwell (``phase_end_s == t``): the engine must
        handle alighting and boarding at that same instant, extending the dwell with
        ``extend_dwell``, before it ends the open phase.

        Raises:
            RuntimeError: If the car is idle (no phase pending).
            ValueError: If ``t`` is not the phase's end time.
        """
        if self.phase_end_s is None:
            raise RuntimeError(f"car {self.elevator_id} has no phase to finish")
        if t != self.phase_end_s:
            raise ValueError(f"phase of {self.elevator_id} ends at {self.phase_end_s}, not {t}")
        if self.state is CarState.MOVING:
            self.origin, self.motion = float(self.target), None
            self.no_retry_this_visit.clear()  # arriving elsewhere ends the visit (R6)
            self._start(CarState.DOORS_OPENING, t, t + self.elevator.door_open_s)
        elif self.state is CarState.DOORS_OPENING:
            self.dwell_end_s = t
            self._start(CarState.DOORS_OPEN, t, t)
        elif self.state is CarState.DOORS_OPEN:
            self.dwell_end_s = None
            self._start(CarState.DOORS_CLOSING, t, t + self.elevator.door_close_s)
        else:  # DOORS_CLOSING
            self._depart(t, self.target, self.direction)

    def extend_dwell(self, seconds: float) -> None:
        """Keep the doors open ``seconds`` longer (boarding or alighting time).

        Raises:
            RuntimeError: If the doors are not open.
            ValueError: If ``seconds`` is negative.
        """
        if self.state is not CarState.DOORS_OPEN or self.dwell_end_s is None:
            raise RuntimeError(f"car {self.elevator_id} doors are not open")
        if seconds < 0:
            raise ValueError(f"dwell extension must be >= 0, got {seconds}")
        self.dwell_end_s += seconds
        self.phase_end_s = self.dwell_end_s

    def _start(self, state: CarState, t: float, end: float | None) -> None:
        self.state, self.phase_start_s, self.phase_end_s = state, t, end

    def _depart(self, t: float, floor: int, direction: Direction) -> None:
        """Leave a stop (or idleness) at ``floor``: idle, open here, or move to the next stop."""
        self.origin, self.motion, self.target = float(floor), None, floor
        stops = plan_route(floor, direction, self._rider_destinations(), self._calls())
        if not stops:
            self.direction = Direction.NONE
            self._start(CarState.IDLE, t, None)
        elif stops[0] == floor:
            self.direction = direction
            self.fix_departure_direction()  # a reopening may serve a call the other way
            self._start(CarState.DOORS_OPENING, t, t + self.elevator.door_open_s)
        else:
            self.direction = Direction.UP if stops[0] > floor else Direction.DOWN
            self.motion = self._plan(abs(stops[0] - floor), 0.0)
            self.target = stops[0]
            self._start(CarState.MOVING, t, t + self.motion.duration_s)

    def _retarget(self, t: float, new_target: int) -> None:
        """Start a new trip to ``new_target`` from the current position and speed (R3)."""
        position, speed = self.position(t), abs(self.velocity(t))
        self.origin, self.target = position, new_target
        self.motion = self._plan(abs(new_target - position), speed)
        self._start(CarState.MOVING, t, t + self.motion.duration_s)

    def _plan(self, distance: float, v0: float) -> MotionProfile:
        return plan_motion(
            distance,
            v0,
            self.elevator.max_speed_floors_per_s,
            self.elevator.acceleration_floors_per_s2,
        )
