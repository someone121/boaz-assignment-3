"""Tests for semantic rules 1-5 and 7 on config.json (contract section 13, R6, SC-002)."""

import pytest

from assignment_3.model.building import SimulationConfig
from assignment_3.model.messages import Request, Response
from assignment_3.model.rules import config_rule_violations, request_violations, response_violations

E0 = "/building/elevators/0"
E1 = "/building/elevators/1"


def _rules(data: dict) -> list[tuple[int | None, str]]:
    return [(v.rule, v.path) for v in config_rule_violations(data)]


def test_contract_example_complies(example_config_dict: dict) -> None:
    assert config_rule_violations(example_config_dict) == ()


class TestRule1UniqueElevatorIds:
    def test_duplicate_id_is_reported_at_the_later_elevator(
        self, example_config_dict: dict, mutate
    ) -> None:
        data = mutate(example_config_dict, f"{E1}/id", "E1")
        (violation,) = config_rule_violations(data)
        assert (violation.source, violation.rule, violation.path) == ("semantic", 1, f"{E1}/id")
        assert "E1" in violation.message
        assert E0 in violation.message

    def test_ids_differing_only_in_case_are_distinct(
        self, example_config_dict: dict, mutate
    ) -> None:
        assert config_rule_violations(mutate(example_config_dict, f"{E1}/id", "e1")) == ()


class TestRule2ElevatorFloorsInBuilding:
    def test_range_partly_outside(self, example_config_dict: dict, mutate) -> None:
        data = mutate(example_config_dict, f"{E0}/floors", {"min": -3, "max": 22})
        (violation,) = config_rule_violations(data)
        assert (violation.rule, violation.path) == (2, f"{E0}/floors")
        for floor in ("-3", "21", "22"):
            assert floor in violation.message

    def test_list_fully_outside(self, example_config_dict: dict, mutate) -> None:
        data = mutate(example_config_dict, f"{E1}/floors", [30, 31])
        data = mutate(data, f"{E1}/initial_floor", 30)
        (violation,) = config_rule_violations(data)
        assert (violation.rule, violation.path) == (2, f"{E1}/floors")
        assert "30" in violation.message and "31" in violation.message

    def test_subset_complies(self, example_config_dict: dict, mutate) -> None:
        data = mutate(example_config_dict, f"{E0}/floors", [-2, 0, 20])
        assert config_rule_violations(data) == ()

    def test_long_list_of_missing_floors_is_shortened(
        self, example_config_dict: dict, mutate
    ) -> None:
        data = mutate(example_config_dict, f"{E0}/floors", {"min": -2, "max": 10**9})
        (violation,) = config_rule_violations(data)
        assert violation.rule == 2
        assert len(violation.message) < 300


class TestRule3InitialFloorServed:
    def test_initial_floor_inside_building_but_not_served(
        self, example_config_dict: dict, mutate
    ) -> None:
        data = mutate(example_config_dict, f"{E1}/initial_floor", 5)
        (violation,) = config_rule_violations(data)
        assert (violation.rule, violation.path) == (3, f"{E1}/initial_floor")
        assert "5" in violation.message

    def test_served_initial_floor_complies(self, example_config_dict: dict, mutate) -> None:
        assert config_rule_violations(mutate(example_config_dict, f"{E1}/initial_floor", 0)) == ()


class TestRule4RangeOrder:
    def test_building_range_reversed(self, example_config_dict: dict, mutate) -> None:
        data = mutate(example_config_dict, "/building/floors", {"min": 20, "max": -2})
        assert (4, "/building/floors") in _rules(data)

    def test_elevator_range_reversed(self, example_config_dict: dict, mutate) -> None:
        data = mutate(example_config_dict, f"{E0}/floors", {"min": 5, "max": 1})
        assert _rules(data) == [(4, f"{E0}/floors")]

    def test_single_floor_range_complies(self, example_config_dict: dict, mutate) -> None:
        data = mutate(example_config_dict, f"{E0}/floors", {"min": 0, "max": 0})
        assert config_rule_violations(data) == ()


class TestRule5BoardingMinNotAboveMean:
    def test_min_above_mean(self, example_config_dict: dict, mutate) -> None:
        data = mutate(example_config_dict, f"{E0}/boarding_time_s/min", 1.5)
        (violation,) = config_rule_violations(data)
        assert (violation.rule, violation.path) == (5, f"{E0}/boarding_time_s/min")

    def test_min_equal_to_mean_complies(self, example_config_dict: dict, mutate) -> None:
        data = mutate(example_config_dict, f"{E0}/boarding_time_s/min", 1.2)
        assert config_rule_violations(data) == ()


class TestRule7LobbyInBuilding:
    def test_absent_lobby_complies(self, example_config_dict: dict, delete) -> None:
        data = delete(example_config_dict, "/building/metadata/lobby_floor")
        assert config_rule_violations(data) == ()
        assert config_rule_violations(delete(example_config_dict, "/building/metadata")) == ()

    def test_lobby_outside_building(self, example_config_dict: dict, mutate) -> None:
        data = mutate(example_config_dict, "/building/metadata/lobby_floor", 21)
        (violation,) = config_rule_violations(data)
        assert (violation.rule, violation.path) == (7, "/building/metadata/lobby_floor")
        assert "21" in violation.message


class TestFollowOnErrorsAreSkipped:
    def test_reversed_elevator_range_skips_rules_2_and_3(
        self, example_config_dict: dict, mutate
    ) -> None:
        data = mutate(example_config_dict, f"{E0}/floors", {"min": 30, "max": 25})
        assert _rules(data) == [(4, f"{E0}/floors")]

    def test_reversed_building_range_skips_rules_2_and_7(
        self, example_config_dict: dict, mutate
    ) -> None:
        data = mutate(example_config_dict, "/building/floors", {"min": 20, "max": -2})
        data = mutate(data, "/building/metadata/lobby_floor", 99)
        assert _rules(data) == [(4, "/building/floors")]


def test_several_violations_reported_together_sorted_by_rule_then_path(
    example_config_dict: dict, mutate
) -> None:
    data = mutate(example_config_dict, "/building/metadata/lobby_floor", 50)
    data = mutate(data, f"{E1}/boarding_time_s/min", 9)
    data = mutate(data, f"{E0}/boarding_time_s/min", 9)
    data = mutate(data, f"{E1}/initial_floor", 5)
    data = mutate(data, f"{E1}/id", "E1")
    assert _rules(data) == [
        (1, f"{E1}/id"),
        (3, f"{E1}/initial_floor"),
        (5, f"{E0}/boarding_time_s/min"),
        (5, f"{E1}/boarding_time_s/min"),
        (7, "/building/metadata/lobby_floor"),
    ]


def test_whole_number_floats_are_accepted(example_config_dict: dict, mutate) -> None:
    data = mutate(example_config_dict, f"{E1}/floors", [0.0, 10.0])
    data = mutate(data, f"{E1}/initial_floor", 10.0)
    assert config_rule_violations(data) == ()


def test_input_is_not_changed(example_config_dict: dict, load_example_config) -> None:
    config_rule_violations(example_config_dict)
    assert example_config_dict == load_example_config()


@pytest.mark.parametrize("rule_path", ["/building/floors", f"{E0}/floors"])
def test_reversed_range_message_names_both_bounds(
    example_config_dict: dict, mutate, rule_path: str
) -> None:
    data = mutate(example_config_dict, rule_path, {"min": 7, "max": 3})
    violation = next(v for v in config_rule_violations(data) if v.path == rule_path)
    assert "7" in violation.message and "3" in violation.message


# --- review follow-ups ------------------------------------------------------------------------


def test_huge_building_and_elevator_ranges_are_not_walked(
    example_config_dict: dict, mutate
) -> None:
    data = mutate(example_config_dict, "/building/floors", {"min": 0, "max": 10**12})
    data = mutate(data, f"{E0}/floors", {"min": 0, "max": 10**12 + 3})
    data = mutate(data, "/building/elevators", [data["building"]["elevators"][0]])
    (violation,) = config_rule_violations(data)
    assert violation.rule == 2
    assert str(10**12 + 1) in violation.message and str(10**12 + 3) in violation.message


def test_paths_sort_numerically_with_many_elevators(example_config_dict: dict, mutate) -> None:
    template = example_config_dict["building"]["elevators"][0]
    elevators = [
        {**template, "id": f"E{i}", "boarding_time_s": {"mean": 1, "std": 0, "min": 2}}
        for i in range(11)
    ]
    data = mutate(example_config_dict, "/building/elevators", elevators)
    paths = [v.path for v in config_rule_violations(data)]
    assert paths == [f"/building/elevators/{i}/boarding_time_s/min" for i in range(11)]


def test_list_building_rules_2_and_7(example_config_dict: dict, mutate) -> None:
    data = mutate(example_config_dict, "/building/floors", [-2, 0, 10, 20])
    data = mutate(data, f"{E0}/floors", {"min": -2, "max": 1})
    data = mutate(data, f"{E1}/floors", [0, 10, 15])
    data = mutate(data, "/building/metadata/lobby_floor", 5)
    violations = config_rule_violations(data)
    assert [(v.rule, v.path) for v in violations] == [
        (2, f"{E0}/floors"),
        (2, f"{E1}/floors"),
        (7, "/building/metadata/lobby_floor"),
    ]
    assert "-1, 1 are not" in violations[0].message
    assert "15 are not" in violations[1].message


def test_list_building_compliant(example_config_dict: dict, mutate) -> None:
    data = mutate(example_config_dict, "/building/floors", [-2, -1, 0, 10, 20])
    data = mutate(data, f"{E0}/floors", {"min": -2, "max": 0})
    data = mutate(data, f"{E1}/floors", [0, 10, 20])
    assert config_rule_violations(data) == ()


# --- T018: rules 6 and 8 on run-time messages -------------------------------------------------


@pytest.fixture
def building(example_config_dict: dict):
    return SimulationConfig.from_contract(example_config_dict).building


@pytest.fixture
def gap_building(example_config_dict: dict, mutate):
    """Building -2..20 where floor 7 is a building floor that no elevator stops at."""
    data = mutate(example_config_dict, f"{E0}/floors", [-2, -1, 0, 1, 2, 3, 4, 5, 6])
    return SimulationConfig.from_contract(data).building


def _msg_rules(violations) -> list[tuple[int | None, str]]:
    return [(v.rule, v.path) for v in violations]


class TestRule6RequestServable:
    def test_served_request_complies(self, building) -> None:
        assert request_violations(Request("R1", 0.0, 0, 15), building) == ()

    def test_same_floor_is_rejected(self, building) -> None:
        violations = request_violations(Request("R1", 0.0, 3, 3), building)
        assert _msg_rules(violations) == [(6, "/dst")]
        assert violations[0].source == "semantic"

    def test_destination_no_elevator_serves(self, building) -> None:
        violations = request_violations(Request("R1", 0.0, 0, 25), building)
        assert _msg_rules(violations) == [(6, "/dst")]
        assert "25" in violations[0].message

    def test_source_no_elevator_serves(self, building) -> None:
        assert _msg_rules(request_violations(Request("R1", 0.0, -5, 0), building)) == [(6, "/src")]

    def test_building_floor_no_elevator_stops_at(self, gap_building) -> None:
        violations = request_violations(Request("R1", 0.0, 7, 0), gap_building)
        assert _msg_rules(violations) == [(6, "/src")]

    def test_floors_served_separately_but_by_no_single_elevator(self, gap_building) -> None:
        violations = request_violations(Request("R1", 0.0, 3, 15), gap_building)
        assert _msg_rules(violations) == [(6, "")]

    def test_same_unserved_floor_reports_both_problems(self, building) -> None:
        violations = request_violations(Request("R1", 0.0, 25, 25), building)
        assert _msg_rules(violations) == [(6, "/dst"), (6, "/src")]


class TestRule8ResponseServesRequest:
    def test_elevator_that_stops_at_both_floors_complies(self, building) -> None:
        request = Request("R1", 0.0, 0, 5)
        assert response_violations(Response("R1", "E1"), request, building) == ()

    def test_elevator_missing_a_floor_is_rejected(self, building) -> None:
        request = Request("R1", 0.0, 0, 5)
        violations = response_violations(Response("R1", "E2"), request, building)
        assert _msg_rules(violations) == [(8, "/elevator_id")]
        assert "E2" in violations[0].message and "5" in violations[0].message

    def test_unknown_elevator_is_rejected(self, building) -> None:
        request = Request("R1", 0.0, 0, 15)
        violations = response_violations(Response("R1", "E9"), request, building)
        assert _msg_rules(violations) == [(8, "/elevator_id")]
        assert "E9" in violations[0].message

    def test_mismatched_request_id_is_rejected(self, building) -> None:
        request = Request("R1", 0.0, 0, 15)
        violations = response_violations(Response("R2", "E1"), request, building)
        assert _msg_rules(violations) == [(None, "/request_id")]
        assert violations[0].source == "semantic"

    def test_both_problems_are_reported_rule_first(self, building) -> None:
        request = Request("R1", 0.0, 0, 5)
        violations = response_violations(Response("R2", "E2"), request, building)
        assert _msg_rules(violations) == [(8, "/elevator_id"), (None, "/request_id")]

    def test_re_request_ids_must_match_exactly(self, building) -> None:
        request = Request("R1-2", 0.0, 0, 15)
        assert response_violations(Response("R1-2", "E2"), request, building) == ()
        assert response_violations(Response("R1", "E2"), request, building) != ()
