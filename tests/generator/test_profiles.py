"""The four traffic profiles give the FR-008 trip mix, with fallbacks (T006, item 7, SC-003).

Fixed seeds make these statistical checks deterministic: they never flake.
"""

import dataclasses
from collections import Counter
from pathlib import Path

import pytest

from assignment_3.generator import TripKind, TripTable, generate_requests
from assignment_3.model import (
    Request,
    SimulationConfig,
    TrafficParams,
    TrafficProfile,
    load_simulation_config,
    request_violations,
)

REPO = Path(__file__).resolve().parents[2]
FIXTURES = Path(__file__).parent / "fixtures"
EXAMPLE = load_simulation_config(REPO / "contracts" / "example.config.json")
TOLERANCE = 0.03  # 3 percentage points (SC-003)


def _config(name: str) -> SimulationConfig:
    return load_simulation_config(FIXTURES / f"{name}.config.json")


def _generate(config: SimulationConfig, profile: TrafficProfile) -> tuple[Request, ...]:
    requests = generate_requests(config, TrafficParams(profile, 1.0, 2500))
    assert len(requests) >= 2000
    return requests


def _shares(requests: tuple[Request, ...], lobby: int) -> tuple[float, float, float]:
    n = len(requests)
    from_lobby = sum(r.src == lobby for r in requests) / n
    to_lobby = sum(r.dst == lobby for r in requests) / n
    return from_lobby, to_lobby, 1 - from_lobby - to_lobby


@pytest.mark.parametrize(
    ("profile", "expected"),
    [
        (TrafficProfile.UP_PEAK, (0.85, 0.05, 0.10)),
        (TrafficProfile.DOWN_PEAK, (0.05, 0.85, 0.10)),
        (TrafficProfile.LUNCH, (0.45, 0.45, 0.10)),
    ],
)
def test_lobby_profiles_match_the_table(
    profile: TrafficProfile, expected: tuple[float, float, float]
) -> None:
    shares = _shares(_generate(EXAMPLE, profile), lobby=0)
    for got, want in zip(shares, expected, strict=True):
        assert got == pytest.approx(want, abs=TOLERANCE)


def test_inter_floor_is_uniform_over_servable_pairs() -> None:
    config = _config("small_inter")
    every = set(TripTable.for_building(config.building).pairs[TripKind.ANY])
    assert len(every) == 30  # floors 0-5, one car (spec US2 scenario 4: at most 30 pairs)
    requests = _generate(config, TrafficProfile.INTER_FLOOR)
    counts = Counter((r.src, r.dst) for r in requests)
    assert set(counts) == every
    assert max(counts.values()) <= 2 * len(requests) / len(every)


def test_inter_floor_on_the_example_uses_lobby_and_other_floors() -> None:
    from_lobby, to_lobby, between = _shares(_generate(EXAMPLE, TrafficProfile.INTER_FLOOR), 0)
    assert from_lobby > 0 and to_lobby > 0 and between > 0.8


@pytest.mark.parametrize("profile", [TrafficProfile.UP_PEAK, TrafficProfile.LUNCH])
def test_an_unserved_lobby_falls_back_to_other_trips(profile: TrafficProfile) -> None:
    config = _config("lobby_unserved")
    requests = _generate(config, profile)
    assert all(0 not in (r.src, r.dst) for r in requests)
    assert all(request_violations(r, config.building) == () for r in requests)


def test_an_empty_between_kind_is_renormalized() -> None:
    # Two floors: no "between" pairs, so up_peak becomes 0.85/0.90 from and 0.05/0.90 to the lobby.
    requests = _generate(_config("two_floors"), TrafficProfile.UP_PEAK)
    from_lobby, to_lobby, between = _shares(requests, lobby=0)
    assert between == pytest.approx(0.0, abs=1e-12)
    assert from_lobby == pytest.approx(0.85 / 0.90, abs=TOLERANCE)
    assert to_lobby == pytest.approx(0.05 / 0.90, abs=TOLERANCE)


def test_without_metadata_the_lowest_floor_is_the_lobby() -> None:
    from_lobby, _, _ = _shares(_generate(_config("no_metadata"), TrafficProfile.UP_PEAK), lobby=1)
    assert from_lobby == pytest.approx(0.85, abs=TOLERANCE)


def test_without_metadata_floor_zero_is_the_lobby() -> None:
    _, to_lobby, _ = _shares(_generate(_config("zero_floor"), TrafficProfile.DOWN_PEAK), lobby=0)
    assert to_lobby == pytest.approx(0.85, abs=TOLERANCE)


def test_a_metadata_lobby_other_than_zero_is_used() -> None:
    building = EXAMPLE.building
    assert building.metadata is not None
    metadata = dataclasses.replace(building.metadata, lobby_floor=10)  # both cars stop at 10
    config = dataclasses.replace(EXAMPLE, building=dataclasses.replace(building, metadata=metadata))
    from_lobby, _, _ = _shares(_generate(config, TrafficProfile.UP_PEAK), lobby=10)
    assert from_lobby == pytest.approx(0.85, abs=TOLERANCE)
