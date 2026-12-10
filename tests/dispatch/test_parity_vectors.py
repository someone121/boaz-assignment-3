"""The committed parity vectors (T016, T017; item 11; FR-021, SC-003, parity-vectors.md).

The vectors are written by ``scripts/regenerate_parity_vectors.py``. These tests read and
replay them through ``parity.read_vector`` and ``parity.replay_vector`` only.
"""

from pathlib import Path

import pytest

from assignment_3.dispatch import cost_insertion
from assignment_3.dispatch.parity import ScoreGap, read_vector, replay_vector
from assignment_3.model import DispatcherName, Request, Response

ROOT = Path(__file__).resolve().parents[2]
VECTORS = ROOT / "parity" / "vectors"

#: The scenario table of parity-vectors.md: name -> (algorithm, alpha, building).
TABLE = {
    "fcfs_basic": (DispatcherName.FCFS, None, "parity"),
    "fcfs_edge": (DispatcherName.FCFS, None, "custom"),
    "scan_basic": (DispatcherName.SCAN, None, "parity"),
    "scan_edge": (DispatcherName.SCAN, None, "custom"),
    "costins_a1_basic": (DispatcherName.COST_INSERTION, 1.0, "parity"),
    "costins_a1_edge": (DispatcherName.COST_INSERTION, 1.0, "custom"),
    "costins_a1_alpha_design": (DispatcherName.COST_INSERTION, 1.0, "custom"),
    "costins_a0_alpha_design": (DispatcherName.COST_INSERTION, 0.0, "custom"),
    "fcfs_soak": (DispatcherName.FCFS, None, "parity"),
    "scan_soak": (DispatcherName.SCAN, None, "parity"),
    "costins_a1_soak": (DispatcherName.COST_INSERTION, 1.0, "parity"),
    "fcfs_example": (DispatcherName.FCFS, None, "example"),
    "scan_example": (DispatcherName.SCAN, None, "example"),
    "costins_a1_example": (DispatcherName.COST_INSERTION, 1.0, "example"),
    "costins_a1_example_soak": (DispatcherName.COST_INSERTION, 1.0, "example"),
}
STRICT = sorted(name for name, (_, _, building) in TABLE.items() if building != "example")
REAL = sorted(name for name, (_, _, building) in TABLE.items() if building == "example")


def _path(name: str) -> Path:
    return VECTORS / f"{name}.jsonl"


def _answers(name: str) -> dict[str, str]:
    _, lines = read_vector(_path(name))
    return {line.request_id: line.elevator_id for line in lines if isinstance(line, Response)}


def _kinds(name: str) -> list[str]:
    _, lines = read_vector(_path(name))
    return [type(line).__name__ for line in lines[1:] if not isinstance(line, Response | ScoreGap)]


def test_the_committed_set_is_the_table() -> None:
    assert sorted(p.stem for p in VECTORS.glob("*.jsonl")) == sorted(TABLE)
    assert (len(STRICT), len(REAL)) == (11, 4)


@pytest.mark.parametrize("name", sorted(TABLE))
def test_header_matches_the_table(name: str) -> None:
    head, lines = read_vector(_path(name))
    algorithm, alpha, building = TABLE[name]
    assert (head.parity_vector, head.scenario, head.algorithm) == (1, name, algorithm)
    assert dict(head.params) == ({} if alpha is None else {"alpha": alpha})
    assert head.building == building
    assert head.numbers == ("shortest" if building == "example" else "exact")
    flagged = sum(1 for line in lines if isinstance(line, ScoreGap) and line.near_tie)
    assert head.near_ties == flagged
    assert any(isinstance(line, Request) for line in lines)


def test_the_alpha_design_files_differ_only_on_the_designed_request() -> None:
    one, zero = _answers("costins_a1_alpha_design"), _answers("costins_a0_alpha_design")
    assert one.keys() == zero.keys()
    assert {rid for rid in one if one[rid] != zero[rid]} == {"r2"}
    assert (zero["r2"], one["r2"]) == ("A", "B")


@pytest.mark.parametrize("name", ["fcfs_example", "scan_example", "costins_a1_example"])
def test_example_streams_are_the_basic_streams_on_the_example_building(name: str) -> None:
    assert _kinds(name) == _kinds(name.replace("_example", "_basic"))


def test_the_edge_file_drives_one_car_past_the_hard_cap_and_the_cap_decides(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    answers = _answers("costins_a1_edge")
    assert answers["CAPX"] == "A"
    assert sum(1 for rid, car in answers.items() if rid.startswith("CAPK") and car == "A") == 65
    # Without the cap the oldest passenger would still count, and the answer would flip to B.
    monkeypatch.setattr(cost_insertion, "MAX_REMEMBERED_PER_ELEVATOR", 1000)
    results = replay_vector(_path("costins_a1_edge"))
    flipped = {
        r.expected.request_id: r.actual.elevator_id for r in results if r.actual != r.expected
    }
    assert flipped == {"CAPX": "B"}
