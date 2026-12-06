"""Tests for the shared motion model (T003, research.md R3, contracts/dispatch-api.md)."""

import dataclasses
import math

import pytest

from assignment_3.dispatch.motion import (
    MotionProfile,
    plan_motion,
    stopping_distance,
    travel_time,
)

# --- travel_time (from rest to rest) -------------------------------------------------------


def test_travel_time_worked_example_with_cruise() -> None:
    assert travel_time(7, 2, 1) == pytest.approx(5.5)


def test_travel_time_short_trip_has_no_cruise() -> None:
    assert travel_time(2, 2, 1) == pytest.approx(2 * math.sqrt(2))


def test_travel_time_is_continuous_at_the_cruise_threshold() -> None:
    # vmax**2 / a = 4 floors: both formulas give 4 s there.
    assert travel_time(4, 2, 1) == pytest.approx(4.0)
    assert travel_time(4 - 1e-9, 2, 1) == pytest.approx(4.0, abs=1e-8)


@pytest.mark.parametrize("distance", [math.nan, math.inf])
def test_travel_time_rejects_non_finite_distance(distance: float) -> None:
    with pytest.raises(ValueError):
        travel_time(distance, 2, 1)


@pytest.mark.parametrize("distance", [1e-12, 0.3, 2, 4, 4 + 1e-12, 7, 123.456])
def test_plan_from_rest_matches_travel_time(distance: float) -> None:
    # Both pick the same branch, also exactly at the cruise threshold vmax**2 / a = 4.
    assert plan_motion(distance, 0, 2, 1).duration_s == pytest.approx(
        travel_time(distance, 2, 1), rel=1e-12, abs=1e-15
    )


def test_travel_time_zero_distance_is_zero() -> None:
    assert travel_time(0, 2, 1) == 0.0


@pytest.mark.parametrize(
    ("distance", "speed", "accel"), [(-1, 2, 1), (3, 0, 1), (3, 2, 0), (3, -2, 1)]
)
def test_travel_time_rejects_bad_arguments(distance: float, speed: float, accel: float) -> None:
    with pytest.raises(ValueError):
        travel_time(distance, speed, accel)


# --- stopping_distance ---------------------------------------------------------------------


def test_stopping_distance() -> None:
    assert stopping_distance(2, 1) == pytest.approx(2.0)
    assert stopping_distance(0, 1) == 0.0


# --- plan_motion ---------------------------------------------------------------------------


def test_plan_from_rest_with_cruise() -> None:
    profile = plan_motion(7, 0, 2, 1)
    assert profile.peak_speed == pytest.approx(2.0)
    assert profile.accel_time_s == pytest.approx(2.0)
    assert profile.cruise_time_s == pytest.approx(1.5)
    assert profile.decel_time_s == pytest.approx(2.0)
    assert profile.duration_s == pytest.approx(travel_time(7, 2, 1))


def test_plan_short_trip_accelerates_to_the_midpoint() -> None:
    profile = plan_motion(2, 0, 2, 1)
    assert profile.cruise_time_s == 0.0
    assert profile.peak_speed == pytest.approx(math.sqrt(2))
    assert profile.distance_at(profile.accel_time_s) == pytest.approx(1.0)
    assert profile.duration_s == pytest.approx(travel_time(2, 2, 1))


def test_plan_from_moving_start_re_accelerates_to_top_speed() -> None:
    # v0 = 1: accelerate 1 s over 1.5 floors, cruise 6.5 floors (3.25 s), decelerate 2 s.
    profile = plan_motion(10, 1, 2, 1)
    assert profile.accel_time_s == pytest.approx(1.0)
    assert profile.cruise_time_s == pytest.approx(3.25)
    assert profile.decel_time_s == pytest.approx(2.0)
    assert profile.duration_s == pytest.approx(6.25)


def test_plan_stop_exactly_at_the_stopping_distance() -> None:
    profile = plan_motion(2, 2, 2, 1)
    assert profile.accel_time_s == pytest.approx(0.0)
    assert profile.cruise_time_s == pytest.approx(0.0)
    assert profile.duration_s == pytest.approx(2.0)


def test_plan_within_tolerance_of_stopping_distance_is_allowed() -> None:
    profile = plan_motion(2 - 1e-12, 2, 2, 1)
    assert profile.distance_at(profile.duration_s) == 2 - 1e-12


def test_plan_inside_stopping_distance_is_refused() -> None:
    with pytest.raises(ValueError, match="cannot stop"):
        plan_motion(1.9, 2, 2, 1)


def test_plan_at_top_speed_cruises_without_accelerating() -> None:
    profile = plan_motion(10, 2, 2, 1)
    assert profile.accel_time_s == 0.0
    assert profile.cruise_time_s == pytest.approx(4.0)
    assert profile.duration_s == pytest.approx(6.0)


def test_plan_allows_v0_just_above_top_speed() -> None:
    profile = plan_motion(10, 2 + 1e-12, 2, 1)
    assert profile.peak_speed >= profile.v0
    assert profile.distance_at(profile.duration_s) == 10


@pytest.mark.parametrize(("distance", "v0"), [(0.3, 0), (2, 0), (1, 1), (2.5, 1.5)])
def test_plan_without_top_speed_has_exactly_no_cruise(distance: float, v0: float) -> None:
    assert plan_motion(distance, v0, 2, 1).cruise_time_s == 0.0


@pytest.mark.parametrize("distance", [1e-12, 1e-9])
def test_plan_tiny_distance_is_finite_and_exact(distance: float) -> None:
    profile = plan_motion(distance, 0, 2, 1)
    assert 0 < profile.duration_s < 1e-3
    assert profile.distance_at(profile.duration_s) == distance


def test_plan_is_deterministic() -> None:
    assert plan_motion(7.3, 0.7, 2, 1.1) == plan_motion(7.3, 0.7, 2, 1.1)


@pytest.mark.parametrize(
    ("distance", "v0", "speed", "accel"),
    [
        (0, 0, 2, 1),
        (-1, 0, 2, 1),
        (math.nan, 0, 2, 1),
        (math.inf, 0, 2, 1),
        (3, -0.5, 2, 1),
        (3, 2.5, 2, 1),
        (3, math.nan, 2, 1),
        (3, 0, 0, 1),
        (3, 0, 2, 0),
        (3, 0, math.inf, 1),
    ],
)
def test_plan_rejects_bad_arguments(distance: float, v0: float, speed: float, accel: float) -> None:
    with pytest.raises(ValueError):
        plan_motion(distance, v0, speed, accel)


# --- MotionProfile -------------------------------------------------------------------------


@pytest.fixture(params=[(7, 0), (2, 0), (10, 1), (2, 2), (0.3, 0), (10, 2), (2 - 1e-12, 2)])
def profile(request: pytest.FixtureRequest) -> MotionProfile:
    distance, v0 = request.param
    return plan_motion(distance, v0, 2, 1)


def test_profile_is_frozen(profile: MotionProfile) -> None:
    with pytest.raises(dataclasses.FrozenInstanceError):
        profile.distance = 1.0  # type: ignore[misc]


def test_profile_ends_exactly_at_the_target_and_at_rest(profile: MotionProfile) -> None:
    assert profile.distance_at(profile.duration_s) == profile.distance
    assert profile.distance_at(profile.duration_s + 10) == profile.distance
    assert profile.speed_at(profile.duration_s) == 0.0
    assert profile.speed_at(profile.duration_s + 10) == 0.0


def test_profile_starts_at_zero_with_initial_speed(profile: MotionProfile) -> None:
    assert profile.distance_at(0) == 0.0
    assert profile.distance_at(-1) == 0.0
    assert profile.speed_at(0) == profile.v0
    assert profile.speed_at(-1) == profile.v0


def test_profile_is_continuous_at_phase_boundaries(profile: MotionProfile) -> None:
    eps = 1e-9
    ends = (profile.accel_time_s, profile.accel_time_s + profile.cruise_time_s)
    for t in ends:
        assert profile.distance_at(t - eps) == pytest.approx(profile.distance_at(t + eps), abs=1e-7)
        assert profile.speed_at(t - eps) == pytest.approx(profile.speed_at(t + eps), abs=1e-7)


def test_profile_distance_never_decreases_and_speed_stays_in_range(
    profile: MotionProfile,
) -> None:
    samples = [profile.duration_s * i / 200 for i in range(201)]
    distances = [profile.distance_at(t) for t in samples]
    assert distances == sorted(distances)
    assert all(d <= profile.distance for d in distances)
    for t in samples:
        assert -1e-12 <= profile.speed_at(t) <= profile.peak_speed + 1e-12


def test_profile_speed_is_the_derivative_of_distance(profile: MotionProfile) -> None:
    h = 1e-6
    for i in range(1, 50):
        t = profile.duration_s * i / 50
        slope = (profile.distance_at(t + h) - profile.distance_at(t - h)) / (2 * h)
        assert slope == pytest.approx(profile.speed_at(t), abs=1e-5)
