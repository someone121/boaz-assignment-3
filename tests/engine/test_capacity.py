"""T018: capacity limits and re-requests (FR-012–FR-015; research R6; US2).

Every passenger weighs exactly 75 kg (capacity.runtime.json, std 0) and boards in 1 s, so the times
below are worked out by hand: doors 2 s each way, d floors from rest take d/2 + 2 s (d >= 4).
"""

from __future__ import annotations

import dataclasses
import random
from pathlib import Path

import pytest
from invariants import check_floor_steps, check_run

from assignment_3.dispatch import FcfsDispatcher
from assignment_3.engine import SimulationEngine, load_engine
from assignment_3.engine.records import EventKind, PassengerStatus
from assignment_3.model import (
    BoardingTimeParams,
    Request,
    SimulationRandom,
    boarding_time,
    load_runtime_config,
    load_simulation_config,
    passenger_weight,
)

FIXTURES = Path(__file__).parent / "fixtures"
RUNTIME_PATH = FIXTURES / "capacity.runtime.json"
RUNTIME = load_runtime_config(RUNTIME_PATH)
FAILED_HEADER = "request_id,time_s,src,dst,elevator_id,fail_time_s,reason,new_request_id"


def _run(config: str, requests: str, folder: Path) -> tuple[SimulationEngine, list[str], list[str]]:
    engine = load_engine(
        FIXTURES / f"{config}.config.json", FIXTURES / f"{requests}.csv", RUNTIME_PATH
    )
    stepped = load_engine(
        FIXTURES / f"{config}.config.json", FIXTURES / f"{requests}.csv", RUNTIME_PATH
    )
    assert check_floor_steps(stepped) == []  # the same run in small steps (T019)
    summary = engine.run_to_completion()
    assert summary.finished
    files = engine.write_outputs(folder)
    problems = check_run(
        engine.config,
        RUNTIME,
        list(engine._requests),
        files.output_csv,
        files.failed_requests_csv,
    )
    assert problems == []
    output = files.output_csv.read_text(encoding="utf-8").splitlines()[1:]
    failed = files.failed_requests_csv.read_text(encoding="utf-8").splitlines()
    assert failed[0] == FAILED_HEADER
    return engine, output, failed[1:]


# --- US2 scenarios --------------------------------------------------------------------------


def test_scenario_1_a_full_car_leaves_the_passenger_who_re_requests(tmp_path: Path) -> None:
    engine, output, failed = _run("one_person", "full_persons", tmp_path)
    assert failed == ["R2,0.00,0,5,E1,2.00,FULL_PERSONS,R2-2"]
    assert output == [
        "R1,0.00,0,5,E1,ASSIGN,0",
        "R1,2.00,0,5,E1,PICKUP,0",
        "R1,11.50,0,5,E1,DROPOFF,5",
        "R2-2,2.00,0,5,E1,ASSIGN,0",
        "R2-2,21.00,0,5,E1,PICKUP,0",
        "R2-2,30.50,0,5,E1,DROPOFF,5",
    ]
    assert not any(row.startswith("R2,") for row in output)


def test_scenario_2_a_weight_limit_gives_full_weight_and_partial_boarding(tmp_path: Path) -> None:
    # 160 kg: R1 and R2 (150 kg) board, R3 would make 225 kg.
    engine, output, failed = _run("light_car", "full_weight", tmp_path)
    assert failed == ["R3,0.00,0,5,E1,2.00,FULL_WEIGHT,R3-2"]
    assert output == [
        "R1,0.00,0,5,E1,ASSIGN,0",
        "R1,2.00,0,5,E1,PICKUP,0",
        "R1,12.50,0,5,E1,DROPOFF,5",
        "R2,0.00,0,5,E1,ASSIGN,0",
        "R2,2.00,0,5,E1,PICKUP,0",
        "R2,12.50,0,5,E1,DROPOFF,5",
        "R3-2,2.00,0,5,E1,ASSIGN,0",
        "R3-2,23.00,0,5,E1,PICKUP,0",
        "R3-2,32.50,0,5,E1,DROPOFF,5",
    ]


def test_scenario_3_a_double_failure_and_metrics_from_the_original_call(
    tmp_path: Path,
) -> None:
    engine, output, failed = _run("one_person", "double_failure", tmp_path)
    assert [row.split(",")[0] for row in failed] == ["R17", "R17-2"]
    assert [row.split(",")[-1] for row in failed] == ["R17-2", "R17-3"]
    assert all(row.split(",")[6] == "FULL_PERSONS" for row in failed)
    assert failed[1].split(",")[1] == failed[0].split(",")[5]  # R17-2's call = R17's fail time
    assert [row.split(",")[0] for row in output if row.startswith("R17")] == ["R17-3"] * 3
    run = engine._passengers["R17"]
    assert run.passenger.attempt == 3 and run.status is PassengerStatus.DELIVERED
    summary = engine.run_to_completion()
    assert summary.failed_attempts == 2
    waits = {
        rid: engine._passengers[rid].pickup_s - engine._passengers[rid].original_time_s  # type: ignore[operator]
        for rid in ("R1", "R17", "R4")
    }
    assert waits["R17"] == engine._passengers["R17"].pickup_s  # measured from R17's 0.00
    assert summary.wait.max == max(waits.values())


def test_scenario_5_a_re_request_keeps_its_weight_and_boarding_time() -> None:
    config = load_simulation_config(FIXTURES / "one_person.config.json")
    (elevator,) = config.building.elevators
    params = BoardingTimeParams(mean=1.0, std=0.5, min=0.2)
    config = dataclasses.replace(
        config,
        building=dataclasses.replace(
            config.building,
            elevators=(dataclasses.replace(elevator, boarding_time_s=params),),
        ),
    )
    runtime = dataclasses.replace(
        RUNTIME,
        passenger_weight_kg=dataclasses.replace(RUNTIME.passenger_weight_kg, std=5.0, max=90.0),
    )
    requests = [Request("R1", 0.0, 0, 5), Request("R2", 0.0, 0, 5)]
    engine = SimulationEngine(config, requests, runtime, FcfsDispatcher())
    rng = SimulationRandom(config.seed)
    engine.run_to_completion()
    run = engine._passengers["R2"]
    assert run.request_id == "R2-2"
    assert run.weight_kg == passenger_weight(rng, "R2", runtime.passenger_weight_kg)
    assert engine._boarding_time(engine._cars[0], run) == boarding_time(rng, "R2", params)
    assert boarding_time(rng, "R2", params) != boarding_time(rng, "R2-2", params)


# --- rules ----------------------------------------------------------------------------------


def test_the_fit_check_uses_the_load_after_alighting(tmp_path: Path) -> None:
    # One-person car: R1 leaves at 2 and R2 boards there in the same door opening.
    engine, output, failed = _run("one_person", "alight_then_board", tmp_path)
    assert failed == []
    r1_dropoff = next(row for row in output if row.startswith("R1,") and "DROPOFF" in row)
    r2_pickup = next(row for row in output if row.startswith("R2,") and "PICKUP" in row)
    assert r1_dropoff.split(",")[1] == r2_pickup.split(",")[1]


def test_a_joiner_who_does_not_fit_fails_at_the_call_time(tmp_path: Path) -> None:
    engine, output, failed = _run("one_person", "joiner_full", tmp_path)
    assert failed == ["R2,2.50,0,5,E1,2.50,FULL_PERSONS,R2-2"]
    assert "R2-2,2.50,0,5,E1,ASSIGN,0" in output
    assert "R2-2,21.00,0,5,E1,PICKUP,0" in output  # served after R1, like scenario 1


def test_a_re_request_back_to_the_same_full_car_does_not_loop(tmp_path: Path) -> None:
    engine = load_engine(
        FIXTURES / "one_person.config.json", FIXTURES / "full_persons.csv", RUNTIME_PATH
    )
    engine.advance(2.0)  # R2 fails at 2.0 and R2-2 is assigned back to E1 at 2.0
    (car,) = engine._cars
    assert [p.request_id for p in car.assigned_waiting] == ["R2-2"]
    assert car.route(2.0) == (5,)  # the car leaves for R1 first; it does not reopen for R2-2
    assert len(engine._events.failed) == 1
    engine.advance(10.0)
    assert len(engine._events.failed) == 1  # not failed again while the car was away


def test_the_failed_attempt_records_the_attempt_and_the_full_car() -> None:
    engine = load_engine(
        FIXTURES / "one_person.config.json", FIXTURES / "full_persons.csv", RUNTIME_PATH
    )
    engine.run_to_completion()
    (attempt,) = engine._events.failed
    assert (attempt.request_id, attempt.time_s, attempt.elevator_id) == ("R2", 0.0, "E1")
    assert (attempt.fail_time_s, attempt.reason.value, attempt.new_request_id) == (
        2.0,
        "FULL_PERSONS",
        "R2-2",
    )
    assert engine._events.events_of("R2") == ()
    assert [e.event for e in engine._events.events_of("R2-2")] == [
        EventKind.ASSIGN,
        EventKind.PICKUP,
        EventKind.DROPOFF,
    ]


# --- scenario 4: never over capacity, whatever the traffic ----------------------------------


@pytest.mark.parametrize("seed", range(40))
def test_random_runs_never_exceed_either_limit(seed: int, tmp_path: Path) -> None:
    rng = random.Random(seed)
    config = load_simulation_config(
        FIXTURES / rng.choice(["one_person.config.json", "light_car.config.json"])
    )
    runtime = dataclasses.replace(
        RUNTIME,
        passenger_weight_kg=dataclasses.replace(RUNTIME.passenger_weight_kg, std=20.0, max=100.0),
    )
    requests, t = [], 0.0
    for i in range(rng.randint(2, 10)):
        t = round(t + rng.choice([0.0, 0.0, 0.5, 2.0, 5.0]), 2)
        src, dst = rng.sample(range(10), 2)
        requests.append(Request(f"R{i + 1:02d}", t, src, dst))
    engine = SimulationEngine(config, requests, runtime, FcfsDispatcher())
    stepped = SimulationEngine(config, requests, runtime, FcfsDispatcher())
    assert check_floor_steps(stepped) == []  # the same run in small steps (T019)
    engine.run_to_completion()
    files = engine.write_outputs(tmp_path)
    assert check_run(config, runtime, requests, files.output_csv, files.failed_requests_csv) == []


def test_a_passenger_too_heavy_for_the_chosen_car_does_not_loop() -> None:
    # E1 (100 kg) and E2 (800 kg) both serve 0 -> 5; FCFS cannot see weights and picks E1.
    config = load_simulation_config(FIXTURES / "one_person.config.json")
    (light,) = config.building.elevators
    heavy = dataclasses.replace(light, id="E2", max_weight_kg=800.0, initial_floor=9)
    config = dataclasses.replace(
        config, building=dataclasses.replace(config.building, elevators=(light, heavy))
    )
    runtime = dataclasses.replace(
        RUNTIME,
        passenger_weight_kg=dataclasses.replace(RUNTIME.passenger_weight_kg, mean=120.0, max=150.0),
    )
    engine = SimulationEngine(config, [Request("R1", 0.0, 0, 5)], runtime, FcfsDispatcher())
    with pytest.raises(RuntimeError, match="too light"):
        engine.run_to_completion()
    assert [a.reason.value for a in engine._events.failed] == ["FULL_WEIGHT"]
    car = engine._cars[0]
    assert car.state.value == "idle" and car.is_held(engine._passengers["R1"])


def test_failing_needs_an_assigned_elevator() -> None:
    from assignment_3.engine.records import EventLog, FailReason, PassengerRun
    from assignment_3.model import Passenger

    run = PassengerRun(Passenger("R1", 0.0, 0, 5, 75.0), 0.0)
    with pytest.raises(ValueError, match="no assigned elevator"):
        EventLog().fail(run, 1.0, FailReason.FULL_PERSONS, "R1-2")


@pytest.mark.parametrize(("door_open", "door_close"), [(0.0, 0.0), (2.0, 0.0), (0.0, 2.0)])
def test_zero_door_times_do_not_livelock_a_full_car(door_open: float, door_close: float) -> None:
    # The full car's dwell is 0 at floor 3 (only R2 is there, and fails); with no closing
    # time it "departs" at the same instant, which must not end the visit.
    config = load_simulation_config(FIXTURES / "one_person.config.json")
    (elevator,) = config.building.elevators
    fast = dataclasses.replace(elevator, door_open_s=door_open, door_close_s=door_close)
    config = dataclasses.replace(
        config, building=dataclasses.replace(config.building, elevators=(fast,))
    )
    requests = [Request("R1", 0.0, 0, 9), Request("R2", 0.5, 3, 6)]
    engine = SimulationEngine(config, requests, RUNTIME, FcfsDispatcher())
    summary = engine.run_to_completion()
    assert summary.finished and summary.delivered == 2
    assert summary.failed_attempts == 1


def test_a_held_passenger_re_assigned_to_another_car_is_served(tmp_path: Path) -> None:
    config = load_simulation_config(FIXTURES / "one_person.config.json")
    (e1,) = config.building.elevators
    e2 = dataclasses.replace(e1, id="E2", initial_floor=9, max_persons=4, max_weight_kg=400.0)
    config = dataclasses.replace(
        config, building=dataclasses.replace(config.building, elevators=(e1, e2))
    )
    requests = [Request("R1", 0.0, 0, 5), Request("R2", 0.0, 0, 5)]
    engine = SimulationEngine(config, requests, RUNTIME, FcfsDispatcher())
    engine.run_to_completion()
    files = engine.write_outputs(tmp_path)
    assert check_run(config, RUNTIME, requests, files.output_csv, files.failed_requests_csv) == []
    assert engine._passengers["R2"].status is PassengerStatus.DELIVERED
