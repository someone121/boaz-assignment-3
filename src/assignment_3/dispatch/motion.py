"""The contract's motion model, shared by the engine and every dispatcher (research.md R3).

A car accelerates at a constant rate up to its top speed, cruises, and decelerates at the same
rate to stop exactly at a floor (contract section 7). Everything is closed-form, so positions and
arrival times never depend on how simulated time is stepped. Units: floors, floors/s, floors/s^2,
seconds.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

#: Floors by which a target may lie inside the stopping distance and still count as reachable.
#: A fixed constant, so reachability stays deterministic.
STOP_TOLERANCE = 1e-9


def _check_limits(max_speed: float, acceleration: float) -> None:
    if not 0 < max_speed < math.inf:
        raise ValueError(f"max_speed must be finite and > 0, got {max_speed}")
    if not 0 < acceleration < math.inf:
        raise ValueError(f"acceleration must be finite and > 0, got {acceleration}")


def stopping_distance(speed: float, acceleration: float) -> float:
    """Return the floors needed to stop from ``speed`` at deceleration ``acceleration``.

    Args:
        speed: Current speed in floors/s.
        acceleration: Deceleration in floors/s^2, > 0.

    Returns:
        ``speed**2 / (2 * acceleration)``.
    """
    return speed * speed / (2 * acceleration)


def travel_time(distance: float, max_speed: float, acceleration: float) -> float:
    """Return the time of a trip from rest to rest over ``distance`` floors.

    ``distance / max_speed + max_speed / acceleration`` when the car reaches top speed
    (``distance >= max_speed**2 / acceleration``), else ``2 * sqrt(distance / acceleration)``
    (accelerate to the midpoint, then decelerate). This is the closed form dispatchers use for
    their estimates (portable as is to the ESP32); ``plan_motion(d, 0, ...)`` picks the same
    branch and agrees with it to rounding.

    Args:
        distance: Floors to travel, >= 0.
        max_speed: Top speed in floors/s, > 0.
        acceleration: Acceleration (= deceleration) in floors/s^2, > 0.

    Returns:
        The trip time in seconds; ``0.0`` for distance 0.

    Raises:
        ValueError: If ``distance`` is negative or a limit is not positive.
    """
    _check_limits(max_speed, acceleration)
    if not 0 <= distance < math.inf:
        raise ValueError(f"distance must be finite and >= 0, got {distance}")
    if distance == 0:
        return 0.0
    if distance >= max_speed * max_speed / acceleration:
        return distance / max_speed + max_speed / acceleration
    return 2 * math.sqrt(distance / acceleration)


@dataclass(frozen=True, slots=True)
class MotionProfile:
    """A closed-form trip toward a floor ``distance`` floors away, starting at speed ``v0``.

    Phases: accelerate from ``v0`` to ``peak_speed``, cruise at ``peak_speed`` (zero length when
    top speed is not reached), decelerate to rest. Build it with ``plan_motion``.

    Attributes:
        distance: Floors to the target (> 0).
        v0: Speed toward the target at the start (>= 0).
        peak_speed: Highest speed reached.
        accel_time_s: Length of the acceleration phase.
        cruise_time_s: Length of the cruise phase.
        decel_time_s: Length of the deceleration phase.
        acceleration: Acceleration (= deceleration) used.
    """

    distance: float
    v0: float
    peak_speed: float
    accel_time_s: float
    cruise_time_s: float
    decel_time_s: float
    acceleration: float

    @property
    def duration_s(self) -> float:
        """Total trip time: acceleration + cruise + deceleration."""
        return self.accel_time_s + self.cruise_time_s + self.decel_time_s

    def distance_at(self, elapsed_s: float) -> float:
        """Return the floors covered ``elapsed_s`` after the start, clamped to the trip.

        Exactly ``0.0`` at or before the start and exactly ``distance`` at or after the end. In the
        ``STOP_TOLERANCE`` case the braking curve may reach up to 1e-9 floors past ``distance``;
        the result is clamped, so the position never overshoots the target.

        Args:
            elapsed_s: Seconds since the start of the trip.

        Returns:
            Floors covered, in ``[0, distance]``.
        """
        if elapsed_s <= 0:
            return 0.0
        if elapsed_s >= self.duration_s:
            return self.distance
        a, v0, vp = self.acceleration, self.v0, self.peak_speed
        if elapsed_s <= self.accel_time_s:
            covered = v0 * elapsed_s + a * elapsed_s * elapsed_s / 2
        else:
            accel_distance = (vp * vp - v0 * v0) / (2 * a)
            after_accel = elapsed_s - self.accel_time_s
            if after_accel <= self.cruise_time_s:
                covered = accel_distance + vp * after_accel
            else:
                braking = after_accel - self.cruise_time_s
                covered = (
                    accel_distance + vp * self.cruise_time_s + vp * braking - a * braking**2 / 2
                )
        return min(covered, self.distance)

    def speed_at(self, elapsed_s: float) -> float:
        """Return the speed ``elapsed_s`` after the start: ``v0`` before, ``0.0`` after the end.

        Args:
            elapsed_s: Seconds since the start of the trip.

        Returns:
            Speed toward the target in floors/s, >= 0.
        """
        if elapsed_s <= 0:
            return self.v0
        if elapsed_s >= self.duration_s:
            return 0.0
        if elapsed_s <= self.accel_time_s:
            return self.v0 + self.acceleration * elapsed_s
        braking = elapsed_s - self.accel_time_s - self.cruise_time_s
        if braking <= 0:
            return self.peak_speed
        return max(0.0, self.peak_speed - self.acceleration * braking)


def plan_motion(distance: float, v0: float, max_speed: float, acceleration: float) -> MotionProfile:
    """Plan the trip to a floor ``distance`` floors ahead, starting at speed ``v0``.

    The peak speed is ``min(max_speed, sqrt(acceleration * distance + v0**2 / 2))``.

    Args:
        distance: Floors to the target, > 0.
        v0: Current speed toward the target, ``0 <= v0 <= max_speed``.
        max_speed: Top speed in floors/s, > 0.
        acceleration: Acceleration (= deceleration) in floors/s^2, > 0.

    Returns:
        The closed-form motion profile.

    Raises:
        ValueError: If an argument is out of range, or the target lies inside the stopping
            distance by more than ``STOP_TOLERANCE`` (the car cannot stop there).
    """
    _check_limits(max_speed, acceleration)
    if not 0 < distance < math.inf:
        raise ValueError(f"distance must be finite and > 0, got {distance}")
    if not 0 <= v0 <= max_speed + STOP_TOLERANCE:
        raise ValueError(f"v0 must be between 0 and max_speed {max_speed}, got {v0}")
    needed = stopping_distance(v0, acceleration)
    if distance < needed - STOP_TOLERANCE:
        raise ValueError(
            f"cannot stop within {distance} floors at speed {v0}: needs {needed} floors"
        )
    peak_squared = acceleration * distance + v0 * v0 / 2
    if peak_squared >= max_speed * max_speed:
        # Reaches top speed and cruises (same branch rule as travel_time when v0 == 0).
        peak = max(max_speed, v0)  # v0 may exceed max_speed by up to STOP_TOLERANCE
        accel_distance = (peak * peak - v0 * v0) / (2 * acceleration)
        cruise_distance = max(
            0.0, distance - accel_distance - stopping_distance(peak, acceleration)
        )
    else:
        # Accelerates, then brakes at once: no cruise, exactly. Within the tolerance the square
        # root can fall just below v0, so the peak is never less than v0.
        peak = max(math.sqrt(peak_squared), v0)
        cruise_distance = 0.0
    return MotionProfile(
        distance=distance,
        v0=v0,
        peak_speed=peak,
        accel_time_s=(peak - v0) / acceleration,
        cruise_time_s=cruise_distance / peak if peak > 0 else 0.0,
        decel_time_s=peak / acceleration,
        acceleration=acceleration,
    )
