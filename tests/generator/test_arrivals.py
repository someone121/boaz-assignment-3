"""Poisson arrivals at the configured rate; strict two-decimal times (T007, item 7).

SC-004 (count over 50 seeds), FR-004/FR-005 (times), SC-005 (speed). Fixed seeds: deterministic.
"""

import dataclasses
import time
from math import fsum
from pathlib import Path
from statistics import fmean

import pytest

from assignment_3.generator import generate_requests, write_requests_csv
from assignment_3.model import TrafficParams, TrafficProfile, load_simulation_config

REPO = Path(__file__).resolve().parents[2]
EXAMPLE = load_simulation_config(REPO / "contracts" / "example.config.json")
DEFAULT = TrafficParams(TrafficProfile.UP_PEAK, 0.2, 3600)


def _gaps(rate: float, duration: float) -> list[float]:
    times = [
        r.time_s
        for r in generate_requests(EXAMPLE, TrafficParams(TrafficProfile.LUNCH, rate, duration))
    ]
    return [b - a for a, b in zip(times, times[1:], strict=False)]


def test_mean_count_over_fifty_seeds_is_close_to_rate_times_duration() -> None:
    counts = [
        len(generate_requests(dataclasses.replace(EXAMPLE, seed=seed), DEFAULT))
        for seed in range(1, 51)
    ]
    assert fmean(counts) == pytest.approx(720, rel=0.03)
    assert len(set(counts)) > 10  # the count itself is random (Poisson), not fixed


def test_mean_gap_is_close_to_one_over_the_rate() -> None:
    gaps = _gaps(0.5, 20_000)
    assert fsum(gaps) / len(gaps) == pytest.approx(2.0, rel=0.05)


def test_gaps_vary_like_exponential_draws() -> None:
    gaps = _gaps(0.5, 20_000)
    short = sum(gap < 2.0 for gap in gaps) / len(gaps)  # P(gap < mean) = 1 - 1/e ~ 0.632
    assert short == pytest.approx(0.632, abs=0.03)


def test_colliding_hundredths_are_bumped_and_the_file_ends_at_duration() -> None:
    requests = generate_requests(EXAMPLE, TrafficParams(TrafficProfile.UP_PEAK, 300, 10))
    hundredths = [round(r.time_s * 100) for r in requests]
    # 300/s cannot fit two decimals: after the first call, one call per 0.01 s up to 9.99.
    assert hundredths[0] <= 1
    assert hundredths == list(range(hundredths[0], 1000))


@pytest.mark.parametrize("duration", [10.005, 9.999, 0.5])
def test_no_time_reaches_a_fractional_duration(duration: float) -> None:
    for seed in range(1, 21):
        config = dataclasses.replace(EXAMPLE, seed=seed)
        requests = generate_requests(config, TrafficParams(TrafficProfile.UP_PEAK, 20, duration))
        assert requests
        assert all(r.time_s < duration for r in requests)


def test_a_one_hour_default_file_takes_under_two_seconds(tmp_path: Path) -> None:
    start = time.perf_counter()
    write_requests_csv(tmp_path / "requests.csv", generate_requests(EXAMPLE, DEFAULT))
    assert time.perf_counter() - start < 2.0
