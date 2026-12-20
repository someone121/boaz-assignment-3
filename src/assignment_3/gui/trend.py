"""The samples behind the trend chart (007 FR-009, FR-010).

Display-free. The values are the engine's own average total time (``LiveMetrics.avg_total_s``);
this module only remembers some of them and places them in a box. It computes no metric.
"""

from __future__ import annotations

__all__ = ["MAX_SAMPLES", "Trend", "chart_points"]

MAX_SAMPLES = 240
"""Most samples kept; a longer run is thinned evenly."""

_FIRST_GAP_S = 1.0


class Trend:
    """The average total time of the current run, sampled over simulated time.

    Attributes:
        samples: ``(time_s, value_s)`` pairs with strictly increasing times.
        latest: The last value reported, or ``None`` before the first delivery.
    """

    def __init__(self) -> None:
        """Start empty."""
        self.samples: tuple[tuple[float, float], ...] = ()
        self.latest: float | None = None
        self._gap_s = _FIRST_GAP_S

    def record(self, time_s: float, value_s: float | None) -> None:
        """Take the engine's value at ``time_s``.

        ``None`` or a time before the last sample means a new run, which clears the line.

        Args:
            time_s: Simulated time.
            value_s: The engine's average total time so far, or ``None`` without data.
        """
        self.latest = value_s
        if value_s is None or (self.samples and time_s < self.samples[-1][0]):
            self.samples = ()
            self._gap_s = _FIRST_GAP_S
        if value_s is None or (self.samples and time_s < self.samples[-1][0] + self._gap_s):
            return
        self.samples = (*self.samples, (time_s, value_s))
        if len(self.samples) > MAX_SAMPLES:
            self.samples = self.samples[::2]
            self._gap_s *= 2


def chart_points(
    samples: tuple[tuple[float, float], ...], width: float, height: float
) -> tuple[float, ...]:
    """Place samples in a ``width`` x ``height`` box as a flat ``x, y, x, y, ...`` line.

    The box spans the first to the last time, and 0 (bottom) to the highest value (top).

    Args:
        samples: ``(time_s, value_s)`` pairs, times increasing.
        width: Box width in pixels.
        height: Box height in pixels.

    Returns:
        The coordinates, or ``()`` with fewer than two samples.
    """
    if len(samples) < 2:
        return ()
    first, last = samples[0][0], samples[-1][0]
    top = max(value for _, value in samples) or 1.0
    points: list[float] = []
    for time_s, value in samples:
        points += [(time_s - first) / (last - first) * width, height - value / top * height]
    return tuple(points)
