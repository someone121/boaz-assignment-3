"""Tests for the pace logic: speed limits and the frame clock (FR-014, FR-015, research R3)."""

from __future__ import annotations

import math

import pytest

from assignment_3.gui.pace import MAX_SPEED, MIN_SPEED, FrameClock, SpeedControl


class FakeNow:
    """A hand-driven monotonic time source."""

    def __init__(self, start: float = 100.0) -> None:
        self.t = start

    def __call__(self) -> float:
        return self.t


def test_limits() -> None:
    assert MIN_SPEED == 0.125
    assert MAX_SPEED == 64.0


def test_faster_doubles_and_stops_at_max() -> None:
    speed = SpeedControl(1.0)
    seen = []
    for _ in range(7):
        speed.faster()
        seen.append(speed.factor)
    assert seen == [2.0, 4.0, 8.0, 16.0, 32.0, 64.0, 64.0]


def test_slower_halves_and_stops_at_min() -> None:
    speed = SpeedControl(1.0)
    seen = []
    for _ in range(4):
        speed.slower()
        seen.append(speed.factor)
    assert seen == [0.5, 0.25, 0.125, 0.125]


@pytest.mark.parametrize(("start", "expected"), [(100.0, 64.0), (0.01, 0.125), (-3.0, 0.125)])
def test_start_factor_is_clamped(start: float, expected: float) -> None:
    assert SpeedControl(start).factor == expected


def test_default_factor_is_one() -> None:
    assert SpeedControl().factor == 1.0


@pytest.mark.parametrize(
    ("factor", "label"),
    [
        (1.0, "×1"),
        (2.0, "×2"),
        (0.5, "×1/2"),
        (0.125, "×1/8"),
        (64.0, "×64"),
        (1.5, "×1.5"),
    ],
)
def test_labels(factor: float, label: str) -> None:
    assert SpeedControl(factor).label == label


def test_label_follows_changes() -> None:
    speed = SpeedControl(1.0)
    speed.slower()
    speed.slower()
    speed.slower()
    assert speed.label == "×1/8"


def test_clock_returns_exact_deltas() -> None:
    now = FakeNow()
    clock = FrameClock(now)
    assert clock.tick() == 0.0
    now.t += 0.016
    assert clock.tick() == pytest.approx(0.016)
    now.t += 0.1
    assert clock.tick() == pytest.approx(0.1)


def test_clock_caps_long_gap() -> None:
    now = FakeNow()
    clock = FrameClock(now)
    clock.tick()
    now.t += 3.0
    assert clock.tick() == 0.25
    assert clock.max_step_s == 0.25


def test_first_tick_without_restart_is_zero() -> None:
    now = FakeNow()
    clock = FrameClock(now)
    now.t += 5.0
    assert clock.tick() == 0.0
    now.t += 0.5
    assert clock.tick() == 0.25


def test_restart_drops_paused_time() -> None:
    now = FakeNow()
    clock = FrameClock(now)
    clock.tick()
    now.t += 0.02
    clock.tick()
    now.t += 60.0  # paused
    clock.restart()
    now.t += 0.05
    assert clock.tick() == 0.0
    now.t += 0.05
    assert clock.tick() == pytest.approx(0.05)


def test_backwards_time_never_negative() -> None:
    now = FakeNow()
    clock = FrameClock(now)
    clock.tick()
    now.t -= 1.0
    assert clock.tick() == 0.0
    now.t += 0.05
    assert clock.tick() == pytest.approx(0.05)


@pytest.mark.parametrize("bad", [math.nan, math.inf, -math.inf])
def test_non_finite_start_factor_falls_back_to_one(bad: float) -> None:
    assert SpeedControl(bad).factor == 1.0


def test_default_clock_is_usable() -> None:
    clock = FrameClock()
    clock.restart()
    assert 0.0 <= clock.tick() <= 0.25
