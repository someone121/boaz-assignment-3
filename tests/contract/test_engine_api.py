"""T022: the engine API contract, run against ``SimulationEngine`` (SC-007).

One test per ``EngineApi`` operation and per documented error of
``specs/003-simulation-engine/contracts/engine-api.md``, plus its "Finished runs" and "Guarantees"
sections and US4 scenario 6 (stepping and snapshots do not change the outputs).
"""

from __future__ import annotations

import dataclasses
import json
import math
import random
from collections.abc import Sequence
from pathlib import Path

import pytest
from invariants import check_floor_steps

from assignment_3.dispatch import FcfsDispatcher, UnknownDispatcherError, registry
from assignment_3.engine import (
    Direction,
    DispatcherAnswerError,
    DoorState,
    ElevatorView,
    EngineApi,
    EngineFailedError,
    LiveMetrics,
    MetricsSummary,
    OutputFiles,
    OutputWriteError,
    RequestFileError,
    RequestRejectedError,
    SimulationEngine,
    Snapshot,
    load_engine,
)
from assignment_3.model import (
    ConfigFileError,
    ContractValidationError,
    DispatcherName,
    Elevator,
    ElevatorState,
    Request,
    Response,
    RuntimeConfigError,
    SimulationConfig,
    load_runtime_config,
    load_simulation_config,
)

ROOT = Path(__file__).resolve().parents[2]
FIXTURES = ROOT / "tests" / "engine" / "fixtures"
EXAMPLE = ROOT / "contracts" / "example.config.json"
REQUESTS = FIXTURES / "small_requests.csv"
FCFS_RUNTIME = FIXTURES / "fcfs.runtime.json"
CAPACITY_RUNTIME = FIXTURES / "capacity.runtime.json"


def _engine() -> SimulationEngine:
    return load_engine(EXAMPLE, REQUESTS, FCFS_RUNTIME)


def _files(engine: SimulationEngine, folder: Path) -> tuple[bytes, bytes, bytes]:
    files = engine.write_outputs(folder)
    return (
        files.output_csv.read_bytes(),
        files.failed_requests_csv.read_bytes(),
        files.metrics_json.read_bytes(),
    )


def _with_elevators(config: SimulationConfig, *elevators: Elevator) -> SimulationConfig:
    building = dataclasses.replace(config.building, elevators=tuple(elevators))
    return dataclasses.replace(config, building=building)


class _WrongCar(FcfsDispatcher):
    """FCFS that answers with an unknown elevator while ``bad``."""

    def __init__(self) -> None:
        super().__init__()
        self.bad = True

    def assign(self, request: Request, states: Sequence[ElevatorState]) -> Response:
        """Answer with an unknown car while ``bad``, else as FCFS."""
        if self.bad:
            return Response(request.request_id, "NOPE")
        return super().assign(request, states)


def _engine_with(dispatcher: FcfsDispatcher, *requests: Request) -> SimulationEngine:
    config = load_simulation_config(EXAMPLE)
    return SimulationEngine(config, list(requests), load_runtime_config(FCFS_RUNTIME), dispatcher)


def _failed_engine() -> SimulationEngine:
    engine = _engine_with(_WrongCar(), Request("R1", 1.0, 0, 5))
    with pytest.raises(DispatcherAnswerError):
        engine.advance(2.0)
    return engine


# --- the protocol -----------------------------------------------------------------------------


def test_simulation_engine_is_an_engine_api() -> None:
    assert isinstance(_engine(), EngineApi)


def test_the_contracts_fake_engine_sketch_is_an_engine_api() -> None:
    class FakeEngine:  # the sketch in "Building against a fake engine"
        def __init__(self, config):  # type: ignore[no-untyped-def]
            self._config, self._t = config, 0.0

        @property
        def config(self):  # type: ignore[no-untyped-def]
            return self._config

        def advance(self, dt_s):  # type: ignore[no-untyped-def]
            self._t += dt_s

        def snapshot(self):  # type: ignore[no-untyped-def]
            cars = tuple(
                ElevatorView(
                    e.id,
                    float(e.initial_floor),
                    e.initial_floor,
                    Direction.NONE,
                    DoorState.CLOSED,
                    (),
                    0,
                    0.0,
                    (),
                )
                for e in self._config.building.elevators
            )
            return Snapshot(self._t, cars, (), LiveMetrics(None, None, 0, 0, 0, 0), 0, False)

        def add_request(self, src, dst):  # type: ignore[no-untyped-def]
            return "M1"

        def reset(self, config=None):  # type: ignore[no-untyped-def]
            self._t = 0.0

        def run_to_completion(self):  # type: ignore[no-untyped-def]
            raise NotImplementedError

        def write_outputs(self, folder):  # type: ignore[no-untyped-def]
            raise NotImplementedError

    assert isinstance(FakeEngine(load_simulation_config(EXAMPLE)), EngineApi)


# --- loading ----------------------------------------------------------------------------------


def test_load_engine_starts_at_time_zero_with_cars_at_their_initial_floors() -> None:
    engine = _engine()
    snap = engine.snapshot()
    assert snap.time_s == 0.0
    for car, elevator in zip(snap.elevators, engine.config.building.elevators, strict=True):
        assert (car.elevator_id, car.floor, car.door) == (
            elevator.id,
            elevator.initial_floor,
            DoorState.CLOSED,
        )


def test_load_engine_configures_the_dispatcher_once() -> None:
    calls: list[SimulationConfig] = []

    class Counting(FcfsDispatcher):
        def configure(self, config: SimulationConfig) -> None:
            calls.append(config)
            super().configure(config)

    load_engine(EXAMPLE, REQUESTS, FCFS_RUNTIME, dispatcher=Counting())
    assert len(calls) == 1


def test_load_engine_refuses_a_missing_config() -> None:
    with pytest.raises(ConfigFileError):
        load_engine(FIXTURES / "missing.config.json", REQUESTS, FCFS_RUNTIME)


def test_load_engine_refuses_an_invalid_config(tmp_path: Path) -> None:
    document = json.loads(EXAMPLE.read_text(encoding="utf-8"))
    elevators = document["building"]["elevators"]
    elevators[1]["id"] = elevators[0]["id"]
    bad = tmp_path / "config.json"
    bad.write_text(json.dumps(document), encoding="utf-8")
    with pytest.raises(ContractValidationError):
        load_engine(bad, REQUESTS, FCFS_RUNTIME)


def test_load_engine_refuses_an_invalid_runtime(tmp_path: Path) -> None:
    bad = tmp_path / "runtime.json"
    bad.write_text('{"dispatcher": {"name": 5}}', encoding="utf-8")
    with pytest.raises(RuntimeConfigError):
        load_engine(EXAMPLE, REQUESTS, bad)


def test_load_engine_lists_every_request_problem() -> None:
    with pytest.raises(RequestFileError) as raised:
        load_engine(EXAMPLE, FIXTURES / "bad_requests.csv", FCFS_RUNTIME)
    assert len(raised.value.problems) > 1


def test_load_engine_names_the_available_dispatchers_for_an_unknown_one(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    only_fcfs = {DispatcherName.FCFS: registry._FACTORIES[DispatcherName.FCFS]}
    monkeypatch.setattr(registry, "_FACTORIES", only_fcfs)  # SCAN "does not exist yet"
    runtime = tmp_path / "runtime.json"
    runtime.write_text('{"dispatcher": {"name": "SCAN"}}', encoding="utf-8")
    with pytest.raises(UnknownDispatcherError) as raised:
        load_engine(EXAMPLE, REQUESTS, runtime)
    assert "FCFS" in str(raised.value)


def test_load_engine_refuses_reserved_manual_ids(tmp_path: Path) -> None:
    requests = tmp_path / "requests.csv"
    requests.write_text("request_id,time_s,src,dst\nM1,0.00,0,3\n", encoding="utf-8")
    with pytest.raises(RequestFileError):
        load_engine(EXAMPLE, requests, FCFS_RUNTIME)


# --- advance ----------------------------------------------------------------------------------


def test_advance_moves_time_by_exactly_dt() -> None:
    engine = _engine()
    engine.advance(0.25)
    engine.advance(1.5)
    assert engine.snapshot().time_s == 1.75


@pytest.mark.parametrize("bad", [0.0, -1.0, math.nan, math.inf])
def test_advance_refuses_a_bad_step_and_changes_nothing(bad: float) -> None:
    engine = _engine()
    engine.advance(1.0)
    before = engine.snapshot()
    with pytest.raises(ValueError):
        engine.advance(bad)
    assert engine.snapshot() == before


def test_advance_raises_dispatcher_answer_error_for_an_invalid_answer() -> None:
    engine = _engine_with(_WrongCar(), Request("R1", 1.0, 0, 5))
    with pytest.raises(DispatcherAnswerError) as raised:
        engine.advance(2.0)
    assert raised.value.response.elevator_id == "NOPE"


def test_advance_after_an_invalid_answer_raises_engine_failed_error() -> None:
    engine = _failed_engine()
    with pytest.raises(EngineFailedError):
        engine.advance(1.0)


# --- snapshot ---------------------------------------------------------------------------------


def test_snapshot_does_not_change_the_state() -> None:
    engine = _engine()
    engine.advance(3.0)
    first = engine.snapshot()
    assert engine.snapshot() == first
    engine.advance(1.0)
    assert first.time_s == 3.0


def test_snapshot_is_frozen() -> None:
    snap = _engine().snapshot()
    with pytest.raises(dataclasses.FrozenInstanceError):
        snap.time_s = 1.0  # type: ignore[misc]


def test_snapshot_works_on_a_failed_engine() -> None:
    assert isinstance(_failed_engine().snapshot(), Snapshot)


# --- add_request ------------------------------------------------------------------------------


def test_add_request_returns_m_ids_and_counts_like_any_request(tmp_path: Path) -> None:
    engine = _engine()
    engine.advance(1.0)
    assert engine.add_request(0, 3) == "M1"
    assert engine.add_request(3, 0) == "M2"
    assert "M1" in [w.request_id for w in engine.snapshot().waiting_at(0)]
    summary = engine.run_to_completion()
    assert summary.manual_requests == 2
    output, _, _ = _files(engine, tmp_path)
    assert output.count(b"\nM1,") == 3
    assert output.count(b"\nM2,") == 3


def test_add_request_refusal_raises_request_rejected_error_and_changes_nothing() -> None:
    engine = _engine()
    engine.advance(1.0)
    before = engine.snapshot()
    with pytest.raises(RequestRejectedError):
        engine.add_request(2, 2)
    assert engine.snapshot() == before
    assert engine.add_request(0, 3) == "M1"


def test_add_request_refuses_floors_no_single_elevator_serves() -> None:
    config = load_simulation_config(FIXTURES / "two_cars_subsets.config.json")
    runtime = load_runtime_config(FCFS_RUNTIME)
    engine = SimulationEngine(config, [], runtime, FcfsDispatcher())
    with pytest.raises(RequestRejectedError):
        engine.add_request(1, 8)  # E1 serves 0-5, E2 serves 0 and 6-9
    with pytest.raises(RequestRejectedError):
        engine.add_request(1, 42)  # no elevator stops at 42


def test_add_request_refuses_a_passenger_too_heavy_for_every_serving_elevator() -> None:
    runtime = load_runtime_config(FCFS_RUNTIME)
    heavy = dataclasses.replace(
        runtime,
        passenger_weight_kg=dataclasses.replace(
            runtime.passenger_weight_kg, mean=1e6, std=0.0, max=2e6
        ),
    )
    engine = SimulationEngine(load_simulation_config(EXAMPLE), [], heavy, FcfsDispatcher())
    with pytest.raises(RequestRejectedError):
        engine.add_request(0, 3)


def test_add_request_with_an_invalid_answer_raises_dispatcher_answer_error() -> None:
    with pytest.raises(DispatcherAnswerError):
        _engine_with(_WrongCar()).add_request(0, 3)


def test_add_request_on_a_failed_engine_raises_engine_failed_error() -> None:
    with pytest.raises(EngineFailedError):
        _failed_engine().add_request(0, 3)


# --- reset ------------------------------------------------------------------------------------


def test_reset_restarts_at_zero_and_clears_a_failed_engine() -> None:
    dispatcher = _WrongCar()
    engine = _engine_with(dispatcher, Request("R1", 1.0, 0, 5))
    with pytest.raises(DispatcherAnswerError):
        engine.advance(2.0)
    dispatcher.bad = False
    engine.reset()
    assert engine.snapshot().time_s == 0.0
    assert engine.run_to_completion().delivered == 1


def test_reset_restarts_the_manual_counter_and_configures_the_dispatcher_again() -> None:
    configs: list[SimulationConfig] = []

    class Counting(FcfsDispatcher):
        def configure(self, config: SimulationConfig) -> None:
            configs.append(config)
            super().configure(config)

    engine = load_engine(EXAMPLE, REQUESTS, FCFS_RUNTIME, dispatcher=Counting())
    assert engine.add_request(0, 3) == "M1"
    engine.reset()
    assert engine.add_request(0, 3) == "M1"
    assert len(configs) == 2
    with pytest.raises(RequestFileError):
        engine.reset(_with_elevators(engine.config, engine.config.building.elevators[-1]))
    assert len(configs) == 2  # a refused reset does not configure


def test_reset_with_other_elevators() -> None:
    engine = _engine()
    elevators = engine.config.building.elevators
    extra = dataclasses.replace(elevators[0], id="EX")
    engine.reset(_with_elevators(engine.config, *elevators, extra))
    assert [car.elevator_id for car in engine.snapshot().elevators][-1] == "EX"
    assert engine.run_to_completion().finished


def test_reset_refuses_an_invalid_config_and_keeps_the_state() -> None:
    engine = _engine()
    engine.advance(5.0)
    before = engine.snapshot()
    first, second, *rest = engine.config.building.elevators
    duplicate = _with_elevators(
        engine.config, first, dataclasses.replace(second, id=first.id), *rest
    )
    with pytest.raises(ContractValidationError):
        engine.reset(duplicate)
    assert engine.snapshot() == before


def test_reset_refuses_a_building_that_cannot_serve_a_request_and_keeps_the_state() -> None:
    engine = _engine()
    engine.advance(5.0)
    before = engine.snapshot()
    with pytest.raises(RequestFileError):
        engine.reset(_with_elevators(engine.config, engine.config.building.elevators[-1]))
    assert engine.snapshot() == before


# --- run_to_completion and write_outputs ------------------------------------------------------


def test_run_to_completion_finishes_and_repeats_the_same_summary() -> None:
    engine = _engine()
    summary = engine.run_to_completion()
    assert isinstance(summary, MetricsSummary)
    assert summary.finished and engine.snapshot().finished
    assert engine.snapshot().time_s == summary.end_time_s
    assert engine.run_to_completion() == summary
    assert engine.snapshot().time_s == summary.end_time_s


def test_run_to_completion_raises_dispatcher_answer_error_for_an_invalid_answer() -> None:
    with pytest.raises(DispatcherAnswerError):
        _engine_with(_WrongCar(), Request("R1", 1.0, 0, 5)).run_to_completion()


def test_run_to_completion_on_a_failed_engine_raises_engine_failed_error() -> None:
    with pytest.raises(EngineFailedError):
        _failed_engine().run_to_completion()


def test_write_outputs_writes_the_three_files_at_any_time(tmp_path: Path) -> None:
    engine = _engine()
    engine.advance(3.0)
    files = engine.write_outputs(tmp_path / "new" / "folder")
    assert isinstance(files, OutputFiles)
    names = [p.name for p in (files.output_csv, files.failed_requests_csv, files.metrics_json)]
    assert names == ["output.csv", "failed_requests.csv", "metrics.json"]
    assert json.loads(files.metrics_json.read_text(encoding="utf-8"))["finished"] is False
    assert _failed_engine().write_outputs(tmp_path / "failed").output_csv.exists()


def test_write_outputs_raises_output_write_error(tmp_path: Path) -> None:
    blocker = tmp_path / "a-file"
    blocker.write_text("not a folder", encoding="utf-8")
    with pytest.raises(OutputWriteError):
        _engine().write_outputs(blocker)


# --- finished runs ----------------------------------------------------------------------------


def test_advancing_a_finished_run_only_moves_time(tmp_path: Path) -> None:
    engine = _engine()
    engine.run_to_completion()
    before = engine.snapshot()
    output_before = _files(engine, tmp_path / "before")[:2]
    engine.advance(100.0)
    after = engine.snapshot()
    assert after.time_s == before.time_s + 100.0
    assert dataclasses.replace(after, time_s=before.time_s) == before
    assert _files(engine, tmp_path / "after")[:2] == output_before


def test_a_manual_request_unfinishes_a_finished_run() -> None:
    engine = _engine()
    engine.run_to_completion()
    engine.add_request(0, 3)
    assert not engine.snapshot().finished
    assert engine.run_to_completion().finished


# --- US4 scenario 6 and the guarantees --------------------------------------------------------


def test_uneven_steps_with_snapshots_give_the_headless_files(tmp_path: Path) -> None:
    headless = _engine()
    headless.run_to_completion()
    stepped = _engine()
    rng = random.Random(6)
    while not stepped.snapshot().finished:
        stepped.advance(rng.uniform(0.001, 0.3))
        stepped.snapshot()
    stepped.run_to_completion()
    assert _files(stepped, tmp_path / "stepped") == _files(headless, tmp_path / "headless")


@pytest.mark.parametrize(
    ("config", "requests", "runtime"),
    [
        (EXAMPLE, REQUESTS, FCFS_RUNTIME),
        (FIXTURES / "one_person.config.json", FIXTURES / "full_persons.csv", CAPACITY_RUNTIME),
        (FIXTURES / "light_car.config.json", FIXTURES / "full_weight.csv", CAPACITY_RUNTIME),
    ],
)
def test_the_guarantees_hold_in_every_snapshot(config: Path, requests: Path, runtime: Path) -> None:
    engine = load_engine(config, requests, runtime)
    elevators = engine.config.building.elevators
    previous = engine.snapshot()
    while not previous.finished:
        engine.advance(0.05)
        snap = engine.snapshot()
        assert [car.elevator_id for car in snap.elevators] == [e.id for e in elevators]
        for car, before, elevator in zip(
            snap.elevators, previous.elevators, elevators, strict=True
        ):
            assert abs(car.floor - before.floor) <= 1
            # Not moving with doors not closed: a stopped car is at a floor (the engine stops
            # only at floors), and it stays where it was.
            if car.door is not DoorState.CLOSED:
                assert car.position == float(car.floor)
                if before.door is not DoorState.CLOSED:
                    assert car.position == before.position
            assert car.persons == len(car.riders) <= elevator.max_persons
            assert car.load_kg <= elevator.max_weight_kg + 1e-9
        previous = snap
    assert check_floor_steps(load_engine(config, requests, runtime)) == []


def test_the_same_inputs_give_the_same_snapshots_whatever_the_steps() -> None:
    coarse, fine = _engine(), _engine()
    for step in range(200):
        coarse.advance(0.125)
        fine.advance(0.0625)
        fine.advance(0.0625)
        if step == 40:
            assert coarse.add_request(0, 3) == fine.add_request(0, 3)
        assert coarse.snapshot() == fine.snapshot()
