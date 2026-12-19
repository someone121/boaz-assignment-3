"""generate_requests: ids, times, servable pairs, determinism and errors (T004, item 7)."""

import dataclasses
from pathlib import Path

import pytest

import assignment_3.generator as generator
from assignment_3.generator import (
    MAX_EXPECTED_REQUESTS,
    STREAM_NAME,
    RequestGenerationError,
    generate_requests,
)
from assignment_3.model import (
    Request,
    SimulationConfig,
    TrafficParams,
    TrafficProfile,
    load_runtime_config,
    load_simulation_config,
    request_violations,
)

REPO = Path(__file__).resolve().parents[2]
FIXTURES = Path(__file__).parent / "fixtures"
EXAMPLE = load_simulation_config(REPO / "contracts" / "example.config.json")
DEFAULT = TrafficParams(TrafficProfile.UP_PEAK, 0.2, 3600)


def _config(name: str) -> SimulationConfig:
    return load_simulation_config(FIXTURES / f"{name}.config.json")


def _with_seed(config: SimulationConfig, seed: int) -> SimulationConfig:
    return dataclasses.replace(config, seed=seed)


@pytest.mark.parametrize("profile", list(TrafficProfile))
def test_ids_times_and_pairs_follow_the_rules(profile: TrafficProfile) -> None:
    requests = generate_requests(EXAMPLE, TrafficParams(profile, 0.5, 1800))
    assert requests, "a half-hour at 0.5/s gives requests"
    assert [r.request_id for r in requests] == [f"R{n}" for n in range(1, len(requests) + 1)]
    hundredths = [round(r.time_s * 100) for r in requests]
    assert all(r.time_s == h / 100 for r, h in zip(requests, hundredths, strict=True))
    assert hundredths == sorted(set(hundredths))  # strictly increasing
    assert 0 <= requests[0].time_s and requests[-1].time_s < 1800
    for request in requests:
        assert isinstance(request, Request)
        assert request_violations(request, EXAMPLE.building) == ()


def test_same_inputs_give_equal_results() -> None:
    assert generate_requests(EXAMPLE, DEFAULT) == generate_requests(EXAMPLE, DEFAULT)


def test_a_different_seed_gives_a_different_result() -> None:
    other = _with_seed(EXAMPLE, EXAMPLE.seed + 1)
    assert generate_requests(EXAMPLE, DEFAULT) != generate_requests(other, DEFAULT)


def test_settings_outside_traffic_do_not_matter(tmp_path: Path) -> None:
    runtime_file = tmp_path / "runtime.json"
    runtime_file.write_text(
        '{"passenger_weight_kg": {"mean": 90, "std": 1, "min": 50, "max": 120},'
        ' "dispatcher": {"name": "FCFS", "alpha": 3}, "gui": {"speed_factor": 4}}',
        encoding="utf-8",
    )
    changed = load_runtime_config(runtime_file)
    assert changed.traffic == load_runtime_config().traffic
    assert generate_requests(EXAMPLE, changed.traffic) == generate_requests(
        EXAMPLE, load_runtime_config().traffic
    )


def test_the_stream_name_is_fixed() -> None:
    assert STREAM_NAME == "generator.requests"


def test_two_floor_building_uses_both_directions() -> None:
    requests = generate_requests(_config("two_floors"), TrafficParams(TrafficProfile.LUNCH, 1, 600))
    assert {(r.src, r.dst) for r in requests} == {(0, 1), (1, 0)}


def test_a_tiny_load_may_give_no_requests() -> None:
    assert generate_requests(EXAMPLE, TrafficParams(TrafficProfile.UP_PEAK, 1e-9, 1)) == ()


def test_too_many_expected_requests_is_refused_before_any_work() -> None:
    traffic = TrafficParams(TrafficProfile.UP_PEAK, 1000, 3600)
    with pytest.raises(RequestGenerationError) as caught:
        generate_requests(_config("no_pairs"), traffic)  # the limit is checked first
    message = str(caught.value)
    assert "3,600,000" in message and "1,000,000" in message


def test_the_limit_itself_is_allowed() -> None:
    assert MAX_EXPECTED_REQUESTS == 1_000_000
    traffic = TrafficParams(TrafficProfile.UP_PEAK, 1e-6, 1e12)  # exactly 1,000,000 expected
    with pytest.raises(RequestGenerationError, match="no floor pair"):
        generate_requests(_config("no_pairs"), traffic)  # passes the limit, fails on pairs


def test_a_building_without_servable_pairs_is_refused() -> None:
    with pytest.raises(RequestGenerationError, match="no floor pair"):
        generate_requests(_config("no_pairs"), DEFAULT)


def test_public_api_matches_the_contract() -> None:
    assert sorted(generator.__all__) == sorted(
        [
            "DEFAULT_OUTPUT",
            "MAX_EXPECTED_REQUESTS",
            "PROFILE_SHARES",
            "STREAM_NAME",
            "RequestGenerationError",
            "TripKind",
            "TripTable",
            "generate_requests",
            "lobby_floor",
            "requests_csv_text",
            "write_requests_csv",
        ]
    )
    assert generator.DEFAULT_OUTPUT == Path("data/requests.csv")


def test_golden_first_requests_for_the_example() -> None:
    """Pins the draw order (research R2) and Python's random algorithms (R3) for seed 42."""
    requests = generate_requests(EXAMPLE, DEFAULT)
    assert EXAMPLE.seed == 42
    assert len(requests) == 719
    assert requests[:5] == (
        Request("R1", 0.04, -2, 0),
        Request("R2", 4.12, 0, 7),
        Request("R3", 11.22, 0, 7),
        Request("R4", 14.75, 12, 0),
        Request("R5", 33.27, 0, 12),
    )


def test_bumped_times_stop_before_the_end_of_the_run() -> None:
    traffic = TrafficParams(TrafficProfile.UP_PEAK, 10_000, 0.05)
    times = [r.time_s for r in generate_requests(_config("two_floors"), traffic)]
    assert times == [0.0, 0.01, 0.02, 0.03, 0.04]  # 0.05 would reach duration_s


def test_kind_choice_falls_back_to_the_last_kind_on_rounding() -> None:
    from assignment_3.generator.generate import _choose_kind
    from assignment_3.generator.trips import TripKind

    thresholds = ((TripKind.FROM_LOBBY, 0.5), (TripKind.BETWEEN, 0.9999999999999999))
    assert _choose_kind(thresholds, 0.49) is TripKind.FROM_LOBBY
    assert _choose_kind(thresholds, 0.5) is TripKind.BETWEEN
    assert _choose_kind(thresholds, 0.9999999999999999) is TripKind.BETWEEN
