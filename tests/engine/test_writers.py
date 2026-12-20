"""T015: output files (files.md, R9; FR-014, FR-016, FR-018, FR-021, FR-025)."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import pytest

from assignment_3.dispatch import FcfsDispatcher
from assignment_3.engine import (
    MetricsSummary,
    OutputFiles,
    OutputWriteError,
    SimulationEngine,
    TimeStats,
    writers,
)
from assignment_3.engine.records import EventKind, EventRecord, FailedAttempt, FailReason
from assignment_3.model import Request, load_runtime_config, load_simulation_config

FIXTURES = Path(__file__).parent / "fixtures"
RUNTIME = load_runtime_config(FIXTURES / "fcfs.runtime.json")
ONE_CAR = load_simulation_config(FIXTURES / "one_car.config.json")
OUTPUT_HEADER = "request_id,time_s,src,dst,elevator_id,event,floor\n"
FAILED_HEADER = "request_id,time_s,src,dst,elevator_id,fail_time_s,reason,new_request_id\n"


def _engine(*requests: Request) -> SimulationEngine:
    return SimulationEngine(ONE_CAR, list(requests), RUNTIME, FcfsDispatcher())


# --- text of each file ----------------------------------------------------------------------


def test_output_csv_text() -> None:
    rows = [
        EventRecord("R1", 3.1, 0, 7, "E1", EventKind.ASSIGN, 0),
        EventRecord("R1", 5.104999, 0, 7, "E1", EventKind.PICKUP, 0),
    ]
    assert writers.output_csv_text(rows) == (
        OUTPUT_HEADER + "R1,3.10,0,7,E1,ASSIGN,0\nR1,5.10,0,7,E1,PICKUP,0\n"
    )


def test_failed_csv_text_is_sorted_by_fail_time_then_id() -> None:
    late = FailedAttempt("R2", 1.0, 0, 9, "E1", 52.31, FailReason.FULL_PERSONS, "R2-2")
    early_b = FailedAttempt("R3", 2.0, 0, 9, "E2", 40.0, FailReason.FULL_WEIGHT, "R3-2")
    early_a = FailedAttempt("R10", 2.0, 0, 9, "E2", 40.0, FailReason.FULL_WEIGHT, "R10-2")
    assert writers.failed_csv_text([late, early_b, early_a]) == (
        FAILED_HEADER
        + "R10,2.00,0,9,E2,40.00,FULL_WEIGHT,R10-2\n"
        + "R3,2.00,0,9,E2,40.00,FULL_WEIGHT,R3-2\n"
        + "R2,1.00,0,9,E1,52.31,FULL_PERSONS,R2-2\n"
    )


def test_failed_csv_text_with_no_failures_is_the_header_only() -> None:
    assert writers.failed_csv_text([]) == FAILED_HEADER


def test_metrics_json_text() -> None:
    empty = TimeStats(None, None, None)
    summary = MetricsSummary("FCFS", 7, "up_peak", True, 0.0, 0, 0, 0, 0, empty, empty, empty)
    text = writers.metrics_json_text(summary)
    assert text == json.dumps(summary.to_dict(), indent=2) + "\n"
    assert list(json.loads(text)) == [
        "dispatcher",
        "seed",
        "traffic_profile",
        "finished",
        "end_time_s",
        "requests",
        "manual_requests",
        "delivered",
        "failed_attempts",
        "wait",
        "ride",
        "total",
    ]


# --- the engine writes the three files ------------------------------------------------------


def test_exact_bytes_of_a_small_run(tmp_path: Path) -> None:
    engine = _engine(Request("R1", 0.0, 1, 2))
    summary = engine.run_to_completion()
    files = engine.write_outputs(tmp_path / "out")
    assert files == OutputFiles(
        tmp_path / "out" / "output.csv",
        tmp_path / "out" / "failed_requests.csv",
        tmp_path / "out" / "metrics.json",
    )
    assert (
        files.output_csv.read_bytes()
        == (
            OUTPUT_HEADER
            + "R1,0.00,1,2,E1,ASSIGN,1\nR1,4.00,1,2,E1,PICKUP,1\nR1,11.00,1,2,E1,DROPOFF,2\n"
        ).encode()
    )
    assert files.failed_requests_csv.read_bytes() == FAILED_HEADER.encode()
    metrics = json.loads(files.metrics_json.read_bytes())
    assert metrics == summary.to_dict()
    assert metrics["dispatcher"] == "FCFS" and metrics["seed"] == 7
    assert metrics["traffic_profile"] == RUNTIME.traffic.profile.value
    assert metrics["finished"] is True and metrics["end_time_s"] == 14.0
    assert (metrics["requests"], metrics["manual_requests"], metrics["delivered"]) == (1, 0, 1)
    assert metrics["wait"] == {"avg": 4.0, "max": 4.0, "p95": 4.0}
    assert metrics["ride"] == {"avg": 7.0, "max": 7.0, "p95": 7.0}
    assert metrics["total"] == {"avg": 11.0, "max": 11.0, "p95": 11.0}
    for path in (files.output_csv, files.failed_requests_csv, files.metrics_json):
        data = path.read_bytes()
        assert not data.startswith(b"\xef\xbb\xbf") and b"\r" not in data


def test_run_to_completion_returns_the_same_summary_when_finished() -> None:
    engine = _engine(Request("R1", 0.0, 1, 2))
    first = engine.run_to_completion()
    assert engine.run_to_completion() == first


def test_mid_run_writing_has_assign_only_rows_for_waiting_passengers(tmp_path: Path) -> None:
    engine = _engine(Request("R1", 0.0, 1, 2), Request("R2", 0.5, 5, 0))
    engine.advance(5.0)  # R1 rides (picked up at 4.0); R2 still waits
    files = engine.write_outputs(tmp_path)
    lines = files.output_csv.read_text(encoding="utf-8").splitlines()
    assert lines[1:] == [
        "R1,0.00,1,2,E1,ASSIGN,1",
        "R1,4.00,1,2,E1,PICKUP,1",
        "R2,0.50,5,0,E1,ASSIGN,5",
    ]
    metrics = json.loads(files.metrics_json.read_text(encoding="utf-8"))
    assert metrics["finished"] is False
    assert metrics["end_time_s"] == 5.0  # the current time
    assert metrics["delivered"] == 0 and metrics["wait"]["avg"] is None


def test_an_empty_run_writes_header_only_files(tmp_path: Path) -> None:
    engine = _engine()
    summary = engine.run_to_completion()
    assert summary.end_time_s == 0.0 and summary.finished
    files = engine.write_outputs(tmp_path)
    assert files.output_csv.read_text(encoding="utf-8") == OUTPUT_HEADER
    assert json.loads(files.metrics_json.read_text(encoding="utf-8"))["total"]["p95"] is None


def test_the_folder_is_created_if_missing(tmp_path: Path) -> None:
    folder = tmp_path / "a" / "b"
    _engine().write_outputs(str(folder))
    assert sorted(p.name for p in folder.iterdir()) == [
        "failed_requests.csv",
        "metrics.json",
        "output.csv",
    ]


# --- atomic writing -------------------------------------------------------------------------


def _existing(folder: Path) -> dict[str, bytes]:
    folder.mkdir(exist_ok=True)
    for name in ("output.csv", "failed_requests.csv", "metrics.json"):
        (folder / name).write_bytes(f"old {name}".encode())
    return {p.name: p.read_bytes() for p in folder.iterdir()}


@pytest.mark.parametrize("failing_call", [1, 2, 3, 4, 5, 6])
def test_a_failing_replace_keeps_the_existing_files(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, failing_call: int
) -> None:
    before = _existing(tmp_path)
    real_replace, calls = os.replace, [0]

    def flaky(src: str | Path, dst: str | Path) -> None:
        calls[0] += 1
        if calls[0] == failing_call:
            raise OSError("disk full")
        real_replace(src, dst)

    monkeypatch.setattr(writers.os, "replace", flaky)
    engine = _engine(Request("R1", 0.0, 1, 2))
    engine.run_to_completion()
    with pytest.raises(OutputWriteError, match="disk full") as caught:
        engine.write_outputs(tmp_path)
    assert caught.value.folder == tmp_path
    assert {p.name: p.read_bytes() for p in tmp_path.iterdir()} == before


def test_a_failing_replace_into_an_empty_folder_leaves_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    real_replace, calls = os.replace, [0]

    def flaky(src: str | Path, dst: str | Path) -> None:
        calls[0] += 1
        if calls[0] == 3:
            raise OSError("disk full")
        real_replace(src, dst)

    monkeypatch.setattr(writers.os, "replace", flaky)
    with pytest.raises(OutputWriteError):
        _engine().write_outputs(tmp_path)
    assert list(tmp_path.iterdir()) == []


def test_a_failing_write_leaves_no_new_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken(*args: object, **kwargs: object) -> None:
        raise OSError("read-only")

    monkeypatch.setattr(writers, "_write_temp", broken)
    with pytest.raises(OutputWriteError, match="read-only"):
        _engine().write_outputs(tmp_path)
    assert list(tmp_path.iterdir()) == []


def test_a_second_temp_failing_removes_the_first(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    real, calls = writers._write_temp, [0]

    def second_fails(folder: Path, name: str, text: str) -> Path:
        calls[0] += 1
        if calls[0] == 2:
            raise OSError("quota")
        return real(folder, name, text)

    monkeypatch.setattr(writers, "_write_temp", second_fails)
    with pytest.raises(OutputWriteError, match="quota"):
        _engine().write_outputs(tmp_path)
    assert list(tmp_path.iterdir()) == []


def test_a_folder_that_cannot_be_created(tmp_path: Path) -> None:
    blocker = tmp_path / "file"
    blocker.write_text("x", encoding="utf-8")
    with pytest.raises(OutputWriteError) as caught:
        _engine().write_outputs(blocker / "out")
    assert caught.value.folder == blocker / "out"


def test_a_temp_file_that_cannot_be_written_is_removed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken_fdopen(*args: object, **kwargs: object) -> None:
        raise OSError("no space")

    monkeypatch.setattr(writers.os, "fdopen", broken_fdopen)
    with pytest.raises(OSError, match="no space"):
        writers._write_temp(tmp_path, "output.csv", "x")
    assert list(tmp_path.iterdir()) == []


def test_a_backup_folder_that_cannot_be_removed_does_not_fail_later_writes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _existing(tmp_path)
    monkeypatch.setattr(writers.shutil, "rmtree", lambda *args, **kwargs: None)
    _engine().write_outputs(tmp_path)
    engine = _engine(Request("R1", 0.0, 1, 2))
    engine.run_to_completion()
    engine.write_outputs(tmp_path)  # a stale backup folder exists
    assert "R1,0.00" in (tmp_path / "output.csv").read_text(encoding="utf-8")
    assert len([p for p in tmp_path.iterdir() if p.name.startswith(".backup-")]) == 2


def test_a_file_that_cannot_be_restored_is_named_with_its_backup(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _existing(tmp_path)
    real_replace, calls = os.replace, [0]

    def flaky(src: str | Path, dst: str | Path) -> None:
        calls[0] += 1
        if calls[0] in (2, 3):  # the new output.csv fails, then restoring the old one fails
            raise OSError("disk full")
        real_replace(src, dst)

    monkeypatch.setattr(writers.os, "replace", flaky)
    with pytest.raises(OutputWriteError, match="could not restore output.csv") as caught:
        _engine().write_outputs(tmp_path)
    (backups,) = [p for p in tmp_path.iterdir() if p.name.startswith(".backup-")]
    assert str(backups) in str(caught.value)
    assert (backups / "output.csv").read_bytes() == b"old output.csv"


@pytest.mark.skipif(sys.platform != "win32", reason="Windows locks open files")
def test_an_open_output_file_on_windows_keeps_every_file(tmp_path: Path) -> None:
    before = _existing(tmp_path)
    with (tmp_path / "metrics.json").open("rb"):
        with pytest.raises(OutputWriteError):
            _engine(Request("R1", 0.0, 1, 2)).write_outputs(tmp_path)
    assert {p.name: p.read_bytes() for p in tmp_path.iterdir()} == before


def test_the_summary_names_the_dispatcher_in_use() -> None:
    class Named(FcfsDispatcher):
        name = "Custom"  # type: ignore[assignment]

    engine = SimulationEngine(ONE_CAR, [], RUNTIME, Named())
    assert engine.run_to_completion().dispatcher == "Custom"
