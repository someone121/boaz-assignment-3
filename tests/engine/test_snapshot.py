"""T019: ``SimulationEngine.snapshot()`` (FR-022, FR-027; research R10, R15).

Times come from ``golden/README.md``: in ``one_car.short_trip`` the car leaves floor 0 at 0 s,
reaches floor 1 at 2 s (accelerating at 1 floor/s² for 1 s, then braking), the doors are open
from 4 s (PICKUP) to 5 s, closed at 7 s, it reaches floor 2 at 9 s and opens there at 11 s
(DROPOFF), dwells until 12 s and closes at 14 s.
"""

from __future__ import annotations

import dataclasses
from pathlib import Path

import pytest
from invariants import check_floor_steps

from assignment_3.dispatch import FcfsDispatcher
from assignment_3.engine import (
    Direction,
    DispatcherAnswerError,
    DoorState,
    EngineFailedError,
    LiveMetrics,
    SimulationEngine,
    Snapshot,
    WaitingView,
)
from assignment_3.model import Request, Response, load_runtime_config, load_simulation_config

FIXTURES = Path(__file__).parent / "fixtures"
RUNTIME = load_runtime_config(FIXTURES / "fcfs.runtime.json")
ONE_CAR = load_simulation_config(FIXTURES / "one_car.config.json")
TWO_CARS = load_simulation_config(FIXTURES / "two_cars_subsets.config.json")


def _engine(config=ONE_CAR, *requests: Request, dispatcher=None) -> SimulationEngine:  # type: ignore[no-untyped-def]
    return SimulationEngine(config, list(requests), RUNTIME, dispatcher or FcfsDispatcher())


def _short_trip() -> SimulationEngine:
    return _engine(ONE_CAR, Request("R1", 0.0, 1, 2))


# --- shape ----------------------------------------------------------------------------------


def test_snapshot_at_time_zero_has_every_car_idle_at_its_initial_floor() -> None:
    snap = _engine(TWO_CARS).snapshot()
    assert isinstance(snap, Snapshot)
    assert snap.time_s == 0.0
    assert [car.elevator_id for car in snap.elevators] == [
        e.id for e in TWO_CARS.building.elevators
    ]
    for car, elevator in zip(snap.elevators, TWO_CARS.building.elevators, strict=True):
        assert car.position == float(elevator.initial_floor)
        assert car.floor == elevator.initial_floor
        assert (car.direction, car.door) == (Direction.NONE, DoorState.CLOSED)
        assert (car.riders, car.persons, car.load_kg, car.queue) == ((), 0, 0.0, ())
    assert snap.floors == ()
    assert snap.metrics == LiveMetrics(None, None, 0, 0, 0, 0)
    assert snap.pending_requests == 0
    assert snap.finished


def test_pending_requests_counts_file_requests_not_yet_called() -> None:
    engine = _engine(ONE_CAR, Request("R1", 0.0, 1, 2), Request("R2", 5.0, 3, 4))
    assert engine.snapshot().pending_requests == 2
    engine.advance(0.5)
    assert engine.snapshot().pending_requests == 1
    engine.advance(5.0)
    assert engine.snapshot().pending_requests == 0


def test_a_moving_car_has_a_fractional_position_and_the_last_floor_passed() -> None:
    engine = _short_trip()
    engine.advance(1.0)
    car = engine.snapshot().elevators[0]
    assert car.position == pytest.approx(0.5)  # 1/2 a t² after 1 s
    assert car.floor == 0
    assert (car.direction, car.door) == (Direction.UP, DoorState.CLOSED)
    assert car.queue == (1, 2)  # pick up at 1, then the passenger's destination


def test_door_states_follow_the_stop() -> None:
    engine = _short_trip()
    doors = []
    for t in (3.0, 4.5, 6.0, 8.0):
        engine.advance(t - engine.snapshot().time_s)
        doors.append(engine.snapshot().elevators[0].door)
    assert doors == [DoorState.OPENING, DoorState.OPEN, DoorState.CLOSING, DoorState.CLOSED]


def test_riders_persons_and_load_while_riding() -> None:
    engine = _short_trip()
    engine.advance(4.5)
    car = engine.snapshot().elevators[0]
    assert [r.request_id for r in car.riders] == ["R1"]
    rider = car.riders[0]
    assert (rider.original_request_id, rider.src, rider.dst) == ("R1", 1, 2)
    assert car.persons == 1
    assert car.load_kg == pytest.approx(rider.weight_kg)
    assert rider.weight_kg > 0


def test_riders_are_in_boarding_order() -> None:
    engine = _engine(ONE_CAR, Request("R2", 0.0, 1, 5), Request("R1", 0.5, 1, 6))
    engine.advance(4.5)
    car = engine.snapshot().elevators[0]
    assert [r.request_id for r in car.riders] == ["R2", "R1"]


def test_a_car_moving_down_shows_the_last_floor_passed_above_it() -> None:
    engine = _engine(TWO_CARS, Request("R1", 0.0, 6, 9))  # E2 waits at 9 and goes down to 6
    engine.advance(1.0)
    car = engine.snapshot().elevators[1]
    assert car.direction is Direction.DOWN
    assert car.position == pytest.approx(8.5)
    assert car.floor == 9


def test_the_queue_is_the_one_the_dispatcher_receives() -> None:
    seen: list[dict[str, tuple[int, ...]]] = []

    class _Watching(FcfsDispatcher):
        def assign(self, request, states):  # type: ignore[no-untyped-def]
            seen.append({state.elevator_id: state.queue for state in states})
            return super().assign(request, states)

    # The states sent for R2 at 1.0 are the cars just before R2: compare with a run without R2.
    _engine(
        TWO_CARS, Request("R1", 0.0, 1, 3), Request("R2", 1.0, 0, 4), dispatcher=_Watching()
    ).advance(1.0)
    without_r2 = _engine(TWO_CARS, Request("R1", 0.0, 1, 3))
    without_r2.advance(1.0)
    queues = {car.elevator_id: car.queue for car in without_r2.snapshot().elevators}
    assert queues == seen[1]
    assert queues["E1"]


# --- waiting passengers -----------------------------------------------------------------------


def test_waiting_passengers_are_per_floor_ascending_in_call_order() -> None:
    engine = _engine(
        ONE_CAR,
        Request("R1", 0.0, 3, 9),
        Request("R3", 0.0, 5, 0),
        Request("R2", 0.25, 3, 0),
    )
    engine.advance(0.5)
    snap = engine.snapshot()
    assert [entry.floor for entry in snap.floors] == [3, 5]
    assert [w.request_id for w in snap.waiting_at(3)] == ["R1", "R2"]
    assert snap.waiting_at(3)[1] == WaitingView("R2", "R2", 3, 0, "E1", 0.25, 0.25)
    assert snap.waiting_at(4) == ()


def test_a_floor_drops_out_once_nobody_waits_there() -> None:
    engine = _short_trip()
    engine.advance(1.0)
    assert [w.request_id for w in engine.snapshot().waiting_at(1)] == ["R1"]
    engine.advance(3.5)
    assert engine.snapshot().floors == ()


# --- live metrics -----------------------------------------------------------------------------


def test_live_metrics_follow_a_hand_worked_run() -> None:
    engine = _short_trip()
    engine.advance(1.0)
    assert engine.snapshot().metrics == LiveMetrics(None, None, 1, 0, 0, 0)
    engine.advance(3.5)  # 4.5: picked up at 4
    assert engine.snapshot().metrics == LiveMetrics(4.0, None, 0, 1, 0, 0)
    engine.advance(7.0)  # 11.5: delivered at 11
    assert engine.snapshot().metrics == LiveMetrics(4.0, 11.0, 0, 0, 1, 0)


def test_live_averages_are_over_picked_up_and_delivered_passengers() -> None:
    engine = _engine(ONE_CAR, Request("R1", 0.0, 0, 1), Request("R2", 0.0, 0, 9))
    engine.run_to_completion()
    metrics = engine.snapshot().metrics
    summary = engine.run_to_completion()
    assert metrics.delivered == 2
    assert metrics.avg_wait_s == pytest.approx(summary.wait.avg)
    assert metrics.avg_total_s == pytest.approx(summary.total.avg)


def test_a_re_request_shows_its_new_id_and_both_call_times() -> None:
    config = load_simulation_config(FIXTURES / "one_person.config.json")
    runtime = load_runtime_config(FIXTURES / "capacity.runtime.json")
    engine = SimulationEngine(
        config, [Request("R1", 0.0, 1, 5), Request("R2", 0.5, 1, 5)], runtime, FcfsDispatcher()
    )
    while not any(w.request_id == "R2-2" for w in engine.snapshot().waiting_at(1)):
        engine.advance(0.05)
    [retry] = [w for w in engine.snapshot().waiting_at(1) if w.request_id == "R2-2"]
    assert retry.original_request_id == "R2"
    assert retry.original_time_s == 0.5
    assert retry.call_time_s > retry.original_time_s


def test_failed_attempts_are_counted() -> None:
    config = load_simulation_config(FIXTURES / "one_person.config.json")
    runtime = load_runtime_config(FIXTURES / "capacity.runtime.json")
    engine = SimulationEngine(
        config, [Request("R1", 0.0, 0, 5), Request("R2", 0.0, 0, 5)], runtime, FcfsDispatcher()
    )
    engine.run_to_completion()
    assert engine.snapshot().metrics.failed_attempts == len(engine._events.failed) > 0


# --- finished ---------------------------------------------------------------------------------


def test_finished_only_when_everyone_is_delivered_and_cars_are_idle() -> None:
    engine = _short_trip()
    assert not engine.snapshot().finished
    engine.advance(12.5)  # delivered at 11, doors still closing until 14
    assert not engine.snapshot().finished
    engine.advance(2.0)
    assert engine.snapshot().finished


# --- immutability and no side effects ---------------------------------------------------------


def test_snapshots_are_frozen() -> None:
    snap = _short_trip().snapshot()
    with pytest.raises(dataclasses.FrozenInstanceError):
        snap.time_s = 3.0  # type: ignore[misc]
    with pytest.raises(dataclasses.FrozenInstanceError):
        snap.elevators[0].position = 3.0  # type: ignore[misc]


def test_earlier_snapshots_are_unchanged_by_later_advances() -> None:
    engine = _short_trip()
    engine.advance(1.0)
    waiting = engine.snapshot()
    waiting_text = repr(waiting)
    engine.advance(3.5)  # picked up at 4
    riding = engine.snapshot()
    riding_text = repr(riding)
    engine.advance(10.0)  # delivered at 11
    assert repr(waiting) == waiting_text
    assert repr(riding) == riding_text
    assert waiting.floors and not riding.floors
    assert riding.elevators[0].riders and not engine.snapshot().elevators[0].riders


def test_two_snapshots_in_a_row_are_equal() -> None:
    engine = _short_trip()
    engine.advance(1.0)
    assert engine.snapshot() == engine.snapshot()


def test_the_snapshot_is_reused_until_something_changes() -> None:
    engine = _short_trip()
    engine.advance(1.0)
    first = engine.snapshot()
    assert engine.snapshot() is first
    engine.advance(0.1)
    assert engine.snapshot() is not first


def test_snapshots_do_not_change_the_outputs(tmp_path: Path) -> None:
    requests = (Request("R1", 0.0, 0, 8), Request("R2", 0.0, 1, 3), Request("R3", 2.5, 6, 0))
    plain = _engine(TWO_CARS, *requests)
    plain.run_to_completion()
    watched = _engine(TWO_CARS, *requests)
    while not watched.snapshot().finished:
        watched.advance(0.07)
        watched.snapshot()
    watched.run_to_completion()
    a = plain.write_outputs(tmp_path / "plain")
    b = watched.write_outputs(tmp_path / "watched")
    assert a.output_csv.read_bytes() == b.output_csv.read_bytes()
    assert a.failed_requests_csv.read_bytes() == b.failed_requests_csv.read_bytes()


# --- failed engine ----------------------------------------------------------------------------


class _WrongCar:
    """Answers with an elevator that does not exist."""

    def configure(self, config: object) -> None:
        """Accept any configuration."""

    def assign(self, request: Request, states: object) -> Response:
        """Answer with an unknown elevator."""
        return Response(request.request_id, "NOPE")


def test_snapshot_works_on_a_failed_engine() -> None:
    engine = _engine(ONE_CAR, Request("R1", 1.0, 1, 2), dispatcher=_WrongCar())
    engine.advance(0.5)
    before = engine.snapshot()
    with pytest.raises(DispatcherAnswerError):
        engine.advance(1.0)
    with pytest.raises(EngineFailedError):
        engine.advance(1.0)
    snap = engine.snapshot()
    assert snap.time_s == 1.0
    assert snap.elevators == before.elevators
    assert snap.floors == ()
    assert snap.pending_requests == 1


# --- floor-jump check (constitution V) --------------------------------------------------------


def test_the_floor_jump_check_passes_on_a_real_run() -> None:
    engine = _engine(
        TWO_CARS, Request("R1", 0.0, 0, 8), Request("R2", 0.0, 1, 3), Request("R3", 2.5, 6, 0)
    )
    assert check_floor_steps(engine, step_s=0.05) == []
    assert engine.snapshot().finished
