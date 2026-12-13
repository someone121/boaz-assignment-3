"""Pace logic of the GUI: the speed factor and the frame clock (FR-014, FR-015, research R3).

This module is display-free: it never imports tkinter.
"""

from __future__ import annotations

import math
import time
from collections.abc import Callable

MIN_SPEED: float = 0.125
MAX_SPEED: float = 64.0
DEFAULT_MAX_STEP_S: float = 0.25


class SpeedControl:
    """The simulation speed factor, always within ``MIN_SPEED`` and ``MAX_SPEED``.

    Attributes:
        factor: Simulated seconds per real second.
    """

    def __init__(self, factor: float = 1.0) -> None:
        """Create the control with a start factor clamped into the allowed range.

        Args:
            factor: Requested start factor (for example ``gui.speed_factor``); a value that
                is not finite falls back to 1.0.
        """
        start = factor if math.isfinite(factor) else 1.0
        self.factor: float = min(max(start, MIN_SPEED), MAX_SPEED)

    def faster(self) -> None:
        """Double the factor, stopping at ``MAX_SPEED``."""
        self.factor = min(self.factor * 2, MAX_SPEED)

    def slower(self) -> None:
        """Halve the factor, stopping at ``MIN_SPEED``."""
        self.factor = max(self.factor / 2, MIN_SPEED)

    @property
    def label(self) -> str:
        """Return the factor as text, such as ``×1``, ``×1/8`` or ``×64``."""
        factor = self.factor
        if factor >= 1:
            return f"×{factor:g}"
        inverse = 1 / factor
        if inverse == int(inverse):
            return f"×1/{int(inverse)}"
        return f"×{factor:g}"


class FrameClock:
    """Measures real time between frames, capped so one stall cannot jump far.

    Attributes:
        now: Monotonic time source in seconds (injectable for tests).
        max_step_s: Largest real time counted for one frame.
    """

    def __init__(
        self,
        now: Callable[[], float] = time.perf_counter,
        max_step_s: float = DEFAULT_MAX_STEP_S,
    ) -> None:
        """Create the clock; the first tick returns 0.0 until a reference exists.

        Args:
            now: Monotonic time source in seconds.
            max_step_s: Cap, in seconds, for the value returned by one tick.
        """
        self.now: Callable[[], float] = now
        self.max_step_s: float = max_step_s
        self._last: float | None = None

    def tick(self) -> float:
        """Return the real seconds since the previous tick, capped at ``max_step_s``.

        Returns:
            The elapsed time in ``[0, max_step_s]``; 0.0 on the first tick after
            construction or ``restart()``.
        """
        current = self.now()
        last = self._last
        self._last = current
        if last is None:
            return 0.0
        return min(max(current - last, 0.0), self.max_step_s)

    def restart(self) -> None:
        """Forget the previous tick so paused or rebuilt time is not counted."""
        self._last = None
