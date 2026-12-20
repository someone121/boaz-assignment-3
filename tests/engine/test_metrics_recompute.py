"""T023: metrics.json can be recomputed from the output files alone (US3, FR-018–FR-021, SC-006).

The recomputation here is independent of ``engine/metrics.py``: it reads ``requests.csv``,
``output.csv`` and ``failed_requests.csv``, links every served id back to its original request
through the failed attempts, and computes wait, ride and total with plain Python.
"""

from __future__ import annotations

import csv
import json
import math
from collections import defaultdict
from pathlib import Path

import pytest

from assignment_3.engine import load_engine

FIXTURES = Path(__file__).parent / "fixtures"
REPO = Path(__file__).resolve().parents[2]
FCFS = FIXTURES / "fcfs.runtime.json"
CAPACITY = FIXTURES / "capacity.runtime.json"
# metrics.json keeps exact times; the CSVs round each time to 2 decimals, so a difference of
# two rounded times can be off by 0.01 (SC-006). The 1e-9 absorbs float noise at that limit.
TOLERANCE = 0.01 + 1e-9

CASES = [
    # T009 scenarios
    ("one_car", "short_trip", FCFS),
    ("one_car", "long_trip", FCFS),
    ("one_car", "own_floor", FCFS),
    ("one_car", "empty", FCFS),
    ("two_cars_subsets", "two_cars", FCFS),
    ("zero_doors", "short_trip", FCFS),
    # T017 capacity scenarios (re-requests)
    ("one_person", "full_persons", CAPACITY),
    ("light_car", "full_weight", CAPACITY),
    ("one_person", "double_failure", CAPACITY),
    ("one_person", "alight_then_board", CAPACITY),
    ("one_person", "joiner_full", CAPACITY),
    # US5 traffic fixtures (T024): ~200 passengers, so p95 is not just the maximum
    ("four_cars", "up_peak_requests", FCFS),
    ("four_cars", "down_peak_requests", FCFS),
    ("four_cars", "mixed_requests", FCFS),
]


def _rows(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def _p95(values: list[float]) -> float:
    ordered = sorted(values)
    return ordered[math.ceil(0.95 * len(ordered)) - 1]


def _stats(values: list[float]) -> dict[str, float | None]:
    if not values:
        return {"avg": None, "max": None, "p95": None}
    return {"avg": sum(values) / len(values), "max": max(values), "p95": _p95(values)}


def recompute(requests_csv: Path, output_csv: Path, failed_csv: Path) -> dict[str, object]:
    """Recompute counts and wait/ride/total statistics from the three files."""
    call_time = {row["request_id"]: float(row["time_s"]) for row in _rows(requests_csv)}
    file_ids = set(call_time)
    failed = _rows(failed_csv)
    # A manual request (M1, M2, ...) is not in requests.csv. Its call time is the time_s of its
    # failed first attempt, or else its ASSIGN row (ASSIGN is logged at the call time).
    previous = {row["new_request_id"]: row["request_id"] for row in failed}
    for row in failed:
        if row["request_id"] not in previous:  # a first attempt, not a re-request
            call_time.setdefault(row["request_id"], float(row["time_s"]))

    def original(request_id: str) -> str:
        while request_id in previous:
            request_id = previous[request_id]
        return request_id

    events: dict[str, dict[str, float]] = defaultdict(dict)
    for row in _rows(output_csv):
        assert row["event"] not in events[row["request_id"]], "one row per event and id"
        events[row["request_id"]][row["event"]] = float(row["time_s"])
        if row["event"] == "ASSIGN":
            call_time.setdefault(original(row["request_id"]), float(row["time_s"]))

    waits, rides, totals = [], [], []
    originals_served: list[str] = []
    for served_id, times in events.items():
        assert set(times) == {"ASSIGN", "PICKUP", "DROPOFF"}, served_id
        first = original(served_id)
        originals_served.append(first)
        called = call_time[first]
        waits.append(times["PICKUP"] - called)
        rides.append(times["DROPOFF"] - times["PICKUP"])
        totals.append(times["DROPOFF"] - called)
    assert len(originals_served) == len(set(originals_served)), "each passenger counted once"
    return {
        "requests": len(file_ids),
        "manual_requests": len(set(call_time) - file_ids),
        "delivered": len(events),
        "failed_attempts": len(failed),
        "wait": _stats(waits),
        "ride": _stats(rides),
        "total": _stats(totals),
    }


def _run(config: str, requests: str, runtime: Path, folder: Path) -> tuple[Path, dict, dict]:
    requests_csv = FIXTURES / f"{requests}.csv"
    engine = load_engine(FIXTURES / f"{config}.config.json", requests_csv, runtime)
    engine.run_to_completion()
    files = engine.write_outputs(folder)
    metrics = json.loads(files.metrics_json.read_text(encoding="utf-8"))
    expected = recompute(requests_csv, files.output_csv, files.failed_requests_csv)
    return requests_csv, metrics, expected


def _assert_matches(metrics: dict, expected: dict) -> None:
    for key in ("requests", "manual_requests", "delivered", "failed_attempts"):
        assert metrics[key] == expected[key], key
    for measure in ("wait", "ride", "total"):
        for stat in ("avg", "max", "p95"):
            got, want = metrics[measure][stat], expected[measure][stat]
            if want is None:
                assert got is None, (measure, stat)
            else:
                assert got == pytest.approx(want, abs=TOLERANCE), (measure, stat)


@pytest.mark.parametrize(("config", "requests", "runtime"), CASES)
def test_metrics_json_matches_the_recomputation(
    config: str, requests: str, runtime: Path, tmp_path: Path
) -> None:
    _, metrics, expected = _run(config, requests, runtime, tmp_path)
    _assert_matches(metrics, expected)
    assert metrics["finished"] is True


def test_example_building_with_small_requests(tmp_path: Path) -> None:
    requests_csv = FIXTURES / "small_requests.csv"
    engine = load_engine(REPO / "contracts" / "example.config.json", requests_csv, FCFS)
    engine.run_to_completion()
    files = engine.write_outputs(tmp_path)
    metrics = json.loads(files.metrics_json.read_text(encoding="utf-8"))
    _assert_matches(metrics, recompute(requests_csv, files.output_csv, files.failed_requests_csv))


def test_manual_requests_are_recomputed_from_their_assign_row(tmp_path: Path) -> None:
    # Manual ids are not in requests.csv: the recomputation takes their call time from ASSIGN.
    requests_csv = FIXTURES / "short_trip.csv"
    engine = load_engine(FIXTURES / "one_car.config.json", requests_csv, FCFS)
    engine.advance(3.0)
    first = engine.add_request(5, 0)
    engine.advance(10.0)
    second = engine.add_request(9, 2)
    engine.run_to_completion()
    files = engine.write_outputs(tmp_path)
    metrics = json.loads(files.metrics_json.read_text(encoding="utf-8"))
    expected = recompute(requests_csv, files.output_csv, files.failed_requests_csv)
    assert (first, second) == ("M1", "M2")
    assert metrics["manual_requests"] == expected["manual_requests"] == 2
    assert metrics["requests"] == expected["requests"] == 1
    _assert_matches(metrics, expected)


# --- US3 acceptance scenarios ----------------------------------------------------------------


def test_scenario_1_definitions_on_a_hand_worked_trip(tmp_path: Path) -> None:
    # one_car.short_trip: R1 at 0 from 1 to 2, car idle at 0 (golden/README.md): the car
    # travels 1 floor (2 s) and opens its doors (2 s): PICKUP 4; dwell 1, close 2, travel 2,
    # open 2: DROPOFF 11.
    _, metrics, _ = _run("one_car", "short_trip", FCFS, tmp_path)
    for measure, value in (("wait", 4.0), ("ride", 7.0), ("total", 11.0)):
        for stat in ("avg", "max", "p95"):
            assert metrics[measure][stat] == pytest.approx(value, abs=TOLERANCE), (measure, stat)


def test_scenario_3_a_re_request_counts_once_from_the_original_call(tmp_path: Path) -> None:
    # full_persons: R2 fails at 2.00 and is served as R2-2 (PICKUP 21.00, DROPOFF 30.50),
    # so its wait is 21.00 - 0.00, not 21.00 - 2.00.
    _, metrics, expected = _run("one_person", "full_persons", CAPACITY, tmp_path)
    assert metrics["delivered"] == 2 and metrics["failed_attempts"] == 1
    assert metrics["wait"]["max"] == pytest.approx(21.0, abs=TOLERANCE)
    assert metrics["total"]["max"] == pytest.approx(30.5, abs=TOLERANCE)
    _assert_matches(metrics, expected)


def test_p95_is_nearest_rank() -> None:
    assert _p95([1.0]) == 1.0
    assert _p95([float(v) for v in range(1, 21)]) == 19.0  # ceil(0.95 * 20) = 19th value
    assert _p95([float(v) for v in range(1, 22)]) == 20.0  # ceil(19.95) = 20th value
