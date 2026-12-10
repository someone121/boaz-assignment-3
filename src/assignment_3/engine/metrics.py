"""Final metrics of a run: wait, ride and total times per delivered passenger (FR-020, R10).

The engine turns each delivered passenger into a ``Journey`` and calls ``build_summary``. Times
are the exact internal ones, not the 2-decimal file values. Averages use ``math.fsum``, so they
do not depend on the order of the passengers; ``p95`` is the nearest-rank value.
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from assignment_3.engine.api import MetricsSummary, TimeStats


@dataclass(frozen=True, slots=True)
class Journey:
    """The three times of one delivered passenger.

    Attributes:
        original_time_s: Time of the original call (metrics are measured from here).
        pickup_s: PICKUP time of the attempt that was served.
        dropoff_s: DROPOFF time.
    """

    original_time_s: float
    pickup_s: float
    dropoff_s: float

    def __post_init__(self) -> None:
        """Reject non-finite times and times out of order.

        Raises:
            ValueError: Unless ``original_time_s <= pickup_s <= dropoff_s``, all finite.
        """
        times = (self.original_time_s, self.pickup_s, self.dropoff_s)
        if not all(math.isfinite(t) for t in times) or not (
            self.original_time_s <= self.pickup_s <= self.dropoff_s
        ):
            raise ValueError(f"impossible journey times {times}")

    @property
    def wait_s(self) -> float:
        """PICKUP minus the original call time."""
        return self.pickup_s - self.original_time_s

    @property
    def ride_s(self) -> float:
        """DROPOFF minus PICKUP."""
        return self.dropoff_s - self.pickup_s

    @property
    def total_s(self) -> float:
        """DROPOFF minus the original call time."""
        return self.dropoff_s - self.original_time_s


def time_stats(values: Iterable[float]) -> TimeStats:
    """Average, maximum and nearest-rank 95th percentile of ``values``.

    Args:
        values: The times, in any order; all finite (``Journey`` guarantees it).

    Returns:
        The statistics; all ``None`` when there are no values.
    """
    ordered = sorted(values)
    if not ordered:
        return TimeStats(None, None, None)
    n = len(ordered)
    return TimeStats(
        avg=math.fsum(ordered) / n,
        max=ordered[-1],
        p95=ordered[(19 * n + 19) // 20 - 1],  # nearest rank ceil(0.95 n), in integers
    )


def build_summary(
    *,
    dispatcher: str,
    seed: int,
    traffic_profile: str,
    finished: bool,
    end_time_s: float,
    requests: int,
    manual_requests: int,
    failed_attempts: int,
    journeys: Sequence[Journey],
) -> MetricsSummary:
    """Build the ``metrics.json`` figures of a run.

    Args:
        dispatcher: The dispatcher's name.
        seed: The run's seed.
        traffic_profile: ``traffic.profile`` of the runtime settings.
        finished: Whether the run had finished.
        end_time_s: End of the run, or the current time if it has not finished.
        requests: Rows in ``requests.csv``.
        manual_requests: Manual requests added.
        failed_attempts: Failed boarding attempts.
        journeys: One per delivered passenger.

    Returns:
        The summary; ``delivered`` is ``len(journeys)``.

    Raises:
        ValueError: If a count is negative or ``end_time_s`` is negative or not finite.
    """
    counts = {
        "requests": requests,
        "manual_requests": manual_requests,
        "failed_attempts": failed_attempts,
    }
    for name, count in counts.items():
        if count < 0:
            raise ValueError(f"{name} must be >= 0, got {count}")
    if not (math.isfinite(end_time_s) and end_time_s >= 0):
        raise ValueError(f"end_time_s must be finite and >= 0, got {end_time_s}")
    return MetricsSummary(
        dispatcher=dispatcher,
        seed=seed,
        traffic_profile=traffic_profile,
        finished=finished,
        end_time_s=end_time_s,
        requests=requests,
        manual_requests=manual_requests,
        delivered=len(journeys),
        failed_attempts=failed_attempts,
        wait=time_stats(j.wait_s for j in journeys),
        ride=time_stats(j.ride_s for j in journeys),
        total=time_stats(j.total_s for j in journeys),
    )
