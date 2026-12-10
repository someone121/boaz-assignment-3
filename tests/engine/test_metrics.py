"""T014: final metrics — nearest-rank p95, order-independent averages, counts (FR-020, R10)."""

from __future__ import annotations

import math
import random

import pytest

from assignment_3.engine import MetricsSummary, TimeStats
from assignment_3.engine.metrics import Journey, build_summary, time_stats

# --- time_stats -----------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("n", "rank"),
    [(1, 1), (19, 19), (20, 19), (21, 20), (100, 95)],
)
def test_p95_is_the_nearest_rank(n: int, rank: int) -> None:
    values = [float(i) for i in range(1, n + 1)]  # value i has rank i
    random.Random(n).shuffle(values)
    assert time_stats(values).p95 == float(rank)


def test_average_and_max() -> None:
    stats = time_stats([3.0, 1.0, 2.0])
    assert stats == TimeStats(avg=2.0, max=3.0, p95=3.0)


def test_average_does_not_depend_on_order() -> None:
    values = [0.1] * 10 + [1e16, -1e16] + [0.3, 0.7]
    shuffled = list(values)
    random.Random(3).shuffle(shuffled)
    assert time_stats(values).avg == time_stats(shuffled).avg == math.fsum(values) / len(values)


def test_no_values_gives_none_everywhere() -> None:
    assert time_stats([]) == TimeStats(None, None, None)


def test_time_stats_accepts_any_iterable() -> None:
    assert time_stats(x for x in (1.0, 2.0)).max == 2.0


# --- Journey --------------------------------------------------------------------------------


def test_journey_times_are_measured_from_the_original_call() -> None:
    journey = Journey(original_time_s=10.0, pickup_s=25.5, dropoff_s=40.0)
    assert journey.wait_s == 15.5
    assert journey.ride_s == 14.5
    assert journey.total_s == 30.0


@pytest.mark.parametrize(
    ("original", "pickup", "dropoff"),
    [
        (10.0, 9.0, 20.0),
        (0.0, 5.0, 4.0),
        (math.nan, 1.0, 2.0),
        (0.0, math.nan, 2.0),
        (0.0, math.inf, math.inf),
        (0.0, 1.0, math.inf),
    ],
)
def test_journey_rejects_impossible_times(original: float, pickup: float, dropoff: float) -> None:
    with pytest.raises(ValueError, match="journey"):
        Journey(original, pickup, dropoff)


# --- build_summary --------------------------------------------------------------------------


def _summary(journeys: list[Journey], **overrides: object) -> MetricsSummary:
    arguments: dict[str, object] = {
        "dispatcher": "FCFS",
        "seed": 7,
        "traffic_profile": "up_peak",
        "finished": True,
        "end_time_s": 50.0,
        "requests": 3,
        "manual_requests": 1,
        "failed_attempts": 2,
        "journeys": journeys,
    }
    arguments.update(overrides)
    return build_summary(**arguments)  # type: ignore[arg-type]


def test_summary_counts_and_stats() -> None:
    journeys = [Journey(0.0, 4.0, 11.0), Journey(2.0, 3.0, 9.0)]
    summary = _summary(journeys)
    assert summary == MetricsSummary(
        dispatcher="FCFS",
        seed=7,
        traffic_profile="up_peak",
        finished=True,
        end_time_s=50.0,
        requests=3,
        manual_requests=1,
        delivered=2,
        failed_attempts=2,
        wait=TimeStats(2.5, 4.0, 4.0),
        ride=TimeStats(6.5, 7.0, 7.0),
        total=TimeStats(9.0, 11.0, 11.0),
    )


def test_empty_run_has_no_data() -> None:
    summary = _summary([], requests=0, manual_requests=0, failed_attempts=0, end_time_s=0.0)
    assert summary.delivered == 0
    assert summary.wait == summary.ride == summary.total == TimeStats(None, None, None)
    assert summary.to_dict()["wait"] == {"avg": None, "max": None, "p95": None}


def test_summary_rejects_negative_counts() -> None:
    with pytest.raises(ValueError, match="requests"):
        _summary([], requests=-1)
    with pytest.raises(ValueError, match="end_time_s"):
        _summary([], end_time_s=math.nan)


def test_journey_with_equal_times_is_accepted() -> None:
    journey = Journey(3.0, 3.0, 3.0)
    assert (journey.wait_s, journey.ride_s, journey.total_s) == (0.0, 0.0, 0.0)


@pytest.mark.parametrize(
    ("override", "message"),
    [
        ({"manual_requests": -1}, "manual_requests"),
        ({"failed_attempts": -1}, "failed_attempts"),
        ({"end_time_s": -0.5}, "end_time_s"),
        ({"end_time_s": math.inf}, "end_time_s"),
    ],
)
def test_summary_rejects_other_bad_values(override: dict[str, object], message: str) -> None:
    with pytest.raises(ValueError, match=message):
        _summary([], **override)


def test_summary_keeps_exact_times_and_the_file_rounds_them() -> None:
    summary = _summary([Journey(0.0, 1.0 / 3.0, 1.0)])
    assert summary.wait.avg == 1.0 / 3.0
    assert summary.to_dict()["wait"] == {"avg": 0.33, "max": 0.33, "p95": 0.33}
