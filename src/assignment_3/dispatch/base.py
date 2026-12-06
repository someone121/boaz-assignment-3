"""The Dispatcher interface every allocation strategy implements (constitution IV, research R7).

Message order follows the contract: ``configure`` once per run and on every reset, then for each
request ``assign`` with the state of every elevator. Calling ``assign`` first is an error.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Protocol, runtime_checkable

from assignment_3.model import ElevatorState, Request, Response, SimulationConfig


class DispatcherNotConfiguredError(RuntimeError):
    """``assign()`` was called before ``configure()``."""

    def __init__(self, message: str = "assign() was called before configure()") -> None:
        """Create the error with an optional custom message."""
        super().__init__(message)


@runtime_checkable
class Dispatcher(Protocol):
    """An allocation strategy. The engine only ever sees this protocol (Strategy pattern).

    ``isinstance(x, Dispatcher)`` checks only that both methods exist, not their signatures;
    signatures are checked by the type annotations and each dispatcher's own tests.
    """

    def configure(self, config: SimulationConfig) -> None:
        """(Re)initialize the internal model of the elevators from the configuration.

        Called once before the first request of a run and again on every reset.
        """
        ...

    def assign(self, request: Request, elevator_states: Sequence[ElevatorState]) -> Response:
        """Choose the elevator that serves ``request``.

        Args:
            request: The new call.
            elevator_states: One state per elevator, in config.json order, taken at
                ``request.time_s``, with ``persons`` and ``load_kg`` filled and ``queue`` the
                planned stops in serving order.

        Returns:
            ``Response(request.request_id, id)`` for an elevator that stops at ``src`` and ``dst``.

        Raises:
            DispatcherNotConfiguredError: If called before ``configure``.
        """
        ...
