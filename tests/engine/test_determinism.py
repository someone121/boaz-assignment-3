"""T025: determinism (US5; FR-031, FR-032, SC-001; research R2.1).

* The same inputs give byte-identical ``output.csv``, ``failed_requests.csv`` and ``metrics.json``,
  whether the run goes in one call or in steps of 0.05 s, 0.5 s or 5 s.
* Events at one instant follow R2.1: file requests in file order, cars in configuration order.
* A fresh process, with a different hash seed, writes the same files.
"""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
from collections.abc import Sequence
from pathlib import Path

import pytest

from assignment_3.engine import load_engine
from assignment_3.model import ElevatorState, Request, Response, SimulationConfig

FIXTURES = Path(__file__).parent / "fixtures"
REPO = Path(__file__).resolve().parents[2]
FCFS = FIXTURES / "fcfs.runtime.json"
BUILDING = FIXTURES / "four_cars.config.json"
TRAFFIC = ("up_peak_requests", "down_peak_requests", "mixed_requests")
FILES = ("output.csv", "failed_requests.csv", "metrics.json")
STEPS = (0.05, 0.5, 5.0)
MAX_STEPS = 100_000  # the fixtures finish in under 1,000 s


def _hashes(folder: Path) -> dict[str, str]:
    return {name: hashlib.sha256((folder / name).read_bytes()).hexdigest() for name in FILES}


def _run(requests_csv: Path, folder: Path, step_s: float | None = None) -> dict[str, str]:
    engine = load_engine(BUILDING, requests_csv, FCFS)
    if step_s is None:
        engine.run_to_completion()
    else:
        for _ in range(MAX_STEPS):
            if engine.snapshot().finished:
                break
            engine.advance(step_s)
        else:
            pytest.fail(f"not finished after {MAX_STEPS} steps of {step_s} s")
    engine.write_outputs(folder)
    return _hashes(folder)


@pytest.mark.parametrize("name", TRAFFIC)
def test_two_runs_and_every_step_size_give_the_same_bytes(name: str, tmp_path: Path) -> None:
    requests_csv = FIXTURES / f"{name}.csv"
    reference = _run(requests_csv, tmp_path / "one_go")
    assert _run(requests_csv, tmp_path / "again") == reference
    for step in STEPS:
        assert _run(requests_csv, tmp_path / f"step_{step}", step) == reference, step


def test_a_fresh_process_gives_the_same_hashes(tmp_path: Path) -> None:
    requests_csv = FIXTURES / "mixed_requests.csv"
    reference = _run(requests_csv, tmp_path / "in_process")
    for hash_seed in ("1", "2"):  # set and dict ordering must not leak into the files
        out = tmp_path / f"process_{hash_seed}"
        env = {**os.environ, "PYTHONHASHSEED": hash_seed}
        result = subprocess.run(
            [sys.executable, "-m", "assignment_3.engine", "--config", str(BUILDING),
             "--requests", str(requests_csv), "--runtime", str(FCFS), "--out", str(out)],
            cwd=REPO, env=env, capture_output=True, text=True, timeout=120, check=False,
        )  # fmt: skip
        assert result.returncode == 0, result.stderr
        assert _hashes(out) == reference, hash_seed


# --- R2.1: the order of events at one instant --------------------------------------------------


class ScriptedDispatcher:
    """Answers from a fixed table and records the order of ``assign`` calls."""

    def __init__(self, table: dict[str, str]) -> None:
        """Keep ``table``: request id to elevator id."""
        self.table = table
        self.calls: list[str] = []

    def configure(self, config: SimulationConfig) -> None:
        """Nothing to learn: the answers are fixed."""

    def assign(self, request: Request, elevator_states: Sequence[ElevatorState]) -> Response:
        """Answer from the table and record the request id."""
        self.calls.append(request.request_id)
        return Response(request_id=request.request_id, elevator_id=self.table[request.request_id])


def _write(folder: Path, name: str, text: str) -> Path:
    path = folder / name
    path.write_bytes(text.encode("utf-8"))
    return path


def _one_person_cars(folder: Path, order: tuple[str, ...]) -> Path:
    """Two one-person cars at floor 0, listed in ``order``."""
    data = json.loads(BUILDING.read_text(encoding="utf-8"))
    template = data["building"]["elevators"][0]
    cars = []
    for car_id in order:
        car = json.loads(json.dumps(template))
        car.update(id=car_id, initial_floor=0, max_persons=1, floors={"min": 0, "max": 19})
        cars.append(car)
    data["building"]["elevators"] = cars
    return _write(folder, "two_cars.config.json", json.dumps(data, indent=2) + "\n")


def test_requests_at_one_instant_are_assigned_in_file_order(tmp_path: Path) -> None:
    # The file must list same-instant rows by id as text, so "R10" comes before "R9". Numeric
    # id order would put R9 first; R2.1 step 3 says file order. FCFS gives the first request
    # assigned to E1 (both cars free: configuration order), so the order shows in the output.
    path = _write(tmp_path, "pair.csv", "request_id,time_s,src,dst\nR10,0.36,13,18\nR9,0.36,3,8\n")
    engine = load_engine(BUILDING, path, FCFS)
    engine.run_to_completion()
    output = engine.write_outputs(tmp_path / "out").output_csv.read_text(encoding="utf-8")
    assert "R10,0.36,13,18,E1,ASSIGN,13" in output
    assert "R9,0.36,3,8,E2,ASSIGN,3" in output

    spy = ScriptedDispatcher({"R10": "E1", "R9": "E2"})
    engine = load_engine(BUILDING, path, FCFS, dispatcher=spy)
    engine.run_to_completion()
    assert spy.calls == ["R10", "R9"]


@pytest.mark.parametrize(
    ("order", "expected"),
    [(("E1", "E2"), ["R3-2", "R4-2"]), (("E2", "E1"), ["R4-2", "R3-2"])],
)
def test_cars_at_one_instant_are_processed_in_configuration_order(
    order: tuple[str, ...], expected: list[str], tmp_path: Path
) -> None:
    # Both cars open at floor 0 at time 0. Each takes its first passenger (R1 on E1, R2 on E2)
    # and is then full, so R3 fails on E1 and R4 on E2 at the same instant. Their re-requests
    # are assigned in the order the cars are listed, whatever the ids (R2.1 steps 1 and 2).
    config = _one_person_cars(tmp_path, order)
    requests = _write(
        tmp_path,
        "requests.csv",
        "request_id,time_s,src,dst\nR1,0.00,0,9\nR2,0.00,0,9\nR3,0.00,0,5\nR4,0.00,0,5\n",
    )
    table = {"R1": "E1", "R2": "E2", "R3": "E1", "R4": "E2", "R3-2": "E1", "R4-2": "E2"}
    spy = ScriptedDispatcher(table)
    engine = load_engine(config, requests, FCFS, dispatcher=spy)
    engine.run_to_completion()
    output = engine.write_outputs(tmp_path / "out").output_csv.read_text(encoding="utf-8")
    assigned = {
        row.split(",")[0]: row.split(",")[1] for row in output.splitlines() if ",ASSIGN," in row
    }
    assert assigned["R3-2"] == assigned["R4-2"], "both failures happen at one instant"
    assert spy.calls[:4] == ["R1", "R2", "R3", "R4"]
    assert [call for call in spy.calls if call.endswith("-2")] == expected
