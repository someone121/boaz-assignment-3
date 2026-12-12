"""First-come-first-served dispatcher (feature 004, FR-008, research R3 and R4).

Picks the eligible elevator expected to become free first, using only its ``ElevatorState``.
It keeps no passenger model, so ``observe`` only validates.

Imports only the standard library, ``assignment_3.model`` and ``assignment_3.dispatch``
(``base``, ``common``, ``follower``, ``motion``).
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import ClassVar

from assignment_3.dispatch.base import DispatcherNotConfiguredError
from assignment_3.dispatch.common import (
    Decision,
    candidates,
    index_states,
    make_decision,
    pick_min,
)
from assignment_3.dispatch.motion import travel_time
from assignment_3.model import (
    DispatcherName,
    Elevator,
    ElevatorState,
    Request,
    Response,
    SimulationConfig,
)
from assignment_3.model.rules import response_violations


class FcfsDispatcher:
    """First-come-first-served: the eligible elevator expected to become free first.

    Selection rule (FR-008, research R3 step 1):

    1. Candidates: elevators that stop at both ``src`` and ``dst``, in configuration order,
       restricted to those with room unless all are full (``common.candidates``).
    2. Free time: starting at ``state.time_s``, for each consecutive pair of
       ``[floor] + queue`` add the rest-to-rest travel time, then ``door_open_s``, then
       ``door_close_s``, one addition at a time. Boarding is not counted.
    3. The smallest free time wins; ties go to the elevator listed first in config.json.
    """

    name: ClassVar[DispatcherName] = DispatcherName.FCFS

    def __init__(self) -> None:
        """Create an unconfigured dispatcher; call ``configure`` before ``assign``."""
        self._config: SimulationConfig | None = None
        self._last: Decision | None = None

    def configure(self, config: SimulationConfig) -> None:
        """Replace the internal model with ``config`` and forget the last decision."""
        self._config = config
        self._last = None

    @staticmethod
    def _free_time(elevator: Elevator, state: ElevatorState) -> float:
        """Return when ``elevator`` is expected to finish its planned stops (R3 step 1).

        ``state.time_s`` for an empty queue.
        """
        t = state.time_s
        previous = state.floor
        for stop in state.queue:
            t = t + travel_time(
                float(abs(stop - previous)),
                elevator.max_speed_floors_per_s,
                elevator.acceleration_floors_per_s2,
            )
            t = t + elevator.door_open_s
            t = t + elevator.door_close_s
            previous = stop
        return t

    def assign(self, request: Request, elevator_states: Sequence[ElevatorState]) -> Response:
        """Choose the elevator for ``request`` by the FCFS rule and record the decision.

        Args:
            request: The new call.
            elevator_states: One state per configured elevator, in any order.

        Returns:
            The response naming the chosen elevator.

        Raises:
            DispatcherNotConfiguredError: If called before ``configure``.
            ElevatorStatesMismatchError: If the states are unknown, duplicated or missing.
            ValueError: If no elevator stops at both ``src`` and ``dst``.
        """
        config = self._configured()
        pool = candidates(config, request, elevator_states)
        if not pool:
            raise ValueError(
                f"no elevator stops at both {request.src} and {request.dst} "
                f"for request {request.request_id}"
            )
        scored = [(c, self._free_time(c.elevator, c.state)) for c in pool]
        chosen, _ = pick_min(scored, key=lambda pair: pair[1])
        self._last = make_decision(
            request.request_id,
            chosen.elevator.id,
            tuple((c.elevator.id, free_at) for c, free_at in scored),
        )
        return Response(request.request_id, chosen.elevator.id)

    def observe(
        self,
        request: Request,
        elevator_states: Sequence[ElevatorState],
        response: Response,
    ) -> None:
        """Check an answer chosen elsewhere; FCFS keeps no passengers, so nothing is recorded.

        Args:
            request: The new call.
            elevator_states: One state per configured elevator, as passed to ``assign``.
            response: The answer chosen elsewhere.

        Raises:
            DispatcherNotConfiguredError: If called before ``configure``.
            ElevatorStatesMismatchError: If the states do not match the configuration.
            ValueError: If the response answers another request or breaks rule 8.
        """
        config = self._configured()
        index_states(config, elevator_states)
        if response.request_id != request.request_id:
            raise ValueError(
                f"response answers request {response.request_id}, not {request.request_id}"
            )
        violations = response_violations(response, request, config.building)
        if violations:
            raise ValueError(
                f"invalid response for request {request.request_id}: "
                + "; ".join(str(v) for v in violations)
            )

    def last_decision(self) -> Decision | None:
        """Return the diagnostic of the latest ``assign``, or ``None`` after ``configure``."""
        return self._last

    def _configured(self) -> SimulationConfig:
        """Return the active config or raise ``DispatcherNotConfiguredError``."""
        if self._config is None:
            raise DispatcherNotConfiguredError()
        return self._config
