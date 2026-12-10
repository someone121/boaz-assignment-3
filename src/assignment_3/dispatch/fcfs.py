"""TEMPORARY first-come-first-served dispatcher, until feature 004 (research R7, clarify Q2).

Picks the eligible elevator expected to become free first, using only its ``ElevatorState``.
Feature 004 may replace it; the engine only ever sees the ``Dispatcher`` protocol.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import ClassVar

from assignment_3.dispatch.base import DispatcherNotConfiguredError
from assignment_3.dispatch.motion import travel_time
from assignment_3.model import (
    Building,
    DispatcherName,
    Elevator,
    ElevatorState,
    Request,
    Response,
    SimulationConfig,
)


def _has_room(elevator: Elevator, state: ElevatorState) -> bool:
    """Rule 3: below both limits. A missing ``persons`` or ``load_kg`` counts as 0."""
    persons = state.persons or 0
    load_kg = state.load_kg or 0.0
    return persons < elevator.max_persons and load_kg < elevator.max_weight_kg


class FcfsDispatcher:
    """First-come-first-served: the eligible elevator expected to become free first.

    TEMPORARY until feature 004. Selection rule (contracts/dispatch-api.md):

    1. Eligible: elevators that stop at both ``src`` and ``dst``, in configuration order.
    2. Free time: ``state.time_s`` plus, for each consecutive stop of ``state.queue`` starting at
       ``state.floor``, the rest-to-rest travel time plus ``door_open_s + door_close_s``.
       Boarding is not counted.
    3. Room: ``persons < max_persons`` and ``load_kg < max_weight_kg``.
    4. Smallest free time among eligible elevators with room; if none has room, among all
       eligible elevators. Ties go to the one listed first in config.json (ids are never compared).
    """

    name: ClassVar[DispatcherName] = DispatcherName.FCFS

    def __init__(self) -> None:
        """Create an unconfigured dispatcher; call ``configure`` before ``assign``."""
        self._building: Building | None = None

    def configure(self, config: SimulationConfig) -> None:
        """Replace the internal model of the elevators with the one in ``config``."""
        self._building = config.building

    @staticmethod
    def _free_time(elevator: Elevator, state: ElevatorState) -> float:
        """Return when ``elevator`` is expected to finish its planned stops (rule 2).

        ``state.time_s`` for an empty queue.
        """
        doors = elevator.door_open_s + elevator.door_close_s
        free_at, here = state.time_s, state.floor
        for stop in state.queue:
            trip = travel_time(
                abs(stop - here),
                elevator.max_speed_floors_per_s,
                elevator.acceleration_floors_per_s2,
            )
            free_at += trip + doors
            here = stop
        return free_at

    def assign(self, request: Request, elevator_states: Sequence[ElevatorState]) -> Response:
        """Choose the elevator for ``request`` by the FCFS rule.

        Args:
            request: The new call.
            elevator_states: The state of every elevator at ``request.time_s``.

        Returns:
            The response naming the chosen elevator.

        Raises:
            DispatcherNotConfiguredError: If called before ``configure``.
            ValueError: If no elevator stops at both floors, an eligible elevator has no state,
                or an elevator has more than one state. States of elevators not in the
                configured building are ignored; missing ``persons``/``load_kg`` count as 0.
        """
        building = self._configured()
        eligible = building.eligible_elevators(request.src, request.dst)
        if not eligible:
            raise ValueError(
                f"no elevator stops at both {request.src} and {request.dst} "
                f"for request {request.request_id}"
            )
        states: dict[str, ElevatorState] = {}
        for state in elevator_states:
            if state.elevator_id in states:
                raise ValueError(f"duplicate elevator state for {state.elevator_id}")
            states[state.elevator_id] = state
        missing = [elevator.id for elevator in eligible if elevator.id not in states]
        if missing:
            raise ValueError(f"no elevator state given for {', '.join(missing)}")
        candidates = [(elevator, states[elevator.id]) for elevator in eligible]
        pool = [pair for pair in candidates if _has_room(*pair)] or candidates
        # min() keeps the first of equal keys, so ties go to configuration order.
        chosen, _ = min(pool, key=lambda pair: self._free_time(*pair))
        return Response(request.request_id, chosen.id)

    def _configured(self) -> Building:
        if self._building is None:
            raise DispatcherNotConfiguredError()
        return self._building
