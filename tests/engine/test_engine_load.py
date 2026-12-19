"""T011: loading a run (SimulationEngine.__init__, load_engine, config) — FR-001, FR-009, R6."""

from __future__ import annotations

import dataclasses
from pathlib import Path

import pytest

from assignment_3.dispatch import CostInsertionDispatcher, FcfsDispatcher
from assignment_3.engine import RequestFileError, SimulationEngine, load_engine
from assignment_3.engine.car import CarState
from assignment_3.model import (
    ContractValidationError,
    ElevatorState,
    Request,
    Response,
    RuntimeConfig,
    SimulationConfig,
    load_runtime_config,
    load_simulation_config,
    parse_runtime_config,
)

FIXTURES = Path(__file__).parent / "fixtures"
ONE_CAR = FIXTURES / "one_car.config.json"
TWO_CARS = FIXTURES / "two_cars_subsets.config.json"
FCFS_RUNTIME = FIXTURES / "fcfs.runtime.json"


class RecordingDispatcher:
    """A stub that records every call in order."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, object]] = []

    def configure(self, config: SimulationConfig) -> None:
        self.calls.append(("configure", config))

    def assign(self, request: Request, elevator_states: tuple[ElevatorState, ...]) -> Response:
        self.calls.append(("assign", request))
        return Response(request.request_id, elevator_states[0].elevator_id)


def _csv(tmp_path: Path, *rows: str) -> Path:
    path = tmp_path / "requests.csv"
    path.write_text("request_id,time_s,src,dst\n" + "".join(f"{row}\n" for row in rows), "utf-8")
    return path


def _heavy_runtime() -> RuntimeConfig:  # every passenger weighs between 850 and 950 kg
    return parse_runtime_config(
        {
            "passenger_weight_kg": {"mean": 900, "std": 10, "min": 850, "max": 950},
            "dispatcher": {"name": "FCFS", "alpha": 1.0, "fallback": "FCFS"},
        }
    )


# --- a valid load ---------------------------------------------------------------------------


def test_valid_load_starts_at_time_zero_with_idle_cars(tmp_path: Path) -> None:
    dispatcher = RecordingDispatcher()
    engine = load_engine(
        TWO_CARS, _csv(tmp_path, "R1,0.00,1,2"), FCFS_RUNTIME, dispatcher=dispatcher
    )
    assert engine._time_s == 0.0
    assert [car.elevator_id for car in engine._cars] == ["E1", "E2"]
    for car, initial in zip(engine._cars, (0, 9), strict=True):
        assert car.state is CarState.IDLE
        assert car.position(0.0) == initial
        assert car.riders == [] and car.assigned_waiting == []
    assert engine._requests == (Request("R1", 0.0, 1, 2),)
    assert engine._next_request == 0


def test_configure_is_called_exactly_once_and_before_any_assign(tmp_path: Path) -> None:
    dispatcher = RecordingDispatcher()
    engine = load_engine(
        ONE_CAR, _csv(tmp_path, "R1,0.00,1,2"), FCFS_RUNTIME, dispatcher=dispatcher
    )
    assert dispatcher.calls == [("configure", engine.config)]


def test_config_property_is_the_loaded_configuration(tmp_path: Path) -> None:
    engine = load_engine(ONE_CAR, _csv(tmp_path), FCFS_RUNTIME)
    assert engine.config == load_simulation_config(ONE_CAR)


def test_constructor_accepts_an_in_code_run() -> None:
    config = load_simulation_config(ONE_CAR)
    dispatcher = RecordingDispatcher()
    engine = SimulationEngine(
        config, [Request("R1", 0.0, 1, 2)], load_runtime_config(FCFS_RUNTIME), dispatcher
    )
    assert engine.config is config
    assert engine._requests == (Request("R1", 0.0, 1, 2),)
    assert dispatcher.calls == [("configure", config)]


def test_the_random_generator_uses_the_config_seed(tmp_path: Path) -> None:
    engine = load_engine(ONE_CAR, _csv(tmp_path), FCFS_RUNTIME)
    assert engine._rng.seed == 7


# --- dispatcher choice ----------------------------------------------------------------------


def test_no_dispatcher_creates_the_runtime_one(tmp_path: Path) -> None:
    engine = load_engine(ONE_CAR, _csv(tmp_path), FCFS_RUNTIME)
    assert isinstance(engine._dispatcher, FcfsDispatcher)


def test_no_runtime_path_uses_the_defaults_and_builds_cost_insertion(tmp_path: Path) -> None:
    # Feature 004 registers CostInsertion (plan SI-2, Track A edit flagged in the PR).
    engine = load_engine(ONE_CAR, _csv(tmp_path))
    assert isinstance(engine._dispatcher, CostInsertionDispatcher)
    assert engine._dispatcher.alpha == 1.0


def test_no_runtime_path_uses_the_defaults(tmp_path: Path) -> None:
    engine = load_engine(ONE_CAR, _csv(tmp_path), dispatcher=RecordingDispatcher())
    assert engine._runtime == load_runtime_config(None)


# --- rule 6 and too-heavy -------------------------------------------------------------------


def test_rule_6_rows_are_reported_with_line_numbers(tmp_path: Path) -> None:
    path = _csv(tmp_path, "R1,0.00,1,2", "R2,1.00,4,4", "R3,2.00,0,25", "R4,3.00,3,8")
    with pytest.raises(RequestFileError) as caught:
        load_engine(TWO_CARS, path, FCFS_RUNTIME)
    assert [str(problem) for problem in caught.value.problems] == [
        "line 3 (R2): src and dst are the same floor 4",
        "line 4 (R3): no elevator stops at floor 25",
        "line 5 (R4): no single elevator stops at both 3 and 8",
    ]
    assert caught.value.path == path


def test_too_heavy_rows_are_reported(tmp_path: Path) -> None:
    runtime_path = tmp_path / "heavy.runtime.json"
    runtime_path.write_text(
        '{"passenger_weight_kg": {"mean": 900, "std": 10, "min": 850, "max": 950},'
        ' "dispatcher": {"name": "FCFS", "alpha": 1.0, "fallback": "FCFS"}}',
        "utf-8",
    )
    with pytest.raises(RequestFileError) as caught:
        load_engine(ONE_CAR, _csv(tmp_path, "R1,0.00,0,9"), runtime_path)
    (problem,) = caught.value.problems
    assert (problem.line, problem.request_id) == (2, "R1")
    assert problem.message.startswith("passenger weight ")
    assert problem.message.endswith(" kg exceeds every elevator serving 0→9")
    weight = float(problem.message.split()[2])
    assert 850 <= weight <= 950


def test_a_passenger_light_enough_for_one_serving_elevator_is_accepted() -> None:
    config = load_simulation_config(TWO_CARS)
    e1, e2 = config.building.elevators
    heavy_e1 = dataclasses.replace(e1, max_weight_kg=1000)
    building = dataclasses.replace(config.building, elevators=(heavy_e1, e2))
    config = dataclasses.replace(config, building=building)
    # 0->1 is served by E1 only (1000 kg); 0->9 by E2 only (800 kg).
    SimulationEngine(config, [Request("R1", 0.0, 0, 1)], _heavy_runtime(), RecordingDispatcher())
    with pytest.raises(RequestFileError, match="exceeds every elevator serving 0→9"):
        SimulationEngine(
            config, [Request("R1", 0.0, 0, 9)], _heavy_runtime(), RecordingDispatcher()
        )


def test_format_and_building_problems_are_reported_together_sorted_by_line() -> None:
    with pytest.raises(RequestFileError) as caught:
        load_engine(ONE_CAR, FIXTURES / "bad_requests.csv", FCFS_RUNTIME)
    problems = caught.value.problems
    lines = [problem.line for problem in problems]
    assert lines == sorted(lines)
    assert {3, 4, 5, 6, 7, 8, 9, 10, 11, 12} <= set(lines)
    by_line = {problem.line: str(problem) for problem in problems}
    assert by_line[4] == "line 4 (R3): src and dst are the same floor 4"
    assert by_line[5] == "line 5 (R4): no elevator stops at floor 25"
    assert by_line[3].startswith("line 3 (R2): time_s")


def test_a_rejected_load_does_not_configure_the_dispatcher(tmp_path: Path) -> None:
    dispatcher = RecordingDispatcher()
    with pytest.raises(RequestFileError):
        load_engine(ONE_CAR, _csv(tmp_path, "R1,0.00,4,4"), FCFS_RUNTIME, dispatcher=dispatcher)
    assert dispatcher.calls == []


# --- the constructor checks what load_engine checks ----------------------------------------


@pytest.mark.parametrize(
    ("requests", "expected"),
    [
        (
            [Request("R1", 0.0, 1, 2), Request("R1", 1.0, 2, 3)],
            "line 3 (R1): duplicate request_id, first on line 2",
        ),
        (
            [Request("M1", 0.0, 1, 2)],
            "line 2 (M1): ids of the form M<n> are reserved for manual requests",
        ),
        (
            [Request("R2", 1.0, 1, 2), Request("R1", 0.0, 2, 3)],
            "line 3 (R1): out of order after line 2 (R2)",
        ),
        (
            [Request("R1", 0.0, 1, 2), Request("R1-2", 1.0, 2, 3)],
            "line 3 (R1-2): clashes with the re-request id of R1 (line 2)",
        ),
        ([Request("R1", 0.0, 3, 3)], "line 2 (R1): src and dst are the same floor 3"),
        ([Request(" R1", 0.0, 1, 2)], "line 2 ( R1): request_id has leading or trailing spaces"),
    ],
)
def test_constructor_rejects_bad_request_sequences(requests: list[Request], expected: str) -> None:
    dispatcher = RecordingDispatcher()
    with pytest.raises(RequestFileError) as caught:
        SimulationEngine(
            load_simulation_config(ONE_CAR), requests, load_runtime_config(FCFS_RUNTIME), dispatcher
        )
    assert [str(problem) for problem in caught.value.problems] == [expected]
    assert caught.value.path is None
    assert dispatcher.calls == []


@pytest.mark.parametrize("bad_time", [-1.0, float("nan"), float("inf")])
def test_constructor_rejects_bad_times(bad_time: float) -> None:
    with pytest.raises(RequestFileError, match="time_s"):
        SimulationEngine(
            load_simulation_config(ONE_CAR),
            [Request("R1", bad_time, 1, 2)],
            load_runtime_config(FCFS_RUNTIME),
            RecordingDispatcher(),
        )


def test_constructor_revalidates_an_in_code_configuration() -> None:
    config = load_simulation_config(ONE_CAR)
    (elevator,) = config.building.elevators
    broken = dataclasses.replace(elevator, initial_floor=42)  # outside the building
    config = dataclasses.replace(
        config, building=dataclasses.replace(config.building, elevators=(broken,))
    )
    dispatcher = RecordingDispatcher()
    with pytest.raises(ContractValidationError):
        SimulationEngine(config, [], load_runtime_config(FCFS_RUNTIME), dispatcher)
    assert dispatcher.calls == []


def test_the_package_exports_the_engine_and_its_loader() -> None:
    from assignment_3 import engine as package

    assert {"SimulationEngine", "load_engine"} <= set(package.__all__)


def test_constructor_reports_sequence_and_building_problems_together_sorted_by_line() -> None:
    requests = [Request("R2", 1.0, 1, 2), Request("R1", 0.0, 4, 4), Request("R3", 2.0, 0, 25)]
    with pytest.raises(RequestFileError) as caught:
        SimulationEngine(
            load_simulation_config(TWO_CARS),
            requests,
            load_runtime_config(FCFS_RUNTIME),
            RecordingDispatcher(),
        )
    assert [str(problem) for problem in caught.value.problems] == [
        "line 3 (R1): out of order after line 2 (R2)",
        "line 3 (R1): src and dst are the same floor 4",
        "line 4 (R3): no elevator stops at floor 25",
    ]


def test_an_error_from_configure_propagates() -> None:
    class FailingDispatcher(RecordingDispatcher):
        def configure(self, config: SimulationConfig) -> None:
            raise RuntimeError("cannot configure")

    with pytest.raises(RuntimeError, match="cannot configure"):
        SimulationEngine(
            load_simulation_config(ONE_CAR),
            [],
            load_runtime_config(FCFS_RUNTIME),
            FailingDispatcher(),
        )
