"""Run-time domain values used by the engine: Passenger and Stop (data-model.md). Track A.

A passenger who finds the elevator full at ``src`` re-requests as ``"<original>-2"``,
``"<original>-3"``, ... The original id is never parsed, and all keyed random values (boarding
time, weight) and all metrics keep using the original id and original time.
"""

from dataclasses import dataclass, replace

from assignment_3.model.messages import Request


@dataclass(frozen=True, slots=True)
class Passenger:
    """One person travelling from ``src`` to ``dst``, across all of their request attempts.

    Attributes:
        original_request_id: Id of the first request; the key for keyed random values.
        original_time_s: Time of the first request; metrics are measured from here.
        src: Origin floor.
        dst: Destination floor.
        weight_kg: Body weight, drawn once from ``passenger_weight``.
        attempt: 1 for the original request, k for the re-request ``"<original>-k"``.
    """

    original_request_id: str
    original_time_s: float
    src: int
    dst: int
    weight_kg: float
    attempt: int = 1

    def __post_init__(self) -> None:
        """Reject an attempt number below 1.

        Raises:
            TypeError: If ``attempt`` is not an integer (``bool`` is not accepted).
            ValueError: If ``attempt`` is below 1.
        """
        if isinstance(self.attempt, bool) or not isinstance(self.attempt, int):
            raise TypeError(f"attempt must be an integer, got {self.attempt!r}")
        if self.attempt < 1:
            raise ValueError(f"attempt must be at least 1, got {self.attempt}")

    @property
    def current_request_id(self) -> str:
        """The id of the current attempt: ``"R17"``, then ``"R17-2"``, ``"R17-3"``, ..."""
        if self.attempt == 1:
            return self.original_request_id
        return f"{self.original_request_id}-{self.attempt}"

    def retry(self) -> "Passenger":
        """Return the same passenger on the next attempt (everything else unchanged)."""
        return replace(self, attempt=self.attempt + 1)

    def to_request(self, time_s: float) -> Request:
        """Build the Request for the current attempt, made at ``time_s``."""
        return Request(
            request_id=self.current_request_id, time_s=time_s, src=self.src, dst=self.dst
        )


@dataclass(frozen=True, slots=True)
class Stop:
    """A planned stop: the floor and the request ids boarding and alighting there.

    Both tuples may be empty (for example a repositioning move).
    """

    floor: int
    boarding: tuple[str, ...] = ()
    alighting: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        """Store the request ids as tuples, so the stop stays immutable and hashable.

        Raises:
            TypeError: If ``boarding`` or ``alighting`` is a single string, not a collection.
        """
        for name in ("boarding", "alighting"):
            ids = getattr(self, name)
            if isinstance(ids, str):
                raise TypeError(f"{name} must be a collection of request ids, not {ids!r}")
            object.__setattr__(self, name, tuple(ids))
