"""T013: stops, boarding and the end of the run (FR-003–FR-007, FR-017; R4, R5, R14; SC-003).

Every run here is checked with the post-run invariant checker. Until the writers exist (T015),
the rows are written with a small local helper in the output.csv format of files.md.
"""

from __future__ import annotations

import csv
from pathlib import Path

import pytest
from invariants import check_run

from assignment_3.engine import SimulationEngine, load_engine
from assignment_3.engine.car import CarState
from assignment_3.engine.records import EventKind, PassengerStatus
from assignment_3.model import (
    Request,
    load_runtime_config,
    load_simulation_config,
)

FIXTURES = Path(__file__).parent / "fixtures"
GOLDEN = Path(__file__).parent / "golden"
FCFS_RUNTIME = FIXTURES / "fcfs.runtime.json"
RUNTIME = load_runtime_config(FCFS_RUNTIME)
ONE_CAR = load_simulation_config(FIXTURES / "one_car.config.json")
TWO_CARS = load_simulation_config(FIXTURES / "two_cars_subsets.config.json")
SQRT2, SQRT3 = 2.0**0.5, 3.0**0.5
OUTPUT_HEADER = "request_id,time_s,src,dst,elevator_id,event,floor"


def _engine(config, *requests: Request) -> SimulationEngine:  # type: ignore[no-untyped-def]
    from assignment_3.dispatch import FcfsDispatcher

    return SimulationEngine(config, list(requests), RUNTIME, FcfsDispatcher())


def _write_rows(engine: SimulationEngine, folder: Path) -> tuple[Path, Path]:
    output, failed = folder / "output.csv", folder / "failed_requests.csv"
    lines = [OUTPUT_HEADER] + [
        f"{r.request_id},{r.time_s:.2f},{r.src},{r.dst},{r.elevator_id},{r.event},{r.floor}"
        for r in engine._events.rows()
    ]
    output.write_text("\n".join(lines) + "\n", encoding="utf-8")
    failed.write_text(
        "request_id,time_s,src,dst,elevator_id,fail_time_s,reason,new_request_id\n",
        encoding="utf-8",
    )
    return output, failed


def _check(engine: SimulationEngine, folder: Path) -> None:
    output, failed = _write_rows(engine, folder)
    requests = list(engine._requests)
    assert check_run(engine.config, engine._runtime, requests, output, failed) == []


def _times(engine: SimulationEngine, request_id: str) -> dict[EventKind, float]:
    return {record.event: record.time_s for record in engine._events.events_of(request_id)}


# --- golden scenarios (SC-003) ---------------------------------------------------------------


@pytest.mark.parametrize(
    ("config", "requests"),
    [
        ("one_car", "short_trip"),
        ("one_car", "long_trip"),
        ("one_car", "own_floor"),
        ("one_car", "empty"),
        ("two_cars_subsets", "two_cars"),
        ("zero_doors", "short_trip"),
    ],
)
def test_golden_outputs_match(config: str, requests: str, tmp_path: Path) -> None:
    engine = load_engine(
        FIXTURES / f"{config}.config.json", FIXTURES / f"{requests}.csv", FCFS_RUNTIME
    )
    assert engine.run_to_completion() is None
    output, _ = _write_rows(engine, tmp_path)
    with (GOLDEN / f"{config}.{requests}.output.csv").open(encoding="utf-8", newline="") as f:
        expected = list(csv.DictReader(f))
    with output.open(encoding="utf-8", newline="") as f:
        actual = list(csv.DictReader(f))
    assert [{k: v for k, v in row.items() if k != "time_s"} for row in actual] == [
        {k: v for k, v in row.items() if k != "time_s"} for row in expected
    ]
    for got, want in zip(actual, expected, strict=True):
        assert abs(float(got["time_s"]) - float(want["time_s"])) <= 0.01, (got, want)
    _check(engine, tmp_path)


# --- US1 scenarios --------------------------------------------------------------------------


def test_scenario_1_pickup_after_doors_open_and_dropoff_at_doors_open(tmp_path: Path) -> None:
    engine = _engine(ONE_CAR, Request("R1", 3.10, 0, 7))
    engine.run_to_completion()
    times = _times(engine, "R1")
    assert times[EventKind.ASSIGN] == 3.10
    assert times[EventKind.PICKUP] == pytest.approx(3.10 + 2.0)
    # dwell 1 s, close 2 s, 7 floors from rest = 7/2 + 2 = 5.5 s, open 2 s
    assert times[EventKind.DROPOFF] == pytest.approx(5.10 + 1.0 + 2.0 + 5.5 + 2.0)
    _check(engine, tmp_path)


def test_scenario_2_a_short_trip_has_no_cruise(tmp_path: Path) -> None:
    engine = _engine(ONE_CAR, Request("R1", 0.0, 1, 2))
    engine.advance(8.0)  # the 1 -> 2 trip runs from 7.0 to 9.0
    (car,) = engine._cars
    assert car.state is CarState.MOVING
    assert car.position(8.0) == pytest.approx(1.5)  # midpoint at half time
    assert car.velocity(8.0) == pytest.approx(1.0)  # peak speed 1 < vmax 2: no cruise
    engine.run_to_completion()
    assert _times(engine, "R1")[EventKind.DROPOFF] == pytest.approx(11.0)
    _check(engine, tmp_path)


def test_scenario_3_only_elevators_that_serve_both_floors(tmp_path: Path) -> None:
    requests = [Request("R1", 0.0, 0, 8), Request("R2", 0.0, 1, 3), Request("R3", 1.0, 0, 4)]
    engine = _engine(TWO_CARS, *requests)
    engine.run_to_completion()
    building = engine.config.building
    for record in engine._events.rows():
        assert building.elevator(record.elevator_id).serves(record.src, record.dst)
    _check(engine, tmp_path)


def test_scenario_5_a_car_passes_floors_without_stopping(tmp_path: Path) -> None:
    engine = _engine(ONE_CAR, Request("R1", 0.0, 3, 9))
    (car,) = engine._cars
    floors, t = [], 0.0
    while t < 15.4:
        engine.advance(0.01)
        t = engine._time_s
        floors.append(car.last_floor(t))
        if 8.47 < t < 13.46:  # the 3 -> 9 trip
            assert car.state is CarState.MOVING and car.velocity(t) > 0
    assert all(abs(b - a) <= 1 for a, b in zip(floors, floors[1:], strict=False))
    assert sorted(set(floors)) == list(range(0, 10))
    engine.run_to_completion()
    _check(engine, tmp_path)


# --- edge cases -----------------------------------------------------------------------------


def test_a_passenger_joins_open_doors_without_reopening(tmp_path: Path) -> None:
    # R1 boards at 2.0 (doors open 0..2), dwell to 3.0; R2 calls at 2.5 going the same way.
    engine = _engine(ONE_CAR, Request("R1", 0.0, 0, 5), Request("R2", 2.5, 0, 3))
    engine.advance(2.5)
    (car,) = engine._cars
    assert _times(engine, "R2")[EventKind.PICKUP] == 2.5
    assert car.state is CarState.DOORS_OPEN
    assert car.phase_end_s == pytest.approx(4.0)  # dwell 3.0 + R2's 1 s
    engine.run_to_completion()
    _check(engine, tmp_path)


def test_a_passenger_calling_while_the_doors_close_is_served_by_reopening(
    tmp_path: Path,
) -> None:
    # Doors close from 3.0 to 5.0; R2 calls at 3.5 at the same floor.
    engine = _engine(ONE_CAR, Request("R1", 0.0, 0, 5), Request("R2", 3.5, 0, 3))
    engine.run_to_completion()
    assert _times(engine, "R2")[EventKind.PICKUP] == pytest.approx(7.0)  # reopens 5.0 -> 7.0
    _check(engine, tmp_path)


def test_a_passenger_going_the_other_way_is_not_picked_up_on_this_pass(tmp_path: Path) -> None:
    engine = _engine(ONE_CAR, Request("R1", 0.0, 0, 5), Request("R2", 1.0, 3, 1))
    engine.run_to_completion()
    r1, r2 = _times(engine, "R1"), _times(engine, "R2")
    # R1: board 2.0, dwell 3.0, close 5.0, 0 -> 5 in 4.5 s, DROPOFF 11.5 (the car passed 3).
    assert r1[EventKind.DROPOFF] == pytest.approx(11.5)
    # Then down: dwell 12.5, close 14.5, 5 -> 3 in 2*sqrt(2) s, doors open.
    assert r2[EventKind.PICKUP] == pytest.approx(16.5 + 2 * SQRT2)
    _check(engine, tmp_path)


def test_open_doors_leaving_the_other_way_do_not_take_the_passenger(tmp_path: Path) -> None:
    # The car is at 3 with doors open from 5.46 to 6.46, leaving up for R1; R2 at 6.0 goes down.
    engine = _engine(ONE_CAR, Request("R1", 0.0, 3, 5), Request("R2", 6.0, 3, 1))
    engine.run_to_completion()
    r1, r2 = _times(engine, "R1"), _times(engine, "R2")
    pickup_r1 = 2 * SQRT3 + 2.0  # 0 -> 3, doors open
    assert r1[EventKind.PICKUP] == pytest.approx(pickup_r1)
    dropoff_r1 = pickup_r1 + 1.0 + 2.0 + 2 * SQRT2 + 2.0  # dwell, close, 3 -> 5, open
    assert r1[EventKind.DROPOFF] == pytest.approx(dropoff_r1)
    assert r2[EventKind.PICKUP] == pytest.approx(dropoff_r1 + 1.0 + 2.0 + 2 * SQRT2 + 2.0)
    _check(engine, tmp_path)


def test_alighting_comes_before_boarding_and_boarding_is_in_call_order(tmp_path: Path) -> None:
    requests = [
        Request("R1", 0.0, 0, 2),
        Request("R2", 0.5, 2, 6),
        Request("R3", 0.5, 2, 5),
    ]
    engine = _engine(ONE_CAR, *requests)
    engine.run_to_completion()
    r1, r2, r3 = (_times(engine, rid) for rid in ("R1", "R2", "R3"))
    assert r1[EventKind.DROPOFF] == r2[EventKind.PICKUP] == r3[EventKind.PICKUP]
    stop = [
        (record.request_id, record.event)
        for record in engine._events.rows()
        if record.time_s == r1[EventKind.DROPOFF]
    ]
    assert stop == [("R1", EventKind.DROPOFF), ("R2", EventKind.PICKUP), ("R3", EventKind.PICKUP)]
    _check(engine, tmp_path)


def test_boarding_order_follows_the_call_order(tmp_path: Path) -> None:
    engine = _engine(ONE_CAR, Request("R10", 0.0, 2, 5), Request("R2", 0.0, 2, 6))
    engine.advance(6.0)
    (car,) = engine._cars
    assert [rider.request_id for rider in car.riders] == ["R10", "R2"]  # same time: id as text
    engine.run_to_completion()
    _check(engine, tmp_path)


def test_the_dwell_is_the_sum_of_boarding_and_alighting_times() -> None:
    requests = [Request("R1", 0.0, 0, 2), Request("R2", 0.5, 2, 6), Request("R3", 0.5, 2, 5)]
    engine = _engine(ONE_CAR, *requests)
    t_open = 2.0 + 1.0 + 2.0 + 2.0 * 2.0**0.5 + 2.0  # R1 boards, then 0 -> 2
    engine.advance(t_open + 0.01)
    (car,) = engine._cars
    assert car.state is CarState.DOORS_OPEN
    assert car.phase_end_s == pytest.approx(t_open + 3.0, abs=1e-5)  # 1 out + 2 in


def test_no_requests_ends_at_time_zero() -> None:
    engine = _engine(ONE_CAR)
    assert engine._is_finished() and engine._end_time_s == 0.0
    engine.run_to_completion()
    assert engine._time_s == 0.0
    assert engine._events.rows() == ()


def test_the_run_continues_after_the_last_call(tmp_path: Path) -> None:
    engine = _engine(ONE_CAR, Request("R1", 0.0, 1, 2))
    engine.run_to_completion()
    assert engine._end_time_s == pytest.approx(14.0)  # DROPOFF 11, dwell 1, close 2
    assert engine._time_s == engine._end_time_s
    assert engine._passengers["R1"].status is PassengerStatus.DELIVERED
    _check(engine, tmp_path)


def test_finished_only_when_every_car_is_idle_with_doors_closed() -> None:
    engine = _engine(ONE_CAR, Request("R1", 0.0, 1, 2))
    engine.advance(11.5)  # delivered at 11.0, doors still open
    assert engine._passengers["R1"].status is PassengerStatus.DELIVERED
    assert not engine._is_finished() and engine._end_time_s is None
    engine.advance(2.0)  # doors closing until 14.0
    assert not engine._is_finished()
    engine.advance(1.0)
    assert engine._is_finished() and engine._end_time_s == pytest.approx(14.0)


def test_advancing_a_finished_run_only_moves_time() -> None:
    engine = _engine(ONE_CAR, Request("R1", 0.0, 1, 2))
    engine.run_to_completion()
    rows = engine._events.rows()
    engine.advance(100.0)
    assert engine._time_s == pytest.approx(114.0)
    assert engine._end_time_s == pytest.approx(14.0)
    assert engine._events.rows() == rows


def test_run_to_completion_on_a_finished_run_does_nothing() -> None:
    engine = _engine(ONE_CAR, Request("R1", 0.0, 1, 2))
    engine.run_to_completion()
    engine.advance(1.0)
    engine.run_to_completion()
    assert engine._time_s == pytest.approx(15.0)


def test_an_idle_car_stays_where_it_is(tmp_path: Path) -> None:
    engine = _engine(TWO_CARS, Request("R1", 0.0, 1, 3))  # served by E1 only
    engine.run_to_completion()
    e1, e2 = engine._cars
    assert e2.state is CarState.IDLE and e2.position(engine._time_s) == 9.0
    assert e1.state is CarState.IDLE and e1.position(engine._time_s) == 3.0  # no homing
    _check(engine, tmp_path)


def test_zero_door_times_keep_the_documented_order(tmp_path: Path) -> None:
    config = load_simulation_config(FIXTURES / "zero_doors.config.json")
    engine = _engine(config, Request("R1", 0.0, 0, 2), Request("R2", 0.0, 2, 4))
    engine.run_to_completion()
    r1, r2 = _times(engine, "R1"), _times(engine, "R2")
    assert r1[EventKind.PICKUP] == 0.0  # doors open instantly at the car's floor
    assert r1[EventKind.DROPOFF] == r2[EventKind.PICKUP]
    _check(engine, tmp_path)


def test_a_failed_engine_refuses_run_to_completion() -> None:
    from assignment_3.engine import DispatcherAnswerError, EngineFailedError
    from assignment_3.model import ElevatorState, Response, SimulationConfig

    class Bad:
        def configure(self, config: SimulationConfig) -> None:
            pass

        def assign(self, request: Request, elevator_states: tuple[ElevatorState, ...]) -> Response:
            return Response(request.request_id, "E9")

    engine = SimulationEngine(ONE_CAR, [Request("R1", 0.0, 1, 2)], RUNTIME, Bad())
    with pytest.raises(DispatcherAnswerError):
        engine.run_to_completion()
    with pytest.raises(EngineFailedError):
        engine.run_to_completion()


def test_the_end_time_is_kept_while_the_run_stays_finished() -> None:
    engine = _engine(ONE_CAR)
    engine._update_finished(5.0)
    assert engine._end_time_s == 0.0


def test_a_run_that_cannot_finish_is_reported(monkeypatch: pytest.MonkeyPatch) -> None:
    engine = _engine(ONE_CAR)
    monkeypatch.setattr(engine, "_is_finished", lambda: False)
    with pytest.raises(RuntimeError, match="nothing is pending"):
        engine.run_to_completion()


def test_cars_only_hold_engine_passengers() -> None:
    with pytest.raises(TypeError, match="unexpected passenger"):
        SimulationEngine._run_of(object())


def test_a_passenger_joins_a_car_with_no_departure_direction(tmp_path: Path) -> None:
    # R1 is delivered at 9.0 (floor 1); the doors stay open until 10.0 with nobody else.
    engine = _engine(ONE_CAR, Request("R1", 0.0, 0, 1), Request("R2", 9.5, 1, 0))
    engine.advance(9.5)
    (car,) = engine._cars
    assert _times(engine, "R2")[EventKind.PICKUP] == 9.5
    assert car.direction.value == "down"
    assert car.phase_end_s == pytest.approx(11.0)
    engine.run_to_completion()
    _check(engine, tmp_path)


def test_a_call_exactly_at_the_end_of_the_dwell_reopens_the_doors(tmp_path: Path) -> None:
    engine = _engine(ONE_CAR, Request("R1", 0.0, 0, 1), Request("R2", 10.0, 1, 0))
    engine.run_to_completion()
    # The doors start closing at 10.0 (phase ends come first), close at 12.0, reopen at 14.0.
    assert _times(engine, "R2")[EventKind.PICKUP] == pytest.approx(14.0)
    _check(engine, tmp_path)


def test_a_waiter_going_the_other_way_boards_where_the_car_turns(tmp_path: Path) -> None:
    engine = _engine(ONE_CAR, Request("R1", 0.0, 0, 3), Request("R2", 0.5, 3, 1))
    engine.run_to_completion()
    r1, r2 = _times(engine, "R1"), _times(engine, "R2")
    assert r1[EventKind.DROPOFF] == r2[EventKind.PICKUP] == pytest.approx(7.0 + 2 * SQRT3)
    _check(engine, tmp_path)
