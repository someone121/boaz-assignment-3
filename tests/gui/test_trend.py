"""Tests for the samples behind the trend chart (007 FR-009, FR-010)."""

from __future__ import annotations

import pytest

from assignment_3.gui.trend import MAX_SAMPLES, Trend, chart_points


def test_nothing_is_kept_before_the_first_delivery() -> None:
    """``None`` means no data yet, not zero."""
    trend = Trend()
    trend.record(0.0, None)
    trend.record(5.0, None)
    assert trend.samples == () and trend.latest is None


def test_latest_is_the_engines_value_even_between_samples() -> None:
    """Values less than a second apart update the figure but add no point."""
    trend = Trend()
    trend.record(10.0, 20.0)
    trend.record(10.2, 21.5)
    assert trend.samples == ((10.0, 20.0),)
    assert trend.latest == 21.5
    trend.record(11.0, 22.0)
    assert trend.samples == ((10.0, 20.0), (11.0, 22.0))


def test_a_restart_clears_the_line() -> None:
    """Time going back or no average means a new run."""
    trend = Trend()
    trend.record(50.0, 20.0)
    trend.record(0.0, None)
    assert trend.samples == () and trend.latest is None
    trend.record(50.0, 20.0)
    trend.record(8.0, 3.0)
    assert trend.samples == ((8.0, 3.0),)


def test_long_runs_stay_bounded_and_cover_the_whole_run() -> None:
    """The oldest part is thinned, never cut off, and the times keep increasing."""
    trend = Trend()
    for second in range(20_000):
        trend.record(float(second), second / 100)
    times = [t for t, _ in trend.samples]
    assert len(times) <= MAX_SAMPLES
    assert len(times) >= MAX_SAMPLES // 4
    assert times[0] == 0.0 and times[-1] >= 19_800
    assert times == sorted(set(times))
    gaps = [b - a for a, b in zip(times, times[1:], strict=False)]
    assert max(gaps) <= 2 * min(gaps), "evenly spread, not dense only at the end"


def test_chart_points_need_two_samples() -> None:
    """One point makes no line."""
    assert chart_points((), 100, 40) == ()
    assert chart_points(((1.0, 5.0),), 100, 40) == ()


def test_chart_points_fill_the_box_with_zero_at_the_bottom() -> None:
    """The last time is at the right edge and the highest value at the top."""
    points = chart_points(((0.0, 0.0), (5.0, 10.0), (10.0, 5.0)), 100, 40)
    assert points == pytest.approx((0, 40, 50, 0, 100, 20))


def test_chart_points_of_an_all_zero_line_lie_on_the_bottom() -> None:
    """No division by zero when every value is zero."""
    assert chart_points(((0.0, 0.0), (10.0, 0.0)), 100, 40) == pytest.approx((0, 40, 100, 40))
