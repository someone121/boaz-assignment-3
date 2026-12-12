"""The Follower protocol: a dispatcher that can be kept in step with answers it did not choose.

Used by ``RemoteDispatcher`` (research R5) so the local fallback model stays in sync with
responses that came from the ESP32.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Protocol, runtime_checkable

from assignment_3.model import ElevatorState, Request, Response


@runtime_checkable
class Follower(Protocol):
    """A dispatcher that can be kept in step with answers it did not choose.

    ``isinstance(x, Follower)`` checks only that ``observe`` exists, not its signature.
    """

    def observe(
        self,
        request: Request,
        elevator_states: Sequence[ElevatorState],
        response: Response,
    ) -> None:
        """Apply the same checks and model updates as ``assign``, recording ``response``.

        Args:
            request: The new call.
            elevator_states: One state per elevator, as passed to ``assign``.
            response: The answer chosen elsewhere, to record instead of choosing.

        Raises:
            DispatcherNotConfiguredError: If called before ``configure``.
            ElevatorStatesMismatchError: If ``elevator_states`` do not match the model.
            ValueError: If ``response.request_id != request.request_id`` or the chosen
                elevator breaks rule 8 (does not stop at both ``src`` and ``dst``).
        """
        ...
