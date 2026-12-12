"""The committed parity vectors (T016, T017; item 11; FR-021, SC-003, parity-vectors.md).

The vectors are written by ``scripts/regenerate_parity_vectors.py``. These tests read and
replay them through ``parity.read_vector`` and ``parity.replay_vector`` only.
"""

import json
import os
import re
import subprocess
import sys
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

from assignment_3.dispatch import cost_insertion
from assignment_3.dispatch.parity import ScoreGap, read_vector, replay_vector
from assignment_3.model import DispatcherName, Request, Response

ROOT = Path(__file__).resolve().parents[2]
VECTORS = ROOT / "parity" / "vectors"
SCRIPT = ROOT / "scripts" / "regenerate_parity_vectors.py"
DOC = ROOT / "specs" / "004-dispatchers" / "contracts" / "parity-vectors.md"
CHILD_TIMEOUT_S = 300


def _run_fresh(code: str, *args: str) -> str:
    """Run ``code`` in a fresh interpreter (UTF-8 I/O); return its stdout, or fail with stderr."""
    done = subprocess.run(
        [sys.executable, "-X", "utf8", "-c", code, *args],
        capture_output=True,
        encoding="utf-8",
        env={**os.environ, "PYTHONIOENCODING": "utf-8"},
        cwd=ROOT,
        timeout=CHILD_TIMEOUT_S,
        check=False,
    )
    assert done.returncode == 0, done.stderr
    return done.stdout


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


# ------------------------------------------------------------------------------ T017: replay


def _all_answers() -> dict[str, list[tuple[str, str]]]:
    """Replay every vector in this process: name -> [(request_id, elevator_id), ...]."""
    return {
        name: [(r.actual.request_id, r.actual.elevator_id) for r in replay_vector(_path(name))]
        for name in sorted(TABLE)
    }


def _all_gaps() -> dict[str, list[ScoreGap | None]]:
    """Replay every vector in this process: name -> the replayed score gaps, in order."""
    return {name: [r.actual_gap for r in replay_vector(_path(name))] for name in sorted(TABLE)}


_FRESH_REPLAY = """
import json, sys
from pathlib import Path
from assignment_3.dispatch.parity import replay_vector
out = {}
for path in sorted(Path(sys.argv[1]).glob("*.jsonl")):
    out[path.stem] = [[r.actual.request_id, r.actual.elevator_id] for r in replay_vector(path)]
print(json.dumps(out))
"""


@pytest.mark.parametrize("name", sorted(TABLE))
def test_replay_gives_every_recorded_answer_and_score_gap(name: str) -> None:
    results = replay_vector(_path(name))
    assert results
    for result in results:
        assert result.actual == result.expected, result.expected.request_id
        actual = result.actual_gap
        recorded = result.recorded_gap
        assert actual is not None, recorded.request_id
        # Exact float equality: the gap is part of the golden data.
        assert (actual.best, actual.second, actual.near_tie) == (
            recorded.best,
            recorded.second,
            recorded.near_tie,
        ), recorded.request_id
        assert actual == recorded


def test_replay_is_the_same_twice_in_process_and_in_a_fresh_interpreter() -> None:
    first, second = _all_answers(), _all_answers()
    assert first == second
    assert _all_gaps() == _all_gaps()
    stdout = _run_fresh(_FRESH_REPLAY, str(VECTORS))
    fresh = {name: [tuple(pair) for pair in pairs] for name, pairs in json.loads(stdout).items()}
    assert fresh == first


# ------------------------------------------------------------------------------ T017: regeneration

_FRESH_REGENERATE = """
import runpy, sys
script, out = sys.argv[1], sys.argv[2]
sys.argv = [script, "--out", out]
try:
    runpy.run_path(script, run_name="__main__")
except SystemExit as stop:
    if stop.code:
        raise
print("ENGINE_LOADED", any(m == "assignment_3.engine" or m.startswith("assignment_3.engine.")
                           for m in sys.modules))
"""


def test_regeneration_is_byte_identical_and_never_loads_the_engine(tmp_path: Path) -> None:
    stdout = _run_fresh(_FRESH_REGENERATE, str(SCRIPT), str(tmp_path))
    assert stdout.strip().splitlines()[-1] == "ENGINE_LOADED False"
    fresh = sorted(p.name for p in tmp_path.glob("*.jsonl"))
    assert fresh == sorted(p.name for p in VECTORS.glob("*.jsonl"))
    for name in fresh:
        assert (tmp_path / name).read_bytes() == (VECTORS / name).read_bytes(), name


# ------------------------------------------------------------------------------ T017: the table


def _doc_table() -> dict[str, str]:
    """The "Scenario names" table of parity-vectors.md: file name -> ``strict`` or ``real``."""
    text = DOC.read_text(encoding="utf-8")
    section = text.split("## Scenario names", 1)[1].split("\n## ", 1)[0]
    names: dict[str, str] = {}
    for row in section.splitlines():
        cells = [cell.strip() for cell in row.strip().strip("|").split("|")]
        if len(cells) < 3 or not cells[0].startswith("`"):
            continue
        kind = cells[1].split()[0]
        for name in re.findall(r"`([a-z0-9_]+)`", cells[0]):
            names[name] = kind
    return names


def test_the_scenario_names_are_the_table_of_parity_vectors_md() -> None:
    doc = _doc_table()
    assert doc == {name: ("real" if name in REAL else "strict") for name in TABLE}
    assert sorted(doc.values()).count("strict") == 11
    assert sorted(doc.values()).count("real") == 4


# ------------------------------------------------------------------------------ T017: numbers


class _Number(str):
    """The text of a JSON number with a fraction or exponent, as written in the file."""


def _number_texts(value: Any) -> list[str]:
    """Every non-integer number text inside a parsed JSON value."""
    if isinstance(value, _Number):
        return [str(value)]
    if isinstance(value, dict):
        return [text for item in value.values() for text in _number_texts(item)]
    if isinstance(value, list):
        return [text for item in value for text in _number_texts(item)]
    return []


@pytest.mark.parametrize("name", STRICT)
def test_every_number_of_a_strict_file_is_exact(name: str) -> None:
    rows = _path(name).read_text(encoding="utf-8").splitlines()[1:]
    contract = [json.loads(row, parse_float=_Number) for row in rows]
    # score_gap lines are diagnostics, not contract messages: the rule does not cover them.
    contract = [row for row in contract if "score_gap" not in row]
    texts = [text for row in contract for text in _number_texts(row)]
    assert texts, "a strict file without any fraction proves nothing about numbers"
    for text in texts:
        exact = Decimal(text)
        assert exact == Decimal(float(text)), text
        assert (exact * 1024) == (exact * 1024).to_integral_value(), text
        assert abs(exact) < 16384, text


@pytest.mark.parametrize("name", sorted(TABLE))
def test_near_ties_in_the_header_count_the_flagged_lines(name: str) -> None:
    rows = [json.loads(row) for row in _path(name).read_text(encoding="utf-8").splitlines()]
    flagged = sum(1 for row in rows[1:] if row.get("score_gap", {}).get("near_tie") is True)
    assert rows[0]["near_ties"] == flagged


# ------------------------------------------------------------------------------ request_id length

#: The firmware's request_id limit (parity-vectors.md, C++ requirement 9): a 64-byte buffer.
MAX_REQUEST_ID_BYTES = 63
#: A UUID plus a re-request suffix, as another class's simulator might send.
LONG_ID = "3f2b8c1e-9a4d-4e7b-b6c5-1d2e3f4a5b6c-123"
#: An id of exactly the limit.
LIMIT_ID = "L" * MAX_REQUEST_ID_BYTES


def test_the_edge_file_answers_long_request_ids_normally() -> None:
    assert (len(LONG_ID), len(LIMIT_ID.encode("utf-8"))) == (40, 63)
    answers = _answers("costins_a1_edge")
    assert (answers[LONG_ID], answers[LIMIT_ID]) == ("B", "A")
    replayed = {r.actual.request_id for r in replay_vector(_path("costins_a1_edge"))}
    assert {LONG_ID, LIMIT_ID} <= replayed


@pytest.mark.parametrize("name", sorted(TABLE))
def test_every_request_id_fits_the_firmware_limit(name: str) -> None:
    _, lines = read_vector(_path(name))
    for line in lines:
        if isinstance(line, Request):
            assert len(line.request_id.encode("utf-8")) <= MAX_REQUEST_ID_BYTES, line.request_id
