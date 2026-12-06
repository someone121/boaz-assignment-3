"""Keyed, order-independent randomness (T024, User Story 5, research.md R7)."""

import hashlib
import math
import os
import random
import statistics
import subprocess
import sys
from pathlib import Path
from statistics import NormalDist

import pytest

from assignment_3.model.building import BoardingTimeParams
from assignment_3.model.passenger import Passenger
from assignment_3.model.rng import (
    SimulationRandom,
    _uniform_from_bits,
    boarding_time,
    passenger_weight,
)
from assignment_3.model.runtime_config import WeightDistribution

N = 10_000
KEYS = [f"R{i}" for i in range(N)]
BOARDING = BoardingTimeParams(mean=1.2, std=0.3, min=0.3)
WEIGHT = WeightDistribution(mean=75, std=15, min=40, max=150)


def reference_z(seed: int, purpose: str, key: str) -> float:
    """research.md R7, written out independently of the implementation."""
    digest = hashlib.sha256(f"{seed}|{purpose}|{key}".encode()).digest()
    k = int.from_bytes(digest[:8], "big") >> 11
    u = min((k + 0.5) / 2**53, 1 - 2**-53)  # (2**53 - 1) + 0.5 rounds up to 2**53 in a float
    return NormalDist().inv_cdf(u)


# --- keyed_normal -----------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("seed", "purpose", "key"),
    [(42, "boarding", "R17"), (42, "weight", "R17"), (-5, "boarding", "A-3"), (2**80, "x", "é")],
)
def test_keyed_normal_follows_research_r7(seed: int, purpose: str, key: str) -> None:
    assert SimulationRandom(seed).keyed_normal(purpose, key) == reference_z(seed, purpose, key)


def test_keyed_normal_is_independent_of_call_order() -> None:
    forward = {key: SimulationRandom(42).keyed_normal("boarding", key) for key in KEYS}
    rng = SimulationRandom(42)
    backward = {key: rng.keyed_normal("boarding", key) for key in reversed(KEYS)}
    assert forward == backward


def test_keyed_normal_is_the_same_in_another_process() -> None:
    keys = ["R0", "R17", "R9999", "A-3"]
    code = (
        "from assignment_3.model.rng import SimulationRandom\n"
        "r = SimulationRandom(42)\n"
        f"print(repr([r.keyed_normal('weight', k) for k in {keys!r}]))\n"
    )
    src = Path(__file__).resolve().parents[3] / "src"
    env = {**os.environ, "PYTHONPATH": str(src), "PYTHONHASHSEED": "12345"}
    result = subprocess.run(
        [sys.executable, "-c", code],
        capture_output=True,
        text=True,
        check=True,
        timeout=60,
        env=env,
    )
    rng = SimulationRandom(42)
    assert result.stdout.strip() == repr([rng.keyed_normal("weight", key) for key in keys])


def test_purposes_give_independent_values() -> None:
    rng = SimulationRandom(42)
    assert rng.keyed_normal("boarding", "R1") != rng.keyed_normal("weight", "R1")


def test_keyed_normal_is_finite_and_roughly_standard_normal() -> None:
    rng = SimulationRandom(7)
    values = [rng.keyed_normal("boarding", key) for key in KEYS]
    assert all(math.isfinite(value) for value in values)
    assert abs(statistics.fmean(values)) < 0.05
    assert abs(statistics.stdev(values) - 1) < 0.05


@pytest.mark.parametrize(("purpose", "key"), [(1, "R1"), ("boarding", 17), ("boarding", None)])
def test_keyed_normal_requires_strings(purpose: object, key: object) -> None:
    with pytest.raises(TypeError):
        SimulationRandom(1).keyed_normal(purpose, key)  # type: ignore[arg-type]


# --- seeds --------------------------------------------------------------------------------------


def test_different_seed_gives_different_values() -> None:
    a = [SimulationRandom(42).keyed_normal("boarding", key) for key in KEYS[:100]]
    b = [SimulationRandom(43).keyed_normal("boarding", key) for key in KEYS[:100]]
    assert sum(x == y for x, y in zip(a, b, strict=True)) == 0


@pytest.mark.parametrize("seed", [0, -1, -(2**63), 2**64 + 1, 10**30])
def test_negative_and_large_seeds_work(seed: int) -> None:
    rng = SimulationRandom(seed)
    assert rng.seed == seed
    assert math.isfinite(rng.keyed_normal("weight", "R1"))
    assert rng.stream("x").random() == SimulationRandom(seed).stream("x").random()


@pytest.mark.parametrize("seed", [True, 1.0, "42", None])
def test_seed_must_be_an_int(seed: object) -> None:
    with pytest.raises(TypeError):
        SimulationRandom(seed)  # type: ignore[arg-type]


def test_seed_is_read_only() -> None:
    rng = SimulationRandom(42)
    with pytest.raises(AttributeError):
        rng.seed = 43  # type: ignore[misc]


# --- boarding time -------------------------------------------------------------------------------


def expected_censored_mean(mean: float, std: float, low: float) -> float:
    """E[max(low, X)], X ~ N(mean, std): values below ``low`` are replaced by ``low``."""
    a = (low - mean) / std
    unit = NormalDist()
    return low * unit.cdf(a) + mean * (1 - unit.cdf(a)) + std * unit.pdf(a)


def test_boarding_time_distribution_is_censored_at_min() -> None:
    rng = SimulationRandom(42)
    times = [boarding_time(rng, key, BOARDING) for key in KEYS]
    assert min(times) >= BOARDING.min
    expected = expected_censored_mean(BOARDING.mean, BOARDING.std, BOARDING.min)
    assert abs(statistics.fmean(times) - expected) < 0.05


def test_boarding_time_below_min_is_replaced_by_min_not_redrawn() -> None:
    params = BoardingTimeParams(mean=1.0, std=1.0, min=1.0)  # half the draws fall below min
    rng = SimulationRandom(42)
    times = [boarding_time(rng, key, params) for key in KEYS[:2000]]
    at_min = sum(time == params.min for time in times)
    assert 800 < at_min < 1200
    expected = expected_censored_mean(params.mean, params.std, params.min)
    assert abs(statistics.fmean(times) - expected) < 0.05


def test_boarding_time_with_zero_std_is_exactly_the_mean() -> None:
    params = BoardingTimeParams(mean=1.2, std=0.0, min=0.3)
    rng = SimulationRandom(42)
    assert {boarding_time(rng, key, params) for key in KEYS[:500]} == {1.2}


def test_one_passenger_uses_the_same_z_for_every_elevator() -> None:
    rng = SimulationRandom(42)
    z = rng.keyed_normal("boarding", "R17")
    for params in (BOARDING, BoardingTimeParams(mean=2.0, std=0.5, min=1.0)):
        assert boarding_time(rng, "R17", params) == max(params.min, params.mean + params.std * z)


# --- weights ---------------------------------------------------------------------------------


def test_weights_stay_inside_min_and_max() -> None:
    rng = SimulationRandom(42)
    narrow = WeightDistribution(mean=75, std=40, min=60, max=90)  # many draws are clamped
    weights = [passenger_weight(rng, key, narrow) for key in KEYS]
    assert min(weights) == narrow.min
    assert max(weights) == narrow.max
    assert all(narrow.min <= weight <= narrow.max for weight in weights)


def test_weight_matches_the_formula() -> None:
    rng = SimulationRandom(42)
    z = rng.keyed_normal("weight", "R5")
    expected = min(WEIGHT.max, max(WEIGHT.min, WEIGHT.mean + WEIGHT.std * z))
    assert passenger_weight(rng, "R5", WEIGHT) == expected


def test_weight_and_boarding_are_nearly_uncorrelated() -> None:
    rng = SimulationRandom(42)
    weight_z = [rng.keyed_normal("weight", key) for key in KEYS]
    boarding_z = [rng.keyed_normal("boarding", key) for key in KEYS]
    assert abs(statistics.correlation(weight_z, boarding_z)) < 0.05


def test_re_request_keeps_the_original_values() -> None:
    rng = SimulationRandom(42)
    original = Passenger("R17", 3.0, 0, 5, weight_kg=passenger_weight(rng, "R17", WEIGHT))
    retried = original.retry()
    assert retried.attempt == 2
    assert retried.current_request_id != "R17"
    assert passenger_weight(rng, retried.original_request_id, WEIGHT) == original.weight_kg
    retried_boarding = boarding_time(rng, retried.original_request_id, BOARDING)
    assert retried_boarding == boarding_time(rng, "R17", BOARDING)


# --- sub-streams ---------------------------------------------------------------------------------


def test_stream_restarts_from_the_same_state_on_every_call() -> None:
    rng = SimulationRandom(42)
    first = rng.stream("generator")
    sequence = [first.random() for _ in range(5)]
    again = rng.stream("generator")
    assert again is not first
    assert [again.random() for _ in range(5)] == sequence


def test_streams_with_different_names_differ() -> None:
    rng = SimulationRandom(42)
    assert rng.stream("x").random() != rng.stream("y").random()


def test_stream_depends_on_the_seed() -> None:
    assert SimulationRandom(42).stream("x").random() != SimulationRandom(43).stream("x").random()


def test_stream_seed_follows_research_r7() -> None:
    digest = hashlib.sha256(b"42|stream|generator").digest()
    expected = random.Random(int.from_bytes(digest, "big")).random()
    assert SimulationRandom(42).stream("generator").random() == expected


def test_using_a_stream_does_not_change_keyed_values() -> None:
    rng = SimulationRandom(42)
    before = rng.keyed_normal("weight", "R1")
    stream = rng.stream("generator")
    for _ in range(100):
        stream.random()
    assert rng.keyed_normal("weight", "R1") == before


def test_stream_name_must_be_a_string() -> None:
    with pytest.raises(TypeError):
        SimulationRandom(42).stream(5)  # type: ignore[arg-type]


# --- review follow-ups ----------------------------------------------------------------------


def test_golden_values_do_not_drift() -> None:
    rng = SimulationRandom(42)
    assert rng.keyed_normal("weight", "R17") == -1.7388273312798717
    assert rng.keyed_normal("boarding", "R17") == -0.8626109933230325
    assert rng.stream("generator").random() == 0.3341051968598622


@pytest.mark.parametrize("k", [0, 1, 2**52, 2**53 - 2, 2**53 - 1])
def test_uniform_stays_strictly_inside_zero_and_one(k: int) -> None:
    u = _uniform_from_bits(k)
    assert 0 < u < 1
    assert math.isfinite(NormalDist().inv_cdf(u))


def test_uniform_is_unchanged_below_the_top_value() -> None:
    for k in (0, 12345, 2**52 + 7, 2**53 - 2):
        assert _uniform_from_bits(k) == (k + 0.5) / 2**53


@pytest.mark.parametrize("purpose", ["a|b", "|", "stream"])
def test_purpose_cannot_collide_with_other_keys_or_streams(purpose: str) -> None:
    with pytest.raises(ValueError, match="purpose"):
        SimulationRandom(42).keyed_normal(purpose, "R1")


def test_weight_sample_mean_is_near_the_mean() -> None:
    rng = SimulationRandom(42)
    weights = [passenger_weight(rng, key, WEIGHT) for key in KEYS]
    assert abs(statistics.fmean(weights) - WEIGHT.mean) < 0.5


def test_keys_are_used_as_given_not_parsed() -> None:
    rng = SimulationRandom(42)
    assert passenger_weight(rng, "R17-2", WEIGHT) != passenger_weight(rng, "R17", WEIGHT)
    assert boarding_time(rng, "R17-2", BOARDING) != boarding_time(rng, "R17", BOARDING)


def test_repr_shows_the_seed() -> None:
    assert repr(SimulationRandom(42)) == "SimulationRandom(seed=42)"
