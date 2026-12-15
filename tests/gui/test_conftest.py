"""Tests of the shared GUI test helpers in ``conftest.py`` (tasks T002)."""

from __future__ import annotations

import math
from pathlib import Path
from typing import TYPE_CHECKING

import pytest
from tests.gui.conftest import FakeEngine, car_view, rider, snapshot, waiting

from assignment_3.engine import (
    Direction,
    DoorState,
    EngineApi,
    EngineFailedError,
    RequestRejectedError,
    Snapshot,
)
from assignment_3.model import SimulationConfig, load_simulation_config

if TYPE_CHECKING:
    import tkinter

CONFIG_PATH = Path(__file__).resolve().parents[2] / "contracts" / "example.config.json"


@pytest.fixture(scope="module")
def config() -> SimulationConfig:
    """The example building."""
    return load_simulation_config(CONFIG_PATH)


def test_fake_engine_satisfies_engine_api(config: SimulationConfig) -> None:
    assert isinstance(FakeEngine(config), EngineApi)
    assert FakeEngine(config).config is config


def test_scripted_snapshots_come_back_in_order_and_last_repeats(config: SimulationConfig) -> None:
    first, second = snapshot(time_s=1.0), snapshot(time_s=2.0)
    engine = FakeEngine(config, [first, second])
    assert [engine.snapshot() for _ in range(4)] == [first, second, second, second]


def test_unscripted_fake_returns_an_idle_snapshot(config: SimulationConfig) -> None:
    snap = FakeEngine(config).snapshot()
    assert len(snap.elevators) == len(config.building.elevators)
    assert not snap.finished


def test_calls_are_recorded(config: SimulationConfig, tmp_path: Path) -> None:
    engine = FakeEngine(config)
    engine.advance(0.5)
    engine.advance(1.5)
    engine.add_request(0, 3)
    engine.reset()
    engine.reset(config)
    engine.write_outputs(tmp_path)
    assert engine.advance_steps == [0.5, 1.5]
    assert engine.added_requests == [(0, 3)]
    assert engine.reset_configs == [None, config]
    assert engine.written_folders == [tmp_path]


def test_add_request_returns_successive_manual_ids(config: SimulationConfig) -> None:
    engine = FakeEngine(config)
    assert [engine.add_request(0, 1), engine.add_request(1, 0)] == ["M1", "M2"]


def test_scheduled_error_is_raised_once_and_recorded(config: SimulationConfig) -> None:
    engine = FakeEngine(config)
    error = RequestRejectedError(0, 9, ["floor 9 does not exist"])
    engine.fail_next("add_request", error)
    with pytest.raises(RequestRejectedError) as caught:
        engine.add_request(0, 9)
    assert caught.value is error
    assert engine.add_request(0, 1) == "M1"
    assert engine.added_requests == [(0, 9), (0, 1)]


def test_scheduled_error_only_hits_the_named_method(config: SimulationConfig) -> None:
    engine = FakeEngine(config)
    engine.fail_next("advance", EngineFailedError())
    engine.add_request(0, 1)
    with pytest.raises(EngineFailedError):
        engine.advance(1.0)
    engine.advance(1.0)
    assert engine.advance_steps == [1.0, 1.0]


def test_fail_next_rejects_unknown_method(config: SimulationConfig) -> None:
    with pytest.raises(ValueError, match="nope"):
        FakeEngine(config).fail_next("nope", RuntimeError())


def test_builders_have_sensible_defaults() -> None:
    car = car_view()
    assert (car.direction, car.door) == (Direction.NONE, DoorState.CLOSED)
    assert car.position == float(car.floor)
    assert (car.persons, car.load_kg, car.riders, car.queue) == (0, 0.0, (), ())
    wait = waiting()
    assert wait.src != wait.dst
    snap = snapshot()
    assert snap.time_s == 0.0
    assert len(snap.elevators) == 1
    assert snap.floors == ()
    assert not snap.finished


def test_builders_take_keyword_overrides() -> None:
    car = car_view("B", position=2.5, floor=2, queue=[4, 1], direction=Direction.UP)
    assert (car.elevator_id, car.position, car.queue) == ("B", 2.5, (4, 1))
    snap = snapshot(
        time_s=7.0,
        elevators=[car],
        waiting_by_floor={3: [waiting(src=3, dst=0)]},
        finished=True,
    )
    assert snap.time_s == 7.0 and snap.finished
    assert [f.floor for f in snap.floors] == [3]
    assert snap.waiting_at(3)[0].dst == 0
    assert snap.metrics.waiting == 1


@pytest.mark.parametrize("bad", [0.0, -1.0, math.nan, math.inf])
def test_advance_rejects_bad_steps_without_moving_the_clock(
    config: SimulationConfig, bad: float
) -> None:
    engine = FakeEngine(config)
    with pytest.raises(ValueError):
        engine.advance(bad)
    assert engine.snapshot().time_s == 0.0
    assert engine.advance_steps == [bad]


def test_failed_engine_stays_failed_until_reset(config: SimulationConfig, tmp_path: Path) -> None:
    engine = FakeEngine(config)
    engine.fail_engine()
    for call in (lambda: engine.advance(1.0), lambda: engine.add_request(0, 1)):
        with pytest.raises(EngineFailedError):
            call()
    with pytest.raises(EngineFailedError):
        engine.run_to_completion()
    engine.snapshot()
    engine.write_outputs(tmp_path)
    engine.reset()
    engine.advance(1.0)
    assert engine.add_request(0, 1) == "M1"


def test_reset_restarts_clock_script_and_manual_ids(config: SimulationConfig) -> None:
    first, second = snapshot(time_s=1.0), snapshot(time_s=2.0)
    engine = FakeEngine(config, [first, second])
    engine.snapshot()
    engine.snapshot()
    engine.add_request(0, 1)
    engine.reset()
    assert engine.snapshot() is first
    assert engine.add_request(0, 1) == "M1"


def test_reset_adopts_a_new_config_unless_it_fails(config: SimulationConfig) -> None:
    other = load_simulation_config(CONFIG_PATH)
    engine = FakeEngine(config)
    engine.fail_next("reset", ValueError("bad building"))
    with pytest.raises(ValueError):
        engine.reset(other)
    assert engine.config is config
    engine.reset(other)
    assert engine.config is other


def test_run_to_completion_and_write_outputs_defaults(
    config: SimulationConfig, tmp_path: Path
) -> None:
    engine = FakeEngine(config)
    with pytest.raises(NotImplementedError):
        engine.run_to_completion()
    assert engine.write_outputs(tmp_path).output_csv == tmp_path / "output.csv"


def test_rider_builder_feeds_car_load() -> None:
    car = car_view(riders=[rider("R1", weight_kg=70.0), rider("R2", weight_kg=80.0)])
    assert (car.persons, car.load_kg) == (2, 150.0)
    assert car.riders[0].original_request_id == "R1"


def test_recorded_run_ends_with_finished_true(
    recorded_run: tuple[SimulationConfig, tuple[Snapshot, ...]],
) -> None:
    run_config, snaps = recorded_run
    assert snaps[-1].finished
    assert len(snaps) > 1
    assert any(s.floors or any(c.riders for c in s.elevators) for s in snaps)
    assert len(snaps[0].elevators) == len(run_config.building.elevators)
    times = [s.time_s for s in snaps]
    assert times == sorted(times)


@pytest.mark.gui
def test_tk_root_is_usable(tk_root: tkinter.Toplevel) -> None:
    assert tk_root.winfo_exists()
    assert tk_root.state() == "withdrawn"
