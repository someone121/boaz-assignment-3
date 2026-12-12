"""SCAN dispatcher (feature 004, T006; assignment item 3; spec FR-009, research R3 step 2).

Prefers an elevator already moving toward the source floor that has not passed it; otherwise the
nearest eligible elevator. The passenger's own direction is ignored. Imports only the standard
library, ``assignment_3.model`` and the dispatch base modules.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import ClassVar

from assignment_3.dispatch.base import DispatcherNotConfiguredError
from assignment_3.dispatch.common import (
    Candidate,
    Decision,
    Direction,
    candidates,
    direction,
    index_states,
    make_decision,
    pick_min,
)
from assignment_3.model import (
    DispatcherName,
    ElevatorState,
    Request,
    Response,
    SimulationConfig,
)
from assignment_3.model.rules import response_violations


def _moving_toward(candidate: Candidate, src: int) -> bool:
    """Return whether the elevator travels toward ``src`` and has not reached or passed it."""
    floor = candidate.state.floor
    way = direction(candidate.state)
    return (way is Direction.UP and src > floor) or (way is Direction.DOWN and src < floor)


class ScanDispatcher:
    """Chooses an elevator already moving toward the source, else the nearest one."""

    name: ClassVar[DispatcherName] = DispatcherName.SCAN

    def __init__(self) -> None:
        """Create an unconfigured dispatcher."""
        self._config: SimulationConfig | None = None
        self._last: Decision | None = None

    def configure(self, config: SimulationConfig) -> None:
        """Replace the configuration and forget the last decision.

        Args:
            config: The active configuration.
        """
        self._config = config
        self._last = None

    def assign(self, request: Request, elevator_states: Sequence[ElevatorState]) -> Response:
        """Choose the elevator for ``request`` (FR-009).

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
        eligible = candidates(config, request, elevator_states)
        if not eligible:
            raise ValueError(
                f"no elevator serves request {request.request_id}: "
                f"src {request.src} and dst {request.dst}"
            )
        moving = tuple(c for c in eligible if _moving_toward(c, request.src))
        group = moving if moving else eligible

        def distance(candidate: Candidate) -> int:
            return abs(candidate.state.floor - request.src)

        chosen = pick_min(group, distance)
        self._last = make_decision(
            request.request_id,
            chosen.elevator.id,
            tuple((c.elevator.id, float(distance(c))) for c in group),
        )
        return Response(request_id=request.request_id, elevator_id=chosen.elevator.id)

    def observe(
        self,
        request: Request,
        elevator_states: Sequence[ElevatorState],
        response: Response,
    ) -> None:
        """Check an answer chosen elsewhere; SCAN keeps no per-passenger model.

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
        index_states(config, elevator_states)
        if response.request_id != request.request_id:
            raise ValueError(
                f"response request_id {response.request_id!r} != request {request.request_id!r}"
            )
        violations = response_violations(response, request, config.building)
        if violations:
            raise ValueError(f"invalid response for {request.request_id}: {violations[0]}")

    def last_decision(self) -> Decision | None:
        """Return the diagnostic of the latest ``assign``, or ``None``."""
        return self._last

    def _require_config(self) -> SimulationConfig:
        """Return the configuration or raise if ``configure`` has not been called."""
        if self._config is None:
            raise DispatcherNotConfiguredError()
        return self._config
