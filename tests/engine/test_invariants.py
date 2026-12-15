"""Tests for the post-run invariant checker itself (T009, SC-002, constitution V)."""

import csv
import json
from pathlib import Path
from typing import Any

import pytest
from invariants import check_floor_steps, check_run

from assignment_3.engine import Direction, DoorState, ElevatorView, LiveMetrics, Snapshot
from assignment_3.model import (
    Request,
    RuntimeConfig,
    SimulationConfig,
    SimulationRandom,
    load_runtime_config,
    load_simulation_config,
    passenger_weight,
)

FIXTURES = Path(__file__).parent / "fixtures"
GOLDEN = Path(__file__).parent / "golden"
OUTPUT_HEADER = "request_id,time_s,src,dst,elevator_id,event,floor"
FAILED_HEADER = "request_id,time_s,src,dst,elevator_id,fail_time_s,reason,new_request_id"


@pytest.fixture
def config() -> SimulationConfig:
    return load_simulation_config(FIXTURES / "one_car.config.json")


@pytest.fixture
def runtime() -> RuntimeConfig:
    return load_runtime_config(FIXTURES / "fcfs.runtime.json")


def _write(tmp_path: Path, name: str, header: str, rows: list[str]) -> Path:
    path = tmp_path / name
    path.write_text("\n".join([header, *rows]) + "\n", encoding="utf-8")
    return path


def _check(
    tmp_path: Path,
    config: SimulationConfig,
    runtime: RuntimeConfig,
    requests: list[Request],
    output_rows: list[str],
    failed_rows: tuple[str, ...] = (),
) -> list[str]:
    output = _write(tmp_path, "output.csv", OUTPUT_HEADER, output_rows)
    failed = _write(tmp_path, "failed_requests.csv", FAILED_HEADER, list(failed_rows))
    return check_run(config, runtime, requests, output, failed)


def _rows(request_id: str, src: int, dst: int, times: tuple[str, str, str]) -> list[str]:
    assign, pickup, dropoff = times
    return [
        f"{request_id},{assign},{src},{dst},E1,ASSIGN,{src}",
        f"{request_id},{pickup},{src},{dst},E1,PICKUP,{src}",
        f"{request_id},{dropoff},{src},{dst},E1,DROPOFF,{dst}",
    ]


def test_golden_output_passes(config: SimulationConfig, runtime: RuntimeConfig) -> None:
    # No failed_requests.csv at all means no failed attempts.
    problems = check_run(
        config,
        runtime,
        [Request("R1", 0.0, 1, 2)],
        GOLDEN / "one_car.short_trip.output.csv",
        FIXTURES / "does-not-exist.csv",
    )
    assert problems == []


def _read_fixture_requests(path: Path) -> list[Request]:
    with path.open(encoding="utf-8", newline="") as handle:
        return [
            Request(row["request_id"], float(row["time_s"]), int(row["src"]), int(row["dst"]))
            for row in csv.DictReader(handle)
        ]


@pytest.mark.parametrize(
    ("config_name", "requests_name"),
    [
        ("one_car", "short_trip"),
        ("one_car", "long_trip"),
        ("one_car", "own_floor"),
        ("one_car", "empty"),
        ("two_cars_subsets", "two_cars"),
        ("zero_doors", "short_trip"),
    ],
)
def test_every_golden_output_passes(
    config_name: str, requests_name: str, runtime: RuntimeConfig
) -> None:
    config = load_simulation_config(FIXTURES / f"{config_name}.config.json")
    requests = _read_fixture_requests(FIXTURES / f"{requests_name}.csv")
    golden = GOLDEN / f"{config_name}.{requests_name}.output.csv"
    assert check_run(config, runtime, requests, golden, FIXTURES / "none.csv") == []


def test_times_going_backwards_within_a_request_are_reported(
    tmp_path: Path, config: SimulationConfig, runtime: RuntimeConfig
) -> None:
    rows = _rows("R1", 1, 2, ("0.00", "12.00", "11.00"))
    problems = _check(tmp_path, config, runtime, [Request("R1", 0.0, 1, 2)], rows)
    assert problems == ["R1: times 0.00, 12.00, 11.00 go backwards"]


def test_unknown_elevator_is_reported(
    tmp_path: Path, config: SimulationConfig, runtime: RuntimeConfig
) -> None:
    rows = [row.replace(",E1,", ",E9,") for row in _rows("R1", 1, 2, ("0", "4", "11"))]
    problems = _check(tmp_path, config, runtime, [Request("R1", 0.0, 1, 2)], rows)
    assert problems == ["R1: unknown elevator E9"]


def test_re_request_cycle_is_reported_not_looped(
    tmp_path: Path, config: SimulationConfig, runtime: RuntimeConfig
) -> None:
    failed = ("R1,0.00,1,2,E1,4.00,FULL_PERSONS,R1-2", "R1-2,4.00,1,2,E1,9.00,FULL_WEIGHT,R1")
    problems = _check(tmp_path, config, runtime, [Request("R1", 0.0, 1, 2)], [], failed)
    assert "R1: re-request chain loops back to R1" in problems


def test_chain_rows_in_any_order_keep_the_original_id(
    tmp_path: Path, config: SimulationConfig, runtime: RuntimeConfig
) -> None:
    failed = ("R1-2,4.00,1,2,E1,9.00,FULL_WEIGHT,R1-3", "R1,0.00,1,2,E1,4.00,FULL_PERSONS,R1-2")
    rows = _rows("R1-3", 1, 2, ("9.00", "12.00", "19.00"))
    assert _check(tmp_path, config, runtime, [Request("R1", 0.0, 1, 2)], rows, failed) == []


def test_undelivered_passenger_is_reported(
    tmp_path: Path, config: SimulationConfig, runtime: RuntimeConfig
) -> None:
    rows = _rows("R1", 1, 2, ("0.00", "4.00", "11.00"))[:2]
    problems = _check(tmp_path, config, runtime, [Request("R1", 0.0, 1, 2)], rows)
    assert "R1: not delivered" in problems
    assert "R1: rows ASSIGN,PICKUP (expected ASSIGN,PICKUP,DROPOFF)" in problems


def test_rows_out_of_order_are_reported(
    tmp_path: Path, config: SimulationConfig, runtime: RuntimeConfig
) -> None:
    rows = _rows("R1", 1, 2, ("0.00", "4.00", "11.00"))
    rows[1], rows[2] = rows[2], rows[1]
    problems = _check(tmp_path, config, runtime, [Request("R1", 0.0, 1, 2)], rows)
    assert problems == ["R1: rows ASSIGN,DROPOFF,PICKUP (expected ASSIGN,PICKUP,DROPOFF)"]


def test_dropoff_not_after_the_original_call_is_reported(
    tmp_path: Path, config: SimulationConfig, runtime: RuntimeConfig
) -> None:
    rows = _rows("R1", 1, 2, ("5.00", "5.00", "5.00"))
    problems = _check(tmp_path, config, runtime, [Request("R1", 5.0, 1, 2)], rows)
    assert problems == ["R1: DROPOFF at 5.00 is not after the call at 5.00"]


def test_unknown_request_id_is_reported(
    tmp_path: Path, config: SimulationConfig, runtime: RuntimeConfig
) -> None:
    rows = _rows("R1", 1, 2, ("0.00", "4.00", "11.00")) + _rows("X9", 1, 2, ("0", "4", "11"))
    problems = _check(tmp_path, config, runtime, [Request("R1", 0.0, 1, 2)], rows)
    assert problems == ["X9: not a request of this run"]


def _small_config(**limits: Any) -> SimulationConfig:
    data = json.loads((FIXTURES / "one_car.config.json").read_text(encoding="utf-8"))
    data["building"]["elevators"][0].update(limits)
    return SimulationConfig.from_contract(data)


def test_persons_breach_is_reported(tmp_path: Path, runtime: RuntimeConfig) -> None:
    config = _small_config(max_persons=1)
    rows = _rows("R1", 1, 5, ("0.00", "4.00", "20.00")) + _rows("R2", 1, 3, ("0", "4.00", "9"))
    requests = [Request("R1", 0.0, 1, 5), Request("R2", 0.0, 1, 3)]
    problems = _check(tmp_path, config, runtime, requests, rows)
    assert problems == ["E1: 2 persons at 4.00 (max 1)"]


def test_weight_breach_is_reported(tmp_path: Path, runtime: RuntimeConfig) -> None:
    rng = SimulationRandom(7)  # the fixture's seed
    alone = passenger_weight(rng, "R1", runtime.passenger_weight_kg)
    limit = round(alone + 1.0, 1)  # R1 alone fits; R1 and R2 together (>= 40 kg more) do not
    config = _small_config(max_weight_kg=limit)
    rows = _rows("R1", 1, 5, ("0.00", "4.00", "20.00")) + _rows("R2", 1, 3, ("0", "4.00", "9"))
    requests = [Request("R1", 0.0, 1, 5), Request("R2", 0.0, 1, 3)]
    problems = _check(tmp_path, config, runtime, requests, rows)
    assert len(problems) == 1
    assert problems[0].startswith("E1: load ")
    assert problems[0].endswith(f" kg at 4.00 (max {limit})")


def test_dropoff_frees_room_before_a_pickup_at_the_same_time(
    tmp_path: Path, runtime: RuntimeConfig
) -> None:
    config = _small_config(max_persons=1)
    rows = _rows("R1", 1, 3, ("0.00", "4.00", "9.00")) + _rows("R2", 3, 5, ("0", "9.00", "15"))
    requests = [Request("R1", 0.0, 1, 3), Request("R2", 0.0, 3, 5)]
    assert _check(tmp_path, config, runtime, requests, rows) == []


def test_re_request_chain_counts_as_delivered_from_the_original_call(
    tmp_path: Path, config: SimulationConfig, runtime: RuntimeConfig
) -> None:
    failed = ("R1,0.00,1,2,E1,4.00,FULL_PERSONS,R1-2", "R1-2,4.00,1,2,E1,9.00,FULL_WEIGHT,R1-3")
    rows = _rows("R1-3", 1, 2, ("9.00", "12.00", "19.00"))
    problems = _check(tmp_path, config, runtime, [Request("R1", 0.0, 1, 2)], rows, failed)
    assert problems == []


def test_failed_attempt_left_in_output_is_reported(
    tmp_path: Path, config: SimulationConfig, runtime: RuntimeConfig
) -> None:
    failed = ("R1,0.00,1,2,E1,4.00,FULL_PERSONS,R1-2",)
    rows = _rows("R1", 1, 2, ("0.00", "4.00", "11.00")) + _rows("R1-2", 1, 2, ("4", "6", "13"))
    problems = _check(tmp_path, config, runtime, [Request("R1", 0.0, 1, 2)], rows, failed)
    assert problems == ["R1: failed attempt still has rows in output.csv"]


# --- floor-jump check (T019) ------------------------------------------------------------------


class _ScriptedFloors:
    """Reports the scripted floors of one car, one per ``advance``; finished after the last."""

    def __init__(self, floors: list[int]) -> None:
        self.floors = floors
        self.step = 0

    def advance(self, dt_s: float) -> None:
        self.step += 1

    def snapshot(self) -> Snapshot:
        floor = self.floors[min(self.step, len(self.floors) - 1)]
        car = ElevatorView(
            "E1", float(floor), floor, Direction.NONE, DoorState.CLOSED, (), 0, 0.0, ()
        )
        return Snapshot(
            float(self.step),
            (car,),
            (),
            LiveMetrics(None, None, 0, 0, 0, 0),
            0,
            self.step >= len(self.floors) - 1,
        )


def test_floor_steps_of_one_pass() -> None:
    assert check_floor_steps(_ScriptedFloors([0, 1, 2, 2, 1, 0])) == []


def test_a_floor_jump_is_reported() -> None:
    problems = check_floor_steps(_ScriptedFloors([0, 1, 3, 4]))
    assert problems == ["E1: floor 1 -> 3 between 1.00 and 2.00"]


def test_a_run_that_never_finishes_is_reported() -> None:
    assert check_floor_steps(_ScriptedFloors([0] * 10), max_steps=3) == [
        "run not finished after 3 steps"
    ]
