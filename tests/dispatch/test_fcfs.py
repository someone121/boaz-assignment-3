"""Tests for the temporary FCFS dispatcher (T005, contracts/dispatch-api.md, research R7).

Every elevator here has acceleration 1, top speed 2 and door times of 1 s each, so a trip of
d floors takes ``travel_time(d) = d/2 + 2`` when d >= 4 and ``2*sqrt(d)`` otherwise.
"""

from collections.abc import Sequence
from typing import Any

import pytest

from assignment_3.dispatch.base import Dispatcher, DispatcherNotConfiguredError
from assignment_3.dispatch.common import ElevatorStatesMismatchError
from assignment_3.dispatch.fcfs import FcfsDispatcher
from assignment_3.model import (
    DispatcherName,
    ElevatorState,
    Request,
    Response,
    SimulationConfig,
)


def _elevator(eid: str, floors: Any = None, **overrides: Any) -> dict[str, Any]:
    data: dict[str, Any] = {
        "id": eid,
        "floors": floors if floors is not None else {"min": 0, "max": 10},
        "initial_floor": 0,
        "max_weight_kg": 800,
        "max_persons": 10,
        "door_open_s": 1.0,
        "door_close_s": 1.0,
        "max_speed_floors_per_s": 2.0,
        "acceleration_floors_per_s2": 1.0,
        "boarding_time_s": {"mean": 1.0, "std": 0.0, "min": 0.5},
    }
    data.update(overrides)
    return data


def _config(*elevators: dict[str, Any]) -> SimulationConfig:
    return SimulationConfig.from_contract(
        {
            "seed": 1,
            "building": {
                "name": "Test",
                "floors": {"min": 0, "max": 10},
                "elevators": list(elevators),
            },
        }
    )


def _state(
    eid: str,
    *,
    time_s: float = 10.0,
    floor: int = 0,
    queue: Sequence[int] = (),
    persons: int = 0,
    load_kg: float = 0.0,
) -> ElevatorState:
    return ElevatorState(eid, time_s, floor, tuple(queue), persons, load_kg)


def _dispatcher(*elevators: dict[str, Any]) -> FcfsDispatcher:
    dispatcher = FcfsDispatcher()
    dispatcher.configure(_config(*elevators))
    return dispatcher


def _free_time_of(dispatcher: FcfsDispatcher, config: SimulationConfig) -> Any:
    """Expose the private free-time estimate, which pins the contract's formula by hand."""

    def free(state: ElevatorState) -> float:
        return dispatcher._free_time(config.building.elevator(state.elevator_id), state)

    return free


REQUEST = Request("r1", 10.0, 3, 7)


def test_is_a_dispatcher_named_fcfs() -> None:
    assert isinstance(FcfsDispatcher(), Dispatcher)
    assert FcfsDispatcher.name is DispatcherName.FCFS


def test_assign_before_configure_raises() -> None:
    with pytest.raises(DispatcherNotConfiguredError):
        FcfsDispatcher().assign(REQUEST, [_state("A")])


def test_response_echoes_the_request_id() -> None:
    response = _dispatcher(_elevator("A")).assign(REQUEST, [_state("A")])
    assert response == Response("r1", "A")


def test_only_elevators_stopping_at_src_and_dst_are_picked() -> None:
    # B is idle (free now) but skips floor 3; A is busy for a long time but serves 3 and 7.
    dispatcher = _dispatcher(_elevator("B", floors=[0, 7, 10]), _elevator("A"))
    states = [_state("B"), _state("A", queue=[10, 0, 10])]
    assert dispatcher.assign(REQUEST, states).elevator_id == "A"


def test_free_time_sums_travel_and_door_times_over_the_queue() -> None:
    # A: 0 -> 7 -> 2: (5.5 + 2) + (4.5 + 2) = 14 s of work -> free at 24.
    # B: 0 -> 9:      (6.5 + 2)                = 8.5 s       -> free at 18.5.  B wins.
    # C: 0 -> 4 -> 0: (4 + 2) + (4 + 2)        = 12 s        -> free at 22.
    config = _config(_elevator("A"), _elevator("B"), _elevator("C"))
    dispatcher = FcfsDispatcher()
    dispatcher.configure(config)
    free = _free_time_of(dispatcher, config)
    states = [_state("A", queue=[7, 2]), _state("B", queue=[9]), _state("C", queue=[4, 0])]
    assert free(states[0]) == pytest.approx(24.0)
    assert free(states[1]) == pytest.approx(18.5)
    assert free(states[2]) == pytest.approx(22.0)
    assert dispatcher.assign(REQUEST, states).elevator_id == "B"


def test_free_time_uses_each_elevator_s_own_door_and_motion_parameters() -> None:
    # Same queue, but A is slow (top speed 1): 0 -> 4 takes 4 + 1 = 5 s, doors 3 + 3 -> free at 21.
    config = _config(
        _elevator("A", max_speed_floors_per_s=1.0, door_open_s=3.0, door_close_s=3.0),
        _elevator("B"),
    )
    dispatcher = FcfsDispatcher()
    dispatcher.configure(config)
    free = _free_time_of(dispatcher, config)
    assert free(_state("A", queue=[4])) == pytest.approx(21.0)
    assert free(_state("B", queue=[4])) == pytest.approx(16.0)
    # Picking by those times: B (16) beats A (21).
    assert dispatcher.assign(REQUEST, [_state("A", queue=[4]), _state("B", queue=[4])]) == Response(
        "r1", "B"
    )


def test_empty_queue_is_free_at_its_state_time() -> None:
    config = _config(_elevator("A"))
    dispatcher = FcfsDispatcher()
    dispatcher.configure(config)
    assert _free_time_of(dispatcher, config)(_state("A", time_s=12.5, floor=6)) == 12.5


def test_a_queue_starting_at_the_current_floor_costs_only_doors() -> None:
    config = _config(_elevator("A"))
    dispatcher = FcfsDispatcher()
    dispatcher.configure(config)
    assert _free_time_of(dispatcher, config)(_state("A", floor=3, queue=[3])) == pytest.approx(12.0)


@pytest.mark.parametrize(
    ("persons", "load_kg"),
    [(10, 0.0), (0, 800.0), (11, 900.0)],
    ids=["full-persons", "full-weight", "over-both"],
)
def test_full_elevator_is_skipped(persons: int, load_kg: float) -> None:
    # A is free now but full; B is busy but has room.
    dispatcher = _dispatcher(_elevator("A"), _elevator("B"))
    states = [_state("A", persons=persons, load_kg=load_kg), _state("B", queue=[9])]
    assert dispatcher.assign(REQUEST, states).elevator_id == "B"


def test_almost_full_elevator_still_has_room() -> None:
    dispatcher = _dispatcher(_elevator("A"), _elevator("B"))
    states = [_state("A", persons=9, load_kg=799.9), _state("B", queue=[9])]
    assert dispatcher.assign(REQUEST, states).elevator_id == "A"


def test_when_nobody_has_room_falls_back_to_all_eligible() -> None:
    dispatcher = _dispatcher(_elevator("A"), _elevator("B"), _elevator("C", floors=[0, 10]))
    states = [
        _state("A", persons=10, queue=[9]),
        _state("B", load_kg=800.0),
        _state("C"),  # free and empty, but not eligible
    ]
    assert dispatcher.assign(REQUEST, states).elevator_id == "B"


def test_ties_go_to_configuration_order_not_id_order() -> None:
    dispatcher = _dispatcher(_elevator("E10"), _elevator("E2"))
    states = [_state("E10"), _state("E2")]
    assert dispatcher.assign(REQUEST, states).elevator_id == "E10"
    reversed_dispatcher = _dispatcher(_elevator("E2"), _elevator("E10"))
    assert reversed_dispatcher.assign(REQUEST, states[::-1]).elevator_id == "E2"


def test_configure_again_replaces_the_internal_model() -> None:
    dispatcher = _dispatcher(_elevator("A"), _elevator("B"))
    dispatcher.configure(_config(_elevator("C")))
    assert dispatcher.assign(REQUEST, [_state("C")]).elevator_id == "C"


def test_missing_state_for_an_eligible_elevator_is_an_error() -> None:
    dispatcher = _dispatcher(_elevator("A"), _elevator("B"))
    with pytest.raises(ValueError, match="B"):
        dispatcher.assign(REQUEST, [_state("A")])


def test_no_eligible_elevator_is_an_error() -> None:
    dispatcher = _dispatcher(_elevator("A", floors=[0, 10]))
    with pytest.raises(ValueError, match="r1"):
        dispatcher.assign(REQUEST, [_state("A")])


def test_missing_persons_and_load_count_as_empty() -> None:
    dispatcher = _dispatcher(_elevator("A"), _elevator("B"))
    states = [ElevatorState("A", 10.0, 0, (), None, None), _state("B", queue=[9])]
    assert dispatcher.assign(REQUEST, states).elevator_id == "A"


def test_duplicate_state_for_an_elevator_is_an_error() -> None:
    dispatcher = _dispatcher(_elevator("A"), _elevator("B"))
    with pytest.raises(ValueError, match="duplicate.*A"):
        dispatcher.assign(REQUEST, [_state("A"), _state("B"), _state("A", queue=[9])])


def test_state_of_an_unknown_elevator_is_an_error() -> None:
    # Feature 004 FR-006 rejects unknown ids (plan SI-2, Track A edit flagged in the PR).
    dispatcher = _dispatcher(_elevator("A"))
    with pytest.raises(ElevatorStatesMismatchError, match="Z"):
        dispatcher.assign(REQUEST, [_state("Z"), _state("A")])


def test_assign_does_not_depend_on_the_order_of_states() -> None:
    dispatcher = _dispatcher(_elevator("E10"), _elevator("E2"), _elevator("E3"))
    states = [_state("E10", queue=[5]), _state("E2", queue=[5]), _state("E3", queue=[9])]
    assert dispatcher.assign(REQUEST, states).elevator_id == "E10"
    assert dispatcher.assign(REQUEST, states[::-1]).elevator_id == "E10"


def test_assign_is_deterministic_across_fresh_dispatchers() -> None:
    elevators = (_elevator("A"), _elevator("B", floors=[0, 3, 5, 7, 9]), _elevator("C"))
    scenarios = [
        (
            Request(f"r{i}", 10.0 + i, src, dst),
            [
                _state("A", time_s=10.0 + i, floor=i % 10, queue=[(i * 3) % 10], persons=i % 11),
                _state("B", time_s=10.0 + i, floor=(i * 7) % 10, queue=[9, 0][: i % 3]),
                _state("C", time_s=10.0 + i, floor=5, queue=[(i * 5) % 10, 1], load_kg=60.0 * i),
            ],
        )
        for i, (src, dst) in enumerate([(3, 7), (0, 9), (9, 0), (5, 3), (7, 5), (3, 9)] * 3)
    ]

    def run() -> list[Response]:
        dispatcher = _dispatcher(*elevators)
        return [dispatcher.assign(request, states) for request, states in scenarios]

    assert run() == run()
