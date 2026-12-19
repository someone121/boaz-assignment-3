"""Tests for the dispatcher test builders (feature 004, T002)."""

import pytest
from builders import (
    EXAMPLE_CONFIG_PATH,
    elevator_spec,
    example_config,
    make_config,
    request,
    state,
)

from assignment_3.model import (
    ContractValidationError,
    ElevatorState,
    MessageKind,
    config_rule_violations,
    load_simulation_config,
    request_violations,
    schema_violations,
    validate_message,
)


def test_default_config_is_contract_valid() -> None:
    contract = make_config().to_contract()
    assert schema_violations(MessageKind.SIMULATION_CONFIG, contract) == ()
    assert config_rule_violations(contract) == ()


def test_make_config_keeps_given_order() -> None:
    config = make_config([elevator_spec("E10"), elevator_spec("E2"), elevator_spec("E1")])
    assert [e.id for e in config.building.elevators] == ["E10", "E2", "E1"]


def test_default_elevators_are_e1_e2() -> None:
    config = make_config()
    assert [e.id for e in config.building.elevators] == ["E1", "E2"]


def test_range_and_list_floors_round_trip() -> None:
    config = make_config(
        [elevator_spec("A", (0, 5)), elevator_spec("B", [0, 2, 4, 6], initial_floor=2)]
    )
    first, second = config.building.elevators
    assert first.floors.to_contract() == {"min": 0, "max": 5}
    assert second.floors.to_contract() == [0, 2, 4, 6]
    assert second.initial_floor == 2


def test_building_floors_cover_all_elevators_by_default() -> None:
    config = make_config([elevator_spec("A", (-1, 3)), elevator_spec("B", [2, 9])])
    assert config.building.floors.to_contract() == {"min": -1, "max": 9}


def test_explicit_building_floors_are_honoured() -> None:
    config = make_config([elevator_spec("A", (0, 5))], floors=(-3, 12))
    assert config.building.floors.to_contract() == {"min": -3, "max": 12}


def test_seed_and_name_are_honoured() -> None:
    config = make_config(seed=7, name="Tower X")
    assert config.seed == 7
    assert config.building.name == "Tower X"


def test_elevator_spec_defaults_are_multiples_of_one_eighth() -> None:
    spec = elevator_spec("E1")
    values = [
        spec["max_speed_floors_per_s"],
        spec["acceleration_floors_per_s2"],
        spec["door_open_s"],
        spec["door_close_s"],
        spec["max_weight_kg"],
        *spec["boarding_time_s"].values(),
    ]
    assert all(x * 8 == int(x * 8) for x in values)


def test_initial_floor_defaults_to_lowest_served_floor() -> None:
    assert elevator_spec("E1", (2, 8))["initial_floor"] == 2
    assert elevator_spec("E1", [5, 3, 9])["initial_floor"] == 3


def test_initial_floor_outside_served_floors_raises() -> None:
    with pytest.raises(ContractValidationError):
        make_config([elevator_spec("E1", (0, 5), initial_floor=9)])


def test_elevator_floors_outside_building_raises() -> None:
    with pytest.raises(ContractValidationError):
        make_config([elevator_spec("E1", (0, 10))], floors=(0, 5))


def test_state_defaults() -> None:
    s = state("E1", 3)
    assert (s.elevator_id, s.floor, s.time_s) == ("E1", 3, 0.0)
    assert s.persons == 0
    assert s.load_kg == 0.0
    assert s.queue == ()


def test_state_queue_list_becomes_tuple() -> None:
    s = state("E1", 0, queue=[4, 2])
    assert s.queue == (4, 2)
    assert isinstance(s.queue, tuple)


def test_state_is_contract_valid_and_round_trips() -> None:
    s = state("E2", 5, queue=[7, 1], time_s=2.5, persons=3, load_kg=210.0)
    validate_message(MessageKind.ELEVATOR_STATE, s.to_contract())
    assert ElevatorState.from_contract(s.to_contract()) == s


def test_request_is_contract_valid() -> None:
    r = request("r1", 1.5, 0, 5)
    validate_message(MessageKind.REQUEST, r.to_contract())
    assert (r.request_id, r.time_s, r.src, r.dst) == ("r1", 1.5, 0, 5)


def test_request_between_served_floors_has_no_violations() -> None:
    config = make_config()
    assert request_violations(request("r1", 0.0, 0, 10), config.building) == ()


def test_example_config_matches_loader() -> None:
    config = example_config()
    assert config.seed == 42
    assert [e.id for e in config.building.elevators] == ["E1", "E2"]
    assert config == load_simulation_config(EXAMPLE_CONFIG_PATH)


def test_make_config_rejects_an_explicitly_empty_elevator_list() -> None:
    with pytest.raises(ContractValidationError):
        make_config([], floors=(0, 10))
