"""Tests for the configuration classes (data-model.md Configuration entities, T010)."""

import copy
import dataclasses
import json
import pickle

import pytest

from assignment_3.model.building import (
    BoardingTimeParams,
    BuildingMetadata,
    BuildingType,
    SimulationConfig,
)
from assignment_3.model.contract import MessageKind, schema_violations
from assignment_3.model.floors import Floors, FloorsForm


@pytest.fixture
def config(example_config_dict: dict) -> SimulationConfig:
    return SimulationConfig.from_contract(example_config_dict)


def test_from_contract_builds_the_example(config: SimulationConfig) -> None:
    assert config.seed == 42
    building = config.building
    assert building.name == "Ariel Tower"
    assert building.address == "1 Science Park, Ariel"
    assert building.floors == Floors.from_range(-2, 20)
    assert [e.id for e in building.elevators] == ["E1", "E2"]
    assert isinstance(building.elevators, tuple)


def test_elevator_fields(config: SimulationConfig) -> None:
    e2 = config.building.elevator("E2")
    assert e2.floors.form is FloorsForm.LIST
    assert e2.floors.values == (0, *range(10, 21))
    assert e2.initial_floor == 10
    assert e2.max_weight_kg == 1600
    assert e2.max_persons == 20
    assert e2.door_open_s == 1.8
    assert e2.door_close_s == 2.2
    assert e2.max_speed_floors_per_s == 1.2
    assert e2.acceleration_floors_per_s2 == 0.4
    assert e2.boarding_time_s == BoardingTimeParams(mean=1.0, std=0.2, min=0.3)


def test_metadata_fields(config: SimulationConfig) -> None:
    assert config.building.metadata == BuildingMetadata(
        building_type=BuildingType.OFFICE,
        lobby_floor=0,
        occupants=900,
        timezone="Asia/Jerusalem",
        notes=None,
    )
    assert config.building.lobby_floor == 0


@pytest.mark.parametrize(
    ("floor", "stops"), [(0, True), (5, False), (10, True), (20, True), (21, False)]
)
def test_stops_at(config: SimulationConfig, floor: int, stops: bool) -> None:
    assert config.building.elevator("E2").stops_at(floor) is stops


@pytest.mark.parametrize(
    ("src", "dst", "serves"), [(0, 15, True), (15, 0, True), (5, 15, False), (0, 5, False)]
)
def test_serves_needs_both_floors(
    config: SimulationConfig, src: int, dst: int, serves: bool
) -> None:
    assert config.building.elevator("E2").serves(src, dst) is serves


def test_elevator_lookup(config: SimulationConfig) -> None:
    assert config.building.elevator("E1").id == "E1"
    assert config.building.has_elevator("E2")
    assert not config.building.has_elevator("E3")
    with pytest.raises(KeyError, match="E3"):
        config.building.elevator("E3")


def test_absent_optional_fields_are_none(example_config_dict: dict, delete) -> None:
    data = delete(delete(example_config_dict, "/building/metadata"), "/building/address")
    building = SimulationConfig.from_contract(data).building
    assert building.metadata is None
    assert building.address is None
    assert building.lobby_floor is None


def test_absent_lobby_floor_is_none(example_config_dict: dict, mutate) -> None:
    data = mutate(example_config_dict, "/building/metadata", {"notes": "n"})
    building = SimulationConfig.from_contract(data).building
    assert building.metadata == BuildingMetadata(notes="n")
    assert building.lobby_floor is None


def test_whole_number_floats_in_integer_fields_become_int(
    example_config_dict: dict, mutate
) -> None:
    data = mutate(example_config_dict, "/seed", 42.0)
    data = mutate(data, "/building/floors", {"min": -2.0, "max": 20.0})
    data = mutate(data, "/building/elevators/0/initial_floor", 0.0)
    data = mutate(data, "/building/elevators/0/max_persons", 13.0)
    data = mutate(data, "/building/elevators/1/floors", [0.0, 10.0, 20.0])
    data = mutate(data, "/building/elevators/1/initial_floor", 10.0)
    data = mutate(data, "/building/metadata/lobby_floor", 0.0)
    data = mutate(data, "/building/metadata/occupants", 900.0)
    config = SimulationConfig.from_contract(data)
    e1, e2 = config.building.elevators
    metadata = config.building.metadata
    assert metadata is not None
    values = [
        config.seed,
        config.building.floors.lowest,
        config.building.floors.highest,
        e1.initial_floor,
        e1.max_persons,
        *e2.floors,
        e2.initial_floor,
        metadata.lobby_floor,
        metadata.occupants,
    ]
    assert all(type(value) is int for value in values), values


def test_integer_numbers_in_float_fields_become_float(example_config_dict: dict, mutate) -> None:
    data = mutate(example_config_dict, "/building/elevators/0/door_open_s", 2)
    data = mutate(data, "/building/elevators/0/max_weight_kg", 1000)
    data = mutate(data, "/building/elevators/0/boarding_time_s/std", 0)
    e1 = SimulationConfig.from_contract(data).building.elevators[0]
    assert type(e1.door_open_s) is float
    assert type(e1.max_weight_kg) is float
    assert type(e1.boarding_time_s.std) is float


def test_every_class_is_frozen(config: SimulationConfig) -> None:
    building = config.building
    objects = [
        config,
        building,
        building.metadata,
        building.elevators[0],
        building.elevators[0].boarding_time_s,
    ]
    for obj in objects:
        first_field = dataclasses.fields(obj)[0].name
        with pytest.raises(dataclasses.FrozenInstanceError):
            setattr(obj, first_field, None)


def test_input_dict_is_not_kept(example_config_dict: dict) -> None:
    config = SimulationConfig.from_contract(example_config_dict)
    example_config_dict["building"]["elevators"].clear()
    example_config_dict["building"]["name"] = "changed"
    assert len(config.building.elevators) == 2
    assert config.building.name == "Ariel Tower"


def test_from_contract_does_not_change_its_input(
    example_config_dict: dict, load_example_config
) -> None:
    SimulationConfig.from_contract(example_config_dict)
    assert example_config_dict == load_example_config()


def test_building_type_values() -> None:
    assert {t.value for t in BuildingType} == {
        "office",
        "residential",
        "hotel",
        "hospital",
        "mixed",
    }


def test_classes_are_equal_by_value(example_config_dict: dict) -> None:
    first = SimulationConfig.from_contract(example_config_dict)
    assert first == SimulationConfig.from_contract(example_config_dict)
    assert hash(first) == hash(SimulationConfig.from_contract(example_config_dict))


# --- review follow-ups ------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("path", "value"),
    [("/seed", 1.5), ("/building/elevators/0/initial_floor", 0.5), ("/seed", True)],
)
def test_non_whole_or_bool_integers_are_rejected(
    example_config_dict: dict, mutate, path: str, value: object
) -> None:
    with pytest.raises((ValueError, TypeError)):
        SimulationConfig.from_contract(mutate(example_config_dict, path, value))


def test_replace_rebuilds_the_lookup(config: SimulationConfig) -> None:
    building = config.building
    renamed = dataclasses.replace(building, name="Other", elevators=building.elevators[1:])
    assert renamed.elevator("E2").id == "E2"
    assert not renamed.has_elevator("E1")


def test_copies_keep_working_lookup(config: SimulationConfig) -> None:
    for clone in (copy.deepcopy(config), pickle.loads(pickle.dumps(config))):
        assert clone == config
        assert clone.building.elevator("E2") == config.building.elevator("E2")


def test_repeated_id_lookup_returns_the_first(config: SimulationConfig) -> None:
    e1, e2 = config.building.elevators
    twin = dataclasses.replace(e2, id="E1")
    building = dataclasses.replace(config.building, elevators=(e1, twin))
    assert building.elevator("E1") is e1


def test_elevators_given_as_list_are_stored_as_tuple(config: SimulationConfig) -> None:
    building = dataclasses.replace(config.building, elevators=list(config.building.elevators))
    assert isinstance(building.elevators, tuple)
    assert hash(building) == hash(config.building)


# --- T014: elevator order and config round trip ---------------------------------------------


def test_eligible_elevators_in_config_order(config: SimulationConfig) -> None:
    building = config.building
    assert [e.id for e in building.eligible_elevators(0, 15)] == ["E1", "E2"]
    assert [e.id for e in building.eligible_elevators(0, 5)] == ["E1"]
    assert building.eligible_elevators(-2, 25) == ()
    assert isinstance(building.eligible_elevators(0, 15), tuple)


def test_config_order_wins_over_text_order(example_config_dict: dict, mutate) -> None:
    data = mutate(example_config_dict, "/building/elevators/0/id", "E10")
    building = SimulationConfig.from_contract(data).building
    assert [e.id for e in building.eligible_elevators(0, 15)] == ["E10", "E2"]
    assert building.index_of("E10") == 0
    assert building.index_of("E2") == 1


def test_index_of_unknown_id_raises(config: SimulationConfig) -> None:
    with pytest.raises(KeyError, match="E9"):
        config.building.index_of("E9")


def test_to_contract_round_trips_the_example(
    example_config_dict: dict, load_example_config
) -> None:
    out = SimulationConfig.from_contract(example_config_dict).to_contract()
    assert out == load_example_config()
    assert out["building"]["floors"] == {"min": -2, "max": 20}
    assert isinstance(out["building"]["elevators"][1]["floors"], list)
    assert schema_violations(MessageKind.SIMULATION_CONFIG, out) == ()


def test_to_contract_omits_absent_optionals(example_config_dict: dict, delete) -> None:
    data = delete(delete(example_config_dict, "/building/metadata"), "/building/address")
    out = SimulationConfig.from_contract(data).to_contract()
    assert out == data
    assert "metadata" not in out["building"] and "address" not in out["building"]


def test_to_contract_omits_absent_metadata_fields(example_config_dict: dict, mutate) -> None:
    data = mutate(example_config_dict, "/building/metadata", {"notes": "n", "occupants": 0})
    assert SimulationConfig.from_contract(data).to_contract() == data


def test_to_contract_returns_a_fresh_dict(config: SimulationConfig) -> None:
    first = config.to_contract()
    first["building"]["elevators"].clear()
    assert len(config.to_contract()["building"]["elevators"]) == 2


def test_elevator_to_contract(config: SimulationConfig, load_example_config) -> None:
    assert (
        config.building.elevator("E2").to_contract()
        == load_example_config()["building"]["elevators"][1]
    )


@pytest.mark.parametrize(
    "metadata",
    [{}, {"lobby_floor": 0}, {"building_type": "hotel"}, {"occupants": 0, "timezone": "UTC"}],
)
def test_metadata_round_trips(example_config_dict: dict, mutate, metadata: dict) -> None:
    data = mutate(example_config_dict, "/building/metadata", metadata)
    assert SimulationConfig.from_contract(data).to_contract() == data


def test_unsorted_floor_list_comes_back_ascending(example_config_dict: dict, mutate) -> None:
    data = mutate(example_config_dict, "/building/elevators/1/floors", [20, 0, 10])
    out = SimulationConfig.from_contract(data).to_contract()
    assert out["building"]["elevators"][1]["floors"] == [0, 10, 20]


def test_json_text_round_trip_keeps_every_value(
    config: SimulationConfig, load_example_config
) -> None:
    # Real-valued fields come back as floats (1000 -> 1000.0): equal values, valid JSON numbers.
    text = json.dumps(config.to_contract())
    assert json.loads(text) == load_example_config()
    assert '"max_weight_kg": 1000.0' in text
