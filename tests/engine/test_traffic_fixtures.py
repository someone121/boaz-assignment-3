"""T024: the committed US5 traffic fixtures are what ``make_traffic.py`` produces (FR-031, SC-001).

The tests read the committed files and never overwrite them; regeneration goes to a temporary
folder and must give the same bytes.
"""

from __future__ import annotations

import csv
import importlib.util
from collections import defaultdict
from pathlib import Path
from types import ModuleType

import pytest

from assignment_3.engine import load_engine
from assignment_3.engine.requests_io import read_requests
from assignment_3.model import load_simulation_config

FIXTURES = Path(__file__).parent / "fixtures"
FCFS = FIXTURES / "fcfs.runtime.json"
BUILDING = FIXTURES / "four_cars.config.json"
TRAFFIC = ("up_peak_requests", "down_peak_requests", "mixed_requests")


def _make_traffic() -> ModuleType:
    spec = importlib.util.spec_from_file_location("make_traffic", FIXTURES / "make_traffic.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_four_cars_building() -> None:
    config = load_simulation_config(BUILDING)
    building = config.building
    assert (building.floors.lowest, building.floors.highest) == (0, 19)
    assert len(building.elevators) == 4
    partial = [
        car for car in building.elevators if (car.floors.lowest, car.floors.highest) != (0, 19)
    ]
    assert len(partial) == 1, "exactly one elevator serves only part of the floors"


def test_regeneration_gives_the_committed_bytes(tmp_path: Path) -> None:
    _make_traffic().write_all(tmp_path)
    for name in TRAFFIC:
        assert (tmp_path / f"{name}.csv").read_bytes() == (FIXTURES / f"{name}.csv").read_bytes()


@pytest.mark.parametrize("name", TRAFFIC)
def test_traffic_is_valid_and_has_a_simultaneous_pair(name: str) -> None:
    config = load_simulation_config(BUILDING)
    requests = read_requests(FIXTURES / f"{name}.csv")  # raises on any row problem
    assert 180 <= len(requests) <= 220
    assert all(config.building.eligible_elevators(r.src, r.dst) for r in requests)
    assert all(r.src != r.dst for r in requests)
    times = [r.time_s for r in requests]
    assert len(times) - len(set(times)) >= 1, "at least two requests share a time_s"
    raw = (FIXTURES / f"{name}.csv").read_bytes()
    assert b"\r\n" not in raw and raw.endswith(b"\n")


@pytest.mark.parametrize("name", TRAFFIC)
def test_two_cars_arrive_together(name: str, tmp_path: Path) -> None:
    engine = load_engine(BUILDING, FIXTURES / f"{name}.csv", FCFS)
    assert engine.run_to_completion().finished
    files = engine.write_outputs(tmp_path)
    cars_at: dict[tuple[str, str], set[str]] = defaultdict(set)
    pickups: dict[str, tuple[str, str]] = {}
    with files.output_csv.open(encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            if row["event"] in ("PICKUP", "DROPOFF"):
                cars_at[(row["time_s"], row["event"])].add(row["elevator_id"])
            if row["event"] == "PICKUP":
                pickups[row["request_id"]] = (row["elevator_id"], row["time_s"])
    # The designed pair (make_traffic.FIRST_PAIR): E1 and E2 reach R1 and R2 at one instant.
    assert pickups["R1"][0] == "E1" and pickups["R2"][0] == "E2"
    assert pickups["R1"][1] == pickups["R2"][1]
    assert any(len(cars) >= 2 for cars in cars_at.values()), "two cars stop at the same instant"
