"""T021: ``reset(config=None)`` (FR-029; research R13)."""

from __future__ import annotations

import dataclasses
from collections.abc import Sequence
from pathlib import Path

import pytest

from assignment_3.dispatch import FcfsDispatcher
from assignment_3.engine import (
    DispatcherAnswerError,
    EngineFailedError,
    RequestFileError,
    SimulationEngine,
)
from assignment_3.model import (
    ContractValidationError,
    ElevatorState,
    Request,
    Response,
    SimulationConfig,
    load_runtime_config,
    load_simulation_config,
)

FIXTURES = Path(__file__).parent / "fixtures"
RUNTIME = load_runtime_config(FIXTURES / "fcfs.runtime.json")
TWO_CARS = load_simulation_config(FIXTURES / "two_cars_subsets.config.json")
E1_ONLY = (Request("R1", 0.0, 1, 3), Request("R2", 2.0, 4, 0))  # E1 serves 0-5
NEEDS_E2 = (Request("R1", 0.0, 0, 8),)  # only E2 stops at 8


class _Recording(FcfsDispatcher):
    """FCFS that records every configuration and can answer badly while ``bad``."""

    def __init__(self) -> None:
        super().__init__()
        self.configs: list[SimulationConfig] = []
        self.bad = False

    def configure(self, config: SimulationConfig) -> None:
        """Record the configuration, then configure FCFS."""
        self.configs.append(config)
        super().configure(config)

    def assign(self, request: Request, states: Sequence[ElevatorState]) -> Response:
        """Answer with an unknown car while ``bad``, else as FCFS."""
        if self.bad:
            return Response(request.request_id, "NOPE")
        return super().assign(request, states)


def _with_elevators(config: SimulationConfig, *elevators: object) -> SimulationConfig:
    building = dataclasses.replace(config.building, elevators=tuple(elevators))
    return dataclasses.replace(config, building=building)


def _engine(*requests: Request, dispatcher: FcfsDispatcher | None = None) -> SimulationEngine:
    return SimulationEngine(TWO_CARS, list(requests), RUNTIME, dispatcher or FcfsDispatcher())


def _outputs(engine: SimulationEngine, folder: Path) -> tuple[bytes, bytes]:
    files = engine.write_outputs(folder)
    return files.output_csv.read_bytes(), files.failed_requests_csv.read_bytes()


# --- a fresh start ----------------------------------------------------------------------------


def test_reset_without_a_config_restarts_the_same_run(tmp_path: Path) -> None:
    engine = _engine(*E1_ONLY)
    engine.advance(5.0)
    engine.add_request(2, 0)
    engine.reset()
    snap = engine.snapshot()
    assert snap.time_s == 0.0
    assert snap.pending_requests == len(E1_ONLY)
    assert snap.floors == ()
    for car, elevator in zip(snap.elevators, TWO_CARS.building.elevators, strict=True):
        start = elevator.initial_floor
        assert (car.position, car.floor, car.riders) == (float(start), start, ())
    engine.run_to_completion()
    fresh = _engine(*E1_ONLY)
    fresh.run_to_completion()
    assert _outputs(engine, tmp_path / "reset") == _outputs(fresh, tmp_path / "fresh")
    assert engine.run_to_completion() == fresh.run_to_completion()


def test_the_manual_counter_restarts_at_m1() -> None:
    engine = _engine()
    assert engine.add_request(1, 3) == "M1"
    assert engine.add_request(2, 4) == "M2"
    engine.reset()
    assert engine.add_request(1, 3) == "M1"


# --- a new building ---------------------------------------------------------------------------


def test_reset_with_an_elevator_removed(tmp_path: Path) -> None:
    e1, _ = TWO_CARS.building.elevators
    smaller = _with_elevators(TWO_CARS, e1)
    engine = _engine(*E1_ONLY)
    engine.advance(3.0)
    engine.reset(smaller)
    assert engine.config is smaller
    assert [car.elevator_id for car in engine.snapshot().elevators] == ["E1"]
    assert engine.run_to_completion().delivered == len(E1_ONLY)
    fresh = SimulationEngine(smaller, list(E1_ONLY), RUNTIME, FcfsDispatcher())
    fresh.run_to_completion()
    assert _outputs(engine, tmp_path / "reset") == _outputs(fresh, tmp_path / "fresh")


def test_reset_with_another_seed_equals_a_fresh_run_with_that_seed(tmp_path: Path) -> None:
    reseeded = dataclasses.replace(TWO_CARS, seed=TWO_CARS.seed + 1)
    engine = _engine(*E1_ONLY)
    engine.run_to_completion()
    engine.reset(reseeded)
    engine.run_to_completion()
    fresh = SimulationEngine(reseeded, list(E1_ONLY), RUNTIME, FcfsDispatcher())
    fresh.run_to_completion()
    assert _outputs(engine, tmp_path / "reset") == _outputs(fresh, tmp_path / "fresh")


def test_reset_after_a_finished_run_gives_the_same_run_again(tmp_path: Path) -> None:
    engine = _engine(*E1_ONLY)
    first = engine.run_to_completion()
    first_files = _outputs(engine, tmp_path / "first")
    engine.reset()
    assert not engine.snapshot().finished
    assert engine.run_to_completion() == first
    assert _outputs(engine, tmp_path / "second") == first_files


def test_reset_with_an_elevator_added() -> None:
    e1, e2 = TWO_CARS.building.elevators
    bigger = _with_elevators(TWO_CARS, e1, e2, dataclasses.replace(e1, id="E3", initial_floor=5))
    engine = _engine(*NEEDS_E2)
    engine.reset(bigger)
    snap = engine.snapshot()
    assert [car.elevator_id for car in snap.elevators] == ["E1", "E2", "E3"]
    assert snap.elevators[2].floor == 5
    assert engine.run_to_completion().delivered == 1


def test_configure_is_called_again_with_the_new_config() -> None:
    dispatcher = _Recording()
    engine = _engine(*E1_ONLY, dispatcher=dispatcher)
    e1, _ = TWO_CARS.building.elevators
    smaller = _with_elevators(TWO_CARS, e1)
    engine.reset(smaller)
    engine.reset()
    assert dispatcher.configs == [TWO_CARS, smaller, smaller]


# --- refusals keep the state ------------------------------------------------------------------


def test_an_invalid_config_built_in_code_is_refused_and_nothing_changes() -> None:
    dispatcher = _Recording()
    engine = _engine(*E1_ONLY, dispatcher=dispatcher)
    engine.advance(3.0)
    before = engine.snapshot()
    e1, e2 = TWO_CARS.building.elevators
    duplicate = _with_elevators(TWO_CARS, e1, dataclasses.replace(e2, id="E1"))
    with pytest.raises(ContractValidationError):
        engine.reset(duplicate)
    assert engine.snapshot() == before
    assert engine.config is TWO_CARS
    assert dispatcher.configs == [TWO_CARS]
    engine.advance(1.0)  # still running
    assert engine.snapshot().time_s == 4.0


def test_a_building_that_no_longer_serves_a_request_is_refused() -> None:
    dispatcher = _Recording()
    engine = _engine(*NEEDS_E2, dispatcher=dispatcher)
    engine.advance(1.0)
    before = engine.snapshot()
    e1, _ = TWO_CARS.building.elevators
    with pytest.raises(RequestFileError) as raised:
        engine.reset(_with_elevators(TWO_CARS, e1))
    assert [problem.request_id for problem in raised.value.problems] == ["R1"]
    assert engine.snapshot() == before
    assert engine.config is TWO_CARS
    assert dispatcher.configs == [TWO_CARS]


def test_a_building_too_weak_for_a_passenger_is_refused() -> None:
    engine = _engine(*E1_ONLY)
    before = engine.snapshot()
    e1, e2 = TWO_CARS.building.elevators
    weak = _with_elevators(TWO_CARS, dataclasses.replace(e1, max_weight_kg=1.0), e2)
    with pytest.raises(RequestFileError) as raised:
        engine.reset(weak)
    assert all("exceeds every elevator" in p.message for p in raised.value.problems)
    assert engine.snapshot() == before


def test_a_failing_configure_keeps_the_run() -> None:
    class Picky(_Recording):
        def configure(self, config: SimulationConfig) -> None:
            if len(config.building.elevators) == 1:
                raise RuntimeError("picky")
            super().configure(config)

    engine = _engine(*E1_ONLY, dispatcher=Picky())
    engine.advance(3.0)
    before = engine.snapshot()
    e1, _ = TWO_CARS.building.elevators
    with pytest.raises(RuntimeError):
        engine.reset(_with_elevators(TWO_CARS, e1))
    assert engine.snapshot() == before
    assert engine.config is TWO_CARS


def test_a_refused_reset_keeps_a_failed_engine_failed() -> None:
    dispatcher = _Recording()
    dispatcher.bad = True
    engine = _engine(*E1_ONLY, dispatcher=dispatcher)
    with pytest.raises(DispatcherAnswerError):
        engine.advance(1.0)
    e1, e2 = TWO_CARS.building.elevators
    with pytest.raises(ContractValidationError):
        engine.reset(_with_elevators(TWO_CARS, e1, dataclasses.replace(e2, id="E1")))
    with pytest.raises(EngineFailedError):
        engine.advance(1.0)


# --- recovery ---------------------------------------------------------------------------------


def test_a_reset_after_an_invalid_answer_recovers(tmp_path: Path) -> None:
    dispatcher = _Recording()
    dispatcher.bad = True
    engine = _engine(*E1_ONLY, dispatcher=dispatcher)
    with pytest.raises(DispatcherAnswerError):
        engine.advance(1.0)
    with pytest.raises(EngineFailedError):
        engine.run_to_completion()
    dispatcher.bad = False
    engine.reset()
    summary = engine.run_to_completion()
    assert summary.finished and summary.delivered == len(E1_ONLY)
    fresh = _engine(*E1_ONLY)
    fresh.run_to_completion()
    assert _outputs(engine, tmp_path / "reset") == _outputs(fresh, tmp_path / "fresh")
