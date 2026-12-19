"""The committed soak inputs files (T015; item 11; research R9, parity-vectors.md "Soak inputs").

They are captured once from engine runs by ``scripts/capture_soak_inputs.py`` and read here
with ``parity.read_inputs`` only: this test never imports the engine.
"""

import json
import subprocess
import sys
from decimal import Decimal
from pathlib import Path

import pytest

from assignment_3.dispatch.parity import read_inputs
from assignment_3.model import ElevatorState, Request, SimulationConfig

ROOT = Path(__file__).resolve().parents[2]
INPUTS = ROOT / "parity" / "inputs"
FILES = {
    "soak_200_parity": ("parity", INPUTS / "soak_200_parity.jsonl"),
    "soak_200_example": ("example", INPUTS / "soak_200_example.jsonl"),
}


@pytest.mark.parametrize("name", sorted(FILES))
def test_file_parses_with_its_header(name: str) -> None:
    building, path = FILES[name]
    head, lines = read_inputs(path)
    assert (head.parity_inputs, head.scenario, head.building) == (1, name, building)
    assert head.source
    assert isinstance(lines[0], SimulationConfig)
    assert sum(isinstance(line, SimulationConfig) for line in lines) == 1


@pytest.mark.parametrize("name", sorted(FILES))
def test_200_requests_each_after_one_state_per_elevator(name: str) -> None:
    _, lines = read_inputs(FILES[name][1])
    config = lines[0]
    assert isinstance(config, SimulationConfig)
    ids = [e.id for e in config.building.elevators]
    requests: list[Request] = []
    pending: list[ElevatorState] = []
    for line in lines[1:]:
        if isinstance(line, ElevatorState):
            pending.append(line)
        else:
            assert isinstance(line, Request)
            assert sorted(s.elevator_id for s in pending) == sorted(ids)
            assert all(s.time_s <= line.time_s for s in pending)
            assert all(s.persons is not None and s.load_kg is not None for s in pending)
            requests.append(line)
            pending = []
    assert pending == []
    assert len(requests) == 200
    assert len({r.request_id for r in requests}) == 200
    assert [r.time_s for r in requests] == sorted(r.time_s for r in requests)
    assert requests[-1].time_s < 16384


@pytest.mark.parametrize("name", sorted(FILES))
def test_no_state_breaches_capacity(name: str) -> None:
    # 003's engine does not enforce capacity yet (its T018), so the capture must avoid full cars.
    _, lines = read_inputs(FILES[name][1])
    config = lines[0]
    assert isinstance(config, SimulationConfig)
    caps = {e.id: (e.max_persons, e.max_weight_kg) for e in config.building.elevators}
    for line in lines[1:]:
        if isinstance(line, ElevatorState):
            persons, weight = caps[line.elevator_id]
            assert line.persons is not None and line.load_kg is not None
            assert line.persons <= persons, line
            assert line.load_kg <= weight, line


def test_every_number_in_the_parity_file_is_exact() -> None:
    text = FILES["soak_200_parity"][1].read_text(encoding="utf-8")
    numbers: list[str] = []

    def keep(token: str) -> float:
        numbers.append(token)
        return float(token)

    for line in text.splitlines()[1:]:
        json.loads(line, parse_float=keep)
    assert numbers  # time_s and load_kg are non-integers
    for token in numbers:
        value = Decimal(token)
        assert value == Decimal(float(token)), token
        assert (value * 1024) == (value * 1024).to_integral_value(), token
        assert abs(value) < 16384, token


def test_both_files_share_the_same_request_stream() -> None:
    streams = []
    for _, path in FILES.values():
        _, lines = read_inputs(path)
        streams.append(
            [(r.request_id, r.time_s, r.src, r.dst) for r in lines if isinstance(r, Request)]
        )
    assert streams[0] == streams[1]


def test_reading_the_inputs_never_loads_the_engine() -> None:
    code = (
        "import sys; from pathlib import Path\n"
        "from assignment_3.dispatch.parity import read_inputs\n"
        f"for p in {[str(p) for _, p in FILES.values()]!r}: read_inputs(Path(p))\n"
        "print(any(m.startswith('assignment_3.engine') for m in sys.modules))\n"
    )
    done = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, check=True, cwd=ROOT
    )
    assert done.stdout.strip() == "False"
